from collections import defaultdict
from dataclasses import replace

from .case_store import load_memory, record_candidate, save_memory
from .detector import ElectricalTarget, links, number
from .detector_equipment import coherent_block_loss, equipment_concerns, peer_loss_support
from .detector_mppt import installed_inputs, mppt_concerns
from .detector_quality import meter_concern, reconcile_meter_vs_inverters, telemetry_gap
from .detector_references import assess_references
from .detector_weather import DROP_WINDOW_MINUTES, farm_production, observe_weather
from .inverter_physics import RESET, TRIP_ALARMS
from .replay_measurements import CALIBRATION_ID, MinuteSamples, calibration_arrival, calibration_model
from .seed import CONTROLLER_ID, METER_ID, WEATHER_ID
from .solar_day import SUNRISE, SUNSET, minute_of_day
from .weather_store import record_weather_case, save_episode


def detect_minutes(db, model, clock, ticks, wall_time, *, batch_memory=None):
    targets = [ElectricalTarget(
        inverter.asset_id, inverter.block_id, inverter.side, inverter.dc_kw, inverter.ac_kw,
    ) for inverter in model.inverters]
    targets_by_id = {target.asset_id: target for target in targets}
    memory = load_memory(db, clock.run_id) if batch_memory is None else batch_memory
    archive = calibration_model(model)
    inputs = installed_inputs(db) if model.fixture.monitor_mppt else {}
    farm_ac_kw = sum(target.ac_kw for target in targets)

    def arrived_at(tick):
        return db.execute("SELECT arrived_at FROM replay_ticks WHERE run_id = ? AND tick = ?", (clock.run_id, tick)).fetchone()[0]

    for tick in ticks:
        samples = MinuteSamples(db, model, tick, arrived_at)
        weather = {sample.channel: sample for sample in samples.read(WEATHER_ID)}
        readings = {target.asset_id: {sample.channel: sample for sample in samples.read(target.asset_id)}
                    for target in targets}
        meter = next(sample for sample in samples.read(METER_ID) if sample.channel == "grid_export")
        controller = {sample.channel: sample for sample in samples.read(CONTROLLER_ID)}
        limit = controller["export_limit"]
        ac_samples = [channels["ac_power"] for channels in readings.values()]
        memory.meter = reconcile_meter_vs_inverters(tick, meter, ac_samples, limit)
        references, reference_concern = assess_references(memory, tick, model.site, weather)
        production = farm_production(tick, samples.farm_time, targets, readings, references, controller["state"])
        episode, weather_changes, assess_drop = observe_weather(memory, clock.run_id, production)
        candidates = [reference_concern, meter_concern(memory, memory.meter, meter, ac_samples)]
        candidates.extend(telemetry_gap(memory, tick, sample) for sample in (
            weather["poa_east"], weather["poa_west"], weather["ghi"], meter, limit,
        ))
        candidates.extend(telemetry_gap(memory, tick, sample, meter, memory.meter) for sample in ac_samples)
        candidates.extend(mppt_concerns(memory, samples, inputs, targets_by_id, readings, references, controller))

        block_peers = defaultdict(list)
        side_peers = defaultdict(list)
        for target in targets:
            peer = (target, readings[target.asset_id])
            block_peers[target.block_id].append(peer)
            side_peers[target.side].append(peer)
        equipment_by_block = defaultdict(list)
        for target in targets:
            peers = block_peers[target.block_id]
            channels = readings[target.asset_id]
            for candidate in equipment_concerns(
                memory, tick, target, channels, references.for_side(target.side), controller, farm_ac_kw,
                [(peer, peer_readings["dc_power"]) for peer, peer_readings in peers],
                side_peers[target.side],
            ):
                latest = candidate.evidence[-1]
                if latest.rule == "alarm" and channels["alarm"].value in TRIP_ALARMS and tick > model.start_tick:
                    reset = any(effect.action == RESET and effect.target_id == target.asset_id and effect.tick < tick
                                for effect in model.repairs)
                    if reset and model.minute(tick - 1).inverters[target.asset_id].state in ("Normal", "Derating", "Operating"):
                        latest.summary = f"Trip recurred after simulated reset. {latest.summary}"
                channel = "dc_power" if latest.samples[0].sample_id.endswith(":dc_power") else "ac_power"
                localized = latest.rule == "alarm" or bool(peer_loss_support(target, channels[channel], peers))
                equipment_by_block[target.block_id].append((candidate, localized))

        alarms = []
        for block_id, findings in equipment_by_block.items():
            affected = episode and block_id in episode.affected_blocks
            common_losses = [candidate for candidate, localized in findings
                             if candidate.evidence[-1].rule == "loss" and not localized]
            if len(common_losses) >= 3 and len(common_losses) == len(block_peers[block_id]):
                common = coherent_block_loss(block_id, common_losses)
                if common is not None:
                    if not affected or not (assess_drop or episode.explanation == "unexplained"):
                        candidates.append(replace(common, weather_episode_id=episode.id if affected else None))
                    findings = [(candidate, localized) for candidate, localized in findings if candidate not in common_losses]

            for candidate, localized in findings:
                if affected:
                    latest = candidate.evidence[-1]
                    if not localized:
                        corroborated = corroborate_weather_loss(candidate, targets_by_id, readings, side_peers)
                        if corroborated is None:
                            continue
                        candidate = corroborated
                    if latest.rule == "alarm" and tick - episode.onset_tick <= DROP_WINDOW_MINUTES:
                        alarms.append(latest)
                    candidate = replace(candidate, weather_episode_id=episode.id)
                candidates.append(candidate)

        if episode:
            if alarms:
                episode.explanation = "unexplained"
                episode.evidence.extend(alarms)
                weather_changes = [*weather_changes, *alarms]
            if ((assess_drop or alarms) and episode.case_id is None) or (weather_changes and episode.case_id):
                record_weather_case(
                    db, clock, episode, episode.evidence if episode.case_id is None else weather_changes,
                    samples.farm_time, wall_time,
                )
            save_episode(db, episode)
            if episode.ended_at:
                memory.weather = None
        for candidate in candidates:
            if candidate:
                if candidate.category == "equipment" and candidate.asset_id in readings:
                    attach_calibration(db, archive, candidate, weather)
                record_candidate(db, clock, candidate, samples.farm_time, wall_time)
    if batch_memory is None:
        save_memory(db, clock.run_id, memory)


