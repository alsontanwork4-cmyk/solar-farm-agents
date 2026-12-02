import asyncio
import json
import os
from pathlib import Path
from threading import Event
from urllib.parse import quote

import httpx
import pytest

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.platform_config import PlatformLimits
from tests.test_events import replay, serve
from tests.test_inspection_jobs import eventually
from tests.test_operations import answer, decode_prompt
from tests.test_persona_dms import dm, path, send
from tests.test_platform_diagnosis import result_from, scope_proxy, tool_response


CONFIG = {
    "name": "Training meter",
    "kind": "telemetry",
    "format": "csv",
    "provenance": "synthetic",
    "source_reference": "Operator training fixture",
    "mapping": {"asset": "meter", "measured_at": "time", "value": "reading",
                "unit": "units", "metric": "power_ac", "timezone": "Asia/Kuala_Lumpur",
                "asset_ids": {"export": "GRID-01"}},
}
CSV = "meter,time,reading,units\nexport,2026-12-02T13:00:00,2500,W\n"


def create(client, config=CONFIG):
    response = client.post("/api/connectors", json=config)
    assert response.status_code == 201, response.text
    return response.json()


def test_csv_preview_enable_farm_evidence_and_tombstone(tmp_path):
    app = create_app(tmp_path / "farm.sqlite", platform_enabled=False)
    with TestClient(app) as client:
        initial = client.get("/api/farm/snapshot", params={"asset_id": "GRID-01"}).json()
        connector = create(client)
        base = f"/api/connectors/{connector['id']}"
        assert not connector["enabled"] and connector["health"] == "untested"
        assert client.patch(base, json={"revision": 1, "enabled": True}).json()["detail"]["code"] == "test_required"
        preview = client.post(base + "/test?config_revision=1", content=CSV).json()
        assert preview["issues"] == [] and preview["row_count"] == 1
        assert preview["observations"][0]["value"] == 2.5
        assert preview["observations"][0]["measured_at"].startswith("2026-12-02T05:00:00")
        assert client.get("/api/farm/snapshot", params={"asset_id": "GRID-01"}).json()["imported_observations"] == []
        assert client.patch(base, json={"revision": preview["revision"], "enabled": True}).json()["detail"]["code"] == "access_required"
        saved = client.patch(base, json={"revision": preview["revision"], "enabled": True,
                                        "resources": ["GRID-01"],
                                        "grants": [{"role": "platform_engineer", "identities": ["alice"]}]}).json()
        assert saved["enabled"] and saved["health"] == "healthy" and saved["ingestion"]["row_count"] == 1
        current = client.get("/api/farm/snapshot", params={"asset_id": "GRID-01"}).json()
        assert current["observations"] == initial["observations"]
        row, = current["imported_observations"]
        assert row["configuration_revision"] == 1 and row["source_id"] == connector["id"]
        assert row["provenance"] == "synthetic" and row["unit"] == "kW"
        url = f"/api/evidence/{quote(row['id'], safe='')}/content"
        assert client.get(url).json() == row
        assert client.get(url, params={"demo_persona_id": "bob"}).status_code == 404
        assert client.delete(base, params={"revision": saved["revision"]}).status_code == 204
        assert client.get(url).status_code == 404
        assert client.get("/api/farm/observations", params={"source_id": connector["id"], "asset_id": "GRID-01"}).json()["detail"]["code"] == "source_unavailable"


def enable(client, *, identities=("alice",), config=CONFIG, payload=CSV, resources=("GRID-01",)):
    connector = create(client, config)
    base = f"/api/connectors/{connector['id']}"
    tested = client.post(base + "/test?config_revision=1", content=payload).json()
    assert tested["passed"], tested
    response = client.patch(base, json={"revision": tested["revision"], "enabled": True, "resources": resources,
                            "grants": [{"role": "platform_engineer", "identities": identities}]})
    assert response.status_code == 200, response.text
    return response.json()


