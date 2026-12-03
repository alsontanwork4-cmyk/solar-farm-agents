from datetime import UTC, datetime, timedelta

import pytest

from backend.recovery_contracts import RecoveryDraft, RecoveryObservation, RecoverySource
from backend.recovery_numerics import SupportedCheck, assess_window, freeze_contract

AT = datetime(2026, 12, 2, 3, tzinfo=UTC)
ASSET = "B02-I03"
RUN = "recovery-test"


def source(id, kind, asset=ASSET, **kwargs):
    return RecoverySource(
        id=id, run_id=RUN, asset_id=asset, kind=kind, measurement=kwargs.pop("measurement", "ac_pi"),
        calibration="matched-pi-v1", poa_reference_id="independent-poa", **kwargs,
    )


def samples(source, values, start, **kwargs):
    return tuple(RecoveryObservation(
        id=f"{source.id}-{i}", source_id=source.id, run_id=source.run_id, asset_id=source.asset_id,
        farm_time=start + timedelta(minutes=i), measured=value * 100, expected=100,
        poa_wm2=540, poa_reference_id=source.poa_reference_id, poa_quality="trusted", quality="usable", regime="normal",
        correlation_group=kwargs.get("group", f"{source.id}-{i}"),
        clipped=kwargs.get("clipped", False), curtailed=kwargs.get("curtailed", False),
    ) for i, value in enumerate(values))


def draft(**updates):
    return RecoveryDraft.model_validate({
        "asset_id": ASSET, "measurement": "ac_pi", "reference_kind": "healthy_history",
        "reference_source_ids": ["history"], "baseline_source_ids": ["faulted"],
        "post_source_ids": ["post"], "reference_from": AT - timedelta(days=1, hours=1),
        "reference_until": AT - timedelta(hours=1),
        "baseline_from": AT - timedelta(minutes=20), "baseline_until": AT,
        "expected_effect": "Restore affected inverter production performance.",
        "calibration": "matched-pi-v1", **updates,
    })


def test_recovery_can_restore_a_healthy_reference_below_one():
    history, faulted, post = source("history", "healthy_history"), source("faulted", "faulted_baseline"), source("post", "follow_up")
    pre = samples(history, [.96] * 12, AT - timedelta(hours=2)) + samples(faulted, [.70] * 10, AT - timedelta(minutes=15))
    contract = freeze_contract("case-1", RUN, 1, AT, draft(), (history, faulted, post), pre)
    returned = AT + timedelta(minutes=10)

    window = assess_window(
        contract, returned, samples(post, [.96] * 15, returned + timedelta(minutes=5)), (),
    )

    assert window.ready
    assert window.status == "recovered"
    assert window.calculation.pi_ref == pytest.approx(.96)
    assert window.calculation.pi_before == pytest.approx(.70)
    assert window.calculation.pi_after == pytest.approx(.96)
    assert window.calculation.allowed_residual == pytest.approx(.052)
    assert window.calculation.restored_fraction == pytest.approx(1)
    assert window.calculation.tau == pytest.approx(.02)
    assert window.calculation.minimum_gain == pytest.approx(.03)


def run_window(healthy_values, before, after, *, draft_updates=None, post_options=None, checks=(), serviced_asset=ASSET):
    history = source("history", "healthy_history")
    faulted = source("faulted", "faulted_baseline")
    follow_up = source("post", "follow_up")
    contract = freeze_contract(
        "case-fixture", RUN, 1, AT, draft(**(draft_updates or {})), (history, faulted, follow_up),
        samples(history, healthy_values, AT - timedelta(hours=2)) + samples(faulted, [before] * 10, AT - timedelta(minutes=15)),
    )
    window = assess_window(contract, AT, samples(
        follow_up, [after] * 15, AT + timedelta(minutes=5), **(post_options or {}),
    ), checks, serviced_asset=serviced_asset)
    return contract, window


def test_gain_equal_to_the_detection_floor_is_inconclusive():
    _, window = run_window([.936] * 12, .90, .93)
    assert window.calculation.gain == pytest.approx(.03)
    assert window.calculation.restored_fraction > .80
    assert window.status == "inconclusive"


