"""Build planning inputs from case evidence and committed public farm observations."""

from datetime import timedelta
from math import isclose
from statistics import median

from .detector import number, usable
from .detector_quality import COLLECTION_RATIO, STATION_LOAD_KW, reconcile_meter_vs_inverters
from .inspection_jobs import (
    MAX_RESOURCE_RESERVATIONS, InspectionRefusal, restoration_contract, get_available, inspection_repeat,
    next_start_tick, physical_balances, replay_physical_cap, require_field_work, reservations,
)
from .inspection_jobs_catalog import CATALOG, CLEANING_UNITS, ELECTRICAL_UNITS, INVERTER_UNITS, RESTORATION_UNITS, SENSOR_RECALIBRATE, options_for
from .inspection_jobs_contracts import InspectionJob
from .inverter_physics import RESET
from .manager_contracts import INSPECTION_AUTHORIZATION_MINUTES, RESTORATION_AUTHORIZATION_MINUTES
from .manager_contracts import DecisionEstimate, PlanningOption
from .manager_economics import (
    Action, CLEANING_HOURS, EFFECT_SENSITIVITY, EXPORT_VALUE_USD, Hour, InverterRecovery, Rain, SERVICE_HOURS, compare,
)
from .platform_ledger import balances, observed
from .platform_reads import by_asset, inverter_ratings, references
from .platform_store import evidence_window
from .recovery_store import records
from .replay import site_for_replay
from .replay_history import read_history
from .replay_physics import daylight
from .seed import CONTROLLER_ID, METER_ID, WEATHER_ID, WORKSPACE_ID
from .solar_day import END_TICK, solar_date

PAGE_SIZE = 5
# Architecture D.1. Exact restoration contracts gate service execution.
SERVICE_QUOTES = {
    **{action: (target, CATALOG[action].farm_minutes, CATALOG[action].cost_usd)
       for action, target in RESTORATION_UNITS.items()},
}
SERVICE_BENEFITS = {
    RESET: (0, 0),
    "inverter_cooling_service": (45 * 24, 0.75),
    "sensor_recalibrate": (0, 1),
}


def catalog_page(db, clock, case, page, authorized_repeat=None):
    from .inverter_replay import inverter_case

    local_inverter = inverter_case(db, case)
    calendar = {resource: get_available(db, clock, resource) for resource in ("crew", "drone")}
    delays = {resource: next_start_tick(db, clock, resource) - clock.tick for resource in calendar}
    full = {resource for resource in calendar if len(reservations(db, clock, resource)) >= MAX_RESOURCE_RESERVATIONS}
    remaining_case, remaining_workspace, _ = physical_balances(db, clock, case)
    is_input = db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0] == "mppt"
    scope = sorted(options_for(db, case), key=lambda pair: (
        pair[1] != case.asset_id, is_input and not pair[1].startswith(case.asset_id + "-"), pair[1], pair[0],
    ))
    offset = page * PAGE_SIZE
    items = []
    for action, target in scope[offset:offset + PAGE_SIZE]:
        quote = CATALOG[action]
        delay = delays[quote.resource]
        reason = None
        if clock.state != "running" or clock.tick + delay + quote.farm_minutes > END_TICK:
            reason = "Outside the current replay's field-work window."
        elif delay + quote.farm_minutes > INSPECTION_AUTHORIZATION_MINUTES:
            reason = "The slot cannot finish within inspection authorization."
        elif quote.resource in full:
            reason = "The shared resource queue is full."
        elif quote.cost_usd > min(remaining_case, remaining_workspace):
            reason = "Insufficient simulated physical allowance."
        else:
            try:
                require_field_work(db, case, action)
            except InspectionRefusal:
                reason = "Field work is held."
            if not reason:
                prior, basis = inspection_repeat(db, clock, case, action, target, authorized_repeat)
                if prior and not basis:
                    reason = "Repeating the completed inspection requires changed conditions or explicit operator authorization."
        items.append(PlanningOption(
            id=f"{action}:{target}", label=quote.label, kind="inspection", target_id=target, action=action,
            quote_version=quote.version, quote_usd=quote.cost_usd, duration_minutes=quote.farm_minutes,
            resource_delay_minutes=delay, unavailable_reason=reason,
            evidence_condition=(
                "Read local airflow and conversion self-test under the scoped inverter ground visit. "
                "The tests cover one enclosure, with installed temperature and aligned operating evidence."
                if local_inverter and action == "ground_visual" else f"{quote.observes} {quote.limitations}"
            ),
        ))
    return items, len(scope), calendar


