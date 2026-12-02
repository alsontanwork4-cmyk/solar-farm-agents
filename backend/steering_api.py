from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from .case_control import resume, stop
from .case_steering import SteeringRefusal, answer, change_cap, command_once
from .demo import FarmReadScope
from .steering_contracts import CapIncrease, CaseControl, ControlReceipt, OperatorChoice, SteeringError


def steering_router(replay, persona_scope, limits, cancel_stale):
    router = APIRouter(prefix="/api/cases/{case_id}",
                       responses={code: {"model": SteeringError} for code in (403, 404, 409)})

    def control(case_id, command, scope, operation, execute):
        if not all(scope.allows(scope.workspace_id, source) for source in ("synthetic-telemetry", "farm-topology")):
            raise HTTPException(404, {"code": "case_not_found", "message": "Select a case in scope for this persona."})
        try:
            return replay.case_transaction(
                lambda db, clock: command_once(db, clock, scope, case_id, operation, command, execute),
                stop_skip=operation == "stop",
            )
        except SteeringRefusal as exc:
            raise HTTPException(exc.status, exc.error.model_dump(mode="json", exclude_none=True)) from None

    @router.post("/stop")
    async def stop_case(case_id: str, command: CaseControl,
                        scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> ControlReceipt:
        result = await run_in_threadpool(control, case_id, command, scope, "stop", stop)
        cancel_stale()
        return result

    @router.post("/resume")
    def resume_case(case_id: str, command: CaseControl,
                    scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> ControlReceipt:
        return control(case_id, command, scope, "resume",
                       lambda db, clock, case, actor, cmd: resume(db, clock, case, actor, cmd, limits))

    @router.post("/operator-decisions")
    async def answer_operator_request(case_id: str, command: OperatorChoice,
                                      scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> ControlReceipt:
        result = await run_in_threadpool(control, case_id, command, scope, "operator-decision", answer)
        cancel_stale()
        return result

    @router.post("/cap")
    def increase_case_cap(case_id: str, command: CapIncrease,
                          scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> ControlReceipt:
        return control(case_id, command, scope, "cap",
                       lambda db, clock, case, actor, cmd: change_cap(db, clock, case, actor, cmd, limits))

    return router
