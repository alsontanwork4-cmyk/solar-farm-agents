"""Capture the operator's weather investigation through the local Responses proxy."""

import gzip
import json
import logging
import os
from datetime import UTC, datetime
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
from backend.replay_fixture import weather_drop_demo
from backend.seed import CONTROLLER_ID, FARM_ID, METER_ID, WEATHER_ID
from evaluation.sol12.live_capture import LocalSpans, RecordedRunner, write_ledger
from evaluation.sol12.recordings import digest, git_blob, versions
from evaluation.sol13.live_capture import save, usage
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_replay import WallClock, clock, command

CLOCK_DESCRIPTION = "Interactive clock and public HTTP Skip between observed attention events"
SOURCE_FILES = (
    "backend/weather_store.py", "backend/weather_replay.py", "backend/detection_replay.py",
    "backend/replay_fixture.py", "backend/recovery_store.py", "backend/recovery_numerics.py",
    "backend/recovery_checks.py", "backend/recovery_interpretation.py", "backend/manager_store.py",
    "backend/platform_reads.py", "evaluation/sol15/frozen.v1.json", "evaluation/sol15/live_capture.py",
)


def follow(client, path):
    deadline = monotonic() + 480
    while monotonic() < deadline:
        detail = client.get(path).raise_for_status().json()
        if detail["stage"] in ("resolved", "closed_unresolved"):
            return detail["stage"]
        state = clock(client)
        tasks = detail["tasks"]
        if not state.get("diagnostic_hold_task_id") and not any(task["state"] in ("ready", "running") for task in tasks):
            if any(task["state"] == "blocked" for task in tasks):
                return "blocked task"
            if not any(record["state"] == "waiting" for record in detail["recovery"]):
                return detail["stage"]
            if not state.get("skipping"):
                response = command(client, "skip", state)
                if response.status_code not in (200, 409):
                    response.raise_for_status()
        sleep(.25)
    return "capture deadline"


def read_history(client, scenario, run_id, start, stop, blocks):
    snapshots = [client.get("/api/farm/snapshot", params={"asset_id": asset}).raise_for_status().json()
                 for asset in (FARM_ID, *blocks)]
    inverters = [child["id"] for snapshot in snapshots[1:] for child in snapshot["children"] if child["kind"] == "inverter"]
    frames = {}
    groups = [[FARM_ID, WEATHER_ID, CONTROLLER_ID, METER_ID],
              *(inverters[index:index + 4] for index in range(0, len(inverters), 4))]
    for assets in groups:
        for lower in range(start, stop + 1, 25):
            response = client.get(f"/api/scenarios/{scenario}/history", params={
                "run_id": run_id, "asset_ids": assets, "limit": 25, "from_tick": lower,
                "through_tick": min(stop, lower + 24),
            }).raise_for_status().json()
            for frame in response["frames"]:
                current = frames.setdefault(frame["tick"], {**frame, "observations": []})
                current["observations"].extend(frame["observations"])
    return {"run_id": run_id, "pre_effect_id": "unavailable", "frames": list(frames.values())}, snapshots


def load_proxy():
    credentials = Path("root.env")
    if not credentials.is_file() or S_IMODE(credentials.stat().st_mode) != 0o600:
        raise SystemExit("An ignored mode-0600 root.env is required.")
    if check_output(["git", "check-ignore", "root.env"], text=True).strip() != "root.env":
        raise SystemExit("root.env must be ignored.")
    settings = dotenv_values(credentials, interpolate=False)
    for key in ("OPENAI_BASE_URL", "OPENAI_API_KEY"):
        if not settings.get(key):
            raise SystemExit("Local CLI Proxy settings are unavailable.")
        os.environ[key] = settings[key]
    if ProxySettings.load() is None:
        raise SystemExit("Local CLI Proxy settings are unavailable.")
    return settings["OPENAI_API_KEY"].encode()


