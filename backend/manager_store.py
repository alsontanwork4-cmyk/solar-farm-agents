import json
from sqlite3 import IntegrityError
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from math import ceil
from time import monotonic
from uuid import uuid4

from .case_contracts import CaseHold, CaseTask, TaskOutcome
from .case_control import settle_at_boundary
from .case_holds import execution_held, limit_hold, no_hold, user_stopped
from .case_steering import require_boundary
from .case_store import case_summary, publish_case_event
from .inspection_jobs import InspectionRefusal, assignment_job, authorize_manager_inspection, restoration_contract, validated
from .inspection_jobs_catalog import INVERTER_UNITS, RESTORATION_UNITS, SENSOR_RECALIBRATE
from .manager_contracts import DecisionEstimate, DecisionTrigger, ManagerDecision, ManagerProposal
from .operations_facts import bind_fact, expired_checkpoint_fact, invalidated_by
from .platform_config import DiagnosisHalt, PlatformLimits
from .platform_ledger import balances, check_start, record_elapsed, remaining_attempt_limits
from .platform_store import PlatformScope, evidence_window, read_record, save_task, terminate_root
from .recovery_contracts import SupportedManagerDecision
from .recovery_store import (
    closure_gate, records, task_record, update_case,
)
from .seed import WORKSPACE_ID

MANAGER = "farm_manager"
MANAGER_EVENT = "case.manager_decision"
OPEN_STAGES = ("investigating", "decision_ready", "awaiting_work", "work_in_progress", "awaiting_verification")
READY_DECISION = f"""
    SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
    WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'ready'
      AND (t.kind = 'decision' OR t.kind GLOB 'decision:*')
      AND NOT EXISTS (SELECT 1 FROM case_holds h WHERE h.id = c.id || ':manager-stop'
                      AND json_extract(h.record, '$.released_at') IS NULL)
      AND {no_hold("c.id", "user_stop", "instruction_conflict")}
    ORDER BY t.rowid LIMIT 1
"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS manager_decisions (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    task_id TEXT NOT NULL UNIQUE REFERENCES case_tasks(id),
    record TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS manager_decisions_by_case ON manager_decisions(case_id);
CREATE TABLE IF NOT EXISTS manager_commands (
    run_id TEXT NOT NULL,
    command_id TEXT NOT NULL,
    task_id TEXT NOT NULL REFERENCES case_tasks(id),
    payload TEXT NOT NULL,
    PRIMARY KEY (run_id, command_id)
);
"""


@dataclass(frozen=True)
class ManagerRun:
    scope: PlatformScope
    checkpoint: str
    deadline: float
    evidence_ids: tuple[str, ...]
    repeat_assignment: str | None
    limits: PlatformLimits


def decisions(db, case_id):
    return [read_record(ManagerDecision, row) for row in db.execute(
        "SELECT record FROM manager_decisions WHERE case_id = ? ORDER BY rowid", (case_id,),
    )]


def latest_decision(db, case_id):
    row = db.execute("SELECT record FROM manager_decisions WHERE case_id = ? ORDER BY rowid DESC LIMIT 1",
                     (case_id,)).fetchone()
    return read_record(ManagerDecision, row) if row else None


def review_source(decision):
    if decision and decision.next_trigger.kind == "operator_review":
        return decision.next_trigger.source_task_id
    return None


def publish(db, clock, case, task_id, decision_id=None):
    publish_case_event(db, MANAGER_EVENT, case, clock.farm_time, datetime.now(UTC),
                       manager_task_id=task_id, manager_decision_id=decision_id)


def _pending(db, case):
    return db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND (kind = 'decision' OR kind GLOB 'decision:*')
        AND state IN ('ready', 'running') ORDER BY rowid LIMIT 1
    """, (case.id,)).fetchone()


def stop_hold(db, case):
    row = db.execute("SELECT record FROM case_holds WHERE id = ?", (f"{case.id}:manager-stop",)).fetchone()
    return read_record(CaseHold, row) if row else None


def manager_stopped(db, case):
    hold = stop_hold(db, case)
    return hold is not None and hold.released_at is None


def cancel_reconsiderations(db, clock, case, detail):
    for row in db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND state IN ('ready', 'waiting')
        AND json_extract(record, '$.manager_trigger') = 'reconsideration'
        AND json_extract(record, '$.manager_resume_pending') IS NOT 1
    """, (case.id,)).fetchall():
        _complete(db, clock, case, read_record(CaseTask, row), "superseded", detail)


