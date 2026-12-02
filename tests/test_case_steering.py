import asyncio
import json
from datetime import datetime, timedelta
from threading import Event
from time import sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.platform_config import PlatformLimits
from backend.replay_fixture import CloudWindow, ReplayFixture, soiling_demo
from tests.test_case_queue import replay_to
from tests.test_custom_mcp import READ, completed, edit, enable, upstream, url
from tests.test_events import replay, serve
from tests.test_inspection_jobs import case_ready, demo_request, eventually, function_output, read_step, workflow_proxy
from tests.test_operations import MESSAGES, answer, decode_prompt, send, transcript
from tests.test_peer_consultation import consult, finding
from tests.test_persona_dms import crew_report, dm, path, read_turn, send as send_dm
from tests.test_platform_diagnosis import FIXTURE, assessment, answer_response, result_from, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, command
from tests.test_soiling_loop import soiling_proxy, start_soiling


def case_detail(client, case_id, persona="alice"):
    return client.get(f"/api/cases/{case_id}", params={"demo_persona_id": persona}).json()


def versions(client, case_id):
    replay = clock(client)
    detail = case_detail(client, case_id)
    return {
        "run_id": replay["run_id"], "replay_version": replay["version"],
        "case_revision": detail["revision"], "steering_revision": detail["steering_revision"],
    }


def steer(client, case_id, key, text, direction, *, persona="alice", thread=MESSAGES):
    return client.post(thread, params={"demo_persona_id": persona}, json={
        "client_message_id": key, "context_epoch": clock(client)["context_epoch"], "text": text,
        "case_id": case_id, "steering": {"direction": direction, **versions(client, case_id)},
    })


def case_command(client, case_id, action, key, *, persona="alice", **body):
    return client.post(f"/api/cases/{case_id}/{action}", params={"demo_persona_id": persona}, json={
        "command_id": key, **versions(client, case_id), **body,
    })


def resolve(client, case_id, *, choice="clean", key="resolve"):
    request = next(item for item in case_detail(client, case_id)["operator_requests"] if item["state"] == "pending")
    return case_command(client, case_id, "operator-decisions", key, request_id=request["id"],
                        request_revision=request["revision"], choice=choice)


