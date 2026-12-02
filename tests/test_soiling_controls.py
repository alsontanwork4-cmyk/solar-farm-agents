import asyncio
import json
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.platform_config import PlatformLimits
from backend.replay_fixture import soiling_demo
from tests.test_inspection_jobs import eventually
from tests.test_platform_diagnosis import scope_proxy
from tests.test_replay import WallClock, clock, command
from tests.test_soiling_loop import soiling_proxy, start_soiling


def app_for(tmp_path, wall, proxy, **options):
    return create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=soiling_demo(),
                      platform_transport=httpx.MockTransport(proxy), manager_enabled=True, **options)


@pytest.mark.parametrize("paused_after_registration", [False, True])
def test_paused_synthesis_cannot_register_a_late_contract(tmp_path, monkeypatch, paused_after_registration):
    scope_proxy(monkeypatch)
    wall = WallClock()
    started, release, returned = Event(), Event(), Event()
    attempts = []
    original = soiling_proxy([])

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION SYNTHESIS"):
            calls = [item for item in body["input"] if item.get("type") == "function_call_output"]
            if len(calls) == (3 if paused_after_registration else 2):
                attempts.append(body)
                if len(attempts) == 1:
                    started.set()
                    try:
                        while not release.is_set():
                            await asyncio.sleep(.02)
                    except asyncio.CancelledError:
                        pass
                    returned.set()
        return await original(request)

    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        _, path, _ = start_soiling(client, wall)
        assert started.wait(5)
        registered = client.get(path).json()["recovery"]
        assert len(registered) == int(paused_after_registration)
        paused = command(client, "pause", clock(client)).json()
        assert paused["state"] == "paused"
        release.set()
        detail = eventually(lambda: client.get(path).json(), lambda item: any(
            t["kind"] == "inspection_synthesis" and t["state"] != "running" for t in item["tasks"]))
        assert returned.wait(4)
        assert paused.get("diagnostic_hold_task_id") is None
        old_task = next(task for task in detail["tasks"] if task["kind"] == "inspection_synthesis")
        assert old_task["state"] == "waiting" and old_task["checkpoint"]
        assert client.get(path).json()["recovery"] == registered

        assert command(client, "resume", paused).status_code == 200
        completed = eventually(lambda: client.get(path).json(), lambda view: any(
            task["id"] == old_task["id"] and task["state"] == "done" for task in view["tasks"]))
        record, = completed["recovery"]
        assert record["contract"]["registration_task_id"] == old_task["id"]
        assert record["contract"]["version"] == 1 and len(attempts) == 2
        if registered:
            assert record["contract"] == registered[0]["contract"]


def test_pause_releases_unbooked_cleaning_and_resumes_original_task(tmp_path, monkeypatch):
    from tests.test_inspection_jobs import intent
    from tests.test_platform_diagnosis import tool_response
    from tests.test_soiling_loop import output_json

    scope_proxy(monkeypatch)
    wall = WallClock()
    started, release, returned = Event(), Event(), Event()
    attempts = []
    original = soiling_proxy([])

    async def proxy(request):
        body = json.loads(request.content)
        if (body["instructions"].startswith("INSPECTION ORDER") and "cleaning_" in body["input"][0]["content"]
                and output_json(body) is None):
            attempts.append(json.loads(body["input"][0]["content"]))
            if len(attempts) == 1:
                started.set()
                try:
                    while not release.is_set():
                        await asyncio.sleep(.02)
                except asyncio.CancelledError:
                    while not release.is_set():
                        await asyncio.sleep(.02)
                returned.set()
                return tool_response(91, "request_inspection", json.dumps(intent(body, action_id="stale-order")))
        return await original(request)

    with TestClient(app_for(tmp_path, wall, proxy, platform_limits=PlatformLimits(case_starts=9))) as client:
        _, path, work = start_soiling(client, wall)
        assert started.wait(5)
        original_grant = work()["assignments"][-1]
        task_id = original_grant["id"] + ":inspection_order"
        read_order = lambda: next(task for task in client.get(path).json()["tasks"] if task["id"] == task_id)
        first = read_order()
        try:
            paused = command(client, "pause", clock(client)).json()
            assert paused.get("diagnostic_hold_task_id") is None
            pending = read_order()
            assert pending["state"] == "waiting"
            assert pending["checkpoint"] == first["checkpoint"] and pending["deadline"] == first["deadline"]
            assert len(work()["jobs"]) == 1 and work()["reserved_case_usd"] == 1000
            assert command(client, "resume", paused).status_code == 200
            assert not returned.is_set()
        finally:
            release.set()
        assert returned.wait(4)
        order = eventually(read_order, lambda item: item["state"] in ("waiting", "blocked") and
                           (item["state"] == "blocked" or not item["inspection_resume_pending"]))
        assert order["state"] == "waiting", order["last_outcome"]
        assert len(attempts) == 2 and attempts[0]["assignment"] == attempts[1]["assignment"]
        assert attempts[0]["remaining_ai_allowance"]["case_starts_remaining"] - 1 == attempts[1]["remaining_ai_allowance"]["case_starts_remaining"]
        assert attempts[0]["remaining_ai_allowance"]["case_requests_remaining"] - 1 == attempts[1]["remaining_ai_allowance"]["case_requests_remaining"]
        assert order["deadline"] <= first["deadline"]
        assert order["replay_version"] == clock(client)["version"]
        jobs = work()["jobs"]
        assert len(jobs) == 2 and jobs[-1]["assignment_id"] == original_grant["id"]
        assert jobs[-1]["action_id"] != "stale-order" and work()["reserved_case_usd"] == 1000
        assert work()["assignments"][-1] == original_grant
        assert len(order["runtime_observed"]["requests"]) == 4
        assert attempts[1]["remaining_ai_allowance"]["case_ai_microusd_remaining"] < attempts[0]["remaining_ai_allowance"]["case_ai_microusd_remaining"]
        wall.seconds += 1000 - clock(client)["tick"]
        closed = eventually(lambda: client.get(path).json(), lambda item: item["stage"] == "resolved", seconds=15)
        assert closed["decisions"][-1]["chosen"]["kind"] == "close"
        assert len(work()["jobs"]) == 2 and work()["incurred_case_usd"] == 1080


