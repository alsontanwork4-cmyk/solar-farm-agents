import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from .case_contracts import CaseHold, CaseTask, TaskOutcome
from .case_store import case_summary, publish_case_event
from .inspection_jobs import InspectionRefusal, authorize_manager_inspection, validated
from .manager_contracts import DecisionEstimate, DecisionTrigger, ManagerDecision, ManagerProposal
from .platform_config import DiagnosisHalt
from .platform_ledger import balances, check_start
from .platform_store import PlatformScope, evidence_window, read_record, save_task, terminate_root
from .recovery_contracts import SupportedManagerDecision
from .recovery_store import (
    RecoveryConflict, authorize_restoration, closure_gate, records, task_record, update_case,
)
from .seed import WORKSPACE_ID

MANAGER = "farm_manager"
MANAGER_EVENT = "case.manager_decision"
OPEN_STAGES = ("investigating", "decision_ready", "awaiting_work", "work_in_progress", "awaiting_verification")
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


def decisions(db, case_id):
    return [read_record(ManagerDecision, row) for row in db.execute(
        "SELECT record FROM manager_decisions WHERE case_id = ? ORDER BY rowid", (case_id,),
    )]


def publish(db, clock, case, task_id, decision_id=None):
    publish_case_event(db, MANAGER_EVENT, case, clock.farm_time, datetime.now(UTC),
                       manager_task_id=task_id, manager_decision_id=decision_id)


def _pending(db, case):
    return db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND (kind = 'decision' OR kind GLOB 'decision:*')
        AND state IN ('ready', 'running') ORDER BY rowid LIMIT 1
    """, (case.id,)).fetchone()


def enqueue(db, clock, case, reason, causation, brief, *, parent=None, due=None):
    task_id = f"{case.id}:manager:{reason}:{sha256(causation.encode()).hexdigest()[:24]}"
    prior = task_record(db, task_id)
    if prior:
        return prior
    validated_dependency = parent and reason != "escalation"
    task = CaseTask(
        id=task_id, case_id=case.id, run_id=clock.run_id, replay_version=clock.version,
        kind="decision", recipient=MANAGER, manager_trigger=reason, causation_id=causation,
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


def request_decision(db, clock, case, request, actor):
    if request.run_id != clock.run_id:
        raise DiagnosisHalt("superseded", "Refresh the replay before requesting a decision.")
    payload = json.dumps([case.id, actor, request.model_dump(mode="json")])
    prior = db.execute("SELECT * FROM manager_commands WHERE run_id = ? AND command_id = ?",
                       (clock.run_id, request.command_id)).fetchone()
    if prior:
        if prior["payload"] != payload:
            raise DiagnosisHalt("superseded", "This command ID belongs to a different decision request.")
        return task_record(db, prior["task_id"])
    if request.replay_version != clock.version or request.case_revision != case.revision:
        raise DiagnosisHalt("superseded", "Refresh the current case and replay revisions.")
    if not validated(db, f"{case.id}:diagnostic") or case.stage not in OPEN_STAGES:
        raise DiagnosisHalt("missing_input", "A validated open case assessment is required before a decision.")
    pending = _pending(db, case)
    task = read_record(CaseTask, pending) if pending else enqueue(
        db, clock, case, "operator_request", request.command_id, f"Case decision requested by demo operator {actor}.",
    )
    db.execute("INSERT INTO manager_commands VALUES (?, ?, ?, ?)", (clock.run_id, request.command_id, task.id, payload))
    return task


def advance_due(db, clock):
    rows = db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'waiting' AND t.kind GLOB 'decision:*'
          AND json_extract(t.record, '$.manager_trigger') = 'reconsideration'
          AND json_extract(t.record, '$.deadline') <= ?
    """, (WORKSPACE_ID, clock.run_id, clock.farm_time.isoformat())).fetchall()
    for row in rows:
        case = case_summary(row)
        task = CaseTask.model_validate_json(row["task_record"])
        if case.stage not in OPEN_STAGES:
            _complete(db, clock, case, task, "superseded", "The decision is no longer open.")
        elif case.stage not in ("awaiting_work", "work_in_progress", "awaiting_verification") and not _pending(db, case):
            save_task(db, task.model_copy(update={"state": "ready", "wait_condition": None}))
            publish(db, clock, case, task.id)


