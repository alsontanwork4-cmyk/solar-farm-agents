from .inspection_job_evidence import COLLAR_GAP, MODULE_CURRENT
from .inverter_protocol import AIRFLOW, CONVERSION
from .inspection_jobs_contracts import MAX_CLAIM_ASSETS, InspectionReport, InspectionReportResult

SURFACE = ('surface_deposit_like', 'surface_shadow_like', 'surface_damage_like', 'surface_no_distinct_pattern')
VISUAL = ('drone_rgb', 'drone_thermal', 'ground_visual')
READ_KIND = {
    'string_current_clamp': 'current_readings', 'iv_curve_test': 'iv_readings',
    'insulation_test': 'insulation_readings', 'sensor_check': 'reference_readings',
}
LABELS = {
    'surface_deposit_like': 'Deposit-like surface pattern',
    'surface_shadow_like': 'Shadow-like surface pattern',
    'surface_damage_like': 'Visible surface irregularity',
    'surface_no_distinct_pattern': 'No distinct pattern visible in the sampled surface',
    'thermal_pattern': 'Relative pattern in the qualified colorized IR view',
    'connector_seating': 'Direct connection seating observation',
    'module_test_readings': 'Independently tested module response',
    'iv_readings': 'Scoped I–V sweep readings',
    'insulation_readings': 'Scoped insulation and leakage readings',
    'reference_readings': 'Installed and portable irradiance readings',
    'reference_difference': 'Difference between usable installed and portable reference readings',
    'uncertain': 'Evidence remains inconclusive',
}
NEXT_CHECK = {
    'string_current_clamp': 'Compare simultaneous current and irradiance for both strings under a matching operating point.',
    'iv_curve_test': 'Compare the sweep with a peer string under aligned conditions.',
    'insulation_test': 'Compare a separately authorized repeat or peer reading under matching conditions.',
    'sensor_check': 'Repeat the comparison under sufficient illumination with an independent reference.',
}


def uncertainty_scope(job, covered):
    if len(covered) <= MAX_CLAIM_ASSETS:
        return covered
    # A mapped overview can include one string plus all 26 modules.
    # The aggregate uncertainty belongs to the mapped circuit or tested unit.
    capture = job.evidence.capture
    return set(capture.asset_ids) if capture else {job.target_id}


def claim_scopes(job):
    evidence = job.evidence
    covered = set(evidence.covered_asset_ids)
    action = job.quote.inspection_type
    scopes = {'uncertain': uncertainty_scope(job, covered)}
    if action in VISUAL:
        tested = {reading.asset_id for reading in evidence.readings
                  if reading.channel in (AIRFLOW, CONVERSION) and reading.quality == 'usable'}
        if tested:
            scopes['inverter_test_readings'] = tested
        capture = evidence.capture
        connections = {reading.asset_id for reading in evidence.readings
                       if reading.channel == COLLAR_GAP and reading.quality == 'usable'}
        if connections:
            scopes['connector_seating'] = connections
            scopes['uncertain'] = uncertainty_scope(job, covered | connections)
        if not capture or evidence.quality != 'usable' or capture.quality == 'inconclusive':
            return scopes
        scopes.update(dict.fromkeys(SURFACE, set(capture.frame_geometry['rgb_wide'].target_module_ids)))
        if (action == 'drone_thermal' and capture.views.ir_wide
                and capture.thermal_operating_point and capture.thermal_operating_point.qualified):
            scopes['thermal_pattern'] = covered
            if capture.radiometry_provenance != 'unavailable' and capture.delta_t_c is not None:
                scopes['thermal_readings'] = set(capture.radiometry_asset_ids or ())
        return scopes
    scopes[READ_KIND[action]] = covered if action != 'iv_curve_test' else {job.target_id}
    modules = {reading.asset_id for reading in evidence.readings
               if reading.channel == MODULE_CURRENT and reading.quality == 'usable'}
    if modules:
        scopes['module_test_readings'] = modules
    if action == 'string_current_clamp' and evidence.quality == 'usable':
        first, second = (reading.value for reading in evidence.readings)
        if abs(first - second) >= max(0.2, 0.05 * max(first, second)):
            scopes['current_difference'] = covered
    if action == 'sensor_check':
        different = {
            a.asset_id for a, b in zip(evidence.readings[::2], evidence.readings[1::2], strict=True)
            if a.quality == b.quality == 'usable' and abs(a.value - b.value) >= max(10, 0.05 * b.value)
        }
        if different:
            scopes['reference_difference'] = different
    return scopes


