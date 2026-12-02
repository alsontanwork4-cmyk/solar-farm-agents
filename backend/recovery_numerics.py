"""Deterministic eligibility and verification at the declared measurement footprint."""

from datetime import timedelta
from math import isclose, sqrt
from statistics import fmean, median, stdev

from .recovery_contracts import (
    RecoveryCalculation, RecoveryContract, RecoveryCriteria, RecoveryWindow, SampleEligibility,
)

CONSISTENCY_CHECKS = {
    "reference_consistency": ("independent_reference", "data_quality"),
    "weather_consistency": ("independent_reference", "fault_absence", "follow_up"),
}


def required_checks(draft):
    return tuple(dict.fromkeys((*draft.required_checks, *CONSISTENCY_CHECKS.get(draft.measurement, ()))))


def source_roles(draft):
    return {
        **dict.fromkeys(draft.reference_source_ids, ("reference", draft.reference_kind)),
        **dict.fromkeys(draft.baseline_source_ids, ("baseline", "faulted_baseline")),
        **dict.fromkeys(draft.post_source_ids, ("post", "follow_up")),
    }


def eligibility(samples, sources, run_id, draft, criteria, phase, start, end, matched_poa=None):
    results = []
    used_times = set()
    for sample in sorted(samples, key=lambda row: (row.farm_time, row.id)):
        reasons = []
        source = sources.get(sample.source_id)
        if source is None:
            reasons.append("source_outside_contract")
        if sample.run_id != run_id:
            reasons.append("wrong_run")
        if source is not None and sample.asset_id != source.asset_id:
            reasons.append("wrong_footprint")
        if not start <= sample.farm_time <= end:
            reasons.append("outside_observation_window")
        if sample.quality != "usable":
            reasons.append(f"quality_{sample.quality}")
        if source is not None and sample.poa_reference_id != source.poa_reference_id:
            reasons.append("poa_reference_mismatch")
        if sample.poa_quality != "trusted" or sample.poa_wm2 is None:
            reasons.append("untrusted_poa")
        elif not criteria.minimum_poa <= sample.poa_wm2 <= draft.max_poa:
            reasons.append("poa_outside_envelope")
        elif matched_poa is not None and abs(sample.poa_wm2 - matched_poa) > draft.max_poa_difference:
            reasons.append("incomparable_poa")
        if sample.regime != draft.regime:
            reasons.append("incomparable_operating_regime")
        if sample.measured is None or sample.expected is None:
            reasons.append("missing_measurement")
        if draft.measurement == "ac_pi":
            if sample.clipped:
                reasons.append("ac_clipping")
            if sample.curtailed:
                reasons.append("ac_curtailment")
        if not reasons and sample.farm_time in used_times:
            reasons.append("duplicate_observation_time")
        ratio = None if reasons else sample.measured / sample.expected
        if ratio is not None:
            used_times.add(sample.farm_time)
        results.append(SampleEligibility(sample=sample, phase=phase, reasons=tuple(reasons), pi=ratio))
    return tuple(results)


def eligible(rows):
    return [row for row in rows if row.pi is not None]


