from copy import deepcopy
import json
from shutil import copytree

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from evaluation.sol12.recordings import digest
from evaluation.sol15.scoring import DESTINATION, load_attempt, score


@pytest.fixture(scope="module")
def capture():
    return load_attempt(DESTINATION / "live-attempt-2")


def test_sealed_weather_capture_is_independently_credited(capture):
    result = score(*capture)
    assert result["accepted"], result
    assert result["expected_case_openings"] == result["observed_case_openings"] == 1
    assert result["farm_detection_minutes"] == result["false_cases"] == result["missed_cases"] == 0
    assert result["jobs"] == result["physical_charges_usd"] == result["maintenance_recovered_energy_kwh"] == 0
    assert result["avoided_cleaning_cost_usd"] is None
    assert result["forecast_optional_sensor_check_cost_difference_usd"] == 80
    with pytest.raises(ValueError, match="Original artifact unavailable: history"):
        load_attempt(DESTINATION / "live-attempt-1")


@pytest.mark.parametrize("variant", [
    "missing_follow_up", "duplicate_follow_up", "wrong_case", "wrong_gate", "wrong_interpretation", "wrong_closure",
    "altered_observation", "altered_public_reference", "new_alarm", "wrong_order", "missing_runtime", "unsupported_job",
])
def test_weather_evaluator_refuses_altered_trace(capture, variant):
    expected, ledger, events, metadata, history, topology, sdk = deepcopy(capture)
    detail = ledger["detail"]
    record, = detail["recovery"]
    window = record["verdict"]["window"]
    post = window["post_evidence"]
    if variant == "missing_follow_up":
        post.pop()
    elif variant == "duplicate_follow_up":
        post[-1] = deepcopy(post[-2])
    elif variant == "wrong_case":
        record["contract"]["case_id"] = "unrelated-case"
    elif variant == "wrong_gate":
        record["verdict"]["id"] = "unbound-verdict"
    elif variant == "wrong_interpretation":
        record["interpretation"]["calculation_id"] = "unrelated-calculation"
    elif variant == "wrong_closure":
        detail["decisions"][-1]["task_id"] = detail["tasks"][1]["id"]
    elif variant == "altered_observation":
        post[-1]["sample"]["weather"]["blocks"][0]["actual_kw"] += 10
    elif variant in ("altered_public_reference", "new_alarm"):
        tick = post[-1]["sample"]["weather"]["tick"]
        frame = next(frame for frame in history["frames"] if frame["tick"] == tick)
        reading = next(reading for reading in frame["observations"] if reading["id"] == (
            "WX-01:ghi" if variant == "altered_public_reference" else "B02-I01:alarm"))
        reading["value"] = 100 if variant == "altered_public_reference" else "Overtemperature trip"
    elif variant == "wrong_order":
        event = next(item for item in events if item["payload"].get("manager_decision_id") == detail["decisions"][-1]["id"])
        event["id"] = 0
    elif variant == "missing_runtime":
        next(task for task in detail["tasks"] if task["kind"] == "recovery_interpretation")["runtime_observed"] = None
    elif variant == "unsupported_job":
        ledger["work"]["jobs"].append({"charged_usd": 80})
    assert not score(expected, ledger, events, metadata, history, topology, sdk)["accepted"], variant


@pytest.mark.parametrize("variant", ["missing_source", "resealed_sse"])
def test_weather_loader_rejects_original_capture_integrity_mutations(tmp_path, variant):
    candidate = copytree(DESTINATION / "live-attempt-2", tmp_path / "live-attempt-2")
    manifest = candidate / "capture.json"
    metadata = json.loads(manifest.read_bytes())
    if variant == "missing_source":
        del metadata["source_versions"]["backend/weather_replay.py"]
    else:
        events_file = candidate / "sse-events.json"
        events = json.loads(events_file.read_bytes())
        events.pop()
        events_file.write_text(json.dumps(events, indent=2) + "\n")
        metadata["artifacts_sha256"]["sse-events.json"] = digest(events_file.read_bytes())
    manifest.write_text(json.dumps(metadata, indent=2) + "\n")
    with pytest.raises(ValueError, match="integrity"):
        load_attempt(candidate)


