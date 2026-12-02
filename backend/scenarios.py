from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool

from .contracts import ApiError, ReplayHistory
from .demo import CASE_SOURCES, FarmReadScope
from .replay import SCENARIO_ID, Replay, ReplayConflict, read_clock, site_for_replay
from .replay_contracts import ReplayAction, ReplayClock, ReplayCommand, ReplayModeCommand, ReplayRecovery
from .replay_recovery import retained_work
from .replay_history import HistoryAssetNotFound, HistoryDataset, read_history
from .solar_day import END_TICK
from .seed import WORKSPACE_ID
from .storage import connect


def scenario_router(
    replay: Replay, inspection_scope: Callable[..., FarmReadScope], on_reset: Callable[[], None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/scenarios")

    def require_scenario(scenario_id):
        # Keep the original route available to existing clients and recordings.
        if scenario_id not in (SCENARIO_ID, replay.scenario_id):
            raise HTTPException(404, "Unknown replay scenario")

    @router.get('/{scenario_id}/recovery', responses={code: {'model': ApiError} for code in (403, 404)})
    def get_recovery(scenario_id: str, response: Response,
                     scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> ReplayRecovery:
        require_scenario(scenario_id)
        if not all(scope.allows(WORKSPACE_ID, source) for source in CASE_SOURCES):
            raise HTTPException(403, 'Retained case work is outside this persona’s source scope.')
        response.headers['Cache-Control'] = 'no-store'
        with connect(replay.path) as db, db:
            db.execute('BEGIN')
            return retained_work(db, read_clock(db, site_for_replay(db)), can_read_jobs=all(
                scope.allows(WORKSPACE_ID, source) for source in ('inspection-media', 'field-resources')
            ))

    @router.get("/{scenario_id}/history", responses={status: {"model": ApiError} for status in (403, 404, 409)})
    def get_history(
        scenario_id: str,
        response: Response,
        scope: Annotated[FarmReadScope, Depends(inspection_scope)],
        dataset: HistoryDataset = "run",
        run_id: str | None = None,
        asset_ids: Annotated[list[str] | None, Query(min_length=1, max_length=4)] = None,
        from_tick: Annotated[int | None, Query(ge=0, le=END_TICK)] = None,
        through_tick: Annotated[int | None, Query(ge=0, le=END_TICK)] = None,
        limit: Annotated[int, Query(ge=1, le=120)] = 60,
    ) -> ReplayHistory:
        require_scenario(scenario_id)
        if not scope.allows(WORKSPACE_ID, "synthetic-telemetry"):
            raise HTTPException(403, "Replay observations are outside this task's source scope")
        response.headers["Cache-Control"] = "no-store"
        try:
            return read_history(replay.path, dataset, asset_ids, run_id, from_tick, through_tick, limit)
        except ReplayConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        except HistoryAssetNotFound as exc:
            raise HTTPException(404, str(exc)) from exc

    @router.post(
        "/{scenario_id}/{action}",
        responses={status: {"model": ApiError} for status in (403, 404, 409)},
    )
    async def change_state(
        scenario_id: str,
        action: ReplayAction,
        request: ReplayCommand,
        response: Response,
        scope: Annotated[FarmReadScope, Depends(inspection_scope)],
    ) -> ReplayClock:
        require_scenario(scenario_id)
        if scope.persona.role != "operator" or not scope.allows(WORKSPACE_ID, "synthetic-telemetry"):
            raise HTTPException(403, "Replay controls require the demo operator")
        response.headers["Cache-Control"] = "no-store"
        try:
            updated = await run_in_threadpool(replay.command, action, request)
        except ReplayConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        if action in ("pause", "reset") and on_reset is not None:
            on_reset()
        return updated

    @router.put("/{scenario_id}/mode", responses={status: {"model": ApiError} for status in (403, 404, 409)})
    async def change_mode(
        scenario_id: str,
        request: ReplayModeCommand,
        response: Response,
        scope: Annotated[FarmReadScope, Depends(inspection_scope)],
    ) -> ReplayClock:
        require_scenario(scenario_id)
        if scope.persona.role != "operator" or not scope.allows(WORKSPACE_ID, "synthetic-telemetry"):
            raise HTTPException(403, "Replay controls require the demo operator")
        response.headers["Cache-Control"] = "no-store"
        try:
            return await run_in_threadpool(replay.command, None, request)
        except ReplayConflict as exc:
            raise HTTPException(409, str(exc)) from exc

    return router