def claim(db, clock, limits):
    if clock.state not in ("running", "finished") or clock.diagnostic_hold_task_id:
        return None
    row = db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'ready'
          AND (t.kind = 'decision' OR t.kind GLOB 'decision:*')
        ORDER BY t.rowid LIMIT 1
    """, (WORKSPACE_ID, clock.run_id)).fetchone()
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
        check_start(db, WORKSPACE_ID, case.budget_id, remaining, limits, now)
    except DiagnosisHalt as exc:
        _complete(db, clock, case, task, exc.code, str(exc))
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
    source = task_record(db, task.parent_id) if task.parent_id else None
    evidence = evidence_window(db, case.id, 4)
    latest = records(db, case.id)
    verification = latest[-1] if latest else None
    assessment = diagnostic.assignee_account if diagnostic else None
    prior_decisions = decisions(db, case.id)
    prior = prior_decisions[-1] if prior_decisions else None
    ids = [source.id if source else diagnostic.id] if source or diagnostic else []
    facts = {
        "case_id": case.id, "case_revision": case.revision, "run_id": clock.run_id, "replay_version": clock.version,
        "context_epoch": clock.context_epoch, "case_stage": case.stage, "asset_id": case.asset_id,
        "farm_time": clock.farm_time.isoformat(), "task_id": task.id, "trigger": task.manager_trigger or "validated Platform",
        "brief": task.brief, "remaining_ai": remaining, "assessment": assessment.findings if assessment else None,
        "hypotheses": [{"cause": item.cause, "state": item.state, "test": item.next_discriminating_test}
                       for item in (assessment.hypotheses if assessment else ())],
        "observations": [{"id": item.id, "summary": item.summary, "quality": item.quality} for item in evidence],
        "holds": [hold.reason for hold in (read_record(CaseHold, row) for row in db.execute(
            "SELECT record FROM case_holds WHERE case_id = ? ORDER BY rowid DESC LIMIT 8", (case.id,),
        )) if hold.released_at is None],
        "prior_decision": {"id": prior.id, "option": prior.option_id, "rationale": prior.rationale,
                           "assignment_id": prior.assignment_id}
        if prior else None,
    }
    if source and source.last_outcome:
        facts["source_outcome"] = source.last_outcome.model_dump(mode="json")
    recent_synthesis = db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND kind GLOB 'inspection_synthesis:*' AND state = 'done'
        AND json_extract(record, '$.last_outcome.status') = 'validated_success' ORDER BY rowid DESC LIMIT 1
    """, (case.id,)).fetchone()
    if recent_synthesis and (synthesis := read_record(CaseTask, recent_synthesis)).inspection_account:
        report = synthesis.inspection_account
        facts["inspection_synthesis"] = {"evidence_id": report.evidence_id, "observation": report.observation,
                                         "limitations": report.limitations, "next_evidence": report.next_evidence}
        ids.append(report.evidence_id)
    if verification and verification.verdict and verification.interpretation:
        facts["verification"] = {
            "contract_id": verification.contract.id, "verdict_id": verification.verdict.id,
            "verdict": verification.verdict.window.status, "footprint": verification.contract.draft.asset_id,
            "evidence_ids": verification.interpretation.evidence_ids,
        }
        ids.extend([verification.verdict.id, *verification.interpretation.evidence_ids])
    elif verification:
        facts["recovery_contract"] = {"id": verification.contract.id, "state": verification.state,
                                      "footprint": verification.contract.draft.asset_id}
    ids.extend(item.id for item in evidence)
    facts["evidence_ids"] = list(dict.fromkeys(ids))
    checkpoint = json.dumps(facts, separators=(",", ":"))
    save_task(db, task.model_copy(update={"state": "running", "checkpoint": checkpoint, "replay_version": clock.version,
                                          "deadline": now + timedelta(seconds=limits.root_seconds)}))
    publish(db, clock, case, task.id)
    return ManagerRun(scope, checkpoint, monotonic() + limits.root_seconds, tuple(facts["evidence_ids"]))


def require_active(db, scope):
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
    return case_summary(row)


def _complete(db, clock, case, task, code, detail):
    status, state = {
        "validated": ("validated_success", "done"), "timeout": ("timed_out", "blocked"),
        "invalid_output": ("unvalidated", "blocked"), "stopped": ("cancelled", "cancelled"),
        "superseded": ("cancelled", "cancelled"), "interrupted": ("cancelled", "blocked"),
    }.get(code, ("failed", "blocked"))
    save_task(db, task.model_copy(update={"state": state, "wait_condition": None,
        "last_outcome": TaskOutcome(code=code, detail=detail, status=status, recorded_at=datetime.now(UTC)),
    }))
    terminate_root(db, task.id, code)
    if code != "validated":
        publish(db, clock, case, task.id)


def stop(db, clock, case, request):
    task = task_record(db, request.task_id)
    if not task or task.case_id != case.id or task.run_id != request.run_id or task.run_id != clock.run_id or task.kind != "decision":
        return None
    if task.state == "cancelled":
        return task
    if task.state not in ("ready", "running", "waiting"):
        raise DiagnosisHalt("superseded", "There is no pending Manager decision to stop.")
    _complete(db, clock, case, task, "stopped", "Farm Manager decision stopped by the operator.")
    return task_record(db, task.id)


