import sqlite3
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from .case_contracts import CaseTask
from .case_store import case_summary, publish_case_event
from .inspection_jobs_catalog import CATALOG, INVERTER_UNITS, REPAIR_UNITS, RESTORATION_UNITS, SENSOR_RECALIBRATE, cleaning_options, options_for
from .inspection_jobs_contracts import (
    InspectionAssignment, InspectionCaseView, InspectionJob, InspectionOption, InspectionOrder, InspectionRepeatBasis, ResourceAvailability,
)
from .manager_contracts import INSPECTION_AUTHORIZATION_MINUTES
from .operations_facts import invalidated_by
from .platform_store import read_record
from .seed import WORKSPACE_ID
from .solar_day import END_TICK
from .storage import connect

FIELD_OPS = 'field_ops_manager'
WORKSPACE_PHYSICAL_CAP_USD = 2400
WORK_KINDS = ('inspection_order', 'inspection_interpretation', 'inspection_synthesis')
MAX_RESOURCE_RESERVATIONS = 8
RESERVATION_TABLE = '''
CREATE TABLE IF NOT EXISTS inspection_reservations (
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    resource TEXT NOT NULL,
    job_id TEXT PRIMARY KEY REFERENCES inspection_jobs(id)
);
'''
SCHEMA = '''
CREATE TABLE IF NOT EXISTS inspection_assignments (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    command_id TEXT NOT NULL,
    authorized_payload TEXT NOT NULL,
    record TEXT NOT NULL,
    UNIQUE(workspace_id, run_id, command_id)
);
CREATE TABLE IF NOT EXISTS inspection_assignment_commands (
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    origin TEXT NOT NULL CHECK(origin IN ('controlled_demo', 'farm_manager')),
    command_id TEXT NOT NULL,
    assignment_id TEXT NOT NULL UNIQUE REFERENCES inspection_assignments(id),
    PRIMARY KEY(workspace_id, run_id, origin, command_id)
);
INSERT INTO inspection_assignment_commands
SELECT a.workspace_id, a.run_id, coalesce(json_extract(a.record, '$.origin'), 'controlled_demo'), a.command_id, a.id
FROM inspection_assignments a WHERE NOT EXISTS (
    SELECT 1 FROM inspection_assignment_commands c WHERE c.assignment_id = a.id
);
CREATE TABLE IF NOT EXISTS inspection_steps (
    task_id TEXT PRIMARY KEY REFERENCES case_tasks(id),
    assignment_id TEXT NOT NULL REFERENCES inspection_assignments(id)
);
CREATE TABLE IF NOT EXISTS inspection_jobs (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    assignment_id TEXT NOT NULL UNIQUE REFERENCES inspection_assignments(id),
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    action_id TEXT NOT NULL,
    logical_action TEXT NOT NULL,
    intent TEXT NOT NULL,
    resource TEXT NOT NULL,
    starts_tick INTEGER NOT NULL,
    due_tick INTEGER NOT NULL,
    record TEXT NOT NULL,
    UNIQUE(workspace_id, run_id, action_id),
    UNIQUE(workspace_id, run_id, logical_action)
);
CREATE TABLE IF NOT EXISTS electrical_repair_effects (
    job_id TEXT PRIMARY KEY REFERENCES inspection_jobs(id),
    run_id TEXT NOT NULL,
    effective_tick INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sensor_recalibration_effects (
    job_id TEXT PRIMARY KEY REFERENCES inspection_jobs(id),
    run_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    effective_tick INTEGER NOT NULL,
    corrected INTEGER NOT NULL CHECK(corrected IN (0, 1))
);
CREATE TABLE IF NOT EXISTS cleaning_effects (
    job_id TEXT PRIMARY KEY REFERENCES inspection_jobs(id),
    run_id TEXT NOT NULL,
    effective_tick INTEGER NOT NULL,
    fraction REAL NOT NULL CHECK(fraction BETWEEN 0 AND 1)
);
CREATE TABLE IF NOT EXISTS inspection_calendar_versions (
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    resource TEXT NOT NULL,
    revision INTEGER NOT NULL,
    PRIMARY KEY(workspace_id, run_id, resource)
);
CREATE TABLE IF NOT EXISTS inspection_terminal_consumptions (
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    job_id TEXT NOT NULL REFERENCES inspection_jobs(id),
    event_id INTEGER NOT NULL UNIQUE REFERENCES farm_events(id),
    PRIMARY KEY (workspace_id, run_id, job_id)
);
''' + RESERVATION_TABLE


