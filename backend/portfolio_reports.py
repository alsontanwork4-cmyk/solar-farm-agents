"""Produce bounded reports from committed, audience-shareable ledger facts."""

from datetime import timedelta
from math import isfinite

from .case_contracts import CaseEvidence
from .case_store import case_summary
from .inspection_jobs_contracts import InspectionJob
from .portfolio_contracts import CaseOutcome, EvidenceRef, WorkCharge
from .recovery_store import in_scope, records

CASE_LIMIT = 8
CHARGE_DETAIL_LIMIT = 8
CLOSED_SQL = "('resolved', 'closed_unresolved')"


def detector_reference(db, case, item):
    if item.rule == "operator_request":
        original = db.execute("""
            SELECT caller_id FROM conversation_turns WHERE id = ? AND run_id = ?
              AND json_extract(accepted, '$.case_id') = ?
        """, (item.subject, case.run_id, case.id)).fetchone()
        author = original["caller_id"] if original else (
            case.actor_id if item.subject == case.causation_id else "operator"
        )
        return EvidenceRef(id=item.id, source_id="operations-group" if original else "operator-ledger",
                           evidence_kind="operator_report", author_id=author,
                           asset_id=item.asset_id, farm_time=item.farm_time)
    return EvidenceRef(id=item.id, source_id="synthetic-telemetry", author_id="detector",
                       evidence_kind="simulated_observation", asset_id=item.asset_id, farm_time=item.farm_time)


def power_boundary(db, item):
    # The detector records the measured power first. A peer reading cannot
    # substitute for an absent or stale measured channel.
    asset, _, channel = item.samples[0].sample_id.rpartition(":")
    if channel not in ("ac_power", "dc_power") or item.rule == "unexpected_zero" and channel != "ac_power":
        return None
    actual = item.samples[0]
    if (actual.observed_at != item.farm_time or actual.scheduled_at != item.farm_time
            or (asset != item.asset_id and not in_scope(db, item.asset_id, asset))):
        return None
    if not any(link.sample_id.endswith(f":{item.trusted_reference}") and
               link.observed_at == link.scheduled_at == item.farm_time for link in item.samples[1:]):
        return None
    return "DC" if channel == "dc_power" else "AC"


def energy_outcome(db, clock, case, start, end):
    def at_tick(instant):
        return clock.tick - (clock.farm_time - instant) // timedelta(minutes=1)

    from_tick, through_tick = max(case.onset_tick, at_tick(start)), at_tick(end)
    # Each sample represents one committed simulator minute. Keep electrical
    # boundaries separate and never extrapolate across gaps or sum nested cases.
    by_boundary = {"AC": {}, "DC": {}}
    for row in db.execute("""
        SELECT record FROM case_evidence WHERE case_id = ? AND asset_id = ? AND rule IN ('loss', 'unexpected_zero')
          AND tick BETWEEN ? AND ?
        ORDER BY tick, rule <> 'unexpected_zero', subject
    """, (case.id, case.asset_id, from_tick, through_tick)):
        item = CaseEvidence.model_validate_json(row[0])
        if (item.quality != "usable" or not item.trusted_reference
                or not {"expected_kw", "measured_kw"} <= item.metrics.keys() or not item.samples):
            continue
        if any(not isfinite(item.metrics[key]) or item.metrics[key] < 0 for key in ("expected_kw", "measured_kw")):
            continue
        boundary = power_boundary(db, item)
        if boundary:
            by_boundary[boundary].setdefault(item.tick, item)
    boundary = next((key for key, series in by_boundary.items() if series), None)
    losses = list(by_boundary[boundary].values()) if boundary else []
    evidence = [detector_reference(db, case, item) for item in losses[-2:]]
    if not losses:
        row = db.execute("""
            SELECT record FROM case_evidence WHERE case_id = ?
            AND json_extract(record, '$.farm_time') <= ? ORDER BY tick DESC, rowid DESC LIMIT 1
        """, (case.id, end.isoformat())).fetchone()
        if row:
            item = CaseEvidence.model_validate_json(row[0])
            evidence.append(detector_reference(db, case, item))


    recovery = next((record for record in reversed(records(db, case.id))
                     if record.verdict and start <= record.verdict.verified_at <= end), None)
    recovered, restored_fraction, recovery_boundary, recovered_minutes, export_delta = None, None, None, 0, None
    if recovery:
        verdict = recovery.verdict
        draft = recovery.contract.draft
        evidence.append(EvidenceRef(id=verdict.id, source_id="synthetic-telemetry", author_id="recovery-calculator",
                                    asset_id=draft.asset_id, farm_time=verdict.verified_at))
        if verdict.window.status == "recovered" and draft.measurement in ("ac_pi", "dc_pi"):
            calculation = verdict.window.calculation
            restored_fraction = calculation.restored_fraction
            recovery_boundary = "AC" if draft.measurement == "ac_pi" else "DC"
            minutes = {}
            for item in verdict.window.post_evidence:
                sample = item.sample
                if (not item.reasons and item.pi is not None and sample.expected is not None
                        and start <= sample.farm_time <= end):
                    minutes.setdefault(sample.farm_time, sample.expected)
            if minutes and calculation.gain is not None:
                recovered_minutes = len(minutes)
                recovered = round(sum(minutes.values()) * max(0, calculation.gain) / 60, 3)

    job_row = db.execute("""
        SELECT record FROM inspection_jobs WHERE case_id = ? AND run_id = ?
          AND json_extract(record, '$.service_comparison.measured_at_farm') BETWEEN ? AND ?
        ORDER BY due_tick DESC LIMIT 1
    """, (case.id, case.run_id, start.isoformat(), end.isoformat())).fetchone()
    export_asset = None
    if job_row:
        job = InspectionJob.model_validate_json(job_row[0])
        comparison = job.service_comparison
        export_asset = comparison.footprint_id
        export_delta = comparison.delivered_export_delta_kw
        evidence.append(EvidenceRef(id=job.id, source_id="field-ledger", author_id=job.requested_by,
                                    asset_id=job.target_id, farm_time=comparison.measured_at_farm))
    covered_minutes = db.execute("""
        SELECT count(*) FROM replay_ticks WHERE run_id = ? AND tick BETWEEN ? AND ?
    """, (case.run_id, from_tick, through_tick)).fetchone()[0]
    return CaseOutcome(
        case_id=case.id, asset_id=case.asset_id, stage=case.stage, evidence=evidence,
        lost_energy_kwh=round(sum(max(0, item.metrics["expected_kw"] - item.metrics["measured_kw"])
                                  for item in losses) / 60, 3) if losses else None,
        loss_boundary=boundary, lost_minutes=len(losses), loss_window_minutes=covered_minutes,
        recovered_energy_kwh=recovered,
        recovery_boundary=recovery_boundary, recovered_minutes=recovered_minutes,
        recovery_asset_id=recovery.contract.draft.asset_id if recovery else None,
        export_comparison_asset_id=export_asset, restored_fraction=restored_fraction,
        measured_incremental_export_kw=export_delta,
    )


