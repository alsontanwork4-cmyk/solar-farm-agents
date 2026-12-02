from .detector import number
from .inspection_jobs_contracts import PortableIrradianceReading, ReferencePair
from .replay_physics import horizontal_irradiance, normal, plane_multiplier
from .seed import WEATHER_ID

CHANNELS = ('poa_east', 'poa_west', 'ghi')
TARGETS = tuple(f'{WEATHER_ID}:{channel}' for channel in CHANNELS)
PORTABLE_CALIBRATION = 'portable-irradiance-v1'
SENSOR_MEASUREMENT = 'irradiance_channel_agreement'
REFERENCE_REGIME = 'colocated-irradiance'
MIN_CHECK_W_M2 = 100
MIN_REFERENCE_W_M2 = 300
MAX_REFERENCE_W_M2 = 1100
MAX_REFERENCE_CHANGE_W_M2 = 250
CHECK_SAMPLE_MINUTES = 12


def contract_criteria(criteria):
    return criteria.model_copy(update={
        'pre_samples': max(10, criteria.pre_samples),
        'minimum_poa': max(MIN_REFERENCE_W_M2, criteria.minimum_poa),
        'maximum_poa_difference': MAX_REFERENCE_CHANGE_W_M2,
        'expiry_minutes': min(criteria.expiry_minutes,
                              max(90, criteria.settling_minutes + criteria.post_samples * criteria.independence_minutes)),
    })


def relative_difference(pair):
    return pair.installed.value / pair.reference.value - 1 if pair.qualified and pair.independent else None


def reference_pair(frame, target, check_job_id):
    """Read the deployed synthetic transfer instrument, with its own calibration and signal path."""
    channel = CHANNELS[TARGETS.index(target)]
    installed = next(row for row in frame.read(WEATHER_ID) if row.channel == channel)
    model = frame.model
    condition = next((window.condition for window in model.fixture.portable_reference_windows
                      if window.start_tick <= frame.tick < window.end_tick), None)
    minute = frame.minute.weather
    incident = minute['east' if channel == 'poa_east' else 'west'].poa
    if channel == 'ghi':
        incident = horizontal_irradiance(model.site, frame.tick, (minute['east'].poa + minute['west'].poa) / 2,
                                         model.midnight)
    else:
        incident *= plane_multiplier(model.site, installed.irradiance_plane, frame.tick, model.midnight)
    # A separate calibrated instrument co-located on the installed plane. Its
    # noise and response differ from the installed sensor and latent irradiance.
    value = max(0, incident * (1 + .002 + .008 * normal(model.fixture.seed, frame.tick, f'{target}:portable-v1')))
    limitations = []
    if condition == 'unavailable':
        limitations.append('The portable instrument had no reading.')
    if condition == 'contaminated':
        value *= .75
        limitations.append('Contamination made the portable reading unsuitable for comparison.')
    if condition == 'unaligned':
        value *= .85
        limitations.append('The portable instrument did not match the installed plane or capture alignment.')
    if condition == 'shared_calibration':
        value *= 1 + getattr(model.fixture, channel).bias
        limitations.append('Portable calibration independence could not be established.')
    if number(installed) is None:
        limitations.append('An aligned installed reading was unavailable.')
    if value < MIN_CHECK_W_M2:
        limitations.append(f'The portable instrument needs at least {MIN_CHECK_W_M2} W/m² for an inspection comparison.')
    if value > MAX_REFERENCE_W_M2:
        limitations.append(f'The portable instrument is calibrated up to {MAX_REFERENCE_W_M2} W/m².')
    available = condition != 'unavailable'
    reference = PortableIrradianceReading(
        source_id=f'{check_job_id}:portable:{channel}', value=round(value, 6) if available else None,
        observed_at_farm=frame.farm_time if available else None, arrived_at=frame.arrived_at if available else None,
        quality='missing' if not available else 'suspect' if condition else 'good',
    )
    return ReferencePair(
        target_id=target, installed=installed, reference=reference, calibration=PORTABLE_CALIBRATION,
        independent=condition not in ('unavailable', 'shared_calibration'), qualified=not limitations,
        limitations=tuple(limitations),
    )
