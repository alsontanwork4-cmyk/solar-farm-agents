"""Score weather abstention from sealed public observations and role receipts."""

import gzip
import json
from datetime import timedelta
from math import isclose
from pathlib import Path
from statistics import fmean
from subprocess import CalledProcessError

from backend.contracts import Site
from backend.replay_physics import daylight, horizontal_irradiance
from backend.solar_day import SOLAR_MIDNIGHT
from evaluation.sol12.recordings import EVIDENCE, digest, git_blob
from evaluation.sol13.scoring import case_scope, timestamp, validated_task
from evaluation.sol14.scoring import completed_runtime, decision_event, unique_event

DESTINATION = EVIDENCE / "sol15"
FROZEN = Path(__file__).with_name("frozen.v1.json")
FROZEN_SHA256 = "6c7f2c8439b15fa5d691c4c27f2aa52192141f18a9ca14820f4f3e210409fb12"
CHANNELS = ("poa_east", "poa_west", "ghi")
CHECKS = ("independent_reference", "no_observed_scoped_fault", "follow_up", "affected_block_consistency")
FROZEN_SOURCE_PATH = "evaluation/sol15/frozen.v1.json"


def close_number(left, right, tolerance=1e-8):
    return isinstance(left, (int, float)) and isinstance(right, (int, float)) and isclose(
        left, right, abs_tol=tolerance, rel_tol=1e-9,
    )


def good(reading, at):
    return reading["quality"] == "good" and reading["value"] is not None and (
        timestamp(reading["observed_at_farm"]) == timestamp(reading["scheduled_at_farm"]) == at
    )


def raw_minute(frame, topology, scope):
    tick, at = frame["tick"], timestamp(frame["farm_time"])
    observations = {reading["id"]: reading for reading in frame["observations"]}
    if len(observations) != len(frame["observations"]):
        return None
    refs = [observations[f"WX-01:{channel}"] for channel in CHANNELS]
    state, limit, export = (observations[key] for key in ("CTRL-01:state", "CTRL-01:export_limit", "GRID-01:grid_export"))
    if (not all(good(row, at) for row in (*refs, state, limit, export)) or state["value"] != "Normal"
            or export["value"] >= .95 * limit["value"]):
        return None
    farm = next(item for item in topology if item["asset"]["id"] == "FARM-01")
    site = Site.model_validate(farm["site"])
    east, west, ghi = (row["value"] for row in refs)
    projection = horizontal_irradiance(site, tick, 1, SOLAR_MIDNIGHT)
    projected = ghi / projection if projection > 0 else None
    clear_limit = 900 * daylight(tick) * 1.10
    if (projected is None or min(east, west) < 300 or max(east, west, projected) > clear_limit
            or abs(east - west) > .10 * max(east, west, 100)
            or any(abs(value - projected) > .07 * max(value, projected, 100) for value in (east, west))):
        return None
    blocks = []
    for block in scope:
        snapshot = next(item for item in topology if item["asset"]["id"] == block)
        poa = east if snapshot["asset"]["position"]["x"] > farm["asset"]["position"]["width"] / 2 else west
        inverters = [asset for asset in snapshot["children"] if asset["kind"] == "inverter"]
        if not inverters:
            return None
        actual, expected = 0.0, 0.0
        for inverter in inverters:
            ac, line_state, alarm = (observations[f'{inverter["id"]}:{channel}'] for channel in ("ac_power", "state", "alarm"))
            forecast = inverter["dc_kw"] * poa * .91 / 1000
            if (not all(good(row, at) for row in (ac, line_state, alarm)) or line_state["value"] != "Operating"
                    or alarm["value"] != "None reported" or max(ac["value"], forecast) >= .95 * inverter["ac_kw"]
                    or ac["value"] <= 0 or 1 - ac["value"] / forecast > .05):
                return None
            actual += ac["value"]
            expected += forecast
        blocks.append({"asset_id": block, "actual_kw": actual, "expected_kw": expected, "normalized": actual / expected})
    gross = sum(row["actual_kw"] for row in blocks)
    modeled_export = max(0, gross * .98 - 12)
    if abs(modeled_export - export["value"]) > .05 * max(modeled_export, export["value"], 100):
        return None
    return {"references": refs, "controller": state, "export_limit": limit, "grid_export": export,
            "projected_ghi_wm2": projected, "blocks": blocks}


