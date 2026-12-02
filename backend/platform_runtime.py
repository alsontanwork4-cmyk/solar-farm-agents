import asyncio
import json
import re
from contextlib import aclosing, nullcontext
from datetime import UTC, datetime
from itertools import chain
from time import monotonic

import httpx
from agents import Agent, FunctionTool, ModelSettings, RunConfig, Runner
from agents.exceptions import MaxTurnsExceeded, ModelBehaviorError
from fastapi.concurrency import run_in_threadpool
from mcp.shared.exceptions import McpError
from mcp.types import CONNECTION_CLOSED
from openai import APITimeoutError, AsyncOpenAI
from openai.types.shared import Reasoning

from .field_ops_model import ProxySettings
from .memory_context import FACT_POLICY, operational_prompt
from .platform_config import DiagnosisHalt, PlatformLimits
from .platform_contracts import PlatformAssessment
from .platform_ledger import begin_tool, update_tool
from .platform_model import OPTIONAL_PREFIX, TIMEOUT_DETAIL, PlatformResponses, PlatformTrace
from .platform_reads import PlatformFarmReads, playbook_text
from .platform_store import READY_PLATFORM, claim, finish, require_active, stop
from .case_control import settle_at_boundary
from .seed import WORKSPACE_ID
from .recovery_contracts import RecoveryInterpretation
from .recovery_interpretation import validate_interpretation
from .recovery_platform import RECOVERY_OPERATIONS, REGISTER_RECOVERY
from .recovery_store import INTERPRETATION_KIND
from .storage import connect
from .agent_settings import disabled_tools, role_instructions

MODULE_ID = re.compile(r"\b(?:B\d+-I\d+-M\d+-S\d+-P\d+|(?:panel|module)\s*#?\d{1,2})\b", re.IGNORECASE)
TOOL_RESULT_BYTE_LIMIT = 8_192


class ToolAllowance:
    def __init__(self):
        self.last_results = {}
        self.retried = False
        self.repeat_halt = None

    def repeated(self, operation, arguments, result):
        data = result.get("data")
        if isinstance(data, dict) and data.get("source_kind") == "custom_mcp":
            # A retrieval issues a fresh local receipt even for the same
            # measured sample. Keep measured_at and source configuration.
            result = {**result, "data": {key: value for key, value in data.items()
                                        if key not in ("id", "retrieved_at")}}
        successful = result["status"] == "ok"
        call = (operation, json.dumps(arguments, sort_keys=True, separators=(",", ":")) if successful else None)
        normalized = json.dumps(result, sort_keys=True, separators=(",", ":"))
        previous, count = self.last_results.get(call, (None, 0))
        if successful and previous != normalized:
            self.last_results.pop((operation, None), None)
        count = count + 1 if previous == normalized else 1
        self.last_results[call] = normalized, count
        return count >= 3


