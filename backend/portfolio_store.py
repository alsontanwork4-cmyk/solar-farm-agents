"""Scoped portfolio records and the bounded Solar Operations explanation task."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from .demo import INSPECTION_TASK, FarmReadScope
from .contracts import Persona
from .case_store import case_summary
from .operations_contracts import MessageCommand
from .operations_store import CHAT_SOURCE, GROUP_ID, ChatError, accept, require_group
from .portfolio_contracts import FarmReport, PortfolioView, PriorityRecord, ScheduleRecord
from .portfolio_event import PortfolioEvent
from .portfolio_reports import report_totals
from .portfolio_scope import SHARED_SOURCES, shared_sources_sql
from .seed import WORKSPACE_ID
from .solar_day import MINUTES_PER_DAY, START_TICK
from .storage import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS portfolio_records (
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    id TEXT NOT NULL,
    kind TEXT NOT NULL,
    command TEXT,
    task_id TEXT UNIQUE,
    record TEXT NOT NULL,
    PRIMARY KEY(workspace_id, run_id, id)
);
CREATE INDEX IF NOT EXISTS portfolio_record_kind ON portfolio_records(workspace_id, run_id, kind);
CREATE TABLE IF NOT EXISTS portfolio_checkpoint (
    run_id TEXT PRIMARY KEY,
    material TEXT NOT NULL,
    next_review_tick INTEGER NOT NULL
);
"""
RECORDS = {"priority": PriorityRecord, "daily": FarmReport, "on_demand": FarmReport, "schedule": ScheduleRecord}


def initialize(path):
    with connect(path) as db:
        db.executescript(SCHEMA)


def group_shares_sources(db, workspace_id):
    return bool(db.execute("SELECT " + shared_sources_sql("?", "?"), (workspace_id, GROUP_ID)).fetchone()[0])


def require_portfolio(db, scope):
    if not SHARED_SOURCES <= scope.source_ids:
        raise ChatError(403, "The portfolio requires shared farm and conversation sources.")
    require_group(db, scope, GROUP_ID)
    if not group_shares_sources(db, scope.workspace_id):
        raise ChatError(403, "Solar Operations no longer shares the required farm sources.")


def validate_command(clock, command):
    if command.run_id != clock.run_id or command.replay_version != clock.version:
        raise ChatError(409, "The replay changed. Refresh before submitting this command.")


def key(kind, actor, command_id):
    return f"{kind}:{sha256(f'{actor}:{command_id}'.encode()).hexdigest()[:32]}"


def prior_record(db, workspace_id, clock, record_id, command=None):
    row = db.execute("""
        SELECT kind, command, record FROM portfolio_records WHERE workspace_id = ? AND run_id = ? AND id = ?
    """, (workspace_id, clock.run_id, record_id)).fetchone()
    if row:
        if row["command"] != command:
            raise ChatError(409, "This command ID already identifies a different portfolio request.")
        return RECORDS[row["kind"]].model_validate_json(row["record"])
    return None


def persist(db, clock, workspace_id, record, command=None):
    db.execute("INSERT INTO portfolio_records VALUES (?, ?, ?, ?, ?, ?, ?)", (
        workspace_id, clock.run_id, record.id, record.kind, command, record.explanation_task_id,
        record.model_dump_json(),
    ))
    revision = db.execute("UPDATE farm_state SET revision = revision + 1 WHERE workspace_id = ? RETURNING revision",
                          (workspace_id,)).fetchone()[0]
    event = PortfolioEvent(conversation_id=GROUP_ID, run_id=clock.run_id, context_epoch=clock.context_epoch,
                           record_id=record.id, record_kind=record.kind, actor_id=record.actor_id)
    db.execute("""
        INSERT INTO farm_events (workspace_id, kind, audience, source_id, entity_id,
            entity_revision, workspace_revision, farm_time, wall_time, payload)
        VALUES (?, 'portfolio.changed', 'workspace', ?, ?, ?, ?, ?, ?, ?)
    """, (workspace_id, CHAT_SOURCE, record.id, revision, revision, record.farm_time.isoformat(),
          record.wall_time.isoformat(), event.model_dump_json()))
    return record


def queue_explanation(db, clock, scope, record_id, text, *, scheduled=False):
    receipt = accept(
        db, clock, scope, GROUP_ID,
        MessageCommand(client_message_id=f"portfolio:{clock.context_epoch}:{record_id}",
                       context_epoch=clock.context_epoch, text=text),
        lambda *_: (None, None), system_actor="report_scheduler" if scheduled else None,
    )
    return receipt.task_id


def make_report(db, clock, scope, record_id, start, end, kind, command=None, *, explain=True):
    explanation = queue_explanation(db, clock, scope, record_id,
                                    "Explain the simulated daily farm report." if kind == "daily"
                                    else "Prepare the simulated farm report.", scheduled=kind == "daily") if explain else None
    report = FarmReport(
        id=record_id, run_id=clock.run_id, context_epoch=clock.context_epoch, kind=kind,
        farm_time=end, wall_time=datetime.now(UTC), actor_id="report-calculator",
        explanation_task_id=explanation, from_farm=start, through_farm=end,
        **report_totals(db, scope.workspace_id, clock, start, end),
    )
    return persist(db, clock, scope.workspace_id, report, command)