def recover(db, clock):
    for row in db.execute("""
        SELECT c.*, t.record AS task_record FROM case_tasks t JOIN operational_cases c ON c.id = t.case_id
        WHERE c.workspace_id = ? AND c.run_id = ? AND t.state = 'running'
          AND (t.kind = 'decision' OR t.kind GLOB 'decision:*')
    """, (WORKSPACE_ID, clock.run_id)).fetchall():
        _complete(db, clock, case_summary(row), CaseTask.model_validate_json(row["task_record"]), "interrupted",
                  "The server restarted during Manager reasoning. An explicit operator request is required.")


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
    return proposal, estimate, choice


def validate_restoration(db, clock, case, choice, grant):
    if grant is None or not grant.recovery_contract_id:
        raise InspectionRefusal("recovery_contract_required", "Restoration requires a validated preregistered recovery contract.")
    if grant.target_id != choice.target_id or grant.case_revision != case.revision:
        raise InspectionRefusal("superseded", "Restoration must use the current case and exact target footprint.")
    try:
        contract = authorize_restoration(db, clock, case.run_id, grant.recovery_contract_id, grant.target_id)
        if contract.case_id != case.id:
            raise RecoveryConflict("The recovery contract belongs to a different case.")
    except RecoveryConflict as exc:
        raise InspectionRefusal("recovery_contract_required", str(exc)) from exc
    raise InspectionRefusal("restoration_unavailable", "Restorative execution is unavailable in this build.")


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
    return update_case(db, case, "resolved", case.milestones)


def commit(db, clock, case, task, result, policy, limits):
    proposal, estimate, choice = result
    if not isinstance(estimate, DecisionEstimate) or estimate.case_revision != case.revision:
        raise InspectionRefusal("superseded", "The estimate belongs to a superseded case revision.")
    if choice.kind in ("inspection", "restoration", "close") and (
        task.manager_trigger == "escalation" or not validated(db, f"{case.id}:diagnostic")
        or any(not validated(db, dependency) for dependency in task.dependency_ids)
    ):
        raise InspectionRefusal("failed_prerequisite", "An escalation cannot bypass failed or unvalidated prerequisites.")
    if choice.kind == "restoration":
        validate_restoration(db, clock, case, choice, proposal.authorization)
    assignment = None
    due = clock.farm_time + timedelta(minutes=policy.reconsider_minutes)
    trigger_kind = "reconsideration"
    if choice.kind == "close":
        case = close_case(db, clock, case, task, proposal)
        due = None
        trigger_kind = "closed"
    _complete(db, clock, case, task, "validated", "Farm Manager's scoped decision was committed.")
    if choice.kind == "inspection":
        remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, datetime.now(UTC))
        if min(remaining[key] for key in ("case_starts_remaining", "case_requests_remaining", "case_tools_remaining")) < 3:
            raise InspectionRefusal("case_limit", "The original case allowance cannot complete the three inspection steps.")
        if case.stage != "decision_ready":
            raise InspectionRefusal("failed_prerequisite", "A decision-ready assessment is required to send Field Ops.")
        assignment = authorize_manager_inspection(db, clock, case, task, choice, proposal.authorization)
        case = update_case(db, case, "awaiting_work", case.milestones)
        trigger_kind = "inspection_result"
    decision = ManagerDecision(
        **proposal.model_dump(), id=f"{task.id}:result", task_id=task.id, decided_at_farm=clock.farm_time,
        estimate=estimate, chosen=choice, assignment_id=assignment.id if assignment else None,
        next_trigger=DecisionTrigger(kind=trigger_kind, due_at_farm=due, cadence_version=policy.version,
                                     reconsider_minutes=policy.reconsider_minutes),
    )
    db.execute("INSERT INTO manager_decisions VALUES (?, ?, ?, ?)",
               (decision.id, case.id, task.id, decision.model_dump_json()))
    for row in db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ? AND state IN ('ready', 'waiting')
        AND json_extract(record, '$.manager_trigger') = 'reconsideration'
    """, (case.id,)).fetchall():
        _complete(db, clock, case, read_record(CaseTask, row), "superseded", "Replaced by the latest decision.")
    if due and case.stage != "triage":
        enqueue(db, clock, case, "reconsideration", decision.id,
                "Reconsider the economic decision using committed evidence and current resource availability.",
                parent=task.id, due=due)
    publish(db, clock, case, task.id, decision.id)


def settle(db, clock, run, trace, code, detail, result, policy):
    scope = run.scope
    try:
        case = require_active(db, scope)
    except DiagnosisHalt:
        # Reset and Stop already released their roots. Other supersession
        # may settle only the original still-held root.
        if clock.run_id == scope.run_id and clock.diagnostic_hold_task_id == scope.task_id:
            row = db.execute("SELECT * FROM operational_cases WHERE id = ?", (scope.case_id,)).fetchone()
            _complete(db, clock, case_summary(row), task_record(db, scope.task_id), "superseded",
                      "The replay or case changed during Manager reasoning.")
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
        finally:
            db.execute("RELEASE manager_decision")
        if code == "validated":
            return
    db.execute("UPDATE platform_roots SET partial_output = ? WHERE id = ?", (trace.output or None, scope.root_id))
    _complete(db, clock, case, task, code, detail)
