from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool

from .contracts import ApiError, ReplayHistory
from .demo import FarmReadScope
from .replay import SCENARIO_ID, Replay, ReplayConflict
from .replay_contracts import ReplayAction, ReplayClock, ReplayCommand
from .replay_history import HistoryAssetNotFound, HistoryDataset, read_history
from .solar_day import END_TICK
from .seed import WORKSPACE_ID


def scenario_router(
    replay: Replay, inspection_scope: Callable[..., FarmReadScope], on_reset: Callable[[], None] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/scenarios")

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
        if scenario_id != SCENARIO_ID:
            raise HTTPException(404, "Unknown replay scenario")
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
        if scenario_id != SCENARIO_ID:
            raise HTTPException(404, "Unknown replay scenario")
        if scope.persona.role != "operator" or not scope.allows(WORKSPACE_ID, "synthetic-telemetry"):
            raise HTTPException(403, "Replay controls require the demo operator")
        response.headers["Cache-Control"] = "no-store"
        try:
            updated = await run_in_threadpool(replay.command, action, request)
        except ReplayConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        if action == "reset" and on_reset is not None:
            on_reset()
        return updated

    return router
