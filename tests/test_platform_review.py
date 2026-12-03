import asyncio
import json
from datetime import UTC, datetime, timedelta
from threading import Event
from time import monotonic

import httpx
import pytest
from agents.mcp import MCPServerStreamableHttp
from fastapi.testclient import TestClient
from mcp.types import CallToolResult, TextContent

from backend import platform_ledger, platform_store
from backend.platform_config import PlatformLimits
from backend.replay_fixture import InverterGap, InverterWindow, ReplayFixture
from tests.test_case_queue import QUEUE, replay_to
from tests.test_field_ops import response_events
from tests.test_platform_diagnosis import (
    FIXTURE, answer_response, app_for, assessment, current_case, prepare_checkpoint, result_from, scope_proxy, settled,
    tool_response,
)
from tests.test_replay import WallClock, clock, command, wait_for_tick


def fleet_drop(blocks, *, gaps=()):
    return ReplayFixture(clouds=False, weather_gaps=(), inverter_gaps=gaps, inverter_windows=tuple(
        InverterWindow(asset_id=f"B{block:02}-I{index:02}", start_tick=520, end_tick=540, output_fraction=0.68)
        for block in blocks for index in range(1, 9)
    ))


@pytest.mark.parametrize(("blocks", "asset", "size", "expected_kw", "measured_kw", "shortfall"), [
    ((2,), "B02", 8, 1160, 790, 31),
    ((1, 2, 3, 4), "FARM-01", 32, 4640, 3160, 123),
])
def test_every_scoped_inverter_gets_an_archive_fit(tmp_path, monkeypatch, blocks, asset, size, expected_kw, measured_kw, shortfall):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return tool_response(1, "estimate_expected_output")
        if len(requests) == 2:
            return tool_response(2, "estimate_loss")
        return answer_response(3, assessment(result_from(requests[-1])["evidence_id"]))

    wall = WallClock()
    fixture = fleet_drop(blocks)
    prepare_checkpoint(tmp_path, wall, fixture, 527)
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        case = settled(client, current_case(client)["id"])
    assert case["asset_id"] == asset and case["stage"] == "decision_ready"
    assert "output_fraction" not in json.dumps(requests)
    fit, loss = [item["evidence"] for item in case["tasks"][0]["runtime_observed"]["tools"]]
    assert fit["ratings"] == {"inverters": size, "dc_kw": 312 * size, "ac_kw": 250 * size}
    assert len(fit["calibration_eligible_per_inverter"]) == size
    assert all(200 <= count <= 241 for count in fit["calibration_eligible_per_inverter"])
    assert fit["minutes"][-1]["expected_kw"] == pytest.approx(expected_kw, rel=0.08)
    assert fit["minutes"][-1]["actual_kw"] == pytest.approx(measured_kw, rel=0.08)
    assert loss["loss"]["eligible_minutes"] == 5
    assert loss["loss"]["estimated_shortfall_kwh"] == pytest.approx(shortfall, rel=0.15)


def test_block_fit_does_not_fill_a_missing_live_inverter(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    gap = InverterGap(asset_id="B02-I03", channel="ac_power", start_tick=527, end_tick=528, quality="missing")

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "estimate_expected_output")
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    fixture = fleet_drop((2,), gaps=(gap,))
    prepare_checkpoint(tmp_path, wall, fixture, 527)
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        block = next(case for case in client.get(QUEUE).json()["cases"] if case["asset_id"] == "B02")
        case = settled(client, block["id"])
    expected, = case["tasks"][0]["runtime_observed"]["tools"]
    assert expected["evidence"]["minutes"][-1] == {
        "tick": 527, "eligibility": "incomplete_scope",
        "inverter_eligibility": {"eligible": 7, "unavailable_or_unaligned_inputs": 1},
    }


