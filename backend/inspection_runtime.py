import asyncio
import base64
import json
from pathlib import Path
from time import monotonic

import httpx
from agents import Agent, ModelSettings, ToolOutputImage, ToolOutputText
from agents.exceptions import MaxTurnsExceeded, ModelBehaviorError
from openai import APITimeoutError, AsyncOpenAI
from openai.types.shared import Reasoning

from .field_ops_model import IMAGE_TOKEN_RESERVE, image_receipt
from .inspection_capture import CaptureMissing
from .inspection_claims import validate_report
from .inspection_job_tools import InspectionTools, recovery_reports
from .inspection_jobs_contracts import InspectionOrderAck, InspectionReportResult
from .inspection_workflow import READY_INSPECTION, ready_step, require_active, settle
from .memory_context import FACT_POLICY, operational_prompt
from .platform_config import DiagnosisHalt
from .platform_model import IMAGE_TOKEN_CEILING, PlatformResponses, PlatformTrace, input_ceiling
from .platform_runtime import PlatformRuntime, ToolGateway, consume, tool_problem
from .recovery_platform import GET_RECOVERY_INPUTS, REGISTER_RECOVERY
from .seed import WORKSPACE_ID
from .storage import connect

POLICY = Path(__file__).parent / 'agents'


class InspectionTrace(PlatformTrace):
    event_kind = 'case.inspection_changed'
    def __init__(self, path, run):
        super().__init__(path, run, run.limits)
        self.image_exchange = None
        self.image_extras = {}

    def require_active(self, db):
        return require_active(db, self.scope)

    def request_extras(self):
        return self.image_extras

    def input_cost(self, body):
        count, images = input_ceiling(body)
        self.image_extras = {}
        if images == 0:
            if self.image_exchange:
                raise self.fail('missing_input', 'The selected pixels were missing from the model request.')
            return count, images
        try:
            expected_call, expected_text, expected_images = self.image_exchange
            call = next(item for item in body['input'] if item.get('type') == 'function_call' and item.get('call_id') == expected_call)
            output = next(item['output'] for item in body['input']
                          if item.get('type') == 'function_call_output' and item.get('call_id') == expected_call)
            if call['name'] != 'read_inspection_evidence' or images != len(expected_images) or len(output) != images + 1:
                raise ValueError()
            if output[0] != {'type': 'input_text', 'text': expected_text}:
                raise ValueError()
            verified = []
            for item, expected in zip(output[1:], expected_images, strict=True):
                media, encoded = item['image_url'].split(';base64,', 1)
                pixels = base64.b64decode(encoded, validate=True)
                receipt = image_receipt(expected['evidence_id'], media.removeprefix('data:'), pixels)
                if item['type'] != 'input_image' or any(expected[key] != value for key, value in receipt.model_dump().items()):
                    raise ValueError()
                verified.append(receipt)
        except (TypeError, ValueError, KeyError, StopIteration) as exc:
            raise self.fail('missing_input', 'Serialized image inputs did not match the authorized inspection pixels.') from exc
        self.image_extras = {'inspection_images': verified, 'inspection_tool_call_id': expected_call}
        # The inspection source is a validated, fixed-size wide frame. Use
        # SOL-02's known-frame reserve instead of the arbitrary image ceiling.
        return count - images * IMAGE_TOKEN_CEILING + images * IMAGE_TOKEN_RESERVE, images


