"""Deterministic eligibility and verification at the declared measurement footprint."""

from dataclasses import dataclass
from datetime import timedelta
from math import isclose, sqrt
from statistics import fmean, median, stdev

from .recovery_contracts import (
    RecoveryCalculation, RecoveryCheck, RecoveryContract, RecoveryCriteria, RecoveryPreEffect, RecoveryWindow, SampleEligibility,
)
from .sensor_observations import SENSOR_MEASUREMENT

CONSISTENCY_CHECKS = {
    "reference_consistency": ("independent_reference", "data_quality"),
    SENSOR_MEASUREMENT: ("independent_reference", "data_quality"),
    "weather_consistency": ("independent_reference", "fault_absence", "follow_up"),
}
BUILTIN_CHECKS = frozenset(name for checks in CONSISTENCY_CHECKS.values() for name in checks)


@dataclass(frozen=True)
class SupportedCheck:
    """A check resolved from its committed observations."""

    receipt: RecoveryCheck
    conflicting_claim: str | None = None


def required_checks(draft):
    if draft.weather_scope:
        return ("independent_reference", "no_observed_scoped_fault", "follow_up", "affected_block_consistency")
    return tuple(dict.fromkeys((*draft.required_checks, *CONSISTENCY_CHECKS.get(draft.measurement, ()))))


def source_roles(draft):
    return {
        **dict.fromkeys(draft.reference_source_ids, ("reference", draft.reference_kind)),
        **dict.fromkeys(draft.baseline_source_ids, ("baseline", "faulted_baseline")),
        **dict.fromkeys(draft.post_source_ids, ("post", "follow_up")),
        **dict.fromkeys(draft.component_source_ids, ("component", "component_test")),
    }


def eligibility(samples, sources, run_id, draft, criteria, phase, start, end, matched_poa=None, *, observation_rejection=None):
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
        if observation_rejection and (not reasons or reasons == ["quality_contradictory"]):
            if rejection := observation_rejection(sample):
                reasons.append(rejection)
        if not reasons and sample.farm_time in used_times:
            reasons.append("duplicate_observation_time")
        ratio = None if reasons else sample.measured / sample.expected
        if ratio is not None:
            used_times.add(sample.farm_time)
        results.append(SampleEligibility(sample=sample, phase=phase, reasons=tuple(reasons), pi=ratio))
    return tuple(results)


def eligible(rows):
    return [row for row in rows if row.pi is not None]


