"""Scoped inverter evidence and service integration with the shared replay."""

from datetime import timedelta
from statistics import median

from .cleaning_replay import committed_readings, trusted_poa
from .case_contracts import CaseEvidence
from .detector import number, usable
from .inspection_job_evidence import signal
from .inspection_jobs_contracts import InspectionEvidence, InspectionReading
from .inverter_physics import COMPONENT, COOLING, RESET, TRIP_ALARMS, operating_fault
from .inverter_protocol import AIRFLOW, CALIBRATION, CONVERSION, PROTOCOLS, RESET_SCREEN
from .recovery_contracts import RecoveryDraft, RecoveryIrradianceOrigin, RecoveryObservation, RecoveryServiceTarget, RecoverySource
from .recovery_numerics import assess_pre_effect
from .recovery_service import ingest
from .recovery_store import records
from .replay_measurements import MinuteSamples, calibration_arrival, calibration_model, replay_model
from .seed import CONTROLLER_ID, WEATHER_ID, WORKSPACE_ID
from .solar_day import SUNRISE, SUNSET, minute_of_day


def inverter_case(db, case):
    return case.category == 'equipment' and db.execute("""
        SELECT 1 FROM assets a, replay_config r
        WHERE a.id = ? AND a.kind = 'inverter' AND r.workspace_id = ?
          AND json_extract(r.fixture, '$.scenario_id') = 'inverter-trip'
    """, (case.asset_id, WORKSPACE_ID)).fetchone() is not None


def unit_for(model, asset_id):
    return next(item for item in model.inverters if item.asset_id == asset_id)


def public_readings(frame, asset):
    return {item.channel: item for item in frame.read(asset)}


def panel_checks(model, tick, asset_id):
    condition, _, _ = operating_fault(model.fixture, model.repairs, asset_id, tick)
    airflow = .42 if condition == 'cooling_restriction' else 1.0
    conversion = .62 if condition == 'component_defect' else 1.0
    return {AIRFLOW: airflow, CONVERSION: conversion, RESET_SCREEN: min(airflow, conversion)}


def telemetry_condition(row):
    return InspectionReading(
        asset_id=row.asset_id, channel=row.label, unit=row.unit, value=row.value,
        quality='usable' if usable(row) else 'unavailable', source_quality=row.quality,
        observed_at_farm=row.observed_at_farm,
    )


def ground_evidence(db, model, clock, job, evidence):
    unit = unit_for(model, job.target_id)
    frame = committed_readings(db, model, clock.run_id, clock.tick)
    local = public_readings(frame, unit.asset_id)
    peers = [public_readings(frame, item.asset_id) for item in model.inverters
             if item.block_id == unit.block_id and item.asset_id != unit.asset_id]
    healthy = [other for other in peers if other['state'].value == 'Operating'
               and other['alarm'].value == 'None reported'
               and all(usable(other[key]) for key in ('state', 'alarm', 'temperature', 'dc_power', 'ac_power'))]
    selected = trusted_poa(frame, unit.side)
    controller = public_readings(frame, CONTROLLER_ID)
    evidence.covered_asset_ids = [unit.asset_id]
    evidence.limitations = [
        'Simulated local service-panel checks at a fixed internal test point. Ratios compare measured responses '
        'with synthetic acceptance bands. They do not identify a vendor part.',
        'Installed temperature is a telemetry reading. Array RGB and colorized IR do not cover the inverter enclosure. '
        'Sunlight, electrical load and reflections limit any surface comparison.',
    ]
    evidence.conditions = [
        telemetry_condition(row)
        for row in (local['dc_power'], local['ac_power'], local['temperature'], local['state'], local['alarm'],
                    controller['state'], controller['export_limit'])
    ]
    if selected:
        evidence.conditions.append(telemetry_condition(selected).model_copy(update={'channel': 'Trusted POA'}))
    if len(healthy) >= 3:
        evidence.conditions.extend([
            signal(unit.asset_id, 'Matched healthy peer temperature median', '°C',
                   median(other['temperature'].value for other in healthy)),
            signal(unit.asset_id, 'Matched healthy peer DC median', 'kW',
                   median(other['dc_power'].value for other in healthy)),
        ])
    checks = panel_checks(model, clock.tick, unit.asset_id)
    evidence.readings = [signal(unit.asset_id, channel, 'ratio', checks[channel]) for channel in (AIRFLOW, CONVERSION)]
    return evidence


