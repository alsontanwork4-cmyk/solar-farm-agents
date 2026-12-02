import json
import socket
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from threading import Thread

import uvicorn

from backend.api import create_app


@contextmanager
def serve(app):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.01)
            assert server.started
            yield port
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            assert not thread.is_alive()


def replay(port, persona="alice", last_id=None):
    headers = {"Last-Event-ID": str(last_id)} if last_id is not None else {}
    connection = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", f"/api/events?demo_persona_id={persona}&after=0", headers=headers)
        with connection.getresponse() as response:
            assert response.status == 200
            assert response.headers["Content-Type"].startswith("text/event-stream")
            events = []
            frame = {}
            while raw := response.readline():
                line = raw.decode("utf-8").rstrip("\r\n")
                if line == ": caught up":
                    return events
                if line:
                    key, _, value = line.partition(": ")
                    frame[key] = value
                elif "data" in frame:
                    event = json.loads(frame["data"])
                    assert str(event["id"]) == frame["id"]
                    assert event["kind"] == frame["event"]
                    events.append(event)
                    frame.clear()
            raise AssertionError("The stream closed before catching up")
    finally:
        connection.close()


def test_reconnect_replays_only_new_permitted_events_after_restart(tmp_path, monkeypatch):
    path = tmp_path / "farm.sqlite3"
    marker = "test-source-credential-should-never-leave-backend"
    monkeypatch.setenv("SOLAR_SOURCE_TOKEN", marker)
    with serve(create_app(path)) as port:
        first = replay(port)
        assert [event["kind"] for event in first] == ["farm.seeded", "resources.seeded"]
        assert [event["id"] for event in first] == [1, 2]
        assert first[0]["payload"] == {"farm_id": "FARM-01"}
        assert first[0]["workspace_revision"] == first[0]["entity_revision"] == 1
        assert first[0]["farm_time"] == "2026-12-02T09:00:00+08:00"
        assert first[0]["wall_time"]
        assert marker not in json.dumps(first)
        assert replay(port, "bob") == first[:1]

    with serve(create_app(path)) as port:
        recovered, = replay(port, last_id=2)
        assert recovered['kind'] == 'scenario.state_changed'
        clock = recovered['payload']['replay']
        assert (clock['state'], clock['tick'], clock['restart_pending']) == ('paused', 510, True)
        assert replay(port) == [*first, recovered]
        assert replay(port, last_id=1) == [first[1], recovered]
        assert replay(port, 'bob', last_id=1) == [recovered]
        assert replay(port, last_id=recovered['id']) == []


def test_sse_replays_committed_replay_minutes_and_state_transitions(tmp_path):
    from tests.test_replay import WallClock, clock, command, wait_for_tick
    from fastapi.testclient import TestClient

    path = tmp_path / "farm.sqlite3"
    wall = WallClock()
    with TestClient(create_app(path, monotonic=wall)) as client:
        ready = clock(client)
        assert command(client, "start", ready).status_code == 200
        wall.seconds = 1
        observed = wait_for_tick(client, 511)
        paused = command(client, "pause", observed).json()
        reset = command(client, "reset", paused).json()

    with serve(create_app(path, monotonic=wall)) as port:
        events = replay(port, last_id=2)
        assert [event["kind"] for event in events] == [
            "scenario.state_changed", "farm.observed", "scenario.state_changed", "scenario.state_changed",
            "scenario.state_changed",
        ]
        assert [event["payload"]["replay"]["state"] for event in events] == [
            "running", "running", "paused", "ready", "paused",
        ]
        assert events[1]["payload"]["replay"] == observed
        assert events[-2]["payload"]["replay"] == reset
        assert events[-1]['payload']['replay'] == {**reset, 'state': 'paused', 'version': reset['version'] + 1,
                                                  'restart_pending': True}
        assert events[1]["farm_time"] == observed["farm_time"]
        assert all(event["source_id"] == "synthetic-telemetry" for event in events)
        assert [event["workspace_revision"] for event in events] == [2, 3, 4, 5, 6]
        assert replay(port, "bob", last_id=events[1]["id"]) == events[2:]
        assert replay(port, last_id=events[-1]["id"]) == []


def test_case_sse_replays_one_opening_then_excludes_the_completed_run_after_reset(tmp_path):
    from fastapi.testclient import TestClient

    from backend.replay_fixture import InverterWindow, ReplayFixture
    from tests.test_replay import WallClock, clock, command, wait_for_tick

    path = tmp_path / "farm.sqlite3"
    wall = WallClock()
    fixture = ReplayFixture(
        clouds=False, weather_gaps=(),
        inverter_windows=(InverterWindow(asset_id="B02-I03", start_tick=511, end_tick=526, output_fraction=0.62),),
    )
    app = create_app(path, monotonic=wall, replay_fixture=fixture)
    with TestClient(app) as client:
        assert command(client, "start", clock(client)).status_code == 200
        wall.seconds = 8
        current = wait_for_tick(client, 518)
        case, = client.get("/api/cases").json()["cases"]

    with serve(create_app(path, monotonic=wall)) as port:
        permitted = replay(port, "bob", last_id=2)
        case_events = [event for event in permitted if event["kind"].startswith("case.")]
        opened, = [event for event in case_events if event["kind"] == "case.opened"]
        assert opened["payload"]["case_id"] == case["id"]
        assert opened["payload"]["run_id"] == current["run_id"]
        assert opened["payload"]["asset_id"] == "B02-I03"
        assert opened["payload"]["causation_id"] == case["causation_id"]
        assert len({event["id"] for event in case_events}) == len(case_events) > 1
        assert all(event["entity_id"] == case["id"] for event in case_events)
        assert not any("output_fraction" in json.dumps(event) for event in case_events)
        assert [event for event in replay(port, last_id=opened["id"]) if event["kind"].startswith("case.")] == case_events[1:]

    with TestClient(create_app(path, monotonic=wall)) as client:
        assert command(client, "reset", clock(client)).status_code == 200
    with serve(create_app(path, monotonic=wall)) as port:
        assert not any(event["kind"].startswith("case.") for event in replay(port, "bob", last_id=2))
