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
        request_evidence, = report['case_outcomes'][0]['evidence']
        assert request_evidence['author_id'] == 'alice'
        assert request_evidence['source_id'] == 'operations-group'
        assert request_evidence['evidence_kind'] == 'operator_report'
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


@pytest.mark.parametrize("expiry", [51, 52])
def test_reprioritization_keeps_attending_charge_and_rejects_concurrent_or_expired_schedule(tmp_path, monkeypatch, expiry):
    from concurrent.futures import ThreadPoolExecutor

    from backend.replay_fixture import InverterWindow, ReplayFixture
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import demo_request, eventually, workflow_proxy
    from tests.test_platform_diagnosis import settled as diagnostic_done
    from tests.test_replay import WallClock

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

        one = reserve(first, 'B02-I01-M01', action='string_current_clamp', expiry=expiry)
        two = reserve(second, 'B03-I01')
        assert field(first)['remaining_replay_usd'] == 20
        ranked = client.get(PORTFOLIO).json()['priority']['ranked_reservations']
        assert [(item['option_id'], item['economics']['net_usd']) for item in ranked] == [
            (two['id'], -60), (one['id'], -80),
        ]

        def schedule(key, job, calendar):
            return {**request_data(client, key), 'resource': 'crew', 'expected_revision': calendar['revision'],
                    'first_job_id': job['id']}

        def calendar():
            return next(row for row in client.get(PORTFOLIO).json()['calendar'] if row['resource'] == 'crew')

        before = calendar()
        endpoint = PORTFOLIO + '/schedule'
        payload = schedule('prioritize-two', two, before)
        if expiry == 51:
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
            (one['id'], one['starts_at_farm'], '2026-12-02T10:07:00+08:00'),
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
            one['id'], 'scheduled', 0, 80,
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
            eventually(lambda case=case: client.get(f"/api/cases/{case['id']}").json(), lambda item: bool(item['decisions']))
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
        requests.append(request)
        raise AssertionError("A scheduled ledger report should not make a provider request.")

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
        assert day['explanation_task_id'] is None
        assert not any(turn['task'] for turn in transcript(client))
        assert requests == []


    from tests.test_events import replay, serve

    with serve(create_app(path, platform_enabled=False)) as port:
        events = replay(port, 'bob')
        published = [row for row in events if row['kind'] == 'portfolio.changed']
        assert [row['payload']['record_kind'] for row in published] == ['priority', 'priority', 'daily']
        assert all(row['audience'] == 'workspace' for row in published)
        assert published[-1]['payload']['record_id'] == day['id']


def test_revoked_group_source_hides_portfolio_artifacts_and_explanations(tmp_path, monkeypatch):
    from backend.storage import connect
    from tests.test_events import replay, serve

    scope_proxy(monkeypatch)
    calls = []

    async def proxy(request):
        body = json.loads(request.content)
        calls.append(body)
        if len(calls) == 1:
            return tool_response(1, 'read_portfolio_record')
        return answer(2, 'Scoped report output.')

    path = tmp_path / 'farm.sqlite3'
    with TestClient(create_app(path, platform_enabled=False, operations_transport=httpx.MockTransport(proxy))) as client:
        report = client.post(PORTFOLIO + '/reports', json=request_data(client, 'before-revocation')).json()
        turn = settled(client, report['explanation_task_id'])
        assert turn['task']['state'] == 'done'
        unrelated = send(client, 'retained-normal-chat', 'An unrelated group exchange.',
                         mentions=['platform_engineer']).json()
        assert settled(client, unrelated['task_id'])['task']['state'] == 'done'
        with connect(path) as db, db:
            db.execute("DELETE FROM demo_grants WHERE role = 'engineer' AND source_id = 'synthetic-telemetry'")
        assert client.get(PORTFOLIO, params={'demo_persona_id': 'bob'}).status_code == 403
        assert client.get(PORTFOLIO).status_code == 403
        assert all(item['accepted']['task_id'] != report['explanation_task_id'] for item in transcript(client, 'bob'))
        assert any(item['request']['text'] == 'An unrelated group exchange.' for item in transcript(client, 'bob'))

    with serve(create_app(path, platform_enabled=False)) as port:
        for persona in ('alice', 'bob'):
            events = replay(port, persona)
            assert not any(row['kind'] == 'portfolio.changed' or
                           row['payload'].get('task_id') == report['explanation_task_id'] for row in events)


