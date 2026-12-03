import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from .contracts import Observation, Site
from .observations import TELEMETRY_SOURCE
from .replay_contracts import ReplayClock
from .replay_fixture import IrradianceReference, ReplayFixture
from .replay_physics import CleaningEffect, HealthyReplay, Inverter, RepairEffect, SensorCalibration, StringInput
from .seed import CONTROLLER_ID, FARM_ID, METER_ID, WEATHER_ID, WORKSPACE_ID
from .solar_day import CALIBRATION_MIDNIGHT, SUNRISE, SUNSET, civil_time

WEATHER_CHANNELS = (
    ("poa_east", "POA East irradiance", "W/m²"),
    ("poa_west", "POA West irradiance", "W/m²"),
    ("ghi", "Global horizontal irradiance", "W/m²"),
    ("ambient_temperature", "Ambient temperature", "°C"),
    ("module_temperature", "Reference module temperature", "°C"),
    ("wind", "Wind speed", "m/s"),
    ("rain", "Rainfall", "mm"),
)
CALIBRATION_ID = "healthy-calibration-2026-12-01"


@lru_cache(maxsize=8)
def _model(site_json: str, inverters: tuple[Inverter, ...], fixture, changed, isolations, cleaning, repairs, calibrations) -> HealthyReplay:
    return HealthyReplay(Site.model_validate_json(site_json), inverters, fixture, changed_strings=changed,
                         isolations=isolations, cleaning=cleaning, repairs=repairs, sensor_calibrations=calibrations)


@lru_cache(maxsize=8)
def _fixture(config):
    return ReplayFixture.model_validate_json(config)


@lru_cache(maxsize=8)
def _calibration(site_json: str, inverters: tuple[Inverter, ...]) -> HealthyReplay:
    fixture = ReplayFixture(
        seed=30416, poa_east=IrradianceReference(), poa_west=IrradianceReference(),
        weather_gaps=(), export_limits=(),
    )
    model = HealthyReplay(Site.model_validate_json(site_json), inverters, fixture, SUNRISE, CALIBRATION_MIDNIGHT)
    model.minute(SUNSET)
    return model


def replay_model(db: sqlite3.Connection, site: Site, *, without_cleaning_job=None) -> HealthyReplay:
    config = db.execute("SELECT fixture FROM replay_config WHERE workspace_id = ?", (WORKSPACE_ID,)).fetchone()[0]
    inverters = tuple(Inverter(**dict(row)) for row in db.execute("""
        SELECT i.id AS asset_id, b.id AS block_id, i.dc_kw, i.ac_kw,
            CASE WHEN b.x > f.width / 2 THEN 'east' ELSE 'west' END AS side
        FROM assets AS i JOIN assets AS b ON i.parent_id = b.id JOIN assets AS f ON b.parent_id = f.id
        WHERE i.kind = 'inverter' ORDER BY i.id
    """))
    isolations = tuple(tuple(row) for row in db.execute("""
        SELECT i.asset_id, i.starts_tick, i.due_tick FROM inspection_isolation i
        JOIN replay_clock c ON c.run_id = i.run_id ORDER BY i.starts_tick, i.asset_id
    """))
    fixture = _fixture(config)
    cleaning = tuple(CleaningEffect(*row) for row in db.execute("""
        WITH RECURSIVE footprint(job_id, id, kind, effective_tick, fraction) AS (
            SELECT j.id, a.id, a.kind, e.effective_tick, e.fraction FROM cleaning_effects e
            JOIN inspection_jobs j ON j.id = e.job_id JOIN assets a ON a.id = json_extract(j.record, '$.target_id')
            JOIN replay_clock c ON c.run_id = e.run_id
            WHERE j.id IS NOT ?
            UNION ALL
            SELECT f.job_id, a.id, a.kind, f.effective_tick, f.fraction
            FROM footprint f JOIN assets a ON a.parent_id = f.id
            WHERE a.kind IN ('inverter', 'mppt', 'string')
        ) SELECT id, effective_tick, fraction FROM footprint WHERE kind = 'string'
        ORDER BY effective_tick, job_id, id
    """, (without_cleaning_job,)))
    repairs = tuple(RepairEffect(*row) for row in db.execute("""
        SELECT json_extract(j.record, '$.quote.inspection_type'), json_extract(j.record, '$.target_id'), e.effective_tick
        FROM electrical_repair_effects e JOIN inspection_jobs j ON j.id = e.job_id
        JOIN replay_clock c ON c.run_id = e.run_id ORDER BY e.effective_tick, j.id
    """))
    calibrations = tuple(SensorCalibration(target.partition(':')[2], tick, bool(corrected)) for target, tick, corrected in db.execute("""
        SELECT e.target_id, e.effective_tick, e.corrected FROM sensor_recalibration_effects e
        JOIN replay_clock c ON c.run_id = e.run_id ORDER BY e.effective_tick, e.job_id
    """))
    names = sorted({window.asset_id for window in fixture.string_windows} | {item[0] for item in isolations}
                   | {effect.asset_id for effect in cleaning})
    changed = tuple(StringInput(**dict(row)) for row in db.execute("""
        SELECT s.id AS asset_id, m.parent_id AS inverter_id, s.dc_kw
        FROM assets s JOIN assets m ON m.id = s.parent_id
        WHERE s.kind = 'string' AND s.id IN (SELECT value FROM json_each(?)) ORDER BY s.id
    """, (json.dumps(names),))) if names else ()
    return _model(site.model_dump_json(), inverters, fixture, changed, isolations, cleaning, repairs, calibrations)


