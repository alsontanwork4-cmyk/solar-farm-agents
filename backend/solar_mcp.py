import base64
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
from agents.mcp import MCPServerStreamableHttp
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.types import CallToolResult, ImageContent, TextContent, Tool, ToolAnnotations
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.routing import Mount

from .field_ops_media import FIELD_OPS, FIXTURES, FixtureID, MissingFrame, frame_bytes
from .seed import WORKSPACE_ID

FRAME_TOOL = "get_selected_frames"
MCP_TIMEOUT = 10


@dataclass
class FrameAttempt:
    used: bool = False


@dataclass(frozen=True)
class FieldOpsScope:
    workspace_id: str
    agent_id: str
    task_id: str
    fixture_id: FixtureID
    _frame_attempt: FrameAttempt = field(default_factory=FrameAttempt, init=False, compare=False, repr=False)

    def allows_frames(self) -> bool:
        return (
            self.workspace_id == WORKSPACE_ID and self.agent_id == FIELD_OPS
            and bool(self.task_id) and self.fixture_id in FIXTURES
        )

    def claim_frame_attempt(self) -> bool:
        # There is no await between checking and claiming on the host event loop.
        if self._frame_attempt.used:
            return False
        self._frame_attempt.used = True
        return True


class SolarMCP:
    def __init__(self):
        server = Server("Solar MCP")
        self.session_manager = StreamableHTTPSessionManager(app=server, json_response=True, stateless=True)
        self._internal_app = Starlette(routes=[Mount("/solar-mcp", app=self.session_manager.handle_request)])
        self._ready = False

        @server.list_tools()
        async def list_tools() -> list[Tool]:
            return [Tool(
                name=FRAME_TOOL,
                description="Read the RGB and colorized IR frames already selected for this Field Ops task.",
                inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
            )]

        @server.call_tool(validate_input=False)
        async def get_selected_frames(name: str, arguments: dict) -> CallToolResult:
            request = server.request_context.request
            scope = request.scope.get("solar_field_ops_scope") if isinstance(request, Request) else None
            if name != FRAME_TOOL or not isinstance(scope, FieldOpsScope) or not scope.allows_frames():
                return _tool_error("Selected frames are outside this task's scope.")
            if not scope.claim_frame_attempt():
                return _tool_error("This Field Ops task has used its one frame tool attempt.")
            if arguments:
                return _tool_error("The frame tool accepts no arguments. The selection is bound to this task.")
            selected = FIXTURES[scope.fixture_id]
            try:
                images = [ImageContent(
                    type="image", mimeType=frame.media_type, data=base64.b64encode(frame_bytes(frame)).decode("ascii"),
                ) for frame in selected.frames]
            except MissingFrame as exc:
                return _tool_error(f"Missing selected image: {exc}")
            metadata = TextContent(type="text", text=json.dumps({
                "task_id": scope.task_id, "fixture_id": selected.id,
                "retrieved_at": datetime.now(UTC).isoformat(),
                **selected.model_dump(mode="json", exclude={"id"}),
            }))
            return CallToolResult(content=[metadata, *images])

    @asynccontextmanager
    async def lifespan(self):
        async with self.session_manager.run():
            self._ready = True
            try:
                yield
            finally:
                self._ready = False

    @asynccontextmanager
    async def connect(self, trusted_scope: FieldOpsScope):
        if not self._ready or not trusted_scope.allows_frames():
            raise PermissionError("Solar MCP requires a ready service and a scoped Field Ops task.")

        async def scoped_app(scope, receive, send):
            # Scope is carried internally by the transport, outside the model's arguments and HTTP headers.
            await self._internal_app({**scope, "solar_field_ops_scope": trusted_scope}, receive, send)

        def http_client(**options):
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=scoped_app), trust_env=False, **options)

        async with MCPServerStreamableHttp(
            name="Solar MCP",
            params={"url": "http://localhost/solar-mcp/", "httpx_client_factory": http_client, "timeout": MCP_TIMEOUT},
            client_session_timeout_seconds=MCP_TIMEOUT,
            cache_tools_list=True,
        ) as client:
            yield client


def _tool_error(message: str) -> CallToolResult:
    return CallToolResult(isError=True, content=[TextContent(type="text", text=message)])