def qualified_loss(db, case, tick):
    # Prefer aligned Platform AC estimates. Use a qualified exact-scope case
    # observation when Platform only had peer/DC evidence. Never search other cases.
    if case.category != "equipment":
        return None, tick, None, None
    kind = db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0]
    runtime = observed(db, f"{case.id}:diagnostic") if kind != "mppt" else None
    for receipt in reversed(runtime.tools if runtime else ()):
        if receipt.status != "ok" or receipt.operation != "estimate_expected_output":
            continue
        rows = [
            row for row in receipt.evidence.get("minutes", ())
            if row["eligibility"] == "eligible" and row.get("has_minute_interval") and row["tick"] == tick
        ]
        if rows:
            row = rows[-1]
            return max(0, row["expected_kw"] - row["actual_kw"]), row["tick"], receipt.evidence_id, "AC"
    from .inverter_replay import inverter_case

    rules = ("loss", "unexpected_zero") if inverter_case(db, case) else ("loss",)
    eligible = [
        item for item in evidence_window(db, case.id, 30)
        if item.asset_id == case.asset_id and item.rule in rules and item.quality == "usable"
        and item.trusted_reference and item.tick == tick
        and {"expected_kw", "measured_kw"} <= item.metrics.keys()
    ]
    if not eligible:
        return None, tick, None, None
    item = eligible[0]
    dc = any(link.sample_id.endswith((":dc_power", ":mppt_current")) for link in item.samples)
    deficit = item.metrics["expected_kw"] - item.metrics["measured_kw"]
    return max(0, deficit), item.tick, item.id, "DC" if dc else "AC"


def scope_inverters(db, asset_id, fleet):
    ids = {row[0] for row in db.execute("""
        WITH RECURSIVE parents(id, parent_id) AS (
            SELECT id, parent_id FROM assets WHERE id = ?
            UNION ALL SELECT a.id, a.parent_id FROM assets a JOIN parents p ON a.id = p.parent_id
        ) SELECT id FROM parents
    """, (asset_id,))}
    return [rating for rating in fleet if rating.asset_id in ids or asset_id == rating.block_id]


def anchor_is_reconciled(frame, values, fleet):
    controller = values[CONTROLLER_ID]
    state = controller["state"]
    inverters = [values[rating.asset_id]["ac_power"] for rating in fleet]
    return (
        usable(state) and state.value == "Normal"
        and all(usable(values[rating.asset_id]["state"])
                and values[rating.asset_id]["state"].value in ("Operating", "Tripped", "Standby", "Normal", "Derating") for rating in fleet)
        and reconcile_meter_vs_inverters(frame.tick, values[METER_ID]["grid_export"], inverters,
                                         controller["export_limit"]).state == "consistent"
    )


def comparable_curtailment_start(db, previous, current, before, after, fleet):
    if not anchor_is_reconciled(previous, before, fleet):
        return False
    delivered = [after[rating.asset_id]["ac_power"] for rating in fleet]
    limit = after[CONTROLLER_ID]["export_limit"]
    if reconcile_meter_vs_inverters(current.tick, after[METER_ID]["grid_export"], delivered, limit).state != "consistent":
        return False
    site = site_for_replay(db)
    left, _ = references(site, previous, before[WEATHER_ID])
    right, _ = references(site, current, after[WEATHER_ID])
    for side in {rating.side for rating in fleet}:
        a, b = left.for_side(side), right.for_side(side)
        poa_a, poa_b = number(a) if a else None, number(b) if b else None
        if poa_a is None or poa_b is None or min(poa_a, poa_b) < 300 or abs(poa_a - poa_b) > 0.05 * poa_a:
            return False
    prior_kw = [number(before[rating.asset_id]["ac_power"]) for rating in fleet]
    current_kw = [number(row) for row in delivered]
    if min(sum(prior_kw), sum(current_kw)) <= 0:
        return False
    # Delivered AC only checks that relative contributions have not changed
    # materially at the transition. Absolute power comes from the normal minute.
    dispatch = sum(current_kw) / sum(prior_kw)
    # Express the tolerance on the scale of the normal minute. A small grid
    # cap must not turn a large change in contribution into sub-kW noise.
    return all(abs(b / dispatch - a) <= max(1, 0.05 * a)
               for a, b in zip(prior_kw, current_kw, strict=True))