def effective_count(rows, criteria):
    groups, buckets = set(), set()
    for row in rows:
        group = row.sample.correlation_group
        bucket = int(row.sample.farm_time.timestamp() // (60 * criteria.independence_minutes))
        if group not in groups and bucket not in buckets:
            groups.add(group)
            buckets.add(bucket)
    return len(groups)


def freeze_contract(case_id, run_id, version, registered_at, draft, sources, samples, criteria=None, *, registration_task_id=None):
    criteria = criteria or RecoveryCriteria()
    if max(draft.reference_until, draft.baseline_until) > registered_at:
        raise ValueError("Reference and baseline must be committed before registration.")
    if draft.max_poa < criteria.minimum_poa:
        raise ValueError("The preregistered POA envelope is empty.")
    if draft.max_poa_difference > criteria.maximum_poa_difference:
        raise ValueError("The draft exceeds the deployed POA comparability band.")
    roles = source_roles(draft)
    by_id = {source.id: source for source in sources}
    for source_id, (_, kind) in roles.items():
        source = by_id.get(source_id)
        if (source is None or source.run_id != run_id or source.kind != kind
                or source.measurement != draft.measurement or source.calibration != draft.calibration):
            raise ValueError("Every source must match its declared role, run, measurement and calibration.")
        if (source.asset_id != draft.asset_id) != (kind == "unaffected_peer"):
            raise ValueError("Sources must cover the exact footprint or a distinct unaffected peer.")

    def phase_rows(keys, phase, start, end, poa=None):
        return eligibility(
            (item for item in samples if item.source_id in keys), {key: by_id[key] for key in keys},
            run_id, draft, criteria, phase, start, end, poa,
        )

    baseline = phase_rows(draft.baseline_source_ids, "baseline", draft.baseline_from, draft.baseline_until)
    pre = eligible(baseline)
    if pre:
        baseline = phase_rows(
            draft.baseline_source_ids, "baseline", draft.baseline_from, draft.baseline_until,
            median(row.sample.poa_wm2 for row in pre),
        )
        pre = eligible(baseline)
    reference = phase_rows(
        draft.reference_source_ids, "reference", draft.reference_from, draft.reference_until,
        median(row.sample.poa_wm2 for row in pre) if pre else None,
    )
    healthy = eligible(reference)
    n_eff_ref = effective_count(healthy, criteria)
    ref_ok = len(healthy) >= criteria.reference_samples and n_eff_ref >= 2
    pre_ok = len(pre) >= criteria.pre_samples
    if pre_ok:
        pre = pre[-criteria.pre_samples:]
        baseline = mark_extras(baseline, pre)
    limitations = []
    if not ref_ok:
        limitations.append("Insufficient comparable healthy reference observations or independent reference coverage.")
    if not pre_ok and draft.measurement not in CONSISTENCY_CHECKS:
        limitations.append(f"Only {len(pre)} of {criteria.pre_samples} required eligible faulted baseline samples.")
    ref = fmean(row.pi for row in healthy) if ref_ok else None
    before = fmean(row.pi for row in pre) if pre_ok else None
    scatter = stdev(row.pi for row in healthy) if ref_ok else None
    n_eff_pre = effective_count(pre, criteria)
    deficit = ref - before if ref is not None and before is not None else None
    deficit_noise = (
        criteria.scatter_multiplier * scatter * sqrt(1 / n_eff_pre + 1 / n_eff_ref)
        if deficit is not None else None
    )
    return RecoveryContract(
        id=f"{case_id}:recovery:{version}", case_id=case_id, run_id=run_id, version=version,
        registered_at=registered_at, draft=draft, criteria=criteria, registration_task_id=registration_task_id,
        registered_by="platform_engineer" if registration_task_id else "trusted_adapter",
        sources=tuple(by_id[source_id] for source_id in roles), component_checks=required_checks(draft),
        pre_evidence=reference + baseline,
        pi_ref=ref, pi_before=before, deficit=deficit, deficit_noise=deficit_noise,
        healthy_scatter=scatter, n_eff_ref=n_eff_ref, n_eff_pre=n_eff_pre, limitations=tuple(limitations),
    )


def mark_extras(rows, chosen):
    selected_ids = {row.sample.id for row in chosen}
    return tuple(row if row.pi is None or row.sample.id in selected_ids else SampleEligibility(
        sample=row.sample, phase=row.phase, reasons=("outside_selected_sample_count",),
    ) for row in rows)


def assess_window(
    contract, window_start, samples, checks, *, serviced_asset=None, expired=False, case_contradiction=False,
):
    draft, criteria = contract.draft, contract.criteria
    start = window_start + timedelta(minutes=0 if draft.measurement == "weather_consistency" else criteria.settling_minutes)
    deadline = window_start + timedelta(minutes=criteria.expiry_minutes)
    pre_poa = [row.sample.poa_wm2 for row in eligible(contract.pre_evidence) if row.phase == "baseline"]
    ref_poa = [row.sample.poa_wm2 for row in eligible(contract.pre_evidence) if row.phase == "reference"]
    matched_poa = pre_poa or ref_poa
    post = eligibility(
        samples, {s.id: s for s in contract.sources if s.kind == "follow_up"}, contract.run_id,
        draft, criteria, "post", start, deadline, median(matched_poa) if matched_poa else None,
    )
    chosen = eligible(post)[:criteria.post_samples]
    post = mark_extras(post, chosen)
    required = set(contract.component_checks)
    accepted_checks = tuple(check for check in checks if (
        check.check in required and check.run_id == contract.run_id and check.asset_id == draft.asset_id
        and start <= check.farm_time <= deadline
    ))
    failed = {check.check for check in accepted_checks if check.outcome == "fail"}
    missing = required - {check.check for check in accepted_checks}
    ready = len(chosen) >= criteria.post_samples and not missing
    limitations = list(contract.limitations)
    if len(chosen) < criteria.post_samples:
        limitations.append(f"Only {len(chosen)} of {criteria.post_samples} required eligible post samples.")
    if missing:
        limitations.append(f"Required checks missing: {', '.join(sorted(missing))}.")
    if failed:
        limitations.append(f"Required checks failed: {', '.join(sorted(failed))}.")
    wrong_service = serviced_asset is not None and serviced_asset != draft.asset_id
    if wrong_service:
        limitations.append("Actual service footprint differs from the preregistered footprint.")

    after = fmean(row.pi for row in chosen) if chosen else None
    calculation = RecoveryCalculation(
        id=f"{contract.id}:calculation", version=contract.calculation_version, pi_ref=contract.pi_ref,
        pi_before=contract.pi_before, pi_after=after, healthy_scatter=contract.healthy_scatter,
        deficit=contract.deficit, deficit_noise=contract.deficit_noise,
        n_eff_ref=contract.n_eff_ref, n_eff_pre=contract.n_eff_pre, n_eff_post=effective_count(chosen, criteria),
    )
    trustworthy_contradiction = case_contradiction or any(
        row.sample.quality == "contradictory" and row.reasons == ("quality_contradictory",) for row in post
    )
    if trustworthy_contradiction:
        limitations.append("Contradictory evidence remains at the observation boundary.")
    status = "inconclusive"
    performance = None
    if draft.measurement not in CONSISTENCY_CHECKS and contract.deficit is not None and after is not None:
        performance, calculation, limitation = assess_deficit(calculation, criteria)
    if expired:
        limitations.append("The farm-time verification window expired before readiness.")
    elif ready and not wrong_service and not trustworthy_contradiction:
        if draft.measurement in CONSISTENCY_CHECKS:
            ref = contract.pi_ref
            if ref is not None and not failed:
                if all(abs(row.pi - ref) <= criteria.consistency_tolerance for row in chosen):
                    status = "consistent"
                else:
                    limitations.append("Normalized observations diverge from the trusted reference.")
        elif failed:
            status = "not_recovered"
        elif performance is not None:
            status = performance
            if limitation:
                limitations.append(limitation)
    if draft.measurement == "reference_consistency":
        limitations.append("Reference and data-quality verification carries no export-energy claim.")
    if draft.measurement == "dc_pi":
        limitations.append("DC verification measures the registered electrical boundary.")
    return RecoveryWindow(
        ready=ready and not expired, status=status, limitations=tuple(limitations), calculation=calculation,
        post_evidence=post, checks=accepted_checks,
    )


def assess_deficit(calc, criteria):
    ref, before, after = calc.pi_ref, calc.pi_before, calc.pi_after
    scatter = criteria.scatter_multiplier * calc.healthy_scatter
    n_pre, n_post = calc.n_eff_pre, calc.n_eff_post
    deficit, gain, residual = calc.deficit, after - before, ref - after
    tau = max(criteria.residual_noise_floor, scatter / sqrt(n_post))
    minimum_gain = max(criteria.minimum_gain_floor, scatter * sqrt(1 / n_pre + 1 / n_post))
    allowed = max(criteria.reference_residual_fraction * ref, criteria.deficit_residual_fraction * deficit)
    distinguishable = strictly_greater(deficit, calc.deficit_noise)
    restored = gain / deficit if distinguishable else None
    calc = calc.model_copy(update={
        "deficit": deficit, "gain": gain, "residual": residual, "restored_fraction": restored,
        "allowed_residual": allowed, "tau": tau, "minimum_gain": minimum_gain,
    })
    if not distinguishable:
        return "inconclusive", calc, "The frozen deficit is indistinguishable from baseline noise."
    if strictly_greater(residual, allowed + tau):
        return "not_recovered", calc, "Measured residual exceeds the allowed residual plus the noise band."
    if not strictly_greater(criteria.minimum_restored, restored) and strictly_greater(gain, minimum_gain):
        return "recovered", calc, None
    return "inconclusive", calc, "Restored fraction or gain failed to clear the preregistered recovery threshold."


def strictly_greater(left, right):
    # Suppress binary representation error at a stated decimal boundary.
    return left > right and not isclose(left, right, rel_tol=1e-12, abs_tol=1e-12)
