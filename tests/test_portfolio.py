import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from tests.test_operations import answer, send, settled, transcript
from tests.test_platform_diagnosis import result_from, scope_proxy, tool_response
from tests.test_replay import clock

PORTFOLIO = '/api/portfolio'


def request_data(client, command_id):
    current = clock(client)
    return {'command_id': command_id, 'run_id': current['run_id'], 'replay_version': current['version']}


def test_report_is_a_scoped_bounded_manager_run(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        assert {tool['name'] for tool in body['tools']} == {'read_portfolio_record'}
        if len(requests) == 1:
            return tool_response(1, 'read_portfolio_record')
        assert result_from(body)['data']['charged_work_usd'] == 0
        return answer(2, 'No simulated work charges have been recorded for this interval.')

    with TestClient(create_app(tmp_path / 'farm.sqlite3', platform_enabled=False,
                               operations_transport=httpx.MockTransport(proxy))) as client:
        case_id = send(client, 'initial', intent='investigate', asset_id='B03').json()['case_id']
        before = client.get('/api/cases').json()
        tasks = client.get(f'/api/cases/{case_id}').json()['tasks']
        payload = request_data(client, 'read-report')
        response = client.post(PORTFOLIO + '/reports', json=payload)
        assert response.status_code == 202, response.text
        report = response.json()
        assert client.post(PORTFOLIO + '/reports', json=payload).json() == report
        assert report['unresolved_count'] == 1
        assert report['case_outcomes'][0]['lost_energy_kwh'] is None
        assert report['case_outcomes'][0]['recovered_energy_kwh'] is None
        turn = settled(client, report['explanation_task_id'])
        assert turn['task']['state'] == 'done', turn
        assert turn['reply']['actor_id'] == 'farm_manager'
        assert turn['runtime_observed']['tools'][0]['operation'] == 'read_portfolio_record'
        assert len(requests) == 2
        assert client.get(PORTFOLIO, params={'demo_persona_id': 'bob'}).json()['reports'] == [report]
        assert transcript(client, 'bob')[-1]['reply'] == turn['reply']
        assert client.get(PORTFOLIO, params={'demo_persona_id': 'farm_manager'}).status_code == 403
        assert client.get('/api/cases').json() == before
        assert client.get(f'/api/cases/{case_id}').json()['tasks'] == tasks
        assert client.get(f'/api/cases/{case_id}/inspections').json()['jobs'] == []


@pytest.mark.parametrize("expiry", [41, 42])
def test_reprioritization_keeps_attending_charge_and_rejects_concurrent_or_expired_schedule(tmp_path, monkeypatch, expiry):
    from concurrent.futures import ThreadPoolExecutor

    from backend.replay_fixture import InverterWindow, ReplayFixture
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import demo_request, eventually, workflow_proxy
    from tests.test_platform_diagnosis import settled as diagnostic_done
    from tests.test_replay import WallClock, command

    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=(), physical_case_cap_usd=80, physical_replay_cap_usd=160,
                            inverter_windows=(InverterWindow(asset_id='B02-I01', start_tick=510, end_tick=532, output_fraction=.65),
                                              InverterWindow(asset_id='B03-I01', start_tick=510, end_tick=532, output_fraction=.56)))
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture,
                               platform_transport=httpx.MockTransport(workflow_proxy), manager_enabled=False)) as client:
        replay_to(client, wall, 512)
        ids = {case['asset_id']: case['id'] for case in client.get('/api/cases').json()['cases']}
        first, second = ids['B02-I01'], ids['B03-I01']
        for case_id in (first, second):
            diagnostic_done(client, case_id)

        def field(case_id):
            return client.get(f'/api/cases/{case_id}/inspections').json()

        def reserve(case_id, target, *, action='ground_visual', expiry=120):
            case = client.get(f'/api/cases/{case_id}').json()
            payload = demo_request(client, case, action, target, queue_if_busy=True, expires_in_farm_minutes=expiry)
            response = client.post(f'/api/cases/{case_id}/inspections/demo-assignments', json=payload)
            assert response.status_code == 202, response.text
            assignment = response.json()
            return eventually(lambda: next((j for j in field(case_id)['jobs']
                                            if j['assignment_id'] == assignment['id']), None), bool)

        one = reserve(first, 'B02-I01', expiry=expiry)
        two = reserve(second, 'B03-I01')
        assert field(first)['remaining_replay_usd'] == 40

        def schedule(key, job, calendar):
            return {**request_data(client, key), 'resource': 'crew', 'expected_revision': calendar['revision'],
                    'first_job_id': job['id']}

        def calendar():
            return next(row for row in client.get(PORTFOLIO).json()['calendar'] if row['resource'] == 'crew')

        before = calendar()
        endpoint = PORTFOLIO + '/schedule'
        payload = schedule('prioritize-two', two, before)
        if expiry == 41:
            refused = client.post(endpoint, json=payload)
            assert refused.status_code == 409
            assert 'expires before the proposed completion' in refused.json()['detail']
            assert calendar() == before
            assert client.get(PORTFOLIO).json()['schedule_changes'] == []
            return
        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(lambda key: client.post(endpoint, json={**payload, 'command_id': key}),
                                         ['prioritize-two', 'concurrent']))
        assert sorted(item.status_code for item in responses) == [200, 409], [item.text for item in responses]
        winning_response = next(item for item in responses if item.status_code == 200)
        audit = winning_response.json()
        assert audit['actor_id'] == 'alice'
        assert [(c['job_id'], c['old_start_farm'], c['start_farm']) for c in audit['changes']] == [
            (two['id'], two['starts_at_farm'], one['starts_at_farm']),
            (one['id'], one['starts_at_farm'], two['starts_at_farm']),
        ]
        assert calendar()['revision'] > before['revision']
        assert [item['job_id'] for item in calendar()['reservations']] == [two['id'], one['id']]
        assert client.post(endpoint, json=schedule('late-edit', one, before)).status_code == 409
        assert client.post(endpoint, json=schedule('bob-edit', one, calendar()),
                           params={'demo_persona_id': 'bob'}).status_code == 403

        replay_to(client, wall, 513)
        assert field(second)['jobs'][0]['status'] == 'attending'
        live = calendar()
        assert client.post(endpoint, json=schedule('move-attending', two, live)).status_code == 409
        assert calendar() == live
        replay_to(client, wall, 533)
        completed, = field(second)['jobs']
        remaining, = field(first)['jobs']
        assert (completed['id'], completed['status'], completed['charged_usd'], completed['reserved_usd']) == (
            two['id'], 'completed', 60, 0,
        )
        assert (remaining['id'], remaining['status'], remaining['charged_usd'], remaining['reserved_usd']) == (
            one['id'], 'scheduled', 0, 60,
        )
        report = client.post(PORTFOLIO + '/reports', json=request_data(client, 'known-cost')).json()
        assert (report['charged_work_usd'], report['charged_job_count']) == (60, 1)
        assert [item['id'] for item in report['work_evidence']] == [two['id']]


