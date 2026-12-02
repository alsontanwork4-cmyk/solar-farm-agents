"""Versioned human directions and the shared, privacy-filtered decision record."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from .case_contracts import CaseHold
from .case_correlation import CLOSED_STAGES
from .case_holds import active_holds, apply_hold, release_hold
from .case_store import case_summary, publish_case_event
from .platform_config import DiagnosisHalt
from .steering_contracts import (
    ControlReceipt, DecisionOption, HumanInstruction, OperatorRequest, SteeringAudit, SteeringFailure,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS case_instructions (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    message_id TEXT NOT NULL UNIQUE REFERENCES conversation_turns(id) DEFERRABLE INITIALLY DEFERRED,
    request_id TEXT,
    record TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS instructions_by_case ON case_instructions(case_id);
CREATE TABLE IF NOT EXISTS case_operator_requests (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    record TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_operator_request ON case_operator_requests(case_id)
    WHERE json_extract(record, '$.state') = 'pending';
CREATE TABLE IF NOT EXISTS case_steering_audit (
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    revision INTEGER NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY (case_id, revision)
);
CREATE TABLE IF NOT EXISTS case_control_commands (
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    actor_id TEXT NOT NULL,
    command_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    receipt TEXT NOT NULL,
    PRIMARY KEY (case_id, actor_id, command_id)
);
CREATE TABLE IF NOT EXISTS case_policy_caps (
    budget_id TEXT NOT NULL,
    ceiling TEXT NOT NULL,
    amount INTEGER NOT NULL,
    PRIMARY KEY (budget_id, ceiling)
);
CREATE TABLE IF NOT EXISTS case_task_suspensions (
    stop_id TEXT NOT NULL REFERENCES case_holds(id),
    task_id TEXT NOT NULL REFERENCES case_tasks(id),
    prior_state TEXT NOT NULL,
    PRIMARY KEY (stop_id, task_id)
);
"""

OPTIONS = [
    DecisionOption(id="clean", label="Consider cleaning",
                   consequence="Manager may assess cleaning under the existing assignment and verification gates."),
    DecisionOption(id="wait", label="Wait",
                   consequence="Pause new field work and closure while committed outcomes can still be recorded."),
    DecisionOption(id="cancel", label="Cancel request",
                   consequence="Discard the competing directions and keep any earlier committed direction."),
]

LINKED_CHAT = "json_extract(conversation_turns.accepted, '$.case_id')"
CASE_REQUESTS = """
    SELECT r.record FROM case_operator_requests r
    WHERE r.case_id = :case_id OR r.id IN (
        SELECT json_extract(h.record, '$.causation_id') FROM case_holds h
        WHERE h.case_id = :case_id AND json_extract(h.record, '$.kind') = 'instruction_conflict'
    )
    ORDER BY r.rowid
"""


class SteeringRefusal(Exception):
    def __init__(self, status, code, message, *, case=None, clock=None, holds=()):
        super().__init__(message)
        self.status = status
        self.error = SteeringFailure(
            code=code, message=message, case_revision=case.revision if case else None,
            steering_revision=case.steering_revision if case else None,
            replay_version=clock.version if clock else None, hold_ids=[hold.id for hold in holds],
        )


def check_version(case, clock, command):
    if command.run_id != clock.run_id or command.replay_version != clock.version:
        raise SteeringRefusal(409, "stale_replay", "Refresh the replay and review the command before retrying.",
                              case=case, clock=clock)
    if (command.case_revision, command.steering_revision) != (case.revision, case.steering_revision):
        raise SteeringRefusal(409, "stale_case", "Refresh the case and review the current directions before retrying.",
                              case=case, clock=clock)
    if case.stage in CLOSED_STAGES:
        raise SteeringRefusal(409, "case_closed", "The case has reached a disposition.", case=case, clock=clock)


def save_case(db, case, **changes):
    case = case.model_copy(update=changes)
    db.execute("UPDATE operational_cases SET record = ? WHERE id = ?", (case.model_dump_json(), case.id))
    return case


def audit(db, clock, case, kind, actor, subject, **details):
    case = save_case(db, case, steering_revision=case.steering_revision + 1)
    event = SteeringAudit(revision=case.steering_revision, kind=kind, actor_id=actor, at=datetime.now(UTC),
                          subject_id=subject, assignment_revision=case.assignment_revision, **details)
    db.execute("INSERT INTO case_steering_audit VALUES (?, ?, ?)", (case.id, event.revision, event.model_dump_json()))
    kind = "case.operator_request" if kind == "operator_request" else "case.steering_changed"
    publish_case_event(db, kind, case, clock.farm_time, event.at, steering_revision=case.steering_revision,
                       assignment_revision=case.assignment_revision)
    return case, event


