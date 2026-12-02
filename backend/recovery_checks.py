"""Resolve a check receipt to committed, scoped observations before using it."""

from datetime import timedelta
from functools import lru_cache
from math import isclose

from .detector import number, usable
from .detector_references import CORROBORATION
from .recovery_numerics import BUILTIN_CHECKS, SupportedCheck, eligible, observation_interval, post_eligibility
from .replay_measurements import MinuteSamples, replay_model
from .replay_physics import horizontal_irradiance
from .seed import WEATHER_ID
from .solar_day import SOLAR_MIDNIGHT


def supported_checks(db, clock, contract, window_start, post, receipts, sample_by_id, *, affected_blocks=()):
    start, deadline = observation_interval(contract, window_start)
    samples = {row.sample.id: row.sample for row in eligible(post_eligibility(contract, window_start, post))}
    sources = {source.id: source for source in contract.sources}
    allowed = set(contract.component_checks)

    @lru_cache(maxsize=None)
    def committed_minute(farm_time):
        from .replay import site_for_replay

        minutes = (clock.farm_time - farm_time) / timedelta(minutes=1)
        if not minutes.is_integer():
            return None
        tick = clock.tick - int(minutes)

        def arrival_at(index):
            row = db.execute("SELECT arrived_at FROM replay_ticks WHERE run_id = ? AND tick = ?",
                             (contract.run_id, index)).fetchone()
            return row[0] if row else None

        if arrival_at(tick) is None:
            return None
        return MinuteSamples(db, replay_model(db, site_for_replay(db)), tick, arrival_at)

    verified = []
    for check in receipts:
        if (check.check not in allowed or check.run_id != contract.run_id or check.asset_id != contract.draft.asset_id
                or not start <= check.farm_time <= min(deadline, clock.farm_time)):
            continue
        if check.check in BUILTIN_CHECKS:
            sample = samples.get(check.evidence_id)
            if sample is None or sample.farm_time != check.farm_time:
                continue
            observed = committed_minute(sample.farm_time)
            if observed is None:
                continue
            result = builtin_result(
                contract, check.check, sample, observed, affected_blocks, len(samples),
            )
        else:
            sample = sample_by_id(check.evidence_id)
            result = component_result(check, sample, sources)
        if result is not None and result == (check.outcome == "pass"):
            verified.append(SupportedCheck(check))
    return tuple(verified)


def component_result(check, observation, sources):
    if (observation is None or observation.run_id != check.run_id or observation.asset_id != check.asset_id
            or observation.farm_time != check.farm_time or observation.quality != "usable"
            or observation.measured is None):
        return None
    source = sources.get(observation.source_id)
    if source is None or source.kind != "component_test" or source.component_protocol.check != check.check:
        return None
    protocol = source.component_protocol
    return protocol.lower <= observation.measured <= protocol.upper


def builtin_result(contract, check, sample, observed, affected_blocks, sample_count):
    weather = {observation.channel: observation for observation in observed.read(WEATHER_ID)}
    if sample.poa_reference_id not in ("poa_east", "poa_west"):
        return None
    primary = number(weather[sample.poa_reference_id])
    if primary is None or not isclose(primary, sample.poa_wm2, rel_tol=0, abs_tol=1e-6):
        return None
    if check == "follow_up":
        return True if sample_count >= contract.criteria.post_samples else None
    if check == "fault_absence":
        return no_observed_fault(observed, affected_blocks)

    # GHI is a distinct instrument channel projected onto the POA plane.
    ghi = number(weather["ghi"])
    projection = horizontal_irradiance(observed.model.site, observed.tick, 1, SOLAR_MIDNIGHT)
    if ghi is None or projection <= 0:
        return None
    basis = ghi / projection
    poa = [primary]
    if contract.draft.measurement == "reference_consistency":
        # Check both installed POA channels against GHI. A selected healthy
        # channel alone cannot corroborate the corrected sensor.
        poa = [number(weather[channel]) for channel in ("poa_east", "poa_west")]
    if any(value is None for value in poa):
        return None
    if check == "data_quality":
        return True
    return all(abs(value - basis) <= CORROBORATION * max(value, basis, 100) for value in poa)


def no_observed_fault(observed, affected_blocks):
    assets = [inverter.asset_id for inverter in observed.model.inverters if inverter.block_id in affected_blocks]
    if not assets:
        return None
    for asset in assets:
        readings = {observation.channel: observation for observation in observed.read(asset)}
        if not all(usable(readings[channel]) for channel in ("ac_power", "state", "alarm")):
            return None
        if (readings["alarm"].value != "None reported" or readings["state"].value != "Operating"
                or readings["ac_power"].value <= 0):
            return False
    return True
