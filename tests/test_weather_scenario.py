import json
import asyncio
from datetime import datetime, timedelta
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import CloudWindow, ExportWindow, InverterWindow, IrradianceReference, StringWindow, WeatherGap, weather_drop_demo
from tests.test_case_queue import replay_to
from tests.test_case_steering import case_command
from tests.test_inspection_jobs import eventually
from tests.test_manager_decisions import decision_reply
from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, command, observations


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
        work = client.get(f"/api/cases/{case['id']}/inspections").json()
        assert (work["case_cap_usd"], work["replay_cap_usd"]) == (800, 2400)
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
        duplicate = client.post(path + "/decisions", json={
            "run_id": case["run_id"], "replay_version": state["version"],
            "case_revision": waiting["revision"], "command_id": "repeat-during-follow-up",
        })
        assert duplicate.status_code == 409 and "follow-up" in duplicate.json()["detail"]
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
        attribution, = lesson["cause_attributions"]
        assert attribution["diagnostic_task_id"] == diagnostics["id"]
        assert attribution["evidence_against"] == [tool["evidence_id"]]
        assert attribution["hypothesis_id"] in {item["id"] for item in closed["hypotheses"]}
        from evaluation.sol15.live_capture import read_history

        history, _ = read_history(client, "weather-drop", case["run_id"], 510, 541, lesson["affected_footprint"])
        assert [item["tick"] for item in history["frames"]] == list(range(510, 542))
        assert all(sum(item["channel"] == "ac_power" for item in frame["observations"]) == 32 for frame in history["frames"])
        cloud_output = observations(client, "FARM-01")["inverter_ac_total"]["value"]
        call_count = len(requests)
        replay_to(client, wall, 552)
        assert observations(client, "FARM-01")["inverter_ac_total"]["value"] > cloud_output * 1.25
        assert detail()["recovery"][0]["verdict"] == verdict and verdict["window"]["calculation"]["gain"] is None
        assert len(requests) == call_count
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


@pytest.mark.parametrize("dip", [True, False], ids=["contrary-minute", "ordinary-cloud"])
def test_delayed_weather_request_checks_committed_minutes_without_crediting_early_follow_up(tmp_path, monkeypatch, dip):
    scope_proxy(monkeypatch)
    wall, requests = WallClock(), []
    fixture = weather_drop_demo(inverter_windows=(
        InverterWindow(asset_id="B02-I01", start_tick=529, end_tick=530, output_fraction=.80),
    ) if dip else ())
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, replay_mode="interactive",
                     platform_transport=httpx.MockTransport(weather_policy(requests)), manager_enabled=True)
    with TestClient(app) as client:
        state = replay_to(client, wall, 530)
        queue = client.get("/api/cases").raise_for_status().json()
        episode, = queue["weather_episodes"]
        assert queue["cases"] == [] and requests == []
        assert episode["onset_tick"] == 526 and episode["ended_at"] is None
        if dip:
            history = client.get("/api/scenarios/weather-drop/history", params={
                "asset_ids": ["B02-I01"], "run_id": state["run_id"], "from_tick": 528, "through_tick": 530,
            }).raise_for_status().json()
            readings = [{reading["channel"]: reading for reading in frame["observations"]} for frame in history["frames"]]
            assert [row["ac_power"]["value"] for row in readings] == pytest.approx([98.055, 79.314, 100.858], abs=.001)
            assert all(row["ac_power"]["quality"] == "good" and row["alarm"]["value"] == "None reported" for row in readings)
        case = request_drop(client, state, episode)
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).raise_for_status().json()
        waiting = eventually(detail, lambda row: row["stage"] == "awaiting_verification")
        assert waiting["recovery"][0]["window_start"] == state["farm_time"]
        replay_to(client, wall, 545)
        settled = eventually(detail, lambda row: len(row["decisions"]) == 2)
        record, = settled["recovery"]
        evidence = record["verdict"]["window"]
        assert [row["sample"]["weather"]["tick"] for row in evidence["post_evidence"] if row["pi"] is not None] == list(range(531, 546))
        cases = client.get("/api/cases").raise_for_status().json()["cases"]
        assert [(row["id"], row["category"], row["budget_id"]) for row in cases] == [(case["id"], "weather", case["budget_id"])]
        if dip:
            assert evidence["status"] == "inconclusive"
            assert any("529" in item and "B02-I01:ac_power" in item for item in evidence["limitations"])
            contrary = evidence["weather_counterevidence"]
            assert contrary == {
                "id": f"{case['run_id']}:weather-counterevidence:529", "tick": 529,
                "farm_time": history["frames"][1]["farm_time"], "observation_ids": ["B02-I01:ac_power"],
            }
            platform = next(row for row in settled["tasks"] if row["kind"] == "recovery_interpretation")
            assert contrary["id"] in json.loads(platform["checkpoint"])["verification"]["allowed_evidence_ids"]
            assert settled["stage"] != "resolved"
            assert settled["decisions"][-1]["chosen"]["kind"] != "close"
            assert memory_outcome(client, case["id"]) is None
        else:
            assert evidence["status"] == "consistent" and settled["stage"] == "resolved"
            assert memory_outcome(client, case["id"])["verdict_id"] == record["verdict"]["id"]


