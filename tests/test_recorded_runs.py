import gzip
import json
from hashlib import sha256
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend import recorded_runs
from tests.test_connectors import CONFIG, CSV, enable


ORIGINAL = Path("backend/recordings/sol10/acceptance-95b5861/live")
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
        assert run["map"] == json.loads((recorded_runs.INDEX.parent / "recorded-topology.json").read_bytes())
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
    outbound = []

    def count(request):
        outbound.append(request)
        return httpx.Response(500)

    transport = httpx.MockTransport(count)
    with TestClient(create_app(tmp_path / "solar.sqlite3", platform_transport=transport,
                               vision_transport=transport, operations_transport=transport)) as client:
        live = client.get("/api/farm/snapshot").json()
        recorded = client.get(f"/api/recorded-runs/{ID}").json()
        assert recorded["ledger"]["detail"]["run_id"] != live["replay"]["run_id"]
        headers = {"X-Solar-Recorded-Run": ID}
        for route in ("/api/scenarios/healthy-day/start", "/api/scenarios/healthy-day/resume",
                      "/api/field-ops/runs", "/api/conversations/solar-operations/messages",
                      "/api/cases/demo/inspections"):
            assert client.post(route, headers=headers, json={
                "run_id": live["replay"]["run_id"], "version": live["replay"]["version"],
            }).status_code == 409
        assert client.put("/api/scenarios/healthy-day/mode", params={"recorded_run_id": ID}).status_code == 409
        assert client.post(f"/api/recorded-runs/{ID}").status_code == 405
        assert client.get(f"/api/recorded-runs/{ID}").json() == recorded
        assert client.get(f"/api/recorded-runs/{ID}/artifacts/expectations.v1.json").status_code == 404
        assert client.get("/evaluation/sol12/expectations.v1.json").status_code == 404
        assert client.get(f"/api/recorded-runs/{ID}", params={"demo_persona_id": "unknown"}).status_code == 403
        assert client.get(f"/api/recorded-runs/{ID}", params={"demo_persona_id": "bob"}).status_code == 403
        assert client.get(f"/api/recorded-runs/{ID}/events", params={"demo_persona_id": "bob"}).status_code == 403
        assert client.get("/api/farm/snapshot").json() == live
        assert client.get("/api/cases").json()["cases"] == []
        assert client.get("/api/field-ops/runs/latest").json() is None
        assert outbound == []


def test_recorded_context_rejects_connector_changes_and_keeps_live_evidence_out_of_playback(tmp_path):
    app = create_app(tmp_path / "solar.sqlite3", platform_enabled=False)
    with TestClient(app) as client:
        connector = enable(client)
        base = f"/api/connectors/{connector['id']}"
        live_asset = "/api/farm/snapshot?asset_id=GRID-01"
        row, = client.get(live_asset).json()["imported_observations"]
        headers = {"X-Solar-Recorded-Run": ID}
        attempts = (
            client.post("/api/connectors", headers=headers, json=CONFIG),
            client.post(base + "/test", headers=headers, params={"config_revision": 1}, content=CSV),
            client.patch(base, headers=headers, json={"revision": connector["revision"], "enabled": False}),
            client.delete(base, params={"revision": connector["revision"], "recorded_run_id": ID}),
        )
        assert all(response.status_code == 409 for response in attempts)
        assert all(response.json()["detail"] == "Recorded execution is read-only." for response in attempts)
        assert client.get("/api/connectors").json()[1:] == [connector]
        assert client.get(live_asset).json()["imported_observations"] == [row]
        archive = client.get(f"/api/recorded-runs/{ID}")
        assert archive.status_code == 200 and row["id"] not in archive.text
        assert all("imported_observations" not in asset for asset in archive.json()["map"])


def test_recorded_sse_cursor_and_failed_attempt_retain_native_receipts(tmp_path):
    with TestClient(create_app(tmp_path / "solar.sqlite3")) as client:
        response = client.get(f"/api/recorded-runs/{ID}/events", params={"after": 7}, headers={"Last-Event-ID": "676"})
        assert response.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        source = json.loads((ORIGINAL / "sse-events.json").read_bytes())
        assert events == [row for row in source if row["id"] > 676]
        assert response.text.rstrip().endswith(": caught up")
        prefix = "/api/recorded-runs/sol12-live-diagnosis"
        recording = client.get(prefix).json()
        assert recording["outcome"] == "timed_out"
        task = recording["ledger"]["detail"]["tasks"][0]
        assert task["last_outcome"]["code"] == "timeout"
        assert [request["response_status"] for request in task["runtime_observed"]["requests"]] == ["completed", None]
        spans = client.get(f"{prefix}/artifacts/sdk-spans.json").json()
        assert {row["task_id"] for row in spans["traces"].values()} == {task["id"]}
        assert {row["trace_id"] for row in spans["spans"].values()} == set(spans["traces"])
        assert all("input" not in row and "output" not in row for row in spans["spans"].values())


