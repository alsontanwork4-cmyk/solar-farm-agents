from datetime import UTC, datetime, timedelta

import pytest

from backend.contracts import Observation
from backend.platform_numerics import PowerObservation, Rating, estimate_ac, fit_expected_ac, interval_loss

NOW = datetime(2026, 12, 2, tzinfo=UTC)
TARGET = Rating("B02-I03", "B02", "east", dc_kw=200, ac_kw=125)


def reading(channel, value, timestamp, quality="good"):
    return Observation(
        id=channel, asset_id="TEST", label=channel, channel=channel, value=value,
        unit={"ac_power": "kW", "poa_east": "W/m²"}.get(channel, "state"),
        source_id="synthetic-telemetry", provenance="synthetic", quality=quality,
        scheduled_at_farm=timestamp, observed_at_farm=timestamp, arrived_at=timestamp,
    )


def frame(power, poa, minute, *, state="Operating", controller="Normal", quality="good", freshness=True):
    timestamp = NOW + timedelta(minutes=minute)
    return PowerObservation(
        ac=reading("ac_power", power, timestamp, quality),
        state=reading("state", state, timestamp),
        controller=reading("controller", controller, timestamp),
        irradiance=reading("poa_east", poa, timestamp) if freshness else None,
        interval_ended_at=timestamp,
    )


def test_archive_fit_uses_aligned_public_nameplate_data_and_excludes_clipped_or_controlled_minutes():
    archive = [frame(64, 400, tick) for tick in range(8)]
    archive += [frame(96, 600, tick) for tick in range(8, 16)]
    archive.extend((
        frame(125, 500, 16, state="Clipping"), frame(30, 500, 17, controller="Curtailing"),
        frame(80, 500, 18, quality="stale"), frame(80, 500, 19, freshness=False),
    ))
    fit = fit_expected_ac(TARGET, archive)
    assert fit.observations == 16
    live = estimate_ac(TARGET, fit, frame(60, 500, 20))
    assert live["actual_kw"] == 60
    assert live["expected_kw"] == 80
    assert live["expected_middle_50_kw"] == [80, 80]
    loss = interval_loss([live] * 3)
    assert loss["estimated_shortfall_kwh"] == 1
    assert loss["shortfall_fraction"] == 0.25
    assert estimate_ac(TARGET, fit, frame(125, 500, 21, state="Clipping"))["eligibility"] == (
        "clipping_or_insufficient_ac_headroom"
    )
    assert estimate_ac(TARGET, fit, frame(60, 500, 22, controller="Curtailing"))["eligibility"] == (
        "controller_limited_or_unknown"
    )
    assert estimate_ac(TARGET, fit, frame(5, 500, 23, freshness=False))["eligibility"] == (
        "unavailable_or_unaligned_inputs"
    )


def test_instantaneous_start_sample_cannot_add_an_energy_interval():
    from dataclasses import replace

    fit = fit_expected_ac(TARGET, [frame(80, 500, tick) for tick in range(8)])
    live = frame(60, 500, 8)
    at_start = estimate_ac(TARGET, fit, replace(live, interval_ended_at=None))
    later = estimate_ac(TARGET, fit, live)
    assert at_start["expected_kw"] == 80
    assert interval_loss([at_start, later])["estimated_shortfall_kwh"] == pytest.approx(0.3333)
