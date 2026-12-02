"""Reorder reservations without issuing, renewing or changing an assignment."""

from datetime import UTC, datetime, timedelta

from .inspection_jobs import (
    calendar_revision, change_calendar, restoration_contract, load_assignment, load_case,
    next_start_tick, publish_inspection, require_field_work, reservations,
)
from .inspection_jobs_catalog import RESTORATION_UNITS
from .inspection_jobs_contracts import InspectionJob
from .manager_contracts import ManagerDecision
from .manager_economics import Action, OptionEstimate, SERVICE_HOURS, compare
from .operations_store import ChatError
from .portfolio_contracts import ReservationChange, ReservationSlot, ResourceCalendar, ScheduleRecord
from .portfolio_store import key, persist, prior_record, require_portfolio, validate_command
from .solar_day import END_TICK

RESOURCES = ("crew", "drone")


def calendar(db, clock, resource):
    rows = reservations(db, clock, resource)
    return ResourceCalendar(
        resource=resource, revision=calendar_revision(db, clock, resource),
        next_available_at_farm=clock.farm_time + timedelta(minutes=next_start_tick(db, clock, resource) - clock.tick),
        truncated=False,
        reservations=[
            ReservationSlot(job_id=job.id, case_id=job.case_id, asset_id=job.target_id,
                            action=job.quote.inspection_type, status=job.status, reserved_usd=job.reserved_usd,
                            starts_at_farm=job.starts_at_farm, due_at_farm=job.due_at_farm)
            for row in rows if (job := InspectionJob.model_validate_json(row["record"]))
        ],
    )


def delayed_option(estimate, action, starts_at):
    delay = max(0, (starts_at - estimate.issued_at_farm).total_seconds() / 3600)
    action = action.model_copy(update={"delay_hours": delay})
    original = estimate.comparison
    return compare(
        profile=estimate.repeating_profile, actions=[action], horizon_hours=original.horizon_hours,
        price_usd_per_kwh=estimate.export_value_usd_per_kwh, incurred_usd=original.incurred_usd,
        rain=estimate.modeled_rain, action_profiles=estimate.action_profiles,
    ).options[-1]


def reservation_basis(db, job):
    row = db.execute("""
        SELECT record FROM manager_decisions WHERE case_id = ?
          AND json_extract(record, '$.assignment_id') = ?
        ORDER BY rowid LIMIT 1
    """, (job.case_id, job.assignment_id)).fetchone()
    if row:
        decision = ManagerDecision.model_validate_json(row["record"])
        chosen = decision.chosen
        if (chosen.action == job.quote.inspection_type and chosen.target_id == job.target_id
                and chosen.quote_version == job.quote.version and chosen.quote_usd == job.quote.cost_usd):
            action = next((item for item in decision.estimate.action_inputs if item.id == decision.option_id), None)
            if action:
                return decision.estimate, action
    return None


def job_economics(clock, job, starts_at, basis):
    if basis:
        return delayed_option(*basis, starts_at)
    quote = job.quote
    if quote.inspection_type in RESTORATION_UNITS:
        return OptionEstimate(id=f"{quote.inspection_type}:{job.target_id}", future_cost_usd=quote.cost_usd,
                              missing_fields=("originating_authorization_estimate",))
    action = Action(
        id=f"{quote.inspection_type}:{job.target_id}", kind="inspection", benefit_hours=0,
        work_hours=quote.farm_minutes / 60, downtime_hours=quote.farm_minutes / 60 if quote.isolation else 0,
        delay_hours=max(0, (starts_at - clock.farm_time).total_seconds() / 3600),
        intervention_usd=quote.cost_usd, setup_usd=0, travel_usd=0,
        missing_inputs=("qualified_isolation_estimate",) if quote.isolation else (),
    )
    return compare(profile=[], actions=[action], horizon_hours=SERVICE_HOURS,
                   price_usd_per_kwh=None, incurred_usd=0).options[-1]


