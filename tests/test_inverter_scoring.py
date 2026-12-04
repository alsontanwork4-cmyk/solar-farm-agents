from copy import deepcopy
from pathlib import Path
import json

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from evaluation.sol12.scoring import read_locked
from evaluation.sol14.scoring import EXPECTATIONS, FROZEN_DIGEST, score


EVIDENCE = Path("backend/recordings")


@pytest.fixture
def sealed():
    expected = read_locked(EXPECTATIONS, FROZEN_DIGEST)["authored"]
    index = json.loads((EVIDENCE / "sol14/recordings.v1.json").read_bytes())
    run, = [item for item in index["runs"] if item["id"] == "sol14-attempt-1"]
    artifacts = {row["kind"]: read_locked(EVIDENCE / row["path"], row["sha256"]) for row in run["artifacts"]}
    return expected, artifacts["case_ledger"], artifacts["events"], artifacts["capture_metadata"], artifacts["public_history"]


@pytest.mark.parametrize("alteration", ("episode", "authorization", "return_test", "interpretation", "ground_reading", "pixels",
                                          "duplicate_post", "missing_runtime", "foreign_closure", "foreign_ground_grant",
                                          "frozen_digest", "altered_pi", "reordered_closure"))
def test_scoring_denies_recovery_to_mismatched_evidence(sealed, alteration):
    baseline = score(*sealed)
    assert baseline["closures_supported"] == baseline["verified_recoveries"] == 1
    expected, ledger, events, capture, history = deepcopy(sealed)
    record, = ledger["detail"]["recovery"]
    job = ledger["work"]["jobs"][-1]
    if alteration == "episode":
        ledger["detail"]["onset_tick"] += 1
    elif alteration == "authorization":
        job["recovery_contract_version"] += 1
    elif alteration == "return_test":
        record["verdict"]["window"]["checks"][0]["evidence_id"] = ledger["work"]["jobs"][0]["evidence"]["id"]
    elif alteration == "interpretation":
        record["interpretation"]["verdict_id"] = "unrelated-verdict"
    elif alteration == "ground_reading":
        ledger["work"]["jobs"][0]["evidence"]["readings"][0]["value"] = .52
    elif alteration == "duplicate_post":
        post = record["verdict"]["window"]["post_evidence"]
        first = next(row for row in post if row["pi"] is not None)
        record["verdict"]["window"]["post_evidence"] = [first] * 15
    elif alteration == "missing_runtime":
        next(row for row in ledger["detail"]["tasks"] if row["kind"] == "recovery_interpretation")["runtime_observed"] = None
    elif alteration in ("foreign_closure", "reordered_closure"):
        close = next(event for event in events if event["payload"].get("manager_decision_id") ==
                     ledger["detail"]["decisions"][-1]["id"])
        if alteration == "foreign_closure":
            close["payload"].update({"case_id": "foreign-case", "asset_id": "B02-I02"})
            close["entity_id"] = "foreign-case"
        else:
            events.remove(close)
            events.insert(0, close)
    elif alteration == "foreign_ground_grant":
        ledger["work"]["assignments"][0]["target_ids"] = ["B02-I02"]
    elif alteration == "frozen_digest":
        capture["source_versions"]["evaluation/sol14/frozen.v1.json"] = "0" * 64
    elif alteration == "altered_pi":
        post = record["verdict"]["window"]["post_evidence"]
        next(row for row in post if row["pi"] is not None)["pi"] = 1.1
    else:
        ledger["detail"]["tasks"][0]["runtime_observed"]["requests"][0]["image_count"] = 1
    changed = score(expected, ledger, events, capture, history)
    assert changed["closures_supported"] == 0
    if alteration not in ("foreign_closure", "reordered_closure"):
        assert changed["verified_recoveries"] == 0
    assert changed["false_closures"] == 1


def test_recorded_inverter_trace_is_read_only_and_archived_wire_is_preserved(tmp_path, sealed):
    _, ledger, events, _, _ = sealed
    with TestClient(create_app(tmp_path / "farm.sqlite3", platform_enabled=False)) as client:
        archive = client.get("/api/recorded-runs/sol14-attempt-1").raise_for_status().json()
        assert archive["ledger"] == ledger and archive["events"] == events
        assert client.get("/api/cases").raise_for_status().json()["cases"] == []
        assert client.post("/api/scenarios/healthy-day/start", json={}, headers={
            "X-Solar-Recorded-Run": "sol14-attempt-1",
        }).status_code == 409
        assert client.get("/api/recorded-runs/sol14-attempt-1/artifacts/frozen.v1.json").status_code == 404