def service_choices(db, case, *, current=None, consumer=None):
    if not inverter_case(db, case):
        return
    from .electrical_recovery import electrical_findings

    findings = electrical_findings(db, case, consumer=consumer)
    if current:
        findings.insert(0, current)
    for job, report in findings:
        evidence = job.evidence
        if (job.target_id != case.asset_id or evidence.quality != 'usable' or report.disposition != 'scoped_observation'
                or not any(claim.kind == 'inverter_test_readings' and tuple(claim.asset_ids) == (case.asset_id,)
                           for claim in report.claims)):
            continue
        readings = {row.channel: row.value for row in evidence.readings if row.quality == 'usable'}
        conditions = {row.channel: row.value for row in evidence.conditions if row.quality == 'usable'
                      and row.value is not None
                      and (row.source_quality is None or row.source_quality == 'good'
                           and row.observed_at_farm == evidence.captured_at_farm)}
        required = {'Delivered DC power', 'Delivered AC power', 'Operating state', 'Active alarm',
                    'Controller state', 'Export limit', 'Trusted POA'}
        if not required <= conditions.keys() or not {AIRFLOW, CONVERSION} <= readings.keys():
            return
        dc = conditions.get('Delivered DC power')
        expected = conditions.get('Matched healthy peer DC median')
        observed_gap = (conditions.get('Trusted POA', 0) >= 300 and expected and dc is not None
                        and dc < .9 * expected and conditions['Controller state'] == 'Normal'
                        and conditions['Export limit'] > 0
                        and conditions['Operating state'] in ('Tripped', 'Operating', 'Normal', 'Derating'))
        if observed_gap:
            local_temp = conditions.get('Inverter temperature')
            peer_temp = conditions.get('Matched healthy peer temperature median')
            if readings.get(AIRFLOW, 1.0) < PROTOCOLS[COOLING].lower and local_temp is not None and peer_temp is not None and local_temp - peer_temp > 8:
                yield RecoveryServiceTarget(action=COOLING, target_id=case.asset_id, evidence_ids=(evidence.id,))
            if readings.get(CONVERSION, 1.0) < PROTOCOLS[COMPONENT].lower:
                yield RecoveryServiceTarget(action=COMPONENT, target_id=case.asset_id, evidence_ids=(evidence.id,))
            if conditions.get('Active alarm') in TRIP_ALARMS and records_reset_not_used(db, case):
                yield RecoveryServiceTarget(action=RESET, target_id=case.asset_id, evidence_ids=(evidence.id,))
        return


def records_reset_not_used(db, case):
    return db.execute("""
        SELECT 1 FROM inspection_jobs j JOIN operational_cases c ON c.id = j.case_id
        WHERE json_extract(c.record, '$.budget_id') = ? AND j.run_id = ?
          AND json_extract(j.record, '$.quote.inspection_type') = ?
          AND json_extract(j.record, '$.status') = 'completed' LIMIT 1
    """, (case.budget_id, case.run_id, RESET)).fetchone() is None


def observation(frame, source):
    unit = unit_for(frame.model, source.asset_id)
    selected = trusted_poa(frame, unit.side)
    weather = selected or public_readings(frame, WEATHER_ID)[source.poa_reference_id]
    current = public_readings(frame, unit.asset_id)
    controller = public_readings(frame, CONTROLLER_ID)['state']
    measured = number(current['dc_power']) if number(current['ac_power']) is not None else None
    peers = [public_readings(frame, peer.asset_id)
             for peer in frame.model.inverters if peer.block_id == unit.block_id and peer.asset_id != unit.asset_id]
    comparable = [number(peer['dc_power']) for peer in peers if peer['state'].value == 'Operating'
                  and peer['alarm'].value == 'None reported'
                  and number(peer['dc_power']) is not None and number(peer['ac_power']) is not None
                  and peer['dc_power'].value >= .1 * unit.dc_kw]
    expected = median(comparable) if len(comparable) >= 3 else None
    clipped = current['state'].value == 'Clipping' or sum(peer['state'].value == 'Clipping' for peer in peers) >= 3
    curtailed = controller.value != 'Normal'
    regime = 'constrained' if clipped or curtailed or current['state'].value == 'Service isolation' else 'normal'
    return RecoveryObservation(
        id=f'{source.id}:{frame.tick}', source_id=source.id, run_id=source.run_id, asset_id=unit.asset_id,
        farm_time=frame.farm_time, measured=measured, expected=expected, poa_wm2=number(weather),
        poa_reference_id=weather.channel, poa_quality='trusted' if selected else 'suspect' if weather.value is not None else 'missing',
        poa_origin=RecoveryIrradianceOrigin(
            observation_id=weather.id, source_id=weather.source_id, provenance=weather.provenance,
            quality=weather.quality, observed_at_farm=weather.observed_at_farm,
        ),
        quality='usable' if measured is not None and expected is not None else 'incomplete',
        regime=regime, correlation_group=f'minute:{frame.tick}', clipped=clipped, curtailed=curtailed,
    )


def frame_for_source(db, model, source, tick):
    if source.kind == 'healthy_history':
        archive = calibration_model(model)
        return MinuteSamples(db, archive, minute_of_day(tick), lambda minute: calibration_arrival(archive, minute))
    return committed_readings(db, model, source.run_id, tick)


