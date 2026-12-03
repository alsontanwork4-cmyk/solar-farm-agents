"""One access policy for the farm, exact evidence and run-scoped MCP reads."""

import json
from datetime import UTC, datetime

from .connector_contracts import SnapshotEvidence, SnapshotToolRead
from .connector_store import ConnectorError, observation, source_row

AUTHORITY_SQL = """
    SELECT a.*, c.configuration_revision, c.revision FROM snapshot_authorities a
    JOIN snapshot_connectors c ON c.id = a.source_id
    WHERE c.workspace_id = ? AND c.enabled = 1 AND c.removed = 0
"""


def persona_has_topology(db, workspace, identity):
    return db.execute("""
        SELECT 1 FROM demo_personas p JOIN demo_grants g ON g.workspace_id = p.workspace_id AND g.role = p.role
        WHERE p.workspace_id = ? AND p.id = ? AND g.task_id = 'farm-inspection' AND g.source_id = 'farm-topology'
    """, (workspace, identity)).fetchone() is not None


def allow_persona(db, scope):
    return persona_has_topology(db, scope.workspace_id, scope.persona.id)


def allowed_asset(db, scope, source_id, asset_id):
    return db.execute(AUTHORITY_SQL + " AND a.identity = ? AND a.source_id = ? AND a.asset_id = ?",
                      (scope.workspace_id, scope.persona.id, source_id, asset_id)).fetchone() is not None


def exact(db, scope, evidence_id):
    if not allow_persona(db, scope):
        return None
    row = db.execute("""
        SELECT source_id, asset_id, record FROM snapshot_observations WHERE id = ? AND committed = 1
    """, (evidence_id,)).fetchone()
    if not row or not allowed_asset(db, scope, row["source_id"], row["asset_id"]):
        return None
    return observation(row["record"], datetime.now(UTC))


def asset_summary(db, scope, asset_id):
    if not allow_persona(db, scope):
        return []
    return [observation(row["record"], datetime.now(UTC)) for row in db.execute("""
        SELECT o.record FROM snapshot_observations o JOIN snapshot_connectors c ON c.id = o.source_id
        WHERE o.asset_id = ? AND o.committed = 1 AND o.configuration_revision = c.configuration_revision
          AND c.workspace_id = ? AND c.enabled = 1 AND c.removed = 0
          AND EXISTS (SELECT 1 FROM snapshot_authorities a WHERE a.identity = ?
              AND a.source_id = c.id AND a.asset_id = o.asset_id)
        ORDER BY o.measured_at DESC, o.id LIMIT 12
    """, (asset_id, scope.workspace_id, scope.persona.id))]


def require_available(db, workspace, source_id):
    source = source_row(db, workspace, source_id)
    if not source or not source["enabled"]:
        raise ConnectorError(404, "source_unavailable", "This snapshot connector is disabled, removed or unavailable.")
    if not db.execute("""
        SELECT 1 FROM snapshot_ingestions WHERE source_id = ? AND configuration_revision = ?
    """, (source_id, source["configuration_revision"])).fetchone():
        raise ConnectorError(404, "source_unavailable", "The configured snapshot has no committed ingestion.")
    return source


def window(db, revision, request):
    if request.start and request.end and request.start >= request.end:
        raise ConnectorError(422, "invalid_interval", "The interval start must precede its end.")
    sql = """
        SELECT record FROM snapshot_observations WHERE source_id = ? AND asset_id = ?
          AND configuration_revision = ? AND committed = 1
    """
    params = [request.source_id, request.asset_id, revision]
    for boundary, clause in ((request.start, " AND measured_at >= ?"), (request.end, " AND measured_at < ?")):
        if boundary is not None:
            try:
                params.append(boundary.astimezone(UTC).isoformat(timespec="microseconds"))
            except OverflowError as exc:
                raise ConnectorError(422, "invalid_interval", "Use interval boundaries inside the UTC date range.") from exc
            sql += clause
    rows = db.execute(sql + " ORDER BY measured_at DESC, id LIMIT ?", (*params, request.limit + 1)).fetchall()
    now = datetime.now(UTC)
    return SnapshotEvidence(
        source_id=request.source_id, asset_id=request.asset_id, start=request.start, end=request.end,
        truncated=len(rows) > request.limit, observations=[observation(row["record"], now) for row in rows[:request.limit]],
    )


