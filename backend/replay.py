import sqlite3
from asyncio import sleep
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi.concurrency import run_in_threadpool

from .contracts import EventPayload, Site
from .detection_replay import detect_minutes
from .recovery_store import expire_windows
from .replay_contracts import ReplayAction, ReplayClock, ReplayCommand
from .replay_fixture import ReplayFixture
from .replay_measurements import calibration_model, replay_model
from .seed import FARM_ID, WORKSPACE_ID
from .solar_day import END_TICK, START_TICK, civil_time, solar_time
from .storage import connect

SCENARIO_ID = "healthy-day"
TICKS_PER_BATCH = 30
WALL_SECONDS_PER_TICK = 1



class ReplayConflict(Exception):
    pass


def site_for_replay(db: sqlite3.Connection) -> Site:
    return Site(**dict(db.execute("SELECT * FROM farm_site WHERE asset_id = ?", (FARM_ID,)).fetchone()))


def read_clock(db: sqlite3.Connection, site: Site) -> ReplayClock | None:
    row = db.execute("SELECT * FROM replay_clock WHERE workspace_id = ?", (WORKSPACE_ID,)).fetchone()
    if row is None:
        return None
    hold = db.execute("""
        SELECT root.task_id FROM platform_clock_hold h JOIN platform_roots root ON root.id = h.root_id
        WHERE h.workspace_id = ? AND h.run_id = ?
    """, (WORKSPACE_ID, row["run_id"])).fetchone()
    return ReplayClock(
        **dict(row), farm_time=civil_time(site, row["tick"]), solar_time=solar_time(row["tick"]),
        diagnostic_hold_task_id=hold[0] if hold else None,
    )


