import asyncio
import json
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import replace
from time import monotonic

import httpx
from agents import Agent, ModelSettings
from agents.exceptions import MaxTurnsExceeded
from fastapi.concurrency import run_in_threadpool
from openai import APITimeoutError, AsyncOpenAI
from openai.types.shared import Reasoning

from .inspection_import_store import FRAME_TOOL
from .inspection_transport import as_sdk_images, verified_input, verify_mcp_images
from .connector_reads import run_has_snapshots
from .remote_mcp_reads import tools_for_scope
from .operations_access import record_sources
from .operations_context import inputs
from .operations_store import publish
from .operations_tasks import (
    MAX_EXECUTING_LEAVES, ROLES, SELECT_TURN, UNSTOPPED_CASE, claim, finish, require_active, write_reply,
)
from .case_control import settle_at_boundary
from .case_steering import acknowledge_idle
from .operations_tools import ChatReads
from .portfolio_scope import SHARED_SOURCES
from .portfolio_store import task_record as portfolio_task_record
from .peer_runtime import ConsultationGateway, PeerConsultations
from .platform_config import DiagnosisHalt
from .platform_model import MAX_PARTIAL_CHARS, PlatformResponses, PlatformTrace
from .platform_runtime import PlatformRuntime, ToolGateway, consume, tool_problem
from .replay import read_clock, site_for_replay
from .storage import connect
from .supabase_reads import run_receipts as supabase_run_receipts
from .vsf.client import VsfError
from .vsf.config import AGENT_ROLES, VsfSettings
from .vsf.gateway import VsfGateway
from .vsf.prompts import PLATFORM_RULES
from .vsf.tools import WRITE_TOOLS

# Chat holds only read tools, so the platform rules that tell a role to write are left out.
CHAT_PLATFORM_RULES = "\n".join(
    line for line in PLATFORM_RULES.splitlines() if not any(tool in line for tool in WRITE_TOOLS)
) + ("\n- In conversation your platform tools are read-only. You cannot log steps, hand off, create tasks, decide "
     "approvals or submit reports; say what the role's case run or the operator should do instead."
     "\n- In conversation a platform result arrives as status and data; a refused or failed status carries the "
     "platform's error code and message as code and detail.")