@pytest.mark.parametrize("disjoint", [True, False], ids=["disjoint", "shared"])
def test_peer_comparison_uses_the_same_minutes_for_every_asset(tmp_path, monkeypatch, disjoint):
    scope_proxy(monkeypatch)
    peers = ("B02-I01", "B02-I02", "B02-I04")
    focal = InverterGap(asset_id="B02-I03", channel="ac_power", start_tick=512, end_tick=514, quality="missing")
    gaps = [focal]
    if disjoint:
        gaps.extend(InverterGap(asset_id=peer, channel="ac_power", start_tick=510, end_tick=512, quality="missing")
                    for peer in peers)

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "compare_peers")
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_gaps=gaps)
    wall = WallClock()
    prepare_checkpoint(tmp_path, wall, fixture, 513)
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        focal_case = next(case for case in client.get(QUEUE).json()["cases"] if case["asset_id"] == "B02-I03")
        case = settled(client, focal_case["id"])
    read, = case["tasks"][0]["runtime_observed"]["tools"]
    evidence = read["evidence"]
    assert [row["asset_id"] for row in evidence["assets"]] == ["B02-I03", *peers]
    assert [row["eligible_ticks"] for row in evidence["assets"]] == [
        [510, 511], *([[512, 513]] * 3 if disjoint else [[510, 511, 512, 513]] * 3),
    ]
    assert evidence["overlap_ticks"] == ([] if disjoint else [510, 511])
    assert evidence["status"] == ("inconclusive" if disjoint else "comparable")
    for row in evidence["assets"]:
        if disjoint:
            assert row["ac_per_unit_median"] is None
        else:
            assert row["ac_per_unit_median"] == pytest.approx(0.94, abs=0.035)

@pytest.mark.parametrize("expiry", ["request", "root"])
def test_late_terminal_from_cancellation_suppressing_transport_cannot_advance_case(tmp_path, monkeypatch, expiry):
    scope_proxy(monkeypatch)
    suppressed = Event()

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "check_data_quality")
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            suppressed.set()
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    limits = (PlatformLimits(inactivity_seconds=0.65, request_seconds=0.65, root_seconds=5)
              if expiry == "request" else PlatformLimits(inactivity_seconds=4, request_seconds=5, root_seconds=0.85))
    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        assert clock(client).get("diagnostic_hold_task_id") is None
    assert suppressed.is_set()
    diagnostic, decision = case["tasks"]
    assert diagnostic["last_outcome"]["code"] == "timeout"
    assert diagnostic["assignee_account"] is None
    assert diagnostic["runtime_observed"]["partial_output"] is None
    assert decision["state"] == "blocked"


def test_deadline_releases_hold_while_cancelled_transport_is_still_draining(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    suppressed = Event()
    release = Event()

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "check_data_quality")
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            suppressed.set()
            while not release.is_set():
                try:
                    await asyncio.sleep(0.02)
                except asyncio.CancelledError:
                    continue
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    limits = PlatformLimits(inactivity_seconds=0.5, request_seconds=0.5, root_seconds=5)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = current_case(client)
        try:
            assert suppressed.wait(3)
            final = settled(client, case["id"])
            assert final["tasks"][0]["last_outcome"]["code"] == "timeout"
            assert final["tasks"][0]["runtime_observed"]["partial_output"] is None
            assert clock(client).get("diagnostic_hold_task_id") is None
            wall.seconds += 1
            wait_for_tick(client, 515)
        finally:
            release.set()


class ProviderProgress(httpx.AsyncByteStream):
    def __init__(self, terminal, progress):
        self.terminal = terminal
        self.progress = progress
        self.sent = 0
        self.closed = Event()

    async def __aiter__(self):
        for index in range(8):
            await asyncio.sleep(0.075)
            self.sent += 1
            common = {"item_id": "progress", "output_index": 0, "delta": "Inspecting sample quality"}
            match self.progress:
                case "reasoning":
                    event = dict(common, type="response.reasoning_summary_text.delta", summary_index=0)
                case "text":
                    event = dict(common, type="response.output_text.delta", content_index=0, logprobs=[])
                case "tool":
                    event = dict(common, type="response.function_call_arguments.delta")
                case _:
                    event = {
                        "type": "response.output_item.done", "output_index": index,
                        "item": {"type": "message", "id": f"empty-{index}", "role": "assistant",
                                 "content": [], "status": "completed"},
                    }
            yield f"data: {json.dumps(dict(event, sequence_number=index))}\n\n".encode()
        yield self.terminal

    async def aclose(self):
        self.closed.set()