def enqueue(db, clock, case, reason, causation, brief, *, parent=None, due=None, repeat_assignment=None):
    task_id = f"{case.id}:manager:{reason}:{sha256(causation.encode()).hexdigest()[:24]}"
    prior = task_record(db, task_id)
    if prior:
        return prior
    if reason in ("inspection_synthesis", "escalation"):
        cancel_reconsiderations(db, clock, case, "Replaced by a material case event.")
    validated_dependency = parent and reason != "escalation"
    task = CaseTask(
        id=task_id, case_id=case.id, run_id=clock.run_id, replay_version=clock.version,
        kind="decision", recipient=MANAGER, manager_trigger=reason, causation_id=causation,
        manager_repeat_assignment_id=repeat_assignment,
        state="waiting" if due else "ready", brief=brief, parent_id=parent,
        result_contract="manager-decision-v1", dependency_ids=[parent] if validated_dependency else [],
        deadline=due, wait_condition=f"Reconsider at {due.isoformat()} farm time." if due else None,
        created_at=datetime.now(UTC),
    )
    db.execute("INSERT INTO case_tasks VALUES (?, ?, ?, ?, ?)",
               (task.id, case.id, f"decision:{task.id}", task.state, task.model_dump_json()))
    if not due:
        publish(db, clock, case, task.id)
    return task


def queue_escalation(db, clock, case, task_id, detail):
    if case.stage in ("resolved", "closed_unresolved"):
        return
    enqueue(db, clock, case, "escalation", task_id, detail, parent=task_id)


def reconcile_legacy_timer(db, clock, case, task):
    # Before failed escalations started recording operator_review, their timers
    # inherited the Manager decision as a validated parent, not the failed task.
    source = task
    seen = set()
    while source.manager_trigger == "reconsideration" and source.parent_id and source.id not in seen:
        seen.add(source.id)
        source = task_record(db, source.parent_id)
        if source is None or source.case_id != case.id or source.run_id != clock.run_id:
            return False
    if source.manager_trigger != "escalation" or not source.parent_id or validated(db, source.parent_id):
        return False
    save_task(db, task.model_copy(update={
        "state": "waiting", "deadline": None, "manager_trigger": "operator_review",
        "manager_review_source_id": source.parent_id,
        "wait_condition": "Waiting for operator review of the original failed prerequisite.",
    }))
    publish(db, clock, case, task.id)
    return True


def request_decision(db, clock, case, request, actor):
    if request.run_id != clock.run_id:
        raise DiagnosisHalt("superseded", "Refresh the replay before requesting a decision.")
    payload = json.dumps([case.id, actor, request.model_dump(mode="json", exclude_none=True)])
    prior = db.execute("SELECT * FROM manager_commands WHERE run_id = ? AND command_id = ?",
                       (clock.run_id, request.command_id)).fetchone()
    if prior:
        if prior["payload"] != payload:
            raise DiagnosisHalt("superseded", "This command ID belongs to a different decision request.")
        return task_record(db, prior["task_id"])
    if request.replay_version != clock.version or request.case_revision != case.revision:
        raise DiagnosisHalt("superseded", "Refresh the current case and replay revisions.")
    if manager_stopped(db, case) or user_stopped(db, case.id):
        raise DiagnosisHalt("stopped", "Explicit operator Resume is required for the stopped case.")
    if execution_held(db, case.id):
        raise DiagnosisHalt("missing_input", "Operator Alice must resolve the pending human instruction conflict.")
    if case.category == "weather" and case.stage == "awaiting_verification":
        raise DiagnosisHalt("missing_input", "The weather follow-up and Platform interpretation must finish first.")
    legacy_row = db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND state = 'waiting'
          AND json_extract(record, '$.manager_trigger') = 'operator_review'
          AND json_extract(record, '$.manager_resume_pending') IS NOT 1
        ORDER BY rowid DESC LIMIT 1
    """, (case.id,)).fetchone()
    legacy_review = read_record(CaseTask, legacy_row) if legacy_row else None
    reviewing_failure = review_source(latest_decision(db, case.id)) or (
        legacy_review.manager_review_source_id if legacy_review else None
    )
    if (not validated(db, f"{case.id}:diagnostic") and not reviewing_failure) or case.stage not in OPEN_STAGES:
        raise DiagnosisHalt("missing_input", "A validated open case assessment is required before a decision.")
    if request.repeat_assignment_id:
        job = assignment_job(db, request.repeat_assignment_id)
        if not job or job.case_id != case.id or job.run_id != clock.run_id or job.status != "completed":
            raise DiagnosisHalt("out_of_scope", "Select a completed inspection assignment in this case for a repeat.")
    pending = _pending(db, case) if not request.repeat_assignment_id else None
    brief = f"Case decision requested by demo operator {actor}."
    if pending:
        task = read_record(CaseTask, pending)
    elif legacy_review:
        task = legacy_review.model_copy(update={
            "state": "ready", "wait_condition": None, "brief": brief, "manager_repeat_assignment_id": request.repeat_assignment_id,
        })
        save_task(db, task)
        publish(db, clock, case, task.id)
    else:
        task = enqueue(db, clock, case, "operator_request", request.command_id, brief,
                       repeat_assignment=request.repeat_assignment_id)
    db.execute("INSERT INTO manager_commands VALUES (?, ?, ?, ?)", (clock.run_id, request.command_id, task.id, payload))
    return task


def advance_due(db, clock, *, case_id=None):
    promoted = False
    rows = db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'waiting' AND t.kind GLOB 'decision:*'
          AND json_extract(t.record, '$.manager_trigger') = 'reconsideration'
          AND json_extract(t.record, '$.manager_resume_pending') IS NOT 1
          AND json_extract(t.record, '$.deadline') <= ?
          AND (? IS NULL OR c.id = ?)
    """, (WORKSPACE_ID, clock.run_id, clock.farm_time.isoformat(), case_id, case_id)).fetchall()
    for row in rows:
        case = case_summary(row)
        task = CaseTask.model_validate_json(row["task_record"])
        if case.stage not in OPEN_STAGES:
            _complete(db, clock, case, task, "superseded", "The decision is no longer open.")
        elif (not reconcile_legacy_timer(db, clock, case, task)
              and case.stage not in ("awaiting_work", "work_in_progress", "awaiting_verification")
              and not manager_stopped(db, case) and not execution_held(db, case.id)
              and not _pending(db, case) and not open_manager_inspection(db, case.id)):
            save_task(db, task.model_copy(update={"state": "ready", "wait_condition": None}))
            publish(db, clock, case, task.id)
            promoted = True
    return promoted


