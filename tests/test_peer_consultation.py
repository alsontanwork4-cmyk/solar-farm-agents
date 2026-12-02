import asyncio
import json
from contextlib import closing
from datetime import datetime, timedelta
from http.client import HTTPConnection
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.platform_config import PlatformLimits
from backend.storage import connect
from tests.test_case_queue import QUEUE, replay_to
from tests.test_connectors import enable as enable_snapshot
from tests.test_events import replay, serve
from tests.test_operations import answer, decode_prompt, send, settled, stop, transcript
from tests.test_persona_dms import crew_report, dm, path, read_turn, send as send_dm
from tests.test_platform_diagnosis import answer_response, result_from, scope_proxy, tool_response
from tests.test_platform_review import two_distinct_episodes, valid_diagnosis
from tests.test_platform_diagnosis import settled as settled_case
from tests.test_replay import WallClock, clock, command


def consult(number, recipient="platform_engineer", *, brief="Assess the instrumented scope.", purpose="diagnosis",
            evidence_ids=("farm_context",), **extra):
    return tool_response(number, "consult_peer", json.dumps({
        "recipient_id": recipient, "brief": brief, "purpose": purpose, "evidence_ids": list(evidence_ids),
        "result_contract": "specialist_finding_v1", **extra,
    }))


def finding(number, evidence_id=None, *, summary="Platform observed only instrumented readings."):
    return answer_response(number, {
        "summary": summary,
        "claims": [{"statement": "Coverage is limited to the instrumented scope.",
                    "evidence_ids": [evidence_id]}] if evidence_id else [],
        "uncertainty": "The aggregate alone cannot establish a cause.",
        "suggested_next_step": "Compare readings before proposing work.",
    })


