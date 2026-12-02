"""Preregistered transfer-instrument checks for one installed irradiance channel."""

from datetime import timedelta

from .cleaning_replay import committed_readings
from .inspection_jobs_contracts import InspectionAssignment, InspectionEvidence, InspectionJob
from .recovery_contracts import RecoveryCheck, RecoveryDraft, RecoveryObservation, RecoveryServiceTarget, RecoverySource
from .sensor_observations import (
    MAX_REFERENCE_W_M2, PORTABLE_CALIBRATION, REFERENCE_REGIME, SENSOR_MEASUREMENT, TARGETS,
    contract_criteria, reference_pair, relative_difference,
)
from .seed import WEATHER_ID, WORKSPACE_ID

ACTION = 'sensor_recalibrate'


def targets_supported(job):
    if job.quote.inspection_type != 'sensor_check' or not job.evidence or job.evidence.quality != 'usable':
        return ()
    supported = []
    for target in job.evidence.covered_asset_ids:
        differences = {pair.installed.observed_at_farm: delta for pair in job.evidence.reference_pairs
                       if pair.target_id == target and (delta := relative_difference(pair)) is not None}
        if max(sum(value > .10 for value in differences.values()), sum(value < -.10 for value in differences.values())) >= 10:
            supported.append(target)
    return tuple(supported)


def scoped_targets(job, report):
    if not job.evidence or not report or report.evidence_id != job.evidence.id or report.disposition != 'scoped_observation':
        return ()
    supported = targets_supported(job)
    return tuple(target for claim in report.claims if claim.kind == 'reference_difference'
                 for target in claim.asset_ids if target in supported)


def sensor_choices(db, case, *, consumer=None):
    from .electrical_recovery import electrical_findings

    if case.category != 'reference' or case.asset_id != WEATHER_ID:
        return ()
    return tuple(RecoveryServiceTarget(action=ACTION, target_id=target, evidence_ids=(job.evidence.id,))
                 for job, report in electrical_findings(db, case, consumer=consumer) for target in scoped_targets(job, report))


def source_for(job, target, kind):
    channel = target.partition(':')[2]
    return RecoverySource(
        id=f'{job.id}:{kind}:{channel}', run_id=job.run_id, asset_id=WEATHER_ID, kind=kind,
        measurement=SENSOR_MEASUREMENT, calibration=PORTABLE_CALIBRATION,
        poa_reference_id=f'{job.id}:portable:{channel}',
    )


def observation(pair, source, tick):
    value = pair.reference.value
    return RecoveryObservation(
        id=f'{source.id}:{tick}', source_id=source.id, run_id=source.run_id, asset_id=source.asset_id,
        farm_time=pair.installed.scheduled_at_farm, measured=pair.installed.value,
        expected=value if value and value > 0 else None, poa_wm2=value, poa_reference_id=pair.reference.source_id,
        poa_quality='trusted' if pair.qualified else 'missing' if value is None else 'suspect',
        quality='usable' if pair.qualified else 'incomplete', regime=REFERENCE_REGIME,
        correlation_group=f'farm-minute:{tick}', clipped=False, curtailed=False, reference_pair=pair,
    )


def baseline(db, job, target):
    due = db.execute('SELECT due_tick FROM inspection_jobs WHERE id = ?', (job.id,)).fetchone()[0]
    source = source_for(job, target, 'faulted_baseline')
    pairs = [pair for pair in job.evidence.reference_pairs if pair.target_id == target]
    return tuple(observation(pair, source, due - int((job.due_at_farm - pair.installed.scheduled_at_farm)
                                                    / timedelta(minutes=1))) for pair in pairs)


def draft_for(db, clock, case, criteria, job, target):
    from .recovery_store import records

    criteria = contract_criteria(criteria)
    start = clock.farm_time - timedelta(minutes=clock.tick - case.onset_tick)
    end = clock.farm_time - timedelta(minutes=clock.tick - case.last_tick)
    samples = tuple(row for row in baseline(db, job, target) if start <= row.farm_time <= end)
    if len(samples) < max(10, criteria.pre_samples):
        return None
    versions = records(db, case.id, include_post=False)
    return RecoveryDraft(
        asset_id=WEATHER_ID, measurement=SENSOR_MEASUREMENT, reference_kind='portable_transfer',
        reference_source_ids=(), baseline_source_ids=(source_for(job, target, 'faulted_baseline').id,),
        post_source_ids=(source_for(job, target, 'follow_up').id,),
        reference_from=samples[0].farm_time, reference_until=samples[-1].farm_time,
        baseline_from=samples[0].farm_time, baseline_until=samples[-1].farm_time,
        expected_effect='The serviced instrument agrees with the same qualified co-located portable reference.',
        calibration=PORTABLE_CALIBRATION, regime=REFERENCE_REGIME, max_poa=MAX_REFERENCE_W_M2,
        max_poa_difference=criteria.maximum_poa_difference,
        supersedes_id=versions[-1].contract.id if versions else None,
        service_target=RecoveryServiceTarget(action=ACTION, target_id=target, evidence_ids=(job.evidence.id,)),
    )


