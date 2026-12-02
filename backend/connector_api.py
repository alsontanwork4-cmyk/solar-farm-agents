from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool

from . import connector_store
from .connector_contracts import (
    MAX_BYTES, ConnectorApiError, ConnectorEdit, PreviewIssue, SimulatorConnector, SnapshotConfig, SnapshotConnector,
    SnapshotEvidence, SnapshotPreview, SnapshotRead,
)
from .connector_reads import read_for_persona
from .connector_store import ConnectorError
from .demo import FarmReadScope
from .storage import connect


def operator(scope):
    if scope.persona.id != "alice" or scope.persona.role != "operator":
        raise ConnectorError(403, "operator_required", "Select Operator Alice to configure snapshot connectors.")


def error_response(exc):
    return HTTPException(exc.status, {"code": exc.code, "detail": str(exc)}, headers={"Cache-Control": "no-store"})


def connector_router(path, persona_scope, cancel_stale):
    router = APIRouter(prefix="/api", responses={
        status: {"model": ConnectorApiError} for status in (403, 404, 409, 413)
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
    def connectors(response: Response, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> list[SnapshotConnector | SimulatorConnector]:
        response.headers["Cache-Control"] = "no-store"
        with transaction(scope) as db:
            if scope.persona.id == "alice" and scope.persona.role == "operator":
                return connector_store.registry(db, scope.workspace_id)
            return [connector_store.SIMULATOR]

    @router.post("/connectors", status_code=201)
    def create(command: SnapshotConfig, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotConnector:
        with transaction(scope, write=True, setup=True) as db:
            return connector_store.create(db, scope.workspace_id, command)

    @router.patch("/connectors/{source_id}")
    async def edit(source_id: str, command: ConnectorEdit,
                   scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotConnector:
        def save():
            with transaction(scope, write=True, setup=True) as db:
                return connector_store.edit(db, scope.workspace_id, source_id, command)
        result = await run_in_threadpool(save)
        cancel_stale()
        return result

    @router.delete("/connectors/{source_id}", status_code=204)
    async def remove(source_id: str, revision: Annotated[int, Query(ge=1)],
                     scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> Response:
        def delete():
            with transaction(scope, write=True, setup=True) as db:
                connector_store.remove(db, scope.workspace_id, source_id, revision)
        await run_in_threadpool(delete)
        cancel_stale()
        return Response(status_code=204)

    @router.post("/connectors/{source_id}/test", openapi_extra={"requestBody": {
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    }})
    async def test(source_id: str, config_revision: Annotated[int, Query(ge=1)], request: Request,
                   scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotPreview:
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