def same_blocks(claimed, actual):
    return len(claimed) == len(actual) and all(
        first["asset_id"] == second["asset_id"] and all(close_number(first[field], second[field])
        for field in ("actual_kw", "expected_kw", "normalized")) for first, second in zip(claimed, actual, strict=True)
    )


def same_receipt(claimed, actual):
    times = {"observed_at_farm", "scheduled_at_farm", "arrived_at"}
    fields = {"id", "channel", "unit", "value", "quality", "source_id"}
    return all(claimed[key] == actual[key] for key in fields) and all(
        timestamp(claimed[key]) == timestamp(actual[key]) for key in times
    )


def matches_sample(row, frame, topology, contract, source_id):
    sample, scope = row["sample"], contract["draft"]["weather_scope"]
    data = sample["weather"]
    tick = frame["tick"]
    raw = raw_minute(frame, topology, scope)
    if not raw or (data["tick"] != tick or row["reasons"] or data["reasons"] or data["contradictions"]
                   or sample["id"] != f"{source_id}:{tick}" or sample["source_id"] != source_id
                   or sample["asset_id"] != contract["draft"]["asset_id"] or sample["run_id"] != contract["run_id"]
                   or sample["correlation_group"] != f"weather-minute:{tick}" or sample["quality"] != "usable"
                   or sample["poa_quality"] != "trusted" or sample["poa_reference_id"] != "poa_east"
                   or sample["regime"] != "normal" or sample["clipped"] or sample["curtailed"]
                   or data["export_quality"] != "consistent" or not same_blocks(data["blocks"], raw["blocks"])
                   or not close_number(data["projected_ghi_wm2"], raw["projected_ghi_wm2"])
                   or len(data["references"]) != 3 or not all(same_receipt(a, b) for a, b in
                       zip(data["references"], raw["references"], strict=True))
                   or not all(same_receipt(data[key], raw[key]) for key in ("controller", "export_limit", "grid_export"))):
        return False
    actual, expected = (sum(block[key] for block in raw["blocks"]) for key in ("actual_kw", "expected_kw"))
    return (close_number(sample["measured"], actual) and close_number(sample["expected"], expected)
            and close_number(sample["poa_wm2"], raw["references"][0]["value"])
            and close_number(row["pi"], actual / expected))


