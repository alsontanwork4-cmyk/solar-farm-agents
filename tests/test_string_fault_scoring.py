import gzip
import json
from hashlib import sha256
from pathlib import Path

import pytest

from evaluation.sol13 import scoring


@pytest.mark.parametrize("mutation", (
    None, "wrong_onset", "another_verdict", "another_contract", "missing_checks", "pixel_receipt", "different_task",
))
def test_offline_scoring_credits_only_the_bound_archived_chain(tmp_path, monkeypatch, mutation):
    evidence = Path("backend/recordings")
    destination = tmp_path / "sol13"
    destination.mkdir()
    inventory = json.loads((evidence / "sol13/recordings.v1.json").read_bytes())
    accepted, = [record for record in inventory["runs"] if record["id"] == "sol13-attempt-2"]
    inventory["runs"] = [accepted]
    for artifact in accepted["artifacts"]:
        original = (evidence / artifact["path"]).read_bytes()
        archived = tmp_path / artifact["path"]
        archived.parent.mkdir(exist_ok=True)
        if artifact["kind"] == "case_ledger" and mutation:
            ledger = json.loads(gzip.decompress(original))
            detail = ledger["detail"]
            record, = detail["recovery"]
            if mutation == "wrong_onset":
                detail["onset_tick"] -= 15
            elif mutation == "another_verdict":
                record["interpretation"]["verdict_id"] = "unrelated-verdict"
            elif mutation == "another_contract":
                ledger["work"]["jobs"][-1]["recovery_contract_id"] = "unrelated-contract"
            elif mutation == "missing_checks":
                record["contract"]["draft"]["required_checks"] = []
                record["contract"]["component_checks"] = []
                record["verdict"]["window"]["checks"] = []
            else:
                task, = [task for task in detail["tasks"] if any(
                    request.get("inspection_images") for request in (task.get("runtime_observed") or {}).get("requests", [])
                )]
                requests = task["runtime_observed"]["requests"]
                receipt, = [request for request in requests if request.get("inspection_images")]
                if mutation == "pixel_receipt":
                    receipt["inspection_images"][0]["byte_count"] += 1
                else:
                    requests.remove(receipt)
                    first = next(item for item in detail["tasks"] if item["kind"] == "inspection_interpretation")
                    first["runtime_observed"]["requests"].append(receipt)
            original = gzip.compress(json.dumps(ledger).encode(), mtime=0)
            artifact["sha256"] = sha256(original).hexdigest()
        archived.write_bytes(original)

    (destination / "recordings.v1.json").write_text(json.dumps(inventory))
    monkeypatch.setattr(scoring, "DESTINATION", destination)
    monkeypatch.setattr(scoring, "EVIDENCE", tmp_path)
    scoring.main()
    result = json.loads((destination / "scores.v1.json").read_bytes())["attempts"]["sol13-attempt-2"]
    assert result["closed"]
    assert result["actual_provider_billing_usd"] is None
    if mutation:
        assert result["matched_code_verdict"] is None
        assert result["false_closure"]
        if mutation == "wrong_onset":
            assert not result["detected"] and result["detection_delay_farm_minutes"] is None
        if mutation in ("pixel_receipt", "different_task"):
            assert not result["generated_inconclusive_image_delivered"]
    else:
        assert result["detected"] and result["detection_delay_farm_minutes"] == 2
        assert result["generated_inconclusive_image_delivered"]
        assert result["matched_code_verdict"] == "recovered"
        assert not result["false_closure"]
