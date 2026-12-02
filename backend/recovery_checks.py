"""Resolve a check receipt to committed, scoped observations before using it."""

from datetime import timedelta
from functools import lru_cache
from math import isclose

from .detector import ElectricalTarget, number, usable
from .detector_references import CLEAR_SKY_PEAK, CORROBORATION, compare_references
from .detector_weather import farm_production
from .inspection_jobs_contracts import InspectionJob
from .inverter_protocol import CALIBRATION as INVERTER_CALIBRATION, PROTOCOLS as INVERTER_PROTOCOLS
from .recovery_contracts import RecoveryCheck, RecoveryComponentProtocol, RecoveryObservation
from .recovery_numerics import BUILTIN_CHECKS, SupportedCheck, eligible, observation_interval, post_eligibility
from .replay_measurements import MinuteSamples, replay_model
from .replay_physics import daylight, horizontal_irradiance
from .seed import CONTROLLER_ID, WEATHER_ID
from .solar_day import SOLAR_MIDNIGHT


ELECTRICAL_CALIBRATION = "mppt-same-inverter-peer-v1"
ELECTRICAL_PROTOCOLS = {
    "connector_repair": RecoveryComponentProtocol(check="connection-seating", unit="mm", lower=0, upper=.5),
    "module_replace": RecoveryComponentProtocol(check="tested-module-current", unit="ratio", lower=.90, upper=1.10),
}


REPAIR_PROTOCOLS = {**ELECTRICAL_PROTOCOLS, **INVERTER_PROTOCOLS}
REPAIR_CALIBRATIONS = {**dict.fromkeys(ELECTRICAL_PROTOCOLS, ELECTRICAL_CALIBRATION),
                       **dict.fromkeys(INVERTER_PROTOCOLS, INVERTER_CALIBRATION)}


def is_return_observation_id(sample_id):
    job_id, separator, check = sample_id.partition(":evidence:")
    return bool(separator and job_id.startswith("job_") and any(check == protocol.check for protocol in REPAIR_PROTOCOLS.values()))


def returned_electrical_job(db, contract, service):
    target = contract.draft.service_target
    if target is None or service is None:
        return None
    row = db.execute("""
        SELECT j.record, e.effective_tick FROM inspection_jobs j
        JOIN electrical_repair_effects e ON e.job_id = j.id AND e.run_id = j.run_id
        WHERE j.run_id = ? AND j.case_id = ? AND j.id = ?
    """, (contract.run_id, contract.case_id, service.id)).fetchone()
    if row is None:
        return None
    job = InspectionJob.model_validate_json(row["record"])
    if (job.id != service.id or job.case_id != contract.case_id or job.run_id != contract.run_id
            or job.status != "completed" or job.recovery_problem or job.recovery_contract_id != contract.id
            or job.recovery_contract_version != contract.version
            or job.quote.inspection_type != target.action or job.target_id != target.target_id
            or service.asset_id != job.target_id or service.attended_at != job.attended_at_farm
            or service.work_completed_at != job.completed_at_farm or service.returned_to_service_at != job.returned_at_farm
            or job.due_at_farm != job.completed_at_farm):
        return None
    return job, row["effective_tick"]


