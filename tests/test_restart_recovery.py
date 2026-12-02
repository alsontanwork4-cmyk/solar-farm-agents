import json
import socket
import sqlite3
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta
from time import monotonic, sleep

import httpx
import pytest

from tests.test_inspection_jobs import demo_request, eventually
from tests.test_inspection_catalog import capture, image_url
from tests.test_events import replay
from tests.test_operations import send as send_chat, settled as settled_chat, transcript
from tests.test_platform_diagnosis import settled
from tests.test_replay import clock, command, observations, wait_for_tick


def control(directory, name, value):
    temporary = directory / f'{name}.next'
    temporary.write_text(str(value))
    temporary.replace(directory / name)


def requests(directory):
    path = directory / 'requests.jsonl'
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


@contextmanager
def backend(directory, port=None):
    if port is None:
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            port = probe.getsockname()[1]
    with (directory / 'backend.log').open('ab') as output:
        process = subprocess.Popen([sys.executable, '-m', 'tests.restart_backend', str(directory), str(port)],
                                   stdout=output, stderr=output)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}', timeout=3) as client:
                deadline = monotonic() + 15
                while monotonic() < deadline and process.poll() is None:
                    try:
                        if client.get('/api/bootstrap').status_code == 200:
                            break
                    except httpx.TransportError:
                        sleep(0.04)
                else:
                    raise AssertionError((directory / 'backend.log').read_text())
                yield client, process
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def test_process_restart_blocks_held_model_until_explicit_resume(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'hold', '')
    with backend(tmp_path) as (client, _):
        assert command(client, 'start', clock(client)).status_code == 200
        control(tmp_path, 'clock', 4)
        wait_for_tick(client, 514)
        case, = client.get('/api/cases').json()['cases']
        case_url = f'/api/cases/{case["id"]}'
        eventually(lambda: requests(tmp_path), bool)
        held = clock(client)
        assert held.get('diagnostic_hold_task_id')
        original = client.get(case_url).json()['tasks'][0]
        original_energy = client.get('/api/farm/snapshot', params={'asset_id': 'GRID-01'}).json()['observations']

    (tmp_path / 'hold').unlink()
    control(tmp_path, 'clock', 10_000)
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert (recovered['state'], recovered['tick'], recovered['run_id'], recovered['context_epoch']) == (
            'paused', 514, held['run_id'], held['context_epoch'],
        )
        assert not recovered.get('diagnostic_hold_task_id')
        task = client.get(case_url).json()['tasks'][0]
        assert (task['state'], task['last_outcome']['code']) == ('blocked', 'interrupted')
        assert task['deadline'] == original['deadline']
        assert task['runtime_observed']['unconfirmed_microusd'] > 0
        assert client.get('/api/farm/snapshot', params={'asset_id': 'GRID-01'}).json()['observations'] == original_energy
        assert command(client, 'resume', held).status_code == 409
        assert command(client, 'resume', recovered, persona='bob').status_code == 403
        assert len(requests(tmp_path)) == 1
        assert command(client, 'resume', recovered).status_code == 200
        task = eventually(lambda: client.get(case_url).json()['tasks'][0], lambda task: task['state'] == 'done')
        assert recovery_attempts(task, original) == (3, original['deadline'])
        assert clock(client)['tick'] == 514
        control(tmp_path, 'clock', 10_001)
        wait_for_tick(client, 515)


@pytest.mark.parametrize(('limits', 'offset', 'code'), [
    ({'root_turns': 1}, 0, 'root_limit'),
    ({}, 600, 'timeout'),
])
def test_explicit_resume_cannot_renew_original_step_allowance(tmp_path, limits, offset, code):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'wall-offset', 0)
    control(tmp_path, 'limits', json.dumps(limits))
    control(tmp_path, 'hold', '')
    with backend(tmp_path) as (client, _):
        assert command(client, 'start', clock(client)).status_code == 200
        control(tmp_path, 'clock', 4)
        eventually(lambda: requests(tmp_path), bool)
        case, = client.get('/api/cases').json()['cases']
        case_url = f'/api/cases/{case["id"]}'
        original = client.get(case_url).json()['tasks'][0]
    control(tmp_path, 'wall-offset', offset)
    (tmp_path / 'hold').unlink()
    with backend(tmp_path) as (client, _):
        assert command(client, 'resume', clock(client)).status_code == 200
        blocked = eventually(lambda: client.get(case_url).json()['tasks'][0],
                             lambda task: task['last_outcome'] and task['last_outcome']['code'] == code)
        assert blocked['state'] == 'blocked' and blocked['deadline'] == original['deadline']
        assert len(requests(tmp_path)) == 1


