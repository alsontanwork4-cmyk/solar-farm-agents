import json
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

from .case_contracts import CaseTask
from .case_control import settle_at_boundary
from .case_holds import limit_hold, no_hold, user_stopped
from .case_steering import require_boundary
from .inspection_job_lifecycle import advance_manager_case, advance_step, block_dependents, escalate_manager_case, step, task_outcome
from .inspection_jobs import (
    InspectionRefusal, assignment_job, load_assignment, load_case, publish_inspection, require_current_objective,
    require_field_work, validated,
)
from .inspection_jobs_catalog import CATALOG
from .inspection_jobs_contracts import InspectionJob, InspectionReport
from .platform_config import DiagnosisHalt, PlatformLimits
from .platform_ledger import balances, check_start
from .platform_store import PlatformScope, compact_evidence, evidence_window, read_record, save_task, terminate_root
from .seed import WORKSPACE_ID

READY_INSPECTION = f"""
    SELECT t.record, s.assignment_id FROM case_tasks t JOIN inspection_steps s ON s.task_id = t.id
    JOIN operational_cases c ON c.id = t.case_id
    WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'ready'
      AND {no_hold("c.id", "user_stop")}
      AND (t.kind NOT GLOB 'inspection_order:*' OR {no_hold("c.id", "instruction_conflict")})
    ORDER BY t.rowid LIMIT 1
"""


@dataclass(frozen=True)
class InspectionScope(PlatformScope):
    assignment_id: str
    kind: str


@dataclass(frozen=True)
class InspectionRun:
    scope: InspectionScope
    checkpoint: str
    deadline: float
    limits: PlatformLimits
    job: InspectionJob | None
    prior: InspectionReport | None


def require_active(db, scope, *, check_steering=True):
    recipient = 'platform_engineer' if scope.kind == 'inspection_synthesis' else 'field_ops_manager'
    if not isinstance(scope, InspectionScope) or scope.agent_id != recipient or scope.workspace_id != WORKSPACE_ID:
        raise DiagnosisHalt('out_of_scope', 'The active credential has no grant for this inspection step.')
    row = db.execute('''
        SELECT c.record FROM platform_clock_hold h JOIN replay_clock r USING (workspace_id, run_id)
        JOIN platform_roots p ON p.id = h.root_id JOIN case_tasks t ON t.id = p.task_id
        JOIN operational_cases c ON c.id = t.case_id JOIN inspection_steps s ON s.task_id = t.id
        WHERE h.workspace_id = ? AND h.root_id = ? AND r.run_id = ? AND r.context_epoch = ? AND r.tick = ?
        AND r.version = ? AND r.state IN ('running', 'finished')
        AND p.task_id = ? AND p.budget_id = ? AND p.outcome IS NULL AND t.state = 'running'
        AND c.id = ? AND c.run_id = r.run_id AND s.assignment_id = ?
        AND json_extract(t.record, '$.recipient') = ? AND json_extract(t.record, '$.kind') = ?
        AND json_extract(t.record, '$.replay_version') = ? AND json_extract(c.record, '$.revision') = ?
    ''', (scope.workspace_id, scope.root_id, scope.run_id, scope.context_epoch, scope.tick, scope.replay_version, scope.task_id,
          scope.budget_id, scope.case_id, scope.assignment_id, scope.agent_id, scope.kind, scope.replay_version,
          scope.case_revision)).fetchone()
    if row is None:
        raise DiagnosisHalt('superseded', 'The inspection step’s snapshot is no longer active.')
    from .case_contracts import CaseSummary
    from .memory_context import require_operational_dependencies

    require_operational_dependencies(db, scope)
    if check_steering:
        require_boundary(db, scope.case_id)
    return read_record(CaseSummary, row)