class ToolGateway:
    finish_after_evidence = False

    def __init__(self, trace, mcp, operations, *, allowance=None):
        self.trace = trace
        self.scope = trace.scope
        self.mcp = mcp
        with connect(trace.path) as db:
            self.disabled_tools = disabled_tools(db, self.scope.workspace_id, self.scope.agent_id)
        self.operations = tuple(name for name in operations if name not in self.disabled_tools)
        self.allowance = allowance if allowance is not None else ToolAllowance()
        self.evidence: set[str] = set()
        self.serial = asyncio.Lock()
        self.pending = {}

    def allows(self, operation):
        return operation in self.operations

    def begin(self, operation):
        self.trace.check_time()
        try:
            with connect(self.trace.path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                self.trace.require_active(db)
                self.trace.check_time()
                return begin_tool(db, self.scope, self.trace.limits, operation)
        except DiagnosisHalt as exc:
            raise self.trace.fail(exc.code, str(exc)) from None

    def complete(self, attempt, arguments, result):
        self.trace.check_time()
        data = result.get("data")
        attempt.status = result["status"]
        attempt.code = result.get("code")
        attempt.detail = result.get("detail")
        if data is not None:
            if self.is_evidence(attempt, data):
                attempt.evidence_id = self.evidence_id(attempt, data)
            attempt.evidence = data
        with connect(self.trace.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            case = self.trace.require_active(db)
            self.trace.check_time()
            if attempt.evidence_id:
                self.record_evidence(db, attempt, data)
            update_tool(db, self.scope.root_id, attempt)
            self.trace.publish_tools(db, case, [attempt])
        if self.allowance.repeated(attempt.operation, arguments, result):
            self.allowance.repeat_halt = self.trace.fail(
                "repeat_limit", "Three identical tool outcomes returned without new evidence.",
            )
            raise self.allowance.repeat_halt
        if attempt.evidence_id:
            if attempt.operation != "get_evidence" and attempt.operation not in RECOVERY_OPERATIONS:
                self.evidence.add(attempt.evidence_id)
            result["evidence_id"] = attempt.evidence_id
        return json.dumps(result, separators=(",", ":"))

    def is_evidence(self, attempt, data):
        return True

    def evidence_id(self, attempt, data):
        return f"{self.scope.root_id}:read:{attempt.number}"

    def record_evidence(self, db, attempt, data):
        pass

    def audit_batch(self, calls, *, blocked=None):
        first = next(calls, None)
        if first is None:
            return
        accepted = {}
        attempts = []
        refusal = None
        overflow = None
        with connect(self.trace.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            case = self.trace.require_active(db)
            self.trace.check_time()
            for call in chain((first,), calls):
                try:
                    attempt = begin_tool(db, self.scope, self.trace.limits, call.name)
                except DiagnosisHalt as exc:
                    overflow = exc
                    break
                attempts.append(attempt)
                if not self.allows(call.name):
                    attempt.status, attempt.code = "refused", "out_of_scope"
                    attempt.detail = "The assigned role has no grant for this operation."
                elif not call.call_id or call.call_id in accepted:
                    attempt.status, attempt.code = "refused", "provider_error"
                    attempt.detail = "The provider returned an empty or duplicate tool call ID."
                else:
                    accepted[call.call_id] = attempt
                if attempt.status == "refused" and refusal is None:
                    refusal = DiagnosisHalt(attempt.code, attempt.detail)
            halt = blocked or overflow or refusal
            if halt:
                for attempt in attempts:
                    if attempt.status == "running":
                        attempt.status, attempt.code = "cancelled", halt.code
                        attempt.detail = "The batch was blocked before execution."
                    update_tool(db, self.scope.root_id, attempt)
            if attempts:
                self.trace.publish_tools(db, case, attempts)
        if blocked:
            # The terminal response owns the outcome. Its calls were counted
            # above and never registered for execution.
            return
        if halt:
            raise self.trace.fail(halt.code, str(halt))
        self.pending = accepted

    async def invoke(self, operation, context, raw_arguments):
        if context.context is not self.scope:
            raise self.trace.fail("out_of_scope", "The SDK tool call lacks the active diagnostic scope.")
        async with self.serial:
            self.trace.check_time()
            with connect(self.trace.path) as db:
                self.trace.require_active(db)
                if operation in disabled_tools(db, self.scope.workspace_id, self.scope.agent_id):
                    raise self.trace.fail("out_of_scope", "This tool was disabled in the agent settings.")
            attempt = self.pending.pop(context.tool_call_id, None)
            if attempt is None or attempt.operation != operation:
                raise self.trace.fail("provider_error", "The SDK tool call does not match an audited provider attempt.")
            limits = self.trace.limits
            self.trace.io_deadline = monotonic() + min(limits.inactivity_seconds, limits.request_seconds)
            try:
                try:
                    arguments = json.loads(raw_arguments)
                    if not isinstance(arguments, dict):
                        raise ValueError()
                except ValueError:
                    return self.complete(attempt, None, tool_problem(
                        "refused", "invalid_arguments", "Supply a JSON object matching this read's schema.",
                    ))
                while True:
                    outcome = await self.read(operation, arguments)
                    reply = self.complete(attempt, arguments, outcome)
                    if outcome.get("code") in ("superseded", "out_of_scope", "timeout"):
                        raise self.trace.fail(outcome["code"], outcome["detail"])
                    if not outcome.get("retryable") or self.allowance.retried or not self.can_retry(operation):
                        return reply
                    if not self.trace.spend_step_allowance('transient_read_retry'):
                        return reply
                    self.allowance.retried = True
                    attempt = self.begin(operation)
            finally:
                self.trace.io_deadline = None

    def can_retry(self, operation):
        return True

    async def read(self, operation, arguments):
        try:
            self.trace.check_time()
            async with asyncio.timeout(self.trace.expires_at - monotonic()):
                result = await self.mcp.call_tool(operation, arguments)
            self.trace.check_time()
            return self.decode_result(operation, result)
        except (TimeoutError, httpx.TimeoutException):
            return tool_problem("failed", "timeout", "The Solar MCP read exceeded the useful-activity deadline.")
        except httpx.TransportError:
            return tool_problem("failed", "transient_read", "The read transport was interrupted.", retryable=True)
        except McpError as exc:
            if exc.error.code in (408, -32001):
                return tool_problem("failed", "timeout", "The Solar MCP read exceeded its deadline.")
            if exc.error.code == CONNECTION_CLOSED:
                return tool_problem("failed", "transient_read", "The read connection closed.", retryable=True)
            return tool_problem("failed", "invalid_read", "Solar MCP could not complete the read.")
        except (AttributeError, TypeError, ValueError):
            return tool_problem("failed", "invalid_read", "Solar MCP returned an unexpected read result.")

    def decode_result(self, operation, result):
        if len(result.content) == 1 and result.content[0].type == "text":
            return self.decode_text(result.content[0])
        return tool_problem("failed", "invalid_read", "Solar MCP returned an unexpected read result.")

    def decode_text(self, item):
        if item.type == "text":
            if len(item.text.encode()) > TOOL_RESULT_BYTE_LIMIT:
                return tool_problem("failed", "read_result_limit", "This read exceeded the bounded evidence size.")
            decoded = json.loads(item.text)
            if isinstance(decoded, dict) and decoded.get("status") in ("ok", "refused", "failed"):
                return decoded
        return tool_problem("failed", "invalid_read", "Solar MCP returned an unexpected read result.")

    async def sdk_tools(self):
        if not self.operations:
            return []
        tools = [self.sdk_tool(tool) for tool in await self.mcp.list_tools() if self.allows(tool.name)]
        if {tool.name for tool in tools} != set(self.operations):
            raise DiagnosisHalt("provider_unavailable", "The scoped Solar MCP reads are unavailable.")
        return tools

    def sdk_tool(self, tool):
        async def invoke(context, arguments):
            return await self.invoke(tool.name, context, arguments)

        return FunctionTool(tool.name, tool.description or "", tool.inputSchema, invoke)


def tool_problem(status, code, detail, *, retryable=False):
    return {"status": status, "code": code, "detail": detail, "retryable": retryable}


def validate_assessment(value, assignment, gateway, trace):
    if not isinstance(value, PlatformAssessment):
        raise ValueError("Return the complete PlatformAssessment JSON contract.")
    allowed = set(assignment.evidence_ids) | gateway.evidence
    if not trace.optional_sent and assignment.optional_evidence:
        allowed.difference_update(item["id"] for item in json.loads(assignment.optional_evidence))
    cited = set()
    causes = set()
    for item in value.hypotheses:
        supporting, contrary = set(item.evidence_for), set(item.evidence_against)
        if not (supporting | contrary) <= allowed or supporting & contrary:
            raise ValueError("Use exact reference IDs from this case or successful tools, with separate evidence for and against.")
        if (item.state == "supported" and not supporting) or (item.state == "refuted" and not contrary):
            raise ValueError("Supported or refuted hypotheses require the corresponding evidence.")
        causes.add(" ".join(item.cause.casefold().split()))
        cited.update(supporting | contrary)
    if causes & {""} or len(causes) != len(value.hypotheses) or not (cited & gateway.evidence):
        raise ValueError("Give distinct competing hypotheses and cite evidence from at least one completed numerical or quality read.")
    if MODULE_ID.search(value.model_dump_json()):
        raise ValueError("Keep all conclusions at the instrumented electrical scope.")
    return value


class PlatformRuntime:
    def __init__(self, replay, solar, transport=None, limits=None, recovery_criteria=None):
        self.replay = replay
        self.path = replay.path
        self.solar = solar
        self.transport = transport
        self.limits = limits or PlatformLimits.configured()
        self.recovery_criteria = recovery_criteria
        self.proxy = ProxySettings.load()
        self.active = None
        self.assignment = None
        self.trace = None

    async def run(self):
        try:
            while True:
                if self.active is not None and self.active.done():
                    await self.active
                    self.active = self.assignment = self.trace = None
                if self.active is not None:
                    if self.is_active():
                        if monotonic() >= self.trace.expires_at:
                            outcome = self.trace.fail("timeout", TIMEOUT_DETAIL)
                            self.settle(self.assignment, self.trace, outcome.code, str(outcome))
                            self.cancel_stale()
                    else:
                        self.cancel_stale()
                elif assignment := await run_in_threadpool(self.claim_ready):
                    self.assignment = assignment
                    self.trace = self.new_trace(assignment)
                    self.active = asyncio.create_task(self.execute(assignment, self.trace))
                await asyncio.sleep(0.1)
        finally:
            if self.active is not None:
                self.active.cancel()
                await asyncio.gather(self.active, return_exceptions=True)

    def new_trace(self, assignment):
        return PlatformTrace(self.path, assignment, assignment.limits)

    def claim_ready(self):
        # An idle queue performs no write transaction and no provider request.
        with connect(self.path) as db:
            current = db.execute("SELECT run_id FROM replay_clock WHERE workspace_id = ? AND state IN ('running', 'finished')",
                                 (WORKSPACE_ID,)).fetchone()
            ready = current and db.execute(
                READY_PLATFORM, (WORKSPACE_ID, current[0], INTERPRETATION_KIND),
            ).fetchone()
        return self.replay.case_transaction(lambda db, clock: claim(db, clock, self.limits)) if ready else None

    def is_active(self):
        with connect(self.path) as db:
            try:
                require_active(db, self.assignment.scope, check_steering=False)
                return True
            except DiagnosisHalt:
                return False

    def cancel_stale(self):
        if self.active is not None and not self.active.cancelling() and not self.is_active():
            self.active.cancel()

    async def stop(self, case_id, request, actor):
        active = self.assignment is not None and self.assignment.scope.task_id == request.task_id
        if active and self.trace:
            try:
                self.trace.persist_partial(force=True)
            except DiagnosisHalt:
                pass
        task = self.replay.case_transaction(lambda db, clock: stop(db, clock, case_id, request, actor), stop_skip=True)
        if active and task and self.active:
            self.active.cancel()
        return task

    async def execute(self, assignment, trace):
        code, detail = "provider_error", "Platform diagnosis ended before completion."
        assessment = None
        try:
            if self.proxy is None:
                raise DiagnosisHalt("provider_unavailable", "Configure the local CLI Proxy to run Platform diagnosis.")
            async with asyncio.timeout(assignment.deadline - monotonic()):
                assessment = await self.run_agent(assignment, trace)
            trace.check_time()
            activity = "interpretation" if assignment.verification else "assessment"
            code, detail = "validated", f"Platform {activity} validated. Farm Manager decision is ready."
        except asyncio.CancelledError:
            code, detail = "interrupted", "Platform diagnosis was interrupted."
        except (TimeoutError, APITimeoutError):
            code, detail = "timeout", TIMEOUT_DETAIL
        except DiagnosisHalt as exc:
            code, detail = exc.code, str(exc)
        except MaxTurnsExceeded:
            code, detail = "root_limit", "The original diagnostic model-turn allowance is exhausted."
        except Exception as exc:
            if trace.halt:
                code, detail = trace.halt.code, str(trace.halt)
            else:
                detail = f"Platform diagnosis encountered a runtime error ({type(exc).__name__})."
        finally:
            self.settle(assignment, trace, code, detail, assessment if code == "validated" else None)

    def settle(self, assignment, trace, code, detail, assessment=None):
        def commit(db, clock):
            if settle_at_boundary(db, clock, assignment.scope):
                return
            try:
                require_active(db, assignment.scope)
            except DiagnosisHalt:
                if trace.output:
                    db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ? AND outcome = 'paused'",
                               (trace.output, assignment.scope.root_id))
                finish(db, clock, assignment.scope, code, detail)
                return
            outcome_code, outcome_detail, account = code, detail, assessment
            if code == "validated" and monotonic() >= assignment.deadline:
                outcome_code, outcome_detail, account = "timeout", TIMEOUT_DETAIL, None
            db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?", (
                None if account else trace.output or None, assignment.scope.root_id,
            ))
            finish(db, clock, assignment.scope, outcome_code, outcome_detail, account)
            if self.replay.manager_enabled and outcome_code not in ("validated", "stopped", "interrupted", "superseded"):
                from .case_store import case_summary
                from .manager_store import queue_escalation
                row = db.execute("SELECT * FROM operational_cases WHERE id = ?", (assignment.scope.case_id,)).fetchone()
                queue_escalation(db, clock, case_summary(row), assignment.scope.task_id, outcome_detail)

        self.replay.case_transaction(commit)

    async def run_agent(self, assignment, trace):
        limits = assignment.limits
        verification = assignment.verification
        reads = None if verification else PlatformFarmReads(
            self.path, assignment.scope, self.recovery_criteria, trace.check_time,
        )
        connection = nullcontext() if verification else self.solar.connect_platform(reads, limits.inactivity_seconds)
        async with httpx.AsyncClient(
            transport=self.transport, timeout=limits.inactivity_seconds, trust_env=False,
            event_hooks={"request": [trace.outgoing], "response": [trace.incoming]},
        ) as http, connection as mcp:
            client = AsyncOpenAI(base_url=self.proxy.base_url, api_key=self.proxy.key, http_client=http, max_retries=0)
            gateway = ToolGateway(trace, mcp, reads.operations if reads else ())
            instructions = (
                f"{role_instructions(self.path, assignment.scope.workspace_id, assignment.scope.agent_id)}\nSelected static playbook\n{playbook_text(assignment.playbook)}\n"
                "Static playbook index: soiling, string-mppt, inverter, weather, coverage.\n"
                "Task authority: selected farm and committed snapshot, initial diagnostic assessment only."
            )
            if reads and REGISTER_RECOVERY in reads.operations:
                instructions += (
                    "\nPreregister recovery if committed inputs support a verification boundary. "
                    "Use get_recovery_inputs for source IDs and time windows. Code freezes the baseline and computes any eventual verdict."
                )
            if verification:
                instructions = (
                    "Act as Platform Engineer. Interpret the immutable numerical verdict in this checkpoint. "
                    "Select the grounded finding, cite exact evidence IDs, and choose a supported next test "
                    "when listed. Recovery applies to the registered measurement and footprint."
                )
            agent = Agent(
                name="Platform Engineer", instructions=instructions, tools=await gateway.sdk_tools(),
                model=PlatformResponses(client, trace, gateway),
                output_type=RecoveryInterpretation if verification else PlatformAssessment,
                model_settings=ModelSettings(
                    parallel_tool_calls=False, max_tokens=limits.response_reserve, store=False,
                    reasoning=Reasoning(effort=limits.effort), extra_body={"service_tier": limits.tier},
                ),
            )
            instruction = "Interpret" if verification else "Assess"
            inputs = [{"role": "user", "content": f"{instruction} this committed case checkpoint.\n{assignment.checkpoint}"}]
            if assignment.optional_evidence:
                inputs.append({"role": "user", "content": OPTIONAL_PREFIX + assignment.optional_evidence})
            if not verification and (memory := operational_prompt(
                self.path, assignment.scope, "platform_engineer", assignment.scope.asset_id,
            )):
                agent.instructions += "\n" + FACT_POLICY
                inputs.append(memory)
            activity = "interpretation" if verification else "assessment"
            for correction in (False, True):
                trace.check_time()
                remaining = limits.root_turns - len(trace.requests)
                if remaining <= 0:
                    raise DiagnosisHalt("root_limit", "The original diagnostic model-turn allowance is exhausted.")
                try:
                    result = await consume(agent, inputs, assignment.scope, remaining, trace)
                    trace.check_time()
                    if verification:
                        return validate_interpretation(result, verification)
                    return validate_assessment(result, assignment, gateway, trace)
                except (ModelBehaviorError, ValueError) as exc:
                    if trace.halt:
                        raise trace.halt from None
                    if isinstance(exc, ModelBehaviorError) and not trace.terminal_text:
                        raise
                    if correction or not trace.begin_correction():
                        raise DiagnosisHalt("invalid_output", "Platform output remained unvalidated after one correction.") from None
                    reason = str(exc) if isinstance(exc, ValueError) else "The response did not match the required JSON contract."
                    repair = {
                        "validation_problem": reason,
                        "prior_read_evidence_ids": sorted(gateway.evidence),
                    }
                    # Retain the same step's completed tool exchanges as protected evidence.
                    inputs = [*trace.last_input, {
                        "role": "user", "content": f"Correct the {activity} once.\n{json.dumps(repair)}",
                    }]


async def consume(agent, inputs, scope, remaining, trace):
    result = Runner.run_streamed(
        agent, inputs, context=scope, max_turns=remaining,
        run_config=RunConfig(tracing_disabled=True, trace_include_sensitive_data=False),
    )
    try:
        async with aclosing(result.stream_events()) as stream:
            async for _event in stream:
                if trace.halt:
                    result.cancel()
                    raise trace.halt
        if result.run_loop_exception:
            raise result.run_loop_exception
    finally:
        if not result.is_complete:
            result.cancel()
        if result.run_loop_task is not None:
            await asyncio.gather(result.run_loop_task, return_exceptions=True)
    if trace.halt:
        raise trace.halt
    return result.final_output