class InspectionRefusal(Exception):
    def __init__(self, code, detail, *, status=409, next_available=None):
        super().__init__(detail)
        self.code = code
        self.status = status
        self.next_available = next_available


def initialize(path):
    with connect(path) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("BEGIN IMMEDIATE")
            if any(row["name"] == "resource" and row["pk"] for row in db.execute(
                "PRAGMA table_info(inspection_reservations)"
            )):
                db.execute("ALTER TABLE inspection_reservations RENAME TO single_inspection_reservations")
                db.execute(RESERVATION_TABLE)
                db.execute("INSERT INTO inspection_reservations SELECT * FROM single_inspection_reservations")
                db.execute("DROP TABLE single_inspection_reservations")
            db.execute("""CREATE INDEX IF NOT EXISTS inspection_reservations_by_resource
                          ON inspection_reservations(workspace_id, run_id, resource)""")


def calendar_revision(db, clock, resource):
    row = db.execute("""SELECT revision FROM inspection_calendar_versions
                        WHERE workspace_id = ? AND run_id = ? AND resource = ?""",
                     (WORKSPACE_ID, clock.run_id, resource)).fetchone()
    return row[0] if row else 0


def change_calendar(db, run_id, resource):
    return db.execute("""
        INSERT INTO inspection_calendar_versions VALUES (?, ?, ?, 1)
        ON CONFLICT(workspace_id, run_id, resource) DO UPDATE SET revision = revision + 1 RETURNING revision
    """, (WORKSPACE_ID, run_id, resource)).fetchone()[0]


def reservations(db, clock, resource):
    return db.execute("""
        SELECT j.* FROM inspection_reservations r JOIN inspection_jobs j ON j.id = r.job_id
        WHERE r.workspace_id = ? AND r.run_id = ? AND r.resource = ?
        ORDER BY j.starts_tick, j.id
    """, (WORKSPACE_ID, clock.run_id, resource)).fetchall()


def next_start_tick(db, clock, resource):
    rows = reservations(db, clock, resource)
    return max(clock.tick, rows[-1]["due_tick"] if rows else clock.tick) + 1


def publish_inspection(db, clock, case, assignment_id, transition, *, job_id=None, at=None):
    return publish_case_event(db, 'case.inspection_changed', case, clock.farm_time, at or datetime.now(UTC),
                              inspection_transition=transition, inspection_job_id=job_id, inspection_assignment_id=assignment_id)


def load_case(db, clock, case_id):
    row = db.execute('''SELECT * FROM operational_cases WHERE id = ? AND workspace_id = ? AND run_id = ?''',
                     (case_id, WORKSPACE_ID, clock.run_id)).fetchone()
    if row is None:
        raise InspectionRefusal('not_found', 'Case is outside the current replay.', status=404)
    return case_summary(row)


def require_field_work(db, case, action=None, *, committed=False):
    from .case_holds import blocking_holds

    if case.stage in ('resolved', 'closed_unresolved'):
        raise InspectionRefusal('case_closed', 'The case is closed.')
    holds = blocking_holds(db, case.id, "field_work", committed=committed)
    if action == 'sensor_check' and case.category == 'reference':
        holds = [hold for hold in holds if hold.id != f'{case.id}:trusted-evidence']
    if holds:
        raise InspectionRefusal('case_hold', holds[0].reason)
    if case.operator_direction == 'wait':
        raise InspectionRefusal('case_hold', 'Operator Alice directed the case to wait.')


def validated(db, task_id):
    from .memory_context import reuse_task_memory

    row = db.execute('''
        SELECT 1 FROM case_tasks WHERE id = ? AND state = 'done'
        AND json_extract(record, '$.last_outcome.status') = 'validated_success'
    ''', (task_id,)).fetchone()
    return row is not None and reuse_task_memory(db, task_id)


def load_assignment(db, assignment_id):
    row = db.execute('SELECT record FROM inspection_assignments WHERE id = ?', (assignment_id,)).fetchone()
    if row is None:
        raise InspectionRefusal('assignment_missing', 'Inspection assignment is unavailable.', status=404)
    return read_record(InspectionAssignment, row)


def assignment_job(db, assignment_id):
    row = db.execute('SELECT record FROM inspection_jobs WHERE assignment_id = ?', (assignment_id,)).fetchone()
    return read_record(InspectionJob, row) if row else None


