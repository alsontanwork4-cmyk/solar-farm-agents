from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.case_contracts import CaseEvidence
from backend.case_store import record_candidate
from backend.detector import Candidate
from backend.platform_config import PlatformLimits
from backend.replay_fixture import InverterWindow
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_idle_replay import set_mode, until_clock
from tests.test_inspection_jobs import case_ready, demo_request, eventually, workflow_proxy
from tests.test_manager_decisions import decision_reply
from tests.test_manager_review_runtime import case_resume_request, case_url, held_manager, manager_app, stop_hold
from tests.test_platform_diagnosis import FIXTURE, scope_proxy
from tests.test_recovery_numerics import samples
from tests.test_recovery_workflow import prepare, receipt
from tests.test_replay import WallClock, clock, command


@pytest.mark.parametrize('driver', ['interactive', 'adaptive', 'manual'])
def test_isolation_attendance_agrees_with_committed_minute(tmp_path, monkeypatch, driver):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=FIXTURE,
                     platform_transport=httpx.MockTransport(workflow_proxy), replay_mode='interactive')
    with TestClient(app) as client:
        case, path = case_ready(client, wall)
        target = 'B02-I03-M04-S01'
        request = demo_request(client, case, 'iv_curve_test', target)
        response = client.post(path + '/demo-assignments', json=request)
        assert response.status_code == 202
        assignment = response.json()
        work = lambda: client.get(path).json()
        job, = eventually(work, lambda item: bool(item['jobs']))['jobs']
        current = until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)

        def advance(now, endpoint):
            if driver == 'interactive':
                return replay_to(client, wall, endpoint)
            if driver == 'adaptive':
                wall.seconds += 1
            else:
                assert command(client, 'skip', now).status_code == 200
            result = until_clock(client, lambda item: item.get('last_skip', {}).get('from_tick') == now['tick'])
            assert result['tick'] == endpoint
            assert result['last_skip']['reasons'] == ['resource_event']
            return result

        if driver == 'adaptive':
            current = set_mode(client, current, 'adaptive')
        attended = advance(current, 515)
        assert work()['jobs'][0]['attended_at_farm'] == attended['farm_time']
        detail = client.get(f"/api/cases/{case['id']}").json()
        loss, = [row for row in detail['evidence'] if row['tick'] == 515 and row['rule'] == 'loss' and row['asset_id'] == 'B02-I03']
        returned = advance(attended, 560)
        assert client.post(path + '/demo-assignments', json=request).json()['id'] == assignment['id']
        done, = work()['jobs']
        assert done['id'] == job['id'] and done['returned_at_farm'] == returned['farm_time']
        assert done['charged_usd'] == work()['incurred_case_usd'] == 140
        assert done['reserved_usd'] == work()['reserved_case_usd'] == 0

        history = client.get('/api/scenarios/healthy-day/history', params={
            'from_tick': 514, 'through_tick': 560, 'limit': 60,
            'asset_ids': ['GRID-01', 'B02-I03', 'B02-I03-M04', 'B02-I03-M05'],
        }).json()['frames']
        by_minute = {frame['tick']: {(sample['asset_id'], sample['channel']): sample['value']
                                   for sample in frame['observations']} for frame in history}
        assert list(by_minute) == list(range(514, 561))
        key = ('B02-I03', 'ac_power')
        assert loss['farm_time'] == history[1]['farm_time'] == attended['farm_time']
        assert loss['metrics']['measured_kw'] == by_minute[515][key]
        assert by_minute[515][key] < by_minute[514][key]
        for tick, expected in ((514, 1), (515, .5), (559, .5), (560, 1)):
            measured = by_minute[tick][('B02-I03-M04', 'mppt_current')]
            neighbor = by_minute[tick][('B02-I03-M05', 'mppt_current')]
            assert measured / neighbor == pytest.approx(expected, abs=.02)
        for asset, power in (('GRID-01', 'grid_export'), ('B02-I03', 'ac_power')):
            assert by_minute[515][(asset, 'interval_energy')] == pytest.approx(by_minute[515][(asset, power)] / 60, abs=.000001)
            assert by_minute[515][(asset, 'energy')] - by_minute[514][(asset, 'energy')] == pytest.approx(
                by_minute[515][(asset, 'interval_energy')], abs=.000002,
            )


