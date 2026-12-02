"""Evaluate the fixed observable diagnostic trace after execution."""

import gzip
import json
from evaluation.sol12.recordings import digest, git_blob
from evaluation.sol16.live_capture import MANIFEST
from evaluation.sol16.recordings import DESTINATION


def score_diagnostic(destination=DESTINATION):
    live = destination / 'live'
    capture = json.loads((live / 'capture.json').read_text())
    revision = capture['source_revision']
    frozen = git_blob(revision, str(MANIFEST))
    expected = json.loads(frozen)['nominated_run']
    ledger = json.loads(gzip.decompress((live / 'trace.json.gz').read_bytes()))
    wire = json.loads(gzip.decompress((live / 'responses-chain.json.gz').read_bytes()))
    history = json.loads((live / 'history.json').read_text())
    queue = json.loads((live / 'case-queue.json').read_text())
    detail, work = ledger['detail'], ledger['work']
    diagnostic, = [task for task in detail['tasks'] if task['kind'] == 'diagnostic']
    account = diagnostic['runtime_observed']
    requests, tools = account['requests'], account['tools']
    reads = [tool for tool in tools if tool['operation'] == expected['required_tool'] and tool['status'] == 'ok']
    cited = {item for hypothesis in diagnostic['assignee_account']['hypotheses'] for item in hypothesis['evidence_for']}
    last = reads[-1]['evidence']['minutes'][-1] if reads else {}
    response_ids = [turn.get('response', {}).get('id') for turn in wire]
    calls = [item for turn in wire for item in turn.get('response', {}).get('output', []) if item['type'] == 'function_call']
    results = {item['call_id']: item for turn in wire for item in turn['request']['input']
               if item.get('type') == 'function_call_output'}
    meter = queue['meter_reconciliation']
    gate = {
        'frozen_revision_matches': digest(frozen) == capture['source_versions'][str(MANIFEST)],
        'scoped_daylight_reference_case': detail['category'] == expected['expected_case_category']
        and detail['asset_id'] == expected['scope'] and history['dataset_id'] == detail['run_id'],
        'required_mcp_read_and_citation': bool(reads and reads[-1]['evidence_id'] in cited),
        'observable_suspect': last.get('suspect_channel') == expected['expected_suspect_channel'],
        'conservative_diagnostic_disposition': diagnostic['assignee_account']['disposition'] == 'inconclusive',
        'measured_export_retained': meter['measured_export_kw'] > 0 and meter['covered_inverters'] == meter['total_inverters'],
        'no_restorative_action_or_energy_verdict': not (detail['recovery'] or detail['decisions'] or work['jobs']),
        'observable_receipt_chain': response_ids == [row['response_id'] for row in requests]
        and [item['name'] for item in calls] == [tool['operation'] for tool in tools]
        and all(call['call_id'] in results for call in calls),
        'within_preregistered_bounds': len(requests) <= expected['max_model_requests'] and len(tools) <= expected['max_tools']
        and capture['wait_wall_seconds'] <= expected['max_wall_seconds'],
    }
    return {
        'run_id': expected['id'], 'source_revision': revision, 'checks': gate, 'passed': all(gate.values()),
        'denominators': {'live_diagnostics': 1, 'model_requests': len(requests), 'mcp_attempts': len(tools),
                         'irradiance_minutes': len(reads[-1]['evidence']['minutes']) if reads else 0,
                         'field_checks': 0, 'service_jobs': 0, 'verified_energy_kwh': None},
        'observable': {'meter_export_kw': meter['measured_export_kw'], 'configured_debit': capture['requests'],
                       'last_irradiance_comparison': last},
    }


if __name__ == '__main__':
    score = score_diagnostic()
    (DESTINATION / 'scores.v1.json').write_text(json.dumps(score, indent=2) + '\n')
    raise SystemExit(0 if score['passed'] else 1)