def independent_samples(rows, criteria):
    groups, buckets = set(), set()
    independent = []
    for row in rows:
        group = row.sample.correlation_group
        bucket = int(row.sample.farm_time.timestamp() // (60 * criteria.independence_minutes))
        if group not in groups and bucket not in buckets:
            groups.add(group)
            buckets.add(bucket)
            independent.append(row)
    return independent


def effective_count(rows, criteria):
    return len(independent_samples(rows, criteria))


def assess_pre_effect(contract, effect_at, samples):
    """Compare persistent pre-effect observations to the original frozen deficit."""
    criteria = contract.criteria
    sources = {source.id: source for source in contract.sources if source.id in contract.draft.post_source_ids}
    evidence = eligibility(
        samples, sources, contract.run_id, contract.draft, criteria, "pre_effect", contract.registered_at,
        effect_at - timedelta(microseconds=1), contract.poa_anchor_wm2,
    )
    count = max(2, criteria.pre_samples)
    independent = independent_samples(eligible(evidence), criteria)
    candidates = (independent[index:index + count] for index in range(len(independent) - count + 1))
    support = max(candidates, key=lambda rows: fmean(row.pi for row in rows), default=())
    pi = fmean(row.pi for row in support) if support else None
    minimum = None
    if contract.healthy_scatter is not None and contract.n_eff_pre:
        minimum = max(criteria.minimum_gain_floor, criteria.scatter_multiplier * contract.healthy_scatter
                      * sqrt(1 / contract.n_eff_pre + 1 / count))
    rebound = (pi is not None and contract.pi_before is not None and minimum is not None
               and strictly_greater(pi - contract.pi_before, minimum))
    return RecoveryPreEffect(
        id=f"{contract.id}:pre-effect", start=contract.registered_at, effect_at=effect_at,
        evidence=evidence, required_independent_samples=count, independent_samples=len(independent),
        support_sample_ids=tuple(row.sample.id for row in support), strongest_pi=pi,
        minimum_gain=minimum, material_rebound=rebound,
    )


def freeze_contract(
    case_id, run_id, version, registered_at, draft, sources, samples, criteria=None, *,
    registration_task_id=None, episode_onset_at=None,
):
    criteria = criteria or RecoveryCriteria()
    if max(draft.reference_until, draft.baseline_until) > registered_at:
        raise ValueError("Reference and baseline must be committed before registration.")
    if draft.max_poa < criteria.minimum_poa:
        raise ValueError("The preregistered POA envelope is empty.")
    if draft.max_poa_difference > criteria.maximum_poa_difference:
        raise ValueError("The draft exceeds the deployed POA comparability band.")
    reserved = set(draft.required_checks) & BUILTIN_CHECKS
    if reserved - set(CONSISTENCY_CHECKS.get(draft.measurement, ())):
        raise ValueError("Consistency checks cannot substitute for electrical component tests.")
    roles = source_roles(draft)
    by_id = {source.id: source for source in sources}
    for source_id, (_, kind) in roles.items():
        source = by_id.get(source_id)
        if (source is None or source.run_id != run_id or source.kind != kind
                or source.measurement != draft.measurement or source.calibration != draft.calibration):
            raise ValueError("Every source must match its declared role, run, measurement and calibration.")
        if (source.asset_id != draft.asset_id) != (kind == "unaffected_peer"):
            raise ValueError("Sources must cover the exact footprint or a distinct unaffected peer.")
        if source.component_protocol and (
            source.component_protocol.check not in draft.required_checks or source.component_protocol.check in BUILTIN_CHECKS
        ):
            raise ValueError("Component sources must bind a preregistered electrical test.")

    def phase_rows(keys, phase, start, end, poa=None):
        return eligibility(
            (item for item in samples if item.source_id in keys), {key: by_id[key] for key in keys},
            run_id, draft, criteria, phase, start, end, poa,
        )

    baseline = phase_rows(draft.baseline_source_ids, "baseline", draft.baseline_from, draft.baseline_until)
    pre, anchor, discarded = select_poa_support(baseline, criteria.pre_samples, draft.max_poa_difference)
    baseline = mark_poa_support(baseline, pre, anchor, discarded, draft.max_poa_difference)
    reference = phase_rows(draft.reference_source_ids, "reference", draft.reference_from, draft.reference_until, anchor)
    healthy = eligible(reference)
    if anchor is None and healthy:
        healthy, anchor, discarded = select_poa_support(reference, len(healthy), draft.max_poa_difference)
        reference = mark_poa_support(reference, healthy, anchor, discarded, draft.max_poa_difference)
    n_eff_ref = effective_count(healthy, criteria)
    ref_ok = len(healthy) >= criteria.reference_samples and n_eff_ref >= 2
    pre_ok = len(pre) >= criteria.pre_samples
    limitations = []
    if not ref_ok:
        limitations.append("Insufficient comparable healthy reference observations or independent reference coverage.")
    if not pre_ok and draft.measurement not in CONSISTENCY_CHECKS:
        limitations.append(f"Only {len(pre)} of {criteria.pre_samples} required eligible faulted baseline samples.")
    ref = fmean(row.pi for row in healthy) if ref_ok else None
    before = fmean(row.pi for row in pre) if pre_ok else None
    scatter = stdev(row.pi for row in healthy) if ref_ok else None
    n_eff_pre = effective_count(pre, criteria)
    if draft.measurement == SENSOR_MEASUREMENT:
        # A unit ratio is same-plane instrument agreement, rather than a
        # fitted or assumed electrical performance index.
        confirmed = n_eff_pre >= criteria.pre_samples and before is not None and abs(before - 1) > .10
        return RecoveryContract(
            id=f"{case_id}:recovery:{version}", case_id=case_id, run_id=run_id, version=version,
            registered_at=registered_at, draft=draft, criteria=criteria, registration_task_id=registration_task_id,
            registered_by="platform_engineer", sources=tuple(by_id[source_id] for source_id in roles),
            component_checks=required_checks(draft), pre_evidence=baseline, episode_onset_at=episode_onset_at,
            calculation_version="d4-matched-mean-v2", poa_anchor_wm2=anchor,
            pi_ref=1.0 if confirmed else None, pi_before=before, deficit=None,
            deficit_noise=None, healthy_scatter=None, n_eff_ref=n_eff_pre, n_eff_pre=n_eff_pre,
            limitations=("Baseline is an installed-to-independent portable irradiance ratio. No production quantities are verified.",)
            if confirmed else ("Insufficient distinct, qualified baseline minutes supporting the channel disagreement.",),
        )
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
        pre_evidence=reference + baseline, episode_onset_at=episode_onset_at, calculation_version="d4-matched-mean-v2", poa_anchor_wm2=anchor,
        pi_ref=ref, pi_before=before, deficit=deficit, deficit_noise=deficit_noise,
        healthy_scatter=scatter, n_eff_ref=n_eff_ref, n_eff_pre=n_eff_pre, limitations=tuple(limitations),
    )


