import json
import sqlite3
from pathlib import Path

from .contracts import FarmEvent
from .demo import FarmReadScope, resolve_inspection_scope
from .operations_access import group_access_stamp, permitted_sources_sql
from .storage import connect
from .portfolio_scope import SHARED_SOURCES, shared_sources_sql


CURRENT_CAPTURE_EVENT = """
    (farm_events.source_id <> 'inspection-media' OR EXISTS (
        SELECT 1 FROM replay_clock AS clock WHERE clock.workspace_id = farm_events.workspace_id
            AND clock.run_id = json_extract(farm_events.payload, '$.simulation_run_id')
            AND clock.context_epoch = json_extract(farm_events.payload, '$.context_epoch')
    ))
"""


def event_rows(db: sqlite3.Connection, scope: FarmReadScope, after: int, newest_first: bool):
    if not scope.source_ids:
        return []
    placeholders = ", ".join("?" for _ in scope.source_ids)
    order = "DESC" if newest_first else "ASC"
    limit = 1 if newest_first else 100
    return db.execute(f"""
        SELECT * FROM farm_events
        WHERE workspace_id = ? AND id > ? AND audience IN ('workspace', ?, ?)
            AND source_id IN ({placeholders}) AND {CURRENT_CAPTURE_EVENT}
            AND (kind NOT IN ('conversation.activity', 'portfolio.changed') OR EXISTS (
                SELECT 1 FROM conversation_members AS member
                JOIN replay_clock AS clock ON clock.workspace_id = member.workspace_id
                WHERE member.workspace_id = farm_events.workspace_id AND member.kind = 'human' AND member.member_id = ?
                  AND member.conversation_id = json_extract(payload, '$.conversation_id')
                  AND clock.run_id = json_extract(payload, '$.run_id')
                  AND clock.context_epoch = json_extract(payload, '$.context_epoch')
            ))
            AND (kind <> 'farm.operational_fact' OR EXISTS (
                SELECT 1 FROM replay_clock AS clock WHERE clock.workspace_id = farm_events.workspace_id
                    AND clock.run_id = json_extract(payload, '$.fact.run_id')
                    AND clock.context_epoch = json_extract(payload, '$.fact.context_epoch')
            ))
            AND ((kind <> 'portfolio.changed' AND NOT EXISTS (
                SELECT 1 FROM portfolio_records p
                WHERE farm_events.kind = 'conversation.activity' AND p.task_id = json_extract(farm_events.payload, '$.task_id')
            )) OR (? AND {shared_sources_sql("farm_events.workspace_id", "json_extract(farm_events.payload, '$.conversation_id')")}))
            AND (kind <> 'conversation.activity' OR {
                permitted_sources_sql("farm_events.entity_id", "farm_events.workspace_id",
                                      "json_extract(farm_events.payload, '$.conversation_id')")})
            AND (
                kind NOT LIKE 'case.%' OR (
                    ? AND json_extract(payload, '$.run_id') = (
                        SELECT run_id FROM replay_clock WHERE workspace_id = farm_events.workspace_id
                    )
                )
            )
        ORDER BY id {order}
        LIMIT ?
    """, (
        scope.workspace_id, after, scope.persona.role, scope.persona.id, *scope.source_ids,
        scope.persona.id, SHARED_SOURCES <= scope.source_ids, "farm-topology" in scope.source_ids, limit,
    ))


def event_cursor(db: sqlite3.Connection, scope: FarmReadScope) -> int:
    return next((row["id"] for row in event_rows(db, scope, after=0, newest_first=True)), 0)


def stream_batch(path, initial_scope, after):
    scope = resolve_inspection_scope(path, initial_scope.persona.id)
    if scope is None or scope.workspace_id != initial_scope.workspace_id:
        return [], ()
    with connect(path) as db:
        db.execute("BEGIN")
        stamp = group_access_stamp(db, scope)
        events = []
        for row in event_rows(db, scope, after, newest_first=False):
            data = dict(row)
            data["payload"] = json.loads(data["payload"])
            events.append(FarmEvent(**data))
        return events, stamp
