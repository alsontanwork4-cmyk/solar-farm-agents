"""Compare installed aggregate inputs sharing a single inverter operating point."""

from collections import defaultdict
from statistics import median

from .case_contracts import CaseEvidence
from .detector import LOSS_FRACTION, MIN_POA, Candidate, links, number


def installed_inputs(db):
    result = defaultdict(lambda: defaultdict(list))
    for row in db.execute("""
        SELECT m.parent_id AS inverter, m.id AS input, s.id, s.dc_kw
        FROM assets m JOIN assets s ON s.parent_id = m.id
        WHERE m.kind = 'mppt' AND s.kind = 'string' ORDER BY m.id, s.id
    """):
        result[row["inverter"]][row["input"]].append((row["id"], row["dc_kw"]))
    return result


def mppt_concerns(memory, samples, inputs, targets, readings, references, controller):
    if controller["state"].value != "Normal":
        return
    # An input intentionally taken out of service is excluded as a peer and candidate.
    isolated = {string for string, starts, due in samples.model.isolations if starts <= samples.tick < due}
    for inverter, channels in inputs.items():
        reference = references.for_side(targets[inverter].side)
        if (reference is None or (number(reference) or 0) < MIN_POA
                or readings[inverter]["state"].value not in ("Operating", "Clipping")):
            continue
        points = {}
        for input_id, strings in channels.items():
            if isolated.isdisjoint(string for string, _ in strings):
                voltage, current = samples.model.mppt_readings(samples.tick, input_id, inverter, strings)
                points[input_id] = (voltage, current, sum(kw for _, kw in strings))
        for input_id, (voltage, current, rating) in points.items():
            peers = sorted((v * a / kw, peer) for peer, (v, a, kw) in points.items() if peer != input_id)
            if len(peers) < 3:
                continue
            expected_per_kw = median(value for value, _ in peers)
            expected = expected_per_kw * rating / 1000
            measured = voltage * current / 1000
            evidence = None
            if expected > .1 * rating and measured < (1 - LOSS_FRACTION) * expected:
                peer = peers[len(peers) // 2][1]
                evidence = CaseEvidence(
                    rule="loss", tick=samples.tick, asset_id=input_id, farm_time=samples.farm_time, quality="usable",
                    summary="Aggregate MPPT voltage and current show a sustained loss relative to inputs on the same inverter.",
                    samples=links(
                        *samples.mppt_observations(input_id, voltage, current),
                        *samples.mppt_observations(peer, *points[peer][:2]), reference, readings[inverter]["state"],
                    ),
                    metrics={"expected_kw": expected, "measured_kw": measured, "loss_fraction": 1 - measured / expected},
                    trusted_reference=reference.channel,
                )
            confirmed = memory.persistent(input_id, "loss", evidence)
            if confirmed:
                yield Candidate(input_id, "equipment", confirmed)
