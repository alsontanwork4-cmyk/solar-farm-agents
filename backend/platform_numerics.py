"""Archive fitting and loss estimates over aligned public observations."""

from dataclasses import dataclass
from datetime import datetime
from math import cos, isfinite, pi, radians, sin
from statistics import median, quantiles

from .contracts import Observation, Site
from .detector import number, usable

FIT_VERSION = "aligned-ac-archive-median-v3"
REFERENCE_VERSION = "independent-ghi-plane-projection-v2"
FIT_MIN_IRRADIANCE = 300
HEADROOM = 0.95


@dataclass(frozen=True)
class Rating:
    asset_id: str
    block_id: str
    side: str
    dc_kw: float
    ac_kw: float

    def __post_init__(self):
        if not all(isfinite(value) and value > 0 for value in (self.dc_kw, self.ac_kw)):
            raise ValueError("Platform requires finite positive DC and AC topology ratings.")


@dataclass(frozen=True)
class PowerObservation:
    ac: Observation
    state: Observation
    controller: Observation
    irradiance: Observation | None
    interval_ended_at: datetime | None

    def values(self) -> tuple[float, float] | None:
        if self.irradiance is None or not all(
            sample.scheduled_at_farm == self.ac.scheduled_at_farm and usable(sample)
            for sample in (self.ac, self.state, self.controller, self.irradiance)
        ):
            return None
        power, poa = number(self.ac), number(self.irradiance)
        if (power is None or poa is None or not all(isfinite(x) for x in (power, poa))
                or self.ac.unit != "kW" or self.irradiance.unit != "W/m²"
                or power < 0 or poa < FIT_MIN_IRRADIANCE):
            return None
        return power, poa


@dataclass(frozen=True)
class ArchiveFit:
    median_per_unit: float
    low_per_unit: float
    high_per_unit: float
    first_poa: float
    last_poa: float
    observations: int


def fit_expected_ac(rating: Rating, archive: list[PowerObservation]) -> ArchiveFit | None:
    accepted = []
    for row in archive:
        values = row.values()
        if values is None or row.state.value != "Operating" or row.controller.value != "Normal":
            continue
        power, poa = values
        if 0 < power < rating.ac_kw * HEADROOM:
            accepted.append((power / (rating.dc_kw * poa / 1000), poa))
    if len(accepted) < 8:
        return None
    ratios, irradiance = zip(*accepted, strict=True)
    low, _, high = quantiles(ratios, n=4, method="inclusive")
    return ArchiveFit(median(ratios), low, high, min(irradiance), max(irradiance), len(accepted))


def estimate_ac(rating: Rating, fit: ArchiveFit | None, live: PowerObservation) -> dict:
    values = live.values()
    if values is None:
        return {"eligibility": "unavailable_or_unaligned_inputs"}
    power, poa = values
    if live.controller.value != "Normal":
        return {"eligibility": "controller_limited_or_unknown"}
    if live.state.value not in ("Operating", "Tripped", "Clipping"):
        return {"eligibility": "ineligible_inverter_state"}
    if fit is None:
        return {"eligibility": "insufficient_calibration"}
    base = rating.dc_kw * poa / 1000
    central = base * fit.median_per_unit
    low, high = base * fit.low_per_unit, base * fit.high_per_unit
    # Even impaired equipment can reach the AC ceiling. An expected or observed
    # value near that ceiling cannot exclude a DC-side loss.
    if live.state.value == "Clipping" or max(power, high) >= HEADROOM * rating.ac_kw:
        return {"eligibility": "clipping_or_insufficient_ac_headroom"}
    if not fit.first_poa <= poa <= fit.last_poa:
        return {"eligibility": "outside_calibration_irradiance"}
    return {
        "eligibility": "eligible", "actual_kw": round(power, 3), "expected_kw": round(central, 3),
        "expected_middle_50_kw": [round(low, 3), round(high, 3)], "poa_wm2": round(poa, 2),
        "reference_channel": live.irradiance.channel,
        "has_minute_interval": live.interval_ended_at == live.ac.scheduled_at_farm,
    }


def interval_loss(estimates: list[dict]) -> dict:
    """Integrate matched single-minute power estimates only; do not extrapolate."""
    eligible = [row for row in estimates if row["eligibility"] == "eligible" and row["has_minute_interval"]]
    if not eligible:
        return {"eligible_minutes": 0, "total_minutes": len(estimates), "estimated_shortfall_kwh": None}
    measured = sum(row["actual_kw"] for row in eligible) / 60
    expected = sum(row["expected_kw"] for row in eligible) / 60
    low, high = (sum(row["expected_middle_50_kw"][index] for row in eligible) / 60 for index in (0, 1))
    return {
        "eligible_minutes": len(eligible), "total_minutes": len(estimates),
        "measured_kwh": round(measured, 4), "expected_kwh": round(expected, 4),
        "estimated_shortfall_kwh": round(max(0, expected - measured), 4),
        "archive_spread_shortfall_kwh": [round(max(0, low - measured), 4), round(max(0, high - measured), 4)],
        "shortfall_fraction": round(max(0, expected - measured) / expected, 4),
    }


def project_ghi_to_plane(site: Site, solar_minute: int, day_of_year: int, ghi: float | None) -> float | None:
    """First-pass beam/isotropic diffuse projection from measured GHI and site geometry."""
    if ghi is None or not isfinite(ghi) or ghi < 0:
        return None
    latitude = radians(site.latitude_deg)
    declination = radians(23.44) * sin(2 * pi * (284 + day_of_year) / 365)
    hour = radians((solar_minute - 720) / 4)
    tilt = radians(site.tilt_deg)
    azimuth = radians(site.azimuth_deg)
    up = sin(latitude) * sin(declination) + cos(latitude) * cos(declination) * cos(hour)
    north = cos(latitude) * sin(declination) - sin(latitude) * cos(declination) * cos(hour)
    east = -cos(declination) * sin(hour)
    if up <= 0.15:
        return None
    incidence = up * cos(tilt) + sin(tilt) * (north * cos(azimuth) + east * sin(azimuth))
    beam_fraction = 0.80  # Assumed sky decomposition, not measured or calibrated on this fixture.
    return ghi * (
        beam_fraction * max(0, incidence) / up + (1 - beam_fraction) * (1 + cos(tilt)) / 2
    )
