"""Regression proofs at the public seams from SOL-24's acceptance review."""

import asyncio
import json
import os
from pathlib import Path
from threading import Event

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from backend.custom_mcp_contracts import MeterArguments, MeterReading
from tests.test_custom_mcp import (
    ACCESS, READ, app_for, client_for, completed, configure, edit, enable, request_body, run_test, submit, turns,
    upstream, url,
)
from tests.test_events import replay, serve
from tests.test_operations import answer
from tests.test_peer_consultation import consult, finding
from tests.test_persona_dms import dm
from tests.test_platform_diagnosis import result_from, scope_proxy, tool_response


def tool_description(annotations=None):
    tool = {'name': 'read_demo_meter', 'inputSchema': MeterArguments.model_json_schema(),
            'outputSchema': MeterReading.model_json_schema()}
    if annotations is not None:
        tool['annotations'] = annotations
    return tool


def rpc(message, result, *, headers=None):
    return JSONResponse({'jsonrpc': '2.0', 'id': message['id'], 'result': result}, headers=headers)


def invoke_meter():
    return tool_response(1, READ, '{"asset_id":"GRID-01"}')


def retain_proof(name, data):
    if folder := os.getenv('SOLAR_MCP_REVIEW_EVIDENCE'):
        where = Path(folder)
        where.mkdir(parents=True, exist_ok=True)
        (where / f'{name}.json').write_text(json.dumps(data, indent=2) + '\n')


async def meter_proxy(request):
    body = json.loads(request.content)
    if not request_body(body)[1]:
        return invoke_meter()
    return answer(2, f"Meter status {result_from(body)['status']}.")


@pytest.mark.parametrize('annotations', [{'readOnlyHint': False}, {'destructiveHint': True},
                                         {'readOnlyHint': False, 'destructiveHint': True}])
@pytest.mark.parametrize('runtime', [False, True], ids=['setup', 'runtime'])
def test_explicit_meter_mutation_vetoes_call(tmp_path, monkeypatch, annotations, runtime):
    scope_proxy(monkeypatch)
    declared = None if runtime else annotations

    async def behavior(_request, message):
        if message['method'] == 'tools/list':
            return rpc(message, {'tools': [tool_description(declared)]})

    listener, calls = upstream(behavior=behavior)
    with serve(listener) as port, client_for(app_for(tmp_path, meter_proxy)) as client:
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)
        if runtime:
            # Absent annotations are supported when the reviewed schemas match.
            enable(client, endpoint)
            calls.clear()
            declared = annotations
            thread = dm(client, 'alice', 'platform_engineer')
            turn = completed(client, thread, submit(client, 'alice', thread, 'mutation', 'Read the reviewed meter.'))
            attempt, = turn['runtime_observed']['tools']
            assert attempt['code'] == 'unsupported_capability' and attempt['evidence'] is None
        else:
            probe = run_test(client, configure(client, endpoint).json())
            assert not probe['passed'] and probe['issue']['code'] == 'unsupported_capability'
            assert probe['capabilities'] == [{'name': 'read_demo_meter', 'reviewed': False}]
        assert 'tools/list' in [name for name, *_ in calls]
        assert all(name != 'tools/call' for name, *_ in calls)


