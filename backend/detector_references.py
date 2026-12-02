from dataclasses import dataclass

from .case_contracts import CaseEvidence
from .contracts import Observation, Site
from .detector import MIN_POA, Candidate, DetectorMemory, links, number
from .replay_physics import daylight, horizontal_irradiance
from .seed import WEATHER_ID
from .solar_day import SOLAR_MIDNIGHT

# Proposed demo defaults. Both POA sensors share the installed plane; GHI does not.
CLEAR_SKY_PEAK = 900
DISAGREEMENT = 0.10
CORROBORATION = 0.07
CLOUD_MEAN_ALLOWANCE = 0.06
CLEAR_SKY_ALLOWANCE = 0.10


@dataclass(frozen=True)
class References:
    east: Observation | None
    west: Observation | None

    def for_side(self, side: str) -> Observation | None:
        return self.east if side == "east" else self.west


def assess_references(
    memory: DetectorMemory, tick: int, site: Site, weather: dict[str, Observation],
) -> tuple[References, Candidate | None]:
    east, west, horizontal = (weather[channel] for channel in ("poa_east", "poa_west", "ghi"))
    clear_sky = CLEAR_SKY_PEAK * daylight(tick)
    if clear_sky < MIN_POA:
        return References(None, None), None

    ghi = number(horizontal)
    multiplier = horizontal_irradiance(site, tick, 1, SOLAR_MIDNIGHT)
    ghi_poa = ghi / multiplier if ghi is not None else None
    trust, evidence = compare_references(tick, weather, ghi_poa, clear_sky)
    findings = memory.persistent(WEATHER_ID, "reference_disagreement", evidence)
    return trust, Candidate(WEATHER_ID, "reference", findings) if findings else None


def compare_references(
    tick: int, weather: dict[str, Observation], ghi_poa: float | None, clear_sky: float,
) -> tuple[References, CaseEvidence | None]:
    """Apply the detector's shared quality rules to any documented GHI projection."""
    east, west, horizontal = (weather[channel] for channel in ("poa_east", "poa_west", "ghi"))
    if clear_sky < MIN_POA:
        return References(None, None), None
    measured = [(sample, number(sample)) for sample in (east, west)]
    observed = [(sample, value) for sample, value in measured if value is not None]
    metrics = {f"{sample.channel}_wm2": value for sample, value in observed}
    metrics["clear_sky_wm2"] = clear_sky
    if ghi_poa is not None:
        metrics["ghi_transposed_wm2"] = ghi_poa

    def plausible(value: float) -> bool:
        return value <= clear_sky * (1 + CLEAR_SKY_ALLOWANCE)

    def agrees(first: float, second: float, fraction: float) -> bool:
        return abs(first - second) <= fraction * max(first, second, 100)

    trust = References(None, None)
    rule = None
    selected = None
    if ghi_poa is not None and plausible(ghi_poa) and observed:
        corroborated = [sample for sample, value in observed
                        if plausible(value) and agrees(value, ghi_poa, CORROBORATION)]
        if len(observed) == 2:
            first, second = (value for _, value in observed)
            mean = (first + second) / 2
            pair_agrees = agrees(first, second, DISAGREEMENT)
            spatial_gradient = (
                min(first, second) < ghi_poa < max(first, second)
                and agrees(mean, ghi_poa, CLOUD_MEAN_ALLOWANCE)
                and abs(mean - ghi_poa) <= abs(first - second) / 4
            )
            if plausible(first) and plausible(second) and (spatial_gradient or (pair_agrees and corroborated)):
                trust = References(east, west)
            elif not pair_agrees and len(corroborated) == 1:
                selected = corroborated[0]
                trust = References(selected, selected)
                rule = "reference_disagreement"
            else:
                rule = "reference_inconclusive"
        elif corroborated:
            # The remaining POA is independently corroborated. There is no observed spatial gradient.
            trust = References(corroborated[0], corroborated[0])
        else:
            rule = "reference_inconclusive"
    else:
        rule = "reference_inconclusive"

    evidence = None
    if rule is not None:
        evidence = CaseEvidence(
            rule=rule, tick=tick, farm_time=east.scheduled_at_farm, asset_id=WEATHER_ID,
            quality="usable" if selected else "inconclusive",
            summary=(
                "POA readings disagree. Transposed GHI corroborates " + selected.label
                if selected else "Independent irradiance readings do not establish a trusted production reference"
            ),
            samples=links(east, west, horizontal), metrics=metrics,
            trusted_reference=selected.channel if selected else None,
        )
    return trust, evidence
