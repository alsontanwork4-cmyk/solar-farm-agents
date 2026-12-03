import asyncio
from time import monotonic

import httpx
from agents import Agent, ModelSettings
from agents.exceptions import MaxTurnsExceeded, ModelBehaviorError
from openai import APITimeoutError, AsyncOpenAI
from openai.types.shared import Reasoning

from .manager_contracts import ManagerProposal, PlanningPolicy
from .manager_guides import case_playbook, decision_guides
from .case_holds import no_hold
from .manager_store import MANAGER_EVENT, claim, require_active, select, settle
from .manager_tools import ManagerTools
from .memory_context import FACT_POLICY, operational_prompt
from .platform_config import DiagnosisHalt
from .platform_model import PlatformResponses, PlatformTrace, input_ceiling
from .platform_runtime import PlatformRuntime, ToolGateway, consume
from .storage import connect
from .agent_settings import role_instructions


class ManagerTrace(PlatformTrace):
    event_kind = MANAGER_EVENT

    def require_active(self, db):
        return require_active(db, self.scope)

    def input_cost(self, body):
        count, images = input_ceiling(body)
        if images:
            raise self.fail("out_of_scope", "Manager decisions have no image input grant.")
        return count, images


class ManagerGateway(ToolGateway):
    def __init__(self, trace, mcp, planning):
        super().__init__(trace, mcp, planning.operations)
        self.planning = planning
        self.completed_comparisons = set()

    def sdk_tool(self, tool):
        function = super().sdk_tool(tool)
        function.is_enabled = lambda _context, _agent: self.planning.decision_estimate is None
        return function

    def complete(self, attempt, arguments, result):
        reply = super().complete(attempt, arguments, result)
        if attempt.operation == "compare_action_options" and attempt.status == "ok":
            self.completed_comparisons.add(result["data"]["id"])
        return reply


class ManagerRuntime(PlatformRuntime):
    def __init__(self, replay, solar, transport, limits, policy=None):
        super().__init__(replay, solar, transport, limits)
        self.policy = policy or PlanningPolicy()

    def new_trace(self, run):
        return ManagerTrace(self.path, run, run.limits)

    def claim_ready(self):
        with connect(self.path) as db:
            ready = db.execute(f"""
                SELECT 1 FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
                JOIN replay_clock r USING (workspace_id, run_id)
                WHERE t.state = 'ready' AND (t.kind = 'decision' OR t.kind GLOB 'decision:*')
                    AND r.state IN ('running', 'finished')
                    AND NOT EXISTS (SELECT 1 FROM case_holds h WHERE h.id = c.id || ':manager-stop'
                                    AND json_extract(h.record, '$.released_at') IS NULL)
                    AND {no_hold("c.id", "user_stop", "instruction_conflict")} LIMIT 1
            """).fetchone()
        return self.replay.case_transaction(lambda db, clock: claim(db, clock, self.limits)) if ready else None

    def is_active(self):
        with connect(self.path) as db:
            try:
                require_active(db, self.assignment.scope, check_steering=False)
                return True
            except DiagnosisHalt:
                return False

    def settle(self, run, trace, code, detail, result=None):
        self.replay.case_transaction(lambda db, clock: settle(db, clock, run, trace, code, detail, result, self.policy))

    async def execute(self, run, trace):
        code, detail, result = "provider_error", "Manager reasoning ended before a decision.", None
        try:
            if self.proxy is None:
                raise DiagnosisHalt("provider_unavailable", "Configure the local CLI Proxy to reason on this case.")
            async with asyncio.timeout(run.deadline - monotonic()):
                result = await self.run_agent(run, trace)
            trace.check_time()
            code, detail = "validated", "Farm Manager returned a scoped decision."
        except asyncio.CancelledError:
            code, detail = "interrupted", "Manager reasoning was interrupted."
        except (TimeoutError, APITimeoutError):
            code, detail = "timeout", "Manager reasoning exceeded the original request or step deadline."
        except DiagnosisHalt as exc:
            code, detail = exc.code, str(exc)
        except MaxTurnsExceeded:
            code, detail = "root_limit", "The original Manager model-turn allowance is exhausted."
        except Exception as exc:
            if trace.halt:
                code, detail = trace.halt.code, str(trace.halt)
            else:
                detail = f"Manager reasoning encountered a runtime error ({type(exc).__name__})."
        finally:
            self.settle(run, trace, code, detail, result)

    def instructions(self, run):
        text = f"FARM MANAGER DECISION\n{role_instructions(self.path, run.scope.workspace_id, run.scope.agent_id)}"
        with connect(self.path) as db:
            guides = decision_guides(case_playbook(db, run.scope.case_id))
        return f"{text}\n\nDecision guide for this case\n{guides}" if guides else text

    async def run_agent(self, run, trace):
        limits = run.limits
        tools = ManagerTools(self.path, run, limits, self.policy, trace.check_time)
        async with httpx.AsyncClient(
            transport=self.transport, timeout=limits.inactivity_seconds, trust_env=False,
            event_hooks={"request": [trace.outgoing], "response": [trace.incoming]},
        ) as http, self.solar.connect_manager(tools, limits.inactivity_seconds) as mcp:
            client = AsyncOpenAI(base_url=self.proxy.base_url, api_key=self.proxy.key, http_client=http, max_retries=0)
            gateway = ManagerGateway(trace, mcp, tools)
            agent = Agent(
                name="Farm Manager", instructions=self.instructions(run),
                tools=await gateway.sdk_tools(), model=PlatformResponses(client, trace, gateway), output_type=ManagerProposal,
                model_settings=ModelSettings(
                    parallel_tool_calls=False, max_tokens=limits.response_reserve, store=False,
                    reasoning=Reasoning(effort=limits.effort), extra_body={"service_tier": limits.tier},
                ),
            )
            inputs = [{"role": "user", "content": run.checkpoint}]
            if memory := operational_prompt(self.path, run.scope, "farm_manager", run.scope.asset_id):
                agent.instructions += "\n" + FACT_POLICY
                inputs.append(memory)
            for correction in (False, True):
                remaining = limits.root_turns - len(trace.requests)
                if remaining <= 0:
                    raise DiagnosisHalt("root_limit", "The original Manager model-turn allowance is exhausted.")
                try:
                    result = await consume(agent, inputs, run.scope, remaining, trace)
                    shown = {key: tools.estimates[key] for key in gateway.completed_comparisons}
                    return select(result, shown)
                except (ModelBehaviorError, ValueError) as exc:
                    if trace.halt:
                        raise trace.halt from exc
                    if correction or not trace.begin_correction():
                        raise DiagnosisHalt("invalid_output", "The decision did not validate after one correction.") from None
                    reason = str(exc) if isinstance(exc, ValueError) else "Use the required structured decision schema."
                    inputs = [*trace.last_input, {"role": "user", "content": f"Correct the decision once. {reason}"}]