def test_sol11_solar_days_commit_once_without_interrupting_skip(tmp_path, monkeypatch):
    from backend.replay_fixture import ReplayFixture
    from tests.test_idle_replay import until_clock
    from tests.test_replay import WallClock, command

    # Calendar reports commit at midnight without using the role runtime.
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('OPENAI_BASE_URL', raising=False)
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=WallClock(), platform_enabled=False,
                               replay_fixture=ReplayFixture(clouds=False, weather_gaps=()))) as client:
        assert command(client, 'start', clock(client)).status_code == 200
        for expected_tick, report_count in ((1830, 1), (3270, 2), (4320, 3)):
            start = clock(client)
            start_tick = start['tick']
            assert command(client, 'skip', start).status_code == 200
            reached = until_clock(client, lambda value, start_tick=start_tick: value.get('last_skip', {}).get('from_tick') == start_tick)
            assert reached['tick'] == expected_tick
            reports = client.get(PORTFOLIO).json()['reports']
            assert len(reports) == report_count
            assert len({report['id'] for report in reports}) == report_count
        assert [report['id'] for report in reports] == ['daily:3', 'daily:2', 'daily:1']
        assert [report['through_farm'] for report in reversed(reports)] == [
            '2026-12-03T01:13:00+08:00', '2026-12-04T01:13:00+08:00', '2026-12-05T01:13:00+08:00',
        ]
        assert transcript(client) == []
        assert command(client, 'reset', clock(client)).status_code == 200
        assert client.get(PORTFOLIO).json()['reports'] == []


def test_verified_recovery_report_distinguishes_energy_and_export_from_actual_charges(tmp_path, monkeypatch):
    from backend.replay_fixture import soiling_demo
    from tests.test_inspection_jobs import eventually
    from tests.test_soiling_recovery_evidence import book_service
    from tests.test_replay import WallClock
    from tests.test_soiling_loop import soiling_proxy

    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = soiling_demo(power_noise=0)
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                               platform_transport=httpx.MockTransport(soiling_proxy([])))) as client:
        path, jobs, _ = book_service(client, wall)
        wall.seconds += 1050 - clock(client)['tick']
        case = eventually(lambda: client.get(path).json(), lambda item: item['stage'] == 'resolved', seconds=20)
        before = jobs()
        report = client.post(PORTFOLIO + '/reports', json=request_data(client, 'verified-report')).json()
        assert (report['charged_work_usd'], report['charged_job_count'], report['unresolved_count']) == (1080, 2, 0)
        outcome, = report['case_outcomes']
        assert outcome['recovery_asset_id'] == 'B02'
        assert outcome['recovery_boundary'] == 'AC'
        assert outcome['export_comparison_asset_id'] == 'B02'
        assert outcome['lost_energy_kwh'] > 0 and outcome['recovered_energy_kwh'] > 0
        assert outcome['recovered_minutes'] == 15
        assert outcome['restored_fraction'] >= .8
        comparison = before['jobs'][-1]['service_comparison']
        assert outcome['measured_incremental_export_kw'] == comparison['delivered_export_delta_kw']
        assert outcome['measured_incremental_export_kw'] != outcome['recovered_energy_kwh']
        assert {fact['id'] for fact in report['work_evidence']} == {job['id'] for job in before['jobs']}
        assert case['recovery'][0]['verdict']['id'] in [fact['id'] for fact in outcome['evidence']]
        assert 'inspection-media' not in json.dumps(report)
        assert jobs() == before
        assert client.get(path).json()['tasks'] == case['tasks']


