import json
from copy import deepcopy
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.recovery_contracts import RecoveryCriteria, RecoveryObservation, RecoveryServiceReceipt
from backend.recovery_store import RecoveryConflict
from backend.replay_fixture import (
    InverterFault, InverterGap, InverterWindow, IrradianceReference, PortableReferenceWindow, ReplayFixture, WeatherGap,
)
from evaluation.sol16.measurement_scoring import score_measurement
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually, intent
from tests.test_manager_decisions import decision_reply
from tests.test_platform_diagnosis import answer_response, assessment, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, command, observations
from tests.test_soiling_loop import output_json

TARGET = 'WX-01:poa_east'
ACTION = 'sensor_recalibrate'


def biased_fixture(**overrides):
    return ReplayFixture(**({
        'clouds': False, 'weather_gaps': (), 'power_noise': 0,
        'poa_east': IrradianceReference(bias=-.30, noise=0),
        'poa_west': IrradianceReference(noise=0),
    } | overrides))


def sensor_policy(*, service_target=TARGET, close=True):
    async def proxy(request):
        body = json.loads(request.content)
        instructions = body['instructions']
        data = output_json(body)
        outputs = [item for item in body['input'] if item.get('type') == 'function_call_output']
        assert 'sensor_recalibration_effective' not in str(body['input'])
        if instructions.startswith('FARM MANAGER DECISION'):
            if not data:
                return tool_response(1, 'compare_action_options')
            facts = json.loads(body['input'][0]['content'])
            if facts['asset_id'] != 'WX-01':
                return answer_response(2, decision_reply(body, 'request_evidence'))
            if verification := facts.get('verification'):
                return answer_response(2, decision_reply(
                    body, 'close' if close else 'request_evidence', evidence_ids=verification['evidence_ids'][:1],
                    rationale='Resolve the measured channel disagreement only if the gate passes.',
                ))
            if facts.get('inspection_synthesis') and not facts.get('recovery_contract'):
                return answer_response(2, decision_reply(body, 'request_evidence'))
            action = ACTION if facts.get('recovery_contract') else 'sensor_check'
            estimate = data['data']
            option = next(row for row in estimate['options'] if row['id'] == f'{action}:{TARGET}')
            assert option['implemented'] and not option.get('unavailable_reason'), option
            return answer_response(2, decision_reply(body, option['id'], authorization={
                'target_id': service_target if action == ACTION else TARGET, 'quantity': 1,
                'quote_version': option['quote_version'], 'cost_cap_usd': option['quote_usd'],
                'expires_in_farm_minutes': 110, 'case_revision': estimate['case_revision'],
                'recovery_contract_id': option.get('recovery_contract_id'),
            }, rationale='Use the shared crew for this exact instrument and evidence requirement.'))
        if instructions.startswith('INSPECTION ORDER'):
            order = intent(body)
            if not data or order['inspection_type'] == ACTION and len(outputs) == 1:
                return tool_response(3 + len(outputs), 'request_inspection', json.dumps(order))
            original = output_json({'input': [outputs[0]]})
            assert original['data']['job_id'] == data['data']['job_id']
            return answer_response(5, {'job_id': data['data']['job_id']})
        if instructions.startswith(('INSPECTION INTERPRETATION', 'INSPECTION SYNTHESIS')):
            if not data:
                return tool_response(6, 'read_inspection_evidence')
            original = output_json({'input': [outputs[0]]})
            assert original['data']['images'] == []
            qualified = 'reference_difference' in original['data']['allowed_claim_assets']
            if instructions.startswith('INSPECTION SYNTHESIS') and qualified:
                if len(outputs) == 1:
                    return tool_response(7, 'get_recovery_inputs')
                if len(outputs) == 2:
                    draft, = data['data']['drafts']
                    return tool_response(8, 'register_recovery_contract', json.dumps(draft))
                assert data['status'] == 'ok', data
            return answer_response(9, {'evidence_id': original['evidence_id'],
                                       'disposition': 'scoped_observation' if qualified else 'inconclusive',
                                       'claims': [{'kind': 'reference_difference' if qualified else 'uncertain',
                                                   'asset_ids': [TARGET]}]})
        if instructions.startswith('Act as Platform Engineer. Interpret'):
            state = json.loads(body['input'][0]['content'].split('\n', 1)[1])['verification']
            return answer_response(10, {
                'contract_id': state['contract_id'], 'verdict_id': state['verdict_id'],
                'calculation_id': state['calculation']['id'], 'finding': state['allowed_finding'],
                'evidence_ids': [state['verdict_id']], 'next_test': next(iter(state['allowed_next_tests']), None),
            })
        if not data:
            checkpoint = json.loads(body['input'][0]['content'].split('\n', 1)[1])
            return tool_response(11, 'reconcile_meter' if checkpoint['category'] == 'telemetry' else 'reconcile_irradiance')
        result = assessment(data['evidence_id'])
        result['findings'] = (
            'Farm export is measured with incomplete individual inverter coverage. Compare an independent device reading.'
            if 'matched_intervals' in data['data'] else
            'Installed POA channels disagree. Request a co-located independent portable check.'
        )
        return answer_response(12, result)
    return proxy


