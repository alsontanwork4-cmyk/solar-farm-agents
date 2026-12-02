import json

import httpx
from fastapi.testclient import TestClient

from backend.api import create_app
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually
from tests.test_manager_decisions import decision_reply
from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, tool_response
from tests.test_replay import WallClock, clock


def test_weather_preset_waits_for_attributed_operator_request_and_reuses_case(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLAR_DEMO_SCENARIO", "weather-drop")
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=False)) as client:
        assert clock(client)["scenario_id"] == "weather-drop"
        state = replay_to(client, wall, 526)
        queue = client.get("/api/cases").json()
        assert queue["cases"] == []
        episode, = queue["weather_episodes"]
        assert len(episode["affected_blocks"]) == 4
        url = f"/api/cases/weather/{episode['id']}/investigations"
        for command_id in ("operator-weather-request", "operator-weather-request", "another-click"):
            response = client.post(url, json={
                "run_id": state["run_id"], "version": state["version"], "command_id": command_id,
            })
            assert response.status_code == 202, response.text
        case, = client.get("/api/cases").json()["cases"]
        detail = client.get(f"/api/cases/{case['id']}").json()
        request, = [item for item in detail["evidence"] if item["rule"] == "operator_request"]
        assert "requested investigation of this production drop" in request["summary"]
        assert case["weather_episode_id"] == episode["id"]
        assert case["budget_id"] == response.json()["budget_id"]
        task, = detail["tasks"]
        assert task["recipient"] == "platform_engineer"


def request_drop(client, state, episode, command_id="operator-weather-request"):
    return client.post(f"/api/cases/weather/{episode['id']}/investigations", json={
        "run_id": state["run_id"], "version": state["version"], "command_id": command_id,
    }).raise_for_status().json()


def weather_policy(requests):
    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        instruction = body["instructions"]
        has_result = any(item.get("type") == "function_call_output" for item in body["input"])
        checkpoint = body["input"][0]["content"]
        if instruction.startswith("FARM MANAGER DECISION"):
            if not has_result:
                return tool_response(1, "compare_action_options")
            verdict = json.loads(checkpoint).get("verification")
            if verdict and verdict["verdict"] == "consistent":
                return answer_response(2, decision_reply(body, "close", evidence_ids=[verdict["verdict_id"]],
                                                         rationale="The interpreted, scoped weather gate supports closure."))
            return answer_response(2, decision_reply(body))
        if instruction.startswith("Act as Platform Engineer. Interpret"):
            verdict = json.loads(checkpoint.split("\n", 1)[1])["verification"]
            return answer_response(3, {
                "contract_id": verdict["contract_id"], "verdict_id": verdict["verdict_id"],
                "calculation_id": verdict["calculation"]["id"], "finding": verdict["allowed_finding"],
                "evidence_ids": [verdict["verdict_id"]], "next_test": next(iter(verdict["allowed_next_tests"]), None),
            })
        if not has_result:
            return tool_response(4, "reconcile_irradiance")
        return answer_response(5, assessment(result_from(body)["evidence_id"]))
    return proxy


def test_sdk_manager_waits_for_code_and_interpretation_then_closes_without_work(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    monkeypatch.setenv("SOLAR_DEMO_SCENARIO", "weather-drop")
    wall, requests = WallClock(), []
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall,
                     platform_transport=httpx.MockTransport(weather_policy(requests)), manager_enabled=True)
    with TestClient(app) as client:
        state = replay_to(client, wall, 526)
        queue = client.get("/api/cases").json()
        assert queue["cases"] == [] and requests == []
        case = request_drop(client, state, queue["weather_episodes"][0])
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).raise_for_status().json()
        waiting = eventually(detail, lambda row: bool(row["decisions"]))
        assert waiting["stage"] == "awaiting_verification"
        window, = waiting["recovery"]
        assert window["verdict"] is None and window["service"] is None
        assert waiting["decisions"][0]["next_trigger"]["kind"] == "verification_result"
        replay_to(client, wall, 541)
        closed = eventually(detail, lambda row: row["stage"] == "resolved", seconds=10)
        window, = closed["recovery"]
        verdict = window["verdict"]
        assert verdict["window"]["status"] == "consistent"
        assert verdict["window"]["calculation"]["n_eff_post"] == 15
        assert window["interpretation"]["verdict_id"] == verdict["id"]
        assert closed["decisions"][-1]["evidence_ids"] == [verdict["id"]]
        assert closed["milestones"]["returned_to_service_at"] is None
        work = client.get(path + "/inspections").raise_for_status().json()
        assert work["jobs"] == work["assignments"] == []
