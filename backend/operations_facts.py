"""Dated operator reports and the checkpoints that consumed them."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from .operations_contracts import OperationalFact, OperationalFactEvent
from .seed import FARM_ID

SCHEMA = """
CREATE TABLE IF NOT EXISTS operational_facts (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    run_id TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    revision INTEGER NOT NULL,
    supersedes_id TEXT UNIQUE REFERENCES operational_facts(id),
    record TEXT NOT NULL,
    UNIQUE (workspace_id, run_id, revision)
);
CREATE INDEX IF NOT EXISTS operational_facts_day
    ON operational_facts(workspace_id, run_id, valid_from, revision);
CREATE TABLE IF NOT EXISTS operational_fact_dependencies (
    task_id TEXT PRIMARY KEY REFERENCES case_tasks(id),
    fact_id TEXT NOT NULL REFERENCES operational_facts(id)
);
"""


class FactConflict(Exception):
    pass


def day_start(farm_time):
    return farm_time.replace(hour=0, minute=0, second=0, microsecond=0)


def active_fact(db, workspace_id, run_id, farm_time):
    row = db.execute("""
        SELECT record FROM operational_facts WHERE workspace_id = ? AND run_id = ? AND valid_from = ?
        ORDER BY revision DESC LIMIT 1
    """, (workspace_id, run_id, day_start(farm_time).isoformat())).fetchone()
    return OperationalFact.model_validate_json(row["record"]) if row else None


def recent_facts(db, workspace_id, run_id):
    return [OperationalFact.model_validate_json(row["record"]) for row in db.execute("""
        SELECT record FROM operational_facts WHERE workspace_id = ? AND run_id = ? ORDER BY revision DESC LIMIT 30
    """, (workspace_id, run_id))]


def promote(db, workspace_id, clock, report, source_id):
    current = active_fact(db, workspace_id, clock.run_id, clock.farm_time)
    if report.expected_revision != (current.revision if current else None):
        raise FactConflict("Review the current crew report and explicitly submit a correction.")
    if current and current.available == report.available:
        raise FactConflict("The cleaning crew already has that reported availability.")
    number = db.execute("""
        SELECT coalesce(max(revision), 0) + 1 FROM operational_facts WHERE workspace_id = ? AND run_id = ?
    """, (workspace_id, clock.run_id)).fetchone()[0]
    today = day_start(clock.farm_time)
    fact = OperationalFact(
        id=f"fact_{uuid4().hex}", run_id=clock.run_id, context_epoch=clock.context_epoch, farm_id=FARM_ID,
        statement=f"Cleaning crew {'available' if report.available else 'unavailable'} today.",
        available=report.available, valid_from=today, valid_until=today + timedelta(days=1),
        reported_at=clock.farm_time, revision=number, supersedes_id=current.id if current else None,
    )
    record = fact.model_dump_json()
    db.execute("INSERT INTO operational_facts VALUES (?, ?, ?, ?, ?, ?, ?)",
               (fact.id, workspace_id, fact.run_id, today.isoformat(), fact.revision, fact.supersedes_id, record))
    revision = db.execute("""
        UPDATE farm_state SET revision = revision + 1 WHERE workspace_id = ? RETURNING revision
    """, (workspace_id,)).fetchone()[0]
    db.execute("""
        INSERT INTO farm_events (
            workspace_id, kind, audience, source_id, entity_id, entity_revision, workspace_revision, farm_time, wall_time,
            payload
        ) VALUES (?, 'farm.operational_fact', 'workspace', ?, ?, ?, ?, ?, ?, ?)
    """, (workspace_id, source_id, fact.id, fact.revision, revision, clock.farm_time.isoformat(),
          datetime.now(UTC).isoformat(), OperationalFactEvent(fact=fact).model_dump_json()))
    return fact


def bind_fact(db, clock, workspace_id, task_id):
    # A resumed case task builds a fresh checkpoint with its original allowances.
    db.execute("DELETE FROM operational_fact_dependencies WHERE task_id = ?", (task_id,))
    fact = active_fact(db, workspace_id, clock.run_id, clock.farm_time)
    if fact:
        db.execute("INSERT INTO operational_fact_dependencies VALUES (?, ?)", (task_id, fact.id))
    return fact


def bound_fact(db, task_id):
    row = db.execute("""
        SELECT fact.record FROM operational_fact_dependencies d JOIN operational_facts fact ON fact.id = d.fact_id
        WHERE d.task_id = ?
    """, (task_id,)).fetchone()
    return OperationalFact.model_validate_json(row["record"]) if row else None


def expired_checkpoint_fact(db, task_id, farm_time):
    fact = bound_fact(db, task_id)
    return fact if fact and farm_time >= fact.valid_until else None


def invalidated_by(db, task_id):
    row = db.execute("""
        SELECT new.id FROM operational_fact_dependencies d JOIN operational_facts new ON new.supersedes_id = d.fact_id
        WHERE d.task_id = ?
    """, (task_id,)).fetchone()
    return row["id"] if row else None
