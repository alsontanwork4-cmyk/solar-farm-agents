import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from uuid import uuid4

from .case_contracts import CaseEvidence, CaseHold, CaseTask, Hypothesis, TaskOutcome
from .case_holds import LIMIT_HOLD_CODES, active_holds, limit_hold, no_hold, release_hold
from .case_steering import require_boundary
from .case_store import case_summary, publish_case_event, task_for_read
from .platform_config import DiagnosisHalt, PlatformLimits
from .platform_ledger import balances, check_start, end_open_tools, record_elapsed, remaining_attempt_limits
from .recovery_interpretation import checkpoint_for
from .recovery_store import INTERPRETATION, INTERPRETATION_KIND, finish_interpretation, task_record, verification_context
from .seed import FARM_ID, WORKSPACE_ID

PLATFORM = "platform_engineer"
READY_PLATFORM = f"""
    SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
    WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'ready'
      AND ((t.kind = 'diagnostic' AND (c.stage = 'triage' OR (c.stage = 'investigating'
            AND json_extract(t.record, '$.last_outcome.code') IN ('paused', 'superseded', 'stopped', 'interrupted'))))
           OR (t.kind GLOB ? AND c.stage = 'awaiting_verification'))
      AND {no_hold("c.id", "user_stop")}
    ORDER BY t.rowid LIMIT 1
"""


@dataclass(frozen=True)
class PlatformScope:
    workspace_id: str
    agent_id: str
    task_id: str
    root_id: str
    run_id: str
    context_epoch: int
    replay_version: int
    case_id: str
    case_revision: int
    budget_id: str
    asset_id: str
    tick: int


@dataclass(frozen=True)
class Assignment:
    scope: PlatformScope
    checkpoint: str
    optional_evidence: str | None
    evidence_ids: frozenset[str]
    playbook: str
    deadline: float
    limits: PlatformLimits
    verification: dict | None = None


def read_record(model, row):
    return model.model_validate_json(row["record"])


def save_task(db, task):
    db.execute("UPDATE case_tasks SET state = ?, record = ? WHERE id = ?",
               (task.state, task.model_dump_json(), task.id))


def save_case(db, case, clock, stage):
    now = datetime.now(UTC)
    case = case.model_copy(update={"stage": stage, "revision": case.revision + 1})
    db.execute("UPDATE operational_cases SET stage = ?, record = ? WHERE id = ?",
               (stage, case.model_dump_json(), case.id))
    publish_case_event(db, "case.diagnostic_activity", case, clock.farm_time, now)
    return case


def evidence_window(db, case_id, take=12) -> list[CaseEvidence]:
    return [read_record(CaseEvidence, row) for row in db.execute("""
        SELECT record FROM case_evidence WHERE case_id = ?
        ORDER BY tick DESC, rule, subject, asset_id LIMIT ?
    """, (case_id, take))]


def choose_playbook(case, evidence):
    if case.category == "weather":
        return "weather"
    if any(item.rule in ("alarm", "unexpected_zero") for item in evidence):
        return "inverter"
    if case.category == "reference":
        return "weather"
    if case.category in ("telemetry", "meter"):
        return "coverage"
    if any(item.rule == "loss" and any(link.sample_id.endswith((":dc_power", ":mppt_current")) for link in item.samples)
           for item in evidence):
        return "string-mppt"
    return "soiling"


def compact_evidence(items):
    return [{
        "id": item.id, "asset": item.asset_id, "tick": item.tick, "quality": item.quality,
        "observation": item.summary, "metrics": item.metrics, "reference": item.trusted_reference,
    } for item in items]


