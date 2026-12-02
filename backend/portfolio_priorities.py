"""Event-driven recommendations over current, committed Manager comparisons."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from .case_store import case_summary
from .inspection_jobs import (
    MAX_RESOURCE_RESERVATIONS, InspectionRefusal, restoration_contract, inspection_repeat, next_start_tick,
    load_assignment, physical_balances, replay_physical_cap, reservations,
)
from .inspection_jobs_catalog import CATALOG
from .inspection_jobs_contracts import InspectionJob
from .manager_contracts import INSPECTION_AUTHORIZATION_MINUTES, RESTORATION_AUTHORIZATION_MINUTES
from .manager_economics import RECONSIDER_MINUTES
from .manager_store import latest_decision, manager_stopped
from .portfolio_contracts import CasePriority, PriorityRecord, RankedOption
from .portfolio_reports import CASE_LIMIT, CLOSED_SQL
from .portfolio_schedule import RESOURCES, delayed_option, job_economics, reservation_basis
from .portfolio_store import (
    group_shares_sources, key, persist, prior_record, queue_explanation, require_portfolio, validate_command,
)
from .recovery_store import has_hold
from .seed import WORKSPACE_ID
from .solar_day import END_TICK

OPTION_LIMIT = 16


def open_cases(db, clock, *, limit):
    return db.execute(f"""
        SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ? AND stage NOT IN {CLOSED_SQL}
        ORDER BY onset_tick DESC, id LIMIT ?
    """, (WORKSPACE_ID, clock.run_id, limit)).fetchall()


def equipment_signals(db, case_id, through_tick):
    # Repeated readings of the same qualified state are one signal. A distinct
    # alarm or a newly qualified outage changes what the estimate can support.
    rows = db.execute("""
        SELECT e.rule, e.asset_id, json_extract(e.record, '$.summary'), max(e.tick) = :tick
        FROM case_evidence e
        WHERE e.case_id = :case AND e.tick <= :tick AND e.rule IN ('alarm', 'unexpected_zero')
          AND json_extract(e.record, '$.quality') = 'usable'
        GROUP BY e.rule, e.asset_id, json_extract(e.record, '$.summary')
        ORDER BY e.rule, e.asset_id, json_extract(e.record, '$.summary')
    """, {"case": case_id, "tick": through_tick})
    return tuple(map(tuple, rows))


def slot_validity(db, clock):
    # Record transitions at feasibility boundaries, not the passage of every
    # minute. A fixed busy slot can become reachable within a rolling grant.
    starts = {resource: next_start_tick(db, clock, resource) for resource in RESOURCES}
    return tuple(
        (starts[quote.resource] + quote.farm_minutes <= END_TICK,
         starts[quote.resource] - clock.tick + quote.farm_minutes <= (
             RESTORATION_AUTHORIZATION_MINUTES if action.startswith("cleaning_") else INSPECTION_AUTHORIZATION_MINUTES
         ))
        for action, quote in CATALOG.items()
    )


def material_signature(db, clock):
    # Committed changes in the qualification or disposition of evidence wake
    # the review. Routine samples in the same quality regime need no new run.
    rows = db.execute(f"""
        SELECT c.id, c.stage, json_extract(c.record, '$.evidence_quality') AS quality,
            d.id AS decision,
            julianday(json_extract(d.record, '$.estimate.forecast.valid_through')) <= julianday(:now) AS forecast_expired,
            julianday(json_extract(d.record, '$.estimate.issued_at_farm'), '+1 day') <= julianday(:now) AS estimate_expired,
            (SELECT group_concat(h.id || ':' || coalesce(json_extract(h.record, '$.released_at'), 'held'))
             FROM case_holds h WHERE h.case_id = c.id ORDER BY h.id) AS holds,
            (SELECT max(rowid) FROM recovery_contracts r WHERE r.case_id = c.id) AS contract,
            (SELECT max(v.rowid) FROM recovery_verdicts v JOIN recovery_contracts r ON r.id = v.contract_id
             WHERE r.case_id = c.id) AS verdict,
            (SELECT group_concat(t.id || ':' || t.state) FROM case_tasks t
             WHERE t.case_id = c.id AND t.state IN ('done','blocked','cancelled')
               AND t.kind IN ('diagnostic','recovery_interpretation','inspection_synthesis','inspection_order')) AS outcomes
        FROM operational_cases c LEFT JOIN manager_decisions d ON d.rowid = (
            SELECT max(rowid) FROM manager_decisions WHERE case_id = c.id
        )
        WHERE c.workspace_id = :workspace AND c.run_id = :run AND c.stage NOT IN {CLOSED_SQL}
        ORDER BY c.id
    """, {"workspace": WORKSPACE_ID, "run": clock.run_id, "now": clock.farm_time.isoformat()}).fetchall()
    resource_versions = db.execute("""
        SELECT resource, revision FROM inspection_calendar_versions WHERE workspace_id = ? AND run_id = ?
        ORDER BY resource
    """, (WORKSPACE_ID, clock.run_id))
    grants = db.execute("""
        SELECT a.id, json_extract(a.record, '$.expires_at_farm'),
               julianday(json_extract(a.record, '$.expires_at_farm')) <= julianday(?)
        FROM inspection_assignments a JOIN inspection_steps s ON s.assignment_id = a.id
        JOIN case_tasks t ON t.id = s.task_id
        WHERE a.workspace_id = ? AND a.run_id = ? AND t.kind = 'inspection_order:' || a.id
          AND t.state IN ('ready', 'running', 'waiting')
        ORDER BY a.id
    """, (clock.farm_time.isoformat(), WORKSPACE_ID, clock.run_id))
    case_signals = tuple((*tuple(row), equipment_signals(db, row["id"], clock.tick)) for row in rows)
    return case_signals, tuple(map(tuple, resource_versions)), tuple(map(tuple, grants)), clock.state, slot_validity(db, clock) if rows else ()


def material_fingerprint(material):
    return sha256(json.dumps(material).encode()).hexdigest()


def stale_priority(db, clock):
    previous = db.execute("SELECT * FROM portfolio_checkpoint WHERE run_id = ?", (clock.run_id,)).fetchone()
    return bool(previous and (
        clock.tick >= previous["next_review_tick"]
        or previous["material"] != material_fingerprint(material_signature(db, clock))
    ))


def options_for_case(db, clock, case, decision, slots, remaining, replay_remaining):
    if decision is None:
        return [], [RankedOption(case_id=case.id, asset_id=case.asset_id, option_id="awaiting-evidence",
                                 label="Await committed comparison", blocked_reason="Qualified estimate unavailable.")]
    estimate = decision.estimate
    estimate_tick = clock.tick - (clock.farm_time - estimate.issued_at_farm) // timedelta(minutes=1)
    new_signals = equipment_signals(db, case.id, clock.tick) != equipment_signals(db, case.id, estimate_tick)
    ready, blocked = [], []
    comparisons = {option.id: option for option in estimate.comparison.options}
    inputs = {action.id: action for action in estimate.action_inputs}
    for option in estimate.options:
        economics = comparisons.get(option.id)
        if economics is None:
            continue
        reason = None
        delay = None
        if option.action:
            quote = CATALOG.get(option.action)
            action = inputs[option.id]
            if not option.implemented or quote is None:
                reason = option.unavailable_reason or "Planning only. No authorized capability."
            elif case.stage != "decision_ready" or manager_stopped(db, case) or has_hold(db, case.id, "field_work"):
                reason = "Current case stage or hold prevents a new field objective."
            elif quote.cost_usd > min(remaining, replay_remaining):
                reason = "Insufficient remaining original physical allowance."
            elif estimate.issued_at_farm + timedelta(minutes=RECONSIDER_MINUTES) <= clock.farm_time:
                reason = "The comparison needs a fresh evidence-qualified review."
            elif new_signals:
                reason = "New equipment evidence requires an updated comparison."
            elif estimate.forecast and estimate.forecast.valid_through <= clock.farm_time:
                reason = "The published forecast used by the comparison has expired."
            if not reason:
                resource = quote.resource
                tick = next_start_tick(db, clock, resource)
                delay = tick - clock.tick
                authority_minutes = (RESTORATION_AUTHORIZATION_MINUTES if option.kind == "restoration"
                                     else INSPECTION_AUTHORIZATION_MINUTES)
                if delay + quote.farm_minutes > authority_minutes:
                    reason = "The slot cannot finish within original authorization limits."
                elif len(slots[resource]) >= MAX_RESOURCE_RESERVATIONS:
                    reason = "The shared resource queue is full."
                elif clock.state != "running" or tick + quote.farm_minutes > END_TICK:
                    reason = "The action cannot finish in the current replay work window."
                elif option.recovery_contract_id:
                    try:
                        restoration_contract(db, clock, case, option.recovery_contract_id, option.target_id, option.action)
                    except InspectionRefusal as exc:
                        reason = str(exc)
                elif option.kind == "inspection":
                    prior, basis = inspection_repeat(db, clock, case, option.action, option.target_id)
                    if prior and not basis:
                        reason = "A repeat requires changed conditions or specific operator authorization."
                if reason is None:
                    economics = delayed_option(estimate, action, clock.farm_time + timedelta(minutes=delay))
            delay = delay if delay is not None else option.resource_delay_minutes
        if economics.net_usd is None and reason is None:
            reason = "Economics incomplete: " + ", ".join(economics.missing_fields)
        item = RankedOption(
            case_id=case.id, asset_id=option.target_id or case.asset_id, estimate_id=estimate.id,
            estimate_issued_at_farm=estimate.issued_at_farm,
            option_id=option.id, label=option.label, economics=economics, delay_minutes=delay,
            benefit_hours=option.benefit_hours, blocked_reason=reason,
            comparison_horizon_hours=estimate.comparison.horizon_hours, comparison_version=estimate.comparison.version,
            assumptions=estimate.assumptions[-3:] if option.kind == "restoration" else (),
        )
        (blocked if reason else ready).append(item)
    return ready, blocked


def snapshot(db, clock, record_id, trigger, *, explanation=None):
    slot_rows = {resource: reservations(db, clock, resource) for resource in RESOURCES}
    _, replay_remaining, _ = physical_balances(db, clock)
    summaries, ranked, other = [], [], []
    for row in open_cases(db, clock, limit=CASE_LIMIT):
        case = case_summary(row)
        decision = latest_decision(db, case.id)
        remaining, _, incurred = physical_balances(db, clock, case)
        summaries.append(CasePriority(
            case_id=case.id, asset_id=case.asset_id, stage=case.stage, budget_id=case.budget_id,
            cap_usd=case.physical_cap_usd, incurred_usd=incurred, reserved_usd=case.physical_cap_usd - incurred - remaining,
            remaining_usd=remaining, next_trigger=decision.next_trigger.kind if decision else None,
            next_trigger_at_farm=decision.next_trigger.due_at_farm if decision else None,
            evidence_ids=(decision.id,) if decision else (),
        ))
        feasible, blocked = options_for_case(db, clock, case, decision, slot_rows, remaining, replay_remaining)
        ranked.extend(feasible)
        other.extend(blocked)
    rank_order = lambda item: (-item.economics.net_usd, item.option_id, item.case_id)
    count = db.execute(f"""
        SELECT count(*) FROM operational_cases WHERE workspace_id = ? AND run_id = ? AND stage NOT IN {CLOSED_SQL}
    """, (WORKSPACE_ID, clock.run_id)).fetchone()[0]

    queued = []
    for rows in slot_rows.values():
        for row in rows:
            job = InspectionJob.model_validate_json(row["record"])
            if job.status == "scheduled":
                assignment = load_assignment(db, job.assignment_id)
                expired = clock.farm_time >= assignment.expires_at_farm or job.due_at_farm > assignment.expires_at_farm
                reason = "The reserved slot exceeds its original authorization." if expired else None
                basis = reservation_basis(db, job)
                if basis:
                    estimate, action = basis
                    context = dict(estimate_id=estimate.id, estimate_issued_at_farm=estimate.issued_at_farm,
                                   comparison_horizon_hours=estimate.comparison.horizon_hours,
                                   comparison_version=estimate.comparison.version, benefit_hours=action.benefit_hours,
                                   assumptions=estimate.assumptions[-3:])
                else:
                    context = {}
                (other if reason else queued).append(RankedOption(
                    case_id=job.case_id, asset_id=job.target_id, option_id=job.id,
                    label=job.quote.label, economics=job_economics(clock, job, job.starts_at_farm, basis), **context,
                    delay_minutes=row["starts_tick"] - clock.tick, blocked_reason=reason,
                ))
    queued.sort(key=lambda item: (item.economics.net_usd is None,
                                  -(item.economics.net_usd or 0), item.delay_minutes, item.option_id))
    next_review = clock.tick + RECONSIDER_MINUTES
    if trigger == "operator":
        checkpoint = db.execute("SELECT next_review_tick FROM portfolio_checkpoint WHERE run_id = ?",
                                (clock.run_id,)).fetchone()
        if checkpoint:
            next_review = max(clock.tick, checkpoint[0])
    return PriorityRecord(
        id=record_id, run_id=clock.run_id, context_epoch=clock.context_epoch, trigger=trigger, actor_id="portfolio-calculator",
        farm_time=clock.farm_time, wall_time=datetime.now(UTC), explanation_task_id=explanation, case_count=count,
        next_review_at_farm=clock.farm_time + timedelta(minutes=next_review - clock.tick), cases=summaries,
        ranked_options=sorted(ranked, key=rank_order)[:OPTION_LIMIT], other_options=other[:OPTION_LIMIT],
        ranked_reservations=queued, original_replay_cap_usd=replay_physical_cap(db), remaining_replay_usd=replay_remaining,
        limitations=[
            "Individual options use the latest committed Manager evidence and the original simulated budgets.",
            "Alternative options compete for the same allowance and slots. Ranking grants no new work.",
            "Wait is the zero-value reference. Inspection buys information with zero production benefit credited.",
            "Forecast export value and physical recovery are estimates. Measured incremental export is reported separately.",
        ],
    )


def reconsider(db, clock):
    material = material_signature(db, clock)
    if not group_shares_sources(db, WORKSPACE_ID):
        return
    fingerprint = material_fingerprint(material)
    previous = db.execute("SELECT * FROM portfolio_checkpoint WHERE run_id = ?", (clock.run_id,)).fetchone()
    if not previous and not material[0]:
        return
    changed = not previous or previous["material"] != fingerprint
    if not changed and clock.tick < previous["next_review_tick"]:
        return
    if changed or material[0]:
        trigger = "material_evidence" if changed else "cadence"
        ordinal = db.execute("SELECT coalesce(max(rowid), 0) + 1 FROM portfolio_records").fetchone()[0]
        record_id = f"priority:auto:{ordinal}"
        persist(db, clock, WORKSPACE_ID, snapshot(db, clock, record_id, trigger))
    db.execute("""
        INSERT INTO portfolio_checkpoint VALUES (?, ?, ?)
        ON CONFLICT(run_id) DO UPDATE SET material = excluded.material, next_review_tick = excluded.next_review_tick
    """, (clock.run_id, fingerprint, clock.tick + RECONSIDER_MINUTES))


def explain_now(db, clock, scope, command):
    require_portfolio(db, scope)
    if command.run_id != clock.run_id:
        validate_command(clock, command)
    record_id = key("priority", scope.persona.id, command.command_id)
    payload = command.model_dump_json()
    if prior := prior_record(db, scope.workspace_id, clock, record_id, payload):
        return prior
    validate_command(clock, command)
    task = queue_explanation(db, clock, scope, record_id, "Explain the current farm priorities and next trigger.")
    return persist(db, clock, scope.workspace_id, snapshot(db, clock, record_id, "operator", explanation=task), payload)


def on_replay_commit(db, previous, current):
    from .portfolio_store import due_reports

    reconsider(db, current)
    due_reports(db, previous, current)