def test_scoped_sensor_service_verifies_measurements_without_recovering_energy(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    fixture = biased_fixture()
    wall, control_wall = WallClock(), WallClock()
    app = create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                     platform_transport=httpx.MockTransport(sensor_policy()))
    control = create_app(tmp_path / 'control.sqlite3', monotonic=control_wall, replay_fixture=fixture,
                         platform_enabled=False, manager_enabled=False)
    with TestClient(app) as client, TestClient(control) as comparison:
        replay_to(client, wall, 512)
        case, = client.get('/api/cases').json()['cases']
        path = f"/api/cases/{case['id']}"

        def detail():
            return client.get(path).json()

        def work():
            return client.get(path + '/inspections').json()

        eventually(work, lambda view: len(view['jobs']) == 1)
        eventually(lambda: clock(client), lambda state: not state.get('diagnostic_hold_task_id'))
        replay_to(client, wall, 543)
        check, service = eventually(work, lambda view: len(view['jobs']) == 2, seconds=12)['jobs']
        assert (check['charged_usd'], service['reserved_usd']) == (80, 120)
        assert (service['target_id'], service['quote']['inspection_type'], service['quote']['farm_minutes']) == (
            TARGET, ACTION, 45,
        )
        contract = detail()['recovery'][0]['contract']
        assert contract['draft']['measurement'] == 'irradiance_channel_agreement'
        assert contract['draft']['service_target']['evidence_ids'] == [check['evidence']['id']]
        assert contract['n_eff_pre'] >= 10 and contract['pi_before'] == pytest.approx(.7, abs=.02)
        farm_time = datetime.fromisoformat(clock(client)['farm_time'])
        with pytest.raises(RecoveryConflict, match='exact completed service'):
            app.state.recovery.record_return(case['run_id'], contract['id'], RecoveryServiceReceipt(
                id=check['id'], asset_id=TARGET, attended_at=farm_time,
                work_completed_at=farm_time, returned_to_service_at=farm_time,
            ))
        eventually(lambda: clock(client), lambda state: not state.get('diagnostic_hold_task_id'))
        replay_to(client, wall, 589)
        returned = work()['jobs'][-1]
        assert returned['returned_at_farm'] == returned['completed_at_farm'] and returned['charged_usd'] == 120
        assert returned['service_comparison'] is None
        replay_to(comparison, control_wall, 589)
        for asset in ('GRID-01', 'B02-I03', 'FARM-01'):
            actual, unchanged = observations(client, asset), observations(comparison, asset)
            assert {key: row['value'] for key, row in actual.items()} == {
                key: row['value'] for key, row in unchanged.items()
            }
        actual, unchanged = observations(client, 'WX-01'), observations(comparison, 'WX-01')
        assert actual['poa_east']['value'] > unchanged['poa_east']['value'] * 1.4
        assert actual['poa_west']['value'] == unchanged['poa_west']['value']
        assert actual['ghi']['value'] == unchanged['ghi']['value']
        replay_to(client, wall, 608)
        closed = eventually(detail, lambda view: view['stage'] == 'resolved')
        record, = closed['recovery']
        assert record['service']['id'] == service['id']
        assert record['verdict']['window']['status'] == 'consistent'
        assert record['verdict']['window']['calculation']['pi_after'] == pytest.approx(1, abs=.02)
        assert record['interpretation']['verdict_id'] == record['verdict']['id']
        assert work()['incurred_case_usd'] == 200
        retained = detail()['recovery'][0]
        after = [row['sample'] for row in retained['verdict']['window']['post_evidence'] if row['pi'] is not None]
        assert len({row['farm_time'] for row in after}) == len(after) == 15
        sample = RecoveryObservation.model_validate(after[0])
        app.state.recovery.ingest(case['run_id'], observations=(sample,), contract_id=contract['id'])
        assert detail()['recovery'][0] == retained
        for alteration in ({'id': sample.id + ':retry'}, {'measured': sample.measured + 10}):
            with pytest.raises(RecoveryConflict, match='original job and committed readings'):
                app.state.recovery.ingest(case['run_id'], observations=(sample.model_copy(update=alteration),),
                                          contract_id=contract['id'])
        profile = client.get('/api/agents/platform_engineer/profile', params={'case_id': case['id']}).raise_for_status().json()
        fact, = profile['memory']['facts']
        assert (fact['result'], fact['action'], fact['affected_footprint'], fact['cause_status']) == (
            'consistent', ACTION, [TARGET], 'supported',
        )
        assert fact['calculation']['gain'] is None and fact['calculation']['restored_fraction'] is None
        history = client.get('/api/scenarios/healthy-day/history', params={
            'asset_ids': ['WX-01'], 'run_id': case['run_id'], 'from_tick': 594, 'through_tick': 608, 'limit': 15,
        }).raise_for_status().json()
        scored = score_measurement(closed, work(), history)
        assert all(scored.values()), scored
        altered = deepcopy(closed)
        rows = altered['recovery'][0]['verdict']['window']['post_evidence']
        rows.append(next(row for row in rows if row['pi'] is not None))
        assert not score_measurement(altered, work(), history)['distinct_verified_current_minutes']
        altered = deepcopy(closed)
        first_post = next(row['sample'] for row in altered['recovery'][0]['verdict']['window']['post_evidence']
                          if row['pi'] is not None)
        first_post['measured'] += 10
        first_pre = next(row['sample'] for row in altered['recovery'][0]['contract']['pre_evidence'] if row['pi'] is not None)
        first_pre['reference_pair']['independent'] = False
        altered_score = score_measurement(altered, work(), history)
        assert not altered_score['original_qualified_reference'] and not altered_score['distinct_verified_current_minutes']
        altered_work = deepcopy(work())
        altered_work['assignments'][-1]['case_id'] = 'other-case'
        altered_work['jobs'][-1]['service_comparison'] = {'delivered_export_delta_kw': 10}
        altered_score = score_measurement(closed, altered_work, history)
        assert not altered_score['scoped_verdict_and_action'] and not altered_score['measurement_only_cost_and_credit']
        assert command(client, 'reset', clock(client)).status_code == 200
        with pytest.raises(RecoveryConflict, match='different replay'):
            app.state.recovery.ingest(case['run_id'], observations=(sample,), contract_id=contract['id'])