def operator_requests(db, case_id):
    return [OperatorRequest.model_validate_json(row[0]) for row in db.execute(CASE_REQUESTS, {"case_id": case_id})]


def projection(db, case):
    requests = operator_requests(db, case.id)
    instructions = db.execute("""
        SELECT record FROM case_instructions WHERE case_id = :case_id
        OR request_id IN (SELECT value FROM json_each(:requests))
        ORDER BY rowid
    """, {"case_id": case.id, "requests": json.dumps([request.id for request in requests])})
    audit_rows = db.execute("SELECT record FROM case_steering_audit WHERE case_id = ? ORDER BY revision", (case.id,))
    return {
        "instructions": [HumanInstruction.model_validate_json(row[0]) for row in instructions],
        "operator_requests": requests,
        "steering_audit": [SteeringAudit.model_validate_json(row[0]) for row in audit_rows],
        "ai_cap_microusd": policy_cap(db, case.budget_id, "case_ai_microusd"),
    }


def policy_cap(db, budget_id, ceiling):
    row = db.execute("SELECT amount FROM case_policy_caps WHERE budget_id = ? AND ceiling = ?",
                     (budget_id, ceiling)).fetchone()
    return row[0] if row else None


def committed_direction(db, case_id):
    row = db.execute("SELECT * FROM operational_cases WHERE id = ?", (case_id,)).fetchone()
    if row:
        case = case_summary(row)
        return {
            "assignment_revision": case.assignment_revision, "operator_direction": case.operator_direction,
            "operator_direction_id": case.operator_direction_id,
        }
    return None


def pending_request(db, case_id):
    # A matching episode can inherit the hold's original request ID.
    return next((request for request in operator_requests(db, case_id) if request.state == "pending"), None)


def pending_rows(db, case_id):
    return db.execute("""
        SELECT record FROM case_instructions WHERE case_id = ? AND json_extract(record, '$.state') = 'pending'
        ORDER BY rowid
    """, (case_id,)).fetchall()


def require_boundary(db, case_id):
    if case_id and db.execute("""
        SELECT 1 FROM case_instructions WHERE case_id = ? AND json_extract(record, '$.state') = 'pending' LIMIT 1
    """, (case_id,)).fetchone():
        raise DiagnosisHalt("superseded", "A human direction is queued for this case. Refresh the assignment.")


def active_roots(db, case_id):
    return db.execute(f"""
        SELECT p.id, t.id AS task_id, t.kind FROM platform_roots p
        JOIN platform_clock_hold h ON h.root_id = p.id JOIN case_tasks t ON t.id = p.task_id
        LEFT JOIN conversation_turns ON conversation_turns.task_id = t.id AND t.kind = 'group_chat'
        WHERE p.outcome IS NULL AND (t.case_id = ? OR {LINKED_CHAT} = ?)
    """, (case_id, case_id)).fetchall()


def change_instruction(db, clock, case, item, state, detail):
    item = item.model_copy(update={
        "state": state, "detail": detail,
        "assignment_revision": case.assignment_revision if state == "applied" else item.assignment_revision,
    })
    db.execute("UPDATE case_instructions SET record = ? WHERE id = ?", (item.model_dump_json(), item.id))
    case, _ = audit(db, clock, case, "instruction_state", item.actor_id, item.id, instruction=item)
    return case


def record_instruction(db, clock, case, scope, message_id, command):
    check_version(case, clock, command)
    actor = scope.persona.id
    previous = db.execute("""
        SELECT record FROM case_instructions WHERE case_id = ? AND request_id IS NULL
        AND json_extract(record, '$.actor_id') = ?
        AND json_extract(record, '$.state') IN ('pending', 'applied', 'acknowledged')
        AND json_extract(record, '$.direction') <> 'clarify' ORDER BY rowid DESC LIMIT 1
    """, (case.id, actor)).fetchone()
    if previous and command.direction != "clarify":
        prior = HumanInstruction.model_validate_json(previous[0])
        case = change_instruction(db, clock, case, prior, "superseded", "Replaced by a later direction from its author.")
    clear = command.direction != "clarify"
    effective = clear and actor == "alice" and command.direction != case.operator_direction
    if effective:
        state, detail = "pending", "Queued for the next model or tool boundary."
    elif clear:
        state, detail = "acknowledged", "Direction recorded. The current assignment remains in effect."
    else:
        state, detail = "rejected", "Clarification is needed. Select Clean or Wait to give an operational direction."
    item = HumanInstruction(
        id=f"instruction_{uuid4().hex}", actor_id=actor, asset_id=case.asset_id, direction=command.direction,
        state=state, detail=detail, submitted_at=datetime.now(UTC), submitted_against=command.case_revision,
    )
    db.execute("INSERT INTO case_instructions VALUES (?, ?, ?, NULL, ?)",
               (item.id, case.id, message_id, item.model_dump_json()))
    case, _ = audit(db, clock, case, "instruction_submitted", actor, item.id, instruction=item)
    if not clear:
        return case, item
    case = detect_conflict(db, clock, case)
    if not active_roots(db, case.id):
        case = apply_instructions(db, clock, case)
    return case, item


