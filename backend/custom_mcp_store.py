"""Custom source lifecycle over the connector registry and authority generations."""

import json
import os
import re
import stat
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from . import connector_store as registry
from .connector_contracts import READ_METER, ConnectorError, ConnectorFailure, MCPConfig, MCPSetup
from .custom_mcp_contracts import DEMO_ASSET, SERVER_NAME, SERVER_VERSION, MCPConnector, MCPTest
from .custom_mcp_protocol import approved_endpoint, read_meter


def secret_path(path, ref):
    return Path(path).parent / ".connector-secrets" / ref


def load_secret(path, ref):
    if not ref or not re.fullmatch(r"[a-f0-9]{32}", ref):
        return None
    try:
        with os.fdopen(os.open(secret_path(path, ref), os.O_RDONLY | os.O_NOFOLLOW), encoding="ascii") as file:
            if stat.S_IMODE(os.fstat(file.fileno()).st_mode) != 0o600:
                return None
            value = file.read(513)
            return value if valid_secret(value) else None
    except (OSError, UnicodeError):
        return None


def valid_secret(value):
    return bool(value and len(value) <= 512 and all("!" <= char <= "~" for char in value))


class SecretChanges:
    def __init__(self, path):
        self.path = path
        self.created = []
        self.retired = []

    def replace(self, old, value):
        if old:
            self.retired.append(old)
        if value is None:
            return None
        ref = uuid4().hex
        location = secret_path(self.path, ref)
        try:
            location.parent.mkdir(mode=0o700, exist_ok=True)
            with os.fdopen(os.open(location, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as file:
                self.created.append(ref)
                os.fchmod(file.fileno(), 0o600)
                file.write(value)
                file.flush()
                os.fsync(file.fileno())
        except OSError:
            raise ConnectorError(503, "secret_storage", "The backend could not save the source credential.") from None
        return ref


@contextmanager
def secret_changes(path):
    changes = SecretChanges(path)
    try:
        yield changes
    except BaseException:
        for ref in changes.created:
            secret_path(path, ref).unlink(missing_ok=True)
        raise
    else:
        for ref in changes.retired:
            secret_path(path, ref).unlink(missing_ok=True)


def source_details(db, source_id):
    return db.execute("SELECT * FROM custom_mcp_configurations WHERE source_id = ?", (source_id,)).fetchone()


def serialize(db, row):
    details = source_details(db, row["id"])
    config = MCPConfig.model_validate_json(row["config"])
    tested = MCPTest.model_validate_json(row["test_result"]) if row["test_result"] else None
    issue = ConnectorFailure.model_validate_json(details["runtime_issue"]) if details["runtime_issue"] else None
    return MCPConnector(
        id=row["id"], name=config.name, config=config, revision=row["revision"],
        configuration_revision=row["configuration_revision"], enabled=bool(row["enabled"]),
        health="failed" if issue or (tested and not tested.passed) else "healthy" if tested else "untested",
        capabilities=json.loads(details["capabilities"]), resources=json.loads(row["resources"]),
        grants=json.loads(row["grants"]), last_test=tested, runtime_issue=issue,
    )


def configure(secrets, setup, current=None, ref=None):
    if not isinstance(setup, MCPSetup):
        raise ConnectorError(422, "invalid_source_type", "Use a Streamable HTTP configuration for this connector.")
    config = MCPConfig.model_validate(setup.model_dump(exclude={"secret"}))
    if not approved_endpoint(config.endpoint):
        raise ConnectorError(422, "endpoint_not_configured", "Use the backend-approved HTTPS meter endpoint or configured local demo URL.")
    secret = setup.secret.get_secret_value() if setup.secret is not None else None
    if (secret is not None and not valid_secret(secret)) or (secret and config.auth == "none"):
        raise ConnectorError(422, "invalid_credential", "Enter a single printable credential for the selected authentication mode.")
    same_auth = current and (config.endpoint, config.auth) == (current.endpoint, current.auth)
    effective_secret = secret if secret is not None else load_secret(secrets.path, ref) if same_auth else None
    if config.auth != "none" and not effective_secret:
        raise ConnectorError(422, "credential_required", "Supply the credential for this endpoint and authentication mode.")
    if effective_secret and any(effective_secret in val for val in (config.name, config.endpoint)):
        raise ConnectorError(422, "invalid_credential", "Keep the credential in the write-only credential field.")
    changed = not same_auth or secret is not None
    if changed:
        ref = secrets.replace(ref, secret)
    return config, ref, changed


def create(db, workspace, setup, secrets):
    config, ref, _ = configure(secrets, setup)
    source_id = registry.create_row(db, workspace, config, "mcp")
    db.execute("INSERT INTO custom_mcp_configurations(source_id, secret_ref) VALUES (?, ?)", (source_id, ref))
    return serialize(db, registry.require_source(db, workspace, source_id))


def edit(db, workspace, source_id, command, secrets):
    row = registry.require_source(db, workspace, source_id)
    registry.expect_revision(row, command.revision)
    current = serialize(db, row)
    if command.replace_snapshot:
        raise ConnectorError(422, "invalid_source_type", "This source is a Streamable HTTP connector.")
    ref = source_details(db, source_id)["secret_ref"]
    config, changed = current.config, False
    if command.config is not None:
        config, ref, changed = configure(secrets, command.config, config, ref)
    test = None if changed else current.last_test
    passed = test is not None and test.passed
    enabled = command.enabled if command.enabled is not None else current.enabled and not changed
    capabilities = command.capabilities if command.capabilities is not None else ([] if changed else current.capabilities)
    resources = command.resources if command.resources is not None else ([] if changed else current.resources)
    grants = command.grants if command.grants is not None else ([] if changed else current.grants)
    if enabled and (not passed or (not current.enabled and current.runtime_issue)):
        raise ConnectorError(409, "test_required", "Pass the bounded connection Test before enabling this configuration.")
    if any(capability != READ_METER for capability in capabilities):
        raise ConnectorError(422, "unsupported_capability", "This connector supports only the reviewed meter read.")
    if capabilities and not passed:
        raise ConnectorError(422, "unsupported_capability", "Select only a capability reviewed by a successful Test.")
    registry.validate_access(resources, grants, passed, test.discovered_assets if test else [])
    if enabled and not current.enabled and not (capabilities and resources and grants):
        raise ConnectorError(409, "access_required", "Select the reviewed read, its asset and at least one agent identity.")
    db.execute("""
        UPDATE snapshot_connectors SET revision = revision + 1, configuration_revision = configuration_revision + ?,
            config = ?, enabled = ?, test_result = ?, resources = ?, grants = ? WHERE id = ?
    """, (int(changed), config.model_dump_json(), enabled, test.model_dump_json() if test else None,
          json.dumps(resources), json.dumps([grant.model_dump() for grant in grants]), source_id))
    db.execute("""
        UPDATE custom_mcp_configurations SET secret_ref = ?, capabilities = ?,
            runtime_issue = CASE WHEN ? THEN NULL ELSE runtime_issue END WHERE source_id = ?
    """, (ref, json.dumps(capabilities), changed, source_id))
    registry.grants_for(db, source_id, resources, grants, enabled and bool(capabilities))
    return serialize(db, registry.require_source(db, workspace, source_id))


def remove(db, workspace, source_id, revision, secrets):
    registry.remove(db, workspace, source_id, revision)
    secrets.replace(source_details(db, source_id)["secret_ref"], None)
    db.execute("UPDATE custom_mcp_configurations SET secret_ref = NULL WHERE source_id = ?", (source_id,))


async def probe(path, row, ref):
    config = MCPConfig.model_validate_json(row["config"])
    result = MCPTest(revision=row["revision"] + 1, configuration_revision=row["configuration_revision"],
                     tested_at=datetime.now(UTC), passed=False)
    try:
        protocol, capabilities, reading = await read_meter(config, load_secret(path, ref))
        return result.model_copy(update={
            "protocol": protocol, "capabilities": capabilities, "passed": reading is not None,
            "server_name": SERVER_NAME, "server_version": SERVER_VERSION,
            "discovered_assets": [DEMO_ASSET] if reading else [],
            "issue": None if reading else ConnectorFailure(code="unsupported_capability", detail=(
                "The listener did not advertise the exact reviewed meter capability and schema.")),
        })
    except ConnectorError as exc:
        return result.model_copy(update={"issue": ConnectorFailure(code=exc.code, detail=str(exc))})


def save_test(db, workspace, source_id, result):
    row = registry.require_source(db, workspace, source_id)
    registry.expect_revision(row, result.revision - 1)
    db.execute("UPDATE snapshot_connectors SET revision = ?, test_result = ?, enabled = ? WHERE id = ?",
               (result.revision, result.model_dump_json(), bool(row["enabled"] and result.passed), source_id))
    db.execute("UPDATE custom_mcp_configurations SET runtime_issue = NULL WHERE source_id = ?", (source_id,))
    if not result.passed:
        # Require a fresh explicit capability selection after an incompatible or failed test.
        db.execute("UPDATE custom_mcp_configurations SET capabilities = '[]' WHERE source_id = ?", (source_id,))
        registry.grants_for(db, source_id, [], [], False)


def save_runtime_issue(db, source_id, exc):
    data = ConnectorFailure(code=exc.code, detail=str(exc)).model_dump_json() if exc else None
    change = db.execute("UPDATE custom_mcp_configurations SET runtime_issue = ? WHERE source_id = ? AND runtime_issue IS NOT ?",
                        (data, source_id, data))
    if change.rowcount:
        db.execute("UPDATE snapshot_connectors SET revision = revision + 1 WHERE id = ?", (source_id,))
