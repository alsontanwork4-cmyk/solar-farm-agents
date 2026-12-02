from datetime import UTC, datetime
from uuid import uuid4

from .case_contracts import INVESTIGATION_QUESTION_LIMIT, CaseEvidence, CaseTask, OperatorInvestigationRequest
from .case_correlation import CLOSED_STAGES
from .case_store import case_summary, record_candidate
from .case_steering import SteeringRefusal, record_instruction
from .detector import Candidate
from .manager_contracts import ManagerRequest
from .manager_store import request_decision
from .operations_store import ChatError
from .platform_config import DiagnosisHalt


def link_case(db, clock, scope, command, message_id, *, manager_enabled, private=False):
    if not command.case_id and command.intent == "question" and not command.steering:
        return None, None
    if not all(scope.allows(scope.workspace_id, source) for source in ("synthetic-telemetry", "farm-topology")):
        raise ChatError(403, "Case data is outside this persona's source grants.")
    base = (scope.workspace_id, clock.run_id)
    if command.case_id:
        row = db.execute("""
            SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ? AND id = ?
        """, (*base, command.case_id)).fetchone()
        if row is None or (command.asset_id and row["asset_id"] != command.asset_id):
            raise ChatError(404, "Case not found at the requested scope in this replay.")
    else:
        matches = db.execute("""
            SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ? AND asset_id = ?
                AND stage NOT IN ('resolved', 'closed_unresolved')
            ORDER BY last_tick DESC LIMIT 2
        """, (*base, command.asset_id)).fetchall()
        if len(matches) > 1:
            raise ChatError(409, "Select the matching case for this asset.")
        row = matches[0] if matches else None
    case = case_summary(row) if row else None
    if command.intent == "question":
        return case, None
    if case and case.stage in CLOSED_STAGES:
        raise ChatError(409, "The selected case has reached a disposition. Ask a question about its findings.")
    if case:
        active = db.execute("""
            SELECT record FROM case_tasks WHERE case_id = ? AND state IN ('running', 'ready', 'waiting', 'blocked', 'cancelled')
            ORDER BY CASE state WHEN 'running' THEN 0 WHEN 'ready' THEN 1 WHEN 'waiting' THEN 2 ELSE 3 END,
                rowid DESC LIMIT 1
        """, (case.id,)).fetchone()
        if active:
            return case, CaseTask.model_validate_json(active["record"])
    if scope.persona.role != "operator":
        raise ChatError(403, "Starting case work requires the demo operator.")
    # The case has its own public request ID. A DM can link to it in one
    # direction without exposing a transcript ID or wording in the case.
    if private:
        message_id = f"operator_request_{uuid4().hex}"
    if case:
        if not manager_enabled:
            raise ChatError(409, "Case decisions are currently unavailable.")
        try:
            task = request_decision(db, clock, case, ManagerRequest(
                command_id=message_id, run_id=clock.run_id, replay_version=clock.version, case_revision=case.revision,
            ), scope.persona.id)
        except DiagnosisHalt as exc:
            raise ChatError(409, str(exc)) from None
        return case, task
    asset = db.execute("SELECT kind FROM assets WHERE id = ?", (command.asset_id,)).fetchone()
    if asset is None:
        raise ChatError(404, "Asset not found.")
    if asset["kind"] not in ("block", "inverter", "mppt"):
        raise ChatError(422, "Select an instrumented block, inverter or MPPT for a case investigation.")
    evidence = CaseEvidence(
        rule="operator_request", tick=clock.tick, farm_time=clock.farm_time, asset_id=command.asset_id,
        quality="inconclusive", summary="Operator requested investigation. No measured fault is implied.",
        subject=message_id,
    )
    request = OperatorInvestigationRequest(
        message_id=message_id, actor_id=scope.persona.id, asset_id=command.asset_id,
        question="Investigate the selected asset using scoped farm observations." if private
                 else command.text[:INVESTIGATION_QUESTION_LIMIT],
        truncated=not private and len(command.text) > INVESTIGATION_QUESTION_LIMIT,
    )
    case = record_candidate(
        db, clock, Candidate(asset_id=command.asset_id, category="equipment", evidence=[evidence]),
        clock.farm_time, datetime.now(UTC), actor_id=scope.persona.id, causation_id=message_id, operator_request=request,
    )
    if case.stage in CLOSED_STAGES:
        raise ChatError(409, "The matching episode has reached a disposition. Ask about its findings.")
    task = db.execute("SELECT record FROM case_tasks WHERE id = ?", (f"{case.id}:diagnostic",)).fetchone()
    return case, CaseTask.model_validate_json(task["record"])


def steer_case(db, clock, scope, command, message_id, link_case):
    case, _ = link_case(db, clock, scope, command, message_id)
    if case is None:
        raise SteeringRefusal(404, "case_not_found", "Select an existing investigation for this instruction.")
    case, instruction = record_instruction(db, clock, case, scope, message_id, command.steering)
    row = db.execute("""
        SELECT record FROM case_tasks WHERE case_id = ?
        ORDER BY CASE state WHEN 'running' THEN 0 WHEN 'ready' THEN 1 WHEN 'waiting' THEN 2 ELSE 3 END,
        rowid DESC LIMIT 1
    """, (case.id,)).fetchone()
    return case, CaseTask.model_validate_json(row["record"]), instruction.id
