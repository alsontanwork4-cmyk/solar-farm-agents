import asyncio
import json
import lzma
from pathlib import Path
from shutil import copyfileobj
from threading import Event
from time import sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.manager_contracts import PlanningPolicy
from backend.platform_config import PlatformLimits
from backend.replay_fixture import InverterWindow
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import demo_request, eventually, function_output, workflow_proxy
from tests.test_manager_decisions import STRING_FIXTURE, decision_reply, field_reply, use_manager
from tests.test_platform_diagnosis import FIXTURE, GAP_FIXTURE, answer_response, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, command

SHORT = PlanningPolicy(version="sol09-review-5m-v1", reconsider_minutes=5)


def manager_app(path, wall, proxy, *, fixture=FIXTURE, policy=SHORT, limits=None):
    return create_app(path, monotonic=wall, replay_fixture=fixture, manager_enabled=True, manager_policy=policy,
                      platform_transport=httpx.MockTransport(proxy), platform_limits=limits)


def case_url(client, asset="B02-I03"):
    case = next(item for item in client.get("/api/cases").json()["cases"] if item["asset_id"] == asset)
    return f"/api/cases/{case['id']}"


def review_request(client, url, key, **extra):
    case = client.get(url).json()
    current = clock(client)
    return {"command_id": key, "case_revision": case["revision"],
            "run_id": current["run_id"], "replay_version": current["version"], **extra}


def held_manager(reply, trigger):
    started, release = Event(), Event()
    proxy = use_manager(reply)
    late = Event()

    async def transport(request):
        body = json.loads(request.content)
        if (body["instructions"].startswith("FARM MANAGER DECISION") and not started.is_set()
                and trigger(body)):
            started.set()
            try:
                while not release.is_set():
                    await asyncio.sleep(.01)
            except asyncio.CancelledError:
                # Deliberately deliver the provider reply across cancellation.
                pass
            late.set()
        return await proxy(request)

    return transport, started, release, late


def final_manager_request(body):
    return any(item.get("type") == "function_call_output" for item in body["input"])


def stop_hold(detail):
    return next(hold for hold in detail["holds"] if hold["id"].endswith(":manager-stop"))


def case_resume_request(client, detail):
    current = clock(client)
    request = {"run_id": current["run_id"], "replay_version": current["version"]}
    if generation := stop_hold(detail).get("stop_generation"):
        request["stop_generation"] = generation
    return request


def test_replayed_resume_cannot_release_a_new_stop_at_the_same_replay_version(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(manager_app(tmp_path / "stop-generation.sqlite3", wall, use_manager(decision_reply))) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        detail = lambda: client.get(url).json()
        first = eventually(detail, lambda case: len(case["decisions"]) == 1)
        timer = next(item for item in first["tasks"] if item["state"] == "waiting")
        stop_url, resume_url = url + "/decisions/stop", url + "/decisions/resume"
        stop = {"run_id": clock(client)["run_id"], "task_id": timer["id"]}
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=stop).status_code == 200
        resume = case_resume_request(client, detail())
        assert client.post(resume_url, json=resume).status_code == 200
        assert client.post(resume_url, json=resume).status_code == 200
        latest = eventually(detail, lambda case: any(item["state"] == "waiting" for item in case["tasks"]))
        stop["task_id"] = next(item["id"] for item in latest["tasks"] if item["state"] == "waiting")
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=stop).status_code == 200
        assert clock(client)["version"] == resume["replay_version"]
        assert client.post(resume_url, json=resume).status_code == 409
        assert stop_hold(detail())["released_at"] is None


