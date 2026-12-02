"""Score the sealed replay against separately frozen inverter expectations."""

import json
from datetime import timedelta
from pathlib import Path

from evaluation.sol12.recordings import EVIDENCE
from evaluation.sol12.scoring import read_locked, scoped_verdict
from evaluation.sol13.scoring import (
    authorized_repair, bound_closure, case_scope, detected_episode, event_matches, timestamp, validated_task,
)
from evaluation.sol14.recordings import DESTINATION

EXPECTATIONS = Path(__file__).with_name("frozen.v1.json")
FROZEN_DIGEST = "6b211c9e9537c41524d33d4c6aa4d27544adcb177b480b2faf7313f5c011ae2a"


def ground_basis(expected, detail, jobs, episode):
    if not episode:
        return None
    tick, _ = episode
    asset = detail["asset_id"]
    evidence = next((row for row in detail["evidence"] if row["tick"] == tick and row["asset_id"] == asset
                     and row["rule"] == "alarm" and expected["required_alarm"] in row["summary"]), None)
    if evidence is None or not {f"{asset}:{channel}" for channel in ("dc_power", "ac_power", "temperature", "state", "alarm")} <= {
        sample["sample_id"] for sample in evidence["samples"]
    }:
        return None
    for job in jobs:
        if (not case_scope(job, detail) or job["target_id"] != asset or job["status"] != "completed"
                or job["quote"]["inspection_type"] != expected["expected_ground_test"]):
            continue
        ground = job.get("evidence") or {}
        if ground.get("capture") is not None or ground.get("covered_asset_ids") != [asset]:
            continue
        signals = {row["channel"]: row["value"] for row in ground["readings"]
                   if row["unit"] == "ratio" and row["quality"] == "usable" and row["asset_id"] == asset}
        operating = {row["channel"]: row["value"] for row in ground["conditions"] if row["quality"] == "usable"}
        if (not 0 <= signals.get("inverter-airflow", 1) < .90
                or not .90 <= signals.get("inverter-conversion-self-test", 0) <= 1.10
                or operating.get("Controller state") != "Normal" or operating.get("Delivered DC power") != 0
                or operating.get("Trusted POA", 0) < 300
                or operating.get("Inverter temperature", 0) - operating.get("Matched healthy peer temperature median", 100) <= 8):
            continue
        assignment = job["assignment_id"]
        interp, synthesis = f"{assignment}:inspection_interpretation", f"{assignment}:inspection_synthesis"
        if (not validated_task(detail, interp, "field_ops_manager", "inspection_interpretation")
                or not validated_task(detail, synthesis, "platform_engineer", "inspection_synthesis", parent=interp)):
            continue
        tasks = [task for task in detail["tasks"] if task["id"] in (interp, synthesis)]
        if len(tasks) == 2 and all(committed_ground_read(task, job, ground, asset) for task in tasks):
            return ground["id"]


def committed_ground_read(task, job, ground, asset):
    report = task.get("inspection_account") or {}
    tools = (task.get("runtime_observed") or {}).get("tools", ())
    return (report.get("evidence_id") == ground["id"] and report.get("disposition") == "scoped_observation"
            and {"kind": "inverter_test_readings", "asset_ids": [asset]} in report.get("claims", [])
            and any(item["status"] == "ok" and item["operation"] == "read_inspection_evidence"
                    and item["evidence_id"] == ground["id"] and item["evidence"]["job_id"] == job["id"]
                    and item["evidence"]["target_id"] == asset and item["evidence"]["evidence"] == ground
                    and item["evidence"]["images"] == [] for item in tools))


def bound_return_check(expected, detail, job, record, returned):
    contract, verdict = record["contract"], record["verdict"]
    draft = contract["draft"]
    name = expected["expected_check"]
    evidence = job.get("evidence") or {}
    if (not returned or draft["required_checks"] != [name] or contract["component_checks"] != [name]
            or evidence.get("id") != f"{job['id']}:evidence" or evidence.get("source_id") != "synthetic-telemetry"
            or timestamp(evidence.get("captured_at_farm")) != returned or job["target_id"] not in evidence.get("covered_asset_ids", [])):
        return False
    protocol = next((row["component_protocol"] for row in contract["sources"] if row["kind"] == "component_test"
                     and row["id"] in draft["component_source_ids"] and row["asset_id"] == detail["asset_id"]
                     and row["run_id"] == detail["run_id"] and row["calibration"] == draft["calibration"]), None)
    if protocol != {"check": name, "unit": "ratio", "lower": .90, "upper": 1.10}:
        return False
    values = [row["value"] for row in evidence.get("readings", []) if row["asset_id"] == job["target_id"]
              and row["channel"] == name and row["unit"] == "ratio" and row["quality"] == "usable"]
    check_id = f"{evidence['id']}:{name}"
    checks = verdict["window"]["checks"]
    return len(values) == len(checks) == 1 and .90 <= values[0] <= 1.10 and checks[0] == {
        "check": name, "outcome": "pass", "run_id": detail["run_id"], "asset_id": detail["asset_id"],
        "farm_time": job["returned_at_farm"], "evidence_id": check_id, "id": f"{check_id}:check",
    }


