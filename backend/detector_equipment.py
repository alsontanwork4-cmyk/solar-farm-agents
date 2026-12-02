from collections import defaultdict
from statistics import median

from .case_contracts import CaseEvidence
from .contracts import Observation
from .detector import (
    LOSS_FRACTION, MIN_CAPACITY_FRACTION, MIN_POA, NAMEPLATE_AC_RATIO, POWER_FLOOR_KW,
    Candidate, DetectorMemory, ElectricalTarget, links, number, usable,
)

ZERO_HITS = 2
ZERO_KW = 0.5


def bounded_ac(target: ElectricalTarget, reference: Observation | None) -> float | None:
    poa = number(reference) if reference else None
    if poa is None or poa < MIN_POA:
        return None
    estimated = target.dc_kw * poa / 1000 * NAMEPLATE_AC_RATIO
    return estimated if estimated > target.ac_kw * MIN_CAPACITY_FRACTION else None


def ac_unconstrained(
    target: ElectricalTarget, expected: float, state: Observation, controller: Observation,
) -> bool:
    return (
        usable(state) and state.value not in ("Clipping", "Curtailed")
        and usable(controller) and controller.value == "Normal" and expected < target.ac_kw
    )


def equipment_concerns(
    memory: DetectorMemory, tick: int, target: ElectricalTarget, channels: dict[str, Observation],
    reference: Observation | None, controller: dict[str, Observation], farm_ac_kw: float,
    peers: list[tuple[ElectricalTarget, Observation]],
) -> list[Candidate]:
    ac, state, alarm = (channels[key] for key in ("ac_power", "state", "alarm"))
    limit = controller["export_limit"]
    candidates = []
    if (usable(alarm) and alarm.value != "None reported") or (usable(state) and state.value == "Tripped"):
        candidates.append(Candidate(target.asset_id, "equipment", [CaseEvidence(
            rule="alarm", tick=tick, asset_id=target.asset_id, farm_time=alarm.scheduled_at_farm,
            quality="usable", summary=f"Operating state {state.value}. Active alarm {alarm.value}.",
            samples=links(state, alarm),
        )]))

    expected = bounded_ac(target, reference)
    measured = number(ac)
    export_limit = number(limit)
    if expected is None or measured is None or export_limit is None or not usable(controller["state"]):
        return candidates
    constrained_expected = min(expected, target.ac_kw, export_limit / farm_ac_kw * target.ac_kw)
    if constrained_expected <= target.ac_kw * MIN_CAPACITY_FRACTION:
        return candidates

    zero = measured <= ZERO_KW
    zero_item = CaseEvidence(
        rule="unexpected_zero", tick=tick, asset_id=target.asset_id, farm_time=ac.scheduled_at_farm,
        quality="usable", summary="Near-zero AC power with usable sunlight and available export capacity",
        samples=links(ac, reference, limit), metrics={"expected_kw": constrained_expected, "measured_kw": measured},
        trusted_reference=reference.channel,
    ) if zero else None
    confirmed_zero = memory.persistent(target.asset_id, "unexpected_zero", zero_item, hits=ZERO_HITS)
    if confirmed_zero:
        candidates.append(Candidate(target.asset_id, "equipment", confirmed_zero))
    if ac_unconstrained(target, expected, state, controller["state"]):
        evidence = loss_evidence(
            memory, tick, target, ac, expected, measured, reference, [state, controller["state"]],
        )
    else:
        evidence = dc_peer_loss(memory, tick, target, channels["dc_power"], reference, controller["state"], peers)
    if evidence:
        candidates.append(Candidate(target.asset_id, "equipment", evidence))
    return candidates


def dc_peer_loss(memory, tick, target, dc, reference, controller, peers):
    measured = number(dc)
    usable_peers = [(peer, reading, number(reading)) for peer, reading in peers if peer.asset_id != target.asset_id]
    usable_peers = [(peer, reading, kw) for peer, reading, kw in usable_peers
                    if kw is not None and kw > peer.dc_kw * MIN_CAPACITY_FRACTION]
    if measured is None or len(usable_peers) < 3:
        return []
    expected = median(kw / peer.dc_kw for peer, _, kw in usable_peers) * target.dc_kw
    context = [controller, *(reading for _, reading, _ in usable_peers)]
    return loss_evidence(memory, tick, target, dc, expected, measured, reference, context, boundary="DC")


def loss_evidence(memory, tick, target, reading, expected, measured, reference, context, *, boundary="AC"):
    residual = (expected - measured) / max(expected, POWER_FLOOR_KW)
    finding = None
    if measured > ZERO_KW and residual > LOSS_FRACTION:
        finding = CaseEvidence(
            rule="loss", tick=tick, asset_id=target.asset_id, farm_time=reading.scheduled_at_farm,
            quality="usable", summary=f"Measured {boundary} power below the bounded {boundary} reference",
            samples=links(reading, reference, *context),
            metrics={"expected_kw": expected, "measured_kw": measured, "loss_fraction": residual},
            trusted_reference=reference.channel,
        )
    return memory.persistent(target.asset_id, "loss", finding)


def localized_against_peers(
    target: ElectricalTarget, channels: dict[str, Observation],
    peers: list[tuple[ElectricalTarget, dict[str, Observation]]], channel: str,
) -> bool:
    """Preserve a scoped contradiction only if there are comparable unaffected peers."""
    rating = "ac_kw" if channel == "ac_power" else "dc_kw"
    measured = number(channels[channel])
    comparable = [
        (number(readings[channel]), getattr(peer, rating))
        for peer, readings in peers if peer.asset_id != target.asset_id
    ]
    normalized = [kw / capacity for kw, capacity in comparable if kw is not None and kw > capacity * MIN_CAPACITY_FRACTION]
    if measured is None or len(normalized) < 3:
        return False
    return measured / getattr(target, rating) < median(normalized) * (1 - LOSS_FRACTION)


def coherent_block_loss(block_id: str, per_inverter: list[Candidate]) -> Candidate | None:
    """A common confirmed loss across a block supports the block measurement boundary."""
    ticks: dict[int, list[CaseEvidence]] = defaultdict(list)
    for candidate in per_inverter:
        for item in candidate.evidence:
            if item.rule == "loss":
                ticks[item.tick].append(item)

    evidence = []
    for tick, same_minute in sorted(ticks.items()):
        if len(same_minute) != len(per_inverter):
            continue
        expected = sum(item.metrics["expected_kw"] for item in same_minute)
        measured = sum(item.metrics["measured_kw"] for item in same_minute)
        by_sample = {
            (sample.sample_id, sample.observed_at): sample for item in same_minute for sample in item.samples
        }
        evidence.append(CaseEvidence(
            rule="loss", tick=tick, farm_time=same_minute[0].farm_time, asset_id=block_id, quality="usable",
            summary="Comparable inverter measurements show a common loss across this block",
            samples=list(by_sample.values()), trusted_reference=same_minute[0].trusted_reference,
            metrics={"expected_kw": expected, "measured_kw": measured,
                     "loss_fraction": (expected - measured) / max(expected, POWER_FLOOR_KW)},
        ))
    return Candidate(block_id, "equipment", evidence) if evidence else None
