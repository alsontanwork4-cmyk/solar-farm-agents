from .inspection_capture import MediaUnavailable
from .inspection_contracts import CaptureRequest
from .inspection_jobs_contracts import InspectionEvidence, InspectionReading, SurveyCapture
from .replay_measurements import mppt_strings, replay_model, replay_samples
from .replay_physics import horizontal_irradiance, normal
from .seed import WEATHER_ID, WORKSPACE_ID

MIN_REFERENCE_W_M2 = 100
MIN_CLAMP_DC_KW = 5
MIN_CLAMP_INPUT_A = 2
COLLAR_GAP = 'Connector collar separation'
MODULE_CURRENT = 'Tested module current relative to fixture reference'

def signal(asset, channel, unit, value, quality='usable'):
    return InspectionReading(asset_id=asset, channel=channel, unit=unit,
                             value=round(value, 4) if isinstance(value, float) else value, quality=quality)


def topology(db, asset_id):
    return db.execute('''
        WITH RECURSIVE lineage(id, parent_id, kind, dc_kw) AS (
            SELECT id, parent_id, kind, dc_kw FROM assets WHERE id = ?
            UNION ALL SELECT a.id, a.parent_id, a.kind, a.dc_kw FROM assets a JOIN lineage l ON l.parent_id = a.id
        ) SELECT * FROM lineage
    ''', (asset_id,)).fetchall()


def representative_string(db, target_id, case_asset):
    lineage = topology(db, case_asset)
    anchor = case_asset if target_id in {row['id'] for row in lineage} else target_id
    if target_id not in {row['id'] for row in lineage} and db.execute(
        "SELECT 1 FROM assets WHERE id = ? AND kind = 'string'", (target_id,),
    ).fetchone():
        return target_id
    if lineage and lineage[0]['kind'] == 'module' and anchor == case_asset:
        return lineage[0]['parent_id']
    if lineage and lineage[0]['kind'] == 'string' and anchor == case_asset:
        return anchor
    # Canonical survey viewpoint prefers input 4 on a selected inverter. A
    # narrow case uses its exact input; no model judgement selects the image.
    row = db.execute('''
        WITH RECURSIVE footprint(id, kind, depth) AS (
            SELECT id, kind, 0 FROM assets WHERE id = ?
            UNION ALL SELECT a.id, a.kind, f.depth + 1 FROM assets a JOIN footprint f ON a.parent_id = f.id
                WHERE f.depth < 3 AND a.kind IN ('inverter', 'mppt', 'string')
        ) SELECT id FROM footprint WHERE kind = 'string' ORDER BY id LIKE '%-M04-S01' DESC, id LIMIT 1
    ''', (anchor,)).fetchone()
    if row is None:
        raise MediaUnavailable('No representative string viewpoint exists within this survey unit.')
    return row['id']


def visual_evidence(db, clock, captures, case, job, evidence, *, comparison=None):
    evidence.source_id = 'inspection-media'
    evidence.limitations.append('Only the mapped string modules and neighboring context are represented. Unsampled surfaces remain unobserved.')
    try:
        asset = comparison.asset_ids[0] if comparison else representative_string(db, job.target_id, case.asset_id)
        capture = captures.capture_at_current_tick(db, WORKSPACE_ID, CaptureRequest(
            asset_id=asset, simulation_run_id=clock.run_id, context_epoch=clock.context_epoch,
        ), infrared=job.quote.inspection_type == 'drone_thermal')
    except MediaUnavailable as exc:
        evidence.quality = 'unavailable'
        evidence.limitations.append(str(exc))
        return evidence
    capture_record = capture.model_dump(include=set(SurveyCapture.model_fields))
    capture_record['quality'] = capture.quality if capture.quality == 'inconclusive' else None
    capture_record['frame_geometry'] = {name: geometry for name, geometry in capture_record['frame_geometry'].items()
                                       if geometry is not None}
    evidence.capture = SurveyCapture.model_validate(capture_record)
    evidence.comparison_capture_id = comparison.capture_id if comparison else None
    evidence.quality = capture.quality
    evidence.covered_asset_ids = list(capture.frame_geometry.rgb_wide.target_module_ids)
    evidence.conditions = [signal(asset, 'Plane-of-array irradiance', 'W/m²', capture.poa_w_m2),
                           signal(asset, 'Wind speed', 'm/s', capture.wind_m_s)]
    if capture.thermal_operating_point and not capture.thermal_operating_point.qualified:
        evidence.limitations.append(capture.quality_caveats[-1])
    if job.quote.inspection_type == 'ground_visual':
        evidence.limitations.append('The representative view shows accessible surfaces. Connections and cooling internals were unavailable.')
    return evidence