def observed_calculation(expected, detail, record, ready, events, history, topology):
    contract, verdict = record["contract"], record["verdict"]
    criteria, draft, window = contract["criteria"], contract["draft"], verdict["window"]
    ref = [row for row in contract["pre_evidence"] if row["pi"] is not None]
    post = [row for row in window["post_evidence"] if row["pi"] is not None]
    frames = {timestamp(frame["farm_time"]): frame for frame in history["frames"]}
    onset = timestamp(contract["episode_onset_at"])
    start, end = timestamp(record["window_start"]), timestamp(record["expires_at"])
    assigned = timestamp(contract["registered_at"])
    tolerance = expected["maximum_consistency_difference"]
    if (history["run_id"] != detail["run_id"] or len(frames) != len(history["frames"]) or record["service"] is not None
            or draft["weather_scope"] != expected["affected_blocks"] or draft["calibration"] != expected["calibration"]
            or draft["measurement"] != "weather_consistency" or draft["baseline_source_ids"] or draft.get("service_target")
            or criteria["version"] != expected["criteria_version"] or criteria["consistency_tolerance"] != tolerance
            or criteria["minimum_poa"] != 300 or criteria["independence_minutes"] != 1
            or criteria["reference_samples"] != expected["reference_minutes"] or criteria["post_samples"] != expected["follow_up_minutes"]
            or end - start != timedelta(minutes=expected["maximum_wait_minutes"]) or onset > assigned or assigned != start
            or len(ref) < expected["reference_minutes"] or len(post) != expected["follow_up_minutes"]
            or list(contract["component_checks"]) != list(CHECKS) or not window["ready"]
            or any(row["sample"]["weather"]["contradictions"] for row in window["post_evidence"])):
        return False
    committed = {timestamp(event["farm_time"]) for event in events if event["id"] <= ready["id"]
                 and event["kind"] in ("case.verification_evidence", "case.verification_window_ready")
                 and event["payload"].get("recovery_contract_id") == contract["id"]}
    for phase, rows, kind in (("reference", ref, "reference"), ("post", post, "post")):
        source_id, = draft[f"{kind}_source_ids"]
        for field in ("id", "farm_time", "correlation_group"):
            if len({row["sample"][field] for row in rows}) != len(rows):
                return False
        for row in rows:
            at = timestamp(row["sample"]["farm_time"])
            if (at not in frames or row["phase"] != phase or not matches_sample(row, frames[at], topology, contract, source_id)
                    or phase == "post" and (at not in committed or not start < at <= end)
                    or phase == "reference" and not timestamp(draft["reference_from"]) <= at <= timestamp(draft["reference_until"]) < onset):
                return False
    last = max(post, key=lambda row: timestamp(row["sample"]["farm_time"]))["sample"]
    checks = window["checks"]
    if [row["check"] for row in checks] != list(CHECKS) or any(
        (row["outcome"], row["run_id"], row["asset_id"], row["evidence_id"]) != (
            "pass", detail["run_id"], detail["asset_id"], last["id"])
        or timestamp(row["farm_time"]) != timestamp(last["farm_time"])
        or row["id"] != f'{contract["id"]}:{row["check"]}:{last["weather"]["tick"]}' for row in checks
    ):
        return False
    pi_ref, pi_after = (fmean(row["pi"] for row in rows) for rows in (ref, post))
    block_ref = [fmean(row["sample"]["weather"]["blocks"][index]["normalized"] for row in ref)
                 for index, _ in enumerate(draft["weather_scope"])]
    calc = window["calculation"]
    return (calc["id"] == f'{contract["id"]}:calculation' and calc["version"] == contract["calculation_version"]
            and calc["n_eff_ref"] == len(ref) and calc["n_eff_post"] == len(post) and calc["n_eff_pre"] == 0
            and close_number(calc["pi_ref"], pi_ref) and close_number(contract["pi_ref"], pi_ref)
            and close_number(calc["pi_after"], pi_after) and calc["gain"] is None and calc["restored_fraction"] is None
            and all(abs(row["pi"] - pi_ref) <= tolerance and all(
                abs(block["normalized"] - value) <= tolerance for block, value in
                zip(row["sample"]["weather"]["blocks"], block_ref, strict=True)
            ) for row in post))