def action_row(db, clock, action_id):
    return db.execute('''SELECT * FROM inspection_jobs WHERE workspace_id = ? AND run_id = ? AND action_id = ?''',
                      (WORKSPACE_ID, clock.run_id, action_id)).fetchone()


def require_current_objective(db, assignment):
    if assignment.origin != 'farm_manager':
        return
    order = db.execute("""
        SELECT json_extract(t.record, '$.parent_id')
        FROM inspection_steps s JOIN case_tasks t ON t.id = s.task_id
        WHERE s.assignment_id = ? AND json_extract(t.record, '$.kind') = 'inspection_order'
    """, (assignment.id,)).fetchone()
    if order and invalidated_by(db, order[0]):
        raise InspectionRefusal('superseded', 'A corrected crew report superseded the Manager objective.')


def inspection_repeat(db, clock, case, action, target_id, authorized_repeat=None):
    row = db.execute("""
        SELECT record FROM inspection_jobs WHERE workspace_id = ? AND run_id = ? AND case_id = ?
          AND json_extract(record, '$.status') = 'completed' AND json_extract(record, '$.target_id') = ?
          AND json_extract(record, '$.quote.inspection_type') = ? ORDER BY rowid DESC LIMIT 1
    """, (WORKSPACE_ID, clock.run_id, case.id, target_id, action)).fetchone()
    if not row:
        return None, None
    prior = read_record(InspectionJob, row)
    if authorized_repeat == prior.assignment_id:
        return prior, InspectionRepeatBasis(kind='operator_authorization', prior_assignment_id=prior.assignment_id)
    from .inverter_replay import inverter_case

    if action == 'ground_visual' and target_id == case.asset_id and inverter_case(db, case):
        recurrence = db.execute("""
            SELECT 1 FROM case_evidence WHERE case_id = ? AND rule = 'alarm'
              AND json_extract(record, '$.summary') LIKE 'Trip recurred after simulated reset.%'
              AND julianday(json_extract(record, '$.farm_time')) > julianday(?)
            LIMIT 1
        """, (case.id, prior.completed_at_farm.isoformat())).fetchone()
        if recurrence:
            return prior, InspectionRepeatBasis(kind='recurrent_trip', prior_assignment_id=prior.assignment_id)
    return prior, changed_inspection_conditions(db, clock, prior)


def changed_inspection_conditions(db, clock, job):
    from .detector import number, usable
    from .inspection_job_evidence import topology
    from .platform_reads import inverter_ratings, references
    from .replay import site_for_replay
    from .replay_measurements import replay_samples
    from .seed import WEATHER_ID

    evidence = job.evidence
    if evidence is None:
        return None
    previous = next((item.value for item in evidence.conditions
                     if item.channel == 'Plane-of-array irradiance' and isinstance(item.value, (int, float))), None)
    if previous is None:
        return None
    sampled = evidence.capture.asset_ids[0] if evidence.capture else job.target_id
    lineage = {item['id'] for item in topology(db, sampled)}
    rating = next((item for item in inverter_ratings(db) if item.asset_id in lineage), None)
    if rating is None:
        return None
    site = site_for_replay(db)
    readings = {item.channel: item for item in replay_samples(db, site, clock, WEATHER_ID)}
    refs, _ = references(site, clock, readings)
    reference = refs.for_side(rating.side)
    current = number(reference) if reference else None
    if current is None or current < 350 or abs(current - previous) < max(100, previous * .20):
        return None
    if job.quote.inspection_type == 'string_current_clamp':
        status = next(item for item in replay_samples(db, site, clock, rating.asset_id) if item.channel == 'state')
        if not usable(status) or status.value != 'Operating':
            return None
    return InspectionRepeatBasis(kind='changed_irradiance', prior_assignment_id=job.assignment_id,
                                 previous_poa_w_m2=previous, current_poa_w_m2=current)


def get_available(db, clock, resource):
    rows = reservations(db, clock, resource)
    job = read_record(InspectionJob, rows[-1]) if rows else None
    return ResourceAvailability(resource=resource, next_available_at_farm=job.due_at_farm if job else clock.farm_time,
                                scheduled_job_id=job.id if job else None)


