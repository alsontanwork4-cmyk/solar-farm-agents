import asyncio
import json
from threading import Event
from time import monotonic, sleep

import httpx
from fastapi.testclient import TestClient

from backend.api import create_app

from tests.test_operations import MESSAGES
from tests.test_replay import clock, command


def dm(client, persona, role):
    conversations = client.get("/api/bootstrap", params={"demo_persona_id": persona}).json()["conversations"]
    return next(item for item in conversations if item["audience"] == persona
                and any(member["id"] == role for member in item["members"]))


def path(conversation):
    return f"/api/conversations/{conversation['id']}/messages"


def send(client, persona, conversation, key, text, **fields):
    return client.post(path(conversation), params={"demo_persona_id": persona}, json={
        "client_message_id": key, "context_epoch": clock(client)["context_epoch"], "text": text, **fields,
    })


def test_persona_membership_and_addressed_role_at_http(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        for persona in ("alice", "bob"):
            ids = set()
            for role in ("farm_manager", "platform_engineer", "field_ops_manager"):
                thread = dm(client, persona, role)
                ids.add(thread["id"])
                assert {member["id"] for member in thread["members"]} == {persona, role}
                command = send(client, persona, thread, "same-key", "Question for my selected agent.")
                assert command.status_code == 202
                receipt = command.json()
                assert receipt["recipient_id"] == role
                assert send(client, persona, thread, "same-key", "Question for my selected agent.").json() == receipt
                own = client.get(path(thread), params={"demo_persona_id": persona}).json()["turns"]
                assert [turn["request"]["audience"] for turn in own] == [persona]
                foreign = "bob" if persona == "alice" else "alice"
                assert client.get(path(thread), params={"demo_persona_id": foreign}).status_code == 404
                assert send(client, foreign, thread, "forged", "Foreign post").status_code == 404
                assert send(client, persona, thread, "forged", "Forged post", actor_id=role).status_code == 422
                assert send(client, role, thread, "forged", "Forged persona").status_code == 403
                assert client.get(MESSAGES, params={"message_ids": receipt["message_id"]}).json()["turns"] == []
            assert len(ids) == 3


def test_private_case_artifact_retrieval_and_sse(tmp_path):
    from tests.test_events import replay, serve

    marker = "PRIVATE-CREW-ROTA-EXCERPT"
    with serve(create_app(tmp_path / "farm.sqlite3")) as port:
        # Both server-side permissions and the live SSE stream use normal HTTP.
        with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            alice = dm(client, "alice", "field_ops_manager")
            bob = dm(client, "bob", "field_ops_manager")
            investigate = send(client, "alice", alice, "investigate", "Private personal marker ALICE-NOTES.",
                               intent="investigate", asset_id="B03")
            assert investigate.status_code == 202
            case = investigate.json()
            assert case["recipient_id"] == "field_ops_manager"
            assert case["case_task_recipient_id"] == "platform_engineer"
            assert case["case_id"] and case["case_asset_id"] == "B03"
            detail = client.get(f"/api/cases/{case['case_id']}?demo_persona_id=bob")
            assert detail.json()["owner_id"] == "farm_manager"
            assert case["message_id"] not in detail.text and "ALICE-NOTES" not in detail.text
            assert send(client, "bob", bob, "new", "Investigate another block.", intent="investigate",
                        asset_id="B04").status_code == 403
            attach = send(client, "bob", bob, "attach", "My separate private question.",
                          intent="investigate", case_id=case["case_id"]).json()
            assert attach["task_id"] == case["task_id"]
            posted = send(client, "alice", alice, "with-note", "See my private note.", case_id=case["case_id"],
                          attachment=marker)
            assert posted.status_code == 202
            own = client.get(path(alice)).json()["turns"]
            request = next(turn["request"] for turn in own if turn["request"]["id"] == posted.json()["message_id"])
            artifact_id = request["attachment"]["id"]
            assert request["attachment"]["case_id"] == case["case_id"]
            assert marker not in str(request)
            artifact_url = f"/api/evidence/{artifact_id}/content"
            evidence = client.get(artifact_url)
            assert (evidence.status_code, evidence.text, evidence.headers["Cache-Control"]) == (200, marker, "no-store")
            assert client.get(artifact_url, params={"demo_persona_id": "bob"}).status_code == 404
            assert client.get(path(bob), params={"demo_persona_id": "bob", "message_ids": request["id"]}).json()["turns"] == []
            assert client.post(path(alice).removesuffix("/messages") + f"/tasks/{posted.json()['task_id']}/stop",
                               params={"demo_persona_id": "bob"}).status_code == 404
            bob_events = str(replay(port, "bob"))
            alice_events = str(replay(port, "alice"))
            assert artifact_id in alice_events and marker not in alice_events
            assert all(item not in bob_events for item in (artifact_id, "ALICE-NOTES", case["message_id"], marker))
            assert "My separate private question." in bob_events
            assert "My separate private question." not in alice_events
            assert command(client, "reset", clock(client)).status_code == 200
            assert client.get(artifact_url).status_code == 404
            assert artifact_id not in str(replay(port, "alice"))


def test_typed_crew_report_corrects_shared_context_without_republishing_the_dm(tmp_path, monkeypatch):

    from tests.test_events import replay, serve
    from tests.test_operations import answer, decode_prompt
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    requests = []
    entered = Event()
    release = Event()

    async def proxy(request):
        prompt = decode_prompt(json.loads(request.content))
        requests.append(prompt)
        protected = prompt["Current attributed request and protected context"]
        if protected["request"]["text"] == "Can the crew visit before noon?":
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.01)
        return answer(len(requests), "Controlled role reply.")

    with serve(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as port:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            alice = dm(client, "alice", "field_ops_manager")
            bob = dm(client, "bob", "field_ops_manager")
            marker = "PERSONAL-DM-MARKER"
            for key, value in (("unclear", f"The crew might be unavailable. {marker}"),
                               ("confidential", "Keep this private: the cleaning crew is unavailable today."),
                               ("conflict", "I hear contradictory crew availability reports."),
                               ("command", "Clean now.")):
                assert send(client, "alice", alice, key, value).status_code == 202
            assert client.get(MESSAGES).json().get("shared_facts", []) == []
            assert client.get("/api/cases").json()["cases"] == []
            assert send(client, "alice", alice, "mixed", "This is private.",
                        crew_report={"available": False}).status_code == 422

            def report(thread, persona, key, available, expected_revision=None):
                return client.post(path(thread), params={"demo_persona_id": persona}, json={
                    "client_message_id": key, "context_epoch": clock(client)["context_epoch"],
                    "crew_report": {"available": available, "expected_revision": expected_revision},
                })

            assert report(bob, "bob", "not-operator", False).status_code == 403
            first = report(alice, "alice", "unavailable", False)
            assert first.status_code == 202
            original = first.json()["shared_fact"]
            assert (original["statement"], original["resource_id"], original["reported_by"], original["status"],
                    original["revision"]) == (
                        "Cleaning crew unavailable today.", "CREW-01", "alice", "operator_reported", 1,
                    )
            assert original["valid_from"].startswith("2026-12-02T00:00:")
            assert original["valid_until"].startswith("2026-12-03T00:00:")
            assert report(alice, "alice", "unavailable", False).json() == first.json()
            assert report(alice, "alice", "conflicting", True).status_code == 409
            held = send(client, "bob", bob, "held", "Can the crew visit before noon?").json()
            assert entered.wait(8)
            assert requests[-1]["Current attributed request and protected context"]["operational_facts"] == [original]
            corrected = report(alice, "alice", "correction", True, 1)
            assert corrected.status_code == 202
            assert report(alice, "alice", "stale", False, 1).status_code == 409
            current = corrected.json()["shared_fact"]
            assert (current["supersedes_id"], current["revision"], current["statement"]) == (
                original["id"], 2, "Cleaning crew available today.",
            )
            release.set()

            def settled(thread, persona, receipt):
                until = monotonic() + 8
                while monotonic() < until:
                    turns = client.get(path(thread), params={"demo_persona_id": persona,
                                       "message_ids": receipt["message_id"]}).json()["turns"]
                    if turns and turns[0]["task"]["state"] in ("done", "blocked", "cancelled"):
                        return turns[0]
                    sleep(0.02)
                raise AssertionError(receipt)

            stale = settled(bob, "bob", held)
            assert stale["task"]["code"] == "superseded"
            assert stale["task"]["checkpoint_invalidated_by"] == current["id"]
            assert stale["reply"] is None
            later = send(client, "bob", bob, "fresh", "What is the current crew report?").json()
            assert settled(bob, "bob", later)["task"]["state"] == "done"
            assert requests[-1]["Current attributed request and protected context"]["operational_facts"] == [current]
            shared = client.get(MESSAGES, params={"demo_persona_id": "bob"}).json()
            assert shared["shared_facts"] == [current, original]
            assert shared["turns"] == []
            events = str(replay(port, "bob"))
            for forbidden in (marker, first.json()["message_id"], corrected.json()["message_id"], alice["id"]):
                assert forbidden not in str(shared) and forbidden not in events
            assert current["id"] in events and original["id"] in events


def test_corrected_fact_fences_a_manager_case_checkpoint(tmp_path, monkeypatch):

    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import eventually
    from tests.test_manager_decisions import decision_reply
    from tests.test_manager_review_runtime import case_url, held_manager, review_request
    from tests.test_operations import answer
    from tests.test_platform_diagnosis import FIXTURE, scope_proxy
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    wall = WallClock()
    checkpoints = []

    def capture_checkpoint(body):
        content = next(item["content"] for item in body["input"] if item["role"] == "user")
        if isinstance(content, list):
            content = content[0]["text"]
        checkpoints.append(json.loads(content))
        return True

    proxy, entered, release, late = held_manager(decision_reply, capture_checkpoint)
    async def operations_proxy(_request):
        return answer(1, "Controlled report acknowledgment.")

    with TestClient(create_app(
        tmp_path / "manager.sqlite3", monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
        platform_transport=httpx.MockTransport(proxy), operations_transport=httpx.MockTransport(operations_proxy),
    )) as client:
        alice = dm(client, "alice", "farm_manager")

        def report(key, available, revision=None):
            return client.post(path(alice), json={
                "client_message_id": key, "context_epoch": clock(client)["context_epoch"],
                "crew_report": {"available": available, "expected_revision": revision},
            }).json()["shared_fact"]

        initial = report("manager-initial", False)
        eventually(lambda: client.get(path(alice)).json()["turns"], lambda turns: turns[0]["task"]["state"] == "done")
        replay_to(client, wall, 514)
        assert entered.wait(8)
        try:
            assert checkpoints[0]["operational_facts"] == [initial]
            url = case_url(client)
            case = lambda: client.get(url).json()
            correction = report("manager-correction", True, initial["revision"])
        finally:
            release.set()
        assert late.wait(8)
        stale_case = eventually(case, lambda view: any(
            item["kind"] == "decision" and item["state"] == "cancelled" for item in view["tasks"]
        ))
        stale = next(item for item in stale_case["tasks"] if item["kind"] == "decision")
        assert stale["checkpoint"] is None
        assert stale["checkpoint_invalidated_by"] == correction["id"]
        assert stale_case["decisions"] == []
        assert not clock(client).get("diagnostic_hold_task_id")
        fresh = client.post(url + "/decisions", json=review_request(client, url, "fresh-after-correction"))
        assert fresh.status_code == 202
        result = eventually(case, lambda view: bool(view["decisions"]))
        latest = next(item for item in result["tasks"] if item["id"] == fresh.json()["id"])
        assert json.loads(latest["checkpoint"])["operational_facts"] == [correction]
        assert latest["checkpoint_invalidated_by"] is None
        third = report("manager-new-context", False, correction["revision"])
        followup = client.post(url + "/decisions", json=review_request(client, url, "after-completed-decision"))
        assert followup.status_code == 202
        next_case = eventually(case, lambda view: len(view["decisions"]) == 2)
        new_task = next(item for item in next_case["tasks"] if item["id"] == followup.json()["id"])
        previous = json.loads(new_task["checkpoint"])["prior_decision"]
        assert previous["checkpoint_invalidated_by"] == third["id"]
        assert "rationale" not in previous


def test_sdk_history_and_evidence_stay_in_the_dm_and_case(tmp_path, monkeypatch):

    from tests.test_operations import answer, decode_prompt
    from tests.test_platform_diagnosis import result_from, scope_proxy, tool_response

    scope_proxy(monkeypatch)
    requests = []
    tool_results = []
    probes = {}

    async def proxy(request):
        body = json.loads(request.content)
        prompt = decode_prompt(body)
        requests.append(prompt)
        if any(item.get("type") == "function_call_output" for item in body["input"]):
            tool_results.append(result_from(body))
        else:
            text = prompt["Current attributed request and protected context"]["request"]["text"]
            if text in probes:
                tool, arguments = probes[text]
                return tool_response(len(requests), tool, json.dumps(arguments))
        return answer(len(requests), "Controlled addressed reply.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        def ask(persona, thread, key, text, **fields):
            response = send(client, persona, thread, key, text, **fields)
            assert response.status_code == 202, response.text
            message_id = response.json()["message_id"]
            until = monotonic() + 8
            while monotonic() < until:
                turn, = client.get(path(thread), params={"demo_persona_id": persona, "message_ids": message_id}).json()["turns"]
                if turn["task"]["state"] in ("done", "blocked"):
                    return turn
                sleep(0.02)
            raise AssertionError(response.json())

        def lookup(persona, thread, key, tool, **args):
            probes[key] = tool, args
            turn = ask(persona, thread, key, key, case_id=case)
            if turn["task"]["state"] == "blocked":
                assert turn["task"]["code"] == "out_of_scope"
                assert turn["reply"] is None
                tool_receipt, = turn["runtime_observed"]["tools"]
                return tool_receipt
            assert turn["task"]["state"] == "done"
            return tool_results[-1]

        alice = dm(client, "alice", "platform_engineer")
        bob = dm(client, "bob", "platform_engineer")
        other_role = dm(client, "alice", "field_ops_manager")
        case = send(client, "alice", alice, "sdk-case", "Investigate my scope.", intent="investigate", asset_id="B03").json()["case_id"]
        archived = ask("alice", alice, "old-correction", "Scoped correction 18-SDK.", correction=True, case_id=case,
                       attachment="Private attachment content 18-SDK.")
        assert archived["reply"]["actor_id"] == "platform_engineer"
        old_id = archived["request"]["id"]
        evidence = archived["request"]["attachment"]["id"]
        for index in range(7):
            assert ask("alice", alice, f"tail-{index}", f"Later complete exchange {index}.")["reply"]
        prompt = requests[-1]["Current attributed request and protected context"]
        assert [entry["id"] for entry in prompt["unresolved_corrections"]] == [old_id]
        assert old_id not in json.dumps(requests[-1].get("Optional completed conversation exchanges", []))

        visible = lookup("alice", alice, "lookup-own-history", "search_history", message_id=old_id)
        assert visible["data"]["matches"][0][0]["text"] == "Scoped correction 18-SDK."
        own_evidence = lookup("alice", alice, "lookup-own-evidence", "get_private_evidence", artifact_id=evidence)
        assert own_evidence["data"]["content"] == "Private attachment content 18-SDK."
        for persona, thread in (("bob", bob), ("alice", other_role)):
            hidden = lookup(persona, thread, f"lookup-foreign-history-{persona}", "search_history", message_id=old_id)
            assert hidden["data"]["matches"] == []
            assert requests[-2]["Current attributed request and protected context"]["unresolved_corrections"] == []
            refused = lookup(persona, thread, f"lookup-foreign-evidence-{persona}", "get_private_evidence", artifact_id=evidence)
            assert refused["status"] == "refused"
            assert "Private attachment content" not in json.dumps(refused)
            assert send(client, persona, thread, f"forged-resolution-{persona}", "Resolve the correction.",
                        resolves=[old_id]).status_code == 422
        assert ask("alice", alice, "explicit-resolution", "Resolve my correction.", resolves=[old_id])["reply"]
        ask("alice", alice, "after-resolution", "Review remaining corrections.")
        assert requests[-1]["Current attributed request and protected context"]["unresolved_corrections"] == []


def test_correction_fences_a_report_answer_in_the_platform_dm(tmp_path, monkeypatch):

    from tests.test_inspection_jobs import eventually
    from tests.test_operations import answer
    from tests.test_platform_diagnosis import scope_proxy

    scope_proxy(monkeypatch)
    entered = Event()
    release = Event()
    calls = 0

    async def proxy(_request):
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            try:
                while not release.is_set():
                    await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                pass
        return answer(calls, "Controlled report reply.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(proxy))) as client:
        thread = dm(client, "alice", "platform_engineer")
        def report(key, available, revision=None):
            return client.post(path(thread), json={
                "client_message_id": key, "context_epoch": clock(client)["context_epoch"],
                "crew_report": {"available": available, "expected_revision": revision},
            }).json()

        original = report("platform-original", False)
        try:
            assert entered.wait(8)
            updated = report("platform-correction", True, original["shared_fact"]["revision"])
        finally:
            release.set()
        stale = eventually(lambda: client.get(path(thread), params={"message_ids": original["message_id"]}).json()["turns"][0],
                           lambda turn: turn["task"]["state"] in ("cancelled", "done"))
        assert stale["task"]["checkpoint_invalidated_by"] == updated["shared_fact"]["id"]
        assert stale["task"]["code"] == "superseded"
        assert stale["reply"] is None


def test_expired_crew_report_leaves_future_dm_context(tmp_path, monkeypatch):

    from tests.test_inspection_jobs import eventually
    from tests.test_operations import answer, decode_prompt
    from tests.test_platform_diagnosis import scope_proxy
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    prompts = []
    wall = WallClock()

    async def proxy(request):
        prompts.append(decode_prompt(json.loads(request.content)))
        return answer(len(prompts), "Controlled report reply.")

    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, platform_enabled=False,
                               operations_transport=httpx.MockTransport(proxy))) as client:
        alice = dm(client, "alice", "field_ops_manager")
        initial = client.post(path(alice), json={
            "client_message_id": "day-one", "context_epoch": clock(client)["context_epoch"],
            "crew_report": {"available": False},
        }).json()

        def settled(receipt):
            return eventually(lambda: client.get(path(alice), params={"message_ids": receipt["message_id"]}).json()["turns"][0],
                              lambda turn: turn["task"]["state"] == "done")

        settled(initial)
        assert command(client, "start", clock(client)).status_code == 200
        wall.seconds += 900
        deadline = monotonic() + 45
        while clock(client)["farm_time"] < initial["shared_fact"]["valid_until"] and monotonic() < deadline:
            sleep(0.05)
        assert clock(client)["farm_time"] >= initial["shared_fact"]["valid_until"]
        settled(send(client, "alice", alice, "next-day", "What is today's crew availability?").json())
        assert "operational_facts" not in prompts[-1]["Current attributed request and protected context"]
        assert "Cleaning crew unavailable today." not in json.dumps(prompts[-1])
        assert client.get(MESSAGES).json()["shared_facts"] == [initial["shared_fact"]]


def test_dm_stop_shares_the_clock_barrier_without_exposing_its_task(tmp_path, monkeypatch):

    from tests.test_events import replay, serve
    from tests.test_inspection_jobs import eventually
    from tests.test_platform_diagnosis import scope_proxy
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    wall = WallClock()
    entered = Event()
    cancelled = Event()

    async def proxy(_request):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_mode="adaptive",
                     operations_transport=httpx.MockTransport(proxy))
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        assert command(client, "start", clock(client)).status_code == 200
        alice = dm(client, "alice", "field_ops_manager")
        receipt = send(client, "alice", alice, "private-hold", "Private barrier request 18-SOL11.").json()
        assert entered.wait(8)
        bob_clock = client.get("/api/farm/snapshot", params={"demo_persona_id": "bob"}).json()["replay"]
        assert bob_clock["conversation_inference_held"] is True
        assert "diagnostic_hold_task_id" not in bob_clock
        assert receipt["task_id"] not in json.dumps(bob_clock)
        assert receipt["task_id"] not in json.dumps(replay(port, "bob"))
        assert command(client, "skip", bob_clock).status_code == 409
        wall.seconds += 120
        stop_url = path(alice).removesuffix("/messages") + f"/tasks/{receipt['task_id']}/stop"
        assert client.post(stop_url, params={"demo_persona_id": "bob"}).status_code == 404
        assert clock(client)["tick"] == 510
        stopped = client.post(stop_url).json()
        assert stopped["state"] == "cancelled" and stopped["code"] == "stopped"
        assert cancelled.wait(8)
        released = clock(client)
        assert not released.get("conversation_inference_held") and released["tick"] == 510
        turn, = client.get(path(alice)).json()["turns"]
        assert len(turn["runtime_observed"]["requests"]) == 1
        assert turn["reply"] is None
        wall.seconds += 1
        eventually(lambda: clock(client), lambda value: value["tick"] == 511)
