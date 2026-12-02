"""Shared Stop and safe continuation for the canonical case task ledger."""

from datetime import UTC, datetime
from uuid import uuid4

from .case_contracts import CaseHold, CaseTask, TaskOutcome
from .case_holds import active_holds, apply_hold, release_hold
from .case_steering import SteeringRefusal, active_roots, apply_instructions, audit, pending_rows
from .platform_config import DiagnosisHalt
from .platform_ledger import balances, check_start, record_elapsed, remaining_attempt_limits
from .seed import WORKSPACE_ID


def close_chat_root(db, clock, task_id, code, detail, actor=None):
    from .operations_tasks import SELECT_TURN, finish

    row = db.execute(SELECT_TURN + " AND c.task_id = ?", (task_id,)).fetchone()
    if row:
        finish(db, clock, row, code, detail, actor=actor)


def suspend_task(db, task, state, code, detail):
    from .platform_store import save_task, terminate_root

    record_elapsed(db, task.id)
    outcome = TaskOutcome(status="cancelled", code=code, detail=detail, recorded_at=datetime.now(UTC))
    save_task(db, task.model_copy(update={"state": state, "last_outcome": outcome, "wait_condition": detail}))
    terminate_root(db, task.id, code)


def retire_unbooked_orders(db, clock, case):
    from .inspection_job_lifecycle import block_dependents
    from .inspection_jobs import load_assignment, publish_inspection, validated
    from .manager_store import enqueue
    from .platform_store import read_record
    from .recovery_store import update_case

    rows = db.execute("""
        SELECT s.assignment_id, t.record FROM inspection_steps s JOIN case_tasks t ON t.id = s.task_id
        WHERE t.case_id = ? AND t.kind GLOB 'inspection_order:*'
          AND (t.state IN ('ready', 'running', 'waiting') OR (
              t.state = 'cancelled' AND json_extract(t.record, '$.last_outcome.code') = 'stopped'
              AND EXISTS (SELECT 1 FROM case_task_suspensions stopped WHERE stopped.task_id = t.id)
          )) AND NOT EXISTS (SELECT 1 FROM inspection_jobs j WHERE j.assignment_id = s.assignment_id)
    """, (case.id,)).fetchall()
    manager_order = False
    detail = "The unbooked field assignment belongs to a previous human direction."
    for row in rows:
        task = read_record(CaseTask, row)
        assignment = load_assignment(db, row["assignment_id"])
        suspend_task(db, task, "cancelled", "superseded", detail)
        block_dependents(db, assignment.id, task.kind, detail)
        publish_inspection(db, clock, case, assignment.id, "cancelled")
        manager_order |= assignment.origin == "farm_manager"
    if manager_order and case.stage == "awaiting_work" and validated(db, f"{case.id}:diagnostic"):
        case = update_case(db, case, "decision_ready", case.milestones)
        enqueue(db, clock, case, "operator_request", f"{case.id}:assignment:{case.assignment_revision}",
                "Reassess the unbooked field objective using the current human direction and committed evidence.")
    return case


def interrupt_for_steering(db, clock, case, *, decision=False):
    from .inspection_jobs import assignment_job
    from .inspection_workflow import mark_waiting
    from .recovery_store import task_record

    if not decision and not pending_rows(db, case.id):
        return case
    detail = "The next case step must use the committed human direction."
    for root in active_roots(db, case.id):
        if root["kind"] == "group_chat":
            close_chat_root(db, clock, root["task_id"], "superseded", detail)
            continue
        task = task_record(db, root["task_id"])
        if task.kind == "inspection_order":
            assignment_id = task.id.removesuffix(":inspection_order")
            if job := assignment_job(db, assignment_id):
                record_elapsed(db, task.id)
                mark_waiting(db, task, job)
                continue
        if task.kind.startswith("inspection_"):
            task = task.model_copy(update={"inspection_resume_pending": True})
        suspend_task(db, task, "waiting" if clock.state == "paused" else "ready", "superseded", detail)
    return apply_instructions(db, clock, case)