def physical_balances(db, clock, case=None, *, except_assignment=None):
    total, same_case, incurred = db.execute('''
        WITH costs AS (
            SELECT j.run_id, json_extract(c.record, '$.budget_id') AS budget_id,
                   CASE WHEN json_extract(j.record, '$.recovery_problem') IS NOT NULL
                        THEN max(0, json_extract(j.record, '$.quote.cost_usd') - json_extract(j.record, '$.charged_usd'))
                        WHEN j.run_id = :run THEN json_extract(j.record, '$.reserved_usd') ELSE 0 END AS reserved,
                   json_extract(j.record, '$.charged_usd') AS charged
            FROM inspection_jobs j JOIN operational_cases c ON c.id = j.case_id
            WHERE j.workspace_id = :workspace AND (j.run_id = :run OR json_extract(c.record, '$.budget_id') = :budget)
            UNION ALL
            SELECT a.run_id, json_extract(c.record, '$.budget_id'), json_extract(a.record, '$.cost_cap_usd'), 0
            FROM inspection_assignments a JOIN operational_cases c ON c.id = a.case_id
            JOIN inspection_steps s ON s.assignment_id = a.id JOIN case_tasks t ON t.id = s.task_id
            WHERE a.workspace_id = :workspace AND a.run_id = :run AND a.id IS NOT :excluded
              AND json_extract(a.record, '$.origin') = 'farm_manager'
              AND (t.state IN ('ready', 'running')
                   OR t.state IN ('waiting', 'blocked') AND json_extract(t.record, '$.inspection_resume_pending') IS 1)
              AND json_extract(t.record, '$.kind') = 'inspection_order'
              AND NOT EXISTS (SELECT 1 FROM inspection_jobs WHERE assignment_id = a.id)
        ) SELECT coalesce(sum(reserved + charged) FILTER (WHERE run_id = :run), 0),
                 coalesce(sum(reserved + charged) FILTER (WHERE budget_id = :budget), 0),
                 coalesce(sum(charged) FILTER (WHERE budget_id = :budget), 0) FROM costs
    ''', {'workspace': WORKSPACE_ID, 'run': clock.run_id, 'budget': case.budget_id if case else None, 'excluded': except_assignment}).fetchone()
    return (case.physical_cap_usd - same_case if case else None), replay_physical_cap(db) - total, incurred


def replay_physical_cap(db):
    return db.execute("""
        SELECT coalesce(json_extract(fixture, '$.physical_replay_cap_usd'), ?)
        FROM replay_config WHERE workspace_id = ?
    """, (WORKSPACE_PHYSICAL_CAP_USD, WORKSPACE_ID)).fetchone()[0]


def project(db, clock, case):
    from .sensor_recovery import sensor_choices

    def records(table, model):
        rows = db.execute(f'SELECT record FROM {table} WHERE case_id = ? AND run_id = ? ORDER BY rowid',
                          (case.id, clock.run_id))
        return [read_record(model, row) for row in rows]

    remaining_case, remaining_replay, incurred = physical_balances(db, clock, case)
    return InspectionCaseView(
        assignments=records('inspection_assignments', InspectionAssignment), jobs=records('inspection_jobs', InspectionJob),
        calendar=[get_available(db, clock, resource) for resource in ('drone', 'crew')],
        options=[InspectionOption(target_id=target, quote=CATALOG[action])
                 for action, target in dict.fromkeys((*options_for(db, case), *cleaning_options(db, case),
                                                     *((item.action, item.target_id) for item in sensor_choices(db, case))))],
        case_cap_usd=case.physical_cap_usd, replay_cap_usd=replay_physical_cap(db),
        incurred_case_usd=incurred, reserved_case_usd=case.physical_cap_usd - remaining_case - incurred,
        remaining_case_usd=remaining_case, remaining_replay_usd=remaining_replay,
    )


def command_assignment(db, clock, case, origin, command_id, payload, actor):
    prior = db.execute('''
        SELECT a.case_id, a.authorized_payload, a.record FROM inspection_assignment_commands c
        JOIN inspection_assignments a ON a.id = c.assignment_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND c.origin = ? AND c.command_id = ?
    ''', (WORKSPACE_ID, clock.run_id, origin, command_id)).fetchone()
    if prior is None:
        return None
    assignment = read_record(InspectionAssignment, prior)
    if prior['case_id'] == case.id and prior['authorized_payload'] == payload and assignment.authorized_by == actor:
        return assignment
    raise InspectionRefusal('assignment_conflict', 'This command ID was used for a different assignment.')