def test_group_and_private_directions_require_an_audited_alice_decision(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        case_id = send(client, "seed", "Investigate Block B.", intent="investigate", asset_id="B02").json()["case_id"]
        bob = client.post(MESSAGES, params={"demo_persona_id": "bob"}, json={
            "client_message_id": "bob-clean", "context_epoch": clock(client)["context_epoch"],
            "text": "Clean Block B.", "asset_id": "B02",
            "steering": {"direction": "clean", **versions(client, case_id)},
        })
        assert bob.status_code == 202, bob.text
        private_path = "/api/conversations/dm-alice-field_ops_manager/messages"
        words = "Wait on Block B. Private crew issue 20817."
        alice = steer(client, case_id, "alice-wait", words, "wait", thread=private_path)
        assert alice.status_code == 202, alice.text
        assert alice.json()["case_id"] == bob.json()["case_id"] == case_id
        detail = case_detail(client, case_id, "bob")
        request, = detail["operator_requests"]
        assert request["state"] == "pending"
        assert {option["id"] for option in request["options"]} == {"clean", "wait", "cancel"}
        assert [(item["actor_id"], item["direction"]) for item in detail["instructions"]] == [
            ("bob", "clean"), ("alice", "wait"),
        ]
        assert "Private crew issue" not in str(detail)
        assert "Private crew issue" not in str(client.get(private_path, params={"demo_persona_id": "bob"}).json())
        assert client.get(private_path).json()["turns"][0]["request"]["text"] == words
        assert any(hold["kind"] == "instruction_conflict" and not hold["released_at"] for hold in detail["holds"])
        choice = {"request_id": request["id"], "request_revision": request["revision"], "choice": "clean"}
        assert case_command(client, case_id, "operator-decisions", "bob-decision", persona="bob", **choice).status_code == 403
        assert case_command(client, case_id, "cap", "bob-cap", persona="bob",
                            ceiling="physical_usd", amount=1000).status_code == 403
        response = case_command(client, case_id, "operator-decisions", "alice-decision", **choice)
        assert response.status_code == 200, response.text
        after = case_detail(client, case_id)
        assert after["operator_requests"][0]["state"] == "answered"
        assert after["operator_requests"][0]["decided_by"] == "alice"
        assert after["assignment_revision"] > detail["assignment_revision"]
        assert all(hold["released_at"] for hold in after["holds"] if hold["kind"] == "instruction_conflict")


def test_clarification_and_retries_do_not_create_authorization_or_duplicate_audit(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        case_id = send(client, "seed", "Investigate Block B.", intent="investigate", asset_id="B02").json()["case_id"]
        cmd = {
            "client_message_id": "ambiguous", "context_epoch": clock(client)["context_epoch"],
            "text": "Do what we discussed.", "case_id": case_id,
            "steering": {"direction": "clarify", **versions(client, case_id)},
        }
        first = client.post(MESSAGES, json=cmd)
        assert first.status_code == 202 and client.post(MESSAGES, json=cmd).json() == first.json()
        view = case_detail(client, case_id)
        assert view["assignment_revision"] == 0 and view["operator_direction"] is None
        assert view["instructions"][0]["state"] == "rejected"
        assert len(view["steering_audit"]) == 1 and view["operator_requests"] == []
        assert steer(client, case_id, "bob", "I suggest cleaning.", "clean", persona="bob").status_code == 202
        assert steer(client, case_id, "alice", "Wait.", "wait").status_code == 202
        request, = case_detail(client, case_id)["operator_requests"]
        body = {**versions(client, case_id), "request_id": request["id"], "request_revision": request["revision"],
                "choice": "cancel"}
        cancelled = case_command(client, case_id, "operator-decisions", "cancel-once", **body)
        assert cancelled.status_code == 200
        assert case_command(client, case_id, "operator-decisions", "cancel-once", **body).json() == cancelled.json()
        assert case_command(client, case_id, "operator-decisions", "cancel-once",
                            **{**body, "choice": "wait"}).json()["detail"]["code"] == "command_reused"
        view = case_detail(client, case_id)
        assert view["operator_direction"] is None and view["operator_requests"][0]["state"] == "cancelled"
        assert sum(event["kind"] == "operator_decision" for event in view["steering_audit"]) == 1


@pytest.mark.parametrize("stop_first", [True, False])
def test_stop_and_resolution_commute_without_clearing_evidence_or_budget(tmp_path, monkeypatch, stop_first):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=True,
                     replay_fixture=ReplayFixture(physical_case_cap_usd=800),
                     platform_limits=PlatformLimits(case_microusd=0))
    with TestClient(app) as client:
        case_id = send(client, "seed", "Investigate B04.", intent="investigate", asset_id="B04").json()["case_id"]
        assert command(client, "start", clock(client)).status_code == 200
        detail = eventually(lambda: case_detail(client, case_id),
                            lambda view: any(hold["kind"] == "budget" for hold in view["holds"]))
        assert {hold["kind"] for hold in detail["holds"]} == {"evidence", "budget"}
        assert steer(client, case_id, "bob", "Consider cleaning.", "clean", persona="bob").status_code == 202
        assert steer(client, case_id, "alice", "Wait.", "wait").status_code == 202
        before = versions(client, case_id)
        if stop_first:
            assert case_command(client, case_id, "stop", "stop", persona="bob").status_code == 200
            pending = case_command(client, case_id, "resume", "resume-pending")
            assert pending.json()["detail"]["code"] == "case_held"
        assert resolve(client, case_id, choice="wait").status_code == 200
        if not stop_first:
            assert case_command(client, case_id, "stop", "stop", persona="bob").status_code == 200
        stale = case_command(client, case_id, "resume", "stale", **before)
        assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_case"
        active = {hold["kind"]: hold["id"] for hold in case_detail(client, case_id)["holds"] if not hold["released_at"]}
        assert set(active) == {"evidence", "budget", "user_stop"}
        refused = case_command(client, case_id, "resume", "resume-held")
        assert refused.status_code == 409
        assert set(refused.json()["detail"]["hold_ids"]) == {active["evidence"], active["budget"]}
        assert case_command(client, case_id, "resume", "bob-resume", persona="bob").status_code == 403
        raised = case_command(client, case_id, "cap", "raise-physical", ceiling="physical_usd", amount=1200)
        assert raised.json()["audit"]["previous_amount"] == 800
        assert set(case_command(client, case_id, "resume", "still-held").json()["detail"]["hold_ids"]) == {
            active["evidence"], active["budget"],
        }
        ai_cap = case_command(client, case_id, "cap", "raise-ai", ceiling="case_ai_microusd", amount=5_000_000)
        assert ai_cap.status_code == 200 and ai_cap.json()["audit"]["previous_amount"] == 0
        assert case_command(client, case_id, "resume", "evidence-protects").json()["detail"]["hold_ids"] == [active["evidence"]]


@pytest.mark.parametrize("stop", [False, True])
def test_model_boundary_fences_an_old_tool_proposal_and_retains_the_original_deadline(tmp_path, monkeypatch, stop):
    scope_proxy(monkeypatch)
    wall = WallClock()
    waiting, release = Event(), Event()
    checkpoints = []

    async def proxy(request):
        body = json.loads(request.content)
        output = next((item for item in body["input"] if item.get("type") == "function_call_output"), None)
        if output:
            return answer_response(3, assessment(result_from(body)["evidence_id"]))
        checkpoint = next(item["content"] for item in body["input"]
                          if "this committed case checkpoint." in item.get("content", ""))
        checkpoints.append(json.loads(checkpoint.split("\n", 1)[1]))
        if len(checkpoints) == 1:
            waiting.set()
            try:
                while not release.is_set():
                    await asyncio.sleep(.01)
            except asyncio.CancelledError:
                while not release.is_set():
                    await asyncio.sleep(.01)
        return tool_response(len(checkpoints), "check_data_quality")

    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                               platform_transport=httpx.MockTransport(proxy))) as client:
        replay_to(client, wall, 514)
        case, = client.get("/api/cases").json()["cases"]
        case_id = case["id"]
        try:
            assert waiting.wait(5)
            initial = case_detail(client, case_id)["tasks"][0]
            thread = "/api/conversations/dm-alice-field_ops_manager/messages"
            assert steer(client, case_id, "steer-held-model", "Wait on that visit.", "wait", thread=thread).status_code == 202
            assert client.get(thread).json()["turns"][0]["steering"]["state"] == "pending"
            assert case_detail(client, case_id)["assignment_revision"] == case["assignment_revision"]
            if stop:
                halted = case_command(client, case_id, "stop", "model-stop", persona="bob")
                assert halted.status_code == 200, halted.text
                assert not clock(client).get("diagnostic_hold_task_id")
        finally:
            release.set()
        if stop:
            assert command(client, "pause", clock(client)).status_code == 200
            assert command(client, "resume", clock(client)).status_code == 200
            suspended = case_detail(client, case_id)["tasks"][0]
            assert suspended["state"] == "cancelled" and suspended["runtime_observed"]["tools"] == []
            assert len(suspended["runtime_observed"]["requests"]) == 1
            assert case_command(client, case_id, "resume", "explicit-resume").status_code == 200
        settled = eventually(lambda: case_detail(client, case_id), lambda view: view["tasks"][0]["state"] == "done")
        task = settled["tasks"][0]
        assert task["deadline"] == initial["deadline"]
        assert settled["instructions"][0]["state"] == "applied"
        assert len(checkpoints) == 2
        assert checkpoints[1]["operator_direction"] == "wait"
        assert checkpoints[1]["assignment_revision"] == settled["assignment_revision"]
        assert len(task["runtime_observed"]["requests"]) == 3
        assert [tool["operation"] for tool in task["runtime_observed"]["tools"]] == ["check_data_quality"]