def next_decision_tick(db, clock, end_tick):
    if db.execute(READY_DECISION, (WORKSPACE_ID, clock.run_id)).fetchone():
        # Let Manager claim or settle the endpoint of the last batch first.
        return clock.tick
    candidates = db.execute(f"""
        SELECT c.id, json_extract(t.record, '$.deadline') AS deadline
        FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'waiting' AND t.kind GLOB 'decision:*'
          AND c.stage IN ('investigating', 'decision_ready')
          AND json_extract(t.record, '$.manager_trigger') = 'reconsideration'
          AND json_extract(t.record, '$.manager_resume_pending') IS NOT 1
          AND NOT EXISTS (SELECT 1 FROM case_holds h WHERE h.id = c.id || ':manager-stop'
                          AND json_extract(h.record, '$.released_at') IS NULL)
          AND {no_hold("c.id", "user_stop", "instruction_conflict")}
        ORDER BY deadline
    """, (WORKSPACE_ID, clock.run_id)).fetchall()
    deadline = next((row["deadline"] for row in candidates if row["deadline"] and not open_manager_inspection(db, row["id"])), None)
    if deadline is None:
        return end_tick
    until = datetime.fromisoformat(deadline) - clock.farm_time
    return min(end_tick, clock.tick + max(1, ceil(until.total_seconds() / 60)))


def open_manager_inspection(db, case_id):
    return db.execute("""
        SELECT 1 FROM inspection_assignments a JOIN inspection_steps s ON s.assignment_id = a.id
        JOIN case_tasks t ON t.id = s.task_id
        WHERE a.case_id = ? AND json_extract(a.record, '$.origin') = 'farm_manager'
          AND t.state IN ('ready', 'running', 'waiting') LIMIT 1
    """, (case_id,)).fetchone() is not None


