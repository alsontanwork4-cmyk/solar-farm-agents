import pytest

from backend.contracts import Site
from backend.replay_fixture import InverterWindow, ReplayFixture, StringWindow
from backend.replay_physics import CleaningEffect, HealthyReplay, Inverter, StringInput


@pytest.mark.parametrize(("fraction", "expected"), [(1, 0.995), (0.25, 0.69875), (0, 0.60)])
def test_cleaning_changes_only_transmission_until_resoiling(fraction, expected):
    target = "B02-I01-M01-S01"
    adjacent = "B02-I01-M02-S01"
    other_block = "B03-I01-M01-S01"
    fixture = ReplayFixture(clouds=False, transmission=0.60, health=0.80, power_noise=0, string_windows=(
        StringWindow(asset_id=target, start_tick=610, end_tick=695, transmission=0.72, health=0.80),
    ), inverter_windows=(InverterWindow(asset_id="B02-I01", start_tick=580, end_tick=620, tripped=True),))
    fleet = (Inverter("B02-I01", "B02", "east", 312, 250), Inverter("B03-I01", "B03", "east", 312, 250))
    site = Site(latitude_deg=4, longitude_deg=101, tilt_deg=10, azimuth_deg=180, timezone="Asia/Kuala_Lumpur")
    model = HealthyReplay(site, fleet, fixture, changed_strings=(
        StringInput(target, "B02-I01", 15.6),
        StringInput(adjacent, "B02-I01", 15.6),
        StringInput(other_block, "B03-I01", 15.6),
    ), cleaning=(CleaningEffect(target, 600, fraction),))
    assert model.minute(599).string_factors[target] == pytest.approx(0.48)
    assert model.minute(600).string_factors == pytest.approx({target: expected * 0.80, adjacent: 0.48, other_block: 0.48})
    assert model.minute(600).inverters["B02-I01"].state == "Tripped"
    assert model.minute(610).string_factors[target] == pytest.approx(0.576)
