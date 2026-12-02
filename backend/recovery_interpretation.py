"""Build and validate the bounded Platform interpretation of an immutable verdict."""

from .recovery_contracts import RecoveryInterpretation
from .recovery_numerics import eligible
from .sensor_observations import SENSOR_MEASUREMENT


def pre_effect_context(record):
    if record.pre_effect is None:
        return None
    evidence = record.pre_effect
    return {
        **evidence.model_dump(mode="json", exclude={"evidence", "support_sample_ids"}),
        "support_sample_ids": evidence.support_sample_ids[:3],
    }


def checkpoint_for(record, case_asset):
    contract, verdict = record.contract, record.verdict
    window = verdict.window
    qualified = eligible(window.post_evidence)
    failures = [check for check in window.checks if check.outcome == "fail"]
    missing_checks = set(contract.component_checks) - {check.check for check in window.checks}
    expected = {
        "recovered": "thresholds_met", "consistent": "normalized_consistency",
        "not_recovered": "failed_checks" if failures else "excess_residual", "inconclusive": "insufficient_evidence",
    }[window.status]
    pre_effect = pre_effect_context(record)
    rebound = bool(pre_effect and pre_effect["material_rebound"])
    if rebound and window.status == "inconclusive":
        expected = "pre_effect_rebound"
    tests = []
    sensor = contract.draft.measurement == SENSOR_MEASUREMENT
    boundary = contract.draft.service_target.target_id if sensor else contract.draft.asset_id
    if record.service and record.service.asset_id != boundary:
        tests.append("verify_footprint")
    if window.status in ("not_recovered", "inconclusive"):
        if failures:
            tests.append("inspect_failed_component")
        if contract.pi_ref is None:
            tests.append("obtain_trusted_reference")
        if contract.pi_before is None or len(qualified) < contract.criteria.post_samples:
            tests.append("collect_eligible_samples")
        if missing_checks:
            tests.append("repeat_component_checks")
        if rebound or window.weather_counterevidence or any("quality_contradictory" in row.reasons for row in window.post_evidence):
            tests.append("review_contradictory_evidence")
        tests.append("obtain_trusted_reference" if sensor else "check_electrical_boundary")
        tests = list(dict.fromkeys(tests))
    evidence_ids = tuple(dict.fromkeys((
        verdict.id, window.calculation.id, *(check.evidence_id for check in window.checks),
        *((window.weather_counterevidence.id,) if window.weather_counterevidence else ()),
        *((pre_effect["id"], *pre_effect["support_sample_ids"]) if rebound else ()),
        *(row.sample.id for row in qualified[:3]),
        *(row.sample.id for row in window.post_evidence if row.pi is None),
    )))[:18]
    return {
        "contract_id": contract.id, "verdict_id": verdict.id, "status": window.status,
        "trigger": verdict.trigger, "verification_footprint": boundary, "case_footprint": case_asset,
        "measurement": contract.draft.measurement, "window_start": record.window_start.isoformat(),
        "expires_at": record.expires_at.isoformat(), "calculation": window.calculation.model_dump(mode="json"),
        "limitations": window.limitations, "allowed_evidence_ids": evidence_ids,
        "allowed_finding": expected, "allowed_next_tests": tests,
        **({"affected_blocks": contract.draft.weather_scope,
            "observation_boundary": "Scoped normalized AC and installed observations. No maintenance or module-level claim."}
           if contract.draft.weather_scope else {}),
        **({"pre_effect": pre_effect} if pre_effect else {}),
    }


def validate_interpretation(value, verification):
    if not isinstance(value, RecoveryInterpretation):
        raise ValueError("Return the complete RecoveryInterpretation JSON contract.")
    if (value.contract_id != verification["contract_id"] or value.verdict_id != verification["verdict_id"]
            or value.calculation_id != verification["calculation"]["id"]):
        raise ValueError("Use the exact committed contract, verdict and calculation IDs.")
    if value.finding != verification["allowed_finding"]:
        raise ValueError("Select the interpretation grounded in the numerical result.")
    options = verification["allowed_next_tests"]
    if (options and value.next_test not in options) or (not options and value.next_test is not None):
        raise ValueError("Select a supported follow-up where the evidence calls for one.")
    if (not set(value.evidence_ids) <= set(verification["allowed_evidence_ids"])
            or len(set(value.evidence_ids)) != len(value.evidence_ids)):
        raise ValueError("Cite distinct evidence IDs from this verification checkpoint.")
    return value
