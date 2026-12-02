"""Disposable HTTP backend with a controlled Responses boundary and farm clock."""

import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path
from time import sleep
from datetime import datetime, timedelta

import httpx
import uvicorn

from backend.api import create_app
from backend import operations_tasks, platform_ledger, platform_store
from backend.platform_config import PlatformLimits
from backend.replay_fixture import inverter_trip_demo, soiling_demo
from tests.serve_browser import operations_proxy
from tests.test_inspection_jobs import intent, workflow_proxy
from tests.test_inverter_scenario import controlled_policy
from tests.test_operations import answer
from tests.test_platform_diagnosis import FIXTURE, answer_response, tool_response
from tests.test_soiling_loop import soiling_proxy


def configured(directory, name, default=None):
    try:
        return (directory / name).read_text()
    except FileNotFoundError:
        return default


def install_crash_boundary(directory):
    if not (directory / 'crash').exists():
        return
    boundary, operation = (directory / 'crash').read_text().split('-')
    table, event, predicate = {
        'reservation': ('inspection_reservations', 'INSERT', '1'),
        'consumption': ('inspection_terminal_consumptions', 'INSERT', '1'),
        'effect': ('inspection_terminal_consumptions', 'INSERT',
                   'EXISTS (SELECT 1 FROM cleaning_effects WHERE job_id = NEW.job_id)'),
    }[operation]
    connect = sqlite3.connect

    def checkpoint():
        (directory / 'checkpoint').write_text(f'{boundary}-{operation}')
        while True:
            sleep(1)

    class Connection(sqlite3.Connection):
        reached = False

        def mark(self):
            if boundary == 'before':
                checkpoint()
            self.reached = True

        def __exit__(self, kind, value, traceback):
            result = super().__exit__(kind, value, traceback)
            if kind is None and self.reached:
                checkpoint()
            return result

    def controlled_connect(path, *args, **kwargs):
        db = connect(path, *args, factory=Connection, **kwargs)
        if Path(path) == directory / 'farm.sqlite3' and db.execute(
            'SELECT 1 FROM sqlite_master WHERE type = ? AND name = ?', ('table', table),
        ).fetchone():
            db.create_function('crash_checkpoint', 0, db.mark)
            db.execute(f'''CREATE TEMP TRIGGER crash_boundary AFTER {event} ON {table}
                           WHEN {predicate} BEGIN SELECT crash_checkpoint(); END''')
        return db

    sqlite3.connect = controlled_connect


def serve(directory, port):
    os.environ['OPENAI_API_KEY'] = 'controlled-only'
    os.environ['OPENAI_BASE_URL'] = 'http://127.0.0.1:1/v1'
    install_crash_boundary(directory)
    mode = configured(directory, 'mode', '')
    provider, fixture = {
        'soiling': (lambda: soiling_proxy([], verdict=None), lambda: soiling_demo(power_noise=0)),
        'inverter': (controlled_policy, lambda: inverter_trip_demo(power_noise=0)),
    }.get(mode, (lambda: workflow_proxy, lambda: FIXTURE))
    respond = provider()

    class TestDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(tz) + timedelta(seconds=float(configured(directory, 'wall-offset', '0')))

    if (directory / 'wall-offset').exists():
        for module in (operations_tasks, platform_ledger, platform_store):
            module.datetime = TestDateTime

    def wall_seconds():
        return float((directory / 'clock').read_text())

    async def responses(request):
        body = json.loads(request.content)
        instructions = body['instructions']
        stage = instructions.splitlines()[0]
        if 'Read-only specialist consultation.' in instructions:
            stage = 'child'
        elif 'This assignment is a read-only conversation response.' in instructions:
            stage = 'chat'
        with (directory / 'requests.jsonl').open('a') as stream:
            stream.write(json.dumps({'stage': stage, 'body': body}) + '\n')
        def held():
            value = configured(directory, 'hold')
            return value is not None and value in stage

        while held():
            try:
                await asyncio.sleep(0.025)
            except asyncio.CancelledError:
                if mode != 'late-chat':
                    raise
                (directory / 'transport-cancelled').touch()
        if stage in ('chat', 'child'):
            result = await operations_proxy(request)
            if mode == 'late-chat' and (directory / 'transport-cancelled').exists():
                (directory / 'late-response').touch()
            return result
        if mode == 'duplicate' and stage.startswith('INSPECTION ORDER'):
            previous = [item['output'] for item in body['input'] if item.get('type') == 'function_call_output']
            count = len(previous)
            if count <= 3:
                changes = ({}, {}, {'target_id': 'B02-I03-M03'}, {'action_id': 'another-id'})[count]
                return tool_response(count + 1, 'request_inspection', json.dumps(intent(body, **changes)))
            return answer_response(5, {'job_id': json.loads(previous[0])['data']['job_id']})
        return await respond(request)

    transport = httpx.MockTransport(responses)
    limits = PlatformLimits(**json.loads(configured(directory, 'limits', '{}')))
    app = create_app(directory / 'farm.sqlite3', monotonic=wall_seconds, replay_fixture=fixture(),
                     replay_mode='interactive', platform_transport=transport, platform_limits=limits,
                     manager_enabled=mode in ('soiling', 'inverter'), operations_transport=transport, vision_transport=transport)
    uvicorn.run(app, host='127.0.0.1', port=port, log_level='warning')


if __name__ == '__main__':
    serve(Path(sys.argv[1]), int(sys.argv[2]))