def weather_evidence(db, site, clock, model, job, evidence):
    channels = ('poa_east', 'poa_west', 'ghi') if job.target_id == WEATHER_ID else (job.target_id.split(':')[1],)
    measured = {item.channel: item for item in replay_samples(db, site, clock, WEATHER_ID)}
    weather = model.minute(clock.tick).weather
    physical = {'poa_east': weather['east'].poa, 'poa_west': weather['west'].poa,
                'ghi': horizontal_irradiance(site, clock.tick, sum(w.poa for w in weather.values()) / 2, model.midnight)}
    evidence.covered_asset_ids = [f'{WEATHER_ID}:{channel}' for channel in channels]
    for channel, asset in zip(channels, evidence.covered_asset_ids, strict=True):
        station = measured[channel]
        check = max(0, physical[channel] * (1 + 0.015 * normal(model.fixture.seed, clock.tick, f'{channel}:portable')))
        comparable = check >= MIN_REFERENCE_W_M2 and station.quality == 'good'
        reference_quality = 'usable' if comparable else 'inconclusive'
        station_quality = reference_quality if station.quality == 'good' else 'unavailable'
        if not comparable:
            evidence.quality = 'inconclusive'
            floor = f'Reference comparison needs at least {MIN_REFERENCE_W_M2} W/m² on the portable instrument.'
            if check < MIN_REFERENCE_W_M2 and floor not in evidence.limitations:
                evidence.limitations.append(floor)
            missing = 'An installed reference reading was unavailable at the check minute.'
            if station.quality != 'good' and missing not in evidence.limitations:
                evidence.limitations.append(missing)
        evidence.readings.extend([
            signal(asset, 'Installed reference', 'W/m²', station.value if station.quality == 'good' else None, station_quality),
            signal(asset, 'Independent portable reference', 'W/m²', check, reference_quality),
        ])
    return evidence


