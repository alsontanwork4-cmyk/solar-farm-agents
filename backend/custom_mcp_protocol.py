"""Native Streamable HTTP exchange for the single reviewed meter policy."""

import asyncio
import logging
import os
import re
from contextvars import ContextVar
from datetime import timedelta
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from mcp.types import Tool

from .connector_contracts import ConnectorError
from .custom_mcp_contracts import (
    DEMO_ASSET, READ_METER, SERVER_NAME, SERVER_VERSION, MCPCapability, MeterArguments, MeterReading,
)

EXCHANGE_SECONDS = 5
MAX_RESPONSE = 64 * 1024
MAX_REQUESTS = 6  # Initialize, notification, optional GET, discovery, read, optional DELETE.
MAX_TOOLS = 16
TOOL_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")
WIRE_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-][0-9]{2}:[0-9]{2})")
LOOPBACK = {"127.0.0.1", "::1", "localhost"}

ISSUES = {
    "source_auth": "Check the configured credentials and use Reconnect to submit a replacement.",
    "source_unavailable": "Check that the configured MCP listener is running and reachable, then use Test.",
    "source_timeout": "The MCP listener did not complete the bounded read in time. Check its health and use Test.",
    "source_protocol": "The MCP listener returned an invalid or incompatible response. Check the documented meter contract.",
    "source_limit": "The MCP listener exceeded the bounded response or request allowance.",
    "unsupported_capability": "The listener did not advertise the exact reviewed meter capability and schema.",
}


def failure(code):
    return ConnectorError(502, code, ISSUES[code])


def approved_endpoint(endpoint):
    try:
        url = urlsplit(endpoint)
        port = url.port
    except ValueError:
        return False
    if (not url.hostname or not url.path.startswith("/") or url.username is not None or url.query or url.fragment
            or any(ord(char) < 33 or ord(char) > 126 for char in endpoint) or any(char in endpoint for char in "?#%\\")):
        return False
    if url.scheme == "http":
        return bool(port and url.hostname in LOOPBACK and endpoint == os.environ.get("SOLAR_DEMO_MCP_URL"))
    return url.scheme == "https" and endpoint == os.environ.get("SOLAR_MCP_HTTPS_URL")


# The SDK logs validation exceptions and their raw input. Suppress upstream
# diagnostic records in this exchange's context, leaving local SDK logs intact.
_upstream = ContextVar("custom_mcp_upstream", default=False)


def _safe_log(_record):
    return not _upstream.get()


for _logger in (
    "root", "mcp.client.streamable_http", "mcp.client.session", "mcp.shared.session", "mcp.shared.experimental.tasks.in_memory_task_store",
    "httpx", "httpcore.connection", "httpcore.http11", "httpcore.http2", "httpcore.connection_pool",
):
    logging.getLogger(_logger).addFilter(_safe_log)


class BoundedBody(httpx.AsyncByteStream):
    def __init__(self, body, transport):
        self.body, self.transport = body, transport

    async def __aiter__(self):
        async for chunk in self.body:
            self.transport.remaining -= len(chunk)
            if self.transport.remaining < 0:
                self.transport.reject("source_limit")
            yield chunk

    async def aclose(self):
        await self.body.aclose()


class MeterTransport(httpx.AsyncHTTPTransport):
    issues = ISSUES

    def __init__(self, endpoint, *, limit=MAX_RESPONSE, max_requests=MAX_REQUESTS):
        super().__init__(trust_env=False, retries=0)
        self.endpoint = httpx.URL(endpoint)
        self.remaining = limit
        self.max_requests = max_requests
        self.requests = 0
        self.problem = None

    def reject(self, code):
        self.problem = self.problem or code
        raise httpx.TransportError(self.issues[code])

    def require_healthy(self):
        if self.problem:
            raise ConnectorError(502, self.problem, self.issues[self.problem])

    async def handle_async_request(self, request):
        if self.problem:
            self.reject(self.problem)
        self.requests += 1
        if self.requests > self.max_requests:
            self.reject("source_limit")
        if request.url != self.endpoint:
            self.reject("source_protocol")
        try:
            response = await super().handle_async_request(request)
        except httpx.TimeoutException:
            self.reject("source_timeout")
        except httpx.HTTPError:
            self.reject("source_unavailable")
        try:
            if response.status_code in (401, 403):
                self.reject("source_auth")
            if 300 <= response.status_code < 400 or response.headers.get("content-encoding", "identity") != "identity":
                self.reject("source_protocol")
            if response.status_code >= 500:
                self.reject("source_unavailable")
        except httpx.TransportError:
            await response.aclose()
            raise
        response.stream = BoundedBody(response.stream, self)
        return response


