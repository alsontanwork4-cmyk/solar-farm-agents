"""Capture the initial suite once over HTTP/SSE with a fixed Responses transport policy."""

import gzip
import json
import os
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import httpx

from backend.api import create_app
from backend.replay_fixture import ExportWindow, ReplayFixture, soiling_demo
from tests.test_events import replay, serve
from tests.test_idle_replay import until_clock
from tests.test_replay import WallClock, clock, command
from tests.test_soiling_loop import soiling_proxy

from .recordings import digest
from .scoring import read_expectations

LAST_OBSERVATION = 2400


def fixture_for(injection):
    if injection["cause"] is None:
        return ReplayFixture(seed=injection["seed"], clouds=False, weather_gaps=())
    preset = soiling_demo(seed=injection["seed"], power_noise=0,
                         cleaning_effect=injection.get("effect", "complete"))
    limits = injection.get("curtailment")
    return preset.model_copy(update={
        "export_limits": (ExportWindow(**limits),) if limits else preset.export_limits,
        "string_windows": tuple(row.model_copy(update={
            "start_tick": injection["onset_tick"], "end_tick": injection["end_tick"],
            "transmission": injection["transmission"],
        }) for row in preset.string_windows),
    })


def get(client, route, **params):
    response = client.get(route, params=params)
    response.raise_for_status()
    return response.json()


def meter(client):
    snapshot = get(client, "/api/farm/snapshot", asset_id="GRID-01")
    return next((row for row in snapshot["observations"] if row["channel"] == "energy"), None)


def terminal_cases(client):
    for row in get(client, "/api/cases")["cases"]:
        detail = get(client, "/api/cases/" + row["id"])
        if detail["stage"] == "resolved":
            return True
        has_verdict = any(item["verdict"] for item in detail["recovery"] or [])
        if has_verdict and not any(task["state"] in ("ready", "running") for task in detail["tasks"]):
            return bool(detail["decisions"] and detail["decisions"][-1]["chosen"]["kind"] != "restoration")
    return False


def run_to_endpoint(client):
    current = clock(client)
    command(client, "start", current).raise_for_status()
    deadline = monotonic() + 150
    while monotonic() < deadline:
        state = clock(client)
        if state["tick"] >= LAST_OBSERVATION or state["state"] == "finished" or terminal_cases(client):
            return
        result = command(client, "skip", state)
        if result.status_code == 409:
            sleep(.15)
            continue
        result.raise_for_status()
        until_clock(client, lambda row, state=state: row.get("last_skip", {}).get("from_tick") == state["tick"], timeout=40)
    raise TimeoutError("Controlled capture reached its observation deadline.")


def capture(fixture):
    wall = WallClock()
    with TemporaryDirectory() as directory:
        app = create_app(Path(directory) / "solar.sqlite3", monotonic=wall, replay_fixture=fixture,
                         platform_transport=httpx.MockTransport(soiling_proxy([], verdict=None)),
                         platform_enabled=True, manager_enabled=True, replay_mode="interactive")
        with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            start = clock(client)
            initial = meter(client)
            started_at = monotonic()
            status = "endpoint_observed"
            try:
                run_to_endpoint(client)
            except (AssertionError, TimeoutError, httpx.HTTPError) as exc:
                status = type(exc).__name__
            duration = monotonic() - started_at
            stop = clock(client)
            if stop["state"] == "running":
                command(client, "pause", stop).raise_for_status()
            final = meter(client)
            cases = [{"detail": get(client, f"/api/cases/{item['id']}"),
                      "work": get(client, f"/api/cases/{item['id']}/inspections")}
                     for item in get(client, "/api/cases")["cases"]]
            events = [event for event in replay(port) if event["kind"] != "farm.observed"]
    return {"clock_start": start, "clock_stop": stop, "cases": cases, "events": events,
            "capture_status": status, "complete": status == "endpoint_observed",
            "meter": [reading for reading in (initial, final) if reading is not None],
            "wall_latency_seconds": round(duration, 3)}


def main():
    revision = check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if check_output(["git", "status", "--porcelain"], text=True).strip():
        raise SystemExit("Commit the exact capture source before running the controlled suite.")
    destination = Path(os.environ["SOLAR_SOL12_CONTROLLED_DIR"])
    destination.mkdir(parents=True, exist_ok=False)
    os.environ["OPENAI_API_KEY"] = "controlled-responses-fixture"
    os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:8317/v1"
    expected, _, expectation_hash = read_expectations()
    inventory = {"version": 1, "provider": "controlled", "source_revision": revision,
                 "expectations_sha256": expectation_hash, "traces": []}
    for row in expected:
        if row["provider"] != "controlled":
            continue
        trace = capture(fixture_for(row))
        data = gzip.compress((json.dumps(trace, separators=(",", ":")) + "\n").encode(), mtime=0)
        filename = f"{row['id']}.json.gz"
        (destination / filename).write_bytes(data)
        inventory["traces"].append({"id": row["id"], "path": filename, "sha256": digest(data)})
        (destination / "index.v1.json").write_text(json.dumps(inventory, indent=2) + "\n")
        print(row["id"], trace["capture_status"], trace["clock_stop"]["tick"], flush=True)


if __name__ == "__main__":
    main()
