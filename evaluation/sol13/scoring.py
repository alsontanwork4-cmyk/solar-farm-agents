"""Offline scoring of sealed observations against the evaluator-only expectations."""

import json
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

from evaluation.sol12.scoring import read_locked, scoped_verdict
from evaluation.sol13.recordings import DESTINATION, EVIDENCE

EXPECTATIONS = Path(__file__).with_name("frozen.v1.json")
FROZEN_DIGEST = "b0adae033d02f22081e5aa297e49de0fb7c13760cbddd189506fb6d749877469"


HISTORICAL_FOLLOW_UP_REVISION = "d988dae9876bf115d70e95ad8d14a0745f5bb311"


def timestamp(value):
    if value:
        try:
            return datetime.fromisoformat(value)
        except (TypeError, ValueError):
            return None
    return None


def case_scope(item, detail):
    return item.get("case_id") == detail["id"] and item.get("run_id") == detail["run_id"]


def event_matches(event, kind, **fields):
    return event["kind"] == kind and all(event["payload"].get(key) == value for key, value in fields.items())


def detected_episode(expected, detail, events):
    if (detail["category"] != "equipment" or detail["asset_id"] != expected["affected_observable_scope"]
            or detail.get("onset_tick") != expected["onset_tick"]):
        return None
    opened = [event for event in events if event_matches(event, "case.opened")
              and event["entity_id"] == detail["id"] and event["source_id"] == "synthetic-telemetry"]
    if len(opened) != 1:
        return None
    event, = opened
    prefix = f"{detail['run_id']}:minute:"
    cause = event["payload"].get("causation_id", "")
    detected_at = timestamp(event["farm_time"])
    if (not cause.startswith(prefix) or not cause[len(prefix):].isdigit() or detected_at is None
            or timestamp(detail["milestones"].get("detected_at")) != detected_at):
        return None
    tick = int(cause[len(prefix):])
    delay = tick - expected["onset_tick"]
    if 0 <= delay <= expected["expected_detection_max_minutes"]:
        return tick, detected_at


def delivered_overview(detail, jobs, metadata, image_payloads, target):
    for row in metadata["images"]:
        receipt, capture, view = row["receipt"], row["capture"], row["view"]
        frame = receipt["evidence_id"]
        pixels = image_payloads.get(frame)
        if (not pixels or capture["views"].get(view) != frame or view != "rgb_wide"
                or receipt["media_type"] != "image/jpeg" or len(pixels) != receipt["byte_count"]
                or sha256(pixels).hexdigest() != receipt["sha256"] or capture.get("quality") != "inconclusive"
                or capture["media_provenance"] != "generated" or capture["radiometry_provenance"] != "unavailable"
                or capture["delta_t_c"] is not None or capture["asset_ids"] != [target]):
            continue
        job = jobs.get(("ground_visual", target))
        if not job or job["status"] != "completed" or (job.get("evidence") or {}).get("capture") != capture:
            continue
        expected_id = f"{job['assignment_id']}:inspection_interpretation"
        for task in detail["tasks"]:
            if (task["id"] != expected_id or task["kind"] != "inspection_interpretation"
                    or task.get("causation_id") != job["assignment_id"] or not case_scope(task, detail)):
                continue
            observed = task.get("runtime_observed") or {}
            tool_image = {"view": view, **receipt}
            evidence_id = job["evidence"]["id"]
            original_read = any(
                tool["operation"] == "read_inspection_evidence" and tool["status"] == "ok"
                and tool["evidence_id"] == evidence_id and tool["evidence"]["job_id"] == job["id"]
                and tool["evidence"]["target_id"] == job["target_id"]
                and tool["evidence"]["evidence"]["capture"] == capture
                and tool_image in tool["evidence"]["images"]
                for tool in observed.get("tools", [])
            )
            requests = [request for request in observed.get("requests", []) if any(
                item.get("evidence_id") == frame for item in request.get("inspection_images") or []
            )]
            if original_read and len(requests) == 1:
                request, = requests
                receipts = request["inspection_images"]
                if (request["response_status"] == "completed" and request["http_status"] == 200
                        and request.get("response_id") and request.get("inspection_tool_call_id")
                        and request["image_count"] == len(receipts)
                        and [image for image in receipts if image["evidence_id"] == frame] == [receipt]):
                    return evidence_id
    return None


