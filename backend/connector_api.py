from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from . import connector_store, custom_mcp_store
from .connector_contracts import (
    MAX_BYTES, ConnectorApiError, ConnectorEdit, MCPSetup, PreviewIssue, SimulatorConnector, SnapshotConfig, SnapshotConnector,
    SnapshotEvidence, SnapshotPreview, SnapshotRead,
)
from .connector_reads import read_for_persona
from .connector_store import ConnectorError
from .custom_mcp_contracts import MCPConnector, MCPTest
from .custom_mcp_protocol import LOOPBACK
from .demo import FarmReadScope
from .storage import connect


def operator(scope):
    if scope.persona.id != "alice" or scope.persona.role != "operator":
        raise ConnectorError(403, "operator_required", "Select Operator Alice to configure connectors.")


def error_response(exc):
    return HTTPException(exc.status, {"code": exc.code, "detail": str(exc)}, headers={"Cache-Control": "no-store"})


class ConnectorRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def without_input_echo(request):
            try:
                return await handle(request)
            except RequestValidationError:
                raise error_response(ConnectorError(422, "invalid_configuration", "Check the connector fields and try again.")) from None

        return without_input_echo


def setup_transport(request, endpoint):
    local = request.url.hostname in LOOPBACK and request.client and request.client.host in LOOPBACK
    if not local and (request.url.scheme != "https" or endpoint.lower().startswith("http:")):
        raise ConnectorError(422, "https_required", "Use HTTPS for hosted setup. The HTTP demo listener is local only.")


def connector_router(path, persona_scope, cancel_stale):
    router = APIRouter(prefix="/api", route_class=ConnectorRoute, responses={
        status: {"model": ConnectorApiError} for status in (403, 404, 409, 413, 422)
    })

    @contextmanager
    def transaction(scope, *, write=False, setup=False):
        try:
            if setup:
                operator(scope)
            with connect(path) as db, db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        except ConnectorError as exc:
            raise error_response(exc) from None

    @router.get("/connectors")
    def connectors(response: Response, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> list[SnapshotConnector | MCPConnector | SimulatorConnector]:
        response.headers["Cache-Control"] = "no-store"
        with transaction(scope) as db:
            if scope.persona.id == "alice" and scope.persona.role == "operator":
                return connector_store.registry(db, scope.workspace_id, custom_mcp_store.serialize)
            return [connector_store.SIMULATOR]

    @router.post("/connectors", status_code=201)
    def create(command: SnapshotConfig | MCPSetup, request: Request, response: Response,
               scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotConnector | MCPConnector:
        response.headers["Cache-Control"] = "no-store"
        with custom_mcp_store.secret_changes(path) as secrets, transaction(scope, write=True, setup=True) as db:
            if isinstance(command, MCPSetup):
                setup_transport(request, command.endpoint)
                return custom_mcp_store.create(db, scope.workspace_id, command, secrets)
            return connector_store.create(db, scope.workspace_id, command)

    @router.patch("/connectors/{source_id}")
    async def edit(source_id: str, command: ConnectorEdit, request: Request, response: Response,
                   scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotConnector | MCPConnector:
        response.headers["Cache-Control"] = "no-store"
        def save():
            with custom_mcp_store.secret_changes(path) as secrets, transaction(scope, write=True, setup=True) as db:
                if source_id.startswith("mcp-"):
                    if isinstance(command.config, MCPSetup):
                        setup_transport(request, command.config.endpoint)
                    return custom_mcp_store.edit(db, scope.workspace_id, source_id, command, secrets)
                if isinstance(command.config, MCPSetup) or command.capabilities is not None:
                    raise ConnectorError(422, "invalid_source_type", "Use a snapshot configuration for this connector.")
                return connector_store.edit(db, scope.workspace_id, source_id, command)
        result = await run_in_threadpool(save)
        cancel_stale()
        return result

    @router.delete("/connectors/{source_id}", status_code=204)
    async def remove(source_id: str, revision: Annotated[int, Query(ge=1)],
                     scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> Response:
        def delete():
            with custom_mcp_store.secret_changes(path) as secrets, transaction(scope, write=True, setup=True) as db:
                if source_id.startswith("mcp-"):
                    return custom_mcp_store.remove(db, scope.workspace_id, source_id, revision, secrets)
                connector_store.remove(db, scope.workspace_id, source_id, revision)
        await run_in_threadpool(delete)
        cancel_stale()
        return Response(status_code=204)

    @router.post("/connectors/{source_id}/test", openapi_extra={"requestBody": {
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    }})
    async def test(source_id: str, config_revision: Annotated[int, Query(ge=1)], request: Request, response: Response,
                   scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotPreview | MCPTest:
        response.headers["Cache-Control"] = "no-store"
        if source_id.startswith("mcp-"):
            def load():
                with transaction(scope, setup=True) as db:
                    row = connector_store.require_source(db, scope.workspace_id, source_id)
                    connector_store.expect_revision(row, config_revision, "configuration_revision")
                    config = custom_mcp_store.serialize(db, row).config
                    setup_transport(request, config.endpoint)
                    return row, custom_mcp_store.source_details(db, source_id)["secret_ref"]

            row, ref = await run_in_threadpool(load)
            result = await custom_mcp_store.probe(path, row, ref)

            def commit():
                with transaction(scope, write=True, setup=True) as db:
                    custom_mcp_store.save_test(db, scope.workspace_id, source_id, result)

            await run_in_threadpool(commit)
            if not result.passed:
                cancel_stale()
            return result

        def validate():
            with transaction(scope, setup=True) as db:
                row = connector_store.require_source(db, scope.workspace_id, source_id)
                connector_store.expect_revision(row, config_revision, "configuration_revision")
                return row["revision"]
        revision = await run_in_threadpool(validate)
        payload = bytearray()
        failure = None
        async for chunk in request.stream():
            if len(payload) + len(chunk) > MAX_BYTES:
                failure = PreviewIssue(code="upload_limit", detail=f"Choose a file no larger than {MAX_BYTES // 1024} KiB.")
                break
            payload.extend(chunk)

        def save():
            with transaction(scope, write=True, setup=True) as db:
                return connector_store.test_snapshot(db, scope.workspace_id, source_id, revision,
                                                     payload, failure=failure)
        result = await run_in_threadpool(save)
        if failure:
            raise error_response(ConnectorError(413, failure.code, failure.detail))
        if not result.passed:
            cancel_stale()
        return result

    @router.get("/farm/observations")
    def observations(request: Annotated[SnapshotRead, Query()], response: Response,
                     scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotEvidence:
        response.headers["Cache-Control"] = "no-store"
        with transaction(scope) as db:
            return read_for_persona(db, scope, request)

    return router
