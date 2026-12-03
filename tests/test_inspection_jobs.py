import asyncio
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from time import monotonic, sleep

import pytest
import httpx
from fastapi.testclient import TestClient

from backend.platform_config import PlatformLimits
from backend.replay_fixture import CloudWindow, IrradianceReference, ReplayFixture, StringWindow
from tests.test_events import replay, serve
from tests.test_case_queue import replay_to
from tests.test_platform_diagnosis import (
    FIXTURE, GAP_FIXTURE, answer_response, app_for, assessment, prepare_checkpoint, result_from, scope_proxy, settled,
    tool_response,
)
from tests.test_replay import WallClock, clock, command, observations


def demo_request(client, case, action="string_current_clamp", target="B02-I03-M04", **changes):
    replay = clock(client)
    return {
        "command_id": f"demo-{action}-{target}", "run_id": replay["run_id"],
        "replay_version": replay["version"], "case_revision": case["revision"],
        "inspection_type": action, "target_id": target, **changes,
    }


def test_operator_can_queue_a_scoped_demo_assignment(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)

    async def proxy(request):
        body = json.loads(request.content)
        if any(item.get("type") == "function_call_output" for item in body["input"]):
            return answer_response(2, assessment(result_from(body)["evidence_id"]))
        return tool_response(1, "check_data_quality")

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        case = settled(client, client.get("/api/cases").json()["cases"][0]["id"])
        base = f"/api/cases/{case['id']}/inspections"
        request = demo_request(client, case)
        assert client.post(base + "/demo-assignments", params={"demo_persona_id": "bob"}, json=request).status_code == 403
        response = client.post(base + "/demo-assignments", json=request)
        assert response.status_code == 202, response.text
        assignment = response.json()
        assert (assignment["origin"], assignment["version"], assignment["authorized_by"]) == ("controlled_demo", 1, "alice")
        assert (assignment["target_ids"], assignment["allowed_types"]) == (["B02-I03-M04"], ["string_current_clamp"])
        assert (assignment["quantity_cap"], assignment["cost_cap_usd"]) == (1, 80)
        assert assignment["objective"]
        assert client.post(base + "/demo-assignments", json=request).json() == assignment
        assert client.get(base).json()["assignments"] == [assignment]


def eventually(read, ready, seconds=7):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        value = read()
        if ready(value):
            return value
        sleep(0.04)
    if isinstance(value, dict) and "tasks" in value:
        value = [(task["kind"], task["state"], task.get("last_outcome")) for task in value["tasks"]]
    elif isinstance(value, dict) and "options" in value:
        value = {key: item for key, item in value.items() if key != "options"}
    raise AssertionError(f"Never reached the expected state: {value}")


def function_output(body):
    return next((item["output"] for item in reversed(body["input"]) if item.get("type") == "function_call_output"), None)


def intent(body, **updates):
    assignment = json.loads(body["input"][0]["content"])["assignment"]
    return {"assignment_id": assignment["id"], "assignment_version": assignment["version"], "quote_version": 1,
            "action_id": assignment["id"] + ":order", "inspection_type": assignment["allowed_types"][0],
            "target_id": assignment["target_ids"][0], "quantity": 1, **updates}


async def workflow_proxy(request):
    body = json.loads(request.content)
    instructions = body["instructions"]
    output = function_output(body)
    if instructions.startswith("INSPECTION ORDER"):
        if output:
            return answer_response(2, {"job_id": json.loads(output).get("data", {}).get("job_id", "no-job")})
        return tool_response(1, "request_inspection", json.dumps(intent(body)))
    if instructions.startswith(("INSPECTION INTERPRETATION", "INSPECTION SYNTHESIS")):
        if output is None:
            return tool_response(1, "read_inspection_evidence")
        reply = json.loads(output[0]["text"] if isinstance(output, list) else output)
        if reply.get("data") is None:
            return answer_response(2, {"evidence_id": "missing", "disposition": "inconclusive",
                                       "claims": [{"kind": "uncertain", "asset_ids": ["missing"]}]})
        data = reply["data"]
        kind = "current_readings" if data["test_type"] == "string_current_clamp" else "uncertain"
        return answer_response(2, {"evidence_id": reply["evidence_id"], "disposition": "inconclusive",
                                   "claims": [{"kind": kind, "asset_ids": data["evidence"]["covered_asset_ids"]}]})
    if output:
        return answer_response(2, assessment(json.loads(output)["evidence_id"]))
    return tool_response(1, "check_data_quality")


