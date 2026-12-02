from datetime import datetime, timedelta
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .manager_economics import Action, Comparison, Hour, Rain, RECONSIDER_MINUTES

Identifier = Annotated[str, Field(min_length=1, max_length=180)]
INSPECTION_AUTHORIZATION_MINUTES = 120
RESTORATION_AUTHORIZATION_MINUTES = 300


class ManagerRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ManagerAuthorization(ManagerRecord):
    target_id: Identifier
    quantity: Annotated[int, Field(strict=True, ge=1)]
    quote_version: Annotated[int, Field(strict=True, ge=1)]
    cost_cap_usd: Annotated[int, Field(strict=True, ge=0)]
    expires_in_farm_minutes: Annotated[int, Field(strict=True, ge=1, le=RESTORATION_AUTHORIZATION_MINUTES)]
    case_revision: Annotated[int, Field(strict=True, ge=1)]
    recovery_contract_id: Identifier | None


class ManagerProposal(ManagerRecord):
    option_id: Identifier
    estimate_id: Identifier
    evidence_ids: Annotated[tuple[Identifier, ...], Field(min_length=1, max_length=8)]
    rationale: Annotated[str, Field(min_length=1, max_length=650)]
    unresolved_questions: Annotated[tuple[Annotated[str, Field(min_length=1, max_length=220)], ...], Field(max_length=4)]
    authorization: ManagerAuthorization | None


class PublishedRain(ManagerRecord):
    at_farm: AwareDatetime
    partial_cleaning: tuple[float, float, float]

    @model_validator(mode="after")
    def bounded_cleaning(self):
        low, base, high = self.partial_cleaning
        if not 0 <= low <= base <= high < 1:
            raise ValueError("Published rain effects are bounded from no cleaning to partial cleaning.")
        return self


class PlanningForecast(ManagerRecord):
    source_id: Identifier
    issued_at: AwareDatetime
    valid_through: AwareDatetime
    quality: Literal["usable", "uncertain"]
    rain: Annotated[tuple[PublishedRain, ...], Field(max_length=8)] = ()

    @model_validator(mode="after")
    def bounded_forecast(self):
        if not self.issued_at < self.valid_through <= self.issued_at + timedelta(hours=48):
            raise ValueError("The public forecast horizon must be positive and at most 48 farm hours.")
        if any(not self.issued_at <= event.at_farm <= self.valid_through for event in self.rain):
            raise ValueError("Rain evidence must fall inside the issued forecast horizon.")
        return self


class PlanningPolicy(ManagerRecord):
    version: str = "manager-cadence-v1"
    reconsider_minutes: Annotated[int, Field(ge=1, le=RECONSIDER_MINUTES)] = RECONSIDER_MINUTES
    forecast: PlanningForecast | None = None

    @model_validator(mode="after")
    def version_test_cadence(self):
        if self.reconsider_minutes != RECONSIDER_MINUTES and self.version == "manager-cadence-v1":
            raise ValueError("A short fixture must carry its own cadence version.")
        return self


class PlanningOption(ManagerRecord):
    id: Identifier
    label: str
    kind: Literal["wait", "request_evidence", "escalate", "close", "inspection", "restoration"]
    target_id: str | None = None
    action: str | None = None
    quote_version: int | None = None
    quote_usd: int | None = None
    duration_minutes: int | None = None
    resource_delay_minutes: int | None = None
    implemented: bool = True
    unavailable_reason: str | None = None
    benefit_hours: int | None = None
    evidence_condition: str | None = None
    recovery_contract_id: str | None = None
    closure_evidence_ids: tuple[str, ...] | None = None


class DecisionEstimate(ManagerRecord):
    id: str
    issued_at_farm: datetime
    case_revision: int
    comparison: Comparison
    options: tuple[PlanningOption, ...]
    evidence_ids: tuple[str, ...]
    forecast: PlanningForecast | None
    assumptions: tuple[str, ...]
    export_value_usd_per_kwh: float
    repeating_profile: tuple[Hour, ...]
    action_profiles: dict[str, tuple[Hour, ...]] = Field(default_factory=dict)
    action_inputs: tuple[Action, ...]
    modeled_rain: tuple[Rain, ...]
    remaining_simulated_case_usd: float
    remaining_simulated_workspace_usd: float
    original_simulated_case_cap_usd: int = 800
    original_simulated_replay_cap_usd: int = 2400
    remaining_ai: dict[str, int]


class DecisionTrigger(ManagerRecord):
    kind: Literal["reconsideration", "inspection_result", "verification_result", "operator_review", "closed"]
    due_at_farm: datetime | None
    cadence_version: str
    reconsider_minutes: int
    source_task_id: str | None = None


class ManagerDecision(ManagerProposal):
    id: str
    author_id: Literal["farm_manager"] = "farm_manager"
    task_id: str
    decided_at_farm: datetime
    estimate: DecisionEstimate
    chosen: PlanningOption
    next_trigger: DecisionTrigger
    assignment_id: str | None


class ManagerRequest(ManagerRecord):
    command_id: Identifier
    run_id: Identifier
    replay_version: Annotated[int, Field(ge=1)]
    case_revision: Annotated[int, Field(ge=1)]
    repeat_assignment_id: Identifier | None = None


class ManagerResume(ManagerRecord):
    run_id: Identifier
    replay_version: Annotated[int, Field(strict=True, ge=1)]
    stop_generation: Identifier