class ChatTrace(PlatformTrace):
    def require_active(self, db):
        return require_active(db, self.scope)

    image_exchange = None
    image_extras = None

    def record(self, name, arguments, result):
        # VsfGateway's hook; chat records every attempt in the tool ledger through ToolGateway.complete.
        pass

    def input_cost(self, body):
        count, images, self.image_extras = verified_input(body, self.image_exchange, FRAME_TOOL, self.fail, deny_unselected=True)
        return count, images

    def request_extras(self):
        return self.image_extras or {}

    async def outgoing(self, request):
        await super().outgoing(request)
        self.output = ""

    def publish_tools(self, db, row, attempts):
        clock = read_clock(db, site_for_replay(db))
        publish(db, clock, row["id"], self.scope.agent_id, consultation=self.scope.peer, tools=attempts)

    def persist_partial(self, *, force=False, output=None):
        if self.scope.inspection_frame_ids and (not self.requests or not self.requests[-1].inspection_images):
            return
        if self.scope.peer:
            self.check_time()
            output = self.output if output is None else output
            if output and (force or monotonic() - self.published >= 0.4):
                with connect(self.path) as db, db:
                    db.execute("BEGIN IMMEDIATE")
                    self.require_active(db)
                    self.check_time()
                    db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?", (output, self.scope.root_id))
                self.published = monotonic()
            self.output = output
            return
        self.check_time()
        output = self.output if output is None else output
        now = monotonic()
        if output.strip() and (force or now - self.published >= 0.4):
            with connect(self.path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                row = require_active(db, self.scope)
                self.check_time()
                clock = read_clock(db, site_for_replay(db))
                reply = write_reply(db, clock, row, output)
                if not row["reply"] or reply.model_dump_json() != row["reply"]:
                    db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?", (output, self.scope.root_id))
                    publish(db, clock, row["id"], self.scope.agent_id, message=reply)
            self.published = now
        self.output = output


class ImportedInspectionGateway(ToolGateway):
    frames = ()
    finish_after_evidence = True

    def evidence_id(self, attempt, data):
        return data["selection"][0]["frame"]["id"]

    @staticmethod
    def frame_receipts(data):
        return [{**item["frame"], "evidence_id": item["frame"]["id"]} for item in data["selection"]]

    def decode_result(self, operation, result):
        if not result.content:
            return super().decode_result(operation, result)
        head, *frames = result.content
        decoded = self.decode_text(head)
        if decoded["status"] != "ok":
            return decoded
        try:
            expected = self.frame_receipts(decoded["data"])
            if tuple(item["evidence_id"] for item in expected) != self.scope.inspection_frame_ids:
                raise ValueError()
            verify_mcp_images(frames, expected)
        except (KeyError, TypeError, ValueError):
            return tool_problem("failed", "missing_input", "Solar MCP could not deliver the selected inspection pixels.")
        self.frames = frames
        return decoded

    async def invoke(self, operation, context, raw_arguments):
        text = await super().invoke(operation, context, raw_arguments)
        if not self.frames:
            payload = json.loads(text)
            raise self.trace.fail(payload.get("code", "missing_input"), payload.get("detail", "The selected frames are unavailable."))
        frames, self.frames = self.frames, ()
        expected = self.frame_receipts(json.loads(text)["data"])
        self.trace.image_exchange = (context.tool_call_id, text, expected)
        return as_sdk_images(text, frames)


class OperationsRuntime(PlatformRuntime):
    def __init__(self, replay, solar, transport=None, limits=None, *, vsf: VsfSettings | None = None):
        super().__init__(replay, solar, transport, limits)
        self.vsf = vsf
        self.limits = replace(self.limits, root_tools=min(self.limits.root_tools, 24),
                              root_turns=min(self.limits.root_turns, 12))
        self.running = {}

    async def run(self):
        try:
            while True:
                for task_id, (run, trace, job) in list(self.running.items()):
                    if job.done():
                        del self.running[task_id]
                        await job
                    elif not job.cancelling():
                        if not self.is_active(run):
                            job.cancel()
                        elif monotonic() >= trace.expires_at:
                            self.settle(run, trace, "timeout", "The conversation exceeded its original deadline.")
                            job.cancel()
                if len(self.running) < MAX_EXECUTING_LEAVES and (run := await run_in_threadpool(self.claim_ready)):
                    trace = self.new_trace(run)
                    self.running[run.scope.task_id] = (run, trace, asyncio.create_task(self.execute(run, trace)))
                await asyncio.sleep(0.1)
        finally:
            jobs = [job for _, _, job in self.running.values()]
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)

    def cancel_stale(self):
        for run, _, job in self.running.values():
            if not job.done() and not job.cancelling() and not self.is_active(run):
                job.cancel()

    def new_trace(self, run, *, limits=None):
        return ChatTrace(self.path, run, limits or run.limits or self.limits)

    def claim_ready(self):
        with connect(self.path) as db:
            ready = db.execute(f"""
                SELECT 1 FROM conversation_turns c JOIN case_tasks t ON c.task_id = t.id
                JOIN replay_clock r ON c.workspace_id = r.workspace_id
                WHERE t.kind = 'group_chat' AND t.state = 'ready'
                    AND (r.state <> 'paused' OR r.run_id <> c.run_id)
                    AND {UNSTOPPED_CASE}
                LIMIT 1
            """).fetchone()
        return self.replay.case_transaction(lambda db, clock: claim(db, clock, self.limits)) if ready else None

    def is_active(self, run):
        with connect(self.path) as db:
            try:
                require_active(db, run.scope, check_steering=False)
                return True
            except DiagnosisHalt:
                return False

    def settle(self, run, trace, code, detail, text=None):
        def commit(db, clock):
            row = db.execute(SELECT_TURN + " AND c.id = ?", (run.scope.message_id,)).fetchone()
            if row is None or row['state'] != 'running' or not db.execute('''
                SELECT 1 FROM platform_clock_hold h JOIN platform_roots p ON p.id = h.root_id
                WHERE h.workspace_id = ? AND h.run_id = ? AND h.root_id = ? AND p.outcome IS NULL
            ''', (run.scope.workspace_id, run.scope.run_id, run.scope.root_id)).fetchone():
                return
            if clock.run_id != run.scope.run_id or clock.context_epoch != run.scope.context_epoch:
                return
            if clock.version != run.scope.replay_version:
                finish(db, clock, row, 'paused' if clock.state == 'paused' else 'superseded',
                       'The replay state changed during this response.')
                return
            try:
                require_active(db, run.scope, check_steering=False)
            except DiagnosisHalt as exc:
                finish(db, clock, row, exc.code, str(exc))
                if run.scope.case_id:
                    acknowledge_idle(db, clock, run.scope.case_id)
                return
            if settle_at_boundary(db, clock, run.scope):
                return
            if code == "validated" and monotonic() >= run.deadline:
                code_at_commit, detail_at_commit = "timeout", "The reply exceeded the original deadline."
            else:
                code_at_commit, detail_at_commit = code, detail
            if code_at_commit == "validated" or trace.output:
                db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?",
                           (None if code_at_commit == "validated" else trace.output, run.scope.root_id))
            finish(db, clock, row, code_at_commit, detail_at_commit,
                   text=text if code_at_commit == "validated" else None)

        self.replay.case_transaction(commit)

    async def execute(self, run, trace):
        code, detail, reply = "interrupted", "The conversation task was interrupted.", None
        try:
            if self.proxy is None:
                raise DiagnosisHalt("provider_unavailable", "Configure the local CLI Proxy to answer this message.")
            async with asyncio.timeout(run.deadline - monotonic()):
                reply = await self.run_agent(run, trace)
            trace.check_time()
            if not isinstance(reply, str) or not reply.strip() or len(reply) > MAX_PARTIAL_CHARS:
                raise DiagnosisHalt("invalid_output", "The role did not return a bounded text reply.")
            code, detail = "validated", "The addressed role returned its reply."
        except asyncio.CancelledError:
            pass
        except (TimeoutError, APITimeoutError):
            code, detail = "timeout", "The conversation exceeded its activity, request or root deadline."
        except DiagnosisHalt as exc:
            code, detail = exc.code, str(exc)
        except MaxTurnsExceeded:
            code, detail = "root_limit", "The original conversation turn allowance is exhausted."
        except Exception as exc:
            code, detail = (
                (trace.halt.code, str(trace.halt)) if trace.halt
                else ("provider_error", f"The conversation encountered a runtime error ({type(exc).__name__}).")
            )
        finally:
            self.settle(run, trace, code, detail, reply)

    async def run_agent(self, run, trace):
        limits = trace.limits
        with connect(self.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = require_active(db, run.scope)
            portfolio = db.execute("SELECT 1 FROM portfolio_records WHERE task_id = ?", (run.scope.task_id,)).fetchone()
            if portfolio and not portfolio_task_record(db, run.scope):
                raise DiagnosisHalt("out_of_scope", "The portfolio record is outside the role's shared grants.")
            if portfolio:
                messages, sources = "Read the committed portfolio record and explain its outcome.", SHARED_SOURCES
            else:
                messages, sources = inputs(db, row, run.scope, limits.input_budget)
            record_sources(db, row["id"], sources)
        instructions = run.instructions
        if portfolio:
            instructions += (
                "\nThis is a bounded portfolio explanation. First call read_portfolio_record exactly once. "
                "Summarize the audited result and its limits. Quote only values and IDs from this tool. "
                "Never calculate totals, turn estimates into measured export, or request work."
            )
        if run.scope.inspection_frame_ids:
            instructions += (
                "\nCall get_selected_frames once. Describe directly visible features in the returned images and cite their exact frame IDs. "
                "Treat the metadata as operator-declared and the images as snapshots with unknown alignment and without radiometry. "
                "Keep capture civil time and offsets distinct from this run. State limits on cause or service recovery. "
                "Respond with a short observation only after viewing the pixels. Include every selected frame ID verbatim. "
                "Describe only visible features and limitations. Do not claim physical work took place."
            )
        reply, gateway = await self.run_chat(run, trace, messages, portfolio=bool(portfolio), instructions=instructions)
        if run.scope.inspection_frame_ids and not any(
            request.inspection_images and request.response_status == "completed" for request in trace.requests
        ):
            raise DiagnosisHalt("missing_input", "An observation requires a completed model request with its selected pixels.")
        if portfolio and len(gateway.evidence) != 1:
            raise DiagnosisHalt("invalid_output", "The explanation needs one completed portfolio read.")
        return reply

    async def run_chat(self, run, trace, messages, *, portfolio=False, instructions=None, selected=None,
                       output_type=None, parent_gateway=None):
        limits = trace.limits
        # Portfolio records and imported frames are local evidence; every other chat run reads the farm from the platform.
        platform = self.vsf if not portfolio and not run.scope.inspection_frame_ids else None
        with connect(self.path) as db:
            snapshots = (platform is None and selected is None and not portfolio
                         and run_has_snapshots(db, run.scope.root_id, run.scope.agent_id))
            supabase = selected is None and not portfolio and bool(supabase_run_receipts(db, run.scope.root_id, run.scope.agent_id))
            external = () if selected is not None or portfolio or run.scope.inspection_frame_ids else tools_for_scope(db, run.scope)
        reads = ChatReads(self.path, run.scope, trace.check_time, portfolio=portfolio, selected=selected,
                          snapshots=snapshots, supabase=supabase, external=external, platform=platform is not None)
        instructions = instructions or run.instructions
        if platform is not None:
            instructions += "\n\n" + CHAT_PLATFORM_RULES
        async with AsyncExitStack() as stack:
            http = await stack.enter_async_context(httpx.AsyncClient(
                transport=self.transport, timeout=limits.inactivity_seconds, trust_env=False,
                event_hooks={"request": [trace.outgoing], "response": [trace.incoming]},
            ))
            mcp = await stack.enter_async_context(self.solar.connect_chat(reads, limits.inactivity_seconds))
            farm = await stack.enter_async_context(platform_reads(trace, platform, run.scope.agent_id)) if platform else None
            client = AsyncOpenAI(base_url=self.proxy.base_url, api_key=self.proxy.key, http_client=http, max_retries=0)
            gateway = (ImportedInspectionGateway(trace, mcp, reads.operations) if run.scope.inspection_frame_ids
                       else ConsultationGateway(trace, mcp, reads, PeerConsultations(self), run, parent_gateway, platform=farm))
            agent = Agent(
                name=ROLES[run.scope.agent_id], instructions=instructions, output_type=output_type,
                tools=await gateway.sdk_tools(), model=PlatformResponses(client, trace, gateway),
                model_settings=ModelSettings(
                    parallel_tool_calls=False, max_tokens=limits.response_reserve, store=False,
                    tool_choice="required" if run.scope.inspection_frame_ids else None,
                    reasoning=Reasoning(effort=limits.effort), extra_body={"service_tier": limits.tier},
                ),
            )
            turns = min(2, limits.root_turns) if portfolio or run.scope.inspection_frame_ids else limits.root_turns
            reply = await consume(agent, messages, run.scope, turns, trace)
            return reply, gateway


@asynccontextmanager
async def platform_reads(trace, settings, agent_id):
    """The speaking role's read-only platform session; an unreachable platform ends the turn instead of guessing."""
    gateway = VsfGateway(trace, settings, AGENT_ROLES[agent_id], mode="chat")
    try:
        await gateway.__aenter__()
    except VsfError as exc:
        raise DiagnosisHalt("provider_unavailable",
                            f"The Solar-Farm platform is unavailable, so the role cannot read the farm ({exc.code}).") from None
    try:
        yield gateway
    finally:
        await gateway.__aexit__(None, None, None)
