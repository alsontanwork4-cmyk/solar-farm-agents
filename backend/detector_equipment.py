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
CEILING_TOLERANCE = 0.02
MIN_PEERS = 3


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


def ac_loss_reference(
    target: ElectricalTarget, expected: float, state: Observation, controller: Observation,
    reference: Observation, same_side_peers: list[tuple[ElectricalTarget, dict[str, Observation]]],
) -> tuple[float, list[Observation]] | None:
    if ac_unconstrained(target, expected, state, controller):
        return expected, []
    if (
        expected < target.ac_kw or not usable(state) or state.value in ("Clipping", "Curtailed")
        or controller.value != "Normal"
    ):
        return None

    established_ceiling = []
    for peer, readings in same_side_peers:
        peer_ac, peer_state = readings["ac_power"], readings["state"]
        measured = number(peer_ac)
        if (
            peer.asset_id != target.asset_id and measured is not None
            and peer_ac.scheduled_at_farm == peer_state.scheduled_at_farm == reference.scheduled_at_farm
            and usable(peer_state) and peer_state.value == "Clipping"
            and measured >= peer.ac_kw * (1 - CEILING_TOLERANCE)
        ):
            established_ceiling.append(peer_ac)
    if len(established_ceiling) >= MIN_PEERS:
        return target.ac_kw, established_ceiling
    return None


def equipment_concerns(
    memory: DetectorMemory, tick: int, target: ElectricalTarget, channels: dict[str, Observation],
    reference: Observation | None, controller: dict[str, Observation], farm_ac_kw: float,
    peers: list[tuple[ElectricalTarget, Observation]],
    same_side_peers: list[tuple[ElectricalTarget, dict[str, Observation]]],
) -> list[Candidate]:
    ac, state, alarm = (channels[key] for key in ("ac_power", "state", "alarm"))
    limit = controller["export_limit"]
    if state.value == "Service isolation":
        return []
    candidates = []
    if (usable(alarm) and alarm.value != "None reported") or (usable(state) and state.value == "Tripped"):
        candidates.append(Candidate(target.asset_id, "equipment", [CaseEvidence(
            rule="alarm", tick=tick, asset_id=target.asset_id, farm_time=alarm.scheduled_at_farm,
            quality="usable", summary=f"Operating state {state.value}. Active alarm {alarm.value}.",
            samples=links(state, alarm, ac, channels["dc_power"], channels["temperature"], limit, controller["state"]),
        )]))

    controller_state = controller["state"]
    if reference is None or not usable(controller_state):
        return candidates

    expected = bounded_ac(target, reference)
    measured, export_limit = number(ac), number(limit)
    ac_reference = None
    if (
        expected is not None and measured is not None and export_limit is not None
        and ac.scheduled_at_farm == state.scheduled_at_farm == reference.scheduled_at_farm
        == limit.scheduled_at_farm == controller_state.scheduled_at_farm
    ):
        constrained_expected = min(expected, target.ac_kw, export_limit / farm_ac_kw * target.ac_kw)
        if constrained_expected > target.ac_kw * MIN_CAPACITY_FRACTION:
            zero_item = CaseEvidence(
                rule="unexpected_zero", tick=tick, asset_id=target.asset_id, farm_time=ac.scheduled_at_farm,
                quality="usable", summary="Near-zero AC power with usable sunlight and available export capacity",
                samples=links(ac, reference, limit), metrics={"expected_kw": constrained_expected, "measured_kw": measured},
                trusted_reference=reference.channel,
            ) if measured <= ZERO_KW else None
            confirmed_zero = memory.persistent(target.asset_id, "unexpected_zero", zero_item, hits=ZERO_HITS)
            if confirmed_zero:
                candidates.append(Candidate(target.asset_id, "equipment", confirmed_zero))
            ac_reference = ac_loss_reference(target, expected, state, controller_state, reference, same_side_peers)
    if ac_reference is not None:
        expected_ac, support = ac_reference
        evidence = loss_evidence(
            memory, tick, target, ac, expected_ac, measured, reference, [state, controller_state, *support],
        )
    else:
        evidence = dc_peer_loss(memory, tick, target, channels["dc_power"], reference, controller_state, peers)
    if evidence:
        candidates.append(Candidate(target.asset_id, "equipment", evidence))
    return candidates


def dc_peer_loss(memory, tick, target, dc, reference, controller, peers):
    measured, poa = number(dc), number(reference)
    if (
        measured is None or poa is None or poa < MIN_POA
        or dc.scheduled_at_farm != reference.scheduled_at_farm
        or dc.scheduled_at_farm != controller.scheduled_at_farm
    ):
        return []
    usable_peers = []
    for peer, reading in peers:
        if peer.asset_id == target.asset_id or reading.scheduled_at_farm != dc.scheduled_at_farm:
            continue
        power = number(reading)
        if power is not None and power > peer.dc_kw * MIN_CAPACITY_FRACTION:
            usable_peers.append((peer, reading, power))
    if len(usable_peers) < MIN_PEERS:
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
    return memory.persistent(target.asset_id, "loss", finding, boundary=boundary)


def peer_loss_support(
    target: ElectricalTarget, reading: Observation,
    peers: list[tuple[ElectricalTarget, dict[str, Observation]]],
) -> list[Observation]:
    """Find aligned peers whose capacity-normalized output supports a scoped loss."""
    rating = "ac_kw" if reading.channel == "ac_power" else "dc_kw"
    measured = number(reading)
    if measured is None:
        return []

    comparable = []
    for peer, channels in peers:
        sample = channels[reading.channel]
        if peer.asset_id == target.asset_id or sample.scheduled_at_farm != reading.scheduled_at_farm:
            continue
        power, capacity = number(sample), getattr(peer, rating)
        if power is not None and power > capacity * MIN_CAPACITY_FRACTION:
            comparable.append((sample, power / capacity))
    if len(comparable) < MIN_PEERS:
        return []
    expected = median(ratio for _, ratio in comparable)
    if measured / getattr(target, rating) >= expected * (1 - LOSS_FRACTION):
        return []
    return [sample for sample, _ in comparable]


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
