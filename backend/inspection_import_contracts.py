from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictInt, field_validator, model_validator

from .connector_contracts import AssetID, ConnectorInput, Label, PreviewIssue, SnapshotGrant, SnapshotIngestion
from .inspection_contracts import (
    FootprintBounds, FrameGeometry, ImageID, POAIrradiance, Temperature, ViewingAngle, WindSpeed, require_null_radiometry,
)
from .snapshot_import import SnapshotError, time_value

MAX_FRAME_BYTES = 512 * 1024
MAX_FRAME_PIXELS = 960 * 544
MAX_FRAMES = 4
MAX_VIDEO_BYTES = 6 * 1024 * 1024
MAX_UPLOAD_BYTES = MAX_VIDEO_BYTES + 4
UPLOAD_SECONDS = 10
WORKSPACE_MEDIA_BYTES = 64 * 1024 * 1024
MediaView = Literal["rgb_wide", "rgb_detail", "ir_wide", "ir_detail"]
Offset = Annotated[StrictInt, Field(ge=0, lt=4000, multiple_of=250)]


class FrameMapping(ConnectorInput):
    view: MediaView
    target_roi: tuple[Annotated[StrictInt, Field(ge=0)], Annotated[StrictInt, Field(ge=0)],
                      Annotated[StrictInt, Field(ge=0)], Annotated[StrictInt, Field(ge=0)]]
    target_module_ids: tuple[AssetID, ...] = Field(min_length=1, max_length=26)
    offset_ms: Offset | None = None


class ImportConditions(ConnectorInput):
    model_config = {"extra": "forbid", "allow_inf_nan": False}

    captured_at: AwareDatetime | None
    media_provenance: Literal["generated", "prerecorded"]
    radiometry_provenance: Literal["unavailable"]
    t_min_c: Temperature | None = None
    t_max_c: Temperature | None = None
    t_ref_median_c: Temperature | None = None
    delta_t_c: float | None = None
    emissivity: Annotated[float, Field(gt=0, le=1)] | None = None
    poa_w_m2: POAIrradiance | None = None
    wind_m_s: WindSpeed | None = None
    viewing_angle_deg: ViewingAngle | None = None

    @model_validator(mode="after")
    def validate_radiometry(self):
        require_null_radiometry(self)
        return self



    @field_validator("captured_at", mode="before")
    @classmethod
    def validate_civil_time(cls, value):
        if value is not None and not isinstance(value, datetime):
            try:
                time_value(value, None)
            except SnapshotError:
                raise ValueError("Use an ISO 8601 capture time with an explicit UTC offset or leave it unknown.") from None
        return value


class InspectionImportConfig(ImportConditions):
    kind: Literal["inspection_media"]
    name: Label
    format: Literal["jpeg", "y4m"]
    asset_id: AssetID
    frames: list[FrameMapping] = Field(min_length=1, max_length=MAX_FRAMES)

    @model_validator(mode="after")
    def check_selection(self):
        keys = [(frame.view, frame.offset_ms) for frame in self.frames]
        if self.format == "jpeg":
            if len(set(keys)) != len(keys) or any(offset is not None for _, offset in keys):
                raise ValueError("Choose a distinct view for each JPEG, without video offsets.")
        elif (len({offset for _, offset in keys}) != len(keys)
              or any(offset is None or not view.startswith("rgb_") for view, offset in keys)):
            raise ValueError("Choose distinct RGB video offsets on the 250 ms frame grid.")
        return self


class ImportArtifact(ConnectorInput):
    id: ImageID
    media_type: Literal["image/jpeg", "application/octet-stream"]
    sha256: str
    byte_count: int


class ImportedFrame(ImportArtifact):
    original_id: ImageID
    view: MediaView
    geometry: FrameGeometry
    offset_ms: Offset | None


class ImportedCapture(ImportConditions):
    id: str
    source_id: str
    configuration_revision: int
    asset_id: AssetID
    target_footprint: FootprintBounds
    reference_asset_id: None = None
    aligned: Literal[False] = False
    source_kind: Literal["inspection_snapshot"] = "inspection_snapshot"
    metadata_attribution: Literal["operator_declared"] = "operator_declared"
    tested_at: AwareDatetime
    video_duration_ms: int | None = None
    originals: list[ImportArtifact]
    frames: list[ImportedFrame]
    quality_caveats: list[str]


class InspectionImportPreview(ConnectorInput):
    revision: int
    configuration_revision: int
    tested_at: AwareDatetime
    passed: bool
    issues: list[PreviewIssue]
    discovered_assets: list[AssetID]
    capture: ImportedCapture | None


class InspectionImportConnector(ConnectorInput):
    id: str
    name: str
    kind: Literal["inspection_media"] = "inspection_media"
    revision: int
    configuration_revision: int
    config: InspectionImportConfig
    enabled: bool
    health: Literal["untested", "healthy", "failed"]
    capabilities: list[Literal["get_selected_frames"]] = ["get_selected_frames"]
    resources: list[AssetID]
    grants: list[SnapshotGrant]
    last_test: InspectionImportPreview | None
    ingestion: SnapshotIngestion | None
