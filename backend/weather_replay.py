"""Weather evidence and the bounded, service-free observation window."""

from datetime import timedelta
from statistics import fmean

from .detector import MIN_POA, ElectricalTarget, number, usable
from .detector_equipment import bounded_ac
from .detector_quality import COLLECTION_RATIO, STATION_LOAD_KW, reconcile_meter_vs_inverters
from .detector_references import CLEAR_SKY_PEAK, CORROBORATION, compare_references
from .detector_weather import DROP_FRACTION, DROP_WINDOW_MINUTES, MATCH_FRACTION, RESIDUAL_FRACTION
from .recovery_contracts import (
    RecoveryCheck, RecoveryCriteria, RecoveryDraft, RecoveryObservation, RecoverySource,
    WeatherBlockPerformance, WeatherChannelObservation, WeatherCounterevidence, WeatherObservation,
)
from .replay_measurements import MinuteSamples, replay_model
from .replay_physics import daylight, horizontal_irradiance
from .seed import CONTROLLER_ID, METER_ID, WEATHER_ID
from .solar_day import SOLAR_MIDNIGHT

CALIBRATION = "weather-observed-block-ac-v1"
CRITERIA = RecoveryCriteria(version="weather-non-fault-v1", settling_minutes=0, expiry_minutes=45,
                            maximum_poa_difference=220, consistency_tolerance=.04)
REFERENCE_LOOKBACK = 16
METHOD = ("Compare separate installed East and West POA probes against GHI transposed using site geometry. "
          "The demo assumes 75% beam and isotropic diffuse; actual sky composition and local shading are unknown. "
          "Expected AC uses installed DC ratings and a 0.91 conversion factor. "
          "Normalized AC is actual divided by expected on each observed block. "
          "Export is a separate meter boundary; the electrical coverage does not prove individual module health.")


def committed_frame(db, model, run_id, tick):
    def arrival_at(index):
        row = db.execute("SELECT arrived_at FROM replay_ticks WHERE run_id = ? AND tick = ?", (run_id, index)).fetchone()
        return row[0] if row else None

    return MinuteSamples(db, model, tick, arrival_at) if arrival_at(tick) is not None else None


def snapshot(frame, scope):
    weather = {row.channel: row for row in frame.read(WEATHER_ID)}
    east, west, ghi = (weather[channel] for channel in ("poa_east", "poa_west", "ghi"))
    controller = {row.channel: row for row in frame.read(CONTROLLER_ID)}
    state, limit = controller["state"], controller["export_limit"]
    meter = next(row for row in frame.read(METER_ID) if row.channel == "grid_export")
    projection = horizontal_irradiance(frame.model.site, frame.tick, 1, SOLAR_MIDNIGHT)
    east_value, west_value, ghi_value = (number(row) for row in (east, west, ghi))
    basis = ghi_value / projection if ghi_value is not None and projection > 0 else None
    refs, _ = compare_references(frame.tick, weather, basis, CLEAR_SKY_PEAK * daylight(frame.tick))
    trusted = refs.east == east and refs.west == west and basis is not None and all(
        abs(value - basis) <= CORROBORATION * max(value, basis, 100) for value in (east_value, west_value)
    )
    targets = [ElectricalTarget(row.asset_id, row.block_id, row.side, row.dc_kw, row.ac_kw)
               for row in frame.model.inverters]
    electrical = {target.asset_id: {row.channel: row for row in frame.read(target.asset_id)} for target in targets}
    ac = [electrical[target.asset_id]["ac_power"] for target in targets]
    export = reconcile_meter_vs_inverters(frame.tick, meter, ac, limit)
    reasons, contradictions = [], []
    if not trusted:
        reasons.append("untrusted_independent_references")
    elif min(east_value, west_value) < MIN_POA:
        reasons.append("low_irradiance")
    normal = usable(state) and state.value == "Normal" and number(limit) is not None
    if not normal:
        reasons.append("controller_unavailable_or_limited")
    if export.state != "consistent":
        reasons.append(f"export_{export.state}")
    blocks = []
    for block in scope:
        peers = [target for target in targets if target.block_id == block]
        measured, expected = [], []
        for target in peers:
            rows = electrical[target.asset_id]
            value = number(rows["ac_power"])
            estimate = bounded_ac(target, refs.for_side(target.side)) if trusted else None
            live_state, alarm = rows["state"], rows["alarm"]
            measured.append(value)
            expected.append(estimate)
            if usable(alarm) and alarm.value != "None reported":
                contradictions.append(alarm.id)
            if usable(live_state) and live_state.value == "Tripped":
                contradictions.append(live_state.id)
            if value is None or not usable(live_state) or not usable(alarm):
                reasons.append("incomplete_inverter_coverage")
            elif live_state.value != "Operating" or value >= .95 * target.ac_kw or (estimate and estimate >= .95 * target.ac_kw):
                reasons.append("clipped_or_noncomparable_inverter")
            elif normal and estimate and 1 - value / estimate > RESIDUAL_FRACTION:
                contradictions.append(rows["ac_power"].id)
        actual = sum(measured) if measured and None not in measured else None
        target_ac = sum(expected) if expected and None not in expected else None
        blocks.append(WeatherBlockPerformance(
            asset_id=block, actual_kw=actual, expected_kw=target_ac,
            normalized=actual / target_ac if actual is not None and target_ac else None,
        ))
    forecast_total = [bounded_ac(target, refs.for_side(target.side)) for target in targets] if trusted else []
    export_ceiling = .95 * number(limit) if normal else None
    if export_ceiling is not None and (
            number(meter) is not None and number(meter) >= export_ceiling or forecast_total and None not in forecast_total
            and sum(forecast_total) * COLLECTION_RATIO - STATION_LOAD_KW >= export_ceiling):
        reasons.append("near_export_limit")
    def receipt(row):
        return WeatherChannelObservation.model_validate(row.model_dump(include=set(WeatherChannelObservation.model_fields)))

    return WeatherObservation(
        tick=frame.tick, references=tuple(receipt(row) for row in (east, west, ghi)), projected_ghi_wm2=basis,
        controller=receipt(state), export_limit=receipt(limit), grid_export=receipt(meter),
        export_quality=export.state, blocks=tuple(blocks),
        contradictions=tuple(dict.fromkeys(contradictions)), reasons=tuple(dict.fromkeys(reasons)),
    )