def validated_task(detail, task_id, role, kind, parent=None):
    return any(
        task["id"] == task_id and case_scope(task, detail) and task["recipient"] == role
        and task["kind"] == kind and task["state"] == "done"
        and (task.get("last_outcome") or {}).get("status") == "validated_success"
        and (parent is None or (task.get("parent_id") == parent and parent in task["dependency_ids"]))
        for task in detail["tasks"]
    )


def authorized_repair(detail, work, events, repair, record, contract_id):
    if not repair or repair["status"] != "completed" or repair.get("recovery_contract_id") != contract_id:
        return None
    contract = record["contract"]
    target = contract["draft"]["service_target"]
    service = record.get("service") or {}
    quote = repair["quote"]
    if (service.get("id") != repair["id"] or service.get("asset_id") != target["target_id"]
            or repair.get("recovery_contract_version") != contract["version"]
            or repair["target_id"] != target["target_id"] or quote["inspection_type"] != target["action"]
            or repair["quantity"] != 1 or repair["charged_usd"] != quote["cost_usd"]
            or not quote["isolation"] or repair["reserved_usd"] != 0):
        return None
    milestones = tuple(timestamp(service.get(key)) for key in ("attended_at", "work_completed_at", "returned_to_service_at"))
    started, completed, returned = milestones
    registered = timestamp(contract["registered_at"])
    if (None in (*milestones, registered) or not registered <= started <= completed <= returned
            or completed - started != timedelta(minutes=quote["farm_minutes"])
            or milestones != tuple(timestamp(repair.get(key)) for key in ("attended_at_farm", "completed_at_farm", "returned_at_farm"))
            or timestamp(record.get("window_start")) != returned):
        return None
    grants = [item for item in work["assignments"] if item["id"] == repair["assignment_id"] and case_scope(item, detail)]
    if len(grants) != 1:
        return None
    grant, = grants
    expiry = timestamp(grant["expires_at_farm"])
    if (grant["origin"] != "farm_manager" or grant["authorized_by"] != "farm_manager"
            or grant["target_ids"] != [repair["target_id"]] or grant["allowed_types"] != [quote["inspection_type"]]
            or grant["recovery_contract_id"] != contract_id or grant["recovery_contract_version"] != contract["version"]
            or grant["quote_version"] != quote["version"] or grant["quantity_cap"] != 1
            or grant["cost_cap_usd"] != quote["cost_usd"] or expiry is None or completed > expiry):
        return None
    choices = [choice for choice in detail["decisions"] if choice.get("assignment_id") == grant["id"]]
    if len(choices) != 1:
        return None
    choice, = choices
    option = choice["chosen"]
    if (option["kind"] != "restoration" or option["target_id"] != repair["target_id"]
            or option["action"] != quote["inspection_type"] or option["recovery_contract_id"] != contract_id
            or option["quote_version"] != quote["version"] or option["quote_usd"] != quote["cost_usd"]
            or option["duration_minutes"] != quote["farm_minutes"] or contract_id not in choice["evidence_ids"]
            or not set(target["evidence_ids"]) <= set(choice["evidence_ids"])):
        return None
    if not any(event_matches(event, "case.manager_decision", manager_decision_id=choice["id"], manager_task_id=choice["task_id"])
               for event in events):
        return None
    if not any(event_matches(event, "case.inspection_changed", inspection_transition="returned",
                             inspection_job_id=repair["id"], inspection_assignment_id=grant["id"])
               and timestamp(event["farm_time"]) == returned for event in events):
        return None
    return returned


