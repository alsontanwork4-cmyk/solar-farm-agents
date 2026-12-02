import json
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.platform_config import PlatformLimits
from tests.test_case_queue import QUEUE, replay_to
from tests.test_events import replay, serve
from tests.test_platform_diagnosis import FIXTURE, assessment, answer_response, result_from, scope_proxy, settled as settled_case, tool_response
from tests.test_field_ops import response_events
from tests.test_idle_replay import until_clock
from tests.test_replay import WallClock, clock, command

MESSAGES = "/api/conversations/solar-operations/messages"


def answer(number, text):
    return response_events(number, [{
        "type": "message", "id": f"msg_chat_{number}", "role": "assistant", "status": "completed",
        "content": [{"type": "output_text", "text": text, "annotations": [], "logprobs": []}],
    }])


def transcript(client, persona="alice"):
    return client.get(MESSAGES, params={"demo_persona_id": persona}).json()["turns"]


def settled(client, task_id):
    until = monotonic() + 8
    while monotonic() < until:
        for turn in transcript(client):
            if turn["accepted"]["task_id"] == task_id and turn["task"]["state"] in ("done", "blocked", "cancelled"):
                return turn
        sleep(0.02)
    raise AssertionError(transcript(client))


def send(client, key, text="How is the farm?", *, persona="alice", **fields):
    return client.post(MESSAGES, params={"demo_persona_id": persona}, json={
        "client_message_id": key, "text": text, "context_epoch": clock(client)["context_epoch"], **fields,
    })


def stop(client, task_id, persona="bob"):
    return client.post(MESSAGES.removesuffix("/messages") + f"/tasks/{task_id}/stop",
                       params={"demo_persona_id": persona})


def test_group_membership_explicit_routing_and_idempotency(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        group, = [item for item in client.get("/api/bootstrap").json()["conversations"] if item["audience"] == "workspace"]
        assert group["label"] == "Solar Operations"
        assert [member["id"] for member in group["members"]] == [
            "alice", "bob", "farm_manager", "platform_engineer", "field_ops_manager",
        ]
        message = send(client, "one", "Ask @Platform Engineer about the farm.")
        assert message.status_code == 202
        first = message.json()
        assert first["recipient_id"] == "farm_manager"
        retry = send(client, "one", "Ask @Platform Engineer about the farm.")
        assert retry.json() == first
        assert send(client, "one", "Changed payload").status_code == 409
        assert send(client, "one", persona="bob").json()["task_id"] != first["task_id"]
        assert send(client, "two", mentions=["platform_engineer"]).json()["recipient_id"] == "platform_engineer"
        joint = send(client, "three", mentions=["field_ops_manager", "platform_engineer"]).json()
        assert (joint["recipient_id"], joint["consultation"]) == ("farm_manager", "available")
        assert send(client, "invalid", mentions=["alice"]).status_code == 422
        assert send(client, "duplicate-mention", mentions=["farm_manager", "farm_manager"]).status_code == 422
        assert send(client, "impersonate", actor_id="field_ops_manager").status_code == 422


def test_investigation_attaches_to_the_active_case_and_its_actual_task(tmp_path):
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE)) as client:
        replay_to(client, wall, 514)
        case, = client.get(QUEUE).json()["cases"]
        before = client.get(f"{QUEUE}/{case['id']}").json()
        assert send(client, "bad-case", case_id="not-a-case").status_code == 404
        ask = send(client, "question", "What does the current case show?", case_id=case["id"]).json()
        assert ask["case_id"] == case["id"]
        assert ask["case_task_recipient_id"] is None
        single = send(client, "case-single", case_id=case["id"], mentions=["field_ops_manager"]).json()
        joint = send(client, "case-joint", case_id=case["id"], mentions=["field_ops_manager", "platform_engineer"]).json()
        assert (single["recipient_id"], single["consultation"]) == ("field_ops_manager", None)
        assert (joint["recipient_id"], joint["consultation"]) == ("farm_manager", "available")
        assert all(receipt["case_id"] == case["id"] and receipt["case_task_recipient_id"] is None
                   for receipt in (ask, single, joint))
        assert len({receipt["task_id"] for receipt in (ask, single, joint)}) == 3
        base = {"intent": "investigate", "asset_id": case["asset_id"]}
        attached = send(client, "investigate", "Review the loss.", **base).json()
        diagnostic, = before["tasks"]
        assert attached["case_id"] == case["id"]
        assert attached["task_id"] == diagnostic["id"]
        assert attached["case_task_recipient_id"] == "platform_engineer"
        assert send(client, "investigate-again", **base, persona="bob").json()["task_id"] == diagnostic["id"]
        assert send(client, "other", intent="investigate", asset_id="B03", persona="bob").status_code == 403
        after = client.get(f"{QUEUE}/{case['id']}").json()
        assert (before["owner_id"], before["tasks"], before["holds"]) == (
            after["owner_id"], after["tasks"], after["holds"],
        )
        assert client.get(QUEUE).json()["cases"] == [case]