def report_totals(db, workspace_id, clock, start, end):
    cases = """
        FROM operational_cases WHERE workspace_id = ? AND run_id = ?
          AND json_extract(record, '$.milestones.detected_at') <= ?
    """
    params = (workspace_id, clock.run_id, end.isoformat())
    count, unresolved = db.execute(f"""
        SELECT count(*), count(*) FILTER (WHERE stage <> 'resolved') {cases}
    """, params).fetchone()
    rows = db.execute(f"""
        SELECT * {cases} ORDER BY stage = 'resolved', last_tick DESC, id LIMIT ?
    """, (*params, CASE_LIMIT)).fetchall()
    jobs = """
        FROM inspection_jobs WHERE workspace_id = ? AND run_id = ?
          AND json_extract(record, '$.completed_at_farm') BETWEEN ? AND ?
          AND json_extract(record, '$.charged_usd') > 0
    """
    job_params = (workspace_id, clock.run_id, start.isoformat(), end.isoformat())
    amount, job_count = db.execute(f"SELECT coalesce(sum(json_extract(record, '$.charged_usd')), 0), count(*) {jobs}",
                                   job_params).fetchone()
    charges = [
        WorkCharge(id=job.id, source_id="field-ledger", author_id=job.requested_by,
                   asset_id=job.target_id, farm_time=job.completed_at_farm,
                   charged_usd=job.charged_usd, outcome=job.status)
        for row in db.execute(f"SELECT record {jobs} ORDER BY due_tick DESC, id LIMIT ?", (*job_params, CHARGE_DETAIL_LIMIT))
        if (job := InspectionJob.model_validate_json(row[0]))
    ]
    return dict(case_count=count, unresolved_count=unresolved, charged_work_usd=amount, charged_job_count=job_count,
                case_outcomes=[energy_outcome(db, clock, case_summary(row), start, end) for row in rows],
                work_evidence=charges, limitations=[
                    "Simulated outcomes and charged field work. AI allowance is tracked separately.",
                    "Loss coverage counts distinct qualified minutes against committed minutes in the case reporting window. Gaps have no estimate.",
                    "Recovered energy uses the verified PI gain and eligible minute power. AC or DC recovery is separate from the same-minute simulated export comparison in kW.",
                    "Current dispositions are shown as of generation. Evidence and charge references are representative when the list is capped.",
                ])