def recovery_drafts(db, clock, case, criteria, job, report):
    from .recovery_service import ingest

    if case.category != 'reference':
        return ()
    drafts = []
    for target in scoped_targets(job, report):
        draft = draft_for(db, clock, case, criteria, job, target)
        if draft is not None:
            ingest(db, clock, case.run_id, sources=(source_for(job, target, 'faulted_baseline'),
                                                    source_for(job, target, 'follow_up')),
                   observations=baseline(db, job, target))
            drafts.append(draft)
    return tuple(drafts)


def original_check(db, contract, *, require_synthesis=True):
    from .inspection_jobs import validated
    from .memory_context import operational_sources
    from .recovery_store import task_record

    target = contract.draft.service_target
    if not target or not contract.registration_task_id:
        return None
    if any('synthetic-telemetry' not in operational_sources(db, WORKSPACE_ID, role)
           for role in ('platform_engineer', 'field_ops_manager')):
        return None
    row = db.execute('''
        SELECT j.record AS job, a.record AS assignment FROM inspection_steps s
        JOIN inspection_jobs j ON j.assignment_id = s.assignment_id
        JOIN inspection_assignments a ON a.id = s.assignment_id
        JOIN replay_clock c ON c.run_id = j.run_id
        WHERE s.task_id = ? AND j.case_id = ? AND j.run_id = ?
          AND json_extract(a.record, '$.context_epoch') = c.context_epoch
    ''', (contract.registration_task_id, contract.case_id, contract.run_id)).fetchone()
    if row is None:
        return None
    job = InspectionJob.model_validate_json(row['job'])
    grant = InspectionAssignment.model_validate_json(row['assignment'])
    task = task_record(db, contract.registration_task_id)
    interpretation_id = f'{grant.id}:inspection_interpretation'
    prior = task_record(db, interpretation_id)
    if (task.kind != 'inspection_synthesis' or task.recipient != 'platform_engineer'
            or job.status != 'completed' or job.recovery_problem or not job.evidence or job.returned_at_farm
            or job.completed_at_farm != job.evidence.captured_at_farm or job.charged_usd != 80
            or grant.allowed_types != ('sensor_check',) or job.target_id not in grant.target_ids
            or target.evidence_ids != (job.evidence.id,) or not validated(db, interpretation_id)
            or target.target_id not in scoped_targets(job, prior.inspection_account)):
        return None
    if require_synthesis and (not validated(db, task.id) or target.target_id not in scoped_targets(job, task.inspection_account)):
        return None
    return job


def validate_draft(db, clock, case, draft, criteria, task_id):
    from types import SimpleNamespace

    candidate = SimpleNamespace(draft=draft, registration_task_id=task_id, case_id=case.id, run_id=case.run_id)
    check = original_check(db, candidate, require_synthesis=False)
    if (case.category != 'reference' or draft.measurement != SENSOR_MEASUREMENT or not check
            or draft != draft_for(db, clock, case, criteria, check, draft.service_target.target_id)):
        return None
    return check


def sensor_input(db, clock, source, sample=None, record=None):
    """Resolve sensor inputs from their original visit or the bound return, never from an asserted value."""
    from .replay import site_for_replay
    from .replay_measurements import replay_model

    job_id, _, channel = source.id.split(':', 2) if source.id.count(':') == 2 else ('', '', '')
    target = f'{WEATHER_ID}:{channel}'
    row = db.execute('SELECT record FROM inspection_jobs WHERE id = ? AND run_id = ?', (job_id, clock.run_id)).fetchone()
    if row is None or target not in TARGETS or source.kind not in ('faulted_baseline', 'follow_up'):
        return False
    check = InspectionJob.model_validate_json(row[0])
    if source != source_for(check, target, source.kind) or target not in targets_supported(check):
        return False
    if sample is None:
        return True
    if source.kind == 'faulted_baseline':
        return record is None and sample in baseline(db, check, target)
    if (record is None or source not in record.contract.sources or record.contract.draft.service_target.target_id != target
            or not returned_sensor_job(db, record.contract, record.service) or not original_check(db, record.contract)):
        return False
    minutes = (clock.farm_time - sample.farm_time) / timedelta(minutes=1)
    if minutes < 0 or not minutes.is_integer() or sample.farm_time < record.window_start:
        return False
    tick = clock.tick - int(minutes)
    model = replay_model(db, site_for_replay(db))
    return follow_up(db, model, tick, source, target, check) == sample


def follow_up(db, model, tick, source, target, check):
    frame = committed_readings(db, model, source.run_id, tick)
    if frame.arrived_at is None:
        return None
    return observation(reference_pair(frame, target, check.id), source, tick)


