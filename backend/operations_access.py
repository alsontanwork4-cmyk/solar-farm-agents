"""Source dependencies of group context, replies and persisted tool results."""

import json

from .portfolio_scope import SHARED_SOURCES
from .storage import connect

PRIVATE_EVIDENCE_SOURCES = frozenset({"operations-group", "synthetic-telemetry", "farm-topology"})

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversation_source_uses (
    message_id TEXT PRIMARY KEY REFERENCES conversation_turns(id),
    sources TEXT NOT NULL
);
"""


def permitted_sources_sql(message, workspace, conversation):
    return f"""NOT EXISTS (
        SELECT 1 FROM conversation_source_uses used JOIN json_each(used.sources) source
        JOIN conversation_members member ON member.workspace_id = {workspace}
            AND member.conversation_id = {conversation} AND member.kind = 'human'
        JOIN demo_personas persona ON persona.workspace_id = member.workspace_id AND persona.id = member.member_id
        WHERE used.message_id = {message} AND NOT EXISTS (
            SELECT 1 FROM demo_grants grant_row WHERE grant_row.workspace_id = member.workspace_id
              AND grant_row.role = persona.role AND grant_row.task_id = 'farm-inspection'
              AND grant_row.source_id = source.value
        ) AND NOT EXISTS (
            SELECT 1 FROM snapshot_human_source_grants snapshot
            JOIN demo_grants topology ON topology.workspace_id = member.workspace_id AND topology.role = persona.role
                AND topology.task_id = 'farm-inspection' AND topology.source_id = 'farm-topology'
            WHERE snapshot.workspace_id = member.workspace_id AND snapshot.identity = member.member_id
              AND snapshot.source_key = source.value
        )
    )"""


def permitted_run_sources_sql(message):
    return f"""NOT EXISTS (
        SELECT 1 FROM conversation_source_uses used JOIN json_each(used.sources) source
        WHERE used.message_id = {message} AND source.value GLOB 'snapshot-*' AND NOT EXISTS (
            SELECT 1 FROM snapshot_run_receipts receipt WHERE receipt.root_id = ? AND receipt.source_key = source.value
        )
    )"""


def source_uses(db, message_id):
    row = db.execute("SELECT sources FROM conversation_source_uses WHERE message_id = ?", (message_id,)).fetchone()
    return set(json.loads(row[0])) if row else set()


def record_sources(db, message_id, sources):
    combined = source_uses(db, message_id) | sources
    db.execute("""
        INSERT INTO conversation_source_uses VALUES (?, ?)
        ON CONFLICT(message_id) DO UPDATE SET sources = excluded.sources
        WHERE conversation_source_uses.sources <> excluded.sources
    """, (message_id, json.dumps(sorted(combined))))


def tool_sources(operation, data):
    if operation == "read_portfolio_record":
        return set(SHARED_SOURCES)
    if operation == "get_case_evidence" and data.get("case_id"):
        return {"synthetic-telemetry"}
    if operation == "get_private_evidence":
        return set(PRIVATE_EVIDENCE_SOURCES)
    if operation == "get_farm_context":
        return {"farm-topology", *(item["source_id"] for item in data.get("observations", []))}
    return set()


def backfill(path):
    """Protect old outputs using archived tool results and possible prior context.

    Earlier provider receipts did not retain the selected prompt tail. For those
    turns only, inherit earlier dependencies in the same role and replay.
    """
    with connect(path) as db, db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("""
            SELECT c.rowid AS sequence, c.* FROM conversation_turns c
            JOIN case_tasks t ON t.id = c.task_id AND t.kind = 'group_chat'
            WHERE NOT EXISTS (SELECT 1 FROM conversation_source_uses u WHERE u.message_id = c.id)
            ORDER BY c.rowid
        """).fetchall()
        for row in rows:
            if db.execute("SELECT 1 FROM portfolio_records WHERE task_id = ?", (row["task_id"],)).fetchone():
                record_sources(db, row["id"], set(SHARED_SOURCES))
                continue
            sources = set()
            receipts = db.execute("""
                SELECT a.record FROM platform_roots r JOIN platform_tool_attempts a ON a.root_id = r.id
                WHERE r.task_id = ? AND json_extract(a.record, '$.status') = 'ok'
            """, (row["task_id"],)).fetchall()
            if row["reply"] or receipts:
                sources.update(item[0] for item in db.execute("""
                    SELECT DISTINCT source.value FROM conversation_turns prior
                    JOIN conversation_source_uses used ON used.message_id = prior.id JOIN json_each(used.sources) source
                    WHERE prior.workspace_id = ? AND prior.conversation_id = ? AND prior.audience = ?
                      AND prior.run_id = ? AND prior.context_epoch = ? AND prior.recipient_id = ? AND prior.rowid < ?
                """, tuple(row[key] for key in (
                    "workspace_id", "conversation_id", "audience", "run_id", "context_epoch", "recipient_id", "sequence",
                ))))
            for receipt in receipts:
                tool = json.loads(receipt[0])
                sources.update(tool_sources(tool["operation"], tool.get("evidence") or {}))
            record_sources(db, row["id"], sources)


def group_access_stamp(db, scope):
    """Compare current membership and grants without sending either over SSE."""
    audience = tuple(map(tuple, db.execute("""
        SELECT m.conversation_id, m.member_id, g.source_id FROM conversation_members m
        LEFT JOIN demo_personas p ON p.workspace_id = m.workspace_id AND p.id = m.member_id
        LEFT JOIN demo_grants g ON g.workspace_id = p.workspace_id AND g.role = p.role
          AND g.task_id = 'farm-inspection'
        WHERE m.workspace_id = ? AND m.kind = 'human' AND EXISTS (
            SELECT 1 FROM conversation_members viewer
            WHERE viewer.workspace_id = m.workspace_id AND viewer.conversation_id = m.conversation_id
              AND viewer.member_id = ? AND viewer.kind = 'human'
        )
        ORDER BY m.conversation_id, m.member_id, g.source_id
    """, (scope.workspace_id, scope.persona.id))))
    sources = tuple(map(tuple, db.execute("""
        SELECT current.identity, current.source_id, current.asset_id, current.role, current.generation,
            connector.configuration_revision, connector.revision
        FROM snapshot_authorities current
        JOIN snapshot_authorities viewer ON viewer.source_id = current.source_id
            AND viewer.asset_id = current.asset_id AND viewer.role = current.role AND viewer.identity = ?
        JOIN snapshot_connectors connector ON connector.id = current.source_id
        JOIN snapshot_ingestions ingestion ON ingestion.source_id = connector.id
            AND ingestion.configuration_revision = connector.configuration_revision
        WHERE connector.workspace_id = ? AND connector.enabled = 1 AND connector.removed = 0
            AND current.identity IN ('alice', 'bob')
        ORDER BY current.identity, current.source_id, current.asset_id, current.role
    """, (scope.persona.id, scope.workspace_id))))
    return audience, sources