def settle_at_boundary(db, clock, scope):
    """An old result cannot acknowledge commands for a newer or stopped root."""
    from .case_store import case_summary

    if not scope.case_id or clock.run_id != scope.run_id or not pending_rows(db, scope.case_id):
        return False
    if not db.execute("SELECT 1 FROM platform_clock_hold WHERE root_id = ?", (scope.root_id,)).fetchone():
        return False
    row = db.execute("SELECT * FROM operational_cases WHERE id = ?", (scope.case_id,)).fetchone()
    if row is None:
        return False
    interrupt_for_steering(db, clock, case_summary(row))
    return True


def stop(db, clock, case, actor, command):
    from .case_steering import LINKED_CHAT
    from .inspection_job_lifecycle import cancel_scheduled_work
    from .inspection_jobs import InspectionRefusal, assignment_job
    from .inspection_workflow import mark_waiting
    from .platform_store import read_record

    detail = "Case stopped by a teammate. Operator Alice must explicitly resume it."
    hold = next((hold for hold in active_holds(db, case.id) if hold.kind == "user_stop"), None)
    if hold:
        return audit(db, clock, case, "stop", actor, hold.id)
    hold = CaseHold(id=f"{case.id}:stop:{uuid4().hex}", kind="user_stop", reason=detail, actor_id=actor,
                    causation_id=command.command_id, applied_at=clock.farm_time,
                    clearing_condition="Operator Alice must explicitly Resume after the other holds clear.")
    apply_hold(db, case.id, hold)
    for row in db.execute(f"""
        SELECT conversation_turns.task_id FROM conversation_turns JOIN case_tasks t ON t.id = conversation_turns.task_id
        WHERE {LINKED_CHAT} = ? AND t.kind = 'group_chat' AND (
            t.state IN ('running', 'ready') OR t.state = 'blocked' AND json_extract(t.record, '$.code') = 'interrupted'
        )
    """, (case.id,)).fetchall():
        close_chat_root(db, clock, row[0], "stopped", detail, actor)
    tasks = db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND (
            state IN ('running', 'ready', 'waiting')
            OR state = 'blocked' AND json_extract(record, '$.last_outcome.code') = 'interrupted'
        )
    """, (case.id,)).fetchall()
    for row in tasks:
        task = read_record(CaseTask, row)
        if task.kind == "verification_wait":
            continue
        assignment_id = task.id.rsplit(":", 1)[0] if task.kind.startswith("inspection_") else None
        job = assignment_job(db, assignment_id) if assignment_id else None
        if job and job.status in ("attending", "completed") and task.kind == "inspection_order":
            if task.state == "running":
                record_elapsed(db, task.id)
                mark_waiting(db, task, job)
            continue
        if job and job.status == "scheduled" and task.kind == "inspection_order":
            record_elapsed(db, task.id)
            cancel_scheduled_work(db, clock, case, job, InspectionRefusal("stopped", detail), datetime.now(UTC))
            from .inspection_jobs import load_case

            case = load_case(db, clock, case.id)
            continue
        # Dependent wait records describe committed prerequisites or farm events.
        paused = task.inspection_resume_pending or task.manager_resume_pending or (
            task.last_outcome and task.last_outcome.code == "paused"
        )
        if task.state == "waiting" and not paused:
            continue
        db.execute("INSERT INTO case_task_suspensions VALUES (?, ?, ?)", (hold.id, task.id, task.state))
        suspend_task(db, task, "cancelled", "stopped", detail)
    case = apply_instructions(db, clock, case)
    return audit(db, clock, case, "stop", actor, hold.id)


def ready_after_control(db, task, *, paused):
    from .platform_store import save_task

    code = "paused" if paused else "superseded" if task.last_outcome.code == "case_limit" else task.last_outcome.code
    save_task(db, task.model_copy(update={
        "state": "waiting" if paused else "ready",
        "last_outcome": task.last_outcome.model_copy(update={"code": code}),
        "wait_condition": "Resume the scenario clock." if paused else None,
        "manager_resume_pending": paused and task.kind == "decision",
        "inspection_resume_pending": task.kind.startswith("inspection_") and bool(task.checkpoint or paused),
    }))


def fund_suspended_step(db, clock, case, task):
    if (not task or task.case_id != case.id or task.state != "blocked" or not task.last_outcome
            or task.last_outcome.code != "case_limit"):
        return
    stop_hold = next((hold for hold in active_holds(db, case.id) if hold.kind == "user_stop"), None)
    if stop_hold:
        db.execute("INSERT OR IGNORE INTO case_task_suspensions VALUES (?, ?, 'blocked')", (stop_hold.id, task.id))
    else:
        ready_after_control(db, task, paused=clock.state == "paused")


def resume(db, clock, case, actor, command, limits):
    from .inspection_jobs import InspectionRefusal, load_assignment, require_current_objective
    from .inspection_workflow import remaining_root_limits
    from .platform_store import read_record

    holds = active_holds(db, case.id)
    stop_hold = next((hold for hold in holds if hold.kind == "user_stop"), None)
    if stop_hold is None:
        raise SteeringRefusal(409, "no_stop", "There is no active case Stop to resume.", case=case, clock=clock)
    other = [hold for hold in holds if hold.id != stop_hold.id]
    if other:
        raise SteeringRefusal(409, "case_held", "Clear the listed holds before resuming.", case=case, clock=clock,
                              holds=other)
    rows = db.execute("""
        SELECT t.record, CASE WHEN s.prior_state = 'blocked' THEN (
            SELECT max(json_extract(h.record, '$.required_microusd')) FROM case_holds h
            WHERE h.case_id = t.case_id AND json_extract(h.record, '$.causation_id') = t.id
              AND json_extract(h.record, '$.limit_code') = 'case_limit'
        ) END AS required
        FROM case_task_suspensions s JOIN case_tasks t ON s.task_id = t.id
        WHERE s.stop_id = ? AND (
            t.state = 'cancelled' AND json_extract(t.record, '$.last_outcome.code') = 'stopped'
            OR s.prior_state = 'blocked' AND t.state = 'blocked'
               AND json_extract(t.record, '$.last_outcome.code') = 'case_limit'
        )
    """, (stop_hold.id,)).fetchall()
    tasks = [read_record(CaseTask, row) for row in rows]
    try:
        now = datetime.now(UTC)
        remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, now)
        check_start(db, WORKSPACE_ID, case.budget_id, remaining, limits, now,
                    resuming=bool(tasks) and all(task.checkpoint for task in tasks),
                    required=max((row["required"] for row in rows if row["required"] is not None), default=None))
        for task in tasks:
            remaining_attempt_limits(db, task, limits, now)
            if task.kind.startswith("inspection_"):
                assignment = load_assignment(db, task.id.rsplit(":", 1)[0])
                remaining_root_limits(db, assignment.id, limits)
                if task.kind == "inspection_order":
                    require_current_objective(db, assignment)
                    if ((assignment.origin == "farm_manager" and assignment.case_revision != case.revision)
                            or clock.farm_time >= assignment.expires_at_farm):
                        raise DiagnosisHalt("stale_assignment", "The original field authorization needs a fresh Manager decision.")
    except (DiagnosisHalt, InspectionRefusal) as exc:
        raise SteeringRefusal(409, exc.code, str(exc), case=case, clock=clock) from None
    release_hold(db, stop_hold, clock)
    for task in tasks:
        ready_after_control(db, task, paused=clock.state == "paused")
    return audit(db, clock, case, "resume", actor, stop_hold.id)
