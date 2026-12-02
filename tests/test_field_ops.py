import asyncio
import base64
import json
import time
from hashlib import sha256
from pathlib import Path
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp.types import ImageContent, TextContent

from backend.api import create_app
from backend.platform_config import PlatformLimits
from backend.solar_mcp import FieldOpsScope, SolarMCP
from tests.test_events import replay, serve


def test_solar_mcp_returns_only_the_server_selected_frames():
    async def inspect():
        solar = SolarMCP()
        scope = FieldOpsScope("solar-demo", "field_ops_manager", "proof-test", "F-017")
        with pytest.raises(PermissionError):
            async with solar.connect(scope):
                pytest.fail("Opened before the session manager was ready")
        async with solar.lifespan(), solar.connect(scope) as client:
            with pytest.raises(PermissionError):
                async with solar.connect(FieldOpsScope("solar-demo", "farm_manager", "proof-test", "F-017")):
                    pytest.fail("Non-Field Ops role received a client")
            assert [tool.name for tool in await client.list_tools()] == ["get_selected_frames"]
            selected = await client.call_tool("get_selected_frames", {})
            assert not selected.isError
            metadata, rgb, ir = selected.content
            assert isinstance(metadata, TextContent)
            receipt = json.loads(metadata.text)
            assert receipt["task_id"] == "proof-test"
            assert receipt["fixture_id"] == "F-017"
            assert [frame["id"] for frame in receipt["frames"]] == ["F-017-RGB", "F-017-IR"]
            assert receipt["frames"][1]["radiometry"] is None
            for block, media_type, signature in [(rgb, "image/jpeg", b"\xff\xd8"), (ir, "image/png", b"\x89PNG")]:
                assert isinstance(block, ImageContent)
                assert block.mimeType == media_type
                assert base64.b64decode(block.data).startswith(signature)

    asyncio.run(inspect())


@pytest.mark.parametrize("first_attempt", ["extra_arguments", "missing_frame"])
def test_rejected_frame_attempt_cannot_be_retried(first_attempt, monkeypatch):
    actual_open = Path.open
    opened = []

    def fail_first_frame_open(path, *args, **kwargs):
        if path.name == "F-017-RGB.jpg":
            opened.append(path.name)
            if first_attempt == "missing_frame" and len(opened) == 1:
                raise FileNotFoundError(path.name)
        return actual_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_first_frame_open)

    async def inspect():
        solar = SolarMCP()
        scope = FieldOpsScope("solar-demo", "field_ops_manager", "one-attempt-test", "F-017")
        async with solar.lifespan():
            async with solar.connect(scope) as client:
                arguments = {"agent_id": "farm_manager", "fixture_id": "F-041"} if first_attempt == "extra_arguments" else {}
                rejected = await client.call_tool("get_selected_frames", arguments)
                assert rejected.isError
                assert not any(isinstance(block, ImageContent) for block in rejected.content)
                assert isinstance(rejected.content[0], TextContent)
                expected = "accepts no arguments" if arguments else "Missing selected image: F-017-RGB"
                assert expected in rejected.content[0].text
            async with solar.connect(scope) as client:
                retry = await client.call_tool("get_selected_frames", {})
                assert retry.isError
                assert isinstance(retry.content[0], TextContent)
                assert "used its one frame tool attempt" in retry.content[0].text
                assert not any(isinstance(block, ImageContent) for block in retry.content)
        assert len(opened) == (1 if first_attempt == "missing_frame" else 0)

    asyncio.run(inspect())


def test_fixture_catalog_serves_distinct_rgb_and_ir_pixels_only_to_the_operator(tmp_path):
    with TestClient(create_app(tmp_path / "farm.sqlite3")) as client:
        catalog = client.get("/api/field-ops/fixtures")
        assert catalog.status_code == 200
        assert [fixture["id"] for fixture in catalog.json()] == ["F-017", "F-041"]
        for modality, media_type in [("RGB", "image/jpeg"), ("IR", "image/png")]:
            first, second = [client.get(f"/api/field-ops/frames/{name}-{modality}") for name in ("F-017", "F-041")]
            assert first.status_code == second.status_code == 200
            assert first.headers["content-type"] == second.headers["content-type"] == media_type
            assert len(first.content) > 1_000 and len(second.content) > 1_000
            assert first.content != second.content

        assert client.get("/api/field-ops/fixtures?demo_persona_id=bob").status_code == 403
        assert client.get("/api/field-ops/frames/F-017-RGB?demo_persona_id=bob").status_code == 403
        assert client.get("/api/field-ops/frames/unknown").status_code == 404
        assert client.post("/solar-mcp/", json={}).status_code in {404, 405}