def validate_report(result, job, delivered_id, *, previous=None, synthesis=False):
    if not isinstance(result, InspectionReportResult) or not job or not job.evidence or job.evidence.id != delivered_id:
        raise ValueError('Read the committed inspection evidence before reporting.')
    if result.evidence_id != delivered_id:
        raise ValueError('Copy the tool result’s evidence_id exactly.')
    if synthesis and (previous is None or not previous.claims or previous.evidence_id != delivered_id):
        raise ValueError('Synthesis requires a validated structured Field Ops report for this evidence.')
    if result.disposition != 'inconclusive' and (
        job.evidence.quality != 'usable' or (previous and previous.disposition == 'inconclusive')
        or all(claim.kind == 'uncertain' for claim in result.claims)
    ):
        raise ValueError('The evidence and any prerequisite limitation require an inconclusive disposition.')
    scopes = claim_scopes(job)
    kinds = set()
    for claim in result.claims:
        assets = set(claim.asset_ids)
        if (claim.kind in kinds or len(assets) != len(claim.asset_ids) or not assets <= scopes.get(claim.kind, set())
                or (claim.kind in ('current_difference', 'thermal_readings') and assets != scopes[claim.kind])):
            raise ValueError('Use supported claim kinds and their exact permitted evidence scope.')
        kinds.add(claim.kind)
        if synthesis and claim.kind != 'uncertain' and not any(
            claim.kind == prior.kind and assets <= set(prior.asset_ids) for prior in previous.claims
        ):
            raise ValueError('Synthesis may carry forward supported Field Ops claims or mark them inconclusive.')
    evidence = job.evidence
    return InspectionReport(
        **result.model_dump(), observation=' '.join(describe(claim, job) for claim in result.claims),
        limitations=' '.join(evidence.limitations + ['This result has only the coverage recorded on the evidence card.']),
        next_evidence=NEXT_CHECK.get(job.quote.inspection_type, 'Compare the sampled location with a scoped repeat or aligned electrical readings.'),
    )


def describe(claim, job):
    assets = claim.asset_ids
    evidence = job.evidence
    capture = evidence.capture
    if capture and set(assets) == set(evidence.covered_asset_ids):
        location = f'{len(assets)} mapped modules of {capture.asset_ids[0]}'
    else:
        location = ', '.join(assets)
    if claim.kind in ('current_readings', 'current_difference'):
        readings = [reading for reading in evidence.readings if reading.asset_id in assets]
        values = ' and '.join(f'{reading.value:.4f} A on {reading.asset_id}' for reading in readings)
        prefix = 'Current differed in the comparable snapshot' if claim.kind == 'current_difference' else 'Recorded current'
        return f'{prefix}. {values}.'
    if claim.kind == 'inverter_test_readings':
        readings = [f'{reading.channel} {reading.value:g} {reading.unit}' for reading in evidence.readings
                    if reading.asset_id in assets and reading.channel in (AIRFLOW, CONVERSION)]
        return f'Local inverter checks on {location}. {", ".join(readings)}.'
    if claim.kind in ('iv_readings', 'insulation_readings'):
        channels = ('Open-circuit voltage', 'Short-circuit current', 'Peak sweep power') if claim.kind == 'iv_readings' else (
            'Insulation resistance', 'Leakage current',
        )
        observations = [f'{reading.channel} {reading.value:g} {reading.unit}' for reading in evidence.readings
                        if reading.asset_id in assets and reading.channel in channels and reading.value is not None]
        return f'{LABELS[claim.kind]} for {location}. {", ".join(observations)}.'
    if claim.kind in ('connector_seating', 'module_test_readings'):
        channel = COLLAR_GAP if claim.kind == 'connector_seating' else MODULE_CURRENT
        reading = next(reading for reading in evidence.readings if reading.asset_id in assets and reading.channel == channel)
        return f'{channel} at {reading.asset_id} measured {reading.value:g} {reading.unit}.'
    if claim.kind == 'thermal_readings':
        return f'Simulated temperature difference of {capture.delta_t_c:g} °C for {location}.'
    return f'{LABELS[claim.kind]} for {location}.'
