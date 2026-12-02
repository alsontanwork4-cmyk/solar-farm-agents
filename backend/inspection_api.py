from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from .contracts import ApiError
from .demo import INSPECTION_TASK, FarmReadScope
from .inspection_capture import CaptureContextChanged, CaptureMissing, InspectionCaptureService, MediaUnavailable
from .inspection_contracts import INSPECTION_SOURCE, CaptureMetadata, CaptureRequest
from .inspection_import_contracts import ImportedCapture
from .inspection_import_store import listing
from .connector_contracts import AssetID
from .seed import WORKSPACE_ID
from .storage import connect

MAX_SQLITE_OFFSET = (1 << 63) - 1


class InspectionRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def validate(request):
            try:
                return await handle(request)
            except RequestValidationError as exc:
                raise HTTPException(422, "Invalid inspection request.") from exc

        return validate


def initialize_inspection_access(path):
    with connect(path) as db, db:
        db.execute("INSERT OR IGNORE INTO demo_grants VALUES (?, 'operator', ?, ?)", (
            WORKSPACE_ID, INSPECTION_TASK, INSPECTION_SOURCE,
        ))


def inspection_router(inspection_scope, service: InspectionCaptureService) -> APIRouter:
    router = APIRouter(prefix="/api/inspection-media", route_class=InspectionRoute, responses={
        403: {"model": ApiError}, 404: {"model": ApiError}, 422: {"model": ApiError},
    })

    def authorize(scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> FarmReadScope:
        if not scope.allows(WORKSPACE_ID, INSPECTION_SOURCE):
            raise HTTPException(403, "This persona cannot access inspection captures.")
        return scope

    @router.get("/imports")
    def imports(asset_id: AssetID, response: Response, scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> list[ImportedCapture]:
        response.headers["Cache-Control"] = "no-store"
        with connect(service.path) as db, db:
            db.execute("BEGIN")
            return listing(db, scope, asset_id)

    @router.post("/captures", status_code=201, responses={409: {"model": ApiError}})
    def capture(
        request: CaptureRequest, response: Response, scope: Annotated[FarmReadScope, Depends(authorize)],
    ) -> CaptureMetadata:
        response.headers["Cache-Control"] = "no-store"
        try:
            return service.capture(scope.workspace_id, request)
        except (MediaUnavailable, CaptureContextChanged) as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.get("/captures")
    def list_captures(
        response: Response, scope: Annotated[FarmReadScope, Depends(authorize)],
        limit: Annotated[int, Query(ge=1, le=50)] = 30,
        offset: Annotated[int, Query(ge=0, le=MAX_SQLITE_OFFSET)] = 0,
    ) -> list[CaptureMetadata]:
        response.headers["Cache-Control"] = "no-store"
        return service.list_captures(scope.workspace_id, limit, offset)

    @router.get("/captures/{capture_id}")
    def get_capture(
        capture_id: str, response: Response, scope: Annotated[FarmReadScope, Depends(authorize)],
    ) -> CaptureMetadata:
        response.headers["Cache-Control"] = "no-store"
        try:
            return service.get_capture(scope.workspace_id, capture_id)
        except CaptureMissing as exc:
            raise HTTPException(404, str(exc)) from exc

    @router.get("/captures/{capture_id}/frames/{frame_id}", response_class=Response, responses={
        200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}},
    })
    def get_frame(
        capture_id: str, frame_id: str, scope: Annotated[FarmReadScope, Depends(authorize)],
    ) -> Response:
        try:
            frame = service.get_frame(scope.workspace_id, capture_id, frame_id)
        except CaptureMissing as exc:
            raise HTTPException(404, str(exc)) from exc
        return Response(frame.data, media_type=frame.media_type, headers={"Cache-Control": "no-store"})

    return router
