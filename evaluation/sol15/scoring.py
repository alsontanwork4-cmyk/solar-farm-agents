"""Score weather abstention from sealed public observations and role receipts."""

import gzip
import json
from datetime import timedelta
from itertools import pairwise
from math import isclose
from pathlib import Path
from statistics import fmean, median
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
ORIGINAL_CAPTURES = {
    "live-attempt-1": ("51a7d5e8493216a1e5be86bf1ba3a0875113fb77", "3d5369a0249e334345776d2e7d1acab84f946ca46abe7addaa6b5b1918d41a10"),
    "live-attempt-2": ("08ae444df8f9873e674cd54358f79d9a89d3df16", "f02e71a0d54e004232f4aa124ceae0e8bbe77c767250cb219249cfa4ad2f3415"),
}
ORIGINAL_SOURCE_FILES = frozenset({
    "backend/agents/farm_manager/soul.md", "backend/agents/platform_engineer/soul.md",
    "backend/agents/platform_engineer/inspection.md", "backend/agents/field_ops_manager/soul.md",
    "backend/agents/field_ops_manager/inspection.md", "backend/playbooks/soiling.md", "backend/playbooks/weather.md",
    "backend/playbooks/coverage.md", "backend/playbooks/inverter.md", "backend/playbooks/string-mppt.md",
    "backend/inspection_jobs_catalog.py", "backend/media/inspection_catalog/manifest.json", "backend/platform_config.py",
    "backend/solar_day.py", "uv.lock", "backend/weather_store.py", "backend/weather_replay.py", "backend/detection_replay.py",
    "backend/replay_fixture.py", "backend/recovery_store.py", "backend/recovery_numerics.py", "backend/recovery_checks.py",
    "backend/recovery_interpretation.py", "backend/manager_store.py", "backend/platform_reads.py", FROZEN_SOURCE_PATH,
    "evaluation/sol15/live_capture.py",
})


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
    expected_export = max(0, sum(row["expected_kw"] for row in blocks) * .98 - 12)
    if (expected_export >= .95 * limit["value"]
            or abs(modeled_export - export["value"]) > .05 * max(modeled_export, export["value"], 100)):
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


