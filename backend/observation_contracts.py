from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IrradiancePlane(BaseModel):
    model_config = ConfigDict(frozen=True)

    tilt_deg: float = Field(ge=0, le=90)
    azimuth_deg: float = Field(ge=0, lt=360)


class Observation(BaseModel):
    id: str
    asset_id: str
    channel: str
    label: str
    value: float | str | None
    unit: Literal["V", "A", "kW", "kWh", "°C", "W/m²", "m/s", "mm", "state"]
    source_id: Literal["synthetic-telemetry"]
    provenance: Literal["synthetic", "unavailable"]
    quality: Literal["fixture", "good", "missing", "stale", "not_instrumented"]
    observed_at_farm: datetime | None
    arrived_at: datetime | None
    interval_start_farm: datetime | None = None
    scheduled_at_farm: datetime | None = None
    irradiance_plane: IrradiancePlane | None = Field(default=None, exclude_if=lambda value: value is None)
    calibration_group: str | None = Field(default=None, exclude_if=lambda value: value is None)
