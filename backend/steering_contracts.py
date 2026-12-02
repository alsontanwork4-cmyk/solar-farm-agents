from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .peer_contracts import Identifier

Direction = Literal["clean", "wait", "clarify"]
Choice = Literal["clean", "wait", "cancel"]
SteeringState = Literal["pending", "applied", "acknowledged", "rejected", "superseded"]


class CaseVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: Identifier
    replay_version: int = Field(ge=1, strict=True)
    case_revision: int = Field(ge=1, strict=True)
    steering_revision: int = Field(ge=0, strict=True)


class SteeringInput(CaseVersion):
    direction: Direction


class CaseControl(CaseVersion):
    command_id: Identifier


class OperatorChoice(CaseControl):
    request_id: Identifier
    request_revision: int = Field(ge=1, strict=True)
    choice: Choice


class CapIncrease(CaseControl):
    ceiling: Literal["physical_usd", "case_ai_microusd"]
    amount: int = Field(gt=0, le=1_000_000_000, strict=True)


class SteeringFailure(BaseModel):
    code: str
    message: str
    case_revision: int | None = None
    steering_revision: int | None = None
    replay_version: int | None = None
    hold_ids: list[str] = Field(default_factory=list)


class SteeringError(BaseModel):
    detail: SteeringFailure


class HumanInstruction(BaseModel):
    id: str
    actor_id: str
    asset_id: str
    direction: Direction
    state: SteeringState
    detail: str
    submitted_at: datetime
    submitted_against: int
    assignment_revision: int | None = None


class DecisionOption(BaseModel):
    id: Choice
    label: str
    consequence: str


class OperatorRequest(BaseModel):
    id: str
    state: Literal["pending", "answered", "cancelled"]
    revision: int
    reason: str
    operator_id: Literal["alice"] = "alice"
    options: list[DecisionOption]
    instruction_ids: list[str]
    created_at: datetime
    decided_at: datetime | None = None
    decided_by: Literal["alice"] | None = None
    choice: Choice | None = None
    assignment_revision: int | None = None


class SteeringAudit(BaseModel):
    revision: int
    kind: Literal["instruction_submitted", "instruction_state", "operator_request", "operator_decision",
                  "cap_increase", "stop", "resume"]
    actor_id: str
    at: datetime
    subject_id: str
    assignment_revision: int
    instruction: HumanInstruction | None = None
    request: OperatorRequest | None = None
    ceiling: Literal["physical_usd", "case_ai_microusd"] | None = None
    previous_amount: int | None = None
    amount: int | None = None


class ControlReceipt(BaseModel):
    case_id: str
    case_revision: int
    steering_revision: int
    assignment_revision: int
    audit: SteeringAudit
