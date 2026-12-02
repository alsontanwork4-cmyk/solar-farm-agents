"""Scoped farm tools for a single committed Platform snapshot."""

from collections import Counter
from pathlib import Path
from statistics import median
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from .detector import number, usable
from .detector_quality import COLLECTION_RATIO, STATION_LOAD_KW, reconcile_meter_vs_inverters
from .detector_references import CLEAR_SKY_PEAK, REFERENCE_LIMITATIONS, compare_references
from .platform_config import DiagnosisHalt
from .platform_numerics import (
    FIT_VERSION, REFERENCE_VERSION, PowerObservation, Rating, estimate_ac, fit_expected_ac, interval_loss,
    project_ghi_to_plane,
)
from .platform_store import PlatformScope, require_active
from .recovery_contracts import RecoveryDraft
from .recovery_platform import GET_RECOVERY_INPUTS, RECOVERY_OPERATIONS, REGISTER_RECOVERY, read_inputs, register_proposal, source_menu
from .replay import site_for_replay
from .replay_history import read_history
from .seed import CONTROLLER_ID, FARM_ID, METER_ID, WEATHER_ID
from .replay_physics import daylight
from .solar_day import minute_of_day
from .storage import connect

PLAYBOOK_DIR = Path(__file__).parent / "playbooks"
SNAPSHOT_MINUTES = 5
MIN_PEER_OVERLAP = 2
# Fixed archive slice spans morning measurements into the approach to clipping.
ARCHIVE_START = 480
ARCHIVE_END = 720
OPERATIONS = {
    "get_farm_context": "Read the case's installed electrical scope and nameplate ratings.",
    "check_data_quality": "Check aligned timestamps, missing/stale channels, power, alarms and operating state.",
    "reconcile_irradiance": "Compare installed East/West POA and transformed GHI, including source independence, geometry and uncertainty.",
    "compare_peers": "Compare capacity-normalized production at the same irradiance reference and time.",
    "estimate_expected_output": "Fit an AC reference from the public calibration archive and compare the case window.",
    "estimate_loss": "Integrate eligible expected and actual AC observations over the committed case window.",
    "reconcile_meter": "Compare aligned farm export against covered inverter AC readings and collection losses.",
    "get_evidence": "Read a relevant static procedure from the playbook index.",
}


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlaybookArguments(NoArguments):
    id: Literal["soiling", "string-mppt", "inverter", "weather", "coverage"]


def args_model(operation):
    if operation == REGISTER_RECOVERY:
        return RecoveryDraft
    if operation == GET_RECOVERY_INPUTS:
        return NoArguments
    if operation not in OPERATIONS:
        raise DiagnosisHalt("out_of_scope", "Platform has no grant for this operation.")
    return PlaybookArguments if operation == "get_evidence" else NoArguments


def playbook_text(name):
    return (PLAYBOOK_DIR / f"{name}.md").read_text().strip()


def by_asset(frame):
    index = {}
    for row in frame.observations:
        index.setdefault(row.asset_id, {})[row.channel] = row
    return index


def observation_view(row):
    return {
        "sample": row.id, "value": row.value, "unit": row.unit, "quality": row.quality,
        "observed_at": row.observed_at_farm.isoformat() if row.observed_at_farm else None,
    }


def diagnostic_operations(db, scope):
    return {**OPERATIONS, **RECOVERY_OPERATIONS} if source_menu(db, scope) else OPERATIONS


