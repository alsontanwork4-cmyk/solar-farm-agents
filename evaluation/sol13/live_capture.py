"""Capture one authored fault execution through the public application and localhost proxy."""

import json
import logging
import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest.mock import patch

import httpx

from agents import set_trace_processors

from backend.api import create_app
from backend.field_ops_model import ProxySettings
from backend.platform_config import PlatformLimits
from evaluation.sol12.live_capture import LocalSpans, RecordedRunner, write_ledger
from evaluation.sol12.recordings import versions
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_replay import WallClock, clock, command

CLOCK_DESCRIPTION = "Interactive replay advanced to public attention events with an injected wall clock and HTTP Skip"


def save(destination, name, data):
    (destination / name).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")


def follow(client, case_path, deadline):
    while monotonic() < deadline:
        detail = client.get(case_path).raise_for_status().json()
        state = clock(client)
        decisions = detail["decisions"]
        if detail["stage"] in ("resolved", "closed_unresolved"):
            return detail["stage"]
        if state["state"] != "running":
            return f"replay {state['state']}"
        active = [task for task in detail["tasks"] if task["state"] in ("ready", "running")]
        if not active and not state.get("diagnostic_hold_task_id") and not state.get("skipping"):
            if decisions and decisions[-1]["chosen"]["kind"] in ("request_evidence", "escalate"):
                return decisions[-1]["chosen"]["kind"]
            if state["tick"] >= 1230:
                return "observed through tick 1230"
            response = command(client, "skip", state)
            if response.status_code not in (200, 409):
                response.raise_for_status()
        sleep(.35)
    return "capture deadline"


def read_images(client, destination, detail, work):
    images = []
    for job in work["jobs"]:
        capture = (job.get("evidence") or {}).get("capture")
        if not capture:
            continue
        requests = [request for task in detail["tasks"] if task["causation_id"] == job["assignment_id"]
                    for request in (task.get("runtime_observed") or {}).get("requests", [])]
        receipts = {image["evidence_id"]: image for request in requests for image in request.get("inspection_images") or []}
        for view, frame in capture["views"].items():
            if frame not in receipts:
                continue
            path = f"/api/inspection-media/captures/{capture['capture_id']}/frames/{frame}"
            payload = client.get(path).raise_for_status().content
            receipt = receipts[frame]
            assert receipt["sha256"] == sha256(payload).hexdigest() and receipt["byte_count"] == len(payload)
            (destination / f"{frame}.jpg").write_bytes(payload)
            images.append({"view": view, "capture": capture, "receipt": receipt})
    return images


def usage(detail):
    accounts = [task["runtime_observed"] for task in detail["tasks"] if task.get("runtime_observed")]
    calls = [request for account in accounts for request in account["requests"]]
    return {
        "request_receipts": len(calls),
        "completed": sum(call["response_status"] == "completed" for call in calls),
        "receipts_with_usage": sum(call["usage"] is not None for call in calls),
        "tokens": sum(call["usage"]["total_tokens"] for call in calls if call["usage"] is not None),
        "configured_debit_usd": sum(account["accounted_microusd"] for account in accounts) / 1_000_000,
        "configured_unconfirmed_usd": sum(account["unconfirmed_microusd"] for account in accounts) / 1_000_000,
        "model_requested": sorted({call["model_requested"] for call in calls}),
        "model_returned": sorted({call["model_returned"] for call in calls if call["model_returned"]}),
        "requested_effort": sorted({call["effort"] for call in calls}),
        "service_tier_requested": sorted({call["service_tier_requested"] for call in calls if call["service_tier_requested"]}),
        "service_tier_returned": sorted({call["service_tier_returned"] for call in calls if call["service_tier_returned"]}),
        "actual_provider_billing_usd": None,
    }


def main():
    if ProxySettings.load() is None:
        raise SystemExit("Local CLI Proxy settings are unavailable.")
    revision = check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if check_output(["git", "status", "--porcelain"], text=True).strip():
        raise SystemExit("Commit the exact capture source before using the provider.")
    destination = Path(os.environ["SOLAR_SOL13_CAPTURE_DIR"])
    destination.mkdir(parents=True, exist_ok=False)
    versions_bound = {**versions(revision), "backend/string_fault_replay.py": sha256(
        Path("backend/string_fault_replay.py").read_bytes()).hexdigest()}
    versions_bound["backend/replay_fixture.py"] = sha256(Path("backend/replay_fixture.py").read_bytes()).hexdigest()
    logging.disable(logging.CRITICAL)
    capture = LocalSpans()
    set_trace_processors([capture])
    limits = PlatformLimits.configured()
    wall = WallClock()
    with TemporaryDirectory() as directory, patch("backend.platform_runtime.Runner", RecordedRunner):
        app = create_app(Path(directory) / "farm.sqlite3", monotonic=wall, platform_enabled=True,
                         manager_enabled=True, replay_mode="interactive", platform_limits=limits)
        with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as client:
            start = monotonic()
            current = replay_to(client, wall, 514)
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
                save(destination, "sdk-spans.json", {"sdk": "openai-agents", "traces": capture.traces, "spans": capture.spans})
                topology = ["FARM-01", "B02", "B02-I01", case["asset_id"], *(job["target_id"] for job in work["jobs"])]
                save(destination, "topology.json", [
                    client.get("/api/farm/snapshot", params={"asset_id": asset}).raise_for_status().json()
                    for asset in dict.fromkeys(topology)
                ])
                images = read_images(client, destination, detail, work)
                save(destination, "capture.json", {
                    "source_revision": revision, "source_versions": versions_bound,
                    "outcome": outcome, "clock": CLOCK_DESCRIPTION, "clock_start_tick": 510,
                    "clock_last_observed_tick": final["tick"], "wait_wall_seconds": round(duration, 3),
                    "captured_at": datetime.now(UTC).isoformat(), "requests": usage(detail), "images": images,
                    "original_case_ai_starts": limits.case_starts, "original_case_ai_allowance_usd": limits.case_microusd / 1_000_000,
                })
    print(outcome)


if __name__ == "__main__":
    main()