def test_current_priority_tracks_exact_forecast_expiry_and_material_alarm(tmp_path, monkeypatch):
    from backend.manager_contracts import PlanningForecast, PlanningPolicy
    from backend.replay_fixture import InverterWindow, ReplayFixture
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import eventually
    from tests.test_manager_decisions import decision_reply, use_manager
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=(), power_noise=0, inverter_windows=(
        InverterWindow(asset_id='B02-I01', start_tick=510, end_tick=516, output_fraction=.65),
        InverterWindow(asset_id='B02-I01', start_tick=516, end_tick=519, tripped=True),
    ))
    forecast = PlanningForecast(source_id='issued-weather', quality='usable',
                                issued_at='2026-12-02T09:40:00+08:00', valid_through='2026-12-02T09:48:00+08:00')
    calls = []
    driver = use_manager(decision_reply)

    async def proxy(request):
        calls.append(json.loads(request.content)['instructions'])
        return await driver(request)

    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                               manager_policy=PlanningPolicy(forecast=forecast),
                               platform_transport=httpx.MockTransport(proxy))) as client:
        replay_to(client, wall, 512)
        case, = client.get('/api/cases').json()['cases']
        detail = lambda: client.get(f"/api/cases/{case['id']}").json()
        original = eventually(detail, lambda result: len(result['decisions']) == 1)['decisions'][0]
        priority = lambda: client.get(PORTFOLIO).json()['priority']
        initial = priority()
        assert any(item['option_id'] == 'ground_visual:B02-I01' for item in initial['ranked_options'])
        replay_to(client, wall, 514)
        assert priority()['id'] == initial['id']
        replay_to(client, wall, 515)
        expired = priority()
        assert expired['id'] != initial['id']
        assert expired['farm_time'] == forecast.valid_through.isoformat()
        assert any(item['option_id'] == 'ground_visual:B02-I01' and 'expired' in item['blocked_reason']
                   for item in expired['other_options'])
        replay_to(client, wall, 516)
        alarm = priority()
        assert alarm['id'] != expired['id']
        assert any(item['rule'] == 'alarm' for item in detail()['evidence'])
        assert any(item['option_id'] == 'ground_visual:B02-I01' and 'New equipment evidence' in item['blocked_reason']
                   for item in alarm['other_options'])
        replay_to(client, wall, 517)
        outage = priority()  # The second zero reading qualifies a separate material signal.
        assert outage['id'] != alarm['id']
        replay_to(client, wall, 518)
        assert priority()['id'] == outage['id']
        assert detail()['decisions'] == [original] and len(calls) == 4