def apply_service(db, clock, model, job, contract):
    check = original_check(db, contract)
    corrected = bool(check and model.fixture.sensor_recalibration_effective)
    db.execute('INSERT INTO sensor_recalibration_effects VALUES (?, ?, ?, ?, ?)',
               (job.id, clock.run_id, job.target_id, clock.tick, corrected))
    return InspectionEvidence(
        id=f'{job.id}:evidence', source_id='synthetic-telemetry', captured_at_farm=clock.farm_time,
        quality='usable', covered_asset_ids=[job.target_id],
        limitations=['Simulated calibration attendance and return cover one reported irradiance channel. '
                     'Code verifies agreement with independent follow-up samples. Generated and exported energy are unchanged.'],
    )


def returned_sensor_job(db, contract, service):
    if service is None:
        return None
    row = db.execute('''
        SELECT j.record, e.target_id FROM sensor_recalibration_effects e JOIN inspection_jobs j ON j.id = e.job_id
        WHERE j.id = ? AND j.case_id = ? AND j.run_id = ? AND e.run_id = j.run_id AND e.effective_tick = j.due_tick
    ''', (service.id, contract.case_id, contract.run_id)).fetchone()
    if row is None:
        return None
    job = InspectionJob.model_validate_json(row['record'])
    if (job.quote.inspection_type != ACTION or job.status != 'completed' or job.recovery_problem
            or job.recovery_contract_id != contract.id or job.recovery_contract_version != contract.version
            or not job.evidence or job.charged_usd != 120
            or job.target_id != row['target_id'] or job.target_id != contract.draft.service_target.target_id
            or (service.asset_id, service.attended_at, service.work_completed_at, service.returned_to_service_at)
            != (job.target_id, job.attended_at_farm, job.completed_at_farm, job.returned_at_farm)):
        return None
    return job


def verification_checks(contract, service, qualified):
    from .recovery_numerics import SupportedCheck, eligible

    rows = eligible(qualified)
    if not rows:
        return ()
    last = rows[-1].sample
    return tuple(SupportedCheck(RecoveryCheck(
        id=f'{service.id}:{name}:{last.id}', check=name, run_id=contract.run_id, asset_id=contract.draft.asset_id,
        farm_time=last.farm_time, outcome='pass', evidence_id=last.id,
    )) for name in contract.component_checks)


def release_supported_hold(db, clock, case, job, task_id):
    from .case_contracts import CaseHold
    from .recovery_store import records

    latest = records(db, case.id, include_post=False)
    if (not latest or latest[-1].contract.registration_task_id != task_id
            or latest[-1].contract.draft.measurement != SENSOR_MEASUREMENT
            or latest[-1].contract.pi_ref is None or not original_check(db, latest[-1].contract)):
        return
    hold_id = f'{case.id}:trusted-evidence'
    row = db.execute('SELECT record FROM case_holds WHERE id = ? AND case_id = ?', (hold_id, job.case_id)).fetchone()
    if row:
        hold = CaseHold.model_validate_json(row[0])
        if hold.released_at is None and hold.actor_id == 'detector':
            db.execute('UPDATE case_holds SET record = ? WHERE id = ?', (
                hold.model_copy(update={'released_at': clock.farm_time}).model_dump_json(), hold_id,
            ))


def collect_samples(db, clock, model):
    from .recovery_numerics import observation_interval, post_eligibility
    from .recovery_service import ingest
    from .recovery_store import get_contract

    first = False
    for row in db.execute('''
        SELECT w.contract_id FROM recovery_windows w JOIN sensor_recalibration_effects e ON e.job_id = w.service_id
        JOIN inspection_jobs j ON j.id = e.job_id LEFT JOIN recovery_verdicts v ON v.contract_id = w.contract_id
        WHERE e.run_id = ? AND v.contract_id IS NULL AND json_extract(j.record, '$.recovery_problem') IS NULL
    ''', (clock.run_id,)).fetchall():
        contract_id = row['contract_id']
        _, record, _ = get_contract(db, clock, clock.run_id, contract_id, include_post=False)
        start, end = observation_interval(record.contract, record.window_start)
        if not record.window_start <= clock.farm_time <= end or not (check := original_check(db, record.contract)):
            continue
        source = next(item for item in record.contract.sources if item.kind == 'follow_up')
        sample = follow_up(db, model, clock.tick, source, record.service.asset_id, check)
        if sample is None:
            continue
        eligibility, = post_eligibility(record.contract, record.window_start, (sample,))
        if eligibility.pi is not None:
            first |= db.execute('''
                SELECT 1 FROM recovery_windows w, json_each(w.post_evidence) p
                WHERE w.contract_id = ? AND json_extract(p.value, '$.pi') IS NOT NULL LIMIT 1
            ''', (contract_id,)).fetchone() is None
        ingest(db, clock, clock.run_id, observations=(sample,), contract_id=contract_id,
               rejected_minute=(eligibility,) if clock.farm_time < start or eligibility.pi is None else ())
    return first
