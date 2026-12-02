"""Record deterministic outcomes only at the validated Manager closure boundary."""

from .case_contracts import CaseEvidence, Hypothesis
from .inspection_jobs import validated
from .inspection_jobs_contracts import InspectionJob
from .recovery_checks import electrical_return_evidence
from .recovery_store import INTERPRETATION, task_id, weather_episode
from .role_memory import ROLE_IDS, TEMPLATE_VERSION, OutcomeCause, OutcomePayload, append_outcome


def learn_closed_case(db, workspace_id, case, record, decision):
    payload = closed_outcome(db, case, record, decision)
    roles = ROLE_IDS if record.service else ROLE_IDS[:2]
    for role in roles:
        append_outcome(db, workspace_id, role, case.id, payload)


def recorded_causes(db, case):
    diagnostic_id = f"{case.id}:diagnostic"
    if not validated(db, diagnostic_id):
        return []
    attributions = []
    for row in db.execute("""
        SELECT record FROM case_hypotheses WHERE case_id = ? AND id GLOB ? ORDER BY id
    """, (case.id, f"{diagnostic_id}:hypothesis:*")):
        hypothesis = Hypothesis.model_validate_json(row["record"])
        if (hypothesis.author_id != "platform_engineer" or hypothesis.asset_id != case.asset_id
                or hypothesis.state not in ("supported", "inconclusive")
                or not (hypothesis.evidence_for or hypothesis.evidence_against)):
            continue
        attributions.append(OutcomeCause(
            hypothesis_id=hypothesis.id, diagnostic_task_id=diagnostic_id,
            author_id=hypothesis.author_id, revision=hypothesis.revision, disposition=hypothesis.state,
            evidence_for=hypothesis.evidence_for, evidence_against=hypothesis.evidence_against,
        ))
    return attributions


def closed_outcome(db, case, record, decision):
    contract, verdict = record.contract, record.verdict
    window = verdict.window
    is_recovery = window.status == "recovered"
    if (case.stage != "resolved" or (case.id, case.run_id, case.asset_id) != (
            contract.case_id, contract.run_id, contract.draft.asset_id)
            or verdict.trigger != "ready" or not record.interpretation
            or window.status not in ("recovered", "consistent")):
        return None
    origin = [item for row in db.execute("""
        SELECT record FROM case_evidence WHERE case_id = ? AND tick = ? ORDER BY asset_id, rule
    """, (case.id, case.onset_tick))
        if (item := CaseEvidence.model_validate_json(row["record"])).samples and item.quality == "usable"]
    pre = [row.sample for row in contract.pre_evidence if row.pi is not None]
    post = [row.sample for row in window.post_evidence if row.pi is not None]
    if not origin or not post or (is_recovery and not pre):
        return None
    interpretation_task_id = task_id(contract.id, INTERPRETATION)
    evidence_ids = [*(item.id for item in origin), contract.id, verdict.id, window.calculation.id,
                    interpretation_task_id, decision.task_id, decision.id,
                    *record.interpretation.evidence_ids, *decision.evidence_ids]
    evidence_ids += [link.sample_id for item in origin for link in item.samples]
    # The immutable contract and verdict retain the full qualification records.
    # Refer to all credited samples and the sources behind them by ID.
    evidence_ids += [sample.id for sample in (*pre, *post)]
    evidence_ids += [identifier for check in window.checks for identifier in (check.id, check.evidence_id)]
    if record.pre_effect:
        evidence_ids.append(record.pre_effect.id)
    footprint = [case.asset_id]
    action = "no_repair"
    service_target_id = None
    if record.service:
        row = db.execute("SELECT record FROM inspection_jobs WHERE id = ? AND case_id = ? AND run_id = ?",
                         (record.service.id, case.id, case.run_id)).fetchone()
        if row is None:
            return None
        job = InspectionJob.model_validate_json(row["record"])
        if (not is_recovery or job.status != "completed" or job.target_id != record.service.asset_id
                or job.recovery_contract_id != contract.id or job.returned_at_farm != record.service.returned_to_service_at):
            return None
        if contract.draft.service_target:
            returned = electrical_return_evidence(db, contract, record.service)
            if not returned or returned[1] not in window.checks:
                return None
            evidence_ids.append(job.evidence.id)
        elif job.target_id != case.asset_id:
            return None
        action = job.quote.inspection_type
        service_target_id = job.target_id
        evidence_ids.append(job.id)
    elif is_recovery:
        return None
    elif episode := weather_episode(db, case):
        footprint = episode.affected_blocks
        evidence_ids.append(episode.id)
    limitations = [*contract.limitations, *window.limitations]
    attributions = recorded_causes(db, case)
    supports_cause = any(item.disposition == "supported" and item.evidence_for and not item.evidence_against
                         for item in attributions)
    cause_status = "supported" if supports_cause or record.interpretation.finding == "normalized_consistency" else "inconclusive"
    for attribution in attributions:
        evidence_ids.extend((attribution.hypothesis_id, *attribution.evidence_for, *attribution.evidence_against))
    if is_recovery:
        limitations.append("Production recovered at the verified footprint. Causal dispositions reflect separate diagnostic evidence.")
    return OutcomePayload(
        case_id=case.id, run_id=case.run_id, asset_id=case.asset_id, affected_footprint=footprint,
        contract_id=contract.id, verdict_id=verdict.id,
        interpretation_task_id=interpretation_task_id, closure_task_id=decision.task_id, closure_decision_id=decision.id,
        action=action, service_target_id=service_target_id, result=window.status,
        cause_status=cause_status, cause_attributions=attributions,
        verified_at=verdict.verified_at.isoformat(), evidence_ids=list(dict.fromkeys(evidence_ids)),
        observation_source_ids=list(dict.fromkeys(source.id for source in contract.sources)),
        source_ids=["synthetic-telemetry"], configuration={
            "template": TEMPLATE_VERSION, "detector": case.rules_version, "reference": case.reference_version,
            "calculation": contract.calculation_version, "calibration": contract.draft.calibration,
        }, calculation=window.calculation, limitations=list(dict.fromkeys(limitations)),
    )