def test_scenario_end_settles_late_return_once_with_original_deadline(tmp_path):
    wall = WallClock()
    db = tmp_path / 'farm.sqlite3'
    fixture = FIXTURE.model_copy(update={'inverter_windows': (
        InverterWindow(asset_id='B02-I03', start_tick=3400, end_tick=3500, output_fraction=.65),
    )})
    app = create_app(db, monotonic=wall, replay_fixture=fixture, platform_enabled=False)
    with TestClient(app) as client:
        now = datetime.fromisoformat(replay_to(client, wall, 3430)['farm_time'])
        case, = client.get('/api/cases').json()['cases']
        path = f"/api/cases/{case['id']}"
        recovery = app.state.recovery
        registered, post = prepare(recovery, case, now, required_checks=['electrical'])
        returned = receipt(now, id='late-scenario-service')
        replay_to(client, wall, 3433)
        recovery.record_return(case['run_id'], registered.contract.id, returned)
        collecting = replay_to(client, wall, 3438)
        def add_coverage_hold(db, current):
            sample = CaseEvidence(rule='loss', tick=current.tick, farm_time=current.farm_time, asset_id='B02-I03',
                                  quality='incomplete', summary='Independent coverage loss during service follow-up.')
            record_candidate(db, current, Candidate('B02-I03', 'equipment', [sample]), current.farm_time, datetime.now(UTC))

        recovery.replay.case_transaction(add_coverage_hold)
        unusable, = samples(post, [.96], datetime.fromisoformat(collecting['farm_time']))
        unusable = unusable.model_copy(update={'clipped': True})
        recovery.ingest(case['run_id'], observations=(unusable,), contract_id=registered.contract.id)
        snapshot = client.get(path).json()
        assert snapshot['holds'] and snapshot['holds'][0]['released_at'] is None
        original, = snapshot['recovery']
        assert original['state'] == 'waiting' and original['post_evidence'][0]['reasons'] == ['ac_clipping']
        assert datetime.fromisoformat(original['expires_at']) == returned.returned_to_service_at + timedelta(days=1)

        assert command(client, 'skip', collecting).status_code == 200
        finished = until_clock(client, lambda item: item['state'] == 'finished')
        assert finished['tick'] == 4320
        detail = client.get(path).json()
        record, = detail['recovery']
        assert record['state'] == 'scenario_ended'
        assert record['contract'] == original['contract'] and record['service'] == original['service']
        assert record['expires_at'] == original['expires_at'] > finished['farm_time']
        verdict = record['verdict']
        assert verdict['trigger'] == 'scenario_ended' and verdict['verified_at'] == finished['farm_time']
        window = verdict['window']
        assert window['status'] == 'inconclusive' and not window['ready']
        assert window['post_evidence'] == original['post_evidence']
        assert any('scenario ended' in item for item in window['limitations'])
        assert 'Only 0 of 15 required eligible post samples.' in window['limitations']
        assert 'Required checks missing: electrical.' in window['limitations']
        assert detail['holds'] == snapshot['holds'] and detail['stage'] == 'awaiting_verification'
        wait, = [task for task in detail['tasks'] if task['kind'] == 'verification_wait']
        assert wait['state'] == 'done' and wait['deadline'] == original['expires_at']
        assert finished['last_skip']['reasons'] == ['verification_scenario_ended', 'scenario_end']
        assert command(client, 'resume', finished).status_code == 409
        assert client.get(path).json()['recovery'] == [record]

    restarted = create_app(db, monotonic=wall, platform_enabled=False)
    with serve(restarted) as port, httpx.Client(base_url=f'http://127.0.0.1:{port}') as client:
        paused = clock(client)
        assert paused == {**finished, 'state': 'paused', 'restart_pending': True, 'version': finished['version'] + 1}
        assert client.get(path).json()['recovery'] == [record]
        resumed = command(client, 'resume', paused).json()
        assert resumed == {**finished, 'version': finished['version'] + 2}
        events = [event for event in replay(port) if event['kind'].startswith('case.verification_window_')]
        event, = events
        assert event['kind'] == 'case.verification_window_scenario_ended'
        assert event['farm_time'] == verdict['verified_at']
        assert event['payload']['recovery_verdict_id'] == verdict['id']


