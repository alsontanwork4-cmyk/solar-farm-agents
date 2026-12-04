import asyncio
from contextlib import contextmanager
from datetime import datetime, timedelta
from threading import Event
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.manager_contracts import PlanningForecast, PlanningPolicy, PublishedRain
from backend.platform_config import PlatformLimits
from backend.replay_fixture import ExportWindow, InverterWindow, ReplayFixture, soiling_demo
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_inspection_jobs import demo_request, eventually, workflow_proxy
from tests.test_manager_decisions import decision_reply, use_manager
from tests.test_platform_diagnosis import FIXTURE, scope_proxy
from tests.test_replay import SCENARIO, WallClock, clock, command
from tests.test_soiling_loop import soiling_proxy, start_soiling


# Skipping overnight to sunrise simulates about 1,300 farm minutes: about 11 s locally and over 20 s on CI runners.
SUNRISE_SKIP_SECONDS = 60


def until_clock(client, predicate, timeout=20):
    deadline = monotonic() + timeout
    while monotonic() < deadline:
        current = clock(client)
        if predicate(current):
            return current
        sleep(.02)
    raise AssertionError(current)


def test_manual_skip_stops_at_first_fault_before_tomorrow(tmp_path):
    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=(
        InverterWindow(asset_id='B02-I03', start_tick=650, end_tick=651, tripped=True),
    ))
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=WallClock(), replay_fixture=fixture)) as client:
        ready = clock(client)
        started = command(client, 'start', ready).json()
        accepted = command(client, 'skip', started)
        assert accepted.status_code == 200, accepted.text
        assert command(client, 'skip', started).status_code == 409
        stopped = until_clock(client, lambda item: item.get('last_skip') is not None)
        assert stopped['tick'] == 650
        assert stopped['last_skip'] == {
            'trigger': 'manual', 'from_tick': 510, 'through_tick': 650,
            'from_farm_time': '2026-12-02T09:43:00+08:00', 'through_farm_time': '2026-12-02T12:03:00+08:00',
            'reasons': ['detector_case'],
        }
        assert clock(client) == stopped
        queue = client.get('/api/cases').json()['cases']
        assert [(case['asset_id'], case['onset_tick']) for case in queue] == [('B02-I03', 650)]
        frames = client.get(f'{SCENARIO}/history', params={'from_tick': 647, 'limit': 5}).json()['frames']
        assert [frame['tick'] for frame in frames] == [647, 648, 649, 650]


def test_next_solar_day_keeps_history_and_interval_energy(tmp_path):
    wall = WallClock()
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall,
                               replay_fixture=ReplayFixture(clouds=False, weather_gaps=()))) as client:
        started = command(client, 'start', clock(client)).json()
        assert command(client, 'skip', started).status_code == 200
        sunrise = until_clock(client, lambda item: item.get('last_skip') is not None)
        assert sunrise['tick'] == 1830
        assert sunrise['state'] == 'running'
        assert sunrise['solar_time'] == '06:30'
        assert sunrise['farm_time'] == '2026-12-03T07:43:00+08:00'
        assert sunrise['last_skip']['reasons'] == ['sunrise']

        def history(start, limit, dataset='run'):
            response = client.get(f'{SCENARIO}/history', params={
                'dataset': dataset, 'from_tick': start, 'limit': limit, 'asset_ids': ['GRID-01', 'WX-01'],
            })
            assert response.status_code == 200, response.text
            return response.json()

        def sample(frame, name):
            return next(item['value'] for item in frame['observations'] if item['channel'] == name)

        civil_eve, civil_midnight = history(1366, 2)['frames']
        solar_eve, solar_midnight = history(1439, 2)['frames']
        assert civil_midnight['farm_time'] == '2026-12-03T00:00:00+08:00'
        assert civil_midnight['solar_time'] == '22:47'
        assert solar_midnight['farm_time'] == '2026-12-03T01:13:00+08:00'
        assert solar_midnight['solar_time'] == '00:00'
        overnight_storage = sample(solar_midnight, 'energy')
        assert overnight_storage > 0
        assert all(sample(frame, 'energy') == overnight_storage for frame in (civil_eve, civil_midnight, solar_eve))
        wall.seconds = 120
        until_clock(client, lambda item: item['tick'] == 1950)
        morning = history(1949, 2)['frames']
        assert morning[-1]['solar_time'] == '08:30'
        assert morning[-1]['farm_time'] == '2026-12-03T09:43:00+08:00'
        assert sample(morning[-1], 'poa_east') > 400
        assert sample(morning[-1], 'ghi') > 300
        assert abs(sample(morning[-1], 'energy') - sample(morning[0], 'energy')
                   - sample(morning[-1], 'interval_energy')) < .000002
        assert history(1830, 1, 'calibration') == {
            'dataset': 'calibration', 'dataset_id': 'healthy-calibration-2026-12-01', 'frames': [],
        }

        def manual_from(now):
            assert command(client, 'skip', now).status_code == 200
            return until_clock(client, lambda item: item.get('last_skip', {}).get('from_tick') == now['tick'])

        day_three = manual_from(clock(client))
        assert day_three['tick'] == 3270 and day_three['last_skip']['reasons'] == ['sunrise']
        finished = manual_from(day_three)
        assert finished['state'] == 'finished' and finished['tick'] == 4320
        assert finished['last_skip']['reasons'] == ['scenario_end']
        assert command(client, 'resume', finished).status_code == 409


