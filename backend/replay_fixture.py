from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .replay_contracts import ScenarioId
from .solar_day import END_TICK

WeatherChannel = Literal["poa_east", "poa_west", "ghi", "ambient_temperature", "module_temperature", "wind", "rain"]


class IrradianceReference(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    bias: float = Field(default=0, gt=-1)
    noise: float = Field(default=0.02, ge=0)


class MinuteWindow(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    start_tick: int = Field(ge=0)
    end_tick: int = Field(le=END_TICK + 1)

    @model_validator(mode="after")
    def check_interval(self):
        if self.start_tick >= self.end_tick:
            raise ValueError("The window must cover at least one minute")
        return self


class WeatherGap(MinuteWindow):
    channel: WeatherChannel
    quality: Literal["missing", "stale"]


class ExportWindow(MinuteWindow):
    limit_kw: float = Field(ge=0)


class CloudWindow(MinuteWindow):
    poa_fraction: float = Field(ge=0, le=1)


class InverterWindow(MinuteWindow):
    asset_id: str
    output_fraction: float = Field(default=1, ge=0, le=1)
    tripped: bool = False


class InverterGap(MinuteWindow):
    asset_id: str
    channel: Literal["ac_power"]
    quality: Literal["missing", "stale"]


class StringWindow(MinuteWindow):
    asset_id: str
    transmission: float = Field(default=0.995, ge=0, le=1)
    health: float = Field(default=1, ge=0, le=1)
    insulation_mohm: float = Field(default=180, gt=0)


class ReplayFixture(BaseModel):
    """Evaluator configuration, persisted privately. No scenario route accepts it."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    scenario_id: ScenarioId = "healthy-day"
    cloud_windows: tuple[CloudWindow, ...] = ()
    inverter_gaps: tuple[InverterGap, ...] = ()
    inverter_windows: tuple[InverterWindow, ...] = ()
    string_windows: tuple[StringWindow, ...] = ()
    seed: int = 30417
    clouds: bool = True
    transmission: float = Field(default=0.995, ge=0, le=1)
    health: float = Field(default=1, ge=0, le=1)
    # Persisted on deployment before the first replay. Cases retain their original cap.
    physical_case_cap_usd: int = Field(default=800, ge=0, le=2000)
    physical_replay_cap_usd: int = Field(default=2400, ge=0, le=10000)
    cleaning_effect: Literal["complete", "partial", "ineffective"] = "complete"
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


def soiling_demo(**overrides) -> ReplayFixture:
    """Private seeded deployment. Public diagnostics read committed measurements."""
    settings = {
        "scenario_id": "soiling-recovery",
        "clouds": False,
        "weather_gaps": (),
        "physical_case_cap_usd": 2000,
        "physical_replay_cap_usd": 10000,
    }
    settings.update(overrides)
    return ReplayFixture(string_windows=tuple(
        StringWindow(asset_id=f"B02-I{inverter:02}-M{mppt:02}-S{string:02}",
                     start_tick=512, end_tick=1100, transmission=.74)
        for inverter in range(1, 9) for mppt in range(1, 11) for string in (1, 2)
        if (inverter, mppt, string) != (1, 4, 2)
    ), **settings)