def read_for_persona(db, scope, request):
    if not allow_persona(db, scope):
        raise ConnectorError(403, "out_of_scope", "This demo persona has no farm topology grant.")
    source = require_available(db, scope.workspace_id, request.source_id)
    if not allowed_asset(db, scope, request.source_id, request.asset_id):
        raise ConnectorError(403, "out_of_scope", "This asset is outside the persona's selected snapshot grants.")
    return window(db, source["configuration_revision"], request)


def snapshot_run_grants(db, root_id, workspace, role, identities, asset_id):
    """Freeze only authorities granted to every identity at the assigned asset or its descendants."""
    db.executemany("INSERT INTO snapshot_run_receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        (root_id, f"{source}:{asset}:{agent}", source, asset, agent, config_revision, revision, json.dumps(generations))
        for (source, asset, agent, config_revision, revision), generations
        in snapshot_scope_grants(db, workspace, role, identities, asset_id)
    ])


def snapshot_scope_grants(db, workspace, role, identities, asset_id):
    """Resolve the same audience and initial role scope for a root or its profile."""
    if not identities or any(identity != "farm-service" and not persona_has_topology(db, workspace, identity)
                             for identity in identities):
        return []
    params = (workspace, asset_id, json.dumps(identities))
    rows = db.execute(AUTHORITY_SQL + """
        AND (a.asset_id IN (
            WITH RECURSIVE scoped(id) AS (
                SELECT id FROM assets WHERE id = ?
                UNION ALL
                SELECT assets.id FROM assets JOIN scoped ON assets.parent_id = scoped.id
            ) SELECT id FROM scoped
        ) OR a.source_id GLOB 'tool-*') AND a.identity IN (SELECT value FROM json_each(?))
        ORDER BY a.source_id, a.asset_id, a.identity
    """, params)
    grouped = {}
    for row in rows:
        key = (row["source_id"], row["asset_id"], row["role"], row["configuration_revision"], row["revision"])
        grouped.setdefault(key, {})[row["identity"]] = row["generation"]
    audience = set(identities)
    # Pin potential specialists only on resource pairs the initiating role can read.
    parent_resources = {(source, asset) for (source, asset, agent, _, _), grants in grouped.items()
                        if agent == role and grants.keys() == audience}
    return [(key, grants) for key, grants in grouped.items()
            if key[:2] in parent_resources and grants.keys() == audience]


def run_has_snapshots(db, root_id, role):
    return db.execute("SELECT 1 FROM snapshot_run_receipts WHERE root_id = ? AND role = ? AND source_id GLOB 'snapshot-*' LIMIT 1",
                      (root_id, role)).fetchone() is not None


def meter_run_receipts(db, root_id, role):
    return db.execute("""
        SELECT * FROM snapshot_run_receipts WHERE root_id = ? AND role = ? AND source_id GLOB 'mcp-*'
    """, (root_id, role)).fetchall()


def tool_run_receipts(db, root_id, role):
    """Farm-wide remote MCP grants pinned when this task started."""
    return db.execute("""
        SELECT * FROM snapshot_run_receipts WHERE root_id = ? AND role = ? AND source_id GLOB 'tool-*' ORDER BY source_id
    """, (root_id, role)).fetchall()


def receipt_is_current(db, workspace, receipt):
    generations = json.loads(receipt["authorities"])
    current = {row["identity"]: row["generation"] for row in db.execute(AUTHORITY_SQL + """
        AND a.source_id = ? AND a.asset_id = ? AND a.role = ? AND c.configuration_revision = ?
          AND a.identity IN (SELECT value FROM json_each(?))
    """, (workspace, receipt["source_id"], receipt["asset_id"], receipt["role"],
          receipt["configuration_revision"], json.dumps(list(generations))))}
    return generations == current and all(identity == "farm-service" or persona_has_topology(db, workspace, identity)
                                          for identity in generations)


