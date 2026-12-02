"""Clock stop reasons derived from committed domain transitions."""

from .replay_contracts import SkipReason


def event_cursor(db):
    return db.execute('SELECT coalesce(max(id), 0) FROM farm_events').fetchone()[0]


def attention_since(db, cursor) -> list[SkipReason]:
    kinds = {row[0] for row in db.execute('SELECT kind FROM farm_events WHERE id > ?', (cursor,))}
    reasons: list[SkipReason] = []
    for kind, reason in (
        ('case.opened', 'detector_case'), ('case.inspection_changed', 'resource_event'),
        ('case.verification_window_ready', 'verification_ready'),
        ('case.verification_window_expired', 'verification_expired'),
        ('case.verification_window_scenario_ended', 'verification_scenario_ended'),
        ('case.operator_request', 'operator_decision'),
    ):
        if kind in kinds:
            reasons.append(reason)
    if 'case.manager_decision' in kinds and db.execute('''
        SELECT 1 FROM farm_events e
        LEFT JOIN case_tasks t ON t.id = json_extract(e.payload, '$.manager_task_id')
        LEFT JOIN manager_decisions m ON m.id = json_extract(e.payload, '$.manager_decision_id')
        WHERE e.id > ? AND e.kind = 'case.manager_decision'
          AND ((t.state = 'waiting' AND json_extract(t.record, '$.manager_trigger') = 'operator_review')
               OR json_extract(m.record, '$.next_trigger.kind') = 'operator_review') LIMIT 1
    ''', (cursor,)).fetchone():
        reasons.append('operator_decision')
    return reasons
