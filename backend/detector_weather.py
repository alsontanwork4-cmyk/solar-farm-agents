from collections import defaultdict

from .case_contracts import BlockProduction, CaseEvidence, FarmProduction, WeatherEpisode, WeatherProgress
from .detector import MIN_CAPACITY_FRACTION, MIN_POA, DetectorMemory, ElectricalTarget, links, number, usable
from .detector_equipment import ac_unconstrained, bounded_ac
from .detector_references import References
from .seed import FARM_ID

# Proposed demo defaults.
DROP_FRACTION = 0.25
DROP_WINDOW_MINUTES = 2
MIN_AFFECTED_BLOCKS = 2
RESIDUAL_FRACTION = 0.05
RESIDUAL_MINUTES = 3
STABLE_MINUTES = 5
MATCH_FRACTION = 0.10


def farm_production(tick, farm_time, targets, readings, references: References, controller) -> FarmProduction:
    groups: dict[str, list[ElectricalTarget]] = defaultdict(list)
    for target in targets:
        groups[target.block_id].append(target)
    blocks = []
    for block_id, group in groups.items():
        samples = [readings[target.asset_id]["ac_power"] for target in group]
        ac = [number(sample) for sample in samples]
        if any(value is None for value in ac):
            continue
        reference = references.for_side(group[0].side)
        poa = number(reference) if reference else None
        expected = [bounded_ac(target, reference) for target in group]
        eligible = all(
            estimate is not None and ac_unconstrained(target, estimate, readings[target.asset_id]["state"], controller)
            for target, estimate in zip(group, expected)
        )
        blocks.append(BlockProduction(
            asset_id=block_id, measured_kw=sum(ac), rated_kw=sum(target.ac_kw for target in group),
            expected_kw=sum(expected) if eligible else None,
            poa_wm2=poa, samples=links(*samples, *([reference] if reference else [])),
        ))
    return FarmProduction(
        tick=tick, farm_time=farm_time, blocks=blocks, control_state=controller.value if usable(controller) else None,
    )


def block_drops(current: FarmProduction, recent: list[FarmProduction]) -> list[CaseEvidence]:
    evidence = []
    if current.control_state != "Normal":
        return evidence
    for block in current.blocks:
        earlier = [
            prior for frame in recent if frame.control_state == "Normal"
            for prior in frame.blocks if prior.asset_id == block.asset_id
        ]
        if not earlier:
            continue
        baseline = max(earlier, key=lambda prior: prior.measured_kw)
        if baseline.measured_kw <= baseline.rated_kw * MIN_CAPACITY_FRACTION:
            continue
        drop = 1 - block.measured_kw / baseline.measured_kw
        if drop <= DROP_FRACTION:
            continue
        normalized = None
        if baseline.poa_wm2 is not None and baseline.poa_wm2 >= MIN_POA and block.poa_wm2 is not None:
            irradiance_ratio = block.poa_wm2 / baseline.poa_wm2
            normalized = (1 - drop) - irradiance_ratio
        evidence.append(CaseEvidence(
            rule="weather_drop", tick=current.tick, farm_time=current.farm_time, asset_id=block.asset_id,
            quality="usable" if normalized is not None else "inconclusive",
            summary=(
                "Raw block power fell with the trusted irradiance reference"
                if normalized is not None and abs(normalized) <= MATCH_FRACTION
                else "Raw block power fell within two farm minutes"
            ),
            samples=[*baseline.samples, *block.samples],
            metrics={"drop_fraction": drop, "measured_kw": block.measured_kw, "baseline_kw": baseline.measured_kw,
                     **({"irradiance_match_difference": normalized} if normalized is not None else {})},
        ))
    return evidence


def observe_weather(
    memory: DetectorMemory, run_id: str, current: FarmProduction,
) -> tuple[WeatherEpisode | None, list[CaseEvidence], bool]:
    recent = [frame for frame in memory.recent_production if current.tick - frame.tick <= DROP_WINDOW_MINUTES]
    memory.recent_production = [*recent, current]
    previous_drops = [item for item in memory.recent_drops if current.tick - item.tick <= DROP_WINDOW_MINUTES]
    drops = block_drops(current, recent)
    memory.recent_drops = [*previous_drops, *drops]
    affected = {item.asset_id for item in memory.recent_drops}
    changes = drops
    progress = memory.weather
    if progress is None:
        if len(affected) < MIN_AFFECTED_BLOCKS:
            return None, [], False
        changes = memory.recent_drops
        first = changes[0]
        progress = WeatherProgress(episode=WeatherEpisode(
            id=f"{run_id}:weather:{first.tick}", run_id=run_id, onset_tick=first.tick,
            started_at=first.farm_time, affected_blocks=[], explanation="inconclusive", evidence=[],
        ))
        memory.weather = progress

    episode = progress.episode
    complete = [block for block in current.blocks if block.expected_kw is not None]
    contradictory = [
        block for block in complete if block.expected_kw - block.measured_kw > block.expected_kw * RESIDUAL_FRACTION
    ]
    # Use block coverage to keep one localized discrepancy from becoming a farm-wide loss assertion.
    common_residual = len(contradictory) >= MIN_AFFECTED_BLOCKS
    eligible = len(complete) == len(current.blocks) and len(complete) >= MIN_AFFECTED_BLOCKS
    if eligible:
        progress.residual_minutes = progress.residual_minutes + 1 if common_residual else 0
    else:
        progress.residual_minutes = 0

    corroborated_drop = all(
        abs(item.metrics.get("irradiance_match_difference", 1)) <= MATCH_FRACTION for item in episode.evidence + changes
        if item.rule == "weather_drop"
    )
    if progress.residual_minutes >= RESIDUAL_MINUTES:
        episode.explanation = "unexplained"
        for block in contradictory:
            changes = [*changes, CaseEvidence(
                rule="weather_residual", tick=current.tick, farm_time=current.farm_time, asset_id=block.asset_id,
                quality="usable", summary="Normalized power remains low on multiple blocks during the drop",
                samples=block.samples, metrics={"expected_kw": block.expected_kw, "measured_kw": block.measured_kw},
            )]
    elif episode.explanation != "unexplained" and corroborated_drop:
        episode.explanation = "consistent"
    episode.evidence.extend(changes)
    episode.affected_blocks = sorted(set(episode.affected_blocks) | affected)

    if eligible:
        progress.stable_minutes = progress.stable_minutes + 1 if not (common_residual or drops) else 0
    else:
        progress.stable_minutes = 0
    if progress.stable_minutes >= STABLE_MINUTES:
        episode.ended_at = current.farm_time
        memory.recent_drops = []
    return episode, changes, progress.residual_minutes >= RESIDUAL_MINUTES