def create_demo_assignment(db, clock, case_id, actor, request):
    case = load_case(db, clock, case_id)
    if request.run_id != clock.run_id:
        raise InspectionRefusal('stale_replay', 'Refresh the current replay.')
    payload = request.model_dump_json(exclude=None if request.queue_if_busy else {"queue_if_busy"})
    if prior := command_assignment(db, clock, case, 'controlled_demo', request.command_id, payload, actor):
        return prior
    if request.replay_version != clock.version or request.case_revision != case.revision:
        raise InspectionRefusal('stale_revision', 'Refresh the replay and case revision.')
    if clock.state != 'running':
        raise InspectionRefusal('replay_not_running', 'Run the replay to queue a demo assignment.')
    require_field_work(db, case, request.inspection_type)
    if request.inspection_type in RESTORATION_UNITS:
        raise InspectionRefusal('recovery_contract_required', 'Restoration requires a validated Manager objective and recovery contract.')
    predecessor = f'{case.id}:diagnostic'
    if not validated(db, predecessor):
        raise InspectionRefusal('prerequisite', 'A validated Platform diagnostic is required for this demo assignment.')
    if (request.inspection_type, request.target_id) not in set(options_for(db, case)):
        raise InspectionRefusal('out_of_scope', 'The requested target is outside this case or is the wrong target unit.', status=403)
    quote = CATALOG[request.inspection_type]
    if clock.tick + 1 + quote.farm_minutes > END_TICK:
        raise InspectionRefusal('replay_ending', 'This unit cannot complete within the current replay.')
    # A controlled grant covers exactly one explicitly quoted unit. An expanded
    # survey or test plan must enumerate each separate target and unit.
    assignment = InspectionAssignment(
        id=f'asg_{uuid4().hex}', authorized_by=actor, case_id=case.id, run_id=clock.run_id,
        context_epoch=clock.context_epoch, target_ids=(request.target_id,), allowed_types=(request.inspection_type,),
        quantity_cap=1, cost_cap_usd=quote.cost_usd, queue_if_busy=request.queue_if_busy, expires_at_farm=clock.farm_time + timedelta(minutes=request.expires_in_farm_minutes),
        objective=f'Submit one {quote.label.lower()} for {request.target_id}, then interpret the scoped evidence and hand it to Platform.',
    )
    return persist_assignment(db, clock, case, request.command_id, payload, assignment, predecessor)