def test_interrupted_chat_uses_new_execution_id_within_original_budget(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'hold', 'chat')
    control(tmp_path, 'limits', json.dumps({'root_turns': 2}))
    with backend(tmp_path) as (client, _):
        receipt = send_chat(client, 'same-turn', 'An unrelated conversation.').json()
        eventually(lambda: requests(tmp_path), bool)
        prior = transcript(client)[0]
        assert prior['reply'] is None
    (tmp_path / 'hold').unlink()
    with backend(tmp_path) as (client, _):
        blocked = settled_chat(client, receipt['task_id'])
        assert (blocked['task']['state'], blocked['task']['code']) == ('blocked', 'interrupted')
        assert not clock(client).get('conversation_inference_held')
        assert len(requests(tmp_path)) == 1
        resumed = command(client, 'resume', clock(client)).json()
        assert (resumed['state'], resumed['tick']) == ('ready', 510)
        result = eventually(lambda: transcript(client)[0], lambda turn: turn['task']['state'] == 'done')
        assert result['task']['deadline'] == prior['task']['deadline']
        assert result['runtime_observed']['unconfirmed_microusd'] == prior['runtime_observed']['unconfirmed_microusd']
        assert len(result['runtime_observed']['requests']) == 2
        assert result['reply']['text'] == 'The unrelated conversation is visible.'


def test_catalog_model_restart_exposes_blocked_run_and_frozen_capture(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'hold', '')
    with backend(tmp_path) as (client, _):
        result = capture(client, clock(client))
        assert result.status_code == 201, result.text
        entry = result.json()
        url = image_url(entry, 'rgb_wide')
        pixels = client.get(url).content
        run = client.post('/api/field-ops/runs', json={'capture_id': entry['capture_id']})
        assert run.status_code == 202, run.text
        eventually(lambda: requests(tmp_path), bool)
    (tmp_path / 'hold').unlink()
    with backend(tmp_path) as (client, _):
        recovered = client.get('/api/field-ops/runs/latest').json()
        assert recovered['id'] == run.json()['id'] and recovered['status'] == 'blocked'
        assert client.get(url).content == pixels
        assert len(requests(tmp_path)) == 1
        assert command(client, 'reset', clock(client)).json()['state'] == 'ready'
        assert client.get('/api/field-ops/runs/latest').json() is None
        assert client.get(url).status_code == 404


def recovery_attempts(task, original):
    observed = task['runtime_observed']
    assert observed['requests'][0] == original['runtime_observed']['requests'][0]
    assert observed['unconfirmed_microusd'] == original['runtime_observed']['unconfirmed_microusd']
    return len(observed['requests']), task['deadline']


def book_clamp(client, directory):
    assert command(client, 'start', clock(client)).status_code == 200
    control(directory, 'clock', 4)
    wait_for_tick(client, 514)
    case, = client.get('/api/cases').json()['cases']
    case_id = case['id']
    base = f'/api/cases/{case_id}/inspections'
    assignment = client.post(f'{base}/demo-assignments', json=demo_request(client, settled(client, case_id)))
    assert assignment.status_code == 202, assignment.text
    return case, base, assignment.json()


