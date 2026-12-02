"""Committed circuit evidence, exact repair effects and affected-input verification."""

from statistics import median

from .cleaning_replay import committed_readings, trusted_poa
from .detector import number
from .detector_mppt import installed_inputs
from .inspection_job_evidence import COLLAR_GAP, MODULE_CURRENT, signal, topology
from .inspection_jobs_contracts import InspectionEvidence, InspectionJob, ServiceComparison
from .recovery_contracts import (
    RecoveryCheck, RecoveryComponentProtocol, RecoveryDraft, RecoveryIrradianceOrigin, RecoveryObservation,
    RecoverySource, RecoveryServiceTarget,
)
from .recovery_numerics import assess_pre_effect, observation_interval, post_eligibility
from .recovery_service import ingest
from .recovery_store import get_contract, read_model, records
from .replay_measurements import MinuteSamples, calibration_arrival, calibration_model, replay_model
from .seed import CONTROLLER_ID, WEATHER_ID
from .solar_day import minute_of_day

CALIBRATION = 'mppt-same-inverter-peer-v1'
PROTOCOLS = {
    'connector_repair': RecoveryComponentProtocol(check='connection-seating', unit='mm', lower=0, upper=.5),
    'module_replace': RecoveryComponentProtocol(check='tested-module-current', unit='ratio', lower=.90, upper=1.10),
}


def circuit_for(db, asset_id):
    return next(row['id'] for row in topology(db, asset_id) if row['kind'] == 'string')


def electrical_findings(db, case):
    """Only observations carried through validated Field Ops and Platform steps."""
    rows = db.execute("""
        SELECT j.record AS job, json_extract(t.record, '$.inspection_account') AS report
        FROM inspection_jobs j JOIN inspection_steps s ON s.assignment_id = j.assignment_id
        JOIN case_tasks t ON t.id = s.task_id
        WHERE j.case_id = ? AND j.run_id = ? AND t.state = 'done'
          AND json_extract(t.record, '$.kind') = 'inspection_synthesis'
          AND json_extract(t.record, '$.last_outcome.status') = 'validated_success'
        ORDER BY j.rowid DESC LIMIT 12
    """, (case.id, case.run_id)).fetchall()
    from .inspection_jobs_contracts import InspectionReport

    return [(read_model(InspectionJob, row['job']), read_model(InspectionReport, row['report'])) for row in rows]


def repair_choices(db, case, *, current=None):
    findings = electrical_findings(db, case)
    if current:
        findings.insert(0, current)
    known = {}
    imbalances = {}
    for job, report in findings:
        evidence = job.evidence
        if evidence.quality != 'usable' or report.disposition != 'scoped_observation':
            continue
        for claim in report.claims:
            if claim.kind == 'current_difference':
                low, high = sorted(evidence.readings, key=lambda item: item.value)
                if low.value <= .90 * high.value:
                    imbalances.setdefault(low.asset_id, evidence.id)
            if claim.kind in ('connector_seating', 'module_test_readings'):
                channel = COLLAR_GAP if claim.kind == 'connector_seating' else MODULE_CURRENT
                for reading in evidence.readings:
                    if reading.channel == channel and reading.quality == 'usable' and reading.asset_id in claim.asset_ids:
                        known.setdefault((claim.kind, reading.asset_id), (reading.value, evidence.id))
    for (claim, target), (value, evidence_id) in known.items():
        if claim == 'connector_seating' and value >= 1 and target in imbalances:
            yield RecoveryServiceTarget(action='connector_repair', target_id=target,
                                        evidence_ids=(evidence_id, imbalances[target]))
        if claim == 'module_test_readings' and value < .88:
            yield RecoveryServiceTarget(action='module_replace', target_id=target, evidence_ids=(evidence_id,))


def boundary(db, model, asset_id):
    inverter = next(row['id'] for row in topology(db, asset_id) if row['kind'] == 'inverter')
    unit = next(item for item in model.inverters if item.asset_id == inverter)
    return unit, installed_inputs(db)[inverter]