def authorize_manager_inspection(db, clock, case, decision_task, option, grant):
    if (decision_task.recipient != 'farm_manager' or decision_task.case_id != case.id
            or not validated(db, decision_task.id)):
        raise InspectionRefusal('superseded', 'The objective needs the current validated Manager decision.')
    payload = grant.model_dump_json()
    if prior := command_assignment(db, clock, case, 'farm_manager', decision_task.id, payload, 'farm_manager'):
        return prior
    if grant.case_revision != case.revision:
        raise InspectionRefusal('superseded', 'The objective needs the current validated Manager decision.')
    if clock.state != 'running':
        raise InspectionRefusal('replay_not_running', 'The replay must be running to authorize field work.')
    require_field_work(db, case, option.action)
    restorative = option.action in RESTORATION_UNITS
    allowed = restorative_options(db, case) if restorative else options_for(db, case)
    if (not option.implemented or (option.action, grant.target_id) not in set(allowed)
            or grant.target_id != option.target_id):
        raise InspectionRefusal('out_of_scope', 'The field objective requires an exact catalog unit.')
    contract = restoration_contract(db, clock, case, grant.recovery_contract_id, grant.target_id, option.action) if restorative else None
    if not restorative and (grant.recovery_contract_id is not None or grant.expires_in_farm_minutes > INSPECTION_AUTHORIZATION_MINUTES):
        raise InspectionRefusal('out_of_scope', 'The inspection requires an exact catalog evidence objective.')
    quote = CATALOG[option.action]
    if grant.quantity != 1 or quote.version != grant.quote_version or quote.cost_usd != grant.cost_cap_usd:
        raise InspectionRefusal('quote_invalid', 'The objective must match the exact catalog unit and price.')
    previous, repeat_basis = inspection_repeat(db, clock, case, option.action, grant.target_id,
                                              decision_task.manager_repeat_assignment_id)
    if previous and (restorative or not repeat_basis):
        raise InspectionRefusal('repeat_without_new_basis',
                                'Repeating this completed inspection requires changed operating evidence or explicit operator authorization.')
    if min(physical_balances(db, clock, case)[:2]) < quote.cost_usd:
        raise InspectionRefusal('physical_budget', 'The simulated physical allowance would be exceeded.')
    if len(reservations(db, clock, quote.resource)) >= MAX_RESOURCE_RESERVATIONS:
        raise InspectionRefusal('resource_busy', 'The resource queue is full.')
    delay = next_start_tick(db, clock, quote.resource) - clock.tick
    pending_order = db.execute('''
        SELECT 1 FROM inspection_steps s JOIN case_tasks t ON t.id = s.task_id
        JOIN inspection_assignments a ON a.id = s.assignment_id
        WHERE a.run_id = ? AND (t.state IN ('ready', 'running')
             OR t.state = 'waiting' AND json_extract(t.record, '$.inspection_resume_pending') IS 1)
          AND json_extract(t.record, '$.kind') = 'inspection_order'
          AND json_extract(a.record, '$.allowed_types[0]') IN ({})
        LIMIT 1
    '''.format(','.join('?' for item in CATALOG.values() if item.resource == quote.resource)),
        (clock.run_id, *(item.inspection_type for item in CATALOG.values() if item.resource == quote.resource)),
    ).fetchone()
    if pending_order:
        raise InspectionRefusal('resource_busy', 'A field objective is already waiting to book this resource.')
    if grant.expires_in_farm_minutes < delay + quote.farm_minutes:
        raise InspectionRefusal('assignment_expired', 'This unit cannot complete within the authorized expiry.')
    if clock.tick + delay + quote.farm_minutes > END_TICK:
        raise InspectionRefusal('replay_ending', 'This unit cannot complete within the current replay.')
    assignment = InspectionAssignment(
        id=f'asg_{uuid4().hex}', queue_if_busy=True, origin='farm_manager', authorized_by='farm_manager', case_id=case.id, run_id=clock.run_id,
        context_epoch=clock.context_epoch, target_ids=(grant.target_id,), allowed_types=(quote.inspection_type,),
        quantity_cap=grant.quantity, cost_cap_usd=grant.cost_cap_usd, case_revision=case.revision + 1,
        replay_version=clock.version, quote_version=quote.version,
        expires_at_farm=clock.farm_time + timedelta(minutes=grant.expires_in_farm_minutes),
        objective=f'Submit one {quote.label.lower()} for {grant.target_id}.',
        evidence_condition=option.evidence_condition,
        completion_condition=('Complete the simulated service, then let code collect verification.'
                              if restorative else 'Commit the scoped evidence, validate Field Ops interpretation, and hand it to Platform.'),
        repeat_basis=repeat_basis,
        recovery_contract_id=contract.id if contract else None,
        recovery_contract_version=contract.version if contract else None,
    )
    return persist_assignment(db, clock, case, decision_task.id, payload, assignment, decision_task.id)


def restorative_options(db, case):
    from .inverter_replay import service_choices
    from .sensor_recovery import sensor_choices
    from .string_fault_replay import repair_choices

    yield from ((choice.action, choice.target_id) for choice in service_choices(db, case))
    yield from cleaning_options(db, case)
    yield from ((choice.action, choice.target_id) for choice in repair_choices(db, case))
    yield from ((choice.action, choice.target_id) for choice in sensor_choices(db, case))


def restoration_contract(db, clock, case, contract_id, target, action, *, committed=False):
    if action == SENSOR_RECALIBRATE:
        from .recovery_store import RecoveryConflict, authorize_restoration
        from .sensor_recovery import original_check, sensor_choices

        try:
            if not contract_id:
                raise RecoveryConflict('Recalibration requires a preregistered channel agreement contract.')
            contract = authorize_restoration(db, clock, clock.run_id, contract_id, target, action=action, committed=committed)
            if (contract.case_id != case.id or not validated(db, contract.registration_task_id)
                    or contract.draft.service_target not in sensor_choices(db, case) or not original_check(db, contract)):
                raise RecoveryConflict('The authorized channel requires its validated independent field check.')
            return contract
        except RecoveryConflict as exc:
            raise InspectionRefusal('recovery_contract_required', str(exc)) from exc
    if action not in REPAIR_UNITS:
        return cleaning_contract(db, clock, case, contract_id, target, committed=committed)
    from .recovery_store import RecoveryConflict, authorize_restoration
    from .inverter_replay import inverter_case, service_choices
    from .string_fault_replay import repair_choices

    if action in INVERTER_UNITS and not inverter_case(db, case):
        cleaning_contract(db, clock, case, contract_id, target, committed=committed)
        raise InspectionRefusal('restoration_unavailable', 'Restorative execution is unavailable for this action.')
    choices = service_choices if action in INVERTER_UNITS else repair_choices
    try:
        if not contract_id:
            raise RecoveryConflict('Electrical work requires an exact preregistered repair target.')
        contract = authorize_restoration(db, clock, clock.run_id, contract_id, target, action=action, committed=committed)
        if (contract.case_id != case.id or not contract.registration_task_id
                or not validated(db, contract.registration_task_id)
                or contract.draft.service_target not in tuple(choices(db, case))):
            raise RecoveryConflict('The current scoped field findings do not support that repair.')
        return contract
    except RecoveryConflict as exc:
        raise InspectionRefusal('recovery_contract_required', str(exc)) from exc


