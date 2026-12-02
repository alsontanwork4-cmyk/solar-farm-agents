import asyncio
import json
from contextlib import aclosing
from datetime import UTC, datetime
from time import monotonic

import httpx
from agents import OpenAIResponsesModel

from .ai_spend import accounted_usage
from .case_store import publish_case_event
from .platform_config import DiagnosisHalt
from .platform_contracts import PlatformRequest, PlatformUsage
from .platform_ledger import reserve_request, update_request
from .platform_store import require_active
from .replay import read_clock, site_for_replay
from .storage import connect

OPTIONAL_PREFIX = "Optional older case observations\n"
MAX_PARTIAL_CHARS = 15_000
IMAGE_TOKEN_CEILING = 24_000


def input_ceiling(value) -> tuple[int, int]:
    """Conservatively count UTF-8 serialized text and maximum per-image overhead."""
    images = 0

    def strip_images(item):
        nonlocal images
        if isinstance(item, list):
            return [strip_images(child) for child in item]
        if not isinstance(item, dict):
            return item
        if item.get("type") == "input_image":
            images += 1
            return {key: child for key, child in item.items() if key not in ("image_url", "file_id")}
        return {key: strip_images(child) for key, child in item.items()}

    text = json.dumps(strip_images(value), ensure_ascii=False, separators=(",", ":"))
    return len(text.encode("utf-8")) + images * IMAGE_TOKEN_CEILING, images


def optional_item(item):
    if not isinstance(item, dict) or item.get("role") != "user":
        return False
    content = item.get("content")
    if isinstance(content, str):
        return content.startswith(OPTIONAL_PREFIX)
    return (
        isinstance(content, list) and len(content) == 1 and isinstance(content[0], dict)
        and content[0].get("type") == "input_text" and content[0]["text"].startswith(OPTIONAL_PREFIX)
    )


class TrimOptional(Exception):
    pass