def remaining_root_limits(db, assignment_id, limits):
    # The ordering and two result steps inherit one model/tool allowance. Farm
    # time between them has no inference hold and consumes no inference time.
    first = db.execute('''
        SELECT p.controls FROM inspection_steps s JOIN platform_roots p ON p.task_id = s.task_id
        WHERE s.assignment_id = ? ORDER BY p.rowid LIMIT 1
    ''', (assignment_id,)).fetchone()
    if first:
        original = json.loads(first[0])
        limits = replace(limits, root_turns=min(limits.root_turns, original['root_model_limit']),
                         root_tools=min(limits.root_tools, original['root_tool_limit']),
                         root_seconds=min(limits.root_seconds, original['root_seconds']))
    usage = db.execute('''
        SELECT coalesce(sum((SELECT count(*) FROM platform_requests WHERE root_id = p.id)), 0),
               coalesce(sum((SELECT count(*) FROM platform_tool_attempts WHERE root_id = p.id)), 0),
               coalesce(sum(json_extract(p.controls, '$.elapsed_reasoning_seconds')), 0)
        FROM inspection_steps s JOIN platform_roots p ON p.task_id = s.task_id WHERE s.assignment_id = ?
    ''', (assignment_id,)).fetchone()
    if limits.root_turns <= usage[0] or limits.root_tools <= usage[1] or limits.root_seconds <= usage[2]:
        raise DiagnosisHalt('root_limit', 'The inspection’s original model, tool or reasoning-time allowance is exhausted.')
    return replace(limits, root_turns=limits.root_turns - usage[0], root_tools=limits.root_tools - usage[1],
                   root_seconds=limits.root_seconds - usage[2])


def ready_step(db, clock, limits):
    from .memory_context import reuse_task_memory

    if clock.state not in ('running', 'finished') or clock.inference_held:
        return None
    row = db.execute(READY_INSPECTION, (WORKSPACE_ID, clock.run_id)).fetchone()
    if row is None:
        return None
    task = read_record(CaseTask, row)
    assignment = load_assignment(db, row['assignment_id'])
    case = load_case(db, clock, task.case_id)
    now = datetime.now(UTC)
    prior = step(db, assignment.id, 'inspection_interpretation').inspection_account if task.kind == 'inspection_synthesis' else None
    try:
        if any(not validated(db, dependency) for dependency in task.dependency_ids):
            raise InspectionRefusal('failed_prerequisite', 'A validated predecessor is required.')
        if task.kind == 'inspection_synthesis' and (prior is None or not prior.claims):
            raise InspectionRefusal('failed_prerequisite', 'Synthesis requires a structured, validated Field Ops report.')
        if task.kind == 'inspection_order':
            require_field_work(db, case, assignment.allowed_types[0])
            require_current_objective(db, assignment)
            if (assignment.run_id != clock.run_id or assignment.context_epoch != clock.context_epoch
                    or (assignment.origin == 'farm_manager' and assignment.case_revision != case.revision)):
                raise InspectionRefusal('superseded', 'The case changed before booking the Manager objective.')
            if clock.state != 'running' or clock.farm_time >= assignment.expires_at_farm:
                raise InspectionRefusal('assignment_expired', 'The assignment expired before ordering.')
        remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, now)
        check_start(db, WORKSPACE_ID, case.budget_id, remaining, limits, now, resuming=task.inspection_resume_pending)
        step_limits = remaining_root_limits(db, assignment.id, limits)
        if task.inspection_resume_pending and task.deadline:
            seconds = min(step_limits.root_seconds, (task.deadline - now).total_seconds())
            if seconds <= 0:
                raise DiagnosisHalt('timeout', 'The original inspection step deadline expired while paused.')
            step_limits = replace(step_limits, root_seconds=seconds)
    except (DiagnosisHalt, InspectionRefusal) as exc:
        block_step(db, clock, case, task, assignment.id, exc.code, str(exc),
                   required=getattr(exc, 'required_microusd', None))
        return None
    deadline = monotonic() + step_limits.root_seconds
    scope = InspectionScope(WORKSPACE_ID, task.recipient, task.id, uuid4().hex, clock.run_id, clock.context_epoch,
                            clock.version, case.id, case.revision, case.budget_id, case.asset_id, clock.tick,
                            assignment.id, task.kind)
    controls = {'root_model_limit': step_limits.root_turns, 'root_tool_limit': step_limits.root_tools,
                'root_seconds': step_limits.root_seconds}
    db.execute('INSERT INTO platform_roots VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)',
               (scope.root_id, task.id, WORKSPACE_ID, case.budget_id, now.isoformat(), task.kind, json.dumps(controls)))
    db.execute('INSERT INTO platform_clock_hold VALUES (?, ?, ?)', (WORKSPACE_ID, clock.run_id, scope.root_id))
    for prerequisite in task.dependency_ids:
        reuse_task_memory(db, prerequisite, scope.root_id)
    job = assignment_job(db, assignment.id)
    checkpoint = json.dumps({
        'role': task.recipient, 'step': task.kind, 'assignment': assignment.model_dump(mode='json'),
        'assignment_revision': case.assignment_revision, 'operator_direction': case.operator_direction,
        'operator_direction_id': case.operator_direction_id,
        'quote': CATALOG[assignment.allowed_types[0]].model_dump(mode='json'), 'case_id': case.id,
        'farm_time': clock.farm_time.isoformat(), 'committed_tick': clock.tick, 'case_scope': case.asset_path,
        'case_observations': compact_evidence(evidence_window(db, case.id, 3)), 'job_id': job.id if job else None,
        'field_report': prior.model_dump(mode='json') if prior else None, 'remaining_ai_allowance': remaining,
    }, separators=(',', ':'))
    save_task(db, task.model_copy(update={'state': 'running', 'checkpoint': checkpoint, 'replay_version': clock.version,
                                          'deadline': task.deadline if task.inspection_resume_pending and task.deadline
                                          else now + timedelta(seconds=step_limits.root_seconds),
                                          'inspection_resume_pending': False}))
    publish_inspection(db, clock, case, assignment.id, 'reasoning', at=now)
    return InspectionRun(scope, checkpoint, deadline, step_limits, job, prior)