def response_events(number, output, deltas=()):
    response = {
        "id": f"resp_test_{number}", "object": "response", "created_at": 0,
        "model": "gpt-6.2-sol", "status": "completed", "output": output,
        "tools": [], "tool_choice": "none", "parallel_tool_calls": False,
        "usage": {"input_tokens": 310, "output_tokens": 20, "total_tokens": 330,
                  "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 0}},
    }
    events = [
        {"type": "response.output_text.delta", "delta": delta, "item_id": "msg_test", "output_index": 0,
         "content_index": 0, "logprobs": []} for delta in deltas
    ]
    events.append({"type": "response.completed", "response": response})
    body = "".join(f"data: {json.dumps(dict(event, sequence_number=i))}\n\n" for i, event in enumerate(events))
    return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body)


def select_frames_response():
    return response_events(1, [{
        "type": "function_call", "id": "fc_test", "call_id": "call_test", "name": "get_selected_frames",
        "arguments": "{}", "status": "completed",
    }])


def test_duplicate_provider_tool_calls_read_the_selected_pair_once(tmp_path, monkeypatch):
    opened = []
    requests = []
    actual_open = Path.open

    def track_frame_open(path, *args, **kwargs):
        if requests and path.name in {"F-017-RGB.jpg", "F-017-IR.png"}:
            opened.append(path.name)
        return actual_open(path, *args, **kwargs)

    async def proxy(request):
        requests.append(request.url.path)
        calls = [{
            "type": "function_call", "id": f"fc_test_{index}", "call_id": f"call_test_{index}",
            "name": "get_selected_frames", "arguments": "{}", "status": "completed",
        } for index in range(2)]
        return response_events(1, calls)

    monkeypatch.setattr(Path, "open", track_frame_open)
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    with TestClient(create_app(tmp_path / "farm.sqlite3", vision_transport=httpx.MockTransport(proxy))) as client:
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-017"}).status_code == 202
        run = settled(client)
        assert opened == ["F-017-RGB.jpg", "F-017-IR.png"]
        assert requests == ["/v1/responses"]
        assert run["status"] == "failed"
        assert run["observation"] == ""


def observe_response():
    observation = "The RGB frame has a bright patch in the upper left."
    return response_events(2, [{
        "type": "message", "id": "msg_test", "role": "assistant", "status": "completed",
        "content": [{"type": "output_text", "text": observation, "annotations": [], "logprobs": []}],
    }], ["The RGB frame ", "has a bright patch in the upper left."])


def settled(client):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        run = client.get("/api/field-ops/runs/latest").json()
        if run["status"] in {"completed", "failed", "stopped", "timed_out"}:
            return run
        time.sleep(0.01)
    raise AssertionError("Field Ops run did not settle")


def test_streamed_runner_sends_the_displayed_pixels_and_persists_receipts(tmp_path, monkeypatch):
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        return select_frames_response() if len(requests) == 1 else observe_response()

    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path, vision_transport=httpx.MockTransport(proxy))) as client:
        result = client.post("/api/field-ops/runs", json={"fixture_id": "F-017"})
        assert result.status_code == 202
        assert result.json()["status"] == "running"
        run = settled(client)
        assert run["status"] == "completed", run
        assert run["agent_id"] == "field_ops_manager"
        assert run["tool_call_id"] == "call_test"
        assert run["trace_id"] == result.json()["trace_id"]
        assert run["observation"] == "The RGB frame has a bright patch in the upper left."
        assert run["usage"]["total_tokens"] == 660
        assert run["usage"]["complete"]
        assert len(requests) == 2 and all(request["stream"] for request in requests)
        assert all(request["max_output_tokens"] == 1200 and request["reasoning"]["effort"] == "high" for request in requests)
        output = next(item for item in requests[1]["input"] if item.get("type") == "function_call_output")
        text, rgb, ir = output["output"]
        receipt = json.loads(text["text"])
        assert receipt["task_id"] == run["id"] and receipt["fixture_id"] == "F-017"
        for evidence, block in zip(run["requests"][1]["images"], [rgb, ir], strict=True):
            mime, encoded = block["image_url"].split(";base64,")
            image = client.get(f'/api/field-ops/frames/{evidence["evidence_id"]}')
            assert image.headers["content-type"] == mime.removeprefix("data:")
            assert base64.b64decode(encoded) == image.content
            assert evidence["sha256"] == sha256(image.content).hexdigest()
        assert client.get("/api/field-ops/runs/latest?demo_persona_id=bob").status_code == 403
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-017", "agent_id": "farm_manager"}).status_code == 422

    with serve(create_app(path)) as port:
        stream = replay(port, last_id=2)
        events = [event for event in stream if event['kind'] == 'field_ops.run']
        assert events and all(event['audience'] == 'operator' for event in events)
        assert [event["entity_revision"] for event in events] == list(range(1, len(events) + 1))
        assert any(event["payload"]["observation"] == "The RGB frame " for event in events[:-1])
        assert events[-1]["payload"]["trace_id"] == run["trace_id"]
        assert events[-1]["payload"]["evidence_ids"] == ["F-017-RGB", "F-017-IR"]
        assert events[-1]["payload"]["status"] == "completed"
        assert replay(port, 'bob', last_id=1) == [stream[-1]]
        assert stream[-1]['payload']['replay']['restart_pending'] is True


