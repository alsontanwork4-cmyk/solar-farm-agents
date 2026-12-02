import sqlite3
from pathlib import Path

from .contracts import EventPayload, FarmEvent
from .demo import FarmReadScope
from .storage import connect


def event_rows(db: sqlite3.Connection, scope: FarmReadScope, after: int, newest_first: bool):
    if not scope.source_ids:
        return []
    placeholders = ", ".join("?" for _ in scope.source_ids)
    order = "DESC" if newest_first else "ASC"
    limit = 1 if newest_first else 100
    return db.execute(f"""
        SELECT * FROM farm_events
        WHERE workspace_id = ? AND id > ? AND audience IN ('workspace', ?)
            AND source_id IN ({placeholders})
        ORDER BY id {order}
        LIMIT ?
    """, (scope.workspace_id, after, scope.persona.role, *scope.source_ids, limit))


def event_cursor(db: sqlite3.Connection, scope: FarmReadScope) -> int:
    return next((row["id"] for row in event_rows(db, scope, after=0, newest_first=True)), 0)


def replay_events(path: Path, scope: FarmReadScope, after: int) -> list[FarmEvent]:
    events = []
    with connect(path) as db:
        for row in event_rows(db, scope, after, newest_first=False):
            data = dict(row)
            if scope.allows(data["workspace_id"], data["source_id"]):
                data["payload"] = EventPayload.model_validate_json(data["payload"])
                events.append(FarmEvent(**data))
    return events