def report_now(db, clock, scope, command):
    require_portfolio(db, scope)
    if command.run_id != clock.run_id:
        validate_command(clock, command)
    record_id = key("on_demand", scope.persona.id, command.command_id)
    payload = command.model_dump_json()
    if prior := prior_record(db, scope.workspace_id, clock, record_id, payload):
        return prior
    validate_command(clock, command)
    end = clock.farm_time
    start = end - timedelta(minutes=min(MINUTES_PER_DAY - 1, max(0, clock.tick - START_TICK)))
    return make_report(db, clock, scope, record_id, start, end, "on_demand", payload)


def due_reports(db, current, updated, *, explain=True):
    """Consume crossed replay-day boundaries, including skips, in their commit."""
    if current.run_id != updated.run_id or updated.tick <= current.tick:
        return False
    boundaries = range((current.tick // MINUTES_PER_DAY + 1) * MINUTES_PER_DAY, updated.tick + 1, MINUTES_PER_DAY)
    if not boundaries or not group_shares_sources(db, WORKSPACE_ID):
        return False
    row = db.execute("""
        SELECT p.* FROM demo_personas p JOIN conversation_members m ON m.workspace_id = p.workspace_id
          AND m.member_id = p.id AND m.kind = 'human' AND m.conversation_id = ?
        WHERE p.workspace_id = ? AND p.role = 'operator' ORDER BY p.id LIMIT 1
    """, (GROUP_ID, WORKSPACE_ID)).fetchone()
    if row is None:
        return False
    scope = FarmReadScope(WORKSPACE_ID, Persona(**dict(row)), INSPECTION_TASK, SHARED_SOURCES)
    published = False
    for boundary in boundaries:
        record_id = f"daily:{boundary // MINUTES_PER_DAY}"
        if prior_record(db, WORKSPACE_ID, updated, record_id):
            continue
        end = updated.farm_time - timedelta(minutes=updated.tick - boundary)
        start = end - timedelta(minutes=boundary - max(START_TICK, boundary - MINUTES_PER_DAY + 1))
        make_report(db, updated, scope, record_id, start, end, "daily", explain=explain)
        published = True
    return published


def task_record(db, scope):
    if not SHARED_SOURCES <= scope.source_ids or scope.agent_id != "farm_manager" or scope.conversation_id != GROUP_ID:
        return None
    row = db.execute("""
        SELECT record FROM portfolio_records WHERE workspace_id = ? AND run_id = ? AND task_id = ?
    """, (scope.workspace_id, scope.run_id, scope.task_id)).fetchone()
    if not row:
        return None
    record = json.loads(row[0])
    if record["context_epoch"] != scope.context_epoch or record["audience"] != scope.audience:
        return None
    if record["kind"] == "priority":
        # Full comparisons remain on the UI and case ledger. A role gets a
        # bounded excerpt with the same decision values and explicit coverage.
        for field in ("ranked_options", "ranked_reservations", "other_options"):
            count = len(record[field])
            record[field] = record[field][:3]
            if count > 3:
                record["limitations"].append(f"Showing 3 of {count} items in {field}.")
            for item in record[field]:
                item.pop("assumptions", None)
        if len(record["cases"]) > 4:
            record["limitations"].append("Showing at most four case balances in this read.")
        record["cases"] = record["cases"][:4]
    else:
        if len(record["case_outcomes"]) > 4 or len(record["work_evidence"]) > 4:
            record["limitations"].append("Showing at most four case outcomes and four charge references in this read.")
        record["case_outcomes"] = record["case_outcomes"][:4]
        record["work_evidence"] = record["work_evidence"][:4]
    return record


def records_page(db, clock, workspace_id, kind, limit):
    rows = db.execute("""
        SELECT kind, record FROM portfolio_records WHERE workspace_id = ? AND run_id = ? AND kind IN (?, ?)
        ORDER BY rowid DESC LIMIT ?
    """, (workspace_id, clock.run_id, *kind, limit))
    return [RECORDS[row["kind"]].model_validate_json(row["record"]) for row in rows]


def read_view(db, clock, scope, asset_id=None):
    require_portfolio(db, scope)
    from .portfolio_schedule import RESOURCES, calendar

    priorities = records_page(db, clock, scope.workspace_id, ("priority", "priority"), 1)
    history = db.execute("""
        SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ?
          AND stage IN ('resolved', 'closed_unresolved') AND (? IS NULL OR asset_id = ?)
        ORDER BY last_tick DESC, id LIMIT 8
    """, (scope.workspace_id, clock.run_id, asset_id, asset_id))
    return PortfolioView(
        run_id=clock.run_id, farm_time=clock.farm_time, priority=priorities[0] if priorities else None,
        reports=records_page(db, clock, scope.workspace_id, ("daily", "on_demand"), 8),
        calendar=[calendar(db, clock, resource) for resource in RESOURCES]
        if scope.allows(scope.workspace_id, "field-resources") else None,
        recent_cases=[case_summary(row) for row in history],
        schedule_changes=records_page(db, clock, scope.workspace_id, ("schedule", "schedule"), 8),
    )