@pytest.mark.parametrize('condition', ['wrong_target', 'ineffective', 'missing_follow_up', 'shared_portable'])
def test_sensor_service_abstains_when_observations_cannot_support_closure(tmp_path, monkeypatch, condition):
    scope_proxy(monkeypatch)
    windows = ()
    if condition in ('missing_follow_up', 'shared_portable'):
        windows = (PortableReferenceWindow(
            start_tick=588 if condition == 'missing_follow_up' else 510, end_tick=720,
            condition='unavailable' if condition == 'missing_follow_up' else 'shared_calibration',
        ),)
    fixture = biased_fixture(portable_reference_windows=windows, sensor_recalibration_effective=condition != 'ineffective')
    policy = sensor_policy(service_target='WX-01:poa_west' if condition == 'wrong_target' else TARGET)
    wall = WallClock()
    app = create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                     platform_transport=httpx.MockTransport(policy), recovery_criteria=RecoveryCriteria(expiry_minutes=25))
    with TestClient(app) as client:
        replay_to(client, wall, 512)
        case, = client.get('/api/cases').json()['cases']
        path = f"/api/cases/{case['id']}"

        def detail():
            return client.get(path).json()

        def work():
            return client.get(path + '/inspections').json()

        eventually(work, lambda view: len(view['jobs']) == 1)
        eventually(lambda: clock(client), lambda state: not state.get('diagnostic_hold_task_id'))
        replay_to(client, wall, 543)
        synthesis = eventually(detail, lambda view: any(task['kind'] == 'inspection_synthesis' and task['state'] == 'done'
                                                      for task in view['tasks']))
        if condition == 'shared_portable':
            assert not synthesis['recovery']
            check, = work()['jobs']
            assert check['charged_usd'] == 80 and check['evidence']['quality'] == 'inconclusive'
            assert all(not pair['independent'] and not pair['qualified'] for pair in check['evidence']['reference_pairs'])
        elif condition == 'wrong_target':
            eventually(detail, lambda view: any(
                task['kind'] == 'decision' and 'exact target footprint' in (task.get('last_outcome') or {}).get('detail', '')
                for task in view['tasks']
            ))
            assert work()['incurred_case_usd'] == 80 and len(work()['jobs']) == 1
            assert not detail()['recovery'][0]['service']
        else:
            eventually(work, lambda view: len(view['jobs']) == 2)
            eventually(lambda: clock(client), lambda state: not state.get('diagnostic_hold_task_id'))
            replay_to(client, wall, 589)
            assert work()['incurred_case_usd'] == 200
            replay_to(client, wall, 608 if condition == 'ineffective' else 614)
            settled = eventually(detail, lambda view: bool(view['recovery'][0]['interpretation']))
            result = settled['recovery'][0]['verdict']['window']
            assert result['status'] == 'inconclusive'
            if condition == 'ineffective':
                assert result['calculation']['pi_after'] == pytest.approx(.7, abs=.02)
                assert {item['rule'] for item in settled['evidence']} == {'reference_disagreement'}
            else:
                assert result['calculation']['n_eff_post'] == 0
                assert result['post_evidence'] and all(row['sample']['reference_pair']['reference']['value'] is None
                                                      for row in result['post_evidence'])
        assert detail()['stage'] != 'resolved'
        profile = client.get('/api/agents/platform_engineer/profile', params={'case_id': case['id']}).raise_for_status().json()
        assert not profile['memory']['facts']