def test_ineffective_work_leaves_a_measurable_residual():
    _, window = run_window([.96] * 12, .70, .72)
    assert window.status == "not_recovered"
    assert window.calculation.residual == pytest.approx(.24)
    assert window.calculation.minimum_gain == pytest.approx(.03)


def test_service_at_a_neighbor_cannot_prove_recovery():
    _, window = run_window([.96] * 12, .70, .96, serviced_asset="B02-I04")
    assert window.status == "inconclusive"
    assert any("Actual service footprint" in item for item in window.limitations)


def test_correlated_windows_do_not_inflate_effective_samples():
    _, window = run_window([.88, 1.04] * 6, .70, .93, post_options={"group": "shared-fixture"})
    assert len([item for item in window.post_evidence if item.pi is not None]) == 15
    assert window.calculation.n_eff_post == 1
    assert window.calculation.minimum_gain == pytest.approx(.263, abs=.001)
    assert window.status == "inconclusive"


def test_missing_reference_cannot_be_replaced_by_a_nominal_pi():
    contract, window = run_window([.96] * 12, .70, .96, draft_updates={"reference_source_ids": []})
    assert contract.pi_ref is None
    assert window.calculation.pi_after == pytest.approx(.96)
    assert window.status == "inconclusive"


def test_ac_clipping_and_curtailment_do_not_count_as_gain_evidence():
    _, window = run_window([.96] * 12, .70, .96, post_options={"clipped": True, "curtailed": True})
    assert not window.ready
    assert window.status == "inconclusive" and window.calculation.pi_after is None
    assert window.post_evidence[0].reasons == ("ac_clipping", "ac_curtailment")


def check(name, outcome="pass", asset=ASSET, minute=8):
    from backend.recovery_contracts import RecoveryCheck

    return SupportedCheck(RecoveryCheck(
        id=f"test-{name}-{outcome}", check=name, run_id=RUN, asset_id=asset,
        farm_time=AT + timedelta(minutes=minute), outcome=outcome, evidence_id=f"proof-{name}",
    ))


def test_required_component_failure_overrides_apparent_ac_recovery():
    proposal = {"required_checks": ["string-current"]}
    _, window = run_window([.96] * 12, .70, .96, draft_updates=proposal, checks=(check("string-current", "fail"),))
    assert window.ready and window.status == "not_recovered"
    assert window.calculation.pi_after == pytest.approx(.96)
    _, other = run_window(
        [.96] * 12, .70, .96, draft_updates=proposal, checks=(check("string-current", asset="B02-I04"),),
    )
    assert not other.ready and other.status == "inconclusive"


def test_preregistered_dc_boundary_can_be_observed_through_ac_clipping():
    scope = "B02-I03-M01"
    history, pre, post = (
        source(id, kind, asset=scope, measurement="dc_pi")
        for id, kind in (("history", "healthy_history"), ("faulted", "faulted_baseline"), ("post", "follow_up"))
    )
    contract = freeze_contract("dc-fixture", RUN, 1, AT, draft(
        asset_id=scope, measurement="dc_pi", required_checks=["string-current"],
    ), (history, pre, post), samples(history, [.96] * 12, AT - timedelta(hours=2)) + samples(
        pre, [.70] * 10, AT - timedelta(minutes=15),
    ))
    window = assess_window(contract, AT, samples(
        post, [.96] * 15, AT + timedelta(minutes=5), clipped=True,
    ), (check("string-current", asset=scope),))
    assert window.ready and window.status == "recovered"
    assert window.calculation.pi_after == pytest.approx(.96)


@pytest.mark.parametrize("measurement,criteria", [
    ("reference_consistency", ("independent_reference", "data_quality")),
    ("weather_consistency", ("independent_reference", "fault_absence", "follow_up")),
])
def test_consistency_gates_require_independent_checks_and_no_contradictions(measurement, criteria):
    history = source("history", "healthy_history", measurement=measurement)
    post = source("post", "follow_up", measurement=measurement)
    contract = freeze_contract(
        "consistency-fixture", RUN, 1, AT, draft(measurement=measurement, baseline_source_ids=[]),
        (history, post), samples(history, [.96] * 12, AT - timedelta(hours=2)),
    )
    after = samples(post, [.96] * 16, AT + timedelta(minutes=5))
    checks = tuple(check(name) for name in criteria)
    good = assess_window(contract, AT, after, checks)
    assert good.ready and good.status == "consistent"
    assert good.calculation.gain is None
    if measurement == "reference_consistency":
        assert any("no export-energy claim" in reason for reason in good.limitations)
    assert not assess_window(contract, AT, after, checks[:-1]).ready
    contradictory = (*after[:-1], after[-1].model_copy(update={"quality": "contradictory"}))
    gap = assess_window(contract, AT, contradictory, checks)
    assert gap.ready and gap.status == "inconclusive"


