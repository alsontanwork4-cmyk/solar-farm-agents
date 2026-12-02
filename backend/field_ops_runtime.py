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
from pydantic import TypeAdapter

from .ai_spend import accounted_usage, reservation_charge, reserve_workspace, settle_workspace
from .events import CURRENT_CAPTURE_EVENT
from .field_ops_contracts import CaptureFieldOpsRun, FieldOpsRun, FieldOpsUsage, InspectionRun, RunStatus
from .field_ops_media import FIELD_OPS, FIELD_OPS_SOURCE, FIXTURES, FixtureID, MissingFrame
from .field_ops_model import (
    EFFORT, MAX_OUTPUT_TOKENS, MAX_TURNS, SERVICE_TIER,
    BoundedResponsesModel, ModelTrace, ProxySettings, VisionFailure,
)
from .inspection_capture import CaptureMissing
from .inspection_contracts import INSPECTION_SOURCE
from .platform_config import DiagnosisHalt, PlatformLimits
from .seed import WORKSPACE_ID
from .solar_mcp import FRAME_TOOL, FieldOpsScope, SolarMCP
from .storage import connect
from .agent_settings import disabled_tools, role_instructions

MAX_OBSERVATION_CHARS = 2_400
FIXTURE_ASSIGNMENT = (
    "This assignment is a read-only check on two synthetic inspection views of the same asset. "
    "It grants only one call to `get_selected_frames` for the selection already bound to this task. "
    "Use both selected images. If either image is unavailable or unreadable, report it and stop. In at most 90 words, "
    "describe the standout markings and their relative locations in each mode. Use colors and counts when discernible, "
    "cite the frame IDs, and note the absence of calibrated temperature. Base observations on the pixels."
)
CAPTURE_ASSIGNMENT = (
    "Use the one read-only `get_selected_frames` call for the capture already bound to this simulated inspection. "
    "The four images follow the order RGB wide, RGB detail, IR wide, IR detail. Use the mapped regions in the metadata "
    "to compare the target and reference. Cite frame IDs and summarize visible patterns, capture conditions and limits. "
    "Identify an obscured target as inconclusive. Treat null readings as unavailable. Report simulated radiometry as "
    "separate model values for the stated IR detail region. Do not infer temperatures from colors."
)
ACTIVE = {"running", "stopping"}
RUN_PAYLOAD = TypeAdapter(InspectionRun)


@dataclass
class Job:
    run: InspectionRun
    task: asyncio.Task | None = None
    started: bool = False