@pytest.mark.parametrize('boundary', ['before', 'after'])
def test_process_termination_at_local_job_commit_and_terminal_consumption(tmp_path, boundary):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'crash', f'{boundary}-reservation')
    with backend(tmp_path) as (client, _):
        case, base, assignment = book_clamp(client, tmp_path)
        case_id = case['id']
        eventually(lambda: (tmp_path / 'checkpoint').exists(), bool)
        action = f"{assignment['id']}:order"

    (tmp_path / 'checkpoint').unlink()
    control(tmp_path, 'crash', f'{boundary}-consumption')
    control(tmp_path, 'clock', 1_004)
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert (recovered['state'], recovered['tick']) == ('paused', 514)
        assert recovered['restart_pending'] is True
        count = len(requests(tmp_path))
        paused_view = client.get(base).json()
        assert len(paused_view['jobs']) == int(boundary == 'after')
        if boundary == 'after':
            assert (paused_view['jobs'][0]['reserved_usd'], paused_view['incurred_case_usd']) == (80, 0)
        assert len(requests(tmp_path)) == count
        assert command(client, 'resume', recovered).status_code == 200
        job = eventually(lambda: client.get(base).json()['jobs'], bool)[0]
        if boundary == 'after':
            assert len(requests(tmp_path)) == count
            assert job == paused_view['jobs'][0]
        eventually(lambda: clock(client), lambda item: not item.get('diagnostic_hold_task_id'))
        control(tmp_path, 'clock', 1_005)
        wait_for_tick(client, 515)
        control(tmp_path, 'clock', 1_034)
        wait_for_tick(client, 544)
        control(tmp_path, 'clock', 1_035)
        eventually(lambda: (tmp_path / 'checkpoint').exists(), bool)

    (tmp_path / 'crash').unlink()
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert recovered['tick'] == (544 if boundary == 'before' else 545)
        view = client.get(base).json()
        retained = client.get(f'{base}/jobs/by-action/{action}')
        assert retained.status_code == 200
        assert retained.json() == view['jobs'][0]
        assert retained.json()['status'] == ('attending' if boundary == 'before' else 'completed')
        count = len(requests(tmp_path))
        assert command(client, 'resume', recovered).status_code == 200
        if boundary == 'before':
            control(tmp_path, 'clock', 1_036)
        detail = eventually(lambda: client.get(f'/api/cases/{case_id}').json(),
                            lambda value: any(t['kind'] == 'inspection_synthesis' and t['state'] == 'done'
                                              for t in value['tasks']))
        assert len([t for t in detail['tasks'] if t['kind'] == 'inspection_interpretation']) == 1
        final = client.get(f'{base}/jobs/by-action/{action}').json()
        assert (final['id'], final['status'], final['charged_usd'], final['reserved_usd']) == (job['id'], 'completed', 80, 0)
        assert client.get(base).json()['incurred_case_usd'] == 80
        assert len(requests(tmp_path)) == count + 4
        terminal = [event for event in replay(client.base_url.port)
                    if event['payload'].get('inspection_job_id') == final['id']
                    and event['payload'].get('inspection_transition') == 'completed']
        assert len(terminal) == 1


def test_conflicting_action_payloads_and_missing_reservation_remain_visible_after_restart(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'mode', 'duplicate')
    with backend(tmp_path) as (client, _):
        case, base, assignment = book_clamp(client, tmp_path)
        case_url = f'/api/cases/{case["id"]}'
        order = eventually(lambda: client.get(case_url).json()['tasks'][2], lambda task: task['state'] == 'waiting')
        tools = order['runtime_observed']['tools']
        assert [item['status'] for item in tools] == ['ok', 'ok', 'refused', 'refused']
        assert tools[0]['evidence']['job_id'] == tools[1]['evidence']['job_id']
        assert [item['code'] for item in tools[2:]] == ['action_conflict', 'logical_action_conflict']
        job, = client.get(base).json()['jobs']
        assert client.get(f'{base}/jobs/by-action/another-id').status_code == 404

    # Fault-inject inconsistent disk state. All observations and recovery
    # commands below still go through the actual backend interfaces.
    with sqlite3.connect(tmp_path / 'farm.sqlite3') as db:
        db.execute('DELETE FROM inspection_reservations WHERE job_id = ?', (job['id'],))
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert recovered['state'] == 'paused'
        retained = client.get('/api/scenarios/healthy-day/recovery').json()['cases'][0]
        assert retained['jobs'][0]['status'] == 'unresolved'
        assert 'reservation' in retained['holds'][0]
        assert command(client, 'resume', recovered).status_code == 200
        control(tmp_path, 'clock', 40)
        wait_for_tick(client, 550)
        view = client.get(case_url).json()
        task = next(item for item in view['tasks'] if item['causation_id'] == assignment['id'])
        assert (task['state'], task['last_outcome']['code']) == ('blocked', 'unresolved_job')
        assert view['holds'][0]['released_at'] is None
        assert client.get(base).json()['incurred_case_usd'] == 0
        assert len(requests(tmp_path)) == 7