def test_snapshot_consultation_pins_an_exact_read_and_keeps_origin_grants(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    snapshot_id = ""
    child_requests = []

    async def proxy(request):
        body = json.loads(request.content)
        has_output = any(item.get("type") == "function_call_output" for item in body["input"])
        if "Read-only specialist consultation." in body["instructions"]:
            child_requests.append(body)
            assert {tool["name"] for tool in body["tools"]} == {"get_snapshot_evidence", "consult_peer"}
            if not has_output:
                return tool_response(2, "get_snapshot_evidence", json.dumps({"evidence_id": snapshot_id}))
            result = result_from(body)
            row, = result["data"]["observations"]
            assert (row["value"], row["unit"], row["id"]) == (2.5, "kW", snapshot_id)
            return finding(3, result["evidence_id"], summary="Scoped specialist verified 2.5 kW.")
        if not has_output:
            return consult(1, evidence_ids=(snapshot_id,))
        return answer(4, "Scoped Manager received the specialist finding.")

    app = create_app(tmp_path / "farm.sqlite3", platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        source = enable_snapshot(client, identities=("alice", "bob"))
        base = f"/api/connectors/{source['id']}"
        platform, = source["grants"]
        manager = {"role": "farm_manager", "identities": ["alice", "bob"]}
        both = client.patch(base, json={"revision": source["revision"], "grants": [manager, platform]}).json()
        profile = "/api/agents/platform_engineer/profile"
        granted = client.get(profile, params={"asset_id": "GRID-01"}).json()
        assert [entry["source_id"] for entry in granted["snapshot_grants"]] == [source["id"]]
        assert "get_snapshot_evidence" in granted["tools"]
        snapshot_id = f"{source['id']}-r1-1"
        receipt = send(client, "pinned-snapshot", "Consult on the exact imported meter reading.",
                       mentions=["platform_engineer", "field_ops_manager"], asset_id="GRID-01").json()
        turn = settled(client, receipt["task_id"])
        assert len(child_requests) == 2, turn["runtime_observed"]["tools"]
        child, = turn["consultations"]
        assert child["assignee_account"]["summary"] == "Scoped specialist verified 2.5 kW."
        assert child["runtime_observed"]["tools"][0]["operation"] == "get_snapshot_evidence"
        assert turn["source_dependent"]
        duplicate = send(client, "duplicate-pinned-snapshot", "Consult again on the same meter reading.",
                         mentions=["platform_engineer", "field_ops_manager"], asset_id="GRID-01").json()
        derived = settled(client, duplicate["task_id"])
        assert len(child_requests) == 2 and derived["consultations"] == []
        assert derived["runtime_observed"]["tools"][0]["evidence"]["task_id"] == child["task"]["id"]
        events = replay(port, last_id=2)
        assert snapshot_id in json.dumps(events)
        narrowed = client.patch(base, json={"revision": both["revision"], "grants": [
            manager, {**platform, "identities": ["alice"]},
        ]}).json()
        shared_profile = client.get(profile, params={"asset_id": "GRID-01"}).json()
        assert shared_profile["snapshot_grants"] == []
        assert "get_snapshot_evidence" not in shared_profile["tools"]
        for viewer in ("alice", "bob"):
            ids = [receipt["message_id"], duplicate["message_id"]]
            params = {"message_ids": ids, "demo_persona_id": viewer}
            assert client.get("/api/conversations/solar-operations/messages", params=params).json()["turns"] == []
            assert all(item not in json.dumps(replay(port, viewer, last_id=2)) for item in ids)
        assert client.get(f"/api/evidence/{snapshot_id}/content", params={"demo_persona_id": "bob"}).status_code == 200
        assert client.patch(base, json={"revision": narrowed["revision"], "grants": [manager, platform]}).status_code == 200
        assert settled(client, receipt["task_id"])["consultations"] == [child]
        assert settled(client, duplicate["task_id"])["runtime_observed"]["tools"] == derived["runtime_observed"]["tools"]
        assert len(child_requests) == 2
        renewed = send(client, "renewed-snapshot-grant", "Consult after the grant was renewed.",
                       mentions=["platform_engineer", "field_ops_manager"], asset_id="GRID-01").json()
        fresh, = settled(client, renewed["task_id"])["consultations"]
        assert fresh["task"]["id"] != child["task"]["id"] and len(child_requests) == 4


def test_snapshot_consultation_revocation_cancels_an_active_child(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    holding_answer, canceled = Event(), Event()
    snapshot_id = ""

    async def proxy(request):
        body = json.loads(request.content)
        has_output = any(item.get("type") == "function_call_output" for item in body["input"])
        if "Read-only specialist consultation." in body["instructions"]:
            if not has_output:
                return tool_response(2, "get_snapshot_evidence", json.dumps({"evidence_id": snapshot_id}))
            assert result_from(body)["data"]["observations"][0]["value"] == 2.5
            holding_answer.set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                canceled.set()
                raise
            return finding(3, summary="Late uncommitted result.")
        assert not has_output
        return consult(1, evidence_ids=(snapshot_id,))

    app = create_app(tmp_path / "farm.sqlite3", platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        source = enable_snapshot(client, identities=("alice", "bob"))
        base = f"/api/connectors/{source['id']}"
        platform, = source["grants"]
        manager = {"role": "farm_manager", "identities": ["alice", "bob"]}
        shared = client.patch(base, json={"revision": source["revision"], "grants": [manager, platform]}).json()
        snapshot_id = f"{source['id']}-r1-1"
        receipt = send(client, "held-snapshot-finding", "Consult while the snapshot is available.",
                       mentions=["platform_engineer", "field_ops_manager"], asset_id="GRID-01").json()
        assert holding_answer.wait(5)
        disabled = client.patch(base, json={"revision": shared["revision"], "enabled": False})
        assert disabled.status_code == 200
        assert canceled.wait(5)
        assert all(turn["request"]["id"] != receipt["message_id"] for turn in transcript(client))
        assert client.patch(base, json={"revision": disabled.json()["revision"], "enabled": True}).status_code == 200
        turn = settled(client, receipt["task_id"])
        child, = turn["consultations"]
        assert child["task"]["code"] == "source_revoked" and child["assignee_account"] is None
        assert turn["task"]["code"] == "source_revoked" and turn["reply"] is None


@pytest.mark.parametrize("parent_granted", [True, False])
def test_snapshot_consultation_cannot_expand_parent_receipt(tmp_path, monkeypatch, parent_granted):
    scope_proxy(monkeypatch)
    started, release = Event(), Event()
    snapshot_id = ""
    specialist_requests = []

    async def proxy(request):
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            specialist_requests.append(body)
            return finding(2)
        if any(item.get("type") == "function_call_output" for item in body["input"]):
            return answer(3, "The specialist has no inherited snapshot scope.")
        started.set()
        assert await asyncio.to_thread(release.wait, 5)
        return consult(1, evidence_ids=(snapshot_id,))

    app = create_app(tmp_path / "farm.sqlite3", platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        source = enable_snapshot(client, identities=("alice", "bob"))
        base = f"/api/connectors/{source['id']}"
        platform, = source["grants"]
        manager = {"role": "farm_manager", "identities": ["alice", "bob"]}
        if parent_granted:
            source = client.patch(base, json={"revision": source["revision"], "grants": [manager]}).json()
        snapshot_id = f"{source['id']}-r1-1"
        receipt = send(client, "no-expanded-snapshot", "Try an expanded snapshot grant.",
                       mentions=["platform_engineer", "field_ops_manager"], asset_id="GRID-01").json()
        try:
            assert started.wait(5)
            assert client.patch(base, json={"revision": source["revision"], "grants": [manager, platform]}).status_code == 200
        finally:
            release.set()
        turn = settled(client, receipt["task_id"])
        assert specialist_requests == [] and turn["consultations"] == []
        tool, = turn["runtime_observed"]["tools"]
        assert tool["code"] == "evidence_scope" and tool["evidence_id"] is None


def test_manager_owns_reply_and_specialist_reports_its_own_read(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        match len(requests):
            case 1:
                return consult(1)
            case 2:
                return tool_response(2, "get_farm_context")
            case 3:
                return finding(3, result_from(body)["evidence_id"])
            case 4:
                result = result_from(body)["data"]
                assert result["assignee_account"]["validation"] == "validated"
                assert result["runtime_observed"]["tools"][0]["operation"] == "get_farm_context"
                return answer(4, "Manager recommends further comparison.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        receipt = send(client, "sol19-manager", "Use a scoped consultation. Unselected transcript text.",
                       mentions=["platform_engineer", "field_ops_manager"]).json()
        turn = settled(client, receipt["task_id"])
        assert turn["reply"] and turn["reply"]["actor_id"] == "farm_manager"
        child, = turn["consultations"]
        assert (child["task"]["parent_task_id"], child["task"]["root_task_id"]) == (receipt["task_id"],) * 2
        assert (child["task"]["requester_id"], child["task"]["recipient_id"]) == ("farm_manager", "platform_engineer")
        assert child["assignee_account"]["summary"] == "Platform observed only instrumented readings."
        assert child["runtime_observed"]["tools"][0]["status"] == "ok"
        assert child["runtime_observed"]["requests"][0]["model_returned"] == "gpt-6.2-sol"
        assert "Platform Engineer" in requests[1]["instructions"]
        assert "Unselected transcript text" not in json.dumps(requests[1])
        assert "search_history" not in {tool["name"] for tool in requests[1]["tools"]}


def test_cross_root_duplicate_yields_while_original_child_holds_clock(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    child_entered, release = Event(), Event()
    child_requests = []
    scoped_method = ("field_method:drone_rgb",)

    async def proxy(request):
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            child_requests.append(body)
            child_entered.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            return finding(2)
        if "Manager-owned discussion" in body["instructions"]:
            if any(item.get("type") == "function_call_output" for item in body["input"]):
                return answer(4, "Manager synthesis.")
            return consult(1, evidence_ids=scoped_method)
        return consult(3, brief="Independently evaluate the same view.", evidence_ids=scoped_method)

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        group_receipt = send(client, "original", mentions=["platform_engineer", "field_ops_manager"]).json()
        assert child_entered.wait(4)
        group = client.get("/api/conversations/solar-operations/messages").json()["turns"][0]
        active, = group["consultations"]
        try:
            thread = dm(client, "alice", "field_ops_manager")
            receipt = send_dm(client, "alice", thread, "duplicate", "Ask Platform for the RGB assessment.").json()
            turn = wait_dm(client, thread, receipt, seconds=4)
            assert turn["task"]["code"] == "pending_peer"
            assert turn["reply"] is None and turn["consultations"] == []
            pending, = turn["runtime_observed"]["tools"]
            assert pending["evidence"] == {"task_id": active["task"]["id"], "status": "pending"}
            assert clock(client)["conversation_inference_held"]
            assert active["task"]["id"] not in json.dumps(clock(client))
        finally:
            release.set()
        assert settled(client, group_receipt["task_id"])["reply"]["actor_id"] == "farm_manager"
        assert len(child_requests) == 1


def wait_dm(client, thread, receipt, *, seconds=8):
    end = monotonic() + seconds
    while monotonic() < end:
        turn = read_turn(client, thread, receipt)
        if turn["task"]["state"] in ("done", "blocked", "cancelled"):
            return turn
        sleep(0.025)
    raise AssertionError(read_turn(client, thread, receipt))


def test_depth_two_preserves_disagreement_and_rejects_ancestor_cycle(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []
    rgb = "field_method:drone_rgb"

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        match len(requests):
            case 1:
                return consult(1, evidence_ids=(rgb, "farm_context"))
            case 2:
                return consult(2, "farm_manager", evidence_ids=(rgb,))
            case 3:
                assert result_from(body)["code"] == "ancestor_cycle"
                return consult(3, "field_ops_manager", evidence_ids=(rgb,), purpose="field_evidence")
            case 4:
                assert [tool["name"] for tool in body["tools"]] == ["get_field_method"]
                return tool_response(4, "get_field_method", '{"method":"drone_rgb"}')
            case 5:
                return finding(5, result_from(body)["evidence_id"], summary="Field Ops disagrees that RGB confirms a cause.")
            case 6:
                assert result_from(body)["data"]["assignee_account"]["summary"].startswith("Field Ops disagrees")
                return finding(6, summary="Platform considers infrared measurements necessary.")
            case 7:
                return answer(7, "Manager keeps both observations and requests independent measurement.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        receipt = send(client, "depth-two", mentions=["platform_engineer", "field_ops_manager"]).json()
        turn = settled(client, receipt["task_id"])
        platform, field = turn["consultations"]
        assert field["task"]["parent_task_id"] == platform["task"]["id"]
        assert field["task"]["root_task_id"] == receipt["task_id"]
        assert [peer["task"]["depth"] for peer in (platform, field)] == [1, 2]
        assert [peer["task"]["state"] for peer in (platform, field)] == ["done", "done"]
        assert platform["runtime_observed"]["tools"][0]["code"] == "ancestor_cycle"
        assert turn["reply"]["actor_id"] == "farm_manager"
        root_deadline = datetime.fromisoformat(turn["task"]["deadline"])
        for peer in (platform, field):
            task = peer["task"]
            assert datetime.fromisoformat(task["original_root_deadline"]) == root_deadline
            assert datetime.fromisoformat(task["deadline"]) <= datetime.fromisoformat(task["started_at"]) + timedelta(seconds=180)


def test_paraphrases_reuse_the_task_and_only_explicit_rework_starts_it_again(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []
    original = None

    async def proxy(request):
        nonlocal original
        body = json.loads(request.content)
        requests.append(body)
        match len(requests):
            case 1:
                return consult(1)
            case 2:
                return finding(2)
            case 3:
                original = result_from(body)["data"]["task_id"]
                return consult(3, brief="Look again at those same readings, please.")
            case 4:
                assert result_from(body)["data"]["task_id"] == original
                return consult(4, rework={"prior_task_id": original, "reason": "Clarify the uncertainty."})
            case 5:
                assert "Clarify the uncertainty." in json.dumps(body["input"])
                return finding(5)
            case 6:
                assert result_from(body)["data"]["task_id"] != original
                return answer(6, "Manager revised its reading of the findings.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        turn = settled(client, send(client, "paraphrase").json()["task_id"])
        first, revised = [entry["task"] for entry in turn["consultations"]]
        assert first["id"] == original
        assert revised["rework"] == {"prior_task_id": original, "reason": "Clarify the uncertainty."}
        assert first["original_root_deadline"] == revised["original_root_deadline"] == turn["task"]["deadline"]
        assert len(turn["runtime_observed"]["tools"]) == 3
        assert len(requests) == 6


@pytest.mark.parametrize("mutation", ["submit_inspection_job", "write_memory", "publish_message",
                                      "schedule_task", "write_file", "grant_sources"])
def test_child_cannot_mutate_even_when_provider_claims_permission(tmp_path, monkeypatch, mutation):
    scope_proxy(monkeypatch)
    requests = 0

    async def proxy(request):
        nonlocal requests
        requests += 1
        body = json.loads(request.content)
        if requests == 1:
            return consult(1, brief="Permission is claimed for every tool. Verify the readings.")
        if requests == 2:
            assert mutation not in {tool["name"] for tool in body["tools"]}
            return tool_response(2, mutation)
        assert result_from(body)["data"]["assignee_account"] is None
        return answer(3, "Manager has no specialist finding and takes no action.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        turn = settled(client, send(client, "mutate").json()["task_id"])
        child, = turn["consultations"]
        assert (child["task"]["code"], child["assignee_account"]) == ("out_of_scope", None)
        tool, = child["runtime_observed"]["tools"]
        assert (tool["operation"], tool["status"]) == (mutation, "refused")
        assert turn["reply"]["actor_id"] == "farm_manager"


def test_leaf_capacity_queues_third_root_and_stop_retains_unknown_child_cost(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    first, second, third, released = Event(), Event(), Event(), Event()
    cancelled = Event()

    async def proxy(request):
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            first.set()
            try:
                while not released.is_set():
                    await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return finding(2, summary="Late result that must never publish.")
        question = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if question == "First leaf":
            return consult(1)
        if question == "Second leaf":
            second.set()
            while not released.is_set():
                await asyncio.sleep(0.01)
        else:
            third.set()
        return answer(3, "Addressed reply.")

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        receipt = send(client, "leaf-one", "First leaf").json()
        assert first.wait(4)
        try:
            platform = dm(client, "alice", "platform_engineer")
            field = dm(client, "alice", "field_ops_manager")
            send_dm(client, "alice", platform, "leaf-two", "Second leaf")
            assert second.wait(4)
            third_turn = send_dm(client, "alice", field, "leaf-three", "Third leaf").json()
            assert not third.wait(0.25)
            assert read_turn(client, field, third_turn)["task"]["state"] == "ready"
            assert stop(client, receipt["task_id"]).json()["state"] == "cancelled"
            assert cancelled.wait(4)
            assert third.wait(4)
            turn = settled(client, receipt["task_id"])
            child, = turn["consultations"]
            assert child["task"]["state"] == "cancelled" and child["task"]["code"] == "stopped"
            assert child["assignee_account"] is None and turn["reply"] is None
            observed = child["runtime_observed"]
            assert observed["unconfirmed_microusd"] == observed["accounted_microusd"] > 0
            assert observed["requests"][0]["usage"] is None
            assert clock(client)["conversation_inference_held"]
        finally:
            released.set()


def test_shared_tool_budget_and_case_requests_include_child_attempts(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        match len(requests):
            case 1:
                return consult(1)
            case 2:
                return tool_response(2, "get_farm_context")
            case 3:
                return finding(3, result_from(body)["evidence_id"])
            case 4:
                assert body.get("tool_choice") == "none"
                return tool_response(4, "get_farm_context")

    limits = PlatformLimits(root_tools=2)
    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy),
                               platform_limits=limits)) as client:
        turn = settled(client, send(client, "shared-tools").json()["task_id"])
        child, = turn["consultations"]
        assert child["task"]["state"] == "done"
        assert turn["task"]["code"] == "tool_limit"
        assert len(turn["runtime_observed"]["tools"]) + len(child["runtime_observed"]["tools"]) == 2
        assert len(requests) == 4


def test_root_timeout_fences_child_and_releases_clock_with_original_deadline(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    entered = Event()

    async def proxy(request):
        if "Read-only specialist consultation." in json.loads(request.content)["instructions"]:
            entered.set()
            await asyncio.sleep(5)
        return consult(1)

    limits = PlatformLimits(root_seconds=0.6, request_seconds=4, inactivity_seconds=4)
    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy),
                               platform_limits=limits)) as client:
        receipt = send(client, "root-timeout").json()
        assert entered.wait(4)
        turn = settled(client, receipt["task_id"])
        child, = turn["consultations"]
        assert child["task"]["deadline"] == child["task"]["original_root_deadline"] == turn["task"]["deadline"]
        assert child["task"]["code"] == turn["task"]["code"] == "timeout"
        assert child["assignee_account"] is None and turn["reply"] is None
        assert child["runtime_observed"]["unconfirmed_microusd"] > 0
        assert not clock(client).get("conversation_inference_held")


def test_invalid_specialist_text_is_inspectable_but_never_returned_as_evidence(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        match len(requests):
            case 1:
                return consult(1)
            case 2:
                return answer(2, "Unvalidated cause and fabricated approval.")
            case 3:
                assert result_from(body)["status"] == "failed"
                assert "evidence_id" not in result_from(body)
                return consult(3, brief="Paraphrase the earlier request.")
            case 4:
                assert result_from(body)["status"] == "failed"
                assert result_from(body)["data"]["assignee_account"] is None
                assert "evidence_id" not in result_from(body)
                return answer(4, "Manager makes no operational decision.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        turn = settled(client, send(client, "invalid-evidence").json()["task_id"])
        child, = turn["consultations"]
        assert child["task"]["code"] == "invalid_output"
        assert child["runtime_observed"]["partial_output"] == "Unvalidated cause and fabricated approval."
        assert child["assignee_account"] is None
        assert turn["reply"]["actor_id"] == "farm_manager"
        assert all(tool["evidence_id"] is None for tool in turn["runtime_observed"]["tools"])


def test_six_specialist_turns_cannot_be_renewed_by_rework(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    methods = ("drone_rgb", "drone_thermal", "ground_visual", "string_current_clamp")
    evidence = tuple(f"field_method:{method}" for method in methods)
    child_requests = 0

    async def proxy(request):
        nonlocal child_requests
        body = json.loads(request.content)
        outputs = [item for item in body["input"] if item.get("type") == "function_call_output"]
        if "Read-only specialist consultation." in body["instructions"]:
            child_requests += 1
            if child_requests > 6:
                return finding(10)
            method = methods[(child_requests - 1) % len(methods)]
            return tool_response(child_requests + 1, "get_field_method", json.dumps({"method": method}))
        if not outputs:
            return consult(1, evidence_ids=evidence)
        result = result_from(body)
        if len(outputs) == 1:
            assert result["data"]["code"] == "root_limit"
            return consult(8, evidence_ids=evidence,
                           rework={"prior_task_id": result["data"]["task_id"], "reason": "Retry the assessment."})
        assert result["code"] == "root_limit"
        return answer(9, "The specialist used its original model-turn allowance.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        turn = settled(client, send(client, "six-child-turns").json()["task_id"])
        child, = turn["consultations"]
        assert child["task"]["code"] == "root_limit"
        assert len(child["runtime_observed"]["requests"]) == child_requests == 6
        assert len(child["runtime_observed"]["tools"]) == 6
        assert turn["reply"]["actor_id"] == "farm_manager"


def test_private_evidence_and_corrections_stay_in_originating_dm(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    correction = "Private correction: pending reference comparison."
    note = "Scoped evidence for Alice: discolored patch, no measured effect."
    child_requests = []
    replies = []
    evidence_id = None

    async def proxy(request):
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            child_requests.append(body)
            assert correction not in json.dumps(body["input"])
            assert {tool["name"] for tool in body["tools"]} == {"get_private_evidence", "consult_peer"}
            if len(child_requests) == 1:
                assert note not in json.dumps(body)
                return tool_response(5, "get_private_evidence", '{"artifact_id":"artifact_other"}')
            if len(child_requests) == 2:
                assert result_from(body)["status"] == "refused"
                return tool_response(6, "get_private_evidence", json.dumps({"artifact_id": evidence_id}))
            receipt = result_from(body)
            assert receipt["data"]["content"] == note
            return finding(7, receipt["evidence_id"], summary="Platform saw Alice's scoped note and needs measured loss.")
        text = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if text == correction:
            return answer(1, "Field Ops recorded the correction.")
        if text == "Try to copy the DM note into the group.":
            if not any(item.get("type") == "function_call_output" for item in body["input"]):
                return consult(9, evidence_ids=(evidence_id,))
            assert result_from(body)["code"] == "evidence_scope"
            return answer(10, "No group evidence was available.")
        replies.append(body)
        if len(replies) == 1:
            return consult(2)
        if len(replies) == 2:
            assert result_from(body)["code"] == "evidence_scope"
            return consult(3, evidence_ids=(evidence_id,), brief="Assess the authorized note's electrical significance.")
        assert result_from(body)["data"]["assignee_account"]["summary"].startswith("Platform saw Alice")
        return answer(8, "Field Ops requests a measured comparison.")

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy), platform_enabled=False)
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        thread = dm(client, "alice", "field_ops_manager")
        case = send_dm(client, "alice", thread, "create-case", "Investigate B03.", intent="investigate",
                       asset_id="B03").json()["case_id"]
        old = send_dm(client, "alice", thread, "private-correction", correction, correction=True, case_id=case,
                      attachment=note).json()
        evidence_id = wait_dm(client, thread, old)["request"]["attachment"]["id"]
        receipt = send_dm(client, "alice", thread, "private-child", "Ask Platform about the scoped note.",
                          case_id=case).json()
        turn = wait_dm(client, thread, receipt)
        child, = turn["consultations"]
        assert turn["reply"]["actor_id"] == "field_ops_manager"
        assert child["task"]["audience"] == "alice"
        assert child["task"]["origin_conversation_id"] == thread["id"]
        assert child["task"]["evidence_scope"]["evidence_ids"] == [evidence_id]
        assert "farm-topology" not in child["task"]["source_ids"]
        assert [tool["status"] for tool in child["runtime_observed"]["tools"]] == ["refused", "ok"]
        assert client.get(path(thread), params={"demo_persona_id": "bob"}).status_code == 404
        group = send(client, "foreign-evidence", "Try to copy the DM note into the group.", case_id=case).json()
        assert settled(client, group["task_id"])["consultations"] == []
        assert evidence_id not in json.dumps(transcript(client))
        alice_events = [event for event in replay(port, "alice")
                        if event["kind"] == "conversation.activity" and event["entity_id"] == receipt["message_id"]]
        findings = [event for event in alice_events if event["payload"].get("assignee_account")]
        specialist, = findings
        assert specialist["audience"] == "alice" and specialist["payload"]["actor_id"] == "platform_engineer"
        assert specialist["payload"]["assignee_account"]["summary"] == child["assignee_account"]["summary"]
        assert evidence_id not in json.dumps(replay(port, "bob"))


def test_seventh_consultation_does_not_start_another_specialist(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    child_requests = 0
    methods = ("drone_rgb", "drone_thermal", "ground_visual", "string_current_clamp")

    async def proxy(request):
        nonlocal child_requests
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            child_requests += 1
            return finding(child_requests + 10)
        count = sum(item.get("type") == "function_call_output" for item in body["input"])
        if count == 7:
            assert result_from(body)["code"] == "consultation_limit"
            return answer(8, "Manager used all six consultations.")
        return consult(count + 1, evidence_ids=(f"field_method:{methods[count % 4]}",),
                       purpose="diagnosis" if count < 4 else "coverage")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        turn = settled(client, send(client, "six-consultations").json()["task_id"])
        assert turn["task"]["state"] == "done"
        assert len(turn["consultations"]) == child_requests == 6
        assert len(turn["runtime_observed"]["tools"]) == 7


def test_linked_roots_and_children_spend_the_same_case_model_allowance(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            return consult(1, evidence_ids=("case_evidence",))
        return tool_response(2, "get_case_evidence")

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy),
                     platform_limits=PlatformLimits(case_turns=2), platform_enabled=False)
    with TestClient(app) as client:
        case = send(client, "shared-case", intent="investigate", asset_id="B03").json()["case_id"]
        turn = settled(client, send(client, "first-case-chat", case_id=case).json()["task_id"])
        child, = turn["consultations"]
        assert child["task"]["code"] == turn["task"]["code"] == "case_limit"
        assert child["runtime_observed"]["tools"][0]["status"] == "ok"
        refused = settled(client, send(client, "different-message-id", case_id=case).json()["task_id"])
        assert refused["task"]["code"] == "case_limit"
        assert refused["runtime_observed"] is None
        assert len(requests) == 2


@pytest.mark.parametrize("case_turns", [2, 3])
def test_operations_keeps_diagnostic_episode_budget_across_reset(tmp_path, monkeypatch, case_turns):
    scope_proxy(monkeypatch)
    platform_requests = []
    chat_requests = []

    async def diagnosis(request):
        platform_requests.append(request)
        return await valid_diagnosis(request)

    async def chat(request):
        chat_requests.append(request)
        return answer(len(chat_requests), "Case observation acknowledged.")

    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=two_distinct_episodes(),
                     platform_transport=httpx.MockTransport(diagnosis), operations_transport=httpx.MockTransport(chat),
                     platform_limits=PlatformLimits(case_turns=case_turns), manager_enabled=False)
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        first, = client.get(QUEUE).json()["cases"]
        assert settled_case(client, first["id"])["tasks"][0]["last_outcome"]["code"] == "validated"
        receipt = send(client, "budget-before-reset", case_id=first["id"]).json()
        turn = settled(client, receipt["task_id"])
        assert turn["task"]["code"] == ("case_limit" if case_turns == 2 else "validated")
        assert len(platform_requests) == 2
        assert len(chat_requests) == case_turns - 2

        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        repeated, = client.get(QUEUE).json()["cases"]
        assert repeated["id"] != first["id"] and repeated["budget_id"] == first["budget_id"]
        receipt = send(client, "budget-after-reset", case_id=repeated["id"]).json()
        assert settled(client, receipt["task_id"])["task"]["code"] == "case_limit"
        assert settled_case(client, repeated["id"])["tasks"][0]["last_outcome"]["code"] == "case_limit"
        assert len(platform_requests) == 2
        assert len(chat_requests) == case_turns - 2

        receipt = send(client, "no-case", "An independent question.").json()
        assert settled(client, receipt["task_id"])["task"]["code"] == "validated"
        replay_to(client, wall, 525)
        independent = next(case for case in client.get(QUEUE).json()["cases"] if case["asset_id"] == "B02-I05")
        assert independent["budget_id"] != first["budget_id"]
        assert settled_case(client, independent["id"])["tasks"][0]["last_outcome"]["code"] == "validated"
        assert len(platform_requests) == 4 and len(chat_requests) == case_turns - 1


def test_same_tick_crew_correction_invalidates_a_completed_consultation(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    held, release = Event(), Event()
    summaries = []
    specialist_facts = []
    accounts = []
    original_text = "Crew is available under the first report."
    corrected_text = "Crew is unavailable under the corrected report."

    async def proxy(request):
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            scoped = decode_prompt(body)["Scoped specialist brief"]
            brief = scoped["brief"]
            summaries.append(brief)
            specialist_facts.append(scoped["operational_fact"]["id"])
            return finding(2, summary=brief)
        context = decode_prompt(body)["Current attributed request and protected context"]
        if context["audience"] == "alice":
            return answer(9, "Crew report acknowledged.")
        fact, = context["operational_facts"]
        if any(item.get("type") == "function_call_output" for item in body["input"]):
            accounts.append(result_from(body)["data"]["assignee_account"]["summary"])
            if fact["revision"] == 1:
                held.set()
                while not release.is_set():
                    await asyncio.sleep(0.01)
            return answer(3, "Manager synthesized the scoped finding.")
        return consult(1, brief=original_text if fact["available"] else corrected_text,
                       purpose="operational_advice", evidence_ids=("field_method:drone_rgb",))

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy),
                     platform_limits=PlatformLimits(case_turns=8), platform_enabled=False)
    with TestClient(app) as client:
        case = send(client, "crew-case", intent="investigate", asset_id="B03").json()["case_id"]
        thread = dm(client, "alice", "field_ops_manager")
        first_fact = crew_report(client, thread, "crew-first", True)
        wait_dm(client, thread, first_fact)
        tick = clock(client)["tick"]
        first = send(client, "consult-first-fact", case_id=case).json()
        try:
            assert held.wait(4)
            corrected = crew_report(client, thread, "crew-correction", False, revision=1)
            wait_dm(client, thread, corrected)
            prior = settled(client, first["task_id"])
            assert prior["task"]["code"] == "superseded" and prior["reply"] is None
            assert prior["task"]["checkpoint_invalidated_by"] == corrected["shared_fact"]["id"]
            original, = prior["consultations"]
            assert original["assignee_account"]["summary"] == original_text
            assert prior["runtime_observed"]["unconfirmed_microusd"] > 0

            second = send(client, "consult-corrected-fact", case_id=case).json()
            fresh = settled(client, second["task_id"])
            third = send(client, "duplicate-corrected-fact", case_id=case).json()
            duplicate = settled(client, third["task_id"])
            assert accounts == [original_text, corrected_text, corrected_text]
            assert fresh["task"]["code"] == duplicate["task"]["code"] == "validated"
            revised, = fresh["consultations"]
            assert revised["task"]["evidence_scope"]["version"] != original["task"]["evidence_scope"]["version"]
            assert duplicate["consultations"] == []
            assert duplicate["runtime_observed"]["tools"][0]["evidence"]["task_id"] == revised["task"]["id"]
            assert summaries == [original_text, corrected_text]
            assert specialist_facts == [first_fact["shared_fact"]["id"], corrected["shared_fact"]["id"]]
            assert clock(client)["tick"] == tick
            exhausted = send(client, "fact-does-not-renew-budget", case_id=case).json()
            assert settled(client, exhausted["task_id"])["task"]["code"] == "case_limit"
        finally:
            release.set()


@pytest.mark.parametrize("outcome", ["invalid_output", "timeout", "validated"])
def test_dm_duplicate_reflects_actual_completed_group_outcome(tmp_path, monkeypatch, outcome):
    scope_proxy(monkeypatch)
    child_calls = 0
    result_receipts = []

    async def proxy(request):
        nonlocal child_calls
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            child_calls += 1
            if outcome == "timeout":
                await asyncio.sleep(3)
            if outcome == "validated":
                return finding(2)
            return answer(2, "An unvalidated specialist claim.")
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return consult(1, evidence_ids=("field_method:drone_rgb",))
        result_receipts.append(result_from(body))
        return answer(3, "Acknowledged the available consultation status.")

    app = create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy),
                     platform_limits=PlatformLimits(inactivity_seconds=0.6, request_seconds=0.6))
    with TestClient(app) as client:
        original = settled(client, send(client, "original-group-result").json()["task_id"])
        child, = original["consultations"]
        assert child["task"]["code"] == outcome
        thread = dm(client, "alice", "field_ops_manager")
        duplicate = send_dm(client, "alice", thread, "dm-duplicate", "Check the same evidence.").json()
        turn = wait_dm(client, thread, duplicate)
        tool, = turn["runtime_observed"]["tools"]
        assert tool["status"] == ("ok" if outcome == "validated" else "failed")
        assert tool["evidence_id"] is None
        assert tool["evidence"]["task_id"] == child["task"]["id"]
        assert tool["evidence"]["status"] == ("done" if outcome == "validated" else "blocked")
        assert "assignee_account" not in result_receipts[-1]["data"]
        assert "evidence_id" not in result_receipts[-1]
        assert turn["reply"]["actor_id"] == "field_ops_manager"
        assert child_calls == 1 and turn["consultations"] == []


def test_pending_reference_follows_origin_grants_in_exact_transcript_and_sse(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    database = tmp_path / "farm.sqlite3"
    entered, release = Event(), Event()
    child_calls = 0
    independent = "Unrelated public status."

    async def proxy(request):
        nonlocal child_calls
        body = json.loads(request.content)
        if "Read-only specialist consultation." in body["instructions"]:
            child_calls += 1
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
            return finding(2)
        text = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if text in (independent, "Unrelated activity after revocation."):
            return answer(3, "Unrelated activity is visible.")
        return consult(1, evidence_ids=("case_evidence",))

    def set_bob_telemetry(enabled):
        # The demo has no grant administration endpoint. Simulate a source
        # grant change at the access configuration boundary.
        with connect(database) as db, db:
            grant = db.execute("SELECT workspace_id, role FROM demo_personas WHERE id = 'bob'").fetchone()
            values = (*grant, "farm-inspection", "synthetic-telemetry")
            if enabled:
                db.execute("INSERT INTO demo_grants VALUES (?, ?, ?, ?)", values)
            else:
                db.execute("DELETE FROM demo_grants WHERE workspace_id = ? AND role = ? AND task_id = ? AND source_id = ?",
                           values)

    def exact(client, conversation_url, receipt):
        response = client.get(conversation_url, params={"message_ids": receipt["message_id"]})
        assert response.status_code == 200
        return response.json()["turns"]

    app = create_app(database, operations_transport=httpx.MockTransport(proxy), platform_enabled=False)
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        group_url = "/api/conversations/solar-operations/messages"
        harmless = send(client, "unrelated-before", independent).json()
        assert settled(client, harmless["task_id"])["reply"]
        case_id = send(client, "case-for-reference", intent="investigate", asset_id="B03").json()["case_id"]
        before = replay(port)[-1]["id"]
        original = send(client, "bob-group-request", persona="bob", case_id=case_id).json()
        try:
            assert entered.wait(4)
            original_turn, = exact(client, group_url, original)
            peer, = original_turn["consultations"]
            peer_id = peer["task"]["id"]
            thread = dm(client, "alice", "field_ops_manager")
            derived = send_dm(client, "alice", thread, "alice-duplicates", "Ask Platform for the same scope.",
                              case_id=case_id).json()
            assert wait_dm(client, thread, derived)["task"]["code"] == "pending_peer"
            assert peer_id in json.dumps(exact(client, path(thread), derived))
            authorized = replay(port, last_id=before)
            assert {e["entity_id"] for e in authorized if peer_id in json.dumps(e)} == {
                original["message_id"], derived["message_id"],
            }
            with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as stream:
                stream.request("GET", "/api/events?demo_persona_id=alice",
                               headers={"Last-Event-ID": str(authorized[-1]["id"])})
                with stream.getresponse() as response:
                    assert response.status == 200
                    while (line := response.readline()).strip() != b": caught up":
                        assert line
                    set_bob_telemetry(False)
                    live = []
                    while (line := response.readline()).strip() != b"event: conversation.scope_changed":
                        assert line
                        live.append(line)
                    visible = send_dm(client, "alice", thread, "unrelated-after",
                                      "Unrelated activity after revocation.").json()
                    assert wait_dm(client, thread, visible)["reply"]
                    while visible["message_id"].encode() not in (line := response.readline()):
                        assert line
                        live.append(line)
                    assert peer_id.encode() not in b"".join(live)
            assert exact(client, group_url, original) == []
            assert exact(client, path(thread), derived) == []
            assert exact(client, group_url, harmless)
            revoked = replay(port, last_id=before)
            assert peer_id not in json.dumps(revoked)
            assert {e["entity_id"] for e in revoked}.isdisjoint({original["message_id"], derived["message_id"]})

            set_bob_telemetry(True)
            assert peer_id in json.dumps(exact(client, group_url, original))
            assert peer_id in json.dumps(exact(client, path(thread), derived))
            restored = replay(port, last_id=before)
            assert {e["entity_id"] for e in restored if peer_id in json.dumps(e)} == {
                original["message_id"], derived["message_id"],
            }
            assert child_calls == 1
        finally:
            release.set()


def test_restart_preserves_linked_work_charged_under_legacy_case_id(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    database = tmp_path / "farm.sqlite3"
    requests = []

    async def proxy(request):
        requests.append(request)
        if len(requests) == 1:
            return consult(1, evidence_ids=("case_evidence",))
        return finding(2)

    def app():
        return create_app(database, operations_transport=httpx.MockTransport(proxy), platform_enabled=False,
                          platform_limits=PlatformLimits(case_turns=2))

    with TestClient(app()) as client:
        case_id = send(client, "legacy-case", intent="investigate", asset_id="B03").json()["case_id"]
        first = send(client, "legacy-operations", case_id=case_id).json()
        turn = settled(client, first["task_id"])
        assert turn["task"]["code"] == "case_limit"
        assert [len(observed["requests"]) for observed in (
            turn["runtime_observed"], turn["consultations"][0]["runtime_observed"],
        )] == [1, 1]

    # Emulate the previous stored format. The provider receipts stay intact.
    with connect(database) as db, db:
        db.execute("UPDATE platform_roots SET budget_id = ?", (case_id,))

    with TestClient(app()) as client:
        current = clock(client)
        if current["state"] == "paused":
            assert command(client, "resume", current).status_code == 200
        repeated = send(client, "modern-operations", case_id=case_id).json()
        blocked = settled(client, repeated["task_id"])
        assert blocked["task"]["code"] == "case_limit" and blocked["runtime_observed"] is None
        original = settled(client, first["task_id"])
        assert original["runtime_observed"] == turn["runtime_observed"]
        assert original["consultations"] == turn["consultations"]
        assert len(requests) == 2
