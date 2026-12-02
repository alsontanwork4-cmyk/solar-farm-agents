from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from .case_contracts import CaseDetail, CaseQueue, CaseSummary, CaseTask, WeatherInvestigation
from .case_store import case_detail, case_summary, load_memory, save_memory
from .contracts import ApiError
from .demo import FarmReadScope
from .platform_config import DiagnosisHalt
from .platform_contracts import DiagnosisStop
from .platform_runtime import PlatformRuntime
from .replay import read_clock, site_for_replay
from .seed import WORKSPACE_ID
from .storage import connect
from .weather_store import WeatherEpisodeNotFound, WeatherRequestConflict, request_investigation, weather_episodes


def case_router(path: Path, inspection_scope: Callable[..., FarmReadScope], platform: PlatformRuntime | None) -> APIRouter:
    router = APIRouter(prefix="/api/cases")

    def case_scope(scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> FarmReadScope:
        if not all(scope.allows(WORKSPACE_ID, source) for source in ("synthetic-telemetry", "farm-topology")):
            raise HTTPException(403, "Cases are outside this task's source scope")
        return scope

    @router.get("", responses={403: {"model": ApiError}})
    def get_cases(response: Response, scope: Annotated[FarmReadScope, Depends(case_scope)]) -> CaseQueue:
        response.headers["Cache-Control"] = "no-store"
        with connect(path) as db:
            db.execute("BEGIN")
            run_id = db.execute("SELECT run_id FROM replay_clock WHERE workspace_id = ?", (scope.workspace_id,)).fetchone()[0]
            rows = db.execute("""
                SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ?
                ORDER BY last_tick DESC, id LIMIT 100
            """, (scope.workspace_id, run_id))
            return CaseQueue(
                run_id=run_id,
                cases=[case_summary(row) for row in rows],
                weather_episodes=weather_episodes(db, scope.workspace_id, run_id),
                meter_reconciliation=load_memory(db, run_id).meter,
            )

    @router.get("/{case_id}", responses={code: {"model": ApiError} for code in (403, 404)})
    def get_case(case_id: str, response: Response, scope: Annotated[FarmReadScope, Depends(case_scope)]) -> CaseDetail:
        response.headers["Cache-Control"] = "no-store"
        with connect(path) as db:
            db.execute("BEGIN")
            row = db.execute("""
                SELECT cases.* FROM operational_cases cases JOIN replay_clock clock
                    ON cases.workspace_id = clock.workspace_id AND cases.run_id = clock.run_id
                WHERE cases.id = ? AND cases.workspace_id = ?
            """, (case_id, scope.workspace_id)).fetchone()
            if row is None:
                raise HTTPException(404, "Case not found in this replay")
            return case_detail(db, row)

    @router.post("/{case_id}/diagnostic/stop", responses={code: {"model": ApiError} for code in (403, 404, 409)})
    async def stop_diagnostic(
        case_id: str, request: DiagnosisStop, scope: Annotated[FarmReadScope, Depends(case_scope)],
    ) -> CaseTask:
        if platform is None:
            raise HTTPException(404, "Platform dispatch is unavailable")
        try:
            task = await platform.stop(case_id, request, scope.persona.id)
        except DiagnosisHalt as exc:
            raise HTTPException(409, str(exc)) from exc
        if task is None:
            raise HTTPException(404, "Diagnostic not found in this replay")
        return task

    @router.post(
        "/weather/{episode_id}/investigations", status_code=202,
        responses={code: {"model": ApiError} for code in (403, 404, 409)},
    )
    def investigate_drop(
        episode_id: str, request: WeatherInvestigation, response: Response,
        scope: Annotated[FarmReadScope, Depends(case_scope)],
    ) -> CaseSummary:
        if scope.persona.role != "operator":
            raise HTTPException(403, "Investigating a production drop requires the demo operator")
        response.headers["Cache-Control"] = "no-store"
        with connect(path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            clock = read_clock(db, site_for_replay(db))
            memory = load_memory(db, clock.run_id)
            try:
                result = request_investigation(db, clock, memory, episode_id, scope.persona, request)
            except WeatherRequestConflict as exc:
                raise HTTPException(409, str(exc)) from exc
            except WeatherEpisodeNotFound as exc:
                raise HTTPException(404, "Production drop not found in this replay") from exc
            save_memory(db, clock.run_id, memory)
            return result

    return router
