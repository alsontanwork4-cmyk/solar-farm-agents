import json
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import ExportWindow, InverterWindow, IrradianceReference, StringWindow, WeatherGap, weather_drop_demo
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually
from tests.test_manager_decisions import decision_reply
from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, command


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


def weather_policy(requests, before_close=None):
    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        instruction = body["instructions"]
        has_result = any(item.get("type") == "function_call_output" for item in body["input"])
        checkpoint = body["input"][0]["content"]
        if instruction.startswith("FARM MANAGER DECISION"):
            facts = json.loads(checkpoint)
            if before_close and not has_result and facts.get("verification", {}).get("verdict") == "consistent":
                await before_close(facts)
            if not has_result:
                return tool_response(1, "compare_action_options")
            verdict = facts.get("verification")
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
        output = result_from(body)
        result = assessment(output["evidence_id"])
        if "episode_id" in output["data"]:
            result["findings"] = "Compare the affected blocks with the independent irradiance observations and controller limits."
            result["hypotheses"][0]["cause"] = "Correlated irradiance change"
        return answer_response(5, result)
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
        diagnostics = closed["tasks"][0]
        assert diagnostics["operator_request"]["question"] == "Investigate this production drop"
        checkpoint = diagnostics["checkpoint"]
        assert all(term not in checkpoint for term in ("cloud_windows", "poa_fraction", "frozen.v1", "injected_cause"))
        tool, = diagnostics["runtime_observed"]["tools"]
        assert tool["status"] == "ok" and tool["evidence"]["affected_blocks"] == ["B01", "B02", "B03", "B04"]
        lesson = memory_outcome(client, closed["id"])
        assert lesson["verdict_id"] == verdict["id"]
        assert lesson["closure_decision_id"] == closed["decisions"][-1]["id"]
        assert lesson["affected_footprint"] == tool["evidence"]["affected_blocks"]
        from evaluation.sol15.live_capture import read_history

        history, _ = read_history(client, "weather-drop", case["run_id"], 510, 541, lesson["affected_footprint"])
        assert [item["tick"] for item in history["frames"]] == list(range(510, 542))
        assert all(sum(item["channel"] == "ac_power" for item in frame["observations"]) == 32 for frame in history["frames"])
        new_run = command(client, "reset", clock(client)).raise_for_status().json()
        assert new_run["run_id"] != case["run_id"]
        profile = client.get("/api/agents/platform_engineer/profile", params={"case_id": case["id"]}).json()
        assert profile["checkpoint"] is None
        historical, = [fact for fact in profile["memory"]["facts"] if fact["case_id"] == case["id"]]
        assert historical["run_id"] == case["run_id"] and historical["validity"] == "historical_outcome"


def memory_outcome(client, case_id):
    profile = client.get("/api/agents/platform_engineer/profile", params={"case_id": case_id})
    body = profile.raise_for_status().json()
    return next((fact for fact in body["memory"]["facts"] if fact["case_id"] == case_id), None)


def advance_until(client, wall, target):
    """Advance short interactive increments so an intervening case can take its inference turn."""
    end = monotonic() + 24
    current = clock(client)
    if current["state"] == "ready":
        current = command(client, "start", current).raise_for_status().json()
    while current["tick"] < target and monotonic() < end:
        if not current.get("diagnostic_hold_task_id"):
            wall.seconds += 1
        sleep(.12)
        current = clock(client)
    assert current["tick"] >= target, current
    return current


