import json
from datetime import datetime, timedelta
from time import monotonic

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend import operations_runtime, operations_tasks, peer_runtime, platform_model, platform_runtime
from backend.platform_config import PlatformLimits
from backend.replay_fixture import ReplayFixture
from tests.test_case_queue import QUEUE, replay_to
from tests.test_field_ops import response_events
from tests.test_inspection_jobs import eventually
from tests.test_operations import answer, send, transcript
from tests.test_peer_consultation import consult, finding
from tests.test_platform_diagnosis import (
    answer_response, app_for, assessment, current_case, result_from, scope_proxy, settled, tool_response,
)
from tests.test_replay import WallClock, clock, command


def settled_turn(client, task_id):
    return eventually(
        lambda: next(turn for turn in transcript(client) if turn['accepted']['task_id'] == task_id),
        lambda turn: turn['task']['state'] in ('done', 'blocked', 'cancelled'), seconds=45,
    )


@pytest.mark.parametrize('caps,expected', [({}, (2000, 10000)), (
    {'physical_case_cap_usd': 800, 'physical_replay_cap_usd': 2400}, (800, 2400),
)])
def test_physical_defaults_and_authored_caps_are_visible(tmp_path, caps, expected):
    database = tmp_path / 'farm.sqlite3'
    with TestClient(create_app(database, replay_fixture=ReplayFixture(**caps))) as client:
        case_id = send(client, 'physical-caps', intent='investigate', asset_id='B03').json()['case_id']
        view = client.get(f'{QUEUE}/{case_id}/inspections').json()
        assert (view['case_cap_usd'], view['replay_cap_usd']) == expected
        assert (view['remaining_case_usd'], view['remaining_replay_usd']) == expected
        assert view['reserved_case_usd'] == view['incurred_case_usd'] == 0
    with TestClient(create_app(database)) as client:
        view = client.get(f'{QUEUE}/{case_id}/inspections').json()
        assert (view['case_cap_usd'], view['replay_cap_usd']) == expected


class ProviderStream(httpx.AsyncByteStream):
    def __init__(self, advance, frames):
        self.advance, self.frames = advance, frames

    async def __aiter__(self):
        for seconds, data in self.frames:
            self.advance(seconds)
            yield data


@pytest.fixture
def advance_conversation_time(monkeypatch):
    elapsed = 0

    def advance(seconds):
        nonlocal elapsed
        elapsed += seconds

    class ControlledDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(seconds=elapsed)

    for module in (operations_runtime, operations_tasks, peer_runtime, platform_model, platform_runtime):
        monkeypatch.setattr(module, 'monotonic', lambda: monotonic() + elapsed)
    for module in (operations_tasks, peer_runtime):
        monkeypatch.setattr(module, 'datetime', ControlledDatetime)
    return advance


def delta(text, sequence):
    event = {'type': 'response.output_text.delta', 'delta': text, 'sequence_number': sequence,
             'item_id': 'controlled-output', 'output_index': 0, 'content_index': 0, 'logprobs': []}
    return f'data: {json.dumps(event)}\n\n'.encode()