def test_resume_refuses_an_expired_original_step(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    requested = Event()
    requests = []

    async def proxy(request):
        requests.append(request)
        requested.set()
        await asyncio.Event().wait()

    limits = PlatformLimits(root_seconds=1.8)
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                               platform_transport=httpx.MockTransport(proxy), platform_limits=limits)) as client:
        replay_to(client, wall, 514)
        case, = client.get("/api/cases").json()["cases"]
        case_id = case["id"]
        assert requested.wait(4)
        original = case_detail(client, case_id)["tasks"][0]["deadline"]
        assert case_command(client, case_id, "stop", "stop-before-expiry").status_code == 200
        deadline = datetime.fromisoformat(original)
        sleep(max(0, (deadline - datetime.now(deadline.tzinfo)).total_seconds()) + .03)
        refused = case_command(client, case_id, "resume", "expired")
        assert refused.status_code == 409 and refused.json()["detail"]["code"] == "timeout"
        task = case_detail(client, case_id)["tasks"][0]
        assert task["deadline"] == original and task["state"] == "cancelled"
        assert len(requests) == 1


def test_shared_stop_cancels_a_child_and_preserves_unknown_reservation_on_reconnect(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    entered, cancelled = Event(), Event()
    prompts = []

    async def proxy(request):
        body = json.loads(request.content)
        prompts.append(body)
        if "Read-only specialist consultation." in body["instructions"]:
            entered.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
        return consult(1)

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        case_id = send(client, "seed", "Investigate Block B.", intent="investigate", asset_id="B02").json()["case_id"]
        parent = send(client, "child", "Assess this investigation.", case_id=case_id).json()
        assert entered.wait(5)
        before = versions(client, case_id)
        stopped = case_command(client, case_id, "stop", "stop-parent", persona="bob", **before)
        assert stopped.status_code == 200, stopped.text
        assert case_command(client, case_id, "stop", "stop-parent", persona="bob", **before).json() == stopped.json()
        assert cancelled.wait(5)
        turn = next(turn for turn in transcript(client) if turn["accepted"]["task_id"] == parent["task_id"])
        child, = turn["consultations"]
        assert (turn["task"]["state"], child["task"]["state"], child["assignee_account"], turn["reply"]) == (
            "cancelled", "cancelled", None, None,
        )
        assert child["runtime_observed"]["unconfirmed_microusd"] > 0
        assert not clock(client).get("conversation_inference_held")
        assert send(client, "future", "Try another step.", persona="bob", case_id=case_id).status_code == 202
        assert transcript(client, "bob")[-1]["task"]["state"] == "blocked"
        events = replay(port, "bob")
        stop_events = [event for event in events if event["kind"] == "case.steering_changed"]
        assert len(stop_events) == 1 and stop_events[0]["payload"]["case_id"] == case_id
        assert replay(port, "bob", last_id=events[-1]["id"]) == []
        cap = case_command(client, case_id, "cap", "raise-after-stop", ceiling="case_ai_microusd", amount=5_000_001)
        assert cap.status_code == 200, cap.text
        retained = next(item for item in transcript(client) if item["accepted"]["task_id"] == parent["task_id"])
        assert retained["runtime_observed"] == turn["runtime_observed"]
        assert retained["consultations"][0]["runtime_observed"] == child["runtime_observed"]
        assert len(prompts) == 2


def test_attending_cleaning_completes_while_stopped_and_ceiling_preserves_charges(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)
    with TestClient(app) as client:
        _, path, work = start_soiling(client, wall)
        case_id = path.rsplit("/", 1)[-1]
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][-1]
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        current = clock(client)
        due = current["tick"] + (
            datetime.fromisoformat(job["due_at_farm"]) - datetime.fromisoformat(current["farm_time"])
        ) // timedelta(minutes=1)
        replay_to(client, wall, due - 1)
        assert work()["jobs"][-1]["status"] == "attending"
        assert case_command(client, case_id, "stop", "attending-stop", persona="bob").status_code == 200
        cap = case_command(client, case_id, "cap", "raised-cap", ceiling="physical_usd", amount=2200)
        assert cap.status_code == 200, cap.text
        assert (work()["incurred_case_usd"], work()["reserved_case_usd"], work()["case_cap_usd"]) == (80, 1000, 2200)
        replay_to(client, wall, due)
        after = work()["jobs"][-1]
        assert after["id"] == job["id"] and after["status"] == "completed" and after["charged_usd"] == 1000
        assert after["service_comparison"]["physical_dc_delta_kw"] > 0
        assert work()["incurred_case_usd"] == 1080 and work()["reserved_case_usd"] == 0
        wall.seconds += 1050 - clock(client)["tick"]
        waited = eventually(lambda: case_detail(client, case_id),
                            lambda view: view["recovery"][0]["verdict"] is not None, seconds=20)
        verification = next(task for task in waited["tasks"] if task["kind"] == "recovery_interpretation")
        assert verification["state"] == "ready" and verification["runtime_observed"] is None
        assert any(not hold["released_at"] and hold["kind"] == "user_stop" for hold in waited["holds"])