def test_explicit_operator_request_enters_existing_triage_path(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        assert send(client, "readonly", "Can you create an investigation?", asset_id="B03").status_code == 202
        assert client.get(QUEUE).json()["cases"] == []
        investigation = {"intent": "investigate", "asset_id": "B03"}
        created = send(client, "trigger", "Check the unexplained output at B03.", **investigation).json()
        same = send(client, "attach", "Review the same issue.", **investigation).json()
        assert (created["case_id"], created["task_id"]) == (same["case_id"], same["task_id"])
        case, = client.get(QUEUE).json()["cases"]
        assert (case["id"], case["owner_id"], case["actor_id"], case["stage"]) == (
            created["case_id"], "farm_manager", "alice", "triage",
        )
        diagnostic, = client.get(f"{QUEUE}/{case['id']}").json()["tasks"]
        assert (diagnostic["id"], diagnostic["recipient"], diagnostic["state"]) == (
            created["task_id"], "platform_engineer", "ready",
        )
        field = client.get(f"{QUEUE}/{case['id']}/inspections").json()
        assert field["assignments"] == field["jobs"] == []


def test_investigation_receipt_and_platform_context_match_actual_case_task(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, platform_transport=httpx.MockTransport(proxy),
        manager_enabled=False,
    )) as client:
        fields = {"intent": "investigate", "asset_id": "B03"}
        for key, mentions in (
            ("single", ["field_ops_manager"]), ("joint", ["field_ops_manager", "platform_engineer"]),
        ):
            assert send(client, key, mentions=mentions, **fields).status_code == 422
        assert client.get(QUEUE).json()["cases"] == []
        assert transcript(client) == []
        question = "Compare B03 inverter output with peers before proposing a field visit. " + "é" * 2100
        receipt = send(client, "start-b03", question, **fields).json()
        assert (receipt["recipient_id"], receipt["case_task_recipient_id"], receipt["consultation"]) == (
            "platform_engineer", "platform_engineer", None,
        )
        retry = send(client, "start-b03", question, **fields).json()
        attached = send(client, "attach-b03", "Follow the open investigation.", **fields).json()
        assert retry == receipt
        assert (attached["case_id"], attached["task_id"]) == (receipt["case_id"], receipt["task_id"])
        assert attached["recipient_id"] == "platform_engineer"
        assert all(turn["reply"] is turn["task"] is None for turn in transcript(client))
        case = client.get(f"{QUEUE}/{receipt['case_id']}").json()
        assert case["owner_id"] == "farm_manager"
        assert command(client, "start", clock(client)).status_code == 200
        tasks = settled_case(client, case["id"])["tasks"]
        diagnostic, = [task for task in tasks if task["kind"] == "diagnostic"]
        assert diagnostic["id"] == receipt["task_id"]
        assert diagnostic["state"] == "done", diagnostic["last_outcome"]
        checkpoint = json.loads(diagnostic["checkpoint"])
        assert checkpoint["operator_request"] == {
            "message_id": receipt["message_id"], "actor_id": "alice", "asset_id": "B03",
            "question": question[:2000], "truncated": True,
        }
        assert "before proposing a field visit" not in json.dumps(checkpoint["observations"])
        assert checkpoint["assignment"] == case["tasks"][0]["brief"]
        for body in requests:
            content = next(item["content"] for item in body["input"] if item.get("role") == "user")
            if isinstance(content, list):
                content = content[0]["text"]
            assert json.loads(content.split("\n", 1)[1])["operator_request"] == checkpoint["operator_request"]
        assert all("submit_inspection_job" not in {tool["name"] for tool in body["tools"]} for body in requests)
        assert client.get(f"{QUEUE}/{case['id']}/inspections").json()["jobs"] == []