@pytest.mark.parametrize(("variant", "proof"), [
    ("foreign_wait_parent", "bounded_wait"), ("foreign_estimate_case", "bounded_wait"),
    ("foreign_register_entity", "code_gate"), ("closure_trace_year_2000", "sdk_chain"),
    ("foreign_citation", "platform_interpretation"), ("zero_comparability", "trusted_follow_up"),
    ("wrong_source_role", "trusted_follow_up"), ("committed_meter_discrepancy", "no_contradictory_observations"),
    ("foreign_grant", "no_unsupported_actions"), ("charged_account", "no_unsupported_actions"),
    ("wrong_quote", "no_unsupported_actions"),
])
def test_weather_review_mutations_fail_their_proof(capture, variant, proof):
    args = deepcopy(capture)
    _, ledger, events, _, _, _, sdk = args
    detail, work = ledger["detail"], ledger["work"]
    wait, closure = detail["decisions"]
    record, = detail["recovery"]
    if variant == "foreign_wait_parent":
        task = next(row for row in detail["tasks"] if row["id"] == wait["task_id"])
        task.update(parent_id="foreign:diagnostic", dependency_ids=["foreign:diagnostic"])
    elif variant == "foreign_estimate_case":
        wait["estimate"]["case_id"] = "foreign-case"
    elif variant == "foreign_register_entity":
        next(event for event in events if event["kind"] == "case.verification_registered")["entity_id"] = "foreign-gate"
    elif variant == "closure_trace_year_2000":
        trace = next(value for value in sdk["traces"].values() if value["task_id"] == closure["task_id"])
        trace.update(started_at="2000-01-01T00:00:00+00:00", ended_at="2000-01-01T00:01:00+00:00")
    elif variant == "foreign_citation":
        record["interpretation"]["evidence_ids"].append("foreign:verdict")
        closure["evidence_ids"].append("foreign:verdict")
    elif variant == "zero_comparability":
        record["contract"]["draft"]["max_poa_difference"] = 0
    elif variant == "wrong_source_role":
        source = next(row for row in record["contract"]["sources"] if row["kind"] == "follow_up")
        source["kind"] = "component_test"
    elif variant == "committed_meter_discrepancy":
        current = closure["decided_at_farm"]
        detail["evidence"].append({
            "id": "541:GRID-01:meter_discrepancy:", "rule": "meter_discrepancy", "tick": 541,
            "farm_time": current, "asset_id": "GRID-01", "quality": "usable", "summary": "Meter contradicted export.",
        })
    elif variant == "foreign_grant":
        closure["assignment_id"] = "foreign-grant"
    elif variant == "charged_account":
        work["incurred_case_usd"] = 80
        work["remaining_case_usd"] -= 80
        work["remaining_replay_usd"] -= 80
    elif variant == "wrong_quote":
        option = next(row for row in wait["estimate"]["options"] if row["id"] == "sensor_check:WX-01")
        option["quote_usd"] = 800
    result = score(*args)
    assert not result["accepted"] and not result["proof"][proof], result
    if variant in ("foreign_grant", "charged_account", "wrong_quote"):
        assert result["forecast_optional_sensor_check_cost_difference_usd"] is None
    if variant == "charged_account":
        assert result["physical_charges_usd"] != 0 and result["maintenance_recovered_energy_kwh"] is None


def test_weather_recordings_expose_only_available_artifacts_and_reject_mutations(tmp_path):
    with TestClient(create_app(tmp_path / "recorded.sqlite3", platform_enabled=False)) as client:
        earlier = client.get("/api/recorded-runs/sol15-attempt-1").raise_for_status().json()
        accepted = client.get("/api/recorded-runs/sol15-attempt-2").raise_for_status().json()
        assert "incomplete history" in earlier["outcome"]
        assert not any(item["kind"] == "public_history" for item in earlier["artifacts"])
        assert accepted["outcome"] == "resolved" and accepted["ledger"]["work"]["jobs"] == []
        assert client.get("/api/recorded-runs/sol15-attempt-2/artifacts/public-history").status_code == 200
        assert client.get("/api/recorded-runs/sol15-attempt-1/artifacts/public-history").status_code == 404
        clock = client.get("/api/farm/snapshot").json()["replay"]
        response = client.post("/api/scenarios/healthy-day/start", headers={"x-solar-recorded-run": "sol15-attempt-2"},
                               json={"run_id": clock["run_id"], "version": clock["version"]})
        assert response.status_code == 409
        assert client.get("/api/farm/snapshot").json()["replay"] == clock