def test_revocation_cancels_first_provider_request_and_preserves_reservation(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    alice_entered, bob_entered, alice_cancelled, release = Event(), Event(), Event(), Event()
    sent = []

    async def proxy(request):
        body = json.loads(request.content)
        question, has_tool_output = request_body(body)
        assert not has_tool_output
        sent.append(question)
        offered = {tool['name'] for tool in body['tools']}
        if question == 'Held meter task.':
            assert READ in offered
            alice_entered.set()
            try:
                while not release.is_set():
                    await asyncio.sleep(0.01)
            except asyncio.CancelledError:
                alice_cancelled.set()
                raise
            return answer(1, 'Late reply from revoked task.')
        assert READ not in offered
        bob_entered.set()
        while not release.is_set():
            await asyncio.sleep(0.01)
        return answer(1, 'Unrelated task completed.')

    listener, calls = upstream()
    with serve(listener) as port, serve(app_for(tmp_path, proxy)) as farm_port, httpx.Client(base_url=f'http://127.0.0.1:{farm_port}') as client:
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)
        source, _ = enable(client, endpoint)
        alice = dm(client, 'alice', 'platform_engineer')
        bob = dm(client, 'bob', 'platform_engineer')
        pending = submit(client, 'alice', alice, 'held', 'Held meter task.')
        unrelated = submit(client, 'bob', bob, 'other', 'Unrelated task.')
        try:
            assert alice_entered.wait(4) and bob_entered.wait(4)
            profile_path = '/api/agents/platform_engineer/profile'
            alice_scope = {'conversation_id': alice['id'], 'asset_id': 'GRID-01'}
            bob_scope = {'conversation_id': bob['id'], 'asset_id': 'GRID-01', 'demo_persona_id': 'bob'}
            alice_profile = client.get(profile_path, params=alice_scope).json()
            assert READ in alice_profile['current_task']['tools']
            assert 'get_snapshot_evidence' not in alice_profile['current_task']['tools']
            assert [grant['source_id'] for grant in alice_profile['meter_grants']] == [source['id']]
            assert client.get(profile_path, params=bob_scope).json()['meter_grants'] == []
            request, = turns(client, alice, pending)[0]['runtime_observed']['requests']
            source = edit(client, source, enabled=False)
            observed_cancellation = alice_cancelled.wait(1)
            revoked_profile = client.get(profile_path, params=alice_scope).json()
            assert READ not in revoked_profile['tools'] and revoked_profile['meter_grants'] == []
        finally:
            release.set()
        cancelled = completed(client, alice, pending)
        assert (observed_cancellation, cancelled['task']['code'], cancelled['reply']) == (True, 'source_revoked', None)
        ledger = cancelled['runtime_observed']
        assert ledger['requests'] == [request] and ledger['tools'] == []
        assert request['usage'] is None and ledger['unconfirmed_microusd'] == request['reserved_microusd'] > 0
        assert completed(client, bob, unrelated, 'bob')['reply']['text'] == 'Unrelated task completed.'
        edit(client, source, enabled=True)
        assert turns(client, alice, pending) == [cancelled]
        assert sent.count('Held meter task.') == 1
        assert [name for name, *_ in calls].count('tools/call') == 1  # Setup probe only.
        assert 'Late reply from revoked task.' not in json.dumps(replay(farm_port))
        retain_proof('provider-revocation', {
            'transport_cancelled': observed_cancellation, 'task_code': cancelled['task']['code'],
            'reply': cancelled['reply'], 'attempts': ledger['tools'], 'request': request,
            'unconfirmed_microusd': ledger['unconfirmed_microusd'],
        })


def wire_reading(message, measured_at):
    return rpc(message, {'content': [], 'structuredContent': {
        'asset_id': 'GRID-01', 'measured_at': measured_at, 'value': 17.25, 'unit': 'kW', 'quality': 'synthetic',
    }})


def stateful_listener(state):
    calls = []
    discovery_started, oversize_closed = asyncio.Event(), asyncio.Event()

    async def endpoint(request):
        if request.method == 'GET':
            assert request.headers['mcp-session-id'] == 'disposable-meter-session'
            calls.append('GET')
            if state['mode'] == 'before-read':
                async def oversized_stream():
                    try:
                        await discovery_started.wait()
                        yield b'x' * 70_000
                        await asyncio.Event().wait()
                    finally:
                        oversize_closed.set()

                return StreamingResponse(oversized_stream(), media_type='text/event-stream')
            if state['mode'] == 'reconnect' and calls.count('GET') == 1:
                return Response('retry: 0\n\n', media_type='text/event-stream')

            async def keep_open():
                yield ': open\n\n'
                await asyncio.Event().wait()

            return StreamingResponse(keep_open(), media_type='text/event-stream')
        if request.method == 'DELETE':
            assert request.headers['mcp-session-id'] == 'disposable-meter-session'
            calls.append('DELETE')
            return Response(b'x' * 70_000) if state['mode'] == 'oversize' else Response(status_code=204)
        message = await request.json()
        method = message['method']
        calls.append(method)
        if method == 'initialize':
            return rpc(message, {'protocolVersion': '2025-11-25', 'capabilities': {'tools': {}},
                                 'serverInfo': {'name': 'solar-demo-meter', 'version': '1.0.0'}},
                       headers={'Mcp-Session-Id': 'disposable-meter-session'})
        assert request.headers['mcp-session-id'] == 'disposable-meter-session'
        if method == 'notifications/initialized':
            return Response(status_code=202)
        if method == 'tools/list':
            if state['mode'] == 'before-read':
                discovery_started.set()
                await asyncio.wait_for(oversize_closed.wait(), timeout=2)
            return rpc(message, {'tools': [tool_description({'readOnlyHint': True, 'destructiveHint': False})]})
        assert method == 'tools/call' and message['params']['name'] == 'read_demo_meter'
        expected_gets = 2 if state['mode'] == 'reconnect' else 1
        async with asyncio.timeout(2):
            while calls.count('GET') < expected_gets:
                await asyncio.sleep(0.01)
        return wire_reading(message, '2026-12-02T05:00:00Z')

    return Starlette(routes=[Route('/mcp', endpoint, methods=['GET', 'POST', 'DELETE'])]), calls


