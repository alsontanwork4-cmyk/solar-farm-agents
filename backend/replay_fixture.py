from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

WeatherChannel = Literal["poa_east", "poa_west", "ghi", "ambient_temperature", "module_temperature", "wind", "rain"]


class IrradianceReference(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    bias: float = Field(default=0, gt=-1)
    noise: float = Field(default=0.02, ge=0)


class WeatherGap(BaseModel):
    model_config = ConfigDict(frozen=True)

    channel: WeatherChannel
    start_tick: int = Field(ge=0)
    end_tick: int = Field(le=1441)
    quality: Literal["missing", "stale"]

    @model_validator(mode="after")
    def check_interval(self):
        if self.start_tick >= self.end_tick:
            raise ValueError("The gap must cover at least one minute")
        return self


class ExportWindow(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    start_tick: int = Field(ge=0)
    end_tick: int = Field(le=1441)
    limit_kw: float = Field(ge=0)

    @model_validator(mode="after")
    def check_interval(self):
        if self.start_tick >= self.end_tick:
            raise ValueError("The limit must cover at least one minute")
        return self


class ReplayFixture(BaseModel):
    """Evaluator configuration, persisted privately. No scenario route accepts it."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    seed: int = 30417
    clouds: bool = True
    transmission: float = Field(default=0.995, ge=0, le=1)
    health: float = Field(default=1, ge=0, le=1)
    export_limits: tuple[ExportWindow, ...] = (
        ExportWindow(start_tick=795, end_tick=825, limit_kw=5400),
    )
    power_noise: float = Field(default=0.005, ge=0)
    poa_east: IrradianceReference = IrradianceReference(bias=0.008)
    poa_west: IrradianceReference = IrradianceReference(bias=-0.006)
    weather_gaps: tuple[WeatherGap, ...] = (
        WeatherGap(channel="wind", start_tick=514, end_tick=516, quality="missing"),
        WeatherGap(channel="poa_west", start_tick=516, end_tick=518, quality="stale"),
    )