@pytest.mark.parametrize("first", ["scenario", "case"])
def test_stopping_an_older_timer_preserves_the_paused_decision_and_timer(tmp_path, monkeypatch, first):
    scope_proxy(monkeypatch)
    resumed_started, resumed_release = Event(), Event()
    held, started, release, late = held_manager(
        decision_reply, lambda body: final_manager_request(body) and "operator_request" in str(body["input"][0]),
    )

    async def proxy(request):
        body = json.loads(request.content)
        if (late.is_set() and body["instructions"].startswith("FARM MANAGER DECISION")
                and final_manager_request(body) and "operator_request" in str(body["input"][0])):
            resumed_started.set()
            while not resumed_release.is_set():
                await asyncio.sleep(.01)
        return await held(request)

    wall = WallClock()
    with TestClient(manager_app(tmp_path / "mixed-stop.sqlite3", wall, proxy,
                               limits=PlatformLimits(case_starts=3))) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        detail = lambda: client.get(url).json()
        old = eventually(detail, lambda case: len(case["decisions"]) == 1)
        timer = next(task for task in old["tasks"] if task["state"] == "waiting")
        assert timer["deadline"] == old["decisions"][0]["next_trigger"]["due_at_farm"]
        response = client.post(url + "/decisions", json=review_request(client, url, "pause-with-older-timer"))
        assert response.status_code == 202 and started.wait(5)
        task_id = response.json()["id"]
        task = lambda snapshot, id: next(item for item in snapshot["tasks"] if item["id"] == id)
        spend_before = task(detail(), task_id)["runtime_observed"]
        paused = command(client, "pause", clock(client)).json()
        release.set()
        assert late.wait(3)
        assert task(detail(), task_id)["last_outcome"]["code"] == "paused"
        stop_url = url + "/decisions/stop"
        stop_request = {"run_id": paused["run_id"], "task_id": timer["id"]}
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=stop_request).status_code == 200

        if first == "scenario":
            assert command(client, "resume", paused).status_code == 200
            assert task(detail(), task_id)["state"] == "waiting"
        resume = case_resume_request(client, detail())
        resume_url = url + "/decisions/resume"
        assert client.post(resume_url, json=resume).status_code == 200
        if first == "case":
            assert task(detail(), task_id)["state"] == "waiting"
            assert command(client, "resume", paused).status_code == 200

        try:
            assert resumed_started.wait(5), detail()["decisions"]
            restored = detail()
            assert len(restored["decisions"]) == 1
            assert task(restored, timer["id"])["state"] == "waiting"
            assert task(restored, timer["id"])["deadline"] == timer["deadline"]
            assert clock(client)["farm_time"] == paused["farm_time"]
        finally:
            resumed_release.set()
        committed = eventually(detail, lambda case: len(case["decisions"]) == 2)
        latest = committed["decisions"][-1]
        assert latest["task_id"] == task_id and latest["decided_at_farm"] == paused["farm_time"]
        assert latest["next_trigger"]["due_at_farm"] == timer["deadline"]
        assert latest["estimate"]["remaining_ai"]["case_starts_remaining"] == 0
        spend_after = task(committed, task_id)["runtime_observed"]
        assert len(spend_after["requests"]) == 4 and len(spend_after["tools"]) == 2
        assert spend_after["requests"][1]["reserved_microusd"] == spend_before["requests"][1]["reserved_microusd"]

        new_timer = next(item for item in committed["tasks"] if item["state"] == "waiting")
        second = {**stop_request, "task_id": new_timer["id"]}
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=second).status_code == 200
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=second).status_code == 200
        generation = stop_hold(detail())["stop_generation"]
        assert generation != resume["stop_generation"]
        if first == "scenario":
            assert client.post(resume_url, json=resume).status_code == 409
        assert client.post(resume_url, json={**resume, "replay_version": clock(client)["version"]}).status_code == 409
        assert stop_hold(detail())["stop_generation"] == generation and stop_hold(detail())["released_at"] is None
        replay_to(client, wall, 524)
        assert len(detail()["decisions"]) == 2


