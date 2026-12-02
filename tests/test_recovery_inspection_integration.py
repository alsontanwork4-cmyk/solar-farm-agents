import asyncio
import json
from datetime import datetime
from threading import Event

import httpx
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.recovery_contracts import RecoveryCriteria
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import case_ready, eventually, read_step, workflow_proxy
from tests.test_inspection_review import book, job_for, wait_synthesis
from tests.test_platform_diagnosis import FIXTURE, answer_response, scope_proxy
from tests.test_recovery_workflow import prepare, receipt
from tests.test_replay import WallClock, clock


def test_recovery_expires_with_an_inspection_in_progress_without_mixing_task_holds(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    interpreting = Event()
    release = Event()

    async def proxy(request):
        data = json.loads(request.content)
        content = data["input"][0]["content"]
        if isinstance(content, str) and content.startswith("Interpret this committed case checkpoint."):
            verification = json.loads(content.split("\n", 1)[1])["verification"]
            interpreting.set()
            while not release.is_set():
                await asyncio.sleep(0.02)
            return answer_response(1, {
                "contract_id": verification["contract_id"], "verdict_id": verification["verdict_id"],
                "calculation_id": verification["calculation"]["id"], "finding": verification["allowed_finding"],
                "evidence_ids": [verification["verdict_id"]],
                "next_test": next(iter(verification["allowed_next_tests"]), None),
            })
        return await workflow_proxy(request)

    wall = WallClock()
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
        platform_transport=httpx.MockTransport(proxy),
        recovery_criteria=RecoveryCriteria(version="fixture-24-minutes-v1", expiry_minutes=24),
    )
    with TestClient(app) as client:
        case, base = case_ready(client, wall)
        detail = f"/api/cases/{case['id']}"
        now = datetime.fromisoformat(replay_to(client, wall, 545)["farm_time"])
        recovery = app.state.recovery
        registered, _ = prepare(recovery, case, now, required_checks=["string-current"])
        replay_to(client, wall, 548)
        recovery.record_return(case["run_id"], registered.contract.id, receipt(now))
        assignment = book(client, client.get(detail).json(), base, "drone_rgb", "B02")

        replay_to(client, wall, 572)
        assert job_for(client, base, assignment)["status"] == "attending"
        result, = client.get(detail).json()["recovery"]
        assert result["state"] == "expired"
        assert result["verdict"]["verified_at"] == clock(client)["farm_time"]
        assert interpreting.wait(4)
        recovery_task, = [item for item in client.get(detail).json()["tasks"] if item["kind"] == "recovery_interpretation"]
        inspection = read_step(client, case["id"], assignment["id"], "inspection_order")
        held = clock(client)
        assert held["diagnostic_hold_task_id"] == recovery_task["id"]
        assert client.post(detail + "/diagnostic/stop", json={
            "run_id": held["run_id"], "task_id": inspection["id"],
        }).status_code == 404
        assert client.post(f"{base}/{recovery_task['id']}/stop", json={
            "run_id": held["run_id"], "replay_version": held["version"],
        }).status_code == 404
        assert clock(client)["diagnostic_hold_task_id"] == recovery_task["id"]
        release.set()
        eventually(lambda: clock(client), lambda state: state.get("diagnostic_hold_task_id") is None)

        replay_to(client, wall, 574)
        assert job_for(client, base, assignment)["status"] == "completed"
        assert wait_synthesis(client, case, assignment)["state"] == "done"
        final = client.get(detail).json()
        assert final["recovery"][0]["verdict"] == result["verdict"]
        assert next(item for item in final["tasks"] if item["id"] == recovery_task["id"])["state"] == "done"