def power_profile(path, db, clock, case, inspections, fleet):
    scoped = scope_inverters(db, case.asset_id, fleet)
    is_input = db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0] == "mppt"
    isolation_ids = {item.target_id for item in inspections if CATALOG[item.action].isolation}
    ids = [METER_ID, CONTROLLER_ID, WEATHER_ID, *(rating.asset_id for rating in fleet), *sorted(isolation_ids)]
    if is_input:
        ids.append(case.asset_id)
    frames = read_history(path, "run", ids, clock.run_id, None, clock.tick, 2).frames
    current = frame = frames[-1]
    latest = values = by_asset(current)
    state = latest[CONTROLLER_ID]["state"]
    reference = ()
    if usable(state) and state.value == "Curtailing":
        if len(frames) == 2:
            previous = frames[0]
            before = by_asset(previous)
            if (qualified_loss(db, case, previous.tick)[2]
                    and comparable_curtailment_start(db, previous, current, before, latest, fleet)):
                frame, values = previous, before
                reference = ("Pre-curtailment baseline uses the immediately preceding reconciled normal minute "
                             "with comparable trusted irradiance and stable relative inverter contributions.",)
        if frame is current:
            return [], {}, None, None, ("Delivered AC at the curtailed minute cannot establish pre-curtailment power.",), (
                "pre_curtailment_baseline",
            )
    loss, anchor_tick, loss_id, basis = qualified_loss(db, case, frame.tick)
    ac = {rating.asset_id: number(values[rating.asset_id]["ac_power"]) for rating in fleet}
    limit = number(latest[CONTROLLER_ID]["export_limit"])
    metered = number(values[METER_ID]["grid_export"])
    target_ac = [ac[rating.asset_id] for rating in scoped]
    strength = daylight(anchor_tick)
    missing = [name for name, unavailable in (
        ("qualified_daylight_reference", not strength),
        ("aligned_farm_inverter_ac", any(value is None for value in ac.values())),
        ("target_inverter_ac", not target_ac or None in target_ac),
        ("metered_export_kw", metered is None),
        ("controller_export_limit_kw", limit is None),
        ("reconciled_unconstrained_ac", not anchor_is_reconciled(frame, values, fleet)),
    ) if unavailable]
    if missing:
        return [], {}, loss_id, None, ("Aligned export boundary or target AC readings unavailable.",), tuple(missing)
    target = sum(target_ac)
    scope_ids = {rating.asset_id for rating in scoped}
    rating_kw = sum(rating.ac_kw for rating in scoped)
    dc_factor = 0.9 if basis == "DC" else 1.0
    # The monitoring boundary is trusted. The repeat daylight shape and DC
    # conversion are planning assumptions rather than simulated hidden inputs.
    profile = []
    for hour in range(24):
        scale = daylight(clock.tick + 60 * hour + 30) / strength
        other_export = sum(min(ac[rating.asset_id] * scale, rating.ac_kw)
                           for rating in fleet if rating.asset_id not in scope_ids)
        target_export = sum(min(ac[rating.asset_id] * scale, rating.ac_kw) for rating in scoped)
        available = max(0, (other_export + target_export) * COLLECTION_RATIO - STATION_LOAD_KW)
        inverter_limit = max(0, (other_export + rating_kw) * COLLECTION_RATIO - STATION_LOAD_KW)
        profile.append(Hour(
            available_kw=available, recoverable_kw=None if loss is None else loss * dc_factor * scale * COLLECTION_RATIO,
            inverter_kw=inverter_limit, export_kw=limit, curtailment_kw=limit,
            target_export_contribution_kw=target_export * COLLECTION_RATIO if len(scoped) == 1 else None,
        ))
    total_ac = sum(ac.values())
    fractions = {case.asset_id: target / total_ac if total_ac else 0}
    if is_input:
        input_readings = values[case.asset_id]
        voltage, current = (number(input_readings[channel]) for channel in ("mppt_voltage", "mppt_current"))
        if voltage is not None and current is not None and total_ac:
            fractions[case.asset_id] = voltage * current / 1000 * 0.9 / total_ac
        else:
            fractions.pop(case.asset_id, None)
    for asset_id in isolation_ids:
        channel = values.get(asset_id, {}).get("dc_power")
        kw = number(channel) if channel else None
        if kw is not None and total_ac:
            fractions[asset_id] = min(1, kw * 0.9 / total_ac)
    assumptions = (
        *reference,
        f"Anchor {frame.farm_time.isoformat()}: metered {metered:.2f} kW, controller cap {limit:.2f} kW, "
        f"target inverter boundary {target:.2f}/{rating_kw:.2f} kW.",
        f"Qualified {basis or 'missing'} loss anchor: {loss if loss is not None else 'unknown'} kW. "
        "Projected incremental DC gain uses a simulated 0.90 DC-to-AC factor.",
    )
    return profile, fractions, loss_id, frame.tick, assumptions, ()