def test_default_window_rejects_pre_settling_and_outside_24_farm_hours():
    history, pre, post = source("history", "healthy_history"), source("faulted", "faulted_baseline"), source("post", "follow_up")
    contract = freeze_contract("time-fixture", RUN, 1, AT, draft(), (history, pre, post),
                               samples(history, [.96] * 12, AT - timedelta(hours=2)) +
                               samples(pre, [.70] * 10, AT - timedelta(minutes=15)))
    first, last = samples(post, [.96, .96], AT + timedelta(minutes=4))
    last = last.model_copy(update={"farm_time": AT + timedelta(hours=24, minutes=1)})
    window = assess_window(contract, AT, (first, last), (), expired=True)
    assert not window.ready and window.status == "inconclusive"
    assert [item.reasons for item in window.post_evidence] == [("outside_observation_window",)] * 2


def test_rejects_invalid_sources_and_scores_sample_quality():
    from pydantic import ValidationError

    history, pre, post = source("history", "healthy_history"), source("faulted", "faulted_baseline"), source("post", "follow_up")
    record, = samples(history, [.96], AT - timedelta(hours=2))
    with pytest.raises(ValidationError, match="finite"):
        type(record).model_validate({**record.model_dump(), "measured": float("nan")})
    with pytest.raises(ValueError, match="declared role, run"):
        freeze_contract("invalid-source", RUN, 1, AT, draft(),
                        (history.model_copy(update={"run_id": "another-run"}), pre, post), ())
    contract = freeze_contract("quality", RUN, 1, AT, draft(), (history, pre, post), ())
    sample, = samples(post, [.96], AT + timedelta(minutes=5))
    wrong = sample.model_copy(update={"asset_id": "B02-I04", "poa_reference_id": "unbound", "poa_wm2": 299})
    assert assess_window(contract, AT, (wrong,), ()).post_evidence[0].reasons == (
        "wrong_footprint", "poa_reference_mismatch", "poa_outside_envelope",
    )


def test_calibrated_unaffected_peer_provides_the_reference():
    peer = source("peer", "unaffected_peer", asset="B02-I04")
    pre, post = source("faulted", "faulted_baseline"), source("post", "follow_up")
    start = AT - timedelta(minutes=15)
    contract = freeze_contract("peer-fixture", RUN, 1, AT, draft(
        reference_kind="unaffected_peer", reference_source_ids=["peer"], reference_from=start, reference_until=AT,
    ), (peer, pre, post), samples(peer, [.96] * 10, start) + samples(pre, [.70] * 10, start))
    assert contract.pi_ref == pytest.approx(.96)
    assert contract.sources[0].asset_id == "B02-I04"


def test_platform_cannot_expand_the_deployed_poa_comparability_band():
    history, pre, post = source("history", "healthy_history"), source("faulted", "faulted_baseline"), source("post", "follow_up")
    with pytest.raises(ValueError, match="POA comparability"):
        freeze_contract("broad-envelope", RUN, 1, AT, draft(max_poa_difference=1700), (history, pre, post), ())