def test_steering_fences_a_held_native_mcp_result_and_reenable_does_not_resume_stop(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    entered, release = Event(), Event()
    provider_inputs = []
    source_id = ""
    hold = False

    async def proxy(request):
        body = json.loads(request.content)
        provider_inputs.append(body)
        if any(item.get("type") == "function_call_output" for item in body["input"]):
            return answer(2, "Late observation from an obsolete case assignment.")
        return tool_response(1, READ, json.dumps({"asset_id": "GRID-01", "source_id": source_id}))

    async def behavior(_request, message):
        if hold and message["method"] == "tools/call":
            entered.set()
            while not release.is_set():
                await asyncio.sleep(.01)

    fixture = ReplayFixture(clouds=False, weather_gaps=(), cloud_windows=(
        CloudWindow(start_tick=520, end_tick=540, poa_fraction=.66),
    ))
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, platform_enabled=False,
                     operations_transport=httpx.MockTransport(proxy))
    listener, calls = upstream(behavior=behavior)
    with serve(listener) as meter_port, serve(app) as farm_port, httpx.Client(base_url=f"http://127.0.0.1:{farm_port}") as client:
        monkeypatch.setenv("SOLAR_DEMO_MCP_URL", url(meter_port))
        source, _probe = enable(client, url(meter_port))
        source_id = source["id"]
        current = replay_to(client, wall, 529)
        episode, = client.get("/api/cases").json()["weather_episodes"]
        case = client.post(f"/api/cases/weather/{episode['id']}/investigations", json={
            "run_id": current["run_id"], "version": current["version"], "command_id": "weather-case",
        }).json()
        assert case["asset_id"] == "FARM-01"
        case_id = case["id"]
        thread = dm(client, "alice", "platform_engineer")
        hold = True
        receipt = send_dm(client, "alice", thread, "meter", "Read the scoped meter.", case_id=case_id).json()
        try:
            assert entered.wait(5)
            words = "Wait on the scoped work. Private SOL20-METER."
            assert steer(client, case_id, "pending-native-tool", words, "wait", thread=path(thread)).status_code == 202
            assert case_detail(client, case_id)["instructions"][0]["state"] == "pending"
            guessed = path(thread).removesuffix("/messages") + f"/tasks/{receipt['task_id']}/stop"
            assert client.post(guessed, params={"demo_persona_id": "bob"}).status_code == 404
        finally:
            release.set()
        turn = completed(client, thread, receipt)
        attempt, = turn["runtime_observed"]["tools"]
        assert (turn["task"]["code"], turn["reply"], attempt["status"], attempt["evidence"]) == (
            "superseded", None, "cancelled", None,
        )
        assert case_detail(client, case_id)["instructions"][0]["state"] == "applied"
        before = len(provider_inputs)
        assert case_command(client, case_id, "stop", "stop-after-read", persona="bob").status_code == 200
        source = edit(client, source, enabled=False)
        edit(client, source, enabled=True)
        replay_to(client, wall, 535)
        assert "Private SOL20-METER" not in str(replay(farm_port, "bob"))
        assert "mcp-reading-" not in str(replay(farm_port))
        assert len(provider_inputs) == before == 1
        assert len([call for call in calls if call[0] == "tools/call"]) == 2
        assert case_detail(client, case_id)["tasks"][0]["state"] == "cancelled"