def test_skip_stop_keeps_ticking_when_wall_time_moves_as_it_commits(tmp_path, monkeypatch):
    import backend.replay as replay_module

    wall = WallClock()
    real_connect = replay_module.connect
    observed = []

    @contextmanager
    def connect_then_observe(path):
        with real_connect(path) as db:
            yield db
        if observed:
            return
        with real_connect(path) as db:
            stop = db.execute("SELECT last_skip FROM replay_idle").fetchone()
        if stop and stop[0]:
            # A client sees the committed stop and moves wall time on before the driver schedules its next tick.
            observed.append(stop[0])
            wall.seconds += 1

    monkeypatch.setattr(replay_module, 'connect', connect_then_observe)
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall,
                               replay_fixture=ReplayFixture(clouds=False, weather_gaps=()))) as client:
        started = command(client, 'start', clock(client)).json()
        assert command(client, 'skip', started).status_code == 200
        sunrise = until_clock(client, lambda item: item.get('last_skip') is not None)
        assert sunrise['tick'] == 1830 and observed
        assert until_clock(client, lambda item: item['tick'] > sunrise['tick'], timeout=5)['tick'] == 1831


def set_mode(client, current, mode):
    response = client.put(f"/api/scenarios/{current['scenario_id']}/mode", json={
        'run_id': current['run_id'], 'version': current['version'], 'mode': mode,
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_paused_platform_step_releases_barrier_and_reuses_original_budget(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    first, cancelled = Event(), Event()
    calls = []

    async def provider(request):
        calls.append(request)
        if len(calls) == 1:
            first.set()
            try:
                await asyncio.sleep(30)
            finally:
                cancelled.set()
        return await workflow_proxy(request)

    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=FIXTURE,
                               platform_transport=httpx.MockTransport(provider), platform_limits=PlatformLimits(case_starts=1))) as client:
        started = command(client, 'start', clock(client)).json()
        assert command(client, 'skip', started).status_code == 200
        assert first.wait(5)
        held = clock(client)
        case, = client.get('/api/cases').json()['cases']
        detail = lambda: client.get(f"/api/cases/{case['id']}").json()
        task = detail()['tasks'][0]
        assert task['state'] == 'running' and task['id'] == held['diagnostic_hold_task_id']
        assert command(client, 'skip', held).status_code == 409
        wall.seconds += 120
        assert clock(client)['tick'] == 514
        paused = command(client, 'pause', held).json()
        assert paused['state'] == 'paused' and 'diagnostic_hold_task_id' not in paused
        assert cancelled.wait(3)
        parked = detail()['tasks'][0]
        assert parked['id'] == task['id'] and parked['state'] == 'waiting'
        assert parked['deadline'] == task['deadline'] and parked['checkpoint'] == task['checkpoint']
        wall.seconds += 120
        assert command(client, 'resume', paused).status_code == 200
        completed = eventually(detail, lambda item: item['tasks'][0]['state'] == 'done')['tasks'][0]
        assert completed['id'] == task['id'] and completed['deadline'] == task['deadline']
        assert len(completed['runtime_observed']['requests']) == 3
        released = clock(client)
        assert 'diagnostic_hold_task_id' not in released and released['tick'] == 514
        wall.seconds += 1
        until_clock(client, lambda item: item['tick'] == 515)


def test_stalled_model_times_out_after_skip_on_wall_time(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    started, cancelled = Event(), Event()

    async def provider(_request):
        started.set()
        try:
            await asyncio.sleep(30)
        finally:
            cancelled.set()

    limits = PlatformLimits(inactivity_seconds=1, request_seconds=2, root_seconds=1)
    app = create_app(tmp_path / 'farm.sqlite3', replay_fixture=FIXTURE, monotonic=wall,
                     platform_transport=httpx.MockTransport(provider), platform_limits=limits)
    with TestClient(app) as client:
        assert command(client, 'skip', command(client, 'start', clock(client)).json()).status_code == 200
        assert started.wait(5)
        held = clock(client)
        assert held['last_skip']['through_tick'] == held['tick'] == 514
        assert held['last_skip']['reasons'] == ['detector_case']
        assert held.get('diagnostic_hold_task_id')
        wall.seconds += 86_400
        assert command(client, 'skip', held).status_code == 409
        assert cancelled.wait(3)
        released = until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)
        assert released == {key: value for key, value in held.items() if key != 'diagnostic_hold_task_id'}
        case, = client.get('/api/cases').json()['cases']
        task = client.get(f"/api/cases/{case['id']}").json()['tasks'][0]
        assert task['last_outcome']['code'] == 'timeout'
        assert len(task['runtime_observed']['requests']) == 1
        wall.seconds += 1
        until_clock(client, lambda item: item['tick'] == 515)


@pytest.mark.parametrize('interrupt', ['pause', 'restart'])
def test_mid_skip_interruption_keeps_last_committed_tick(tmp_path, interrupt):
    path = tmp_path / 'farm.sqlite3'
    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=())
    def app():
        return create_app(path, monotonic=wall, replay_fixture=fixture)

    with TestClient(app()) as client:
        initial = command(client, 'start', clock(client)).json()
        assert command(client, 'skip', initial).status_code == 200
        moving = until_clock(client, lambda item: item['tick'] >= 522 and item.get('skipping') == 'manual')
        if interrupt == 'pause':
            paused = command(client, 'pause', moving).json()
            assert paused['last_skip']['reasons'] == ['paused']
            assert paused['tick'] == paused['last_skip']['through_tick']
            assert moving['tick'] <= paused['tick'] < 1830
            wall.seconds += 2000
            assert clock(client) == paused

    wall.seconds += 2000
    with TestClient(app()) as client:
        saved = clock(client)
        assert saved['run_id'] == moving['run_id'] and saved['state'] == 'paused'
        assert moving['tick'] <= saved['tick'] < 1830
        assert 'skipping' not in saved
        assert saved['last_skip']['reasons'] == ['paused' if interrupt == 'pause' else 'restarted']
        assert saved['last_skip']['from_tick'] == 510
        assert saved['last_skip']['through_tick'] == saved['tick']
        assert command(client, 'resume', saved).json()['tick'] == saved['tick']
        wall.seconds += 1
        until_clock(client, lambda item: item['tick'] == saved['tick'] + 1)