@pytest.mark.parametrize(("reference_poa", "expected"), [(450, "inconclusive"), (750, "recovered")])
def test_selected_faulted_baseline_sets_reference_and_post_poa_anchor(reference_poa, expected):
    history, faulted, post = source("history", "healthy_history"), source("faulted", "faulted_baseline"), source("post", "follow_up")

    def readings(feed, value, count, start, poa):
        return tuple(item.model_copy(update={"poa_wm2": poa})
                     for item in samples(feed, [value] * count, start))

    older = readings(faulted, .70, 10, AT - timedelta(minutes=25), 450)
    selected = readings(faulted, .70, 10, AT - timedelta(minutes=10), 750)
    baseline = (*older, *(item.model_copy(update={"id": f"latest-{item.id}"}) for item in selected))
    contract = freeze_contract(
        "poa-fixture", RUN, 1, AT, draft(baseline_from=AT - timedelta(minutes=25)), (history, faulted, post),
        (*readings(history, .96, 12, AT - timedelta(hours=2), reference_poa), *baseline),
    )
    result = assess_window(contract, AT, readings(post, .96, 15, AT + timedelta(minutes=5), 750), ())
    assert result.status == expected
    assert result.calculation.pi_before == pytest.approx(.70)
    assert result.calculation.n_eff_pre == 10
    assert result.calculation.n_eff_post == 15
    older_rows = [row for row in contract.pre_evidence if row.sample.id in {item.id for item in older}]
    assert all("incomparable_poa" in row.reasons for row in older_rows)
    if reference_poa == 450:
        assert contract.pi_ref is None
        assert all("incomparable_poa" in row.reasons for row in contract.pre_evidence if row.phase == "reference")
    else:
        assert contract.pi_ref == pytest.approx(.96)


def test_baseline_selection_recomputes_anchor_after_excluding_an_outlier():
    history, faulted, post = source("history", "healthy_history"), source("faulted", "faulted_baseline"), source("post", "follow_up")
    rows = samples(faulted, [.70] * 11, AT - timedelta(minutes=15))
    # The latest ten center at 650. Removing the outlier and backfilling
    # from the existing older sample shifts the selected median to 700.
    poa = (700, 350, 600, 600, 600, 600, 700, 700, 700, 700, 700)
    baseline = tuple(item.model_copy(update={"poa_wm2": value}) for item, value in zip(rows, poa, strict=True))
    reference = tuple(item.model_copy(update={"poa_wm2": 840})
                      for item in samples(history, [.96] * 12, AT - timedelta(hours=2)))
    contract = freeze_contract("backfill", RUN, 1, AT, draft(), (history, faulted, post), baseline + reference)
    assert contract.pi_ref == pytest.approx(.96)
    assert contract.n_eff_pre == 10
    assert [row.sample.id for row in contract.pre_evidence if row.phase == "baseline" and row.pi is None] == [rows[1].id]


def test_pre_effect_review_uses_matched_independent_evidence():
    from backend.recovery_numerics import assess_pre_effect

    contract, _ = run_window([.96] * 12, .70, .96)
    post = source("post", "follow_up")
    effect = AT + timedelta(minutes=50)
    good = samples(post, [.70] * 9 + [.96], AT)
    confounded = samples(post, [.96] * 21, AT + timedelta(minutes=10))
    confounded = tuple(row.model_copy(update={
        "id": f"confounded-{index}",
        **({"clipped": True} if index < 7 else {"curtailed": True} if index < 14 else {"poa_wm2": 290}),
    }) for index, row in enumerate(confounded))
    report = assess_pre_effect(contract, effect, good + confounded)
    assert report.independent_samples == 10
    assert report.strongest_pi == pytest.approx(.726)
    assert report.minimum_gain == pytest.approx(.03)
    assert not report.material_rebound
    assert {reason for row in report.evidence for reason in row.reasons} == {
        "ac_clipping", "ac_curtailment", "poa_outside_envelope",
    }

    rebound = samples(post, [.76] * 10, AT + timedelta(minutes=32))
    rebound = tuple(row.model_copy(update={"id": f"rebound-{index}", "correlation_group": f"rebound-{index}"})
                    for index, row in enumerate(rebound))
    effect_sample, = samples(post, [1.0], effect)
    persist = assess_pre_effect(contract, effect, good + confounded + rebound + (effect_sample,))
    assert persist.material_rebound
    assert "outside_observation_window" in persist.evidence[-1].reasons
    grouped = tuple(row.model_copy(update={"correlation_group": "common"}) for row in rebound)
    constant = samples(post, [.70] * 10, AT)
    assert not assess_pre_effect(contract, effect, constant + grouped).material_rebound