def test_clamp_job_waits_for_farm_ticks_then_wakes_both_roles(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy)) as client:
        replay_to(client, wall, 514)
        case_id = client.get("/api/cases").json()["cases"][0]["id"]
        case = settled(client, case_id)
        base = f"/api/cases/{case_id}/inspections"
        assert client.post(base + "/demo-assignments", json=demo_request(client, case)).status_code == 202
        scheduled = eventually(lambda: client.get(base).json(), lambda view: bool(view["jobs"]))["jobs"][0]
        assert (scheduled["status"], scheduled["reserved_usd"], scheduled["charged_usd"]) == ("scheduled", 80, 0)
        assert scheduled["attended_at_farm"] is None
        eventually(lambda: clock(client), lambda item: item.get("diagnostic_hold_task_id") is None)
        replay_to(client, wall, 515)
        assert client.get(base).json()["jobs"][0]["status"] == "attending"
        replay_to(client, wall, 545)
        completed = client.get(base).json()["jobs"][0]
        assert completed["status"] == "completed"
        assert completed["charged_usd"] == 80 and completed["reserved_usd"] == 0
        assert completed["attended_at_farm"].endswith("09:48:00+08:00")
        assert completed["completed_at_farm"].endswith("10:18:00+08:00")
        assert completed["evidence"]["covered_asset_ids"] == ["B02-I03-M04-S01", "B02-I03-M04-S02"]
        assert all(item["unit"] == "A" and item["value"] > 0 for item in completed["evidence"]["readings"])
        detail = eventually(lambda: client.get(f"/api/cases/{case_id}").json(),
                            lambda view: any(task["kind"] == "inspection_synthesis" and task["state"] == "done"
                                             for task in view["tasks"]))
        for role, kind in [("field_ops_manager", "inspection_interpretation"), ("platform_engineer", "inspection_synthesis")]:
            task = next(item for item in detail["tasks"] if item["kind"] == kind)
            assert task["recipient"] == role
            assert task["inspection_account"]["evidence_id"] == completed["evidence"]["id"]


def case_ready(client, wall, tick=514):
    replay_to(client, wall, tick)
    case = eventually(lambda: client.get("/api/cases").json(), lambda view: bool(view["cases"]))["cases"][0]
    detail = settled(client, case["id"])
    return detail, f"/api/cases/{detail['id']}/inspections"


def read_step(client, case_id, assignment_id, kind):
    return next((task for task in client.get(f"/api/cases/{case_id}").json()["tasks"]
                 if task["causation_id"] == assignment_id and task["kind"] == kind), None)