def claim(db, clock, limits):
    from .memory_context import reuse_task_memory

    if clock.state not in ("running", "finished") or clock.inference_held:
        return None
    row = db.execute(READY_DECISION, (WORKSPACE_ID, clock.run_id)).fetchone()
    if row is None:
        return None
    case = case_summary(row)
    task = CaseTask.model_validate_json(row["task_record"])
    if case.stage in ("resolved", "closed_unresolved") or any(not validated(db, dep) for dep in task.dependency_ids):
        _complete(db, clock, case, task, "failed_prerequisite", "A current validated prerequisite is required.")
        return None
    now = datetime.now(UTC)
    remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, now)
    try:
        limits, resuming = remaining_attempt_limits(db, task, limits, now)
        check_start(db, WORKSPACE_ID, case.budget_id, remaining, limits, now, resuming=resuming)
    except DiagnosisHalt as exc:
        _complete(db, clock, case, task, exc.code, str(exc), required=getattr(exc, "required_microusd", None))
        return None
    root = uuid4().hex
    controls = json.dumps({"root_model_limit": limits.root_turns, "root_tool_limit": limits.root_tools,
                           "root_seconds": limits.root_seconds})
    scope = PlatformScope(WORKSPACE_ID, MANAGER, task.id, root, clock.run_id, clock.context_epoch, clock.version,
                          case.id, case.revision, case.budget_id, case.asset_id, clock.tick)
    db.execute("INSERT INTO platform_roots VALUES (?, ?, ?, ?, ?, ?, ?, NULL, NULL)",
               (root, task.id, WORKSPACE_ID, case.budget_id, now.isoformat(), "manager_decision", controls))
    db.execute("INSERT INTO platform_clock_hold VALUES (?, ?, ?)", (WORKSPACE_ID, clock.run_id, root))
    diagnostic = task_record(db, f"{case.id}:diagnostic")
    source_id = task.manager_review_source_id or task.parent_id
    source = task_record(db, source_id) if source_id else None
    evidence = evidence_window(db, case.id, 4)
    latest = records(db, case.id)
    verification = latest[-1] if latest else None
    assessment = diagnostic.assignee_account if diagnostic and reuse_task_memory(db, diagnostic.id, root) else None
    prior = latest_decision(db, case.id)
    prior_decision = None
    if prior:
        prior_decision = {"id": prior.id, "option": prior.option_id, "assignment_id": prior.assignment_id}
        if replacement := invalidated_by(db, prior.task_id):
            prior_decision["checkpoint_invalidated_by"] = replacement
        elif expired := expired_checkpoint_fact(db, prior.task_id, clock.farm_time):
            prior_decision["checkpoint_fact_expired"] = expired.id
        elif reuse_task_memory(db, prior.task_id, root):
            prior_decision["rationale"] = prior.rationale
        else:
            prior_decision["checkpoint_invalidated_by"] = "memory_revision_or_source_scope"
    ids = [source.id if source else diagnostic.id] if source or diagnostic else []
    facts = {
        "case_id": case.id, "case_revision": case.revision, "run_id": clock.run_id, "replay_version": clock.version,
        "assignment_revision": case.assignment_revision, "operator_direction": case.operator_direction,
        "operator_direction_id": case.operator_direction_id,
        "context_epoch": clock.context_epoch, "case_stage": case.stage, "asset_id": case.asset_id,
        "farm_time": clock.farm_time.isoformat(), "task_id": task.id, "trigger": task.manager_trigger or "validated Platform",
        "brief": task.brief, "remaining_ai": remaining, "assessment": assessment.findings if assessment else None,
        "operator_authorized_repeat_of": task.manager_repeat_assignment_id,
        "hypotheses": [{"cause": item.cause, "state": item.state, "test": item.next_discriminating_test}
                       for item in (assessment.hypotheses if assessment else ())],
        "observations": [{"id": item.id, "summary": item.summary, "quality": item.quality} for item in evidence],
        "holds": [hold.reason for hold in (read_record(CaseHold, row) for row in db.execute(
            "SELECT record FROM case_holds WHERE case_id = ? ORDER BY rowid DESC LIMIT 8", (case.id,),
        )) if hold.released_at is None],
        "prior_decision": prior_decision,
    }
    if case.category == "weather":
        from .weather_replay import CRITERIA

        facts["weather_follow_up"] = {
            "required_minutes": CRITERIA.post_samples, "expires_in_farm_minutes": CRITERIA.expiry_minutes,
            "instruction": "Choose wait to start bounded observation of this drop. After interpretation use close only "
                           "for a consistent weather verdict in its observed footprint. Otherwise request evidence or "
                           "record a wait for operator review. Weather-driven output carries no recovery claim.",
        }
    if source and source.last_outcome:
        facts["source_outcome"] = source.last_outcome.model_dump(mode="json")
    recent_synthesis = db.execute("""
        SELECT id, record FROM case_tasks WHERE case_id = ? AND kind GLOB 'inspection_synthesis:*' AND state = 'done'
        AND json_extract(record, '$.last_outcome.status') = 'validated_success' ORDER BY rowid DESC LIMIT 1
    """, (case.id,)).fetchone()
    if (recent_synthesis and reuse_task_memory(db, recent_synthesis["id"], root)
            and (synthesis := read_record(CaseTask, recent_synthesis)).inspection_account):
        report = synthesis.inspection_account
        facts["inspection_synthesis"] = {"evidence_id": report.evidence_id, "observation": report.observation,
                                         "limitations": report.limitations, "next_evidence": report.next_evidence}
        ids.append(report.evidence_id)
    if any(link.sample_id.endswith(":mppt_current") for item in evidence for link in item.samples):
        from .electrical_recovery import electrical_findings

        facts["circuit_tests"] = [
            {"test": job.quote.inspection_type, "target": job.target_id, "quality": job.evidence.quality,
             "observation": report.observation, "evidence_id": job.evidence.id}
            for job, report in electrical_findings(db, case, consumer=root, limit=6)
        ]
        ids.extend(item["evidence_id"] for item in facts["circuit_tests"])
    if verification and verification.verdict and verification.interpretation:
        from .recovery_interpretation import pre_effect_context

        facts["verification"] = {
            "contract_id": verification.contract.id, "verdict_id": verification.verdict.id,
            "verdict": verification.verdict.window.status, "footprint": verification.contract.draft.asset_id,
            "evidence_ids": verification.interpretation.evidence_ids,
        }
        if verification.contract.draft.service_target and verification.contract.draft.service_target.action == SENSOR_RECALIBRATE:
            facts["verification"].update(footprint=verification.contract.draft.service_target.target_id,
                                         meaning="The verdict covers irradiance channel agreement only. No generated energy effect.")
        if verification.contract.draft.weather_scope:
            facts["verification"]["affected_blocks"] = verification.contract.draft.weather_scope
            facts["verification"]["limitations"] = verification.verdict.window.limitations
        if pre_effect := pre_effect_context(verification):
            facts["verification"]["pre_effect"] = pre_effect
        ids.extend([verification.verdict.id, *verification.interpretation.evidence_ids])
    elif verification:
        contract = verification.contract
        target = contract.draft.service_target
        applicable = True
        if target:
            from .inverter_replay import service_choices
            from .sensor_recovery import sensor_choices
            from .string_fault_replay import repair_choices

            choices = sensor_choices if target.action == SENSOR_RECALIBRATE else (
                service_choices if target.action in INVERTER_UNITS else repair_choices
            )
            applicable = (target in tuple(choices(db, case, consumer=root))
                          and bool(contract.registration_task_id)
                          and validated(db, contract.registration_task_id)
                          and reuse_task_memory(db, contract.registration_task_id, root))
        if applicable:
            facts["recovery_contract"] = {"id": contract.id, "state": verification.state,
                                          "footprint": contract.draft.asset_id, "measurement": contract.draft.measurement,
                                          "pi_reference": contract.pi_ref, "pi_before": contract.pi_before}
            if target:
                facts["recovery_contract"]["service_target"] = target.model_dump(mode="json")
            if verification.state == "registered":
                ids.append(contract.id)
    ids.extend(item.id for item in evidence)
    facts["evidence_ids"] = list(dict.fromkeys(ids))
    if fact := bind_fact(db, clock, WORKSPACE_ID, task.id):
        facts["operational_facts"] = [fact.model_dump(mode="json")]
    checkpoint = json.dumps(facts, separators=(",", ":"))
    save_task(db, task.model_copy(update={"state": "running", "checkpoint": checkpoint, "replay_version": clock.version,
                                          "deadline": task.deadline if resuming and task.checkpoint and task.deadline else
                                          now + timedelta(seconds=limits.root_seconds),
                                          "last_outcome": None, "manager_resume_pending": False}))
    publish(db, clock, case, task.id)
    return ManagerRun(scope, checkpoint, monotonic() + limits.root_seconds, tuple(facts["evidence_ids"]),
                      task.manager_repeat_assignment_id, limits)