class PlatformFarmReads:
    def __init__(self, path: Path, scope: PlatformScope, recovery_criteria=None, check_time=None):
        self.path = path
        self.scope = scope
        self._expected = None
        self.recovery_criteria = recovery_criteria
        self.check_time = check_time
        self.operations = OPERATIONS
        if recovery_criteria is not None:
            with connect(path) as db:
                self.operations = diagnostic_operations(db, scope)

    def read(self, name, arguments):
        if name not in self.operations:
            raise DiagnosisHalt("out_of_scope", "Platform has no grant for this operation.")
        try:
            args = args_model(name).model_validate(arguments)
        except ValidationError:
            raise DiagnosisHalt("out_of_scope", "Arguments exceed the active task's read scope.") from None
        with connect(self.path) as db, db:
            db.execute("BEGIN IMMEDIATE" if name == REGISTER_RECOVERY else "BEGIN")
            case = require_active(db, self.scope)
            if name == REGISTER_RECOVERY:
                self.check_time()
                result = register_proposal(db, self.scope, case, self.recovery_criteria, args)
                self.check_time()
                return result
            if name == GET_RECOVERY_INPUTS:
                return read_inputs(db, self.scope, self.recovery_criteria)
            if name == "get_evidence":
                return {"playbook": args.id, "procedure": playbook_text(args.id)}
            if case.category == "weather" and name == "reconcile_irradiance":
                from .recovery_store import weather_episode
                from .replay_measurements import replay_model
                from .weather_replay import read_drop

                if episode := weather_episode(db, case):
                    return read_drop(db, replay_model(db, site_for_replay(db)), case, self.scope.tick, episode)
            kind = db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0]
            if kind == "mppt" and name in ("compare_peers", "estimate_expected_output", "estimate_loss"):
                from .platform_store import compact_evidence, evidence_window

                return {
                    "scope": case.asset_id, "measurement": "aggregate MPPT DC",
                    "method": "Same-inverter inputs compared at common operating point, normalized by installed DC rating.",
                    "limitations": "AC export and the inverter total do not localize this loss. Aggregate DC cannot identify a unique branch or component.",
                    "observations": compact_evidence(evidence_window(db, case.id, 5)),
                }
            if name == "get_farm_context":
                return self.farm_context(db)
            from .inverter_replay import inverter_case

            inverter_snapshots = inverter_case(db, case)
            site = site_for_replay(db)
            targets = inverter_ratings(db)
            scoped = scoped_ratings(db, self.scope.asset_id, targets)
        match name:
            case "check_data_quality":
                return self.quality(scoped, inverter_snapshots=inverter_snapshots)
            case "reconcile_irradiance":
                return self.irradiance(site)
            case "compare_peers":
                return self.peers(targets, scoped, site, inverter_snapshots=inverter_snapshots)
            case "estimate_expected_output" | "estimate_loss":
                estimates = self.expected(scoped, site)
                if name == "estimate_loss":
                    return {
                        "version": FIT_VERSION, "scope": self.scope.asset_id, "references": estimates["references"],
                        "loss": interval_loss(estimates["minutes"]),
                        "meaning": "Eligible AC shortfall against the archive. Recoverable fraction and cause remain unknown.",
                    }
                return estimates
            case "reconcile_meter":
                return self.meter(targets)

    def live(self, assets):
        return read_history(self.path, "run", assets, self.scope.run_id, None, self.scope.tick, SNAPSHOT_MINUTES)

    def farm_context(self, db):
        asset = db.execute("SELECT id, kind, label, parent_id, dc_kw, ac_kw FROM assets WHERE id = ?",
                           (self.scope.asset_id,)).fetchone()
        site = site_for_replay(db)
        return {
            "farm": FARM_ID, "site": site.model_dump(mode="json"), "case_asset": dict(asset),
            "observation_boundary": "MPPT current/voltage and inverter/block aggregate power. Strings/modules have no direct telemetry.",
            "reference_assets": [WEATHER_ID, CONTROLLER_ID, METER_ID],
            **({"connected_strings": [row[0] for row in db.execute(
                "SELECT id FROM assets WHERE parent_id = ? AND kind = 'string' ORDER BY id", (self.scope.asset_id,),
            )]} if asset["kind"] == "mppt" else {}),
        }

    def quality(self, scoped, *, inverter_snapshots=False):
        asset_ids = [item.asset_id for item in scoped]
        history = self.live([*asset_ids, WEATHER_ID, CONTROLLER_ID, METER_ID])
        relevant = {
            "ac_power", "dc_power", "state", "alarm", "poa_east", "poa_west", "ghi", "grid_export", "export_limit",
        }
        if inverter_snapshots:
            relevant.add("temperature")
        quality = Counter(row.quality for frame in history.frames for row in frame.observations if row.channel in relevant)
        latest = history.frames[-1]
        gaps = [row for row in latest.observations if row.channel in relevant and not usable(row)]
        latest_rows = [
            row for row in latest.observations if row.channel in relevant and
            (len(asset_ids) <= 1 or row.asset_id not in asset_ids or row.channel == "alarm" and usable(row) and row.value != "None reported")
        ]
        return {
            "dataset": history.dataset_id, "ticks": [history.frames[0].tick, latest.tick],
            "quality_counts": dict(quality), "gap_count": len(gaps), "latest_gaps": [observation_view(row) for row in gaps[:8]],
            "latest": [observation_view(row) for row in latest_rows[:16]],
            "observed_alarm_count": sum(row.channel == "alarm" and usable(row) and row.value != "None reported" for row in latest.observations),
        }

    def irradiance(self, site):
        history = self.live([WEATHER_ID, CONTROLLER_ID])
        rows = []
        for frame in history.frames:
            data = by_asset(frame)
            weather = data[WEATHER_ID]
            ref, ghi_poa, finding = reference_snapshot(site, frame, weather)
            rows.append({
                "tick": frame.tick, "POA_East_W_m2": number(weather["poa_east"]),
                "POA_West_W_m2": number(weather["poa_west"]), "GHI_W_m2": number(weather["ghi"]),
                "GHI_projected_POA_W_m2": round(ghi_poa, 2) if ghi_poa is not None else None,
                "east_reference": ref.east.channel if ref.east else None,
                "west_reference": ref.west.channel if ref.west else None,
                "reference_status": finding.rule if finding else 'no_detected_disagreement' if ref.east else 'insufficient_sunlight',
                "suspect_channel": finding.subject or None if finding else None,
                "qualities": {channel: weather[channel].quality for channel in ('poa_east', 'poa_west', 'ghi')},
                "clear_sky_envelope_W_m2": round(CLEAR_SKY_PEAK * daylight(frame.tick), 2),
                "reference_module_temperature_C": number(weather["module_temperature"]),
                "controller": observation_view(data[CONTROLLER_ID]["state"]),
                "export_limit_kw": number(data[CONTROLLER_ID]["export_limit"]),
            })
        return {
            "dataset": history.dataset_id, "version": REFERENCE_VERSION, "site_tilt_deg": site.tilt_deg,
            "method": REFERENCE_LIMITATIONS + " The GHI projection assumes 80% beam and isotropic diffuse.",
            "absolute_calibration": "unverified by installed readings",
            "source_calibrations": {channel: weather[channel].calibration_group for channel in ('poa_east', 'poa_west', 'ghi')},
            "source_planes": {channel: weather[channel].irradiance_plane.model_dump() if weather[channel].irradiance_plane else None
                              for channel in ('poa_east', 'poa_west')},
            "samples": [f"{WEATHER_ID}:{channel}" for channel in ("poa_east", "poa_west", "ghi")], "minutes": rows,
        }

    def peers(self, targets, scoped, site, *, inverter_snapshots=False):
        if not scoped or len(scoped) == len(targets):
            return {"status": "no_independent_electrical_peer_at_case_scope"}
        focal = scoped[0]
        exclude = {item.asset_id for item in scoped}
        peers = sorted((item for item in targets if item.side == focal.side and item.asset_id not in exclude),
                       key=lambda item: (item.block_id != focal.block_id, item.asset_id))[:3]
        compared = [*scoped, *peers]
        history = self.live([*(item.asset_id for item in compared), WEATHER_ID, CONTROLLER_ID])
        ratios = {item.asset_id: {} for item in compared}
        operating = []
        if inverter_snapshots:
            # Keep the expanded evidence under the shared tool-result cap.
            for frame in history.frames[-2:]:
                data = by_asset(frame)
                ref, _ = references(site, frame, data[WEATHER_ID])
                poa = ref.for_side(focal.side)
                operating.append({
                    "tick": frame.tick,
                    "poa": observation_view(poa) if poa else None,
                    "controller": observation_view(data[CONTROLLER_ID]["state"]),
                    "export_limit": observation_view(data[CONTROLLER_ID]["export_limit"]),
                    "inverters": {item.asset_id: [observation_view(data[item.asset_id][channel])
                                  for channel in ("dc_power", "ac_power", "temperature", "state", "alarm")]
                                  for item in compared},
                })
        for frame in history.frames:
            data = by_asset(frame)
            refs, _ = references(site, frame, data[WEATHER_ID])
            for item in compared:
                row = power_observation(data, refs, item)
                values = row.values()
                if values and row.controller.value == "Normal" and row.state.value in ("Operating", "Tripped", "Normal", "Derating"):
                    ac, poa = values
                    if ac < 0.95 * item.ac_kw:
                        ratios[item.asset_id][frame.tick] = ac / (item.dc_kw * poa / 1000)
        overlap = sorted(set.intersection(*(set(minutes) for minutes in ratios.values()))) if peers else []
        comparable = len(overlap) >= MIN_PEER_OVERLAP
        return {
            "dataset": history.dataset_id, "ticks": [frame.tick for frame in history.frames],
            "version": "shared-minute-ac-peers-v2",
            "status": "comparable" if comparable else "inconclusive",
            **({"operating_snapshots": operating} if operating else {}),
            "overlap_ticks": overlap, "minimum_overlap_minutes": MIN_PEER_OVERLAP,
            "method": "Same-side peers, same block preferred. AC divided by DC nameplate and corroborated POA/1000. "
                      "All medians use only the minutes shared by every listed asset.",
            "assets": [{
                "asset_id": item.asset_id, "role": "case" if item.asset_id in exclude else "peer",
                "ac_per_unit_median": round(median(ratios[item.asset_id][tick] for tick in overlap), 4) if comparable else None,
                "eligible_ticks": sorted(ratios[item.asset_id]), "sample_id": f"{item.asset_id}:ac_power",
            } for item in compared],
        }

    def expected(self, scoped, site):
        if self._expected is not None:
            return self._expected
        if not scoped:
            return {"version": FIT_VERSION, "references": [], "minutes": [], "scope": self.scope.asset_id}
        assets = [*(target.asset_id for target in scoped), WEATHER_ID, CONTROLLER_ID]
        archive = read_history(self.path, "calibration", assets, None, ARCHIVE_START, ARCHIVE_END,
                               ARCHIVE_END - ARCHIVE_START + 1)
        archive_by_inverter = {item.asset_id: [] for item in scoped}
        for _, rows in power_rows(archive, scoped, site):
            for asset_id, row in rows.items():
                archive_by_inverter[asset_id].append(row)
        fits = {item.asset_id: fit_expected_ac(item, archive_by_inverter[item.asset_id]) for item in scoped}
        live = self.live(assets)
        minutes = []
        for tick, rows in power_rows(live, scoped, site):
            estimates = [estimate_ac(item, fits[item.asset_id], rows[item.asset_id]) for item in scoped]
            combined = combine_estimates(estimates)
            minutes.append({"tick": tick, **combined})
        self._expected = {
            "version": FIT_VERSION, "irradiance_version": REFERENCE_VERSION, "scope": self.scope.asset_id, "minutes": minutes,
            "references": [
                {"dataset": archive.dataset_id, "ticks": [ARCHIVE_START, ARCHIVE_END], "coverage": len(archive.frames)},
                {"dataset": live.dataset_id, "ticks": [frame.tick for frame in live.frames],
                 "sample_ids": [f"{item.asset_id}:ac_power" for item in scoped]},
            ],
            "ratings": {"inverters": len(scoped), "dc_kw": sum(item.dc_kw for item in scoped),
                        "ac_kw": sum(item.ac_kw for item in scoped)},
            "calibration_eligible_per_inverter": [fits[item.asset_id].observations if fits[item.asset_id] else 0 for item in scoped],
            "method": "Median of archive AC/DC nameplate at corroborated POA per kW/m²; middle 50% is archive spread. "
                      "Require aligned normal controller, >=300 W/m², observed and expected below 95% AC rating "
                      "and live irradiance within archive support. Irradiance-only fit does not correct temperature.",
        }
        return self._expected

    def meter(self, targets):
        history = self.live([METER_ID, CONTROLLER_ID, *(item.asset_id for item in targets)])
        rows = []
        energy_intervals, matched_intervals, meter_kwh, matched_kwh = 0, 0, 0.0, 0.0
        for frame in history.frames:
            data = by_asset(frame)
            readings = [data[item.asset_id]["ac_power"] for item in targets]
            meter = reconcile_meter_vs_inverters(frame.tick, data[METER_ID]["grid_export"], readings,
                                                data[CONTROLLER_ID]["export_limit"])
            rows.append(meter.model_dump(mode="json"))
            interval = data[METER_ID].get("interval_energy")
            if interval and usable(interval) and (interval.interval_start_farm, interval.scheduled_at_farm) == (
                meter.interval_start_farm, meter.farm_time,
            ) and interval.interval_start_farm is not None:
                energy_intervals += 1
                meter_kwh += number(interval)
                if meter.expected_export_kw is not None:
                    matched_intervals += 1
                    hours = (interval.scheduled_at_farm - interval.interval_start_farm).total_seconds() / 3600
                    matched_kwh += meter.expected_export_kw * hours
        return {
            "version": "aligned-export-boundary-v1", "dataset": history.dataset_id,
            "collection_ratio": COLLECTION_RATIO, "station_load_kw": STATION_LOAD_KW,
            "meter_sample": f"{METER_ID}:grid_export", "minutes": rows,
            "meter_intervals": energy_intervals,
            "matched_intervals": matched_intervals,
            "measured_export_kwh": round(meter_kwh, 4) if energy_intervals else None,
            "expected_export_kwh": round(matched_kwh, 4) if energy_intervals == matched_intervals > 0 else None,
            "coverage_rule": "Unaligned, missing or stale inverter AC is excluded; aggregate expectation needs full coverage. "
                             "Actual positive export establishes farm output only; individual missing output remains unknown.",
        }


