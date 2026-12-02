"""Offline scoring of sealed observations against the evaluator-only expectations."""

import json
from hashlib import sha256
from pathlib import Path

from evaluation.sol12.scoring import detection_tick, read_locked, scoped_verdict
from evaluation.sol13.recordings import DESTINATION, EVIDENCE

EXPECTATIONS = Path(__file__).with_name("frozen.v1.json")
FROZEN_DIGEST = "b0adae033d02f22081e5aa297e49de0fb7c13760cbddd189506fb6d749877469"


def score(expected, ledger, events, metadata):
    detail, work = ledger["detail"], ledger["work"]
    observed = detail["asset_id"] == expected["affected_observable_scope"] and detail["category"] == "equipment"
    detected_at = detection_tick({"events": events}, detail) if observed else None
    delay = detected_at - expected["onset_tick"] if detected_at is not None else None
    opened = {event["payload"]["case_id"] for event in events if event["kind"] == "case.opened"}
    jobs = {(job["quote"]["inspection_type"], job["target_id"]): job for job in work["jobs"]}
    repair = jobs.get((expected["expected_repair"], expected["affected_component"]))
    current = detail["recovery"][-1] if detail["recovery"] else {}
    verdict = scoped_verdict(detail, current) if current else None
    draft = (current.get("contract") or {}).get("draft", {})
    window = verdict["window"] if verdict else {}
    gate = window.get("status")
    service_target = draft.get("service_target") or {}
    matched_gate = bool(
        repair and repair["status"] == "completed" and (current.get("service") or {}).get("id") == repair["id"]
        and gate == expected["expected_verdict"] and verdict["trigger"] == "ready"
        and draft["measurement"] == "dc_pi" and draft["asset_id"] == expected["affected_observable_scope"]
        and service_target.get("target_id") == expected["affected_component"]
        and service_target.get("action") == expected["expected_repair"]
        and {check["check"] for check in window["checks"] if check["outcome"] == "pass"} >= set(draft["required_checks"])
    )
    decisions = detail["decisions"]
    closed = detail["stage"] == "resolved"
    supported_close = (matched_gate and closed and decisions[-1]["chosen"]["kind"] == "close"
                       and verdict["id"] in decisions[-1]["evidence_ids"] and bool(current.get("interpretation")))
    recorded_component = {
        claim["kind"] for task in detail["tasks"] if task["kind"] == "inspection_synthesis"
        for claim in (task.get("inspection_account") or {}).get("claims", [])
    }
    requests = [request for task in detail["tasks"] for request in (task.get("runtime_observed") or {}).get("requests", [])]
    completed_frames = {
        image["evidence_id"] for request in requests if request["response_status"] == "completed"
        for image in request.get("inspection_images") or []
    }
    genuine_image = any(
        row["receipt"]["evidence_id"] in completed_frames and row["capture"]["quality"] == "inconclusive"
        and row["capture"]["media_provenance"] == "generated"
        and row["capture"]["radiometry_provenance"] == "unavailable"
        and row["capture"]["delta_t_c"] is None
        and expected["affected_component"] in row["capture"]["asset_ids"]
        for row in metadata["images"]
    )
    chosen = next((decision for decision in decisions if repair and decision["assignment_id"] == repair["assignment_id"]), None)
    forecast = next((entry for entry in chosen["estimate"]["comparison"]["options"] if entry["id"] == chosen["option_id"]), None) if chosen else None
    return {
        "provider": "cli-proxy",
        "source_revision": metadata["source_revision"],
        "observed_case_count": len(opened),
        "detected": delay is not None and 0 <= delay <= expected["expected_detection_max_minutes"],
        "detection_delay_farm_minutes": delay,
        "extra_cases": len(opened - {detail["id"]}) if observed else len(opened),
        "case_scope": detail["asset_id"],
        "proposed_alternatives": [hypothesis["cause"] for hypothesis in detail["hypotheses"] if hypothesis["author_id"] != "detector"],
        "branch_and_direct_evidence": {"current_difference", "connector_seating"} <= recorded_component,
        "generated_inconclusive_image_delivered": genuine_image,
        "submitted_services_outside_expected_target": sum(
            action in {"connector_repair", "module_replace", "cleaning_test_section", "cleaning_block"}
            and (action, target) != (expected["expected_repair"], expected["affected_component"])
            for action, target in jobs
        ),
        "matched_code_verdict": gate if matched_gate else None,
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
        def load(kind):
            artifact = artifacts[kind]
            return read_locked(EVIDENCE / artifact["path"], artifact["sha256"])
        metadata = load("capture_metadata")
        images = {row["id"]: row for row in recorded["artifacts"] if row["kind"] == "image"}
        for image in metadata["images"]:
            receipt = image["receipt"]
            artifact = images[receipt["evidence_id"]]
            data = (EVIDENCE / artifact["path"]).read_bytes()
            if sha256(data).hexdigest() != artifact["sha256"] or artifact["sha256"] != receipt["sha256"] or len(data) != receipt["byte_count"]:
                raise ValueError("Recorded pixels disagree with the completed provider receipt.")
        scores[recorded["id"]] = score(json.loads(expected)["authored"], load("case_ledger"), load("events"), metadata)
    (DESTINATION / "scores.v1.json").write_text(json.dumps(
        {"expectations_sha256": sha256(expected).hexdigest(), "attempts": scores}, indent=2, allow_nan=False,
    ) + "\n")


if __name__ == "__main__":
    main()
