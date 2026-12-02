import asyncio
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
from agents import Agent, ModelSettings, RunConfig, Runner
from openai import APITimeoutError, AsyncOpenAI
from openai.types.responses import ResponseTextDeltaEvent
from openai.types.shared import Reasoning

from .field_ops_contracts import FieldOpsRun, FieldOpsUsage, RunStatus
from .field_ops_media import FIELD_OPS, FIELD_OPS_SOURCE, FIXTURES, FixtureID, MissingFrame
from .field_ops_model import (
    EFFORT, INACTIVITY_SECONDS, MAX_OUTPUT_TOKENS, MAX_TURNS, SERVICE_TIER,
    BoundedResponsesModel, ModelTrace, ProxySettings, VisionFailure,
)
from .solar_mcp import FRAME_TOOL, FieldOpsScope, SolarMCP
from .storage import connect

ROOT_SECONDS = 300
MAX_OBSERVATION_CHARS = 2_400
SOUL = Path(__file__).parent / "agents" / FIELD_OPS / "soul.md"
ACTIVE = {"running", "stopping"}


@dataclass
class Job:
    run: FieldOpsRun
    task: asyncio.Task | None = None
    started: bool = False


class FieldOpsRuntime:
    def __init__(self, path: Path, solar: SolarMCP, transport: httpx.AsyncBaseTransport | None = None):
        self.path = path
        self.solar = solar
        self.transport = transport
        self.proxy: ProxySettings | None = None
        self.job: Job | None = None

    def initialize(self, workspace_id: str):
        self.proxy = ProxySettings.load()
        previous = self.latest(workspace_id)
        if previous and previous.status in ACTIVE:
            self.finish(workspace_id, previous, "stopped", "The server restarted before the run finished.")

    def latest(self, workspace_id: str, run_id: str | None = None) -> FieldOpsRun | None:
        with connect(self.path) as db:
            row = db.execute("""
                SELECT payload FROM farm_events
                WHERE workspace_id = ? AND kind = 'field_ops.run' AND (? IS NULL OR entity_id = ?)
                ORDER BY id DESC LIMIT 1
            """, (workspace_id, run_id, run_id)).fetchone()
        return FieldOpsRun.model_validate_json(row["payload"]) if row else None

    def start(self, workspace_id: str, fixture_id: FixtureID) -> FieldOpsRun:
        if self.job is not None:
            raise VisionFailure("A Field Ops run is already active.")
        selected = FIXTURES[fixture_id]
        run = FieldOpsRun(
            id=f"field_{uuid4().hex}", trace_id=f"trace_{uuid4().hex}", fixture_id=fixture_id,
            evidence_ids=[frame.id for frame in selected.frames], started_at=datetime.now(UTC),
        )
        self.publish(workspace_id, run, initial=True)
        job = self.job = Job(run)
        job.task = asyncio.create_task(self.execute(FieldOpsScope(workspace_id, FIELD_OPS, run.id, fixture_id), job))
        return run.model_copy(deep=True)

    def stop(self, workspace_id: str, run_id: str) -> FieldOpsRun | None:
        job = self.job
        if job and job.run.id == run_id:
            if job.run.status == "running":
                job.run.status = "stopping"
                self.publish(workspace_id, job.run)
                if job.started and job.task:
                    job.task.cancel()
            return job.run.model_copy(deep=True)
        return self.latest(workspace_id, run_id)

    async def close(self, workspace_id: str):
        if self.job and self.job.task:
            task = self.job.task
            self.stop(workspace_id, self.job.run.id)
            await task

    def publish(self, workspace_id: str, run: FieldOpsRun, *, initial: bool = False):
        if not initial:
            run.revision += 1
        with connect(self.path) as db, db:
            db.execute("""
                INSERT INTO farm_events (
                    workspace_id, kind, audience, source_id, entity_id, entity_revision,
                    workspace_revision, farm_time, wall_time, payload
                ) SELECT ?, 'field_ops.run', 'operator', ?, ?, ?, revision, ?, ?, ?
                FROM farm_state WHERE workspace_id = ?
            """, (workspace_id, FIELD_OPS_SOURCE, run.id, run.revision, FIXTURES[run.fixture_id].captured_at,
                  datetime.now(UTC).isoformat(), run.model_dump_json(), workspace_id))

    def finish(self, workspace_id: str, run: FieldOpsRun, status: RunStatus, problem: str | None):
        run.status = status
        run.problem = problem
        run.finished_at = datetime.now(UTC)
        self.publish(workspace_id, run)

    async def execute(self, scope: FieldOpsScope, job: Job):
        run = job.run
        job.started = True
        trace: ModelTrace | None = None

        def record_trace():
            assert trace is not None
            if run.status != "running":
                return
            run.requests = [request.model_copy(deep=True) for request in trace.requests]
            run.tool_call_id = next((request.tool_call_id for request in run.requests if request.tool_call_id), None)
            run.usage = FieldOpsUsage(
                requests=len(run.requests), input_tokens=sum(item.input_tokens or 0 for item in run.requests),
                output_tokens=sum(item.output_tokens or 0 for item in run.requests),
                total_tokens=sum(item.total_tokens or 0 for item in run.requests),
                complete=all(item.total_tokens is not None for item in run.requests),
            )
            self.publish(scope.workspace_id, run)

        status: RunStatus = "failed"
        problem = None
        try:
            if run.status == "stopping":
                raise asyncio.CancelledError()
            trace = ModelTrace(FIXTURES[scope.fixture_id], scope.task_id, record_trace)
            if self.proxy is None:
                raise VisionFailure("Configure the local CLI Proxy to run Field Ops.")
            async with asyncio.timeout(ROOT_SECONDS):
                await self.run_streamed(scope, run, trace, self.proxy)
            status = "completed"
        except asyncio.CancelledError:
            status, problem = "stopped", "Stopped by the operator or server shutdown."
        except (TimeoutError, APITimeoutError):
            status, problem = "timed_out", "The Field Ops request or run exceeded its time limit."
        except MissingFrame as exc:
            problem = f"Missing selected image: {exc}"
        except VisionFailure as exc:
            problem = str(exc)
        except Exception as exc:
            problem = trace.failure if trace and trace.failure else f"Field Ops stream failed ({type(exc).__name__})."
        finally:
            try:
                self.finish(scope.workspace_id, run, status, problem)
            finally:
                self.job = None

    async def run_streamed(self, scope: FieldOpsScope, run: FieldOpsRun, trace: ModelTrace, proxy: ProxySettings):
        async with httpx.AsyncClient(
            transport=self.transport, timeout=INACTIVITY_SECONDS, trust_env=False,
            event_hooks={"request": [trace.outgoing], "response": [trace.incoming]},
        ) as http, self.solar.connect(scope) as mcp:
            client = AsyncOpenAI(base_url=proxy.base_url, api_key=proxy.key, http_client=http, max_retries=0)
            agent = Agent(
                name="Field Ops Manager", instructions=SOUL.read_text(), mcp_servers=[mcp],
                model=BoundedResponsesModel(client, trace),
                model_settings=ModelSettings(
                    tool_choice=FRAME_TOOL, parallel_tool_calls=False, max_tokens=MAX_OUTPUT_TOKENS, store=False,
                    reasoning=Reasoning(effort=EFFORT), extra_body={"service_tier": SERVICE_TIER},
                ),
            )
            result = Runner.run_streamed(
                agent, "Use Solar MCP to inspect the selected frames and report your visual observations.",
                max_turns=MAX_TURNS, run_config=RunConfig(tracing_disabled=True, trace_id=run.trace_id),
            )
            last_publish = 0.0
            try:
                async with aclosing(result.stream_events()) as stream:
                    async for event in stream:
                        if (event.type == "raw_response_event" and isinstance(event.data, ResponseTextDeltaEvent)
                                and len(trace.requests) == MAX_TURNS and trace.requests[-1].images):
                            run.observation += event.data.delta
                            run.delta_count += 1
                            if len(run.observation) > MAX_OBSERVATION_CHARS:
                                run.observation = run.observation[:MAX_OBSERVATION_CHARS]
                                # Closing the consumer waits for the producer, so cancel it first.
                                result.cancel()
                                raise VisionFailure("The streamed observation exceeded the Field Ops output bound.")
                            now = asyncio.get_running_loop().time()
                            if now - last_publish >= 0.25:
                                self.publish(scope.workspace_id, run)
                                last_publish = now
            finally:
                if not result.is_complete:
                    result.cancel()
                # Keep the MCP and HTTP clients alive until the SDK producer has settled.
                if result.run_loop_task is not None:
                    await asyncio.gather(result.run_loop_task, return_exceptions=True)
            if not run.tool_call_id or not run.delta_count or not result.final_output:
                raise VisionFailure("The provider did not complete a streamed observation from the selected images.")
