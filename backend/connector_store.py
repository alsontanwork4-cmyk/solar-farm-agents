"""Durable registry, staged previews and immutable snapshot evidence."""

import json
from datetime import UTC, datetime
from uuid import uuid4

from .connector_contracts import (
    MAX_CONNECTORS, MAX_PREVIEW, ConnectorError, ImportedObservation, PreviewIssue, SimulatorConnector, SimulatorGrant,
    SnapshotConfig, SnapshotConnector, SnapshotIngestion, SnapshotPreview,
)
from .seed import FARM_ID
from .snapshot_import import preview
from .storage import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot_connectors (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    revision INTEGER NOT NULL,
    configuration_revision INTEGER NOT NULL,
    config TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    removed INTEGER NOT NULL DEFAULT 0,
    test_result TEXT,
    resources TEXT NOT NULL DEFAULT '[]',
    grants TEXT NOT NULL DEFAULT '[]'
);
CREATE TABLE IF NOT EXISTS snapshot_ingestions (
    source_id TEXT NOT NULL REFERENCES snapshot_connectors(id),
    configuration_revision INTEGER NOT NULL,
    record TEXT NOT NULL,
    PRIMARY KEY (source_id, configuration_revision)
);
CREATE TABLE IF NOT EXISTS snapshot_observations (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES snapshot_connectors(id),
    configuration_revision INTEGER NOT NULL,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    measured_at TEXT NOT NULL,
    committed INTEGER NOT NULL DEFAULT 0,
    record TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS snapshot_observations_by_asset
ON snapshot_observations(asset_id, committed, measured_at DESC, id);
CREATE TABLE IF NOT EXISTS snapshot_authorities (
    source_id TEXT NOT NULL REFERENCES snapshot_connectors(id),
    asset_id TEXT NOT NULL REFERENCES assets(id),
    role TEXT NOT NULL,
    identity TEXT NOT NULL,
    generation TEXT NOT NULL,
    PRIMARY KEY (source_id, asset_id, role, identity)
);
CREATE TABLE IF NOT EXISTS snapshot_run_receipts (
    root_id TEXT NOT NULL,
    source_key TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES snapshot_connectors(id),
    asset_id TEXT NOT NULL,
    role TEXT NOT NULL,
    configuration_revision INTEGER NOT NULL,
    connector_revision INTEGER NOT NULL,
    authorities TEXT NOT NULL,
    PRIMARY KEY (root_id, source_key)
);
CREATE VIEW IF NOT EXISTS snapshot_human_source_grants AS
SELECT c.workspace_id, a.identity, a.source_id || ':' || a.asset_id || ':' || a.role AS source_key
FROM snapshot_authorities a JOIN snapshot_connectors c ON c.id = a.source_id
WHERE c.enabled = 1 AND c.removed = 0 AND a.identity IN ('alice', 'bob');
CREATE TABLE IF NOT EXISTS custom_mcp_configurations (
    source_id TEXT PRIMARY KEY REFERENCES snapshot_connectors(id),
    secret_ref TEXT,
    capabilities TEXT NOT NULL DEFAULT '[]',
    runtime_issue TEXT
);
CREATE TABLE IF NOT EXISTS remote_mcp_configurations (
    source_id TEXT PRIMARY KEY REFERENCES snapshot_connectors(id),
    secret_ref TEXT,
    capabilities TEXT NOT NULL DEFAULT '[]',
    runtime_issue TEXT
);
CREATE TABLE IF NOT EXISTS custom_mcp_evidence (
    id TEXT PRIMARY KEY,
    source_key TEXT NOT NULL,
    message_id TEXT NOT NULL REFERENCES conversation_turns(id),
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS supabase_configurations (
    source_id TEXT PRIMARY KEY REFERENCES snapshot_connectors(id),
    secret_ref TEXT,
    runtime_issue TEXT
);
CREATE TABLE IF NOT EXISTS supabase_evidence (
    id TEXT PRIMARY KEY,
    source_key TEXT NOT NULL,
    message_id TEXT NOT NULL REFERENCES conversation_turns(id),
    record TEXT NOT NULL
);
"""

SIMULATOR = SimulatorConnector(resources=[FARM_ID], grants=[
    SimulatorGrant(role="farm_manager", reads=["Farm and case context", "Economics, budgets and job status"],
                   assigned_actions=[]),
    SimulatorGrant(role="platform_engineer", reads=["Telemetry, topology, weather and test evidence"],
                   assigned_actions=[]),
    SimulatorGrant(role="field_ops_manager", reads=["Scoped case evidence, procedures and inspection results"],
                   assigned_actions=["Simulated inspection", "Approved simulated maintenance"]),
])


def initialize(path):
    with connect(path) as db, db:
        db.executescript(SCHEMA)


def source_row(db, workspace, source_id):
    return db.execute("""
        SELECT * FROM snapshot_connectors WHERE id = ? AND workspace_id = ? AND removed = 0
    """, (source_id, workspace)).fetchone()


def require_source(db, workspace, source_id):
    row = source_row(db, workspace, source_id)
    if row is None:
        raise ConnectorError(404, "source_unavailable", "Select a configured connector.")
    return row


def expect_revision(row, revision, column="revision"):
    if row[column] != revision:
        raise ConnectorError(409, "stale_configuration", "Refresh the connector before retrying this change.")


def source_fields(db, row):
    ingestion = db.execute("""
        SELECT record FROM snapshot_ingestions WHERE source_id = ? ORDER BY configuration_revision DESC LIMIT 1
    """, (row["id"],)).fetchone()
    return {
        "resources": json.loads(row["resources"]),
        "grants": json.loads(row["grants"]),
        "ingestion": SnapshotIngestion.model_validate_json(ingestion["record"]) if ingestion else None,
    }


def serialize(db, row):
    test = SnapshotPreview.model_validate_json(row["test_result"]) if row["test_result"] else None
    config = SnapshotConfig.model_validate_json(row["config"])
    health = "untested" if test is None else "healthy" if test.passed else "failed"
    return SnapshotConnector(
        id=row["id"], revision=row["revision"], configuration_revision=row["configuration_revision"],
        name=config.name, kind=config.kind, config=config, enabled=bool(row["enabled"]), health=health,
        last_test=test, **source_fields(db, row),
    )


def registry(db, workspace, serializers, *, exclude=()):
    rows = db.execute("""
        SELECT * FROM snapshot_connectors WHERE workspace_id = ? AND removed = 0 ORDER BY rowid
    """, (workspace,))
    registered = [SIMULATOR]
    for row in rows:
        kind = row["id"].partition("-")[0]
        if kind not in exclude:
            registered.append(serializers.get(kind, serialize)(db, row))
    return registered


def create(db, workspace, config):
    source_id = create_row(db, workspace, config, "snapshot")
    return serialize(db, require_source(db, workspace, source_id))


def create_row(db, workspace, config, prefix):
    count = db.execute("""
        SELECT count(*) FROM snapshot_connectors WHERE workspace_id = ? AND removed = 0
    """, (workspace,)).fetchone()[0]
    if count >= MAX_CONNECTORS:
        raise ConnectorError(409, "connector_limit", f"Remove a connector before exceeding {MAX_CONNECTORS} active records.")
    source_id = f"{prefix}-{uuid4().hex}"
    db.execute("""
        INSERT INTO snapshot_connectors(id, workspace_id, revision, configuration_revision, config)
        VALUES (?, ?, 1, 1, ?)
    """, (source_id, workspace, config.model_dump_json()))
    return source_id


def validate_access(resources, grants, passed, discovered_assets):
    if len(set(resources)) != len(resources) or len({grant.role for grant in grants}) != len(grants) or any(
        len(set(grant.identities)) != len(grant.identities) for grant in grants
    ):
        raise ConnectorError(422, "ambiguous_access", "Select each resource, role and identity once.")
    if resources and (not passed or not set(resources) <= set(discovered_assets)):
        raise ConnectorError(422, "invalid_resources", "Select only asset IDs discovered in a successful test.")


def grants_for(db, source_id, resources, grants, enabled):
    desired = {(asset, grant.role, identity) for asset in resources for grant in grants for identity in grant.identities
               if enabled}
    current = {tuple(row) for row in db.execute("""
        SELECT asset_id, role, identity FROM snapshot_authorities WHERE source_id = ?
    """, (source_id,))}
    db.executemany("""
        DELETE FROM snapshot_authorities WHERE source_id = ? AND asset_id = ? AND role = ? AND identity = ?
    """, [(source_id, *authority) for authority in sorted(current - desired)])
    db.executemany("INSERT INTO snapshot_authorities VALUES (?, ?, ?, ?, ?)",
                   [(source_id, *authority, uuid4().hex) for authority in sorted(desired - current)])


def discard_staged(db, source_id):
    db.execute("DELETE FROM snapshot_observations WHERE source_id = ? AND committed = 0", (source_id,))


def edit(db, workspace, source_id, command, *, serializer=serialize, commit=None, discard=discard_staged):
    row = require_source(db, workspace, source_id)
    expect_revision(row, command.revision)
    current = serializer(db, row)
    config = command.config or current.config
    changed = config.model_dump(exclude={"name"}) != current.config.model_dump(exclude={"name"}) or command.replace_snapshot
    enabled = command.enabled if command.enabled is not None else current.enabled and not changed
    test = None if changed else current.last_test
    resources = command.resources if command.resources is not None else ([] if changed else current.resources)
    grants = command.grants if command.grants is not None else current.grants
    validate_access(resources, grants, test and test.passed, test.discovered_assets if test else [])
    if enabled:
        if not test or not test.passed:
            raise ConnectorError(409, "test_required", "Test a valid snapshot for this configuration first.")
        if not current.enabled and (not resources or not grants):
            raise ConnectorError(409, "access_required", "Select at least one previewed asset and one agent identity.")
        if current.ingestion is None or current.ingestion.configuration_revision != current.configuration_revision:
            (commit or commit_ingestion)(db, current, test)
    if changed:
        discard(db, source_id)
    db.execute("""
        UPDATE snapshot_connectors SET revision = revision + 1, configuration_revision = configuration_revision + ?,
            config = ?, enabled = ?, test_result = ?, resources = ?, grants = ? WHERE id = ?
    """, (int(changed), config.model_dump_json(), enabled, test.model_dump_json() if test else None,
          json.dumps(resources), json.dumps([grant.model_dump() for grant in grants]), source_id))
    grants_for(db, source_id, resources, grants, enabled)
    return serializer(db, require_source(db, workspace, source_id))


def commit_ingestion(db, current, test):
    result = db.execute("""
        UPDATE snapshot_observations SET committed = 1 WHERE source_id = ? AND configuration_revision = ?
    """, (current.id, current.configuration_revision))
    if result.rowcount != test.row_count:
        raise ConnectorError(409, "test_required", "Preview the snapshot again. Its staged observations are unavailable.")
    save_ingestion(db, current, test.row_count)


def save_ingestion(db, current, row_count):
    receipt = SnapshotIngestion(configuration_revision=current.configuration_revision,
                                committed_at=datetime.now(UTC), row_count=row_count)
    db.execute("INSERT INTO snapshot_ingestions VALUES (?, ?, ?)",
               (current.id, current.configuration_revision, receipt.model_dump_json()))


def test_snapshot(db, workspace, source_id, revision, payload, *, failure=None):
    row = require_source(db, workspace, source_id)
    expect_revision(row, revision)
    config_revision = row["configuration_revision"]
    current = serialize(db, row)
    now = datetime.now(UTC)
    ingested = current.ingestion and current.ingestion.configuration_revision == config_revision
    if ingested:
        if payload or failure:
            raise ConnectorError(409, "snapshot_committed", "Use Edit to start a new snapshot revision before uploading.")
        result = check_committed(db, row, current, now)
    else:
        if failure:
            result = SnapshotPreview(revision=row["revision"] + 1, configuration_revision=config_revision,
                                     tested_at=now, passed=False, row_count=0, issue_count=1, issues=[failure],
                                     observations=[], discovered_assets=[])
            observations = []
        else:
            assets = dict(db.execute("SELECT id, kind FROM assets").fetchall())
            result, observations = preview(payload, row, current.config, assets, now)
        db.execute("DELETE FROM snapshot_observations WHERE source_id = ? AND committed = 0", (source_id,))
        db.executemany("INSERT INTO snapshot_observations VALUES (?, ?, ?, ?, ?, 0, ?)", [
            (item.id, source_id, config_revision, item.asset_id, item.measured_at.isoformat(timespec="microseconds"),
             item.model_dump_json()) for item in observations
        ])
    db.execute("UPDATE snapshot_connectors SET revision = ?, test_result = ? WHERE id = ?",
               (result.revision, result.model_dump_json(), source_id))
    return result


def check_committed(db, row, current, now):
    records = db.execute("""
        SELECT record FROM snapshot_observations WHERE source_id = ? AND configuration_revision = ? AND committed = 1
        ORDER BY rowid LIMIT ?
    """, (row["id"], row["configuration_revision"], MAX_PREVIEW)).fetchall()
    available = db.execute("""
        SELECT count(*) FROM snapshot_observations WHERE source_id = ? AND configuration_revision = ? AND committed = 1
    """, (row["id"], row["configuration_revision"])).fetchone()[0]
    passed = available == current.ingestion.row_count
    issues = [] if passed else [PreviewIssue(code="source_unavailable", detail="Use Edit to upload a replacement snapshot.")]
    if not passed:
        db.execute("UPDATE snapshot_connectors SET enabled = 0 WHERE id = ?", (row["id"],))
        grants_for(db, row["id"], [], [], False)
    return current.last_test.model_copy(update={
        "revision": row["revision"] + 1, "tested_at": now, "passed": passed, "row_count": available,
        "observations": [observation(record["record"], now) for record in records],
        "issues": issues, "issue_count": len(issues),
    })


def remove(db, workspace, source_id, revision, *, discard=discard_staged):
    row = require_source(db, workspace, source_id)
    expect_revision(row, revision)
    grants_for(db, source_id, [], [], False)
    discard(db, source_id)
    db.execute("UPDATE snapshot_connectors SET enabled = 0, removed = 1, test_result = NULL WHERE id = ?", (source_id,))


def observation(record, now):
    item = ImportedObservation.model_validate_json(record)
    if item.quality == "good" and now >= item.fresh_until:
        return item.model_copy(update={"quality": "stale"})
    return item