def validate_slot(db, clock, job, end_at, end_tick):
    case = load_case(db, clock, job.case_id)
    require_field_work(db, case)
    assignment = load_assignment(db, job.assignment_id)
    if (assignment.run_id != clock.run_id or assignment.context_epoch != clock.context_epoch
            or assignment.case_id != case.id or job.assignment_version != assignment.version
            or job.target_id not in assignment.target_ids or job.quote.inspection_type not in assignment.allowed_types
            or assignment.quote_version not in (None, job.quote.version) or job.quantity > assignment.quantity_cap
            or job.reserved_usd != job.quote.cost_usd or job.reserved_usd > assignment.cost_cap_usd):
        raise ChatError(409, "The reservation no longer matches its original authorization.")
    if end_at > assignment.expires_at_farm:
        raise ChatError(409, f"The original authorization for {job.id} expires before the proposed completion.")
    if end_tick > END_TICK:
        raise ChatError(409, f"The proposed completion of {job.id} falls outside the replay.")
    if job.recovery_contract_id:
        contract = restoration_contract(db, clock, case, job.recovery_contract_id, job.target_id, job.quote.inspection_type)
        if (contract.id != assignment.recovery_contract_id
                or contract.version != job.recovery_contract_version
                or contract.version != assignment.recovery_contract_version):
            raise ChatError(409, "The original recovery contract is no longer current.")


def reprioritize(db, clock, scope, command):
    require_portfolio(db, scope)
    if scope.persona.role != "operator" or not scope.allows(scope.workspace_id, "field-resources"):
        raise ChatError(403, "The demo operator controls the field schedule.")
    if command.run_id != clock.run_id:
        validate_command(clock, command)
    record_id = key("schedule", scope.persona.id, command.command_id)
    payload = command.model_dump_json()
    if prior := prior_record(db, scope.workspace_id, clock, record_id, payload):
        return prior
    validate_command(clock, command)
    if clock.state != "running":
        raise ChatError(409, "Resume the replay before changing the schedule.")
    if calendar_revision(db, clock, command.resource) != command.expected_revision:
        raise ChatError(409, "The resource calendar changed. Review the current reservations.")

    attending_until = clock.tick
    unstarted = []
    for row in reservations(db, clock, command.resource):
        job = InspectionJob.model_validate_json(row["record"])
        if job.status == "attending":
            attending_until = max(attending_until, row["due_tick"])
        elif job.status == "scheduled" and row["starts_tick"] > clock.tick:
            unstarted.append(job)
        else:
            raise ChatError(409, "The resource calendar contains a reservation requiring review.")
    chosen = next((job for job in unstarted if job.id == command.first_job_id), None)
    if chosen is None:
        raise ChatError(409, "Select a current unstarted reservation for this resource.")
    if chosen == unstarted[0]:
        raise ChatError(409, "The reservation is already first among unstarted jobs.")

    changes = []
    tick = attending_until + 1
    updates = []
    rescheduled = []
    for job in (chosen, *(job for job in unstarted if job.id != chosen.id)):
        due_tick = tick + job.quote.farm_minutes
        start = clock.farm_time + timedelta(minutes=tick - clock.tick)
        end = clock.farm_time + timedelta(minutes=due_tick - clock.tick)
        validate_slot(db, clock, job, end, due_tick)
        if start != job.starts_at_farm:
            revised = job.model_copy(update={"starts_at_farm": start, "due_at_farm": end})
            updates.append((tick, due_tick, revised.model_dump_json(), job.id))
            rescheduled.append(job)
            basis = reservation_basis(db, job)
            changes.append(ReservationChange(
                job_id=job.id, case_id=job.case_id, old_start_farm=job.starts_at_farm, old_due_farm=job.due_at_farm,
                start_farm=start, due_farm=end, estimate_id=basis[0].id if basis else None,
                before_economics=job_economics(clock, job, job.starts_at_farm, basis),
                after_economics=job_economics(clock, job, start, basis),
            ))
        tick = due_tick + 1

    db.executemany("UPDATE inspection_jobs SET starts_tick = ?, due_tick = ?, record = ? WHERE id = ?", updates)
    revision = change_calendar(db, clock.run_id, command.resource)
    now = datetime.now(UTC)
    for job in rescheduled:
        publish_inspection(db, clock, load_case(db, clock, job.case_id), job.assignment_id, "rescheduled",
                           job_id=job.id, at=now)
    return persist(db, clock, scope.workspace_id, ScheduleRecord(
        id=record_id, run_id=clock.run_id, context_epoch=clock.context_epoch, resource=command.resource,
        revision=revision, actor_id=scope.persona.id, farm_time=clock.farm_time, wall_time=now,
        changes=changes,
    ), payload)
