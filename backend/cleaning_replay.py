"""Committed simulator changes and public measurement inputs for cleaning verification."""


from .detector import ElectricalTarget, number, usable
from .detector_equipment import bounded_ac
from .detector_references import CLEAR_SKY_PEAK, compare_references
from .inspection_job_evidence import visual_evidence
from .inspection_jobs_contracts import InspectionEvidence, InspectionJob, ServiceComparison
from .recovery_contracts import (
    RecoveryCheck, RecoveryComponentProtocol, RecoveryDraft, RecoveryIrradianceOrigin, RecoveryObservation, RecoverySource,
)
from .recovery_numerics import assess_pre_effect, observation_interval, post_eligibility
from .recovery_service import ingest
from .recovery_store import get_contract, in_scope, read_model, records
from .replay_measurements import MinuteSamples, calibration_arrival, calibration_model, replay_model
from .replay_physics import daylight, horizontal_irradiance
from .seed import CONTROLLER_ID, WEATHER_ID
from .solar_day import SUNRISE, SUNSET, minute_of_day

CALIBRATION = 'cleaning-public-nameplate-v2'
LEGACY_CALIBRATION = 'cleaning-public-nameplate-v1'
CLEANING_CALIBRATIONS = frozenset((LEGACY_CALIBRATION, CALIBRATION))
VOLTAGE = RecoveryComponentProtocol(check='mppt-operating-voltage', unit='V', lower=450, upper=850)
EFFECT_FRACTIONS = {'complete': 1.0, 'partial': 0.25, 'ineffective': 0.0}


def apply_cleaning(db, site, clock, captures, job, case):
    control = replay_model(db, site)
    db.execute('INSERT INTO cleaning_effects VALUES (?, ?, ?, ?)', (
        job.id, clock.run_id, clock.tick, EFFECT_FRACTIONS[control.fixture.cleaning_effect],
    ))
    treated = replay_model(db, site)
    before, after = control.minute(clock.tick), treated.minute(clock.tick)
    # Available DC at the serviced footprint, before inverter and grid clipping.
    # The observed export delta is the separate same-minute simulator counterfactual.
    physical = 0.0
    for asset, effects in treated.cleaning.items():
        if effects[-1].tick != clock.tick or not in_scope(db, job.target_id, asset):
            continue
        string = treated.changed_strings[asset]
        inverter = next(unit for unit in treated.inverters if unit.asset_id == string.inverter_id)
        weather = after.weather[inverter.side]
        transmission_before, health, _ = control.string_baseline(clock.tick, asset)
        transmission_after, _, _ = treated.string_baseline(clock.tick, asset)
        physical += (transmission_after - transmission_before) * health * string.dc_kw * weather.poa / 1000 * (
            1 - 0.0035 * (weather.module - 25)
        )
    comparison = ServiceComparison(
        measured_at_farm=clock.farm_time, footprint_id=job.target_id,
        physical_dc_delta_kw=round(physical, 6), delivered_export_delta_kw=round(after.grid_kw - before.grid_kw, 6),
    )
    evidence = InspectionEvidence(
        id=f'{job.id}:evidence', source_id='inspection-media', captured_at_farm=clock.farm_time,
        quality='unavailable', covered_asset_ids=[],
        limitations=['The generated return-visit view represents the mapped sample at service completion. '
                     'Visual appearance cannot establish electrical recovery.'],
    )
    for row in db.execute("""
        SELECT record FROM inspection_jobs WHERE run_id = ? AND case_id = ? AND id <> ? ORDER BY rowid DESC
    """, (clock.run_id, case.id, job.id)):
        prior = read_model(InspectionJob, row['record'])
        capture = prior.evidence.capture if prior.evidence and not prior.recovery_contract_id else None
        if capture and len(capture.asset_ids) == 1 and in_scope(db, job.target_id, capture.asset_ids[0]):
            return visual_evidence(db, clock, captures, case, job, evidence, comparison=capture), comparison
    evidence.limitations.append('No matching pre-service capture exists for this footprint.')
    return evidence, comparison


