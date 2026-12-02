"""Scoped remote read and provenance guard for the Solar MCP adapter."""

import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

from .connector_contracts import ConnectorError, MCPConfig
from .connector_reads import receipt_is_current
from .connector_store import source_row
from .custom_mcp_contracts import READ_CUSTOM, MCPEvidence
from .custom_mcp_protocol import failure, read_meter
from .custom_mcp_store import load_secret, save_runtime_issue, source_details
from .operations_access import conversation_humans, origin_caller_sql, record_sources
from .operations_tasks import require_active
from .platform_config import DiagnosisHalt
from .storage import connect

READ_PINNED_CUSTOM = "get_custom_meter_evidence"
EVIDENCE_PREFIX = "mcp-reading-"


def require_receipt(db, workspace, root_id, role, asset, source):
    receipts = db.execute("""
        SELECT * FROM snapshot_run_receipts
        WHERE root_id = ? AND role = ? AND asset_id = ? AND source_id GLOB 'mcp-*'
          AND (? IS NULL OR source_id = ?) ORDER BY source_id LIMIT 2
    """, (root_id, role, asset, source, source)).fetchall()
    if not receipts:
        raise DiagnosisHalt("out_of_scope", "The endpoint or asset is outside this task's original meter grant.")
    if len(receipts) > 1:
        raise DiagnosisHalt("source_required", "Specify a custom meter source ID when multiple sources are granted.")
    receipt = receipts[0]
    if not receipt_is_current(db, workspace, receipt):
        raise DiagnosisHalt("source_revoked", "The original meter grant changed. Start a new authorized request.")
    return receipt


def scoped_receipt(db, scope, asset, source):
    receipt = require_receipt(db, scope.workspace_id, scope.root_id, scope.agent_id, asset, source)
    if not audience_matches(db, scope.workspace_id, scope.conversation_id, receipt):
        raise DiagnosisHalt("source_revoked", "The conversation audience changed after the meter grant was pinned.")
    return receipt


def audience_matches(db, workspace, conversation, receipt):
    return conversation_humans(db, workspace, conversation) == json.loads(receipt["authorities"]).keys()


async def retrieve(path, scope, args, check_time):
    def current(db):
        check_time()
        require_active(db, scope)
        return scoped_receipt(db, scope, args.asset_id, source_id)

    source_id = args.source_id
    with connect(path) as db, db:
        db.execute("BEGIN")
        receipt = current(db)
        source_id = receipt["source_id"]
        source = source_row(db, scope.workspace_id, source_id)
        ref = source_details(db, source_id)["secret_ref"]
        config = MCPConfig.model_validate_json(source["config"])

    async def watchdog():
        while True:
            await asyncio.sleep(0.1)
            with connect(path) as db, db:
                db.execute("BEGIN")
                current(db)

    # The Solar MCP ASGI request owns this exchange. Watching the trusted
    # scope also cancels the upstream socket if an inner SDK task is still alive.
    exchange = asyncio.create_task(read_meter(config, load_secret(path, ref)))
    monitor = asyncio.create_task(watchdog())
    issue = None
    try:
        done, _ = await asyncio.wait((monitor, exchange), return_when=asyncio.FIRST_COMPLETED)
        if monitor in done:
            monitor.result()
        try:
            protocol, _capabilities, reading = exchange.result()
            if reading is None:
                raise failure("unsupported_capability")
        except ConnectorError as exc:
            issue = exc
        with connect(path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            current(db)
            save_runtime_issue(db, source_id, issue)
        if issue:
            raise issue
    except DiagnosisHalt as exc:
        if exc.code == "source_revoked":
            raise ConnectorError(403, "source_revoked", "The grant changed during the upstream read. Its result is unconfirmed.") from None
        raise
    finally:
        monitor.cancel()
        if not exchange.done():
            exchange.cancel()
        await asyncio.gather(monitor, exchange, return_exceptions=True)

    return MCPEvidence(
        **reading.model_dump(), id=EVIDENCE_PREFIX + uuid4().hex, source_id=source_id,
        configuration_revision=receipt["configuration_revision"], protocol=protocol, retrieved_at=datetime.now(UTC),
    ).model_dump(mode="json")


def commit_evidence(db, scope, data):
    receipt = scoped_receipt(db, scope, data["asset_id"], data["source_id"])
    source_key = receipt["source_key"]
    db.execute("INSERT INTO custom_mcp_evidence VALUES (?, ?, ?, ?)",
               (data["id"], source_key, scope.message_id, MCPEvidence.model_validate(data).model_dump_json()))
    record_sources(db, scope.message_id, {source_key})


def exact(db, workspace, persona, evidence_id, *, conversation=None):
    # This artifact depends on the grant that produced the observation. The
    # conversation separately checks dependencies from subsequent consultation.
    row = db.execute("""
        SELECT receipt.*, e.message_id, e.record, origin.conversation_id
        FROM custom_mcp_evidence e JOIN conversation_turns origin ON origin.id = e.message_id
        JOIN snapshot_run_receipts receipt ON receipt.root_id = origin.task_id
          AND receipt.source_key = e.source_key AND receipt.role = origin.recipient_id
        JOIN replay_clock clock ON clock.workspace_id = origin.workspace_id
          AND clock.run_id = origin.run_id AND clock.context_epoch = origin.context_epoch
        JOIN conversation_members member ON member.workspace_id = origin.workspace_id
          AND member.conversation_id = origin.conversation_id AND member.kind = 'human'
        WHERE e.id = ? AND origin.workspace_id = ? AND member.member_id = ?
          AND (? IS NULL OR origin.conversation_id = ?) AND
    """ + origin_caller_sql("origin"),
        (evidence_id, workspace, persona, conversation, conversation)).fetchone()
    if (row and audience_matches(db, workspace, row["conversation_id"], row)
            and receipt_is_current(db, workspace, row)):
        return row
    return None


def consultation_evidence(db, scope, recipient, evidence_id):
    row = exact(db, scope.workspace_id, scope.caller_id, evidence_id, conversation=scope.conversation_id)
    if not row:
        raise DiagnosisHalt("evidence_scope", "This meter evidence is unavailable in the original audience and replay.")
    reading = MCPEvidence.model_validate_json(row["record"])
    sender = scoped_receipt(db, scope, reading.asset_id, reading.source_id)
    receiver = require_receipt(db, scope.workspace_id, scope.tool_tree_id, recipient, reading.asset_id, reading.source_id)
    return reading.model_dump(mode="json"), sender["source_key"], receiver["source_key"], row["message_id"]
