from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from .inspection_jobs_contracts import InspectionOutcomeCode, InspectionReport
from .manager_contracts import ManagerDecision
from .platform_contracts import DiagnosisCode, PlatformAssessment, PlatformObserved
from .recovery_contracts import RecoveryRecord
from .steering_contracts import HumanInstruction, OperatorRequest, SteeringAudit

CaseStage = Literal[
    "triage", "investigating", "decision_ready", "awaiting_work", "work_in_progress",
    "awaiting_verification", "resolved", "closed_unresolved",
]
TaskState = Literal["ready", "running", "waiting", "blocked", "done", "cancelled"]
CaseCategory = Literal["equipment", "reference", "telemetry", "meter", "weather"]
DetectionRule = Literal[
    "loss", "unexpected_zero", "alarm", "stale", "missing", "reference_disagreement",
    "reference_inconclusive", "meter_discrepancy", "meter_coverage", "weather_drop",
    "weather_residual", "operator_request",
]
EvidenceQuality = Literal["usable", "stale", "missing", "incomplete", "inconclusive"]


class SampleLink(BaseModel):
    sample_id: str
    dataset_id: str | None = None
    observed_at: datetime | None
    scheduled_at: datetime | None
    interval_start: datetime | None = Field(default=None, exclude_if=lambda value: value is None)
    source_id: str | None = Field(default=None, exclude_if=lambda value: value is None)
    source_quality: str | None = Field(default=None, exclude_if=lambda value: value is None)
    arrived_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


class CaseEvidence(BaseModel):
    rule: DetectionRule
    tick: int
    farm_time: datetime
    asset_id: str
    quality: EvidenceQuality
    summary: str
    subject: str = ""
    samples: list[SampleLink] = Field(default_factory=list)
    metrics: dict[str, float] = Field(default_factory=dict)
    trusted_reference: str | None = None

    @computed_field
    @property
    def id(self) -> str:
        return f"{self.tick}:{self.asset_id}:{self.rule}:{self.subject}"


class Milestones(BaseModel):
    detected_at: datetime
    attended_at: datetime | None = None
    work_completed_at: datetime | None = None
    returned_to_service_at: datetime | None = None
    verified_outcome_at: datetime | None = None


class Hypothesis(BaseModel):
    id: str
    cause: str
    asset_id: str
    state: Literal["proposed", "supported", "refuted", "inconclusive"]
    evidence_for: list[str]
    evidence_against: list[str]
    limitations: list[str]
    next_discriminating_test: str | None
    author_id: str
    revision: int


class CaseHold(BaseModel):
    id: str
    kind: Literal["user_stop", "instruction_conflict", "budget", "repeated_failure", "evidence"] = "evidence"
    reason: str
    clearing_condition: str
    affects: tuple[Literal["field_work"], Literal["closure"]] = ("field_work", "closure")
    actor_id: str
    causation_id: str
    applied_at: datetime
    released_at: datetime | None = None
    stop_generation: str | None = None
    limit_code: str | None = None
    required_microusd: int | None = Field(default=None, gt=0)


class TaskOutcome(BaseModel):
    status: Literal["validated_success", "failed", "timed_out", "unvalidated", "cancelled"]
    detail: str
    recorded_at: datetime
    code: DiagnosisCode | InspectionOutcomeCode | None = None


INVESTIGATION_QUESTION_LIMIT = 2000


class OperatorInvestigationRequest(BaseModel):
    message_id: str
    actor_id: str
    asset_id: str
    question: str = Field(max_length=INVESTIGATION_QUESTION_LIMIT)
    truncated: bool


