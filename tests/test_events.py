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
        assert replay(port) == first
        assert replay(port, last_id=1) == first[1:]
        assert replay(port, last_id=2) == []
        assert replay(port, "bob", last_id=1) == []
