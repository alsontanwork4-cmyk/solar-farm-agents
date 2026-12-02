"""Validate the local physical ledger without replaying a simulator effect."""

from datetime import timedelta

from pydantic import ValidationError

from .case_contracts import CaseHold, CaseTask
from .inspection_job_lifecycle import (
    block_dependents, consume_terminal, step, task_outcome, update_job,
)
from .inspection_jobs import load_case, publish_inspection
from .inspection_jobs_catalog import INVERTER_UNITS, REPAIR_UNITS, SENSOR_RECALIBRATE
from .inspection_jobs_contracts import InspectionAssignment, InspectionJob, InspectionOrder
from .platform_store import read_record, save_task
from .recovery_contracts import RecoveryServiceReceipt
from .seed import WORKSPACE_ID


PENDING = ('scheduled', 'attending')


def validate_commit(db, clock, row, job, order):
    """Return the eligible terminal event ID, or None for pending/cancelled work."""
    grant = InspectionAssignment.model_validate_json(row['grant_record'])
    intent = InspectionOrder.model_validate_json(row['intent'])
    if (order is None or order.case_id != row['case_id'] or order.run_id != clock.run_id
            or job.id != row['id'] or job.case_id != row['case_id'] or job.run_id != clock.run_id
            or grant.id != row['assignment_id'] or grant.case_id != job.case_id or grant.run_id != clock.run_id
            or grant.context_epoch != clock.context_epoch or grant.version != job.assignment_version
            or grant.recovery_contract_id != job.recovery_contract_id
            or grant.recovery_contract_version != job.recovery_contract_version
            or job.assignment_id != intent.assignment_id or job.assignment_id != grant.id
            or job.action_id != intent.action_id or job.action_id != row['action_id']
            or job.target_id != intent.target_id or job.target_id not in grant.target_ids
            or job.quote.inspection_type != intent.inspection_type or intent.inspection_type not in grant.allowed_types
            or job.quote.version != intent.quote_version or grant.quote_version not in (None, job.quote.version)
            or job.quantity != intent.quantity or job.quantity > grant.quantity_cap
            or job.assignment_version != intent.assignment_version or job.quote.cost_usd > grant.cost_cap_usd
            or row['logical_action'] != f'{grant.id}:{intent.inspection_type}:{intent.target_id}'
            or row['resource'] != job.quote.resource or job.due_at_farm > grant.expires_at_farm
            or job.starts_at_farm != clock.farm_time + timedelta(minutes=row['starts_tick'] - clock.tick)
            or job.due_at_farm != clock.farm_time + timedelta(minutes=row['due_tick'] - clock.tick)
            or row['due_tick'] - row['starts_tick'] != job.quote.farm_minutes):
        raise ValueError('The job and its original assignment or quote disagree.')
    if not job.recovery_contract_id and any(step(db, grant.id, kind) is None for kind in (
        'inspection_interpretation', 'inspection_synthesis',
    )):
        raise ValueError('The committed inspection is missing its follow-up assignment steps.')

    reservation = db.execute('SELECT * FROM inspection_reservations WHERE job_id = ?', (job.id,)).fetchone()
    electrical = job.quote.inspection_type in REPAIR_UNITS
    sensor = job.quote.inspection_type == SENSOR_RECALIBRATE
    effects = db.execute('''
        SELECT run_id, effective_tick, 'cleaning' AS kind FROM cleaning_effects WHERE job_id = ?
        UNION ALL SELECT run_id, effective_tick, 'electrical' FROM electrical_repair_effects WHERE job_id = ?
        UNION ALL SELECT run_id, effective_tick, 'sensor' FROM sensor_recalibration_effects WHERE job_id = ?
    ''', (job.id, job.id, job.id)).fetchall()
    service = db.execute('SELECT * FROM recovery_windows WHERE service_id = ?', (job.id,)).fetchone()
    isolation = db.execute('SELECT * FROM inspection_isolation WHERE job_id = ?', (job.id,)).fetchone()
    if (bool(isolation) != (job.quote.isolation and job.attended_at_farm is not None)
            or isolation is not None and (isolation['run_id'], isolation['starts_tick'], isolation['due_tick'])
            != (clock.run_id, row['starts_tick'], row['due_tick'])):
        raise ValueError('The job and its committed isolation interval disagree.')
    if job.status in PENDING:
        if (reservation is None or tuple(reservation) != (WORKSPACE_ID, clock.run_id, job.quote.resource, job.id)
                or job.reserved_usd != job.quote.cost_usd or job.charged_usd or job.evidence is not None
                or job.completed_at_farm or job.returned_at_farm or effects or service
                or row['due_tick'] <= clock.tick
                or order.state == 'done' or (job.status == 'scheduled' and order.state == 'cancelled')
                or (job.status == 'scheduled' and (row['starts_tick'] <= clock.tick or job.attended_at_farm))
                or (job.status == 'attending' and (row['starts_tick'] > clock.tick or not job.attended_at_farm))):
            raise ValueError('The pending job is missing its committed reservation or a consistent farm-time state.')
        return None
    if reservation or job.reserved_usd:
        raise ValueError('A terminal job still has a resource or cost reservation.')
    if job.status == 'cancelled':
        if effects or service or job.charged_usd or order.state not in ('blocked', 'cancelled'):
            raise ValueError('The cancellation disagrees with the retained effect or charge.')
        transition = 'stopped' if job.problem == 'Stopped before attendance.' else 'cancelled'
        return terminal_event(db, clock, job, order, transition)
    if (job.charged_usd != job.quote.cost_usd or not job.evidence or not job.completed_at_farm or not job.attended_at_farm
            or job.attended_at_farm != job.starts_at_farm
            or (job.completed_at_farm != job.due_at_farm) or row['due_tick'] > clock.tick
            or job.evidence.captured_at_farm != job.completed_at_farm
            or (job.status == 'failed') != (job.evidence.quality == 'unavailable')):
        raise ValueError('The terminal job is missing a consistent charge, result or completion time.')
    if job.evidence.capture:
        capture = job.evidence.capture
        frames = tuple(frame for frame in (capture.views.rgb_wide, capture.views.rgb_detail,
                                            capture.views.ir_wide, capture.views.ir_detail) if frame)
        available = {item[0] for item in db.execute('''
            SELECT f.id FROM inspection_captures c JOIN inspection_frames f ON f.capture_id = c.id
            JOIN inspection_pixels p ON p.sha256 = f.sha256
            WHERE c.id = ? AND c.workspace_id = ? AND c.run_id = ? AND c.context_epoch = ? AND c.tick = ?
        ''', (capture.capture_id, WORKSPACE_ID, clock.run_id, clock.context_epoch, row['due_tick']))}
        if not set(frames) <= available:
            raise ValueError('The retained job is missing its recorded inspection pixels.')
    if job.recovery_contract_id:
        expected_effect = (clock.run_id, row['due_tick'], 'sensor' if sensor else 'electrical' if electrical else 'cleaning')
        if (job.status != 'completed' or [tuple(item) for item in effects] != [expected_effect]
                or (not sensor and job.quote.inspection_type not in INVERTER_UNITS and not job.service_comparison)
                or not service or service['contract_id'] != job.recovery_contract_id
                or job.returned_at_farm != job.completed_at_farm):
            raise ValueError('The restorative job is missing its exact local effect or verification receipt.')
        returned = RecoveryServiceReceipt.model_validate_json(service['service'])
        if (returned.id, returned.asset_id, returned.attended_at, returned.work_completed_at, returned.returned_to_service_at) != (
                job.id, job.target_id, job.attended_at_farm, job.completed_at_farm, job.returned_at_farm):
            raise ValueError('The local effect and verification receipt disagree.')
        if sensor:
            from .recovery_store import get_contract
            from .sensor_recovery import returned_sensor_job

            _, record, _ = get_contract(db, clock, clock.run_id, job.recovery_contract_id, include_post=False)
            if not returned_sensor_job(db, record.contract, returned):
                raise ValueError('The retained sensor effect does not match the exact calibrated channel and return.')
    elif effects or service:
        raise ValueError('A diagnostic job has an unexpected restorative effect.')

    return terminal_event(db, clock, job, order, 'returned' if electrical or sensor else job.status)


