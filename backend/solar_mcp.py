import base64
import json
import sqlite3
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

import httpx
from anyio import to_thread
from agents.mcp import MCPServerStreamableHttp
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.types import CallToolResult, ImageContent, TextContent, Tool, ToolAnnotations
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.routing import Mount

from .custom_mcp_contracts import READ_CUSTOM
from .supabase_contracts import READ_SUPABASE
from .field_ops_media import FIELD_OPS, FIXTURES, FixtureID, MissingFrame, frame_bytes
from .inspection_capture import CaptureFrame, CaptureMissing, InspectionCaptureService
from .inspection_contracts import INSPECTION_SOURCE
from .inspection_import_store import FRAME_TOOL
from .inspection_job_tools import InspectionTools
from .manager_tools import ManagerTools
from .operations_tools import ChatReads
from .platform_config import DiagnosisHalt
from .platform_reads import PlatformFarmReads, args_model
from .platform_store import PLATFORM
from .recovery_platform import REGISTER_RECOVERY
from .recovery_store import RecoveryConflict
from .replay import ReplayConflict
from .seed import WORKSPACE_ID

MCP_TIMEOUT = 10


@dataclass
class FrameAttempt:
    used: bool = False


@dataclass(frozen=True)
class FieldOpsScope:
    workspace_id: str
    agent_id: str
    task_id: str
    fixture_id: FixtureID | None = None
    capture_id: str | None = None
    _frame_attempt: FrameAttempt = field(default_factory=FrameAttempt, init=False, compare=False, repr=False)

    def allows_frames(self) -> bool:
        return (
            self.workspace_id == WORKSPACE_ID and self.agent_id == FIELD_OPS
            and bool(self.task_id)
            and ((self.fixture_id in FIXTURES and self.capture_id is None)
                 or (self.fixture_id is None and self.capture_id is not None))
        )

    def claim_frame_attempt(self) -> bool:
        # There is no await between checking and claiming on the host event loop.
        if self._frame_attempt.used:
            return False
        self._frame_attempt.used = True
        return True


@dataclass(frozen=True)
class FrameSelection:
    metadata: dict
    frames: tuple[CaptureFrame, ...]