def test_corrupt_recording_fails_before_starting_a_stream(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    damaged = evidence / "events.json"
    damaged.write_text("[]")
    index = json.loads(recorded_runs.INDEX.read_bytes())
    entry = next(run for run in index["runs"] if run["id"] == ID)
    event_ref = next(item for item in entry["artifacts"] if item["kind"] == "events")
    event_ref["path"] = damaged.name
    inventory = evidence / "index.json"
    inventory.write_text(json.dumps(index))
    monkeypatch.setattr(recorded_runs, "EVIDENCE", evidence)
    monkeypatch.setattr(recorded_runs, "INDEX", inventory)
    with TestClient(create_app(tmp_path / "solar.sqlite3")) as client:
        response = client.get(f"/api/recorded-runs/{ID}/events")
        assert response.status_code == 503
        assert response.json() == {"detail": "Recording artifact failed its integrity check."}


@pytest.mark.parametrize("kind", ["events", "case_ledger", "topology", "sdk_spans", "capture_metadata", "public_history"])
@pytest.mark.parametrize("broken", [b'{"private-marker":', b"[{}]"], ids=["malformed-json", "wrong-shape"])
def test_hash_matching_but_invalid_archive_returns_only_typed_503(tmp_path, monkeypatch, kind, broken):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    index = json.loads(recorded_runs.INDEX.read_bytes())
    run_id = "sol12-live-diagnosis" if kind in ("sdk_spans", "capture_metadata") else ID
    run = next(row for row in index["runs"] if row["id"] == run_id)
    index["runs"] = [run]
    topology = {"kind": "topology", "path": index["topology_path"], "sha256": index["topology_sha256"]}
    for ref in [topology, *run["artifacts"]]:
        source = recorded_runs.EVIDENCE / ref["path"]
        data = source.read_bytes()
        if ref["kind"] == kind:
            data = gzip.compress(broken) if source.suffix == ".gz" else broken
            ref["sha256"] = sha256(data).hexdigest()
        ref["path"] = source.name
        (evidence / source.name).write_bytes(data)
    index.update(topology_path=topology["path"], topology_sha256=topology["sha256"])
    inventory = evidence / "index.json"
    inventory.write_text(json.dumps(index))
    monkeypatch.setattr(recorded_runs, "EVIDENCE", evidence)
    monkeypatch.setattr(recorded_runs, "INDEX", inventory)
    prefix = f"/api/recorded-runs/{run_id}"
    paths = []
    if kind != "topology":
        artifact = next(row for row in run["artifacts"] if row["kind"] == kind)
        paths.append(f"{prefix}/artifacts/{artifact['id']}")
    if kind in ("events", "case_ledger", "topology"):
        paths.append(prefix)
    if kind == "events":
        paths.insert(0, f"{prefix}/events")
    with TestClient(create_app(tmp_path / "solar.sqlite3"), raise_server_exceptions=False) as client:
        for path in paths:
            response = client.get(path)
            assert response.status_code == 503, path
            assert response.headers["content-type"] == "application/json"
            assert response.json() == {"detail": "Recording artifact is unavailable."}


def test_string_recordings_preserve_attempts_and_authorized_pixels(tmp_path):
    with TestClient(create_app(tmp_path / "solar.sqlite3")) as client:
        opened = {}
        for attempt in (1, 2):
            path = f"/api/recorded-runs/sol13-attempt-{attempt}"
            response = client.get(path)
            assert response.status_code == 200
            run = opened[attempt] = response.json()
            image, = [item for item in run["artifacts"] if item["kind"] == "image"]
            frame = client.get(path + "/artifacts/" + image["id"])
            assert frame.status_code == 200 and sha256(frame.content).hexdigest() == image["sha256"]
            assert any(snapshot["asset"]["id"] == "B02-I01-M04-S01" for snapshot in run["map"])
            assert client.get(path + "/artifacts/frozen.v1.json").status_code == 404
        assert opened[1]["ledger"]["detail"]["recovery"] == []
        accepted = opened[2]["ledger"]["detail"]
        assert accepted["stage"] == "resolved"
        assert accepted["recovery"][0]["contract"]["draft"]["asset_id"] == "B02-I01-M04"
        assert accepted["recovery"][0]["verdict"]["window"]["status"] == "recovered"
        transitions = [event["payload"].get("inspection_transition") for event in opened[2]["events"]
                       if event["payload"].get("inspection_job_id") == accepted["recovery"][0]["service"]["id"]]
        assert [step for step in transitions if step in {"attending", "completed", "returned"}] == [
            "attending", "completed", "returned",
        ]
