from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from .contracts import ApiError
from .demo import FarmReadScope
from .operations_store import ChatError
from .inspection_jobs import InspectionRefusal
from .portfolio_contracts import FarmReport, PortfolioCommand, PortfolioView, PriorityRecord, ScheduleCommand, ScheduleRecord
from .portfolio_schedule import reprioritize
from .portfolio_priorities import explain_now
from .portfolio_store import read_view, report_now
from .replay import read_clock, site_for_replay
from .storage import connect


def portfolio_router(replay, persona_scope):
    router = APIRouter(prefix="/api/portfolio", responses={status: {"model": ApiError} for status in (403, 404, 409)})

    @router.get("")
    def view(response: Response, scope: Annotated[FarmReadScope, Depends(persona_scope)],
             asset_id: Annotated[str | None, Query(min_length=1, max_length=128)] = None) -> PortfolioView:
        response.headers["Cache-Control"] = "no-store"
        try:
            with connect(replay.path) as db:
                db.execute("BEGIN")
                return read_view(db, read_clock(db, site_for_replay(db)), scope, asset_id)
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from exc

    @router.post("/reports", status_code=202)
    def report(command: PortfolioCommand, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> FarmReport:
        try:
            return replay.case_transaction(lambda db, clock: report_now(db, clock, scope, command))
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from exc

    @router.post("/priorities", status_code=202)
    def priority(command: PortfolioCommand, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> PriorityRecord:
        try:
            return replay.case_transaction(lambda db, clock: explain_now(db, clock, scope, command))
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from exc

    @router.post("/schedule")
    def schedule(command: ScheduleCommand, scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> ScheduleRecord:
        try:
            return replay.case_transaction(lambda db, clock: reprioritize(db, clock, scope, command))
        except (ChatError, InspectionRefusal) as exc:
            raise HTTPException(exc.status, str(exc)) from exc

    return router
