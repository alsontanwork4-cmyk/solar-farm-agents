import sqlite3
from collections.abc import Callable

from .contracts import Asset, Observation
from .seed import CONTROLLER_ID, METER_ID, WEATHER_ID

TELEMETRY_SOURCE = "synthetic-telemetry"
SAMPLE_FARM_TIME = "2026-12-02T09:00:00+08:00"
SAMPLE_ARRIVAL = "2026-12-02T01:00:02Z"

MPPT_CHANNELS = (
    ("mppt_voltage", "Input voltage", "V", 640),
    ("mppt_current", "Input current", "A", 18.4),
)
INVERTER_CHANNELS = (
    ("dc_power", "Delivered DC power", "kW", 117.76),
    ("ac_power", "Delivered AC power", "kW", 115.3),
    ("energy", "Daily energy", "kWh", 93.2),
    ("temperature", "Inverter temperature", "°C", 34.5),
    ("state", "Operating state", "state", "Operating"),
    ("alarm", "Active alarm", "state", "None reported"),
)


def seed_observations(db: sqlite3.Connection) -> None:
    def add(asset_id, channels):
        db.executemany("""
            INSERT INTO observations (
                id, asset_id, channel, label, unit, value, source_id, provenance, quality,
                observed_at_farm, arrived_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'synthetic', ?, ?, ?)
        """, [
            (f"{asset_id}:{channel}", asset_id, channel, label, unit, value, TELEMETRY_SOURCE,
             "fixture" if value is not None else "missing", SAMPLE_FARM_TIME if value is not None else None,
             SAMPLE_ARRIVAL if value is not None else None)
            for channel, label, unit, value in channels
        ])

    for asset in db.execute("SELECT id, kind FROM assets WHERE kind IN ('inverter', 'mppt')"):
        channels = INVERTER_CHANNELS if asset["kind"] == "inverter" else MPPT_CHANNELS
        add(asset["id"], channels)

    add(WEATHER_ID, (
        ("poa_east", "POA East irradiance", "W/m²", 720),
        ("poa_west", "POA West irradiance", "W/m²", 712),
        ("ghi", "Global horizontal irradiance", "W/m²", 765),
        ("ambient_temperature", "Ambient temperature", "°C", 28.3),
        ("module_temperature", "Reference module temperature", "°C", 39.4),
        ("wind", "Wind speed", "m/s", None),
        ("rain", "Rainfall", "mm", 0),
    ))
    add(CONTROLLER_ID, (("export_limit", "Export limit", "kW", 8000),))
    add(METER_ID, (("grid_export", "Metered export", "kW", 3650),))


def read_observations(
    db: sqlite3.Connection, asset: Asset, ancestry: list[Asset],
    sample_reader: Callable[[str], list[Observation]] | None = None,
) -> list[Observation]:
    def readings(asset_id: str) -> list[Observation]:
        if sample_reader is not None:
            return sample_reader(asset_id)
        return samples_for(db, asset_id)

    if asset.kind in ("string", "module"):
        channel, label, unit = (
            ("string_current", "String current", "A") if asset.kind == "string"
            else ("module_power", "Module power", "kW")
        )
        placeholder = Observation(
            id=f"{asset.id}:{channel}", asset_id=asset.id, channel=channel, label=label, value=None,
            unit=unit, source_id=TELEMETRY_SOURCE, provenance="unavailable", quality="not_instrumented",
            observed_at_farm=None, arrived_at=None,
        )
        mppt = next(parent for parent in ancestry if parent.kind == "mppt")
        return [placeholder, *readings(mppt.id)]

    if asset.kind == "farm":
        return [*readings(METER_ID), *readings(asset.id)]
    return readings(asset.id)


def samples_for(db: sqlite3.Connection, asset_id: str) -> list[Observation]:
    return [Observation(**dict(row)) for row in db.execute(
        "SELECT * FROM observations WHERE asset_id = ? ORDER BY rowid", (asset_id,),
    )]