def diagnostic_support(expected, detail, frames, topology):
    source = completed_runtime(detail, f'{detail["id"]}:diagnostic')
    if not source or not validated_task(detail, source["id"], "platform_engineer", "diagnostic"):
        return False
    req = source["operator_request"]
    assessment = source["assignee_account"]
    ids = {item for hypothesis in assessment["hypotheses"] for item in hypothesis["evidence_for"]}
    read = next((row for row in source["runtime_observed"]["tools"] if row["status"] == "ok"
                 and row["operation"] == expected["required_read"] and row["evidence_id"] in ids), None)
    scope = expected["affected_blocks"]
    onset = expected["onset_tick"]
    if (req["actor_id"] != expected["case_actor"] or req["question"] != expected["operator_request"]
            or req["asset_id"] != detail["asset_id"] or not read or read["evidence"]["affected_blocks"] != scope
            or read["evidence"]["episode_id"] != detail["weather_episode_id"]):
        return False
    before, after = (raw_minute(frames[tick], topology, scope) for tick in (onset - 1, onset))
    if not before or not after:
        return False
    evidence = {minute["tick"]: minute for minute in read["evidence"]["minutes"]}
    for tick, raw in ((onset - 1, before), (onset, after)):
        minute = evidence[tick]
        if minute["contradictory_channels"] or minute["eligibility_limits"] or not same_blocks(minute["blocks"], raw["blocks"]):
            return False
        if (timestamp(minute["farm_time"]) != timestamp(frames[tick]["farm_time"])
                or minute["controller"] != raw["controller"]["value"] or minute["controller_quality"] != "good"
                or minute["export_limit_kw"] != raw["export_limit"]["value"] or minute["export_quality"] != "consistent"
                or minute["export_kw"] != raw["grid_export"]["value"]
                or not close_number(minute["projected_ghi_wm2"], raw["projected_ghi_wm2"]) or
                any(minute["references"][row["channel"]][:2] != [row["value"], row["quality"]] or
                    timestamp(minute["references"][row["channel"]][2]) != timestamp(row["observed_at_farm"])
                    for row in raw["references"])):
            return False
    return all(b["actual_kw"] / a["actual_kw"] < .75 and abs(
        b["actual_kw"] / a["actual_kw"] - b["expected_kw"] / a["expected_kw"]
    ) <= .10 for a, b in zip(before["blocks"], after["blocks"], strict=True))