def require_active(db, scope, *, check_steering=True):
    if scope.agent_id != MANAGER or scope.workspace_id != WORKSPACE_ID:
        raise DiagnosisHalt("out_of_scope", "The credential has no Manager decision grant.")
    row = db.execute("""
        SELECT c.* FROM platform_clock_hold h JOIN platform_roots p ON p.id = h.root_id
        JOIN replay_clock r ON r.workspace_id = h.workspace_id AND r.run_id = h.run_id
        JOIN case_tasks t ON t.id = p.task_id JOIN operational_cases c ON c.id = t.case_id
        WHERE h.root_id = ? AND p.task_id = ? AND p.outcome IS NULL AND p.budget_id = ?
          AND h.workspace_id = ? AND h.run_id = ? AND r.context_epoch = ? AND r.tick = ?
          AND r.state IN ('running', 'finished') AND c.id = ? AND c.run_id = r.run_id AND c.asset_id = ?
          AND t.state = 'running' AND json_extract(t.record, '$.recipient') = ?
          AND json_extract(t.record, '$.replay_version') = ? AND json_extract(c.record, '$.revision') = ?
          AND r.version = ?
    """, (scope.root_id, scope.task_id, scope.budget_id, scope.workspace_id, scope.run_id, scope.context_epoch,
          scope.tick, scope.case_id, scope.asset_id, MANAGER, scope.replay_version,
          scope.case_revision, scope.replay_version)).fetchone()
    if row is None:
        raise DiagnosisHalt("superseded", "The Manager's case checkpoint is no longer active.")
    if invalidated_by(db, scope.task_id):
        raise DiagnosisHalt("superseded", "A corrected crew report superseded the Manager's checkpoint.")
    from .memory_context import require_operational_dependencies

    require_operational_dependencies(db, scope)
    if check_steering:
        require_boundary(db, scope.case_id)
    return case_summary(row)


def _complete(db, clock, case, task, code, detail, *, required=None):
    limit_hold(db, clock, case, task, code, detail, required)
    status, state = {
        "validated": ("validated_success", "done"), "timeout": ("timed_out", "blocked"),
        "invalid_output": ("unvalidated", "blocked"), "stopped": ("cancelled", "cancelled"),
        "superseded": ("cancelled", "cancelled"), "interrupted": ("cancelled", "blocked"),
    }.get(code, ("failed", "blocked"))
    save_task(db, task.model_copy(update={"state": state, "wait_condition": None, "manager_resume_pending": False,
        "last_outcome": TaskOutcome(code=code, detail=detail, status=status, recorded_at=datetime.now(UTC)),
    }))
    record_elapsed(db, task.id)
    terminate_root(db, task.id, code)
    if code != "validated":
        publish(db, clock, case, task.id)


