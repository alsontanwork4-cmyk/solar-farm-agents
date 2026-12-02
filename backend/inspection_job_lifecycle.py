from datetime import UTC, datetime
from uuid import uuid4

from .case_contracts import CaseHold, CaseTask, TaskOutcome
from .case_holds import validated_committed_job
from .inspection_job_evidence import test_evidence
from .inspection_jobs import (
    WORK_KINDS, InspectionRefusal, assignment_job, change_calendar, physical_balances, restoration_contract,
    load_assignment, load_case, publish_inspection, require_current_objective, require_field_work, validated,
)
from .inspection_jobs_catalog import INVERTER_UNITS, REPAIR_UNITS, SENSOR_RECALIBRATE
from .inspection_jobs_contracts import InspectionJob
from .platform_store import read_record, save_task, terminate_root
from .seed import WORKSPACE_ID


def step(db, assignment_id, kind):
    row = db.execute('SELECT record FROM case_tasks WHERE id = ?', (f'{assignment_id}:{kind}',)).fetchone()
    return read_record(CaseTask, row) if row else None


def task_outcome(db, task, state, code, detail, report=None):
    status = {'done': 'validated_success', 'cancelled': 'cancelled'}.get(state, 'failed')
    if code == 'invalid_output':
        status = 'unvalidated'
    elif code == 'timeout':
        status = 'timed_out'
    outcome = TaskOutcome(status=status, code=code, detail=detail, recorded_at=datetime.now(UTC))
    save_task(db, task.model_copy(update={'state': state, 'last_outcome': outcome, 'inspection_account': report,
                                          'wait_condition': None, 'inspection_resume_pending': False}))
    terminate_root(db, task.id, code)


def block_dependents(db, assignment_id, kind, detail):
    for successor in WORK_KINDS[WORK_KINDS.index(kind) + 1:]:
        task = step(db, assignment_id, successor)
        if task and task.state in ('waiting', 'ready'):
            task_outcome(db, task, 'blocked', 'failed_prerequisite', f'Prerequisite did not validate. {detail}')


def advance_step(db, parent, assignment_id, kind):
    task = step(db, assignment_id, kind)
    if task.state == 'waiting' and validated(db, parent.id):
        save_task(db, task.model_copy(update={'state': 'ready', 'wait_condition': None}))


def update_job(db, job):
    db.execute('UPDATE inspection_jobs SET record = ? WHERE id = ?', (job.model_dump_json(), job.id))


def release(db, job):
    if db.execute('DELETE FROM inspection_reservations WHERE job_id = ?', (job.id,)).rowcount:
        change_calendar(db, job.run_id, job.quote.resource)


def update_milestones(db, case, changes):
    case = case.model_copy(update={'milestones': case.milestones.model_copy(update=changes), 'revision': case.revision + 1})
    db.execute('UPDATE operational_cases SET record = ? WHERE id = ?', (case.model_dump_json(), case.id))
    return case


def advance_manager_case(db, case, assignment_id, before, after):
    from .inspection_jobs import load_assignment
    from .recovery_store import update_case

    if case.stage == before and load_assignment(db, assignment_id).origin == 'farm_manager':
        return update_case(db, case, after, case.milestones)
    return case


def escalate_manager_case(db, clock, case, task, assignment_id, detail):
    from .inspection_jobs import load_assignment
    from .manager_store import queue_escalation

    if load_assignment(db, assignment_id).origin == 'farm_manager':
        case = advance_manager_case(db, case, assignment_id, 'awaiting_work', 'investigating')
        queue_escalation(db, clock, case, task.id, detail)
    return case


def attend(db, clock, row, job, case, arrived_at):
    change_calendar(db, clock.run_id, job.quote.resource)
    if job.quote.isolation:
        from .string_fault_replay import circuit_for

        circuit = job.target_id if job.quote.inspection_type in INVERTER_UNITS else circuit_for(db, job.target_id)
        db.execute('INSERT INTO inspection_isolation VALUES (?, ?, ?, ?, ?)',
                   (job.id, clock.run_id, circuit, clock.tick, row['due_tick']))
    update_job(db, job.model_copy(update={'status': 'attending', 'attended_at_farm': clock.farm_time}))
    case = update_milestones(db, case, {'attended_at': case.milestones.attended_at or clock.farm_time})
    case = advance_manager_case(db, case, job.assignment_id, 'awaiting_work', 'work_in_progress')
    publish_inspection(db, clock, case, job.assignment_id, 'attending', job_id=job.id, at=arrived_at)