def test_resume_reads_unconsumed_legacy_terminal_event_once(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'crash', 'after-consumption')
    with backend(tmp_path) as (client, _):
        case, base, assignment = book_clamp(client, tmp_path)
        job, = eventually(lambda: client.get(base).json()['jobs'], bool)
        eventually(lambda: clock(client), lambda item: not item.get('diagnostic_hold_task_id'))
        control(tmp_path, 'clock', 34)
        wait_for_tick(client, 544)
        control(tmp_path, 'clock', 35)
        eventually(lambda: (tmp_path / 'checkpoint').exists(), bool)
    (tmp_path / 'crash').unlink()
    # A legacy database retains the terminal job and event without a consumption receipt.
    # Model the unconsumed predecessor without changing the job, charge or event.
    with sqlite3.connect(tmp_path / 'farm.sqlite3') as db:
        db.execute('DELETE FROM inspection_terminal_consumptions WHERE job_id = ?', (job['id'],))
        db.executemany('''UPDATE case_tasks SET state = 'waiting',
            record = json_set(record, '$.state', 'waiting', '$.last_outcome', NULL) WHERE id = ?
        ''', [(f"{assignment['id']}:{kind}",) for kind in ('inspection_order', 'inspection_interpretation')])
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert (recovered['state'], recovered['tick']) == ('paused', 545)
        case_url = f'/api/cases/{case["id"]}'
        before = client.get(case_url).json()['tasks']
        assert next(t for t in before if t['kind'] == 'inspection_interpretation')['state'] == 'waiting'
        count = len(requests(tmp_path))
        assert command(client, 'resume', recovered).status_code == 200
        assert command(client, 'resume', recovered).status_code == 409
        eventually(lambda: client.get(case_url).json()['tasks'][-1]['state'], lambda state: state == 'done')
        assert len(requests(tmp_path)) == count + 4
        assert client.get(base).json()['incurred_case_usd'] == 80


def test_replay_resume_keeps_stop_while_attended_job_finishes_without_a_model_wake(tmp_path):
    control(tmp_path, 'clock', 0)
    with backend(tmp_path) as (client, _):
        case, base, assignment = book_clamp(client, tmp_path)
        eventually(lambda: client.get(base).json()['jobs'], bool)
        eventually(lambda: clock(client), lambda item: not item.get('diagnostic_hold_task_id'))
        control(tmp_path, 'clock', 5)
        wait_for_tick(client, 515)
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert recovered['state'] == 'paused'
        stopped = client.post(f'{base}/{assignment["id"]}/stop', params={'demo_persona_id': 'bob'}, json={
            'run_id': recovered['run_id'], 'replay_version': recovered['version'],
        })
        assert stopped.status_code == 204, stopped.text
        case_url = f'/api/cases/{case["id"]}'
        hold, = client.get(case_url).json()['holds']
        assert hold['actor_id'] == 'bob' and hold['released_at'] is None
        count = len(requests(tmp_path))
        assert command(client, 'resume', recovered).status_code == 200
        control(tmp_path, 'clock', 35)
        wait_for_tick(client, 545)
        detail = client.get(case_url).json()
        assert detail['holds'] == [hold]
        assert next(task for task in detail['tasks'] if task['kind'] == 'inspection_interpretation')['state'] == 'cancelled'
        assert client.get(base).json()['incurred_case_usd'] == 80
        assert len(requests(tmp_path)) == count


def test_reset_during_held_child_and_pending_job_rejects_delayed_old_response(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'mode', 'late-chat')
    control(tmp_path, 'hold', 'child')
    with backend(tmp_path) as (client, _):
        case, base, _ = book_clamp(client, tmp_path)
        original, = eventually(lambda: client.get(base).json()['jobs'], bool)
        eventually(lambda: clock(client), lambda current: not current.get('diagnostic_hold_task_id'))
        send_chat(client, 'old-parent', 'SOL-19 browser fixture: old epoch only.',
                  mentions=['platform_engineer', 'field_ops_manager']).raise_for_status()
        eventually(lambda: [item for item in requests(tmp_path) if item['stage'] == 'child'], bool)
        prior_clock = clock(client)
        assert prior_clock['conversation_inference_held'] is True
        prior_cursor = client.get('/api/bootstrap').json()['event_cursor']

        new_clock = command(client, 'reset', prior_clock).json()
        assert (new_clock['state'], new_clock['context_epoch'], new_clock['tick']) == ('ready', 2, 510)
        assert new_clock['run_id'] != prior_clock['run_id'] and not new_clock.get('conversation_inference_held')
        eventually(lambda: (tmp_path / 'transport-cancelled').exists(), bool)
        (tmp_path / 'hold').unlink()
        eventually(lambda: (tmp_path / 'late-response').exists(), bool)
        assert client.get(f'{base}/jobs/by-action/{original["action_id"]}').status_code == 404
        assert client.get('/api/cases').json()['cases'] == []
        assert transcript(client) == []
        assert all(event['kind'] != 'conversation.activity' for event in replay(client.base_url.port, last_id=prior_cursor))
        receipt = send_chat(client, 'new-root', 'SOL-19 browser fixture: new epoch.',
                            mentions=['platform_engineer', 'field_ops_manager']).json()
        fresh = settled_chat(client, receipt['task_id'])
        assert fresh['task']['state'] == 'done'
        assert fresh['consultations'][0]['task']['evidence_scope']['context_epoch'] == 2
        new_inputs = json.dumps([item['body']['input'] for item in requests(tmp_path)][-4:])
        assert all(marker not in new_inputs for marker in (case['id'], original['id'], 'old epoch only'))


