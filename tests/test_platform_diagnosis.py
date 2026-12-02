import json
import asyncio
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from agents.mcp import MCPServerStreamableHttp
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.platform_config import PlatformLimits
from backend.platform_model import OPTIONAL_PREFIX, input_ceiling
from backend.replay_fixture import InverterGap, InverterWindow, IrradianceReference, ReplayFixture
from tests.test_case_queue import QUEUE, replay_to
from tests.test_events import replay, serve
from tests.test_field_ops import response_events
from tests.test_replay import WallClock, clock, command, wait_for_tick

FIXTURE = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=(
    InverterWindow(asset_id="B02-I03", start_tick=512, end_tick=543, output_fraction=0.65),
))
GAP_FIXTURE = ReplayFixture(clouds=False, weather_gaps=(), inverter_gaps=(
    InverterGap(asset_id="B02-I03", channel="ac_power", start_tick=512, end_tick=543, quality="missing"),
))


def scope_proxy(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-proxy-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:8317/v1")


def settled(client, case_id):
    end = monotonic() + 8
    while monotonic() < end:
        case = client.get(f"{QUEUE}/{case_id}").json()
        if case["tasks"][0]["state"] in ("done", "blocked", "cancelled"):
            return case
        sleep(0.025)
    raise AssertionError(f"Platform did not settle: {case['tasks']}")


def tool_response(number, name, arguments="{}"):
    return response_events(number, [{
        "type": "function_call", "id": f"fc_test_{number}", "call_id": f"call_test_{number}",
        "name": name, "arguments": arguments, "status": "completed",
    }])


def assessment(evidence_id):
    return {
        "disposition": "inconclusive",
        "findings": "A localized underproduction signal needs a comparison at an instrumented input.",
        "hypotheses": [
            {"cause": "DC-side production deficit", "state": "proposed", "evidence_for": [evidence_id],
             "evidence_against": [], "uncertainty": "Aggregate readings cannot distinguish causes.",
             "next_discriminating_test": "Compare the affected input current with matched inputs."},
            {"cause": "Telemetry defect", "state": "inconclusive", "evidence_for": [],
             "evidence_against": [evidence_id], "uncertainty": "An independent reading is needed.",
             "next_discriminating_test": "Check independent export metering and channel timestamps."},
        ],
    }


def answer_response(number, answer):
    return response_events(number, [{
        "type": "message", "id": f"msg_test_{number}", "role": "assistant", "status": "completed",
        "content": [{"type": "output_text", "text": json.dumps(answer), "annotations": [], "logprobs": []}],
    }])


def result_from(body):
    return json.loads(next(item["output"] for item in reversed(body["input"])
                           if item.get("type") == "function_call_output"))


def current_case(client):
    first, = client.get(QUEUE).json()["cases"]
    return first


def app_for(tmp_path, wall, proxy, *, limits=None, fixture=FIXTURE):
    return create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                      platform_transport=httpx.MockTransport(proxy), platform_limits=limits)


def prepare_checkpoint(tmp_path, wall, fixture, tick):
    # Prepare the exact public measurement window with dispatch disabled. The
    # live clock correctly yields at the first actionable detector event.
    with TestClient(create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture,
                               platform_enabled=False)) as client:
        assert command(client, "pause", replay_to(client, wall, tick)).status_code == 200


def test_detector_dispatches_platform_directly_and_one_validated_assessment_schedules_manager(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        tool_result, = [item for item in body["input"] if item.get("type") == "function_call_output"]
        evidence = json.loads(tool_result["output"])
        assert evidence["status"] == "ok"
        return answer_response(2, assessment(evidence["evidence_id"]))

    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
        platform_transport=httpx.MockTransport(proxy),
    )) as client:
        replay_to(client, wall, 513)
        assert not requests
        replay_to(client, wall, 514)
        opened, = client.get(QUEUE).json()["cases"]
        case = settled(client, opened["id"])
        assert case["stage"] == "decision_ready", case["tasks"][0]["last_outcome"]
        diagnostic, decision = case["tasks"]
        assert (diagnostic["recipient"], diagnostic["state"]) == ("platform_engineer", "done")
        assert (decision["recipient"], decision["state"]) == ("farm_manager", "ready")
        assert decision["dependency_ids"] == [diagnostic["id"]]
        assert diagnostic["assignee_account"]["disposition"] == "inconclusive"
        assert len([item for item in case["hypotheses"] if item["author_id"] == "platform_engineer"]) == 2
        observed = diagnostic["runtime_observed"]
        assert len(observed["requests"]) == 2
        assert observed["requests"][0]["usage"]["input_tokens"] == 310
        assert observed["tools"][0]["operation"] == "check_data_quality"
        assert len(requests[0]["tools"]) == 8
        assert all(body["service_tier"] == "fast" and body["reasoning"]["effort"] == "high" for body in requests)
        assert "Platform Engineer" in requests[0]["instructions"]
        for secret in ("output_fraction", "inverter_windows", "ground_truth", "transmission"):
            assert secret not in json.dumps(requests)
        replay_to(client, wall, 518)
        assert len(client.get(f"{QUEUE}/{case['id']}").json()["tasks"]) == 2
        assert len(requests) == 2


