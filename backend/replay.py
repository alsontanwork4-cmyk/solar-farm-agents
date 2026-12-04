import sqlite3
from asyncio import sleep
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi.concurrency import run_in_threadpool

from .case_store import load_memory, save_memory
from .contracts import EventPayload, Site
from .detection_replay import detect_minutes
from .recovery_store import expire_windows
from .replay_attention import attention_since, event_cursor
from .replay_contracts import ReplayAction, ReplayClock, ReplayCommand, ReplayMode, ReplayModeCommand, ReplaySkip, SkipReason
from .replay_fixture import ReplayFixture, soiling_demo
from .replay_measurements import calibration_model, replay_model
from .seed import FARM_ID, WORKSPACE_ID
from .solar_day import END_TICK, MINUTES_PER_DAY, START_TICK, SUNRISE, civil_time, minute_of_day, solar_date, solar_time
from .storage import connect
from .role_memory import flush_projections

SCENARIO_ID = "healthy-day"
TICKS_PER_BATCH = 12
WALL_SECONDS_PER_TICK = 1

class ReplayConflict(Exception):
    pass


def site_for_replay(db: sqlite3.Connection) -> Site:
    return Site(**dict(db.execute("SELECT * FROM farm_site WHERE asset_id = ?", (FARM_ID,)).fetchone()))


def read_clock(db: sqlite3.Connection, site: Site) -> ReplayClock | None:
    row = db.execute("""
        SELECT c.*, coalesce(json_extract(config.fixture, '$.scenario_id'), 'healthy-day') AS scenario_id
        FROM replay_clock c JOIN replay_config config USING (workspace_id) WHERE c.workspace_id = ?
    """, (WORKSPACE_ID,)).fetchone()
    if row is None:
        return None
    hold = db.execute("""
        SELECT root.task_id, root.playbook FROM platform_clock_hold h JOIN platform_roots root ON root.id = h.root_id
        WHERE h.workspace_id = ? AND h.run_id = ?
    """, (WORKSPACE_ID, row["run_id"])).fetchone()
    idle = db.execute("SELECT * FROM replay_idle WHERE workspace_id = ?", (WORKSPACE_ID,)).fetchone()
    recovery = db.execute("SELECT 1 FROM replay_recovery WHERE workspace_id = ? AND run_id = ?",
                          (WORKSPACE_ID, row["run_id"])).fetchone()
    conversation_hold = hold is not None and hold["playbook"] == "group_chat"
    return ReplayClock(
        **dict(row), farm_time=civil_time(site, row["tick"]), solar_time=solar_time(row["tick"]),
        solar_date=solar_date(row["tick"]),
        diagnostic_hold_task_id=hold["task_id"] if hold and not conversation_hold else None,
        conversation_inference_held=conversation_hold,
        restart_pending=recovery is not None,
        **({"mode": idle["mode"], "skipping": idle["trigger"],
            "last_skip": ReplaySkip.model_validate_json(idle["last_skip"]) if idle["last_skip"] else None} if idle else {}),
    )


