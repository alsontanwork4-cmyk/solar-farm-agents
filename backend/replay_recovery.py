"""Startup fencing and explicit recovery for the single SQLite owner."""

from . import inspection_workflow, manager_store, operations_tasks, platform_store
from .inspection_recovery import review_jobs
from .replay_contracts import ReplayRecovery, RetainedCase, RetainedJob
from .seed import WORKSPACE_ID


RESTART_DETAIL = 'Backend restarted during this step. Review retained work and choose Resume or Reset.'


def interrupt(db, clock):
    db.execute("""UPDATE platform_roots SET controls = json_set(controls, '$.restart_interrupted', 1)
                  WHERE workspace_id = ? AND outcome IS NULL""", (WORKSPACE_ID,))
    platform_store.recover_interrupted(db, clock)
    manager_store.recover(db, clock)
    inspection_workflow.recover_interrupted(db, clock)
    operations_tasks.recover(db, clock)
    db.execute('DELETE FROM platform_clock_hold WHERE workspace_id = ?', (WORKSPACE_ID,))
    # A hold can outlive its task in older or incomplete state. Invalidate
    # those execution IDs even if there is no task transition to publish.
    db.execute("UPDATE platform_roots SET outcome = 'interrupted' WHERE workspace_id = ? AND outcome IS NULL",
               (WORKSPACE_ID,))
    review_jobs(db, clock)


def resume_committed_work(db, clock):
    review_jobs(db, clock, resume=True)
    operations_tasks.resume_interrupted(db, clock)


def active_case_hold(db, case_id):
    return db.execute("""
        SELECT 1 FROM case_holds WHERE case_id = ? AND json_extract(record, '$.released_at') IS NULL LIMIT 1
    """, (case_id,)).fetchone() is not None


def retained_work(db, clock, *, can_read_jobs):
    from .case_store import case_summary
    from .inspection_jobs_contracts import InspectionJob

    cases = []
    if clock.restart_pending:
        for row in db.execute('SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ? ORDER BY rowid',
                              (WORKSPACE_ID, clock.run_id)):
            case = case_summary(row)
            holds = [item[0] for item in db.execute('''
                SELECT json_extract(record, '$.reason') FROM case_holds WHERE case_id = ?
                AND json_extract(record, '$.released_at') IS NULL
                AND (? OR id NOT GLOB '*:unresolved-job:*') ORDER BY rowid
            ''', (case.id, can_read_jobs))]
            interrupted = [item[0] for item in db.execute('''
                SELECT json_extract(record, '$.kind') FROM case_tasks WHERE case_id = ? AND state = 'blocked'
                AND json_extract(record, '$.last_outcome.code') IN ('interrupted', 'unresolved_job') ORDER BY rowid
            ''', (case.id,)) if can_read_jobs or not item[0].startswith('inspection_')]
            jobs = []
            if can_read_jobs:
                for record in db.execute('SELECT record FROM inspection_jobs WHERE case_id = ? ORDER BY rowid', (case.id,)):
                    job = InspectionJob.model_validate_json(record[0])
                    jobs.append(RetainedJob(action_id=job.action_id, label=job.quote.label,
                                            status='unresolved' if job.recovery_problem else job.status,
                                            reserved_usd=job.reserved_usd, charged_usd=job.charged_usd,
                                            problem=job.recovery_problem or job.problem))
            if holds or interrupted or jobs:
                cases.append(RetainedCase(id=case.id, asset_id=case.asset_id, title=case.title, jobs=jobs,
                                          interrupted_steps=interrupted, holds=holds))
    return ReplayRecovery(run_id=clock.run_id, version=clock.version, cases=cases)