def inverter_ratings(db):
    rows = db.execute("""
        SELECT i.id AS asset_id, b.id AS block_id, i.dc_kw, i.ac_kw,
            CASE WHEN b.x > f.width / 2 THEN 'east' ELSE 'west' END AS side
        FROM assets i JOIN assets b ON i.parent_id = b.id JOIN assets f ON b.parent_id = f.id
        WHERE i.kind = 'inverter' AND b.kind = 'block' AND f.id = ? ORDER BY i.id
    """, (FARM_ID,)).fetchall()
    if len(rows) != db.execute("SELECT count(*) FROM assets WHERE kind = 'inverter'").fetchone()[0]:
        raise ValueError("Inverter topology has an invalid parent.")
    return [Rating(**dict(row)) for row in rows]


def scoped_ratings(db, asset_id, targets):
    kind = db.execute("SELECT kind FROM assets WHERE id = ?", (asset_id,)).fetchone()[0]
    if kind == "farm":
        return targets
    return [item for item in targets if asset_id in (item.asset_id, item.block_id)]


def references(site, frame, weather):
    ref, projection, _ = reference_snapshot(site, frame, weather)
    return ref, projection


def reference_snapshot(site, frame, weather):
    ghi = weather["ghi"]
    projection = project_ghi_to_plane(site, minute_of_day(frame.tick), frame.farm_time.timetuple().tm_yday,
                                      number(ghi) if ghi.unit == "W/m²" else None)
    # The shared detector rule uses an intentionally broad, proposed clear-sky
    # envelope. Platform fits measured AC only, independently of the simulator.
    clear_sky = CLEAR_SKY_PEAK * daylight(frame.tick)
    ref, finding = compare_references(frame.tick, weather, projection, clear_sky, site=site)
    return ref, projection, finding


