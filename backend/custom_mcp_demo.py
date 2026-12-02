"""Independent read-only synthetic meter listener for the reviewed MCP contract."""

import hmac
import os
import stat
from contextlib import asynccontextmanager
from pathlib import Path

from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.types import Tool, ToolAnnotations
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .custom_mcp_contracts import DEMO_ASSET, READ_METER, SERVER_NAME, SERVER_VERSION, MeterArguments, MeterReading


def demo_app():
    key_file = os.environ.get("SOLAR_DEMO_MCP_KEY_FILE")
    key = None
    if key_file:
        credential = Path(key_file)
        if stat.S_IMODE(credential.stat().st_mode) != 0o600:
            raise RuntimeError("The demo credential file must have mode 0600.")
        key = credential.read_bytes().rstrip(b"\r\n")
        if not key or len(key) > 512 or any(not 33 <= char <= 126 for char in key):
            raise RuntimeError("The demo credential file must contain one printable token.")

    server = Server(SERVER_NAME, version=SERVER_VERSION)
    transport = StreamableHTTPSessionManager(app=server, stateless=True, json_response=False)

    @server.list_tools()
    async def tools():
        return [Tool(name=READ_METER, description="Read one synthetic meter observation.",
                     inputSchema=MeterArguments.model_json_schema(), outputSchema=MeterReading.model_json_schema(),
                     annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False))]

    @server.call_tool()
    async def read(name, arguments):
        if name != READ_METER:
            raise ValueError("This demo only exposes the meter read.")
        MeterArguments.model_validate(arguments)
        return {"asset_id": DEMO_ASSET, "measured_at": "2026-12-02T05:00:00Z", "value": 17.25,
                "unit": "kW", "quality": "synthetic"}

    @asynccontextmanager
    async def lifespan(_app):
        async with transport.run():
            yield

    async def health(_request):
        return JSONResponse({"server": SERVER_NAME, "version": SERVER_VERSION})

    class Endpoint:
        async def __call__(self, scope, receive, send):
            if key is not None:
                headers = dict(scope["headers"])
                authorization = headers.get(b"authorization", b"")
                bearer = authorization.startswith(b"Bearer ") and hmac.compare_digest(authorization[7:], key)
                api_key = hmac.compare_digest(headers.get(b"x-api-key", b""), key)
                if not (bearer or api_key):
                    await Response(status_code=401)(scope, receive, send)
                    return
            await transport.handle_request(scope, receive, send)

    return Starlette(lifespan=lifespan, routes=[Route("/health", health), Route("/mcp", Endpoint())])