def stop(db, clock, case, request, actor):
    task = task_record(db, request.task_id)
    if not task or task.case_id != case.id or task.run_id != request.run_id or task.run_id != clock.run_id or task.kind != "decision":
        return None
    if manager_stopped(db, case):
        return task
    if task.state not in ("ready", "running", "waiting") and not task.manager_resume_pending:
        raise DiagnosisHalt("superseded", "There is no pending Manager decision to stop.")
    active = db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND state = 'running'
          AND (kind = 'decision' OR kind GLOB 'decision:*')
    """, (case.id,)).fetchone()
    interrupted = read_record(CaseTask, active) if active else task if task.manager_resume_pending else None
    hold = CaseHold(
        id=f"{case.id}:manager-stop", reason="Farm Manager decision stopped by a teammate.",
        clearing_condition="Operator Alice must explicitly resume the case decision.",
        actor_id=actor, causation_id=interrupted.id if interrupted else task.id,
        applied_at=clock.farm_time, stop_generation=uuid4().hex,
    )
    db.execute("""INSERT INTO case_holds VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET record=excluded.record""",
               (hold.id, case.id, hold.model_dump_json()))
    case = update_case(db, case, case.stage, case.milestones)
    if interrupted:
        _complete(db, clock, case, interrupted, "stopped", hold.reason)
    else:
        publish(db, clock, case, task.id)
    return task_record(db, task.id)


def resume_stopped(db, clock, case, request):
    if request.run_id != clock.run_id or request.replay_version != clock.version:
        raise DiagnosisHalt("superseded", "Refresh the current replay before resuming.")
    hold = stop_hold(db, case)
    if hold is None:
        raise DiagnosisHalt("missing_input", "There is no Manager Stop to resume.")
    if request.stop_generation != hold.stop_generation:
        raise DiagnosisHalt("superseded", "Refresh the current Manager Stop before resuming.")
    task = task_record(db, hold.causation_id)
    if hold.released_at is not None:
        return task
    db.execute("UPDATE case_holds SET record = ? WHERE id = ?", (
        hold.model_copy(update={"released_at": clock.farm_time}).model_dump_json(), hold.id,
    ))
    case = update_case(db, case, case.stage, case.milestones)
    if task and task.state == "cancelled" and task.last_outcome and task.last_outcome.code == "stopped":
        legacy_timer = task.manager_trigger == "reconsideration" and task.checkpoint is None and task.deadline
        paused = clock.state == "paused" and not legacy_timer
        delay = None
        if legacy_timer:
            delay = f"Reconsider at {task.deadline.isoformat()} farm time."
        elif paused:
            delay = "Replay paused. Resume the replay to continue this Manager decision."
        task = task.model_copy(update={
            "state": "waiting" if delay else "ready", "wait_condition": delay,
            "manager_resume_pending": paused,
        })
        save_task(db, task)
        if legacy_timer:
            reconcile_legacy_timer(db, clock, case, task)
    if clock.state in ("running", "finished"):
        resume_paused(db, clock, case_id=case.id)
        advance_due(db, clock, case_id=case.id)
    if task:
        publish(db, clock, case, task.id)
        return task_record(db, task.id)
    return None


def pause_active(db, clock):
    row = db.execute("""
        SELECT c.*, t.record AS task_record FROM platform_clock_hold h JOIN platform_roots p ON p.id = h.root_id
        JOIN case_tasks t ON t.id = p.task_id JOIN operational_cases c ON c.id = t.case_id
        WHERE h.workspace_id = ? AND h.run_id = ? AND p.playbook = 'manager_decision' AND t.state = 'running'
    """, (WORKSPACE_ID, clock.run_id)).fetchone()
    if row is None:
        return
    case = case_summary(row)
    task = CaseTask.model_validate_json(row["task_record"])
    detail = "Replay paused. Resume the replay to continue this Manager decision."
    outcome = TaskOutcome(code="paused", status="cancelled", detail=detail, recorded_at=datetime.now(UTC))
    save_task(db, task.model_copy(update={
        "state": "waiting", "wait_condition": detail, "manager_resume_pending": True,
        "last_outcome": outcome,
    }))
    record_elapsed(db, task.id)
    terminate_root(db, task.id, "paused")
    publish(db, clock, case, task.id)


def resume_paused(db, clock, *, case_id=None):
    from .replay_recovery import active_case_hold

    rows = db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state IN ('waiting', 'blocked')
          AND json_extract(t.record, '$.manager_resume_pending') IS 1
          AND (? IS NULL OR t.case_id = ?)
    """, (WORKSPACE_ID, clock.run_id, case_id, case_id)).fetchall()
    for row in rows:
        case = case_summary(row)
        if manager_stopped(db, case):
            continue
        task = CaseTask.model_validate_json(row["task_record"])
        if task.state == 'blocked' and (case_id is not None or active_case_hold(db, case.id)):
            continue
        save_task(db, task.model_copy(update={"state": "ready", "wait_condition": None, "manager_resume_pending": False}))
        publish(db, clock, case, task.id)