def power_observation(data, refs, rating):
    channels = data[rating.asset_id]
    interval = channels.get("interval_energy")
    ended_at = interval.scheduled_at_farm if interval and interval.interval_start_farm and usable(interval) else None
    return PowerObservation(
        channels["ac_power"], channels["state"], data[CONTROLLER_ID]["state"], refs.for_side(rating.side), ended_at,
    )


def power_rows(history, fleet, site):
    for frame in history.frames:
        data = by_asset(frame)
        refs, _ = references(site, frame, data[WEATHER_ID])
        yield frame.tick, {item.asset_id: power_observation(data, refs, item) for item in fleet}


def combine_estimates(estimates):
    if len(estimates) == 1:
        return estimates[0]
    eligibility = Counter(row["eligibility"] for row in estimates)
    if set(eligibility) != {"eligible"}:
        return {"eligibility": "incomplete_scope", "inverter_eligibility": dict(eligibility)}
    return {
        "eligibility": "eligible", "actual_kw": round(sum(row["actual_kw"] for row in estimates), 3),
        "expected_kw": round(sum(row["expected_kw"] for row in estimates), 3),
        "expected_middle_50_kw": [
            round(sum(row["expected_middle_50_kw"][index] for row in estimates), 3) for index in (0, 1)
        ],
        "reference_channels": sorted({row["reference_channel"] for row in estimates}),
        "has_minute_interval": all(row["has_minute_interval"] for row in estimates),
    }