def block_step(db, clock, case, task, assignment_id, code, detail, *, required=None):
    limit_hold(db, clock, case, task, code, detail, required)
    task_outcome(db, task, 'blocked', code, f'{detail} Farm Manager review required.')
    block_dependents(db, assignment_id, task.kind, detail)
    if code not in ('superseded', 'interrupted', 'stopped'):
        case = escalate_manager_case(db, clock, case, task, assignment_id, detail)
    else:
        case = advance_manager_case(db, case, assignment_id, 'awaiting_work', 'investigating')
    publish_inspection(db, clock, case, assignment_id, 'reasoning')


def mark_waiting(db, task, job):
    save_task(db, task.model_copy(update={
        'state': 'waiting', 'wait_condition': f'Waiting for farm-time completion of {job.id}.',
    }))
    terminate_root(db, task.id, 'job_committed')


def account_interrupted_time(db, owner):
    # An unclean shutdown leaves no exact end timestamp. Bound the persisted
    # start-to-recovery interval by the original remaining reasoning allowance.
    elapsed = (datetime.now(UTC) - datetime.fromisoformat(owner['started_at'])).total_seconds()
    bound = json.loads(owner['controls'])['root_seconds']
    db.execute("UPDATE platform_roots SET controls = json_set(controls, '$.elapsed_reasoning_seconds', ?) WHERE id = ?",
               (min(bound, elapsed) if elapsed >= 0 else bound, owner['root_id']))