@pytest.mark.parametrize("progress", ["empty-items", "reasoning", "text", "tool"])
def test_inactivity_only_credits_useful_stream_progress(tmp_path, monkeypatch, progress):
    scope_proxy(monkeypatch)
    streams = []

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "check_data_quality")
        stream = ProviderProgress(answer_response(2, assessment(result_from(body)["evidence_id"])).content, progress)
        streams.append(stream)
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=stream)

    wall = WallClock()
    limits = PlatformLimits(inactivity_seconds=0.32, request_seconds=2, root_seconds=5)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        assert clock(client).get("diagnostic_hold_task_id") is None
    stream, = streams
    assert stream.closed.wait(2)
    diagnostic = case["tasks"][0]
    legitimate = progress != "empty-items"
    assert diagnostic["last_outcome"]["code"] == ("validated" if legitimate else "timeout")
    assert (stream.sent == 8) == legitimate
    if not legitimate:
        assert diagnostic["runtime_observed"]["partial_output"] is None
        assert case["tasks"][1]["state"] == "blocked"


def test_operator_weather_evidence_supersedes_active_snapshot_and_releases_clock(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    opening = Event()
    closed = Event()
    requests = []

    async def held_read(mcp, name, arguments):
        opening.set()
        try:
            await asyncio.sleep(10)
        finally:
            closed.set()

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", held_read)

    async def proxy(request):
        requests.append(request)
        return tool_response(1, "check_data_quality")

    wall = WallClock()
    fixture = fleet_drop((1, 2, 3, 4))
    prepare_checkpoint(tmp_path, wall, fixture, 527)
    with TestClient(app_for(tmp_path, wall, proxy, fixture=fixture)) as client:
        assert command(client, "resume", clock(client)).status_code == 200
        case = current_case(client)
        assert opening.wait(4)
        held = clock(client)
        assert held["diagnostic_hold_task_id"] == f"{case['id']}:diagnostic"
        wall.seconds += 20
        route = f"{QUEUE}/weather/{case['weather_episode_id']}/investigations"
        request = {"run_id": held["run_id"], "version": held["version"], "command_id": "operator-add-evidence"}
        assert client.post(route, json=request).status_code == 202
        assert closed.wait(2)
        detail = client.get(f"{QUEUE}/{case['id']}").json()
        assert detail["tasks"][0]["state"] == "cancelled"
        diagnostic, decision = detail["tasks"]
        assert diagnostic["last_outcome"]["code"] == "superseded"
        assert "evidence changed" in diagnostic["last_outcome"]["detail"]
        assert diagnostic["runtime_observed"]["tools"][0]["status"] == "cancelled"
        assert diagnostic["runtime_observed"]["tools"][0]["code"] == "superseded"
        assert decision["state"] == "blocked"
        assert client.post(route, json=request).json()["revision"] == detail["revision"]
        assert clock(client).get("diagnostic_hold_task_id") is None
        assert clock(client)["tick"] == 527
        wall.seconds += 1
        wait_for_tick(client, 528)
    assert len(requests) == 1


@pytest.mark.parametrize(("cap_field", "reason"), [("case_microusd", "case_limit"), ("workspace_microusd", "workspace_limit")])
def test_reservation_refuses_when_output_and_counting_margin_do_not_fit(tmp_path, monkeypatch, cap_field, reason):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(request)
        return tool_response(1, "check_data_quality")

    wall = WallClock()
    limits = PlatformLimits(**{cap_field: 430_000})
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
    assert not requests
    assert case["tasks"][0]["last_outcome"]["code"] == reason
    assert case["tasks"][0]["runtime_observed"]["requests"] == []
    assert case["tasks"][1]["state"] == "blocked"


def with_usage(reply, usage):
    event = json.loads(reply.content.split(b"data: ")[-1])
    event["response"]["usage"] = usage
    return httpx.Response(200, headers={"content-type": "text/event-stream"},
                          content=f"data: {json.dumps(event)}\n\n")


@pytest.mark.parametrize("cap", [550_000, 5_000_000])
def test_known_over_reserve_debit_blocks_valid_answer_and_future_spend(tmp_path, monkeypatch, cap):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        request_data = json.loads(request.content)
        requests.append(request_data)
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        done = answer_response(2, assessment(result_from(request_data)["evidence_id"]))
        return with_usage(done, {
            "input_tokens": 5_000, "output_tokens": 5_925, "total_tokens": 10_925,
            "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 5_500},
        })

    wall = WallClock()
    limits = PlatformLimits(case_microusd=cap, workspace_microusd=cap)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        task = case["tasks"][0]
        receipt = task["runtime_observed"]["requests"][-1]
        assert receipt["accounted_microusd"] == 608_250
        assert receipt["accounted_microusd"] > receipt["reserved_microusd"]
        assert task["runtime_observed"]["accounted_microusd"] == 614_700
        assert task["last_outcome"]["code"] == "usage_over_reserve"
        assert task["runtime_observed"]["partial_output"] is None
        assert case["tasks"][1]["state"] == "blocked"
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        replayed = settled(client, current_case(client)["id"])
        assert replayed["tasks"][0]["last_outcome"]["code"] == "usage_over_reserve"
        assert len(requests) == 2


def test_terminal_with_unknown_usage_retains_the_full_reservation(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)

    async def proxy(request):
        body = json.loads(request.content)
        if not any(item.get("type") == "function_call_output" for item in body["input"]):
            return tool_response(1, "check_data_quality")
        return with_usage(answer_response(2, assessment(result_from(body)["evidence_id"])), None)

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
    observed = case["tasks"][0]["runtime_observed"]
    charge = observed["requests"][-1]
    assert charge["usage"] is None
    assert charge["accounted_microusd"] == charge["reserved_microusd"] == observed["unconfirmed_microusd"]
    assert observed["unconfirmed_microusd"] > 0
    assert case["stage"] == "decision_ready"


async def valid_diagnosis(request):
    body = json.loads(request.content)
    if not any(item.get("type") == "function_call_output" for item in body["input"]):
        return tool_response(1, "check_data_quality")
    return answer_response(2, assessment(result_from(body)["evidence_id"]))


def two_distinct_episodes():
    second = InverterWindow(asset_id="B02-I05", start_tick=523, end_tick=540, output_fraction=0.65)
    return FIXTURE.model_copy(update={"inverter_windows": (*FIXTURE.inverter_windows, second)})


@pytest.mark.parametrize(("limit", "cap", "detail"), [
    ("case_starts", 1, "execution"), ("case_turns", 2, "execution"), ("case_tools", 1, "tool-attempt"),
])
def test_repeated_resets_keep_same_episode_allowances_without_merging_other_cases(tmp_path, monkeypatch, limit, cap, detail):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(request)
        return await valid_diagnosis(request)

    wall = WallClock()
    limits = PlatformLimits(**{limit: cap})
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits, fixture=two_distinct_episodes())) as client:
        replay_to(client, wall, 514)
        first = settled(client, current_case(client)["id"])
        assert first["tasks"][0]["last_outcome"]["code"] == "validated"
        if limit == "case_tools":
            assert json.loads(requests[-1].content)["tool_choice"] == "none"
        ids = {first["id"]}
        for _ in range(3):
            assert command(client, "reset", clock(client)).status_code == 200
            replay_to(client, wall, 514)
            last = settled(client, current_case(client)["id"])
            assert last["id"] not in ids and last["run_id"] != first["run_id"]
            assert last["budget_id"] == first["budget_id"]
            assert last["tasks"][0]["last_outcome"]["code"] == "case_limit"
            assert detail in last["tasks"][0]["last_outcome"]["detail"]
            assert last["tasks"][0]["runtime_observed"] is None
            assert client.get(f"{QUEUE}/{first['id']}").status_code == 404
            ids.add(last["id"])
        assert len(requests) == 2
        replay_to(client, wall, 525)
        other = next(case for case in client.get(QUEUE).json()["cases"] if case["asset_id"] == "B02-I05")
        result = settled(client, other["id"])
        assert result["budget_id"] != first["budget_id"]
        assert result["tasks"][0]["last_outcome"]["code"] == "validated"
        assert len(requests) == 4