def claim(db, clock, limits: PlatformLimits) -> Assignment | None:
    from .memory_context import reuse_task_memory

    if clock.state not in ("running", "finished") or clock.inference_held:
        return None
    row = db.execute(READY_PLATFORM, (WORKSPACE_ID, clock.run_id, INTERPRETATION_KIND)).fetchone()
    if row is None:
        return None
    case = case_summary(row)
    task = CaseTask.model_validate_json(row["task_record"])
    verification = None
    if task.kind == INTERPRETATION:
        record = verification_context(db, task)
        parent = task_record(db, task.parent_id)
        if (not record or not record.verdict or not parent or parent.state != "done"
                or not parent.last_outcome or parent.last_outcome.status != "validated_success"):
            complete(db, clock, case, task, "superseded", "The committed verification prerequisite is unavailable.")
            return None
        verification = checkpoint_for(record, case.asset_id)
    now = datetime.now(UTC)
    remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, now)
    try:
        limits, resuming = remaining_attempt_limits(db, task, limits, now)
        check_start(db, WORKSPACE_ID, case.budget_id, remaining, limits, now, resuming=resuming)
    except DiagnosisHalt as exc:
        complete(db, clock, case, task, exc.code, str(exc), required=getattr(exc, "required_microusd", None))
        return None
    evidence = evidence_window(db, case.id)
    deadline = monotonic() + limits.root_seconds
    from .inverter_replay import inverter_case

    playbook = "inverter" if inverter_case(db, case) else choose_playbook(case, evidence)
    case = save_case(db, case, clock, case.stage if verification else "investigating")
    scope = PlatformScope(
        WORKSPACE_ID, PLATFORM, task.id, uuid4().hex, clock.run_id, clock.context_epoch,
        clock.version, case.id, case.revision, case.budget_id, case.asset_id, clock.tick,
    )
    controls = json.dumps({
        "root_model_limit": limits.root_turns, "root_tool_limit": limits.root_tools, "root_seconds": limits.root_seconds,
    })
    db.execute("INSERT INTO platform_roots VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)",
               (scope.root_id, task.id, WORKSPACE_ID, case.budget_id, now.isoformat(), playbook, controls))
    db.execute("INSERT INTO platform_clock_hold VALUES (?, ?, ?)", (WORKSPACE_ID, scope.run_id, scope.root_id))
    hypotheses = ()
    if reuse_task_memory(db, f"{case.id}:diagnostic", scope.root_id):
        hypotheses = db.execute("SELECT record FROM case_hypotheses WHERE case_id = ? ORDER BY rowid LIMIT 4", (case.id,))
    holds = db.execute("SELECT record FROM case_holds WHERE case_id = ? ORDER BY rowid LIMIT 5", (case.id,))
    checkpoint = json.dumps({
        "workspace": scope.workspace_id, "farm": FARM_ID, "simulation_run": scope.run_id, "replay_version": scope.replay_version,
        "context_epoch": scope.context_epoch, "committed_tick": scope.tick, "farm_time": clock.farm_time.isoformat(),
        "case": case.id, "case_revision": scope.case_revision, "task": scope.task_id, "asset_scope": case.asset_path,
        "assignment_revision": case.assignment_revision, "operator_direction": case.operator_direction,
        "operator_direction_id": case.operator_direction_id,
        "asset_id": case.asset_id, "assignment": task.brief, "last_signal_tick": case.last_tick,
        "category": case.category, "evidence_quality": case.evidence_quality,
        "observations": compact_evidence(evidence[:6]),
        "prior_hypotheses": [{
            "cause": item.cause, "state": item.state, "uncertainty": item.limitations,
            "next_test": item.next_discriminating_test,
        } for item in (read_record(Hypothesis, row) for row in hypotheses)],
        "holds": [read_record(CaseHold, row).model_dump(mode="json") for row in holds],
        "inference_barrier": "held on committed tick", "next_trigger": "validated Platform assessment",
        "original_allowances_remaining": balances(db, WORKSPACE_ID, scope.budget_id, limits, now),
        "result_contract": task.result_contract,
        **({
            "operator_request": task.operator_request.model_dump(),
            "operator_request_scope": "Attributed question for this asset. Ground the assessment in independent evidence and follow the existing task authority.",
        } if task.operator_request else {}),
        **({"verification": verification, "next_trigger": "validated Platform interpretation"} if verification else {}),
    }, separators=(",", ":"))
    save_task(db, task.model_copy(update={
        "state": "running", "replay_version": clock.version, "checkpoint": checkpoint,
        "deadline": task.deadline if resuming and task.deadline else now + timedelta(seconds=limits.root_seconds),
        "last_outcome": None,
    }))
    optional = json.dumps(compact_evidence(evidence[6:]), separators=(",", ":")) if len(evidence) > 6 else None
    return Assignment(scope, checkpoint, optional, frozenset(item.id for item in evidence), playbook, deadline, limits, verification)


