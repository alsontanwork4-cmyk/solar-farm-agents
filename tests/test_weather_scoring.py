from copy import deepcopy

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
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
