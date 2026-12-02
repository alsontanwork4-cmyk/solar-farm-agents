import asyncio
import base64
import json
from hashlib import sha256
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp.types import ImageContent
from pydantic import ValidationError

from backend.api import create_app
from backend.inspection_capture import InspectionCaptureService, PhysicalFootprint, record_footprint
from backend.inspection_catalog import validate_catalog
from backend.inspection_contracts import CaptureMetadata
from backend.solar_mcp import FieldOpsScope, SolarMCP
from backend.storage import connect
from tests.test_events import replay, serve
from tests.test_field_ops import HoldAfterDelta, held_proxy, observe_response, select_frames_response, settled
from tests.test_replay import WallClock, command, wait_for_tick


TARGET = "B02-I03-M04-S01"
CONTROL = "B02-I03-M04-S02"
VIEWS = ("rgb_wide", "rgb_detail", "ir_wide", "ir_detail")


def capture(client, clock, asset_id=TARGET, **extra):
    return client.post("/api/inspection-media/captures", json={
        "asset_id": asset_id, "simulation_run_id": clock["run_id"], "context_epoch": clock["context_epoch"], **extra,
    })


def set_physical(path, clock, asset_id=TARGET, **values):
    with connect(path) as db, db:
        db.execute("BEGIN IMMEDIATE")
        record_footprint(db, clock["run_id"], clock["context_epoch"], asset_id, PhysicalFootprint(**values))


def image_url(item, view):
    return f"/api/inspection-media/captures/{item['capture_id']}/frames/{item['views'][view]}"