class HoldAfterDelta(httpx.AsyncByteStream):
    def __init__(self, delta="A visible patch"):
        self.delta = delta
        self.sent = Event()
        self.closed = Event()

    async def __aiter__(self):
        event = {"type": "response.output_text.delta", "delta": self.delta, "sequence_number": 0,
                 "item_id": "msg_held", "content_index": 0, "output_index": 0, "logprobs": []}
        self.sent.set()
        yield f"data: {json.dumps(event)}\n\n".encode()
        await asyncio.Event().wait()

    async def aclose(self):
        self.closed.set()


def held_proxy(stream=None):
    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return select_frames_response()
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream or HoldAfterDelta())

    return httpx.MockTransport(proxy)


def test_output_cap_closes_provider_before_inactivity_and_persists_truncated_text(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    retained = "Observed RGB and IR. " + "x" * 2379
    stream = HoldAfterDelta(retained + " beyond the bound")
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path, vision_transport=held_proxy(stream),
                               platform_limits=PlatformLimits(inactivity_seconds=2))) as client:
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-017"}).status_code == 202
        assert stream.sent.wait(8)
        assert stream.closed.wait(0.75), client.get("/api/field-ops/runs/latest").json()["status"]
        run = settled(client)
        assert run["status"] == "failed"
        assert run["observation"] == retained
        assert run["problem"] == "The streamed observation exceeded the Field Ops output bound."
        assert run["usage"]["total_tokens"] == 330 and not run["usage"]["complete"]

    with TestClient(create_app(path)) as client:
        assert client.get("/api/field-ops/runs/latest").json() == run


def test_stop_closes_the_provider_stream_and_preserves_the_partial_run(tmp_path, monkeypatch):
    stream = HoldAfterDelta()
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path, vision_transport=held_proxy(stream))) as client:
        first = client.post("/api/field-ops/runs", json={"fixture_id": "F-017"}).json()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            partial = client.get("/api/field-ops/runs/latest").json()
            if partial["observation"]:
                break
            time.sleep(0.01)
        assert partial["observation"] == "A visible patch"
        assert partial["status"] == "running"
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-041"}).status_code == 409
        stop_url = f'/api/field-ops/runs/{first["id"]}/stop'
        assert client.post(stop_url, params={"demo_persona_id": "bob"}).status_code == 403
        assert client.post(stop_url).json()["status"] == "stopping"
        stopped = settled(client)
        assert stream.closed.wait(2)
        assert stopped["status"] == "stopped"
        assert stopped["observation"] == "A visible patch"
        assert stopped["usage"]["total_tokens"] == 330 and not stopped["usage"]["complete"]

        next_run = client.post("/api/field-ops/runs", json={"fixture_id": "F-041"})
        assert next_run.status_code == 202
        assert client.post(stop_url).json() == stopped
        assert client.get("/api/field-ops/runs/latest").json()["id"] == next_run.json()["id"]

    with TestClient(create_app(path)) as client:
        assert client.get("/api/field-ops/runs/latest").json()["status"] == "stopped"