def service_drafts(db, site, clock, case, criteria, current, *, consumer=None):
    model = replay_model(db, site)
    unit = unit_for(model, case.asset_id)
    case_ticks = tuple(row[0] for row in db.execute("""
        SELECT tick FROM replay_ticks WHERE run_id = ? AND tick BETWEEN ? AND ? ORDER BY tick DESC LIMIT 60
    """, (clock.run_id, case.onset_tick, case.last_tick)))
    if not case_ticks:
        return ()
    latest = records(db, case.id, include_post=False)
    drafts = []
    for choice in service_choices(db, case, current=current, consumer=consumer):
        protocol = PROTOCOLS[choice.action]
        history, baseline, followup, component = sources = tuple(RecoverySource(
            id=f'{CALIBRATION}:{case.id}:{kind}{":" + choice.action if kind == "component_test" else ""}',
            run_id=clock.run_id, asset_id=case.asset_id, kind=kind, measurement='dc_pi', calibration=CALIBRATION,
            poa_reference_id=f'poa_{unit.side}', component_protocol=protocol if kind == 'component_test' else None,
        ) for kind in ('healthy_history', 'faulted_baseline', 'follow_up', 'component_test'))
        archive_minutes = sorted({minute_of_day(tick) for tick in case_ticks if SUNRISE <= minute_of_day(tick) <= SUNSET})
        ref = [observation(frame_for_source(db, model, history, tick), history) for tick in archive_minutes]
        pre = [observation(frame_for_source(db, model, baseline, tick), baseline) for tick in reversed(case_ticks)]
        if not ref:
            continue
        ingest(db, clock, clock.run_id, sources=sources, observations=(*ref, *pre))
        drafts.append(RecoveryDraft(
            asset_id=case.asset_id, measurement='dc_pi', reference_kind='healthy_history',
            reference_source_ids=(history.id,), baseline_source_ids=(baseline.id,), post_source_ids=(followup.id,),
            component_source_ids=(component.id,), reference_from=ref[0].farm_time, reference_until=ref[-1].farm_time,
            baseline_from=pre[0].farm_time, baseline_until=pre[-1].farm_time,
            expected_effect='Sustain comparable delivered DC at the affected inverter with a passing local return check.',
            calibration=CALIBRATION, max_poa_difference=criteria.maximum_poa_difference,
            required_checks=(protocol.check,), supersedes_id=latest[-1].contract.id if latest else None,
            service_target=choice,
        ))
    return tuple(drafts)


def apply_service(db, site, clock, job):
    db.execute('INSERT INTO electrical_repair_effects VALUES (?, ?, ?)', (job.id, clock.run_id, clock.tick))
    model = replay_model(db, site)
    readings = public_readings(committed_readings(db, model, clock.run_id, clock.tick), job.target_id)
    channels = ('dc_power', 'ac_power', 'temperature', 'state', 'alarm')
    evidence = InspectionEvidence(
        id=f'{job.id}:evidence', source_id='synthetic-telemetry', captured_at_farm=clock.farm_time,
        quality='usable', covered_asset_ids=[job.target_id],
        conditions=[telemetry_condition(readings[key]) for key in channels],
        readings=[signal(job.target_id, check, 'ratio', value)
                  for check, value in panel_checks(model, clock.tick, job.target_id).items()],
        limitations=['The job returned the scoped inverter from simulated isolation. Sustained comparable production '
                     'and the preregistered local test determine recovery.'],
    )
    return evidence, None


def pre_effect_evidence(db, site, clock, contract):
    model = replay_model(db, site)
    source = next(item for item in contract.sources if item.kind == 'follow_up')
    minutes = db.execute("""
        SELECT tick FROM replay_ticks WHERE run_id = ? AND tick >= ? AND tick < ? ORDER BY tick
    """, (clock.run_id, max(model.start_tick, clock.tick - 600), clock.tick))
    return assess_pre_effect(contract, clock.farm_time, (
        observation(frame_for_source(db, model, source, row[0]), source) for row in minutes
    ))


def post_return_trip(db, clock, record):
    """Find a committed trip independently of production sample eligibility."""
    contract = record.contract
    if contract.draft.calibration != CALIBRATION or not record.service:
        return None
    from .replay import site_for_replay

    returned = record.service.returned_to_service_at
    first_tick = clock.tick - int((clock.farm_time - returned) / timedelta(minutes=1))
    rows = db.execute("""
        SELECT e.tick, e.record FROM case_evidence e
        JOIN replay_ticks t ON t.run_id = ? AND t.tick = e.tick
        WHERE e.case_id = ? AND e.asset_id = ? AND e.rule = 'alarm'
          AND e.tick BETWEEN ? AND ? ORDER BY e.tick
    """, (contract.run_id, contract.case_id, contract.draft.asset_id, first_tick, clock.tick))
    model = None
    for row in rows:
        evidence = CaseEvidence.model_validate_json(row['record'])
        if evidence.quality != 'usable':
            continue
        if model is None:
            model = replay_model(db, site_for_replay(db))
        frame = committed_readings(db, model, contract.run_id, row['tick'])
        if frame.farm_time != evidence.farm_time or frame.farm_time < returned:
            continue
        readings = public_readings(frame, contract.draft.asset_id)
        state, alarm = readings['state'], readings['alarm']
        if (usable(state) and state.value == 'Tripped') or (usable(alarm) and alarm.value in TRIP_ALARMS):
            return evidence
    return None
