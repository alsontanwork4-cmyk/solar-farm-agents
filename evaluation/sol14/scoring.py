"""Score the sealed replay against separately frozen inverter expectations."""

import json
from datetime import timedelta
from pathlib import Path

from backend.recovery_contracts import RecoveryCheck, RecoveryContract, SampleEligibility
from backend.recovery_numerics import SupportedCheck, assess_qualified_window, post_eligibility
from evaluation.sol12.recordings import EVIDENCE
from evaluation.sol12.scoring import read_locked, scoped_verdict
from evaluation.sol13.scoring import (
    authorized_repair, bound_closure, case_scope, detected_episode, event_matches, timestamp, validated_task,
)
from evaluation.sol14.recordings import DESTINATION

EXPECTATIONS = Path(__file__).with_name("frozen.v1.json")
FROZEN_DIGEST = "6b211c9e9537c41524d33d4c6aa4d27544adcb177b480b2faf7313f5c011ae2a"


def unique_event(events, kind, *, farm_time=None, **fields):
    matches = [event for event in events if event_matches(event, kind, **fields)
               and (farm_time is None or timestamp(event["farm_time"]) == farm_time)]
    return matches[0] if len(matches) == 1 else None


def completed_runtime(detail, task_id):
    task = next((row for row in detail["tasks"] if row["id"] == task_id and case_scope(row, detail)), None)
    requests = ((task or {}).get("runtime_observed") or {}).get("requests", [])
    if not requests:
        return None
    last = requests[-1]
    if last.get("response_status") != "completed" or last.get("http_status") != 200 or not last.get("response_id"):
        return None
    return task


def decision_event(detail, events, decision):
    if decision["author_id"] != "farm_manager" or not validated_task(detail, decision["task_id"], "farm_manager", "decision"):
        return None
    task = completed_runtime(detail, decision["task_id"])
    if not task:
        return None
    event = unique_event(events, "case.manager_decision", farm_time=timestamp(decision["decided_at_farm"]),
                         manager_task_id=task["id"], manager_decision_id=decision["id"])
    settled = timestamp(task["last_outcome"]["recorded_at"])
    return event if event and settled <= timestamp(event["wall_time"]) else None


def job_transition(events, job, transition, farm_field):
    return unique_event(events, "case.inspection_changed", farm_time=timestamp(job[farm_field]),
                        inspection_job_id=job["id"], inspection_assignment_id=job["assignment_id"],
                        inspection_transition=transition)


def authorized_ground(detail, work, events, job):
    grants = [row for row in work["assignments"] if row["id"] == job["assignment_id"] and case_scope(row, detail)]
    decisions = [row for row in detail["decisions"] if row.get("assignment_id") == job["assignment_id"]]
    if len(grants) != 1 or len(decisions) != 1:
        return False
    grant, = grants
    decision, = decisions
    auth = decision.get("authorization") or {}
    chosen = decision["chosen"]
    quote = job["quote"]
    exact = (job["target_id"], quote["inspection_type"], quote["version"], quote["cost_usd"])
    if (grant["origin"] != "farm_manager" or grant["authorized_by"] != "farm_manager"
            or grant["target_ids"] != [exact[0]] or grant["allowed_types"] != [exact[1]]
            or (grant["quote_version"], grant["cost_cap_usd"]) != exact[2:]
            or (auth.get("target_id"), chosen.get("action"), auth.get("quote_version"), auth.get("cost_cap_usd")) != exact
            or tuple(chosen.get(key) for key in ("target_id", "action", "quote_version", "quote_usd")) != exact
            or chosen["kind"] != "inspection" or auth.get("recovery_contract_id") is not None
            or grant["recovery_contract_id"] is not None
            or job["quantity"] != 1 or auth["quantity"] != 1 or grant["quantity_cap"] != 1
            or job["charged_usd"] != quote["cost_usd"] or job["reserved_usd"] != 0):
        return False
    started, finished = (timestamp(job[key]) for key in ("attended_at_farm", "completed_at_farm"))
    if (finished - started != timedelta(minutes=quote["farm_minutes"])
            or timestamp(grant["expires_at_farm"]) < finished):
        return False
    ordered = (decision_event(detail, events, decision), job_transition(events, job, "attending", "attended_at_farm"),
               job_transition(events, job, "completed", "completed_at_farm"))
    return all(ordered) and ordered[0]["id"] < ordered[1]["id"] < ordered[2]["id"]