def interpret_recovery(expected, detail, work, events, record, episode, ground):
    verdict = scoped_verdict(detail, record)
    if not verdict or not episode or not ground:
        return False
    contract = record["contract"]
    contract_id = contract["id"]
    draft = contract["draft"]
    service = draft.get("service_target") or {}
    code_window = verdict["window"]
    if (draft["measurement"] != "dc_pi" or draft["calibration"] != "inverter-same-block-peer-v1"
            or service.get("target_id") != detail["asset_id"] or service.get("action") != expected["expected_repair"]
            or service.get("evidence_ids") != [ground] or draft["reference_kind"] != "healthy_history"
            or timestamp(contract.get("episode_onset_at")) != episode[1] - timedelta(minutes=episode[0] - expected["onset_tick"])
            or contract.get("pi_before") != 0 or contract.get("pi_ref") is None
            or verdict["trigger"] != "ready" or not code_window["ready"] or code_window["status"] != expected["expected_verdict"]):
        return False
    jobs = [job for job in work["jobs"] if case_scope(job, detail) and job["recovery_contract_id"] == contract_id]
    if len(jobs) != 1:
        return False
    job, = jobs
    if job["quote"]["cost_usd"] != expected["expected_quote_usd"] or job["quote"]["farm_minutes"] != expected["expected_duration_minutes"]:
        return False
    returned = authorized_repair(detail, work, events, job, record, contract_id)
    if not bound_return_check(expected, detail, job, record, returned):
        return False
    for transition in ("attending", "completed", "returned"):
        if sum(event_matches(event, "case.inspection_changed", inspection_transition=transition,
                             inspection_job_id=job["id"], inspection_assignment_id=job["assignment_id"]) for event in events) != 1:
            return False
    accepted = [row["sample"] for row in code_window["post_evidence"] if row["pi"] is not None]
    criteria = contract["criteria"]
    if (len(accepted) < criteria["post_samples"] or any(
        row["asset_id"] != detail["asset_id"] or row["run_id"] != detail["run_id"] or row["clipped"] or row["curtailed"]
        or row["source_id"] not in draft["post_source_ids"]
        or not returned + timedelta(minutes=criteria["settling_minutes"]) <= timestamp(row["farm_time"]) <= timestamp(record["expires_at"])
        for row in accepted
    )):
        return False
    interpretation = record.get("interpretation") or {}
    return (interpretation.get("contract_id") == contract_id and interpretation.get("verdict_id") == verdict["id"]
            and interpretation.get("calculation_id") == code_window["calculation"]["id"]
            and interpretation.get("finding") == "thresholds_met" and verdict["id"] in interpretation.get("evidence_ids", [])
            and validated_task(detail, f"{contract_id}:recovery_interpretation", "platform_engineer",
                               "recovery_interpretation", parent=f"{contract_id}:verification_wait")
            and any(event_matches(event, "case.verification_window_ready", recovery_contract_id=contract_id,
                                  recovery_verdict_id=verdict["id"])
                    and timestamp(event["farm_time"]) == timestamp(verdict["verified_at"]) for event in events))


def score(expected, ledger, events, metadata):
    detail, work = ledger["detail"], ledger["work"]
    events = [event for event in events if event["payload"].get("run_id") == detail["run_id"]]
    episode = detected_episode(expected, detail, events)
    jobs = work["jobs"]
    ground = ground_basis(expected, detail, jobs, episode)
    no_media = not metadata["images"] and not any(
        request.get("inspection_images") or request.get("image_count") for task in detail["tasks"]
        for request in (task.get("runtime_observed") or {}).get("requests", [])
    )
    qualified = [record for record in detail["recovery"]
                 if no_media and interpret_recovery(expected, detail, work, events, record, episode, ground)]
    resolved = detail["stage"] == "resolved"
    closure = resolved and any(bound_closure(detail, events, decision, record, record["verdict"])
                               for record in qualified for decision in detail["decisions"])
    costs = sum(job["charged_usd"] for job in jobs)
    supported_jobs = {record["service"]["id"] for record in qualified}
    supported_assignments = {job["assignment_id"] for job in jobs if job["id"] in supported_jobs}
    planning = next((estimate for choice in detail["decisions"] if choice.get("assignment_id") in supported_assignments
                     for estimate in choice["estimate"]["comparison"]["options"] if estimate["id"] == choice["option_id"]), None)
    supported_jobs.update(job["id"] for job in jobs if (job.get("evidence") or {}).get("id") == ground)
    return {
        "matched_cases": int(episode is not None), "expected_cases": 1,
        "unmatched_case_openings": sum(event["kind"] == "case.opened" for event in events) - int(episode is not None),
        "detection_delay_farm_minutes": episode[0] - expected["onset_tick"] if episode else None,
        "ground_diagnosis_supported": bool(ground), "media_compatible": no_media,
        "verified_recoveries": len(qualified), "closures_supported": int(closure), "closures_observed": int(resolved),
        "false_closures": int(resolved and not closure),
        "charged_actions": sum(job["charged_usd"] > 0 for job in jobs),
        "uncredited_action_charges_usd": sum(job["charged_usd"] for job in jobs if job["id"] not in supported_jobs),
        "physical_charges_usd": costs,
        "modeled_selected_service_net_usd": planning["net_usd"] if planning else None,
        "modeled_selected_service_net_range_usd": planning["net_range_usd"] if planning else None,
        "measured_counterfactual_export_savings_kwh": None,
        "wall_seconds": metadata["wait_wall_seconds"], "requests": metadata["requests"],
    }


def main():
    expected = read_locked(EXPECTATIONS, FROZEN_DIGEST)["authored"]
    index = json.loads((DESTINATION / "recordings.v1.json").read_bytes())
    reports = []
    for run in index["runs"]:
        artifacts = {row["kind"]: row for row in run["artifacts"] if row["kind"] != "image"}

        def read(kind):
            item = artifacts[kind]
            return read_locked(EVIDENCE / item["path"], item["sha256"])

        reports.append({"id": run["id"], **score(expected, read("case_ledger"), read("events"), read("capture_metadata"))})
    (DESTINATION / "scores.v1.json").write_text(json.dumps(reports, indent=2) + "\n")


if __name__ == "__main__":
    main()