def observation(frame, source, scope):
    data = snapshot(frame, scope)
    east = data.references[0]
    return RecoveryObservation(
        id=f"{source.id}:{frame.tick}", source_id=source.id, run_id=source.run_id, asset_id=source.asset_id,
        farm_time=frame.farm_time, measured=sum(row.actual_kw for row in data.blocks)
        if all(row.actual_kw is not None for row in data.blocks) else None,
        expected=sum(row.expected_kw for row in data.blocks) if all(row.expected_kw for row in data.blocks) else None,
        poa_wm2=number(east), poa_reference_id=source.poa_reference_id,
        poa_quality="missing" if number(east) is None else
        "suspect" if "untrusted_independent_references" in data.reasons else "trusted",
        quality="contradictory" if data.contradictions else "incomplete" if data.reasons else "usable",
        regime="normal", correlation_group=f"weather-minute:{frame.tick}",
        clipped="clipped_or_noncomparable_inverter" in data.reasons,
        curtailed="controller_unavailable_or_limited" in data.reasons or "near_export_limit" in data.reasons,
        weather=data,
    )


def drop_support(db, model, case, episode, scope):
    """The onset itself must be explained, in addition to subsequent comparable minutes."""
    best = {}
    for item in episode.evidence:
        if item.rule == "weather_drop" and item.asset_id in scope and item.asset_id not in best:
            best[item.asset_id] = item
    for asset, item in best.items():
        current = committed_frame(db, model, case.run_id, item.tick)
        if not current:
            continue
        after = snapshot(current, (asset,))
        if after.reasons or after.contradictions:
            continue
        for tick in range(item.tick - DROP_WINDOW_MINUTES, item.tick):
            previous = committed_frame(db, model, case.run_id, tick)
            if not previous:
                continue
            before = snapshot(previous, (asset,))
            if before.reasons or before.contradictions:
                continue
            first, second = before.blocks[0], after.blocks[0]
            actual = second.actual_kw / first.actual_kw
            expected = second.expected_kw / first.expected_kw
            if actual < 1 - DROP_FRACTION and abs(actual - expected) <= MATCH_FRACTION:
                yield asset
                break


def start_follow_up(db, clock, case):
    from .recovery_service import ingest
    from .recovery_store import begin_non_fault, records, register, weather_episode
    from .replay import site_for_replay

    episode = weather_episode(db, case)
    if not episode or not episode.affected_blocks or records(db, case.id, include_post=False):
        return None
    model = replay_model(db, site_for_replay(db))
    scope = tuple(episode.affected_blocks)
    reference, follow_up = (RecoverySource(
        id=f"{case.id}:weather:{kind}", run_id=case.run_id, asset_id=case.asset_id, kind=kind,
        measurement="weather_consistency", calibration=CALIBRATION, poa_reference_id="poa_east",
    ) for kind in ("healthy_history", "follow_up"))
    start = episode.started_at - timedelta(minutes=REFERENCE_LOOKBACK)
    end = episode.started_at - timedelta(minutes=1)
    baseline = tuple(observation(frame, reference, scope) for tick in range(
        episode.onset_tick - REFERENCE_LOOKBACK, episode.onset_tick,
    ) if (frame := committed_frame(db, model, case.run_id, tick)))
    ingest(db, clock, case.run_id, sources=(reference, follow_up), observations=baseline)
    draft = RecoveryDraft(
        asset_id=case.asset_id, weather_scope=scope, measurement="weather_consistency", reference_kind="healthy_history",
        reference_source_ids=(reference.id,), baseline_source_ids=(), post_source_ids=(follow_up.id,),
        reference_from=start, reference_until=end, baseline_from=episode.started_at, baseline_until=episode.started_at,
        expected_effect="Observe independently corroborated normalized AC after the drop within the affected blocks.",
        calibration=CALIBRATION, max_poa_difference=CRITERIA.maximum_poa_difference,
    )
    record = register(db, clock, case, draft, CRITERIA, weather_model=model)
    return begin_non_fault(db, clock, case.run_id, record.contract.id)