def complete_job(db, site, clock, captures, job, case, arrived_at):
    if job.recovery_contract_id:
        complete_restoration(db, site, clock, captures, job, case, arrived_at)
        return
    evidence = test_evidence(db, site, clock, captures, case, job)
    problem = evidence.limitations[-1] if evidence.quality == 'unavailable' else None
    job = job.model_copy(update={
        'status': 'failed' if problem else 'completed', 'completed_at_farm': clock.farm_time,
        'returned_at_farm': clock.farm_time if job.quote.isolation else None, 'reserved_usd': 0,
        'charged_usd': job.reserved_usd, 'evidence': evidence, 'problem': problem,
    })
    update_job(db, job)
    release(db, job)
    milestones = {'work_completed_at': clock.farm_time}
    if job.quote.isolation:
        milestones['returned_to_service_at'] = clock.farm_time
    case = update_milestones(db, case, milestones)
    case = advance_manager_case(db, case, job.assignment_id, 'work_in_progress', 'investigating')
    event = publish_inspection(db, clock, case, job.assignment_id, job.status, job_id=job.id, at=arrived_at)
    consume_terminal(db, clock, case, job, event)


def complete_restoration(db, site, clock, captures, job, case, arrived_at):
    from .cleaning_replay import apply_cleaning, pre_effect_evidence
    from .recovery_contracts import RecoveryServiceReceipt
    from .recovery_store import get_contract, record_return, require_case

    _, record, _ = get_contract(db, clock, clock.run_id, job.recovery_contract_id)
    electrical = job.quote.inspection_type in REPAIR_UNITS
    sensor = job.quote.inspection_type == SENSOR_RECALIBRATE
    if sensor:
        from .replay_measurements import replay_model
        from .sensor_recovery import apply_service

        pre_effect, comparison = None, None
        evidence = apply_service(db, clock, replay_model(db, site), job, record.contract)
    elif job.quote.inspection_type in INVERTER_UNITS:
        from . import inverter_replay

        pre_effect = inverter_replay.pre_effect_evidence(db, site, clock, record.contract)
        evidence, comparison = inverter_replay.apply_service(db, site, clock, job)
    elif electrical:
        from . import string_fault_replay

        pre_effect = string_fault_replay.pre_effect_evidence(db, site, clock, record.contract)
        evidence, comparison = string_fault_replay.apply_repair(db, site, clock, job)
    else:
        pre_effect = pre_effect_evidence(db, site, clock, record.contract)
        evidence, comparison = apply_cleaning(db, site, clock, captures, job, case)
    job = job.model_copy(update={
        'status': 'completed', 'completed_at_farm': clock.farm_time, 'returned_at_farm': clock.farm_time,
        'reserved_usd': 0, 'charged_usd': job.reserved_usd, 'evidence': evidence, 'service_comparison': comparison,
    })
    update_job(db, job)
    release(db, job)
    if electrical or sensor:
        publish_inspection(db, clock, case, job.assignment_id, 'completed', job_id=job.id, at=arrived_at)
    returned = record_return(db, clock, clock.run_id, job.recovery_contract_id, RecoveryServiceReceipt(
        id=job.id, asset_id=job.target_id, attended_at=job.attended_at_farm, work_completed_at=clock.farm_time,
        returned_to_service_at=clock.farm_time,
    ), pre_effect=pre_effect)
    if electrical:
        from .electrical_recovery import record_return_check

        record_return_check(db, clock, returned)
    case = require_case(db, clock, clock.run_id, case.id)
    event = publish_inspection(db, clock, case, job.assignment_id, 'returned' if electrical or sensor else 'completed',
                               job_id=job.id, at=arrived_at)
    consume_terminal(db, clock, case, job, event)


