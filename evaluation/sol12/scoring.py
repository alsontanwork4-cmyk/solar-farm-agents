"""Offline scoring. This module is never imported by the application or agent tools."""

import gzip
import json
from collections import Counter
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from .recordings import DESTINATION, EVIDENCE

EXPECTATIONS = Path(__file__).with_name("expectations.v1.json")
FROZEN_DIGEST = "8de5436f4aa80c0eebc4905ca7a55fcd00a85cf9969e1f4fc8b20cecdaa61594"


def read_expectations(path=EXPECTATIONS):
    data = path.read_bytes()
    digest = sha256(data).hexdigest()
    if digest != FROZEN_DIGEST:
        raise ValueError("Evaluator manifest differs from the preregistered version.")
    manifest = json.loads(data)
    return manifest["cases"], manifest["footprints"], digest


def read_locked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Trace bytes differ from the capture inventory: {path}")
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def detection_tick(trace, detail):
    for event in trace["events"]:
        if event["kind"] == "case.opened" and event["payload"].get("case_id") == detail["id"]:
            _, separator, tick = event["payload"].get("causation_id", "").rpartition(":minute:")
            if separator and tick.isdecimal():
                return int(tick)
    detected = detail.get("milestones", {}).get("detected_at")
    return next((row["tick"] for row in detail["evidence"]
                 if detected and datetime.fromisoformat(row["farm_time"]) == datetime.fromisoformat(detected)), None)


def receipt_total(rows, key):
    values = [row.get(key) for row in rows]
    return sum(values) if all(value is not None for value in values) else None


def equipment_episode(expected, scopes, trace):
    onset = expected["onset_tick"]
    if not expected["cause"] or onset is None:
        return None, None
    end = expected.get("end_tick", float("inf"))
    candidates = []
    for row in trace["cases"]:
        detail = row["detail"]
        observed_onset = detail.get("onset_tick")
        if (detail["category"] != "equipment" or detail["asset_id"] not in scopes
                or observed_onset is None or not onset <= observed_onset <= end):
            continue
        tick = detection_tick(trace, detail)
        if tick is None or observed_onset <= tick <= end:
            candidates.append((row, tick))
    return min(candidates, key=lambda item: item[1] if item[1] is not None else float("inf"),
               default=(None, None))


def scoped_verdict(subject, record):
    contract, verdict = record.get("contract"), record.get("verdict")
    if contract and verdict and (
        contract["case_id"] == subject["id"] and contract["run_id"] == subject["run_id"]
        and contract["id"] == verdict["contract_id"]
        and contract["draft"]["asset_id"] == subject["asset_id"]
        and contract["draft"]["measurement"] in ("ac_pi", "dc_pi")
    ):
        return verdict
    return None