def terminal_event(db, clock, job, order, transition):
    completed_at = job.completed_at_farm.isoformat() if job.completed_at_farm else None
    events = db.execute('''SELECT id FROM farm_events WHERE workspace_id = ? AND kind = 'case.inspection_changed'
        AND entity_id = ? AND json_extract(payload, '$.run_id') = ?
        AND json_extract(payload, '$.inspection_assignment_id') = ?
        AND json_extract(payload, '$.inspection_job_id') = ? AND json_extract(payload, '$.inspection_transition') = ?
        AND (? IS NULL OR farm_time = ?) LIMIT 2
    ''', (WORKSPACE_ID, job.case_id, clock.run_id, job.assignment_id, job.id, transition,
          completed_at, completed_at)).fetchall()
    if len(events) != 1:
        raise ValueError('The terminal event or its consumption could not be established.')
    consumed = db.execute('SELECT * FROM inspection_terminal_consumptions WHERE job_id = ? OR event_id = ?',
                          (job.id, events[0]['id'])).fetchall()
    if consumed and [tuple(item) for item in consumed] != [(WORKSPACE_ID, clock.run_id, job.id, events[0]['id'])]:
        raise ValueError('The terminal event was consumed under a different action.')
    if consumed and order.state in ('waiting', 'ready', 'running'):
        raise ValueError('The terminal event is already consumed but its dependent transition is missing.')
    if order.state == 'done' and (job.status != 'completed' or not order.last_outcome
                                 or order.last_outcome.status != 'validated_success'):
        raise ValueError('The terminal job and the retained order outcome disagree.')
    if not consumed and order.state in ('running', 'ready'):
        raise ValueError('The terminal job does not match the order task state.')
    return events[0]['id']


