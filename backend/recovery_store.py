"""SQLite records for recovery. Call writers inside the replay transaction."""

from datetime import UTC, datetime, timedelta

from pydantic import TypeAdapter

from .case_contracts import CaseEvidence, CaseHold, CaseTask, TaskOutcome, WeatherEpisode
from .case_store import case_summary, publish_case_event
from .contracts import RecoveryEventPayload
from .recovery_checks import resolve_window_evidence, returned_electrical_job
from .recovery_contracts import (
    ClosureGate, RecoveryCheck, RecoveryContract, RecoveryInterpretation, RecoveryObservation, RecoveryPreEffect,
    RecoveryRecord, RecoveryServiceReceipt, RecoverySource, RecoveryVerdict, SampleEligibility,
)
from .recovery_numerics import (
    BUILTIN_CHECKS, CONSISTENCY_CHECKS, assess_qualified_window, freeze_contract, source_roles, strictly_greater,
)
from .seed import FARM_ID, WORKSPACE_ID

RECOVERY_SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_sources (
    run_id TEXT NOT NULL, id TEXT NOT NULL, record TEXT NOT NULL,
    PRIMARY KEY (run_id, id)
);
CREATE TABLE IF NOT EXISTS recovery_samples (
    run_id TEXT NOT NULL, id TEXT NOT NULL, source_id TEXT NOT NULL, record TEXT NOT NULL,
    PRIMARY KEY (run_id, id),
    FOREIGN KEY (run_id, source_id) REFERENCES recovery_sources(run_id, id)
);
CREATE INDEX IF NOT EXISTS recovery_samples_source ON recovery_samples(run_id, source_id);
CREATE TABLE IF NOT EXISTS recovery_contracts (
    id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES operational_cases(id),
    version INTEGER NOT NULL, contract TEXT NOT NULL,
    UNIQUE (case_id, version)
);
CREATE TABLE IF NOT EXISTS recovery_windows (
    contract_id TEXT PRIMARY KEY REFERENCES recovery_contracts(id),
    started_at TEXT NOT NULL, expires_at TEXT NOT NULL,
    service_id TEXT UNIQUE, service TEXT, post_evidence TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recovery_post_samples (
    contract_id TEXT NOT NULL REFERENCES recovery_contracts(id),
    run_id TEXT NOT NULL, sample_id TEXT NOT NULL,
    PRIMARY KEY (contract_id, sample_id),
    FOREIGN KEY (run_id, sample_id) REFERENCES recovery_samples(run_id, id)
);
CREATE TABLE IF NOT EXISTS recovery_pre_effect (
    contract_id TEXT PRIMARY KEY REFERENCES recovery_windows(contract_id), record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recovery_checks (
    contract_id TEXT NOT NULL REFERENCES recovery_contracts(id), id TEXT NOT NULL, record TEXT NOT NULL,
    PRIMARY KEY (contract_id, id)
);
CREATE TABLE IF NOT EXISTS recovery_verdicts (
    contract_id TEXT PRIMARY KEY REFERENCES recovery_contracts(id), record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recovery_interpretations (
    contract_id TEXT PRIMARY KEY REFERENCES recovery_verdicts(contract_id), record TEXT NOT NULL
);
"""

INTERPRETATION = "recovery_interpretation"
INTERPRETATION_KIND = INTERPRETATION + ":*"
SAMPLE_EVIDENCE = TypeAdapter(tuple[SampleEligibility, ...])
COUNTEREVIDENCE_RULES = {
    "loss", "unexpected_zero", "alarm", "weather_residual", "reference_disagreement",
    "reference_inconclusive", "stale", "missing", "meter_discrepancy",
}


class RecoveryConflict(ValueError):
    pass


def in_scope(db, ancestor, asset):
    if ancestor == asset:
        return db.execute("SELECT 1 FROM assets WHERE id = ?", (asset,)).fetchone() is not None
    return db.execute("""
        WITH RECURSIVE path(id, parent_id) AS (
            SELECT id, parent_id FROM assets WHERE id = ?
            UNION ALL SELECT a.id, a.parent_id FROM assets a JOIN path p ON a.id = p.parent_id
        )
        SELECT 1 FROM path WHERE id = ?
    """, (asset, ancestor)).fetchone() is not None


def require_case(db, clock, run_id, case_id):
    if run_id != clock.run_id:
        raise RecoveryConflict("The recovery input belongs to a different replay.")
    row = db.execute(
        "SELECT * FROM operational_cases WHERE id = ? AND run_id = ? AND workspace_id = ?",
        (case_id, run_id, WORKSPACE_ID),
    ).fetchone()
    if row is None:
        raise RecoveryConflict("Case is outside the current recovery context.")
    return case_summary(row)


def read_model(model, record):
    return model.model_validate_json(record) if record is not None else None


def records(db, case_id, *, include_post=True):
    rows = db.execute("""
        SELECT c.contract, w.started_at, w.expires_at, w.service,
            CASE WHEN ? THEN w.post_evidence END AS post_evidence, v.record AS verdict,
            i.record AS interpretation, p.record AS pre_effect, max(c.version) OVER () AS latest_version, c.version
        FROM recovery_contracts c
        LEFT JOIN recovery_windows w ON w.contract_id = c.id
        LEFT JOIN recovery_verdicts v ON v.contract_id = c.id
        LEFT JOIN recovery_interpretations i ON i.contract_id = c.id
        LEFT JOIN recovery_pre_effect p ON p.contract_id = c.id
        WHERE c.case_id = ? ORDER BY c.version
    """, (include_post, case_id))
    result = []
    for row in rows:
        verdict = read_model(RecoveryVerdict, row["verdict"])
        state = "registered"
        if verdict:
            state = verdict.trigger
        elif row["started_at"]:
            state = "waiting"
        elif row["latest_version"] != row["version"]:
            state = "superseded"
        result.append(RecoveryRecord(
            contract=read_model(RecoveryContract, row["contract"]), state=state,
            window_start=datetime.fromisoformat(row["started_at"]) if row["started_at"] else None,
            expires_at=datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None,
            service=read_model(RecoveryServiceReceipt, row["service"]), verdict=verdict,
            pre_effect=read_model(RecoveryPreEffect, row["pre_effect"]),
            post_evidence=SAMPLE_EVIDENCE.validate_json(row["post_evidence"]) if row["post_evidence"] and not verdict else (),
            interpretation=read_model(RecoveryInterpretation, row["interpretation"]),
        ))
    return result


def get_contract(db, clock, run_id, contract_id, *, include_post=True):
    row = db.execute("SELECT case_id FROM recovery_contracts WHERE id = ?", (contract_id,)).fetchone()
    if row is None:
        raise RecoveryConflict("Unknown verification contract.")
    case = require_case(db, clock, run_id, row["case_id"])
    versions = records(db, case.id, include_post=include_post)
    return case, next(item for item in versions if item.contract.id == contract_id), versions[-1]


def source_by_id(db, run_id, source_id):
    row = db.execute("SELECT record FROM recovery_sources WHERE run_id = ? AND id = ?", (run_id, source_id)).fetchone()
    return read_model(RecoverySource, row["record"]) if row else None


def validate_measurement(db, case, draft, sources):
    from .sensor_observations import SENSOR_MEASUREMENT

    kind = db.execute("SELECT kind FROM assets WHERE id = ?", (draft.asset_id,)).fetchone()[0]
    if draft.measurement == "weather_consistency":
        allowed = case.category == "weather" and draft.asset_id == case.asset_id
    elif draft.measurement in ("reference_consistency", SENSOR_MEASUREMENT):
        allowed = case.category == "reference" and draft.asset_id == case.asset_id
    elif draft.measurement == "ac_pi":
        allowed = case.category == "equipment" and kind in ("inverter", "block")
    else:
        allowed = case.category == "equipment" and kind in ("inverter", "mppt", "string")
    if not allowed:
        raise RecoveryConflict("Measurement does not match the case category or electrical boundary.")
    for source in sources:
        if source.kind == "unaffected_peer":
            peer_kind = db.execute("SELECT kind FROM assets WHERE id = ?", (source.asset_id,)).fetchone()[0]
            if peer_kind != kind or in_scope(db, case.asset_id, source.asset_id):
                raise RecoveryConflict("The calibrated peer must be an equivalent asset outside the affected case.")
        if draft.measurement == "reference_consistency" and source.poa_reference_id == draft.asset_id:
            raise RecoveryConflict("Reference consistency requires a separate trusted reference.")


def observed_episode_start(db, clock, case):
    onset = clock.farm_time - timedelta(minutes=clock.tick - case.onset_tick)
    rows = db.execute("""
        SELECT e.record FROM case_evidence e JOIN replay_ticks t ON t.tick = e.tick AND t.run_id = ?
        WHERE e.case_id = ? AND e.tick = ?
    """, (case.run_id, case.id, case.onset_tick))
    if not any(read_model(CaseEvidence, row["record"]).farm_time == onset for row in rows):
        raise RecoveryConflict("The case has no committed observable episode onset.")
    return onset


def validate_episode_windows(clock, case, draft, onset):
    if draft.baseline_source_ids:
        if draft.baseline_from < onset:
            raise RecoveryConflict("The faulted baseline starts before the current observed episode onset.")
        observed_through = clock.farm_time - timedelta(minutes=clock.tick - case.last_tick)
        if draft.baseline_until > observed_through:
            raise RecoveryConflict("The faulted baseline extends beyond the current case's observed evidence.")
    if draft.reference_source_ids and draft.reference_kind == "healthy_history" and draft.reference_until >= onset:
        raise RecoveryConflict("Healthy history must precede the current observed episode onset.")


def register(db, clock, case, draft, criteria, *, registration_task_id=None, weather_model=None):
    from .sensor_observations import SENSOR_MEASUREMENT, contract_criteria

    sensor = draft.measurement == SENSOR_MEASUREMENT
    if sensor:
        criteria = contract_criteria(criteria)
    if draft.weather_scope:
        from .weather_replay import CALIBRATION, CRITERIA

        episode = weather_episode(db, case)
        if (weather_model is None or registration_task_id or draft.calibration != CALIBRATION or criteria != CRITERIA
                or not episode or draft.weather_scope != tuple(episode.affected_blocks)):
            raise RecoveryConflict("The replay freezes its own weather scope and follow-up criteria.")
    if case.stage in ("awaiting_work", "work_in_progress", "resolved", "closed_unresolved"):
        raise RecoveryConflict("Register the contract before restorative work on an open case.")
    versions = records(db, case.id)
    latest = versions[-1] if versions else None
    if latest and latest.contract.episode_onset_at and latest.contract.draft == draft and latest.contract.criteria == criteria:
        return latest
    if draft.supersedes_id != (latest.contract.id if latest else None):
        raise RecoveryConflict("A criteria revision must name the current contract.")
    if latest and latest.state == "waiting":
        raise RecoveryConflict("An active observation window retains its preregistered criteria.")
    registering_task = task_record(db, registration_task_id) if registration_task_id else None
    after_inspection = registering_task and registering_task.kind == "inspection_synthesis"
    prior_return = case.milestones.returned_to_service_at
    if prior_return and after_inspection and draft.service_target:
        prior_return = db.execute("""
            SELECT 1 FROM inspection_jobs WHERE case_id = ?
              AND json_extract(record, '$.recovery_contract_id') IS NOT NULL
              AND json_extract(record, '$.returned_at_farm') IS NOT NULL LIMIT 1
        """, (case.id,)).fetchone()
    if not latest and (prior_return or (case.milestones.attended_at and not after_inspection)):
        raise RecoveryConflict("The visit already started before this proposal.")
    if not in_scope(db, case.asset_id, draft.asset_id):
        raise RecoveryConflict("Verification footprint is outside the affected case.")
    inverter = False
    if sensor:
        from .sensor_recovery import validate_draft

        if not after_inspection or not validate_draft(db, clock, case, draft, criteria, registration_task_id):
            raise RecoveryConflict("Use the exact independent reference draft from this case's completed sensor check.")
    elif draft.service_target:
        from .inverter_protocol import INVERTER_UNITS
        from .recovery_checks import REPAIR_CALIBRATIONS, REPAIR_PROTOCOLS

        service = draft.service_target
        inverter = service.action in INVERTER_UNITS
        if (service.action not in REPAIR_CALIBRATIONS or not after_inspection
                or draft.calibration != REPAIR_CALIBRATIONS[service.action] or draft.measurement != "dc_pi"
                or draft.asset_id != case.asset_id or not in_scope(db, draft.asset_id, service.target_id)
                or inverter and service.target_id != case.asset_id
                or draft.required_checks != (REPAIR_PROTOCOLS[service.action].check,)):
            raise RecoveryConflict("Register the exact repair at the affected electrical boundary through a validated inspection.")
    if draft.measurement == "dc_pi" and not draft.required_checks:
        raise RecoveryConflict("Preregister a required electrical component check for a DC contract.")
    onset = observed_episode_start(db, clock, case)
    validate_episode_windows(clock, case, draft, onset)
    committed_ticks = {row[0] for row in db.execute(
        "SELECT tick FROM replay_ticks WHERE run_id = ? AND tick BETWEEN ? AND ?",
        (case.run_id, case.onset_tick, case.last_tick),
    )} if draft.baseline_source_ids else set()
    sources, samples = [], []
    active_model = None
    if draft.service_target and inverter:
        from .inverter_replay import frame_for_source, observation
        from .replay import site_for_replay
        from .replay_measurements import replay_model
        from .solar_day import SUNRISE, SUNSET

        active_model = replay_model(db, site_for_replay(db))
    for source_id, (phase, _) in source_roles(draft).items():
        source = source_by_id(db, clock.run_id, source_id)
        if source is None:
            raise RecoveryConflict("Source does not belong to this replay or is unavailable.")
        sources.append(source)
        if phase in ("baseline", "reference"):
            lower, upper = (draft.reference_from, draft.reference_until) if phase == "reference" else (
                draft.baseline_from, draft.baseline_until,
            )
            for row in db.execute("SELECT record FROM recovery_samples WHERE run_id = ? AND source_id = ?",
                                  (clock.run_id, source_id)):
                sample = read_model(RecoveryObservation, row["record"])
                if lower <= sample.farm_time <= upper:
                    minutes = (sample.farm_time - onset) / timedelta(minutes=1)
                    if phase == "baseline" and (not minutes.is_integer() or case.onset_tick + int(minutes) not in committed_ticks):
                        raise RecoveryConflict("Faulted samples must correspond to committed minutes of this case episode.")
                    if active_model:
                        if phase == "reference":
                            minute = sample.id.removeprefix(f"{source.id}:")
                            tick = int(minute) if minute.isascii() and minute.isdigit() and len(minute) <= 4 else None
                            if tick is not None and not SUNRISE <= tick <= SUNSET:
                                tick = None
                        else:
                            tick = case.onset_tick + int(minutes)
                        if tick is None or observation(frame_for_source(db, active_model, source, tick), source) != sample:
                            raise RecoveryConflict("The inverter baseline and reference require their exact committed observations.")
                    if draft.weather_scope:
                        from .weather_replay import committed_frame, observation as weather_observation

                        frame = committed_frame(db, weather_model, case.run_id, case.onset_tick + int(minutes)) if minutes.is_integer() else None
                        if not frame or weather_observation(frame, source, draft.weather_scope) != sample:
                            raise RecoveryConflict("The weather reference must match its exact committed observations.")
                    samples.append(sample)
    validate_measurement(db, case, draft, sources)
    try:
        contract = freeze_contract(
            case.id, clock.run_id, len(versions) + 1, clock.farm_time, draft, sources, samples, criteria,
            registration_task_id=registration_task_id, episode_onset_at=onset,
        )
    except ValueError as error:
        raise RecoveryConflict(str(error)) from error
    db.execute(
        "INSERT INTO recovery_contracts VALUES (?, ?, ?, ?)",
        (contract.id, case.id, contract.version, contract.model_dump_json()),
    )
    recovery_event(db, clock, case, contract.id, "case.verification_registered")
    return RecoveryRecord(contract=contract, state="registered")


def begin_non_fault(db, clock, run_id, contract_id):
    case, record, latest = get_contract(db, clock, run_id, contract_id)
    if record == latest and record.window_start and record.contract.draft.measurement == "weather_consistency":
        return record
    if (record != latest or record.state != "registered" or case.stage != "decision_ready"
            or record.contract.draft.measurement != "weather_consistency"):
        raise RecoveryConflict("A non-fault window requires the current registered weather contract and assessment.")
    return start_window(db, clock, case, record.contract, clock.farm_time)


def start_window(db, clock, case, contract, start, service=None, *, pre_effect=None):
    if contract.episode_onset_at is None:
        raise RecoveryConflict("Register a revised contract with committed episode evidence before starting a new window.")
    if db.execute("""
        SELECT 1 FROM case_tasks WHERE case_id = ? AND
            ((kind GLOB ? AND state IN ('ready', 'running')) OR (kind = 'diagnostic' AND state = 'running'))
    """, (case.id, INTERPRETATION_KIND)).fetchone():
        raise RecoveryConflict("The earlier Platform task must settle before the next window starts.")
    now = datetime.now(UTC)
    for row in db.execute("""
        SELECT id FROM case_tasks WHERE case_id = ? AND (kind = 'decision' OR kind GLOB 'decision:*')
            AND state IN ('ready', 'waiting')
    """, (case.id,)).fetchall():
        update_task(db, row["id"], "cancelled", TaskOutcome(
            status="cancelled", code="superseded", detail="A new verification window has started.", recorded_at=now,
        ))
    deadline = start + timedelta(minutes=contract.criteria.expiry_minutes)
    db.execute(
        "INSERT INTO recovery_windows VALUES (?, ?, ?, ?, ?, '[]')",
        (contract.id, start.isoformat(), deadline.isoformat(), service.id if service else None,
         service.model_dump_json() if service else None),
    )
    if pre_effect is not None:
        save_pre_effect(db, contract.id, pre_effect)
    milestones = case.milestones.model_copy(update={
        "attended_at": service.attended_at if service else None,
        "work_completed_at": service.work_completed_at if service else None,
        "returned_to_service_at": service.returned_to_service_at if service else None,
        "verified_outcome_at": None,
    })
    case = update_case(db, case, "awaiting_verification", milestones)
    create_task(db, clock, case, contract, "verification_wait", "waiting", brief="Wait for committed farm-time verification evidence.",
                wait_condition=f"Eligible observations and required checks, or expiry at {deadline.isoformat()}.", deadline=deadline)
    recovery_event(db, clock, case, contract.id, "case.verification_started")
    return RecoveryRecord(contract=contract, state="waiting", window_start=start, expires_at=deadline,
                          service=service, pre_effect=pre_effect)


def save_pre_effect(db, contract_id, evidence):
    db.execute("INSERT INTO recovery_pre_effect VALUES (?, ?)", (contract_id, evidence.model_dump_json()))


def update_case(db, case, stage, milestones):
    updated = case.model_copy(update={"stage": stage, "revision": case.revision + 1, "milestones": milestones})
    db.execute("UPDATE operational_cases SET stage = ?, record = ? WHERE id = ?", (stage, updated.model_dump_json(), case.id))
    return updated


def task_id(contract_id, kind):
    return f"{contract_id}:{kind}"


def create_task(db, clock, case, contract, kind, state, *, brief, wait_condition=None, parent=None, dependency=None, deadline=None):
    task = CaseTask(
        id=task_id(contract.id, kind), case_id=case.id, run_id=case.run_id, replay_version=clock.version,
        recipient="farm_manager" if kind == "decision" else "platform_engineer",
        kind=kind, state=state, causation_id=parent or contract.id, parent_id=parent,
        dependency_ids=[dependency] if dependency else [], deadline=deadline, result_contract={
            "verification_wait": "recovery-verdict-v1", INTERPRETATION: "recovery-interpretation-v1",
            "decision": "manager-decision-v1",
        }[kind], brief=brief, wait_condition=wait_condition, created_at=datetime.now(UTC),
    )
    # The prior queue's unique case/kind key scopes original tasks. Versioned
    # verification tasks use per-contract keys while exposing typed kinds.
    db.execute("INSERT INTO case_tasks VALUES (?, ?, ?, ?, ?)",
               (task.id, case.id, f"{kind}:{contract.id}", state, task.model_dump_json()))
    return task


def record_return(db, clock, run_id, contract_id, service, *, pre_effect=None):
    from .sensor_observations import SENSOR_MEASUREMENT
    from .sensor_recovery import returned_sensor_job

    case, record, latest = get_contract(db, clock, run_id, contract_id)
    if record.service == service:
        if pre_effect is not None and record.pre_effect != pre_effect:
            raise RecoveryConflict("The pre-effect evidence is already frozen.")
        return record
    if (record != latest or record.state != "registered" or case.stage in ("resolved", "closed_unresolved")
            or record.contract.draft.measurement == "weather_consistency"):
        raise RecoveryConflict("Return to service needs the current unused restorative contract.")
    if (not record.contract.registered_at <= service.attended_at
            or service.returned_to_service_at > clock.farm_time):
        raise RecoveryConflict("Service must start after registration and return by the committed farm minute.")
    sensor = record.contract.draft.measurement == SENSOR_MEASUREMENT
    if not sensor and not in_scope(db, FARM_ID, service.asset_id):
        raise RecoveryConflict("Service receipt footprint is outside the farm.")
    if record.contract.draft.service_target:
        returned_job = returned_sensor_job if sensor else returned_electrical_job
        if not returned_job(db, record.contract, service):
            raise RecoveryConflict("Return must match the exact completed service and preregistered contract.")
    if db.execute("SELECT 1 FROM recovery_windows WHERE service_id = ?", (service.id,)).fetchone():
        raise RecoveryConflict("This service receipt already belongs to another contract.")
    activated = start_window(db, clock, case, record.contract, service.returned_to_service_at, service,
                             pre_effect=pre_effect)
    if activated.expires_at <= clock.farm_time:
        evaluate(db, clock, case_summary(db.execute(
            "SELECT * FROM operational_cases WHERE id = ?", (case.id,),
        ).fetchone()), activated, expires=True)
        return records(db, case.id)[-1]
    return activated


def authorize_restoration(db, clock, run_id, contract_id, asset_id, *, action=None, committed=False):
    case, record, latest = get_contract(db, clock, run_id, contract_id)
    contract = record.contract
    target = contract.draft.service_target
    exact_target = ((target.action, target.target_id) == (action, asset_id) if target
                    else action is None and contract.draft.asset_id == asset_id)
    if (record != latest or record.state != "registered" or case.stage not in ("decision_ready", "awaiting_work")
            or not exact_target or contract.draft.measurement == "weather_consistency"):
        raise RecoveryConflict("Restoration requires the current unused contract for that exact footprint.")
    if contract.episode_onset_at is None:
        raise RecoveryConflict("Restore under a revised contract with committed episode evidence.")
    if not contract.draft.post_source_ids or contract.pi_ref is None or (
        contract.draft.measurement in ("ac_pi", "dc_pi") and (
            contract.deficit is None or not strictly_greater(contract.deficit, contract.deficit_noise)
        )
    ):
        raise RecoveryConflict("The contract needs a comparable baseline, trusted reference and follow-up source.")
    supported = {source.component_protocol.check for source in contract.sources if source.component_protocol}
    if set(contract.component_checks) - BUILTIN_CHECKS - supported:
        raise RecoveryConflict("Required electrical tests need preregistered component evidence sources.")
    if has_hold(db, case.id, "field_work", committed=committed) or case.operator_direction == "wait":
        raise RecoveryConflict("Field work is held for this case.")
    return contract


def recovery_event(db, clock, case, contract_id, kind, verdict_id=None):
    revision = db.execute("""
        UPDATE farm_state SET revision = revision + 1 WHERE workspace_id = ? RETURNING revision
    """, (WORKSPACE_ID,)).fetchone()[0]
    payload = RecoveryEventPayload(
        farm_id=FARM_ID, run_id=case.run_id, case_id=case.id, asset_id=case.asset_id,
        causation_id=contract_id, recovery_contract_id=contract_id, recovery_verdict_id=verdict_id,
    )
    db.execute("""
        INSERT INTO farm_events (
            workspace_id, kind, audience, source_id, entity_id, entity_revision, workspace_revision,
            farm_time, wall_time, payload
        ) VALUES (?, ?, 'workspace', 'synthetic-telemetry', ?, ?, ?, ?, ?, ?)
    """, (WORKSPACE_ID, kind, contract_id, revision, revision, clock.farm_time.isoformat(),
          datetime.now(UTC).isoformat(), payload.model_dump_json(exclude_none=True)))


def samples_for_window(db, contract_id):
    return tuple(read_model(RecoveryObservation, row["record"]) for row in db.execute("""
        SELECT s.record FROM recovery_post_samples p
        JOIN recovery_samples s ON s.run_id = p.run_id AND s.id = p.sample_id WHERE p.contract_id = ?
        ORDER BY s.id
    """, (contract_id,)))


def checks_for_window(db, contract_id):
    return tuple(read_model(RecoveryCheck, row["record"]) for row in db.execute(
        "SELECT record FROM recovery_checks WHERE contract_id = ? ORDER BY id", (contract_id,),
    ))


def weather_episode(db, case):
    row = db.execute(
        "SELECT record FROM weather_episodes WHERE id = ? AND run_id = ? AND workspace_id = ?",
        (case.weather_episode_id, case.run_id, WORKSPACE_ID),
    ).fetchone()
    return read_model(WeatherEpisode, row["record"]) if row else None


def related_weather_faults(db, clock, case, record):
    """Find unresolved equipment observations in this episode's affected footprint."""
    if record.contract.draft.measurement != "weather_consistency":
        return ()
    episode = weather_episode(db, case)
    if episode is None:
        return ()
    episode_end = min(episode.ended_at or clock.farm_time, clock.farm_time)
    window_end = min(record.expires_at, clock.farm_time)
    frozen_scope = record.contract.draft.weather_scope
    nearby = db.execute("""
        SELECT c.id, e.record FROM operational_cases c
        JOIN case_evidence e ON e.case_id = c.id
        JOIN replay_ticks t ON t.run_id = c.run_id AND t.tick = e.tick
        WHERE c.workspace_id = ? AND c.run_id = ? AND c.category = 'equipment' AND (? OR c.stage <> 'resolved')
            AND e.rule IN ('loss', 'unexpected_zero', 'alarm') AND e.tick BETWEEN ? AND ?
        ORDER BY e.tick, c.id, e.asset_id
    """, (WORKSPACE_ID, case.run_id, bool(frozen_scope), episode.onset_tick, clock.tick))
    related = set()
    for row in nearby:
        evidence = read_model(CaseEvidence, row["record"])
        if evidence.quality != "usable":
            continue
        observed_at = clock.farm_time - timedelta(minutes=clock.tick - evidence.tick)
        in_episode = episode.started_at <= observed_at <= episode_end
        in_window = record.window_start <= observed_at <= window_end
        if evidence.farm_time == observed_at and (frozen_scope or in_episode or in_window) and any(
            in_scope(db, block, evidence.asset_id) for block in (frozen_scope or episode.affected_blocks)
        ):
            related.add((row["id"], evidence.asset_id))
    return tuple(sorted(related))


def weather_onset_limits(db, case, record):
    scope = record.contract.draft.weather_scope
    if not scope:
        return ()
    from .replay import site_for_replay
    from .replay_measurements import replay_model
    from .weather_replay import drop_support

    episode = weather_episode(db, case)
    if episode is None or tuple(episode.affected_blocks) != scope:
        return ("The current weather episode no longer matches the frozen affected scope.",)
    supported = set(drop_support(db, replay_model(db, site_for_replay(db)), case, episode, scope))
    missing = set(scope) - supported
    return (f"The original drop lacks independently corroborated normalized output on {', '.join(sorted(missing))}.",) if missing else ()


def resolved_window_evidence(db, clock, case, record, post):
    contract = record.contract
    episode = weather_episode(db, case) if contract.draft.measurement == "weather_consistency" else None

    def sample_by_id(sample_id):
        row = db.execute("SELECT record FROM recovery_samples WHERE run_id = ? AND id = ?",
                         (contract.run_id, sample_id)).fetchone()
        return read_model(RecoveryObservation, row["record"]) if row else None

    return resolve_window_evidence(
        db, clock, contract, record.window_start, post, checks_for_window(db, contract.id), sample_by_id,
        affected_blocks=episode.affected_blocks if episode else (), service=record.service,
    )


def update_task(db, id, state, outcome, wait_condition=None):
    task = task_record(db, id)
    if task is None:
        return
    updated = task.model_copy(update={"state": state, "last_outcome": outcome, "wait_condition": wait_condition})
    db.execute("UPDATE case_tasks SET state = ?, record = ? WHERE id = ?", (state, updated.model_dump_json(), id))


def task_record(db, id):
    row = db.execute("SELECT record FROM case_tasks WHERE id = ?", (id,)).fetchone()
    return read_model(CaseTask, row["record"]) if row else None


def evaluate(db, clock, case, record, *, expires=False, evidence_changed=False, scenario_ended=False):
    from .sensor_observations import SENSOR_MEASUREMENT

    if record.state != "waiting":
        return
    if record.service and db.execute('''SELECT 1 FROM inspection_jobs WHERE id = ?
                                       AND json_extract(record, '$.recovery_problem') IS NOT NULL''',
                                    (record.service.id,)).fetchone():
        return
    contract = record.contract
    if record.pre_effect is None:
        from .cleaning_replay import legacy_pre_effect

        if evidence := legacy_pre_effect(db, clock, record):
            save_pre_effect(db, contract.id, evidence)
            record = record.model_copy(update={"pre_effect": evidence})
    post = samples_for_window(db, contract.id)
    related = related_weather_faults(db, clock, case, record)
    qualified, checks = resolved_window_evidence(db, clock, case, record, post)
    native_contradiction = any(row.sample.weather and row.sample.weather.contradictions for row in qualified)
    from .weather_replay import describe_counterevidence, episode_counterevidence

    settling_window = checks or expires or scenario_ended
    onset = weather_onset_limits(db, case, record) if settling_window else ()
    contrary = episode_counterevidence(db, clock, case, contract) if settling_window else None
    window = assess_qualified_window(
        contract, record.window_start, qualified, checks,
        serviced_asset=record.service.asset_id if record.service else None, expired=expires,
        case_contradiction=bool(related or onset or native_contradiction or contrary) or (
            contract.draft.measurement == "weather_consistency" and has_counterevidence(db, case.id)
        ) or (
            contract.draft.measurement == SENSOR_MEASUREMENT and sensor_counterevidence(
                db, case.id, record.window_start + timedelta(minutes=contract.criteria.settling_minutes - 1),
            )
        ),
    )
    if related:
        window = window.model_copy(update={"limitations": (*window.limitations, *(
            f"Equipment evidence at {asset} (case {id}) overlaps the weather episode or verification window."
            for id, asset in related
        ))})
    if onset:
        window = window.model_copy(update={"limitations": (*window.limitations, *onset)})
    if contrary:
        window = window.model_copy(update={"weather_counterevidence": contrary,
                                           "limitations": (*window.limitations, describe_counterevidence(contrary))})
    if not window.ready and not expires and not scenario_ended:
        if evidence_changed:
            db.execute("UPDATE recovery_windows SET post_evidence = ? WHERE contract_id = ?", (
                SAMPLE_EVIDENCE.dump_json(window.post_evidence).decode(), contract.id,
            ))
            recovery_event(db, clock, case, contract.id, "case.verification_evidence")
        return
    from .inverter_replay import post_return_trip

    if trip := post_return_trip(db, clock, record):
        window = window.model_copy(update={
            "status": "inconclusive" if window.status == "recovered" else window.status,
            "limitations": (*window.limitations, f"Unresolved inverter trip after return ({trip.id}). {trip.summary}"),
        })
    if contract.episode_onset_at is None:
        window = window.model_copy(update={
            "status": "inconclusive",
            "limitations": (*window.limitations, "This contract predates committed episode validation."),
        })
    if record.pre_effect and record.pre_effect.material_rebound:
        window = window.model_copy(update={
            "status": "inconclusive" if window.status == "recovered" else window.status,
            "limitations": (*window.limitations, "Comparable production improved before the service effect. "
                            "The comparison with the original deficit cannot establish a cleaning response."),
        })
    trigger = "ready"
    detail = "Code recorded the eligible window and its verdict."
    verified_at = clock.farm_time
    if expires:
        trigger = "expired"
        detail = "Code recorded the expired window and its inconclusive verdict."
        verified_at = record.expires_at
    elif not window.ready:
        trigger = "scenario_ended"
        detail = "Code recorded an inconclusive verdict at scenario end."
        window = window.model_copy(update={"limitations": (
            *window.limitations, "The scenario ended before the required verification evidence was available.",
        )})
    verdict = RecoveryVerdict(
        id=f"{contract.id}:verdict", contract_id=contract.id, trigger=trigger, verified_at=verified_at, window=window,
        pre_effect_id=record.pre_effect.id if record.pre_effect else None,
    )
    db.execute("INSERT INTO recovery_verdicts VALUES (?, ?)", (contract.id, verdict.model_dump_json()))
    case = update_case(db, case, "awaiting_verification", case.milestones.model_copy(update={"verified_outcome_at": verified_at}))
    now = datetime.now(UTC)
    wait = task_id(contract.id, "verification_wait")
    update_task(db, wait, "done", TaskOutcome(status="validated_success", detail=detail, recorded_at=now))
    interpretation = create_task(
        db, clock, case, contract, INTERPRETATION, "ready", parent=wait, dependency=wait,
        brief="Explain the committed verification verdict, supporting evidence and limitations.",
    )
    create_task(
        db, clock, case, contract, "decision", "waiting", parent=interpretation.id, dependency=interpretation.id,
        brief="Review the verification verdict and Platform interpretation.",
        wait_condition="Waiting for a validated Platform interpretation.",
    )
    committed_clock = clock.model_copy(update={"farm_time": verified_at})
    recovery_event(db, committed_clock, case, contract.id, f"case.verification_window_{trigger}", verdict.id)


def expire_windows(db, clock, *, scenario_ended=False):
    for row in db.execute("""
        SELECT c.id FROM recovery_windows w JOIN recovery_contracts c ON c.id = w.contract_id
        JOIN operational_cases o ON o.id = c.case_id AND o.run_id = ? AND o.workspace_id = ?
        LEFT JOIN recovery_verdicts v ON v.contract_id = c.id
        LEFT JOIN inspection_jobs j ON j.id = w.service_id
        WHERE v.contract_id IS NULL AND (? OR julianday(w.expires_at) <= julianday(?))
          AND json_extract(j.record, '$.recovery_problem') IS NULL
        ORDER BY w.expires_at, c.id
    """, (clock.run_id, WORKSPACE_ID, scenario_ended, clock.farm_time.isoformat())).fetchall():
        case, record, _ = get_contract(db, clock, clock.run_id, row["id"])
        evaluate(db, clock, case, record, expires=record.expires_at <= clock.farm_time, scenario_ended=scenario_ended)


def verification_context(db, interpretation_task):
    contract_id = interpretation_task.id.removesuffix(f":{INTERPRETATION}")
    return next((item for item in records(db, interpretation_task.case_id) if item.contract.id == contract_id), None)


def finish_interpretation(db, clock, case, task, outcome, state, interpretation, actor_id):
    from .case_holds import LIMIT_HOLD_CODES

    record = verification_context(db, task)
    contract = record.contract
    update_task(db, task.id, state, outcome)
    decision_id = task_id(contract.id, "decision")
    if interpretation is None:
        if outcome.code not in LIMIT_HOLD_CODES:
            hold = CaseHold(
                id=f"{task.id}:{outcome.code}", reason=outcome.detail, actor_id=actor_id,
                causation_id=task.id, applied_at=clock.farm_time,
                clearing_condition="Operator review and a validated interpretation are required.",
            )
            db.execute("INSERT OR IGNORE INTO case_holds VALUES (?, ?, ?)", (hold.id, case.id, hold.model_dump_json()))
        update_task(db, decision_id, "blocked", None, f"Platform interpretation prerequisite: {outcome.detail}")
    else:
        db.execute("INSERT INTO recovery_interpretations VALUES (?, ?)", (contract.id, interpretation.model_dump_json()))
        update_task(db, decision_id, "ready", None)
        case = update_case(db, case, "decision_ready", case.milestones)
    publish_case_event(db, "case.diagnostic_activity", case, clock.farm_time, datetime.now(UTC))
    return case


def has_hold(db, case_id, action, *, committed=False):
    from .case_holds import blocking_holds

    return bool(blocking_holds(db, case_id, action, committed=committed))


def has_counterevidence(db, case_id, after=None):
    evidence = (read_model(CaseEvidence, row["record"]) for row in db.execute(
        "SELECT record FROM case_evidence WHERE case_id = ?", (case_id,),
    ))
    return any(item.rule in COUNTEREVIDENCE_RULES and (after is None or item.farm_time > after) for item in evidence)


def closure_gate(db, clock, decision):
    case = require_case(db, clock, decision.run_id, decision.case_id)
    versions = records(db, case.id)
    record = versions[-1] if versions else None
    reasons = []
    if record is None or record.contract.id != decision.contract_id or record.verdict is None:
        return ClosureGate(allowed=False, reasons=("A current immutable recovery verdict is required.",))
    contract, verdict = record.contract, record.verdict
    from .cleaning_replay import LEGACY_CALIBRATION, legacy_pre_effect
    from .inverter_replay import post_return_trip
    from .sensor_observations import SENSOR_MEASUREMENT
    from .sensor_recovery import original_check

    if trip := post_return_trip(db, clock, record):
        reasons.append(f"An unresolved inverter trip after return prevents closure ({trip.id}).")
    if contract.episode_onset_at is None:
        reasons.append("Closure requires a contract with committed episode evidence.")
    if contract.draft.asset_id != case.asset_id:
        reasons.append("The verified footprint covers only part of the affected case.")
    required_status = "consistent" if contract.draft.measurement in CONSISTENCY_CHECKS else "recovered"
    if verdict.trigger != "ready" or verdict.window.status != required_status:
        reasons.append("The recovery or non-fault gate did not pass.")
    pre_effect = record.pre_effect or legacy_pre_effect(db, clock, record)
    if pre_effect and pre_effect.material_rebound:
        service = "repair" if contract.draft.service_target else "cleaning"
        reasons.append(f"Comparable production improved before the {service} effect. Investigate the earlier rebound.")
    parent = task_record(db, task_id(contract.id, INTERPRETATION))
    manager = task_record(db, task_id(contract.id, "decision"))
    interpretation = record.interpretation
    submitted = set(decision.evidence_ids)
    if (case.stage != "decision_ready" or not interpretation or not parent or not parent.last_outcome
            or parent.state != "done" or parent.last_outcome.status != "validated_success"
            or not manager or manager.state not in ("ready", "running")
            or decision.verdict_id != verdict.id or decision.interpretation_task_id != parent.id
            or not decision.rationale.strip() or verdict.id not in submitted
            or not submitted <= {verdict.id, *interpretation.evidence_ids}):
        reasons.append("A Manager closure decision must cite the current validated interpretation and verdict.")
    if has_hold(db, case.id, "closure") or case.operator_direction == "wait":
        reasons.append("The case has an active closure hold.")
    if related_weather_faults(db, clock, case, record):
        reasons.append("Unresolved related equipment evidence contradicts weather closure.")
    if contract.draft.weather_scope:
        from .weather_replay import describe_counterevidence, episode_counterevidence

        reasons.extend(weather_onset_limits(db, case, record))
        if contrary := episode_counterevidence(db, clock, case, contract):
            reasons.append(describe_counterevidence(contrary))
    evidence_cutoff = None if contract.draft.measurement == "weather_consistency" else max(
        (row.sample.farm_time for row in verdict.window.post_evidence if row.pi is not None), default=verdict.verified_at,
    )
    post = samples_for_window(db, contract.id)
    qualified, checks = resolved_window_evidence(db, clock, case, record, post)
    if contract.draft.service_target:
        credited_checks = {item.receipt.check for item in checks if item.receipt in verdict.window.checks}
        if set(contract.component_checks) != credited_checks:
            reasons.append("The verdict needs its exact committed service checks.")
    if contract.draft.measurement == SENSOR_MEASUREMENT:
        credited = {row.sample.id for row in verdict.window.post_evidence if row.pi is not None}
        if not original_check(db, contract) or not credited <= {row.sample.id for row in qualified if row.pi is not None}:
            reasons.append("The channel verdict needs its original independent check and verified follow-up minutes.")
        if sensor_counterevidence(db, case.id, evidence_cutoff):
            reasons.append("Later observations still show an unresolved reference disagreement.")
    if contract.draft.calibration == LEGACY_CALIBRATION:
        credited = {row.sample.id for row in verdict.window.post_evidence if row.pi is not None}
        if not credited <= {row.sample.id for row in qualified if row.pi is not None}:
            reasons.append("Previously credited cleaning samples fail the committed irradiance-source check.")
    if contract.draft.measurement == "weather_consistency" and verdict.window.status == "consistent":
        saved_post = tuple(row.sample for row in verdict.window.post_evidence if row.pi is not None)
        qualified, current_checks = resolved_window_evidence(db, clock, case, record, saved_post)
        if sum(row.pi is not None for row in qualified) < contract.criteria.post_samples:
            reasons.append("The weather verdict needs a full window of verified replay observations.")
        if contract.draft.weather_scope and tuple(item.receipt for item in current_checks) != verdict.window.checks:
            reasons.append("The current observations no longer reproduce the weather checks.")
    if has_counterevidence(db, case.id, evidence_cutoff) or any(
        row.source_id in contract.draft.post_source_ids and row.run_id == contract.run_id
        and row.asset_id == contract.draft.asset_id and row.farm_time >= record.window_start
        and row.quality == "contradictory"
        for row in post
    ) or any(item.receipt.outcome == "fail" for item in checks):
        reasons.append("Contradictory evidence remains in the case or verification window.")
    return ClosureGate(allowed=not reasons, reasons=tuple(reasons))


def sensor_counterevidence(db, case_id, after):
    return any(item.farm_time > after and item.rule in ('reference_disagreement', 'reference_inconclusive')
               for row in db.execute('SELECT record FROM case_evidence WHERE case_id = ?', (case_id,))
               if (item := read_model(CaseEvidence, row['record'])))