@pytest.mark.parametrize('paused', [False, True])
def test_releasing_stop_wakes_due_timer_before_skip(tmp_path, monkeypatch, paused):
    scope_proxy(monkeypatch)
    wall = WallClock()
    proxy, started, release, _ = held_manager(
        decision_reply, lambda body: '"trigger":"reconsideration"' in body['input'][0]['content'],
    )
    app = manager_app(tmp_path / 'farm.sqlite3', wall, proxy, limits=PlatformLimits(case_starts=3))
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        path = case_url(client)
        detail = lambda: client.get(path).json()
        first = eventually(detail, lambda item: len(item['decisions']) == 1)
        timer, = [task for task in first['tasks'] if task['manager_trigger'] == 'reconsideration']
        deadline = timer['deadline']
        assert deadline == first['decisions'][0]['next_trigger']['due_at_farm']
        stop = {'run_id': clock(client)['run_id'], 'task_id': timer['id']}
        stop_url, resume_url = path + '/decisions/stop', path + '/decisions/resume'
        bob = {'demo_persona_id': 'bob'}

        assert client.post(stop_url, params=bob, json=stop).status_code == 200
        prior = case_resume_request(client, detail())
        future = client.post(resume_url, json=prior)
        assert future.status_code == 200 and future.json()['state'] == 'waiting'
        assert future.json()['deadline'] == deadline
        assert client.post(stop_url, params=bob, json=stop).status_code == 200
        assert stop_hold(detail())['stop_generation'] != prior['stop_generation']
        assert client.post(resume_url, json=prior).status_code == 409

        now = replay_to(client, wall, 519)
        assert now['farm_time'] == deadline and len(detail()['decisions']) == 1
        assert not started.is_set()
        if paused:
            assert command(client, 'pause', now).status_code == 200
        request = case_resume_request(client, detail())
        try:
            resumed = client.post(resume_url, json=request)
            assert resumed.status_code == 200 and resumed.json()['id'] == timer['id']
            assert resumed.json()['deadline'] == deadline
            if paused:
                assert not started.is_set()
                assert command(client, 'resume', clock(client)).status_code == 200
                request = case_resume_request(client, detail())
            assert client.post(resume_url, json=request).status_code == 200
            assert command(client, 'skip', clock(client)).status_code == 409
            assert started.wait(4)
            assert clock(client)['tick'] == 519 and clock(client)['diagnostic_hold_task_id'] == timer['id']
        finally:
            release.set()
        committed = eventually(detail, lambda item: len(item['decisions']) == 2)
        decision = committed['decisions'][-1]
        assert decision['task_id'] == timer['id'] and decision['decided_at_farm'] == deadline
        assert clock(client)['tick'] == 519
        completed = next(task for task in committed['tasks'] if task['id'] == timer['id'])
        assert completed['parent_id'] == timer['parent_id'] and completed['dependency_ids'] == timer['dependency_ids']
        assert decision['estimate']['remaining_ai']['case_starts_remaining'] == 0
        assert len(completed['runtime_observed']['requests']) == 2
        following, = [task for task in committed['tasks'] if task['state'] == 'waiting']
        assert following['id'] != timer['id'] and following['deadline'] == decision['next_trigger']['due_at_farm']