def test_common_calibration_keeps_absolute_irradiance_unknown_and_preserves_local_alarm(tmp_path):
    common = IrradianceReference(bias=-.25, noise=0)
    fixture = biased_fixture(poa_east=common, poa_west=common, ghi=common, shared_installed_calibration=True,
                             inverter_faults=(InverterFault(asset_id='B02-I03', condition='cooling_restriction',
                                                            start_tick=516, end_tick=530),))
    wall = WallClock()
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 519)
        queue = client.get('/api/cases').json()
        cases = {case['category']: case for case in queue['cases']}
        assert set(cases) == {'reference', 'equipment'}
        refs = client.get(f"/api/cases/{cases['reference']['id']}").json()
        assert {(item['rule'], item['trusted_reference']) for item in refs['evidence']} == {('reference_inconclusive', None)}
        assert queue['meter_reconciliation']['measured_export_kw'] > 3800
        assert cases['equipment']['asset_id'] == 'B02-I03'
        assert observations(client, 'B02-I03')['ac_power']['value'] == 0
        assert queue['meter_reconciliation']['covered_inverters'] == 32
        equipment = client.get(f"/api/cases/{cases['equipment']['id']}").json()
        assert any(item['rule'] == 'alarm' for item in equipment['evidence'])
        assert all(len(case['tasks']) == 1 for case in (refs, equipment))


