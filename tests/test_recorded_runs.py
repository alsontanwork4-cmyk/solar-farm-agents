import gzip
import json
from hashlib import sha256
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api import create_app


ORIGINAL = Path("docs/evidence/sol10/acceptance-95b5861/live")
ID = "sol10-accepted"


def test_recording_keeps_original_ledger_and_photos(tmp_path):
    with TestClient(create_app(tmp_path / "solar.sqlite3")) as client:
        index = client.get("/api/recorded-runs")
        assert index.status_code == 200
        assert ID in [item["id"] for item in index.json()]
        response = client.get(f"/api/recorded-runs/{ID}")
        assert response.status_code == 200
        run = response.json()
        assert run["manifest_version"] == 1
        assert run["source_revision"] == "cc82523c3c4393c4d7c8d5e08afcb9f21d03d113"
        assert run["provider"] == "cli-proxy"
        assert run["events"] == json.loads((ORIGINAL / "sse-events.json").read_bytes())
        ledger = json.loads(gzip.decompress((ORIGINAL / "trace.json.gz").read_bytes()))
        assert run["ledger"] == ledger
        frame = next(row for row in run["artifacts"] if row["kind"] == "image")
        image = client.get(f"/api/recorded-runs/{ID}/artifacts/{frame['id']}")
        assert image.headers["content-type"] == "image/jpeg"
        expected = (ORIGINAL / (frame["id"] + ".jpg")).read_bytes()
        assert image.content == expected
        assert frame["sha256"] == sha256(expected).hexdigest()
        vision = next(receipt for task in ledger["detail"]["tasks"]
                      for request in (task["runtime_observed"] or {}).get("requests", [])
                      for receipt in request.get("inspection_images") or [])
        assert client.get(f"/api/recorded-runs/{ID}/artifacts/{vision['evidence_id']}").content == (
            ORIGINAL / (vision["evidence_id"] + ".jpg")
        ).read_bytes()


def test_recorded_context_denies_mutations_and_keeps_live_read_only(tmp_path):
    with TestClient(create_app(tmp_path / "solar.sqlite3")) as client:
        live = client.get("/api/farm/snapshot").json()
        recorded = client.get(f"/api/recorded-runs/{ID}").json()
        assert recorded["ledger"]["detail"]["run_id"] != live["replay"]["run_id"]
        headers = {"X-Solar-Recorded-Run": ID}
        for route in ("/api/scenarios/healthy-day/start", "/api/scenarios/healthy-day/resume",
                      "/api/field-ops/runs", "/api/conversations/solar-operations/messages",
                      "/api/cases/demo/inspections"):
            assert client.post(route, headers=headers, json={}).status_code == 409
        assert client.put("/api/scenarios/healthy-day/mode", params={"recorded_run_id": ID}).status_code == 409
        assert client.post(f"/api/recorded-runs/{ID}").status_code == 405
        assert client.get(f"/api/recorded-runs/{ID}").json() == recorded
        assert client.get(f"/api/recorded-runs/{ID}/artifacts/expectations.v1.json").status_code == 404
        assert client.get("/evaluation/sol12/expectations.v1.json").status_code == 404
        assert client.get(f"/api/recorded-runs/{ID}", params={"demo_persona_id": "unknown"}).status_code == 403
        assert client.get("/api/farm/snapshot").json() == live
        assert client.get("/api/cases").json()["cases"] == []
        assert client.get("/api/field-ops/runs/latest").json() is None