@pytest.mark.parametrize('mode', ['oversize', 'reconnect'])
@pytest.mark.parametrize('runtime', [False, True], ids=['setup', 'runtime'])
def test_stateful_exchange_failure_survives_native_cleanup(tmp_path, monkeypatch, mode, runtime):
    scope_proxy(monkeypatch)
    state = {'mode': 'normal'}
    listener, calls = stateful_listener(state)
    with serve(listener) as port, client_for(app_for(tmp_path, meter_proxy)) as client:
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)
        if runtime:
            _, normal_probe = enable(client, endpoint)
            assert sorted(calls) == sorted(['initialize', 'notifications/initialized', 'GET', 'tools/list', 'tools/call', 'DELETE'])
            control = {'passed': normal_probe['passed'], 'protocol': normal_probe['protocol'], 'wire': list(calls)}
            calls.clear()
            state['mode'] = mode
            thread = dm(client, 'alice', 'platform_engineer')
            turn = completed(client, thread, submit(client, 'alice', thread, 'limit', 'Read the stateful meter.'))
            attempt, = turn['runtime_observed']['tools']
            assert attempt['code'] == 'source_limit' and attempt['evidence'] is None and attempt['evidence_id'] is None
            proof = {'status': attempt['status'], 'code': attempt['code'], 'evidence_id': attempt['evidence_id'], 'control': control}
        else:
            state['mode'] = mode
            probe = run_test(client, configure(client, endpoint).json())
            assert not probe['passed'] and probe['issue']['code'] == 'source_limit'
            proof = {'passed': probe['passed'], 'code': probe['issue']['code']}
        assert len(calls) == 6 and calls.count('tools/call') == 1
        assert calls.count('GET') == (2 if mode == 'reconnect' else 1)
        assert calls.count('DELETE') == (0 if mode == 'reconnect' else 1)
        retain_proof(f'{mode}-{"runtime" if runtime else "setup"}', {**proof, 'wire': calls})


def test_latched_optional_stream_limit_blocks_read_dispatch(tmp_path, monkeypatch):
    listener, calls = stateful_listener({'mode': 'before-read'})
    with serve(listener) as port, client_for(app_for(tmp_path)) as client:
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)
        probe = run_test(client, configure(client, endpoint).json())
        assert not probe['passed'] and probe['issue']['code'] == 'source_limit'
        assert 'tools/list' in calls and 'GET' in calls and 'tools/call' not in calls
        retain_proof('optional-stream-before-read', {'passed': probe['passed'], 'code': probe['issue']['code'], 'wire': calls})


@pytest.mark.parametrize('runtime', [False, True], ids=['setup', 'runtime'])
def test_meter_rejects_epoch_string_and_preserves_offset_timestamp(tmp_path, monkeypatch, runtime):
    scope_proxy(monkeypatch)
    measured_at = '2026-12-02T13:00:00+08:00'

    async def behavior(_request, message):
        if message['method'] == 'tools/call':
            return wire_reading(message, measured_at)

    listener, _ = upstream(behavior=behavior)
    with serve(listener) as port, client_for(app_for(tmp_path, meter_proxy)) as client:
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)
        if runtime:
            enable(client, endpoint)
            thread = dm(client, 'alice', 'platform_engineer')
            valid = completed(client, thread, submit(client, 'alice', thread, 'offset', 'Read offset measurement.'))
            evidence = valid['runtime_observed']['tools'][0]['evidence']
            assert evidence['measured_at'] == measured_at and evidence['retrieved_at'] != measured_at
            assert client.get(f"/api/evidence/{evidence['id']}/content").json() == evidence
            measured_at = '1796187600'
            invalid = completed(client, thread, submit(client, 'alice', thread, 'epoch', 'Read malformed measurement.'))
            attempt, = invalid['runtime_observed']['tools']
            assert attempt['code'] == 'source_protocol' and attempt['evidence'] is None
        else:
            source = configure(client, endpoint).json()
            assert run_test(client, source)['passed']
            measured_at = '1796187600'
            invalid = run_test(client, source)
            assert not invalid['passed'] and invalid['issue']['code'] == 'source_protocol'