class FieldOpsRuntime:
    def __init__(
        self, path: Path, solar: SolarMCP, transport: httpx.AsyncBaseTransport | None = None,
        limits: PlatformLimits | None = None,
    ):
        self.path = path
        self.solar = solar
        self.transport = transport
        self.limits = limits or PlatformLimits.configured()
        self.proxy: ProxySettings | None = None
        self.job: Job | None = None

    def initialize(self, workspace_id: str):
        self.proxy = ProxySettings.load()
        previous = self.latest(workspace_id)
        if previous and previous.status in ACTIVE:
            status = 'blocked' if isinstance(previous, CaptureFieldOpsRun) and previous.status == 'running' else 'stopped'
            self.finish(workspace_id, previous, status, 'The server restarted before the run finished.')

    def latest(
        self, workspace_id: str, run_id: str | None = None, *, include_catalog: bool = True, include_fixture: bool = True,
    ) -> InspectionRun | None:
        with connect(self.path) as db:
            row = db.execute(f"""
                SELECT payload FROM farm_events
                WHERE workspace_id = ? AND kind = 'field_ops.run' AND (? IS NULL OR entity_id = ?)
                    AND ((? AND source_id = ?) OR (? AND source_id = ?)) AND {CURRENT_CAPTURE_EVENT}
                ORDER BY id DESC LIMIT 1
            """, (workspace_id, run_id, run_id, include_fixture, FIELD_OPS_SOURCE, include_catalog, INSPECTION_SOURCE)).fetchone()
        return RUN_PAYLOAD.validate_json(row["payload"]) if row else None

    def start(
        self, workspace_id: str, fixture_id: FixtureID | None = None, *, capture_id: str | None = None,
    ) -> InspectionRun:
        if self.job is not None:
            raise VisionFailure("A Field Ops run is already active.")
        task_id = f"field_{uuid4().hex}"
        scope = FieldOpsScope(workspace_id, FIELD_OPS, task_id, fixture_id, capture_id)
        if not scope.allows_frames():
            raise CaptureMissing("Inspection evidence not found in this task.")
        trace_id = f"trace_{uuid4().hex}"
        started_at = datetime.now(UTC)
        if fixture_id is not None:
            run = FieldOpsRun(
                id=task_id, trace_id=trace_id, started_at=started_at, fixture_id=fixture_id,
                evidence_ids=[frame.id for frame in FIXTURES[fixture_id].frames],
            )
        elif capture_id is not None and self.solar.captures is not None:
            capture = self.solar.captures.get_capture(workspace_id, capture_id)
            run = CaptureFieldOpsRun(
                id=task_id, trace_id=trace_id, started_at=started_at, capture_id=capture.capture_id,
                evidence_ids=list(capture.views.model_dump().values()),
                simulation_run_id=capture.simulation_run_id, context_epoch=capture.context_epoch,
                captured_at_farm=capture.captured_at_farm,
            )
        else:
            raise CaptureMissing("Inspection capture not found in the current simulation.")
        self.publish(workspace_id, run, initial=True)
        job = self.job = Job(run)
        job.task = asyncio.create_task(self.execute(scope, job))
        return run.model_copy(deep=True)

    def stop(
        self, workspace_id: str, run_id: str, *, include_catalog: bool = True, include_fixture: bool = True,
    ) -> InspectionRun | None:
        job = self.job
        if job and job.run.id == run_id:
            if isinstance(job.run, CaptureFieldOpsRun) and (not include_catalog or not self.current(workspace_id, job.run)):
                return None
            if isinstance(job.run, FieldOpsRun) and not include_fixture:
                return None
            if job.run.status == "running":
                job.run.status = "stopping"
                self.publish(workspace_id, job.run)
                if job.started and job.task:
                    job.task.cancel()
            return job.run.model_copy(deep=True)
        return self.latest(workspace_id, run_id, include_catalog=include_catalog, include_fixture=include_fixture)

    def cancel_stale_capture(self):
        job = self.job
        if (job and isinstance(job.run, CaptureFieldOpsRun) and job.run.status == "running"
                and not self.current(WORKSPACE_ID, job.run)):
            job.run.status = "stopping"
            if job.started and job.task:
                job.task.cancel()

    async def close(self, workspace_id: str):
        if self.job and self.job.task:
            task = self.job.task
            if self.stop(workspace_id, self.job.run.id) is None:
                self.cancel_stale_capture()
            await task

    def current(self, workspace_id: str, run: InspectionRun) -> bool:
        return isinstance(run, FieldOpsRun) or (
            self.solar.captures is not None
            and self.solar.captures.is_current(workspace_id, run.simulation_run_id, run.context_epoch)
        )

    def publish(self, workspace_id: str, run: InspectionRun, *, initial: bool = False):
        if not initial:
            run.revision += 1
        if isinstance(run, CaptureFieldOpsRun):
            source, farm_time = INSPECTION_SOURCE, run.captured_at_farm.isoformat()
            simulation_id, epoch = run.simulation_run_id, run.context_epoch
        else:
            source, farm_time = FIELD_OPS_SOURCE, FIXTURES[run.fixture_id].captured_at
            simulation_id, epoch = None, None
        with connect(self.path) as db, db:
            inserted = db.execute("""
                INSERT INTO farm_events (
                    workspace_id, kind, audience, source_id, entity_id, entity_revision,
                    workspace_revision, farm_time, wall_time, payload
                ) SELECT ?, 'field_ops.run', 'operator', ?, ?, ?, revision, ?, ?, ?
                FROM farm_state WHERE workspace_id = ?
                    AND (? IS NULL OR EXISTS (SELECT 1 FROM replay_clock
                         WHERE workspace_id = farm_state.workspace_id AND run_id = ? AND context_epoch = ?))
                    AND (? OR EXISTS (SELECT 1 FROM farm_events prior WHERE prior.id = (
                        SELECT max(id) FROM farm_events WHERE workspace_id = farm_state.workspace_id
                        AND kind = 'field_ops.run' AND entity_id = ?
                    ) AND prior.entity_revision = ? AND json_extract(prior.payload, '$.status') IN ('running', 'stopping')))
            """, (workspace_id, source, run.id, run.revision, farm_time,
                  datetime.now(UTC).isoformat(), run.model_dump_json(), workspace_id, simulation_id, simulation_id, epoch,
                  initial, run.id, run.revision - 1))
            if initial and not inserted.rowcount:
                raise CaptureMissing("Inspection capture not found in the current simulation.")

    def finish(self, workspace_id: str, run: InspectionRun, status: RunStatus, problem: str | None):
        run.status = status
        run.problem = problem
        run.finished_at = datetime.now(UTC)
        self.publish(workspace_id, run)

    async def execute(self, scope: FieldOpsScope, job: Job):
        run = job.run
        job.started = True
        trace: ModelTrace | None = None

        def ensure_current():
            if not self.current(scope.workspace_id, run):
                raise VisionFailure("The simulation changed during the inspection.")
            with connect(self.path) as db:
                if FRAME_TOOL in disabled_tools(db, scope.workspace_id, scope.agent_id):
                    raise VisionFailure("Enable selected inspection frames in Field Ops agent settings to inspect images.")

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

        def reserve(number, request):
            estimate = reservation_charge(self.limits, request.input_token_ceiling, request.max_output_tokens)
            try:
                with connect(self.path) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    if isinstance(run, CaptureFieldOpsRun) and not db.execute("""
                        SELECT 1 FROM replay_clock WHERE workspace_id = ? AND run_id = ? AND context_epoch = ?
                        AND EXISTS (SELECT 1 FROM farm_events prior WHERE prior.id = (
                            SELECT max(id) FROM farm_events WHERE workspace_id = replay_clock.workspace_id
                            AND kind = 'field_ops.run' AND entity_id = ?
                        ) AND prior.entity_revision = ? AND json_extract(prior.payload, '$.status') = 'running')
                    """, (scope.workspace_id, run.simulation_run_id, run.context_epoch, run.id, run.revision)).fetchone():
                        raise VisionFailure("The simulation changed during the inspection.")
                    reserve_workspace(db, scope.workspace_id, run.id, number, self.limits, estimate, datetime.now(UTC))
            except DiagnosisHalt as exc:
                raise VisionFailure(str(exc)) from None

        def reconcile(number, request):
            amount = accounted_usage(self.limits, request.input_tokens, request.output_tokens, request.total_tokens)
            if amount is not None:
                breached = (request.input_tokens > request.input_token_ceiling + self.limits.safety_margin
                            or request.output_tokens > request.max_output_tokens)
                with connect(self.path) as db, db:
                    exceeded = settle_workspace(db, scope.workspace_id, run.id, number, amount, breached=breached)
                if exceeded:
                    record_trace()
                    raise VisionFailure("Provider usage exceeded the reserved allowance. The full known debit was retained.")

        status: RunStatus = "failed"
        problem = None
        try:
            if run.status == "stopping":
                raise asyncio.CancelledError()
            trace = ModelTrace(self.solar.read_selection(scope), scope.task_id, record_trace, ensure_current, reserve, reconcile)
            if self.proxy is None:
                raise VisionFailure("Configure the local CLI Proxy to run Field Ops.")
            async with asyncio.timeout(self.limits.root_seconds):
                await self.run_streamed(scope, run, trace, self.proxy)
            status = "completed"
        except asyncio.CancelledError:
            status, problem = "stopped", "Stopped by the operator or server shutdown."
        except (TimeoutError, APITimeoutError):
            status, problem = "timed_out", "The Field Ops request or run exceeded its time limit."
        except MissingFrame as exc:
            problem = f"Missing selected image: {exc}"
        except CaptureMissing as exc:
            problem = str(exc)
        except VisionFailure as exc:
            problem = str(exc)
        except Exception as exc:
            problem = trace.failure if trace and trace.failure else f"Field Ops stream failed ({type(exc).__name__})."
        finally:
            try:
                self.finish(scope.workspace_id, run, status, problem)
            finally:
                self.job = None

    async def run_streamed(self, scope: FieldOpsScope, run: InspectionRun, trace: ModelTrace, proxy: ProxySettings):
        async with httpx.AsyncClient(
            transport=self.transport, timeout=self.limits.inactivity_seconds, trust_env=False,
            event_hooks={"request": [trace.outgoing], "response": [trace.incoming]},
        ) as http, self.solar.connect(scope) as mcp:
            client = AsyncOpenAI(base_url=proxy.base_url, api_key=proxy.key, http_client=http, max_retries=0)
            assignment = CAPTURE_ASSIGNMENT if isinstance(run, CaptureFieldOpsRun) else FIXTURE_ASSIGNMENT
            agent = Agent(
                name="Field Ops Manager", instructions=f"{role_instructions(self.path, scope.workspace_id, scope.agent_id)}\n\n{assignment}\n", mcp_servers=[mcp],
                model=BoundedResponsesModel(client, trace, self.limits),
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