def test_meter_tool_preserves_measured_export_and_31_of_32_coverage(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return tool_response(1, "reconcile_meter")
        result = result_from(requests[-1])
        by_tick = {row["tick"]: row for row in result["data"]["minutes"]}
        assert by_tick[511]["covered_inverters"] == 32
        assert by_tick[511]["measured_export_kw"] == pytest.approx(4146.97, abs=15)
        assert by_tick[512]["covered_inverters"] == 31
        latest = by_tick[513]
        assert latest["total_inverters"] == 32
        assert latest["missing_inverter_ids"] == ["B02-I03"]
        assert latest["state"] == "incomplete"
        assert latest["measured_export_kw"] == pytest.approx(4183.4, abs=0.1)
        assert latest["expected_export_kw"] is latest["residual_fraction"] is None
        return answer_response(2, assessment(result["evidence_id"]))

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy, fixture=GAP_FIXTURE)) as client:
        replay_to(client, wall, 513)
        case = settled(client, current_case(client)["id"])
        assert case["stage"] == "decision_ready", case["tasks"][0]["last_outcome"]
        assert any(hold["released_at"] is None for hold in case["holds"])
        assert "Coverage screening" in requests[0]["instructions"]


def test_reference_read_uses_independent_ghi_when_east_poa_is_low(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    fixture = ReplayFixture(
        clouds=False, weather_gaps=(), poa_east=IrradianceReference(bias=-0.30, noise=0),
        poa_west=IrradianceReference(noise=0),
    )
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return tool_response(1, "reconcile_irradiance")
        result = result_from(requests[-1])
        latest = result["data"]["minutes"][-1]
        assert latest["POA_East_W_m2"] < 340
        assert latest["GHI_projected_POA_W_m2"] > 420
        assert latest["east_reference"] == latest["west_reference"] == "poa_west"
        return answer_response(2, assessment(result["evidence_id"]))

    wall = WallClock()
    prepare_checkpoint(tmp_path, wall, fixture, 519)
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        case = settled(client, current_case(client)["id"])
        assert case["stage"] == "decision_ready", case["tasks"][0]["last_outcome"]
        assert case["category"] == "reference"


def test_context_guard_accounts_for_current_tool_result_before_second_provider_request(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        return tool_response(1, "check_data_quality")

    wall = WallClock()
    limits = PlatformLimits(input_target=9_000)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        diagnostic, dependent = case["tasks"]
        assert len(requests) == 1
        assert diagnostic["last_outcome"]["code"] == "context_limit"
        assert diagnostic["runtime_observed"]["tools"][0]["status"] == "ok"
        assert dependent["state"] == "blocked"
        assert clock(client).get("diagnostic_hold_task_id") is None


def test_context_guard_trims_earlier_observations_before_protected_checkpoint(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        return answer_response(1, {"invalid": True})

    wall = WallClock()
    limits = PlatformLimits(context_window=15_900, input_target=30_000, root_turns=1)
    prepare_checkpoint(tmp_path, wall, FIXTURE, 520)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        diagnostic = settled(client, current_case(client)["id"])["tasks"][0]
    assert len(requests) == 1
    content = json.dumps(requests[0]["input"])
    assert OPTIONAL_PREFIX.strip() not in content
    assert "committed_tick" in content and "520:B02-I03:loss:" in content
    assert "512:B02-I03:loss:" not in content
    assert requests[0]["text"]["format"]["schema"]
    assert diagnostic["runtime_observed"]["requests"][0]["input_budget"] == 10_652


def test_serialized_input_accounting_charges_images_without_counting_base64_as_words():
    original = {"instructions": "Measure.", "tools": [{"name": "observe"}], "text": {"format": {"type": "json_schema"}}}
    count, image_count = input_ceiling(original)
    larger, photos = input_ceiling({**original, "input": [{
        "type": "function_call_output", "output": [
            {"type": "input_text", "text": "Observations"},
            {"type": "input_image", "image_url": "data:image/png;base64," + "A" * 100_000},
        ],
    }]})
    assert image_count == 0 and photos == 1
    assert count + 24_000 < larger < count + 25_000


def test_evidence_correction_preserves_original_tool_results(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        if len(requests) == 2:
            return answer_response(2, assessment("another-case:read:1"))
        assert result_from(requests[-1]) == result_from(requests[-2])
        assert "Correct the assessment once" in json.dumps(requests[-1]["input"])
        return answer_response(3, assessment(result_from(requests[-1])["evidence_id"]))

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        assert case["stage"] == "decision_ready", case["tasks"][0]["last_outcome"]
        assert len(case["tasks"][0]["runtime_observed"]["tools"]) == 1
        assert len(requests) == 3


def test_one_transient_mcp_retry_is_counted_and_cannot_renew_on_a_second_read(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    call_tool = MCPServerStreamableHttp.call_tool
    tool_attempts = []
    requests = []

    async def flaky_transport(mcp, name, arguments):
        tool_attempts.append(name)
        if len(tool_attempts) in (1, 3):
            raise httpx.ConnectError("Controlled transport interruption")
        return await call_tool(mcp, name, arguments)

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", flaky_transport)

    async def proxy(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        if len(requests) == 2:
            assert result_from(requests[-1])["status"] == "ok"
            return tool_response(2, "compare_peers")
        assert result_from(requests[-1])["code"] == "transient_read"
        return answer_response(3, assessment(result_from(requests[-2])["evidence_id"]))

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        assert case["stage"] == "decision_ready", case["tasks"][0]["last_outcome"]
        attempts = case["tasks"][0]["runtime_observed"]["tools"]
        assert [item["status"] for item in attempts] == ["failed", "ok", "failed"]
        assert tool_attempts == ["check_data_quality", "check_data_quality", "compare_peers"]


@pytest.mark.parametrize(("limits", "reason"), [
    (PlatformLimits(root_turns=1), "root_limit"),
    (PlatformLimits(case_turns=1), "case_limit"),
    (PlatformLimits(), "invalid_output"),
])
def test_correction_reuses_original_turns_and_never_validates_malformed_output(tmp_path, monkeypatch, limits, reason):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        return answer_response(len(requests), {"unvalidated_fragment": "I found a potential anomaly."})

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        diagnostic, dependent = case["tasks"]
        assert diagnostic["last_outcome"]["code"] == reason
        assert diagnostic["assignee_account"] is None
        assert "unvalidated_fragment" in diagnostic["runtime_observed"]["partial_output"]
        assert len(requests) == (2 if reason == "invalid_output" else 1)
        assert dependent["state"] == "blocked" and dependent["wait_condition"]
        assert all(hypothesis["author_id"] == "detector" for hypothesis in case["hypotheses"])
        assert clock(client).get("diagnostic_hold_task_id") is None


@pytest.mark.parametrize(("operation", "bounds", "reason", "request_count", "tool_count"), [
    ("check_data_quality", PlatformLimits(), "repeat_limit", 3, 3),
    ("check_data_quality", PlatformLimits(root_tools=1), "tool_limit", 2, 1),
    ("check_data_quality", PlatformLimits(case_tools=1), "case_limit", 2, 1),
    ("read_simulator_config", PlatformLimits(), "out_of_scope", 1, 1),
])
def test_tool_repeat_limits_and_scope_refusal_have_persisted_receipts(
    tmp_path, monkeypatch, operation, bounds, reason, request_count, tool_count,
):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        return tool_response(len(requests), operation)

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy, limits=bounds)) as client:
        replay_to(client, wall, 514)
        diagnostic = settled(client, current_case(client)["id"])["tasks"][0]
        observed = diagnostic["runtime_observed"]
        assert diagnostic["last_outcome"]["code"] == reason
        assert len(requests) == len(observed["requests"]) == request_count
        assert len(observed["tools"]) == tool_count
        if reason == "out_of_scope":
            assert observed["tools"][0]["status"] == "refused"
            assert observed["tools"][0]["evidence"] is None


class StalledResponse(httpx.AsyncByteStream):
    def __init__(self, delta="An incomplete analysis."):
        self.delta = delta
        self.writing = Event()
        self.closed = Event()

    async def __aiter__(self):
        response = {
            "type": "response.output_text.delta", "delta": self.delta, "sequence_number": 0,
            "item_id": "stalled-msg", "output_index": 0, "content_index": 0, "logprobs": [],
        }
        yield f"data: {json.dumps(response)}\n\n".encode()
        self.writing.set()
        await asyncio.Event().wait()

    async def aclose(self):
        self.closed.set()


def test_output_bound_cancels_provider_and_retains_unvalidated_prefix(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    stream = StalledResponse(delta="A" * 15_001)

    async def proxy(request):
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        result = settled(client, current_case(client)["id"])
        task = result["tasks"][0]
        assert task["last_outcome"]["code"] == "output_limit"
        assert len(task["runtime_observed"]["partial_output"]) == 15_000
        assert task["assignee_account"] is None
        assert stream.closed.wait(2)
        assert clock(client).get("diagnostic_hold_task_id") is None


def test_case_activity_replays_for_permitted_personas_and_disappears_after_reset(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "check_data_quality")
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    with serve(app_for(tmp_path, wall, proxy)) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        replay_to(client, wall, 514)
        detail = settled(client, current_case(client)["id"])
        for persona in ("alice", "bob"):
            events = [event for event in replay(port, persona=persona) if event["kind"] == "case.diagnostic_activity"]
            assert len(events) >= 3
            assert all(event["payload"]["case_id"] == detail["id"] and event["audience"] == "workspace" for event in events)
        assert command(client, "reset", clock(client)).status_code == 200
        assert not any(event["kind"].startswith("case.") for event in replay(port))


@pytest.mark.parametrize("action", ["timeout", "root-timeout", "stop", "reset"])
def test_inference_barrier_discards_held_time_and_preserves_terminal_fencing(tmp_path, monkeypatch, action):
    scope_proxy(monkeypatch)
    stream = StalledResponse()
    attempts = []

    async def proxy(request):
        attempts.append(request)
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)

    wall = WallClock()
    inactivity = 0.8 if action == "timeout" else 5
    # The cap fits one reservation but never two unknown charges on the same UTC day.
    hard_root = 0.8 if action == "root-timeout" else 300
    limits = PlatformLimits(inactivity_seconds=inactivity, request_seconds=10, workspace_microusd=600_000, root_seconds=hard_root)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        current = replay_to(client, wall, 514)
        case = current_case(client)
        assert stream.writing.wait(5)
        assert clock(client)["diagnostic_hold_task_id"] == f"{case['id']}:diagnostic"
        wall.seconds += 90
        sleep(0.15)
        assert clock(client)["tick"] == 514
        if action == "stop":
            paused = command(client, "pause", clock(client)).json()
            assert paused["state"] == "paused"
            result = client.post(f"{QUEUE}/{case['id']}/diagnostic/stop", params={"demo_persona_id": "bob"}, json={
                "run_id": current["run_id"], "task_id": f"{case['id']}:diagnostic",
            })
            assert result.status_code == 200
            assert clock(client)["state"] == "paused"
        elif action == "reset":
            reset = command(client, "reset", clock(client)).json()
            assert reset["run_id"] != current["run_id"]
            assert reset["tick"] == 510 and reset["state"] == "ready"
            assert stream.closed.wait(2)
            assert client.get(f"{QUEUE}/{case['id']}").status_code == 404
            assert client.get(QUEUE).json()["cases"] == []
            replay_to(client, wall, 514)
            retry = settled(client, current_case(client)["id"])
            assert retry["tasks"][0]["last_outcome"]["code"] == "workspace_limit"
            assert len(attempts) == 1
            return
        final = settled(client, case["id"])
        task = final["tasks"][0]
        assert task["last_outcome"]["code"] == ("stopped" if action == "stop" else "timeout")
        assert task["runtime_observed"]["partial_output"] == "An incomplete analysis."
        assert task["runtime_observed"]["unconfirmed_microusd"] > 0
        assert final["tasks"][1]["state"] == "blocked"
        assert stream.closed.wait(2)
        assert clock(client).get("diagnostic_hold_task_id") is None
        assert clock(client)["tick"] == 514
        if action == "stop":
            assert command(client, "resume", clock(client)).status_code == 200
        wall.seconds += 1
        wait_for_tick(client, 515)


def test_standalone_vision_spend_survives_reset_and_shares_workspace_cap_without_clock_hold(tmp_path, monkeypatch):
    from tests.test_field_ops import held_proxy, settled as settled_vision

    scope_proxy(monkeypatch)
    diagnostic_requests = []
    wall = WallClock()
    with TestClient(create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
        vision_transport=held_proxy(), platform_transport=httpx.MockTransport(diagnostic_requests.append),
        platform_limits=PlatformLimits(workspace_microusd=470_000),
    )) as client:
        replay_to(client, wall, 511)
        run = client.post("/api/field-ops/runs", json={"fixture_id": "F-017"}).json()
        assert run["status"] == "running"
        replay_to(client, wall, 513)
        assert clock(client).get("diagnostic_hold_task_id") is None
        result = client.post(f"/api/field-ops/runs/{run['id']}/stop")
        assert result.status_code == 200
        vision = settled_vision(client)
        assert any(receipt["input_tokens"] is None for receipt in vision["requests"])
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        assert case["tasks"][0]["last_outcome"]["code"] == "workspace_limit"
        assert not diagnostic_requests