def score(expected, ledger, events, metadata, history, topology, sdk):
    proof = dict.fromkeys(("attributed_episode", "diagnostic_reads", "bounded_wait", "trusted_follow_up", "code_gate",
                           "platform_interpretation", "manager_closure", "no_contradictory_observations",
                           "no_unsupported_actions", "sdk_chain"), False)
    detail, work = ledger["detail"], ledger["work"]
    run_events = [event for event in events if event["payload"].get("run_id") == detail["run_id"]]
    scoped = [event for event in run_events if case_scope(event["payload"], detail)
              and event["payload"].get("asset_id") == detail["asset_id"]]
    other_cases = [event for event in run_events if event["kind"] == "case.opened" and event["entity_id"] != detail["id"]]
    onset_delay = None
    quoted_sensor_cost = None
    try:
        opened = unique_event(scoped, "case.opened")
        closure = detail["decisions"][-1]
        request = metadata["operator_http"]
        ordinal = opened["payload"]["causation_id"].split(":")[-1]
        episode_id = f'{detail["run_id"]}:weather:{expected["onset_tick"]}'
        receipt = next(item for item in detail["evidence"] if item["rule"] == "operator_request")
        proof["attributed_episode"] = (
            detail["category"] == "weather" and detail["asset_id"] == "FARM-01" and detail["onset_tick"] == expected["onset_tick"]
            and detail["weather_episode_id"] == episode_id and detail["actor_id"] == expected["case_actor"]
            and request["pre_request_cases"] == 0 and request["actor_id"] == expected["case_actor"]
            and request["case_id"] == detail["id"] and request["path"] == f"/api/cases/weather/{episode_id}/investigations"
            and request["request"]["run_id"] == detail["run_id"] and request["request"]["command_id"] == ordinal
            and receipt["id"] == detail["tasks"][0]["operator_request"]["message_id"]
            and timestamp(receipt["farm_time"]) == timestamp(opened["farm_time"])
            and not other_cases and not any(item["rule"] in ("weather_residual", "alarm", "loss", "unexpected_zero")
                                           for item in detail["evidence"])
        )
        frames = {frame["tick"]: frame for frame in history["frames"]}
        onset_delay = (timestamp(opened["farm_time"]) - timestamp(frames[expected["onset_tick"]]["farm_time"])).total_seconds() / 60
        proof["diagnostic_reads"] = len(frames) == len(history["frames"]) and diagnostic_support(expected, detail, frames, topology)
        record, = detail["recovery"]
        contract, verdict, interpretation = (record[key] for key in ("contract", "verdict", "interpretation"))
        contract_id = contract["id"]
        verdict_id = verdict["id"]
        registered = unique_event(scoped, "case.verification_registered", recovery_contract_id=contract_id,
                                  farm_time=timestamp(contract["registered_at"]))
        started = unique_event(scoped, "case.verification_started", recovery_contract_id=contract_id,
                               farm_time=timestamp(record["window_start"]))
        ready = unique_event(scoped, "case.verification_window_ready", recovery_contract_id=contract_id,
                             recovery_verdict_id=verdict_id, farm_time=timestamp(verdict["verified_at"]))
        first = detail["decisions"][0]
        wait_event = decision_event(detail, scoped, first)
        wait_id = f"{contract_id}:verification_wait"
        proof["bounded_wait"] = (first["chosen"]["kind"] == "wait" and first["authorization"] is None
            and first["next_trigger"]["kind"] == "verification_result" and first["task_id"] == f'{detail["id"]}:decision'
            and timestamp(first["next_trigger"]["due_at_farm"]) == timestamp(record["expires_at"])
            and all((opened, registered, started, wait_event, ready))
            and opened["id"] < registered["id"] < started["id"] < wait_event["id"] < ready["id"])
        proof["trusted_follow_up"] = observed_calculation(expected, detail, record, ready, scoped, history, topology)
        proof["code_gate"] = (case_scope(contract, detail) and verdict["contract_id"] == contract_id
            and verdict_id == f"{contract_id}:verdict" and contract_id == f'{detail["id"]}:recovery:1'
            and record["state"] == verdict["trigger"] == "ready" and verdict["window"]["status"] == expected["expected_gate"]
            and ready is not None and ready["entity_id"] == contract_id
            and validated_task(detail, wait_id, "platform_engineer", "verification_wait"))
        parent = f"{contract_id}:recovery_interpretation"
        task = completed_runtime(detail, parent)
        interpretations = [event for event in scoped if event["kind"] == "case.diagnostic_activity" and task
                           and timestamp(event["wall_time"]) >= timestamp(task["last_outcome"]["recorded_at"])]
        explanation = interpretations[0] if interpretations else None
        proof["platform_interpretation"] = (bool(task and explanation and ready)
            and validated_task(detail, parent, "platform_engineer", "recovery_interpretation", parent=wait_id)
            and interpretation["contract_id"] == contract_id and interpretation["verdict_id"] == verdict_id
            and interpretation["calculation_id"] == verdict["window"]["calculation"]["id"]
            and interpretation["finding"] == expected["expected_interpretation"] and bool(interpretation["evidence_ids"])
            and interpretation["next_test"] is None and ready["id"] < explanation["id"])
        closed = decision_event(detail, scoped, closure)
        proof["manager_closure"] = (detail["stage"] == "resolved" and closure["chosen"]["kind"] == "close"
            and closure["task_id"] == f"{contract_id}:decision" and closure["authorization"] is None
            and closure["next_trigger"]["kind"] == "closed" and verdict_id in closure["evidence_ids"]
            and set(closure["evidence_ids"]) <= {verdict_id, *interpretation["evidence_ids"]}
            and not any(hold["released_at"] is None and "closure" in hold["affects"] for hold in detail["holds"])
            and validated_task(detail, closure["task_id"], "farm_manager", "decision", parent=parent)
            and bool(closed and explanation and closed["id"] > explanation["id"]))
        deadline = timestamp(closure["decided_at_farm"])
        evidence_frames = [frames[tick] for tick in range(expected["onset_tick"], metadata["clock_last_observed_tick"] + 1)
                           if timestamp(frames[tick]["farm_time"]) <= deadline]
        # Authored scope covers all installed inverters. Check intervening observations as well as selected minutes.
        proof["no_contradictory_observations"] = bool(evidence_frames) and not any(
            good(reading, timestamp(frame["farm_time"])) and (
                reading["channel"] == "alarm" and reading["value"] != "None reported"
                or reading["channel"] == "state" and reading["value"] == "Tripped"
            ) for frame in evidence_frames for reading in frame["observations"]
        )
        tasks = {f'{detail["id"]}:diagnostic', first["task_id"], parent, closure["task_id"]}
        traces = {trace_id for trace_id, trace in sdk["traces"].items() if trace["task_id"] in tasks and trace.get("ended_at")}
        proof["sdk_chain"] = (len(traces) == len(tasks) and {sdk["traces"][trace]["task_id"] for trace in traces} == tasks
            and traces <= {span["trace_id"] for span in sdk["spans"].values() if span.get("ended_at")})
        proof["no_unsupported_actions"] = (not work["jobs"] and not work["assignments"] and not metadata["images"]
            and not any(event["kind"] == "case.inspection_changed" for event in run_events)
            and all(not request["image_count"] for task in detail["tasks"]
                    for request in (task.get("runtime_observed") or {}).get("requests", ())))
        optional_check = next((option for option in first["estimate"]["options"] if option["id"] == "sensor_check:WX-01"
                               and option["implemented"] and option["unavailable_reason"] is None), None)
        if optional_check and proof["bounded_wait"] and proof["no_unsupported_actions"]:
            quoted_sensor_cost = optional_check["quote_usd"]
    except (AttributeError, IndexError, KeyError, StopIteration, TypeError, ValueError):
        pass
    return {
        "accepted": all(proof.values()), "proof": proof, "farm_detection_minutes": onset_delay,
        "false_cases": len(other_cases), "observed_case_openings": sum(e["kind"] == "case.opened" for e in run_events),
        "missed_cases": int(not proof["attributed_episode"]), "expected_case_openings": expected["expected_weather_cases"],
        "jobs": len(work["jobs"]), "physical_charges_usd": sum(job["charged_usd"] for job in work["jobs"]),
        "maintenance_recovered_energy_kwh": 0 if not work["jobs"] else None,
        "forecast_optional_sensor_check_cost_difference_usd": quoted_sensor_cost,
        "optional_comparison": "Passive observation versus one simulated WX-01 sensor check at the committed quote",
        "optional_comparison_assumptions": "One check at the decision-time station quote, zero visit charges for waiting. "
                                           "The comparison does not establish that a visit would otherwise have been booked.",
        "avoided_cleaning_cost_usd": None, "comparison": expected["avoided_action_cost_comparison"],
        "comparison_assumptions": expected["avoided_action_cost_assumptions"],
    }


