import asyncio
import json
import multiprocessing
import socket
from contextlib import contextmanager
from pathlib import Path
from threading import Event
from time import sleep
from uuid import uuid4

import httpx
import pytest
import uvicorn
from agents.mcp import MCPServerStreamableHttp
from fastapi.testclient import TestClient
from mcp.types import ImageContent

from backend.inspection_capture import InspectionCaptureService
from backend.platform_config import PlatformLimits
from backend.replay_fixture import CloudWindow, InverterWindow, IrradianceReference, ReplayFixture
from backend.solar_mcp import FRAME_TOOL, FieldOpsScope, SolarMCP
from backend.storage import connect
from tests.serve_browser import with_catalog_evaluation
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import case_ready, demo_request, eventually, function_output, intent, read_step, workflow_proxy
from tests.test_platform_diagnosis import FIXTURE, answer_response, app_for, prepare_checkpoint, scope_proxy, tool_response
from tests.test_platform_review import fleet_drop
from tests.test_replay import WallClock, clock, command

STRING = "B02-I03-M04-S01"
MPPT = "B02-I03-M04"


def book(client, case, base, action, asset):
    response = client.post(base + "/demo-assignments", json=demo_request(client, case, action, asset))
    assert response.status_code == 202, response.text
    assignment = response.json()
    eventually(lambda: read_step(client, case["id"], assignment["id"], "inspection_order"),
               lambda task: task["state"] == "waiting")
    return assignment


def job_for(client, base, assignment):
    return next(item for item in client.get(base).json()["jobs"] if item["assignment_id"] == assignment["id"])


def capture_path(capture):
    return f"/api/inspection-media/captures/{capture['capture_id']}"


def wait_synthesis(client, case, assignment):
    return eventually(lambda: read_step(client, case["id"], assignment["id"], "inspection_synthesis"),
                      lambda task: task["state"] in ("done", "blocked"))


def hotspot_app(tmp_path, wall, proxy=workflow_proxy, **kwargs):
    app = app_for(tmp_path, wall, proxy, **kwargs)
    with_catalog_evaluation(app, tmp_path / "farm.sqlite3")
    return app