def require_active(db, scope, *, check_steering=True):
    if scope.agent_id != PLATFORM or scope.workspace_id != WORKSPACE_ID:
        raise DiagnosisHalt("out_of_scope", "This credential has no Platform diagnostic grant.")
    row = db.execute("""
        SELECT c.* FROM platform_roots p
        JOIN platform_clock_hold h ON h.root_id = p.id AND p.workspace_id = h.workspace_id
        JOIN replay_clock r ON r.workspace_id = h.workspace_id AND r.run_id = h.run_id
        JOIN case_tasks t ON t.id = p.task_id
        JOIN operational_cases c ON c.id = t.case_id AND c.run_id = r.run_id AND c.workspace_id = r.workspace_id
        WHERE p.id = ? AND p.task_id = ? AND p.outcome IS NULL
            AND t.state = 'running'
            AND ((t.kind = 'diagnostic' AND c.stage = 'investigating')
                OR (t.kind GLOB ? AND c.stage = 'awaiting_verification'))
            AND json_extract(t.record, '$.recipient') = ? AND json_extract(t.record, '$.replay_version') = ?
            AND p.budget_id = ?
            AND r.workspace_id = ? AND r.run_id = ? AND r.context_epoch = ? AND r.tick = ?
            AND r.state IN ('running', 'finished') AND r.version = json_extract(t.record, '$.replay_version')
            AND c.id = ? AND c.asset_id = ?
    """, (scope.root_id, scope.task_id, INTERPRETATION_KIND, scope.agent_id, scope.replay_version, scope.budget_id,
          scope.workspace_id, scope.run_id, scope.context_epoch, scope.tick, scope.case_id, scope.asset_id)).fetchone()
    if row is None or case_summary(row).revision != scope.case_revision:
        raise DiagnosisHalt("superseded", "The diagnostic snapshot is no longer active.")
    from .memory_context import require_operational_dependencies

    require_operational_dependencies(db, scope)
    if check_steering:
        require_boundary(db, scope.case_id)
    return case_summary(row)


def complete(db, clock, case, task, code, detail, assessment=None, actor_id=PLATFORM, *, required=None):
    now = datetime.now(UTC)
    status = {
        "validated": "validated_success", "timeout": "timed_out", "invalid_output": "unvalidated",
        "stopped": "cancelled", "superseded": "cancelled", "interrupted": "cancelled",
    }.get(code, "failed")
    outcome = TaskOutcome(status=status, detail=detail, code=code, recorded_at=now)
    limit_hold(db, clock, case, task, code, detail, required)
    validated = code == "validated"
    if task.kind == INTERPRETATION:
        state = "done" if validated else "cancelled" if status == "cancelled" else "blocked"
        return finish_interpretation(db, clock, case, task, outcome, state, assessment, actor_id)
    save_task(db, task.model_copy(update={
        "state": "done" if validated else "cancelled" if status == "cancelled" else "blocked",
        "last_outcome": outcome, "assignee_account": assessment,
    }))
    if assessment is not None:
        for number, hypothesis in enumerate(assessment.hypotheses, 1):
            item = Hypothesis(
                id=f"{task.id}:hypothesis:{number}", asset_id=case.asset_id,
                author_id=PLATFORM, revision=1, limitations=[hypothesis.uncertainty],
                **hypothesis.model_dump(exclude={"uncertainty"}),
            )
            db.execute("INSERT INTO case_hypotheses VALUES (?, ?, ?)", (item.id, case.id, item.model_dump_json()))
        if assessment.disposition == "assessed" and case.evidence_quality == "usable":
            for hold in active_holds(db, case.id):
                if hold.id == f"{case.id}:trusted-evidence":
                    release_hold(db, hold, clock)
    elif code not in LIMIT_HOLD_CODES:
        hold = CaseHold(
            id=f"{case.id}:diagnostic:{code}", reason=detail, actor_id=actor_id,
            causation_id=case.causation_id, applied_at=clock.farm_time,
            clearing_condition="Operator review and a validated diagnostic are required to proceed.",
        )
        db.execute("INSERT OR IGNORE INTO case_holds VALUES (?, ?, ?)", (hold.id, case.id, hold.model_dump_json()))
    decision = CaseTask(
        id=f"{case.id}:decision", case_id=case.id, run_id=case.run_id, replay_version=clock.version,
        recipient="farm_manager", kind="decision", state="ready" if validated else "blocked",
        causation_id=task.id, dependency_ids=[task.id], parent_id=task.id, result_contract="manager-decision-v1",
        brief="Review Platform's assessment and decide the next case step.",
        wait_condition=None if validated else f"Platform diagnostic prerequisite: {detail}", created_at=now,
    )
    db.execute("INSERT OR IGNORE INTO case_tasks VALUES (?, ?, ?, ?, ?)",
               (decision.id, case.id, decision.kind, decision.state, decision.model_dump_json()))
    if validated:
        db.execute("""
            UPDATE case_tasks SET state = 'ready', record = ?
            WHERE id = ? AND state = 'blocked' AND json_extract(record, '$.last_outcome') IS NULL
        """, (decision.model_dump_json(), decision.id))
    return save_case(db, case, clock, "decision_ready" if validated else case.stage)