def advance_until(client, wall, target, *, seconds=24):
    """Advance short interactive increments so an intervening case can take its inference turn."""
    end = monotonic() + seconds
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
        waiting = eventually(get_detail, lambda row: row["stage"] == "awaiting_verification", seconds=24)
        assert waiting["decisions"][0]["next_trigger"]["kind"] == "verification_result"
        window, = waiting["recovery"]
        anchor = datetime.fromisoformat(state["farm_time"])
        start_tick = state["tick"] + (datetime.fromisoformat(window["window_start"]) - anchor) // timedelta(minutes=1)
        deadline_tick = state["tick"] + (datetime.fromisoformat(window["expires_at"]) - anchor) // timedelta(minutes=1)
        advance_until(client, wall, deadline_tick, seconds=60)
        result = eventually(get_detail, lambda row: len(row["decisions"]) == 2, seconds=24)
        gate, = result["recovery"]
        assert gate["verdict"]["trigger"] == "expired" and gate["verdict"]["window"]["status"] == "inconclusive"
        post = gate["verdict"]["window"]["post_evidence"]
        assert any(expected_reason in row["sample"]["weather"]["reasons"] for row in post)
        assert sum(row["pi"] is not None for row in post) == (540 - start_tick if variant == "incomplete" else 0)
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
        weather_id = episode["case_id"] or request_drop(client, state, episode)["id"]
        path = f"/api/cases/{weather_id}"
        advance_until(client, wall, 544)
        result = eventually(lambda: client.get(path).json(), lambda row: len(row["decisions"]) == 2)
        cases = client.get("/api/cases").json()["cases"]
        assert [case["id"] for case in cases if case["category"] == "weather"] == [weather_id]
        equipment = [case for case in cases if case["category"] == "equipment"]
        assert {case["asset_id"] for case in equipment} == {fault_asset}
        local = client.get(f"/api/cases/{equipment[0]['id']}").json()
        assert local["stage"] != "resolved" and fault_rule in {item["rule"] for item in local["evidence"]}
        gate, = result["recovery"]
        assert gate["verdict"]["window"]["status"] == "inconclusive"
        assert any(equipment[0]["id"] in reason for reason in gate["verdict"]["window"]["limitations"])
        assert not memory_outcome(client, weather_id)


