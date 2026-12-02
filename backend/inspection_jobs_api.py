from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from .demo import FarmReadScope
from .contracts import ApiError
from .inspection_job_lifecycle import resume_inspection, stop_assignment
from .inspection_jobs import InspectionRefusal, action_row, create_demo_assignment, load_assignment, load_case, project
from .inspection_jobs_contracts import (
    DemoInspectionRequest, InspectionAssignment, InspectionCaseView, InspectionControl, InspectionJob, InspectionResume,
)
from .replay import read_clock, site_for_replay
from .seed import WORKSPACE_ID
from .storage import connect


def inspection_jobs_router(replay, inspection_scope, runtime):
    router = APIRouter(prefix='/api/cases/{case_id}/inspections',
                       responses={code: {'model': ApiError} for code in (403, 404, 409)})

    def job_scope(scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> FarmReadScope:
        if not all(scope.allows(WORKSPACE_ID, source) for source in (
            'synthetic-telemetry', 'farm-topology', 'inspection-media', 'field-resources',
        )):
            raise HTTPException(403, 'Inspections are outside this task’s source scope.')
        return scope

    def case_scope(scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> FarmReadScope:
        if not all(scope.allows(WORKSPACE_ID, source) for source in ('synthetic-telemetry', 'farm-topology')):
            raise HTTPException(403, 'The case is outside this persona’s scope.')
        return scope

    def current_case(db, clock, case_id, request):
        case = load_case(db, clock, case_id)
        if request.run_id != clock.run_id or request.replay_version != clock.version:
            raise InspectionRefusal('stale_replay', 'Refresh the replay before changing case work.')
        return case

    @router.get('')
    def inspect_case(case_id: str, response: Response, scope: Annotated[FarmReadScope, Depends(job_scope)]) -> InspectionCaseView:
        response.headers['Cache-Control'] = 'no-store'
        with connect(replay.path) as db:
            db.execute('BEGIN')
            clock = read_clock(db, site_for_replay(db))
            try:
                return project(db, clock, load_case(db, clock, case_id))
            except InspectionRefusal as exc:
                raise HTTPException(exc.status, str(exc)) from exc

    @router.get('/jobs/by-action/{action_id}')
    def read_job(case_id: str, action_id: str, response: Response,
                 scope: Annotated[FarmReadScope, Depends(job_scope)]) -> InspectionJob:
        response.headers['Cache-Control'] = 'no-store'
        with connect(replay.path) as db, db:
            db.execute('BEGIN')
            clock = read_clock(db, site_for_replay(db))
            row = action_row(db, clock, action_id)
            if row is None or row['case_id'] != case_id:
                raise HTTPException(404, 'Job is outside this case and replay.')
            return InspectionJob.model_validate_json(row['record'])

    @router.post('/demo-assignments', status_code=202)
    def assign_demo(case_id: str, request: DemoInspectionRequest,
                    scope: Annotated[FarmReadScope, Depends(job_scope)]) -> InspectionAssignment:
        if scope.persona.role != 'operator':
            raise HTTPException(403, 'The demo operator authorizes inspection assignments.')
        try:
            return replay.case_transaction(lambda db, clock: create_demo_assignment(db, clock, case_id, scope.persona.id, request))
        except InspectionRefusal as exc:
            raise HTTPException(exc.status, str(exc)) from exc

    @router.post('/{assignment_id}/stop', status_code=204)
    async def stop_work(case_id: str, assignment_id: str, request: InspectionControl,
                        scope: Annotated[FarmReadScope, Depends(case_scope)]) -> None:
        def stop(db, clock):
            case = current_case(db, clock, case_id, request)
            assignment = load_assignment(db, assignment_id)
            if assignment.case_id != case.id or assignment.run_id != clock.run_id:
                raise InspectionRefusal('out_of_scope', 'The assignment does not belong to this case and replay.', status=404)
            stop_assignment(db, clock, case, assignment, scope.persona.id)
            return True

        try:
            replay.case_transaction(stop, stop_skip=True)
        except InspectionRefusal as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        runtime.cancel_stale()

    @router.post('/resume', status_code=204)
    def resume_work(case_id: str, request: InspectionResume,
                    scope: Annotated[FarmReadScope, Depends(job_scope)]) -> None:
        if scope.persona.role != 'operator':
            raise HTTPException(403, 'Case work requires explicit operator resume.')

        def resume(db, clock):
            resume_inspection(db, clock, current_case(db, clock, case_id, request), request.stop_generation)

        try:
            replay.case_transaction(resume)
        except InspectionRefusal as exc:
            raise HTTPException(exc.status, str(exc)) from exc

    return router
