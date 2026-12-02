from .case_contracts import CaseEvidence, MeterReconciliation
from .contracts import Observation
from .detector import POWER_FLOOR_KW, Candidate, DetectorMemory, links, number, usable
from .seed import METER_ID

# Proposed demo defaults for the export measurement boundary and monitor.
MISSED_SAMPLES = 2
METER_DISAGREEMENT = 0.05
METER_MIN_EXPORT_KW = 100
COLLECTION_RATIO = 0.98
STATION_LOAD_KW = 12


def reconcile_meter_vs_inverters(
    tick: int, meter: Observation, inverters: list[Observation], export_limit: Observation,
) -> MeterReconciliation:
    measured = number(meter)
    aligned = meter.scheduled_at_farm
    limit = number(export_limit) if export_limit.scheduled_at_farm == aligned else None
    missing = sorted(row.asset_id for row in inverters if row.scheduled_at_farm != aligned or number(row) is None)
    expected = None
    residual = None
    state = "incomplete"
    if measured is not None and inverters and not missing:
        gross = sum(number(row) for row in inverters)
        expected = max(0.0, gross * COLLECTION_RATIO - STATION_LOAD_KW)
        residual = (expected - measured) / max(expected, measured, POWER_FLOOR_KW)
        above_limit = limit is not None and measured - limit > max(
            METER_MIN_EXPORT_KW, METER_DISAGREEMENT * limit,
        )
        state = "discrepant" if above_limit or (
            max(expected, measured) >= METER_MIN_EXPORT_KW and abs(residual) > METER_DISAGREEMENT
        ) else "consistent"
    return MeterReconciliation(
        tick=tick, farm_time=meter.scheduled_at_farm, state=state,
        covered_inverters=len(inverters) - len(missing), total_inverters=len(inverters),
        missing_inverter_ids=missing, measured_export_kw=measured,
        expected_export_kw=expected, residual_fraction=residual,
    )


def telemetry_gap(
    memory: DetectorMemory, tick: int, sample: Observation, meter: Observation | None = None,
) -> Candidate | None:
    if usable(sample):
        memory.gaps.pop(sample.id, None)
        return None
    quality = "stale" if sample.observed_at_farm is not None else "missing"
    finding = CaseEvidence(
        rule=quality, tick=tick, farm_time=sample.scheduled_at_farm, asset_id=sample.asset_id,
        quality=quality, subject=sample.channel, summary=f"{sample.label} is {quality}", samples=links(sample),
    )
    gap = memory.gaps.setdefault(sample.id, [])
    gap.append(finding)
    del gap[:-MISSED_SAMPLES]
    if len(gap) < MISSED_SAMPLES:
        return None

    evidence = list(gap)
    if meter is not None:
        evidence.append(CaseEvidence(
            rule="meter_coverage", tick=tick, farm_time=sample.scheduled_at_farm, asset_id=sample.asset_id,
            quality=quality, summary="An inverter reading is unavailable for independent export reconciliation",
            samples=links(sample, meter),
        ))
    return Candidate(sample.asset_id, "telemetry", evidence)


def meter_concern(
    memory: DetectorMemory, report: MeterReconciliation, meter: Observation, inverters: list[Observation],
) -> Candidate | None:
    if report.state == "incomplete":
        return None
    item = None
    if report.state == "discrepant":
        item = CaseEvidence(
            rule="meter_discrepancy", tick=report.tick, farm_time=report.farm_time, asset_id=METER_ID,
            quality="usable", summary="Meter export disagrees with complete aligned inverter readings or controller limit",
            samples=links(meter, *inverters),
            metrics={"expected_kw": report.expected_export_kw, "measured_kw": report.measured_export_kw,
                     "residual_fraction": report.residual_fraction},
        )
    evidence = memory.persistent(METER_ID, "meter_discrepancy", item)
    return Candidate(METER_ID, "meter", evidence) if evidence else None