def detect_conflict(db, clock, case):
    request = pending_request(db, case.id)
    candidates = db.execute("""
        SELECT id, json_extract(record, '$.actor_id') AS actor, json_extract(record, '$.direction') AS direction
        FROM case_instructions WHERE case_id = ? AND request_id IS NULL
        AND json_extract(record, '$.state') IN ('applied', 'pending', 'acknowledged')
        AND json_extract(record, '$.direction') <> 'clarify'
        ORDER BY rowid
    """, (case.id,)).fetchall()
    if not request and (len({row["actor"] for row in candidates}) < 2
                        or len({row["direction"] for row in candidates}) < 2):
        return case
    ids = [*(request.instruction_ids if request else ()), *(row["id"] for row in candidates)]
    if request:
        if ids == request.instruction_ids:
            return case
        request = request.model_copy(update={"revision": request.revision + 1, "instruction_ids": ids})
    else:
        request = OperatorRequest(id=f"operator_{uuid4().hex}", state="pending", revision=1,
                                  reason="Teammates requested competing field directions for this investigation.",
                                  options=OPTIONS, instruction_ids=ids, created_at=datetime.now(UTC))
        apply_hold(db, case.id, CaseHold(
            id=f"{request.id}:conflict", kind="instruction_conflict", actor_id="system", causation_id=request.id,
            reason=request.reason, clearing_condition="Operator Alice must explicitly answer or cancel this request.",
            applied_at=clock.farm_time,
        ))
    db.execute("""
        INSERT INTO case_operator_requests VALUES (?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET record = excluded.record
    """, (request.id, case.id, request.model_dump_json()))
    db.executemany("UPDATE case_instructions SET request_id = ? WHERE id = ?",
                   [(request.id, row["id"]) for row in candidates])
    case, _ = audit(db, clock, case, "operator_request", "system", request.id, request=request)
    return case


def apply_instructions(db, clock, case):
    items = [HumanInstruction.model_validate_json(row[0]) for row in pending_rows(db, case.id)]
    if not items:
        return case
    conflict = pending_request(db, case.id)
    effective = next((item for item in items if item.actor_id == "alice"), None) if not conflict else None
    if effective:
        case = save_case(db, case, assignment_revision=case.assignment_revision + 1, revision=case.revision + 1,
                         operator_direction=effective.direction, operator_direction_id=effective.id)
    for item in items:
        if item == effective:
            case = change_instruction(db, clock, case, item, "applied",
                                      "Committed at a safe boundary. Existing assignment and verification requirements apply.")
        else:
            detail = ("Recorded for Operator Alice’s decision." if conflict else
                      "Direction recorded. The current assignment remains in effect.")
            case = change_instruction(db, clock, case, item, "acknowledged", detail)
    if effective is None:
        return case
    from .case_control import retire_unbooked_orders

    return retire_unbooked_orders(db, clock, case)


def acknowledge_idle(db, clock, case_id=None):
    rows = db.execute("""
        SELECT DISTINCT c.* FROM operational_cases c JOIN case_instructions i ON i.case_id = c.id
        WHERE c.run_id = ? AND (? IS NULL OR c.id = ?) AND json_extract(i.record, '$.state') = 'pending'
    """, (clock.run_id, case_id, case_id)).fetchall()
    for row in rows:
        if not active_roots(db, row["id"]):
            apply_instructions(db, clock, case_summary(row))


def answer(db, clock, case, actor, command):
    request = pending_request(db, case.id)
    if not request or (request.id, request.revision) != (command.request_id, command.request_revision):
        raise SteeringRefusal(409, "stale_operator_request", "Refresh and review the current operator request.",
                              case=case, clock=clock)
    from .case_control import interrupt_for_steering, retire_unbooked_orders

    case = interrupt_for_steering(db, clock, case, decision=True)
    changes = {"assignment_revision": case.assignment_revision + 1, "revision": case.revision + 1}
    if command.choice != "cancel":
        changes["operator_direction"] = command.choice
        changes["operator_direction_id"] = request.id
    case = save_case(db, case, **changes)
    request = request.model_copy(update={
        "state": "cancelled" if command.choice == "cancel" else "answered",
        "revision": request.revision + 1, "choice": command.choice, "decided_by": actor,
        "decided_at": datetime.now(UTC), "assignment_revision": case.assignment_revision,
    })
    db.execute("UPDATE case_operator_requests SET record = ? WHERE id = ?", (request.model_dump_json(), request.id))
    for hold in active_holds(db, case.id):
        if hold.kind == "instruction_conflict" and hold.causation_id == request.id:
            release_hold(db, hold, clock)
    case = retire_unbooked_orders(db, clock, case)
    return audit(db, clock, case, "operator_decision", actor, request.id, request=request)


