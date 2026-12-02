import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.replay_fixture import IrradianceReference, ReplayFixture
from tests.test_case_queue import replay_to
from tests.test_inspection_jobs import eventually, intent
from tests.test_manager_decisions import decision_reply
from tests.test_platform_diagnosis import answer_response, assessment, scope_proxy, tool_response
from tests.test_replay import WallClock, clock, observations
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
            return tool_response(11, 'reconcile_irradiance')
        result = assessment(data['evidence_id'])
        result['findings'] = 'Installed POA channels disagree. Request a co-located independent portable check.'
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