def registered_values(detail, record):
    contract = record["contract"]
    task_id = contract["registration_task_id"]
    if not validated_task(detail, task_id, "platform_engineer", "inspection_synthesis"):
        return False
    task = completed_runtime(detail, task_id)
    if not task:
        return False
    tools = [tool for tool in task["runtime_observed"]["tools"] if tool["status"] == "ok"]
    return (any(tool["operation"] == "get_recovery_inputs" and contract["draft"] in tool["evidence"]["drafts"]
                for tool in tools)
            and any(tool["operation"] == "register_recovery_contract" and tool["evidence_id"] == contract["id"]
                    and all(tool["evidence"].get(key) == contract.get(key) for key in ("version", "pi_ref", "pi_before"))
                    and tool["evidence"]["asset_id"] == contract["draft"]["asset_id"] for tool in tools))


def verified_calculation(detail, record, events, history, verdict_event, returned):
    contract = RecoveryContract.model_validate(record["contract"])
    window = record["verdict"]["window"]
    recorded = [SampleEligibility.model_validate(row) for row in window["post_evidence"]]
    selected = [row for row in recorded if row.pi is not None]
    frames = {timestamp(frame["farm_time"]): frame for frame in history["frames"]}
    committed = {timestamp(event["farm_time"]) for event in events if event["id"] <= verdict_event["id"]
                 and event["kind"] in ("case.verification_evidence", "case.verification_window_ready")
                 and event["payload"].get("recovery_contract_id") == contract.id}
    if history["run_id"] != detail["run_id"] or len(selected) != contract.criteria.post_samples:
        return False
    for key in ("id", "farm_time", "correlation_group"):
        if len({getattr(row.sample, key) for row in selected}) != len(selected):
            return False
    for row in selected:
        sample = row.sample
        frame = frames.get(sample.farm_time)
        if (not frame or sample.farm_time not in committed or sample.asset_id != detail["asset_id"]
                or sample.id != f'{sample.source_id}:{frame["tick"]}'
                or sample.correlation_group != f'minute:{frame["tick"]}'
                or sample.clipped or sample.curtailed):
            return False
        raw = {reading["id"]: reading for reading in frame["observations"]}
        origin = sample.poa_origin
        if not origin:
            return False
        for sample_id, value in ((f"{sample.asset_id}:dc_power", sample.measured), (origin.observation_id, sample.poa_wm2)):
            reading = raw.get(sample_id) or {}
            if (reading.get("quality") != "good" or reading.get("value") != value
                    or timestamp(reading.get("observed_at_farm")) != sample.farm_time):
                return False
    qualified = post_eligibility(contract, returned, tuple(row.sample for row in recorded))
    if [row for row in qualified if row.pi is not None] != selected:
        return False
    checks = tuple(SupportedCheck(RecoveryCheck.model_validate(check)) for check in window["checks"])
    calculated = assess_qualified_window(contract, returned, qualified, checks, serviced_asset=detail["asset_id"])
    return calculated.ready and calculated.status == window["status"] and calculated.calculation.model_dump() == window["calculation"]


def interpretation_event(detail, events, contract_id, verdict_event):
    task_id = f"{contract_id}:recovery_interpretation"
    if not validated_task(detail, task_id, "platform_engineer", "recovery_interpretation", parent=f"{contract_id}:verification_wait"):
        return None
    task = completed_runtime(detail, task_id)
    if not task:
        return None
    settled = timestamp(task["last_outcome"]["recorded_at"])
    if settled < timestamp(verdict_event["wall_time"]):
        return None
    return next((event for event in events if event["id"] > verdict_event["id"]
                 and event["kind"] == "case.diagnostic_activity"
                 and timestamp(event["wall_time"]) >= settled), None)


