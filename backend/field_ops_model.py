import asyncio
import base64
import json
import os
from contextlib import aclosing
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from agents import OpenAIResponsesModel
from dotenv import dotenv_values

from .field_ops_contracts import ImageReceipt, ModelRequestReceipt
from .solar_mcp import FRAME_TOOL, FrameSelection

MODEL = "gpt-6.2-sol"
EFFORT = "high"
SERVICE_TIER = "fast"
MAX_TURNS = 2
MAX_OUTPUT_TOKENS = 1200
MAX_INPUT_ESTIMATE = 16_000
IMAGE_TOKEN_RESERVE = 2_000


class VisionFailure(Exception):
    pass


@dataclass(frozen=True, repr=False)
class ProxySettings:
    base_url: str
    key: str

    @classmethod
    def load(cls):
        local = dotenv_values(Path(__file__).resolve().parents[1] / ".env", interpolate=False)
        url = os.environ.get("OPENAI_BASE_URL") or local.get("OPENAI_BASE_URL") or ""
        key = os.environ.get("OPENAI_API_KEY") or local.get("OPENAI_API_KEY")
        try:
            parsed = urlsplit(url)
        except ValueError:
            return None
        if (key and parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                and not (parsed.username or parsed.password or parsed.query or parsed.fragment)
                and parsed.path.rstrip("/") == "/v1"):
            return cls(url, key)
        return None