class PlatformTrace:
    def __init__(self, path, assignment, limits):
        self.path = path
        self.scope = assignment.scope
        self.limits = limits
        self.requests: list[PlatformRequest] = []
        self.halt: DiagnosisHalt | None = None
        self.output = ""
        self.terminal_text = False
        self.trimmed = False
        self.optional_sent = False
        self.published = 0.0
        self.last_input = []

    def fail(self, code, detail):
        if self.halt is None:
            self.halt = DiagnosisHalt(code, detail)
        return self.halt

    async def outgoing(self, request: httpx.Request):
        if self.halt:
            raise self.halt
        body = json.loads(request.content)
        if not body.get("stream") or body.get("max_output_tokens") != self.limits.response_reserve:
            raise self.fail("provider_error", "The request did not match the configured streaming and output bounds.")
        if any(body.get(key) for key in ("previous_response_id", "conversation", "prompt")):
            raise self.fail("context_limit", "Uncounted remote context is outside this diagnostic's scope.")
        count, images = input_ceiling(body)
        optional = any(optional_item(item) for item in body["input"])
        if count > self.limits.input_budget:
            if optional:
                raise TrimOptional
            raise self.fail("context_limit", "Protected task context exceeds the model input budget.")
        reserve = count * self.limits.input_usd_per_million + self.limits.response_reserve * self.limits.output_usd_per_million
        receipt = PlatformRequest(
            number=len(self.requests) + 1, model_requested=body["model"], effort=body["reasoning"]["effort"],
            service_tier_requested=body.get("service_tier"), input_token_ceiling=count,
            input_budget=self.limits.input_budget, response_token_ceiling=self.limits.response_reserve, image_count=images,
            config_version=self.limits.config_stamp, pricing_version=self.limits.pricing_stamp,
            input_ceiling_usd_per_million=self.limits.input_usd_per_million,
            output_ceiling_usd_per_million=self.limits.output_usd_per_million,
            reserved_microusd=reserve, accounted_microusd=reserve,
        )
        try:
            with connect(self.path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                require_active(db, self.scope)
                reserve_request(db, self.scope, self.limits, receipt)
        except DiagnosisHalt as exc:
            raise self.fail(exc.code, str(exc)) from None
        self.requests.append(receipt)
        self.last_input = body["input"]
        self.optional_sent |= optional
        self.terminal_text = False

    async def incoming(self, response: httpx.Response):
        receipt = self.requests[-1]
        receipt.http_status = response.status_code
        self.update(receipt)
        if response.is_error:
            await response.aclose()
            raise self.fail("provider_error", f"CLI Proxy returned HTTP {response.status_code}.")

    def update(self, receipt):
        # Reconcile only this request's pre-existing reservation, including after reset.
        with connect(self.path) as db, db:
            update_request(db, self.scope, receipt)

    def terminal(self, event):
        response = event.response
        row = self.requests[-1]
        row.response_id = response.id
        row.response_status = response.status or event.type.removeprefix("response.")
        row.model_returned = response.model
        row.service_tier_returned = response.service_tier
        usage = response.usage
        amount = accounted_usage(self.limits, usage.input_tokens, usage.output_tokens, usage.total_tokens) if usage else None
        if amount is not None:
            row.usage = PlatformUsage(
                input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, total_tokens=usage.total_tokens,
                cached_input_tokens=getattr(usage.input_tokens_details, "cached_tokens", None),
                reasoning_tokens=getattr(usage.output_tokens_details, "reasoning_tokens", None),
            )
            row.accounted_microusd = amount
        self.update(row)
        content = [item for output in response.output if output.type == "message" for item in output.content]
        if any(item.type == "refusal" for item in content):
            raise self.fail("provider_refusal", "The provider refused the Platform assignment.")
        text = "".join(item.text for item in content if item.type == "output_text")
        if text:
            self.output = text[:MAX_PARTIAL_CHARS]
            self.terminal_text = True
            self.persist_partial(force=True)
            if len(text) > MAX_PARTIAL_CHARS:
                raise self.fail("output_limit", "The Platform response exceeded the output bound.")
        if event.type != "response.completed":
            if getattr(response.incomplete_details, "reason", None) == "max_output_tokens":
                raise self.fail("output_limit", "The provider exhausted the reserved output tokens.")
            raise self.fail("provider_error", "The provider ended the Platform response without completion.")
        return [output for output in response.output if output.type == "function_call"]

    def delta(self, value):
        if self.terminal_text:
            return
        self.output = (self.output + value)[:MAX_PARTIAL_CHARS + 1]
        if len(self.output) > MAX_PARTIAL_CHARS:
            self.output = self.output[:MAX_PARTIAL_CHARS]
            self.persist_partial(force=True)
            raise self.fail("output_limit", "The Platform response exceeded the output bound.")
        self.persist_partial()

    def persist_partial(self, *, force=False):
        now = monotonic()
        if not self.output or (not force and now - self.published < 0.4):
            return
        with connect(self.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            case = require_active(db, self.scope)
            db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?", (self.output, self.scope.root_id))
            clock = read_clock(db, site_for_replay(db))
            publish_case_event(db, "case.diagnostic_activity", case, clock.farm_time, datetime.now(UTC))
        self.published = now


class PlatformResponses(OpenAIResponsesModel):
    def __init__(self, client, trace, gateway):
        super().__init__(trace.limits.model, client)
        self.trace = trace
        self.gateway = gateway

    async def stream_response(self, system_instructions, input, model_settings, *args, **kwargs):
        limits = self.trace.limits
        loop = asyncio.get_running_loop()
        async with asyncio.timeout(limits.request_seconds):
            while True:
                current = input
                if self.trace.trimmed and isinstance(input, list):
                    current = [item for item in input if not optional_item(item)]
                stream = super().stream_response(system_instructions, current, model_settings, *args, **kwargs)
                try:
                    async with aclosing(stream):
                        useful_until = loop.time() + limits.inactivity_seconds
                        while True:
                            try:
                                async with asyncio.timeout_at(useful_until):
                                    event = await anext(stream)
                            except StopAsyncIteration:
                                return
                            if event.type in ("response.completed", "response.failed", "response.incomplete"):
                                for call in self.trace.terminal(event):
                                    if not self.gateway.allows(call.name):
                                        self.gateway.refuse_unknown(call.name)
                            if event.type == "response.output_text.delta":
                                self.trace.delta(event.delta)
                            if useful_activity(event):
                                useful_until = loop.time() + limits.inactivity_seconds
                            yield event
                except TrimOptional:
                    self.trace.trimmed = True
                    continue


def useful_activity(event):
    if event.type in ("response.output_item.done", "response.completed", "response.failed", "response.incomplete"):
        return True
    return event.type.startswith(("response.output_text.", "response.function_call_arguments.",
                                  "response.reasoning_text.", "response.reasoning_summary_text.")) and bool(
        getattr(event, "delta", None),
    )