@pytest.mark.parametrize("action", ["cleaning_block", "cleaning_test_section"])
def test_booked_cleaning_keeps_original_comparison_after_later_wait_and_move(tmp_path, monkeypatch, action):
    from backend.replay_fixture import InverterWindow, soiling_demo
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import demo_request, eventually
    from tests.test_manager_decisions import decision_reply
    from tests.test_soiling_loop import output_json, soiling_proxy
    from tests.test_replay import WallClock
    from tests.test_platform_diagnosis import answer_response

    scope_proxy(monkeypatch)
    wall = WallClock()
    fixture = soiling_demo(power_noise=0).model_copy(update={'inverter_windows': (
        InverterWindow(asset_id='B03-I01', start_tick=531, end_tick=533, tripped=True),
    )})
    standard = soiling_proxy([], action=action)

    async def proxy(request):
        body = json.loads(request.content)
        if body['instructions'].startswith('FARM MANAGER DECISION'):
            checkpoint = json.loads(body['input'][0]['content'])
            if checkpoint['case_stage'] == 'awaiting_work' or checkpoint['asset_id'] == 'B03-I01':
                return (answer_response(61, decision_reply(body)) if output_json(body)
                        else tool_response(60, 'compare_action_options'))
        return await standard(request)

    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                               platform_transport=httpx.MockTransport(proxy))) as client:
        replay_to(client, wall, 514)
        case, = client.get('/api/cases').json()['cases']
        path = f"/api/cases/{case['id']}"
        inspect = lambda: client.get(path + '/inspections').json()
        eventually(inspect, lambda item: len(item['jobs']) == 1)
        replay_to(client, wall, 531)
        other, = [c for c in client.get('/api/cases').json()['cases'] if c['asset_id'] == 'B03-I01']
        other_path = f"/api/cases/{other['id']}"
        eventually(lambda: client.get(other_path).json(), lambda item: len(item['decisions']) == 1)
        replay_to(client, wall, 540)
        cleaning = eventually(inspect, lambda item: len(item['jobs']) == 2)['jobs'][-1]
        assert cleaning['quote']['inspection_type'] == action and cleaning['status'] == 'scheduled'
        detail = lambda: client.get(path).json()
        original = detail()['decisions'][-1]
        prioritized = lambda: next(item for item in client.get(PORTFOLIO).json()['priority']['ranked_reservations']
                                   if item['option_id'] == cleaning['id'])
        before = prioritized()
        assert before['economics']['recoverable_export_kwh'] > (60_000 if action == 'cleaning_block' else 0)
        assert before['economics']['net_usd'] == pytest.approx(5151.69 if action == 'cleaning_block' else -82.73, abs=.01)

        updated = client.post(path + '/decisions', json={
            **request_data(client, 'reconsider-booked'), 'case_revision': detail()['revision'],
        })
        assert updated.status_code == 202, updated.text
        wait = eventually(detail, lambda item: len(item['decisions']) == 3)['decisions'][-1]
        assert wait['option_id'] == 'wait'
        after = prioritized()
        assert after['economics'] == before['economics']
        assert after['estimate_id'] == original['estimate_id']

        if action == 'cleaning_test_section':
            payload = demo_request(client, client.get(other_path).json(), 'ground_visual', 'B03-I01', queue_if_busy=True)
            booked = client.post(other_path + '/inspections/demo-assignments', json=payload)
            assert booked.status_code == 202, booked.text
            other_job = eventually(lambda: client.get(other_path + '/inspections').json(),
                                   lambda item: len(item['jobs']) == 1)['jobs'][0]
            crew = next(slot for slot in client.get(PORTFOLIO).json()['calendar'] if slot['resource'] == 'crew')
            changed = client.post(PORTFOLIO + '/schedule', json={
                **request_data(client, 'move-cleaning'), 'resource': 'crew',
                'expected_revision': crew['revision'], 'first_job_id': other_job['id'],
            })
            assert changed.status_code == 200, changed.text
            audit = next(item for item in changed.json()['changes'] if item['job_id'] == cleaning['id'])
            assert audit['estimate_id'] == original['estimate_id']
            assert audit['before_economics'] == before['economics']
            assert audit['after_economics']['id'] == original['option_id']
            assert 0 < audit['after_economics']['recoverable_export_kwh'] != before['economics']['recoverable_export_kwh']
            assert audit['after_economics']['future_cost_usd'] == cleaning['quote']['cost_usd']


@pytest.mark.parametrize("missing", [False, True])
def test_report_counts_only_aligned_outage_minutes(tmp_path, missing):
    from backend.replay_fixture import InverterGap, InverterWindow, ReplayFixture
    from backend.storage import connect
    from tests.test_case_queue import replay_to
    from tests.test_replay import WallClock

    wall = WallClock()
    fixture = ReplayFixture(
        clouds=False, weather_gaps=(), power_noise=0,
        inverter_windows=(InverterWindow(asset_id='B02-I01', start_tick=510, end_tick=515, tripped=True),),
        inverter_gaps=(InverterGap(asset_id='B02-I01', channel='ac_power', start_tick=510, end_tick=515, quality='missing'),) if missing else (),
    )
    path = tmp_path / 'farm.sqlite3'
    with TestClient(create_app(path, monotonic=wall, replay_fixture=fixture, platform_enabled=False)) as client:
        replay_to(client, wall, 514)
        if not missing:
            # Retain an overlapping ordinary-loss observation in the same
            # minute, as could exist in an imported detector ledger.
            with connect(path) as db, db:
                db.execute("""
                    INSERT INTO case_evidence
                    SELECT case_id, tick, 'loss', subject, asset_id, json_set(record, '$.rule', 'loss')
                    FROM case_evidence WHERE rule = 'unexpected_zero' AND asset_id = 'B02-I01' AND tick = 511
                """)
        report = client.post(PORTFOLIO + '/reports', json=request_data(client, 'outage-report')).json()
        outcome = next(item for item in report['case_outcomes'] if item['asset_id'] == 'B02-I01')
        if missing:
            assert (outcome['lost_energy_kwh'], outcome['lost_minutes']) == (None, 0)
        else:
            assert outcome['loss_boundary'] == 'AC'
            assert outcome['lost_minutes'] == 5
            assert outcome['lost_energy_kwh'] == pytest.approx(10.853, abs=.001)
            assert all(fact['id'].split(':')[2] == 'unexpected_zero' for fact in outcome['evidence'])
        assert outcome['loss_window_minutes'] == 5


