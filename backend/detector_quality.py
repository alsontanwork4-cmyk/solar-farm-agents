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
    start = meter.interval_start_farm
    if start is not None and start >= aligned:
        measured = None
    limit = number(export_limit) if export_limit.scheduled_at_farm == aligned else None
    excluded = {}
    for row in inverters:
        if number(row) is None:
            excluded[row.asset_id] = row.quality if row.quality != "good" else "unaligned"
        elif (row.interval_start_farm, row.scheduled_at_farm) != (start, aligned):
            excluded[row.asset_id] = "unaligned"
    missing = sorted(excluded)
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
        interval_start_farm=start, meter_quality=meter.quality, inverter_exclusions=excluded,
    )


def telemetry_gap(
    memory: DetectorMemory, tick: int, sample: Observation, meter: Observation | None = None,
    report: MeterReconciliation | None = None,
) -> Candidate | None:
    if usable(sample):
        memory.gaps.pop(sample.id, None)
        return None
    quality = "stale" if sample.observed_at_farm is not None else "missing"
    label = f'Inverter {sample.asset_id} {sample.label.lower()}' if meter else f'{sample.asset_id} {sample.label.lower()}'
    finding = CaseEvidence(
        rule=quality, tick=tick, farm_time=sample.scheduled_at_farm, asset_id=sample.asset_id,
        quality=quality, subject=sample.channel,
        summary=f"{label} is {quality}", samples=links(sample, include_quality=True),
    )
    gap = memory.gaps.setdefault(sample.id, [])
    gap.append(finding)
    del gap[:-MISSED_SAMPLES]
    if len(gap) < MISSED_SAMPLES:
        return None

    evidence = list(gap)
    if meter is not None and report is not None:
        metrics = {"covered_inverters": report.covered_inverters, "total_inverters": report.total_inverters}
        if report.measured_export_kw is not None:
            metrics["measured_export_kw"] = report.measured_export_kw
        evidence.append(CaseEvidence(
            rule="meter_coverage", tick=tick, farm_time=sample.scheduled_at_farm, asset_id=sample.asset_id,
            quality=quality, summary=("Independent export is measured, with incomplete inverter coverage. "
                                     "The coverage gap cannot establish this inverter's output."
                                     if report.measured_export_kw is not None else
                                     "Independent export and inverter coverage are incomplete."),
            samples=links(sample, meter, include_quality=True), metrics=metrics,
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