def test_alternative_geometry_and_spatial_clouds_preserve_local_measurements(tmp_path):
    from backend.observation_contracts import IrradiancePlane

    fixture = ReplayFixture(clouds=True, weather_gaps=(), poa_east_plane=IrradiancePlane(tilt_deg=20, azimuth_deg=90),
                            poa_east=IrradianceReference(noise=0), poa_west=IrradianceReference(noise=0))
    wall = WallClock()
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 598)
        weather = observations(client, 'WX-01')
        assert weather['poa_east']['irradiance_plane'] == {'tilt_deg': 20, 'azimuth_deg': 90}
        assert abs(weather['poa_east']['value'] - weather['poa_west']['value']) > 60
        assert not [case for case in client.get('/api/cases').json()['cases'] if case['category'] == 'reference']


def test_reference_disagreement_preserves_a_separate_supported_electrical_residual(tmp_path):
    fixture = biased_fixture(inverter_windows=(
        InverterWindow(asset_id='B02-I03', start_tick=515, end_tick=560, output_fraction=.65),
    ))
    wall = WallClock()
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 528)
        cases = {item['category']: item for item in client.get('/api/cases').json()['cases']}
        assert set(cases) == {'reference', 'equipment'}
        assert cases['reference']['asset_id'] == 'WX-01' and cases['equipment']['asset_id'] == 'B02-I03'
        assert cases['reference']['budget_id'] != cases['equipment']['budget_id']
        equipment = client.get(f"/api/cases/{cases['equipment']['id']}").json()
        assert len(equipment['tasks']) == 1
        assert any(row['rule'] == 'loss' and row['metrics']['measured_kw'] < row['metrics']['expected_kw']
                   for row in equipment['evidence'])


def test_sensor_watch_keeps_null_measurement_with_healthy_independent_export(tmp_path):
    fixture = biased_fixture(weather_gaps=(WeatherGap(channel='ghi', quality='missing', start_tick=510, end_tick=550),))
    wall = WallClock()
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 519)
        queue = client.get('/api/cases').json()
        case, = [item for item in queue['cases'] if item['category'] == 'reference']
        detail = client.get(f"/api/cases/{case['id']}").json()
        assert queue['meter_reconciliation']['measured_export_kw'] > 3800
        assert observations(client, 'WX-01')['ghi']['value'] is None
        assert all(item['trusted_reference'] is None for item in detail['evidence'])
        assert any(link.get('source_quality') == 'missing' and link['observed_at'] is None
                   for item in detail['evidence'] for link in item['samples'])


def book_service(client, wall):
    replay_to(client, wall, 512)
    case, = client.get('/api/cases').json()['cases']
    path = f"/api/cases/{case['id']}"

    def work():
        return client.get(path + '/inspections').json()

    eventually(work, lambda view: len(view['jobs']) == 1)
    eventually(lambda: clock(client), lambda state: not state.get('diagnostic_hold_task_id'))
    replay_to(client, wall, 543)
    _, service = eventually(work, lambda view: len(view['jobs']) == 2)['jobs']
    eventually(lambda: clock(client), lambda state: not state.get('diagnostic_hold_task_id'))
    return case, path, service


def test_restarted_sensor_window_retains_receipt_and_waits_for_explicit_alice_resume(tmp_path, monkeypatch):
    scope_proxy(monkeypatch)
    db = tmp_path / 'farm.sqlite3'
    fixture = biased_fixture()
    wall = WallClock()

    def app():
        return create_app(db, monotonic=wall, replay_fixture=fixture, manager_enabled=True,
                          platform_transport=httpx.MockTransport(sensor_policy()))

    with TestClient(app()) as client:
        case, path, service = book_service(client, wall)
        replay_to(client, wall, 589)
        assert client.get(path).json()['stage'] == 'awaiting_verification'
    with TestClient(app()) as resumed:
        paused = clock(resumed)
        assert paused['state'] == 'paused' and paused['restart_pending'] and paused['run_id'] == case['run_id']
        work = resumed.get(path + '/inspections').json()
        retained = work['jobs'][-1]
        assert retained['id'] == service['id'] and retained['charged_usd'] == 120 and not retained.get('recovery_problem')
        assert work['incurred_case_usd'] == 200
        assert command(resumed, 'resume', paused, persona='bob').status_code == 403
        assert command(resumed, 'resume', paused).status_code == 200
        replay_to(resumed, wall, 608)
        resolved = eventually(lambda: resumed.get(path).json(), lambda view: view['stage'] == 'resolved')
        assert resolved['recovery'][0]['service']['id'] == service['id']
        assert resumed.get(path + '/inspections').json()['incurred_case_usd'] == 200


