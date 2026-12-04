import asyncio
import os
import json
from contextlib import ExitStack, asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic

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


first_manager_held = False
operations_holds = {
    'Hold the farm clock for this reply.': asyncio.Event(),
    "Hold older reply for SSE update.": asyncio.Event(),
    "Hold older reply through reconnect.": asyncio.Event(),
    "Hold a DM reply while its first transcript loads.": asyncio.Event(),
}


async def diagnosis_proxy(request):
    global first_manager_held
    from tests.test_platform_diagnosis import answer_response, assessment, tool_response
    from tests.test_inspection_jobs import workflow_proxy

    body = json.loads(request.content)
    if body["instructions"].startswith("FARM MANAGER DECISION"):
        from tests.test_manager_decisions import decision_reply, field_reply, use_manager

        manager_fixture = os.environ.get("SOLAR_MANAGER_FIXTURE")
        if manager_fixture == "stop" and not first_manager_held:
            first_manager_held = True
            await asyncio.sleep(30)
        reply = decision_reply if manager_fixture in ("wait", "stop", "legacy") else (
            lambda body: field_reply(body, "string_current_clamp"))
        return await use_manager(reply)(request)
    if body["instructions"].startswith("INSPECTION "):
        return await workflow_proxy(request)
    inputs = body["input"]
    result = next((item for item in inputs if item.get("type") == "function_call_output"), None)
    if result is None:
        return tool_response(1, "check_data_quality")
    evidence = json.loads(result["output"])
    if os.environ.get("SOLAR_BOUNDED_FAILURE_BROWSER") == "1":
        repaired = any("Correct the assessment once" in str(item.get("content", "")) for item in inputs)
        return answer_response(3 if repaired else 2, {"unvalidated": "Second assessment" if repaired else "First assessment"})
    return answer_response(2, assessment(evidence["evidence_id"]))


MCP_SERVER_BROWSER_TOKEN = "warehouse-browser-fixture-token"


async def operations_proxy(request):
    from tests.test_operations import answer, decode_prompt
    from tests.test_peer_consultation import consult, finding
    from tests.test_platform_diagnosis import result_from, tool_response

    body = json.loads(request.content)
    if "Call get_selected_frames once." in body["instructions"]:
        output = next((item["output"] for item in body["input"] if item.get("type") == "function_call_output"), None)
        if output is None:
            return tool_response(1, "get_selected_frames")
        data = json.loads(output[0]["text"])["data"]
        assert len(output) == len(data["selection"]) + 1
        assert all(frame["type"] == "input_image" for frame in output[1:])
        ids = ", ".join(item["frame"]["id"] for item in data["selection"])
        return answer(2, f"A visible contrasting band appears in the snapshot ({ids}). Colorized IR has no numeric temperature.")
    if "Read-only specialist consultation." in body["instructions"]:
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(2, "get_farm_context")
        return finding(3, result_from(body)["evidence_id"])
    if any(tool.get("name") == "read_portfolio_record" for tool in body["tools"]):
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "read_portfolio_record")
        report = result_from(body)["data"]
        return answer(2, f"Simulated field charges are USD {report['charged_work_usd']}.")
    if not any(item.get("type") == "function_call_output" for item in body["input"]):
        question = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if hold := operations_holds.get(question):
            await hold.wait()
        if question.startswith("SOL-19 browser fixture:"):
            return consult(1)
        if question == "Find the earlier report text.":
            return tool_response(1, "search_history", json.dumps({"query": "Prepare the simulated farm report."}))
        if question == "An unrelated conversation.":
            return answer(2, "The unrelated conversation is visible.")
        if question.startswith("Read the imported training snapshot "):
            source_id = question.removeprefix("Read the imported training snapshot ").removesuffix(".")
            return tool_response(1, "get_snapshot_evidence", json.dumps({"source_id": source_id, "asset_id": "GRID-01"}))
        if question == "Which tables are in the warehouse?":
            return tool_response(1, "warehouse__list_tables", "{}")
        return tool_response(1, "get_farm_context")
    data = result_from(body)["data"]
    if data.get("provenance") == "external_mcp":
        return answer(2, f"{data['connector']} returned {json.dumps(data['content'])}.")
    if (os.environ.get("SOLAR_BOUNDED_FAILURE_BROWSER") == "1"
            and decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
            == "Explain the incomplete farm reading."):
        from tests.test_field_ops import response_events

        response = response_events(2, [], deltas=("Available context covers FARM-01.",))
        frames = response.text.strip().split("\n\n")
        event = json.loads(frames[-1].removeprefix("data: "))
        event["type"] = "response.incomplete"
        event["response"].update(status="incomplete", incomplete_details={"reason": "max_output_tokens"})
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              text="\n\n".join([*frames[:-1], f"data: {json.dumps(event)}"]) + "\n\n")
    if "source_id" in data and "observations" in data:
        row = data["observations"][0]
        return answer(2, f"Grid snapshot evidence measured {row['value']} {row['unit']}. Evidence {row['id']}.")
    if data.get("assignee_account"):
        return answer(4, "Manager recommends further comparison.")
    if "matches" in data:
        return answer(2, "Earlier report excerpt: " + data["matches"][0][-1]["text"])
    return answer(2, f"{data['farm_id']} is the selected farm.")


