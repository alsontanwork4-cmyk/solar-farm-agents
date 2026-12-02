from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from .case_contracts import CaseDetail, CaseQueue, CaseSummary, CaseTask, WeatherInvestigation
from .case_store import case_detail, case_summary, load_memory, save_memory
from .contracts import ApiError
from .demo import FarmReadScope
from .inspection_jobs import WORK_KINDS, InspectionRefusal, load_case
from .inspection_jobs_contracts import InspectionControl
from .manager_contracts import ManagerRequest
from .manager_store import request_decision, resume_stopped, stop as stop_manager
from .platform_config import DiagnosisHalt
from .platform_contracts import DiagnosisStop
from .platform_runtime import PlatformRuntime
from .replay import Replay
from .seed import WORKSPACE_ID
from .storage import connect
from .weather_store import WeatherEpisodeNotFound, WeatherRequestConflict, request_investigation, weather_episodes


def case_router(replay: Replay, inspection_scope: Callable[..., FarmReadScope], platform: PlatformRuntime | None,
                manager=None) -> APIRouter:
    router = APIRouter(prefix="/api/cases")
    path = replay.path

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
            detail = case_detail(db, row).model_copy(update={"manager_available": manager is not None})
            if not scope.allows(WORKSPACE_ID, 'inspection-media'):
                tasks = [task.model_copy(update={'checkpoint': None, 'inspection_account': None, 'runtime_observed': None})
                         if task.kind in WORK_KINDS else task for task in detail.tasks]
                detail = detail.model_copy(update={'tasks': tasks})
            return detail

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

    @router.post("/{case_id}/decisions", status_code=202, responses={code: {"model": ApiError} for code in (403, 404, 409)})
    def queue_decision(case_id: str, request: ManagerRequest, scope: Annotated[FarmReadScope, Depends(case_scope)]) -> CaseTask:
        if scope.persona.role != "operator":
            raise HTTPException(403, "Only the demo operator may request a Manager decision.")
        if manager is None:
            raise HTTPException(404, "Manager decisions are unavailable.")
        try:
            return replay.case_transaction(lambda db, clock: request_decision(
                db, clock, load_case(db, clock, case_id), request, scope.persona.id,
            ))
        except InspectionRefusal as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except DiagnosisHalt as exc:
            raise HTTPException(409, str(exc)) from exc

    @router.post("/{case_id}/decisions/stop", responses={code: {"model": ApiError} for code in (403, 404, 409)})
    async def stop_decision(case_id: str, request: DiagnosisStop,
                            scope: Annotated[FarmReadScope, Depends(case_scope)]) -> CaseTask:
        if manager is None:
            raise HTTPException(404, "Manager decisions are unavailable.")
        try:
            task = replay.case_transaction(lambda db, clock: stop_manager(
                db, clock, load_case(db, clock, case_id), request, scope.persona.id,
            ))
        except InspectionRefusal as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except DiagnosisHalt as exc:
            raise HTTPException(409, str(exc)) from exc
        if task is None:
            raise HTTPException(404, "Manager decision not found in this replay.")
        manager.cancel_stale()
        return task

    @router.post("/{case_id}/decisions/resume", responses={code: {"model": ApiError} for code in (403, 404, 409)})
    def resume_decision(case_id: str, request: InspectionControl,
                        scope: Annotated[FarmReadScope, Depends(case_scope)]) -> CaseTask | None:
        if scope.persona.role != "operator":
            raise HTTPException(403, "Only the demo operator may resume a stopped Manager decision.")
        if manager is None:
            raise HTTPException(404, "Manager decisions are unavailable.")
        try:
            return replay.case_transaction(lambda db, clock: resume_stopped(db, clock, load_case(db, clock, case_id), request))
        except InspectionRefusal as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        except DiagnosisHalt as exc:
            raise HTTPException(409, str(exc)) from exc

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
        def investigate(db, clock):
            memory = load_memory(db, clock.run_id)
            try:
                result = request_investigation(db, clock, memory, episode_id, scope.persona, request)
            except WeatherRequestConflict as exc:
                raise HTTPException(409, str(exc)) from exc
            except WeatherEpisodeNotFound as exc:
                raise HTTPException(404, "Production drop not found in this replay") from exc
            save_memory(db, clock.run_id, memory)
            return result

        return replay.case_transaction(investigate)

    return router