def run_evidence(db, workspace, root_id, role, request):
    if request.source_id is None:
        receipts = db.execute("""
            SELECT * FROM snapshot_run_receipts WHERE root_id = ? AND role = ? AND asset_id = ?
                AND source_id GLOB 'snapshot-*' ORDER BY source_id
        """, (root_id, role, request.asset_id))
        available = []
        for receipt in receipts:
            if receipt_is_current(db, workspace, receipt):
                available.append(receipt)
            if len(available) > request.limit:
                break
        if not available:
            raise ConnectorError(404, "source_unavailable", "No currently granted snapshot is available for this asset.")
        selected = available[:request.limit]
        data = [{
            "source_id": item["source_id"], "name": json.loads(source_row(db, workspace, item["source_id"])["config"])["name"],
            "configuration_revision": item["configuration_revision"],
        } for item in selected]
        return {"asset_id": request.asset_id, "sources": data, "truncated": len(available) > request.limit}, {
            item["source_key"] for item in selected
        }
    receipt = db.execute("""
        SELECT * FROM snapshot_run_receipts WHERE root_id = ? AND role = ? AND source_id = ? AND asset_id = ?
    """, (root_id, role, request.source_id, request.asset_id)).fetchone()
    if receipt is None:
        raise ConnectorError(403, "out_of_scope", "The source or asset was outside this task's original snapshot grant.")
    source = require_available(db, workspace, request.source_id)
    if not receipt_is_current(db, workspace, receipt):
        raise ConnectorError(403, "source_revoked", "This task's snapshot grant changed. Start a new authorized request.")
    if request.evidence_id:
        row = db.execute("""
            SELECT record FROM snapshot_observations WHERE id = ? AND source_id = ? AND asset_id = ? AND committed = 1
        """, (request.evidence_id, request.source_id, request.asset_id)).fetchone()
        if row is None:
            raise ConnectorError(404, "evidence_unavailable", "No committed reading matches this source, asset and evidence ID.")
        result = SnapshotEvidence(
            source_id=request.source_id, asset_id=request.asset_id, truncated=False,
            observations=[observation(row["record"], datetime.now(UTC))],
        )
    else:
        result = window(db, source["configuration_revision"], request)
    return result.model_dump(mode="json"), {receipt["source_key"]}


def consultation_snapshot(db, workspace, parent_id, parent_role, origin_id, recipient_role, evidence_id):
    row = db.execute("""
        SELECT source_id, asset_id FROM snapshot_observations WHERE id = ? AND committed = 1
    """, (evidence_id,)).fetchone()
    if not row:
        raise ConnectorError(404, "evidence_unavailable", "This snapshot evidence ID is unavailable.")
    request = SnapshotToolRead(source_id=row["source_id"], asset_id=row["asset_id"], evidence_id=evidence_id)
    data, parent_sources = run_evidence(db, workspace, parent_id, parent_role, request)
    _, recipient_sources = run_evidence(db, workspace, origin_id, recipient_role, request)
    return data, parent_sources, recipient_sources


def inherited_snapshot_versions(db, origin_id, sources):
    return [tuple(row) for row in db.execute("""
        SELECT source_key, configuration_revision, authorities FROM snapshot_run_receipts
        WHERE root_id = ? AND source_key IN (SELECT value FROM json_each(?))
        ORDER BY source_key
    """, (origin_id, json.dumps(sorted(sources))))]


def pin_consultation_snapshots(db, child_id, origin_id, role, sources):
    db.execute("""
        INSERT INTO snapshot_run_receipts
        SELECT ?, source_key, source_id, asset_id, role, configuration_revision, connector_revision, authorities
        FROM snapshot_run_receipts WHERE root_id = ? AND role = ?
            AND source_key IN (SELECT value FROM json_each(?))
    """, (child_id, origin_id, role, json.dumps(sorted(sources))))


def used_snapshots_current(db, workspace, root_id, sources):
    for source in sources:
        if source.startswith(("snapshot-", "mcp-", "supabase-", "media-", "tool-")):
            receipt = db.execute("SELECT * FROM snapshot_run_receipts WHERE root_id = ? AND source_key = ?",
                                 (root_id, source)).fetchone()
            if receipt is None or not receipt_is_current(db, workspace, receipt):
                return False
    return True
