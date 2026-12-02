"""One bounded CLI Proxy diagnosis for native SDK provenance missing in SOL-10."""

import gzip
import json
import logging
import os
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

import httpx
from agents import Runner, set_trace_processors
from agents.tracing import TracingProcessor

from backend.api import create_app
from backend.field_ops_model import ProxySettings
from backend.replay_fixture import soiling_demo
from tests.test_case_queue import replay_to
from tests.test_events import replay, serve
from tests.test_inspection_jobs import eventually
from tests.test_replay import WallClock, clock, command


class LocalSpans(TracingProcessor):
    """Persist metadata from the pinned SDK. No input, output, error text or exporter."""

    def __init__(self):
        self.traces = {}
        self.spans = {}

    def on_trace_start(self, trace):
        self.traces[trace.trace_id] = {"task_id": trace.group_id, "started_at": datetime.now(UTC).isoformat()}

    def on_trace_end(self, trace):
        self.traces[trace.trace_id]["ended_at"] = datetime.now(UTC).isoformat()

    def on_span_start(self, span):
        self.spans[span.span_id] = {
            "trace_id": span.trace_id, "parent_id": span.parent_id,
            "type": span.span_data.type, "started_at": span.started_at,
        }

    def on_span_end(self, span):
        self.spans[span.span_id].update(ended_at=span.ended_at, has_error=bool(span.error))

    def shutdown(self):
        pass

    def force_flush(self):
        pass


class RecordedRunner:
    @staticmethod
    def run_streamed(agent, inputs, *, context, run_config, **kwargs):
        return Runner.run_streamed(agent, inputs, context=context, run_config=replace(
            run_config, tracing_disabled=False, trace_include_sensitive_data=False,
            workflow_name="Solar Platform diagnosis", group_id=context.task_id,
        ), **kwargs)


def write_ledger(destination, detail, work):
    ledger = json.dumps({"detail": detail, "work": work}, separators=(",", ":")).encode() + b"\n"
    (destination / "trace.json.gz").write_bytes(gzip.compress(ledger, mtime=0))


def main():
    if ProxySettings.load() is None:
        raise SystemExit("Local CLI Proxy settings are unavailable.")
    destination = Path(os.environ["SOLAR_SOL12_CAPTURE_DIR"])
    destination.mkdir(parents=True, exist_ok=False)
    if check_output(["git", "status", "--porcelain"], text=True).strip():
        raise SystemExit("Commit the exact capture source before the paid run.")
    revision = check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    logging.disable(logging.CRITICAL)
    capture = LocalSpans()
    set_trace_processors([capture])
    wall = WallClock()
    with TemporaryDirectory() as directory, patch("backend.platform_runtime.Runner", RecordedRunner):
        app = create_app(Path(directory) / "solar.sqlite3", monotonic=wall,
                         replay_fixture=soiling_demo(), platform_enabled=True, manager_enabled=False,
                         replay_mode="interactive")
        with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            current = replay_to(client, wall, 514)
            case, = client.get("/api/cases").json()["cases"]
            path = f"/api/cases/{case['id']}"
            read = lambda: client.get(path).json()
            start = monotonic()
            outcome = "Capture interrupted"
            try:
                detail = eventually(read, lambda item: item["tasks"][0]["state"] in ("done", "blocked", "cancelled"),
                                    seconds=310)
                outcome = detail["tasks"][0]["last_outcome"]["status"]
            finally:
                duration = monotonic() - start
                detail = read()
                work = client.get(path + "/inspections").json()
                command(client, "pause", clock(client))
                write_ledger(destination, detail, work)
                events = [event for event in replay(port) if event["payload"].get("run_id") == current["run_id"]
                          and event["payload"].get("case_id") == case["id"]]
                (destination / "sse-events.json").write_text(json.dumps(events, indent=2) + "\n")
                (destination / "sdk-spans.json").write_text(json.dumps({
                    "sdk": "openai-agents", "traces": capture.traces, "spans": capture.spans,
                }, indent=2) + "\n")
                (destination / "capture.json").write_text(json.dumps({
                    "source_revision": revision, "outcome": outcome, "clock": "interactive public replay with injected time",
                    "clock_start_tick": 510, "clock_last_observed_tick": current["tick"],
                    "wait_wall_seconds": round(duration, 3),
                }, indent=2) + "\n")
    print("Captured Platform diagnosis and native SDK metadata.")


if __name__ == "__main__":
    main()