def inspection_stop(client, path):
    return next(hold for hold in client.get(path).json()["holds"] if hold["id"].endswith(":inspection-stop"))


def test_cleaning_stop_rejects_replayed_resume_after_fresh_stop(tmp_path, monkeypatch):
    from tests.test_inspection_jobs import demo_request

    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, soiling_proxy([]))) as client:
        _, path, work = start_soiling(client, wall)
        cleaning = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][-1]
        current = clock(client)
        control = {"run_id": current["run_id"], "replay_version": current["version"]}
        resume_url = path + "/inspections/resume"
        stop_url = path + f"/inspections/{cleaning['assignment_id']}/stop"
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=control).status_code == 204
        first = inspection_stop(client, path)
        assert client.post(stop_url, params={"demo_persona_id": "bob"}, json=control).status_code == 204
        assert inspection_stop(client, path) == first
        assert client.post(resume_url, json=control).status_code == 422
        prior = {**control, "stop_generation": first["stop_generation"]}
        assert client.post(resume_url, params={"demo_persona_id": "bob"}, json=prior).status_code == 403
        assert client.post(resume_url, json=prior).status_code == 204
        released = inspection_stop(client, path)
        assert client.post(resume_url, json=prior).status_code == 204
        assert inspection_stop(client, path) == released

        request = demo_request(client, client.get(path).json(), "ground_visual", "B02-I01")
        queued = client.post(path + "/inspections/demo-assignments", json=request)
        assert queued.status_code == 202
        second_stop_url = path + f"/inspections/{queued.json()['id']}/stop"
        assert client.post(second_stop_url, params={"demo_persona_id": "bob"}, json=control).status_code == 204
        second = inspection_stop(client, path)
        assert first["stop_generation"] != second["stop_generation"] and second["released_at"] is None
        assert clock(client)["version"] == control["replay_version"]
        assert client.post(resume_url, json=prior).status_code == 409
        assert inspection_stop(client, path) == second
        assert client.post(resume_url, json={**control, "stop_generation": second["stop_generation"]}).status_code == 204


def test_active_legacy_inspection_stop_gets_one_persisted_generation(tmp_path, monkeypatch):
    from backend.storage import connect

    scope_proxy(monkeypatch)
    wall = WallClock()

    def app():
        return app_for(tmp_path, wall, soiling_proxy([]))

    with TestClient(app()) as client:
        _, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view["jobs"]) == 2)["jobs"][-1]
        current = clock(client)
        control = {"run_id": current["run_id"], "replay_version": current["version"]}
        assert client.post(path + f"/inspections/{job['assignment_id']}/stop",
                           params={"demo_persona_id": "bob"}, json=control).status_code == 204
        previous = inspection_stop(client, path)
        old_task = next(task for task in client.get(path).json()["tasks"] if task["causation_id"] == job["assignment_id"])
        old_work = work()

    with connect(tmp_path / "farm.sqlite3") as db, db:
        db.execute("UPDATE case_holds SET record = json_remove(record, '$.stop_generation') WHERE id = ?", (previous["id"],))

    with TestClient(app()) as client:
        upgraded = inspection_stop(client, path)
        assert upgraded["stop_generation"] and upgraded["stop_generation"] != previous["stop_generation"]
        assert upgraded == {**previous, "stop_generation": upgraded["stop_generation"]}
        task = next(task for task in client.get(path).json()["tasks"] if task["id"] == old_task["id"])
        assert task["state"] == old_task["state"] == "cancelled" and task["deadline"] == old_task["deadline"]
        work = client.get(path + "/inspections").json()
        assert work["jobs"] == old_work["jobs"] and work["incurred_case_usd"] == 80

    with TestClient(app()) as client:
        assert inspection_stop(client, path) == upgraded
        now = clock(client)
        assert client.post(path + "/inspections/resume", json={
            "run_id": now["run_id"], "replay_version": now["version"], "stop_generation": upgraded["stop_generation"],
        }).status_code == 204
