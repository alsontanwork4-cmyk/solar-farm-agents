import asyncio
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import Field

from . import connector_store, custom_mcp_store, inspection_import_store as media, remote_mcp_store
from .connector_contracts import (
    MAX_BYTES, MAX_RESOURCES, AssetID, ConnectorApiError, ConnectorInput, MCPSetup, PreviewIssue,
    SimulatorConnector, SnapshotConfig, SnapshotConnector, SnapshotEvidence, SnapshotGrant, SnapshotPreview, SnapshotRead,
)
from .connector_reads import read_for_persona
from .connector_store import ConnectorError
from .custom_mcp_contracts import MCPConnector, MCPTest
from .custom_mcp_protocol import LOOPBACK
from .remote_mcp_contracts import MAX_APPROVED, RemoteMCPConnector, RemoteMCPSetup, RemoteMCPTest, SupabaseSetup, ToolName
from .demo import FarmReadScope
from .inspection_import_contracts import (
    MAX_UPLOAD_BYTES, UPLOAD_SECONDS, InspectionImportConfig, InspectionImportConnector, InspectionImportPreview,
)
from .storage import connect


class ConnectorEdit(ConnectorInput):
    revision: int = Field(ge=1)
    config: SnapshotConfig | InspectionImportConfig | MCPSetup | RemoteMCPSetup | SupabaseSetup | None = None
    replace_snapshot: bool = False
    enabled: bool | None = None
    resources: list[AssetID] | None = Field(default=None, max_length=MAX_RESOURCES)
    grants: list[SnapshotGrant] | None = Field(default=None, max_length=3)
    capabilities: list[ToolName] | None = Field(default=None, max_length=MAX_APPROVED)




MEDIA_RADIOMETRY_ERROR = "Radiometry is unavailable for JPEG and Y4M uploads. Leave numeric temperatures and emissivity empty."
MEDIA_FIELD_ERRORS = {
    "captured_at": "Use an ISO 8601 capture civil time with an explicit UTC offset or leave it unknown.",
    "asset_id": "Use the ID of an existing solar string.",
    "radiometry_provenance": MEDIA_RADIOMETRY_ERROR,
    "t_min_c": MEDIA_RADIOMETRY_ERROR,
    "t_max_c": MEDIA_RADIOMETRY_ERROR,
    "t_ref_median_c": MEDIA_RADIOMETRY_ERROR,
    "delta_t_c": MEDIA_RADIOMETRY_ERROR,
    "emissivity": MEDIA_RADIOMETRY_ERROR,
    "poa_w_m2": "Enter a finite non-negative poa_w_m2 value.",
    "wind_m_s": "Enter a finite non-negative wind_m_s value.",
    "viewing_angle_deg": "Enter a finite viewing_angle_deg value from 0 to 90.",
    "frames": "Map up to four distinct JPEG views or RGB video offsets, with module IDs and four ROI coordinates.",
    "format": "Select JPEG frames or 4 fps Y4M video.",
}


def media_validation_error(exc):
    for error in exc.errors():
        location = error["loc"]
        if any("InspectionImportConfig" in part for part in location if isinstance(part, str)):
            if error["msg"] == "Value error, Unsupported radiometry fields must be null":
                return MEDIA_RADIOMETRY_ERROR
            for field in location:
                if field in MEDIA_FIELD_ERRORS:
                    return MEDIA_FIELD_ERRORS[field]
    return "Check the inspection fields. Use distinct JPEG roles or distinct RGB offsets on the 250 ms grid."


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
            except RequestValidationError as exc:
                body = exc.body if isinstance(exc.body, dict) else {}
                config = body.get("config", body)
                detail = (media_validation_error(exc) if isinstance(config, dict) and config.get("kind") == "inspection_media"
                          else "Check the connector fields and try again.")
                raise error_response(ConnectorError(422, "invalid_configuration", detail)) from None

        return without_input_echo


def setup_transport(request, endpoint):
    local = request.url.hostname in LOOPBACK and request.client and request.client.host in LOOPBACK
    if not local and (request.url.scheme != "https" or endpoint.lower().startswith("http:")):
        raise ConnectorError(422, "https_required", "Use HTTPS for hosted setup. The HTTP demo listener is local only.")