@pytest.mark.parametrize("attending", [False, True])
def test_crew_correction_fences_scheduled_service_and_preserves_attending_effect(tmp_path, monkeypatch, attending):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True,
                     operations_transport=httpx.MockTransport(lambda _: answer(1, "Crew report recorded.")))
    with TestClient(app) as client:
        thread = dm(client, "alice", "field_ops_manager")
        reported = crew_report(client, thread, "crew-available", True)
        original = reported["shared_fact"]
        eventually(lambda: read_turn(client, thread, reported), lambda turn: turn["task"]["state"] == "done")
        _, case_url, work = start_soiling(client, wall)
        booked = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][-1]
        assert booked["status"] == "scheduled"
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        current = clock(client)
        due = current["tick"] + (
            datetime.fromisoformat(booked["due_at_farm"]) - datetime.fromisoformat(current["farm_time"])
        ) // timedelta(minutes=1)
        if attending:
            replay_to(client, wall, due - 1)
            assert work()["jobs"][-1]["status"] == "attending"
        correction = crew_report(client, thread, "crew-unavailable", False, original["revision"])
        eventually(lambda: read_turn(client, thread, correction), lambda turn: turn["task"]["state"] == "done")
        case = client.get(case_url).json()
        assert any(task["checkpoint_invalidated_by"] == correction["shared_fact"]["id"] for task in case["tasks"])
        replay_to(client, wall, due if attending else current["tick"] + 1)
        result = next(job for job in work()["jobs"] if job["id"] == booked["id"])
        assert work()["reserved_case_usd"] == 0
        if attending:
            assert result["status"] == "completed" and result["charged_usd"] == 1000
            assert result["service_comparison"]["physical_dc_delta_kw"] > 0
            replay_to(client, wall, due + 1)
            assert [job for job in work()["jobs"] if job["id"] == booked["id"]] == [result]
            assert work()["incurred_case_usd"] == 1080
        else:
            assert result["status"] == "cancelled" and result["charged_usd"] == 0
            assert result["attended_at_farm"] is None and work()["incurred_case_usd"] == 80
            assert all(slot["scheduled_job_id"] != booked["id"] for slot in work()["calendar"])