def cleaning_contract(db, clock, case, contract_id, target, *, committed=False):
    from .recovery_store import RecoveryConflict, authorize_restoration

    if not contract_id:
        raise InspectionRefusal('recovery_contract_required', 'Cleaning requires a validated preregistered recovery contract.')
    try:
        contract = authorize_restoration(db, clock, clock.run_id, contract_id, target, committed=committed)
        if (contract.case_id != case.id or contract.draft.measurement not in ('ac_pi', 'dc_pi')
                or (contract.registration_task_id and not validated(db, contract.registration_task_id))):
            raise RecoveryConflict('Cleaning needs verified preregistration for this case and exact electrical footprint.')
        return contract
    except RecoveryConflict as exc:
        raise InspectionRefusal('recovery_contract_required', str(exc)) from exc


def persist_assignment(db, clock, case, command_id, payload, assignment, predecessor):
    # The legacy row's unique key is now generated internally. User and
    # Manager command IDs live only in their trusted origin namespaces.
    db.execute('INSERT INTO inspection_assignments VALUES (?, ?, ?, ?, ?, ?, ?)',
               (assignment.id, WORKSPACE_ID, clock.run_id, case.id, assignment.id, payload, assignment.model_dump_json()))
    db.execute('INSERT INTO inspection_assignment_commands VALUES (?, ?, ?, ?, ?)',
               (WORKSPACE_ID, clock.run_id, assignment.origin, command_id, assignment.id))
    now = datetime.now(UTC)
    parent = predecessor
    steps = (
        ('inspection_order', FIELD_OPS, 'ready', assignment.objective),
        ('inspection_interpretation', FIELD_OPS, 'waiting', 'Interpret the committed scope, evidence quality and observations.'),
        ('inspection_synthesis', 'platform_engineer', 'waiting', 'Assess the fresh field evidence alongside the committed case context.'),
    )
    for kind, recipient, state, brief in steps[:1] if assignment.recovery_contract_id else steps:
        task = CaseTask(
            id=f'{assignment.id}:{kind}', case_id=case.id, run_id=clock.run_id, replay_version=clock.version,
            causation_id=assignment.id, recipient=recipient, kind=kind, state=state, brief=brief,
            parent_id=parent, dependency_ids=[parent], result_contract=f'{kind}-v1',
            wait_condition='Waiting for a validated prerequisite.' if state == 'waiting' else None, created_at=now,
        )
        db.execute('INSERT INTO case_tasks VALUES (?, ?, ?, ?, ?)',
                   (task.id, case.id, f'{kind}:{assignment.id}', state, task.model_dump_json()))
        db.execute('INSERT INTO inspection_steps VALUES (?, ?)', (task.id, assignment.id))
        parent = task.id
    publish_inspection(db, clock, case, assignment.id, 'assigned', at=now)
    return assignment