def corroborate_weather_loss(candidate, targets, readings, side_peers):
    latest = candidate.evidence[-1]
    if latest.rule != "loss":
        return None

    target = targets[candidate.asset_id]
    # The installed peers outside this block on the same side share its POA reference.
    # Use them to corroborate a loss even when the affected block's median is depressed.
    same_side = [(peer, samples) for peer, samples in side_peers[target.side] if peer.block_id != target.block_id]
    channel = "dc_power" if latest.samples[0].sample_id.endswith(":dc_power") else "ac_power"
    support = peer_loss_support(target, readings[target.asset_id][channel], same_side)
    if not support:
        return None
    existing = {sample.sample_id for sample in latest.samples}
    evidence = latest.model_copy(update={
        "samples": [*latest.samples, *links(*(sample for sample in support if sample.id not in existing))],
    })
    return replace(candidate, evidence=[*candidate.evidence[:-1], evidence])


def attach_calibration(db, archive, candidate, weather):
    """Link a comparable archived observation for inspection, without fitting a curve."""
    latest = candidate.evidence[-1]
    if latest.rule != "loss" or latest.samples[0].sample_id.endswith(":dc_power"):
        return
    reference = latest.trusted_reference
    live_poa = number(weather[reference])
    minute = minute_of_day(latest.tick)
    if not SUNRISE <= minute <= SUNSET:
        return
    archive_samples = MinuteSamples(db, archive, minute, lambda tick: calibration_arrival(archive, tick))
    archived_poa = next(sample for sample in archive_samples.read(WEATHER_ID) if sample.channel == reference)
    reference_poa = number(archived_poa)
    if live_poa is None or reference_poa is None or abs(live_poa - reference_poa) > 0.10 * live_poa:
        return
    readings = {sample.channel: sample for sample in archive_samples.read(candidate.asset_id)}
    if readings["state"].value != "Operating":
        return
    latest.samples.extend(
        sample.model_copy(update={"dataset_id": CALIBRATION_ID})
        for sample in links(readings["ac_power"], archived_poa)
    )
    latest.metrics["calibration_ac_kw"] = number(readings["ac_power"])