def test_evidence(db, site, clock, captures, case, job):
    action, asset = job.quote.inspection_type, job.target_id
    evidence = InspectionEvidence(
        id=f'{job.id}:evidence', source_id='synthetic-telemetry', captured_at_farm=clock.farm_time,
        quality='usable', covered_asset_ids=[], limitations=[job.quote.limitations],
    )
    model = replay_model(db, site)
    from .inverter_replay import ground_evidence, inverter_case

    if action == 'ground_visual' and asset == case.asset_id and inverter_case(db, case):
        return ground_evidence(db, model, clock, job, evidence)
    if action in ('drone_rgb', 'drone_thermal', 'ground_visual'):
        evidence = visual_evidence(db, clock, captures, case, job, evidence)
        if action == 'ground_visual' and asset in model.fixture.visible_connections:
            inverter_id = next(row['id'] for row in topology(db, asset) if row['kind'] == 'inverter')
            unit = next(item for item in model.inverters if item.asset_id == inverter_id)
            if model.minute(clock.tick).weather[unit.side].poa >= 350:
                evidence.quality = 'usable'
                evidence.covered_asset_ids.append(asset)
                evidence.readings.append(signal(asset, COLLAR_GAP, 'mm', model.collar_gap(clock.tick, asset)))
                evidence.limitations.append('The simulated close-range seating observation is separate from the overview '
                                            'pixels. A visible gap alone does not establish electrical loss.')
        return evidence
    if action == 'sensor_check':
        return weather_evidence(db, site, clock, model, job, evidence)
    lineage = topology(db, asset)
    inverter_id = next(row['id'] for row in lineage if row['kind'] == 'inverter')
    inverter = next(item for item in model.inverters if item.asset_id == inverter_id)
    minute = model.minute(clock.tick)
    weather = minute.weather[inverter.side]
    operating = minute.inverters[inverter_id]
    state = operating.state
    evidence.conditions = [signal(asset, 'Plane-of-array irradiance', 'W/m²', weather.poa),
                           signal(asset, 'Module temperature', '°C', weather.module),
                           signal(inverter_id, 'Inverter operating state at measurement', 'state', state)]
    if action == 'string_current_clamp':
        volts, currents = model.string_operating_point(clock.tick, inverter_id, mppt_strings(db, asset))
        evidence.covered_asset_ids = list(currents)
        input_current = sum(currents.values())
        quality = 'usable' if (weather.poa >= 350 and state == 'Operating'
                               and operating.operating_dc_kw >= MIN_CLAMP_DC_KW
                               and input_current >= MIN_CLAMP_INPUT_A) else 'inconclusive'
        evidence.quality = quality
        evidence.conditions.extend([
            signal(asset, 'Common MPPT voltage', 'V', volts, quality),
            signal(inverter_id, 'Inverter operating DC load', 'kW', operating.operating_dc_kw, quality),
        ])
        evidence.readings = [signal(item, 'Clamped string current', 'A', model.clamp_reading(clock.tick, item, amps), quality)
                             for item, amps in currents.items()]
        if quality == 'inconclusive':
            evidence.limitations.append(
                f'Clamp comparison needs an operating inverter, 350 W/m² POA, {MIN_CLAMP_DC_KW} kW DC load '
                f'and {MIN_CLAMP_INPUT_A} A across the tested input.',
            )
        return evidence

    evidence.covered_asset_ids = [asset]
    evidence.conditions.append(signal(asset, 'Test connection', 'state', 'Isolated from operating circuit during sweep or resistance reading'))
    transmission, health, insulation = model.string_baseline(clock.tick, asset)
    if action == 'iv_curve_test':
        evidence.quality = 'usable' if weather.poa >= 350 else 'inconclusive'
        modules = db.execute("SELECT count(*) FROM assets WHERE parent_id = ? AND kind = 'module'", (asset,)).fetchone()[0]
        isc = lineage[0]['dc_kw'] * 1000 / 676 * 1.10 * weather.poa / 1000 * transmission * health
        voc = modules * 33 * (1 - 0.0028 * (weather.module - 25)) if isc else 0.0
        sweep = [(voc * fraction, isc * (1 - fraction**12)) for fraction in (0, 0.25, 0.5, 0.75, 0.8, 0.85, 0.9, 1)]
        peak_v, peak_i = max(sweep, key=lambda point: point[0] * point[1])
        readings = [('Open-circuit voltage', 'V', voc), ('Short-circuit current', 'A', isc),
                    ('Peak sweep power', 'W', peak_v * peak_i)]
        for voltage, current in sweep:
            readings.append((f'Sweep current at {voltage:.1f} V', 'A', current))
    else:
        test_voltage = 500
        resistance = insulation * (1 + 0.01 * normal(model.fixture.seed, clock.tick, f'{asset}:resistance'))
        readings = [('Simulated test voltage', 'V', test_voltage), ('Insulation resistance', 'MΩ', resistance),
                    ('Leakage current', 'µA', test_voltage / resistance)]
    evidence.readings = [signal(asset, channel, unit, value, evidence.quality) for channel, unit, value in readings]
    if action == 'iv_curve_test':
        tested = model.fixture.module_resolved_tests
        for row in db.execute("SELECT id FROM assets WHERE parent_id = ? AND kind = 'module' ORDER BY id", (asset,)):
            module = row['id']
            if module in tested:
                evidence.covered_asset_ids.append(module)
                evidence.readings.append(signal(module, MODULE_CURRENT, 'ratio',
                                                model.module_current_fraction(clock.tick, asset, module), evidence.quality))
                evidence.limitations.append('The separately measured module response applies to this available test point only. '
                                            'The string sweep cannot identify a particular module.')
    return evidence