@pytest.mark.parametrize(("action", "target", "minutes", "usd", "resource", "isolation"), [
    ("drone_rgb", "B02", 25, 80, "drone", False),
    ("drone_thermal", "B02", 30, 120, "drone", False),
    ("ground_visual", "B02-I03", 20, 60, "crew", False),
    ("string_current_clamp", "B02-I03-M04", 30, 80, "crew", False),
    ("iv_curve_test", "B02-I03-M04-S01", 45, 140, "crew", True),
    ("insulation_test", "B02-I03-M04-S01", 60, 180, "crew", True),
    ("sensor_check", "WX-01:poa_east", 30, 80, "crew", False),
])
def test_finite_units_book_and_produce_scoped_evidence(tmp_path, monkeypatch, action, target, minutes, usd, resource, isolation):
    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = FIXTURE.model_copy(update={"power_noise": 0, "string_windows": (StringWindow(
        asset_id="B02-I03-M04-S01", start_tick=510, end_tick=900, transmission=0.79,
    ),)})
    tick = 519 if action == "sensor_check" else 514
    if action == "sensor_check":
        fixture = ReplayFixture(clouds=False, weather_gaps=(), poa_east=IrradianceReference(bias=-0.3, noise=0))
        prepare_checkpoint(tmp_path, wall, fixture, tick)
    with TestClient(app_for(tmp_path, wall, workflow_proxy, fixture=fixture)) as client:
        if action == "sensor_check":
            assert command(client, "resume", clock(client)).status_code == 200
        case, base = case_ready(client, wall, tick)
        response = client.post(base + "/demo-assignments", json=demo_request(client, case, action, target))
        assert response.status_code == 202, response.text
        assignment = response.json()
        booked = eventually(lambda: client.get(base).json(), lambda view: bool(view["jobs"]))["jobs"][0]
        assert (booked["quote"]["farm_minutes"], booked["reserved_usd"], booked["quote"]["resource"]) == (minutes, usd, resource)
        assert booked["quote"]["isolation"] is isolation
        assert booked["quote"]["observes"] and booked["quote"]["limitations"]
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        eventually(order, lambda task: task["state"] == "waiting")
        replay_to(client, wall, tick + 1)
        if isolation:
            isolated = observations(client, "B02-I03-M04")["mppt_current"]["value"]
            adjacent = observations(client, "B02-I03-M05")["mppt_current"]["value"]
            assert isolated < adjacent * 0.53
        due = tick + 1 + minutes
        replay_to(client, wall, due)
        result = client.get(base).json()["jobs"][0]
        assert (result["status"], result["charged_usd"], result["reserved_usd"]) == ("completed", usd, 0)
        assert result["completed_at_farm"] == booked["due_at_farm"]
        assert (result["returned_at_farm"] == result["completed_at_farm"]) is isolation
        evidence = result["evidence"]
        if isolation:
            restored = observations(client, "B02-I03-M04")["mppt_current"]["value"]
            adjacent = observations(client, "B02-I03-M05")["mppt_current"]["value"]
            assert restored / adjacent == pytest.approx(0.897, abs=0.002)
            assert evidence["covered_asset_ids"] == [target]
            assert all(reading["value"] is not None for reading in evidence["readings"])
        elif action == "sensor_check":
            installed, portable = evidence["readings"]
            assert installed["value"] < portable["value"] * 0.74
            assert installed["value"] == pytest.approx(observations(client, "WX-01")["poa_east"]["value"], abs=0.001)
            pairs = evidence["reference_pairs"]
            assert len(pairs) >= 10
            assert len({pair["installed"]["observed_at_farm"] for pair in pairs}) == len(pairs)
            latest = pairs[-1]
            assert latest["target_id"] == target
            assert latest["installed"]["source_id"] != latest["reference"]["source_id"]
            assert latest["installed"]["observed_at_farm"] == latest["reference"]["observed_at_farm"]
            assert latest["qualified"] and latest["calibration"]
        elif action == "string_current_clamp":
            first, second = evidence["readings"]
            assert first["value"] / second["value"] == pytest.approx(0.794, abs=0.002)
        else:
            capture = evidence["capture"]
            assert capture["asset_ids"] == ["B02-I03-M04-S01"]
            assert len(evidence["covered_asset_ids"]) == 26
            if action == "drone_thermal":
                assert capture["frame_geometry"]["rgb_wide"]["target_roi"] == capture["frame_geometry"]["ir_wide"]["target_roi"]
            else:
                assert capture["views"]["ir_wide"] is None
                assert "ir_wide" not in capture["frame_geometry"]
            assert capture["radiometry_provenance"] == "unavailable"
            assert capture["captured_at_farm"] == result["completed_at_farm"]
            for frame in filter(None, capture["views"].values()):
                assert client.get(f"/api/inspection-media/captures/{capture['capture_id']}/frames/{frame}").content.startswith(b"\xff\xd8")
        synthesis = lambda: read_step(client, case["id"], assignment["id"], "inspection_synthesis")
        assert eventually(synthesis, lambda task: task["state"] in ("done", "blocked"))["state"] == "done"
        if action == "drone_rgb":
            assert client.get(base, params={"demo_persona_id": "bob"}).status_code == 403
            bob = client.get(f"/api/cases/{case['id']}", params={"demo_persona_id": "bob"}).json()
            field_report = next(task for task in bob["tasks"] if task["kind"] == "inspection_interpretation")
            assert field_report["state"] == "done"
            assert field_report["inspection_account"] is field_report["runtime_observed"] is field_report["checkpoint"] is None


