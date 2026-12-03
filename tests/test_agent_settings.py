"""Operator settings through HTTP, persisted workspace and Responses boundaries."""

from fastapi.testclient import TestClient

from backend.api import create_app
from tests.test_replay import WallClock


def test_agent_documents_and_tools_persist_per_role_with_revision_conflicts(tmp_path):
    database = tmp_path / "farm.sqlite3"
    route = "/api/agents/farm_manager/settings"
    with TestClient(create_app(database, monotonic=WallClock(), platform_enabled=False)) as client:
        response = client.get(route)
        assert response.status_code == 200
        settings = response.json()
        assert "coordinate" in settings["soul"].lower()
        assert settings["revision"] == 0
        patch = {"revision": 0, "soul": "You are Sunny, the farm coordinator.",
                 "memory": "The east gate is the crew meeting point.", "disabled_tools": ["search_history"]}
        saved = client.patch(route, json=patch)
        assert saved.status_code == 200
        assert saved.json()["revision"] == 1
        assert client.patch(route, json=patch).status_code == 409
        assert client.patch(route, params={"demo_persona_id": "bob"}, json={**patch, "revision": 1}).status_code == 403
        assert client.patch(route, json={**patch, "revision": 1, "disabled_tools": ["run_shell"]}).status_code == 422
        assert client.get("/api/agents/platform_engineer/settings").json()["memory"] == ""
    with TestClient(create_app(database, monotonic=WallClock(), platform_enabled=False)) as client:
        saved = client.get(route).json()
        assert saved["soul"] == patch["soul"] and saved["memory"] == patch["memory"]
        assert saved["disabled_tools"] == ["search_history"]
        profile = client.get("/api/agents/farm_manager/profile").json()
        assert profile["soul"]["text"] == patch["soul"]
        assert "search_history" not in profile["tools"]


def test_saved_settings_reach_real_sdk_prompt_and_subtract_tools_only_for_that_agent(tmp_path, monkeypatch):
    import json

    import httpx

    from tests.test_inspection_jobs import eventually
    from tests.test_operations import answer
    from tests.test_persona_dms import dm, read_turn, send
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        return answer(len(requests), "Settings received.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=WallClock(), platform_enabled=False,
                               operations_transport=httpx.MockTransport(proxy))) as client:
        response = client.patch("/api/agents/farm_manager/settings", json={
            "revision": 0, "soul": "You are Sunny. Answer concisely.",
            "memory": "The east gate is the crew meeting point.", "disabled_tools": ["search_history", "consult_peer"],
        })
        assert response.status_code == 200
        for role in ("farm_manager", "platform_engineer"):
            thread = dm(client, "alice", role)
            receipt = send(client, "alice", thread, f"settings-{role}", "Describe your role.").json()
            eventually(lambda thread=thread, receipt=receipt: read_turn(client, thread, receipt), lambda turn: turn["task"]["state"] == "done")
        assert "You are Sunny." in requests[0]["instructions"]
        assert "east gate" in requests[0]["instructions"]
        assert "read-only conversation response" in requests[0]["instructions"]
        assert not {"search_history", "consult_peer"} & {tool["name"] for tool in requests[0]["tools"]}
        assert "Sunny" not in requests[1]["instructions"]
        assert {"search_history", "consult_peer"} <= {tool["name"] for tool in requests[1]["tools"]}