def reserve_job(db, clock, case, assignment, order):
    if (order.assignment_id != assignment.id or order.assignment_version != assignment.version
            or assignment.run_id != clock.run_id or assignment.context_epoch != clock.context_epoch):
        raise InspectionRefusal('out_of_scope', 'The active task does not own that assignment.', status=403)
    payload = order.model_dump_json()
    existing = action_row(db, clock, order.action_id)
    if existing:
        if InspectionOrder.model_validate_json(existing['intent']) == order:
            return read_record(InspectionJob, existing)
        raise InspectionRefusal('action_conflict', 'This action ID was used for a different intent.')
    if assignment_job(db, assignment.id):
        raise InspectionRefusal('logical_action_conflict', 'This assignment already ordered its authorized unit.')
    require_field_work(db, case, order.inspection_type)
    require_current_objective(db, assignment)
    # The grant records its original control version. The execution fence
    # validates the live control version, and Reset changes the run and epoch.
    if assignment.origin == 'farm_manager' and assignment.case_revision != case.revision:
        raise InspectionRefusal('superseded', 'The case changed before the authorized inspection was booked.')
    if clock.state != 'running':
        raise InspectionRefusal('replay_not_running', 'The replay must be running to reserve work.')
    if order.inspection_type not in assignment.allowed_types or order.target_id not in assignment.target_ids:
        raise InspectionRefusal('out_of_scope', 'The requested unit is outside this assignment.', status=403)
    restorative = order.inspection_type in RESTORATION_UNITS
    units = restorative_options(db, case) if restorative else options_for(db, case)
    if (order.inspection_type, order.target_id) not in set(units):
        raise InspectionRefusal('out_of_scope', 'The requested unit does not match the topology.', status=403)
    if restorative:
        contract = restoration_contract(db, clock, case, assignment.recovery_contract_id, order.target_id, order.inspection_type)
        if contract.version != assignment.recovery_contract_version:
            raise InspectionRefusal('recovery_contract_required', 'The granted recovery contract version changed.')
    quote = CATALOG[order.inspection_type]
    if (quote.version != order.quote_version or assignment.quote_version not in (None, quote.version)
            or order.quantity > assignment.quantity_cap or quote.cost_usd > assignment.cost_cap_usd):
        raise InspectionRefusal('quote_invalid', 'The quoted unit exceeds the authorized allowance.')
    starts = next_start_tick(db, clock, quote.resource) if assignment.queue_if_busy else clock.tick + 1
    due = starts + quote.farm_minutes
    goal_time = clock.farm_time + timedelta(minutes=due - clock.tick)
    if goal_time > assignment.expires_at_farm:
        raise InspectionRefusal('assignment_expired', 'The assignment expires before this unit could complete.')
    if due > END_TICK:
        raise InspectionRefusal('replay_ending', 'This unit cannot complete within the current replay.')
    calendar = get_available(db, clock, quote.resource)
    if calendar.scheduled_job_id and (
        not assignment.queue_if_busy or len(reservations(db, clock, quote.resource)) >= MAX_RESOURCE_RESERVATIONS
    ):
        raise InspectionRefusal('resource_busy', f'The shared {quote.resource} is reserved until {calendar.next_available_at_farm.isoformat()}.',
                                next_available=calendar.next_available_at_farm)
    if min(physical_balances(db, clock, case, except_assignment=assignment.id)[:2]) < quote.cost_usd:
        raise InspectionRefusal('physical_budget', 'The simulated physical allowance would be exceeded.')
    job = InspectionJob(
        id=f'job_{uuid4().hex}', case_id=case.id, run_id=clock.run_id, assignment_id=assignment.id,
        action_id=order.action_id, target_id=order.target_id, quote=quote, reserved_usd=quote.cost_usd,
        starts_at_farm=clock.farm_time + timedelta(minutes=starts - clock.tick), due_at_farm=goal_time,
        recovery_contract_id=assignment.recovery_contract_id, recovery_contract_version=assignment.recovery_contract_version,
        quantity=order.quantity, assignment_version=order.assignment_version,
        case_revision=case.revision, replay_version=clock.version,
    )
    logical_action = f'{assignment.id}:{order.inspection_type}:{order.target_id}'
    db.execute('INSERT INTO inspection_jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (
        job.id, WORKSPACE_ID, clock.run_id, assignment.id, case.id, job.action_id, logical_action, payload,
        quote.resource, starts, due, job.model_dump_json(),
    ))
    try:
        db.execute('INSERT INTO inspection_reservations VALUES (?, ?, ?, ?)',
                   (WORKSPACE_ID, clock.run_id, quote.resource, job.id))
    except sqlite3.IntegrityError:
        raise InspectionRefusal(
            'notification_registration_failed',
            'The job could not register for its completion event. Review the field schedule before retrying.',
        ) from None
    change_calendar(db, clock.run_id, quote.resource)
    publish_inspection(db, clock, case, assignment.id, 'scheduled', job_id=job.id)
    return job