def public_boundary(db, model, asset_id):
    row = db.execute("SELECT kind, parent_id, dc_kw FROM assets WHERE id = ?", (asset_id,)).fetchone()
    if row['kind'] == 'block':
        units = tuple(unit for unit in model.inverters if unit.block_id == asset_id)
        return 'ac_pi', units, row['dc_kw']
    units = tuple(unit for unit in model.inverters if unit.asset_id == row['parent_id'])
    return 'dc_pi', units, row['dc_kw']


def trusted_poa(readings, side):
    weather = {sample.channel: sample for sample in readings.read(WEATHER_ID)}
    site, tick = readings.model.site, readings.tick
    projection = horizontal_irradiance(site, tick, 1, readings.model.midnight)
    ghi = number(weather['ghi'])
    reference, _ = compare_references(
        tick, weather, ghi / projection if ghi is not None and projection > 0 else None,
        CLEAR_SKY_PEAK * daylight(tick),
    )
    return reference.for_side(side)


def ac_basis(readings, units, poa):
    values = []
    for unit in units:
        samples = {sample.channel: sample for sample in readings.read(unit.asset_id)}
        state = samples['state']
        target = ElectricalTarget(unit.asset_id, unit.block_id, unit.side, unit.dc_kw, unit.ac_kw)
        values.append((unit, number(samples['ac_power']), bounded_ac(target, poa), state))
    return tuple(values)


def observation(readings, source, boundary):
    measurement, units, dc_kw = boundary
    selected = trusted_poa(readings, units[0].side)
    observed = selected or next(item for item in readings.read(WEATHER_ID) if item.channel == source.poa_reference_id)
    poa = selected if selected and selected.channel == source.poa_reference_id else None
    irradiance = number(poa) if poa else None
    controller = next(sample for sample in readings.read(CONTROLLER_ID) if sample.channel == 'state')
    clipped = False
    volts = None
    if measurement == 'ac_pi':
        values = ac_basis(readings, units, poa)
        measured = sum(item[1] for item in values) if all(item[1] is not None for item in values) else None
        expected = sum(item[2] for item in values) if all(item[2] is not None for item in values) else None
        clipped = any(state.value == 'Clipping' or expected_kw is not None and expected_kw >= unit.ac_kw
                      for unit, _, expected_kw, state in values)
        states = [state for _, _, _, state in values]
    else:
        readings_by_channel = {sample.channel: sample for sample in readings.read(source.asset_id)}
        volts, amps = (number(readings_by_channel[key]) for key in ('mppt_voltage', 'mppt_current'))
        measured = volts * amps / 1000 if volts is not None and amps is not None else None
        expected = dc_kw * irradiance / 1000 if irradiance else None
        states = [sample for sample in readings.read(units[0].asset_id) if sample.channel == 'state']
    normal = all(usable(state) and state.value in ('Operating', 'Clipping', 'Curtailed') for state in states)
    curtailing = not usable(controller) or controller.value != 'Normal'
    if curtailing or any(state.value == 'Clipping' for state in states):
        normal = False
    return RecoveryObservation(
        id=f'{source.id}:{readings.tick}', source_id=source.id, run_id=source.run_id, asset_id=source.asset_id,
        farm_time=readings.farm_time, measured=measured, expected=expected, poa_wm2=number(observed),
        poa_reference_id=observed.channel,
        poa_quality='trusted' if selected else 'suspect' if observed.value is not None else 'missing',
        poa_origin=RecoveryIrradianceOrigin(
            observation_id=observed.id, source_id=observed.source_id, provenance=observed.provenance,
            quality=observed.quality, observed_at_farm=observed.observed_at_farm,
        ),
        quality='usable' if measured is not None and expected is not None else 'incomplete',
        regime='normal' if normal else 'constrained', correlation_group=f'minute:{readings.tick}',
        clipped=clipped, curtailed=curtailing,
    ), volts