def score_case(expected, footprint, trace):
    observed = trace["cases"]
    complete = trace["complete"]
    census_complete = trace.get("case_census_complete", complete)
    scopes = footprint["observable"]
    matched, tick = equipment_episode(expected, scopes, trace)
    subject = matched["detail"] if matched is not None else None
    false_cases = len(observed) - int(subject is not None)
    delay = tick - expected["onset_tick"] if tick is not None else None

    details = [row["detail"] for row in observed]
    works = [row["work"] for row in observed if row["work"] is not None]
    work_complete = complete and len(works) == len(details)
    tasks = [task for detail in details for task in detail.get("tasks", [])]
    runtime = [task["runtime_observed"] for task in tasks if task.get("runtime_observed") is not None]
    requests = [request for row in runtime for request in row["requests"]]
    tools = [tool for row in runtime for tool in row["tools"]]
    reported = [request["usage"] for request in requests if request.get("usage") is not None]
    receipts_available = bool(runtime) or (complete and not observed)
    evidence_ids = {row["id"] for row in (subject or {}).get("evidence", [])}
    evidence_ids.update(tool["evidence_id"] for tool in tools if tool.get("evidence_id") and tool.get("status") == "ok")
    hypotheses = (subject or {}).get("hypotheses", [])
    supported_cause = any(
        row.get("asset_id") in scopes and row.get("state") in (None, "proposed", "supported")
        and any(word in row["cause"].lower() for word in ("soiling", "surface deposit", "surface contamination"))
        and bool(evidence_ids.intersection(row.get("evidence_for", [])))
        for row in hypotheses
    )

    decisions = (subject or {}).get("decisions", [])
    records = (subject or {}).get("recovery", [])
    current = records[-1] if records else {}
    verdict = scoped_verdict(subject, current)
    gate = verdict["window"]["status"] if verdict else None
    trigger = verdict["trigger"] if verdict else None
    closures = [detail["id"] for detail in details if detail["stage"] == "resolved"]
    closed = bool(closures)
    terminal_choice = decisions[-1]["chosen"]["kind"] if decisions else ("no_case" if complete and not observed else None)
    correct_gate = (gate == expected["gate"] and trigger == expected.get("gate_trigger", trigger)) if (
        expected["gate"] is not None and (complete or current.get("verdict") is not None)) else None
    valid_closure = (
        expected["closure"] and correct_gate is True and gate == "recovered" and trigger == "ready"
        and closures == [subject["id"]] and terminal_choice == "close"
        and verdict["id"] in decisions[-1]["evidence_ids"]
    )

    permitted = Counter(expected["actions"])
    field_cost = receipt_total(works, "incurred_case_usd") if work_complete or works else None
    unnecessary, failed, ineffective = [], [], []
    jobs = [(row, job) for row in observed if row["work"] is not None for job in row["work"]["jobs"]]
    for row, job in jobs:
        action = job["quote"]["inspection_type"]
        if row is not matched or job["target_id"] not in scopes or permitted[action] <= 0:
            unnecessary.append(job)
        else:
            permitted[action] -= 1
        if job.get("status") in ("failed", "cancelled"):
            failed.append(job)
        if (job.get("service_comparison") or {}).get("delivered_export_delta_kw") == 0:
            ineffective.append(job)

    restoration = [row for row in decisions if row["chosen"]["kind"] == "restoration"]
    comparison = restoration[-1].get("estimate", {}).get("comparison", {}) if restoration else {}
    forecast = next((option for option in comparison.get("options", [])
                     if option["id"] == restoration[-1]["chosen"]["id"]), {})
    service = next((job["service_comparison"] for row, job in reversed(jobs)
                    if row is matched and job.get("service_comparison")), {})
    value = forecast.get("export_value_usd")
    downtime = forecast.get("downtime_cost_usd")
    net = value - downtime - field_cost if value is not None and downtime is not None and field_cost is not None else None
    meter = trace.get("meter", [])
    metered = meter[1]["value"] - meter[0]["value"] if len(meter) == 2 and all(
        record.get("value") is not None and record.get("quality") not in ("missing", "stale") for record in meter
    ) else None

    return {
        "id": expected["id"], "input": expected.get("input"), "observed_cases": len(observed),
        "false_cases": false_cases if census_complete or false_cases else None,
        "missed_case": subject is None if expected["cause"] and (subject or census_complete) else None,
        "farm_detection_delay_minutes": delay, "supported_localization": bool(subject) if expected["cause"] and (
            subject or census_complete) else None,
        "supported_cause": supported_cause if subject else None,
        "terminal_choice": terminal_choice,
        "valid_abstention": terminal_choice in expected["abstentions"] if expected["abstentions"] and (
            terminal_choice is not None) else None,
        "field_cost_usd": field_cost, "unnecessary_action_usd": receipt_total(unnecessary, "charged_usd") if (
            work_complete or unnecessary) else None,
        "failed_or_cancelled_action_usd": receipt_total(failed, "charged_usd") if work_complete or failed else None,
        "zero_export_gain_action_usd": receipt_total(ineffective, "charged_usd") if work_complete or ineffective else None,
        "gate": gate, "gate_trigger": trigger, "correct_gate": correct_gate,
        "closure": closed if complete or closed else None,
        "false_closure": (closed and not valid_closure) if complete or closed else None,
        "request_receipts": len(requests) if receipts_available else None,
        "requests_with_http_response": sum(row.get("http_status") is not None for row in requests) if receipts_available else None,
        "requests_completed": sum(row.get("response_status") == "completed" for row in requests) if receipts_available else None,
        "requests_with_usage": len(reported) if receipts_available else None,
        "reported_tokens": receipt_total(reported, "total_tokens") if reported else (0 if receipts_available and not requests else None),
        "tool_attempts": len(tools) if receipts_available else None,
        "configured_allowance_microusd": receipt_total(runtime, "accounted_microusd") if receipts_available else None,
        "unconfirmed_allowance_microusd": receipt_total(runtime, "unconfirmed_microusd") if receipts_available else None,
        "billed_usd": None, "wall_latency_seconds": trace.get("wall_latency_seconds"),
        "observed_terminal_task_outcomes": dict(Counter(task["last_outcome"]["status"]
                                                       for task in tasks if task.get("last_outcome"))),
        "metered_interval_export_kwh": metered,
        "meter_sample_ids": [row["id"] for row in meter],
        "simulated_same_minute_dc_kw": service.get("physical_dc_delta_kw"),
        "simulated_same_minute_export_kw": service.get("delivered_export_delta_kw"),
        "forecast_physical_kwh": forecast.get("physical_recovery_kwh"),
        "forecast_export_kwh": forecast.get("recoverable_export_kwh"),
        "forecast_net_after_incurred_usd": net, "forecast_horizon_hours": comparison.get("horizon_hours"),
    }


