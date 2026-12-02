from .case_contracts import CaseHold

LIMIT_HOLD_CODES = ("case_limit", "workspace_limit", "usage_over_reserve", "physical_budget", "failure_breaker")


def no_hold(case_id_sql, *kinds):
    # Callers pass fixed SQL expressions and hold names.
    kinds_sql = ", ".join(f"'{kind}'" for kind in kinds)
    return f"""NOT EXISTS (SELECT 1 FROM case_holds shared_hold WHERE shared_hold.case_id = {case_id_sql}
        AND json_extract(shared_hold.record, '$.released_at') IS NULL
        AND json_extract(shared_hold.record, '$.kind') IN ({kinds_sql}))"""


def limit_hold(db, clock, case, task, code, detail, required=None):
    if code not in LIMIT_HOLD_CODES:
        return
    failure = code == "failure_breaker"
    if code == "case_limit" and required is None:
        root = db.execute("""
            SELECT json_extract(controls, '$.unfunded_request_microusd') FROM platform_roots
            WHERE task_id = ? AND outcome IS NULL
        """, (task.id,)).fetchone()
        required = root[0] if root else None
    apply_hold(db, case.id, CaseHold(
        id=f"{task.id}:hold:{code}:{case.steering_revision}", kind="repeated_failure" if failure else "budget",
        actor_id=task.recipient, causation_id=task.id, reason=detail, applied_at=clock.farm_time,
        clearing_condition=("A previously authorized step must validate, or the failed steps need operator review." if failure else
                            "The relevant original allowance must have capacity for the next action."),
        limit_code=code, required_microusd=required,
    ))


def active_holds(db, case_id):
    return [CaseHold.model_validate_json(row[0]) for row in db.execute("""
        SELECT record FROM case_holds WHERE case_id = ?
        AND json_extract(record, '$.released_at') IS NULL ORDER BY rowid
    """, (case_id,))]


def blocking_holds(db, case_id, action, *, committed=False):
    return [hold for hold in active_holds(db, case_id)
            if action in hold.affects and (not committed or hold.kind not in ("budget", "repeated_failure"))]


def apply_hold(db, case_id, hold):
    db.execute("INSERT OR IGNORE INTO case_holds VALUES (?, ?, ?)",
               (hold.id, case_id, hold.model_dump_json()))


def release_hold(db, hold, clock):
    db.execute("UPDATE case_holds SET record = ? WHERE id = ?", (
        hold.model_copy(update={"released_at": clock.farm_time}).model_dump_json(), hold.id,
    ))


def validated_committed_job(db, clock, case_id):
    for hold in active_holds(db, case_id):
        if hold.kind == "repeated_failure":
            release_hold(db, hold, clock)


def user_stopped(db, case_id):
    return any(hold.kind == "user_stop" for hold in active_holds(db, case_id))


def execution_held(db, case_id):
    return any(hold.kind in ("user_stop", "instruction_conflict") for hold in active_holds(db, case_id))
