import os
from asyncio import sleep
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles

from .contracts import ApiError, Bootstrap, FarmEvent, FarmSnapshot
from .demo import FarmReadScope, inspect_bootstrap, resolve_inspection_scope
from .events import event_cursor, replay_events
from .farm import read_snapshot
from .field_ops_api import field_ops_router, initialize_field_ops_access
from .field_ops_runtime import FieldOpsRuntime
from .seed import FARM_ID, WORKSPACE_ID
from .solar_mcp import SolarMCP
from .storage import connect, initialize


def create_app(db_path: Path | None = None, *, vision_transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    if db_path is None:
        db_path = Path(os.environ.get("SOLAR_DB_PATH", "data/workspaces/solar-demo/farm.sqlite3"))

    solar_mcp = SolarMCP()
    field_ops = FieldOpsRuntime(db_path, solar_mcp, vision_transport)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        initialize(db_path)
        initialize_field_ops_access(db_path)
        async with solar_mcp.lifespan():
            field_ops.initialize(WORKSPACE_ID)
            try:
                yield
            finally:
                await field_ops.close(WORKSPACE_ID)

    app = FastAPI(title="Solar Operations API", version="0.1.0", lifespan=lifespan)

    def inspection_scope(demo_persona_id: Annotated[str, Query()] = "alice") -> FarmReadScope:
        scope = resolve_inspection_scope(db_path, demo_persona_id)
        if scope is None:
            raise HTTPException(403, "Unknown demo persona")
        return scope

    @app.get("/api/bootstrap", responses={403: {"model": ApiError}})
    def get_bootstrap(response: Response, scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> Bootstrap:
        response.headers["Cache-Control"] = "no-store"
        with connect(db_path) as db:
            db.execute("BEGIN")
            return inspect_bootstrap(db, scope, event_cursor(db, scope))

    @app.get("/api/farm/snapshot", responses={403: {"model": ApiError}, 404: {"model": ApiError}})
    def get_farm_snapshot(
        response: Response, scope: Annotated[FarmReadScope, Depends(inspection_scope)], asset_id: str = FARM_ID,
    ) -> FarmSnapshot:
        response.headers["Cache-Control"] = "no-store"
        try:
            snapshot = read_snapshot(db_path, scope, asset_id)
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        if snapshot is None:
            raise HTTPException(404, "Asset not found in this workspace")
        return snapshot

    @app.get(
        "/api/events", response_class=EventSourceResponse,
        responses={200: {"model": FarmEvent}, 403: {"content": {
            "application/json": {"schema": {"$ref": "#/components/schemas/ApiError"}},
        }}},
    )
    async def get_events(
        scope: Annotated[FarmReadScope, Depends(inspection_scope)],
        after: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[int | None, Header(ge=0)] = None,
    ) -> AsyncIterator[ServerSentEvent]:
        cursor = after if last_event_id is None else last_event_id
        announced = False
        while True:
            batch = await run_in_threadpool(replay_events, db_path, scope, cursor)
            for event in batch:
                yield ServerSentEvent(event=event.kind, id=str(event.id), raw_data=event.model_dump_json())
                cursor = event.id
            if batch:
                continue
            if not announced:
                yield ServerSentEvent(comment="caught up", retry=1500)
                announced = True
            await sleep(0.5)

    app.include_router(field_ops_router(inspection_scope, field_ops))

    frontend = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if (frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")

    return app


app = create_app()