def main():
    secret = load_proxy()
    if check_output(["git", "status", "--porcelain"], text=True).strip():
        raise SystemExit("Commit the capture code and manifest before live execution.")
    revision = check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    bound = {**versions(revision), **{path: digest(git_blob(revision, path)) for path in SOURCE_FILES}}
    frozen = bound["evaluation/sol15/frozen.v1.json"]
    destination = Path(os.environ["SOLAR_SOL15_CAPTURE_DIR"])
    destination.mkdir(parents=True, exist_ok=False)
    logging.disable(logging.CRITICAL)
    spans = LocalSpans()
    set_trace_processors([spans])
    limits = PlatformLimits.configured()
    wall = WallClock()
    with TemporaryDirectory() as directory, patch("backend.platform_runtime.Runner", RecordedRunner):
        app = create_app(Path(directory) / "farm.sqlite3", monotonic=wall, replay_fixture=weather_drop_demo(),
                         platform_enabled=True, manager_enabled=True, replay_mode="interactive", platform_limits=limits)
        with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=20) as client:
            start = monotonic()
            current = replay_to(client, wall, 526)
            queue = client.get("/api/cases").raise_for_status().json()
            episode, = queue["weather_episodes"]
            url = f"/api/cases/weather/{episode['id']}/investigations"
            request = {"run_id": current["run_id"], "version": current["version"], "command_id": "weather-investigate"}
            case = client.post(url, json=request).raise_for_status().json()
            path = f"/api/cases/{case['id']}"
            outcome = "interrupted"
            try:
                outcome = follow(client, path)
            finally:
                duration = monotonic() - start
                final = clock(client)
                detail = client.get(path).raise_for_status().json()
                work = client.get(path + "/inspections").raise_for_status().json()
                write_ledger(destination, detail, work)
                save(destination, "sse-events.json", [event for event in replay(port)
                     if event["payload"].get("run_id") == current["run_id"]])
                save(destination, "sdk-spans.json", {"sdk": "openai-agents", "traces": spans.traces, "spans": spans.spans})
                metadata = {
                    "source_revision": revision, "source_versions": bound, "frozen_sha256": frozen, "outcome": outcome,
                    "clock": CLOCK_DESCRIPTION, "clock_start_tick": 510, "clock_last_observed_tick": final["tick"],
                    "wait_wall_seconds": round(duration, 3), "captured_at": datetime.now(UTC).isoformat(),
                    "requests": usage(detail), "images": [], "provider_pending_reservations_usd": None,
                    "original_case_ai_starts": limits.case_starts,
                    "original_case_ai_allowance_usd": limits.case_microusd / 1_000_000,
                    "original_case_physical_allowance_usd": case["physical_cap_usd"],
                    "original_replay_physical_allowance_usd": work["replay_cap_usd"],
                    "operator_http": {"path": url, "actor_id": case["actor_id"], "request": request,
                                      "case_id": case["id"], "pre_request_cases": len(queue["cases"])},
                }
                try:
                    history, topology = read_history(client, current["scenario_id"], case["run_id"], 510,
                                                     final["tick"], episode["affected_blocks"])
                    (destination / "history.json.gz").write_bytes(gzip.compress(json.dumps(history).encode(), mtime=0))
                    save(destination, "topology.json", topology)
                except httpx.HTTPError as exc:
                    metadata["capture_problem"] = type(exc).__name__
                    outcome = "incomplete capture"
                metadata["artifacts_sha256"] = {file.name: digest(file.read_bytes()) for file in sorted(destination.iterdir())}
                save(destination, "capture.json", metadata)
                for file in destination.iterdir():
                    data = file.read_bytes()
                    if file.suffix == ".gz":
                        data = gzip.decompress(data)
                    if secret in data:
                        raise SystemExit("Credential byte scan failed. Keep this attempt private.")
    print(outcome)


if __name__ == "__main__":
    main()