def load_attempt(directory):
    metadata = json.loads((directory / "capture.json").read_bytes())
    if metadata["frozen_sha256"] != FROZEN_SHA256 or digest(FROZEN.read_bytes()) != FROZEN_SHA256:
        raise ValueError("The frozen authored expectations changed.")
    try:
        bound = metadata["source_versions"]
        if bound[FROZEN_SOURCE_PATH] != FROZEN_SHA256 or any(
            digest(git_blob(metadata["source_revision"], path)) != value for path, value in bound.items()
        ):
            raise ValueError("Capture source hash mismatch.")
    except (CalledProcessError, KeyError) as error:
        raise ValueError("Capture source unavailable.") from error
    artifacts = metadata["artifacts_sha256"]
    files = ("trace.json.gz", "sse-events.json", "history.json.gz", "topology.json", "sdk-spans.json")
    result = []
    for name in files:
        if name not in artifacts:
            raise ValueError(f"Original artifact unavailable: {name}")
        raw = (directory / name).read_bytes()
        if digest(raw) != artifacts[name]:
            raise ValueError(f"Original artifact hash mismatch: {name}")
        result.append(json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw))
    ledger, events, history, topology, sdk = result
    return json.loads(FROZEN.read_bytes())["authored"], ledger, events, metadata, history, topology, sdk


def main():
    scores = {}
    for directory in sorted(DESTINATION.glob("live-attempt-*")):
        try:
            scores[directory.name] = score(*load_attempt(directory))
        except (OSError, ValueError) as error:
            scores[directory.name] = {"accepted": False, "unscorable": str(error)}
    (DESTINATION / "scores.v1.json").write_text(json.dumps(scores, indent=2) + "\n")


if __name__ == "__main__":
    main()