def recover(db, clock):
    from .replay_recovery import RESTART_DETAIL

    db.execute("""
        UPDATE case_holds AS h SET record = json_set(record, '$.stop_generation', lower(hex(randomblob(16))))
        WHERE h.case_id IN (SELECT id FROM operational_cases WHERE workspace_id = ? AND run_id = ?)
          AND h.id = h.case_id || ':manager-stop'
          AND json_extract(h.record, '$.released_at') IS NULL
          AND json_extract(h.record, '$.stop_generation') IS NULL
    """, (WORKSPACE_ID, clock.run_id))
    for row in db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'running'
          AND (t.kind = 'decision' OR t.kind GLOB 'decision:*')
    """, (WORKSPACE_ID, clock.run_id)).fetchall():
        task = CaseTask.model_validate_json(row['task_record'])
        _complete(db, clock, case_summary(row), task, 'interrupted', RESTART_DETAIL)
        task = task_record(db, task.id)
        save_task(db, task.model_copy(update={'manager_resume_pending': True, 'wait_condition': RESTART_DETAIL}))
    for row in db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state IN ('ready', 'waiting')
          AND json_extract(t.record, '$.manager_trigger') = 'reconsideration'
          AND json_extract(t.record, '$.manager_resume_pending') IS NOT 1
    """, (WORKSPACE_ID, clock.run_id)).fetchall():
        reconcile_legacy_timer(db, clock, case_summary(row), CaseTask.model_validate_json(row["task_record"]))


def select(proposal, estimates):
    if not isinstance(proposal, ManagerProposal) or proposal.estimate_id not in estimates:
        raise ValueError("Call compare_action_options and copy its exact estimate ID.")
    estimate = estimates[proposal.estimate_id]
    if not proposal.rationale.strip() or not set(proposal.evidence_ids) <= set(estimate.evidence_ids):
        raise ValueError("Provide a rationale and cite only exact IDs from the current estimate.")
    choice = next((item for item in estimate.options if item.id == proposal.option_id), None)
    if choice is None:
        raise ValueError("Use a listed option ID from this estimate.")
    if (choice.kind in ("inspection", "restoration")) != bool(proposal.authorization):
        raise ValueError("Only a field objective takes an authorization. Use null for other options.")
    if choice.kind == "request_evidence" and not proposal.unresolved_questions:
        raise ValueError("Specify the unresolved evidence question.")
    if choice.kind == "close":
        ids = choice.closure_evidence_ids or ()
        if not ids or ids[0] not in proposal.evidence_ids or not set(proposal.evidence_ids) <= set(ids):
            raise ValueError(
                f"Use only the option's closure_evidence_ids and include its first ID (the current verdict). Allowed IDs are {ids}."
            )
    return proposal, estimate, choice


def validate_restoration(db, clock, case, choice, grant):
    if grant is None or not grant.recovery_contract_id:
        raise InspectionRefusal("recovery_contract_required", "Restoration requires a validated preregistered recovery contract.")
    if grant.target_id != choice.target_id or grant.case_revision != case.revision:
        raise InspectionRefusal("superseded", "Restoration must use the current case and exact target footprint.")
    contract = restoration_contract(db, clock, case, grant.recovery_contract_id, grant.target_id, choice.action)
    if choice.action not in RESTORATION_UNITS:
        raise InspectionRefusal("restoration_unavailable", "Restorative execution is unavailable for this action.")
    if choice.recovery_contract_id != contract.id or choice.unavailable_reason:
        raise InspectionRefusal("restoration_unavailable", choice.unavailable_reason or
                                "Choose the enabled exact restoration option from the current comparison.")


def close_case(db, clock, case, task, proposal):
    latest = records(db, case.id)
    record = latest[-1] if latest else None
    if not record or not record.verdict:
        raise InspectionRefusal("closure_held", "A current interpreted recovery verdict is required.")
    interpretation_task_id = f"{record.contract.id}:recovery_interpretation"
    gate = closure_gate(db, clock, SupportedManagerDecision(
        recipient=MANAGER, action="resolve", case_id=case.id, run_id=case.run_id, contract_id=record.contract.id,
        verdict_id=record.verdict.id, interpretation_task_id=interpretation_task_id,
        evidence_ids=proposal.evidence_ids, rationale=proposal.rationale,
    ))
    if not gate.allowed:
        raise InspectionRefusal("closure_held", " ".join(gate.reasons))
    if task.id != f"{record.contract.id}:decision" or task.parent_id != interpretation_task_id:
        raise InspectionRefusal("closure_held", "Only the active decision dependent on this interpretation can close the case.")
    return update_case(db, case, "resolved", case.milestones), record