def connector_router(path, persona_scope, cancel_stale):
    router = APIRouter(prefix="/api", route_class=ConnectorRoute, responses={
        status: {"model": ConnectorApiError} for status in (403, 404, 408, 409, 413, 422)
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
    def connectors(response: Response, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> list[SnapshotConnector | InspectionImportConnector | MCPConnector | RemoteMCPConnector | SimulatorConnector]:
        response.headers["Cache-Control"] = "no-store"
        with transaction(scope) as db:
            if scope.persona.id == "alice" and scope.persona.role == "operator":
                return connector_store.registry(db, scope.workspace_id, {
                    "media": media.serialize, "mcp": custom_mcp_store.serialize, "tool": remote_mcp_store.serialize,
                }, exclude=() if "inspection-media" in scope.source_ids else ("media",))
            return [connector_store.SIMULATOR]

    @router.post("/connectors", status_code=201)
    def create(command: SnapshotConfig | InspectionImportConfig | MCPSetup | RemoteMCPSetup | SupabaseSetup, request: Request,
               response: Response, scope: Annotated[FarmReadScope, Depends(persona_scope)],
               ) -> SnapshotConnector | InspectionImportConnector | MCPConnector | RemoteMCPConnector:
        response.headers["Cache-Control"] = "no-store"
        with custom_mcp_store.secret_changes(path) as secrets, transaction(scope, write=True, setup=True) as db:
            if isinstance(command, MCPSetup):
                setup_transport(request, command.endpoint)
                return custom_mcp_store.create(db, scope.workspace_id, command, secrets)
            if isinstance(command, (RemoteMCPSetup, SupabaseSetup)):
                setup_transport(request, remote_mcp_store.config_for(command).endpoint)
                return remote_mcp_store.create(db, scope.workspace_id, command, secrets)
            if isinstance(command, InspectionImportConfig):
                media.assert_persona(scope)
                media.footprint(db, command)
                source_id = connector_store.create_row(db, scope.workspace_id, command, "media")
                return media.serialize(db, connector_store.require_source(db, scope.workspace_id, source_id))
            return connector_store.create(db, scope.workspace_id, command)

    @router.patch("/connectors/{source_id}")
    async def edit(source_id: str, command: ConnectorEdit, request: Request, response: Response,
                   scope: Annotated[FarmReadScope, Depends(persona_scope)],
                   ) -> SnapshotConnector | InspectionImportConnector | MCPConnector | RemoteMCPConnector:
        response.headers["Cache-Control"] = "no-store"
        def save():
            with custom_mcp_store.secret_changes(path) as secrets, transaction(scope, write=True, setup=True) as db:
                if source_id.startswith("mcp-"):
                    if isinstance(command.config, MCPSetup):
                        setup_transport(request, command.config.endpoint)
                    return custom_mcp_store.edit(db, scope.workspace_id, source_id, command, secrets)
                if source_id.startswith(remote_mcp_store.PREFIX + "-"):
                    if isinstance(command.config, (RemoteMCPSetup, SupabaseSetup)):
                        setup_transport(request, remote_mcp_store.config_for(command.config).endpoint)
                    return remote_mcp_store.edit(db, scope.workspace_id, source_id, command, secrets)
                if source_id.startswith(media.PREFIX):
                    media.assert_persona(scope)
                    if command.config is not None and not isinstance(command.config, InspectionImportConfig):
                        raise ConnectorError(422, "invalid_source_type", "Use an inspection media configuration.")
                    if command.config:
                        media.footprint(db, command.config)
                    if command.grants and any(grant.role != media.ROLE for grant in command.grants):
                        raise ConnectorError(422, "invalid_role", "Inspection pixels are available to Field Ops only.")
                    if command.grants and not media.people_can_read(
                        db, scope.workspace_id, [identity for grant in command.grants for identity in grant.identities]
                    ):
                        raise ConnectorError(422, "invalid_identity", "Choose a demo persona with an inspection media grant.")
                    if command.capabilities is not None:
                        raise ConnectorError(422, "invalid_capability", "Inspection media supports selected frame reads only.")
                    return connector_store.edit(db, scope.workspace_id, source_id, command,
                                                serializer=media.serialize, commit=media.commit, discard=media.discard_staged)
                if (isinstance(command.config, (MCPSetup, InspectionImportConfig, RemoteMCPSetup, SupabaseSetup))
                        or command.capabilities is not None):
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
                if source_id.startswith(remote_mcp_store.PREFIX + "-"):
                    return remote_mcp_store.remove(db, scope.workspace_id, source_id, revision, secrets)
                if source_id.startswith(media.PREFIX):
                    media.assert_persona(scope)
                    return connector_store.remove(db, scope.workspace_id, source_id, revision, discard=media.discard_staged)
                connector_store.remove(db, scope.workspace_id, source_id, revision)
        await run_in_threadpool(delete)
        cancel_stale()
        return Response(status_code=204)

    @router.post("/connectors/{source_id}/test", openapi_extra={"requestBody": {
        "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
    }})
    async def test(source_id: str, config_revision: Annotated[int, Query(ge=1)], request: Request, response: Response,
                   scope: Annotated[FarmReadScope, Depends(persona_scope)],
                   ) -> SnapshotPreview | InspectionImportPreview | MCPTest | RemoteMCPTest:
        response.headers["Cache-Control"] = "no-store"
        if source_id.startswith(remote_mcp_store.PREFIX + "-"):
            def load_remote():
                with transaction(scope, setup=True) as db:
                    row = connector_store.require_source(db, scope.workspace_id, source_id)
                    connector_store.expect_revision(row, config_revision, "configuration_revision")
                    setup_transport(request, remote_mcp_store.serialize(db, row).config.endpoint)
                    return row, remote_mcp_store.source_details(db, source_id)["secret_ref"]

            row, ref = await run_in_threadpool(load_remote)
            result = await remote_mcp_store.probe(path, row, ref)

            def commit_remote():
                with transaction(scope, write=True, setup=True) as db:
                    remote_mcp_store.save_test(db, scope.workspace_id, source_id, result)

            await run_in_threadpool(commit_remote)
            cancel_stale()
            return result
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

        is_media = source_id.startswith(media.PREFIX)

        def validate():
            with transaction(scope, setup=True) as db:
                row = connector_store.require_source(db, scope.workspace_id, source_id)
                connector_store.expect_revision(row, config_revision, "configuration_revision")
                if is_media:
                    media.assert_persona(scope)
                    config = InspectionImportConfig.model_validate_json(row["config"])
                    return row, config, media.footprint(db, config)
                return row, None, None
        row, config, footprint = await run_in_threadpool(validate)
        revision = row["revision"]
        limit = MAX_UPLOAD_BYTES if is_media else MAX_BYTES
        payload = bytearray()
        failure = None
        transport_status = None
        try:
            async with asyncio.timeout(UPLOAD_SECONDS if is_media else None):
                async for chunk in request.stream():
                    if len(payload) + len(chunk) > limit:
                        failure = PreviewIssue(code="upload_limit", detail=f"Choose a file no larger than {limit // 1024} KiB.")
                        transport_status = 413
                        break
                    payload.extend(chunk)
        except TimeoutError:
            failure = PreviewIssue(code="upload_timeout", detail="The inspection upload timed out. Retry with smaller files.")
            transport_status = 408

        prepared = None
        if is_media and payload and not failure:
            try:
                prepared = await run_in_threadpool(media.prepare, row, config, footprint, payload)
            except ConnectorError as exc:
                failure = PreviewIssue(code=exc.code, detail=str(exc))

        def save():
            with transaction(scope, write=True, setup=True) as db:
                if is_media:
                    current = connector_store.require_source(db, scope.workspace_id, source_id)
                    connector_store.expect_revision(current, revision)
                    return media.stage(db, current, prepared, failure)
                return connector_store.test_snapshot(db, scope.workspace_id, source_id, revision,
                                                     payload, failure=failure)
        result = await run_in_threadpool(save)
        if transport_status:
            raise error_response(ConnectorError(transport_status, failure.code, failure.detail))
        if is_media or not result.passed:
            cancel_stale()
        return result

    @router.get("/connectors/{source_id}/preview/{artifact_id}", response_class=Response, responses={
        200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}},
    })
    def preview_media(source_id: str, artifact_id: str, revision: Annotated[int, Query(ge=1)],
                      scope: Annotated[FarmReadScope, Depends(persona_scope)]):
        with transaction(scope, setup=True) as db:
            media.assert_persona(scope)
            row = connector_store.require_source(db, scope.workspace_id, source_id)
            artifact = media.setup_artifact(db, row, revision, artifact_id)
            if artifact is None:
                raise ConnectorError(404, "preview_unavailable", "Open the current inspection test preview.")
            return Response(artifact["pixels"], media_type=artifact["media_type"],
                            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})

    @router.get("/farm/observations")
    def observations(request: Annotated[SnapshotRead, Query()], response: Response,
                     scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> SnapshotEvidence:
        response.headers["Cache-Control"] = "no-store"
        with transaction(scope) as db:
            return read_for_persona(db, scope, request)

    return router
