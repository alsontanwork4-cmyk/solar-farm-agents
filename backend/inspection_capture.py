"""Capture and retrieve frozen representative imagery at a committed simulator minute."""

import sqlite3
from dataclasses import dataclass
from hashlib import sha256
from math import isclose
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from .field_ops_media import MissingFrame
from .inspection_catalog import VisualState, catalog
from .inspection_contracts import (
    CaptureMetadata, CaptureRequest, FootprintBounds, Geometry, RADIOMETRY_FIELDS, ThermalOperatingPoint, VIEW_NAMES, Views,
)
from .replay import read_clock, site_for_replay
from .replay_measurements import replay_model
from .seed import FARM_ID, WORKSPACE_ID
from .storage import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS inspection_footprints (
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    context_epoch INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    asset_id TEXT NOT NULL REFERENCES assets(id),
    physical_state TEXT NOT NULL,
    PRIMARY KEY (workspace_id, run_id, context_epoch, asset_id, tick)
);
CREATE TABLE IF NOT EXISTS inspection_captures (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    context_epoch INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    captured_at_farm TEXT NOT NULL,
    metadata TEXT NOT NULL,
    FOREIGN KEY (run_id, tick) REFERENCES replay_ticks(run_id, tick)
);
CREATE INDEX IF NOT EXISTS inspection_capture_scope ON inspection_captures(workspace_id, run_id, context_epoch);
CREATE TABLE IF NOT EXISTS inspection_pixels (
    sha256 TEXT PRIMARY KEY,
    pixels BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS inspection_frames (
    id TEXT PRIMARY KEY,
    capture_id TEXT NOT NULL REFERENCES inspection_captures(id),
    sha256 TEXT NOT NULL REFERENCES inspection_pixels(sha256)
);
"""
MIN_THERMAL_STRING_CURRENT_A = 1.0


class MediaUnavailable(Exception):
    pass


class CaptureMissing(Exception):
    pass


class CaptureContextChanged(Exception):
    pass


class PhysicalFootprint(BaseModel):
    """Trusted simulator inputs. Surface transmission describes the remaining unwashed area."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    surface_transmission: float = Field(default=0.995, ge=0, le=1)
    cleaned_fraction: float = Field(default=0, ge=0, le=1)
    cleaned_from_low_x: bool = True
    cell_excess_c: float = Field(default=0, ge=0, le=100)
    substring_excess_c: float = Field(default=0, ge=0, le=100)
    string_excess_c: float = Field(default=0, ge=0, le=100)
    affected_module_id: str | None = None
    shade_fraction: float = Field(default=0, ge=0, le=1)
    reflected_fraction: float = Field(default=0, ge=0, le=1)

    @property
    def excess_c(self) -> float:
        return self.cell_excess_c + self.substring_excess_c + self.string_excess_c


def record_footprint(
    db: sqlite3.Connection, simulation_run_id: str, context_epoch: int, asset_id: str, physical: PhysicalFootprint,
) -> None:
    """Commit physical changes in the caller's simulator write transaction."""
    if not db.in_transaction:
        raise ValueError("Recording inspection state requires a simulator write transaction")
    clock = read_clock(db, site_for_replay(db))
    if (clock.run_id, clock.context_epoch) != (simulation_run_id, context_epoch):
        raise CaptureContextChanged("The simulation changed. Refresh the farm clock.")
    if db.execute("SELECT 1 FROM assets WHERE id = ? AND kind = 'string'", (asset_id,)).fetchone() is None:
        raise ValueError("Physical state must be recorded against a string footprint")
    if physical.affected_module_id and db.execute(
        "SELECT 1 FROM assets WHERE id = ? AND parent_id = ? AND kind = 'module'",
        (physical.affected_module_id, asset_id),
    ).fetchone() is None:
        raise ValueError("The affected module is outside the physical footprint")
    db.execute("""
        INSERT INTO inspection_footprints VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT DO UPDATE SET physical_state = excluded.physical_state
    """, (WORKSPACE_ID, simulation_run_id, context_epoch, clock.tick, asset_id, physical.model_dump_json()))


def _physical(db, clock, asset_id, default_transmission):
    row = db.execute("""
        SELECT physical_state FROM inspection_footprints
        WHERE workspace_id = ? AND run_id = ? AND context_epoch = ? AND asset_id = ? AND tick <= ?
        ORDER BY tick DESC LIMIT 1
    """, (WORKSPACE_ID, clock.run_id, clock.context_epoch, asset_id, clock.tick)).fetchone()
    return (PhysicalFootprint.model_validate_json(row[0]) if row
            else PhysicalFootprint(surface_transmission=default_transmission))


def _appearance(physical: PhysicalFootprint, modules: tuple[str, ...]) -> VisualState | None:
    p = physical
    if 0.25 <= p.reflected_fraction <= 0.70:
        return "glare_inconclusive"
    if p.reflected_fraction:
        return None
    has_deposits = p.surface_transmission < 0.98 and p.cleaned_fraction < 1
    if p.shade_fraction:
        return "shading" if not (has_deposits or p.excess_c) and 0.40 <= p.shade_fraction <= 0.70 else None
    if p.excess_c:
        if has_deposits or p.affected_module_id not in (None, modules[6]):
            return None
        if 14 <= p.cell_excess_c <= 34 and p.excess_c == p.cell_excess_c and p.affected_module_id:
            return "hotspot_cell"
        if 9 <= p.substring_excess_c <= 24 and p.excess_c == p.substring_excess_c and p.affected_module_id:
            return "hotspot_diode"
        if 6 <= p.string_excess_c <= 18 and p.excess_c == p.string_excess_c and p.affected_module_id is None:
            return "hotspot_string_uniform"
        return None
    if p.cleaned_fraction == 1:
        return "clean"
    if not has_deposits:
        return "healthy_control" if p.cleaned_fraction == 0 else None
    if p.cleaned_fraction:
        if 0.38 <= p.cleaned_fraction <= 0.54 and p.cleaned_from_low_x and 0.72 <= p.surface_transmission < 0.92:
            return "partially_cleaned"
        return None
    if p.surface_transmission >= 0.92:
        return "soiled_light"
    return "soiled_heavy" if p.surface_transmission >= 0.72 else None


@dataclass(frozen=True)
class Footprint:
    position: int
    inverter_id: str
    target_modules: tuple[str, ...]
    target_bounds: FootprintBounds
    reference_id: str
    reference_modules: tuple[str, ...]
    reference_bounds: FootprintBounds


def _footprint(db, asset_id: str) -> Footprint:
    strings = db.execute("""
        SELECT s.*, m.parent_id AS inverter_id FROM assets s JOIN assets m ON m.id = s.parent_id
        WHERE s.kind = 'string' AND m.kind = 'mppt' AND
            s.parent_id = (SELECT parent_id FROM assets WHERE id = ? AND kind = 'string')
        ORDER BY s.x
    """, (asset_id,)).fetchall()
    if len(strings) != 2 or not isclose(strings[0]["y"], strings[1]["y"]):
        raise MediaUnavailable("No compatible two-string footprint is available for this asset.")
    rows = [db.execute("""
        SELECT id, row_id, x, y, width, height FROM assets
        WHERE kind = 'module' AND parent_id = ? ORDER BY y, x
    """, (string["id"],)).fetchall() for string in strings]
    if not _matches_geometry(strings, rows):
        raise MediaUnavailable("No imagery matches the physical row geometry.")
    position = 0 if strings[0]["id"] == asset_id else 1
    bounds = [FootprintBounds(**{key: string[key] for key in ("x", "y", "width", "height")}) for string in strings]
    return Footprint(
        position, strings[position]["inverter_id"], tuple(row["id"] for row in rows[position]), bounds[position],
        strings[1 - position]["id"], tuple(row["id"] for row in rows[1 - position]), bounds[1 - position],
    )


def _matches_geometry(strings, rows) -> bool:
    # The table shows two 13-column rows, with the parallel strings adjacent in each row.
    if any(len(modules) != 26 for modules in rows):
        return False
    if len({row["row_id"] for row in rows[0]}) != 2:
        return False
    if any(left["row_id"] is None or left["row_id"] != right["row_id"] for left, right in zip(*rows, strict=True)):
        return False
    for string, modules in zip(strings, rows, strict=True):
        if not isclose(string["width"], 5.5) or not isclose(string["height"], 5.25):
            return False
        first = modules[0]
        for index, module in enumerate(modules):
            row, column = divmod(index, 13)
            if (module["row_id"] != modules[row * 13]["row_id"]
                    or not isclose(module["x"] - first["x"], 0.4 * column, abs_tol=1e-6)
                    or not isclose(module["y"] - first["y"], 2.5 * row, abs_tol=1e-6)
                    or not isclose(module["width"], 0.36) or not isclose(module["height"], 2.25)):
                return False
        if not isclose(first["x"] - string["x"], 0.15) or not isclose(first["y"] - string["y"], 0.25):
            return False
    return isclose(strings[1]["x"] - strings[0]["x"], 5.75)


@dataclass(frozen=True)
class CaptureFrame:
    id: str
    media_type: str
    data: bytes


@dataclass(frozen=True)
class SelectedCapture:
    metadata: CaptureMetadata
    frames: tuple[CaptureFrame, ...]


class InspectionCaptureService:
    def __init__(self, path: Path):
        self.path = path

    def initialize(self):
        with connect(self.path) as db:
            db.executescript(SCHEMA)

    def restrict_legacy_rgb_jobs(self):
        """Remove links to IR from RGB job captures written before instrument filtering."""
        with connect(self.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""
                SELECT c.id, c.metadata FROM inspection_jobs j JOIN inspection_captures c
                  ON c.id = json_extract(j.record, '$.evidence.capture.capture_id')
                WHERE json_extract(j.record, '$.quote.inspection_type') IN ('drone_rgb', 'ground_visual')
                  AND json_extract(c.metadata, '$.views.ir_wide') IS NOT NULL
            """).fetchall()
            for row in rows:
                capture = CaptureMetadata.model_validate_json(row["metadata"])
                record = capture.model_dump()
                for field in ("views", "frame_geometry"):
                    record[field] = {name: record[field][name] for name in VIEW_NAMES[:2]}
                record.update(dict.fromkeys(RADIOMETRY_FIELDS))
                record.update(radiometry_provenance="unavailable", quality_caveats=rgb_caveats(capture.quality))
                restricted = CaptureMetadata.model_validate(record)
                db.execute("UPDATE inspection_captures SET metadata = ? WHERE id = ?", (restricted.model_dump_json(), row["id"]))
                db.execute("DELETE FROM inspection_frames WHERE capture_id = ? AND id IN (?, ?)",
                           (row["id"], capture.views.ir_wide, capture.views.ir_detail))

    def is_current(self, workspace_id: str, run_id: str, context_epoch: int) -> bool:
        with connect(self.path) as db:
            return db.execute("""
                SELECT 1 FROM replay_clock WHERE workspace_id = ? AND run_id = ? AND context_epoch = ?
            """, (workspace_id, run_id, context_epoch)).fetchone() is not None

    def capture(self, workspace_id: str, request: CaptureRequest) -> CaptureMetadata:
        with connect(self.path) as db, db:
            db.execute("BEGIN IMMEDIATE")
            return self.capture_at_current_tick(db, workspace_id, request)

    def capture_at_current_tick(self, db, workspace_id: str, request: CaptureRequest, *, infrared=True) -> CaptureMetadata:
        """Bind imagery inside the caller's simulator write transaction."""
        if not db.in_transaction:
            raise ValueError("Binding inspection media requires a simulator write transaction")
        site, clock = _context(db, workspace_id)
        if (clock.run_id, clock.context_epoch) != (request.simulation_run_id, request.context_epoch):
            raise CaptureContextChanged("The simulation changed. Refresh the farm clock.")
        plan = _footprint(db, request.asset_id)
        model = replay_model(db, site)
        minute = model.minute(clock.tick)
        inverter = next(item for item in model.inverters if item.asset_id == plan.inverter_id)
        weather = minute.weather[inverter.side]
        mount = db.execute("SELECT mount FROM farm_site WHERE asset_id = ?", (FARM_ID,)).fetchone()[0]
        if (mount != "fixed_tilt" or not 0 <= site.tilt_deg <= 20
                or not 350 <= weather.poa <= 1000 or not 0 <= weather.wind <= 8
                or model.weather_readings(clock.tick)["rain"] > 0 or model.fixture.health != 1
                or minute.inverters[inverter.asset_id].operating_dc_kw <= 0):
            raise MediaUnavailable("No catalog imagery is compatible with the current operating conditions.")
        reference = _physical(db, clock, plan.reference_id, model.string_baseline(clock.tick, plan.reference_id)[0])
        if _appearance(reference, plan.reference_modules) not in {"healthy_control", "clean"}:
            raise MediaUnavailable("No compatible healthy neighboring reference is available.")
        physical = _physical(db, clock, request.asset_id, model.string_baseline(clock.tick, request.asset_id)[0])
        window = model.string_window(clock.tick, request.asset_id)
        if window and window.reflected_fraction and not physical.reflected_fraction:
            physical = physical.model_copy(update={"reflected_fraction": window.reflected_fraction})
        state = _appearance(physical, plan.target_modules)
        try:
            template = next((item for item in catalog()
                             if item.state == state and item.target_position == plan.position), None)
        except (OSError, ValueError) as exc:
            raise MediaUnavailable("Catalog imagery is unavailable for this footprint.") from exc
        if template is None:
            raise MediaUnavailable("No catalog imagery is compatible with the current footprint conditions.")

        operating_point = None
        if infrared:
            string_inputs = [tuple(row) for row in db.execute(
                "SELECT id, dc_kw FROM assets WHERE id IN (?, ?)", (request.asset_id, plan.reference_id),
            )]
            _, currents = model.string_operating_point(clock.tick, plan.inverter_id, string_inputs)
            inverter_state = minute.inverters[inverter.asset_id].state
            operating_point = ThermalOperatingPoint(
                state=inverter_state, target_current_a=round(currents[request.asset_id], 4),
                reference_current_a=round(currents[plan.reference_id], 4),
                qualified=inverter_state == "Operating" and min(currents.values()) >= MIN_THERMAL_STRING_CURRENT_A,
            )
        thermal_supported = operating_point is not None and operating_point.qualified
        names = VIEW_NAMES if thermal_supported else VIEW_NAMES[:2]
        views = Views(**{name: f"img_{uuid4().hex}" for name in names})
        geometry = Geometry(**{name: template.frames[name].geometry(name, plan.target_modules) for name in names})
        has_radiometry = thermal_supported and state in {"hotspot_cell", "hotspot_diode", "hotspot_string_uniform"}
        glare = state == "glare_inconclusive"
        inconclusive = glare or (infrared and not thermal_supported)
        caveats = (["Representative synthetic imagery. IR colors are illustrative."] if thermal_supported
                   else list(rgb_caveats("inconclusive" if glare else "usable")))
        if has_radiometry:
            caveats.append("Simulated temperatures come from the physical model, separate from the colorized image.")
        if glare and thermal_supported:
            caveats.append("Reflection obscures the target. Surface and thermal interpretation are inconclusive.")
        if infrared and not thermal_supported:
            caveats.append("Thermal comparison needs an operating inverter and at least 1 A on both strings. RGB shows surface context.")
        detail = template.frames["ir_detail"]
        roi = (detail.target_roi if state == "hotspot_string_uniform" else detail.center_roi) if has_radiometry else None
        ref_c = round(weather.module, 2) if has_radiometry else None
        delta_c = round(physical.excess_c, 2) if has_radiometry else None
        peak_c = round(ref_c + delta_c, 2) if ref_c is not None and delta_c is not None else None
        metadata = CaptureMetadata(
            capture_id=f"cap_{uuid4().hex}", simulation_run_id=clock.run_id, context_epoch=clock.context_epoch,
            asset_ids=(request.asset_id,), reference_asset_id=plan.reference_id, captured_at_farm=clock.farm_time,
            target_footprint=plan.target_bounds, reference_footprint=plan.reference_bounds,
            views=views, frame_geometry=geometry, media_provenance="generated",
            radiometry_provenance="simulated" if has_radiometry else "unavailable",
            radiometry_scope="ir_detail_roi_1" if has_radiometry else None, radiometry_roi=roi,
            radiometry_asset_ids=(physical.affected_module_id or request.asset_id,) if has_radiometry else None,
            t_min_c=peak_c if state == "hotspot_string_uniform" else ref_c, t_ref_median_c=ref_c,
            t_max_c=peak_c, delta_t_c=delta_c, emissivity=None,
            poa_w_m2=round(weather.poa, 1), wind_m_s=round(weather.wind, 2),
            viewing_angle_deg=(8.0, 11.0)[plan.position],
            thermal_operating_point=operating_point, quality="inconclusive" if inconclusive else "usable",
            quality_caveats=tuple(caveats),
        )
        try:
            frames = [(getattr(views, name), template.frames[name].sha256, template.frames[name].read_pixels())
                      for name in names]
        except MissingFrame as exc:
            raise MediaUnavailable("Catalog imagery is unavailable for this footprint.") from exc
        db.execute("INSERT INTO inspection_captures VALUES (?, ?, ?, ?, ?, ?, ?)", (
            metadata.capture_id, workspace_id, clock.run_id, clock.context_epoch, clock.tick,
            clock.farm_time.isoformat(), metadata.model_dump_json(),
        ))
        db.executemany("INSERT OR IGNORE INTO inspection_pixels VALUES (?, ?)", ((digest, data) for _, digest, data in frames))
        db.executemany("INSERT INTO inspection_frames VALUES (?, ?, ?)", (
            (frame_id, metadata.capture_id, digest) for frame_id, digest, _ in frames
        ))
        return metadata

    def list_captures(self, workspace_id, limit, offset) -> list[CaptureMetadata]:
        with connect(self.path) as db:
            db.execute("BEGIN")
            _, clock = _context(db, workspace_id)
            rows = db.execute("""
                SELECT * FROM inspection_captures WHERE workspace_id = ? AND run_id = ? AND context_epoch = ?
                ORDER BY rowid DESC LIMIT ? OFFSET ?
            """, (workspace_id, clock.run_id, clock.context_epoch, limit, offset))
            return [_metadata(row, clock) for row in rows]

    def get_capture(self, workspace_id, capture_id) -> CaptureMetadata:
        with connect(self.path) as db:
            db.execute("BEGIN")
            return _find_capture(db, workspace_id, capture_id)

    def get_frame(self, workspace_id, capture_id, frame_id) -> CaptureFrame:
        with connect(self.path) as db:
            db.execute("BEGIN")
            return _frame(db, _find_capture(db, workspace_id, capture_id), frame_id)

    def select(self, workspace_id, capture_id) -> SelectedCapture:
        with connect(self.path) as db:
            db.execute("BEGIN")
            metadata = _find_capture(db, workspace_id, capture_id)
            return SelectedCapture(metadata, tuple(_frame(db, metadata, frame_id)
                                                   for frame_id in metadata.views.model_dump(exclude_none=True).values()))


def rgb_caveats(quality):
    return ("Representative synthetic RGB imagery.",) + (
        ("Reflection obscures the mapped surface.",) if quality == "inconclusive" else ()
    )


def _context(db, workspace_id):
    if workspace_id != WORKSPACE_ID:
        raise CaptureMissing("Inspection capture not found in the current simulation.")
    site = site_for_replay(db)
    return site, read_clock(db, site)


def _metadata(row, clock):
    metadata = CaptureMetadata.model_validate_json(row["metadata"])
    if (metadata.capture_id != row["id"] or metadata.context_epoch != clock.context_epoch
            or metadata.simulation_run_id != clock.run_id or row["tick"] > clock.tick
            or metadata.captured_at_farm.isoformat() != row["captured_at_farm"]):
        raise CaptureMissing("Inspection capture not found in the current simulation.")
    return metadata


def _find_capture(db, workspace_id, capture_id):
    _, clock = _context(db, workspace_id)
    row = db.execute("""
        SELECT * FROM inspection_captures WHERE id = ? AND workspace_id = ? AND run_id = ? AND context_epoch = ?
    """, (capture_id, workspace_id, clock.run_id, clock.context_epoch)).fetchone()
    if row is None:
        raise CaptureMissing("Inspection capture not found in the current simulation.")
    return _metadata(row, clock)


def _frame(db, metadata, frame_id):
    name = next((name for name in VIEW_NAMES if getattr(metadata.views, name) == frame_id), None)
    if name is None:
        raise CaptureMissing("Inspection frame not found in this capture.")
    row = db.execute("""
        SELECT p.sha256, p.pixels FROM inspection_frames f JOIN inspection_pixels p ON p.sha256 = f.sha256
        WHERE f.capture_id = ? AND f.id = ?
    """, (metadata.capture_id, frame_id)).fetchone()
    if row is None or sha256(row["pixels"]).hexdigest() != row["sha256"]:
        raise CaptureMissing("Inspection frame not found in this capture.")
    return CaptureFrame(frame_id, getattr(metadata.frame_geometry, name).media_type, row["pixels"])