@pytest.mark.parametrize("inverter", [False, True])
def test_inherited_stop_and_conflict_keep_the_same_request_actionable(tmp_path, monkeypatch, inverter):
    if inverter:
        monkeypatch.setenv("SOLAR_DEMO_SCENARIO", "inverter-trip")
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=False,
                               replay_fixture=None if inverter else FIXTURE)) as client:
        replay_to(client, wall, 514)
        old, = client.get("/api/cases").json()["cases"]
        assert steer(client, old["id"], "prior-bob", "Consider cleaning.", "clean", persona="bob").status_code == 202
        thread = "/api/conversations/dm-alice-field_ops_manager/messages"
        private = "Wait for independent readings. Private proof SOL20-RESET."
        assert steer(client, old["id"], "prior-alice", private, "wait", thread=thread).status_code == 202
        assert client.get(thread).json()["turns"][-1]["request"]["text"] == private
        original, = case_detail(client, old["id"])["operator_requests"]
        assert case_command(client, old["id"], "stop", "prior-stop", persona="bob").status_code == 200
        paused = command(client, "pause", clock(client)).json()
        assert command(client, "reset", paused).status_code == 200
        replay_to(client, wall, 514)
        new, = client.get("/api/cases").json()["cases"]
        assert new["id"] != old["id"] and new["budget_id"] == old["budget_id"]
        detail = case_detail(client, new["id"])
        assert {hold["kind"] for hold in detail["holds"] if not hold["released_at"]} == {
            "user_stop", "instruction_conflict",
        }
        assert detail["operator_requests"] == [original]
        assert {item["actor_id"] for item in detail["instructions"]} == {"alice", "bob"}
        assert {item["id"] for item in detail["instructions"]} == set(original["instruction_ids"])
        assert private not in str(case_detail(client, new["id"], "bob"))
        assert case_command(client, new["id"], "resume", "still-held").json()["detail"]["code"] == "case_held"
        assert resolve(client, new["id"], choice="wait").status_code == 200
        after = case_detail(client, new["id"])
        assert after["operator_requests"][0]["id"] == original["id"]
        assert after["operator_requests"][0]["state"] == "answered"
        assert [hold["kind"] for hold in after["holds"] if not hold["released_at"]] == ["user_stop"]
        assert case_command(client, new["id"], "resume", "explicit").status_code == 200


def open_conflict(client, case_id):
    assert steer(client, case_id, "bob-clean", "Consider cleaning.", "clean", persona="bob").status_code == 202
    assert steer(client, case_id, "alice-wait", "Wait for evidence.", "wait").status_code == 202
    view = case_detail(client, case_id)
    assert view["operator_requests"][0]["state"] == "pending"
    assert all(item["state"] != "pending" for item in view["instructions"])
    return view