def use_vsf_platform() -> None:
    """SOLAR_E2E_VSF=1: run the app on the test's platform (tests/browser/server.ts passes SOLAR_VSF_*).

    Browser tests never reach a model: the role runtimes get no provider, so they stay idle and
    /api/vsf/status reports the model as missing. The platform's own events still flow.
    """
    if not (os.environ.get("SOLAR_VSF_URL") and os.environ.get("SOLAR_VSF_CREDENTIALS_FILE")):
        raise SystemExit("SOLAR_E2E_VSF=1 needs SOLAR_VSF_URL and SOLAR_VSF_CREDENTIALS_FILE from tests/browser/server.ts.")
    from backend.vsf import runtime

    def no_model(_limits):
        return None

    runtime.default_provider = no_model


if __name__ == "__main__":
    if os.environ.get("SOLAR_E2E_VSF") == "1":
        use_vsf_platform()
    else:
        # Without VSF mode the legacy simulator owns the farm, whatever the developer's shell says.
        os.environ.pop("SOLAR_VSF_CREDENTIALS_FILE", None)
    with TemporaryDirectory() as directory:
        transport = None
        platform_enabled = os.environ.get("SOLAR_E2E_PLATFORM") == "1"
        manager_enabled = os.environ.get("SOLAR_E2E_MANAGER") == "1"
        soiling = os.environ.get("SOLAR_E2E_SOILING") == "1"
        inverter = os.environ.get("SOLAR_E2E_INVERTER") == "1"
        inverter_stop = os.environ.get("SOLAR_E2E_INVERTER_STOP") == "1"
        weather = os.environ.get("SOLAR_E2E_WEATHER") == "1"
        string_fault = os.environ.get("SOLAR_E2E_STRING_FAULT") == "1"
        live_platform = platform_enabled and (
            os.environ.get("SOLAR_LIVE_SOILING" if soiling else "SOLAR_LIVE_MANAGER" if manager_enabled else "SOLAR_LIVE_PLATFORM") == "1"
        )
        live_operations = os.environ.get("SOLAR_LIVE_OPERATIONS") == "1"
        if os.environ.get("SOLAR_LIVE_VISION") != "1":
            from tests.test_field_ops import held_proxy

            if not live_platform and not live_operations:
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
                from tests.test_manager_decisions import STRING_FIXTURE, SURFACE_FIXTURE

                fixture = GAP_FIXTURE if os.environ.get("SOLAR_MANAGER_FIXTURE") == "wait" else STRING_FIXTURE
                if live_platform and os.environ.get("SOLAR_MANAGER_FIXTURE") != "wait":
                    fixture = SURFACE_FIXTURE
            if os.environ.get("SOLAR_E2E_INSPECTIONS") == "1":
                fixture = FIXTURE.model_copy(update={"string_windows": (StringWindow(
                    asset_id="B02-I03-M04-S01", start_tick=512, end_tick=900, transmission=0.79,
                ),)})
        recovery_browser = os.environ.get("SOLAR_E2E_RECOVERY") == "1"
        recovery_scenario_end = recovery_browser and os.environ.get("SOLAR_RECOVERY_SCENARIO_END") == "1"
        if recovery_browser:
            from tests.test_platform_diagnosis import FIXTURE
            from tests.test_replay import WallClock

            fixture = FIXTURE
            if recovery_scenario_end:
                fixture = FIXTURE.model_copy(update={"inverter_windows": (
                    InverterWindow(asset_id="B02-I03", start_tick=3400, end_tick=3500, output_fraction=.65),
                )})
            wall = WallClock()
        path = Path(directory) / "farm.sqlite3"
        legacy_manager = manager_enabled and os.environ.get("SOLAR_MANAGER_FIXTURE") == "legacy"
        if legacy_manager:
            from lzma import open as open_xz
            from shutil import copyfileobj

            archive = Path(__file__).parent / "fixtures" / "sol09_abafe41_waits.sqlite3.xz"
            with open_xz(archive) as snapshot, path.open("wb") as destination:
                copyfileobj(snapshot, destination)
        fixture_transport = diagnosis_proxy
        sensor_comms = os.environ.get('SOLAR_E2E_SENSOR_COMMS') == '1'
        if sensor_comms:
            from backend.replay_fixture import InverterGap
            from tests.test_sensor_comms import biased_fixture, sensor_policy

            fixture = biased_fixture(inverter_gaps=(
                InverterGap(asset_id='B02-I03', channel='ac_power', start_tick=615, end_tick=690, quality='stale'),
            ))
            fixture_transport = sensor_policy()
        if soiling:
            from backend.replay_fixture import soiling_demo
            from tests.test_soiling_loop import soiling_proxy

            fixture = soiling_demo()
            fixture_transport = soiling_proxy([])
        if string_fault:
            from backend.platform_config import PlatformLimits
            from backend.replay_fixture import string_fault_demo
            from tests.test_string_fault import controlled_policy

            fixture = string_fault_demo()
            fixture_transport = controlled_policy()
        if inverter:
            from backend.replay_fixture import inverter_trip_demo
            from tests.test_inverter_scenario import controlled_policy as inverter_policy

            fixture = inverter_trip_demo(power_noise=0)
            fixture_transport = inverter_policy()
            if inverter_stop:
                from tests.test_inverter_scenario import delayed_service_order

                order_entered, release_order, order_returned = Event(), Event(), Event()
                fixture_transport = delayed_service_order(order_entered, release_order, order_returned)
        if weather:
            from backend.replay_fixture import weather_drop_demo
            from tests.test_weather_scenario import weather_policy

            fixture = weather_drop_demo()
            fixture_transport = weather_policy([])
        app = create_app(
            path, vision_transport=transport, replay_fixture=fixture, platform_enabled=platform_enabled,
            manager_enabled=manager_enabled,
            replay_mode="interactive" if recovery_browser else None,
            platform_transport=httpx.MockTransport(fixture_transport) if platform_enabled and not live_platform else None,
            operations_transport=None if live_operations else httpx.MockTransport(operations_proxy),
            platform_limits=PlatformLimits(case_starts=22) if string_fault else None,
            **({"monotonic": wall} if recovery_browser else {"monotonic": lambda: 8 * monotonic()}
               if soiling or string_fault or inverter or sensor_comms or weather else {}),
        )
        if inverter_stop:
            @app.post("/__test__/inverter/release-order")
            async def release_inverter_order():
                release_order.set()
                return {"returned": await asyncio.to_thread(order_returned.wait, 5)}

            app.router.routes.insert(0, app.router.routes.pop())

        if not live_operations:
            @app.post("/__test__/operations/release")
            async def release_operations(question: str):
                operations_holds[question].set()
                return {"released": True}

            app.router.routes.insert(0, app.router.routes.pop())
            if os.environ.get("SOLAR_PORTFOLIO_ACCESS_FIXTURE") == "1":
                @app.put("/__test__/operations/telemetry-grant")
                def telemetry_grant(allowed: bool):
                    from backend.storage import connect

                    with connect(path) as db, db:
                        if allowed:
                            db.execute("""
                                INSERT OR IGNORE INTO demo_grants
                                SELECT workspace_id, 'engineer', 'farm-inspection', 'synthetic-telemetry'
                                FROM demo_personas WHERE id = 'bob'
                            """)
                        else:
                            db.execute("DELETE FROM demo_grants WHERE role = 'engineer' AND source_id = 'synthetic-telemetry'")
                    return {"allowed": allowed}

                app.router.routes.insert(0, app.router.routes.pop())

        if recovery_browser:
            from tests.recovery_browser_fixture import with_recovery_evidence

            with_recovery_evidence(app, wall, scenario_end=recovery_scenario_end)
        if os.environ.get("SOLAR_CATALOG_BROWSER_FIXTURE") == "1":
            with_catalog_evaluation(app, path)
        with ExitStack() as stack:
            if transport is not None:
                # A local general MCP server for the remote MCP connector browser test, on a free port.
                from tests.remote_mcp_fixture import remote_app, warehouse_tools
                from tests.test_events import serve

                mcp_port = stack.enter_context(serve(remote_app(warehouse_tools(), token=MCP_SERVER_BROWSER_TOKEN)))
                os.environ["SOLAR_REMOTE_MCP_LOOPBACK"] = "1"

                @app.get("/__test__/remote-mcp")
                def remote_mcp_endpoint():
                    return {"endpoint": f"http://127.0.0.1:{mcp_port}/mcp"}

                app.router.routes.insert(0, app.router.routes.pop())
            if os.environ.get("SOLAR_E2E_SUPABASE") == "1":
                # A local stand-in for Supabase's MCP and OAuth servers. Browser tests never reach supabase.com.
                from tests.supabase_fake import supabase_app
                from tests.test_events import serve

                supabase = {"first_token": "e2e-first", "refreshed_token": "e2e-refreshed", "tokens": {"e2e-refreshed"}}
                fake = stack.enter_context(serve(supabase_app(supabase)))
                os.environ["SOLAR_SUPABASE_MCP_URL"] = f"http://127.0.0.1:{fake}/mcp"
                os.environ["SOLAR_SUPABASE_API_URL"] = f"http://127.0.0.1:{fake}"
            uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SOLAR_E2E_PORT", "5187")), log_level="warning",
                        timeout_graceful_shutdown=1)