def observation(frame, source, circuit_boundary):
    unit, inputs = circuit_boundary
    selected = trusted_poa(frame, unit.side)
    weather = selected or next(item for item in frame.read(WEATHER_ID) if item.channel == source.poa_reference_id)
    state = next(item for item in frame.read(unit.asset_id) if item.channel == 'state')
    controller = next(item for item in frame.read(CONTROLLER_ID) if item.channel == 'state')
    normal = state.value in ('Operating', 'Clipping') and controller.value == 'Normal'
    scoped = source.asset_id
    isolated = {string for string, start, due in frame.model.isolations if start <= frame.tick < due}
    points = {}
    for asset, strings in inputs.items():
        if isolated.isdisjoint(string for string, _ in strings):
            voltage, current = frame.model.mppt_readings(frame.tick, asset, unit.asset_id, strings)
            points[asset] = voltage * current / 1000 / sum(kw for _, kw in strings)
    peers = [value for asset, value in points.items() if asset != scoped]
    rating = sum(kw for _, kw in inputs[scoped])
    measured = points[scoped] * rating if scoped in points else None
    expected = median(peers) * rating if len(peers) >= 3 else 0
    expected = expected if expected >= .1 * rating else None
    quality = 'usable' if measured is not None and expected is not None else 'incomplete'
    return RecoveryObservation(
        id=f'{source.id}:{frame.tick}', source_id=source.id, run_id=source.run_id, asset_id=scoped,
        farm_time=frame.farm_time, measured=measured, expected=expected, poa_wm2=number(weather),
        poa_reference_id=weather.channel,
        poa_quality='trusted' if selected else 'suspect' if weather.value is not None else 'missing',
        poa_origin=RecoveryIrradianceOrigin(
            observation_id=weather.id, source_id=weather.source_id, provenance=weather.provenance,
            quality=weather.quality, observed_at_farm=weather.observed_at_farm,
        ),
        quality=quality, regime='normal' if normal else 'constrained', correlation_group=f'minute:{frame.tick}',
        clipped=state.value == 'Clipping', curtailed=controller.value != 'Normal',
    )


def repair_drafts(db, site, clock, case, criteria, current):
    if db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0] != 'mppt':
        return ()
    choices = tuple(repair_choices(db, case, current=current))
    if not choices:
        return ()
    live = replay_model(db, site)
    archive = calibration_model(live)
    asset = case.asset_id
    target = boundary(db, live, asset)
    ticks = tuple(row[0] for row in db.execute("""
        SELECT tick FROM replay_ticks WHERE run_id = ? AND tick BETWEEN ? AND ? ORDER BY tick LIMIT 60
    """, (clock.run_id, case.onset_tick, case.last_tick)))
    if not ticks:
        return ()
    latest = records(db, case.id)
    drafts = []
    for choice in choices:
        protocol = PROTOCOLS[choice.action]
        sources = [RecoverySource(
            id=f'{CALIBRATION}:{case.id}:{kind}{":"+choice.action if kind == "component_test" else ""}',
            run_id=clock.run_id, asset_id=asset, kind=kind, measurement='dc_pi', calibration=CALIBRATION,
            poa_reference_id=f'poa_{target[0].side}', component_protocol=protocol if kind == 'component_test' else None,
        ) for kind in ('healthy_history', 'faulted_baseline', 'follow_up', 'component_test')]
        history, baseline, followup, component = sources
        ref = [observation(MinuteSamples(db, archive, minute_of_day(tick), lambda minute: calibration_arrival(archive, minute)),
                           history, target) for tick in ticks if archive.start_tick <= minute_of_day(tick)]
        pre = [observation(committed_readings(db, live, clock.run_id, tick), baseline, target) for tick in ticks]
        if not ref:
            continue
        ingest(db, clock, clock.run_id, sources=sources, observations=(*ref, *pre))
        drafts.append(RecoveryDraft(
            asset_id=asset, measurement='dc_pi', reference_kind='healthy_history',
            reference_source_ids=(history.id,), baseline_source_ids=(baseline.id,), post_source_ids=(followup.id,),
            component_source_ids=(component.id,), reference_from=ref[0].farm_time, reference_until=ref[-1].farm_time,
            baseline_from=pre[0].farm_time, baseline_until=pre[-1].farm_time,
            expected_effect='The tested service should restore the affected input relative to comparable peer inputs.',
            calibration=CALIBRATION, max_poa_difference=criteria.maximum_poa_difference,
            required_checks=(protocol.check,), supersedes_id=latest[-1].contract.id if latest else None,
            service_target=choice,
        ))
    return tuple(drafts)


