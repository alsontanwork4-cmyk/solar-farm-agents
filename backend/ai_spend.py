"""Shared real-AI reservations. Simulated work never enters this ledger."""

from datetime import UTC, datetime

from .platform_config import DiagnosisHalt, PlatformLimits

AI_SPEND_SCHEMA = """
CREATE TABLE IF NOT EXISTS workspace_ai_requests (
    workspace_id TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    number INTEGER NOT NULL,
    utc_day TEXT NOT NULL,
    pricing_version TEXT NOT NULL,
    reserved INTEGER NOT NULL,
    accounted INTEGER NOT NULL,
    usage_confirmed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (workspace_id, execution_id, number)
);
CREATE INDEX IF NOT EXISTS workspace_ai_requests_day ON workspace_ai_requests(workspace_id, utc_day);
"""


def workspace_spent(db, workspace_id: str, day: str) -> int:
    return db.execute("""
        SELECT coalesce(sum(accounted), 0) FROM workspace_ai_requests WHERE workspace_id = ? AND utc_day = ?
    """, (workspace_id, day)).fetchone()[0]


def reserve_workspace(db, workspace_id, execution_id, number, limits: PlatformLimits, amount, now: datetime):
    day = now.astimezone(UTC).date().isoformat()
    if amount > limits.workspace_microusd - workspace_spent(db, workspace_id, day):
        raise DiagnosisHalt("workspace_limit", "The next request would exceed today's workspace AI allowance.")
    db.execute("INSERT INTO workspace_ai_requests VALUES (?, ?, ?, ?, ?, ?, ?, 0)", (
        workspace_id, execution_id, number, day, limits.pricing_stamp, amount, amount,
    ))


def settle_workspace(db, workspace_id, execution_id, number, accounted):
    db.execute("""
        UPDATE workspace_ai_requests SET accounted = ?, usage_confirmed = 1
        WHERE workspace_id = ? AND execution_id = ? AND number = ?
    """, (accounted, workspace_id, execution_id, number))


def accounted_usage(limits, input_tokens, output_tokens, total_tokens):
    if (input_tokens is None or input_tokens <= 0 or output_tokens is None or output_tokens < 0
            or total_tokens != input_tokens + output_tokens):
        return None
    return input_tokens * limits.input_usd_per_million + output_tokens * limits.output_usd_per_million