def test_rgb_job_capture_stays_rgb_in_catalog_frames_and_media_mcp(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    frame_counts = []

    async def proxy(request):
        body = json.loads(request.content)
        output = function_output(body)
        if body["instructions"].startswith("INSPECTION INTERPRETATION") and isinstance(output, list):
            frame_counts.append(sum(item["type"] == "input_image" for item in output))
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(hotspot_app(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        current = clock(client)
        standalone = client.post("/api/inspection-media/captures", json={
            "asset_id": STRING, "simulation_run_id": current["run_id"], "context_epoch": current["context_epoch"],
        }).json()
        assert standalone["delta_t_c"] == 19.25
        assert client.get(capture_path(standalone) + "/frames/" + standalone["views"]["ir_wide"]).status_code == 200
        assignment = book(client, case, base, "drone_rgb", "B02")
        replay_to(client, wall, 540)
        capture = job_for(client, base, assignment)["evidence"]["capture"]
        path = capture_path(capture)
        public = client.get(path).json()
        for view in (public, next(item for item in client.get("/api/inspection-media/captures").json()
                                 if item["capture_id"] == capture["capture_id"])):
            assert view["views"]["ir_wide"] is None and view["views"]["ir_detail"] is None
            assert view["delta_t_c"] is None and view["radiometry_provenance"] == "unavailable"
        assert client.get(path + "/frames/" + standalone["views"]["ir_wide"]).status_code == 404
        assert client.get(path + "/frames/" + capture["views"]["rgb_wide"]).status_code == 200
        task = lambda: read_step(client, case["id"], assignment["id"], "inspection_interpretation")
        assert eventually(task, lambda value: value["state"] in ("done", "blocked"))["state"] == "done"
        assert frame_counts == [1]

        async def scoped_catalog_mcp():
            solar = SolarMCP(InspectionCaptureService(tmp_path / "farm.sqlite3"))
            async with solar.lifespan():
                for chosen, expected in ((capture, 2), (standalone, 4)):
                    scope = FieldOpsScope("solar-demo", "field_ops_manager", "review-frames", capture_id=chosen["capture_id"])
                    async with solar.connect(scope) as mcp:
                        result = await mcp.call_tool(FRAME_TOOL, {})
                        assert [part.type for part in result.content] == ["text", *["image"] * expected]
                        details = json.loads(result.content[0].text)["capture"]
                        assert bool(details["views"]["ir_wide"]) == (expected == 4)
                scope = FieldOpsScope("solar-demo", "field_ops_manager", "review-denial", capture_id=capture["capture_id"])
                async with solar.connect(scope) as mcp:
                    denied = await mcp.call_tool(FRAME_TOOL, {"frame_id": standalone["views"]["ir_wide"]})
                    assert denied.isError and all(part.type != "image" for part in denied.content)

        asyncio.run(scoped_catalog_mcp())


def test_restart_removes_legacy_ir_links_from_an_rgb_job(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    with TestClient(hotspot_app(tmp_path, wall)) as client:
        case, base = case_ready(client, wall)
        current = clock(client)
        paired = client.post("/api/inspection-media/captures", json={
            "asset_id": STRING, "simulation_run_id": current["run_id"], "context_epoch": current["context_epoch"],
        }).json()
        assignment = book(client, case, base, "drone_rgb", "B02")
        replay_to(client, wall, 540)
        capture = job_for(client, base, assignment)["evidence"]["capture"]
        assert wait_synthesis(client, case, assignment)["state"] == "done"
        rgb_path = capture_path(capture) + "/frames/" + capture["views"]["rgb_wide"]
        rgb = client.get(rgb_path).content

    # Restore the pre-fix shape of a deployed RGB job's capture for the restart.
    view_ids = {}
    with connect(tmp_path / "farm.sqlite3") as db, db:
        record = json.loads(db.execute("SELECT metadata FROM inspection_captures WHERE id = ?", (capture["capture_id"],)).fetchone()[0])
        for view in ("ir_wide", "ir_detail"):
            frame_id = f"img_{uuid4().hex}"
            view_ids[view] = frame_id
            db.execute("""INSERT INTO inspection_frames SELECT ?, ?, sha256 FROM inspection_frames WHERE id = ?""",
                       (frame_id, capture["capture_id"], paired["views"][view]))
            record["views"][view] = frame_id
            record["frame_geometry"][view] = paired["frame_geometry"][view]
        for field in ("radiometry_provenance", "radiometry_scope", "radiometry_roi", "radiometry_asset_ids",
                      "t_min_c", "t_max_c", "t_ref_median_c", "delta_t_c"):
            record[field] = paired[field]
        db.execute("UPDATE inspection_captures SET metadata = ? WHERE id = ?", (json.dumps(record), capture["capture_id"]))

    with TestClient(app_for(tmp_path, wall, workflow_proxy)) as client:
        restricted = client.get(capture_path(capture)).json()
        assert restricted["views"]["ir_wide"] is None and restricted["delta_t_c"] is None
        assert client.get(rgb_path).content == rgb
        for frame_id in view_ids.values():
            assert client.get(capture_path(capture) + "/frames/" + frame_id).status_code == 404
        assert client.get(capture_path(paired) + "/frames/" + paired["views"]["ir_wide"]).status_code == 200


def test_thermal_capture_requires_both_strings_to_be_loaded_at_capture(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    frame_counts = []

    async def proxy(request):
        body = json.loads(request.content)
        output = function_output(body)
        if body["instructions"].startswith("INSPECTION INTERPRETATION") and isinstance(output, list):
            frame_counts.append(sum(item["type"] == "input_image" for item in output))
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(hotspot_app(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        iv = book(client, case, base, "iv_curve_test", STRING)
        first = book(client, case, base, "drone_thermal", "B02")
        replay_to(client, wall, 545)
        isolated = job_for(client, base, first)["evidence"]
        capture = isolated["capture"]
        assert isolated["quality"] == "inconclusive"
        assert capture["views"]["rgb_wide"] and capture["views"]["ir_wide"] is None
        assert capture["radiometry_provenance"] == "unavailable" and capture["delta_t_c"] is None
        frozen = client.get(capture_path(capture)).json()
        assert frozen["delta_t_c"] is None
        assert wait_synthesis(client, case, first)["state"] == "done"
        replay_to(client, wall, 560)
        assert job_for(client, base, iv)["returned_at_farm"] == clock(client)["farm_time"]
        assert wait_synthesis(client, case, iv)["state"] == "done"
        fresh = client.get(f"/api/cases/{case['id']}").json()
        response = client.post(base + "/demo-assignments", json=demo_request(
            client, fresh, "drone_thermal", "B02", command_id="after-return",
        ))
        assert response.status_code == 202
        loaded = response.json()
        eventually(lambda: read_step(client, case["id"], loaded["id"], "inspection_order"),
                   lambda task: task["state"] == "waiting")
        replay_to(client, wall, 591)
        good = job_for(client, base, loaded)["evidence"]["capture"]
        assert good["radiometry_provenance"] == "simulated" and good["delta_t_c"] == 19.25
        assert client.get(capture_path(good) + "/frames/" + good["views"]["ir_wide"]).status_code == 200
        assert client.get(capture_path(capture)).json() == frozen
        assert wait_synthesis(client, case, loaded)["state"] == "done"
        assert frame_counts == [1, 2]


@pytest.mark.parametrize("night", [False, True])
def test_station_comparison_quality_requires_illumination(tmp_path, monkeypatch, night):
    scope_proxy(monkeypatch)
    fixture = ReplayFixture(clouds=False, weather_gaps=(), poa_east=IrradianceReference(bias=-0.3, noise=0))
    if night:
        fixture = fleet_drop((1, 2, 3, 4))
    wall = WallClock()
    start = 527 if night else 519
    prepare_checkpoint(tmp_path, wall, fixture, start)
    with TestClient(app_for(tmp_path, wall, workflow_proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        case, base = case_ready(client, wall, start)
        if night:
            replay_to(client, wall, 1090)
            case = client.get(f"/api/cases/{case['id']}").json()
        assignment = book(client, case, base, "sensor_check", "WX-01")
        replay_to(client, wall, 1121 if night else 550)
        evidence = job_for(client, base, assignment)["evidence"]
        assert evidence["quality"] == ("inconclusive" if night else "usable")
        if night:
            assert {item["value"] for item in evidence["readings"]} == {0}
            assert {item["quality"] for item in evidence["readings"]} == {"inconclusive"}
            assert any("100 W/m²" in item for item in evidence["limitations"])
        else:
            assert max(item["value"] for item in evidence["readings"]) > 400


@pytest.mark.parametrize("low", [False, True])
def test_clamp_comparison_quality_requires_operating_load(tmp_path, monkeypatch, low):
    scope_proxy(monkeypatch)
    fixture = FIXTURE.model_copy(update={"inverter_windows": (InverterWindow(
        asset_id="B02-I03", start_tick=512, end_tick=580, output_fraction=0.01 if low else 0.65,
    ),)})
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, workflow_proxy, fixture=fixture)) as client:
        case, base = case_ready(client, wall)
        assignment = book(client, case, base, "string_current_clamp", MPPT)
        replay_to(client, wall, 545)
        evidence = job_for(client, base, assignment)["evidence"]
        assert evidence["quality"] == ("inconclusive" if low else "usable")
        if low:
            assert all(0 < item["value"] < 0.2 and item["quality"] == "inconclusive" for item in evidence["readings"])
            assert any("5 kW" in item for item in evidence["limitations"])
            assert any("DC load" in item["channel"] and 0 < item["value"] < 2 for item in evidence["conditions"])
        else:
            assert all(item["value"] > 5 and item["quality"] == "usable" for item in evidence["readings"])


@pytest.mark.parametrize("role", ["INTERPRETATION", "SYNTHESIS"])
@pytest.mark.parametrize(("claim", "asset", "freetext"), [
    ("surface_deposit_like", "B02-I03-M05-S01-P01", "B02-I03-M05-S01-P01 shows visible deposits."),
    ("surface_deposit_like", "B02", "The captured surface pattern covers all of B02."),
    ("electrically_sound", "B02", "Every module in B02 passed electrical certification."),
])
def test_correct_citation_cannot_authorize_unsupported_inspection_claim(tmp_path, monkeypatch, role, claim, asset, freetext):
    scope_proxy(monkeypatch)

    async def proxy(request):
        body = json.loads(request.content)
        output = function_output(body)
        if body["instructions"].startswith(f"INSPECTION {role}") and output:
            reply = json.loads(output[0]["text"] if isinstance(output, list) else output)
            schema = body["text"]["format"]["schema"]["properties"]
            if "claims" in schema:
                return answer_response(2, {"evidence_id": reply["evidence_id"], "disposition": "scoped_observation",
                                           "claims": [{"kind": claim, "asset_ids": [asset]}]})
            return answer_response(2, {"evidence_id": reply["evidence_id"], "observation": freetext,
                                       "limitations": "The finding is confirmed.", "next_evidence": "No check needed."})
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(hotspot_app(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        assignment = book(client, case, base, "drone_rgb", "B02")
        replay_to(client, wall, 540)
        assert wait_synthesis(client, case, assignment)["state"] == "blocked"
        rejected = read_step(client, case["id"], assignment["id"], f"inspection_{role.lower()}")
        assert rejected["inspection_account"] is None
        assert rejected["last_outcome"]["status"] == "unvalidated"


@pytest.mark.parametrize("expanded", [False, True])
def test_synthesis_carries_only_the_validated_scoped_field_claim(tmp_path, monkeypatch, expanded):
    scope_proxy(monkeypatch)
    asset = f"{STRING}-P07"

    async def proxy(request):
        body = json.loads(request.content)
        output = function_output(body)
        instructions = body["instructions"]
        if output and instructions.startswith(("INSPECTION INTERPRETATION", "INSPECTION SYNTHESIS")):
            reply = json.loads(output[0]["text"] if isinstance(output, list) else output)
            kind = "surface_shadow_like" if expanded and instructions.startswith("INSPECTION SYNTHESIS") else "surface_deposit_like"
            return answer_response(2, {"evidence_id": reply["evidence_id"], "disposition": "inconclusive",
                                       "claims": [{"kind": kind, "asset_ids": [asset]}]})
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(hotspot_app(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        assignment = book(client, case, base, "drone_rgb", "B02")
        replay_to(client, wall, 540)
        synthesis = wait_synthesis(client, case, assignment)
        field = read_step(client, case["id"], assignment["id"], "inspection_interpretation")["inspection_account"]
        assert field["claims"] == [{"kind": "surface_deposit_like", "asset_ids": [asset]}]
        if expanded:
            assert synthesis["state"] == "blocked" and synthesis["inspection_account"] is None
        else:
            assert synthesis["state"] == "done"
            assert synthesis["inspection_account"]["claims"] == field["claims"]
            assert synthesis["inspection_account"]["disposition"] == "inconclusive"
            assert "Deposit-like surface pattern" in synthesis["inspection_account"]["observation"]


@pytest.mark.parametrize("committed", [False, True])
def test_weather_revision_settles_only_the_obsolete_inspection_barrier(tmp_path, monkeypatch, committed):
    scope_proxy(monkeypatch)
    stalled, closed = Event(), Event()

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER") and bool(function_output(body)) == committed:
            stalled.set()
            try:
                await asyncio.sleep(15)
            finally:
                closed.set()
        return await workflow_proxy(request)

    wall = WallClock()
    fixture = fleet_drop((1, 2, 3, 4))
    prepare_checkpoint(tmp_path, wall, fixture, 527)
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        case, base = case_ready(client, wall, 527)
        assert case["category"] == "weather"
        response = client.post(base + "/demo-assignments", json=demo_request(client, case, "sensor_check", "WX-01"))
        assert response.status_code == 202
        assignment = response.json()
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        assert stalled.wait(4)
        held = clock(client)
        assert held["diagnostic_hold_task_id"] == order()["id"]
        jobs = client.get(base).json()["jobs"]
        assert len(jobs) == int(committed)
        wall.seconds += 20
        route = f"/api/cases/weather/{case['weather_episode_id']}/investigations"
        payload = {"run_id": held["run_id"], "version": held["version"], "command_id": "operator-add-evidence"}
        changed = client.post(route, json=payload)
        assert changed.status_code == 202 and changed.json()["revision"] > case["revision"]
        assert client.post(route, json=payload).json() == changed.json()
        assert closed.wait(4)
        assert clock(client).get("diagnostic_hold_task_id") is None
        assert order()["state"] == ("waiting" if committed else "blocked")
        replay_to(client, wall, 528)
        if committed:
            replay_to(client, wall, 558)
            completed = job_for(client, base, assignment)
            assert completed["id"] == jobs[0]["id"] and completed["charged_usd"] == 80
            assert wait_synthesis(client, case, assignment)["state"] == "done"
        else:
            assert order()["last_outcome"]["code"] == "superseded"
            assert not client.get(base).json()["jobs"]
            assert wait_synthesis(client, case, assignment)["state"] == "blocked"


@pytest.mark.parametrize("damage", ["absent", "metadata_stripped", "wrong", "duplicate"])
def test_mcp_image_reply_must_deliver_the_authorized_pixels(tmp_path, monkeypatch, damage):
    scope_proxy(monkeypatch)
    original = MCPServerStreamableHttp.call_tool

    async def corrupt(client, name, arguments):
        reply = await original(client, name, arguments)
        if name == "read_inspection_evidence" and len(reply.content) > 1:
            metadata, frame = reply.content
            if damage == "wrong":
                reply.content = [metadata, ImageContent(type="image", mimeType="image/jpeg", data="eA==")]
            elif damage == "duplicate":
                reply.content = [metadata, frame, frame]
            else:
                if damage == "metadata_stripped":
                    payload = json.loads(metadata.text)
                    payload["data"]["images"] = []
                    metadata.text = json.dumps(payload)
                reply.content = [metadata]
        return reply

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", corrupt)
    wall = WallClock()
    with TestClient(hotspot_app(tmp_path, wall)) as client:
        case, base = case_ready(client, wall)
        assignment = book(client, case, base, "drone_rgb", "B02")
        replay_to(client, wall, 540)
        status = wait_synthesis(client, case, assignment)
        assert status["state"] == "blocked" and status["runtime_observed"] is None
        field = read_step(client, case["id"], assignment["id"], "inspection_interpretation")
        assert field["state"] == "blocked" and field["inspection_account"] is None


@pytest.mark.parametrize("scenario", ["fast", "slow", "exhausted", "mutation", "lost_ack"])
def test_inspection_tool_retry_is_read_only_and_shares_one_deadline(tmp_path, monkeypatch, scenario):
    scope_proxy(monkeypatch)
    original = MCPServerStreamableHttp.call_tool
    mutating = scenario in ("mutation", "lost_ack")
    operation = "request_inspection" if mutating else "read_inspection_evidence"
    attempts = []

    async def interrupted(client, name, arguments):
        if name == operation and len(attempts) < 2:
            attempts.append(name)
            await asyncio.sleep(0.36 if scenario == "slow" else 0.01)
            if scenario == "lost_ack":
                await original(client, name, arguments)
            if len(attempts) == 1 or scenario in ("exhausted", "mutation"):
                raise httpx.ConnectError("Controlled MCP connection failure")
        return await original(client, name, arguments)

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", interrupted)
    wall = WallClock()
    limits = PlatformLimits(inactivity_seconds=0.6, request_seconds=1)
    with TestClient(app_for(tmp_path, wall, workflow_proxy, limits=limits)) as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        if scenario == "mutation":
            order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
            settled = eventually(order, lambda task: task["state"] == "blocked")
            assert len(attempts) == 1 and not client.get(base).json()["jobs"]
            assert len(settled["runtime_observed"]["tools"]) == 1
            return
        eventually(lambda: read_step(client, case["id"], assignment["id"], "inspection_order"),
                   lambda task: task["state"] == "waiting")
        replay_to(client, wall, 545)
        followup = wait_synthesis(client, case, assignment)
        if scenario == "lost_ack":
            assert len(attempts) == 1 and followup["state"] == "done"
            job, = client.get(base).json()["jobs"]
            assert job["charged_usd"] == 80
            return
        field = read_step(client, case["id"], assignment["id"], "inspection_interpretation")
        assert [tool["operation"] for tool in field["runtime_observed"]["tools"]] == [operation, operation]
        assert field["runtime_observed"]["tools"][0]["code"] == "transient_read"
        if scenario == "fast":
            assert field["runtime_observed"]["tools"][1]["status"] == "ok" and followup["state"] == "done"
        else:
            assert followup["state"] == "blocked"
            assert field["last_outcome"]["code"] == ("timeout" if scenario == "slow" else "transient_read")


@pytest.mark.parametrize("success_between", [False, True])
def test_failed_inspection_steps_share_the_case_breaker_across_assignments(tmp_path, monkeypatch, success_between):
    scope_proxy(monkeypatch)
    orders = []
    valid = False

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER"):
            orders.append(body)
            if not function_output(body) and not valid:
                return tool_response(1, "request_inspection", json.dumps(intent(body, quantity=2)))
        return await workflow_proxy(request)

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        case, base = case_ready(client, wall)
        detail_route = f"/api/cases/{case['id']}"

        def submit(number):
            fresh = client.get(detail_route).json()
            response = client.post(base + "/demo-assignments", json=demo_request(
                client, fresh, command_id=f"breaker-{number}",
            ))
            assert response.status_code == 202
            assignment = response.json()
            result = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
            return assignment, eventually(result, lambda task: task["state"] in ("blocked", "waiting"))

        _, first = submit(1)
        assert first["last_outcome"]["code"] == "invalid_arguments"
        if success_between:
            valid = True
            completed, second = submit(2)
            assert second["state"] == "waiting"
            replay_to(client, wall, 545)
            assert wait_synthesis(client, case, completed)["state"] == "done"
            valid = False
            _, third = submit(3)
            assert third["last_outcome"]["code"] == "invalid_arguments"
            valid = True
            _, fourth = submit(4)
            assert fourth["state"] == "waiting"
        else:
            _, second = submit(2)
            assert second["last_outcome"]["code"] == "invalid_arguments"
            assert len(orders) == 4
            _, third = submit(3)
            assert third["last_outcome"]["code"] == "failure_breaker"
            assert len(orders) == 4 and third["runtime_observed"] is None
            assert command(client, "reset", clock(client)).status_code == 200
            repeated, _ = case_ready(client, wall)
            assert repeated["budget_id"] == case["budget_id"]
            assert repeated["tasks"][0]["last_outcome"]["code"] == "failure_breaker"


def test_two_failed_jobs_trip_the_case_breaker_before_the_third_order(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    order_calls = []
    invalid = False

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER"):
            order_calls.append(body)
            if invalid and not function_output(body):
                return tool_response(1, "request_inspection", json.dumps(intent(body, quantity=2)))
        return await workflow_proxy(request)

    wall = WallClock()
    fixture = FIXTURE.model_copy(update={
        "cloud_windows": (CloudWindow(start_tick=530, end_tick=570, poa_fraction=0.4),),
    })
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        case, base = case_ready(client, wall)
        route = base + "/demo-assignments"
        detail = f"/api/cases/{case['id']}"
        for due in (540, 566):
            payload = demo_request(client, client.get(detail).json(), "drone_rgb", "B02", command_id=f"drone-{due}")
            response = client.post(route, json=payload)
            assert response.status_code == 202, response.text
            assignment = response.json()
            order = lambda assignment=assignment: read_step(client, case["id"], assignment["id"], "inspection_order")
            booked = eventually(order, lambda task: task["state"] == "waiting")["runtime_observed"]
            assert len(booked["requests"]) == 2 and booked["accounted_microusd"] > 0
            replay_to(client, wall, due)
            assert order()["last_outcome"]["code"] == "missing_input"
            assert order()["runtime_observed"] == booked
            job = job_for(client, base, assignment)
            assert (job["status"], job["charged_usd"]) == ("failed", 80)
            assert client.post(route, json=payload).json() == assignment
            assert job_for(client, base, assignment) == job

        assert len(order_calls) == 4
        invalid = True
        response = client.post(route, json=demo_request(client, client.get(detail).json()))
        assert response.status_code == 202
        third = response.json()
        rejected = eventually(lambda: read_step(client, case["id"], third["id"], "inspection_order"),
                              lambda task: task["state"] == "blocked")
        assert rejected["last_outcome"]["code"] == "failure_breaker"
        assert rejected["runtime_observed"] is None and len(order_calls) == 4

    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "reset", clock(client)).status_code == 200
        replayed, _ = case_ready(client, wall)
        assert replayed["budget_id"] == case["budget_id"]
        assert replayed["tasks"][0]["last_outcome"]["code"] == "failure_breaker"
        assert replayed["tasks"][0]["runtime_observed"] is None and len(order_calls) == 4


@pytest.mark.parametrize("prior_failure", [True, False])
def test_pending_order_is_neutral_until_success_commits(tmp_path, monkeypatch, prior_failure):
    scope_proxy(monkeypatch)
    order_calls = []
    invalid = False

    async def proxy(request):
        body = json.loads(request.content)
        if body["instructions"].startswith("INSPECTION ORDER"):
            order_calls.append(body)
            if invalid and not function_output(body):
                return tool_response(1, "request_inspection", json.dumps(intent(body, quantity=2)))
        return await workflow_proxy(request)

    wall = WallClock()
    fixture = FIXTURE.model_copy(update={
        "cloud_windows": (CloudWindow(start_tick=530, end_tick=551, poa_fraction=0.4),),
    }) if prior_failure else FIXTURE
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        case, base = case_ready(client, wall)
        detail = f"/api/cases/{case['id']}"
        route = base + "/demo-assignments"

        def submit(command_id, action="drone_rgb", asset="B02"):
            payload = demo_request(client, client.get(detail).json(), action, asset, command_id=command_id)
            response = client.post(route, json=payload)
            assert response.status_code == 202, response.text
            assignment = response.json()
            assert client.post(route, json=payload).json() == assignment
            return assignment

        def order(assignment):
            return read_step(client, case["id"], assignment["id"], "inspection_order")

        if prior_failure:
            failed_job = submit("before-pending")
            eventually(lambda: order(failed_job), lambda task: task["state"] == "waiting")
            replay_to(client, wall, 540)
            assert order(failed_job)["last_outcome"]["code"] == "missing_input"
        pending = submit("book-and-wait")
        eventually(lambda: order(pending), lambda task: task["state"] == "waiting")
        assert job_for(client, base, pending)["status"] == "scheduled"

        invalid = True
        for index in range(1 if prior_failure else 2):
            invalid_order = submit(f"invalid-{index}", "string_current_clamp", MPPT)
            result = eventually(lambda invalid_order=invalid_order: order(invalid_order), lambda task: task["state"] == "blocked")
            assert result["last_outcome"]["code"] == "invalid_arguments"
        assert len(order_calls) == 6
        refused = submit("held-during-pending", "string_current_clamp", MPPT)
        result = eventually(lambda: order(refused), lambda task: task["state"] == "blocked")
        assert result["last_outcome"]["code"] == "failure_breaker"
        assert result["runtime_observed"] is None and len(order_calls) == 6
        failure_hold, = [hold for hold in client.get(detail).json()["holds"] if hold["kind"] == "repeated_failure"]
        assert failure_hold["released_at"] is None

        invalid = False
        replay_to(client, wall, 566 if prior_failure else 540)
        assert job_for(client, base, pending)["status"] == "completed"
        assert order(pending)["last_outcome"]["status"] == "validated_success"
        assert next(hold for hold in client.get(detail).json()["holds"] if hold["id"] == failure_hold["id"])["released_at"]
        assert wait_synthesis(client, case, pending)["state"] == "done"
        next_order = submit("after-terminal-success", "string_current_clamp", MPPT)
        eventually(lambda: order(next_order), lambda task: task["state"] == "waiting")
        assert len(order_calls) == 8


class SharedWall:
    def __init__(self, value):
        self.value = value

    def __call__(self):
        return self.seconds

    @property
    def seconds(self):
        return self.value.value

    @seconds.setter
    def seconds(self, seconds):
        self.value.value = seconds


def inspection_server(path, wall, port, hold_ack, root_seconds):
    async def proxy(request):
        body = json.loads(request.content)
        if hold_ack and body["instructions"].startswith("INSPECTION ORDER") and function_output(body):
            await asyncio.sleep(30)
        return await workflow_proxy(request)

    uvicorn.run(app_for(Path(path), wall, proxy, limits=PlatformLimits(root_seconds=root_seconds)),
                host="127.0.0.1", port=port, log_level="error", timeout_graceful_shutdown=1)


@contextmanager
def subprocess_client(context, path, wall, *, crash_after_order=False, root_seconds=6):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    process = context.Process(target=inspection_server, args=(str(path), wall, port, crash_after_order, root_seconds))
    process.start()
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            def ready():
                try:
                    return client.get("/api/scenarios/healthy-day/history").status_code == 200
                except httpx.TransportError:
                    return False

            eventually(ready, bool, seconds=10)
            yield client
    finally:
        if process.is_alive():
            if crash_after_order:
                process.kill()
            else:
                process.terminate()
        process.join(5)
        assert not process.is_alive()


@pytest.mark.parametrize("unclean", [True, False])
def test_crash_after_booking_preserves_the_shared_reasoning_ceiling(tmp_path, monkeypatch, unclean):
    scope_proxy(monkeypatch)
    context = multiprocessing.get_context("spawn")
    wall = SharedWall(context.Value("d", 0))
    with subprocess_client(context, tmp_path, wall, crash_after_order=unclean) as client:
        case, base = case_ready(client, wall)
        assignment = client.post(base + "/demo-assignments", json=demo_request(client, case)).json()
        job, = eventually(lambda: client.get(base).json(), lambda view: bool(view["jobs"]))["jobs"]
        order = lambda: read_step(client, case["id"], assignment["id"], "inspection_order")
        state = "running" if unclean else "waiting"
        eventually(order, lambda task: task["state"] == state)
        sleep(1.2)
        assert order()["state"] == state
    with subprocess_client(context, tmp_path, wall, root_seconds=12) as client:
        assert clock(client)["state"] == "paused"
        assert client.get(base).json()["jobs"] == [job]
        assert command(client, "resume", clock(client)).status_code == 200
        replay_to(client, wall, 545)
        assert wait_synthesis(client, case, assignment)["state"] == "done"
        field = read_step(client, case["id"], assignment["id"], "inspection_interpretation")
        remaining = field["runtime_observed"]["root_seconds"]
        assert (0 < remaining < 4.95) if unclean else (5 < remaining <= 6)
        done, = client.get(base).json()["jobs"]
        assert done["id"] == job["id"] and done["charged_usd"] == 80