def test_portfolio_ranks_two_case_decisions_with_original_caps_and_dedupes_telemetry(tmp_path, monkeypatch):
    from backend.replay_fixture import InverterWindow, ReplayFixture
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import eventually
    from tests.test_manager_decisions import decision_reply, use_manager
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=(), power_noise=0,
                            physical_case_cap_usd=70, physical_replay_cap_usd=100,
                            inverter_windows=(InverterWindow(asset_id='B02-I01', start_tick=510, end_tick=530, output_fraction=.65),
                                              InverterWindow(asset_id='B03-I01', start_tick=510, end_tick=530, output_fraction=.56)))
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                               platform_transport=httpx.MockTransport(use_manager(decision_reply)))) as client:
        replay_to(client, wall, 512)
        cases = client.get('/api/cases').json()['cases']
        assert len(cases) == 2
        for case in cases:
            eventually(lambda: client.get(f"/api/cases/{case['id']}").json(), lambda item: bool(item['decisions']))
        view = client.get(PORTFOLIO).json()
        priority = view['priority']
        assert priority['original_replay_cap_usd'] == priority['remaining_replay_usd'] == 100
        assert {item['budget_id'] for item in priority['cases']} == {case['budget_id'] for case in cases}
        assert all(item['cap_usd'] == 70 and item['incurred_usd'] == 0 for item in priority['cases'])
        assert priority['next_review_at_farm'].startswith('2026-12-03T')
        assert [item['economics']['net_usd'] for item in priority['ranked_options'][:2]] == [0, 0]
        assert all(item['option_id'] == 'wait' for item in priority['ranked_options'][:2])
        grounds = [item for item in priority['ranked_options'] if item['option_id'].startswith('ground_visual:')]
        assert len({item['case_id'] for item in grounds}) == 2
        assert all(item['economics']['net_usd'] == -60 and item['economics']['recoverable_export_kwh'] == 0
                   for item in grounds)
        assert any('allowance' in (item['blocked_reason'] or '') for item in priority['other_options'])
        assert client.get(PORTFOLIO, params={'demo_persona_id': 'bob'}).json()['calendar'] is None
        replay_to(client, wall, 513)
        assert client.get(PORTFOLIO).json()['priority']['id'] == priority['id']