def collect_weather_samples(db, clock, model):
    from .recovery_service import ingest
    from .recovery_store import read_model
    from .recovery_contracts import RecoveryContract

    for row in db.execute("""
        SELECT c.contract FROM recovery_windows w JOIN recovery_contracts c ON c.id = w.contract_id
        JOIN operational_cases o ON o.id = c.case_id AND o.run_id = ?
        LEFT JOIN recovery_verdicts v ON v.contract_id = c.id
        WHERE v.contract_id IS NULL AND json_extract(c.contract, '$.draft.calibration') = ?
          AND julianday(w.started_at) < julianday(?) AND julianday(w.expires_at) >= julianday(?)
    """, (clock.run_id, CALIBRATION, clock.farm_time.isoformat(), clock.farm_time.isoformat())).fetchall():
        contract = read_model(RecoveryContract, row["contract"])
        source = next(item for item in contract.sources if item.kind == "follow_up")
        frame = committed_frame(db, model, clock.run_id, clock.tick)
        ingest(db, clock, clock.run_id, observations=(observation(frame, source, contract.draft.weather_scope),),
               contract_id=contract.id)


def native_checks(contract, qualified):
    from .recovery_numerics import SupportedCheck, eligible, effective_count

    samples = eligible(qualified)
    if effective_count(samples, contract.criteria) < contract.criteria.post_samples:
        return ()
    sample = samples[-1].sample
    reference = eligible(contract.pre_evidence)
    block_reference = [fmean(item.sample.weather.blocks[index].normalized for item in reference)
                       for index, _ in enumerate(contract.draft.weather_scope)] if reference else []
    block_matches = bool(block_reference) and all(abs(block.normalized - expected) <= contract.criteria.consistency_tolerance
        for item in samples for block, expected in zip(item.sample.weather.blocks, block_reference, strict=True))
    return tuple(SupportedCheck(RecoveryCheck(
        id=f"{contract.id}:{check}:{sample.weather.tick}", check=check, run_id=sample.run_id,
        asset_id=sample.asset_id, farm_time=sample.farm_time, evidence_id=sample.id,
        outcome="fail" if check == "affected_block_consistency" and not block_matches else "pass",
    )) for check in contract.component_checks)


def episode_counterevidence(db, clock, case, contract):
    from .replay import site_for_replay

    scope = contract.draft.weather_scope
    if not scope:
        return None
    model = replay_model(db, site_for_replay(db))
    for tick in range(case.onset_tick, clock.tick + 1):
        frame = committed_frame(db, model, case.run_id, tick)
        if not frame:
            continue
        data = snapshot(frame, scope)
        observations = list(data.contradictions)
        if data.export_quality == "discrepant":
            observations.append(data.grid_export.id)
        if ("untrusted_independent_references" in data.reasons and CLEAR_SKY_PEAK * daylight(tick) >= MIN_POA
                and all(item.quality == "good" and isinstance(item.value, (int, float)) for item in data.references)):
            observations.extend(item.id for item in data.references)
        if observations:
            return WeatherCounterevidence(
                id=f"{case.run_id}:weather-counterevidence:{tick}", tick=tick,
                farm_time=frame.farm_time, observation_ids=tuple(observations),
            )
    return None


def describe_counterevidence(receipt):
    return (f"Contradictory readings at farm minute {receipt.tick} ({receipt.farm_time.isoformat()}): "
            f"{', '.join(receipt.observation_ids)}.")


def read_drop(db, model, case, tick, episode):
    def row(index):
        frame = committed_frame(db, model, case.run_id, index)
        if frame is None:
            return None
        data = snapshot(frame, episode.affected_blocks)
        return {
            "tick": data.tick, "farm_time": frame.farm_time.isoformat(),
            "references": {item.channel: [item.value, item.quality, item.observed_at_farm.isoformat()
                                            if item.observed_at_farm else None] for item in data.references},
            "projected_ghi_wm2": data.projected_ghi_wm2, "controller": data.controller.value,
            "controller_quality": data.controller.quality, "export_limit_kw": data.export_limit.value,
            "export_quality": data.export_quality, "export_kw": data.grid_export.value,
            "blocks": [item.model_dump() for item in data.blocks], "contradictory_channels": data.contradictions,
            "eligibility_limits": data.reasons,
        }

    return {
        "episode_id": episode.id, "affected_blocks": episode.affected_blocks, "method": METHOD,
        "references_units": "W/m²; scheduled at farm_time, entries are [value, quality, observed_at_farm]",
        "minutes": [data for index in sorted({episode.onset_tick - 1, episode.onset_tick, tick}) if (data := row(index))],
    }
