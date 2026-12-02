from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .observation_contracts import IrradiancePlane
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


class PortableReferenceWindow(MinuteWindow):
    condition: Literal["unavailable", "contaminated", "unaligned", "shared_calibration"]


class ExportWindow(MinuteWindow):
    limit_kw: float = Field(ge=0)


class CloudWindow(MinuteWindow):
    poa_fraction: float = Field(ge=0, le=1)


class InverterWindow(MinuteWindow):
    asset_id: str
    output_fraction: float = Field(default=1, ge=0, le=1)
    tripped: bool = False


class InverterFault(MinuteWindow):
    asset_id: str
    condition: Literal["cooling_restriction", "component_defect"]
    trip: bool = True
    report_normal: bool = False


class InverterGap(MinuteWindow):
    asset_id: str
    channel: Literal["ac_power", "telemetry"]
    quality: Literal["missing", "stale"]


class ElectricalDefect(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    kind: Literal["connector", "module"]
    target_id: str
    current_fraction: float = Field(ge=0, le=1)
    collar_gap_mm: float = Field(default=0, ge=0, le=10)
    module_test_fraction: float | None = Field(default=None, ge=0, le=1)


class StringWindow(MinuteWindow):
    asset_id: str
    transmission: float = Field(default=0.995, ge=0, le=1)
    health: float = Field(default=1, ge=0, le=1)
    insulation_mohm: float = Field(default=180, gt=0)
    defects: tuple[ElectricalDefect, ...] = ()
    reflected_fraction: float = Field(default=0, ge=0, le=1)


class ReplayFixture(BaseModel):
    """Evaluator configuration, persisted privately. No scenario route accepts it."""

    model_config = ConfigDict(frozen=True, allow_inf_nan=False)

    scenario_id: ScenarioId = "healthy-day"
    cloud_windows: tuple[CloudWindow, ...] = ()
    inverter_gaps: tuple[InverterGap, ...] = ()
    inverter_windows: tuple[InverterWindow, ...] = ()
    inverter_faults: tuple[InverterFault, ...] = ()
    string_windows: tuple[StringWindow, ...] = ()
    monitor_mppt: bool = False
    visible_connections: tuple[str, ...] = ()
    module_resolved_tests: tuple[str, ...] = ()
    seed: int = 30417
    clouds: bool = True
    transmission: float = Field(default=0.995, ge=0, le=1)
    health: float = Field(default=1, ge=0, le=1)
    # Persisted on deployment before the first replay. Cases retain their original cap.
    physical_case_cap_usd: int = Field(default=2000, ge=0, le=2000)
    physical_replay_cap_usd: int = Field(default=10000, ge=0, le=10000)
    cleaning_effect: Literal["complete", "partial", "ineffective"] = "complete"
    export_limits: tuple[ExportWindow, ...] = (
        ExportWindow(start_tick=795, end_tick=825, limit_kw=5400),
    )
    power_noise: float = Field(default=0.005, ge=0)
    poa_east: IrradianceReference = IrradianceReference(bias=0.008)
    poa_west: IrradianceReference = IrradianceReference(bias=-0.006)
    ghi: IrradianceReference = IrradianceReference()
    poa_east_plane: IrradiancePlane | None = None
    poa_west_plane: IrradiancePlane | None = None
    shared_installed_calibration: bool = False
    portable_reference_windows: tuple[PortableReferenceWindow, ...] = ()
    sensor_recalibration_effective: bool = True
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



def string_fault_demo(**overrides) -> ReplayFixture:
    settings = {
        "scenario_id": "string-fault",
        "physical_case_cap_usd": 800,
        "physical_replay_cap_usd": 2400,
        "monitor_mppt": True,
        "clouds": False,
        "weather_gaps": (),
        "visible_connections": ("B02-I01-M04-S01", "B02-I01-M04-S02"),
        "string_windows": (
            StringWindow(
                asset_id="B02-I01-M04-S01", start_tick=512, end_tick=END_TICK + 1, reflected_fraction=.45,
                defects=(ElectricalDefect(kind="connector", target_id="B02-I01-M04-S01",
                                          current_fraction=.55, collar_gap_mm=2.4),),
            ),
        ),
    }
    settings.update(overrides)
    return ReplayFixture(**settings)


def inverter_trip_demo(**overrides) -> ReplayFixture:
    settings = {
        "scenario_id": "inverter-trip",
        "clouds": False,
        "weather_gaps": (),
        "physical_case_cap_usd": 1500,
        "physical_replay_cap_usd": 2400,
        "inverter_faults": (
            InverterFault(asset_id="B02-I01", start_tick=512, end_tick=END_TICK + 1,
                          condition="cooling_restriction"),
        ),
    }
    return ReplayFixture(**(settings | overrides))


def weather_drop_demo(**overrides) -> ReplayFixture:
    settings = {
        "scenario_id": "weather-drop",
        "physical_case_cap_usd": 800,
        "physical_replay_cap_usd": 2400,
        "clouds": False,
        "weather_gaps": (),
        "monitor_mppt": True,
        "poa_east": IrradianceReference(bias=.008, noise=.008),
        "poa_west": IrradianceReference(bias=-.006, noise=.008),
        "cloud_windows": (CloudWindow(start_tick=526, end_tick=550, poa_fraction=.66),),
    }
    return ReplayFixture(**(settings | overrides))