def consume_terminal(db, clock, case, job, event_id):
    """Record the event once in the same transaction as dependent readiness."""
    if not db.execute('''INSERT INTO inspection_terminal_consumptions VALUES (?, ?, ?, ?)
                        ON CONFLICT(workspace_id, run_id, job_id) DO NOTHING''',
                      (WORKSPACE_ID, clock.run_id, job.id, event_id)).rowcount:
        return
    order = step(db, job.assignment_id, 'inspection_order')
    if order is None or order.state != 'waiting':
        return
    if job.status == 'completed':
        validated_committed_job(db, clock, case.id)
    if job.status == 'failed':
        task_outcome(db, order, 'blocked', 'missing_input', f'{job.problem} Farm Manager review required.')
        block_dependents(db, job.assignment_id, order.kind, job.problem)
        escalate_manager_case(db, clock, case, order, job.assignment_id, job.problem)
    elif job.recovery_contract_id:
        task_outcome(db, order, 'done', 'validated', 'Simulated service completed. Code is collecting verification.')
    else:
        task_outcome(db, order, 'done', 'validated', 'Simulated inspection completed. Field Ops interpretation is ready.')
        advance_step(db, order, job.assignment_id, 'inspection_interpretation')


def pending(db, run_id):
    return db.execute('''SELECT 1 FROM inspection_reservations r JOIN inspection_jobs j ON j.id = r.job_id
                         WHERE r.workspace_id = ? AND r.run_id = ?
                         AND json_extract(j.record, '$.recovery_problem') IS NULL LIMIT 1''',
                      (WORKSPACE_ID, run_id)).fetchone() is not None


def process_minute(db, site, clock, captures, arrived_at):
    rows = db.execute('''
        SELECT j.* FROM inspection_reservations r JOIN inspection_jobs j ON j.id = r.job_id
        WHERE r.workspace_id = ? AND r.run_id = ? AND (j.starts_tick = ? OR j.due_tick = ?) ORDER BY j.id
    ''', (WORKSPACE_ID, clock.run_id, clock.tick, clock.tick)).fetchall()
    transitioned = False
    for row in rows:
        job = read_record(InspectionJob, row)
        if job.recovery_problem:
            continue
        case = load_case(db, clock, job.case_id)
        if job.status == 'scheduled' and row['starts_tick'] == clock.tick:
            try:
                require_field_work(db, case, job.quote.inspection_type, committed=True)
                assignment = load_assignment(db, job.assignment_id)
                require_current_objective(db, assignment)
                if (assignment.run_id != clock.run_id or assignment.context_epoch != clock.context_epoch
                        or assignment.version != job.assignment_version or assignment.case_id != case.id):
                    raise InspectionRefusal('superseded', 'The original field authorization changed before attendance.')
                if job.due_at_farm > assignment.expires_at_farm:
                    raise InspectionRefusal("assignment_expired", "Original authorization expires before completion.")
                if min(physical_balances(db, clock, case)[:2]) < 0:
                    raise InspectionRefusal('physical_budget', 'The retained reservation exceeds the current simulated cap.')
                if job.recovery_contract_id:
                    contract = restoration_contract(db, clock, case, job.recovery_contract_id, job.target_id,
                                                    job.quote.inspection_type, committed=True)
                    if contract.version != job.recovery_contract_version:
                        raise InspectionRefusal('recovery_contract_required', 'The original recovery authorization changed.')
            except InspectionRefusal as exc:
                cancel_scheduled_work(db, clock, case, job, exc, arrived_at)
                transitioned = True
                continue
            attend(db, clock, row, job, case, arrived_at)
            transitioned = True
        elif job.status == 'attending' and row['due_tick'] == clock.tick:
            complete_job(db, site, clock, captures, job, case, arrived_at)
            transitioned = True
    return transitioned


def cancel_scheduled_work(db, clock, case, job, error, arrived_at):
    reason = str(error)
    update_job(db, job.model_copy(update={'status': 'cancelled', 'reserved_usd': 0, 'problem': reason}))
    release(db, job)
    order = step(db, job.assignment_id, 'inspection_order')
    task_outcome(db, order, 'blocked', error.code, reason)
    block_dependents(db, job.assignment_id, 'inspection_order', reason)
    case = escalate_manager_case(db, clock, case, order, job.assignment_id, reason)
    event = publish_inspection(db, clock, case, job.assignment_id, 'cancelled', job_id=job.id, at=arrived_at)
    consume_terminal(db, clock, case, job, event)