def measured_branch_share(path, db, clock, case, target, anchor_tick, fleet):
    """Qualify the latest paired clamp against public aggregate readings."""
    from .replay_measurements import mppt_strings
    from .string_fault_replay import circuit_for

    row = db.execute("""
        SELECT record FROM inspection_jobs WHERE case_id = ? AND run_id = ?
          AND json_extract(record, '$.status') = 'completed'
          AND json_extract(record, '$.quote.inspection_type') = 'string_current_clamp'
          AND json_extract(record, '$.target_id') = ?
        ORDER BY rowid DESC LIMIT 1
    """, (case.id, case.run_id, case.asset_id)).fetchone()
    clamp = InspectionJob.model_validate_json(row["record"]) if row else None
    if not clamp or not clamp.evidence or clamp.evidence.quality != "usable":
        return None
    circuit = circuit_for(db, target)
    readings = clamp.evidence.readings
    branches = {asset_id for asset_id, _ in mppt_strings(db, case.asset_id)}
    if (len(readings) != 2 or {reading.asset_id for reading in readings} != branches or circuit not in branches
            or any(reading.quality != "usable" or reading.channel != "Clamped string current" or reading.unit != "A"
                   or not isinstance(reading.value, (int, float)) or reading.value < 0 for reading in readings)):
        return None

    duration = (clock.farm_time - clamp.evidence.captured_at_farm) / timedelta(minutes=1)
    if duration < 0 or not duration.is_integer():
        return None
    clamp_tick = clock.tick - int(duration)
    if not clamp_tick <= anchor_tick or solar_date(clamp_tick) != solar_date(anchor_tick):
        return None
    inverter, = scope_inverters(db, case.asset_id, fleet)
    assets = [case.asset_id, inverter.asset_id, WEATHER_ID, CONTROLLER_ID]
    site = site_for_replay(db)
    aligned = []
    for tick in (clamp_tick, anchor_tick):
        frames = read_history(path, "run", assets, clock.run_id, tick, tick, 1).frames
        if not frames:
            return None
        frame, = frames
        values = by_asset(frame)
        state = values[inverter.asset_id]["state"]
        mode = values[CONTROLLER_ID]["state"]
        if not usable(state) or state.value != "Operating" or not usable(mode) or mode.value != "Normal":
            return None
        refs, _ = references(site, frame, values[WEATHER_ID])
        poa = refs.for_side(inverter.side)
        current, voltage = (number(values[case.asset_id][key]) for key in ("mppt_current", "mppt_voltage"))
        dc = number(values[inverter.asset_id]["dc_power"])
        irr = number(poa) if poa else None
        if None in (current, voltage, dc, irr) or dc <= 0 or current <= 0 or irr < 350:
            return None
        aligned.append((current, voltage, irr, current * voltage / dc))
    sample, anchor = aligned
    total = sum(reading.value for reading in readings)
    if (total <= 0 or not isclose(total, sample[0], rel_tol=.05, abs_tol=.2)
            or not isclose(sample[1], anchor[1], rel_tol=.05)
            or abs(sample[2] - anchor[2]) > 150 or not isclose(sample[3], anchor[3], rel_tol=.10)):
        return None
    return next(reading.value for reading in readings if reading.asset_id == circuit) / total