def test_derived_history_and_context_follow_current_group_grants(tmp_path, monkeypatch):
    from backend.storage import connect
    from tests.test_events import replay, serve
    from tests.test_operations import MESSAGES

    scope_proxy(monkeypatch)
    path = tmp_path / 'farm.sqlite3'
    marker = 'Scoped report value 713.'
    report_message_id = None

    async def proxy(request):
        body = json.loads(request.content)
        tools = {tool['name'] for tool in body['tools']}
        outputs = [item for item in body['input'] if item.get('type') == 'function_call_output']
        if 'read_portfolio_record' in tools:
            return answer(2, marker) if outputs else tool_response(1, 'read_portfolio_record')
        current = body['input'][-1].get('content', '')
        if outputs:
            matches = result_from(body)['data']['matches']
            return answer(4, matches[0][-1]['text'] if matches else 'No accessible excerpt.')
        context = json.dumps(body['input'])
        if 'Otherwise unrelated' in context:
            return answer(7, 'Ordinary visible chat.')
        if 'Summarize the preceding conversation' in json.dumps(current):
            assert marker in context
            return answer(6, 'Derived again: ' + marker)
        return tool_response(3, 'search_history', json.dumps({'message_id': report_message_id}))

    def grant(allow):
        with connect(path) as db, db:
            if allow:
                db.execute("""
                    INSERT INTO demo_grants
                    SELECT workspace_id, 'engineer', 'farm-inspection', 'synthetic-telemetry'
                    FROM demo_personas WHERE id = 'bob'
                """)
            else:
                db.execute("DELETE FROM demo_grants WHERE role = 'engineer' AND source_id = 'synthetic-telemetry'")

    with serve(create_app(path, platform_enabled=False, operations_transport=httpx.MockTransport(proxy))) as port:
        with httpx.Client(base_url=f'http://127.0.0.1:{port}') as client:
            report = client.post(PORTFOLIO + '/reports', json=request_data(client, 'transitive-report')).json()
            direct = settled(client, report['explanation_task_id'])
            report_message_id = direct['request']['id']
            follow = settled(client, send(client, 'derive', 'Search for the scoped report.').json()['task_id'])
            assert follow['reply']['text'] == marker
            assert marker in json.dumps(follow['runtime_observed']['tools'][0]['evidence'])
            by_context = settled(client, send(client, 'context-only', 'Summarize the preceding conversation.').json()['task_id'])
            assert marker in by_context['reply']['text']
            plain = settled(client, send(client, 'ordinary', 'Otherwise unrelated chat.',
                                         mentions=['platform_engineer']).json()['task_id'])
            ids = [turn['request']['id'] for turn in (direct, follow, by_context, plain)]
            params = [('demo_persona_id', 'bob'), *(('message_ids', key) for key in ids)]

            def visible():
                return client.get(MESSAGES, params=params).json()['turns']

            assert visible() == [direct, follow, by_context, plain]
            original_events = replay(port, 'bob')
            before_derived = min(e['id'] for e in original_events if e['entity_id'] == ids[1]) - 1
            assert any(marker in json.dumps(event) for event in original_events if event['entity_id'] == ids[1])
            grant(False)
            assert client.get(PORTFOLIO, params={'demo_persona_id': 'bob'}).status_code == 403
            assert visible() == [plain]
            assert transcript(client, 'bob') == [plain]
            denied = settled(client, send(client, 'hidden-exact', 'Search for the scoped report.').json()['task_id'])
            assert denied['reply']['text'] == 'No accessible excerpt.'
            assert marker not in json.dumps(denied)
            resumed = replay(port, 'bob', last_id=before_derived)
            assert not any(event['entity_id'] in ids[:3] or marker in json.dumps(event) for event in resumed)
            assert any(event['entity_id'] == ids[-1] for event in resumed)
            grant(True)
            assert visible() == [direct, follow, by_context, plain]
            assert any(marker in json.dumps(event) for event in replay(port, 'bob', last_id=before_derived))

    # Restore the ledger as it existed before source dependencies were stored.
    with connect(path) as db, db:
        db.execute("DROP TABLE conversation_source_uses")
    grant(False)
    with serve(create_app(path, platform_enabled=False)) as port:
        with httpx.Client(base_url=f'http://127.0.0.1:{port}') as client:
            assert client.get(MESSAGES, params=params).json()['turns'] == [plain]
            assert not any(marker in json.dumps(event) for event in replay(port, 'bob', last_id=before_derived))
            grant(True)
            assert client.get(MESSAGES, params=params).json()['turns'] == [direct, follow, by_context, plain]