def test_message_id_lookup_keeps_conversation_and_epoch_scope(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        one = send(client, "one").json()["message_id"]
        two = send(client, "two").json()["message_id"]
        lookup = client.get(MESSAGES, params=[("demo_persona_id", "bob"), ("message_ids", one)])
        assert [turn["request"]["id"] for turn in lookup.json()["turns"]] == [one]
        assert lookup.json()["next_before_message_id"] is None
        assert client.get(MESSAGES, params={"message_ids": one, "before_message_id": two}).status_code == 422
        assert client.get(MESSAGES, params=[("message_ids", one)] * 31).status_code == 422
        assert client.get(MESSAGES.replace("solar-operations", "other"), params={"message_ids": one}).status_code == 404
        assert client.get(MESSAGES, params={"message_ids": one, "demo_persona_id": "field_ops_manager"}).status_code == 403
        assert command(client, "reset", clock(client)).status_code == 200
        new = send(client, "new").json()["message_id"]
        after = client.get(MESSAGES, params=[("message_ids", one), ("message_ids", new)]).json()
        assert [turn["request"]["id"] for turn in after["turns"]] == [new]


def test_accepted_before_provider_finishes_and_runtime_attributes_mcp_and_reply(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    entered = Event()
    release = Event()
    requests = []

    async def proxy(request):
        import asyncio

        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            return tool_response(1, "get_farm_context")
        assert result_from(body)["data"]["farm_id"] == "FARM-01"
        return answer(2, "The farm snapshot is ready. @Field Ops Manager can see the group.")

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        assert not requests
        try:
            started = monotonic()
            response = send(client, "held", mentions=["platform_engineer"])
            assert monotonic() - started < 1
            assert response.status_code == 202
            receipt = response.json()
            assert entered.wait(2)
            assert send(client, "held", mentions=["platform_engineer"]).json() == receipt
        finally:
            release.set()
        result = settled(client, receipt["task_id"])
        assert result["reply"]["actor_id"] == "platform_engineer"
        assert result["reply"]["actor_kind"] == "agent"
        assert result["request"]["actor_id"] == "alice"
        assert result["task"]["caller_id"] == "alice"
        assert "Platform Engineer" in requests[0]["instructions"]
        observed = result["runtime_observed"]
        assert [entry["operation"] for entry in observed["tools"]] == ["get_farm_context"]
        assert observed["tools"][0]["status"] == "ok"
        assert [entry["usage"]["input_tokens"] for entry in observed["requests"]] == [310, 310]
        assert all(entry["image_count"] == 0 for entry in observed["requests"])
        assert transcript(client, "bob") == [result]
        events = [event for event in replay(port, "bob") if event["kind"] == "conversation.activity"]
        assert len(events) >= 5
        assert events[0]["payload"]["message"] == {k: v for k, v in result["request"].items() if v is not None}
        assert events[-1]["payload"]["task"]["state"] == "done"
        assert events[-1]["audience"] == "workspace"
        assert [event["entity_revision"] for event in events] == list(range(1, len(events) + 1))
        completed_tool = next(tool for event in events for tool in event["payload"]["tools"] if tool["status"] == "ok")
        assert completed_tool["evidence_id"] == observed["tools"][0]["evidence_id"]
        assert all(event["payload"]["actor_id"] == "platform_engineer" for event in events[1:])
        assert any((event["payload"].get("message") or {}).get("id") == result["reply"]["id"] for event in events)
        assert replay(port, "alice", events[-1]["id"]) == []
        assert send(client, "held", mentions=["platform_engineer"]).json() == receipt
        sleep(0.2)
        assert len(requests) == 2


def test_field_ops_has_no_grant_to_book_work_from_prose(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        return tool_response(1, "submit_inspection_job")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        receipt = send(client, "book", "Order a new cleaning job at B03.", mentions=["field_ops_manager"]).json()
        result = settled(client, receipt["task_id"])
        assert result["task"]["code"] == "out_of_scope"
        assert result["reply"] is None
        assert client.get(QUEUE).json()["cases"] == []
        attempts = result["runtime_observed"]["tools"]
        assert [(entry["operation"], entry["status"]) for entry in attempts] == [("submit_inspection_job", "refused")]
        assert {tool["name"] for tool in requests[0]["tools"]} == {
            "search_history", "get_case_evidence", "get_field_method", "consult_peer",
        }
        assert "Field Ops Manager" in requests[0]["instructions"]
        assert "inspection-media" not in result["task"]["source_ids"]


def decode_prompt(body):
    result = {}
    for item in body["input"]:
        if item.get("role") != "user":
            continue
        content = item["content"]
        if isinstance(content, list):
            content = content[0]["text"]
        key, _, raw = content.partition("\n")
        result[key] = json.loads(raw)
    return result


def test_role_history_is_complete_bounded_and_retains_older_unresolved_correction(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    history = []
    lookup_id = None
    other_role_id = None
    old_epoch_id = None

    async def proxy(request):
        body = json.loads(request.content)
        number = len(history) + 1
        history.append(body)
        if any(item.get("type") == "function_call_output" for item in body["input"]):
            return answer(number, "I checked the earlier exchange.")
        prompt = decode_prompt(body)["Current attributed request and protected context"]
        raw = prompt["request"]["text"]
        if raw.startswith("lookup"):
            selected = {"lookup visible": lookup_id, "lookup other role": other_role_id, "lookup old epoch": old_epoch_id}[raw]
            return tool_response(number, "search_history", json.dumps({"message_id": selected}))
        return answer(number, f"Reply to {prompt['request']['id']}")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        def field(key, value, **extra):
            receipt = send(client, key, value, mentions=["field_ops_manager"], **extra).json()
            return settled(client, receipt["task_id"])

        correction = field("correction", "Keep the earlier correction alive.", correction=True)
        lookup_id = correction["reply"]["id"]
        old_epoch_id = correction["request"]["id"]
        manager = settled(client, send(client, "manager", "Manager-only context.").json()["task_id"])
        other_role_id = manager["request"]["id"]
        exchanges = [field(f"roll-{i}", f"Exchange {i}") for i in range(7)]
        visible = field("probe", "lookup visible")
        prompt = decode_prompt(history[-2])
        tail = prompt["Optional completed conversation exchanges"]
        assert [pair[0]["id"] for pair in tail] == [turn["request"]["id"] for turn in exchanges[-6:]]
        assert all([message["kind"] for message in pair] == ["human", "agent"] for pair in tail)
        protected = prompt["Current attributed request and protected context"]
        assert [item["id"] for item in protected["unresolved_corrections"]] == [old_epoch_id]
        by_id, = visible["runtime_observed"]["tools"][0]["evidence"]["matches"]
        assert [message["id"] for message in by_id] == [old_epoch_id, lookup_id]
        hidden = field("other-role", "lookup other role")
        assert hidden["runtime_observed"]["tools"][0]["evidence"]["matches"] == []
        assert send(client, "wrong-author", mentions=["field_ops_manager"], resolves=[old_epoch_id],
                    persona="bob").status_code == 422
        field("resolution", "The correction was resolved.", resolves=[old_epoch_id])
        assert decode_prompt(history[-1])["Current attributed request and protected context"]["unresolved_corrections"] == []
        assert command(client, "reset", clock(client)).status_code == 200
        assert transcript(client) == []
        reset = field("old-epoch", "lookup old epoch")
        assert reset["runtime_observed"]["tools"][0]["evidence"]["matches"] == []
        assert "Optional completed conversation exchanges" not in decode_prompt(history[-2])


def test_context_limit_keeps_protected_request_without_calling_provider(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    calls = []

    async def proxy(request):
        calls.append(request)
        return answer(1, "Correction received.")

    # The protected first correction fits with the consultation schema.
    # The current request plus that unresolved correction must still be refused.
    limits = PlatformLimits(input_target=9500)
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy), platform_limits=limits,
    )) as client:
        correction = send(client, "correction-cap", "A" * 3400, mentions=["field_ops_manager"], correction=True).json()
        assert settled(client, correction["task_id"])["task"]["state"] == "done"
        receipt = send(client, "limited", "B" * 3400, mentions=["field_ops_manager"]).json()
        blocked = settled(client, receipt["task_id"])
        assert blocked["task"]["code"] == "context_limit"
        assert blocked["request"]["text"] == "B" * 3400
        assert transcript(client)[0]["request"]["text"] == "A" * 3400
        assert len(calls) == 1


@pytest.mark.parametrize("action", ["stop", "reset", "restart", "pause"])
def test_held_chat_is_fenced_without_replay(action, tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    entered = Event()
    closed = Event()
    requests = []

    async def proxy(request):
        import asyncio

        requests.append(request)
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            closed.set()

    path = tmp_path / "farm.sqlite3"
    options = {"operations_transport": httpx.MockTransport(proxy)}
    with TestClient(create_app(path, **options)) as client:
        old_clock = clock(client)
        if action == "pause":
            old_clock = command(client, "start", old_clock).json()
        receipt = send(client, "old", mentions=["field_ops_manager"]).json()
        assert entered.wait(2)
        if action == "stop":
            cancelled = stop(client, receipt["task_id"])
            assert cancelled.status_code == 200
            assert stop(client, receipt["task_id"]).json() == cancelled.json()
            assert (cancelled.json()["state"], cancelled.json()["stopped_by"]) == ("cancelled", "bob")
        elif action == "reset":
            assert command(client, "reset", old_clock).status_code == 200
            assert transcript(client) == []
            assert send(client, "stale", context_epoch=old_clock["context_epoch"]).status_code == 409
        elif action == "pause":
            paused = command(client, "pause", old_clock).json()
            assert paused["state"] == "paused"
            assert closed.wait(2)
            assert settled(client, receipt["task_id"])["task"]["code"] == "paused"
            assert command(client, "resume", paused).status_code == 200
        if action != "restart":
            assert closed.wait(2)
    assert closed.wait(2)
    with TestClient(create_app(path, **options)) as client:
        retry = send(client, "old", mentions=["field_ops_manager"], context_epoch=old_clock["context_epoch"])
        if action == "reset":
            assert retry.status_code == 409
            assert transcript(client) == []
        else:
            assert retry.json() == receipt
            turn = settled(client, receipt["task_id"])
            assert turn["reply"] is None
            assert turn["task"]["code"] == {"stop": "stopped", "restart": "interrupted", "pause": "paused"}[action]
            assert turn["runtime_observed"]["unconfirmed_microusd"] > 0
    assert len(requests) == 1


@pytest.mark.parametrize('action', ['stop', 'timeout'])
def test_active_operations_reply_holds_shared_clock(tmp_path, monkeypatch, action):
    import asyncio

    scope_proxy(monkeypatch)
    wall = WallClock()
    entered, cancelled = Event(), Event()

    async def proxy(_request):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    limits = PlatformLimits(inactivity_seconds=1, request_seconds=2, root_seconds=1 if action == 'timeout' else 10)
    app = create_app(tmp_path / 'farm.sqlite3', monotonic=wall, operations_transport=httpx.MockTransport(proxy),
                     replay_mode='adaptive', platform_limits=limits)
    with TestClient(app) as client:
        assert command(client, 'start', clock(client)).status_code == 200
        receipt = send(client, 'clock-hold', mentions=['field_ops_manager']).json()
        assert entered.wait(3)
        held = clock(client)
        assert held['conversation_inference_held'] and 'diagnostic_hold_task_id' not in held
        assert receipt['task_id'] not in json.dumps(held)
        assert command(client, 'skip', held).status_code == 409
        wall.seconds += 120
        assert clock(client)['tick'] == 510
        if action == 'stop':
            assert stop(client, receipt['task_id']).status_code == 200
        assert cancelled.wait(3)
        released = until_clock(client, lambda item: not item.get('conversation_inference_held'))
        assert released['tick'] == 510
        expected = 'stopped' if action == 'stop' else 'timeout'
        settled_turn = settled(client, receipt['task_id'])
        assert settled_turn['task']['code'] == expected
        assert len(settled_turn['runtime_observed']['requests']) == 1
        wall.seconds += 1
        until_clock(client, lambda item: item['tick'] == 511)
