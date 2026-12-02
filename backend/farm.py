import sqlite3
from pathlib import Path

from .connector_reads import asset_summary
from .contracts import Asset, Capacity, FarmSnapshot, Position, Resource, Site
from .demo import FarmReadScope
from .observations import TELEMETRY_SOURCE, read_observations
from .replay import read_clock
from .replay_measurements import replay_samples
from .seed import FARM_ID, METER_ID, WORKSPACE_ID
from .storage import connect


def asset_from_row(row: sqlite3.Row) -> Asset:
    data = dict(row)
    position = Position(**data)
    return Asset(**data, position=position)


def read_snapshot(db_path: Path, scope: FarmReadScope, asset_id: str, *, include_imports=True) -> FarmSnapshot | None:
    if not scope.allows(WORKSPACE_ID, "farm-topology"):
        raise PermissionError("Farm topology is outside this task's source scope")

    with connect(db_path) as db:
        db.execute("BEGIN")
        asset = db.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        if asset is None:
            return None

        ancestry = []
        parent_id = asset["parent_id"]
        while parent_id:
            parent = db.execute("SELECT * FROM assets WHERE id = ?", (parent_id,)).fetchone()
            ancestry.append(asset_from_row(parent))
            parent_id = parent["parent_id"]

        children = children_of(db, asset_id)
        map_peers = children_of(db, asset["parent_id"]) if asset["kind"] == "module" else []
        counts = db.execute("""
            SELECT kind, COUNT(*) AS count FROM assets
            WHERE kind IN ('block', 'inverter', 'mppt', 'string', 'module') GROUP BY kind
        """)
        root = db.execute("SELECT dc_kw, ac_kw FROM assets WHERE id = ?", (FARM_ID,)).fetchone()
        site = db.execute("SELECT * FROM farm_site WHERE asset_id = ?", (FARM_ID,)).fetchone()
        site_info = Site(**dict(site))
        selected = asset_from_row(asset)
        ancestry.reverse()
        revision = db.execute(
            "SELECT revision FROM farm_state WHERE workspace_id = ?", (scope.workspace_id,),
        ).fetchone()[0]
        resources = []
        if scope.allows(WORKSPACE_ID, "field-resources"):
            resources = [Resource(**dict(row)) for row in db.execute("SELECT * FROM resources ORDER BY rowid")]
        observations = []
        replay = None
        if scope.allows(WORKSPACE_ID, TELEMETRY_SOURCE):
            replay = read_clock(db, site_info)
            reader = None if replay is None else lambda id: replay_samples(db, site_info, replay, id)
            observations = read_observations(db, selected, ancestry, reader)
        return FarmSnapshot(
            revision=revision,
            asset=selected,
            ancestry=ancestry,
            children=children,
            map_peers=map_peers,
            counts={row["kind"]: row["count"] for row in counts},
            capacity=Capacity(**dict(root), mount=site["mount"]),
            site=site_info,
            export_meter_id=METER_ID,
            resources=resources,
            observations=observations,
            imported_observations=asset_summary(db, scope, asset_id) if include_imports else [],
            replay=replay,
        )


def children_of(db: sqlite3.Connection, parent_id: str) -> list[Asset]:
    return [asset_from_row(row) for row in db.execute(
        "SELECT * FROM assets WHERE parent_id = ? ORDER BY id", (parent_id,),
    )]
