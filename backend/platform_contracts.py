from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .field_ops_contracts import ImageReceipt

ShortText = Annotated[str, Field(min_length=1, max_length=420)]
EvidenceIDs = Annotated[
    list[Annotated[str, Field(min_length=1, max_length=160)]],
    Field(max_length=6, description="Bare exact evidence IDs only. No explanations, prefixes, or suffixes."),
]
DiagnosisCode = Literal[
    "validated", "missing_input", "invalid_output", "provider_refusal", "provider_unavailable",
    "context_limit", "output_limit", "timeout", "root_limit", "tool_limit", "case_limit",
    "workspace_limit", "failure_breaker", "repeat_limit", "out_of_scope", "stopped", "superseded",
    "interrupted", "paused", "provider_error", "usage_over_reserve",
]


class CandidateHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cause: ShortText
    state: Literal["proposed", "supported", "refuted", "inconclusive"]
    evidence_for: EvidenceIDs
    evidence_against: EvidenceIDs
    uncertainty: ShortText
    next_discriminating_test: ShortText


class PlatformAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disposition: Literal["assessed", "inconclusive"]
    findings: Annotated[str, Field(min_length=1, max_length=1400)]
    hypotheses: Annotated[list[CandidateHypothesis], Field(min_length=2, max_length=4)]


class DiagnosisStop(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    task_id: str


class PlatformUsage(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cached_input_tokens: int | None
    reasoning_tokens: int | None


class PlatformRequest(BaseModel):
    number: int
    model_requested: str
    effort: str
    service_tier_requested: str | None
    input_token_ceiling: int
    input_budget: int
    response_token_ceiling: int
    image_count: int
    config_version: str
    pricing_version: str
    input_ceiling_usd_per_million: int
    output_ceiling_usd_per_million: int
    reserved_microusd: int
    accounted_microusd: int
    http_status: int | None = None
    response_id: str | None = None
    response_status: str | None = None
    model_returned: str | None = None
    service_tier_returned: str | None = None
    usage: PlatformUsage | None = None
    usage_over_reserve: bool = False
    inspection_images: list[ImageReceipt] | None = None
    inspection_tool_call_id: str | None = None


class PlatformToolActivity(BaseModel):
    number: int
    operation: str
    status: Literal["running", "ok", "refused", "failed", "cancelled"]
    recorded_at: datetime
    evidence_id: str | None = None
    code: str | None = None
    detail: str | None = None
    evidence: dict | None = None


class PlatformObserved(BaseModel):
    requests: list[PlatformRequest]
    tools: list[PlatformToolActivity]
    playbook: str | None = None
    partial_output: str | None = None
    prior_partial_outputs: list[str] = Field(default_factory=list)
    accounted_microusd: int = 0
    unconfirmed_microusd: int = 0
    root_model_limit: int | None = None
    root_tool_limit: int | None = None
    root_seconds: float | None = None
    yield_reason: str | None = None