def test_replay_reset_preserves_standalone_fixture_state_and_both_event_streams(tmp_path, monkeypatch):
    from tests.test_replay import WallClock, clock, command, wait_for_tick

    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    wall = WallClock()
    stream = HoldAfterDelta()
    path = tmp_path / "farm.sqlite3"
    with TestClient(create_app(path, monotonic=wall, vision_transport=held_proxy(stream))) as client:
        ready = clock(client)
        assert command(client, "start", ready).status_code == 200
        fixture = client.post("/api/field-ops/runs", json={"fixture_id": "F-041"})
        assert fixture.status_code == 202
        assert stream.sent.wait(3)
        wall.seconds = 1
        observed = wait_for_tick(client, 511)
        reset = command(client, "reset", observed).json()
        assert reset["state"] == "ready"
        assert reset["run_id"] != ready["run_id"]
        assert reset["context_epoch"] == ready["context_epoch"] + 1

        active = client.get("/api/field-ops/runs/latest").json()
        assert active["id"] == fixture.json()["id"]
        assert active["context"] == "standalone_fixture"
        assert active["status"] == "running"
        assert active["observation"] == "A visible patch"
        assert client.post(f'/api/field-ops/runs/{active["id"]}/stop').status_code == 200
        stopped = settled(client)
        assert stopped["status"] == "stopped" and stopped["observation"] == "A visible patch"
        assert clock(client) == reset

    with serve(create_app(path, monotonic=wall)) as port:
        events = replay(port, last_id=2)
        replay_activity = [event for event in events if event["kind"] != "field_ops.run"]
        fixture_activity = [event for event in events if event["kind"] == "field_ops.run"]
        assert [event["kind"] for event in replay_activity] == [
            "scenario.state_changed", "farm.observed", "scenario.state_changed", "scenario.state_changed",
        ]
        assert [event['entity_id'] for event in replay_activity] == [ready['run_id']] * 2 + [reset['run_id']] * 2
        assert replay_activity[-1]['payload']['replay']['restart_pending'] is True
        assert all(event["entity_id"] == stopped["id"] for event in fixture_activity)
        assert all(event["source_id"] == "field-ops-fixtures" and event["audience"] == "operator" for event in fixture_activity)
        assert all(event["payload"]["context"] == "standalone_fixture" and "replay" not in event["payload"] for event in fixture_activity)
        assert fixture_activity[-1]["payload"] == stopped
        assert replay(port, "bob", last_id=2) == replay_activity


@pytest.mark.parametrize("deadline", ["idle", "request", "root"])
def test_timeout_closes_the_stream_and_releases_the_run(tmp_path, monkeypatch, deadline):
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    boundaries = {
        "idle": PlatformLimits(inactivity_seconds=0.3),
        "request": PlatformLimits(inactivity_seconds=0.3, request_seconds=0.3),
        "root": PlatformLimits(root_seconds=0.3),
    }
    stream = HoldAfterDelta()
    with TestClient(create_app(tmp_path / "farm.sqlite3", vision_transport=held_proxy(stream),
                               platform_limits=boundaries[deadline])) as client:
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-041"}).status_code == 202


def test_vision_empty_items_do_not_renew_configured_inactivity(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")

    class EmptyItems(HoldAfterDelta):
        async def __aiter__(self):
            initial = {"type": "response.output_text.delta", "delta": "A visible patch", "sequence_number": 0,
                       "item_id": "msg_held", "content_index": 0, "output_index": 0, "logprobs": []}
            yield f"data: {json.dumps(initial)}\n\n".encode()
            for number in range(1, 8):
                await asyncio.sleep(0.12)
                event = {"type": "response.output_item.done", "output_index": number, "sequence_number": number,
                         "item": {"type": "message", "id": f"empty-{number}", "role": "assistant",
                                  "content": [], "status": "completed"}}
                yield f"data: {json.dumps(event)}\n\n".encode()

    stream = EmptyItems()
    limits = PlatformLimits(inactivity_seconds=0.35, request_seconds=4)
    with TestClient(create_app(tmp_path / "farm.sqlite3", vision_transport=held_proxy(stream),
                               platform_limits=limits)) as client:
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-041"}).status_code == 202
        run = settled(client)
        assert run["status"] == "timed_out" and run["observation"] == "A visible patch"
        assert stream.closed.wait(2)
        assert run["requests"][-1]["images"]
        run = settled(client)
        assert run["status"] == "timed_out"
        assert run["observation"] == "A visible patch"
        assert not run["usage"]["complete"]
        assert stream.closed.wait(2)
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-041"}).status_code == 202


def test_missing_image_fails_before_contacting_the_provider(tmp_path, monkeypatch):
    requests = []
    monkeypatch.setattr("backend.field_ops_media.FIXTURE_DIRECTORY", tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")
    with TestClient(create_app(tmp_path / "farm.sqlite3", vision_transport=httpx.MockTransport(requests.append))) as client:
        assert client.get("/api/field-ops/frames/F-017-RGB").status_code == 404
        assert client.post("/api/field-ops/runs", json={"fixture_id": "F-017"}).status_code == 202
        run = settled(client)
        assert run["status"] == "failed"
        assert run["problem"] == "Missing selected image: F-017-RGB"
        assert run["usage"]["requests"] == 0
        assert run["observation"] == ""
        assert requests == []
