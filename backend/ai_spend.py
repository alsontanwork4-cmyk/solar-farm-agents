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
CREATE TABLE IF NOT EXISTS workspace_ai_daily_caps (
    workspace_id TEXT NOT NULL,
    utc_day TEXT NOT NULL,
    microusd INTEGER NOT NULL,
    PRIMARY KEY (workspace_id, utc_day)
);
CREATE TABLE IF NOT EXISTS workspace_ai_breaches (
    workspace_id TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    number INTEGER NOT NULL,
    PRIMARY KEY (workspace_id, execution_id, number),
    FOREIGN KEY (workspace_id, execution_id, number)
        REFERENCES workspace_ai_requests(workspace_id, execution_id, number)
);
"""


def workspace_spent(db, workspace_id: str, day: str) -> int:
    return db.execute("""
        SELECT coalesce(sum(accounted), 0) FROM workspace_ai_requests WHERE workspace_id = ? AND utc_day = ?
    """, (workspace_id, day)).fetchone()[0]


def workspace_cap(db, workspace_id, day, limits):
    row = db.execute("SELECT microusd FROM workspace_ai_daily_caps WHERE workspace_id = ? AND utc_day = ?",
                     (workspace_id, day)).fetchone()
    return row[0] if row else limits.workspace_microusd


def pin_workspace_cap(db, workspace_id, day, limits):
    db.execute("INSERT OR IGNORE INTO workspace_ai_daily_caps VALUES (?, ?, ?)",
               (workspace_id, day, limits.workspace_microusd))


def check_workspace_breach(db, workspace_id: str, day: str):
    row = db.execute("""
        SELECT 1 FROM workspace_ai_requests r
        LEFT JOIN workspace_ai_breaches b USING (workspace_id, execution_id, number)
        WHERE r.workspace_id = ? AND r.utc_day = ? AND (r.accounted > r.reserved OR b.number IS NOT NULL)
        LIMIT 1
    """, (workspace_id, day)).fetchone()
    if row:
        raise DiagnosisHalt("usage_over_reserve", "Today's workspace AI spending is blocked after a provider usage breach.")


def reserve_workspace(db, workspace_id, execution_id, number, limits: PlatformLimits, amount, now: datetime):
    day = now.astimezone(UTC).date().isoformat()
    pin_workspace_cap(db, workspace_id, day, limits)
    check_workspace_breach(db, workspace_id, day)
    if amount > workspace_cap(db, workspace_id, day, limits) - workspace_spent(db, workspace_id, day):
        raise DiagnosisHalt("workspace_limit", "The next request would exceed today's workspace AI allowance.")
    db.execute("INSERT INTO workspace_ai_requests VALUES (?, ?, ?, ?, ?, ?, ?, 0)", (
        workspace_id, execution_id, number, day, limits.pricing_stamp, amount, amount,
    ))


def settle_workspace(db, workspace_id, execution_id, number, accounted, *, breached=False):
    key = (workspace_id, execution_id, number)
    row = db.execute("""
        UPDATE workspace_ai_requests SET accounted = ?, usage_confirmed = 1
        WHERE workspace_id = ? AND execution_id = ? AND number = ? AND usage_confirmed = 0
        RETURNING reserved
    """, (accounted, *key)).fetchone()
    if row and (breached or accounted > row["reserved"]):
        db.execute("INSERT OR IGNORE INTO workspace_ai_breaches VALUES (?, ?, ?)", key)
        return True
    return False


def reservation_charge(limits, input_ceiling, output_ceiling):
    return ((input_ceiling + limits.safety_margin) * limits.input_usd_per_million
            + output_ceiling * limits.output_usd_per_million)


def accounted_usage(limits, input_tokens, output_tokens, total_tokens):
    if (input_tokens is None or input_tokens <= 0 or output_tokens is None or output_tokens < 0
            or total_tokens != input_tokens + output_tokens):
        return None
    return input_tokens * limits.input_usd_per_million + output_tokens * limits.output_usd_per_million