def test_default_manager_deadline_competes_with_new_case_and_expires_public_forecast(tmp_path, monkeypatch, record_property):
    scope_proxy(monkeypatch)
    wall = WallClock()
    # The first loss qualifies at 16:02 solar. An independent trip is injected
    # exactly 24 hours later when the earlier Manager decision falls due.
    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=(
        InverterWindow(asset_id='B02-I03', start_tick=960, end_tick=2500, output_fraction=.65),
        InverterWindow(asset_id='B04-I01', start_tick=2402, end_tick=2403, tripped=True),
    ))
    deadline = '2026-12-03T17:15:00+08:00'
    forecast = PlanningForecast(source_id='public-demo-forecast', quality='usable',
                                issued_at='2026-12-02T17:00:00+08:00', valid_through=deadline,
                                rain=(PublishedRain(at_farm='2026-12-03T10:00:00+08:00', partial_cleaning=(0, .2, .4)),))
    db = tmp_path / 'farm.sqlite3'
    app = create_app(db, monotonic=wall, replay_fixture=fixture, replay_mode='adaptive', manager_enabled=True,
                     manager_policy=PlanningPolicy(forecast=forecast),
                     platform_transport=httpx.MockTransport(use_manager(decision_reply)))
    with TestClient(app) as client:
        replay_to(client, wall, 962)
        original, = client.get('/api/cases').json()['cases']
        assert original['asset_id'] == 'B02-I03'
        detail = lambda: client.get(f"/api/cases/{original['id']}").json()
        first_view = eventually(detail, lambda item: len(item['decisions']) == 1)
        initial, = first_view['decisions']
        timer, = [task for task in first_view['tasks'] if task['manager_trigger'] == 'reconsideration']
        assert initial['next_trigger']['due_at_farm'] == deadline
        assert initial['next_trigger']['reconsider_minutes'] == 1440
        assert initial['estimate']['forecast']['source_id'] == 'public-demo-forecast'
        assert initial['estimate']['modeled_rain'][0]['hour'] == 16.75
        assert initial['estimate']['repeating_profile'][5]['available_kw'] == 0
        assert initial['estimate']['repeating_profile'][18]['available_kw'] > 0
        until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)
        wall.seconds += 1
        sunrise = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == ['sunrise'], timeout=SUNRISE_SKIP_SECONDS)
        assert sunrise['tick'] == 1830
        wall.seconds += 1
        endpoint = until_clock(client, lambda item: item.get('last_skip', {}).get('through_tick') == 2402)
        assert endpoint['last_skip']['reasons'] == ['detector_case', 'manager_decision']
        now = eventually(detail, lambda item: len(item['decisions']) == 2)
        decision = now['decisions'][-1]
        assert decision['task_id'] == timer['id'] and timer['deadline'] == deadline
        assert decision['decided_at_farm'] == decision['estimate']['issued_at_farm'] == deadline
        assert decision['estimate']['forecast'] is None
        assert decision['estimate']['modeled_rain'] == [{'hour': 48, 'cleaning_fraction': [0, 0, .45]}]
        assert decision['estimate']['repeating_profile'][18]['available_kw'] > 0
        assert clock(client)['tick'] == 2402
        assert any(item['asset_id'] == 'B04-I01' and item['onset_tick'] == 2402
                   for item in client.get('/api/cases').json()['cases'])
        record_property('manager_stop_tick', endpoint['tick'])
        record_property('manager_farm_deadline', deadline)

    with serve(create_app(db, monotonic=wall)) as port:
        events = replay(port)
        skip, = [event for event in events if event['kind'] == 'scenario.skipped' and event['farm_time'] == deadline]
        assert skip['payload']['replay']['last_skip'] == endpoint['last_skip']
        assert skip['wall_time'] != deadline
        new = replay(port, 'bob', last_id=skip['id'] - 1)
        assert [event['id'] for event in new if event['kind'] == 'scenario.skipped'] == [skip['id']]