def committed_readings(db, model, run_id, tick):
    def arrive(index):
        row = db.execute('SELECT arrived_at FROM replay_ticks WHERE run_id = ? AND tick = ?', (run_id, index)).fetchone()
        return row[0] if row else None

    return MinuteSamples(db, model, tick, arrive)


def pre_effect_evidence(db, site, clock, contract):
    sources = [source for source in contract.sources if source.id in contract.draft.post_source_ids
               and source.calibration in CLEANING_CALIBRATIONS]
    if not sources:
        return None
    # Use the same committed pre-return minutes that the history API exposes.
    # The effect minute belongs to the new operating state and is excluded.
    minutes = int((clock.farm_time - contract.registered_at).total_seconds() / 60)
    ticks = db.execute("""
        SELECT tick FROM replay_ticks WHERE run_id = ? AND tick >= ? AND tick < ? ORDER BY tick
    """, (clock.run_id, clock.tick - minutes, clock.tick))
    model = replay_model(db, site)
    boundary = public_boundary(db, model, contract.draft.asset_id)
    samples = []
    for (tick,) in ticks:
        frame = committed_readings(db, model, clock.run_id, tick)
        samples.extend(observation(frame, source, boundary)[0] for source in sources)
    return assess_pre_effect(contract, clock.farm_time, samples)


def legacy_pre_effect(db, clock, record):
    """Rebuild the comparison for a service returned before provenance was stored."""
    if record.service is None or record.contract.draft.calibration != LEGACY_CALIBRATION:
        return None
    effect = db.execute('SELECT effective_tick FROM cleaning_effects WHERE job_id = ? AND run_id = ?',
                        (record.service.id, clock.run_id)).fetchone()
    if effect is None:
        return None
    from .replay import site_for_replay

    at_return = clock.model_copy(update={'tick': effect[0], 'farm_time': record.service.returned_to_service_at})
    return pre_effect_evidence(db, site_for_replay(db), at_return, record.contract)


def cleaning_drafts(db, site, clock, case, capture, criteria, task_id):
    if not capture or not capture.asset_ids or case.category != 'equipment':
        return []
    target = db.execute("SELECT parent_id FROM assets WHERE id = ? AND kind = 'string'", (capture.asset_ids[0],)).fetchone()
    if target is None:
        return []
    mppt = target[0]
    is_block = db.execute('SELECT kind FROM assets WHERE id = ?', (case.asset_id,)).fetchone()[0] == 'block'
    assets = ([case.asset_id] if is_block else []) + ([mppt] if in_scope(db, case.asset_id, mppt) else [])
    latest = records(db, case.id)
    if latest and latest[-1].state == 'waiting':
        return []
    if latest and latest[-1].state == 'registered' and latest[-1].contract.registration_task_id == task_id:
        return [latest[-1].contract.draft]
    model = replay_model(db, site)
    archive = calibration_model(model)
    drafts = []
    committed = [row[0] for row in db.execute("""
        SELECT tick FROM replay_ticks WHERE run_id = ? AND tick BETWEEN ? AND ? ORDER BY tick
    """, (clock.run_id, max(case.onset_tick, case.last_tick - max(criteria.pre_samples, criteria.reference_samples, 35)), case.last_tick))
                 if SUNRISE <= minute_of_day(row[0]) <= SUNSET]
    if len(committed) < criteria.pre_samples:
        return []
    for asset in assets:
        measurement, units, dc_kw = public_boundary(db, model, asset)
        kinds = ['healthy_history', 'faulted_baseline', 'follow_up']
        if measurement == 'dc_pi':
            kinds.append('component_test')
        sources = [RecoverySource(
            id=f'{CALIBRATION}:{case.id}:{asset}:{kind}', run_id=clock.run_id, asset_id=asset, kind=kind,
            measurement=measurement, calibration=CALIBRATION, poa_reference_id=f'poa_{units[0].side}',
            component_protocol=VOLTAGE if kind == 'component_test' else None,
        ) for kind in kinds]
        history, baseline, followup = sources[:3]
        ref, pre = [], []
        for tick in committed:
            frame = MinuteSamples(db, archive, minute_of_day(tick), lambda minute: calibration_arrival(archive, minute))
            ref.append(observation(frame, history, (measurement, units, dc_kw))[0])
            live = committed_readings(db, model, clock.run_id, tick)
            pre.append(observation(live, baseline, (measurement, units, dc_kw))[0])
        ingest(db, clock, clock.run_id, sources=sources, observations=(*ref, *pre))
        drafts.append(RecoveryDraft(
            asset_id=asset, measurement=measurement, reference_kind='healthy_history',
            reference_source_ids=(history.id,), baseline_source_ids=(baseline.id,), post_source_ids=(followup.id,),
            component_source_ids=(sources[3].id,) if len(sources) == 4 else (),
            reference_from=ref[0].farm_time, reference_until=ref[-1].farm_time,
            baseline_from=pre[0].farm_time, baseline_until=pre[-1].farm_time,
            expected_effect='A cleaning response would increase comparable output at this serviced footprint.',
            calibration=CALIBRATION, max_poa_difference=criteria.maximum_poa_difference,
            required_checks=(VOLTAGE.check,) if len(sources) == 4 else (),
            supersedes_id=latest[-1].contract.id if latest else None,
        ))
    return drafts