def discard_replay_reservations(db, clock):
    rows = db.execute('''
        SELECT j.record FROM inspection_jobs j WHERE j.workspace_id = ? AND j.run_id = ?
        AND json_extract(j.record, '$.status') IN ('scheduled', 'attending')
    ''', (WORKSPACE_ID, clock.run_id)).fetchall()
    for row in rows:
        job = read_record(InspectionJob, row)
        update_job(db, job.model_copy(update={'status': 'cancelled', 'reserved_usd': 0, 'problem': 'Replay reset.'}))
        release(db, job)
    db.execute('DELETE FROM inspection_reservations WHERE workspace_id = ? AND run_id = ?', (WORKSPACE_ID, clock.run_id))


def stop_assignment(db, clock, case, assignment, actor):
    active_assignments = db.execute('''
        SELECT DISTINCT s.assignment_id FROM inspection_steps s JOIN case_tasks t ON t.id = s.task_id
        WHERE t.case_id = ? AND (t.state IN ('ready', 'running', 'waiting') OR
          t.state = 'blocked' AND json_extract(t.record, '$.inspection_resume_pending') IS 1)
    ''', (case.id,)).fetchall()
    if assignment.id not in {row['assignment_id'] for row in active_assignments}:
        hold = db.execute('''SELECT 1 FROM case_holds WHERE id = ? AND json_extract(record, '$.released_at') IS NULL''',
                          (f'{case.id}:inspection-stop',)).fetchone()
        if hold:
            return
        raise InspectionRefusal('case_closed', 'This assignment has no active inspection work.')
    for row in active_assignments:
        assignment_id = row['assignment_id']
        job = assignment_job(db, assignment_id)
        cancelled_job = None
        if job and job.status == 'scheduled':
            cancelled_job = job.model_copy(update={'status': 'cancelled', 'reserved_usd': 0,
                                                   'problem': 'Stopped before attendance.'})
            update_job(db, cancelled_job)
            release(db, cancelled_job)
        if job is None or job.status == 'scheduled':
            case = advance_manager_case(db, case, assignment_id, 'awaiting_work', 'investigating')
        for kind in WORK_KINDS:
            task = step(db, assignment_id, kind)
            if task and (task.state in ('ready', 'running', 'waiting') or task.inspection_resume_pending):
                task_outcome(db, task, 'cancelled', 'stopped', 'Inspection workflow stopped by operator or engineer.')
        event = publish_inspection(db, clock, case, assignment_id, 'stopped', job_id=job.id if job else None)
        if cancelled_job:
            consume_terminal(db, clock, case, cancelled_job, event)
    hold = CaseHold(id=f'{case.id}:inspection-stop', reason='Inspection workflow stopped by user.', actor_id=actor,
                    causation_id=assignment.id, applied_at=clock.farm_time,
                    clearing_condition='An operator must explicitly resume case work.', stop_generation=uuid4().hex)
    db.execute('''INSERT INTO case_holds VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET record = excluded.record
                  WHERE json_extract(case_holds.record, '$.released_at') IS NOT NULL''',
               (hold.id, case.id, hold.model_dump_json()))


def resume_inspection(db, clock, case, stop_generation):
    row = db.execute('SELECT record FROM case_holds WHERE id = ? AND case_id = ?',
                     (f'{case.id}:inspection-stop', case.id)).fetchone()
    if not row:
        raise InspectionRefusal('no_stop', 'There is no inspection Stop to clear.')
    hold = read_record(CaseHold, row)
    if stop_generation != hold.stop_generation:
        raise InspectionRefusal('superseded', 'Refresh the current inspection Stop before resuming.')
    if hold.released_at is None:
        db.execute('UPDATE case_holds SET record = ? WHERE id = ?', (
            hold.model_copy(update={'released_at': clock.farm_time}).model_dump_json(), hold.id,
        ))
        publish_inspection(db, clock, case, hold.causation_id, 'resumed')