def change_cap(db, clock, case, actor, command, limits):
    previous = policy_cap(db, case.budget_id, command.ceiling)
    if previous is None:
        previous = case.physical_cap_usd if command.ceiling == "physical_usd" else limits.case_microusd
    if command.amount <= previous:
        raise SteeringRefusal(409, "cap_not_increased", "Enter a ceiling above the current case cap.",
                              case=case, clock=clock)
    db.execute("""
        INSERT INTO case_policy_caps VALUES (?, ?, ?)
        ON CONFLICT(budget_id, ceiling) DO UPDATE SET amount = excluded.amount
    """, (case.budget_id, command.ceiling, command.amount))
    if command.ceiling == "physical_usd":
        case = save_case(db, case, physical_cap_usd=command.amount)
    release_funded_holds(db, clock, case, command.ceiling, limits)
    return audit(db, clock, case, "cap_increase", actor, case.budget_id, ceiling=command.ceiling,
                 previous_amount=previous, amount=command.amount)


def release_funded_holds(db, clock, case, ceiling, limits):
    from .case_control import fund_suspended_step
    from .inspection_jobs import load_assignment, physical_balances
    from .platform_ledger import balances, check_start_budget
    from .recovery_store import task_record
    from .seed import WORKSPACE_ID

    for hold in active_holds(db, case.id):
        if hold.kind != "budget":
            continue
        task = task_record(db, hold.causation_id)
        if ceiling == "case_ai_microusd" and hold.limit_code == "case_limit" and hold.required_microusd:
            now = datetime.now(UTC)
            remaining = balances(db, WORKSPACE_ID, case.budget_id, limits, now)
            try:
                check_start_budget(db, WORKSPACE_ID, case.budget_id, remaining, limits, now,
                                   resuming=bool(task and task.case_id == case.id and task.checkpoint),
                                   required=hold.required_microusd)
            except DiagnosisHalt:
                continue
            funded = True
        elif ceiling == "physical_usd" and hold.limit_code == "physical_budget" and task and task.kind == "inspection_order":
            assignment = load_assignment(db, task.id.removesuffix(":inspection_order"))
            funded = min(physical_balances(db, clock, case, except_assignment=assignment.id)[:2]) >= assignment.cost_cap_usd
        else:
            funded = False
        if funded:
            release_hold(db, hold, clock)
            if hold.required_microusd:
                fund_suspended_step(db, clock, case, task)


def command_once(db, clock, scope, case_id, operation, command, execute):
    actor = scope.persona.id
    if operation != "stop" and (actor != "alice" or scope.persona.role != "operator"):
        raise SteeringRefusal(403, "operator_required", "Only Operator Alice can perform this case control.")
    row = db.execute("SELECT * FROM operational_cases WHERE id = ? AND workspace_id = ? AND run_id = ?",
                     (case_id, scope.workspace_id, clock.run_id)).fetchone()
    if row is None:
        raise SteeringRefusal(404, "case_not_found", "Select a case in the current replay.")
    case = case_summary(row)
    key = (case_id, actor, command.command_id)
    payload = json.dumps([operation, command.model_dump(mode="json")])
    prior = db.execute("""
        SELECT payload, receipt FROM case_control_commands WHERE case_id = ? AND actor_id = ? AND command_id = ?
    """, key).fetchone()
    if prior:
        if prior["payload"] != payload:
            raise SteeringRefusal(409, "command_reused", "Use a new command ID for a changed payload.",
                                  case=case, clock=clock)
        return ControlReceipt.model_validate_json(prior["receipt"])
    check_version(case, clock, command)
    case, event = execute(db, clock, case, actor, command)
    receipt = ControlReceipt(case_id=case.id, case_revision=case.revision, steering_revision=case.steering_revision,
                             assignment_revision=case.assignment_revision, audit=event)
    db.execute("INSERT INTO case_control_commands VALUES (?, ?, ?, ?, ?)", (*key, payload, receipt.model_dump_json()))
    return receipt
