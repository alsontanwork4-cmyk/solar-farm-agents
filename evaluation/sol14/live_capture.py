"""Run one authored inverter replay through the local Responses proxy and record its public evidence."""

import json
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from stat import S_IMODE
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

import httpx
from agents import set_trace_processors
from dotenv import dotenv_values

from backend.api import create_app
from backend.field_ops_model import ProxySettings
from backend.platform_config import PlatformLimits
from backend.replay_fixture import inverter_trip_demo
from backend.seed import CONTROLLER_ID, WEATHER_ID
from evaluation.sol12.live_capture import LocalSpans, RecordedRunner, write_ledger
from evaluation.sol12.recordings import digest, git_blob, versions
from evaluation.sol13.live_capture import read_images, save, usage
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_replay import WallClock, clock, command

CLOCK_DESCRIPTION = "Interactive replay, with farm time advanced by public HTTP Skip between attention events"


def follow(client, case_path, deadline):
    while monotonic() < deadline:
        detail = client.get(case_path).raise_for_status().json()
        state = clock(client)
        if detail["stage"] in ("resolved", "closed_unresolved"):
            return detail["stage"]
        active = [task for task in detail["tasks"] if task["state"] in ("ready", "running")]
        if not active and not state.get("diagnostic_hold_task_id") and not state.get("skipping"):
            if detail["decisions"]:
                latest = detail["decisions"][-1]["chosen"]["kind"]
                if latest in ("request_evidence", "escalate"):
                    return latest
            if state["state"] != "running":
                return f"replay {state['state']}"
            if any(task["state"] == "blocked" for task in detail["tasks"]):
                return "blocked task"
            response = command(client, "skip", state)
            if response.status_code not in (200, 409):
                response.raise_for_status()
        sleep(.35)
    return "capture deadline"


def public_history(client, detail, work):
    start = datetime.fromisoformat(detail["milestones"]["detected_at"])
    ticks = {detail["onset_tick"]}
    clocks = [job.get(key) for job in work["jobs"] for key in ("attended_at_farm", "returned_at_farm")]
    for record in detail["recovery"]:
        if verdict := record.get("verdict"):
            clocks.extend(row["sample"]["farm_time"] for row in verdict["window"]["post_evidence"] if row["pi"] is not None)
    ticks.update(detail["onset_tick"] + int((datetime.fromisoformat(at) - start) / timedelta(minutes=1))
                 for at in clocks if at)
    frames = []
    for tick in sorted(ticks):
        response = client.get("/api/scenarios/inverter-trip/history", params={
            "asset_ids": [detail["asset_id"], "B02-I02", WEATHER_ID, CONTROLLER_ID],
            "run_id": detail["run_id"], "from_tick": max(510, tick - 1), "through_tick": tick, "limit": 2,
        })
        frames.extend(response.raise_for_status().json()["frames"])
    return {"run_id": detail["run_id"], "pre_effect_id": next(
        (record["pre_effect"]["id"] for record in detail["recovery"] if record.get("pre_effect")), "unavailable"
    ), "frames": list({frame["tick"]: frame for frame in frames}.values())}


def main():
    credentials = Path("root.env")
    if S_IMODE(credentials.stat().st_mode) != 0o600:
        raise SystemExit("Use mode 0600 for the ignored root.env.")
    if check_output(["git", "check-ignore", "root.env"], text=True).strip() != "root.env":
        raise SystemExit("root.env must be ignored.")
    settings = dotenv_values(credentials, interpolate=False)
    for key in ("OPENAI_BASE_URL", "OPENAI_API_KEY"):
        if settings.get(key):
            os.environ[key] = settings[key]
    if ProxySettings.load() is None:
        raise SystemExit("Local CLI Proxy settings are unavailable.")
    if check_output(["git", "status", "--porcelain"], text=True).strip():
        raise SystemExit("Commit the exact capture source before using the provider.")
    revision = check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    destination = Path(os.environ["SOLAR_SOL14_CAPTURE_DIR"])
    destination.mkdir(parents=True, exist_ok=False)
    source_versions = {**versions(revision), **{
        path: digest(git_blob(revision, path)) for path in (
            "backend/inverter_physics.py", "backend/inverter_protocol.py", "backend/inverter_replay.py",
            "backend/replay_fixture.py", "evaluation/sol14/frozen.v1.json",
        )
    }}
    logging.disable(logging.CRITICAL)
    spans = LocalSpans()
    set_trace_processors([spans])
    limits = PlatformLimits.configured()
    wall = WallClock()
    with TemporaryDirectory() as directory, patch("backend.platform_runtime.Runner", RecordedRunner):
        app = create_app(Path(directory) / "farm.sqlite3", monotonic=wall, replay_fixture=inverter_trip_demo(),
                         platform_enabled=True, manager_enabled=True, replay_mode="interactive", platform_limits=limits)
        with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as client:
            start = monotonic()
            current = replay_to(client, wall, 512)
            case, = client.get("/api/cases").raise_for_status().json()["cases"]
            path = f"/api/cases/{case['id']}"
            outcome = "interrupted"
            try:
                outcome = follow(client, path, start + 1000)
            finally:
                duration = monotonic() - start
                final = clock(client)
                detail = client.get(path).raise_for_status().json()
                work = client.get(path + "/inspections").raise_for_status().json()
                write_ledger(destination, detail, work)
                events = [event for event in replay(port) if event["payload"].get("run_id") == current["run_id"]]
                save(destination, "sse-events.json", events)
                save(destination, "sdk-spans.json", {"sdk": "openai-agents", "traces": spans.traces, "spans": spans.spans})
                save(destination, "history.json", public_history(client, detail, work))
                save(destination, "topology.json", [
                    client.get("/api/farm/snapshot", params={"asset_id": asset}).raise_for_status().json()
                    for asset in ("FARM-01", "B02", case["asset_id"])
                ])
                images = read_images(client, destination, detail, work)
                save(destination, "capture.json", {
                    "source_revision": revision, "source_versions": source_versions, "outcome": outcome,
                    "clock": CLOCK_DESCRIPTION, "clock_start_tick": 510, "clock_last_observed_tick": final["tick"],
                    "wait_wall_seconds": round(duration, 3), "captured_at": datetime.now(UTC).isoformat(),
                    "requests": usage(detail), "images": images,
                    "original_case_ai_starts": limits.case_starts,
                    "original_case_ai_allowance_usd": limits.case_microusd / 1_000_000,
                    "original_case_physical_allowance_usd": case["physical_cap_usd"],
                    "original_replay_physical_allowance_usd": work["replay_cap_usd"],
                })
    print(outcome)


if __name__ == "__main__":
    main()