def test_provider_breach_blocks_workspace_until_utc_rollover_and_remains_on_original_case(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []
    account_time = datetime(2026, 12, 2, 23, 59, 59, tzinfo=UTC)

    class BillingClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return account_time.astimezone(tz) if tz else account_time.replace(tzinfo=None)

    monkeypatch.setattr(platform_ledger, "datetime", BillingClock)
    monkeypatch.setattr(platform_store, "datetime", BillingClock)

    async def proxy(request):
        requests.append(request)
        reply = await valid_diagnosis(request)
        if len(requests) == 2:
            return with_usage(reply, {
                "input_tokens": 5_000, "output_tokens": 5_925, "total_tokens": 10_925,
                "input_tokens_details": {"cached_tokens": 0}, "output_tokens_details": {"reasoning_tokens": 5_500},
            })
        return reply

    def case_at(client, asset):
        case = next(item for item in client.get(QUEUE).json()["cases"] if item["asset_id"] == asset)
        return settled(client, case["id"])

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy, fixture=two_distinct_episodes())) as client:
        replay_to(client, wall, 514)
        first = case_at(client, "B02-I03")
        assert first["tasks"][0]["last_outcome"]["code"] == "usage_over_reserve"
        replay_to(client, wall, 525)
        second = case_at(client, "B02-I05")
        assert second["tasks"][0]["last_outcome"]["code"] == "usage_over_reserve"
        assert "workspace" in second["tasks"][0]["last_outcome"]["detail"]
        assert len(requests) == 2

        account_time += timedelta(seconds=2)
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        replayed = case_at(client, "B02-I03")
        assert replayed["tasks"][0]["last_outcome"]["code"] == "usage_over_reserve"
        assert "Case AI" in replayed["tasks"][0]["last_outcome"]["detail"]
        replay_to(client, wall, 525)
        other = case_at(client, "B02-I05")
        assert other["tasks"][0]["last_outcome"]["code"] == "validated"
        assert len(requests) == 4