def test_workspace_ai_reservations_survive_reset_until_wall_day_rollover(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'wall-offset', 0)
    control(tmp_path, 'hold', 'chat')
    control(tmp_path, 'limits', json.dumps({'workspace_microusd': 600_000}))
    with backend(tmp_path) as (client, _):
        receipt = send_chat(client, 'with-unknown', 'Hold one paid request.').json()
        eventually(lambda: requests(tmp_path), bool)
        prior = next(turn for turn in transcript(client) if turn['accepted'] == receipt)
        assert prior['runtime_observed']['unconfirmed_microusd'] > 300_000
        assert command(client, 'reset', clock(client)).json()['state'] == 'ready'
        (tmp_path / 'hold').unlink()
        blocked = send_chat(client, 'same-day', 'An unrelated conversation.').json()
        same_day = settled_chat(client, blocked['task_id'])
        assert same_day['task']['code'] == 'workspace_limit'
        assert len(requests(tmp_path)) == 1
        control(tmp_path, 'wall-offset', 86400)
        fresh = send_chat(client, 'next-day', 'An unrelated conversation.').json()
        assert settled_chat(client, fresh['task_id'])['task']['state'] == 'done'
        assert len(requests(tmp_path)) == 2
        assert clock(client)['context_epoch'] == 2 and clock(client)['tick'] == 510