def select_poa_support(rows, count, maximum_difference):
    """Choose recent observations, replacing selected outliers until the anchor is stable."""
    candidates = eligible(rows)
    discarded = set()
    while candidates:
        chosen = candidates[-count:]
        anchor = median(row.sample.poa_wm2 for row in chosen)
        outliers = {row.sample.id for row in chosen if abs(row.sample.poa_wm2 - anchor) > maximum_difference}
        if not outliers:
            return chosen, anchor, discarded
        discarded.update(outliers)
        candidates = [row for row in candidates if row.sample.id not in outliers]
    return [], None, discarded


def mark_poa_support(rows, chosen, anchor, discarded, maximum_difference):
    qualified = []
    for row in rows:
        if row.pi is not None:
            if anchor is not None and abs(row.sample.poa_wm2 - anchor) > maximum_difference:
                row = reject(row, "incomparable_poa")
            elif row.sample.id in discarded:
                row = reject(row, "outside_selected_poa_support")
        qualified.append(row)
    return mark_extras(qualified, chosen)


def reject(row, reason):
    return SampleEligibility(sample=row.sample, phase=row.phase, reasons=(reason,))


def mark_extras(rows, chosen):
    selected_ids = {row.sample.id for row in chosen}
    return tuple(
        row if row.pi is None or row.sample.id in selected_ids else reject(row, "outside_selected_sample_count")
        for row in rows
    )


def observation_interval(contract, window_start):
    settling = 0 if contract.draft.measurement == "weather_consistency" else contract.criteria.settling_minutes
    return window_start + timedelta(minutes=settling), window_start + timedelta(minutes=contract.criteria.expiry_minutes)


def post_eligibility(contract, window_start, samples, *, observation_rejection=None):
    draft, criteria = contract.draft, contract.criteria
    start, deadline = observation_interval(contract, window_start)
    anchor = contract.poa_anchor_wm2
    if contract.calculation_version == "d4-matched-mean-v1":
        # Older records retain their original calculation recipe.
        pre = eligible(contract.pre_evidence)
        baseline = [row.sample.poa_wm2 for row in pre if row.phase == "baseline"]
        support = baseline or [row.sample.poa_wm2 for row in pre if row.phase == "reference"]
        anchor = median(support) if support else None
    post = eligibility(
        samples, {s.id: s for s in contract.sources if s.kind == "follow_up"}, contract.run_id,
        draft, criteria, "post", start, deadline, anchor, observation_rejection=observation_rejection,
    )
    candidates = eligible(post)
    if draft.measurement == SENSOR_MEASUREMENT:
        candidates = independent_samples(candidates, criteria)
    return mark_extras(post, candidates[:criteria.post_samples])


def assess_window(
    contract, window_start, samples, checks, *, serviced_asset=None, expired=False, case_contradiction=False,
):
    return assess_qualified_window(
        contract, window_start, post_eligibility(contract, window_start, samples), checks,
        serviced_asset=serviced_asset, expired=expired, case_contradiction=case_contradiction,
    )


def assess_qualified_window(
    contract, window_start, post, checks, *, serviced_asset=None, expired=False, case_contradiction=False,
):
    draft, criteria = contract.draft, contract.criteria
    start, deadline = observation_interval(contract, window_start)
    chosen = eligible(post)
    required = set(contract.component_checks)
    check_start = window_start if draft.service_target else start
    accepted = tuple(item for item in checks if isinstance(item, SupportedCheck) and (
        item.receipt.check in required and item.receipt.run_id == contract.run_id
        and item.receipt.asset_id == draft.asset_id and check_start <= item.receipt.farm_time <= deadline
    ))
    accepted_checks = tuple(item.receipt for item in accepted)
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
    for item in accepted:
        if item.conflicting_claim:
            check = item.receipt
            limitations.append(
                f"Component check {check.check} ({check.evidence_id}) measured {check.outcome} "
                f"while receipt {check.id} reported {item.conflicting_claim}."
            )
    expected_service = draft.service_target.target_id if draft.service_target else draft.asset_id
    wrong_service = serviced_asset is not None and serviced_asset != expected_service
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
    if draft.measurement in ("reference_consistency", SENSOR_MEASUREMENT):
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