def test_json_weather_preview_bounded_upload_and_stale_edits(tmp_path):
    config = {
        **CONFIG, "name": "Archived weather", "kind": "weather", "format": "json", "provenance": "public",
        "source_reference": "Public weather archive example",
        "mapping": {"asset": "station", "measured_at": "measured", "captured_at": "captured", "value": "reading",
                    "unit": "unit", "quality": "quality", "metric": "temperature", "timezone": "America/New_York"},
    }
    row = {"station": "WX-01", "measured": "2024-11-03T01:30:00-04:00", "captured": "2024-11-03T02:00:00-05:00",
           "reading": 68, "unit": "°F", "quality": "good"}
    with TestClient(create_app(tmp_path / "farm.sqlite", platform_enabled=False)) as client:
        denied = client.post("/api/connectors?demo_persona_id=bob", json=config)
        assert denied.status_code == 403 and denied.json()["detail"]["code"] == "operator_required"
        connector = create(client, config)
        base = f"/api/connectors/{connector['id']}"
        malformed = [
            {**row, "unit": "C/F"},
            {**row, "measured": "2024-11-03T01:30:00"},
            {**row, "station": "UNMAPPED"},
            {**row, "measured": "2024-11-03T01:30:00+00:60"},
            {**row, "measured": "2024-11-03T01:30:00-06:00"},
        ]
        response = client.post(base + "/test?config_revision=1", content=json.dumps(malformed))
        assert [(issue["row"], issue["code"]) for issue in response.json()["issues"]] == [
            (1, "invalid_unit"), (2, "ambiguous_timestamp"), (3, "invalid_asset"),
            (4, "invalid_timestamp"), (5, "timezone_conflict"),
        ]
        limit = client.post(base + "/test?config_revision=1", content=json.dumps([row] * 501))
        assert limit.json()["issues"][0]["code"] == "row_limit"
        large = client.post(base + "/test?config_revision=1", content=b"x" * (128 * 1024 + 1))
        assert large.status_code == 413 and large.json()["detail"]["code"] == "upload_limit"
        valid = [row, {**row, "measured": "2024-11-03T01:30:00-05:00", "reading": None, "quality": "missing"}]
        preview = client.post(base + "/test?config_revision=1", content=json.dumps(valid)).json()
        good, missing = preview["observations"]
        assert preview["passed"] and good["value"] == 20 and good["original_value"] == 68
        assert good["quality"] == "stale" and good["reported_quality"] == "good"
        assert good["measured_at"] == "2024-11-03T05:30:00Z" and good["captured_at"] == "2024-11-03T07:00:00Z"
        assert good["retrieved_at"] == preview["tested_at"] and good["measured_at_original"] == row["measured"]
        assert missing["value"] is None and missing["quality"] == "missing"
        stale_edit = client.patch(base, json={"revision": connector["revision"], "config": config})
        assert stale_edit.status_code == 409 and stale_edit.json()["detail"]["code"] == "stale_configuration"
        grants = [{"role": "platform_engineer", "identities": ["alice", "bob"]}]
        registry = client.patch(base, json={"revision": preview["revision"], "enabled": True,
                                "grants": grants, "resources": ["WX-01"]}).json()
        observed = client.get("/api/farm/observations?demo_persona_id=bob", params={
            "source_id": connector["id"], "asset_id": "WX-01", "start": "2024-11-03T05:30:00Z", "end": "2024-11-03T06:30:00Z",
        }).json()["observations"]
        assert observed == [good]
        invalid_interval = client.get("/api/farm/observations", params={
            "source_id": connector["id"], "asset_id": "WX-01", "start": "0001-01-01T00:00:00+23:59",
        })
        assert invalid_interval.status_code == 422 and invalid_interval.json()["detail"]["code"] == "invalid_interval"
        edited = client.patch(base, json={
            "revision": registry["revision"], "config": {**config, "mapping": {**config["mapping"], "max_age_seconds": 60}},
        }).json()
        assert not edited["enabled"] and edited["configuration_revision"] == 2 and edited["last_test"] is None
        assert edited["ingestion"] == registry["ingestion"]
        assert client.post(base + "/test?config_revision=1", content=json.dumps(valid)).status_code == 409
        denied_enable = client.patch(base, json={"revision": edited["revision"], "enabled": True})
        assert denied_enable.status_code == 409 and denied_enable.json()["detail"]["code"] == "test_required"
        revised = client.post(base + "/test?config_revision=2", content=json.dumps(valid)).json()
        assert revised["passed"] and revised["observations"][0]["id"] != good["id"]
        assert client.patch(base, json={"revision": revised["revision"], "enabled": True, "resources": ["WX-01"]}).json()["enabled"]
        exact = client.get(f"/api/evidence/{good['id']}/content").json()
        assert exact["configuration_revision"] == 1 and exact == good