@pytest.mark.parametrize('boundary', ['before', 'after'])
def test_process_termination_couples_cleaning_effect_charge_and_verification_wake(tmp_path, boundary):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'mode', 'soiling')
    control(tmp_path, 'crash', f'{boundary}-effect')
    with backend(tmp_path) as (client, _):
        assert command(client, 'start', clock(client)).status_code == 200
        control(tmp_path, 'clock', 4)
        wait_for_tick(client, 514)
        case, = client.get('/api/cases').json()['cases']
        case_url = f'/api/cases/{case["id"]}'
        jobs_url = case_url + '/inspections'
        eventually(lambda: client.get(jobs_url).json()['jobs'], bool)
        eventually(lambda: clock(client), lambda current: not current.get('diagnostic_hold_task_id'))
        control(tmp_path, 'clock', 30)
        wait_for_tick(client, 540)
        inspection, cleaning = eventually(lambda: client.get(jobs_url).json()['jobs'], lambda jobs: len(jobs) == 2,
                                           seconds=15)
        eventually(lambda: clock(client), lambda current: not current.get('diagnostic_hold_task_id'))
        capture = inspection['evidence']['capture']
        picture = f"/api/inspection-media/captures/{capture['capture_id']}/frames/{capture['views']['rgb_wide']}"
        original_pixels = client.get(picture).content
        assert original_pixels.startswith(b'\xff\xd8')
        due = 540 + (datetime.fromisoformat(cleaning['due_at_farm']) - datetime.fromisoformat(clock(client)['farm_time'])) // timedelta(minutes=1)
        control(tmp_path, 'clock', due - 511)
        wait_for_tick(client, due - 1)
        before = observations(client, 'B02-I01-M04')['mppt_current']['value']
        control(tmp_path, 'clock', due - 510)
        eventually(lambda: (tmp_path / 'checkpoint').exists(), bool)

    (tmp_path / 'crash').unlink()
    action_url = f"{jobs_url}/jobs/by-action/{cleaning['action_id']}"
    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert recovered['state'] == 'paused'
        assert recovered['tick'] == due - int(boundary == 'before')
        assert client.get(picture).content == original_pixels
        retained = client.get(action_url).json()
        if boundary == 'before':
            assert retained['status'] == 'attending' and retained['charged_usd'] == 0
            assert retained['reserved_usd'] == 1000 and retained['service_comparison'] is None
            assert observations(client, 'B02-I01-M04')['mppt_current']['value'] == before
            assert client.get(case_url).json()['recovery'][0]['service'] is None
        else:
            assert retained['status'] == 'completed' and retained['charged_usd'] == 1000
        count = len(requests(tmp_path))
        assert command(client, 'resume', recovered).status_code == 200
        if boundary == 'before':
            control(tmp_path, 'clock', due - 509)
            wait_for_tick(client, due)
        result = client.get(action_url).json()
        assert result['service_comparison']['physical_dc_delta_kw'] > 0
        assert observations(client, 'B02-I01-M04')['mppt_current']['value'] > before
        assert result['id'] == retained['id'] and result['charged_usd'] == 1000 and result['reserved_usd'] == 0
        if boundary == 'after':
            assert result == retained
        assert client.get(jobs_url).json()['incurred_case_usd'] == 1080
        detail = client.get(case_url).json()
        assert [task['state'] for task in detail['tasks'] if task['kind'] == 'verification_wait'] == ['waiting']
        events = replay(client.base_url.port)
        assert sum(event['kind'] == 'case.verification_started' for event in events) == 1
        assert sum(event['payload'].get('inspection_transition') == 'completed'
                   and event['payload'].get('inspection_job_id') == cleaning['id'] for event in events) == 1
        assert len(requests(tmp_path)) == count

    if boundary == 'after':
        with sqlite3.connect(tmp_path / 'farm.sqlite3') as db:
            db.execute('DELETE FROM cleaning_effects WHERE job_id = ?', (cleaning['id'],))
        with backend(tmp_path) as (client, _):
            result = client.get(action_url).json()
            assert 'exact local effect' in result['recovery_problem']
            assert result['charged_usd'] == 1000
            assert command(client, 'resume', clock(client)).status_code == 200
            detail = client.get(case_url).json()
            assert [task['state'] for task in detail['tasks'] if task['kind'] == 'verification_wait'] == ['blocked']
            assert detail['recovery'][0]['verdict'] is None


def test_restart_reads_accepted_inverter_service_and_its_distinct_return_event(tmp_path):
    control(tmp_path, 'clock', 0)
    control(tmp_path, 'mode', 'inverter')
    with backend(tmp_path) as (client, _):
        assert command(client, 'start', clock(client)).status_code == 200
        control(tmp_path, 'clock', 2)
        wait_for_tick(client, 512)
        case, = client.get('/api/cases').json()['cases']
        case_url = f'/api/cases/{case["id"]}'
        jobs_url = case_url + '/inspections'
        eventually(lambda: client.get(jobs_url).json()['jobs'], bool)
        eventually(lambda: clock(client), lambda current: not current.get('diagnostic_hold_task_id'))
        control(tmp_path, 'clock', 23)
        wait_for_tick(client, 533)
        _, service = eventually(lambda: client.get(jobs_url).json()['jobs'], lambda jobs: len(jobs) == 2)
        assert service['quote']['inspection_type'] == 'inverter_cooling_service'
        eventually(lambda: clock(client), lambda current: not current.get('diagnostic_hold_task_id'))
        control(tmp_path, 'clock', 114)
        wait_for_tick(client, 624)
        action_url = f"{jobs_url}/jobs/by-action/{service['action_id']}"
        original = client.get(action_url).json()
        assert original['status'] == 'completed' and original['charged_usd'] == 250
        assert original['service_comparison'] is None

    with backend(tmp_path) as (client, _):
        recovered = clock(client)
        assert (recovered['state'], recovered['tick']) == ('paused', 624)
        assert client.get(action_url).json() == original
        assert command(client, 'resume', recovered).status_code == 200
        assert client.get(jobs_url).json()['incurred_case_usd'] == 310
        transitions = [event['payload']['inspection_transition'] for event in replay(client.base_url.port)
                       if event['payload'].get('inspection_job_id') == original['id']]
        assert transitions == ['scheduled', 'attending', 'completed', 'returned']