def test_operator_captures_four_mapped_views_at_the_current_farm_minute(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        response = capture(client, clock)
        assert response.status_code == 201, response.text
        item = response.json()
        assert item["simulation_run_id"] == clock["run_id"]
        assert item["context_epoch"] == clock["context_epoch"]
        assert item["captured_at_farm"] == clock["farm_time"]
        assert item["asset_ids"] == [TARGET]
        assert item["reference_asset_id"] == CONTROL
        assert tuple(item["views"]) == VIEWS
        for view, frame_id in item["views"].items():
            frame = item["frame_geometry"][view]
            assert frame["target_roi"][2] > 0
            assert frame["modality"] == view.split("_")[0].upper()
            pixels = client.get(f"/api/inspection-media/captures/{item['capture_id']}/frames/{frame_id}")
            assert pixels.status_code == 200 and pixels.headers["content-type"] == "image/jpeg"
            assert pixels.content.startswith(b"\xff\xd8\xff") and len(pixels.content) > 1_000
        assert item["media_provenance"] == "generated"
        assert item["radiometry_provenance"] == "unavailable"
        for key in ("t_min_c", "t_max_c", "t_ref_median_c", "delta_t_c", "emissivity", "radiometry_scope"):
            assert item[key] is None


def test_capture_pagination_accepts_valid_offsets_and_rejects_sqlite_overflow(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3"), raise_server_exceptions=False) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        first = capture(client, clock).json()
        second = capture(client, clock, CONTROL).json()
        listing = "/api/inspection-media/captures"
        assert client.get(listing, params={"offset": 0, "limit": 1}).json() == [second]
        assert client.get(listing, params={"offset": 1, "limit": 1}).json() == [first]
        assert client.get(listing, params={"offset": 2}).json() == []
        last = client.get(listing, params={"offset": "9223372036854775807"})
        assert last.status_code == 200 and last.json() == []
        for offset in ("-1", "9223372036854775808"):
            invalid = client.get(listing, params={"offset": offset})
            assert invalid.status_code == 422, invalid.text
            assert invalid.json() == {"detail": "Invalid inspection request."}
        assert client.get(listing, params={"offset": 1, "demo_persona_id": "bob"}).status_code == 403


def test_capture_keeps_original_pixels_and_mapped_radiometry_as_physical_state_changes(tmp_path):
    path = tmp_path / "farm.sqlite3"
    wall = WallClock()
    with TestClient(create_app(path, monotonic=wall)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        set_physical(path, clock, surface_transmission=0.86)
        before = capture(client, clock).json()
        original_pixels = {view: client.get(image_url(before, view)).content for view in VIEWS}

        assert command(client, "start", clock).status_code == 200
        wall.seconds = 1
        clock = command(client, "pause", wait_for_tick(client, 511)).json()
        set_physical(path, clock, surface_transmission=0.86, cleaned_fraction=6 / 13)
        partial = capture(client, clock).json()
        set_physical(path, clock, surface_transmission=0.86, cleaned_fraction=1)
        after = capture(client, clock).json()
        assert before["captured_at_farm"] < after["captured_at_farm"]
        assert before["frame_geometry"] == partial["frame_geometry"] == after["frame_geometry"]
        for view in VIEWS:
            assert len({original_pixels[view], client.get(image_url(partial, view)).content,
                        client.get(image_url(after, view)).content}) == 3
            assert client.get(image_url(before, view)).content == original_pixels[view]
        assert client.get(f"/api/inspection-media/captures/{before['capture_id']}").json() == before

        set_physical(path, clock, cell_excess_c=19.25, affected_module_id=f"{TARGET}-P07")
        thermal = capture(client, clock).json()
        assert thermal["radiometry_provenance"] == "simulated"
        assert thermal["radiometry_asset_ids"] == [f"{TARGET}-P07"]
        assert thermal["radiometry_scope"] == "ir_detail_roi_1"
        assert thermal["delta_t_c"] == 19.25
        assert round(thermal["t_max_c"] - thermal["t_ref_median_c"], 2) == 19.25
        assert thermal["emissivity"] is None
        position = client.get(
            f"/api/farm/snapshot?asset_id={TARGET}",
        ).json()["asset"]["position"]
        assert thermal["target_footprint"] == {key: position[key] for key in ("x", "y", "width", "height")}


def test_two_catalog_captures_reach_the_streamed_responses_boundary_as_frozen_pixels(tmp_path, monkeypatch):
    requests = []

    async def proxy(request):
        assert request.url.path == "/v1/responses"
        body = json.loads(request.content)
        requests.append(body)
        return select_frames_response() if len(requests) % 2 else observe_response()

    monkeypatch.setenv("OPENAI_API_KEY", "controlled-catalog-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path, vision_transport=httpx.MockTransport(proxy))) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        set_physical(path, clock, cell_excess_c=19.25, affected_module_id=f"{TARGET}-P07")
        first = capture(client, clock).json()
        set_physical(path, clock, reflected_fraction=0.51)
        second = capture(client, clock).json()
        assert first["radiometry_provenance"] == "simulated"
        assert second["radiometry_provenance"] == "unavailable"
        assert second["quality"] == "inconclusive"
        assert client.get(image_url(first, "ir_detail")).content != client.get(image_url(second, "ir_detail")).content
        for index, item in enumerate((first, second)):
            result = client.post("/api/field-ops/runs", json={"capture_id": item["capture_id"]})
            assert result.status_code == 202, result.text
            run = settled(client)
            assert run["status"] == "completed", run
            assert run["capture_id"] == item["capture_id"]
            assert run["simulation_run_id"] == clock["run_id"]
            assert run["usage"]["requests"] == 2
            initial, final = requests[index * 2:index * 2 + 2]
            assert initial["tools"][0]["parameters"]["properties"] == {}
            assert final["tool_choice"] == "none"
            output = next(part["output"] for part in final["input"] if part.get("type") == "function_call_output")
            metadata = json.loads(output[0]["text"])
            assert metadata["task_id"] == run["id"]
            assert metadata["source_id"] == "inspection-media"
            assert metadata["capture"] == item
            assert not {"state", "template", "fixture_id", "diagnosis", "manifest"}.intersection(metadata)
            for view, image, receipt in zip(VIEWS, output[1:], run["requests"][1]["images"], strict=True):
                assert image["type"] == "input_image"
                mime, encoded = image["image_url"].split(";base64,")
                assert mime == "data:image/jpeg"
                pixels = client.get(image_url(item, view)).content
                assert base64.b64decode(encoded) == pixels
                assert receipt["evidence_id"] == item["views"][view]
                assert receipt["sha256"] == sha256(pixels).hexdigest()


def test_incompatible_and_hidden_selection_requests_fail_safely(tmp_path):
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        private = capture(client, clock, visual_state="hotspot_cell", capture_time="2026-12-02T00:00:00+08:00")
        assert private.status_code == 422
        assert "hotspot_cell" not in private.text
        assert client.get("/api/inspection-media/manifest.json").status_code == 404
        assert client.get("/backend/media/inspection_catalog/manifest.json").status_code == 404
        assert client.get("/api/inspection-media/captures/soiled_heavy").status_code == 404
        assert capture(client, clock, "B02-I03-M04").status_code == 409
        assert capture(client, clock, simulation_run_id="run_forged").status_code == 409
        assert capture(client, clock, context_epoch=clock["context_epoch"] + 1).status_code == 409
        set_physical(path, clock, cell_excess_c=20, affected_module_id=f"{TARGET}-P02")
        assert capture(client, clock).status_code == 409
        set_physical(path, clock)
        set_physical(path, clock, CONTROL, surface_transmission=0.85)
        assert capture(client, clock).status_code == 409
        assert client.get("/api/inspection-media/captures").json() == []
        set_physical(path, clock, CONTROL)
        item = capture(client, clock).json()
        other = capture(client, clock).json()
        path_to_capture = f"/api/inspection-media/captures/{item['capture_id']}"
        assert client.get(f"{path_to_capture}/frames/{other['views']['rgb_wide']}").status_code == 404
        assert client.get(f"{path_to_capture}?demo_persona_id=bob").status_code == 403
        assert client.get(f"{image_url(item, 'ir_detail')}?demo_persona_id=bob").status_code == 403
        assert client.post("/api/field-ops/runs?demo_persona_id=bob", json={"capture_id": item["capture_id"]}).status_code == 403


def test_capture_declines_the_same_footprint_after_sunset(tmp_path):
    wall = WallClock()
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        daytime = capture(client, clock).json()
        assert command(client, "start", clock).status_code == 200
        wall.seconds = 630
        night = wait_for_tick(client, 1140)
        declined = capture(client, night)
        assert declined.status_code == 409
        assert "current operating conditions" in declined.json()["detail"]
        assert client.get("/api/inspection-media/captures").json() == [daytime]


def test_reset_fences_capture_rows_frames_and_events_and_closes_the_active_stream(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "controlled-reset-test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    path = tmp_path / "farm.sqlite3"
    hold = HoldAfterDelta()
    with TestClient(create_app(path, vision_transport=held_proxy(hold))) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        item = capture(client, clock).json()
        evidence_url = image_url(item, "rgb_wide")
        frozen_pixels = client.get(evidence_url).content
        result = client.post("/api/field-ops/runs", json={"capture_id": item["capture_id"]})
        assert result.status_code == 202
        task_id = result.json()["id"]
        assert hold.sent.wait(3)
    with serve(create_app(path)) as port:
        events = replay(port, last_id=2)
        evidence_events = [event for event in events if event["source_id"] == "inspection-media"]
        assert evidence_events and evidence_events[-1]["payload"]["status"] == "stopped"
        assert evidence_events[-1]["payload"]["id"] == task_id
        assert evidence_events[-1]["farm_time"] == item["captured_at_farm"]
        restarted, = replay(port, 'bob', last_id=2)
        assert restarted['kind'] == 'scenario.state_changed'
        assert restarted['payload']['replay']['restart_pending'] is True
    pending = HoldAfterDelta()
    with TestClient(create_app(path, vision_transport=held_proxy(pending))) as client:
        assert client.get(evidence_url).content == frozen_pixels
        current_clock = client.get('/api/farm/snapshot').json()['replay']
        current = client.post("/api/field-ops/runs", json={"capture_id": item["capture_id"]}).json()
        assert pending.sent.wait(3)
        assert command(client, 'reset', clock).status_code == 409
        updated = command(client, 'reset', current_clock).json()
        assert updated["context_epoch"] == clock["context_epoch"] + 1
        assert pending.closed.wait(1)
        assert client.get("/api/inspection-media/captures").json() == []
        assert client.get(evidence_url).status_code == 404
        assert client.post(f"/api/field-ops/runs/{current['id']}/stop").status_code == 404
        assert client.get("/api/field-ops/runs/latest").json() is None
        assert client.post("/api/field-ops/runs", json={"capture_id": item["capture_id"]}).status_code == 404
        new = capture(client, updated).json()
        assert new["simulation_run_id"] == updated["run_id"]
        assert new["capture_id"] != item["capture_id"]
    with serve(create_app(path)) as port:
        assert all(event["source_id"] != "inspection-media" for event in replay(port))


def test_catalog_mcp_rejects_private_selection_and_cannot_retry_the_attempt(tmp_path):
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        first = capture(client, clock).json()
        other = capture(client, clock, CONTROL).json()

    async def attempt():
        solar = SolarMCP(InspectionCaptureService(path))
        scope = FieldOpsScope("solar-demo", "field_ops_manager", "current-capture", capture_id=first["capture_id"])
        async with solar.lifespan(), solar.connect(scope) as client:
            hidden = await client.call_tool("get_selected_frames", {
                "visual_state": "soiled_heavy", "capture_id": other["capture_id"],
            })
            retry = await client.call_tool("get_selected_frames", {})
            assert hidden.isError and retry.isError
            assert all(not isinstance(content, ImageContent) for result in (hidden, retry) for content in result.content)
            assert "soiled_heavy" not in str(hidden.content)
            assert other["capture_id"] not in str(hidden.content)

    asyncio.run(attempt())


def test_a_missing_source_frame_cannot_change_an_existing_capture(tmp_path, monkeypatch):
    path = tmp_path / "farm.sqlite3"
    actual_open = Path.open
    with TestClient(create_app(path)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        item = capture(client, clock).json()
        frame_url = image_url(item, "rgb_wide")
        frozen = client.get(frame_url).content
        assert frozen.startswith(b"\xff\xd8\xff")

        def missing_catalog_image(file, *args, **kwargs):
            if file.parent.name == "inspection_catalog" and file.suffix == ".jpg":
                raise FileNotFoundError(file)
            return actual_open(file, *args, **kwargs)

        monkeypatch.setattr(Path, "open", missing_catalog_image)
        unavailable = capture(client, clock)
        assert unavailable.status_code == 409 and "img_" not in unavailable.text
        assert client.get("/api/inspection-media/captures").json() == [item]
        assert client.get(frame_url).content == frozen


def test_all_catalog_bytes_are_unique_and_bind_to_both_physical_layouts(tmp_path):
    assert validate_catalog() == (20, 80)
    path = tmp_path / "farm.sqlite3"
    directory = Path("backend/media/inspection_catalog")
    expected = {item["id"]: item for item in json.loads((directory / "manifest.json").read_text())}
    physical = (
        {"cleaned_fraction": 1},
        {"surface_transmission": 0.95},
        {"surface_transmission": 0.86},
        {"surface_transmission": 0.86, "cleaned_fraction": 6 / 13},
        {"cell_excess_c": 19.25},
        {"substring_excess_c": 12},
        {"string_excess_c": 9},
        {"shade_fraction": 0.49},
        {"reflected_fraction": 0.51},
        {},
    )
    with TestClient(create_app(path)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        for variant, asset_id in enumerate((TARGET, CONTROL)):
            for index, settings in enumerate(physical):
                if index in (4, 5):
                    settings = {**settings, "affected_module_id": f"{asset_id}-P07"}
                set_physical(path, clock, asset_id, **settings)
                response = capture(client, clock, asset_id)
                assert response.status_code == 201, response.text
                item = response.json()
                template = expected[f"set_{2 * index + variant + 1:02x}"]
                assert item["radiometry_provenance"] == ("simulated" if index in (4, 5, 6) else "unavailable")
                assert item["quality"] == ("inconclusive" if index == 8 else "usable")
                for view in VIEWS:
                    source = directory / f"{template['frames'][view]['id']}.jpg"
                    assert client.get(image_url(item, view)).content == source.read_bytes()
                    assert not item["views"][view].startswith(source.stem)


def test_public_metadata_rejects_invalid_measurements_and_view_bindings(tmp_path):
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path)) as client:
        clock = client.get("/api/farm/snapshot").json()["replay"]
        unsupported = capture(client, clock).json()
        set_physical(path, clock, string_excess_c=9)
        thermal = capture(client, clock).json()
    assert CaptureMetadata.model_validate_json(json.dumps(thermal)).delta_t_c == 9
    assert thermal["t_min_c"] == thermal["t_max_c"] > thermal["t_ref_median_c"]
    malformed = (
        {**unsupported, "t_max_c": 42.0}, {**thermal, "t_max_c": "42.0"},
        {**thermal, "t_max_c": float("inf")}, {**thermal, "t_min_c": thermal["t_max_c"] + 1},
        {**thermal, "t_min_c": -274}, {**thermal, "delta_t_c": 11},
        {**thermal, "t_ref_median_c": None, "delta_t_c": 9.0},
        {**thermal, "radiometry_provenance": "measured"}, {**thermal, "radiometry_roi": [0, 0, 3, 4]},
        {**thermal, "viewing_angle_deg": 91}, {**thermal, "wind_m_s": -0.1},
        {**thermal, "poa_w_m2": -0.1}, {**thermal, "emissivity": 0.0}, {**thermal, "emissivity": 1.01},
        {**thermal, "simulation_run_id": " "}, {**thermal, "context_epoch": 0},
        {**thermal, "captured_at_farm": thermal["captured_at_farm"][:-6]},
        {**thermal, "views": {**thermal["views"], "ir_wide": thermal["views"]["rgb_wide"]}},
        {**thermal, "views": {key: value for key, value in thermal["views"].items() if key != "ir_wide"}},
        {**thermal, "frame_geometry": {**thermal["frame_geometry"], "ir_detail": {
            **thermal["frame_geometry"]["ir_detail"], "width_px": 1_000,
        }}},
    )
    for value in malformed:
        with pytest.raises(ValidationError):
            CaptureMetadata.model_validate_json(json.dumps(value))
