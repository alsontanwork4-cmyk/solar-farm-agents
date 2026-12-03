from datetime import datetime, timedelta

import httpx
from fastapi.testclient import TestClient

import backend.replay as replay_module
from backend.api import create_app
from backend.replay_fixture import soiling_demo
from tests.test_case_queue import replay_to
from tests.test_idle_replay import set_mode, until_clock
from tests.test_inspection_jobs import eventually
from tests.test_platform_diagnosis import scope_proxy
from tests.test_replay import WallClock, clock, command
from tests.test_soiling_loop import soiling_proxy, start_soiling


def fields(record, *keys):
    return {key: record[key] for key in keys}


def minute_history(client, run_id, first, last):
    frames = []
    for start in range(first, last + 1, 120):
        response = client.get('/api/scenarios/soiling-recovery/history', params={
            'run_id': run_id, 'from_tick': start, 'limit': 120, 'through_tick': last,
            'asset_ids': ['GRID-01', 'B02-I01', 'B02-I01-M04', 'WX-01'],
        })
        assert response.status_code == 200, response.text
        frames.extend(response.json()['frames'])
    assert [frame['tick'] for frame in frames] == list(range(first, last + 1))
    for frame in frames:
        for sample in frame['observations']:
            sample.pop('arrived_at')
    return frames


def run_cleaning(db, driver, verdict_tick=None, *, end_at_verdict=False):
    wall = WallClock()
    app = create_app(db, monotonic=wall, replay_mode='interactive', replay_fixture=soiling_demo(),
                     platform_transport=httpx.MockTransport(soiling_proxy([])), manager_enabled=True)
    with TestClient(app) as client:
        _, path, work = start_soiling(client, wall)
        job = eventually(work, lambda view: len(view['jobs']) == 2)['jobs'][-1]
        current = until_clock(client, lambda item: 'diagnostic_hold_task_id' not in item)
        assert current['tick'] == 540
        if driver == 'interactive':
            remaining = datetime.fromisoformat(job['due_at_farm']) - datetime.fromisoformat(current['farm_time'])
            due_tick = current['tick'] + remaining // timedelta(minutes=1)
            replay_to(client, wall, due_tick)
            replay_to(client, wall, verdict_tick)
        else:
            if driver == 'adaptive':
                current = set_mode(client, current, driver)
            for expected in ('resource_event', 'resource_event', 'verification_eligible', 'verification_ready'):
                start_tick = current['tick']
                if driver == 'adaptive':
                    wall.seconds += 1
                else:
                    skipped = command(client, 'skip', current)
                    assert skipped.status_code == 200, skipped.text
                current = until_clock(client, lambda item, start_tick=start_tick: item.get('last_skip', {}).get('from_tick') == start_tick)
                reasons = [expected]
                if end_at_verdict and expected == 'verification_ready':
                    reasons.append('scenario_end')
                assert current['last_skip']['reasons'] == reasons
                assert current['last_skip']['trigger'] == driver

        detail = eventually(lambda: client.get(path).json(), lambda item: item['stage'] == 'resolved', seconds=15)
        recovered = clock(client)
        assert recovered['state'] == ('finished' if end_at_verdict else 'running')
        history = minute_history(client, recovered['run_id'], 510, recovered['tick'])
        last = {sample['channel']: sample['value'] for sample in history[-1]['observations'] if sample['asset_id'] == 'GRID-01'}
        energy = sum(sample['value'] for frame in history for sample in frame['observations']
                     if sample['asset_id'] == 'GRID-01' and sample['channel'] == 'interval_energy')
        assert abs(energy - last['energy']) < .0003
        ledger = work()
        jobs = [fields(job, 'status', 'quote', 'target_id', 'starts_at_farm', 'due_at_farm', 'charged_usd',
                       'returned_at_farm', 'service_comparison') for job in ledger['jobs']]
        assert ledger['incurred_case_usd'] == 1080 and ledger['reserved_case_usd'] == 0
        assert jobs[-1]['service_comparison']['physical_dc_delta_kw'] > 300
        record, = detail['recovery']
        verdict = record['verdict']
        window = verdict['window']
        assert window['status'] == 'recovered' and window['calculation']['n_eff_post'] == 15
        assert verdict['trigger'] == 'ready' and verdict['verified_at'] == recovered['farm_time'] < record['expires_at']
        evidence = [(row['pi'], row['reasons'], fields(row['sample'], 'farm_time', 'measured', 'expected',
                     'poa_wm2', 'poa_origin', 'correlation_group')) for row in window['post_evidence']]
        return recovered['tick'], history, jobs, evidence, {
            key: value for key, value in window['calculation'].items() if key != 'id'
        }


def test_fixed_rate_adaptive_and_manual_have_identical_soiling_history_and_evidence(tmp_path, monkeypatch, record_property):
    scope_proxy(monkeypatch)
    adaptive = run_cleaning(tmp_path / 'adaptive.sqlite3', 'adaptive')
    assert run_cleaning(tmp_path / 'fixed.sqlite3', 'interactive', adaptive[0]) == adaptive
    assert run_cleaning(tmp_path / 'manual.sqlite3', 'manual') == adaptive
    record_property('equivalent_history_frames', len(adaptive[1]))
    record_property('recovered_tick', adaptive[0])
    record_property('restored_fraction', adaptive[4]['restored_fraction'])


def test_final_minute_eligible_evidence_wins_over_scenario_end(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    # End this controlled scenario on the established fifteenth qualifying minute.
    monkeypatch.setattr(replay_module, 'END_TICK', 925)
    tick, _, _, evidence, _ = run_cleaning(tmp_path / 'final.sqlite3', 'manual', end_at_verdict=True)
    assert tick == 925
    qualified = [sample for pi, _, sample in evidence if pi is not None]
    assert len(qualified) == 15
    assert qualified[-1]['farm_time'] == '2026-12-02T16:38:00+08:00'