def test_current_priority_quarantines_expired_restored_authorization(tmp_path, monkeypatch):
    from backend.replay_fixture import InverterWindow, ReplayFixture
    from backend.storage import connect
    from tests.test_case_queue import replay_to
    from tests.test_inspection_jobs import demo_request, eventually, workflow_proxy
    from tests.test_platform_diagnosis import settled as diagnostic_done
    from tests.test_replay import WallClock

    scope_proxy(monkeypatch)
    path = tmp_path / 'farm.sqlite3'
    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=(
        InverterWindow(asset_id='B02-I01', start_tick=510, end_tick=532, output_fraction=.65),
        InverterWindow(asset_id='B03-I01', start_tick=510, end_tick=532, output_fraction=.65),
    ))
    with TestClient(create_app(path, monotonic=wall, replay_fixture=fixture,
                               platform_transport=httpx.MockTransport(workflow_proxy), manager_enabled=False)) as client:
        replay_to(client, wall, 512)
        jobs = []
        for case in client.get('/api/cases').json()['cases']:
            detail = diagnostic_done(client, case['id'])
            endpoint = f"/api/cases/{case['id']}/inspections"
            request = demo_request(client, detail, 'ground_visual', case['asset_id'], queue_if_busy=True)
            assert client.post(endpoint + '/demo-assignments', json=request).status_code == 202
            jobs.append(eventually(lambda endpoint=endpoint: client.get(endpoint).json(), lambda view: bool(view['jobs']))['jobs'][0])
        eventually(lambda: clock(client), lambda view: not view.get('diagnostic_hold_task_id'))
        replay_to(client, wall, 513)
        first, future = jobs
        prior = client.get(PORTFOLIO).json()
        assert [item['option_id'] for item in prior['priority']['ranked_reservations']] == [future['id']]

        # Restore a legacy pending reservation whose grant expires before its
        # stored future slot. Normal booking refuses this inconsistency.
        with connect(path) as db, db:
            db.execute("""
                UPDATE inspection_assignments SET record = json_set(record, '$.expires_at_farm', ?) WHERE id = ?
            """, ('2026-12-02T09:47:00+08:00', future['assignment_id']))
        assert client.get(PORTFOLIO).json()['priority_stale']
        replay_to(client, wall, 514)
        view = client.get(PORTFOLIO).json()
        assert not view['priority_stale'] and view['priority']['id'] != prior['priority']['id']
        assert view['priority']['ranked_reservations'] == []
        assert any(item['option_id'] == future['id'] and 'original authorization' in item['blocked_reason']
                   for item in view['priority']['other_options'])
        crew = next(row for row in view['calendar'] if row['resource'] == 'crew')
        assert [item['job_id'] for item in crew['reservations']] == [first['id'], future['id']]
        replay_to(client, wall, 515)
        assert client.get(PORTFOLIO).json()['priority']['id'] == view['priority']['id']
