from datetime import UTC, datetime, timedelta

from backend.contracts import Observation
from backend.detector_quality import reconcile_meter_vs_inverters


def reading(asset, channel, value, minute):
    return Observation(
        id=f"{asset}:{channel}", asset_id=asset, channel=channel, label=channel, unit="kW", value=value,
        source_id="synthetic-telemetry", provenance="synthetic", quality="good",
        observed_at_farm=minute, scheduled_at_farm=minute, arrived_at=minute,
    )


def test_export_reconciliation_distinguishes_a_mismatched_meter_from_an_unaligned_input():
    now = datetime(2026, 12, 2, 4, tzinfo=UTC)
    meter = reading("GRID-01", "grid_export", 200, now)
    limit = reading("CTRL-01", "export_limit", 300, now)
    first = reading("B02-I03", "ac_power", 100, now)
    second = reading("B02-I04", "ac_power", 150, now)
    report = reconcile_meter_vs_inverters(649, meter, [first, second], limit)
    assert report.state == "discrepant"
    assert report.covered_inverters == 2
    assert report.expected_export_kw == 233
    assert 0.14 < report.residual_fraction < 0.15

    previous = reading("B02-I04", "ac_power", 150, now - timedelta(minutes=1))
    incomplete = reconcile_meter_vs_inverters(649, meter, [first, previous], limit)
    assert incomplete.state == "incomplete"
    assert incomplete.missing_inverter_ids == ["B02-I04"]
    assert incomplete.expected_export_kw is None

    measured_zero = reading("B02-I04", "ac_power", 0, now)
    covered_zero = reconcile_meter_vs_inverters(649, meter, [first, measured_zero], limit)
    assert covered_zero.covered_inverters == 2
    assert covered_zero.state == "discrepant"


def test_same_end_time_does_not_align_different_measurement_intervals():
    end = datetime(2026, 12, 2, 4, tzinfo=UTC)
    start = end - timedelta(minutes=1)
    meter = reading("GRID-01", "grid_export", 180, end).model_copy(update={"interval_start_farm": start})
    inverter = reading("B02-I03", "ac_power", 195, end).model_copy(
        update={"interval_start_farm": end - timedelta(minutes=5)},
    )
    limit = reading("CTRL-01", "export_limit", 300, end)

    report = reconcile_meter_vs_inverters(649, meter, [inverter], limit)
    assert report.state == "incomplete"
    assert report.covered_inverters == 0
    assert report.interval_start_farm == start
    assert report.measured_export_kw == 180
    assert report.residual_fraction is None