def cleaning_profile(db, clock, contract, profile, anchor_tick):
    from .cleaning_replay import ac_basis, committed_readings, observation, public_boundary, trusted_poa
    from .replay_measurements import replay_model

    if anchor_tick is None or not profile:
        return []
    model = replay_model(db, site_for_replay(db))
    frame = committed_readings(db, model, clock.run_id, anchor_tick)
    boundary = public_boundary(db, model, contract.draft.asset_id)
    measurement, units, _ = boundary
    poa = trusted_poa(frame, units[0].side)
    source = next(source for source in contract.sources if source.kind == "follow_up")
    sample, _ = observation(frame, source, boundary)
    if sample.regime != "normal" or sample.clipped or sample.measured is None or sample.expected is None:
        return []
    measured = ac_basis(frame, units, poa)
    if any(actual is None or expected is None for _, actual, expected, _ in measured):
        return []
    if measurement == "ac_pi":
        losses = {unit.asset_id: max(0, expected * contract.pi_ref - actual) for unit, actual, expected, _ in measured}
    else:
        losses = {units[0].asset_id: 0.90 * max(0, sample.expected * contract.pi_ref - sample.measured)}
    scale_at_anchor = daylight(anchor_tick)
    result = []
    for hour, row in enumerate(profile):
        scale = daylight(clock.tick + 60 * hour + 30) / scale_at_anchor
        inverter_recovery = tuple(InverterRecovery(
            baseline_kw=actual * scale * COLLECTION_RATIO, cap_kw=unit.ac_kw * COLLECTION_RATIO,
            loss_kw=losses[unit.asset_id] * scale * COLLECTION_RATIO,
        ) for unit, actual, _, _ in measured)
        result.append(row.model_copy(update={
            "inverter_recovery": inverter_recovery, "recoverable_kw": sum(item.loss_kw for item in inverter_recovery),
        }))
    return result