def electrical_return_evidence(db, contract, service):
    returned = returned_electrical_job(db, contract, service)
    if returned is None:
        return None
    job, tick = returned
    evidence = job.evidence
    sources = [source for source in contract.sources if source.id in contract.draft.component_source_ids]
    if (not evidence or evidence.id != f"{job.id}:evidence" or evidence.source_id != "synthetic-telemetry"
            or evidence.captured_at_farm != service.returned_to_service_at
            or job.target_id not in evidence.covered_asset_ids or len(sources) != 1):
        return None
    source, = sources
    protocol = REPAIR_PROTOCOLS[target.action] if (target := contract.draft.service_target) else None
    if (not protocol or source.kind != "component_test" or source.component_protocol != protocol
            or source.run_id != contract.run_id or source.asset_id != contract.draft.asset_id
            or source.calibration != REPAIR_CALIBRATIONS[target.action]):
        return None
    readings = [reading for reading in evidence.readings if reading.asset_id == job.target_id
                and reading.channel == protocol.check and reading.unit == protocol.unit]
    if len(readings) != 1 or readings[0].quality != "usable" or not isinstance(readings[0].value, (int, float)):
        return None
    reading, = readings
    sample = RecoveryObservation(
        id=f"{evidence.id}:{protocol.check}", source_id=source.id, run_id=contract.run_id,
        asset_id=contract.draft.asset_id, farm_time=evidence.captured_at_farm, measured=reading.value,
        expected=None, poa_wm2=None, poa_reference_id=source.poa_reference_id, poa_quality="missing",
        quality=reading.quality, regime="normal", correlation_group=f"service-return:{tick}", clipped=False, curtailed=False,
    )
    check = RecoveryCheck(
        id=f"{sample.id}:check", check=protocol.check, run_id=sample.run_id, asset_id=sample.asset_id,
        farm_time=sample.farm_time, outcome="pass" if protocol.lower <= sample.measured <= protocol.upper else "fail",
        evidence_id=sample.id,
    )
    return sample, check


def resolve_window_evidence(db, clock, contract, window_start, post, receipts, sample_by_id, *, affected_blocks=(), service=None):
    from .sensor_observations import SENSOR_MEASUREMENT

    if contract.draft.measurement == SENSOR_MEASUREMENT:
        from types import SimpleNamespace

        from .sensor_recovery import original_check, returned_sensor_job, sensor_input, verification_checks

        check = original_check(db, contract)
        returned = returned_sensor_job(db, contract, service)
        record = SimpleNamespace(contract=contract, service=service, window_start=window_start)
        sources = {source.id: source for source in contract.sources}

        def reject_sensor(sample):
            if not check or not returned or not sensor_input(db, clock, sources[sample.source_id], sample, record):
                return 'sensor_committed_observation_mismatch'
            return None

        qualified = post_eligibility(contract, window_start, post, observation_rejection=reject_sensor)
        return qualified, verification_checks(contract, service, qualified) if check and returned else ()

    start, deadline = observation_interval(contract, window_start)

    @lru_cache(maxsize=1)
    def model():
        from .replay import site_for_replay

        return replay_model(db, site_for_replay(db))

    @lru_cache(maxsize=None)
    def committed_minute(farm_time):
        minutes = (clock.farm_time - farm_time) / timedelta(minutes=1)
        if minutes < 0 or not minutes.is_integer():
            return None
        tick = clock.tick - int(minutes)

        def arrival_at(index):
            row = db.execute("SELECT arrived_at FROM replay_ticks WHERE run_id = ? AND tick = ?",
                             (contract.run_id, index)).fetchone()
            return row[0] if row else None

        if arrival_at(tick) is None:
            return None
        return MinuteSamples(db, model(), tick, arrival_at)

    def weather_rejection(sample):
        if contract.draft.weather_scope:
            from .weather_replay import observation

            if sample.farm_time <= window_start:
                return "before_weather_follow_up"
            frame = committed_minute(sample.farm_time)
            source = next((item for item in contract.sources if item.id == sample.source_id), None)
            if frame is None or source is None or observation(frame, source, contract.draft.weather_scope) != sample:
                return "weather_committed_observation_mismatch"
            return None
        return weather_observation_rejection(sample, committed_minute(sample.farm_time))

    reject_observation = weather_rejection if contract.draft.measurement == "weather_consistency" else None
    if contract.draft.calibration == "cleaning-public-nameplate-v1":
        def reject_observation(sample):
            if sample.poa_origin is None:
                return replay_irradiance(sample, committed_minute(sample.farm_time))[0]
    if contract.draft.calibration == INVERTER_CALIBRATION:
        from .inverter_replay import observation

        def reject_observation(sample):
            frame = committed_minute(sample.farm_time)
            source = next((item for item in contract.sources if item.id == sample.source_id), None)
            if frame is None or source is None or observation(frame, source) != sample:
                return "inverter_committed_observation_mismatch"
    qualified = post_eligibility(contract, window_start, post, observation_rejection=reject_observation)
    if contract.draft.weather_scope:
        from .weather_replay import native_checks

        return qualified, native_checks(contract, qualified)
    samples = {row.sample.id: row.sample for row in eligible(qualified)}
    sources = {source.id: source for source in contract.sources}
    allowed = set(contract.component_checks)
    if contract.draft.service_target:
        committed = electrical_return_evidence(db, contract, service)
        if committed:
            sample, check = committed
            if check in receipts and sample_by_id(sample.id) == sample and check.farm_time == window_start:
                return qualified, (SupportedCheck(check),)
        return qualified, ()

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
            if result is not None and result == (check.outcome == "pass"):
                verified.append(SupportedCheck(check))
        else:
            result = component_result(check, sample_by_id(check.evidence_id), sources)
            if result is not None:
                outcome = "pass" if result else "fail"
                claim = check.outcome if check.outcome != outcome else None
                verified.append(SupportedCheck(check.model_copy(update={"outcome": outcome}), claim))
    return qualified, tuple(verified)