@pytest.mark.parametrize("root", ["platform", "chat", "child"])
def test_decision_fences_active_roots_after_conflicting_instructions_are_acknowledged(tmp_path, monkeypatch, root):
    scope_proxy(monkeypatch)
    wall = WallClock()
    entered, release, returned = Event(), Event(), Event()
    captured = []

    async def held(response):
        entered.set()
        try:
            while not release.is_set():
                await asyncio.sleep(.01)
        except asyncio.CancelledError:
            while not release.is_set():
                await asyncio.sleep(.01)
        returned.set()
        return response

    async def proxy(request):
        body = json.loads(request.content)
        if root == "platform":
            if function_output(body):
                return answer_response(4, assessment(result_from(body)["evidence_id"]))
            payload = next(item["content"] for item in body["input"] if "this committed case checkpoint." in item.get("content", ""))
            captured.append(json.loads(payload.split("\n", 1)[1]))
            response = tool_response(len(captured), "check_data_quality")
            return await held(response) if len(captured) == 1 else response
        if "Read-only specialist consultation." in body["instructions"]:
            brief = next(item["content"] for item in body["input"] if item.get("content", "").startswith("Scoped specialist brief"))
            captured.append(json.loads(brief.split("\n", 1)[1])["case_assignment"])
            return await held(finding(2, summary="STALE-ASSIGNMENT-CHILD"))
        prompt = decode_prompt(body)["Current attributed request and protected context"]
        if prompt["request"]["text"] == "Fresh question.":
            captured.append(prompt["case_assignment"])
            return answer(3, "Current decision read.")
        if root == "child":
            return consult(1)
        captured.append(prompt["case_assignment"])
        return await held(answer(2, "STALE-ASSIGNMENT-CHAT"))

    transport = httpx.MockTransport(proxy)
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall,
                     platform_enabled=root == "platform", platform_transport=transport, operations_transport=transport)
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        case_id = send(client, "case-for-choice", intent="investigate", asset_id="B03").json()["case_id"]
        pending = open_conflict(client, case_id)
        chat = None
        try:
            if root == "platform":
                assert command(client, "start", clock(client)).status_code == 200
            else:
                chat = send(client, "held-choice", "Prior question.", case_id=case_id).json()
            assert entered.wait(5)
            original = case_detail(client, case_id)["tasks"][0]
            assert captured[0]["assignment_revision"] == pending["assignment_revision"]
            choice = resolve(client, case_id, choice="wait")
            assert choice.status_code == 200, choice.text
        finally:
            release.set()
        assert returned.wait(5)
        if chat:
            old = eventually(lambda: next(turn for turn in transcript(client) if turn["request"]["id"] == chat["message_id"]),
                             lambda turn: turn["task"]["state"] in ("done", "cancelled", "blocked"))
            assert old["task"]["code"] == "superseded" and old["reply"] is None
            if root == "child":
                child, = old["consultations"]
                assert child["task"]["code"] == "superseded" and child["assignee_account"] is None
            fresh = send(client, "fresh-choice", "Fresh question.", case_id=case_id).json()
            eventually(lambda: transcript(client)[-1], lambda turn: turn["request"]["id"] == fresh["message_id"]
                       and turn["task"]["state"] == "done")
            assert "STALE-ASSIGNMENT" not in str(replay(port))
        else:
            task = eventually(lambda: case_detail(client, case_id)["tasks"][0], lambda row: row["state"] == "done")
            assert (task["id"], task["deadline"]) == (original["id"], original["deadline"])
            assert len(task["runtime_observed"]["requests"]) == 3
            assert [item["operation"] for item in task["runtime_observed"]["tools"]] == ["check_data_quality"]
        assert captured[-1]["operator_direction"] == "wait"
        assert captured[-1]["assignment_revision"] == choice.json()["assignment_revision"]


@pytest.mark.parametrize("control", ["proposal", "scenario-first", "case-first"])
def test_paused_or_proposed_clamp_keeps_original_authorization(tmp_path, monkeypatch, control):
    scope_proxy(monkeypatch)
    wall = WallClock()
    entered, release = Event(), Event()
    orders = []

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER") and not function_output(body):
            orders.append(body)
            if len(orders) == 1:
                entered.set()
                try:
                    while not release.is_set():
                        await asyncio.sleep(.01)
                except asyncio.CancelledError:
                    while not release.is_set():
                        await asyncio.sleep(.01)
        return await workflow_proxy(request)

    limits = PlatformLimits(consecutive_failures=1)
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                     platform_transport=httpx.MockTransport(proxy), platform_limits=limits)
    with TestClient(app) as client:
        case, work_url = case_ready(client, wall)
        case_id = case["id"]
        assigned = client.post(work_url + "/demo-assignments", json=demo_request(
            client, case, "string_current_clamp", "B02-I03-M04")).json()
        step = lambda: read_step(client, case_id, assigned["id"], "inspection_order")
        try:
            assert entered.wait(5)
            original = step()
            if control == "proposal":
                response = steer(client, case_id, "proposal", "Consider cleaning after the clamp.", "clean", persona="bob")
                assert response.status_code == 202
                view = case_detail(client, case_id)
                assert view["instructions"][0]["state"] == "acknowledged"
                assert view["assignment_revision"] == case["assignment_revision"]
                assert view["operator_direction"] is None and view["operator_requests"] == []
            else:
                paused = command(client, "pause", clock(client)).json()
                assert step()["inspection_resume_pending"]
                assert case_command(client, case_id, "stop", "paused-stop", persona="bob").status_code == 200
                assert step()["state"] == "cancelled"
                if control == "scenario-first":
                    assert command(client, "resume", paused).status_code == 200
                assert client.get(work_url).json()["jobs"] == [] and len(orders) == 1
                resumed = case_command(client, case_id, "resume", "resume-paused")
                assert resumed.status_code == 200, resumed.text
                if control == "case-first":
                    assert step()["state"] == "waiting" and len(orders) == 1
                    assert command(client, "resume", paused).status_code == 200
        finally:
            release.set()
        booked = eventually(step, lambda row: row["state"] == "waiting" and not row["inspection_resume_pending"])
        assert booked["deadline"] == original["deadline"]
        assert len(orders) == (1 if control == "proposal" else 2)
        assert len(booked["runtime_observed"]["requests"]) == len(orders) + 1
        job, = client.get(work_url).json()["jobs"]
        assert job["assignment_id"] == assigned["id"] and job["status"] == "scheduled"