@pytest.mark.parametrize(("variant", "changes", "expected_reason"), [
    ("missing_ghi", {"weather_gaps": (WeatherGap(channel="ghi", start_tick=526, end_tick=575, quality="missing"),)},
     "untrusted_independent_references"),
    ("shared_bias", {"poa_east": IrradianceReference(bias=-.15, noise=0),
                     "poa_west": IrradianceReference(bias=-.15, noise=0)}, "untrusted_independent_references"),
    ("disagreement", {"poa_west": IrradianceReference(bias=-.20, noise=0)}, "untrusted_independent_references"),
    ("curtailment", {"export_limits": (ExportWindow(start_tick=527, end_tick=575, limit_kw=1000),)},
     "controller_unavailable_or_limited"),
    ("incomplete", {"weather_gaps": (WeatherGap(channel="ghi", start_tick=541, end_tick=575, quality="stale"),)},
     "untrusted_independent_references"),
])
def test_unqualified_observations_leave_bounded_gate_inconclusive(tmp_path, monkeypatch, variant, changes, expected_reason):
    scope_proxy(monkeypatch)
    wall, requests = WallClock(), []
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=weather_drop_demo(**changes),
                     platform_transport=httpx.MockTransport(weather_policy(requests)), manager_enabled=True)
    with TestClient(app) as client:
        state = advance_until(client, wall, 526)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        case = request_drop(client, state, episode, variant)
        path = f"/api/cases/{case['id']}"
        get_detail = lambda: client.get(path).raise_for_status().json()
        waiting = eventually(get_detail, lambda row: row["stage"] == "awaiting_verification")
        assert waiting["decisions"][0]["next_trigger"]["kind"] == "verification_result"
        advance_until(client, wall, state["tick"] + 45)
        result = eventually(get_detail, lambda row: len(row["decisions"]) == 2)
        gate, = result["recovery"]
        assert gate["verdict"]["trigger"] == "expired" and gate["verdict"]["window"]["status"] == "inconclusive"
        post = gate["verdict"]["window"]["post_evidence"]
        assert any(expected_reason in row["sample"]["weather"]["reasons"] for row in post)
        assert sum(row["pi"] is not None for row in post) == (540 - state["tick"] if variant == "incomplete" else 0)
        if variant in ("missing_ghi", "incomplete"):
            ghi = next(sample for row in post for sample in row["sample"]["weather"]["references"]
                       if sample["channel"] == "ghi" and sample["quality"] != "good")
            assert (ghi["value"] is None and ghi["observed_at_farm"] is None) if variant == "missing_ghi" else (
                ghi["value"] is not None and ghi["observed_at_farm"] != ghi["scheduled_at_farm"])
        assert gate["interpretation"]["finding"] == "insufficient_evidence"
        assert result["stage"] != "resolved" and result["decisions"][-1]["next_trigger"]["kind"] == "operator_review"
        assert not memory_outcome(client, case["id"])
        assert client.get(path + "/inspections").json()["jobs"] == []


@pytest.mark.parametrize(("fixture", "fault_asset", "fault_rule"), [
    (weather_drop_demo(inverter_windows=(InverterWindow(asset_id="B02-I01", tripped=True,
                                                         start_tick=526, end_tick=528),)), "B02-I01", "alarm"),
    (weather_drop_demo(string_windows=(StringWindow(asset_id="B02-I01-M04-S01", health=.58,
                                                      start_tick=526, end_tick=565),)), "B02-I01-M04", "loss"),
])
def test_cloud_with_local_fault_retains_equipment_case_and_blocks_broad_closure(tmp_path, monkeypatch, fixture, fault_asset, fault_rule):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                     platform_transport=httpx.MockTransport(weather_policy([])), manager_enabled=True)
    with TestClient(app) as client:
        state = advance_until(client, wall, 526)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        weather = request_drop(client, state, episode)
        path = f"/api/cases/{weather['id']}"
        advance_until(client, wall, 544)
        result = eventually(lambda: client.get(path).json(), lambda row: len(row["decisions"]) == 2)
        cases = client.get("/api/cases").json()["cases"]
        assert [case["id"] for case in cases if case["category"] == "weather"] == [weather["id"]]
        equipment = [case for case in cases if case["category"] == "equipment"]
        assert {case["asset_id"] for case in equipment} == {fault_asset}
        local = client.get(f"/api/cases/{equipment[0]['id']}").json()
        assert local["stage"] != "resolved" and fault_rule in {item["rule"] for item in local["evidence"]}
        gate, = result["recovery"]
        assert gate["verdict"]["window"]["status"] == "inconclusive"
        assert any(equipment[0]["id"] in reason for reason in gate["verdict"]["window"]["limitations"])
        assert not memory_outcome(client, weather["id"])
