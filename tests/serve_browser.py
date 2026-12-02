import os
import json
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
import httpx

from backend.api import create_app
from backend.replay_fixture import CloudWindow, InverterWindow, ReplayFixture, StringWindow


def with_catalog_evaluation(app, path):
    from backend.inspection_capture import PhysicalFootprint, record_footprint
    from backend.replay import read_clock, site_for_replay
    from backend.storage import connect

    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(instance):
        async with original(instance):
            with connect(path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                clock = read_clock(db, site_for_replay(db))
                for asset, physical in (
                    ("B02-I03-M04-S01", PhysicalFootprint(cell_excess_c=19.25, affected_module_id="B02-I03-M04-S01-P07")),
                    ("B02-I03-M05-S01", PhysicalFootprint(reflected_fraction=0.51)),
                ):
                    record_footprint(db, clock.run_id, clock.context_epoch, asset, physical)
            yield

    app.router.lifespan_context = lifespan


async def diagnosis_proxy(request):
    from tests.test_platform_diagnosis import answer_response, assessment, tool_response
    from tests.test_inspection_jobs import workflow_proxy

    body = json.loads(request.content)
    if body["instructions"].startswith("FARM MANAGER DECISION"):
        from tests.test_manager_decisions import decision_reply, field_reply, use_manager

        reply = decision_reply if os.environ.get("SOLAR_MANAGER_FIXTURE") == "wait" else (
            lambda body: field_reply(body, "string_current_clamp"))
        return await use_manager(reply)(request)
    if body["instructions"].startswith("INSPECTION "):
        return await workflow_proxy(request)
    inputs = body["input"]
    result = next((item for item in inputs if item.get("type") == "function_call_output"), None)
    if result is None:
        return tool_response(1, "check_data_quality")
    evidence = json.loads(result["output"])
    return answer_response(2, assessment(evidence["evidence_id"]))


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        transport = None
        platform_enabled = os.environ.get("SOLAR_E2E_PLATFORM") == "1"
        manager_enabled = os.environ.get("SOLAR_E2E_MANAGER") == "1"
        live_platform = platform_enabled and (
            os.environ.get("SOLAR_LIVE_MANAGER" if manager_enabled else "SOLAR_LIVE_PLATFORM") == "1"
        )
        if os.environ.get("SOLAR_LIVE_VISION") != "1":
            from tests.test_field_ops import held_proxy

            if not live_platform:
                os.environ["OPENAI_API_KEY"] = "browser-test-proxy-key"
                os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:8317/v1"
            transport = held_proxy()
        fixture = None
        if os.environ.get("SOLAR_E2E_CASES") == "1":
            fixture = ReplayFixture(
                clouds=False, weather_gaps=(),
                inverter_windows=(InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=543, output_fraction=0.65),),
                cloud_windows=(CloudWindow(start_tick=516, end_tick=542, poa_fraction=0.67),),
            )
        if platform_enabled:
            from tests.test_platform_diagnosis import FIXTURE, GAP_FIXTURE

            fixture = GAP_FIXTURE if os.environ.get("SOLAR_PLATFORM_FIXTURE") == "data-gap" else FIXTURE
            if manager_enabled:
                from tests.test_manager_decisions import STRING_FIXTURE

                fixture = GAP_FIXTURE if os.environ.get("SOLAR_MANAGER_FIXTURE") == "wait" else STRING_FIXTURE
                if live_platform and os.environ.get("SOLAR_MANAGER_FIXTURE") != "wait":
                    # This authored fixture yields a persistent, observable DC
                    # and AC deficit within one inverter's array. Only committed
                    # public observations and the selected capture reach roles.
                    fixture = ReplayFixture(clouds=False, weather_gaps=(), string_windows=tuple(
                        StringWindow(asset_id=f"B02-I03-M{mppt:02}-S{string:02}", start_tick=512, end_tick=900,
                                     transmission=0.52)
                        for mppt in range(1, 7) for string in (1, 2)
                    ))
            if os.environ.get("SOLAR_E2E_INSPECTIONS") == "1":
                fixture = FIXTURE.model_copy(update={"string_windows": (StringWindow(
                    asset_id="B02-I03-M04-S01", start_tick=512, end_tick=900, transmission=0.79,
                ),)})
        recovery_browser = os.environ.get("SOLAR_E2E_RECOVERY") == "1"
        if recovery_browser:
            from tests.test_platform_diagnosis import FIXTURE
            from tests.test_replay import WallClock

            fixture = FIXTURE
            wall = WallClock()
        path = Path(directory) / "farm.sqlite3"
        app = create_app(
            path, vision_transport=transport, replay_fixture=fixture, platform_enabled=platform_enabled,
            manager_enabled=manager_enabled,
            platform_transport=httpx.MockTransport(diagnosis_proxy) if platform_enabled and not live_platform else None,
            **({"monotonic": wall} if recovery_browser else {}),
        )
        if recovery_browser:
            from tests.recovery_browser_fixture import with_recovery_evidence

            with_recovery_evidence(app, wall)
        if os.environ.get("SOLAR_CATALOG_BROWSER_FIXTURE") == "1":
            with_catalog_evaluation(app, path)
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SOLAR_E2E_PORT", "5187")), log_level="warning", timeout_graceful_shutdown=1)