def supersede_snapshot(db, clock, task_id, root_id=None):
    """Settle the current replay's obsolete assignment only while it owns the hold."""
    row = db.execute("""
        SELECT c.*, t.record AS task_record FROM platform_clock_hold h
        JOIN platform_roots p ON p.id = h.root_id
        JOIN case_tasks t ON t.id = p.task_id
        JOIN operational_cases c ON c.id = t.case_id AND c.workspace_id = h.workspace_id AND c.run_id = h.run_id
        WHERE h.workspace_id = ? AND h.run_id = ? AND t.id = ? AND (t.kind = 'diagnostic' OR t.kind GLOB ?)
            AND t.state = 'running' AND p.outcome IS NULL AND (? IS NULL OR p.id = ?)
    """, (WORKSPACE_ID, clock.run_id, task_id, INTERPRETATION_KIND, root_id, root_id)).fetchone()
    if row is None:
        return None
    task = CaseTask.model_validate_json(row["task_record"])
    case = complete(db, clock, case_summary(row), task, "superseded",
                    "Case evidence changed during Platform diagnosis. The previous snapshot was superseded.")
    terminate_root(db, task.id, "superseded")
    return case


def finish(db, clock, scope, code, detail, assessment=None):
    try:
        case = require_active(db, scope)
    except DiagnosisHalt:
        # Stop and Reset have already settled and released their tasks.
        supersede_snapshot(db, clock, scope.task_id, scope.root_id)
        return
    task = read_record(CaseTask, db.execute("SELECT record FROM case_tasks WHERE id = ?", (scope.task_id,)).fetchone())
    complete(db, clock, case, task, code, detail, assessment)
    record_elapsed(db, task.id)
    terminate_root(db, scope.task_id, code)


def terminate_root(db, task_id, code):
    cancelled = end_open_tools(db, task_id, code)
    db.execute("DELETE FROM platform_clock_hold WHERE root_id IN (SELECT id FROM platform_roots WHERE task_id = ?)",
               (task_id,))
    db.execute("UPDATE platform_roots SET outcome = ? WHERE task_id = ? AND outcome IS NULL", (code, task_id))
    return cancelled


def stop(db, clock, case_id, request, actor):
    if clock.run_id != request.run_id:
        return None
    row = db.execute("""
        SELECT c.*, t.record AS task_record, t.state AS task_state FROM operational_cases c
        JOIN case_tasks t ON t.case_id = c.id
        WHERE c.id = ? AND c.run_id = ? AND c.workspace_id = ? AND t.id = ? AND (t.kind = 'diagnostic' OR t.kind GLOB ?)
    """, (case_id, request.run_id, WORKSPACE_ID, request.task_id, INTERPRETATION_KIND)).fetchone()
    if row is None:
        return None
    task = CaseTask.model_validate_json(row["task_record"])
    if row["task_state"] == "cancelled":
        return task
    paused = task.last_outcome and task.last_outcome.code in ('paused', 'interrupted')
    if row["task_state"] not in ("ready", "running") and not paused:
        raise DiagnosisHalt("superseded", "There is no ready or active Platform diagnostic to stop.")
    activity = "diagnosis" if task.kind == "diagnostic" else "interpretation"
    complete(db, clock, case_summary(row), task, "stopped", f"Platform {activity} stopped by the operator.", actor_id=actor)
    record_elapsed(db, task.id)
    terminate_root(db, task.id, "stopped")
    return task_for_read(db, db.execute("SELECT state, record FROM case_tasks WHERE id = ?", (task.id,)).fetchone())


