"""Run from an archive of abafe41 with the local test interpreter."""

import json
import os
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.manager_contracts import PlanningPolicy
from backend.replay_fixture import InverterWindow
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually
from tests.test_manager_decisions import decision_reply, use_manager
from tests.test_platform_diagnosis import FIXTURE, tool_response
from tests.test_replay import WallClock


def make_database(path):
    assert not path.exists()
    os.environ.update(OPENAI_API_KEY="fixture-only", OPENAI_BASE_URL="http://127.0.0.1:1/v1")
    manager = use_manager(decision_reply)

    async def proxy(request):
        body = json.loads(request.content)
        if not body["instructions"].startswith("FARM MANAGER DECISION") and any(
            '"asset_id":"B02-I03"' in item.get("content", "") for item in body["input"]
            if isinstance(item.get("content"), str)
        ):
            return tool_response(1, "forbidden_platform_call")
        return await manager(request)

    fixture = FIXTURE.model_copy(update={"inverter_windows": (
        *FIXTURE.inverter_windows,
        InverterWindow(asset_id="B04-I01", start_tick=512, end_tick=543, output_fraction=.65),
    )})
    wall = WallClock()
    policy = PlanningPolicy(version="sol09-review-5m-v1", reconsider_minutes=5)
    with TestClient(create_app(path, monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                               manager_policy=policy, platform_transport=httpx.MockTransport(proxy))) as client:
        replay_to(client, wall, 514)
        cases = {item["asset_id"]: item["id"] for item in client.get("/api/cases").json()["cases"]}
        for asset, expected in (("B02-I03", "failed"), ("B04-I01", "validated_success")):
            detail = eventually(lambda asset=asset: client.get(f"/api/cases/{cases[asset]}").json(),
                                lambda case: len(case["decisions"]) == 1)
            diagnostic = next(item for item in detail["tasks"] if item["kind"] == "diagnostic")
            assert diagnostic["last_outcome"]["status"] == expected, diagnostic
            timer = next(item for item in detail["tasks"] if item["state"] == "waiting")
            assert timer["deadline"].endswith("09:52:00+08:00")
            assert detail["decisions"][0]["next_trigger"]["kind"] == "reconsideration"


if __name__ == "__main__":
    make_database(Path(sys.argv[1]).resolve())