def pause_active(db, clock):
    row = db.execute("""
        SELECT p.id AS root_id, p.started_at, p.controls, t.record, s.assignment_id
        FROM platform_clock_hold h JOIN platform_roots p ON p.id = h.root_id
        JOIN case_tasks t ON t.id = p.task_id JOIN inspection_steps s ON s.task_id = t.id
        WHERE h.workspace_id = ? AND h.run_id = ? AND t.state = 'running' AND p.outcome IS NULL
    """, (WORKSPACE_ID, clock.run_id)).fetchone()
    if not row:
        return
    task = read_record(CaseTask, row)
    account_interrupted_time(db, row)
    job = assignment_job(db, row['assignment_id'])
    if task.kind == 'inspection_order' and job:
        mark_waiting(db, task, job)
    else:
        save_task(db, task.model_copy(update={
            'state': 'waiting', 'wait_condition': 'Replay paused. Resume the replay to continue this field step.',
            'inspection_resume_pending': True,
        }))
        terminate_root(db, task.id, 'paused')
    publish_inspection(db, clock, load_case(db, clock, task.case_id), row['assignment_id'], 'reasoning')


def resume_paused(db, clock):
    rows = db.execute("""
        SELECT t.record, s.assignment_id FROM case_tasks t JOIN inspection_steps s ON s.task_id = t.id
        WHERE t.state IN ('waiting', 'blocked') AND json_extract(t.record, '$.run_id') = ?
          AND json_extract(t.record, '$.inspection_resume_pending') IS 1
    """, (clock.run_id,)).fetchall()
    for row in rows:
        task = read_record(CaseTask, row)
        case = load_case(db, clock, task.case_id)
        if user_stopped(db, case.id):
            continue
        try:
            if task.kind == 'inspection_order':
                require_field_work(db, case, load_assignment(db, row['assignment_id']).allowed_types[0])
        except InspectionRefusal as exc:
            if exc.code == 'case_hold':
                continue
            block_step(db, clock, case, task, row['assignment_id'], exc.code, str(exc))
            continue
        save_task(db, task.model_copy(update={'state': 'ready', 'wait_condition': None}))
        publish_inspection(db, clock, case, row['assignment_id'], 'reasoning')


def settle_superseded(db, clock, case, *, root_id=None):
    owner = db.execute('''
        SELECT p.id AS root_id, p.started_at, p.controls, t.record, s.assignment_id
        FROM platform_clock_hold h JOIN platform_roots p ON p.id = h.root_id
        JOIN case_tasks t ON t.id = p.task_id JOIN inspection_steps s ON s.task_id = t.id
        WHERE h.workspace_id = ? AND h.run_id = ? AND t.case_id = ? AND t.state = 'running'
          AND p.outcome IS NULL AND (? IS NULL OR p.id = ?)
    ''', (WORKSPACE_ID, clock.run_id, case.id, root_id, root_id)).fetchone()
    if owner is None:
        return
    task = read_record(CaseTask, owner)
    detail = 'Case evidence changed during the inspection step. The previous snapshot was superseded.'
    account_interrupted_time(db, owner)
    job = assignment_job(db, owner['assignment_id'])
    if task.kind == 'inspection_order' and job:
        db.execute("UPDATE platform_roots SET controls = json_set(controls, '$.yield_reason', ?) WHERE id = ?",
                   (detail, owner['root_id']))
        mark_waiting(db, task, job)
        publish_inspection(db, clock, case, owner['assignment_id'], 'reasoning')
    else:
        block_step(db, clock, case, task, owner['assignment_id'], 'superseded', detail)