@pytest.mark.parametrize(("limit", "code"), [("case_tools", "case_limit"), ("root_tools", "tool_limit")])
def test_zero_tool_budget_blocks_before_any_provider_request(tmp_path, monkeypatch, limit, code):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        requests.append(request)
        return tool_response(1, "check_data_quality")

    wall = WallClock()
    limits = PlatformLimits(**{limit: 0})
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        for _ in range(3):
            replay_to(client, wall, 514)
            case = settled(client, current_case(client)["id"])
            assert case["tasks"][0]["last_outcome"]["code"] == code
            assert case["tasks"][0]["runtime_observed"] is None
            assert case["tasks"][1]["state"] == "blocked"
            assert command(client, "reset", clock(client)).status_code == 200
    assert not requests


def test_failure_breaker_survives_reset_but_a_validated_step_resets_the_streak(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    provider = {"successful": False}
    requests = []

    async def proxy(request):
        requests.append(request)
        if provider["successful"]:
            return await valid_diagnosis(request)
        return httpx.Response(503)

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        for code, successful, count in (
            ("provider_error", False, 1), ("validated", True, 3), ("provider_error", False, 4),
            ("provider_error", False, 5), ("failure_breaker", False, 5),
        ):
            provider["successful"] = successful
            replay_to(client, wall, 514)
            case = settled(client, current_case(client)["id"])
            assert case["tasks"][0]["last_outcome"]["code"] == code
            assert len(requests) == count
            assert command(client, "reset", clock(client)).status_code == 200


def tool_batch(*operations):
    return response_events(1, [{
        "type": "function_call", "id": f"batch-tool-{index}", "call_id": f"batch-call-{index}",
        "name": operation, "arguments": "{}", "status": "completed",
    } for index, operation in enumerate(operations)])


@pytest.mark.parametrize(("tool_cap", "root_cap", "reason"), [
    (3, 24, "out_of_scope"), (2, 24, "case_limit"), (3, 2, "tool_limit"),
])
def test_mixed_tool_batch_audits_attempts_before_executing_reads(tmp_path, monkeypatch, tool_cap, root_cap, reason):
    scope_proxy(monkeypatch)
    requests = []
    actual_reads = []
    operations = ("check_data_quality", "read_simulator_config", "dispatch_cleaning")

    async def read(mcp, name, arguments):
        actual_reads.append(name)

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", read)

    async def proxy(request):
        requests.append(request)
        overflow = ("check_data_quality",) * 6 if min(tool_cap, root_cap) == 2 else ()
        return tool_batch(*operations, *overflow)

    wall = WallClock()
    limits = PlatformLimits(case_tools=tool_cap, root_tools=root_cap)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        task = case["tasks"][0]
        attempts = task["runtime_observed"]["tools"]
        assert len(attempts) == min(tool_cap, root_cap)
        assert [item["operation"] for item in attempts] == list(operations[:len(attempts)])
        assert [item["status"] for item in attempts] == ["cancelled", *(["refused"] * (len(attempts) - 1))]
        assert all(item["code"] == "out_of_scope" for item in attempts[1:])
        assert task["last_outcome"]["code"] == reason
        assert case["tasks"][1]["state"] == "blocked"
        assert not actual_reads and len(requests) == 1
        if tool_cap <= root_cap:
            assert command(client, "reset", clock(client)).status_code == 200
            replay_to(client, wall, 514)
            replayed = settled(client, current_case(client)["id"])
            assert replayed["tasks"][0]["last_outcome"]["code"] == "case_limit"
            assert len(requests) == 1


def test_authorized_batch_executes_each_scoped_read_once(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    operations = ["check_data_quality", "get_farm_context", "compare_peers"]

    async def proxy(request):
        body = json.loads(request.content)
        results = [json.loads(item["output"]) for item in body["input"] if item.get("type") == "function_call_output"]
        if not results:
            return tool_batch(*operations)
        assert len(results) == 3 and all(item["status"] == "ok" for item in results)
        return answer_response(2, assessment(results[0]["evidence_id"]))

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
    assert case["stage"] == "decision_ready"
    attempts = case["tasks"][0]["runtime_observed"]["tools"]
    assert [item["operation"] for item in attempts] == operations
    assert all(item["status"] == "ok" for item in attempts)


@pytest.mark.parametrize("delay", [0.07, 0.42], ids=["within-original-deadline", "after-original-deadline"])
def test_transient_mcp_retry_shares_the_original_read_deadline(tmp_path, monkeypatch, delay):
    scope_proxy(monkeypatch)
    reads = []
    requests = []
    retry_returned = Event()
    cancellation_suppressed = Event()

    async def controlled_read(mcp, name, arguments):
        reads.append(name)
        if len(reads) == 1:
            await asyncio.sleep(delay)
            raise httpx.ConnectError("Controlled transient error")
        finish_at = monotonic() + delay
        while monotonic() < finish_at:
            try:
                await asyncio.sleep(max(0, finish_at - monotonic()))
            except asyncio.CancelledError:
                cancellation_suppressed.set()
        retry_returned.set()
        return CallToolResult(content=[TextContent(type="text", text='{"status":"ok","data":{"sample_kw":123}}')])

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", controlled_read)

    async def proxy(request):
        requests.append(request)
        return await valid_diagnosis(request)

    wall = WallClock()
    limits = PlatformLimits(inactivity_seconds=0.62, request_seconds=0.62, root_seconds=4)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        opened = current_case(client)
        settled(client, opened["id"])
        assert retry_returned.wait(2)
        assert clock(client).get("diagnostic_hold_task_id") is None
        case = client.get(f"{QUEUE}/{opened['id']}").json()
        task, decision = case["tasks"]
        first, retry = task["runtime_observed"]["tools"]
        assert reads == ["check_data_quality", "check_data_quality"]
        assert (first["status"], first["code"]) == ("failed", "transient_read")
        if delay > 0.3:
            assert task["last_outcome"]["code"] == "timeout"
            assert cancellation_suppressed.is_set()
            assert (retry["status"], retry["code"]) == ("cancelled", "timeout")
            assert retry["evidence_id"] is None and retry["evidence"] is None
            assert task["assignee_account"] is None and decision["state"] == "blocked"
            assert len(requests) == 1
            wall.seconds += 1
            wait_for_tick(client, 515)
        else:
            assert retry["status"] == "ok" and retry["evidence"] == {"sample_kw": 123}
            assert task["last_outcome"]["code"] == "validated" and decision["state"] == "ready"
            assert len(requests) == 2


@pytest.mark.parametrize(("terminal_status", "reason"), [("incomplete", "output_limit"), ("failed", "provider_error")])
@pytest.mark.parametrize("batch_size", [3, 5], ids=["at-cap", "oversized"])
def test_unsuccessful_terminal_audits_calls_and_exhausts_case_tools(tmp_path, monkeypatch, terminal_status, reason, batch_size):
    scope_proxy(monkeypatch)
    actual_reads = []
    requests = []
    operations = ("check_data_quality", "get_farm_context", "compare_peers", "estimate_loss", "reconcile_meter")

    async def read(mcp, name, arguments):
        actual_reads.append(name)

    monkeypatch.setattr(MCPServerStreamableHttp, "call_tool", read)

    async def proxy(request):
        requests.append(request)
        reply = tool_batch(*operations[:batch_size])
        event = json.loads(reply.content.split(b"data: ")[-1])
        event["type"] = f"response.{terminal_status}"
        response = event["response"]
        response["status"] = terminal_status
        if terminal_status == "incomplete":
            response["incomplete_details"] = {"reason": "max_output_tokens"}
        else:
            response["error"] = {"code": "server_error", "message": "Controlled provider failure"}
            response["usage"] = None
        response["output"].append({
            "type": "message", "id": "partial-test", "role": "assistant", "status": "incomplete",
            "content": [{"type": "output_text", "text": "Unvalidated partial output.", "annotations": []}],
        })
        return httpx.Response(200, headers={"content-type": "text/event-stream"},
                              content=f"data: {json.dumps(event)}\n\n")

    wall = WallClock()
    limits = PlatformLimits(case_tools=3)
    with TestClient(app_for(tmp_path, wall, proxy, limits=limits)) as client:
        replay_to(client, wall, 514)
        case = settled(client, current_case(client)["id"])
        task, decision = case["tasks"]
        assert task["last_outcome"]["code"] == reason
        assert task["assignee_account"] is None and decision["state"] == "blocked"
        observed = task["runtime_observed"]
        assert observed["partial_output"] == "Unvalidated partial output."
        assert [item["operation"] for item in observed["tools"]] == list(operations[:3])
        assert all((item["status"], item["code"]) == ("cancelled", reason) and item["evidence"] is None
                   for item in observed["tools"])
        receipt, = observed["requests"]
        assert receipt["response_status"] == terminal_status
        if terminal_status == "incomplete":
            assert receipt["usage"]["total_tokens"] == 330
            assert receipt["accounted_microusd"] == 6_450 and observed["unconfirmed_microusd"] == 0
        else:
            assert receipt["usage"] is None
            assert receipt["accounted_microusd"] == receipt["reserved_microusd"] == observed["unconfirmed_microusd"]
        assert clock(client).get("diagnostic_hold_task_id") is None
        assert command(client, "reset", clock(client)).status_code == 200
        replay_to(client, wall, 514)
        replayed = settled(client, current_case(client)["id"])
        assert replayed["budget_id"] == case["budget_id"]
        assert replayed["tasks"][0]["last_outcome"]["code"] == "case_limit"
        assert replayed["tasks"][0]["runtime_observed"] is None
        assert len(requests) == 1 and not actual_reads
