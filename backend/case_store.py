import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from .case_contracts import (
    CaseDetail, CaseEvidence, CaseHold, CaseSummary, CaseTask, Hypothesis, Milestones, OperatorInvestigationRequest,
)
from .case_correlation import CLOSED_STAGES, CaseEpisode, correlate_episode
from .case_initial_context import evidence_hold, initial_hypothesis
from .contracts import EventPayload
from .detector import REFERENCE_VERSION, RULES_VERSION, Candidate, DetectorMemory
from .platform_ledger import observed
from .replay_contracts import ReplayClock
from .seed import FARM_ID, WORKSPACE_ID

CASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS detector_memory (
    run_id TEXT PRIMARY KEY,
    state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS operational_cases (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    run_id TEXT NOT NULL,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    category TEXT NOT NULL,
    stage TEXT NOT NULL CHECK (stage IN (
        'triage', 'investigating', 'decision_ready', 'awaiting_work', 'work_in_progress',
        'awaiting_verification', 'resolved', 'closed_unresolved'
    )),
    onset_tick INTEGER NOT NULL,
    last_tick INTEGER NOT NULL,
    weather_episode_id TEXT,
    record TEXT NOT NULL,
    UNIQUE (workspace_id, run_id, asset_id, category, onset_tick)
);
CREATE UNIQUE INDEX IF NOT EXISTS weather_assessment_per_episode
    ON operational_cases(weather_episode_id) WHERE category = 'weather';
CREATE INDEX IF NOT EXISTS case_queue ON operational_cases(workspace_id, run_id, last_tick DESC);
CREATE INDEX IF NOT EXISTS case_replay_lineage ON operational_cases(workspace_id, asset_id, category, onset_tick);
CREATE TABLE IF NOT EXISTS case_evidence (
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    tick INTEGER NOT NULL,
    rule TEXT NOT NULL,
    subject TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY (case_id, tick, rule, subject, asset_id)
);
CREATE TABLE IF NOT EXISTS case_hypotheses (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS case_holds (
    id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES operational_cases(id),
    record TEXT NOT NULL
);
"""

CASE_TASKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS case_tasks (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES operational_cases(id),
    kind TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('ready', 'running', 'waiting', 'blocked', 'done', 'cancelled')),
    record TEXT NOT NULL,
    UNIQUE (case_id, kind)
);
"""

CASE_SCHEMA += CASE_TASKS_SCHEMA

CASE_TITLES = {
    "equipment": "Production concern",
    "reference": "Irradiance reference disagreement",
    "telemetry": "Telemetry coverage concern",
    "meter": "Export meter discrepancy",
    "weather": "Production drop assessment",
}


def load_memory(db: sqlite3.Connection, run_id: str) -> DetectorMemory:
    row = db.execute("SELECT state FROM detector_memory WHERE run_id = ?", (run_id,)).fetchone()
    return DetectorMemory.model_validate_json(row["state"]) if row else DetectorMemory()


def save_memory(db: sqlite3.Connection, run_id: str, memory: DetectorMemory) -> None:
    db.execute("""
        INSERT INTO detector_memory VALUES (?, ?) ON CONFLICT(run_id) DO UPDATE SET state = excluded.state
    """, (run_id, memory.model_dump_json()))


def case_summary(row: sqlite3.Row) -> CaseSummary:
    return CaseSummary.model_validate_json(row["record"]).model_copy(update={"stage": row["stage"]})


def case_detail(db: sqlite3.Connection, row: sqlite3.Row) -> CaseDetail:
    from .case_steering import projection
    from .manager_store import decisions
    from .recovery_store import records as recovery_records

    case = case_summary(row)
    evidence = db.execute("""
        SELECT record FROM case_evidence WHERE case_id = ? ORDER BY tick, rule, subject, asset_id
    """, (case.id,))
    tasks = db.execute("SELECT state, record FROM case_tasks WHERE case_id = ? ORDER BY rowid", (case.id,))
    hypotheses = db.execute("SELECT record FROM case_hypotheses WHERE case_id = ? ORDER BY rowid", (case.id,))
    holds = db.execute("SELECT record FROM case_holds WHERE case_id = ? ORDER BY rowid", (case.id,))
    return CaseDetail(
        **case.model_dump(),
        recovery=recovery_records(db, case.id),
        hypotheses=[Hypothesis.model_validate_json(row["record"]) for row in hypotheses],
        holds=[CaseHold.model_validate_json(row["record"]) for row in holds],
        evidence=[CaseEvidence.model_validate_json(item["record"]) for item in evidence],
        tasks=[task_for_read(db, task) for task in tasks],
        decisions=decisions(db, case.id),
        **projection(db, case),
    )


def task_for_read(db, row):
    from .operations_facts import invalidated_by

    task = CaseTask.model_validate_json(row["record"])
    replacement = invalidated_by(db, task.id)
    return task.model_copy(update={
        "state": row["state"], "runtime_observed": observed(db, task.id),
        "checkpoint": None if replacement else task.checkpoint, "checkpoint_invalidated_by": replacement,
    })


def asset_path(db: sqlite3.Connection, asset_id: str) -> list[str]:
    rows = db.execute("""
        WITH RECURSIVE path(id, parent_id, label, distance) AS (
            SELECT id, parent_id, label, 0 FROM assets WHERE id = ?
            UNION ALL
            SELECT a.id, a.parent_id, a.label, p.distance + 1 FROM assets a JOIN path p ON a.id = p.parent_id
        )
        SELECT label FROM path ORDER BY distance DESC
    """, (asset_id,))
    return [row["label"] for row in rows]


def publish_case_event(db, kind, case, farm_time, wall_time, **event_details):
    revision = db.execute("""
        UPDATE farm_state SET revision = revision + 1 WHERE workspace_id = ? RETURNING revision
    """, (WORKSPACE_ID,)).fetchone()[0]
    payload = EventPayload(
        farm_id=FARM_ID, run_id=case.run_id, case_id=case.id, asset_id=case.asset_id,
        causation_id=case.causation_id, **event_details,
    ).model_dump_json(exclude_none=True)
    return db.execute("""
        INSERT INTO farm_events (
            workspace_id, kind, audience, source_id, entity_id, entity_revision,
            workspace_revision, farm_time, wall_time, payload
        ) VALUES (?, ?, 'workspace', 'synthetic-telemetry', ?, ?, ?, ?, ?, ?)
    """, (WORKSPACE_ID, kind, case.id, revision if kind in (
        "case.diagnostic_activity", "case.inspection_changed", "case.manager_decision",
        "case.steering_changed", "case.operator_request",
    ) else case.revision,
              revision, farm_time.isoformat(), wall_time.isoformat(), payload)).lastrowid


def previous_replay_case(db, clock, candidate, onset):
    # Reset replays the same committed scenario configuration. Match the
    # observable episode, while keeping case, task and evidence IDs replay-local.
    return db.execute("""
        SELECT * FROM operational_cases
        WHERE workspace_id = ? AND asset_id = ? AND category = ? AND onset_tick = ? AND run_id <> ?
        ORDER BY rowid DESC LIMIT 1
    """, (WORKSPACE_ID, candidate.asset_id, candidate.category, onset, clock.run_id)).fetchone()


def inherit_episode_holds(db, case, previous_id, *, steering_only=False):
    for row in db.execute("""
        SELECT record FROM case_holds WHERE case_id = ? AND json_extract(record, '$.released_at') IS NULL
    """, (previous_id,)).fetchall():
        hold = CaseHold.model_validate_json(row["record"])
        if steering_only and hold.kind not in ("user_stop", "instruction_conflict", "budget", "repeated_failure"):
            continue
        suffix = hold.id.removeprefix(f"{previous_id}:")
        changes = {"id": f"{case.id}:{suffix}"}
        if suffix == "manager-stop":
            changes["causation_id"] = f"{case.id}:decision"
        copied = hold.model_copy(update=changes)
        db.execute("INSERT INTO case_holds VALUES (?, ?, ?)", (copied.id, case.id, copied.model_dump_json()))


def record_candidate(
    db: sqlite3.Connection, clock: ReplayClock, candidate: Candidate, detected_at: datetime,
    wall_time: datetime, *, actor_id: str = "detector", causation_id: str | None = None,
    operator_request: OperatorInvestigationRequest | None = None,
) -> CaseSummary:
    evidence = sorted(candidate.evidence, key=lambda item: item.tick)
    onset, latest = evidence[0].tick, evidence[-1]
    quality = next((item.quality for item in reversed(evidence) if item.rule != "operator_request"), None)
    inverter_episode = clock.scenario_id == "inverter-trip" and candidate.category == "equipment" and db.execute(
        "SELECT 1 FROM assets WHERE id = ? AND kind = 'inverter'", (candidate.asset_id,),
    ).fetchone() is not None
    history = db.execute("""
        SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ? AND asset_id = ? AND category = ?
        ORDER BY last_tick DESC, onset_tick DESC
    """, (WORKSPACE_ID, clock.run_id, candidate.asset_id, candidate.category)).fetchall()
    records = {row["id"]: case_summary(row) for row in history}
    if candidate.category == "weather":
        overlapping = next((case for case in records.values() if case.weather_episode_id == candidate.weather_episode_id), None)
        earlier = [case for case in records.values() if case.onset_tick < onset]
        recurrence_id = next((case.id for case in earlier if case.stage in CLOSED_STAGES), None)
        predecessor = overlapping or (earlier[0] if earlier else None)
        budget_id = predecessor.budget_id if predecessor else None
    else:
        correlation = correlate_episode([
            CaseEpisode(case.id, case.run_id, case.asset_id, case.category, case.stage,
                        case.onset_tick, case.last_tick, case.budget_id)
            for case in records.values()
        ], clock.run_id, candidate.asset_id, candidate.category, onset, latest.tick)
        overlapping = records.get(correlation.attach_to)
        recurrence_id = correlation.recurrence_of
        budget_id = correlation.budget_id
        if inverter_episode and overlapping is None:
            predecessor = next(iter(records.values()), None)
            if predecessor and predecessor.stage not in CLOSED_STAGES:
                overlapping = predecessor
    if overlapping is not None:
        case = overlapping
    else:
        case_id = uuid4().hex
        prior_replay = previous_replay_case(db, clock, candidate, onset)
        prior_control = case_summary(prior_replay) if prior_replay else None
        budget_id = (prior_control.budget_id if prior_control else budget_id) or uuid4().hex
        predecessor = db.execute("""
            SELECT id, run_id FROM operational_cases
            WHERE workspace_id = ? AND json_extract(record, '$.budget_id') = ?
            ORDER BY rowid DESC LIMIT 1
        """, (WORKSPACE_ID, budget_id)).fetchone() if inverter_episode else None
        if predecessor and not recurrence_id:
            recurrence_id = predecessor["id"]
        original_cap = db.execute("""
            SELECT coalesce(
                (SELECT amount FROM case_policy_caps WHERE budget_id = ? AND ceiling = 'physical_usd'),
                json_extract(record, '$.physical_cap_usd'), 800)
            FROM operational_cases WHERE workspace_id = ? AND json_extract(record, '$.budget_id') = ?
            ORDER BY rowid LIMIT 1
        """, (budget_id, WORKSPACE_ID, budget_id)).fetchone()
        physical_cap = original_cap[0] if original_cap else db.execute("""
            SELECT coalesce(json_extract(fixture, '$.physical_case_cap_usd'), 800)
            FROM replay_config WHERE workspace_id = ?
        """, (WORKSPACE_ID,)).fetchone()[0]
        case = CaseSummary(
            id=case_id, run_id=clock.run_id, replay_version=clock.version, asset_id=candidate.asset_id,
            asset_path=asset_path(db, candidate.asset_id), category=candidate.category, stage="triage",
            onset_tick=onset, last_tick=latest.tick, title=CASE_TITLES[candidate.category],
            evidence_quality=quality or "usable", rules_version=RULES_VERSION, reference_version=REFERENCE_VERSION,
            actor_id=actor_id, causation_id=causation_id or f"{clock.run_id}:minute:{latest.tick}",
            recurrence_of=recurrence_id, budget_id=budget_id,
            recurrence_from_prior_replay=bool(predecessor and predecessor["run_id"] != clock.run_id),
            physical_cap_usd=physical_cap,
            weather_episode_id=candidate.weather_episode_id, milestones=Milestones(detected_at=detected_at),
            created_at=wall_time,
            assignment_revision=prior_control.assignment_revision if prior_control else 0,
            operator_direction=prior_control.operator_direction if prior_control else None,
            operator_direction_id=prior_control.operator_direction_id if prior_control else None,
        )
        db.execute("""
            INSERT INTO operational_cases VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (case.id, WORKSPACE_ID, case.run_id, case.asset_id, case.category, case.stage,
              case.onset_tick, case.last_tick, case.weather_episode_id, case.model_dump_json()))
        if predecessor:
            inherit_episode_holds(db, case, predecessor["id"])
        elif prior_replay:
            inherit_episode_holds(db, case, prior_replay["id"], steering_only=True)
        task = CaseTask(
            id=f"{case.id}:diagnostic", case_id=case.id, run_id=case.run_id, replay_version=case.replay_version,
            causation_id=case.causation_id, recipient="platform_engineer", kind="diagnostic", state="ready",
            brief=f"Assess {case.title.lower()} at {case.asset_id} using observation quality, weather and peers.",
            operator_request=operator_request,
            result_contract="platform-assessment-v1", created_at=wall_time,
        )
        db.execute("INSERT INTO case_tasks VALUES (?, ?, ?, ?, ?)",
                   (task.id, case.id, task.kind, task.state, task.model_dump_json()))
        hypothesis = initial_hypothesis(case, evidence)
        db.execute("INSERT INTO case_hypotheses VALUES (?, ?, ?)",
                   (hypothesis.id, case.id, hypothesis.model_dump_json()))

    before = db.total_changes
    db.executemany("INSERT OR IGNORE INTO case_evidence VALUES (?, ?, ?, ?, ?, ?)", (
        (case.id, item.tick, item.rule, item.subject, item.asset_id, item.model_dump_json()) for item in evidence
    ))
    hold = evidence_hold(case, evidence)
    if hold and case.stage not in CLOSED_STAGES:
        db.execute("INSERT OR IGNORE INTO case_holds VALUES (?, ?, ?)", (hold.id, case.id, hold.model_dump_json()))
    if overlapping is None:
        publish_case_event(db, "case.opened", case, detected_at, wall_time)
    elif db.total_changes > before:
        case = case.model_copy(update={
            "revision": case.revision + 1, "last_tick": max(case.last_tick, latest.tick),
            "evidence_quality": quality if quality and latest.tick >= case.last_tick else case.evidence_quality,
        })
        db.execute("UPDATE operational_cases SET last_tick = ?, record = ? WHERE id = ?",
                   (case.last_tick, case.model_dump_json(), case.id))
        publish_case_event(db, "case.evidence_added", case, detected_at, wall_time)
    return case
