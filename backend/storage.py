import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from .ai_spend import AI_SPEND_SCHEMA
from .agent_settings import SCHEMA as AGENT_SETTINGS_SCHEMA
from .case_store import CASE_SCHEMA, CASE_TASKS_SCHEMA
from .platform_ledger import CLOCK_HOLD_SCHEMA, PLATFORM_SCHEMA
from .contracts import EventPayload
from .recovery_store import RECOVERY_SCHEMA
from .observations import SAMPLE_FARM_TIME, seed_observations
from .role_memory import SCHEMA as MEMORY_SCHEMA, ensure_projections, flush_projections
from .seed import FARM_ID, WORKSPACE_ID, seed_demo, seed_farm
from .weather_store import WEATHER_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS demo_workspace (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    mode TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_personas (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    label TEXT NOT NULL,
    role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_roles (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_grants (
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    role TEXT NOT NULL,
    task_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    PRIMARY KEY (workspace_id, role, task_id, source_id)
);
CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    parent_id TEXT REFERENCES assets(id),
    kind TEXT NOT NULL,
    label TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    width REAL NOT NULL,
    height REAL NOT NULL,
    row_id TEXT,
    dc_kw REAL,
    ac_kw REAL
);
CREATE INDEX IF NOT EXISTS asset_parent ON assets(parent_id, id);
CREATE TABLE IF NOT EXISTS farm_site (
    asset_id TEXT PRIMARY KEY REFERENCES assets(id),
    mount TEXT NOT NULL,
    latitude_deg REAL NOT NULL,
    longitude_deg REAL NOT NULL,
    tilt_deg REAL NOT NULL,
    azimuth_deg REAL NOT NULL,
    timezone TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS observations (
    id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    channel TEXT NOT NULL,
    label TEXT NOT NULL,
    unit TEXT NOT NULL,
    value,
    source_id TEXT NOT NULL,
    provenance TEXT NOT NULL,
    quality TEXT NOT NULL,
    observed_at_farm TEXT,
    arrived_at TEXT
);
CREATE INDEX IF NOT EXISTS observation_asset ON observations(asset_id);
CREATE TABLE IF NOT EXISTS resources (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL UNIQUE,
    label TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS farm_state (
    workspace_id TEXT PRIMARY KEY REFERENCES demo_workspace(id),
    revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS farm_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    kind TEXT NOT NULL,
    audience TEXT NOT NULL,
    source_id TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    entity_revision INTEGER NOT NULL,
    workspace_revision INTEGER NOT NULL,
    farm_time TEXT NOT NULL,
    wall_time TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (workspace_id, kind, entity_id, entity_revision)
);
CREATE INDEX IF NOT EXISTS event_replay ON farm_events(workspace_id, id);
CREATE TABLE IF NOT EXISTS replay_config (
    workspace_id TEXT PRIMARY KEY REFERENCES demo_workspace(id),
    fixture TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS replay_clock (
    workspace_id TEXT PRIMARY KEY REFERENCES demo_workspace(id),
    run_id TEXT NOT NULL,
    context_epoch INTEGER NOT NULL,
    version INTEGER NOT NULL,
    state TEXT NOT NULL,
    tick INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS replay_ticks (
    run_id TEXT NOT NULL,
    tick INTEGER NOT NULL,
    arrived_at TEXT NOT NULL,
    PRIMARY KEY (run_id, tick)
);
CREATE TABLE IF NOT EXISTS replay_idle (
    workspace_id TEXT PRIMARY KEY REFERENCES replay_clock(workspace_id),
    mode TEXT NOT NULL,
    trigger TEXT,
    from_tick INTEGER,
    last_skip TEXT
);
CREATE TABLE IF NOT EXISTS replay_recovery (
    workspace_id TEXT PRIMARY KEY REFERENCES replay_clock(workspace_id),
    run_id TEXT NOT NULL,
    previous_state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inspection_isolation (
    job_id TEXT PRIMARY KEY REFERENCES inspection_jobs(id),
    run_id TEXT NOT NULL,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    starts_tick INTEGER NOT NULL,
    due_tick INTEGER NOT NULL
);
"""


@contextmanager
def connect(path: Path):
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        yield db


def initialize(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as db:
        db.execute("PRAGMA journal_mode = WAL")
        from .case_steering import SCHEMA as STEERING_SCHEMA
        from .vsf.inbox import RUNS_SCHEMA as VSF_RUNS_SCHEMA, SCHEMA as VSF_SCHEMA
        from .vsf.state import SCHEMA as VSF_STATE_SCHEMA

        db.executescript(SCHEMA + CASE_SCHEMA + WEATHER_SCHEMA + PLATFORM_SCHEMA + AI_SPEND_SCHEMA + RECOVERY_SCHEMA
                         + MEMORY_SCHEMA + STEERING_SCHEMA + AGENT_SETTINGS_SCHEMA + VSF_SCHEMA + VSF_RUNS_SCHEMA + VSF_STATE_SCHEMA)
        allow_conversation_tasks(db)
        allow_parallel_conversation_holds(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM farm_state WHERE workspace_id = ?", (WORKSPACE_ID,)).fetchone() is None:
                seed_demo(db)
                seed_farm(db)
                seed_observations(db)
                db.execute("INSERT INTO farm_state VALUES (?, 1)", (WORKSPACE_ID,))
                seed_events(db)
            else:
                # Repair the three IDs written by the original SOL-01 demo seed.
                db.executemany("UPDATE agent_roles SET id = ? WHERE id = ?", [
                    ("farm_manager", "farm-manager"),
                    ("platform_engineer", "platform-engineer"),
                    ("field_ops_manager", "field-ops-manager"),
                ])
            ensure_projections(db)
        flush_projections(db, path.parent)


def allow_parallel_conversation_holds(db: sqlite3.Connection) -> None:
    if any(column["name"] == "root_id" and column["pk"]
           for column in db.execute("PRAGMA table_info(platform_clock_hold)")):
        return
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("ALTER TABLE platform_clock_hold RENAME TO single_platform_clock_hold")
        db.execute(CLOCK_HOLD_SCHEMA)
        db.execute("INSERT INTO platform_clock_hold SELECT * FROM single_platform_clock_hold")
        db.execute("DROP TABLE single_platform_clock_hold")


def allow_conversation_tasks(db: sqlite3.Connection) -> None:
    if not any(column["name"] == "case_id" and column["notnull"]
               for column in db.execute("PRAGMA table_info(case_tasks)")):
        return
    # Preserve the task IDs, insertion order, and references from the existing ledgers.
    replacement = CASE_TASKS_SCHEMA.replace("case_tasks", "case_tasks_upgrade", 1)
    db.execute("PRAGMA foreign_keys = OFF")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(replacement)
            db.execute("INSERT INTO case_tasks_upgrade SELECT * FROM case_tasks ORDER BY rowid")
            db.execute("DROP TABLE case_tasks")
            db.execute("ALTER TABLE case_tasks_upgrade RENAME TO case_tasks")
    finally:
        db.execute("PRAGMA foreign_keys = ON")


def seed_events(db: sqlite3.Connection) -> None:
    wall_time = datetime.now(UTC).isoformat()
    payload = EventPayload(farm_id=FARM_ID).model_dump_json()
    db.executemany("""
        INSERT INTO farm_events (
            workspace_id, kind, audience, source_id, entity_id, entity_revision,
            workspace_revision, farm_time, wall_time, payload
        ) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?, ?)
    """, [
        (WORKSPACE_ID, "farm.seeded", "workspace", "farm-topology", FARM_ID,
         SAMPLE_FARM_TIME, wall_time, payload),
        (WORKSPACE_ID, "resources.seeded", "operator", "field-resources", "field-resources",
         SAMPLE_FARM_TIME, wall_time, payload),
    ])
