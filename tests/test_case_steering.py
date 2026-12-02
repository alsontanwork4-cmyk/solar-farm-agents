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
from tests.test_inspection_jobs import eventually
from tests.test_operations import MESSAGES, answer, send, transcript
from tests.test_peer_consultation import consult
from tests.test_persona_dms import dm, path, send as send_dm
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
        waited = eventually(lambda: case_detail(client, case_id), lambda view: view["recovery"][0]["verdict"] is not None)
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


def test_inherited_stop_and_conflict_keep_the_same_request_actionable(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLAR_DEMO_SCENARIO", "inverter-trip")
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=False)) as client:
        replay_to(client, wall, 514)
        old, = client.get("/api/cases").json()["cases"]
        assert steer(client, old["id"], "prior-bob", "Consider cleaning.", "clean", persona="bob").status_code == 202
        assert steer(client, old["id"], "prior-alice", "Wait for independent readings.", "wait").status_code == 202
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
        assert case_command(client, new["id"], "resume", "still-held").json()["detail"]["code"] == "case_held"
        assert resolve(client, new["id"], choice="wait").status_code == 200
        after = case_detail(client, new["id"])
        assert after["operator_requests"][0]["id"] == original["id"]
        assert after["operator_requests"][0]["state"] == "answered"
        assert [hold["kind"] for hold in after["holds"] if not hold["released_at"]] == ["user_stop"]
        assert case_command(client, new["id"], "resume", "explicit").status_code == 200