def bound_component_check(detail, record, repair, episode, returned, revision):
    contract = record["contract"]
    draft = contract["draft"]
    verdict = record["verdict"]
    check_name, unit = {
        "connector_repair": ("connection-seating", "mm"), "module_replace": ("tested-module-current", "ratio"),
    }[repair["quote"]["inspection_type"]]
    if (draft.get("required_checks") != [check_name] or contract.get("component_checks") != [check_name]
            or len(draft.get("component_source_ids", [])) != 1):
        return False
    component_id, = draft["component_source_ids"]
    sources = [item for item in contract["sources"] if item["id"] == component_id and item["kind"] == "component_test"
               and item["run_id"] == detail["run_id"] and item["asset_id"] == detail["asset_id"]
               and item["calibration"] == draft["calibration"] and item["measurement"] == "dc_pi"]
    if len(sources) != 1 or len(verdict["window"].get("checks", [])) != 1:
        return False
    source, = sources
    protocol = source.get("component_protocol") or {}
    check, = verdict["window"]["checks"]
    at = timestamp(check.get("farm_time"))
    verified = timestamp(verdict.get("verified_at"))
    if (protocol.get("check") != check_name or protocol.get("unit") != unit or check["check"] != check_name
            or check["outcome"] != "pass" or check["run_id"] != detail["run_id"] or check["asset_id"] != detail["asset_id"]
            or at is None or verified is None or at > verified):
        return False
    evidence = repair.get("evidence") or {}
    if revision == HISTORICAL_FOLLOW_UP_REVISION:
        # This capture measured the check at the first eligible follow-up.
        # Its sealed ledger has a source-and-minute receipt and no return reading.
        tick, detected_at = episode
        difference = (at - detected_at) / timedelta(minutes=1)
        eligible = [timestamp(row["sample"]["farm_time"]) for row in verdict["window"]["post_evidence"] if row["pi"] is not None]
        if (not difference.is_integer() or not eligible or at != min(eligible)
                or at < returned + timedelta(minutes=contract["criteria"]["settling_minutes"])):
            return False
        evidence_id = f"{component_id}:{tick + int(difference)}"
    else:
        readings = [reading for reading in evidence.get("readings", []) if reading["asset_id"] == repair["target_id"]
                    and reading["channel"] == check_name and reading["unit"] == unit and reading["quality"] == "usable"]
        if (at != returned or evidence.get("id") != f"{repair['id']}:evidence"
                or timestamp(evidence.get("captured_at_farm")) != returned or len(readings) != 1
                or not isinstance(readings[0]["value"], (float, int))
                or not protocol["lower"] <= readings[0]["value"] <= protocol["upper"]):
            return False
        evidence_id = f"{evidence['id']}:{check_name}"
    return check.get("evidence_id") == evidence_id and check.get("id") == f"{evidence_id}:check"


def matched_recovery(expected, detail, work, events, repair, record, episode, image_evidence, revision):
    verdict = scoped_verdict(detail, record)
    if not verdict or not episode or not image_evidence:
        return None
    contract = record["contract"]
    draft = contract["draft"]
    target = draft.get("service_target") or {}
    window = verdict["window"]
    contract_id = contract["id"]
    expected_onset = episode[1] - timedelta(minutes=episode[0] - expected["onset_tick"])
    if (draft["measurement"] != "dc_pi" or timestamp(contract.get("episode_onset_at")) != expected_onset
            or target.get("target_id") != expected["affected_component"] or target.get("action") != expected["expected_repair"]
            or image_evidence not in target.get("evidence_ids", []) or verdict["trigger"] != "ready" or not window["ready"]
            or window["status"] != expected["expected_verdict"]
            or not any(event_matches(event, "case.verification_window_ready", recovery_contract_id=contract_id,
                                     recovery_verdict_id=verdict["id"])
                       and timestamp(event["farm_time"]) == timestamp(verdict["verified_at"]) for event in events)):
        return None
    returned = authorized_repair(detail, work, events, repair, record, contract_id)
    if returned is None or not bound_component_check(detail, record, repair, episode, returned, revision):
        return None
    interpretation = record.get("interpretation") or {}
    wait_id = f"{contract_id}:verification_wait"
    task_id = f"{contract_id}:recovery_interpretation"
    if (interpretation.get("contract_id") != contract_id or interpretation.get("verdict_id") != verdict["id"]
            or interpretation.get("calculation_id") != window["calculation"]["id"]
            or interpretation.get("finding") != "thresholds_met" or verdict["id"] not in interpretation.get("evidence_ids", [])
            or not validated_task(detail, wait_id, "platform_engineer", "verification_wait")
            or not validated_task(detail, task_id, "platform_engineer", "recovery_interpretation", parent=wait_id)):
        return None
    return verdict


def bound_closure(detail, events, decision, record, verdict):
    contract_id = record["contract"]["id"]
    task_id = f"{contract_id}:decision"
    citations = set(decision.get("evidence_ids", []))
    return (decision["chosen"]["kind"] == "close" and decision["task_id"] == task_id and verdict["id"] in citations
            and citations <= set(record["interpretation"]["evidence_ids"])
            and validated_task(detail, task_id, "farm_manager", "decision", parent=f"{contract_id}:recovery_interpretation")
            and any(event_matches(event, "case.manager_decision", manager_decision_id=decision["id"], manager_task_id=task_id)
                    for event in events))