class InspectionGateway(ToolGateway):
    def __init__(self, trace, mcp, operations, expected):
        super().__init__(trace, mcp, operations)
        self.expected = expected
        self.image_result = []
        self.job_id = None
        self.result_id = None
        self.status_reads = 0
        self.reported_problem = None
        self.reported_code = None
        self.delivered = False

    def evidence_id(self, attempt, data):
        if attempt.operation == 'read_inspection_evidence':
            return data['evidence']['id']
        if attempt.operation == REGISTER_RECOVERY:
            return data['contract_id']
        return data.get('job_id')

    def can_retry(self, operation):
        return operation not in ('request_inspection', REGISTER_RECOVERY)

    async def read(self, operation, arguments):
        if operation == 'read_inspection_evidence' and self.delivered:
            return tool_problem('refused', 'already_read', 'Use the evidence already delivered in this step.')
        return await super().read(operation, arguments)

    def decode_result(self, operation, result):
        if operation != 'read_inspection_evidence' or not result.content:
            return super().decode_result(operation, result)
        head, *frames = result.content
        payload = self.decode_text(head)
        if payload['status'] != 'ok':
            return payload
        if payload.get('data') != self.expected or self.expected is None:
            return tool_problem('failed', 'missing_input', 'Solar MCP evidence did not match the committed job.')
        images = self.expected['images']
        try:
            if len(frames) != len(images):
                raise ValueError()
            for frame, wanted in zip(frames, images, strict=True):
                if frame.type != 'image':
                    raise ValueError()
                actual = image_receipt(wanted['evidence_id'], frame.mimeType, base64.b64decode(frame.data, validate=True))
                if any(wanted[key] != value for key, value in actual.model_dump().items()):
                    raise ValueError()
        except (TypeError, ValueError):
            return tool_problem('failed', 'missing_input', 'Solar MCP did not deliver the exact authorized inspection pixels.')
        self.image_result = frames
        self.delivered = True
        return payload

    def complete(self, attempt, arguments, result):
        data = result.get('data', {})
        text = super().complete(attempt, arguments, result)
        if result['status'] != 'ok':
            self.reported_problem = result.get('detail')
            self.reported_code = result.get('code')
            if self.reported_code == 'missing_input' or (
                attempt.operation == 'read_inspection_evidence' and self.reported_code == 'transient_read' and self.allowance.retried
            ):
                raise self.trace.fail(self.reported_code, self.reported_problem)
        if attempt.operation == 'get_job' and data.get('status') == 'waiting_for_event':
            self.status_reads += 1
            if self.status_reads >= 2:
                raise self.trace.fail('repeat_limit', 'Two unchanged status reads ended the step. Waiting for the completion event.')
        if attempt.operation == 'request_inspection' and result['status'] == 'ok':
            self.job_id = data['job_id']
        if attempt.operation == 'read_inspection_evidence' and result['status'] == 'ok':
            self.result_id = data['evidence']['id']
        if not self.image_result:
            return text
        frames, self.image_result = self.image_result, []
        return [ToolOutputText(text=text), *(ToolOutputImage(image_url=f'data:{f.mimeType};base64,{f.data}') for f in frames)]

    async def invoke(self, operation, context, raw_arguments):
        result = await super().invoke(operation, context, raw_arguments)
        if isinstance(result, list):
            text = result[0].text
            self.trace.image_exchange = (context.tool_call_id, text, json.loads(text)['data']['images'])
        return result