def frozen_sources(detail, contract):
    draft = contract["draft"]
    roles = {"reference_source_ids": "healthy_history", "post_source_ids": "follow_up"}
    if (draft["asset_id"] != detail["asset_id"] or draft["reference_kind"] != "healthy_history"
            or draft["regime"] != "normal" or draft["baseline_source_ids"] or draft["component_source_ids"]
            or draft["required_checks"] or draft.get("supersedes_id") or len(contract["sources"]) != len(roles)):
        return False
    sources = {source["id"]: source for source in contract["sources"]}
    for field, kind in roles.items():
        source_id = f'{detail["id"]}:weather:{kind}'
        if draft[field] != [source_id] or sources.get(source_id) != {
            "id": source_id, "run_id": detail["run_id"], "asset_id": draft["asset_id"], "kind": kind,
            "measurement": "weather_consistency", "calibration": draft["calibration"],
            "poa_reference_id": "poa_east", "component_protocol": None,
        }:
            return False
    return True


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
    if (not ready or history["run_id"] != detail["run_id"] or len(frames) != len(history["frames"]) or record["service"] is not None
            or draft["weather_scope"] != expected["affected_blocks"] or draft["calibration"] != expected["calibration"]
            or draft["measurement"] != "weather_consistency" or draft.get("service_target") or not frozen_sources(detail, contract)
            or criteria["version"] != expected["criteria_version"] or criteria["consistency_tolerance"] != tolerance
            or criteria["minimum_poa"] != 300 or criteria["independence_minutes"] != 1
            or criteria["settling_minutes"] != 0 or criteria["expiry_minutes"] != expected["maximum_wait_minutes"]
            or not criteria["maximum_poa_difference"] == draft["max_poa_difference"] == 220 or draft["max_poa"] != 2000
            or contract["effective_sample_recipe"] != "one-per-correlation-group-and-time-bucket-v1"
            or criteria["reference_samples"] != expected["reference_minutes"] or criteria["post_samples"] != expected["follow_up_minutes"]
            or end - start != timedelta(minutes=expected["maximum_wait_minutes"]) or onset > assigned or assigned != start
            or len(ref) < expected["reference_minutes"] or len(post) != expected["follow_up_minutes"]
            or list(contract["component_checks"]) != list(CHECKS) or not window["ready"]
            or any(row["sample"]["weather"]["contradictions"] for row in window["post_evidence"])):
        return False
    committed = {timestamp(event["farm_time"]) for event in events if event["id"] <= ready["id"]
                 and event["kind"] in ("case.verification_evidence", "case.verification_window_ready")
                 and event["entity_id"] == event["payload"].get("recovery_contract_id") == contract["id"]}
    anchor = median(row["sample"]["poa_wm2"] for row in ref)
    if (not close_number(anchor, contract["poa_anchor_wm2"])
            or timestamp(draft["reference_from"]) != onset - timedelta(minutes=16)
            or timestamp(draft["reference_until"]) != onset - timedelta(minutes=1)):
        return False
    for phase, rows, kind in (("reference", ref, "reference"), ("post", post, "post")):
        source_id, = draft[f"{kind}_source_ids"]
        for field in ("id", "farm_time", "correlation_group"):
            if len({row["sample"][field] for row in rows}) != len(rows):
                return False
        for row in rows:
            at = timestamp(row["sample"]["farm_time"])
            poa = row["sample"]["poa_wm2"]
            if (at not in frames or row["phase"] != phase or not matches_sample(row, frames[at], topology, contract, source_id)
                    or not criteria["minimum_poa"] <= poa <= draft["max_poa"] or abs(poa - anchor) > draft["max_poa_difference"]
                    or phase == "post" and (at not in committed or not start < at <= end)
                    or phase == "reference" and not timestamp(draft["reference_from"]) <= at <= timestamp(draft["reference_until"]) < onset):
                return False
    last = max(post, key=lambda row: timestamp(row["sample"]["farm_time"]))["sample"]
    checks = window["checks"]
    if timestamp(last["farm_time"]) != timestamp(ready["farm_time"]) or [row["check"] for row in checks] != list(CHECKS) or any(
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


def committed_decision(detail, events, decision, kind, parent):
    task = completed_runtime(detail, decision["task_id"])
    event = decision_event(detail, events, decision)
    if not task or not event or not validated_task(detail, task["id"], "farm_manager", "decision", parent=parent):
        return None, None
    checkpoint = json.loads(task["checkpoint"])
    estimate = decision["estimate"]
    chosen = decision["chosen"]
    comparisons = [tool["evidence"] for tool in task["runtime_observed"]["tools"]
                   if tool["operation"] == "compare_action_options" and tool["status"] == "ok"
                   and tool["evidence_id"] and tool["evidence"]["id"] == estimate["id"]]
    if len(comparisons) != 1:
        return None, None
    comparison, = comparisons
    if (task["dependency_ids"] != [parent] or task["causation_id"] != parent
            or checkpoint["case_id"] != detail["id"] or checkpoint["run_id"] != detail["run_id"]
            or checkpoint["task_id"] != task["id"] or checkpoint["asset_id"] != detail["asset_id"]
            or estimate.get("case_id", checkpoint["case_id"]) != detail["id"]
            or estimate.get("run_id", checkpoint["run_id"]) != detail["run_id"]
            or not checkpoint["case_revision"] == estimate["case_revision"] == comparison["case_revision"]
            or not timestamp(checkpoint["farm_time"]) == timestamp(estimate["issued_at_farm"])
            == timestamp(comparison["issued_at_farm"]) == timestamp(decision["decided_at_farm"])
            or decision["id"] != f'{task["id"]}:result' or decision["estimate_id"] != estimate["id"]
            or decision["option_id"] != kind or chosen["id"] != kind or chosen["kind"] != kind
            or chosen not in estimate["options"] or not set(decision["evidence_ids"]) <= set(estimate["evidence_ids"])
            or estimate["evidence_ids"] != comparison["evidence_ids"] or event["entity_id"] != detail["id"]):
        return None, None
    return event, comparison


def supported_interpretation(verdict, interpretation):
    window = verdict["window"]
    post = window["post_evidence"]
    qualified = [row for row in post if row["pi"] is not None]
    ids = [verdict["id"], window["calculation"]["id"], *(row["evidence_id"] for row in window["checks"]),
           *(row["sample"]["id"] for row in qualified[:3]), *(row["sample"]["id"] for row in post if row["pi"] is None)]
    supported = set(tuple(dict.fromkeys(ids))[:18])
    submitted = interpretation["evidence_ids"]
    return bool(submitted) and len(submitted) == len(set(submitted)) and set(submitted) <= supported


def ordered_events(*events):
    return all(first["id"] < second["id"] and timestamp(first["wall_time"]) <= timestamp(second["wall_time"])
               for first, second in pairwise(events))


def valid_sdk_chain(detail, sdk, stages):
    by_task = {trace["task_id"]: (identity, trace) for identity, trace in sdk["traces"].items()}
    if len(by_task) != len(sdk["traces"]) or set(by_task) != {task_id for task_id, _ in stages}:
        return False
    last_end = None
    for task_id, predecessor in stages:
        task = completed_runtime(detail, task_id)
        identity, trace = by_task[task_id]
        start, end = timestamp(trace["started_at"]), timestamp(trace["ended_at"])
        if (not task or not predecessor or not start or not end
                or not max(timestamp(task["created_at"]), predecessor) <= start < end
                <= timestamp(task["last_outcome"]["recorded_at"]) or (last_end and start < last_end)):
            return False
        spans = {key: span for key, span in sdk["spans"].items() if span["trace_id"] == identity}
        responses = [span for span in spans.values() if span["type"] == "response"]
        roots = [span for span in spans.values() if span["parent_id"] is None]
        requests = task["runtime_observed"]["requests"]
        if (len(roots) != 1 or roots[0]["type"] != "task" or len(responses) != len(requests)
                or any(row["http_status"] != 200 or row["response_status"] != "completed" or not row["response_id"] for row in requests)):
            return False
        for span in spans.values():
            lower, upper = timestamp(span["started_at"]), timestamp(span["ended_at"])
            if span["has_error"] or not start <= lower <= upper <= end:
                return False
            if span["parent_id"] is not None:
                ancestor = spans.get(span["parent_id"])
                if not ancestor or not timestamp(ancestor["started_at"]) <= lower <= upper <= timestamp(ancestor["ended_at"]):
                    return False
        last_end = end
    return True


def no_contradictory_history(detail, contract, closure, frames, topology, last_tick):
    scope = contract["draft"]["weather_scope"]
    onset, closed = timestamp(contract["episode_onset_at"]), timestamp(closure["decided_at_farm"])
    end = detail["onset_tick"] + int((closed - onset) / timedelta(minutes=1))
    inverters = {asset["id"] for item in topology if item["asset"]["id"] in scope for asset in item["children"]
                 if asset["kind"] == "inverter"}
    covered = {detail["asset_id"], "GRID-01", "WX-01", "CTRL-01", *scope, *inverters}
    contrary_rules = {"weather_residual", "alarm", "loss", "unexpected_zero", "meter_discrepancy",
                      "reference_disagreement", "reference_inconclusive", "stale", "missing"}
    if any(evidence["rule"] in contrary_rules and onset <= timestamp(evidence["farm_time"]) <= closed
           and (evidence["asset_id"] in covered or any(evidence["asset_id"].startswith(f"{asset}-") for asset in inverters))
           for evidence in detail["evidence"]):
        return False
    return (detail["onset_tick"] <= end <= last_tick
            and all(raw_minute(frames[tick], topology, scope) for tick in range(detail["onset_tick"], end + 1)))


def abstention_accounts(detail, work, events, metadata):
    caps = (metadata["original_case_physical_allowance_usd"], metadata["original_replay_physical_allowance_usd"])
    if (work["jobs"] or work["assignments"] or metadata["images"]
            or work["incurred_case_usd"] != 0 or work["reserved_case_usd"] != 0
            or (work["case_cap_usd"], work["replay_cap_usd"]) != caps or detail["physical_cap_usd"] != caps[0]
            or (work["remaining_case_usd"], work["remaining_replay_usd"]) != caps
            or any(row["scheduled_job_id"] for row in work["calendar"]) or any(
                event["kind"] in ("case.inspection_changed", "field_ops.run") or any(
                    event["payload"].get(field) is not None
                    for field in ("inspection_job_id", "inspection_assignment_id", "inspection_transition")
                ) for event in events
            ) or any(task["kind"].startswith("inspection_") or any(
                request["image_count"] for request in (task.get("runtime_observed") or {}).get("requests", ())
            ) for task in detail["tasks"])):
        return False
    return all(decision["assignment_id"] is None and decision["authorization"] is None
               and decision["estimate"]["comparison"]["incurred_usd"] == 0
               and (decision["estimate"]["original_simulated_case_cap_usd"],
                    decision["estimate"]["original_simulated_replay_cap_usd"]) == caps
               and (decision["estimate"]["remaining_simulated_case_usd"],
                    decision["estimate"]["remaining_simulated_workspace_usd"]) == caps
               for decision in detail["decisions"])


def reconciled_case_charges(work):
    charged = sum(job["charged_usd"] for job in work["jobs"])
    return charged if (charged == work["incurred_case_usd"] and work["remaining_case_usd"]
                       == work["case_cap_usd"] - charged - work["reserved_case_usd"]) else None


def optional_sensor_difference(wait, tool, work):
    if tool is None:
        return None
    estimate = wait["estimate"]
    option_id = "sensor_check:WX-01"
    option, = [item for item in estimate["options"] if item["id"] == option_id]
    issued, = [item for item in tool["options"] if item["id"] == option_id]
    quote, = [row["quote"] for row in work["options"] if row["target_id"] == "WX-01"
              and row["quote"]["inspection_type"] == "sensor_check"]
    action, = [row for row in estimate["action_inputs"] if row["id"] == option_id]
    if (quote["id"] != "sensor_check:quote:v1" or quote["version"] != 1 or quote["farm_minutes"] != 30
            or quote["resource"] != "crew" or quote["isolation"] or quote["cost_usd"] != 80
            or quote["target_unit"] != "One weather station or reference"
            or any((item["target_id"], item["action"], item["kind"], item["quote_usd"], item["quote_version"], item["duration_minutes"])
                   != ("WX-01", "sensor_check", "inspection", quote["cost_usd"], quote["version"], quote["farm_minutes"])
                   or not item["implemented"] or item.get("unavailable_reason") for item in (option, issued))
            or action["kind"] != "inspection" or action["intervention_usd"] != quote["cost_usd"]
            or action["work_hours"] != quote["farm_minutes"] / 60
            or any(action[key] != 0 for key in ("setup_usd", "travel_usd", "benefit_hours", "downtime_hours"))
            or any(row["id"] == "wait" for row in estimate["action_inputs"]) or tool["comparison"]["incurred_usd"] != 0):
        return None
    for view in (tool, estimate):
        for identity, value in (("wait", 0), (option_id, quote["cost_usd"])):
            result, = [row for row in view["comparison"]["options"] if row["id"] == identity]
            if (result["future_cost_usd"] != value or result["recoverable_export_kwh"] != 0 or result["net_usd"] != -value
                    or result["net_range_usd"] != [-value, -value] or result.get("physical_recovery_kwh", 0) != 0):
                return None
    return quote["cost_usd"]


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
    work_reconciled = False
    try:
        opened = unique_event(scoped, "case.opened")
        first, closure = detail["decisions"]
        work_reconciled = abstention_accounts(detail, work, run_events, metadata)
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
            and opened["entity_id"] == detail["id"] and opened["payload"]["causation_id"] == detail["causation_id"]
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
        diagnostic_id = f'{detail["id"]}:diagnostic'
        wait_event, wait_tool = committed_decision(detail, scoped, first, "wait", diagnostic_id)
        wait_id = f"{contract_id}:verification_wait"
        proof["bounded_wait"] = (first["authorization"] is None and first["assignment_id"] is None
            and first["next_trigger"]["kind"] == "verification_result" and first["task_id"] == f'{detail["id"]}:decision'
            and timestamp(first["next_trigger"]["due_at_farm"]) == timestamp(record["expires_at"])
            and timestamp(first["decided_at_farm"]) == timestamp(record["window_start"])
            and all((opened, registered, started, wait_event, ready))
            and ordered_events(opened, registered, started, wait_event, ready))
        proof["trusted_follow_up"] = observed_calculation(expected, detail, record, ready, scoped, history, topology)
        wait_task = next(task for task in detail["tasks"] if task["id"] == wait_id)
        proof["code_gate"] = (case_scope(contract, detail) and verdict["contract_id"] == contract_id
            and verdict_id == f"{contract_id}:verdict" and contract_id == f'{detail["id"]}:recovery:1'
            and contract["version"] == 1 and contract["registered_by"] == "trusted_adapter" and contract["registration_task_id"] is None
            and timestamp(contract["episode_onset_at"]) == timestamp(frames[expected["onset_tick"]]["farm_time"])
            and record["state"] == verdict["trigger"] == "ready" and verdict["window"]["status"] == expected["expected_gate"]
            and all(event and event["entity_id"] == event["payload"]["causation_id"] == contract_id
                    for event in (registered, started, ready))
            and validated_task(detail, wait_id, "platform_engineer", "verification_wait")
            and wait_task["parent_id"] is None and not wait_task["dependency_ids"] and wait_task["causation_id"] == contract_id
            and timestamp(registered["wall_time"]) <= timestamp(wait_task["created_at"]) <= timestamp(started["wall_time"])
            and timestamp(started["wall_time"]) < timestamp(wait_task["last_outcome"]["recorded_at"]) <= timestamp(ready["wall_time"]))
        parent = f"{contract_id}:recovery_interpretation"
        task = completed_runtime(detail, parent)
        interpretations = [event for event in scoped if event["kind"] == "case.diagnostic_activity" and task
                           and event["entity_id"] == detail["id"]
                           and timestamp(event["farm_time"]) == timestamp(verdict["verified_at"])
                           and timestamp(event["wall_time"]) >= timestamp(task["last_outcome"]["recorded_at"])]
        explanation = interpretations[0] if interpretations else None
        proof["platform_interpretation"] = (bool(task and explanation and ready)
            and validated_task(detail, parent, "platform_engineer", "recovery_interpretation", parent=wait_id)
            and task["dependency_ids"] == [wait_id] and task["causation_id"] == wait_id
            and interpretation["contract_id"] == contract_id and interpretation["verdict_id"] == verdict_id
            and interpretation["calculation_id"] == verdict["window"]["calculation"]["id"]
            and interpretation["finding"] == expected["expected_interpretation"] and supported_interpretation(verdict, interpretation)
            and interpretation["next_test"] is None and ordered_events(ready, explanation))
        closed, _ = committed_decision(detail, scoped, closure, "close", parent)
        proof["manager_closure"] = (detail["stage"] == "resolved" and closure["chosen"]["kind"] == "close"
            and closure["task_id"] == f"{contract_id}:decision" and closure["authorization"] is None
            and closure["assignment_id"] is None and proof["platform_interpretation"]
            and closure["next_trigger"]["kind"] == "closed" and verdict_id in closure["evidence_ids"]
            and set(closure["evidence_ids"]) <= {verdict_id, *interpretation["evidence_ids"]}
            and not any(hold["released_at"] is None and "closure" in hold["affects"] for hold in detail["holds"])
            and bool(closed and explanation and ordered_events(explanation, closed)))
        proof["no_contradictory_observations"] = (not verdict["window"].get("weather_counterevidence")
            and no_contradictory_history(detail, contract, closure, frames, topology, metadata["clock_last_observed_tick"]))
        diagnostic = completed_runtime(detail, diagnostic_id)
        proof["sdk_chain"] = bool(ready and explanation and diagnostic) and valid_sdk_chain(detail, sdk, (
            (diagnostic_id, timestamp(opened["wall_time"])),
            (first["task_id"], timestamp(diagnostic["last_outcome"]["recorded_at"])),
            (parent, timestamp(ready["wall_time"])),
            (closure["task_id"], timestamp(explanation["wall_time"])),
        ))
        if work_reconciled and proof["bounded_wait"]:
            quoted_sensor_cost = optional_sensor_difference(first, wait_tool, work)
            proof["no_unsupported_actions"] = quoted_sensor_cost is not None
    except (AttributeError, IndexError, KeyError, StopIteration, TypeError, ValueError):
        pass
    return {
        "accepted": all(proof.values()), "proof": proof, "farm_detection_minutes": onset_delay,
        "false_cases": len(other_cases), "observed_case_openings": sum(e["kind"] == "case.opened" for e in run_events),
        "missed_cases": int(not proof["attributed_episode"]), "expected_case_openings": expected["expected_weather_cases"],
        "jobs": len(work["jobs"]), "physical_charges_usd": reconciled_case_charges(work),
        "maintenance_recovered_energy_kwh": 0 if work_reconciled else None,
        "forecast_optional_sensor_check_cost_difference_usd": quoted_sensor_cost,
        "optional_comparison": "Passive observation versus one simulated WX-01 sensor check at the committed quote",
        "optional_comparison_assumptions": "One check at the decision-time station quote, zero visit charges for waiting. "
                                           "The comparison does not establish that a visit would otherwise have been booked.",
        "avoided_cleaning_cost_usd": None, "comparison": expected["avoided_action_cost_comparison"],
        "comparison_assumptions": expected["avoided_action_cost_assumptions"],
    }


def load_attempt(directory):
    raw_metadata = (directory / "capture.json").read_bytes()
    seal = ORIGINAL_CAPTURES.get(directory.name)
    if not seal or digest(raw_metadata) != seal[1]:
        raise ValueError("Original capture metadata integrity check failed.")
    metadata = json.loads(raw_metadata)
    bound = metadata.get("source_versions", {})
    if metadata.get("source_revision") != seal[0] or set(bound) != ORIGINAL_SOURCE_FILES:
        raise ValueError("Original capture source integrity check failed.")
    if metadata["frozen_sha256"] != FROZEN_SHA256 or digest(FROZEN.read_bytes()) != FROZEN_SHA256:
        raise ValueError("The frozen authored expectations changed.")
    try:
        if bound[FROZEN_SOURCE_PATH] != FROZEN_SHA256 or any(
            digest(git_blob(seal[0], path)) != value for path, value in bound.items()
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
