from datetime import datetime
from math import isclose
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

INSPECTION_SOURCE = "inspection-media"
VIEW_NAMES = ("rgb_wide", "rgb_detail", "ir_wide", "ir_detail")

Identity = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
CaptureID = Annotated[str, StringConstraints(pattern=r"^cap_[a-f0-9]{32}$")]
ImageID = Annotated[str, StringConstraints(pattern=r"^img_[a-f0-9]{32}$")]
Pixel = Annotated[int, Field(ge=0)]
Box = tuple[Pixel, Pixel, Pixel, Pixel]
Temperature = Annotated[float, Field(ge=-273.15)]
RADIOMETRY_FIELDS = ("t_min_c", "t_max_c", "t_ref_median_c", "delta_t_c", "emissivity",
                     "radiometry_scope", "radiometry_roi", "radiometry_asset_ids")


POAIrradiance = Annotated[float, Field(ge=0, strict=True)]
WindSpeed = Annotated[float, Field(ge=0, strict=True)]
ViewingAngle = Annotated[float, Field(ge=0, le=90, strict=True)]


def require_null_radiometry(metadata):
    if any(getattr(metadata, name, None) is not None for name in RADIOMETRY_FIELDS):
        raise ValueError("Unsupported radiometry fields must be null")


class CaptureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    asset_id: Identity
    simulation_run_id: Identity
    context_epoch: int = Field(ge=1)


class FrameGeometry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    modality: Literal["RGB", "IR"]
    media_type: Literal["image/jpeg"] = "image/jpeg"
    width_px: int = Field(gt=0, le=2048)
    height_px: int = Field(gt=0, le=2048)
    target_roi: Box
    reference_roi: Box | None
    target_module_ids: tuple[Identity, ...] = Field(min_length=1, max_length=26)

    @model_validator(mode="after")
    def check_rois(self):
        for roi in (self.target_roi, self.reference_roi):
            if roi is not None:
                left, top, right, bottom = roi
                if not (left < right <= self.width_px and top < bottom <= self.height_px):
                    raise ValueError("Frame ROI must be inside the image and have positive area")
        if self.reference_roi is not None:
            l1, t1, r1, b1 = self.target_roi
            l2, t2, r2, b2 = self.reference_roi
            if max(l1, l2) < min(r1, r2) and max(t1, t2) < min(b1, b2):
                raise ValueError("The target and reference ROIs must be distinct")
        if len(set(self.target_module_ids)) != len(self.target_module_ids):
            raise ValueError("A visible module may only be mapped once")
        return self


class Views(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    rgb_wide: ImageID
    rgb_detail: ImageID
    ir_wide: ImageID | None = None
    ir_detail: ImageID | None = None


class Geometry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    rgb_wide: FrameGeometry
    rgb_detail: FrameGeometry
    ir_wide: FrameGeometry | None = None
    ir_detail: FrameGeometry | None = None


class FootprintBounds(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    x: float
    y: float
    width: Annotated[float, Field(gt=0)]
    height: Annotated[float, Field(gt=0)]


class ThermalOperatingPoint(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    state: str
    target_current_a: float
    reference_current_a: float
    qualified: bool


class CaptureMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)

    schema_version: Literal[1] = 1
    capture_id: CaptureID
    simulation_run_id: Identity
    context_epoch: int = Field(ge=1)
    asset_ids: tuple[Identity, ...] = Field(min_length=1, max_length=1)
    reference_asset_id: Identity
    target_footprint: FootprintBounds
    reference_footprint: FootprintBounds
    captured_at_farm: datetime
    views: Views
    frame_geometry: Geometry
    media_provenance: Literal["generated", "prerecorded"]
    radiometry_provenance: Literal["simulated", "measured", "unavailable"]
    radiometry_scope: Literal["ir_detail_roi_1"] | None
    radiometry_roi: Box | None
    radiometry_asset_ids: tuple[Identity, ...] | None
    t_min_c: Temperature | None
    t_max_c: Temperature | None
    t_ref_median_c: Temperature | None
    delta_t_c: float | None
    emissivity: Annotated[float, Field(gt=0, le=1)] | None
    poa_w_m2: POAIrradiance | None
    wind_m_s: WindSpeed | None
    viewing_angle_deg: ViewingAngle | None
    thermal_operating_point: ThermalOperatingPoint | None = None
    quality: Literal["usable", "inconclusive"]
    quality_caveats: tuple[Identity, ...] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def check_capture(self):
        if self.captured_at_farm.utcoffset() is None:
            raise ValueError("Capture time must include a UTC offset")
        if self.reference_asset_id in self.asset_ids:
            raise ValueError("The reference must be a different physical string")
        ids = self.views.model_dump(exclude_none=True)
        geometry = self.frame_geometry.model_dump(exclude_none=True)
        if (set(ids) not in (set(VIEW_NAMES[:2]), set(VIEW_NAMES)) or set(ids) != set(geometry)
                or len(set(ids.values())) != len(ids)):
            raise ValueError("Captures require distinct RGB views and may include a matched pair of IR views")
        for extent in ("wide", "detail"):
            rgb = getattr(self.frame_geometry, f"rgb_{extent}")
            ir = getattr(self.frame_geometry, f"ir_{extent}")
            if rgb.modality != "RGB" or (ir is not None and (ir.modality != "IR"
                    or rgb.model_dump(exclude={"modality"}) != ir.model_dump(exclude={"modality"}))):
                raise ValueError("Paired RGB and IR frame geometry must match")
        wide, detail = self.frame_geometry.rgb_wide, self.frame_geometry.rgb_detail
        if wide.reference_roi is None or detail.reference_roi is not None:
            raise ValueError("The reference is mapped in the wide pair")
        if len(wide.target_module_ids) != 26 or not set(detail.target_module_ids) < set(wide.target_module_ids):
            raise ValueError("Detail modules must be a strict subset of the mapped string")
        if self.radiometry_provenance == "measured" and self.media_provenance == "generated":
            raise ValueError("Generated imagery cannot provide measured temperatures")
        if self.radiometry_provenance == "unavailable":
            require_null_radiometry(self)
            return self
        if self.views.ir_detail is None or self.quality != "usable" or self.radiometry_scope is None or self.radiometry_roi is None:
            raise ValueError("Radiometry requires a usable mapped IR detail region")
        mapped_assets = {self.asset_ids[0], *detail.target_module_ids}
        if (self.radiometry_asset_ids is None or len(self.radiometry_asset_ids) != 1
                or self.radiometry_asset_ids[0] not in mapped_assets):
            raise ValueError("Radiometry must reference the target string or a mapped detail module")
        left, top, right, bottom = self.radiometry_roi
        xl, yt, xr, yb = detail.target_roi
        if not (xl <= left < right <= xr and yt <= top < bottom <= yb):
            raise ValueError("Radiometry must map inside the IR detail target region")
        if self.t_min_c is not None and self.t_max_c is not None and self.t_min_c > self.t_max_c:
            raise ValueError("Minimum temperature must not exceed the maximum")
        if self.t_max_c is not None and self.t_ref_median_c is not None:
            if self.delta_t_c is None or not isclose(self.delta_t_c, self.t_max_c - self.t_ref_median_c, abs_tol=1e-6):
                raise ValueError("Delta temperature must equal maximum minus reference median")
        elif self.delta_t_c is not None:
            raise ValueError("Delta temperature requires a maximum and reference median")
        return self