class InspectionRuntime(PlatformRuntime):
    def new_trace(self, run):
        return InspectionTrace(self.path, run)

    def claim_ready(self):
        with connect(self.path) as db:
            current = db.execute("SELECT run_id FROM replay_clock WHERE workspace_id = ? AND state IN ('running', 'finished')",
                                 (WORKSPACE_ID,)).fetchone()
            queued = current and db.execute(READY_INSPECTION, (WORKSPACE_ID, current[0])).fetchone()
        return self.replay.case_transaction(lambda db, clock: ready_step(db, clock, self.limits)) if queued else None

    def is_active(self):
        with connect(self.path) as db:
            try:
                require_active(db, self.assignment.scope, check_steering=False)
                return True
            except DiagnosisHalt:
                return False

    def settle(self, run, trace, code, detail, report=None):
        self.replay.case_transaction(lambda db, clock: settle(db, clock, run, trace, code, detail, report))

    async def execute(self, run, trace):
        code, detail, report = 'provider_error', 'Inspection reasoning ended before completion.', None
        try:
            if self.proxy is None:
                raise DiagnosisHalt('provider_unavailable', 'Configure the local CLI Proxy to run assigned inspections.')
            async with asyncio.timeout(run.deadline - monotonic()):
                report = await self.run_agent(run, trace)
            trace.check_time()
            code, detail = 'validated', 'The scoped inspection result was validated.'
        except asyncio.CancelledError:
            code, detail = 'interrupted', 'Inspection reasoning was interrupted.'
        except (TimeoutError, APITimeoutError):
            code, detail = 'timeout', 'Inspection reasoning exceeded its useful-activity or original time allowance.'
        except DiagnosisHalt as exc:
            code, detail = exc.code, str(exc)
        except MaxTurnsExceeded:
            code, detail = 'root_limit', 'The original inspection model-turn allowance is exhausted.'
        except Exception as exc:
            if trace.halt:
                code, detail = trace.halt.code, str(trace.halt)
            else:
                detail = f'Inspection reasoning encountered a runtime error ({type(exc).__name__}).'
        finally:
            self.settle(run, trace, code, detail, report if code == 'validated' else None)

    async def run_agent(self, run, trace):
        limits, scope = run.limits, run.scope
        prepare_cleaning, electrical_report = recovery_reports(run.prior)
        tools = InspectionTools(self.replay, self.solar.captures, scope, lambda: trace.expires_at,
                                criteria=self.recovery_criteria, prepare_cleaning=prepare_cleaning, electrical_report=electrical_report)
        try:
            expected = tools.evidence_payload(run.job, tools.selected_frames(run.job))
        except CaptureMissing as exc:
            raise DiagnosisHalt('missing_input', 'Authorized inspection pixels were unavailable.') from exc
        async with httpx.AsyncClient(
            transport=self.transport, timeout=limits.inactivity_seconds, trust_env=False,
            event_hooks={'request': [trace.outgoing], 'response': [trace.incoming]},
        ) as http, self.solar.connect_inspection(tools, limits.inactivity_seconds) as mcp:
            client = AsyncOpenAI(base_url=self.proxy.base_url, api_key=self.proxy.key, http_client=http, max_retries=0)
            gateway = InspectionGateway(trace, mcp, tools.operations, expected)
            role_policy = POLICY / scope.agent_id
            instructions = '\n\n'.join((scope.kind.upper().replace('_', ' '), (role_policy / 'soul.md').read_text(),
                                        (role_policy / 'inspection.md').read_text()))
            if GET_RECOVERY_INPUTS in tools.operations and run.job and run.job.quote.inspection_type == 'sensor_check':
                instructions += (
                    '\nCheck instrument independence, alignment, cleanliness and qualified minutes. '
                    'Read the exact evidence and get_recovery_inputs. Only a populated draft permits reference '
                    'agreement verification for the supported channel. Copy one unchanged draft to '
                    'register_recovery_contract and return the scoped synthesis. The service has no energy benefit.'
                )
            elif electrical_report:
                instructions += (
                    '\nRead the committed inspection evidence, then call get_recovery_inputs. '
                    'Only a populated draft combines supported target evidence and the affected electrical baseline. '
                    'If the evidence supports that exact repair, copy one unchanged draft with its service_target '
                    'to register_recovery_contract. If no draft is available, carry the scoped observation forward '
                    'without proposing a unique repair. Then return the scoped synthesis.'
                )
            elif GET_RECOVERY_INPUTS in tools.operations:
                instructions += (
                    '\nIf the surface deposit observation and electrical loss support a cleaning option, call '
                    'get_recovery_inputs. Its drafts use committed telemetry. Choose an exact serviced scope and '
                    'copy one unchanged draft to register_recovery_contract. Consider the block AC draft when '
                    'multiple affected inverters support a block-wide deficit. Otherwise consider the sampled MPPT '
                    'DC draft. A sample photo by itself gives no whole-block proof. Then return the scoped synthesis.'
                )
            order = scope.kind == 'inspection_order'
            agent = Agent(
                name='Platform Engineer' if scope.agent_id == 'platform_engineer' else 'Field Ops Manager',
                instructions=instructions, tools=await gateway.sdk_tools(), model=PlatformResponses(client, trace, gateway),
                output_type=InspectionOrderAck if order else InspectionReportResult,
                model_settings=ModelSettings(parallel_tool_calls=False, max_tokens=limits.response_reserve, store=False,
                                             reasoning=Reasoning(effort=limits.effort), extra_body={'service_tier': limits.tier}),
            )
            inputs = [{'role': 'user', 'content': run.checkpoint}]
            if not order and (memory := operational_prompt(self.path, scope, scope.agent_id, scope.asset_id)):
                agent.instructions += '\n' + FACT_POLICY
                inputs.append(memory)
            for correction in (False, True):
                remaining = limits.root_turns - len(trace.requests)
                if remaining <= 0:
                    raise DiagnosisHalt('root_limit', 'The original inspection model-turn allowance is exhausted.')
                try:
                    result = await consume(agent, inputs, scope, remaining, trace)
                    if order and gateway.job_id:
                        return None
                    if order:
                        raise DiagnosisHalt(gateway.reported_code or 'missing_input',
                                            gateway.reported_problem or 'Field Ops submitted no authorized job.')
                    if expected and expected['images'] and not any(
                        receipt.inspection_images and receipt.response_status == 'completed' for receipt in trace.requests
                    ):
                        raise DiagnosisHalt(gateway.reported_code or 'missing_input',
                                            gateway.reported_problem or 'The model did not receive the authorized pixels.')
                    return validate_report(result, run.job, gateway.result_id, previous=run.prior,
                                           synthesis=scope.kind == 'inspection_synthesis')
                except (ModelBehaviorError, ValueError) as exc:
                    if trace.halt:
                        raise trace.halt
                    if order:
                        raise DiagnosisHalt(gateway.reported_code or 'invalid_output',
                                            gateway.reported_problem or 'The order response did not validate.') from None
                    reason = str(exc) if isinstance(exc, ValueError) else 'Use the structured claim schema.'
                    if correction or not trace.spend_step_allowance('structured_output_correction'):
                        raise DiagnosisHalt('invalid_output', f'Inspection claims did not validate after one correction. {reason}')
                inputs = [*trace.last_input, {'role': 'user', 'content':
                          f'{reason} Copy the tool result’s evidence_id and select only supported claims and asset IDs.'}]
