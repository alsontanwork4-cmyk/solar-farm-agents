"""Index the frozen SOL-16 diagnostic archive with exact source and artifact hashes."""

import json
from pathlib import Path

from evaluation.sol12.recordings import link

DESTINATION = Path('backend/recordings/sol16')
ARTIFACTS = {
    'trace.json.gz': 'case_ledger', 'sse-events.json': 'events', 'sdk-spans.json': 'sdk_spans',
    'capture.json': 'capture_metadata', 'history.json': 'public_history', 'case-queue.json': 'case_queue',
    'responses-chain.json.gz': 'responses_chain',
}


def write_index(destination=DESTINATION):
    live = destination / 'live'
    capture = json.loads((live / 'capture.json').read_text())
    result = {
        'manifest_version': 1,
        'runs': [{
            'id': 'sol16-low-poa-diagnostic', 'title': 'Irradiance reference discrepancy', 'provider': 'cli-proxy',
            'source_revision': capture['source_revision'], 'source_versions': capture['source_versions'],
            'outcome': capture['outcome'], 'artifacts': [link(live / name, kind) for name, kind in ARTIFACTS.items()],
            'limitations': ['One bounded synthetic diagnosis, with Manager and service execution disabled.',
                            'The archive contains no provider billing or verified applied reasoning effort.'],
        }],
    }
    (destination / 'recordings.v1.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    write_index()