def mppt_strings(db, mppt_id):
    return [tuple(row) for row in db.execute(
        "SELECT id, dc_kw FROM assets WHERE parent_id = ? AND kind = 'string' ORDER BY id", (mppt_id,),
    )]


def calibration_model(model: HealthyReplay) -> HealthyReplay:
    return _calibration(model.site.model_dump_json(), model.inverters)


def replay_samples(db: sqlite3.Connection, site: Site, clock: ReplayClock, asset_id: str) -> list[Observation]:
    model = replay_model(db, site)

    def arrival_at(tick: int) -> str:
        return db.execute(
            "SELECT arrived_at FROM replay_ticks WHERE run_id = ? AND tick = ?", (clock.run_id, tick),
        ).fetchone()[0]

    return MinuteSamples(db, model, clock.tick, arrival_at).read(asset_id)


def calibration_arrival(model: HealthyReplay, tick: int) -> datetime:
    return civil_time(model.site, tick, model.midnight).astimezone(UTC) + timedelta(seconds=2)


class MinuteSamples:
    """Projects a committed minute or a calibration frame onto public sensor channels."""

    def __init__(
        self, db: sqlite3.Connection, model: HealthyReplay, tick: int, arrival_at: Callable[[int], datetime | str],
    ):
        self.db = db
        self.model = model
        self.tick = tick
        self.minute = model.minute(tick)
        self._arrival_at = lru_cache(maxsize=None)(arrival_at)
        self._weather_readings = lru_cache(maxsize=None)(model.weather_readings)
        self.farm_time = self._farm_time(tick)

    def _farm_time(self, tick: int) -> datetime:
        return civil_time(self.model.site, tick, self.model.midnight)

    @property
    def arrived_at(self) -> datetime | str:
        return self._arrival_at(self.tick)

    def _observation(self, asset_id, channel, label, unit, value, *, quality="good", origin=None):
        if quality == "good":
            origin = self.tick
        interval_start = None
        if channel in ("ac_power", "grid_export", "interval_energy") and origin is not None and origin > self.model.start_tick:
            interval_start = self._farm_time(origin) - timedelta(minutes=1)
        return Observation(
            id=f"{asset_id}:{channel}", asset_id=asset_id, channel=channel, label=label, unit=unit,
            value=round(value, 6) if isinstance(value, float) else value,
            source_id=TELEMETRY_SOURCE, provenance="synthetic", quality=quality,
            observed_at_farm=self._farm_time(origin) if origin is not None else None,
            arrived_at=self._arrival_at(origin) if origin is not None else None,
            interval_start_farm=interval_start, scheduled_at_farm=self.farm_time,
            irradiance_plane=getattr(self.model.fixture, f'{channel}_plane', None) if asset_id == WEATHER_ID else None,
            calibration_group=('station-shared' if self.model.fixture.shared_installed_calibration else channel)
            if asset_id == WEATHER_ID and channel in ('poa_east', 'poa_west', 'ghi') else None,
        )

    def _sample_with_gaps(self, asset_id, channel, label, unit, read_value, gaps) -> Observation:
        def gap_at(tick):
            return next((gap for gap in gaps if gap.start_tick <= tick < gap.end_tick), None)

        origin = self.tick
        gap = gap_at(origin)
        if gap is not None:
            if gap.quality == "missing":
                origin = None
            else:
                while origin >= self.model.start_tick and (previous_gap := gap_at(origin)) is not None:
                    origin = previous_gap.start_tick - 1
                if origin < self.model.start_tick:
                    origin = None
        quality = "missing" if origin is None else "stale" if gap else "good"
        value = read_value(origin) if origin is not None else None
        return self._observation(asset_id, channel, label, unit, value, quality=quality, origin=origin)

    def _inverter_ac(self, asset_id: str) -> Observation:
        return self._inverter_sample(asset_id, "ac_power", "Delivered AC power", "kW", "ac_kw")

    def _inverter_sample(self, asset_id, channel, label, unit, attribute):
        if not self.model.fixture.inverter_gaps:
            return self._observation(asset_id, channel, label, unit, getattr(self.minute.inverters[asset_id], attribute))
        ac_channels = ('ac_power', 'energy', 'interval_energy')
        return self._sample_with_gaps(
            asset_id, channel, label, unit,
            lambda origin: getattr(self.model.minute(origin).inverters[asset_id], attribute),
            [gap for gap in self.model.fixture.inverter_gaps if gap.asset_id == asset_id
             and (gap.channel == 'telemetry' or channel in ac_channels)],
        )

    def read(self, asset_id: str) -> list[Observation]:
        minute = self.minute

        def sample(channel, label, unit, value):
            return self._observation(asset_id, channel, label, unit, value)

        def with_interval(samples, label, value):
            if self.tick > self.model.start_tick:
                samples.append(sample("interval_energy", label, "kWh", value))
            return samples

        if asset_id == WEATHER_ID:
            return [
                self._sample_with_gaps(
                    asset_id, channel, label, unit, lambda origin, channel=channel: self._weather_readings(origin)[channel],
                    [gap for gap in self.model.fixture.weather_gaps if gap.channel == channel],
                )
                for channel, label, unit in WEATHER_CHANNELS
            ]
        if asset_id == METER_ID:
            return with_interval([
                sample("grid_export", "Metered export", "kW", minute.grid_kw),
                sample("energy", "Meter energy since start", "kWh", minute.grid_energy_kwh),
            ], "Meter interval energy", minute.grid_interval_kwh)
        if asset_id == CONTROLLER_ID:
            return [
                sample("export_limit", "Export limit", "kW", minute.export_limit_kw),
                sample("state", "Controller state", "state", "Curtailing" if minute.curtailed else "Normal"),
            ]

        inverter = minute.inverters.get(asset_id)
        if inverter is not None:
            readings = [
                self._inverter_sample(asset_id, "dc_power", "Delivered DC power", "kW", "dc_kw"),
                self._inverter_ac(asset_id),
                self._inverter_sample(asset_id, "energy", "Inverter energy since start", "kWh", "energy_kwh"),
                self._inverter_sample(asset_id, "temperature", "Inverter temperature", "°C", "temperature_c"),
                self._inverter_sample(asset_id, "state", "Operating state", "state", "state"),
                self._inverter_sample(asset_id, "alarm", "Active alarm", "state", "alarm"),
            ]
            if self.tick > self.model.start_tick:
                readings.append(self._inverter_sample(
                    asset_id, "interval_energy", "Inverter interval energy", "kWh", "interval_kwh",
                ))
            return readings

        inverter_ids = [i.asset_id for i in self.model.inverters if asset_id in (i.block_id, FARM_ID)]
        if inverter_ids:
            covered = all(self._inverter_ac(id).quality == "good" for id in inverter_ids)
            total = sum(minute.inverters[id].ac_kw for id in inverter_ids) if covered else None
            return [self._observation(
                asset_id, "inverter_ac_total", "Inverter AC total", "kW", total,
                quality="good" if covered else "missing",
            )]

        mppt = self.db.execute("""
            SELECT parent_id FROM assets WHERE id = ? AND kind = 'mppt'
        """, (asset_id,)).fetchone()
        if mppt is not None:
            volts, amps = self.model.mppt_readings(
                self.tick, asset_id, mppt["parent_id"], mppt_strings(self.db, asset_id),
            )
            return self.mppt_observations(asset_id, volts, amps)
        return []

    def mppt_observations(self, asset_id, volts, amps):
        return [
            self._observation(asset_id, "mppt_voltage", "Input voltage", "V", volts),
            self._observation(asset_id, "mppt_current", "Input current", "A", amps),
        ]