class Replay:
    """Single backend owner of the replay clock and committed minute ticks."""

    def __init__(self, path: Path, wall_clock: Callable[[], float] = monotonic, fixture: ReplayFixture | None = None,
                 mode: ReplayMode = "adaptive"):
        self.path = path
        self._fixture = fixture
        self._default_mode = mode
        self.scenario_id = SCENARIO_ID
        self.wall_clock = wall_clock
        self._lock = Lock()
        self._next_tick_at: float | None = None
        self.inspection_captures = None
        self.platform_enabled = False
        self.manager_enabled = False
        self.operations_enabled = False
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
                if model.fixture.string_windows == soiling_demo().string_windows:
                    db.execute("""
                        UPDATE replay_config SET fixture = json_set(fixture, '$.scenario_id', 'soiling-recovery')
                        WHERE workspace_id = ? AND json_type(fixture, '$.scenario_id') IS NULL
                    """, (WORKSPACE_ID,))
                    model = replay_model(db, site)
                self.scenario_id = model.fixture.scenario_id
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
                    db.execute("INSERT OR IGNORE INTO replay_recovery VALUES (?, ?, ?)",
                               (WORKSPACE_ID, current.run_id, current.state))
                    db.execute("UPDATE replay_clock SET state = 'paused', version = version + 1 WHERE workspace_id = ?",
                               (WORKSPACE_ID,))
                    from .replay_recovery import interrupt

                    recovered = read_clock(db, site)
                    interrupt(db, recovered)
                    if current.state == 'finished' and current.tick != MINUTES_PER_DAY:
                        expire_windows(db, recovered, scenario_ended=True)
                    recovered = self._finish_skip(db, site, read_clock(db, site), ("restarted",), now)
                    self._publish(db, recovered, "scenario.state_changed", now)
                db.execute("INSERT OR IGNORE INTO replay_idle (workspace_id, mode) VALUES (?, ?)",
                           (WORKSPACE_ID, self._default_mode))
            self._next_tick_at = None

    def command(self, action: ReplayAction | None, request: ReplayCommand | ReplayModeCommand) -> ReplayClock:
        transitions = {
            ("ready", "start"): "running",
            ("running", "pause"): "paused",
            ("paused", "resume"): "running",
        }
        with self._lock, connect(self.path) as db:
            started = self.wall_clock()
            with db:
                db.execute("BEGIN IMMEDIATE")
                site = site_for_replay(db)
                current = read_clock(db, site)
                if current.run_id != request.run_id or current.version != request.version:
                    raise ReplayConflict("The replay changed. Refresh its clock and try again.")

                now = datetime.now(UTC)
                if isinstance(request, ReplayModeCommand):
                    if request.mode == current.mode:
                        return current
                    if current.inference_held:
                        raise ReplayConflict("Playback mode can change after the active agent step yields.")
                    self._finish_skip(db, site, current, ("mode_changed",), now)
                    db.execute("UPDATE replay_idle SET mode = ? WHERE workspace_id = ?", (request.mode, WORKSPACE_ID))
                    db.execute("UPDATE replay_clock SET version = version + 1 WHERE workspace_id = ?", (WORKSPACE_ID,))
                elif action == "skip":
                    if current.state != "running" or current.inference_held or self._ready_work(db, current):
                        raise ReplayConflict("Skip requires a running replay with no active or ready agent step.")
                    if current.skipping:
                        return current
                    self._start_skip(db, current, "manual")
                    db.execute("UPDATE replay_clock SET version = version + 1 WHERE workspace_id = ?", (WORKSPACE_ID,))
                elif action == "reset":
                    self._finish_skip(db, site, current, ("reset",), now)
                    db.execute("UPDATE replay_idle SET last_skip = NULL WHERE workspace_id = ?", (WORKSPACE_ID,))
                    db.execute("DELETE FROM replay_recovery WHERE workspace_id = ?", (WORKSPACE_ID,))
                    from .platform_store import fence_replay
                    fence_replay(db, current, now)
                    if self.operations_enabled:
                        from .operations_tasks import interrupt_replay

                        interrupt_replay(db, current, action)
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
                    if action == "resume" and current.restart_pending:
                        previous = db.execute("DELETE FROM replay_recovery WHERE workspace_id = ? RETURNING previous_state",
                                              (WORKSPACE_ID,)).fetchone()[0]
                        if previous == "ready":
                            state = "ready"
                        elif previous == "finished" and current.tick == END_TICK:
                            state = "finished"
                    db.execute("""
                        UPDATE replay_clock SET state = ?, version = version + 1 WHERE workspace_id = ?
                    """, (state, WORKSPACE_ID))

                updated = read_clock(db, site)
                if action == "resume" and current.restart_pending:
                    from .replay_recovery import resume_committed_work

                    resume_committed_work(db, updated)
                    updated = read_clock(db, site)
                if action == "pause":
                    updated = self._finish_skip(db, site, updated, ("paused",), now)
                    if self.operations_enabled:
                        from .operations_tasks import interrupt_replay

                        interrupt_replay(db, updated, action)
                        updated = read_clock(db, site)
                if self.platform_enabled and action in ("pause", "resume"):
                    from . import platform_store
                    if action == "pause":
                        platform_store.pause_active(db, updated)
                    else:
                        platform_store.resume_paused(db, updated)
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
                if self.manager_enabled and action == "resume":
                    from .manager_store import advance_due

                    advance_due(db, updated)
                if action == "pause":
                    from .case_steering import acknowledge_idle

                    acknowledge_idle(db, updated)
                self._publish(db, updated, "scenario.state_changed", now)
                if action == "start":
                    detect_minutes(db, replay_model(db, site), updated, range(START_TICK, START_TICK + 1), now)
                self._notify_portfolio(db, current, updated)
            self._schedule_from(updated, started)
            return updated

    def _schedule_from(self, clock, started):
        # Use the wall time read before the commit. A client that sees the commit may move
        # wall time on before this runs, and a later reading would push the next tick past it.
        self._next_tick_at = (started + WALL_SECONDS_PER_TICK
                              if clock.state == "running" and not clock.inference_held else None)

    def case_transaction(self, operation, *, stop_skip=False):
        """Commit the case change and clock barrier under the tick driver's lock."""
        with self._lock, connect(self.path) as db:
            started = self.wall_clock()
            with db:
                db.execute("BEGIN IMMEDIATE")
                site = site_for_replay(db)
                clock = read_clock(db, site)
                cursor = event_cursor(db) if clock.skipping else None
                before = db.total_changes
                result = operation(db, clock)
                updated = read_clock(db, site)
                if db.total_changes != before:
                    self._notify_portfolio(db, clock, updated)
                if stop_skip and result is not None and db.total_changes > before:
                    updated = self._finish_skip(db, site, updated, ("stopped",), datetime.now(UTC))
                elif updated.inference_held:
                    updated = self._finish_skip(db, site, updated, ("inference",), datetime.now(UTC))
                elif cursor is not None and (reasons := attention_since(db, cursor)):
                    updated = self._finish_skip(db, site, updated, tuple(reasons), datetime.now(UTC))
                if updated.state == "running" and clock.conversation_inference_held != updated.conversation_inference_held:
                    self._publish(db, updated, "farm.observed", datetime.now(UTC))
            flush_projections(db, self.path.parent)
            if updated.inference_held or clock.inference_held or clock.skipping != updated.skipping:
                self._schedule_from(updated, started)
            return result

    async def run(self) -> None:
        fast = False
        while True:
            await sleep(0 if fast else 0.1)
            fast = await run_in_threadpool(self._advance_due_ticks)

    def _advance_due_ticks(self) -> bool:
        with self._lock:
            due = self._next_tick_at
            now = self.wall_clock()
            if due is None:
                return False
            with connect(self.path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                site = site_for_replay(db)
                current = read_clock(db, site)
                if current.state != "running" or current.inference_held:
                    self._next_tick_at = None
                    return False
                if self._ready_work(db, current):
                    self._finish_skip(db, site, current, ("inference",), datetime.now(UTC))
                    self._schedule_from(current, now)
                    return False
                if not current.skipping and now < due:
                    return False
                if not current.skipping and current.mode == "adaptive" and self._farm_work(db, current):
                    self._start_skip(db, current, "adaptive")
                    current = read_clock(db, site)
                count = TICKS_PER_BATCH if current.skipping else min(
                    TICKS_PER_BATCH, int((now - due) / WALL_SECONDS_PER_TICK) + 1,
                )
                updated = self._commit_minutes(db, site, current, min(current.tick + count, END_TICK), datetime.now(UTC))
            if current.skipping or updated.state != "running":
                self._schedule_from(updated, now)
            else:
                self._next_tick_at = due + (updated.tick - current.tick) * WALL_SECONDS_PER_TICK
            return bool(updated.skipping or self._next_tick_at is not None and now >= self._next_tick_at)

    def _ready_work(self, db, clock):
        if self.operations_enabled:
            from .operations_tasks import ready_reply

            if ready_reply(db, clock):
                return True
        if self.platform_enabled:
            from .platform_store import READY_PLATFORM
            from .recovery_store import INTERPRETATION_KIND
            if db.execute(READY_PLATFORM, (WORKSPACE_ID, clock.run_id, INTERPRETATION_KIND)).fetchone():
                return True
        if self.manager_enabled:
            from .manager_store import READY_DECISION
            if db.execute(READY_DECISION, (WORKSPACE_ID, clock.run_id)).fetchone():
                return True
        from .inspection_workflow import READY_INSPECTION

        return bool(self.inspection_captures and db.execute(READY_INSPECTION, (WORKSPACE_ID, clock.run_id)).fetchone())

    def _farm_work(self, db, clock):
        from .inspection_job_lifecycle import pending
        from .manager_store import next_decision_tick

        return (pending(db, clock.run_id) or db.execute("""
            SELECT 1 FROM recovery_windows w JOIN recovery_contracts c ON c.id = w.contract_id
            JOIN operational_cases o ON o.id = c.case_id AND o.run_id = ? AND o.workspace_id = ?
            LEFT JOIN recovery_verdicts v ON v.contract_id = c.id
            LEFT JOIN inspection_jobs j ON j.id = w.service_id
            WHERE v.contract_id IS NULL AND json_extract(j.record, '$.recovery_problem') IS NULL LIMIT 1
        """, (clock.run_id, WORKSPACE_ID)).fetchone()
            or self.manager_enabled and next_decision_tick(db, clock, END_TICK + 1) <= END_TICK)

    @staticmethod
    def _start_skip(db, clock, trigger):
        db.execute("UPDATE replay_idle SET trigger = ?, from_tick = ? WHERE workspace_id = ?",
                   (trigger, clock.tick, WORKSPACE_ID))

    def _finish_skip(self, db, site, clock, reasons: tuple[SkipReason, ...], wall_time):
        if not clock.skipping:
            return clock
        start = db.execute("SELECT from_tick FROM replay_idle WHERE workspace_id = ?", (WORKSPACE_ID,)).fetchone()[0]
        skipped = ReplaySkip(trigger=clock.skipping, from_tick=start, through_tick=clock.tick,
                             from_farm_time=civil_time(site, start), through_farm_time=clock.farm_time, reasons=reasons)
        db.execute("UPDATE replay_idle SET trigger = NULL, from_tick = NULL, last_skip = ? WHERE workspace_id = ?",
                   (skipped.model_dump_json(), WORKSPACE_ID))
        updated = read_clock(db, site)
        self._publish(db, updated, "scenario.skipped", wall_time)
        return updated

    def _notify_portfolio(self, db, previous, current):
        if self.portfolio_update:
            self.portfolio_update(db, previous, current)

    def _commit_minutes(self, db, site, current, end_tick, arrived_at):
        from .cleaning_replay import collect_cleaning_samples
        from .inspection_job_lifecycle import process_minute
        from .manager_store import advance_due
        from .electrical_recovery import collect_repair_samples
        from .sensor_recovery import collect_samples as collect_sensor_samples
        from .weather_replay import collect_weather_samples

        model = replay_model(db, site)
        memory = load_memory(db, current.run_id)
        previous = current
        for tick in range(current.tick + 1, end_tick + 1):
            cursor = event_cursor(db)
            self._record_ticks(db, current.run_id, range(tick, tick + 1), arrived_at)
            finished = tick == END_TICK
            db.execute('UPDATE replay_clock SET tick = ?, state = ?, version = version + ? WHERE workspace_id = ?',
                       (tick, 'finished' if finished else 'running', int(finished), WORKSPACE_ID))
            clock = current.model_copy(update={"tick": tick, "farm_time": civil_time(site, tick),
                                              "solar_time": solar_time(tick), "solar_date": solar_date(tick),
                                              "version": current.version + int(finished),
                                              "state": "finished" if finished else "running"})
            if self.inspection_captures:
                if process_minute(db, site, clock, self.inspection_captures, arrived_at):
                    model = replay_model(db, site)
            detect_minutes(db, model, clock, range(tick, tick + 1), arrived_at, batch_memory=memory)
            collect_weather_samples(db, clock, model)
            eligible = False
            if self.inspection_captures:
                eligible = collect_cleaning_samples(db, clock, model)
                if model.repairs:
                    eligible = collect_repair_samples(db, clock, model) or eligible
                if model.sensor_calibrations:
                    eligible = collect_sensor_samples(db, clock, model) or eligible
            expire_windows(db, clock, scenario_ended=finished)
            manager_due = self.manager_enabled and advance_due(db, clock)
            self._notify_portfolio(db, previous, clock)
            previous = clock
            reasons = attention_since(db, cursor)
            if manager_due:
                reasons.append('manager_decision')
            if eligible:
                reasons.append('verification_eligible')
            if minute_of_day(tick) == SUNRISE:
                reasons.append('sunrise')
            if finished:
                reasons.append('scenario_end')
            if reasons:
                clock = self._finish_skip(db, site, clock, tuple(reasons), arrived_at)
                break
        save_memory(db, current.run_id, memory)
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