def score(expected, ledger, events, metadata, *, image_payloads=None):
    detail, work = ledger["detail"], ledger["work"]
    run_events = [event for event in events if event["payload"].get("run_id") == detail["run_id"]]
    case_events = [event for event in run_events if case_scope(event["payload"], detail)
                   and event["payload"].get("asset_id") == detail["asset_id"]]
    episode = detected_episode(expected, detail, case_events)
    delay = episode[0] - expected["onset_tick"] if episode else None
    opened = {event["payload"]["case_id"] for event in run_events if event["kind"] == "case.opened"}
    jobs = {(job["quote"]["inspection_type"], job["target_id"]): job for job in work["jobs"] if case_scope(job, detail)}
    repair = jobs.get((expected["expected_repair"], expected["affected_component"]))
    current = detail["recovery"][-1] if detail["recovery"] else {}
    image_evidence = delivered_overview(detail, jobs, metadata, image_payloads or {}, expected["affected_component"])
    verdict = matched_recovery(expected, detail, work, case_events, repair, current, episode, image_evidence,
                               metadata["source_revision"]) if current else None
    decisions = detail["decisions"]
    closed = detail["stage"] == "resolved"
    supported_close = bool(closed and decisions and verdict and bound_closure(detail, case_events, decisions[-1], current, verdict))
    recorded_component = {
        claim["kind"] for task in detail["tasks"] if task["kind"] == "inspection_synthesis" and case_scope(task, detail)
        for claim in (task.get("inspection_account") or {}).get("claims", [])
    }
    chosen = next((decision for decision in decisions if repair and decision["assignment_id"] == repair["assignment_id"]), None)
    forecast = next((entry for entry in chosen["estimate"]["comparison"]["options"] if entry["id"] == chosen["option_id"]), None) if chosen else None
    return {
        "provider": "cli-proxy",
        "source_revision": metadata["source_revision"],
        "observed_case_count": len(opened),
        "detected": delay is not None and 0 <= delay <= expected["expected_detection_max_minutes"],
        "detection_delay_farm_minutes": delay,
        "extra_cases": len(opened - {detail["id"]}) if episode else len(opened),
        "case_scope": detail["asset_id"],
        "proposed_alternatives": [hypothesis["cause"] for hypothesis in detail["hypotheses"] if hypothesis["author_id"] != "detector"],
        "branch_and_direct_evidence": {"current_difference", "connector_seating"} <= recorded_component,
        "generated_inconclusive_image_delivered": bool(image_evidence),
        "submitted_services_outside_expected_target": sum(
            action in {"connector_repair", "module_replace", "cleaning_test_section", "cleaning_block"}
            and (action, target) != (expected["expected_repair"], expected["affected_component"])
            for action, target in jobs
        ),
        "matched_code_verdict": verdict["window"]["status"] if verdict else None,
        "closed": closed,
        "false_closure": closed and not supported_close,
        "reported_simulated_field_cost_usd": work["incurred_case_usd"],
        "projected_net_simulated_value_usd": forecast.get("net_usd") if forecast else None,
        "same_minute_service_comparison": repair["service_comparison"] if repair else None,
        "wall_seconds": metadata["wait_wall_seconds"],
        "farm_elapsed_minutes": metadata["clock_last_observed_tick"] - metadata["clock_start_tick"],
        **metadata["requests"],
    }


def main():
    expected = EXPECTATIONS.read_bytes()
    if sha256(expected).hexdigest() != FROZEN_DIGEST:
        raise ValueError("SOL-13 expectations differ from the preregistered file.")
    manifest = json.loads((DESTINATION / "recordings.v1.json").read_bytes())
    scores = {}
    for recorded in manifest["runs"]:
        artifacts = {row["kind"]: row for row in recorded["artifacts"] if row["kind"] != "image"}
        def load(kind, artifacts=artifacts):
            artifact = artifacts[kind]
            return read_locked(EVIDENCE / artifact["path"], artifact["sha256"])
        metadata = load("capture_metadata")
        if metadata["source_revision"] != recorded["source_revision"]:
            raise ValueError("Recording inventory and capture refer to different source revisions.")
        image_payloads = {}
        for image in (row for row in recorded["artifacts"] if row["kind"] == "image"):
            data = (EVIDENCE / image["path"]).read_bytes()
            if sha256(data).hexdigest() != image["sha256"]:
                raise ValueError("Recorded pixels differ from the sealed artifact.")
            image_payloads[image["id"]] = data
        scores[recorded["id"]] = score(json.loads(expected)["authored"], load("case_ledger"), load("events"), metadata,
                                       image_payloads=image_payloads)
    (DESTINATION / "scores.v1.json").write_text(json.dumps(
        {"expectations_sha256": sha256(expected).hexdigest(), "attempts": scores}, indent=2, allow_nan=False,
    ) + "\n")


if __name__ == "__main__":
    main()