def test_paused_result_can_be_interpreted_while_new_field_work_is_held(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    entered, release = Event(), Event()
    interpretations = []

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION INTERPRETATION") and not function_output(body):
            interpretations.append(body)
            if len(interpretations) == 1:
                entered.set()
                while not release.is_set():
                    await asyncio.sleep(.01)
        return await workflow_proxy(request)

    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                     platform_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        case, work_url = case_ready(client, wall)
        case_id = case["id"]
        assigned = client.post(work_url + "/demo-assignments", json=demo_request(client, case)).json()
        work = lambda: client.get(work_url).json()
        eventually(work, lambda view: len(view["jobs"]) == 1)
        eventually(lambda: clock(client), lambda value: not value.get("diagnostic_hold_task_id"))
        replay_to(client, wall, 545)
        interpretation = lambda: read_step(client, case_id, assigned["id"], "inspection_interpretation")
        try:
            assert entered.wait(5)
            original = interpretation()
            paused = command(client, "pause", clock(client)).json()
            assert interpretation()["inspection_resume_pending"]
            assert steer(client, case_id, "wait-during-results", "Wait before booking more work.", "wait").status_code == 202
            assert case_detail(client, case_id)["operator_direction"] == "wait"
            assert command(client, "resume", paused).status_code == 200
        finally:
            release.set()
        completed = eventually(interpretation, lambda task: task["state"] in ("blocked", "done"))
        assert completed["state"] == "done", completed["last_outcome"]
        assert completed["deadline"] == original["deadline"]
        assert len(completed["runtime_observed"]["requests"]) == 3
        job, = work()["jobs"]
        assert job["status"] == "completed" and job["charged_usd"] == 80
        refused = client.post(work_url + "/demo-assignments", json=demo_request(
            client, case_detail(client, case_id), command_id="new-order-while-waiting"))
        assert refused.status_code == 409 and "directed the case to wait" in refused.json()["detail"]


def test_ai_cap_must_cover_the_rejected_reservation_before_explicit_resume(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    calls = []

    async def proxy(request):
        calls.append(request)
        return await workflow_proxy(request)

    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                     platform_transport=httpx.MockTransport(proxy), platform_limits=PlatformLimits(case_microusd=1))
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        blocked = eventually(lambda: case_detail(client, case_id), lambda row: row["tasks"][0]["state"] == "blocked")
        original = blocked["tasks"][0]
        allowance = next(hold for hold in blocked["holds"] if hold["kind"] == "budget")
        assert allowance["required_microusd"] > 2
        assert "next request would exceed" in original["last_outcome"]["detail"]
        assert not calls and original["runtime_observed"]["accounted_microusd"] == 0
        assert case_command(client, case_id, "stop", "budget-stop", persona="bob").status_code == 200
        assert case_command(client, case_id, "cap", "insufficient", ceiling="case_ai_microusd", amount=2).status_code == 200
        assert allowance in case_detail(client, case_id)["holds"]
        refused = case_command(client, case_id, "resume", "still-unfunded")
        assert refused.status_code == 409 and refused.json()["detail"]["code"] == "case_held"
        assert not calls
        assert case_command(client, case_id, "cap", "sufficient", ceiling="case_ai_microusd", amount=5_000_000).status_code == 200
        assert not calls and any(hold["kind"] == "user_stop" and not hold["released_at"]
                                 for hold in case_detail(client, case_id)["holds"])
        assert case_command(client, case_id, "resume", "funded").status_code == 200
        result = eventually(lambda: case_detail(client, case_id)["tasks"][0], lambda task: task["state"] == "done")
        assert (result["id"], result["deadline"]) == (original["id"], original["deadline"])
        assert len(calls) == 2 and len(result["runtime_observed"]["requests"]) == 2
