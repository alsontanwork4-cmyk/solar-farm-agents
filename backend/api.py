import os
from asyncio import sleep
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic as system_monotonic
from typing import Annotated

import httpx
from anyio import create_task_group
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles

from .case_routes import case_router
from .connector_api import connector_router
from .connector_store import initialize as initialize_connectors
from .contracts import ApiError, Bootstrap, FarmEvent, FarmSnapshot
from .demo import FarmReadScope, inspect_bootstrap, resolve_inspection_scope
from .events import event_cursor, stream_batch
from .farm import read_snapshot
from .field_ops_api import field_ops_router, initialize_field_ops_access
from .field_ops_runtime import FieldOpsRuntime
from .inspection_import_store import initialize as initialize_inspection_imports
from .inspection_api import initialize_inspection_access, inspection_router
from .inspection_capture import InspectionCaptureService
from .inspection_jobs import initialize as initialize_inspection_jobs
from .inspection_jobs_api import inspection_jobs_router
from .inspection_runtime import InspectionRuntime
from .manager_contracts import PlanningPolicy
from .manager_runtime import ManagerRuntime
from .manager_store import SCHEMA as MANAGER_SCHEMA
from .operations_access import backfill as backfill_operations_access
from .operations_api import operations_router
from .operations_cases import link_case
from .operations_runtime import OperationsRuntime
from .operations_store import initialize as initialize_operations
from .portfolio_api import portfolio_router
from .portfolio_priorities import on_replay_commit
from .portfolio_store import initialize as initialize_portfolio
from .platform_config import PlatformLimits
from .platform_runtime import PlatformRuntime
from .recovery_contracts import RecoveryCriteria
from .recovery_service import RecoveryService
from .replay import Replay
from .replay_contracts import ReplayMode
from .replay_fixture import ReplayFixture, inverter_trip_demo, soiling_demo, string_fault_demo, weather_drop_demo
from .scenarios import scenario_router
from .seed import FARM_ID, WORKSPACE_ID
from .solar_mcp import SolarMCP
from .storage import connect, initialize
from .steering_api import steering_router