def quarantine(db, clock, case, job, order, detail):
    if job.recovery_problem:
        return
    update_job(db, job.model_copy(update={'recovery_problem': detail}))
    hold_unresolved_action(db, clock, case, job.id, detail)
    if order and order.state in ('running', 'ready', 'waiting', 'blocked') and (
        order.state != 'blocked' or order.inspection_resume_pending
    ):
        task_outcome(db, order, 'blocked', 'unresolved_job', detail)
    block_dependents(db, job.assignment_id, 'inspection_order', detail)
    if job.recovery_contract_id:
        for task_id in (f'{job.recovery_contract_id}:verification_wait', f'{job.recovery_contract_id}:recovery_interpretation'):
            from .recovery_store import task_record

            task = task_record(db, task_id)
            if task and task.state in ('ready', 'waiting', 'blocked'):
                task_outcome(db, task, 'blocked', 'unresolved_job', detail)
    publish_inspection(db, clock, case, job.assignment_id, 'reasoning', job_id=job.id)


def hold_unresolved_action(db, clock, case, action, detail):
    hold = CaseHold(id=f'{case.id}:unresolved-job:{action}', reason=detail, actor_id='runtime',
                    causation_id=action, applied_at=clock.farm_time,
                    clearing_condition='Review the retained action and records before authorizing more work.')
    db.execute('INSERT OR IGNORE INTO case_holds VALUES (?, ?, ?)', (hold.id, case.id, hold.model_dump_json()))


def review_jobs(db, clock, *, resume=False):
    rows = db.execute('''
        SELECT j.*, a.record AS grant_record FROM inspection_jobs j
        LEFT JOIN inspection_assignments a ON a.id = j.assignment_id
        WHERE j.workspace_id = ? AND j.run_id = ? ORDER BY j.rowid
    ''', (WORKSPACE_ID, clock.run_id)).fetchall()
    for row in rows:
        case = load_case(db, clock, row['case_id'])
        job = read_record(InspectionJob, row)
        if job.recovery_problem:
            continue
        order = step(db, job.assignment_id, 'inspection_order')
        try:
            event = validate_commit(db, clock, row, job, order)
        except (ValidationError, ValueError) as exc:
            detail = str(exc) if not isinstance(exc, ValidationError) else 'The original assignment or action payload could not be read.'
            quarantine(db, clock, case, job, order, f'Unresolved local action {job.action_id}. {detail}')
            continue
        if not resume:
            continue
        if job.status in PENDING and order.inspection_resume_pending:
            save_task(db, order.model_copy(update={
                'state': 'waiting', 'wait_condition': f'Waiting for farm-time completion of {job.id}.',
                'inspection_resume_pending': False, 'last_outcome': None,
            }))
            publish_inspection(db, clock, case, job.assignment_id, 'reasoning', job_id=job.id)
        elif event is not None:
            if order.state == 'blocked' and order.inspection_resume_pending:
                save_task(db, order.model_copy(update={'state': 'waiting'}))
            consume_terminal(db, clock, case, job, event)
    for row in db.execute('''
        SELECT t.record, s.assignment_id FROM case_tasks t JOIN inspection_steps s ON s.task_id = t.id
        JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.kind GLOB 'inspection_order:*' AND t.state = 'waiting'
          AND json_extract(t.record, '$.inspection_resume_pending') IS NOT 1
          AND NOT EXISTS (SELECT 1 FROM inspection_jobs j WHERE j.assignment_id = s.assignment_id)
    ''', (WORKSPACE_ID, clock.run_id)).fetchall():
        order = read_record(CaseTask, row)
        case = load_case(db, clock, order.case_id)
        detail = 'Unresolved local action. The waiting inspection order has no retained job record.'
        hold_unresolved_action(db, clock, case, row['assignment_id'], detail)
        task_outcome(db, order, 'blocked', 'unresolved_job', detail)
        block_dependents(db, row['assignment_id'], order.kind, detail)
        publish_inspection(db, clock, case, row['assignment_id'], 'reasoning')