def test_crossed_day_and_cadence_coalesce_on_duplicate_signals(tmp_path, monkeypatch):
    from datetime import timedelta

    from backend.portfolio_priorities import on_replay_commit
    from backend.replay import read_clock, site_for_replay
    from backend.storage import connect

    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) % 2 == 1:
            return tool_response(1, 'read_portfolio_record')
        assert result_from(body)['data']['kind'] == 'daily'
        return answer(2, 'Daily simulated work cost is USD 0.')

    path = tmp_path / 'farm.sqlite3'
    with TestClient(create_app(path, platform_enabled=False, operations_transport=httpx.MockTransport(proxy))) as client:
        send(client, 'elapsed-case', intent='investigate', asset_id='B03')
        first = client.get(PORTFOLIO).json()['priority']
        with connect(path) as db, db:
            db.execute('BEGIN IMMEDIATE')
            committed = read_clock(db, site_for_replay(db))
            # SOL-11 owns the clock driver. Deliver its before/after commit signal explicitly.
            elapsed = committed.model_copy(update={'tick': committed.tick + 1440,
                                                    'farm_time': committed.farm_time + timedelta(hours=24)})
            on_replay_commit(db, committed, elapsed)
            on_replay_commit(db, committed, elapsed)
        view = client.get(PORTFOLIO).json()
        day, = view['reports']
        assert day['kind'] == 'daily'
        assert day['id'] == 'daily:1'
        assert view['priority']['trigger'] == 'cadence'
        assert view['priority']['id'] != first['id']
        assert view['priority']['next_review_at_farm'] == '2026-12-04T09:43:00+08:00'
        assert day['unresolved_count'] == 1
        assert (day['from_farm'], day['through_farm']) == (
            '2026-12-02T09:43:00+08:00', '2026-12-03T01:13:00+08:00',
        )
        completed = settled(client, day['explanation_task_id'])
        assert completed['request']['actor_kind'] == 'system'
        assert completed['request']['actor_id'] == 'report_scheduler'
        assert completed['task']['state'] == 'done', completed
        assert len(requests) == 2

    from tests.test_events import replay, serve

    with serve(create_app(path, platform_enabled=False)) as port:
        events = replay(port, 'bob')
        published = [row for row in events if row['kind'] == 'portfolio.changed']
        assert [row['payload']['record_kind'] for row in published] == ['priority', 'priority', 'daily']
        assert all(row['audience'] == 'workspace' for row in published)
        assert published[-1]['payload']['record_id'] == day['id']