class ModelTrace:
    """Verify the serialized request at the HTTP boundary without storing raw model traffic."""

    def __init__(self, selection: FrameSelection, task_id: str, changed, ensure_current, reserve, reconcile):
        self.metadata = selection.metadata
        self.task_id = task_id
        self.changed = changed
        self.requests: list[ModelRequestReceipt] = []
        self.failure: str | None = None
        self.expected = [image_receipt(frame.id, frame.media_type, frame.data) for frame in selection.frames]
        self.ensure_current = ensure_current
        self.reserve = reserve
        self.reconcile = reconcile

    async def outgoing(self, request: httpx.Request):
        try:
            self.ensure_current()
            self.record_request(json.loads(request.content))
        except (VisionFailure, ValueError, KeyError, TypeError) as exc:
            self.failure = str(exc) if isinstance(exc, VisionFailure) else "Could not validate the selected image input."
            raise VisionFailure(self.failure) from None

    def record_request(self, body: dict):
        if len(self.requests) >= MAX_TURNS or not body.get("stream") or body.get("max_output_tokens") != MAX_OUTPUT_TOKENS:
            raise VisionFailure("The provider request exceeded the Field Ops run bounds.")
        inputs = body["input"]
        images: list[ImageReceipt] = []
        call_id = None
        text_budget = sum(len(json.dumps(body.get(key, "")).encode()) for key in ("instructions", "tools"))
        for item in inputs:
            if item.get("type") == "function_call_output":
                if call_id is not None:
                    raise VisionFailure("Expected one scoped frame tool result.")
                call_id = item["call_id"]
                call = next((other for other in inputs if other.get("type") == "function_call"
                             and other.get("call_id") == call_id and other.get("name") == FRAME_TOOL), None)
                if call is None:
                    raise VisionFailure("Frame output has no matching Solar MCP tool call.")
                output = item["output"]
                if (not isinstance(output, list) or len(output) != 1 + len(self.expected)
                        or output[0].get("type") != "input_text"):
                    raise VisionFailure("Missing selected images from Solar MCP.")
                metadata_text = output[0]["text"]
                self.validate_metadata(metadata_text)
                images = self.validate_images(output[1:])
                text_budget += len(metadata_text.encode()) + 512
            else:
                text_budget += len(json.dumps(item).encode())
        if bool(self.requests) != bool(images):
            raise VisionFailure("Missing selected images on the vision request.")
        input_estimate = text_budget + IMAGE_TOKEN_RESERVE * len(images)
        if input_estimate > MAX_INPUT_ESTIMATE:
            raise VisionFailure("The selected evidence exceeds the Field Ops input budget.")
        receipt = ModelRequestReceipt(
            model=body["model"], effort=body["reasoning"]["effort"], service_tier_requested=body.get("service_tier"),
            max_output_tokens=body["max_output_tokens"], input_token_ceiling=input_estimate,
            input_path="mcp_tool_output" if images else "selection", images=images, tool_call_id=call_id,
        )
        self.reserve(len(self.requests) + 1, receipt)
        self.requests.append(receipt)
        self.changed()

    def validate_metadata(self, text: str):
        meta = json.loads(text)
        if (meta.pop("task_id", None) != self.task_id
                or not meta.pop("retrieved_at", None) or meta != self.metadata):
            raise VisionFailure("Solar MCP frame metadata did not match the authorized selection.")

    def validate_images(self, blocks: list[dict]) -> list[ImageReceipt]:
        received = []
        for expected, block in zip(self.expected, blocks, strict=True):
            if block.get("type") != "input_image":
                raise VisionFailure("Missing selected image content on the vision request.")
            media, encoded = block["image_url"].split(";base64,", 1)
            if media != f"data:{expected.media_type}":
                raise VisionFailure("Wrong media type on the selected image input.")
            actual = image_receipt(expected.evidence_id, expected.media_type, base64.b64decode(encoded, validate=True))
            if actual != expected:
                raise VisionFailure("The model input did not match the selected evidence pixels.")
            received.append(actual)
        return received

    async def incoming(self, response: httpx.Response):
        self.requests[-1].http_status = response.status_code
        self.changed()
        if response.is_error:
            self.failure = f"CLI Proxy returned HTTP {response.status_code} on model request {len(self.requests)}."
            await response.aclose()
            raise VisionFailure(self.failure)

    def record_response(self, event):
        response = getattr(event, "response", None)
        if response is None or event.type not in {"response.completed", "response.failed", "response.incomplete"}:
            return
        request = self.requests[-1]
        request.response_status = getattr(response, "status", None) or event.type.removeprefix("response.")
        request.response_id = response.id
        request.model_returned = response.model
        request.service_tier_returned = getattr(response, "service_tier", None)
        if usage := getattr(response, "usage", None):
            request.input_tokens = usage.input_tokens
            request.output_tokens = usage.output_tokens
            request.total_tokens = usage.total_tokens
            request.cached_input_tokens = getattr(getattr(usage, "input_tokens_details", None), "cached_tokens", None)
            request.reasoning_tokens = getattr(getattr(usage, "output_tokens_details", None), "reasoning_tokens", None)
            self.reconcile(len(self.requests), request)
        self.changed()


def image_receipt(evidence_id, media_type, data):
    return ImageReceipt(evidence_id=evidence_id, media_type=media_type, sha256=sha256(data).hexdigest(), byte_count=len(data))


class BoundedResponsesModel(OpenAIResponsesModel):
    def __init__(self, client, trace: ModelTrace, limits):
        super().__init__(MODEL, client)
        self.trace = trace
        self.limits = limits

    async def stream_response(self, system_instructions, input, model_settings, *args, **kwargs):
        from .platform_model import useful_activity

        if self.trace.requests:
            model_settings = replace(model_settings, tool_choice="none")
        loop = asyncio.get_running_loop()
        started = loop.time()
        deadline = started + self.limits.request_seconds
        expires_at = min(deadline, started + self.limits.inactivity_seconds)
        completed_items = set()
        stream = super().stream_response(system_instructions, input, model_settings, *args, **kwargs)
        async with aclosing(stream):
            while True:
                try:
                    async with asyncio.timeout_at(expires_at):
                        event = await anext(stream)
                except StopAsyncIteration:
                    return
                self.trace.record_response(event)
                if loop.time() >= expires_at:
                    raise TimeoutError()
                if useful_activity(event, completed_items):
                    expires_at = min(deadline, loop.time() + self.limits.inactivity_seconds)
                yield event