class Replay:
    """Single backend owner of the replay clock and committed minute ticks."""

    def __init__(self, path: Path, wall_clock: Callable[[], float] = monotonic, fixture: ReplayFixture | None = None):
        self.path = path
        self._fixture = fixture
        self.wall_clock = wall_clock
        self._lock = Lock()
        self._next_tick_at: float | None = None
        self.inspection_captures = None
        self.manager_enabled = False
        self.portfolio_update = None

    def recover(self) -> None:
        with self._lock, connect(self.path) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                site = site_for_replay(db)
                db.execute(
                    "INSERT OR IGNORE INTO replay_config VALUES (?, ?)",
                    (WORKSPACE_ID, (self._fixture or ReplayFixture()).model_dump_json()),
                )
                model = replay_model(db, site)
                calibration_model(model)
                current = read_clock(db, site)
                now = datetime.now(UTC)
                if current is None:
                    run_id = uuid4().hex
                    db.execute(
                        "INSERT INTO replay_clock VALUES (?, ?, 1, 1, 'ready', ?)",
                        (WORKSPACE_ID, run_id, START_TICK),
                    )
                    model.minute(START_TICK)
                    self._record_ticks(db, run_id, range(START_TICK, START_TICK + 1), now)
                else:
                    detection_exists = db.execute(
                        "SELECT 1 FROM detector_memory WHERE run_id = ?", (current.run_id,),
                    ).fetchone() is not None
                    if current.state != "ready" and not detection_exists:
                        detect_minutes(db, model, current, range(START_TICK, current.tick + 1), now)
                    if current.state == "running":
                        db.execute(
                            "UPDATE replay_clock SET state = 'paused', version = version + 1 WHERE workspace_id = ?",
                            (WORKSPACE_ID,),
                        )
                        self._publish(db, read_clock(db, site), "scenario.state_changed", now)
            self._next_tick_at = None

    def command(self, action: ReplayAction, request: ReplayCommand) -> ReplayClock:
        transitions = {
            ("ready", "start"): "running",
            ("running", "pause"): "paused",
            ("paused", "resume"): "running",
        }
        with self._lock, connect(self.path) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                site = site_for_replay(db)
                current = read_clock(db, site)
                if current.run_id != request.run_id or current.version != request.version:
                    raise ReplayConflict("The replay changed. Refresh its clock and try again.")

                now = datetime.now(UTC)
                if action == "reset":
                    from .platform_store import fence_replay
                    fence_replay(db, current, now)
                    if self.inspection_captures:
                        from .inspection_job_lifecycle import discard_replay_reservations
                        discard_replay_reservations(db, current)
                    run_id = uuid4().hex
                    db.execute("""
                        UPDATE replay_clock
                        SET run_id = ?, context_epoch = context_epoch + 1, version = version + 1, state = 'ready', tick = ?
                        WHERE workspace_id = ?
                    """, (run_id, START_TICK, WORKSPACE_ID))
                    self._record_ticks(db, run_id, range(START_TICK, START_TICK + 1), now)
                else:
                    state = transitions.get((current.state, action))
                    if state is None:
                        raise ReplayConflict(f"Cannot {action} a {current.state} replay.")
                    db.execute("""
                        UPDATE replay_clock SET state = ?, version = version + 1 WHERE workspace_id = ?
                    """, (state, WORKSPACE_ID))

                updated = read_clock(db, site)
                if self.manager_enabled and action in ("pause", "resume"):
                    from .manager_store import pause_active, resume_paused
                    if action == "pause":
                        pause_active(db, updated)
                    else:
                        resume_paused(db, updated)
                    updated = read_clock(db, site)
                if self.inspection_captures and action in ("pause", "resume"):
                    from . import inspection_workflow

                    if action == "pause":
                        inspection_workflow.pause_active(db, updated)
                    else:
                        inspection_workflow.resume_paused(db, updated)
                    updated = read_clock(db, site)
                self._publish(db, updated, "scenario.state_changed", now)
                if action == "start":
                    detect_minutes(db, replay_model(db, site), updated, range(START_TICK, START_TICK + 1), now)
                self._notify_portfolio(db, current, updated)
            self._next_tick_at = self.wall_clock() + WALL_SECONDS_PER_TICK if updated.state == "running" else None
            return updated

    def case_transaction(self, operation):
        """Commit the case change and clock barrier under the tick driver's lock."""
        with self._lock, connect(self.path) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                clock = read_clock(db, site_for_replay(db))
                changes = db.total_changes
                result = operation(db, clock)
                updated = read_clock(db, site_for_replay(db))
                if db.total_changes != changes:
                    self._notify_portfolio(db, clock, updated)
            if updated.diagnostic_hold_task_id:
                self._next_tick_at = None
            elif clock.diagnostic_hold_task_id:
                self._next_tick_at = self.wall_clock() + WALL_SECONDS_PER_TICK if updated.state == "running" else None
            return result

    async def run(self) -> None:
        while True:
            await sleep(0.1)
            await run_in_threadpool(self._advance_due_ticks)

    def _advance_due_ticks(self) -> None:
        with self._lock:
            due = self._next_tick_at
            now = self.wall_clock()
            if due is None or now < due:
                return
            count = min(TICKS_PER_BATCH, int((now - due) / WALL_SECONDS_PER_TICK) + 1)
            with connect(self.path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                site = site_for_replay(db)
                current = read_clock(db, site)
                if current.state != "running" or current.diagnostic_hold_task_id:
                    self._next_tick_at = None
                    return
                end_tick = min(current.tick + count, END_TICK)
                if self.manager_enabled:
                    from .manager_store import next_decision_tick
                    end_tick = next_decision_tick(db, current, end_tick)
                    if end_tick == current.tick:
                        return
                updated = self._commit_minutes(db, site, current, end_tick, datetime.now(UTC))
            self._next_tick_at = due + (updated.tick - current.tick) * WALL_SECONDS_PER_TICK if updated.state == "running" else None

    def _commit_minutes(self, db, site, current, end_tick, arrived_at) -> ReplayClock:
        # Clock drivers share this sequential transaction boundary for farm minutes.
        if self.inspection_captures:
            from .cleaning_replay import waiting_for_cleaning_samples
            from .inspection_job_lifecycle import pending
            if pending(db, current.run_id) or waiting_for_cleaning_samples(db, current):
                updated = self._commit_inspection_minutes(db, site, current, end_tick, arrived_at)
                self._notify_portfolio(db, current, updated)
                return updated
        model = replay_model(db, site)
        ticks = range(current.tick + 1, end_tick + 1)
        self._record_ticks(db, current.run_id, ticks, arrived_at)
        detect_minutes(db, model, current, ticks, arrived_at)
        finished = end_tick == END_TICK
        db.execute("""
            UPDATE replay_clock SET tick = ?, state = ?, version = version + ? WHERE workspace_id = ?
        """, (end_tick, "finished" if finished else "running", int(finished), WORKSPACE_ID))
        updated = read_clock(db, site)
        expire_windows(db, updated)
        if self.manager_enabled:
            from .manager_store import advance_due
            advance_due(db, updated)
        self._publish(db, updated, "scenario.state_changed" if finished else "farm.observed", arrived_at)
        self._notify_portfolio(db, current, updated)
        return updated

    def _notify_portfolio(self, db, current, updated):
        if self.portfolio_update:
            self.portfolio_update(db, current, updated)

    def _commit_inspection_minutes(self, db, site, current, end_tick, arrived_at):
        from .cleaning_replay import collect_cleaning_samples
        from .inspection_job_lifecycle import process_minute

        for tick in range(current.tick + 1, end_tick + 1):
            self._record_ticks(db, current.run_id, range(tick, tick + 1), arrived_at)
            finished = tick == END_TICK
            db.execute('UPDATE replay_clock SET tick = ?, state = ?, version = version + ? WHERE workspace_id = ?',
                       (tick, 'finished' if finished else 'running', int(finished), WORKSPACE_ID))
            clock = read_clock(db, site)
            completed = process_minute(db, site, clock, self.inspection_captures, arrived_at)
            detect_minutes(db, replay_model(db, site), current, range(tick, tick + 1), arrived_at)
            verdict = collect_cleaning_samples(db, site, clock)
            expire_windows(db, clock)
            manager_due = False
            if self.manager_enabled:
                from .manager_store import advance_due
                manager_due = advance_due(db, clock)
            if completed or verdict or manager_due:
                break
        self._publish(db, clock, 'scenario.state_changed' if finished else 'farm.observed', arrived_at)
        return clock

    @staticmethod
    def _record_ticks(db, run_id, ticks, arrived_at):
        db.executemany(
            "INSERT INTO replay_ticks VALUES (?, ?, ?)",
            ((run_id, tick, arrived_at.isoformat()) for tick in ticks),
        )

    @staticmethod
    def _publish(db, clock, kind, wall_time):
        revision = db.execute("""
            UPDATE farm_state SET revision = revision + 1 WHERE workspace_id = ? RETURNING revision
        """, (WORKSPACE_ID,)).fetchone()[0]
        payload = EventPayload(farm_id=FARM_ID, replay=clock).model_dump_json(exclude_none=True)
        db.execute("""
            INSERT INTO farm_events (
                workspace_id, kind, audience, source_id, entity_id, entity_revision,
                workspace_revision, farm_time, wall_time, payload
            ) VALUES (?, ?, 'workspace', 'synthetic-telemetry', ?, ?, ?, ?, ?, ?)
        """, (WORKSPACE_ID, kind, clock.run_id, revision, revision, clock.farm_time.isoformat(),
              wall_time.isoformat(), payload))