def test_sdk_snapshot_scope_revocation_receipts_and_history(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    waiting, release = Event(), Event()
    source_id = ""
    earlier_id = ""
    evidence_id = ""
    seen = {}

    async def proxy(request):
        body = json.loads(request.content)
        protected = decode_prompt(body)["Current attributed request and protected context"]
        question = protected["request"]["text"]
        tools = {tool["name"] for tool in body["tools"]}
        output = any(item.get("type") == "function_call_output" for item in body["input"])
        if not output:
            seen[question] = {"tools": tools, "input": json.dumps(body["input"])}
            if question == "Hold before the read.":
                waiting.set()
                await asyncio.to_thread(release.wait, 6)
            if question == "Find the earlier reading.":
                return tool_response(1, "search_history", json.dumps({"message_id": earlier_id}))
            if question == "Exact evidence.":
                return tool_response(1, "get_snapshot_evidence", json.dumps({
                    "source_id": source_id, "asset_id": "GRID-01", "evidence_id": evidence_id,
                }))
            if question in ("Authorized reading.", "Hold before the read.", "Sibling asset."):
                asset_id = "WX-01" if question == "Sibling asset." else "GRID-01"
                return tool_response(1, "get_snapshot_evidence", json.dumps({"source_id": source_id, "asset_id": asset_id}))
            return answer(1, "No observation requested.")
        result = result_from(body)
        seen[question]["result"] = result
        if result["status"] == "ok" and "observations" in result["data"]:
            row = result["data"]["observations"][0]
            return answer(2, f"Imported snapshot measured {row['value']} {row['unit']}. Evidence {row['id']}.")
        return answer(2, "No available observation.")

    app = create_app(tmp_path / "farm.sqlite", platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        connector = enable(client)
        source_id = connector["id"]
        base = f"/api/connectors/{source_id}"
        platform = dm(client, "alice", "platform_engineer")
        def post(question, thread=platform, persona="alice", **fields):
            receipt = send(client, persona, thread, question.split(" ")[0].rstrip("."), question, **fields)
            assert receipt.status_code == 202, receipt.text
            return receipt.json()

        def terminal(receipt, thread=platform, persona="alice"):
            return eventually(
                lambda: client.get(path(thread), params={"message_ids": receipt["message_id"], "demo_persona_id": persona}).json()["turns"],
                lambda turns: turns and turns[0]["task"]["state"] in ("done", "blocked"),
            )[0]

        valid = post("Authorized reading.", asset_id="GRID-01")
        earlier_id = valid["message_id"]
        valid_turn = terminal(valid)
        assert valid_turn["task"]["state"] == "done", valid_turn
        assert "2.5 kW" in valid_turn["reply"]["text"]
        evidence_id = seen["Authorized reading."]["result"]["data"]["observations"][0]["id"]
        exact_turn = terminal(post("Exact evidence.", asset_id="GRID-01"))
        assert exact_turn["task"]["state"] == "done"
        assert seen["Exact evidence."]["result"]["data"]["observations"] == [client.get(f"/api/evidence/{evidence_id}/content").json()]
        wrong_asset = terminal(post("Sibling asset.", asset_id="GRID-01"))
        assert wrong_asset["runtime_observed"]["tools"][0]["code"] == "out_of_scope"
        for persona, role, question, asset_id in (
            ("bob", "platform_engineer", "Bob is outside the grant.", "GRID-01"),
            ("alice", "field_ops_manager", "Field Ops has no read grant.", "GRID-01"),
            ("alice", "platform_engineer", "Assigned only weather.", "WX-01"),
        ):
            thread = dm(client, persona, role)
            terminal(post(question, thread, persona, asset_id=asset_id), thread, persona)
            assert "get_snapshot_evidence" not in seen[question]["tools"]
            assert evidence_id not in seen[question]["input"]

        shared = client.patch(base, json={"revision": connector["revision"],
                              "grants": [{"role": "platform_engineer", "identities": ["alice", "bob"]}]}).json()
        bob_platform = dm(client, "bob", "platform_engineer")
        held = post("Hold before the read.", bob_platform, "bob", asset_id="GRID-01")
        assert waiting.wait(6)
        try:
            changed = client.patch(base, json={"revision": shared["revision"],
                                   "grants": [{"role": "platform_engineer", "identities": ["bob"]}]}).json()
            assert changed["enabled"]
            assert client.get(path(platform), params={"message_ids": earlier_id}).json()["turns"] == []
            assert client.get(f"/api/evidence/{evidence_id}/content").status_code == 404
            disabled = client.patch(base, json={"revision": changed["revision"], "enabled": False}).json()
            assert not disabled["enabled"]
        finally:
            release.set()
        stale = terminal(held, bob_platform, "bob")
        assert stale["runtime_observed"]["tools"][0]["code"] == "source_unavailable"
        assert "observations" not in seen["Hold before the read."]["result"]
        denied_history = terminal(post("Find the earlier reading.", asset_id="GRID-01"))
        assert denied_history["task"]["state"] == "done"
        assert seen["Find the earlier reading."]["result"]["data"]["matches"] == []
        assert evidence_id not in seen["Find the earlier reading."]["input"]
        restored = client.patch(base, json={"revision": disabled["revision"], "enabled": True,
                                "grants": [{"role": "platform_engineer", "identities": ["alice"]}]}).json()
        assert restored["enabled"]
        assert client.get(path(platform), params={"message_ids": earlier_id}).json()["turns"][0]["reply"] == valid_turn["reply"]
        assert client.get(f"/api/evidence/{evidence_id}/content").json()["id"] == evidence_id


def test_transitive_snapshot_use_is_fenced_in_live_and_resumed_transcripts(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    started, canceled = Event(), Event()
    source_id = earlier_id = ""
    found = []

    async def proxy(request):
        body = json.loads(request.content)
        question = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if question == "Hold derived response.":
            assert "Derived reading 2.5 kW" in json.dumps(body["input"])
            started.set()
            try:
                await asyncio.sleep(15)
            except asyncio.CancelledError:
                canceled.set()
                raise
            return answer(5, "Late snapshot claim.")
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return (tool_response(1, "get_snapshot_evidence", json.dumps({"source_id": source_id, "asset_id": "GRID-01"}))
                    if question == "Read meter." else tool_response(1, "search_history", json.dumps({"message_id": earlier_id})))
        data = result_from(body)["data"]
        if "matches" in data:
            found.extend(data["matches"])
            return answer(4, "Derived reading 2.5 kW.")
        row = data["observations"][0]
        return answer(2, f"Snapshot: {row['value']} {row['unit']}; evidence {row['id']}.")

    app = create_app(tmp_path / "farm.sqlite", platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        connector = enable(client)
        source_id = connector["id"]
        thread = dm(client, "alice", "platform_engineer")

        def lookup(receipt):
            return client.get(path(thread), params={"message_ids": receipt["message_id"]}).json()["turns"]

        read = send(client, "alice", thread, "direct", "Read meter.", asset_id="GRID-01").json()
        earlier_id = read["message_id"]
        done = lambda turns: turns and turns[0]["task"]["state"] == "done"
        eventually(lambda: lookup(read), done)
        copy = send(client, "alice", thread, "derived", "Look up the meter reading.", asset_id="GRID-01").json()
        eventually(lambda: lookup(copy), done)
        assert "2.5 kW" in found[0][1]["text"]
        before = replay(port)
        assert "Derived reading 2.5 kW" in json.dumps(before)
        assert "Derived reading 2.5 kW" not in json.dumps(replay(port, "bob"))
        held = send(client, "alice", thread, "held-derived", "Hold derived response.", asset_id="GRID-01").json()
        assert started.wait(6)
        base = f"/api/connectors/{source_id}"
        removed_grant = client.patch(base, json={"revision": connector["revision"], "grants": []})
        assert removed_grant.status_code == 200 and removed_grant.json()["enabled"]
        assert canceled.wait(6)
        for receipt in (read, copy, held):
            assert lookup(receipt) == []
        resumed = json.dumps(replay(port, "alice", last_id=2))
        assert earlier_id not in resumed and copy["message_id"] not in resumed and held["message_id"] not in resumed
        restored = client.patch(base, json={
            "revision": removed_grant.json()["revision"], "grants": connector["grants"],
        })
        assert restored.status_code == 200
        formerly_held = eventually(lambda: lookup(held), lambda turns: turns and turns[0]["task"]["state"] == "blocked")[0]
        assert formerly_held["task"]["code"] == "source_revoked" and formerly_held["reply"] is None
        assert lookup(copy)[0]["reply"]["text"] == "Derived reading 2.5 kW."


def test_registry_survives_restart_and_simulator_actions_require_an_assignment(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    path_to_store = tmp_path / "farm.sqlite"
    with TestClient(create_app(path_to_store, platform_enabled=False)) as client:
        snapshot = client.get("/api/farm/snapshot").json()
        connector = enable(client)
        base = f"/api/connectors/{connector['id']}"
        change = client.patch(base, json={"revision": connector["revision"], "grants": [
            {"role": "field_ops_manager", "identities": ["alice"]},
        ]})
        assert change.status_code == 200
        connector = change.json()
        assert client.get("/api/farm/snapshot").json() == snapshot

    advertised = set()

    def proxy(request):
        body = json.loads(request.content)
        advertised.update(tool["name"] for tool in body["tools"])
        return tool_response(1, "request_inspection")

    app = create_app(path_to_store, platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        simulator, restored = client.get("/api/connectors").json()
        assert restored == connector
        assert simulator["id"] == "solar-simulator" and simulator["resources"] == ["FARM-01"]
        assert {grant["role"]: bool(grant["assigned_actions"]) for grant in simulator["grants"]} == {
            "farm_manager": False, "platform_engineer": False, "field_ops_manager": True,
        }
        thread = dm(client, "alice", "field_ops_manager")
        receipt = send(client, "alice", thread, "no-assignment", "Schedule a simulated inspection from this chat.",
                       asset_id="GRID-01").json()
        turn = eventually(
            lambda: client.get(path(thread), params={"message_ids": receipt["message_id"]}).json()["turns"],
            lambda turns: turns and turns[0]["task"]["state"] == "blocked",
        )[0]
        assert "get_snapshot_evidence" in advertised and "request_inspection" not in advertised
        assert turn["runtime_observed"]["tools"][0]["code"] == "out_of_scope"
        assert client.get("/api/cases").json()["cases"] == []
        after = client.get("/api/farm/snapshot").json()
        assert {key: value for key, value in after.items() if key != "revision"} == {
            key: value for key, value in snapshot.items() if key != "revision"
        }


@pytest.mark.skipif(os.getenv("SOLAR_LIVE_SNAPSHOT") != "1", reason="Opt in to local CLI Proxy usage")
def test_cli_proxy_snapshot_receipt(tmp_path):
    app = create_app(
        tmp_path / "farm.sqlite", platform_enabled=False,
        platform_limits=PlatformLimits(root_turns=2, root_tools=1, root_seconds=120, response_reserve=600),
    )
    with TestClient(app) as client:
        connector = enable(client)
        thread = dm(client, "alice", "platform_engineer")
        question = (
            f"Call get_snapshot_evidence exactly once for source_id {connector['id']} and asset_id GRID-01, limit 1. "
            "Report the imported value with its unit, whether it is a snapshot, and the exact observation ID. "
            "Keep the answer to two short sentences."
        )
        response = send(client, "alice", thread, "real-snapshot", question, asset_id="GRID-01")
        assert response.status_code == 202, response.text
        receipt = response.json()
        output = eventually(
            lambda: client.get(path(thread), params={"message_ids": receipt["message_id"]}).json()["turns"],
            lambda turns: turns and turns[0]["task"]["state"] in ("done", "blocked"), seconds=125,
        )[0]
        where = Path(os.environ.get("SOLAR_SNAPSHOT_EVIDENCE", ".scratch/sol22/cli-proxy.json"))
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n")
        assert output["task"]["state"] == "done", output["task"]
        tool, = output["runtime_observed"]["tools"]
        assert tool["operation"] == "get_snapshot_evidence" and tool["status"] == "ok"
        row, = tool["evidence"]["observations"]
        assert (row["value"], row["unit"], row["source_kind"]) == (2.5, "kW", "snapshot")
        reply = output["reply"]["text"]
        assert "2.5" in reply and "kW" in reply and "snapshot" in reply.lower() and row["id"] in reply
        assert len(output["runtime_observed"]["requests"]) == 2
        assert all(item["usage"]["total_tokens"] > 0 and item["image_count"] == 0
                   for item in output["runtime_observed"]["requests"])