def test_clipped_follow_up_cannot_establish_normal_performance(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = weather_drop_demo(cloud_windows=(CloudWindow(start_tick=734, end_tick=737, poa_fraction=.66),))
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                               platform_transport=httpx.MockTransport(weather_policy([])), manager_enabled=True)) as client:
        state = replay_to(client, wall, 734)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        case = request_drop(client, state, episode)
        detail = lambda: client.get(f"/api/cases/{case['id']}").raise_for_status().json()
        eventually(detail, lambda row: row["stage"] == "awaiting_verification")
        advance_until(client, wall, 779)
        result = eventually(detail, lambda row: len(row["decisions"]) == 2)
        record, = result["recovery"]
        assert record["state"] == "expired" and record["verdict"]["window"]["status"] == "inconclusive"
        post = record["verdict"]["window"]["post_evidence"]
        clipped = [row for row in post if row["sample"]["clipped"]]
        assert len(clipped) >= 15 and all(row["pi"] is None for row in clipped)
        assert not memory_outcome(client, case["id"])


@pytest.mark.parametrize("fence", ["stop_then_alarm", "reset"])
def test_weather_gate_cannot_authorize_a_late_manager_close(tmp_path, monkeypatch, fence):
    scope_proxy(monkeypatch)
    entered, returned = Event(), Event()
    controls = []

    async def hold_first_closure(facts):
        controls.append(facts["task_id"])
        if len(controls) == 1:
            entered.set()
            try:
                await asyncio.sleep(20)
            except asyncio.CancelledError:
                # A late transport reply races the already committed Stop or Reset.
                returned.set()

    wall = WallClock()
    fixture = weather_drop_demo(inverter_windows=(InverterWindow(asset_id="B02-I01", tripped=True,
                                                                 start_tick=543, end_tick=550),))
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                               platform_transport=httpx.MockTransport(weather_policy([], hold_first_closure)),
                               manager_enabled=True)) as client:
        state = replay_to(client, wall, 526)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        case = request_drop(client, state, episode)
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).raise_for_status().json()
        eventually(detail, lambda row: row["stage"] == "awaiting_verification")
        replay_to(client, wall, 541)
        assert entered.wait(8)
        current = detail()
        gate, = current["recovery"]
        assert gate["verdict"]["window"]["status"] == "consistent" and gate["interpretation"]
        task = next(task for task in current["tasks"] if task["kind"] == "decision" and task["state"] == "running")
        if fence == "reset":
            fresh = command(client, "reset", clock(client)).raise_for_status().json()
            assert returned.wait(5)
            assert client.get(path).status_code == 404
            assert not memory_outcome(client, case["id"])
            state = replay_to(client, wall, 526)
            queue = client.get("/api/cases").json()
            assert queue["cases"] == []
            episode, = queue["weather_episodes"]
            next_case = request_drop(client, state, episode)
            assert next_case["id"] != case["id"] and next_case["run_id"] == fresh["run_id"]
            assert next_case["budget_id"] == case["budget_id"]
            new_path = f"/api/cases/{next_case['id']}"
            read = lambda: client.get(new_path).raise_for_status().json()
            new_detail = eventually(read, lambda row: row["stage"] == "awaiting_verification")
            assert len(new_detail["decisions"]) == 1
            assert case["id"] not in new_detail["tasks"][0]["checkpoint"]
            return

        stopped = client.post(path + "/decisions/stop", json={"run_id": case["run_id"], "task_id": task["id"]})
        assert stopped.raise_for_status().json()["last_outcome"]["code"] == "stopped"
        assert returned.wait(5)
        assert len(detail()["decisions"]) == 1
        hold, = [item for item in detail()["holds"] if item["id"].endswith(":manager-stop")]
        later = advance_until(client, wall, 543)
        assert any(item["asset_id"] == "B02-I01" for item in client.get("/api/cases").json()["cases"])
        client.post(path + "/decisions/resume", json={"run_id": later["run_id"], "replay_version": later["version"],
                    "stop_generation": hold["stop_generation"]}).raise_for_status()
        settled = eventually(detail, lambda row: any(item["id"] == task["id"] and item["state"] == "blocked"
                                                     for item in row["tasks"]))
        closure_task = next(item for item in settled["tasks"] if item["id"] == task["id"])
        assert closure_task["last_outcome"]["code"] == "closure_held"
        assert "equipment evidence contradicts" in closure_task["last_outcome"]["detail"]
        assert settled["stage"] != "resolved" and len(settled["decisions"]) == 1
        assert not memory_outcome(client, case["id"])