def test_skip_yields_to_manager_before_a_pending_inspection_completes(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    wall = WallClock()
    app = create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=FIXTURE, manager_enabled=True,
                     manager_policy=PlanningPolicy(version='sol11-inspection-control', reconsider_minutes=5),
                     platform_transport=httpx.MockTransport(use_manager(decision_reply)))
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case, = client.get('/api/cases').json()['cases']
        path = f"/api/cases/{case['id']}"
        detail = lambda: client.get(path).json()
        work = lambda: client.get(path + '/inspections').json()
        first = eventually(detail, lambda item: len(item['decisions']) == 1)
        request = demo_request(client, first, 'drone_rgb', 'B02')
        assert client.post(path + '/inspections/demo-assignments', json=request).status_code == 202
        job, = eventually(work, lambda item: bool(item['jobs']))['jobs']
        start = until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)
        assert command(client, 'skip', start).status_code == 200
        attendance = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == ['resource_event'])
        assert attendance['tick'] == 515 and attendance['farm_time'] == job['starts_at_farm']
        assert command(client, 'skip', attendance).status_code == 200
        next_clock = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == ['manager_decision'])
        assert next_clock['tick'] == 519
        assert work()['jobs'][0]['status'] == 'attending'
        second = eventually(detail, lambda item: len(item['decisions']) == 2)['decisions'][-1]
        assert second['decided_at_farm'] == first['decisions'][0]['next_trigger']['due_at_farm']
        assert clock(client)['tick'] == 519