@pytest.mark.parametrize('transition', ['stop', 'revoke'])
def test_sensor_order_and_follow_up_obey_current_scope(tmp_path, monkeypatch, transition):
    from backend.storage import connect
    from tests.test_case_steering import versions

    scope_proxy(monkeypatch)
    wall = WallClock()
    db = tmp_path / 'farm.sqlite3'
    app = create_app(db, monotonic=wall, replay_fixture=biased_fixture(), manager_enabled=True,
                     recovery_criteria=RecoveryCriteria(expiry_minutes=25),
                     platform_transport=httpx.MockTransport(sensor_policy()))
    with TestClient(app) as client:
        case, path, service = book_service(client, wall)
        if transition == 'stop':
            payload = {'command_id': 'stop-before-sensor-attendance', **versions(client, case['id'])}
            stopped = client.post(path + '/stop', json=payload)
            assert stopped.status_code == 200, stopped.text
            assert client.post(path + '/stop', json=payload).json() == stopped.json()
            replay_to(client, wall, 589)
            terminal = client.get(path + '/inspections').json()
            last = terminal['jobs'][-1]
            assert last['status'] == 'cancelled' and last['charged_usd'] == 0 and last['reserved_usd'] == 0
            assert terminal['incurred_case_usd'] == 80
            assert observations(client, 'WX-01')['poa_east']['value'] < .75 * observations(client, 'WX-01')['poa_west']['value']
            assert command(client, 'reset', clock(client)).status_code == 200
            assert client.post(path + '/stop', json=payload).status_code in (404, 409)
            replay_to(client, wall, 512)
            current, = client.get('/api/cases').json()['cases']
            assert current['budget_id'] == case['budget_id']
            assert any(hold['kind'] == 'user_stop' and not hold['released_at']
                       for hold in client.get(f"/api/cases/{current['id']}").json()['holds'])
        else:
            replay_to(client, wall, 589)
            assert client.get(path + '/inspections').json()['incurred_case_usd'] == 200
            with connect(db) as conn, conn:
                conn.execute("DELETE FROM demo_grants WHERE role = 'engineer' AND source_id = 'synthetic-telemetry'")
            assert client.get(path + '/inspections', params={'demo_persona_id': 'bob'}).status_code == 403
            replay_to(client, wall, 614)
            result = client.get(path).json()
            assert result['recovery'][0]['verdict']['window']['status'] == 'inconclusive'
            assert not result['recovery'][0]['verdict']['window']['checks'] and result['stage'] != 'resolved'
            assert client.get(path + '/inspections').json()['incurred_case_usd'] == 200


def test_whole_inverter_telemetry_gap_keeps_independent_grid_measurement(tmp_path):
    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_gaps=(
        InverterGap(asset_id='B02-I03', channel='telemetry', start_tick=512, end_tick=520, quality='missing'),
    ))
    wall = WallClock()
    with TestClient(create_app(tmp_path / 'farm.sqlite3', monotonic=wall, replay_fixture=fixture)) as client:
        replay_to(client, wall, 515)
        report = client.get('/api/cases').json()['meter_reconciliation']
        assert report['expected_export_kw'] is None and report['measured_export_kw'] > 3800
        assert report['inverter_exclusions'] == {'B02-I03': 'missing'}
        assert all(row['value'] is None and row['quality'] == 'missing' for row in observations(client, 'B02-I03').values())
