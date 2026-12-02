from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ReplayState = Literal["ready", "running", "paused", "finished"]
ReplayAction = Literal["start", "pause", "resume", "reset"]


class ReplayClock(BaseModel):
    scenario_id: Literal["healthy-day"] = "healthy-day"
    run_id: str
    context_epoch: int
    version: int
    state: ReplayState
    tick: int
    farm_time: datetime
    solar_time: str
    farm_seconds_per_wall_second: Literal[60] = 60
    diagnostic_hold_task_id: str | None = Field(default=None, exclude_if=lambda value: value is None)


class ReplayCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    version: int = Field(ge=1)
