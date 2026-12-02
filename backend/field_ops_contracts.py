from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .field_ops_media import FixtureID
from .inspection_contracts import CaptureID

RunStatus = Literal["running", "stopping", "completed", "failed", "blocked", "stopped", "timed_out"]


class StartFieldOpsRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fixture_id: FixtureID


class StartCaptureFieldOpsRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    capture_id: CaptureID


class ImageReceipt(BaseModel):
    evidence_id: str
    media_type: Literal["image/jpeg", "image/png"]
    sha256: str
    byte_count: int


class ModelRequestReceipt(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    model: str
    effort: str
    service_tier_requested: str | None
    max_output_tokens: int
    input_token_ceiling: int
    input_path: Literal["selection", "mcp_tool_output"]
    images: list[ImageReceipt] = Field(default_factory=list)
    tool_call_id: str | None = None
    http_status: int | None = None
    response_status: str | None = None
    response_id: str | None = None
    model_returned: str | None = None
    service_tier_returned: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    cached_input_tokens: int | None = None
    reasoning_tokens: int | None = None


class FieldOpsUsage(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    complete: bool = True
    billed_cost_usd: float | None = None


class FieldOpsReport(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
    id: str
    trace_id: str
    agent_id: Literal["field_ops_manager"] = "field_ops_manager"
    evidence_ids: list[str]
    revision: int = 1
    status: RunStatus = "running"
    started_at: datetime
    finished_at: datetime | None = None
    observation: str = ""
    delta_count: int = 0
    problem: str | None = None
    tool_call_id: str | None = None
    requests: list[ModelRequestReceipt] = Field(default_factory=list)
    usage: FieldOpsUsage = Field(default_factory=FieldOpsUsage)


class FieldOpsRun(FieldOpsReport):
    context: Literal["standalone_fixture"] = "standalone_fixture"
    fixture_id: FixtureID


class CaptureFieldOpsRun(FieldOpsReport):
    context: Literal["simulation_capture"] = "simulation_capture"
    capture_id: CaptureID
    simulation_run_id: str
    context_epoch: int
    captured_at_farm: datetime


InspectionRun = FieldOpsRun | CaptureFieldOpsRun
