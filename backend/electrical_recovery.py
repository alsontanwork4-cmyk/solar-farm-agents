"""Shared verified field findings and scoped electrical recovery observations."""

from .cleaning_replay import committed_readings
from .inspection_jobs_contracts import InspectionJob, InspectionReport
from .inverter_protocol import CALIBRATION as INVERTER_CALIBRATION
from .recovery_checks import electrical_return_evidence
from .recovery_numerics import observation_interval, post_eligibility
from .recovery_service import ingest
from .recovery_store import get_contract, read_model


def electrical_findings(db, case, *, consumer=None, limit=12):
    """Only observations carried through validated Field Ops and Platform steps."""
    from .memory_context import reuse_task_memory

    rows = db.execute("""
        SELECT t.id AS task_id, j.record AS job, json_extract(t.record, '$.inspection_account') AS report
        FROM inspection_jobs j JOIN inspection_steps s ON s.assignment_id = j.assignment_id
        JOIN case_tasks t ON t.id = s.task_id
        WHERE j.case_id = ? AND j.run_id = ? AND t.state = 'done'
          AND json_extract(j.record, '$.recovery_problem') IS NULL
          AND json_extract(t.record, '$.kind') = 'inspection_synthesis'
          AND json_extract(t.record, '$.last_outcome.status') = 'validated_success'
        ORDER BY j.rowid DESC LIMIT 12
    """, (case.id, case.run_id)).fetchall()
    findings = []
    for row in rows:
        if row['report'] and reuse_task_memory(db, row['task_id'], consumer):
            findings.append((read_model(InspectionJob, row['job']), read_model(InspectionReport, row['report'])))
            if len(findings) >= limit:
                break
    return findings


def production_observation(db, frame, source):
    if source.calibration == INVERTER_CALIBRATION:
        from .inverter_replay import observation

        return observation(frame, source)
    from .string_fault_replay import boundary, observation

    return observation(frame, source, boundary(db, frame.model, source.asset_id))


def record_return_check(db, clock, record):
    if committed := electrical_return_evidence(db, record.contract, record.service):
        sample, check = committed
        ingest(db, clock, clock.run_id, observations=(sample,), checks=(check,), contract_id=record.contract.id)


def collect_repair_samples(db, clock, model):
    first_eligible = False
    rows = db.execute("""
        SELECT w.contract_id FROM recovery_windows w JOIN electrical_repair_effects e ON e.job_id = w.service_id
        JOIN inspection_jobs j ON j.id = e.job_id
        LEFT JOIN recovery_verdicts v ON v.contract_id = w.contract_id
        WHERE e.run_id = ? AND v.contract_id IS NULL AND json_extract(j.record, '$.recovery_problem') IS NULL
        ORDER BY w.contract_id
    """, (clock.run_id,)).fetchall()
    for row in rows:
        contract_id = row['contract_id']
        _, record, _ = get_contract(db, clock, clock.run_id, contract_id, include_post=False)
        contract = record.contract
        start, end = observation_interval(contract, record.window_start)
        if not start <= clock.farm_time <= end:
            continue
        frame = committed_readings(db, model, clock.run_id, clock.tick)
        source = next(item for item in contract.sources if item.kind == 'follow_up')
        sample = production_observation(db, frame, source)
        eligible, = post_eligibility(contract, record.window_start, (sample,))
        if eligible.pi is not None:
            first_eligible |= db.execute("""
                SELECT 1 FROM recovery_windows w, json_each(w.post_evidence) e
                WHERE w.contract_id = ? AND json_extract(e.value, '$.pi') IS NOT NULL LIMIT 1
            """, (contract_id,)).fetchone() is None
        ingest(db, clock, clock.run_id, observations=(sample,), contract_id=contract_id,
               rejected_minute=(eligible,) if eligible.pi is None else ())
    return first_eligible