def test_pending_weather_gate_survives_restart_with_same_scope_and_requires_resume(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []
    database = tmp_path / "farm.sqlite3"
    fixture = weather_drop_demo()

    def open_app(wall):
        return TestClient(create_app(database, monotonic=wall, replay_fixture=fixture,
                                     platform_transport=httpx.MockTransport(weather_policy(requests)), manager_enabled=True))

    wall = WallClock()
    with open_app(wall) as client:
        state = replay_to(client, wall, 526)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        case = request_drop(client, state, episode)
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).raise_for_status().json()
        eventually(detail, lambda row: row["stage"] == "awaiting_verification")
        replay_to(client, wall, 534)
        pending, = detail()["recovery"]
        assert len(pending["post_evidence"]) == 8
        prior_requests = len(requests)

    wall = WallClock()
    with open_app(wall) as client:
        paused = clock(client)
        assert paused["state"] == "paused" and paused["tick"] == 534
        assert paused["run_id"] == state["run_id"] and paused["version"] > state["version"]
        wall.seconds += 40
        sleep(.18)
        assert len(requests) == prior_requests and clock(client)["tick"] == 534
        assert detail()["recovery"] == [pending]
        assert command(client, "resume", paused, persona="bob").status_code == 403
        command(client, "resume", paused).raise_for_status()
        replay_to(client, wall, 541)
        closed = eventually(detail, lambda row: row["stage"] == "resolved")
        renewed, = closed["recovery"]
        assert renewed["contract"] == pending["contract"] and renewed["window_start"] == pending["window_start"]
        assert renewed["expires_at"] == pending["expires_at"] and closed["budget_id"] == case["budget_id"]
        assert renewed["verdict"]["window"]["calculation"]["n_eff_post"] == 15
        assert client.get(path + "/inspections").json()["jobs"] == []


def test_weather_gate_can_commit_during_shared_stop_but_only_case_resume_releases_closure(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall, requests = WallClock(), []
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=weather_drop_demo(),
                     platform_transport=httpx.MockTransport(weather_policy(requests)), manager_enabled=True)
    with TestClient(app) as client:
        state = replay_to(client, wall, 526)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        case = request_drop(client, state, episode)
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).raise_for_status().json()
        waiting = eventually(detail, lambda row: row["stage"] == "awaiting_verification")
        window, = waiting["recovery"]
        call_count = len(requests)
        case_command(client, case["id"], "stop", "weather-stop", persona="bob").raise_for_status()
        replay_to(client, wall, 541)
        held = detail()
        record, = held["recovery"]
        assert record["verdict"]["window"]["status"] == "consistent" and record["interpretation"] is None
        assert held["stage"] == "awaiting_verification" and len(held["decisions"]) == 1
        paused = command(client, "pause", clock(client)).raise_for_status().json()
        command(client, "resume", paused).raise_for_status()
        assert any(item["kind"] == "user_stop" and not item["released_at"] for item in detail()["holds"])
        assert case_command(client, case["id"], "resume", "weather-bob-resume", persona="bob").status_code == 403
        assert len(requests) == call_count and memory_outcome(client, case["id"]) is None
        case_command(client, case["id"], "resume", "weather-alice-resume").raise_for_status()
        closed = eventually(detail, lambda row: row["stage"] == "resolved")
        final, = closed["recovery"]
        assert final["contract"] == window["contract"] and final["verdict"] == record["verdict"]
        assert closed["budget_id"] == case["budget_id"]
        assert memory_outcome(client, case["id"])["verdict_id"] == final["verdict"]["id"]