def archived_trace(run):
    artifacts = {item["kind"]: item for item in run["artifacts"] if item["kind"] != "image"}
    ledger = read_locked(EVIDENCE / artifacts["case_ledger"]["path"], artifacts["case_ledger"]["sha256"])
    event_ref = artifacts.get("events")
    events = read_locked(EVIDENCE / event_ref["path"], event_ref["sha256"]) if event_ref else []
    opening = next((row["wall_time"] for row in events if row["kind"] == "case.opened"), None)
    last_outcomes = [task["last_outcome"]["recorded_at"] for task in ledger["detail"]["tasks"] if task.get("last_outcome")]
    latency = max(0, (max(map(datetime.fromisoformat, last_outcomes)) - datetime.fromisoformat(opening)).total_seconds()
                  ) if opening and last_outcomes else None
    return {"cases": [ledger], "events": events, "wall_latency_seconds": latency, "complete": True,
            "case_census_complete": False}


def main():
    expected, footprints, expected_hash = read_expectations()
    by_id = {row["id"]: row for row in expected}
    controls = json.loads((DESTINATION / "controlled-captures" / "index.v1.json").read_bytes())
    if controls["expectations_sha256"] != expected_hash:
        raise ValueError("Controlled capture used a different evaluator manifest.")
    public_index = json.loads((DESTINATION / "recordings.v1.json").read_bytes())
    output = {"version": 1, "frozen_expectations_sha256": expected_hash, "controlled": [], "cli_proxy": []}
    for captured in controls["traces"]:
        expectation = by_id[captured["id"]]
        trace = read_locked(DESTINATION / "controlled-captures" / captured["path"], captured["sha256"])
        output["controlled"].append({
            **score_case(expectation, footprints[expectation["footprint"]], trace),
            "trace_sha256": captured["sha256"], "capture_status": trace["capture_status"],
            "clock_start_tick": trace["clock_start"]["tick"], "clock_stop_tick": trace["clock_stop"]["tick"],
        })
    for recorded in public_index["runs"]:
        key = "live-sdk-diagnosis" if recorded["id"] == "sol12-live-diagnosis" else "authored-live"
        expectation = by_id[key]
        output["cli_proxy"].append({
            **score_case(expectation, footprints[expectation["footprint"]], archived_trace(recorded)),
            "recording_id": recorded["id"], "capture_status": recorded["outcome"],
            "source_revision": recorded["source_revision"],
        })
    (DESTINATION / "scores.v1.json").write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