def test_sse_replays_one_completion_and_reset_hides_old_jobs(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with serve(app_for(tmp_path, wall, workflow_proxy)) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        eventually(order, lambda task: task["state"] == "waiting")
        before = replay(port)[-1]["id"]
        replay_to(client, wall, 545)
        result = client.get(base).json()["jobs"][0]
        events = replay(port, last_id=before)
        transitions = [item for item in events if item["payload"].get("inspection_job_id") == result["id"]]
        assert [item["payload"]["inspection_transition"] for item in transitions] == ["attending", "completed"]
        assert transitions[-1]["farm_time"] == result["completed_at_farm"]
        assert command(client, "reset", clock(client)).status_code == 200
        assert client.get(base).status_code == 404
        assert all(item["payload"].get("inspection_job_id") is None for item in replay(port))


def test_order_retry_mutation_and_logical_duplicates_and_two_status_polls(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    replies = []

    async def proxy(request):
        body = json.loads(request.content)
        if not body["instructions"].startswith("INSPECTION ORDER"):
            return await workflow_proxy(request)
        output = function_output(body)
        if output is not None:
            replies.append(json.loads(output))
        call_count = len(replies)
        unit = intent(body)
        if call_count == 2:
            unit["target_id"] = "B02-I03-M05"
        elif call_count == 3:
            unit["action_id"] = "alternate-action"
        if call_count >= 6:
            pytest.fail("The model continued after two unchanged status polls")
        if call_count >= 4:
            return tool_response(call_count + 1, "get_job", json.dumps({"job_id": replies[0]["data"]["job_id"]}))
        return tool_response(call_count + 1, "request_inspection", json.dumps(unit))

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        waiting = eventually(order, lambda task: task["state"] in ("waiting", "blocked"))
        assert waiting["state"] == "waiting"
        assert replies[0]["data"] == replies[1]["data"]
        assert [result["code"] for result in replies[2:4]] == ["action_conflict", "logical_action_conflict"]
        assert replies[4]["data"]["status"] == "waiting_for_event"
        assert len(replies) == 5
        observed = waiting["runtime_observed"]
        assert [tool["operation"] for tool in observed["tools"]].count("get_job") == 2
        assert "Two unchanged status reads" in observed["yield_reason"]
        assert len(client.get(base).json()["jobs"]) == 1
        assert clock(client).get("diagnostic_hold_task_id") is None


def test_failed_completion_registration_is_visible_and_rolls_back_job(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy)) as client:
        case, base = case_ready(client, wall)
        # Fault at the storage boundary after inserting the job intent.
        # Everything we observe below is from the public case and clock APIs.
        with sqlite3.connect(tmp_path / "farm.sqlite3") as db:
            db.execute("""
                CREATE TRIGGER controlled_registration_failure BEFORE INSERT ON inspection_reservations
                BEGIN SELECT RAISE(ABORT, 'controlled completion registration failure'); END
            """)
        accepted = client.post(base + "/demo-assignments", json=demo_request(client, case))
        assert accepted.status_code == 202
        assignment = accepted.json()
        order = eventually(lambda: read_step(client, case["id"], assignment["id"], "inspection_order"),
                           lambda task: task["state"] in ("waiting", "blocked"), seconds=30)
        assert order["state"] == "blocked"
        assert order["last_outcome"]["code"] == "notification_registration_failed"
        assert "completion event" in order["last_outcome"]["detail"]
        attempt, = order["runtime_observed"]["tools"]
        assert (attempt["status"], attempt["code"]) == ("refused", "notification_registration_failed")
        assert not attempt["evidence"] and "controlled completion" not in attempt["detail"]
        work = client.get(base).json()
        assert not work["jobs"] and not work["reserved_case_usd"] and not work["incurred_case_usd"]
        assert not clock(client).get("diagnostic_hold_task_id")


def test_competing_crew_requests_cannot_overbook(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy)) as client:
        case, base = case_ready(client, wall)
        requests = [demo_request(client, case, target=target) for target in ("B02-I03-M04", "B02-I03-M05")]
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda body: client.post(base + "/demo-assignments", json=body), requests))
        assert [response.status_code for response in responses] == [202, 202]
        ids = [response.json()["id"] for response in responses]
        writers = [eventually(lambda assignment=assignment: read_step(client, case["id"], assignment, "inspection_order"),
                              lambda task: task["state"] in ("waiting", "blocked")) for assignment in ids]
        winner, = [task for task in writers if task["state"] == "waiting"]
        loser, = [task for task in writers if task["state"] == "blocked"]
        view = client.get(base).json()
        job, = view["jobs"]
        slot, = [item for item in view["calendar"] if item["resource"] == "crew"]
        assert (slot["scheduled_job_id"], slot["next_available_at_farm"]) == (job["id"], job["due_at_farm"])
        assert job["assignment_id"] == winner["causation_id"]
        assert loser["last_outcome"]["code"] == "resource_busy"
        assert job["due_at_farm"] in loser["last_outcome"]["detail"]
        assert read_step(client, case["id"], loser["causation_id"], "inspection_synthesis")["state"] == "blocked"