def settle(db, clock, run, trace, code, detail, report):
    scope = run.scope
    if settle_at_boundary(db, clock, scope):
        return
    try:
        case = require_active(db, scope)
    except DiagnosisHalt:
        if trace.output:
            db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ? AND outcome = 'paused'",
                       (trace.output, scope.root_id))
        if clock.run_id == scope.run_id and clock.context_epoch == scope.context_epoch:
            case = load_case(db, clock, scope.case_id)
            settle_superseded(db, clock, case, root_id=scope.root_id)
        return
    elapsed = max(0., min(run.limits.root_seconds, monotonic() - (run.deadline - run.limits.root_seconds)))
    db.execute('''UPDATE platform_roots SET partial_output = ?,
               controls = json_set(controls, '$.elapsed_reasoning_seconds', ?) WHERE id = ?''',
               (None if report else trace.output or None, elapsed, scope.root_id))
    task = step(db, scope.assignment_id, scope.kind)
    job = assignment_job(db, scope.assignment_id)
    if scope.kind == 'inspection_order' and job:
        # The durable, authorized mutation is the order result even if the
        # model's final acknowledgment is missing, late or malformed.
        if code == 'repeat_limit':
            db.execute("UPDATE platform_roots SET controls = json_set(controls, '$.yield_reason', ?) WHERE id = ?",
                       (detail, scope.root_id))
        mark_waiting(db, task, job)
    elif code != 'validated' or report is None:
        block_step(db, clock, case, task, scope.assignment_id, code, detail)
        return
    else:
        task_outcome(db, task, 'done', 'validated', detail, report)
        if scope.kind == 'inspection_interpretation':
            advance_step(db, task, scope.assignment_id, 'inspection_synthesis')
        elif scope.kind == 'inspection_synthesis':
            if job.quote.inspection_type == 'sensor_check':
                from .sensor_recovery import release_supported_hold

                release_supported_hold(db, clock, case, task.id)
            case = advance_manager_case(db, case, scope.assignment_id, 'investigating', 'decision_ready')
            material = {
                'current_difference', 'reference_difference', 'surface_deposit_like',
                'surface_shadow_like', 'surface_damage_like', 'thermal_pattern', 'thermal_readings',
                'inverter_test_readings',
            }
            focal_input = db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0] == 'mppt'
            if focal_input:
                material.update(('connector_seating', 'module_test_readings', 'iv_readings', 'insulation_readings'))
            affects_decision = ((focal_input or job.quote.inspection_type == 'sensor_check') and report.disposition == 'inconclusive') or (
                report.disposition == 'scoped_observation' and any(claim.kind in material for claim in report.claims)
            )
            if (case.stage == 'decision_ready' and affects_decision
                    and load_assignment(db, scope.assignment_id).origin == 'farm_manager'):
                from .manager_store import enqueue
                enqueue(db, clock, case, 'inspection_synthesis', report.evidence_id,
                        'Platform validated specific new field evidence that can change the next decision.', parent=task.id)
    publish_inspection(db, clock, case, scope.assignment_id, 'reasoning')


def recover_interrupted(db, clock):
    from .case_contracts import TaskOutcome
    from .replay_recovery import RESTART_DETAIL

    db.execute("""
        UPDATE case_holds AS h SET record = json_set(record, '$.stop_generation', lower(hex(randomblob(16))))
        WHERE EXISTS (SELECT 1 FROM operational_cases c
                      WHERE c.id = h.case_id AND c.workspace_id = ? AND c.run_id = ?)
          AND h.id = h.case_id || ':inspection-stop'
          AND json_extract(h.record, '$.released_at') IS NULL
          AND json_extract(h.record, '$.stop_generation') IS NULL
    """, (WORKSPACE_ID, clock.run_id))
    rows = db.execute('''
        SELECT t.record, s.assignment_id, p.id AS root_id, p.started_at, p.controls
        FROM inspection_steps s JOIN case_tasks t ON t.id = s.task_id
        LEFT JOIN platform_roots p ON p.task_id = t.id AND p.outcome IS NULL
        WHERE t.state = 'running' AND json_extract(t.record, '$.run_id') = ?
    ''', (clock.run_id,)).fetchall()
    for row in rows:
        task = read_record(CaseTask, row)
        if row['root_id'] is not None:
            account_interrupted_time(db, row)
        save_task(db, task.model_copy(update={
            'state': 'blocked', 'wait_condition': RESTART_DETAIL, 'inspection_resume_pending': True,
            'last_outcome': TaskOutcome(status='cancelled', code='interrupted', detail=RESTART_DETAIL,
                                        recorded_at=datetime.now(UTC)),
        }))
        terminate_root(db, task.id, 'interrupted')
        publish_inspection(db, clock, load_case(db, clock, task.case_id), row['assignment_id'], 'reasoning')