class SolarMCP:
    def __init__(self, captures: InspectionCaptureService | None = None):
        self.captures = captures
        server = Server("Solar MCP")
        self.session_manager = StreamableHTTPSessionManager(app=server, json_response=True, stateless=True)
        self._internal_app = Starlette(routes=[Mount("/solar-mcp", app=self.session_manager.handle_request)])
        self._ready = False

        @server.list_tools()
        async def list_tools() -> list[Tool]:
            request = server.request_context.request
            chat = request.scope.get("solar_chat_reads") if isinstance(request, Request) else None
            if isinstance(chat, ChatReads):
                return chat.list()
            inspection = request.scope.get('solar_inspection_tools') if isinstance(request, Request) else None
            if isinstance(inspection, InspectionTools):
                return inspection.list()
            manager = request.scope.get("solar_manager_tools") if isinstance(request, Request) else None
            if isinstance(manager, ManagerTools):
                return manager.list()
            platform = request.scope.get("solar_platform_reads") if isinstance(request, Request) else None
            if isinstance(platform, PlatformFarmReads):
                return [Tool(
                    name=operation, description=description,
                    inputSchema=args_model(operation).model_json_schema(),
                    annotations=ToolAnnotations(readOnlyHint=operation != REGISTER_RECOVERY, destructiveHint=False, openWorldHint=False),
                ) for operation, description in platform.operations.items()]
            return [Tool(
                name=FRAME_TOOL,
                description="Read the RGB and colorized IR frames already selected for this Field Ops task.",
                inputSchema={"type": "object", "properties": {}, "additionalProperties": False},
                annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
            )]

        @server.call_tool(validate_input=False)
        async def get_selected_frames(name: str, arguments: dict) -> CallToolResult:
            request = server.request_context.request
            chat = request.scope.get("solar_chat_reads") if isinstance(request, Request) else None
            if isinstance(chat, ChatReads):
                if name == FRAME_TOOL:
                    return await to_thread.run_sync(chat.call_frames, arguments, abandon_on_cancel=True)
                if name == READ_CUSTOM:
                    return await chat.call_mcp(arguments)
                if name in chat.external:
                    return await chat.call_external(name, arguments)
                if name == READ_SUPABASE:
                    return await chat.call_supabase(arguments)
                return await to_thread.run_sync(chat.call, name, arguments, abandon_on_cancel=True)
            inspection = request.scope.get('solar_inspection_tools') if isinstance(request, Request) else None
            if isinstance(inspection, InspectionTools):
                return await to_thread.run_sync(inspection.call, name, arguments, abandon_on_cancel=True)
            manager = request.scope.get("solar_manager_tools") if isinstance(request, Request) else None
            if isinstance(manager, ManagerTools):
                return await to_thread.run_sync(manager.call, name, arguments, abandon_on_cancel=True)
            platform = request.scope.get("solar_platform_reads") if isinstance(request, Request) else None
            if isinstance(platform, PlatformFarmReads):
                try:
                    data = await to_thread.run_sync(platform.read, name, arguments, abandon_on_cancel=True)
                    return _platform_result(status="ok", data=data)
                except (DiagnosisHalt, ReplayConflict) as exc:
                    return _platform_result(
                        status="refused", code=exc.code if isinstance(exc, DiagnosisHalt) else "superseded",
                        detail=str(exc), retryable=False,
                    )
                except RecoveryConflict as exc:
                    return _platform_result(status="refused", code="invalid_arguments", detail=str(exc), retryable=False)
                except sqlite3.OperationalError as exc:
                    if getattr(exc, "sqlite_errorcode", 0) & 0xff not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                        raise
                    return _platform_result(
                        status="failed", code="transient_read", detail="The snapshot read was temporarily busy.", retryable=True,
                    )
            scope = request.scope.get("solar_field_ops_scope") if isinstance(request, Request) else None
            if name != FRAME_TOOL or not isinstance(scope, FieldOpsScope) or not scope.allows_frames():
                return _tool_error("Selected frames are outside this task's scope.")
            if not scope.claim_frame_attempt():
                return _tool_error("This Field Ops task has used its one frame tool attempt.")
            if arguments:
                return _tool_error("The frame tool accepts no arguments. The selection is bound to this task.")
            try:
                selected = self.read_selection(scope)
                images = [ImageContent(
                    type="image", mimeType=frame.media_type, data=base64.b64encode(frame.data).decode("ascii"),
                ) for frame in selected.frames]
            except MissingFrame as exc:
                return _tool_error(f"Missing selected image: {exc}")
            except CaptureMissing as exc:
                return _tool_error(str(exc))
            metadata = TextContent(type="text", text=json.dumps({
                **selected.metadata, "task_id": scope.task_id, "retrieved_at": datetime.now(UTC).isoformat(),
            }))
            return CallToolResult(content=[metadata, *images])

    def read_selection(self, scope: FieldOpsScope) -> FrameSelection:
        if not scope.allows_frames():
            raise PermissionError("Selected frames are outside this task's scope.")
        if scope.capture_id is not None and self.captures is not None:
            capture = self.captures.select(scope.workspace_id, scope.capture_id)
            return FrameSelection({
                "source_id": INSPECTION_SOURCE,
                "capture": capture.metadata.model_dump(mode="json"),
            }, capture.frames)
        if scope.fixture_id is None:
            raise CaptureMissing("Inspection capture service is unavailable.")
        fixture = FIXTURES[scope.fixture_id]
        return FrameSelection({
            "fixture_id": fixture.id, **fixture.model_dump(mode="json", exclude={"id"}),
        }, tuple(CaptureFrame(frame.id, frame.media_type, frame_bytes(frame)) for frame in fixture.frames))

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
        async with self._connect("solar_field_ops_scope", trusted_scope, MCP_TIMEOUT) as client:
            yield client

    @asynccontextmanager
    async def connect_platform(self, reads: PlatformFarmReads, timeout: float):
        if not self._ready or reads.scope.workspace_id != WORKSPACE_ID or reads.scope.agent_id != PLATFORM:
            raise PermissionError("Solar MCP requires a ready service and a scoped Platform diagnostic.")
        async with self._connect("solar_platform_reads", reads, timeout) as client:
            yield client

    @asynccontextmanager
    async def connect_inspection(self, inspection: InspectionTools, timeout: float):
        if not self._ready:
            raise PermissionError('Solar MCP is unavailable.')
        async with self._connect('solar_inspection_tools', inspection, timeout) as client:
            yield client

    @asynccontextmanager
    async def connect_manager(self, tools: ManagerTools, timeout: float):
        if not self._ready or tools.scope.agent_id != "farm_manager" or tools.scope.workspace_id != WORKSPACE_ID:
            raise PermissionError("Solar MCP requires a ready service and a scoped Manager decision.")
        async with self._connect("solar_manager_tools", tools, timeout) as client:
            yield client

    @asynccontextmanager
    async def connect_chat(self, reads: ChatReads, timeout: float):
        if not self._ready or reads.scope.workspace_id != WORKSPACE_ID:
            raise PermissionError("Solar MCP requires an active workspace conversation.")
        async with self._connect("solar_chat_reads", reads, timeout) as client:
            yield client

    @asynccontextmanager
    async def _connect(self, scope_key, trusted_scope, timeout):
        async def scoped_app(scope, receive, send):
            # Scope is carried internally by the transport, outside the model's arguments and HTTP headers.
            await self._internal_app({**scope, scope_key: trusted_scope}, receive, send)

        def http_client(**options):
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=scoped_app), trust_env=False, **options)

        async with MCPServerStreamableHttp(
            name="Solar MCP",
            params={"url": "http://localhost/solar-mcp/", "httpx_client_factory": http_client, "timeout": timeout},
            client_session_timeout_seconds=timeout,
            cache_tools_list=True,
            max_retry_attempts=0,
        ) as client:
            yield client


def _tool_error(message: str) -> CallToolResult:
    return CallToolResult(isError=True, content=[TextContent(type="text", text=message)])


def _platform_result(**payload):
    return CallToolResult(isError=payload["status"] != "ok", content=[
        TextContent(type="text", text=json.dumps(payload, separators=(",", ":"))),
    ])
