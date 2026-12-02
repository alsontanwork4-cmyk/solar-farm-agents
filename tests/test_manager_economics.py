import pytest

from backend.manager_economics import Action, Hour, Rain, compare


def test_clipped_recovery_adds_no_export_but_downtime_has_a_cost():
    result = compare(
        profile=[Hour(available_kw=10, recoverable_kw=4, inverter_kw=11, export_kw=8, curtailment_kw=7)],
        actions=[Action(id="service", kind="service", benefit_hours=3, downtime_hours=1,
                        intervention_usd=7, setup_usd=2, travel_usd=1)],
        horizon_hours=4, price_usd_per_kwh=2, incurred_usd=50,
    )
    wait, service = result.options
    assert wait.net_usd == 0
    assert result.incurred_usd == 50
    assert service.physical_recovery_kwh == 12
    assert service.recoverable_export_kwh == 0
    assert service.downtime_export_kwh == 7
    assert service.downtime_cost_usd == 14
    assert service.future_cost_usd == 10
    assert service.net_usd == -24
    assert service.break_even_hour is None


def test_partial_rain_competes_with_immediate_and_delayed_cleaning_on_one_timeline():
    hour = Hour(available_kw=10, recoverable_kw=4, inverter_kw=50, export_kw=50, curtailment_kw=50)
    base = dict(kind="cleaning", benefit_hours=4, downtime_hours=0, intervention_usd=2, setup_usd=1,
                travel_usd=1, decay_to=0)
    result = compare(
        profile=[hour], actions=[Action(id="immediate", **base), Action(id="delayed", delay_hours=2.5, **base)],
        horizon_hours=5, price_usd_per_kwh=2, incurred_usd=0,
        rain=(Rain(hour=2, cleaning_fraction=(0.25, 0.5, 0.75)),),
    )
    immediate, delayed = result.options[1:]
    # First two hourly gains 3.5 + 2.5 kWh. After rain, 0.75 + 0.25.
    assert immediate.recoverable_export_kwh == 7
    assert immediate.net_usd == 10
    assert immediate.net_range_usd == (9, 11)
    assert immediate.break_even_hour == pytest.approx(4 / 7)
    # From 2.5 to 5, all after rain: half of (0.5 × 3.75) + 3 + 2.
    assert delayed.recoverable_export_kwh == 3.4375
    assert delayed.net_usd == 2.875


def test_work_duration_and_different_benefit_horizons_share_the_same_axis():
    profile = [Hour(available_kw=5, recoverable_kw=2, inverter_kw=10, export_kw=10, curtailment_kw=10)]
    shared = dict(downtime_hours=0, intervention_usd=6, setup_usd=0, travel_usd=0)
    result = compare(
        profile=profile, actions=[
            Action(id="clean", kind="cleaning", benefit_hours=2, work_hours=1, **shared),
            Action(id="service", kind="service", benefit_hours=4, work_hours=1, effect=(0, 1, 2), **shared),
        ], horizon_hours=4, price_usd_per_kwh=1, incurred_usd=12,
    )
    _, cleaning, service = result.options
    assert cleaning.net_usd == -2
    assert service.net_usd == 0
    assert service.net_range_usd == (-6, 6)
    assert service.break_even_hour == 4
    assert result.incurred_usd == 12


def test_rain_can_saturate_both_export_paths_without_creating_incremental_energy():
    hour = Hour(available_kw=8, recoverable_kw=4, inverter_kw=20, export_kw=10, curtailment_kw=10)
    inputs = dict(kind="cleaning", benefit_hours=4, downtime_hours=0, intervention_usd=2, setup_usd=0, travel_usd=0)
    result = compare(
        profile=[hour], actions=[Action(id="immediate", **inputs), Action(id="delayed", work_hours=2, **inputs)],
        horizon_hours=4, price_usd_per_kwh=1, incurred_usd=0,
        rain=(Rain(hour=1, cleaning_fraction=(0.25, 0.5, 0.75)),),
    )
    _, immediate, delayed = result.options
    assert (immediate.recoverable_export_kwh, immediate.net_usd, immediate.break_even_hour) == (2, 0, 1)
    assert immediate.net_range_usd == immediate.rain_sensitivity_usd == (0, 3)
    assert (delayed.recoverable_export_kwh, delayed.net_usd, delayed.break_even_hour) == (0, -2, None)
    assert delayed.net_range_usd == delayed.rain_sensitivity_usd == (-2, 0)


@pytest.mark.parametrize(("effect", "rain_upper"), [((1, 1, 1), -1.9), ((0, .1, 1), -2)])
def test_rain_envelopes_include_interior_downtime_and_crossed_recovery_bands(effect, rain_upper):
    hour = Hour(available_kw=8, recoverable_kw=4, inverter_kw=20, export_kw=10, curtailment_kw=10)
    action = Action(id="clean", kind="cleaning", work_hours=1, downtime_hours=1, offline_fraction=.10,
                    benefit_hours=1, intervention_usd=2, setup_usd=0, travel_usd=0, effect=effect)
    _, estimate = compare(
        profile=[hour], actions=[action], horizon_hours=2, price_usd_per_kwh=1, incurred_usd=0,
        rain=(Rain(hour=0, cleaning_fraction=(.25, .5, 1)),),
    ).options
    # At 50% rain, wait exports 10 kW and isolation leaves 9 kW. The cap
    # eliminates the subsequent gain. At 25%, the high effect gains 1 kWh
    # after losing 0.9 kWh during isolation. Full rain loses no export.
    assert estimate.downtime_export_kwh == pytest.approx(1)
    assert estimate.recoverable_export_kwh == 0
    assert estimate.net_usd == pytest.approx(-3)
    assert estimate.break_even_hour is None
    assert estimate.net_range_usd == pytest.approx((-3, -1.9))
    assert estimate.rain_sensitivity_usd == pytest.approx((-3, rain_upper))
    assert all(bounds[0] <= estimate.net_usd <= bounds[1]
               for bounds in (estimate.net_range_usd, estimate.rain_sensitivity_usd))


def test_missing_source_is_explicit_while_known_quote_remains_visible():
    result = compare(
        profile=[Hour(available_kw=8, recoverable_kw=None, inverter_kw=10, export_kw=None, curtailment_kw=10)],
        actions=[Action(id="service", kind="service", benefit_hours=3, downtime_hours=1,
                        intervention_usd=7, setup_usd=2, travel_usd=1)],
        horizon_hours=4, price_usd_per_kwh=None, incurred_usd=5,
    )
    service = result.options[1]
    assert service.missing_fields == ("export_kw", "price_usd_per_kwh", "recoverable_kw")
    assert service.recoverable_export_kwh is service.net_usd is service.break_even_hour is None
    assert service.future_cost_usd == 10


def test_cleaning_forecast_respects_each_affected_inverters_headroom():
    from backend.manager_economics import InverterRecovery

    hour = Hour(available_kw=60, recoverable_kw=20, inverter_kw=100, export_kw=100, curtailment_kw=100,
                inverter_recovery=(InverterRecovery(baseline_kw=50, cap_kw=50, loss_kw=15),
                                   InverterRecovery(baseline_kw=10, cap_kw=50, loss_kw=5)))
    action = Action(id="clean", kind="cleaning", benefit_hours=1, downtime_hours=0,
                    intervention_usd=0, setup_usd=0, travel_usd=0)
    _, result = compare(profile=[hour], actions=[action], horizon_hours=1,
                        price_usd_per_kwh=1, incurred_usd=0).options
    assert result.physical_recovery_kwh == 20
    assert result.recoverable_export_kwh == 5
    assert result.net_usd == 5