def apply_repair(db, site, clock, job):
    control = replay_model(db, site)
    db.execute('INSERT INTO electrical_repair_effects VALUES (?, ?, ?)', (job.id, clock.run_id, clock.tick))
    repaired = replay_model(db, site)
    circuit = circuit_for(db, job.target_id)
    rows = topology(db, circuit)
    unit_id = next(item['id'] for item in rows if item['kind'] == 'inverter')
    unit = next(item for item in repaired.inverters if item.asset_id == unit_id)
    before, after = control.minute(clock.tick), repaired.minute(clock.tick)
    weather = after.weather[unit.side]
    previous, current = (model.string_baseline(clock.tick, circuit) for model in (control, repaired))
    power = rows[0]['dc_kw'] * weather.poa / 1000 * (1 - .0035 * (weather.module - 25))
    physical = power * (current[0] * current[1] - previous[0] * previous[1])
    comparison = ServiceComparison(
        measured_at_farm=clock.farm_time, footprint_id=job.target_id,
        physical_dc_delta_kw=round(physical, 6), delivered_export_delta_kw=round(after.grid_kw - before.grid_kw, 6),
    )
    result = (repaired.collar_gap(clock.tick, circuit) if job.quote.inspection_type == 'connector_repair'
              else repaired.module_current_fraction(clock.tick, circuit, job.target_id))
    protocol = PROTOCOLS[job.quote.inspection_type]
    evidence = InspectionEvidence(
        id=f'{job.id}:evidence', source_id='synthetic-telemetry', captured_at_farm=clock.farm_time,
        quality='usable', covered_asset_ids=[job.target_id],
        readings=[signal(job.target_id, protocol.check, protocol.unit, result),
                  signal(circuit, 'Returned circuit', 'state', 'Returned to simulated service')],
        limitations=['Work and return are recorded. The independent affected-input verification must still pass.'],
    )
    return evidence, comparison


def pre_effect_evidence(db, site, clock, contract):
    model = replay_model(db, site)
    target = boundary(db, model, contract.draft.asset_id)
    source = next(item for item in contract.sources if item.kind == 'follow_up')
    minutes = db.execute("""
        SELECT tick FROM replay_ticks WHERE run_id = ? AND tick >= ? AND tick < ? ORDER BY tick
    """, (clock.run_id, max(model.start_tick, clock.tick - 600), clock.tick)).fetchall()
    return assess_pre_effect(contract, clock.farm_time, (
        observation(committed_readings(db, model, clock.run_id, row[0]), source, target) for row in minutes
    ))


def record_return_check(db, clock, contract, evidence):
    target = contract.draft.service_target
    component = next(item for item in contract.sources if item.kind == 'component_test')
    protocol = component.component_protocol
    reading = next(item for item in evidence.readings if item.channel == protocol.check and item.asset_id == target.target_id)
    test = RecoveryObservation(
        id=f'{evidence.id}:{protocol.check}', source_id=component.id, run_id=clock.run_id, asset_id=contract.draft.asset_id,
        farm_time=evidence.captured_at_farm, measured=reading.value, expected=None, poa_wm2=None,
        poa_reference_id=component.poa_reference_id, poa_quality='missing', quality=reading.quality, regime='normal',
        correlation_group=f'service-return:{clock.tick}', clipped=False, curtailed=False,
    )
    check = RecoveryCheck(
        id=f'{test.id}:check', check=protocol.check, run_id=clock.run_id, asset_id=test.asset_id,
        farm_time=test.farm_time, outcome='pass' if protocol.lower <= test.measured <= protocol.upper else 'fail',
        evidence_id=test.id,
    )
    ingest(db, clock, clock.run_id, observations=(test,), checks=(check,), contract_id=contract.id)


def collect_repair_samples(db, clock, model):
    first_eligible = False
    rows = db.execute("""
        SELECT w.contract_id FROM recovery_windows w JOIN electrical_repair_effects e ON e.job_id = w.service_id
        LEFT JOIN recovery_verdicts v ON v.contract_id = w.contract_id
        WHERE e.run_id = ? AND v.contract_id IS NULL ORDER BY w.contract_id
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
        sample = observation(frame, source, boundary(db, model, source.asset_id))
        eligible, = post_eligibility(contract, record.window_start, (sample,))
        if eligible.pi is not None:
            first_eligible |= db.execute("""
                SELECT 1 FROM recovery_windows w, json_each(w.post_evidence) e
                WHERE w.contract_id = ? AND json_extract(e.value, '$.pi') IS NOT NULL LIMIT 1
            """, (contract_id,)).fetchone() is None
        ingest(db, clock, clock.run_id, observations=(sample,), contract_id=contract_id,
               rejected_minute=(eligible,) if eligible.pi is None else ())
    return first_eligible