def replay_irradiance(sample, observed):
    if observed is None:
        return "no_committed_replay_minute", None
    weather = {reading.channel: reading for reading in observed.read(WEATHER_ID)}
    channel = sample.poa_reference_id
    if channel not in ("poa_east", "poa_west"):
        return "unavailable_replay_poa", None
    primary = number(weather[channel])
    if primary is None:
        return "unavailable_replay_poa", None
    if not isclose(primary, sample.poa_wm2, rel_tol=0, abs_tol=1e-6):
        return "replay_poa_value_mismatch", None

    ghi = number(weather["ghi"])
    site, tick = observed.model.site, observed.tick
    projection = horizontal_irradiance(site, tick, 1, SOLAR_MIDNIGHT)
    ghi_poa = ghi / projection if ghi is not None and projection > 0 else None
    references, _ = compare_references(tick, weather, ghi_poa, CLEAR_SKY_PEAK * daylight(tick))
    trusted = {reference.channel for reference in (references.east, references.west) if reference is not None}
    if channel not in trusted:
        return "unavailable_replay_poa", None
    return None, references


def weather_observation_rejection(sample, observed):
    rejection, references = replay_irradiance(sample, observed)
    if rejection:
        return rejection
    if sample.clipped or sample.curtailed:
        return "incomparable_operating_regime"
    targets = [
        ElectricalTarget(inverter.asset_id, inverter.block_id, inverter.side, inverter.dc_kw, inverter.ac_kw)
        for inverter in observed.model.inverters
    ]
    readings = {target.asset_id: {reading.channel: reading for reading in observed.read(target.asset_id)}
                for target in targets}
    controller = next(reading for reading in observed.read(CONTROLLER_ID) if reading.channel == "state")
    production = farm_production(observed.tick, observed.farm_time, targets, readings, references, controller)
    if (production.control_state != "Normal"
            or {block.asset_id for block in production.blocks} != {target.block_id for target in targets}
            or any(block.expected_kw is None for block in production.blocks)):
        return "unavailable_replay_production"
    measured = sum(block.measured_kw for block in production.blocks)
    expected = sum(block.expected_kw for block in production.blocks)
    # Public minute channels and their aggregates are serialized to six decimal places.
    if not (isclose(measured, sample.measured, rel_tol=1e-9, abs_tol=1e-4)
            and isclose(expected, sample.expected, rel_tol=1e-9, abs_tol=1e-4)):
        return "replay_production_value_mismatch"
    return None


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
    compared = ("poa_east", "poa_west") if contract.draft.measurement == "reference_consistency" else (sample.poa_reference_id,)
    group = weather["ghi"].calibration_group
    if group and any(weather[channel].calibration_group == group for channel in compared):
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