def test_specialist_revocation_hides_same_turn_but_preserves_independent_exact_read(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    evidence_id = None

    async def proxy(request):
        nonlocal evidence_id
        body = json.loads(request.content)
        if 'Read-only specialist consultation.' in body['instructions']:
            assert {tool['name'] for tool in body['tools']} == {'get_custom_meter_evidence', 'consult_peer'}
            if not any(item.get('type') == 'function_call_output' for item in body['input']):
                return tool_response(3, 'get_custom_meter_evidence', json.dumps({'evidence_id': evidence_id}))
            return finding(4, result_from(body)['evidence_id'], summary='Platform interpreted the exact reading.')
        if not request_body(body)[1]:
            return invoke_meter()
        result = result_from(body)
        if evidence_id is None:
            evidence_id = result['evidence_id']
            return consult(2, evidence_ids=(evidence_id,))
        return answer(5, 'Manager delivered the derived result.')

    listener, calls = upstream()
    grants = [{'role': role, 'identities': ['alice', 'bob']} for role in ('farm_manager', 'platform_engineer')]
    with serve(listener) as port, serve(app_for(tmp_path, proxy)) as farm_port, httpx.Client(base_url=f'http://127.0.0.1:{farm_port}') as client:
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)
        source, _ = enable(client, endpoint, {**ACCESS, 'grants': grants})
        group, = [item for item in client.get('/api/bootstrap').json()['conversations'] if item['audience'] == 'workspace']
        accepted = submit(client, 'alice', group, 'one-turn', 'Read then consult on the meter.',
                          mentions=['platform_engineer', 'field_ops_manager'])
        turn = completed(client, group, accepted)
        assert turn['task']['state'] == 'done' and len(turn['consultations']) == 1
        assert [name for name, *_ in calls].count('tools/call') == 2
        evidence = f'/api/evidence/{evidence_id}/content'
        original = client.get(evidence).json()
        assert original['value'] == 17.25
        assert evidence_id in json.dumps(replay(farm_port, 'bob', last_id=2))
        source = edit(client, source, grants=[grants[0], {**grants[1], 'identities': ['alice']}])
        for persona in ('alice', 'bob'):
            assert not turns(client, group, accepted, persona)
            assert evidence_id not in json.dumps(replay(farm_port, persona, last_id=2))
            response = client.get(evidence, params={'demo_persona_id': persona})
            assert response.status_code == 200 and response.json() == original
        source = edit(client, source, grants=[{**grants[0], 'identities': ['alice']}, grants[1]])
        assert client.get(evidence).status_code == 404
        edit(client, source, grants=grants)
        assert client.get(evidence).status_code == 404  # The frozen origin generation was revoked.


def test_stream_invalidates_a_meter_turn_even_if_both_grant_changes_fall_between_reads(tmp_path, monkeypatch):
    from threading import Thread

    from backend import api

    scope_proxy(monkeypatch)
    stream_waiting, continue_stream, invalidated = Event(), Event(), Event()

    async def wait_for_next_stream_read(_interval):
        stream_waiting.set()
        await asyncio.to_thread(continue_stream.wait, 8)
        await asyncio.sleep(0.05)

    monkeypatch.setattr(api, 'sleep', wait_for_next_stream_read)

    async def provider(request):
        body = json.loads(request.content)
        if not request_body(body)[1]:
            return invoke_meter()
        assert result_from(body)['data']['value'] == 17.25
        return answer(2, 'The scoped synthetic measurement is 17.25 kW.')

    listener, _calls = upstream()
    issues = []
    with serve(listener) as port, serve(app_for(tmp_path, provider)) as farm_port:
        base = f'http://127.0.0.1:{farm_port}'
        endpoint = url(port)
        monkeypatch.setenv('SOLAR_DEMO_MCP_URL', endpoint)

        def consume_stream():
            try:
                with httpx.stream('GET', base + '/api/events', timeout=3) as response:
                    for line in response.iter_lines():
                        if line == 'event: conversation.scope_changed':
                            invalidated.set()
                            return
            except httpx.HTTPError as error:
                issues.append(type(error).__name__)

        thread = Thread(target=consume_stream, daemon=True)
        thread.start()
        try:
            assert stream_waiting.wait(4)
            with httpx.Client(base_url=base) as client:
                source, _ = enable(client, endpoint)
                alice = dm(client, 'alice', 'platform_engineer')
                accepted = submit(client, 'alice', alice, 'turn-between-samples', 'Measure inside the bounded source.')
                turn = completed(client, alice, accepted)
                assert turn['source_dependent'] and turn['reply']
                evidence_id = turn['runtime_observed']['tools'][0]['evidence_id']
                assert client.get(f'/api/evidence/{evidence_id}/content').status_code == 200
                edit(client, source, enabled=False)
                assert turns(client, alice, accepted) == []
                assert client.get(f'/api/evidence/{evidence_id}/content').status_code == 404
        finally:
            continue_stream.set()
        try:
            assert invalidated.wait(4), issues
        finally:
            thread.join(timeout=4)