class CaseTask(BaseModel):
    id: str
    case_id: str
    run_id: str
    replay_version: int
    causation_id: str
    recipient: str
    kind: Literal[
        "diagnostic", "decision", "verification_wait", "recovery_interpretation",
        "inspection_order", "inspection_interpretation", "inspection_synthesis",
    ]
    state: TaskState
    brief: str
    operator_request: OperatorInvestigationRequest | None = None
    parent_id: str | None = None
    dependency_ids: list[str] = Field(default_factory=list)
    deadline: datetime | None = None
    result_contract: str
    checkpoint: str | None = None
    checkpoint_invalidated_by: str | None = None
    wait_condition: str | None = None
    last_outcome: TaskOutcome | None = None
    assignee_account: PlatformAssessment | None = None
    inspection_account: InspectionReport | None = None
    manager_trigger: Literal[
        "reconsideration", "operator_request", "operator_review", "escalation", "inspection_synthesis",
    ] | None = None
    manager_review_source_id: str | None = None
    manager_repeat_assignment_id: str | None = None
    manager_resume_pending: bool = False
    inspection_resume_pending: bool = False
    runtime_observed: PlatformObserved | None = None
    created_at: datetime


class CaseSummary(BaseModel):
    id: str
    run_id: str
    replay_version: int
    revision: int = 1
    steering_revision: int = 0
    assignment_revision: int = 0
    operator_direction: Literal["clean", "wait"] | None = None
    operator_direction_id: str | None = None
    asset_id: str
    asset_path: list[str]
    category: CaseCategory
    stage: CaseStage
    onset_tick: int
    last_tick: int
    title: str
    evidence_quality: EvidenceQuality
    owner_id: str = "farm_manager"
    actor_id: str
    causation_id: str
    rules_version: str
    reference_version: str
    recurrence_of: str | None = None
    recurrence_from_prior_replay: bool = Field(default=False, exclude_if=lambda value: not value)
    budget_id: str
    physical_cap_usd: int = 800
    weather_episode_id: str | None = None
    milestones: Milestones
    created_at: datetime


class CaseDetail(CaseSummary):
    evidence: list[CaseEvidence]
    recovery: list[RecoveryRecord] = Field(default_factory=list)
    tasks: list[CaseTask]
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    holds: list[CaseHold] = Field(default_factory=list)
    decisions: list[ManagerDecision] = Field(default_factory=list)
    manager_available: bool = False
    instructions: list[HumanInstruction] = Field(default_factory=list)
    operator_requests: list[OperatorRequest] = Field(default_factory=list)
    steering_audit: list[SteeringAudit] = Field(default_factory=list)
    ai_cap_microusd: int | None = None


class WeatherEpisode(BaseModel):
    id: str
    run_id: str
    onset_tick: int
    started_at: datetime
    ended_at: datetime | None = None
    affected_blocks: list[str]
    explanation: Literal["consistent", "inconclusive", "unexplained"]
    case_id: str | None = None
    evidence: list[CaseEvidence]


class MeterReconciliation(BaseModel):
    tick: int
    farm_time: datetime
    state: Literal["consistent", "incomplete", "discrepant"]
    covered_inverters: int
    total_inverters: int
    missing_inverter_ids: list[str]
    measured_export_kw: float | None
    expected_export_kw: float | None
    residual_fraction: float | None
    interval_start_farm: datetime | None = None
    meter_quality: str | None = None
    inverter_exclusions: dict[str, str] = Field(default_factory=dict)


class CaseQueue(BaseModel):
    run_id: str
    cases: list[CaseSummary]
    weather_episodes: list[WeatherEpisode]
    meter_reconciliation: MeterReconciliation | None


class WeatherInvestigation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    version: int = Field(ge=1)
    command_id: str = Field(min_length=1, max_length=100)


class BlockProduction(BaseModel):
    asset_id: str
    measured_kw: float
    rated_kw: float
    expected_kw: float | None
    poa_wm2: float | None
    samples: list[SampleLink]


class FarmProduction(BaseModel):
    tick: int
    farm_time: datetime
    control_state: str | None
    blocks: list[BlockProduction]


class WeatherProgress(BaseModel):
    episode: WeatherEpisode
    stable_minutes: int = 0
    residual_minutes: int = 0