def test_browser_denies_stale_invented_out_of_scope_and_expired_work(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy)) as client:
        case, base = case_ready(client, wall)
        url = base + "/demo-assignments"
        valid = demo_request(client, case)
        assert client.post(url, json={**valid, "case_revision": case["revision"] + 1}).status_code == 409
        assert client.post(url, json={**valid, "run_id": "previous-run"}).status_code == 409
        assert client.post(url, json={**valid, "inspection_type": "repair_every_panel"}).status_code == 422
        for quantity in (0, 2, True, 1.5):
            assert client.post(url, json={**valid, "quantity": quantity}).status_code == 422
        for target in ("B03-I03-M04", "B02-I03-M04-S01", "B02-I03-M99"):
            assert client.post(url, json={**valid, "target_id": target}).status_code == 403
        response = client.post(url, json={**valid, "expires_in_farm_minutes": 1})
        assert response.status_code == 202
        assignment = response.json()
        assert client.post(url, json=valid).status_code == 409
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        assert eventually(order, lambda task: task["state"] == "blocked")["last_outcome"]["code"] == "assignment_expired"
        assert not client.get(base).json()["jobs"]


def test_field_work_hold_survives_a_validated_diagnostic(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy, fixture=GAP_FIXTURE)) as client:
        case, base = case_ready(client, wall, 513)
        assert case["tasks"][0]["last_outcome"]["status"] == "validated_success"
        assert case["holds"][0]["released_at"] is None
        assert client.post(base + "/demo-assignments", json=demo_request(client, case)).status_code == 409
        assert not client.get(base).json()["assignments"]


@pytest.mark.parametrize("failure", ["capture", "foreign-result"])
def test_failed_job_or_unvalidated_report_keeps_dependents_blocked(tmp_path, monkeypatch, failure):
    scope_proxy(monkeypatch)
    synthesis_calls = []

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION SYNTHESIS"):
            synthesis_calls.append(body)
        if failure == "foreign-result" and body["instructions"].startswith("INSPECTION INTERPRETATION") and function_output(body):
            return answer_response(2, {"evidence_id": "other-run:job:evidence", "observation": "Foreign evidence.",
                                       "limitations": "Foreign evidence.", "next_evidence": "Foreign evidence."})
        return await workflow_proxy(request)

    wall = WallClock()
    fixture = FIXTURE.model_copy(update={"cloud_windows": (CloudWindow(start_tick=530, end_tick=550, poa_fraction=0.4),)})
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture if failure == "capture" else FIXTURE)) as client:
        case, base = case_ready(client, wall)
        action, target, due = ("drone_rgb", "B02", 540) if failure == "capture" else ("string_current_clamp", "B02-I03-M04", 545)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case, action, target)).json()
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        eventually(order, lambda task: task["state"] == "waiting")
        replay_to(client, wall, due)
        followup = lambda: read_step(client, case["id"], assignment["id"], "inspection_synthesis")
        assert eventually(followup, lambda task: task["state"] == "blocked")["last_outcome"]["code"] == "failed_prerequisite"
        assert not synthesis_calls
        job, = client.get(base).json()["jobs"]
        assert job["charged_usd"] == 80
        if failure == "capture":
            assert job["status"] == "failed" and job["evidence"]["quality"] == "unavailable"
            assert not job["evidence"]["covered_asset_ids"]
        else:
            interpretation = read_step(client, case["id"], assignment["id"], "inspection_interpretation")
            assert interpretation["last_outcome"]["status"] == "unvalidated"
            assert interpretation["inspection_account"] is None