def reviewed_meter(tool: Tool):
    annotations = tool.annotations
    if annotations and (annotations.readOnlyHint is False or annotations.destructiveHint is True):
        return False
    return (tool.name == READ_METER and tool.inputSchema == MeterArguments.model_json_schema()
            and tool.outputSchema == MeterReading.model_json_schema())


def discovery(tools, secret):
    if tools.nextCursor is not None or len(tools.tools) > MAX_TOOLS:
        raise failure("source_limit")
    items = [item for item in tools.tools if TOOL_NAME.fullmatch(item.name) and (not secret or secret not in item.name)]
    if len({item.name for item in items}) != len(items):
        raise failure("source_protocol")
    return [MCPCapability(name=item.name, reviewed=reviewed_meter(item)) for item in items]


def validate_wire_reading(result, secret):
    if result.isError or result.structuredContent is None:
        raise failure("source_protocol")
    measured_at = result.structuredContent.get("measured_at")
    if not isinstance(measured_at, str) or not WIRE_TIMESTAMP.fullmatch(measured_at):
        raise failure("source_protocol")
    reading = MeterReading.model_validate(result.structuredContent)
    if secret and secret in reading.model_dump_json():
        raise failure("source_protocol")
    return reading


async def read_meter(config, secret, *, seconds=EXCHANGE_SECONDS):
    if not approved_endpoint(config.endpoint):
        raise failure("source_unavailable")
    if config.auth != "none" and secret is None:
        raise failure("source_auth")
    headers = {"Accept-Encoding": "identity"}
    if config.auth == "bearer":
        headers["Authorization"] = f"Bearer {secret}"
    elif config.auth == "api_key":
        headers["X-API-Key"] = secret
    transport = MeterTransport(config.endpoint)
    marker = _upstream.set(True)

    async def check_message(message):
        if isinstance(message, Exception):
            transport.reject("source_protocol")

    try:
        async with asyncio.timeout(seconds):
            reading = None
            async with httpx.AsyncClient(transport=transport, headers=headers, timeout=seconds, trust_env=False) as http:
                async with streamable_http_client(config.endpoint, http_client=http) as (reader, writer, _):
                    async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=seconds),
                                             message_handler=check_message) as session:
                        hello = await session.initialize()
                        if (hello.serverInfo.name, hello.serverInfo.version) != (SERVER_NAME, SERVER_VERSION):
                            raise failure("source_protocol")
                        capabilities = discovery(await session.list_tools(), secret)
                        transport.require_healthy()
                        if any(item.reviewed for item in capabilities):
                            result = await session.call_tool(READ_METER, {"asset_id": DEMO_ASSET})
                            reading = validate_wire_reading(result, secret)
            # The native client may handle optional GET or DELETE failures
            # itself. Its cleanup is still part of this bounded exchange.
            transport.require_healthy()
            return hello.protocolVersion, capabilities, reading
    except TimeoutError:
        raise failure(transport.problem or "source_timeout") from None
    except McpError as exc:
        raise failure(transport.problem or ("source_timeout" if exc.error.code == 408 else "source_protocol")) from None
    except ConnectorError:
        raise
    except Exception:
        raise failure(transport.problem or "source_protocol") from None
    finally:
        _upstream.reset(marker)