def fence_replay(db, clock, now):
    rows = db.execute("""
        SELECT t.record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND (t.state IN ('running', 'ready', 'waiting')
            OR t.state = 'blocked' AND json_extract(t.record, '$.last_outcome.code') = 'interrupted')
    """, (WORKSPACE_ID, clock.run_id)).fetchall()
    for row in rows:
        task = read_record(CaseTask, row)
        outcome = TaskOutcome(status="cancelled", code="superseded", detail="Replay reset.", recorded_at=now)
        save_task(db, task.model_copy(update={"state": "cancelled", "last_outcome": outcome}))
        terminate_root(db, task.id, "superseded")


def recover_interrupted(db, clock):
    from .replay_recovery import RESTART_DETAIL

    rows = db.execute("""
        SELECT c.*, t.record as task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND (t.kind = 'diagnostic' OR t.kind GLOB ?) AND t.state = 'running'
    """, (WORKSPACE_ID, clock.run_id, INTERPRETATION_KIND)).fetchall()
    for row in rows:
        task = CaseTask.model_validate_json(row["task_record"])
        now = datetime.now(UTC)
        save_task(db, task.model_copy(update={
            'state': 'blocked', 'wait_condition': RESTART_DETAIL,
            'last_outcome': TaskOutcome(status='cancelled', code='interrupted', detail=RESTART_DETAIL, recorded_at=now),
        }))
        record_elapsed(db, task.id)
        terminate_root(db, task.id, "interrupted")
        publish_case_event(db, 'case.diagnostic_activity', case_summary(row), clock.farm_time, now)


def pause_active(db, clock):
    row = db.execute("""
        SELECT c.*, t.record AS task_record FROM platform_clock_hold h JOIN platform_roots p ON p.id = h.root_id
        JOIN case_tasks t ON t.id = p.task_id JOIN operational_cases c ON c.id = t.case_id
        WHERE h.workspace_id = ? AND h.run_id = ? AND t.state = 'running'
            AND (t.kind = 'diagnostic' OR t.kind GLOB ?)
    """, (WORKSPACE_ID, clock.run_id, INTERPRETATION_KIND)).fetchone()
    if row is None:
        return
    task = CaseTask.model_validate_json(row['task_record'])
    now = datetime.now(UTC)
    detail = 'Replay paused. Resume the replay to continue this Platform step.'
    save_task(db, task.model_copy(update={
        'state': 'waiting', 'wait_condition': detail,
        'last_outcome': TaskOutcome(status='cancelled', code='paused', detail=detail, recorded_at=now),
    }))
    record_elapsed(db, task.id)
    terminate_root(db, task.id, 'paused')
    publish_case_event(db, 'case.diagnostic_activity', case_summary(row), clock.farm_time, now)


def resume_paused(db, clock):
    from .replay_recovery import active_case_hold

    rows = db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ?
          AND (t.kind = 'diagnostic' OR t.kind GLOB ?)
          AND ((t.state = 'waiting' AND json_extract(t.record, '$.last_outcome.code') = 'paused')
            OR (t.state = 'blocked' AND json_extract(t.record, '$.last_outcome.code') = 'interrupted'))
    """, (WORKSPACE_ID, clock.run_id, INTERPRETATION_KIND)).fetchall()
    for row in rows:
        task = CaseTask.model_validate_json(row['task_record'])
        if task.state == 'blocked' and active_case_hold(db, task.case_id):
            continue
        save_task(db, task.model_copy(update={'state': 'ready', 'wait_condition': None}))
        publish_case_event(db, 'case.diagnostic_activity', case_summary(row), clock.farm_time, datetime.now(UTC))
