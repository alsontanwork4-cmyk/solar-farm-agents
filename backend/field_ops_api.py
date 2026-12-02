from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from .contracts import ApiError
from .demo import INSPECTION_TASK, FarmReadScope
from .field_ops_contracts import FieldOpsRun, StartFieldOpsRun
from .field_ops_media import FIELD_OPS_SOURCE, FIXTURES, Fixture, MissingFrame, frame_bytes
from .field_ops_model import VisionFailure
from .field_ops_runtime import FieldOpsRuntime
from .seed import WORKSPACE_ID
from .storage import connect


def initialize_field_ops_access(path: Path):
    with connect(path) as db, db:
        db.execute("INSERT OR IGNORE INTO demo_grants VALUES (?, 'operator', ?, ?)", (
            WORKSPACE_ID, INSPECTION_TASK, FIELD_OPS_SOURCE,
        ))


def field_ops_router(inspection_scope, runtime: FieldOpsRuntime) -> APIRouter:
    router = APIRouter(prefix="/api/field-ops", responses={403: {"model": ApiError}})

    def require_field_ops(scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> FarmReadScope:
        if not scope.allows(WORKSPACE_ID, FIELD_OPS_SOURCE):
            raise HTTPException(403, "This demo persona cannot run the Field Ops fixture check.")
        return scope

    @router.get("/runs/latest")
    def latest(response: Response, scope: Annotated[FarmReadScope, Depends(require_field_ops)]) -> FieldOpsRun | None:
        response.headers["Cache-Control"] = "no-store"
        return runtime.latest(scope.workspace_id)

    @router.post("/runs", status_code=202, responses={409: {"model": ApiError}})
    async def start(request: StartFieldOpsRun, scope: Annotated[FarmReadScope, Depends(require_field_ops)]) -> FieldOpsRun:
        try:
            return runtime.start(scope.workspace_id, request.fixture_id)
        except VisionFailure as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/runs/{run_id}/stop", responses={404: {"model": ApiError}})
    async def stop(run_id: str, scope: Annotated[FarmReadScope, Depends(require_field_ops)]) -> FieldOpsRun:
        run = runtime.stop(scope.workspace_id, run_id)
        if run is None:
            raise HTTPException(404, "Field Ops run not found")
        return run

    @router.get("/fixtures", dependencies=[Depends(require_field_ops)])
    def get_fixtures() -> list[Fixture]:
        return list(FIXTURES.values())

    @router.get("/frames/{frame_id}", response_class=Response, dependencies=[Depends(require_field_ops)], responses={
        200: {"content": {mime: {"schema": {"type": "string", "format": "binary"}} for mime in ("image/jpeg", "image/png")}},
        404: {"model": ApiError},
    })
    def get_frame(frame_id: str) -> Response:
        frame = next((frame for fixture in FIXTURES.values() for frame in fixture.frames if frame.id == frame_id), None)
        if frame is None:
            raise HTTPException(404, "Unknown inspection frame")
        try:
            return Response(frame_bytes(frame), media_type=frame.media_type, headers={"Cache-Control": "no-store"})
        except MissingFrame as exc:
            raise HTTPException(404, f"Missing selected image: {frame.id}") from exc

    return router
