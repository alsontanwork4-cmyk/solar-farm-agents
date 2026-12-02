"""Record deterministic outcomes only at the validated Manager closure boundary."""

from .case_contracts import CaseEvidence
from .inspection_jobs_contracts import InspectionJob
from .recovery_store import weather_episode
from .role_memory import ROLE_IDS, TEMPLATE_VERSION, OutcomePayload, append_outcome


def learn_closed_case(db, workspace_id, case, record):
    payload = closed_outcome(db, case, record)
    roles = ROLE_IDS if record.service else ROLE_IDS[:2]
    for role in roles:
        append_outcome(db, workspace_id, role, case.id, payload)


def closed_outcome(db, case, record):
    contract, verdict = record.contract, record.verdict
    window = verdict.window
    is_recovery = window.status == "recovered"
    if (case.stage != "resolved" or (case.id, case.run_id, case.asset_id) != (
            contract.case_id, contract.run_id, contract.draft.asset_id)
            or verdict.trigger != "ready" or not record.interpretation
            or window.status not in ("recovered", "consistent")):
        return None
    start = next((item for row in db.execute("""
        SELECT record FROM case_evidence WHERE case_id = ? AND tick = ? ORDER BY asset_id, rule
    """, (case.id, case.onset_tick))
        if (item := CaseEvidence.model_validate_json(row["record"])).samples and item.quality == "usable"), None)
    pre = [row.sample for row in contract.pre_evidence if row.pi is not None]
    post = [row.sample for row in window.post_evidence if row.pi is not None]
    if not start or not post or (is_recovery and not pre):
        return None
    evidence_ids = [start.id, contract.id, verdict.id, window.calculation.id, *record.interpretation.evidence_ids]
    # The immutable contract and verdict retain the full qualification records.
    # Refer to all credited samples and the sources behind them by ID.
    evidence_ids += [sample.id for sample in (*pre, *post)]
    evidence_ids += [check.evidence_id for check in window.checks]
    if record.pre_effect:
        evidence_ids.append(record.pre_effect.id)
    footprint = [case.asset_id]
    action = "no_repair"
    if record.service:
        row = db.execute("SELECT record FROM inspection_jobs WHERE id = ? AND case_id = ? AND run_id = ?",
                         (record.service.id, case.id, case.run_id)).fetchone()
        if row is None:
            return None
        job = InspectionJob.model_validate_json(row["record"])
        if (not is_recovery or job.status != "completed" or job.target_id != case.asset_id
                or job.recovery_contract_id != contract.id or job.returned_at_farm != record.service.returned_to_service_at):
            return None
        action = job.quote.inspection_type
        evidence_ids.append(job.id)
    elif is_recovery:
        return None
    elif episode := weather_episode(db, case):
        footprint = episode.affected_blocks
        evidence_ids.append(episode.id)
    limitations = [*contract.limitations, *window.limitations]
    if is_recovery:
        limitations.append("Production recovered at the verified footprint. Cause attribution remains inconclusive.")
    return OutcomePayload(
        case_id=case.id, run_id=case.run_id, asset_id=case.asset_id, affected_footprint=footprint,
        contract_id=contract.id, verdict_id=verdict.id,
        action=action, result=window.status, cause_status="inconclusive" if is_recovery else "supported",
        verified_at=verdict.verified_at.isoformat(), evidence_ids=list(dict.fromkeys(evidence_ids)),
        source_ids=["synthetic-telemetry"], configuration={
            "template": TEMPLATE_VERSION, "detector": case.rules_version, "reference": case.reference_version,
            "calculation": contract.calculation_version, "calibration": contract.draft.calibration,
        }, calculation=window.calculation, limitations=list(dict.fromkeys(limitations)),
    )