def create_app(
    db_path: Path | None = None, *, monotonic: Callable[[], float] = system_monotonic,
    replay_fixture: ReplayFixture | None = None,
    vision_transport: httpx.AsyncBaseTransport | None = None,
    platform_transport: httpx.AsyncBaseTransport | None = None,
    operations_transport: httpx.AsyncBaseTransport | None = None,
    platform_limits: PlatformLimits | None = None,
    platform_enabled: bool | None = None,
    recovery_criteria: RecoveryCriteria | None = None,
    manager_enabled: bool | None = None,
    manager_policy: PlanningPolicy | None = None,
    replay_mode: ReplayMode | None = None,
) -> FastAPI:
    if db_path is None:
        db_path = Path(os.environ.get("SOLAR_DB_PATH", "data/workspaces/solar-demo/farm.sqlite3"))
    if replay_fixture is None:
        preset = {"soiling": soiling_demo, "string-fault": string_fault_demo,
                  "inverter-trip": inverter_trip_demo, "weather-drop": weather_drop_demo}.get(os.environ.get("SOLAR_DEMO_SCENARIO"))
        if preset:
            replay_fixture = preset()

    mode = replay_mode or ("interactive" if os.environ.get("SOLAR_REPLAY_MODE") == "interactive" else "adaptive")
    replay = Replay(db_path, monotonic, replay_fixture, mode)
    captures = InspectionCaptureService(db_path)
    replay.inspection_captures = captures
    solar_mcp = SolarMCP(captures)
    recovery = RecoveryService(replay, recovery_criteria)
    limits = platform_limits or PlatformLimits.configured()
    field_ops = FieldOpsRuntime(db_path, solar_mcp, vision_transport, limits)
    vsf = None
    if os.environ.get("SOLAR_VSF_CREDENTIALS_FILE") and os.environ.get("SOLAR_LEGACY_SIMULATOR") != "1":
        from .vsf.config import VsfSettings
        from .vsf.runtime import VsfService
        # The Solar-Farm platform drives the agents; the simulator's own agent runtimes stay off.
        vsf = VsfService(db_path, VsfSettings.load(), limits=platform_limits)
        platform_enabled = manager_enabled = False
    if platform_enabled is None:
        platform_enabled = platform_transport is not None or os.environ.get("SOLAR_PLATFORM_AUTODISPATCH") != "0"
    platform = PlatformRuntime(replay, solar_mcp, platform_transport, limits, recovery.criteria) if platform_enabled else None
    replay.platform_enabled = platform is not None
    inspections = InspectionRuntime(replay, solar_mcp, platform_transport, limits, recovery.criteria)
    if manager_enabled is None:
        manager_enabled = platform_enabled and os.environ.get("SOLAR_MANAGER_AUTODISPATCH") != "0"
    manager = ManagerRuntime(replay, solar_mcp, platform_transport, limits, manager_policy) if manager_enabled else None
    replay.manager_enabled = manager is not None
    operations = OperationsRuntime(replay, solar_mcp, operations_transport, limits, vsf=vsf.settings if vsf else None)
    replay.operations_enabled = True
    replay.portfolio_update = on_replay_commit

    def initialize_manager():
        with connect(db_path) as db:
            db.executescript(MANAGER_SCHEMA)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await run_in_threadpool(initialize, db_path)
        await run_in_threadpool(initialize_field_ops_access, db_path)
        await run_in_threadpool(initialize_inspection_access, db_path)
        await run_in_threadpool(captures.initialize)
        await run_in_threadpool(initialize_inspection_jobs, db_path)
        await run_in_threadpool(initialize_manager)
        await run_in_threadpool(initialize_operations, db_path)
        await run_in_threadpool(initialize_portfolio, db_path)
        await run_in_threadpool(initialize_connectors, db_path)
        await run_in_threadpool(initialize_inspection_imports, db_path)
        await run_in_threadpool(backfill_operations_access, db_path)
        await run_in_threadpool(captures.restrict_legacy_rgb_jobs)
        await run_in_threadpool(replay.recover)
        async with solar_mcp.lifespan():
            field_ops.initialize(WORKSPACE_ID)
            try:
                async with create_task_group() as tasks:
                    tasks.start_soon(replay.run)
                    if platform:
                        tasks.start_soon(platform.run)
                    if manager:
                        tasks.start_soon(manager.run)
                    if vsf:
                        tasks.start_soon(vsf.run)
                    else:
                        tasks.start_soon(inspections.run)
                    tasks.start_soon(operations.run)
                    try:
                        yield
                    finally:
                        tasks.cancel_scope.cancel()
            finally:
                await field_ops.close(WORKSPACE_ID)

    app = FastAPI(title="Solar Operations API", version="0.1.0", lifespan=lifespan)

    @app.get("/api/vsf/status", include_in_schema=False)
    async def vsf_status() -> dict:
        return await vsf.status() if vsf else {"platform": "disabled"}
    app.state.recovery = recovery

    def inspection_scope(demo_persona_id: Annotated[str, Query()] = "alice") -> FarmReadScope:
        if demo_persona_id not in ("alice", "bob"):
            raise HTTPException(403, "Unknown demo persona")
        scope = resolve_inspection_scope(db_path, demo_persona_id)
        if scope is None:
            raise HTTPException(403, "Unknown demo persona")
        return scope

    def cancel_stale_runs():
        field_ops.cancel_stale_capture()
        inspections.cancel_stale()
        operations.cancel_stale()
        if platform:
            platform.cancel_stale()
        if manager:
            manager.cancel_stale()

    app.include_router(scenario_router(replay, inspection_scope, cancel_stale_runs))
    app.include_router(case_router(replay, inspection_scope, platform, manager))
    app.include_router(steering_router(replay, inspection_scope, limits, cancel_stale_runs))
    app.include_router(operations_router(
        replay, inspection_scope, lambda *args, **kwargs: link_case(
            *args, **kwargs, manager_enabled=manager is not None,
        ), operations,
    ))
    app.include_router(portfolio_router(replay, inspection_scope))
    app.include_router(inspection_jobs_router(replay, inspection_scope, inspections))
    app.include_router(connector_router(db_path, inspection_scope, operations.cancel_stale))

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
        access_stamp = None
        while True:
            batch, stamp = await run_in_threadpool(stream_batch, db_path, scope, cursor)
            if access_stamp is not None and stamp != access_stamp:
                yield ServerSentEvent(event="conversation.scope_changed", raw_data="{}")
            access_stamp = stamp
            for event in batch:
                yield ServerSentEvent(
                    event=event.kind, id=str(event.id),
                    raw_data=event.model_dump_json(exclude_none=event.kind != "field_ops.run"),
                )
                cursor = event.id
            if batch:
                continue
            if not announced:
                yield ServerSentEvent(comment="caught up", retry=1500)
                announced = True
            await sleep(0.5)

    app.include_router(field_ops_router(inspection_scope, field_ops))
    app.include_router(inspection_router(inspection_scope, captures))

    frontend = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if (frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")

    return app


app = create_app()
