"""Record one bounded, diagnosis-only Responses/MCP execution through the local CLI Proxy."""

import gzip
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from stat import S_IMODE
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

import httpx
from agents import set_trace_processors
from dotenv import dotenv_values

from backend.api import create_app
from backend.field_ops_model import ProxySettings
from backend.platform_config import PlatformLimits
from backend.platform_model import PlatformTrace
from evaluation.sol12.live_capture import LocalSpans, RecordedRunner, write_ledger
from evaluation.sol12.recordings import digest, git_blob, versions
from evaluation.sol13.live_capture import save, usage
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_inspection_jobs import eventually
from tests.test_replay import WallClock, clock
from tests.test_sensor_comms import biased_fixture

MANIFEST = Path('evaluation/sol16/frozen.v1.json')


def main():
    credentials = Path('root.env')
    if S_IMODE(credentials.stat().st_mode) != 0o600 or not check_output(['git', 'check-ignore', 'root.env'], text=True).strip():
        raise SystemExit('Use the ignored root.env in mode 0600.')
    settings = dotenv_values(credentials, interpolate=False)
    for key in ('OPENAI_BASE_URL', 'OPENAI_API_KEY'):
        os.environ[key] = settings[key]
    if ProxySettings.load() is None:
        raise SystemExit('Local CLI Proxy settings are unavailable.')
    if check_output(['git', 'status', '--porcelain'], text=True).strip():
        raise SystemExit('Commit the exact capture source before opening the proxy.')
    revision = check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    expected = json.loads(MANIFEST.read_text())['nominated_run']
    destination = Path(os.environ['SOLAR_SOL16_CAPTURE_DIR'])
    destination.mkdir(parents=True, exist_ok=False)
    limits = PlatformLimits(root_turns=expected['max_model_requests'], root_tools=expected['max_tools'],
                            root_seconds=expected['max_wall_seconds'])
    sources = {**versions(revision), **{path: digest(git_blob(revision, path)) for path in (
        str(MANIFEST), 'evaluation/sol16/live_capture.py', 'tests/test_sensor_comms.py', 'backend/replay_fixture.py',
        'backend/detector_references.py', 'backend/platform_reads.py', 'backend/platform_runtime.py',
        'backend/platform_model.py', 'backend/solar_mcp.py', 'backend/observation_contracts.py',
    )}}
    wire = []

    class CapturedTrace(PlatformTrace):
        async def outgoing(self, request):
            await super().outgoing(request)
            body = json.loads(request.content)
            visible = [item for item in body['input'] if item.get('type') != 'reasoning']
            omitted = len(body['input']) - len(visible)
            wire.append({'request': body | {'input': visible}, 'omitted_opaque_reasoning_items': omitted})

        def terminal(self, event, audit_batch):
            wire[-1]['response'] = {
                'id': event.response.id, 'status': event.response.status,
                'output': [item.model_dump(mode='json') for item in event.response.output
                           if item.type in ('message', 'function_call')],
            }
            return super().terminal(event, audit_batch)

    logging.disable(logging.CRITICAL)
    spans = LocalSpans()
    set_trace_processors([spans])
    wall = WallClock()
    with (TemporaryDirectory() as directory, patch('backend.platform_runtime.Runner', RecordedRunner),
          patch('backend.platform_runtime.PlatformTrace', CapturedTrace)):
        app = create_app(Path(directory) / 'farm.sqlite3', monotonic=wall, replay_fixture=biased_fixture(),
                         platform_enabled=True, manager_enabled=False, replay_mode='interactive', platform_limits=limits)
        with serve(app) as port, httpx.Client(base_url=f'http://127.0.0.1:{port}', timeout=10) as client:
            start = monotonic()
            current = replay_to(client, wall, expected['diagnostic_through_tick'])
            queue = client.get('/api/cases').raise_for_status().json()
            case, = queue['cases']
            path = f"/api/cases/{case['id']}"

            def read():
                return client.get(path).raise_for_status().json()

            outcome = 'capture interrupted'
            try:
                detail = eventually(read, lambda view: view['tasks'][0]['state'] in ('done', 'blocked', 'cancelled'),
                                    seconds=expected['max_wall_seconds'] + 5)
                outcome = detail['tasks'][0]['last_outcome']['status']
            finally:
                duration = monotonic() - start
                detail = read()
                work = client.get(path + '/inspections').raise_for_status().json()
                history = client.get('/api/scenarios/healthy-day/history', params={
                    'asset_ids': ['WX-01', 'GRID-01', 'B02-I03', 'CTRL-01'], 'run_id': current['run_id'],
                    'from_tick': expected['first_committed_tick'], 'through_tick': current['tick'], 'limit': 5,
                }).raise_for_status().json()
                write_ledger(destination, detail, work)
                events = [event for event in replay(port) if event['payload'].get('run_id') == current['run_id']]
                save(destination, 'sse-events.json', events)
                save(destination, 'sdk-spans.json', {'sdk': 'openai-agents', 'traces': spans.traces, 'spans': spans.spans})
                save(destination, 'history.json', history)
                save(destination, 'case-queue.json', queue)
                serialized = json.dumps(wire, separators=(',', ':')).encode()
                (destination / 'responses-chain.json.gz').write_bytes(gzip.compress(serialized, mtime=0))
                final = clock(client)
                save(destination, 'capture.json', {
                    'source_revision': revision, 'source_versions': sources, 'outcome': outcome,
                    'clock': 'Interactive replay with injected wall time and public HTTP start. Diagnostic clock held.',
                    'clock_start_tick': expected['first_committed_tick'], 'clock_last_observed_tick': final['tick'],
                    'farm_elapsed_minutes': final['tick'] - expected['first_committed_tick'],
                    'wait_wall_seconds': round(duration, 3), 'captured_at': datetime.now(UTC).isoformat(),
                    'requests': usage(detail), 'configured': {'root_tools': limits.root_tools, 'root_turns': limits.root_turns,
                                                               'root_seconds': limits.root_seconds},
                    'images': [], 'field_jobs': len(work['jobs']),
                })
    secret = settings['OPENAI_API_KEY'].encode()
    for artifact in destination.iterdir():
        content = artifact.read_bytes()
        if artifact.suffix == '.gz':
            content = gzip.decompress(content)
        if secret in content:
            raise SystemExit('Credential material detected in capture; keep it private.')
    print(outcome)


if __name__ == '__main__':
    main()