def ground_basis(expected, detail, work, events, episode):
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
    for job in work["jobs"]:
        if (not case_scope(job, detail) or job["target_id"] != asset or job["status"] != "completed"
                or job["quote"]["inspection_type"] != expected["expected_ground_test"]):
            continue
        ground = job.get("evidence") or {}
        if (ground.get("capture") is not None or ground.get("covered_asset_ids") != [asset]
                or not authorized_ground(detail, work, events, job)):
            continue
        signals = {row["channel"]: row["value"] for row in ground["readings"]
                   if row["unit"] == "ratio" and row["quality"] == "usable" and row["asset_id"] == asset}
        operating = {row["channel"]: row["value"] for row in ground["conditions"] if row["quality"] == "usable"}
        if (not 0 <= signals.get("inverter-airflow", 1) < .90
                or not .90 <= signals.get("inverter-conversion-self-test", 0) <= 1.10
                or operating.get("Controller state") != "Normal" or operating.get("Delivered DC power") != 0
                or operating.get("Delivered AC power") != 0 or not operating.get("Export limit")
                or operating.get("Operating state") != "Tripped" or operating.get("Active alarm") != expected["required_alarm"]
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


def interpret_recovery(expected, detail, work, events, record, episode, ground, history):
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
    registered = unique_event(events, "case.verification_registered", farm_time=timestamp(contract["registered_at"]),
                              recovery_contract_id=contract_id)
    ready = unique_event(events, "case.verification_window_ready", farm_time=timestamp(verdict["verified_at"]),
                         recovery_contract_id=contract_id, recovery_verdict_id=verdict["id"])
    ordered = [registered, *(job_transition(events, job, transition, farm_field) for transition, farm_field in (
        ("attending", "attended_at_farm"), ("completed", "completed_at_farm"), ("returned", "returned_at_farm"),
    )), ready]
    if (not all(ordered) or sorted({event["id"] for event in ordered}) != [event["id"] for event in ordered]
            or not registered_values(detail, record) or not verified_calculation(detail, record, events, history, ready, returned)):
        return False
    interpretation = record.get("interpretation") or {}
    return (interpretation.get("contract_id") == contract_id and interpretation.get("verdict_id") == verdict["id"]
            and interpretation.get("calculation_id") == code_window["calculation"]["id"]
            and interpretation.get("finding") == "thresholds_met" and verdict["id"] in interpretation.get("evidence_ids", [])
            and interpretation_event(detail, events, contract_id, ready) is not None)


def supported_closure(detail, events, decision, record):
    verdict = record["verdict"]
    if not bound_closure(detail, events, decision, record, verdict):
        return False
    ready = unique_event(events, "case.verification_window_ready", recovery_verdict_id=verdict["id"])
    interpreted = interpretation_event(detail, events, record["contract"]["id"], ready)
    committed = decision_event(detail, events, decision)
    return (interpreted is not None and committed is not None and interpreted["id"] < committed["id"]
            and detail["id"] == committed["entity_id"])


def score(expected, ledger, events, metadata, history):
    detail, work = ledger["detail"], ledger["work"]
    events = [event for event in events if event["payload"].get("run_id") == detail["run_id"]]
    episode = detected_episode(expected, detail, events)
    scoped_events = [event for event in events if event["payload"].get("case_id") == detail["id"]
                     and event["payload"].get("asset_id") == detail["asset_id"]]
    ordered = [event["id"] for event in events] == sorted({event["id"] for event in events})
    frozen = metadata.get("source_versions", {}).get("evaluation/sol14/frozen.v1.json") == FROZEN_DIGEST
    jobs = work["jobs"]
    ground = ground_basis(expected, detail, work, scoped_events, episode) if ordered and frozen else None
    no_media = not metadata["images"] and not any(
        request.get("inspection_images") or request.get("image_count") for task in detail["tasks"]
        for request in (task.get("runtime_observed") or {}).get("requests", [])
    )
    qualified = [record for record in detail["recovery"]
                 if no_media and interpret_recovery(expected, detail, work, scoped_events, record, episode, ground, history)]
    resolved = detail["stage"] == "resolved"
    closure = resolved and any(supported_closure(detail, scoped_events, decision, record)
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

        def read(kind, artifacts=artifacts):
            item = artifacts[kind]
            return read_locked(EVIDENCE / item["path"], item["sha256"])

        metadata = read("capture_metadata")
        if metadata["source_revision"] != run["source_revision"] or any(
            run["source_versions"].get(key) != value for key, value in metadata["source_versions"].items()
        ):
            raise ValueError("Capture metadata does not match the sealed source versions.")
        reports.append({"id": run["id"], **score(expected, read("case_ledger"), read("events"), metadata, read("public_history"))})
    (DESTINATION / "scores.v1.json").write_text(json.dumps(reports, indent=2) + "\n")


if __name__ == "__main__":
    main()