def test_pause_and_restart_preserve_pending_job_and_stop_blocks_new_assignment(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = lambda: app_for(tmp_path, wall, workflow_proxy)
    with TestClient(app()) as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        eventually(order, lambda task: task["state"] == "waiting")
        replay_to(client, wall, 515)
        job, = client.get(base).json()["jobs"]
        assert job["status"] == "attending"
        assert command(client, "pause", clock(client)).status_code == 200
    with TestClient(app()) as client:
        assert clock(client)["state"] == "paused"
        assert client.get(base).json()["jobs"] == [job]
        current = clock(client)
        body = {"run_id": current["run_id"], "replay_version": current["version"]}
        assert client.post(f"{base}/{assignment['id']}/stop", params={"demo_persona_id": "bob"}, json=body).status_code == 204
        assert client.post(base + "/resume", params={"demo_persona_id": "bob"}, json=body).status_code == 403
        assert command(client, "resume", clock(client)).status_code == 200
        replay_to(client, wall, 545)
        completed, = client.get(base).json()["jobs"]
        assert completed["id"] == job["id"] and completed["status"] == "completed"
        assert completed["charged_usd"] == 80
        assert all(read_step(client, case["id"], assignment["id"], kind)["state"] == "cancelled"
                   for kind in ("inspection_order", "inspection_interpretation", "inspection_synthesis"))
        updated_case = client.get(f"/api/cases/{case['id']}").json()
        assert client.post(base + "/demo-assignments", json=demo_request(client, updated_case, target="B02-I03-M05")).status_code == 409


def test_replay_reset_preserves_the_logical_case_ai_starts(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy, limits=PlatformLimits(case_starts=2))) as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        eventually(order, lambda task: task["state"] == "waiting")
        assert command(client, "reset", clock(client)).status_code == 200
        assert client.get(base).status_code == 404
        replayed, replay_base = case_ready(client, wall)
        assert replayed["budget_id"] == case["budget_id"]
        assert replayed["tasks"][0]["last_outcome"]["code"] == "case_limit"
        assert not client.get(replay_base).json()["jobs"]


@pytest.mark.parametrize("interruption", ["stop", "reset"])
def test_late_provider_order_cannot_book_after_fencing(tmp_path, monkeypatch, interruption):
    scope_proxy(monkeypatch)
    started = Event()
    returned = Event()

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER"):
            started.set()
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                returned.set()
                return tool_response(1, "request_inspection", json.dumps(intent(body)))
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        assert started.wait(4)
        current = clock(client)
        if interruption == "stop":
            body = {"run_id": current["run_id"], "replay_version": current["version"]}
            assert client.post(f"{base}/{assignment['id']}/stop", json=body).status_code == 204
        else:
            assert command(client, "reset", current).status_code == 200
        assert returned.wait(4)
        assert clock(client).get("diagnostic_hold_task_id") is None
        if interruption == "stop":
            assert not client.get(base).json()["jobs"]
            assert read_step(client, case["id"], assignment["id"], "inspection_order")["state"] == "cancelled"
        else:
            assert client.get(base).status_code == 404
            new_case, new_base = case_ready(client, wall)
            assert new_case["id"] != case["id"]
            assert not client.get(new_base).json()["jobs"]


def test_cleaning_catalog_quotes_require_manager_and_a_recovery_contract(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy)) as client:
        case, base = case_ready(client, wall)
        options = client.get(base).json()["options"]
        test = next(item["quote"] for item in options
                    if item["target_id"] == "B02-I03-M04" and item["quote"]["inspection_type"] == "cleaning_test_section")
        assert (test["farm_minutes"], test["cost_usd"], test["resource"]) == (45, 120, "crew")
        response = client.post(base + "/demo-assignments",
                               json=demo_request(client, case, "cleaning_test_section", "B02-I03-M04"))
        assert response.status_code == 409
        assert "recovery contract" in response.text.lower()
        assert client.get(base).json()["jobs"] == []