def test_bob_stops_active_step_and_older_wait_stays_held_until_case_resume(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    proxy, started, release, late = held_manager(
        decision_reply, lambda body: final_manager_request(body) and "operator_request" in str(body["input"][0]),
    )
    wall = WallClock()
    with TestClient(manager_app(tmp_path / "stop.sqlite3", wall, proxy)) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        detail = lambda: client.get(url).json()
        eventually(detail, lambda case: len(case["decisions"]) == 1)
        review = client.post(url + "/decisions", json=review_request(client, url, "review-while-timer-is-armed"))
        assert review.status_code == 202
        assert started.wait(5)
        request = {"run_id": clock(client)["run_id"], "task_id": review.json()["id"]}
        stopped = client.post(url + "/decisions/stop", params={"demo_persona_id": "bob"}, json=request)
        assert stopped.status_code == 200
        release.set()
        assert late.wait(3)
        assert stopped.json()["last_outcome"]["code"] == "stopped"
        assert client.post(url + "/decisions/stop", json=request).json() == stopped.json()
        manager_hold, = [hold for hold in detail()["holds"] if hold["id"].endswith(":manager-stop")]
        assert manager_hold["actor_id"] == "bob" and manager_hold["released_at"] is None
        assert clock(client).get("diagnostic_hold_task_id") is None
        assert client.post(url + "/decisions", json=review_request(client, url, "bypass-stop")).status_code == 409
        paused = command(client, "pause", clock(client)).json()
        assert command(client, "resume", paused).status_code == 200
        replay_to(client, wall, 524)
        assert len(detail()["decisions"]) == 1
        current = clock(client)
        resume = case_resume_request(client, detail())
        assert client.post(url + "/decisions/resume", params={"demo_persona_id": "bob"}, json=resume).status_code == 403
        assert client.post(url + "/decisions/resume", json=resume).status_code == 200
        assert client.post(url + "/decisions/resume", json=resume).status_code == 200
        final = eventually(detail, lambda case: len(case["decisions"]) == 2)
        assert final["decisions"][-1]["task_id"] == request["task_id"]
        hold, = [hold for hold in final["holds"] if hold["id"] == manager_hold["id"]]
        assert hold["released_at"] == current["farm_time"]


def test_public_demo_command_cannot_collide_with_internal_manager_grant(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    proxy, started, release, _late = held_manager(
        lambda body: field_reply(body, "string_current_clamp"), final_manager_request,
    )
    wall = WallClock()
    with TestClient(manager_app(tmp_path / "command.sqlite3", wall, proxy, fixture=STRING_FIXTURE)) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        assert started.wait(5)
        detail = client.get(url).json()
        task = next(item for item in detail["tasks"] if item["kind"] == "decision")
        booking = url + "/inspections/demo-assignments"
        request = demo_request(client, detail, "drone_rgb", "B02", command_id=task["id"])
        response = client.post(booking, json=request)
        assert response.status_code == 202
        assert client.post(booking, json=request).json() == response.json()
        assert client.post(booking, json={**request, "expires_in_farm_minutes": 99}).status_code == 409
        release.set()
        view = lambda: client.get(url + "/inspections").json()
        summary = eventually(view, lambda data: len(data["jobs"]) == 2)
        assert {item["origin"] for item in summary["assignments"]} == {"controlled_demo", "farm_manager"}
        assert {item["quote"]["inspection_type"] for item in summary["jobs"]} == {"drone_rgb", "string_current_clamp"}
        assert sum(item["reserved_usd"] for item in summary["jobs"]) == 160
        assert client.post(booking, json=request).json() == response.json()
        assert len(client.get(url).json()["decisions"]) == 1
        eventually(lambda: clock(client), lambda state: state.get("diagnostic_hold_task_id") is None)
        replay_to(client, wall, 515)


@pytest.mark.parametrize("inspection_active", [False, True])
def test_clock_batch_yields_at_actionable_manager_deadline(tmp_path, monkeypatch, inspection_active):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(manager_app(tmp_path / "deadline.sqlite3", wall, use_manager(decision_reply))) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        detail = lambda: client.get(url).json()
        initial = eventually(detail, lambda case: len(case["decisions"]) == 1)
        due = initial["decisions"][0]["next_trigger"]["due_at_farm"]
        if inspection_active:
            path = url + "/inspections"
            booked = client.post(path + "/demo-assignments", json=demo_request(client, initial, "drone_rgb", "B02"))
            assert booked.status_code == 202
            eventually(lambda: client.get(path).json(), lambda data: bool(data["jobs"]))
            eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        wall.seconds += 10
        again = eventually(detail, lambda case: len(case["decisions"]) >= 2)["decisions"][1]
        assert again["decided_at_farm"] == again["estimate"]["issued_at_farm"] == due
        assert again["next_trigger"]["due_at_farm"].startswith("2026-12-02T09:57")
        history = client.get("/api/scenarios/healthy-day/history", params={
            "asset_ids": "B02-I03", "from_tick": 514, "through_tick": 519,
        }).json()
        assert [item["tick"] for item in history["frames"]] == list(range(514, 520))
        if inspection_active:
            assert client.get(path).json()["jobs"][0]["status"] == "attending"


def test_failed_platform_prerequisite_waits_for_operator_event_without_timer_redispatch(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    manager = use_manager(decision_reply)
    manager_starts = []

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            if not final_manager_request(body):
                manager_starts.append(body["input"][0])
            return await manager(request)
        return tool_response(1, "forbidden_platform_call")

    wall = WallClock()
    with TestClient(manager_app(tmp_path / "failed-prerequisite.sqlite3", wall, proxy)) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        detail = lambda: client.get(url).json()
        first = eventually(detail, lambda case: bool(case["decisions"]))
        deadline = first["decisions"][0]["next_trigger"]
        assert deadline["kind"] == "operator_review" and deadline["due_at_farm"] is None
        assert deadline["source_task_id"] == first["tasks"][0]["id"]
        replay_to(client, wall, 519)
        replay_to(client, wall, 524)
        assert len(manager_starts) == len(detail()["decisions"]) == 1
        assert detail()["holds"] == first["holds"] and detail()["holds"][0]["released_at"] is None
        response = client.post(url + "/decisions", json=review_request(client, url, "explicit-prerequisite-review"))
        assert response.status_code == 202
        after_review = eventually(detail, lambda case: len(case["decisions"]) == 2)
        assert after_review["decisions"][-1]["next_trigger"]["kind"] == "operator_review"
        assert after_review["holds"] == first["holds"]


def test_upgraded_abafe41_waits_only_redispatch_the_valid_ordinary_timer(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    path = tmp_path / "legacy-waits.sqlite3"
    archive = Path(__file__).parent / "fixtures" / "sol09_abafe41_waits.sqlite3.xz"
    with lzma.open(archive) as snapshot, path.open("wb") as destination:
        copyfileobj(snapshot, destination)
    manager = use_manager(decision_reply)
    started = []

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION") and not final_manager_request(body):
            started.append(json.loads(body["input"][0]["content"]))
        return await manager(request)

    wall = WallClock()
    with TestClient(manager_app(path, wall, proxy)) as client:
        failed_url, ordinary_url = case_url(client), case_url(client, "B04-I01")
        failed = lambda: client.get(failed_url).json()
        ordinary = lambda: client.get(ordinary_url).json()
        original = failed()
        failed_decision, = original["decisions"]
        ordinary_decision, = ordinary()["decisions"]
        assert failed_decision["next_trigger"]["due_at_farm"] == ordinary_decision["next_trigger"]["due_at_farm"]
        assert failed_decision["next_trigger"]["kind"] == "reconsideration"
        diagnostic = next(item for item in original["tasks"] if item["kind"] == "diagnostic")
        assert diagnostic["last_outcome"]["code"] == "out_of_scope"
        assert original["holds"][0]["released_at"] is None
        now = clock(client)
        assert now["state"] == "paused" and now["tick"] == 514
        assert started == []
        assert command(client, "resume", now).status_code == 200
        for tick, deadline_count in ((519, 2), (524, 3)):
            replay_to(client, wall, tick)
            valid = eventually(ordinary, lambda case, deadline_count=deadline_count: len(case["decisions"]) == deadline_count)
            assert valid["decisions"][-1]["decided_at_farm"] == clock(client)["farm_time"]
            eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
            assert failed()["decisions"] == [failed_decision]
        assert [entry["asset_id"] for entry in started] == ["B04-I01", "B04-I01"]

        retained = failed()
        pending, = [item for item in retained["tasks"] if item["state"] == "waiting"]
        assert pending["manager_trigger"] == "operator_review" and pending["deadline"] is None
        assert pending["manager_review_source_id"] == diagnostic["id"]
        assert retained["holds"] == original["holds"]
        assert next(item for item in retained["tasks"] if item["id"] == failed_decision["task_id"]) \
            == next(item for item in original["tasks"] if item["id"] == failed_decision["task_id"])
        request = review_request(client, failed_url, "review-upgraded-prerequisite")
        assert client.post(failed_url + "/decisions", params={"demo_persona_id": "bob"}, json=request).status_code == 403
        accepted = client.post(failed_url + "/decisions", json=request)
        assert accepted.status_code == 202
        assert client.post(failed_url + "/decisions", json=request).json()["id"] == accepted.json()["id"]
        reviewed = eventually(failed, lambda case: len(case["decisions"]) == 2)
        assert reviewed["decisions"][0] == failed_decision
        trigger = reviewed["decisions"][-1]["next_trigger"]
        assert trigger["kind"] == "operator_review" and trigger["source_task_id"] == diagnostic["id"]
        assert trigger["due_at_farm"] is None
        assert reviewed["holds"] == original["holds"]
        assert [entry["asset_id"] for entry in started] == ["B04-I01", "B04-I01", "B02-I03"]


@pytest.mark.parametrize("basis", ["unchanged", "operator", "irradiance"])
def test_repeating_a_completed_clamp_requires_a_changed_or_authorized_basis(tmp_path, monkeypatch, basis):
    scope_proxy(monkeypatch)
    manager = use_manager(lambda body: field_reply(body, "string_current_clamp"))

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("FARM MANAGER DECISION"):
            return await manager(request)
        if body["instructions"].startswith(("INSPECTION INTERPRETATION", "INSPECTION SYNTHESIS")):
            if output := function_output(body):
                reply = json.loads(output)
                return answer_response(2, {"evidence_id": reply["evidence_id"], "disposition": "scoped_observation",
                                           "claims": [{"kind": "current_difference",
                                                       "asset_ids": reply["data"]["evidence"]["covered_asset_ids"]}]})
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(manager_app(tmp_path / "repeat.sqlite3", wall, proxy, fixture=STRING_FIXTURE,
                               policy=PlanningPolicy())) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        detail = lambda: client.get(url).json()
        jobs = lambda: client.get(url + "/inspections").json()["jobs"]
        eventually(jobs, lambda results: bool(results))
        eventually(lambda: clock(client), lambda state: not state.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 545)
        outcome = eventually(detail, lambda case: any(
            item["manager_trigger"] == "inspection_synthesis" and item["state"] in ("done", "blocked")
            for item in case["tasks"]
        ))
        followup = next(item for item in outcome["tasks"] if item["manager_trigger"] == "inspection_synthesis")
        assert followup["last_outcome"]["code"] == "repeat_without_new_basis"
        first, = jobs()
        assert first["status"] == "completed" and first["charged_usd"] == 80
        assert len(outcome["decisions"]) == 1
        if basis == "unchanged":
            replay_to(client, wall, 546)
            assert jobs() == [first] and len(detail()["decisions"]) == 1
            return
        if basis == "irradiance":
            replay_to(client, wall, 620)
        extra = {"repeat_assignment_id": first["assignment_id"]} if basis == "operator" else {}
        request = review_request(client, url, "reconsider-clamp", **extra)
        assert client.post(url + "/decisions", params={"demo_persona_id": "bob"}, json=request).status_code == 403
        retry = client.post(url + "/decisions", json=request)
        assert retry.status_code == 202, retry.text
        booked = eventually(jobs, lambda results: len(results) == 2)
        assert booked[-1]["id"] != first["id"] and booked[-1]["target_id"] == first["target_id"]
        assert booked[-1]["reserved_usd"] == 80
        assert sum(job["charged_usd"] for job in booked) == 80
        assignment = next(item for item in client.get(url + "/inspections").json()["assignments"]
                          if item["id"] == booked[-1]["assignment_id"])
        assert assignment["repeat_basis"]["prior_assignment_id"] == first["assignment_id"]
        assert assignment["repeat_basis"]["kind"] == ("operator_authorization" if basis == "operator" else "changed_irradiance")


def test_physical_case_spend_survives_reset_and_restart_with_replay_local_workspace(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    fixture = STRING_FIXTURE.model_copy(update={
        "physical_case_cap_usd": 800, "physical_replay_cap_usd": 2400,
        "inverter_windows": (*STRING_FIXTURE.inverter_windows,
            InverterWindow(asset_id="B04-I01", start_tick=516, end_tick=900, output_fraction=.55)),
    })
    path = tmp_path / "physical-lineage.sqlite3"
    wall = WallClock()
    proxy = use_manager(decision_reply)

    def first_estimate(client, url, count=1):
        return eventually(lambda: client.get(url).json(), lambda value: len(value["decisions"]) >= count)["decisions"][-1]["estimate"]

    def assert_balance(estimate, *, case, workspace, incurred):
        assert estimate["remaining_simulated_case_usd"] == case
        assert estimate["remaining_simulated_workspace_usd"] == workspace
        assert estimate["comparison"]["incurred_usd"] == incurred

    with TestClient(manager_app(path, wall, proxy, fixture=fixture, policy=PlanningPolicy())) as client:
        replay_to(client, wall, 514)
        original = case_url(client)
        first_estimate(client, original)
        lineage = client.get(original).json()["budget_id"]
        replay_to(client, wall, 518)
        first_estimate(client, case_url(client, "B04-I01"))
        inspection_path = original + "/inspections"
        jobs = lambda: client.get(inspection_path).json()["jobs"]
        for index, (target, tick) in enumerate((("B02-I03-M01", 549), ("B02-I03-M04", 580)), 1):
            detail = client.get(original).json()
            request = demo_request(client, detail, target=target, command_id=f"accepted-charge-{index}")
            assert client.post(inspection_path + "/demo-assignments", json=request).status_code == 202
            eventually(jobs, lambda values, index=index: len(values) == index)
            eventually(lambda: clock(client), lambda current: not current.get("diagnostic_hold_task_id"))
            replay_to(client, wall, tick)
            assert sum(item["charged_usd"] for item in jobs()) == 80 * index
            eventually(lambda: client.get(original).json(), lambda value, index=index: sum(
                item["kind"] == "inspection_synthesis" and item["state"] == "done" for item in value["tasks"]
            ) == index)

        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        current = case_url(client)
        assert current != original and client.get(current).json()["budget_id"] == lineage
        assert_balance(first_estimate(client, current), case=640, workspace=2400, incurred=160)
        detail = client.get(current).json()
        request = demo_request(client, detail, "drone_rgb", "B02", command_id="current-reservation")
        now = current + "/inspections"
        assert client.post(now + "/demo-assignments", json=request).status_code == 202
        job = eventually(lambda: client.get(now).json(), lambda value: bool(value["jobs"]))["jobs"][0]
        assert job["reserved_usd"] == 80 and job["charged_usd"] == 0
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 518)
        other = case_url(client, "B04-I01")
        assert client.get(other).json()["budget_id"] != lineage
        assert_balance(first_estimate(client, other), case=800, workspace=2320, incurred=0)

    with TestClient(manager_app(path, wall, proxy, fixture=fixture, policy=PlanningPolicy())) as restarted:
        assert clock(restarted)["state"] == "paused"
        assert command(restarted, "resume", clock(restarted)).status_code == 200
        assert restarted.post(current + "/decisions", json=review_request(restarted, current, "after-restart")).status_code == 202
        assert_balance(first_estimate(restarted, current, 2), case=560, workspace=2320, incurred=160)
        same, = restarted.get(now).json()["jobs"]
        assert same["id"] == job["id"] and same["reserved_usd"] == 80 and same["charged_usd"] == 0
        assert restarted.post(now + "/demo-assignments", json=request).json()["id"] == same["assignment_id"]


@pytest.mark.parametrize("variant", ["resumed", "exhausted", "stopped"])
def test_pause_fences_old_reply_and_resume_reuses_the_original_allowance(tmp_path, monkeypatch, variant):
    scope_proxy(monkeypatch)
    proxy, started, release, late = held_manager(decision_reply, final_manager_request)
    limits = PlatformLimits(case_starts=2, root_turns=2 if variant == "exhausted" else 12)
    wall = WallClock()
    with TestClient(manager_app(tmp_path / "pause.sqlite3", wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        assert started.wait(5)
        detail = lambda: client.get(url).json()
        initial = next(task for task in detail()["tasks"] if task["kind"] == "decision")
        assert len(initial["runtime_observed"]["requests"]) == 2
        assert initial["runtime_observed"]["unconfirmed_microusd"] > 0
        paused = command(client, "pause", clock(client)).json()
        assert paused["state"] == "paused" and paused.get("diagnostic_hold_task_id") is None
        release.set()
        assert late.wait(3)
        suspended = next(task for task in detail()["tasks"] if task["id"] == initial["id"])
        assert suspended["state"] == "waiting" and suspended["last_outcome"]["code"] == "paused"
        assert detail()["decisions"] == []
        wall.seconds += 10
        assert clock(client)["tick"] == 514
        if variant == "stopped":
            stopped = client.post(url + "/decisions/stop", params={"demo_persona_id": "bob"}, json={
                "run_id": paused["run_id"], "task_id": initial["id"],
            })
            assert stopped.status_code == 200
        running = command(client, "resume", paused)
        assert running.status_code == 200
        terminal = eventually(detail, lambda data: any(
            task["id"] == initial["id"] and task["state"] in ("done", "blocked", "cancelled")
            for task in data["tasks"]
        ))
        task = next(item for item in terminal["tasks"] if item["id"] == initial["id"])
        if variant == "resumed":
            decision, = terminal["decisions"]
            assert decision["task_id"] == initial["id"] and decision["decided_at_farm"] == paused["farm_time"]
            assert json.loads(task["checkpoint"])["replay_version"] == running.json()["version"]
            assert decision["estimate"]["remaining_ai"]["case_starts_remaining"] == 0
            assert len(task["runtime_observed"]["requests"]) == 4
            assert len(task["runtime_observed"]["tools"]) == 2
            prior_request = task["runtime_observed"]["requests"][1]
            assert prior_request["reserved_microusd"] == initial["runtime_observed"]["requests"][1]["reserved_microusd"]
            assert prior_request["accounted_microusd"] > 0
        else:
            assert terminal["decisions"] == []
            assert task["last_outcome"]["code"] == ("root_limit" if variant == "exhausted" else "stopped")
            assert len(task["runtime_observed"]["requests"]) == 2
        assert clock(client).get("diagnostic_hold_task_id") is None


def test_explicit_manager_resume_preserves_independent_data_hold(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    proxy, started, release, _late = held_manager(decision_reply, final_manager_request)
    wall = WallClock()
    with TestClient(manager_app(tmp_path / "independent-holds.sqlite3", wall, proxy, fixture=GAP_FIXTURE)) as client:
        replay_to(client, wall, 513)
        url = case_url(client)
        assert started.wait(5)
        detail = lambda: client.get(url).json()
        original = detail()
        data_hold, = original["holds"]
        assert data_hold["released_at"] is None
        task = next(item for item in original["tasks"] if item["kind"] == "decision")
        now = clock(client)
        assert client.post(url + "/decisions/stop", params={"demo_persona_id": "bob"}, json={
            "task_id": task["id"], "run_id": now["run_id"],
        }).status_code == 200
        release.set()
        assert client.post(url + "/decisions/resume", json=case_resume_request(client, detail())).status_code == 200
        resumed = eventually(detail, lambda case: bool(case["decisions"]))
        assert [hold for hold in resumed["holds"] if hold["released_at"] is None] == [data_hold]
        assert client.get(url + "/inspections").json()["assignments"] == []


def test_pause_preserves_elapsed_reasoning_time_across_attempts(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    held, started, release, _late = held_manager(decision_reply, final_manager_request)

    async def proxy(request):
        body = json.loads(request.content)
        if (release.is_set() and body["instructions"].startswith("FARM MANAGER DECISION")
                and final_manager_request(body)):
            await asyncio.sleep(1.6)
        return await held(request)

    wall = WallClock()
    with TestClient(manager_app(tmp_path / "wall-budget.sqlite3", wall, proxy,
                               limits=PlatformLimits(root_seconds=2))) as client:
        replay_to(client, wall, 514)
        url = case_url(client)
        assert started.wait(5)
        sleep(.75)
        paused = command(client, "pause", clock(client)).json()
        release.set()
        assert command(client, "resume", paused).status_code == 200
        detail = eventually(lambda: client.get(url).json(), lambda case: any(
            item["kind"] == "decision" and item["state"] in ("done", "blocked") for item in case["tasks"]
        ))
        task = next(item for item in detail["tasks"] if item["kind"] == "decision")
        assert task["last_outcome"]["code"] == "timeout"
        assert len(task["runtime_observed"]["requests"]) == 4
        assert detail["decisions"] == []