def commit(db, clock, case, task, result, policy, limits):
    proposal, estimate, choice = result
    if not isinstance(estimate, DecisionEstimate) or estimate.case_revision != case.revision:
        raise InspectionRefusal("superseded", "The estimate belongs to a superseded case revision.")
    failed_source = task.parent_id if task.manager_trigger == "escalation" else task.manager_review_source_id
    if task.manager_trigger == "operator_request":
        previous = review_source(latest_decision(db, case.id))
        if previous and not validated(db, previous):
            failed_source = previous
    if choice.kind in ("inspection", "restoration", "close") and (
        failed_source or not validated(db, f"{case.id}:diagnostic")
        or any(not validated(db, dependency) for dependency in task.dependency_ids)
    ):
        raise InspectionRefusal("failed_prerequisite", "An escalation cannot bypass failed or unvalidated prerequisites.")
    if choice.kind == "restoration":
        validate_restoration(db, clock, case, choice, proposal.authorization)
    assignment = None
    closure = None
    weather_window = None
    due = clock.farm_time + timedelta(minutes=policy.reconsider_minutes)
    trigger_kind = "reconsideration"
    if failed_source:
        due = None
        trigger_kind = "operator_review"
    if choice.kind == "close":
        case, closure = close_case(db, clock, case, task, proposal)
        due = None
        trigger_kind = "closed"
    _complete(db, clock, case, task, "validated", "Farm Manager's scoped decision was committed.")
    if case.category == "weather" and choice.kind in ("wait", "request_evidence"):
        from .weather_replay import start_follow_up

        weather_window = start_follow_up(db, clock, case) if choice.kind == "wait" and not failed_source else None
        if weather_window:
            due = weather_window.expires_at
            trigger_kind = "verification_result"
            case = case_summary(db.execute("SELECT * FROM operational_cases WHERE id = ?", (case.id,)).fetchone())
        else:
            due = None
            trigger_kind = "operator_review"
    elif case.category == "weather" and choice.kind == "escalate":
        due = None
        trigger_kind = "operator_review"
    if choice.kind in ("inspection", "restoration"):
        remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, datetime.now(UTC))
        if min(remaining[key] for key in ("case_starts_remaining", "case_requests_remaining", "case_tools_remaining")) < 3:
            raise InspectionRefusal("case_limit", "The original case allowance cannot complete the required field and review steps.")
        if case.stage != "decision_ready":
            raise InspectionRefusal("failed_prerequisite", "A decision-ready assessment is required to send Field Ops.")
        assignment = authorize_manager_inspection(db, clock, case, task, choice, proposal.authorization)
        case = update_case(db, case, "awaiting_work", case.milestones)
        trigger_kind = "verification_result" if choice.kind == "restoration" else "inspection_result"
        if choice.kind == "restoration":
            due = None
    decision = ManagerDecision(
        **proposal.model_dump(), id=f"{task.id}:result", task_id=task.id, decided_at_farm=clock.farm_time,
        estimate=estimate, chosen=choice, assignment_id=assignment.id if assignment else None,
        next_trigger=DecisionTrigger(kind=trigger_kind, due_at_farm=due,
                                     cadence_version=weather_window.contract.criteria.version if weather_window else policy.version,
                                     reconsider_minutes=weather_window.contract.criteria.expiry_minutes if weather_window
                                     else policy.reconsider_minutes, source_task_id=failed_source),
    )
    db.execute("INSERT INTO manager_decisions VALUES (?, ?, ?, ?)",
               (decision.id, case.id, task.id, decision.model_dump_json()))
    if closure:
        from .outcome_learning import learn_closed_case

        learn_closed_case(db, WORKSPACE_ID, case, closure, decision)
    cancel_reconsiderations(db, clock, case, "Replaced by the latest decision.")
    if due and case.stage != "triage" and (case.category != "weather" or trigger_kind != "verification_result"):
        enqueue(db, clock, case, "reconsideration", decision.id,
                "Reconsider the economic decision using committed evidence and current resource availability.",
                parent=task.id, due=due)
    publish(db, clock, case, task.id, decision.id)


def settle(db, clock, run, trace, code, detail, result, policy):
    scope = run.scope
    if settle_at_boundary(db, clock, scope):
        return
    try:
        case = require_active(db, scope)
    except DiagnosisHalt as exc:
        # Reset and Stop already released their roots. Other supersession
        # may settle only the original still-held root.
        owns_root = db.execute("SELECT 1 FROM platform_clock_hold WHERE workspace_id = ? AND run_id = ? AND root_id = ?",
                               (scope.workspace_id, scope.run_id, scope.root_id)).fetchone()
        if clock.run_id == scope.run_id and owns_root:
            row = db.execute("SELECT * FROM operational_cases WHERE id = ?", (scope.case_id,)).fetchone()
            _complete(db, clock, case_summary(row), task_record(db, scope.task_id), "superseded", str(exc))
        return
    task = task_record(db, scope.task_id)
    if code == "validated" and monotonic() >= run.deadline:
        code, detail = "timeout", "The original Manager decision deadline expired."
    if code == "validated" and result is not None:
        db.execute("SAVEPOINT manager_decision")
        try:
            commit(db, clock, case, task, result, policy, trace.limits)
        except (InspectionRefusal, ValueError) as exc:
            db.execute("ROLLBACK TO manager_decision")
            code, detail = (exc.code if isinstance(exc, InspectionRefusal) else "invalid_output"), str(exc)
        except IntegrityError:
            db.execute("ROLLBACK TO manager_decision")
            code, detail = "assignment_conflict", "A persisted decision or assignment conflicts with this proposal."
        finally:
            db.execute("RELEASE manager_decision")
        if code == "validated":
            return
    db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?", (trace.output or None, scope.root_id))
    _complete(db, clock, case, task, code, detail)