@pytest.mark.parametrize('request_seconds,useful,expected_prefix', [
    (120, False, 'initial '), (120, True, 'initial update update '), (180, True, 'initial update update update '),
])
def test_stream_progress_preserves_inactivity_and_total_bounds(
    tmp_path, monkeypatch, request_seconds, useful, expected_prefix,
):
    scope_proxy(monkeypatch)
    if request_seconds == 180:
        monkeypatch.setenv('SOLAR_PLATFORM_REQUEST_SECONDS', '180')
    elapsed = 0

    def advance(seconds):
        nonlocal elapsed
        elapsed += seconds

    monkeypatch.setattr(platform_model, 'monotonic', lambda: monotonic() + elapsed)

    async def proxy(_request):
        frames = [(0, delta('initial ', 0))]
        if useful:
            frames += [(45, delta('update ', i)) for i in range(1, 5 if request_seconds == 180 else 4)]
        else:
            frames += [(30, b': heartbeat\n\n'), (31, delta('late update', 1))]
        frames.append((1, answer(7, 'Late completion must not be published.').content))
        return httpx.Response(200, headers={'content-type': 'text/event-stream'},
                              stream=ProviderStream(advance, frames))

    app = create_app(tmp_path / 'farm.sqlite3', operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        turn = settled_turn(client, send(client, 'stream-limit').json()['task_id'])
        assert not clock(client).get('conversation_inference_held')
    assert turn['task']['code'] == 'timeout'
    assert turn['runtime_observed']['partial_output'] == expected_prefix
    assert turn['runtime_observed']['unconfirmed_microusd'] > 0
    assert turn['runtime_observed']['requests'][0]['response_id'] is None


@pytest.mark.parametrize('setting,value,message', [
    ('REQUEST_SECONDS', '181', 'Invalid Platform request or root deadline'),
    ('INPUT_USD_PER_MILLION', '0', 'Platform requires positive pricing'),
])
def test_invalid_runtime_configuration_is_rejected_before_dispatch(tmp_path, monkeypatch, setting, value, message):
    monkeypatch.setenv(f'SOLAR_PLATFORM_{setting}', value)
    with pytest.raises(ValueError, match=message):
        create_app(tmp_path / 'farm.sqlite3')


def test_structured_correction_cannot_pass_the_original_request_deadline(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    elapsed = 0
    calls = 0

    def advance(seconds):
        nonlocal elapsed
        elapsed += seconds

    monkeypatch.setattr(platform_model, 'monotonic', lambda: monotonic() + elapsed)

    async def proxy(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return tool_response(1, 'check_data_quality')
        read = result_from(json.loads(request.content))
        if calls == 2:
            frames = [(40, delta('Initial output ', 0)), (40, delta('continued.', 1)),
                      (39, answer_response(2, {'malformed': 'Original raw output.'}).content)]
        else:
            frames = [(0, delta('Correction still streaming.', 0)),
                      (2, answer_response(3, assessment(read['evidence_id'])).content)]
        return httpx.Response(200, headers={'content-type': 'text/event-stream'},
                              stream=ProviderStream(advance, frames))

    wall = WallClock()
    with TestClient(app_for(tmp_path, wall, proxy)) as client:
        replay_to(client, wall, 514)
        diagnostic, dependent = settled(client, current_case(client)['id'])['tasks']
        assert not clock(client).get('diagnostic_hold_task_id')
    assert diagnostic['last_outcome']['code'] == 'timeout'
    assert diagnostic['assignee_account'] is None and dependent['state'] == 'blocked'
    observed = diagnostic['runtime_observed']
    assert len(observed['requests']) == calls == 3
    assert [tool['operation'] for tool in observed['tools']] == ['check_data_quality']
    assert observed['partial_output'] == 'Correction still streaming.'
    assert json.loads(observed['prior_partial_outputs'][0]) == {'malformed': 'Original raw output.'}


@pytest.mark.parametrize('status', ['ok', 'refused'])
def test_child_repeat_stops_the_original_root_tree(tmp_path, monkeypatch, status):
    scope_proxy(monkeypatch)
    calls = 0

    async def proxy(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return consult(1)
        if 'Read-only specialist consultation.' in json.loads(request.content)['instructions']:
            arguments = '{}' if status == 'ok' else json.dumps({'unexpected': calls})
            return tool_response(calls, 'get_farm_context', arguments)
        return answer(calls, 'A parent reply after three repeated child outcomes.')

    app = create_app(tmp_path / 'farm.sqlite3', operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        accepted = send(client, 'child-repeat').json()
        turn = settled_turn(client, accepted['task_id'])
        assert not clock(client).get('conversation_inference_held')
    child, = turn['consultations']
    assert child['task']['code'] == turn['task']['code'] == 'repeat_limit'
    assert not turn['reply'] and not child['assignee_account']
    assert calls == 4
    assert [tool['status'] for tool in child['runtime_observed']['tools']] == [status] * 3


@pytest.mark.parametrize('parent_elapsed,child_seconds', [(0, 180), (140, 160)])
def test_child_deadline_is_bounded_by_parent_and_its_own_start(
    tmp_path, monkeypatch, advance_conversation_time, parent_elapsed, child_seconds,
):
    scope_proxy(monkeypatch)
    monkeypatch.setenv('SOLAR_PLATFORM_REQUEST_SECONDS', '180')
    calls = 0
    child_calls = 0

    async def proxy(request):
        nonlocal calls, child_calls
        calls += 1
        body = json.loads(request.content)
        if 'Read-only specialist consultation.' in body['instructions']:
            child_calls += 1
            if child_calls == 1:
                return tool_response(calls, 'get_farm_context')
            frames = [(55, delta('child observation ', i)) for i in range(2)]
            frames += [(40, delta('last useful observation', 2)),
                       (child_seconds - 149, finding(calls, result_from(body)['evidence_id']).content)]
        elif calls == 1 and parent_elapsed:
            frames = [(45, delta('parent observation ', i)) for i in range(3)]
            frames += [(5, consult(calls).content)]
        elif calls == 1:
            return consult(calls)
        else:
            assert result_from(body)['data']['code'] == 'timeout'
            return answer(calls, 'The specialist could not complete its readout.')
        return httpx.Response(200, headers={'content-type': 'text/event-stream'},
                              stream=ProviderStream(advance_conversation_time, frames))

    app = create_app(tmp_path / 'farm.sqlite3', operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        turn = settled_turn(client, send(client, 'tree-deadline').json()['task_id'])
        assert not clock(client).get('conversation_inference_held')
    child, = turn['consultations']
    child_task = child['task']
    duration = (datetime.fromisoformat(child_task['deadline']) - datetime.fromisoformat(child_task['started_at']))
    assert duration.total_seconds() == pytest.approx(child_seconds, abs=1)
    assert child_task['code'] == 'timeout' and not child['assignee_account']
    assert child['runtime_observed']['partial_output'].endswith('last useful observation')
    assert child['runtime_observed']['tools'][0]['status'] == 'ok'
    if parent_elapsed:
        assert child_task['deadline'] == child_task['original_root_deadline'] == turn['task']['deadline']
        assert turn['task']['code'] == 'timeout' and calls == 3
    else:
        assert turn['task']['code'] == 'validated' and calls == 4


def test_explicit_specialist_correction_cannot_restart_an_expired_request(tmp_path, monkeypatch, advance_conversation_time):
    scope_proxy(monkeypatch)
    calls = 0

    async def proxy(request):
        nonlocal calls
        calls += 1
        if calls == 1:
            return consult(1)
        if calls == 2:
            frames = [(30, answer(2, 'This specialist text is unvalidated.').content)]
        elif calls == 3:
            prior = result_from(json.loads(request.content))['data']['task_id']
            correction = consult(3, rework={'prior_task_id': prior, 'reason': 'Correct the result schema.'})
            frames = [(45, delta('Considering the finding ', 0)), (46, correction.content)]
        elif calls == 4:
            return finding(4)
        else:
            return answer(calls, 'I received a corrected specialist finding.')
        return httpx.Response(200, headers={'content-type': 'text/event-stream'},
                              stream=ProviderStream(advance_conversation_time, frames))

    app = create_app(tmp_path / 'farm.sqlite3', operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        turn = settled_turn(client, send(client, 'late-specialist-correction').json()['task_id'])
        assert not clock(client).get('conversation_inference_held')
    child, = turn['consultations']
    assert child['task']['code'] == 'invalid_output' and child['assignee_account'] is None
    assert child['runtime_observed']['partial_output'] == 'This specialist text is unvalidated.'
    assert turn['task']['code'] == 'timeout' and calls == 3
    assert turn['runtime_observed']['tools'][-1]['code'] == 'timeout'


def test_redeploy_with_looser_settings_does_not_refill_a_linked_case(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    calls = 0

    async def proxy(_request):
        nonlocal calls
        calls += 1
        return answer(calls, 'The scoped conversation is complete.')

    path = tmp_path / 'farm.sqlite3'
    transport = httpx.MockTransport(proxy)
    with TestClient(create_app(path, platform_enabled=False, operations_transport=transport,
                               platform_limits=PlatformLimits(case_turns=1, workspace_microusd=900_000))) as client:
        case_id = send(client, 'freeze-case-budget', intent='investigate', asset_id='B03').json()['case_id']
        first = send(client, 'before-redeploy', case_id=case_id).json()
        assert settled_turn(client, first['task_id'])['task']['code'] == 'validated'
    with TestClient(create_app(path, platform_enabled=False, operations_transport=transport)) as client:
        restarted = clock(client)
        assert restarted['state'] == 'paused'
        assert command(client, 'resume', restarted).status_code == 200
        next_turn = send(client, 'after-redeploy', case_id=case_id).json()
        assert settled_turn(client, next_turn['task_id'])['task']['code'] == 'case_limit'
        profile = client.get('/api/agents/farm_manager/profile', params={'case_id': case_id}).json()
        assert (profile['limits']['case_turns'], profile['limits']['workspace_microusd']) == (1, 900_000)
    assert calls == 1


def search_calls(request_number, *, first, size):
    return response_events(request_number, [
        {'type': 'function_call', 'name': 'search_history', 'status': 'completed',
         'id': f'fc_bounded_{number}', 'call_id': f'call_bounded_{number}',
         'arguments': json.dumps({'query': f'bounded evidence marker {number}'})}
        for number in range(first, first + size)
    ])


def test_default_root_tool_allowance_is_shared_with_the_specialist(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    calls = 0

    async def proxy(request):
        nonlocal calls
        calls += 1
        body = json.loads(request.content)
        match calls:
            case 1:
                return consult(1, evidence_ids=('field_method:drone_rgb', 'field_method:drone_thermal'))
            case 2 | 3:
                method = 'drone_rgb' if calls == 2 else 'drone_thermal'
                return tool_response(calls, 'get_field_method', json.dumps({'method': method}))
            case 4:
                return finding(calls, result_from(body)['evidence_id'])
            case 5:
                return search_calls(calls, first=1, size=21)
            case 6:
                assert body['tool_choice'] == 'none'
                return search_calls(calls, first=22, size=1)
        raise AssertionError('The shared tool cap should have stopped the tree.')

    app = create_app(tmp_path / 'farm.sqlite3', operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        turn = settled_turn(client, send(client, 'shared-default-tools').json()['task_id'])
    child, = turn['consultations']
    assert child['task']['code'] == 'validated' and turn['task']['code'] == 'tool_limit'
    assert len(child['runtime_observed']['tools']) == 2
    assert len(turn['runtime_observed']['tools']) == 22
    assert turn['runtime_observed']['root_tool_limit'] == 24 and calls == 6


@pytest.mark.parametrize('limit,plans', [
    ('starts', [(1, 0)] * 12),
    ('requests', [(12, 11)] * 6),
    ('tools', [(4, 24)] * 7 + [(3, 12)]),
])
def test_default_case_counters_stop_the_next_root(tmp_path, monkeypatch, limit, plans):
    scope_proxy(monkeypatch)
    calls = 0
    plan = (0, 0)

    async def proxy(request):
        nonlocal calls
        calls += 1
        body = json.loads(request.content)
        used = sum(item.get('type') == 'function_call_output' for item in body['input'])
        requests, tools = plan
        if used < tools:
            return search_calls(calls, first=used + 1, size=min(8 if limit == 'tools' else 1, tools - used))
        assert tools == used and requests > 0
        return answer(calls, 'The scoped conversation is complete.')

    app = create_app(tmp_path / 'farm.sqlite3', platform_enabled=False, operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        case_id = send(client, 'default-case-counters', intent='investigate', asset_id='B03').json()['case_id']
        profile = client.get('/api/agents/farm_manager/profile', params={'case_id': case_id}).json()
        assert {key: profile['limits'][key] for key in (
            'root_turns', 'root_tools', 'root_seconds', 'inactivity_seconds', 'request_seconds',
            'case_starts', 'case_turns', 'case_tools', 'case_microusd', 'workspace_microusd',
        )} == {
            'root_turns': 12, 'root_tools': 24, 'root_seconds': 300, 'inactivity_seconds': 60, 'request_seconds': 120,
            'case_starts': 12, 'case_turns': 72, 'case_tools': 180,
            'case_microusd': 5_000_000, 'workspace_microusd': 25_000_000,
        }
        for index, plan in enumerate(plans):
            accepted = send(client, f'budgeted-{index}', case_id=case_id).json()
            turn = settled_turn(client, accepted['task_id'])
            assert turn['task']['code'] == 'validated', turn['task']
            runtime = turn['runtime_observed']
            assert (len(runtime['requests']), len(runtime['tools'])) == plan
        refused = send(client, 'one-more-root', case_id=case_id).json()
        assert settled_turn(client, refused['task_id'])['task']['code'] == 'case_limit'
        profile = client.get('/api/agents/farm_manager/profile', params={'case_id': case_id}).json()
        assert profile['checkpoint']['remaining'][f'case_{limit}_remaining'] == 0
    assert calls == sum(requests for requests, _ in plans)


def test_original_case_and_wall_day_spending_caps_are_distinct(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    calls = 0
    # The controlled Responses fixture reports 310 input and 20 output tokens.
    # This price ceiling makes a confirmed receipt debit exactly USD 4.
    limits = PlatformLimits(input_usd_per_million=2, output_usd_per_million=199_969, response_reserve=20)

    async def proxy(_request):
        nonlocal calls
        calls += 1
        return answer(calls, 'The scoped readout is complete.')

    app = create_app(tmp_path / 'farm.sqlite3', platform_enabled=False, platform_limits=limits,
                     operations_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        case_id = send(client, 'case-cost', intent='investigate', asset_id='B03').json()['case_id']

        def run(key, **fields):
            return settled_turn(client, send(client, key, **fields).json()['task_id'])

        def check_debit(turn):
            assert turn['task']['code'] == 'validated'
            receipt, = turn['runtime_observed']['requests']
            assert receipt['reserved_microusd'] > receipt['accounted_microusd'] == 4_000_000
            assert receipt['pricing_version'] == 'cli-proxy-conservative-ceiling-v2:2:199969'

        check_debit(run('funded', case_id=case_id))
        assert run('case-unfunded', case_id=case_id)['task']['code'] == 'case_limit'
        for index in range(5):
            check_debit(run(f'workspace-funded-{index}'))
        profile = client.get('/api/agents/farm_manager/profile', params={'case_id': case_id}).json()
        remaining = profile['checkpoint']['remaining']
        assert remaining['case_ai_microusd_remaining'] == remaining['workspace_today_ai_microusd_remaining'] == 1_000_000
        assert command(client, 'reset', clock(client)).status_code == 200
        assert run('workspace-unfunded-after-reset')['task']['code'] == 'workspace_limit'
    assert calls == 6