def estimate(path, db, clock, case, estimate_id, page, policy, limits, now, contextual_ids, authorized_repeat=None):
    inspections, _, _ = catalog_page(db, clock, case, page, authorized_repeat)
    fleet = inverter_ratings(db)
    profile, fractions, loss_id, anchor_tick, assumptions, missing_boundary = power_profile(path, db, clock, case, inspections, fleet)
    physical_case, physical_workspace, incurred = physical_balances(db, clock, case)
    forecast = policy.forecast
    if forecast and not forecast.issued_at <= clock.farm_time < forecast.valid_through:
        forecast = None
    rain = tuple(Rain(hour=(item.at_farm - clock.farm_time).total_seconds() / 3600,
                      cleaning_fraction=item.partial_cleaning)
                 for item in (forecast.rain if forecast else ()) if item.at_farm >= clock.farm_time)
    if forecast is None:
        rain = (Rain(hour=48, cleaning_fraction=(0, 0, 0.45)),)
    options = [
        PlanningOption(id=name, label=label, kind=name)
        for name, label in (("wait", "Wait"), ("request_evidence", "Request more evidence"), ("escalate", "Escalate"))
    ]
    verifications = records(db, case.id)
    latest = verifications[-1] if verifications else None
    if latest and latest.verdict and latest.interpretation:
        options.append(PlanningOption(
            id="close", label="Request case closure", kind="close",
            closure_evidence_ids=tuple(dict.fromkeys((latest.verdict.id, *latest.interpretation.evidence_ids))),
        ))
    actions = []
    action_profiles = {}
    for item in inspections:
        quote = CATALOG[item.action]
        offline = fractions.get(item.target_id)
        actions.append(Action(
            id=item.id, kind="inspection", delay_hours=item.resource_delay_minutes / 60, benefit_hours=0,
            work_hours=quote.farm_minutes / 60,
            downtime_hours=quote.farm_minutes / 60 if quote.isolation else 0,
            offline_fraction=offline or 0, intervention_usd=quote.cost_usd, setup_usd=0, travel_usd=0,
            missing_inputs=(*missing_boundary, *(("target_isolation_power_kw",) if offline is None else ()))
            if quote.isolation else (),
        ))
    options.extend(inspections)
    kind = db.execute("SELECT kind FROM assets WHERE id = ?", (case.asset_id,)).fetchone()[0]
    delay = next_start_tick(db, clock, "crew") - clock.tick
    block = next((rating.block_id for rating in scope_inverters(db, case.asset_id, fleet)), None)
    contract = latest.contract if latest and latest.state == "registered" else None
    contract_target = contract.draft.asset_id if contract else None
    contract_kind = db.execute("SELECT kind FROM assets WHERE id = ?", (contract_target,)).fetchone()[0] if contract else None
    for action, (unit, duration, quote) in SERVICE_QUOTES.items():
        electrical = action in ELECTRICAL_UNITS
        inverter_service = action in INVERTER_UNITS
        sensor = action == SENSOR_RECALIBRATE
        if case.category != 'equipment' and not sensor and not (case.category == 'telemetry' and inverter_service):
            continue
        repair = contract.draft.service_target if contract else None
        if sensor or electrical or inverter_service and repair:
            if not repair or repair.action != action:
                continue
            target = repair.target_id
        elif action in CLEANING_UNITS and contract_kind == unit:
            target = contract_target
        elif unit == kind:
            target = case.asset_id
        elif action == "cleaning_block" and block:
            target = block
        else:
            continue
        cleaning = action in CLEANING_UNITS
        validated_contract = None
        contract_problem = None
        if sensor or electrical or inverter_service and repair or cleaning and contract_target == target:
            try:
                validated_contract = restoration_contract(db, clock, case, contract.id, target, action)
            except InspectionRefusal as error:
                contract_problem = str(error)
        if (sensor or electrical or inverter_service and repair) and not validated_contract:
            continue
        scoped_profile = (
            profile if electrical or inverter_service else cleaning_profile(db, clock, validated_contract, profile, anchor_tick)
        ) if validated_contract else []
        share = measured_branch_share(path, db, clock, case, target, anchor_tick, fleet) if (
            electrical and validated_contract and anchor_tick is not None and case.asset_id in fractions
        ) else None
        offline = (fractions[case.asset_id] * share if share is not None else 0) if electrical else fractions.get(target, 0)
        lifetime, decay = (CLEANING_HOURS, 0) if cleaning else SERVICE_BENEFITS.get(action, (SERVICE_HOURS, 0.75))
        if inverter_service and validated_contract and loss_id is None:
            scoped_profile = []
        for postponed in (False, True):
            wait = 24 * 60 if postponed else 0
            executable = bool(validated_contract and not postponed)
            reason = contract_problem or "Planning only. Service capability is unavailable."
            if executable:
                reason = None
                if clock.state != "running" or clock.tick + delay + duration > END_TICK:
                    reason = "Outside the current replay's field-work window."
                elif delay + duration > RESTORATION_AUTHORIZATION_MINUTES:
                    reason = "The slot cannot finish within restoration authorization."
                elif len(reservations(db, clock, "crew")) >= MAX_RESOURCE_RESERVATIONS:
                    reason = "The shared crew queue is full."
                elif quote > min(physical_case, physical_workspace):
                    reason = "Insufficient original simulated physical allowance."
                elif not scoped_profile and cleaning:
                    reason = "The committed export and footprint evidence cannot support a cleaning estimate."
            item = PlanningOption(
                id=f"{action}:{target}{':delay24h' if postponed else ''}",
                label=action.replace("_", " ").capitalize() + (" after 24h" if postponed else ""),
                kind="restoration", action=action, target_id=target,
                quote_version=1, quote_usd=quote, duration_minutes=duration, resource_delay_minutes=max(delay, wait),
                benefit_hours=lifetime, implemented=executable, unavailable_reason=reason,
                recovery_contract_id=contract.id if executable else None,
                evidence_condition=(
                    "Isolation loss is unavailable without a comparable paired clamp reading."
                    if electrical and share is None else
                    "The latch can clear temporarily. The underlying deficit and recurring trip remain possible."
                    if action == RESET else
                    f'{CATALOG[action].observes} {CATALOG[action].limitations}' if sensor else
                    CATALOG[action].observes if inverter_service else None
                ),
            )
            options.append(item)
            if validated_contract:
                action_profiles[item.id] = scoped_profile
            actions.append(Action(
                id=item.id, kind="cleaning" if cleaning else "service",
                delay_hours=item.resource_delay_minutes / 60, benefit_hours=lifetime,
                work_hours=duration / 60,
                downtime_hours=duration / 60 if (lifetime or inverter_service) and not cleaning else 0,
                offline_fraction=offline, intervention_usd=quote,
                offline_inverter=kind == "inverter" and not cleaning,
                setup_usd=0, travel_usd=0, decay_to=decay,
                effect=(0, *EFFECT_SENSITIVITY[1:]),
                missing_inputs=(
                    *(("target_isolation_power_kw",) if electrical and share is None else ()),
                    *((
                        *missing_boundary,
                        *(("qualified_loss_for_exact_target",) if target != case.asset_id else ()),
                        *(("qualified_loss_at_committed_tick",) if loss_id is None else ()),
                        *(("inverter_level_loss_allocation",) if kind == "block" else ()),
                    ) if (lifetime or inverter_service) and
                          (not validated_contract or ((electrical or inverter_service) and not scoped_profile)) else ()),
                ),
            ))
    comparison = compare(profile=profile, actions=actions, horizon_hours=SERVICE_HOURS,
                         price_usd_per_kwh=EXPORT_VALUE_USD, incurred_usd=incurred, rain=rain, action_profiles=action_profiles)
    return DecisionEstimate(
        id=estimate_id, issued_at_farm=clock.farm_time, case_revision=case.revision, comparison=comparison,
        options=tuple(options), evidence_ids=tuple(dict.fromkeys((*contextual_ids, *((loss_id,) if loss_id else ())))),
        forecast=forecast, export_value_usd_per_kwh=EXPORT_VALUE_USD, repeating_profile=tuple(profile),
        action_profiles={key: tuple(hours) for key, hours in action_profiles.items()},
        action_inputs=tuple(actions), modeled_rain=rain, assumptions=(*assumptions,
            "Illustrative USD 0.10/kWh. Quotes are all-in; no extra travel/setup charge is assumed. "
            "Only simulated physical charges are sunk here.",
            "Daily daylight/operation repeats on the common 90-day planning timeline. "
            "Cleaning re-soils to zero over 30 days. Reset has no sustained recovery credit. Cooling service decays to 75% "
            "over 45 days, and component service to 75% over 90 days.",
            "Sensitivity spans no recovery, the anchored shortfall, and 1.25× the shortfall, subject to export caps. "
            "Inspection buys information with no production benefit credited.",
            "Forecast rain is bounded to the published horizon. The longer benefit model is extrapolation."
            if forecast else "Public forecast unavailable. At 48h the downside sensitivity allows 45% partial rain cleaning; "
            "central case assumes no rain. All future conditions are extrapolated.",
        ),
        remaining_simulated_case_usd=physical_case, remaining_simulated_workspace_usd=physical_workspace,
        original_simulated_case_cap_usd=case.physical_cap_usd, original_simulated_replay_cap_usd=replay_physical_cap(db),
        remaining_ai=balances(db, WORKSPACE_ID, case.budget_id, limits, now),
    )