def waiting_for_cleaning_samples(db, clock):
    return tuple(row[0] for row in db.execute("""
        SELECT w.contract_id FROM recovery_windows w JOIN cleaning_effects e ON e.job_id = w.service_id
        JOIN inspection_jobs j ON j.id = e.job_id
        LEFT JOIN recovery_verdicts v ON v.contract_id = w.contract_id
        WHERE e.run_id = ? AND v.contract_id IS NULL AND json_extract(j.record, '$.recovery_problem') IS NULL
        ORDER BY w.contract_id
    """, (clock.run_id,)))


def collect_cleaning_samples(db, clock, model):
    first_eligible = False
    for contract_id in waiting_for_cleaning_samples(db, clock):
        _, record, _ = get_contract(db, clock, clock.run_id, contract_id, include_post=False)
        contract = record.contract
        start, deadline = observation_interval(contract, record.window_start)
        if not start <= clock.farm_time <= deadline:
            continue
        frame = committed_readings(db, model, clock.run_id, clock.tick)
        boundary = public_boundary(db, model, contract.draft.asset_id)
        observations, checks, rejected = [], [], []
        for source in contract.sources:
            if source.kind != 'follow_up' or source.calibration not in CLEANING_CALIBRATIONS:
                continue
            item, volts = observation(frame, source, boundary)
            items = post_eligibility(contract, record.window_start, (item,))
            observations.append(item)
            if items[0].pi is None:
                rejected.append(items[0])
                continue
            if volts is None:
                continue
            for component in contract.sources:
                if component.kind != 'component_test' or component.component_protocol != VOLTAGE:
                    continue
                electrical = item.model_copy(update={'id': f'{component.id}:{clock.tick}', 'source_id': component.id,
                                                     'measured': volts, 'expected': None})
                observations.append(electrical)
                checks.append(RecoveryCheck(
                    id=f'{electrical.id}:check', check=VOLTAGE.check, run_id=clock.run_id, asset_id=item.asset_id,
                    farm_time=item.farm_time, outcome='pass' if VOLTAGE.lower <= volts <= VOLTAGE.upper else 'fail',
                    evidence_id=electrical.id,
                ))
        ineligible = len(rejected) == len(observations)
        if not ineligible:
            first_eligible |= db.execute("""
                SELECT 1 FROM recovery_windows w, json_each(w.post_evidence) e
                WHERE w.contract_id = ? AND json_extract(e.value, '$.pi') IS NOT NULL LIMIT 1
            """, (contract_id,)).fetchone() is None
        ingest(db, clock, clock.run_id, observations=observations, checks=checks, contract_id=contract_id,
               rejected_minute=rejected if ineligible and contract.draft.calibration == CALIBRATION else ())
    return first_eligible
