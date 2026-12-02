import sqlite3
from datetime import UTC, datetime

from .case_contracts import CaseEvidence, CaseSummary, OperatorInvestigationRequest, WeatherEpisode, WeatherInvestigation
from .case_store import case_summary, record_candidate
from .contracts import Persona
from .detector import Candidate, DetectorMemory
from .platform_store import supersede_snapshot
from .replay_contracts import ReplayClock
from .seed import FARM_ID, WORKSPACE_ID

WEATHER_SCHEMA = """
CREATE TABLE IF NOT EXISTS weather_episodes (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    run_id TEXT NOT NULL,
    onset_tick INTEGER NOT NULL,
    record TEXT NOT NULL,
    UNIQUE (workspace_id, run_id, onset_tick)
);
CREATE TABLE IF NOT EXISTS weather_requests (
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    run_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    command_id TEXT NOT NULL,
    episode_id TEXT NOT NULL REFERENCES weather_episodes(id),
    PRIMARY KEY (workspace_id, run_id, actor_id, command_id)
);
"""


class WeatherRequestConflict(Exception):
    pass


class WeatherEpisodeNotFound(Exception):
    pass


def save_episode(db: sqlite3.Connection, episode: WeatherEpisode) -> None:
    db.execute("""
        INSERT INTO weather_episodes VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET record = excluded.record
    """, (episode.id, WORKSPACE_ID, episode.run_id, episode.onset_tick, episode.model_dump_json()))


def weather_episodes(db: sqlite3.Connection, workspace_id: str, run_id: str) -> list[WeatherEpisode]:
    rows = db.execute("""
        SELECT record FROM weather_episodes WHERE workspace_id = ? AND run_id = ? ORDER BY onset_tick DESC LIMIT 20
    """, (workspace_id, run_id))
    return [WeatherEpisode.model_validate_json(row["record"]) for row in rows]


def record_weather_case(db, clock, episode, evidence, farm_time, wall_time, *, actor="detector", cause=None, request=None):
    case = record_candidate(
        db, clock, Candidate(FARM_ID, "weather", evidence, weather_episode_id=episode.id),
        farm_time, wall_time, actor_id=actor, causation_id=cause, operator_request=request,
    )
    episode.case_id = case.id
    return case


def request_investigation(
    db: sqlite3.Connection, clock: ReplayClock, memory: DetectorMemory,
    episode_id: str, actor: Persona, request: WeatherInvestigation,
) -> CaseSummary:
    if clock.run_id != request.run_id:
        raise WeatherRequestConflict("The replay changed. Refresh the drop and try again.")
    stored = db.execute("""
        SELECT record FROM weather_episodes WHERE id = ? AND workspace_id = ? AND run_id = ?
    """, (episode_id, WORKSPACE_ID, clock.run_id)).fetchone()
    if stored is None:
        raise WeatherEpisodeNotFound
    episode = WeatherEpisode.model_validate_json(stored["record"])
    prior = db.execute("""
        SELECT episode_id FROM weather_requests WHERE workspace_id = ? AND run_id = ? AND actor_id = ? AND command_id = ?
    """, (WORKSPACE_ID, clock.run_id, actor.id, request.command_id)).fetchone()
    if prior is None and clock.version != request.version:
        raise WeatherRequestConflict("The replay changed. Refresh the drop and try again.")
    if prior is not None and prior["episode_id"] != episode_id:
        raise WeatherRequestConflict("This command already requested investigation of another drop.")
    db.execute("INSERT OR IGNORE INTO weather_requests VALUES (?, ?, ?, ?, ?)",
               (WORKSPACE_ID, clock.run_id, actor.id, request.command_id, episode.id))
    case = None
    if episode.case_id:
        row = db.execute("SELECT * FROM operational_cases WHERE id = ?", (episode.case_id,)).fetchone()
        case = case_summary(row)
        recorded = db.execute("""
            SELECT 1 FROM case_evidence WHERE case_id = ? AND rule = 'operator_request'
        """, (case.id,)).fetchone()
        if recorded:
            return case

    request_evidence = CaseEvidence(
        rule="operator_request", tick=clock.tick, farm_time=clock.farm_time, asset_id=FARM_ID,
        quality="usable", summary=f"{actor.label} requested investigation of this production drop",
    )
    previous = case
    case = record_weather_case(
        db, clock, episode, [*episode.evidence, request_evidence], clock.farm_time, datetime.now(UTC),
        actor=actor.id, cause=f"{clock.run_id}:{actor.id}:{request.command_id}",
        request=OperatorInvestigationRequest(message_id=request_evidence.id, actor_id=actor.id, asset_id=FARM_ID,
                                             question="Investigate this production drop", truncated=False),
    )
    save_episode(db, episode)
    if memory.weather and memory.weather.episode.id == episode.id:
        memory.weather.episode.case_id = case.id
    if previous and previous.revision != case.revision and clock.diagnostic_hold_task_id:
        if clock.diagnostic_hold_task_id == f"{case.id}:diagnostic":
            case = supersede_snapshot(db, clock, clock.diagnostic_hold_task_id) or case
        else:
            from .inspection_workflow import settle_superseded
            settle_superseded(db, clock, case)
    return case
