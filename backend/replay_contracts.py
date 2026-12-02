from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ReplayState = Literal["ready", "running", "paused", "finished"]
ReplayAction = Literal["start", "pause", "resume", "reset", "skip"]
ReplayMode = Literal["adaptive", "interactive"]
ScenarioId = Literal["healthy-day", "soiling-recovery", "string-fault", "inverter-trip", "weather-drop"]
SkipTrigger = Literal["adaptive", "manual"]
SkipReason = Literal[
    "detector_case", "resource_event", "operator_decision", "manager_decision", "sunrise",
    "verification_eligible", "verification_ready", "verification_expired", "verification_scenario_ended", "scenario_end",
    "inference", "paused", "stopped", "reset", "restarted", "mode_changed",
]


class ReplaySkip(BaseModel):
    trigger: SkipTrigger
    from_tick: int
    through_tick: int
    from_farm_time: datetime
    through_farm_time: datetime
    reasons: tuple[SkipReason, ...]


class ReplayClock(BaseModel):
    scenario_id: ScenarioId = "healthy-day"
    run_id: str
    context_epoch: int
    version: int
    state: ReplayState
    tick: int
    farm_time: datetime
    solar_time: str
    solar_date: date | None = None
    farm_seconds_per_wall_second: Literal[60] = 60
    mode: ReplayMode = "adaptive"
    skipping: SkipTrigger | None = Field(default=None, exclude_if=lambda value: value is None)
    last_skip: ReplaySkip | None = Field(default=None, exclude_if=lambda value: value is None)
    diagnostic_hold_task_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    conversation_inference_held: bool = Field(default=False, exclude_if=lambda value: not value)
    restart_pending: bool = Field(default=False, exclude_if=lambda value: not value)

    @property
    def inference_held(self) -> bool:
        return bool(self.diagnostic_hold_task_id or self.conversation_inference_held)


class ReplayCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    version: int = Field(ge=1)


class ReplayModeCommand(ReplayCommand):
    mode: ReplayMode


class RetainedJob(BaseModel):
    action_id: str
    label: str
    status: str
    reserved_usd: int
    charged_usd: int
    problem: str | None = None


class RetainedCase(BaseModel):
    id: str
    asset_id: str
    title: str
    jobs: list[RetainedJob]
    holds: list[str]
    interrupted_steps: list[str]


class ReplayRecovery(BaseModel):
    run_id: str
    version: int
    cases: list[RetainedCase]