@pytest.mark.parametrize('expires', [False, True])
def test_afternoon_cleaning_advances_to_next_day_verification(tmp_path, monkeypatch, expires, record_property):
    scope_proxy(monkeypatch)
    wall = WallClock()
    preset = soiling_demo(power_noise=0, export_limits=(
        ExportWindow(start_tick=740, end_tick=2300 if expires else 1111, limit_kw=2000),
    ))
    fixture = preset.model_copy(update={'string_windows': tuple(
        row.model_copy(update={'end_tick': 2500}) for row in preset.string_windows
    )})
    db = tmp_path / 'farm.sqlite3'
    app = create_app(db, monotonic=wall, replay_fixture=fixture,
                     platform_transport=httpx.MockTransport(soiling_proxy([], verdict='inconclusive' if expires else 'recovered')),
                     manager_enabled=True)
    with TestClient(app) as client:
        case, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view['jobs']) == 2)['jobs'][-1]
        start = until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)
        assert start['scenario_id'] == 'soiling-recovery'
        assert start['mode'] == 'interactive'
        assert set_mode(client, start, 'adaptive')['mode'] == 'adaptive'
        wall.seconds += 1
        attended = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == ['resource_event'])
        assert attended['farm_time'] == job['starts_at_farm']
        wall.seconds += 1
        from_tick = attended['tick']
        if expires:
            moving = until_clock(client, lambda item: item.get('skipping') == 'adaptive' and item['tick'] > attended['tick'])
            def stop_order():
                return client.post(path + f"/inspections/{job['assignment_id']}/stop", params={'demo_persona_id': 'bob'}, json={
                    'run_id': case['run_id'], 'replay_version': moving['version'],
                })

            stop = stop_order()
            assert stop.status_code == 204, stop.text
            stopped = clock(client)
            assert stopped['last_skip']['reasons'] == ['stopped']
            assert stopped['last_skip']['from_tick'] == attended['tick']
            assert moving['tick'] <= stopped['tick'] < attended['tick'] + 240
            assert work()['jobs'][-1]['status'] == 'attending'
            from_tick = stopped['tick']
            wall.seconds += 1
            until_clock(client, lambda item: item.get('skipping') == 'adaptive' and item['tick'] > from_tick)
            assert stop_order().status_code == 204
        returned = until_clock(client, lambda item: item.get('last_skip', {}).get('from_tick') == from_tick)
        assert returned['farm_time'] == job['due_at_farm']
        assert returned['last_skip']['trigger'] == 'adaptive'
        assert returned['last_skip']['reasons'] == ['resource_event']
        assert work()['incurred_case_usd'] == 1080 and work()['reserved_case_usd'] == 0

        wall.seconds += 1
        sunrise = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == ['sunrise'], timeout=SUNRISE_SKIP_SECONDS)
        assert sunrise['tick'] == 1830
        assert sunrise['last_skip']['from_tick'] == returned['tick']
        wall.seconds += 1
        if not expires:
            eligible = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == ['verification_eligible'])
            assert eligible['tick'] > sunrise['tick']
            wall.seconds += 1
        reason = 'verification_expired' if expires else 'verification_ready'
        endpoint = until_clock(client, lambda item: item.get('last_skip', {}).get('reasons') == [reason], timeout=35)
        result = eventually(lambda: client.get(path).json(), lambda view: len(view['decisions']) == 3, seconds=15)
        record, = result['recovery']
        verdict = record['verdict']
        deadline = datetime.fromisoformat(returned['farm_time']) + timedelta(days=1)
        assert datetime.fromisoformat(record['expires_at']) == deadline
        assert verdict['verified_at'] == endpoint['farm_time']
        evidence = verdict['window']['post_evidence']
        accepted = [row['sample'] for row in evidence if row['pi'] is not None]
        record_property('return_tick', returned['tick'])
        record_property('first_eligible_tick', eligible['tick'] if not expires else 'none')
        record_property('verification_stop_tick', endpoint['tick'])
        record_property('verification_farm_time', endpoint['farm_time'])
        record_property('eligible_count', len(accepted))
        if expires:
            assert endpoint['tick'] == returned['tick'] + 1440
            assert verdict['trigger'] == 'expired'
            assert verdict['window']['status'] == 'inconclusive'
            assert not accepted
            assert any('ac_curtailment' in row['reasons'] for row in evidence)
            assert any('untrusted_poa' in row['reasons'] for row in evidence)
            assert any('0 of 15' in text for text in verdict['window']['limitations'])
            assert result['stage'] == 'decision_ready'
            assert any(hold['actor_id'] == 'bob' and hold['released_at'] is None for hold in result['holds'])
            now = until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)
            set_mode(client, now, 'interactive')
            wall.seconds += 1
            until_clock(client, lambda item: item['tick'] == endpoint['tick'] + 1)
            assert client.get(path).json()['recovery'][0]['verdict'] == verdict
        else:
            assert result['stage'] == 'resolved'
            assert verdict['window']['status'] == 'recovered'
            assert len(accepted) == 15
            assert accepted[0]['farm_time'] == eligible['farm_time']
            assert accepted[-1]['farm_time'] == endpoint['farm_time']
            assert all(row['farm_time'].startswith('2026-12-03') and row['poa_origin']['source_id'] == 'synthetic-telemetry'
                       for row in accepted)
    with serve(create_app(db, monotonic=wall)) as port:
        verdict_event, = [event for event in replay(port) if event['kind'] == f"case.verification_window_{verdict['trigger']}"]
        assert verdict_event['farm_time'] == endpoint['farm_time']
        assert verdict_event['payload']['recovery_verdict_id'] == verdict['id']
