from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .inspection_jobs_contracts import ReferencePair

Identifier = Annotated[str, Field(min_length=1, max_length=200)]
Measure = Literal["ac_pi", "dc_pi", "reference_consistency", "weather_consistency", "irradiance_channel_agreement"]
ReferenceKind = Literal["healthy_history", "unaffected_peer", "portable_transfer"]
SourceKind = Literal["healthy_history", "unaffected_peer", "faulted_baseline", "follow_up", "component_test"]
VerdictStatus = Literal["recovered", "not_recovered", "inconclusive", "consistent"]


class FrozenRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, revalidate_instances="always")


class RecoveryCriteria(FrozenRecord):
    version: Identifier = "d4-demo-v1"
    pre_samples: int = Field(default=10, ge=1, le=200)
    post_samples: int = Field(default=15, ge=1, le=200)
    reference_samples: int = Field(default=10, ge=2, le=200)
    settling_minutes: int = Field(default=5, ge=0, le=1440)
    expiry_minutes: int = Field(default=1440, ge=1, le=10080)
    minimum_poa: float = Field(default=300, ge=0, le=2000)
    maximum_poa_difference: float = Field(default=150, ge=0, le=2000)
    minimum_restored: float = Field(default=.80, gt=0, le=1)
    reference_residual_fraction: float = Field(default=.02, ge=0, le=1)
    deficit_residual_fraction: float = Field(default=.20, ge=0, le=1)
    residual_noise_floor: float = Field(default=.02, ge=0, le=1)
    minimum_gain_floor: float = Field(default=.03, ge=0, le=1)
    scatter_multiplier: float = Field(default=3, gt=0, le=10)
    independence_minutes: int = Field(default=1, ge=1, le=1440)
    consistency_tolerance: float = Field(default=.03, gt=0, le=1)

    @model_validator(mode="after")
    def window_bounds(self):
        if self.expiry_minutes < self.settling_minutes:
            raise ValueError("Expiry must allow a post-settling observation.")
        return self


class RecoveryServiceTarget(FrozenRecord):
    action: Literal[
        "connector_repair", "module_replace", "inverter_reset", "inverter_cooling_service", "inverter_component_repair",
        "sensor_recalibrate",
    ]
    target_id: Identifier
    evidence_ids: tuple[Identifier, ...] = Field(min_length=1, max_length=4)


class RecoveryDraft(FrozenRecord):
    asset_id: Identifier
    measurement: Measure
    reference_kind: ReferenceKind
    reference_source_ids: tuple[Identifier, ...] = Field(max_length=12)
    baseline_source_ids: tuple[Identifier, ...] = Field(max_length=12)
    post_source_ids: tuple[Identifier, ...] = Field(max_length=12)
    component_source_ids: tuple[Identifier, ...] = Field(default=(), max_length=12)
    reference_from: AwareDatetime
    reference_until: AwareDatetime
    baseline_from: AwareDatetime
    baseline_until: AwareDatetime
    expected_effect: Annotated[str, Field(min_length=1, max_length=240)]
    calibration: Identifier
    regime: Identifier = "normal"
    max_poa: float = Field(default=2000, gt=0, le=2000)
    max_poa_difference: float = Field(default=150, ge=0, le=2000)
    required_checks: tuple[Identifier, ...] = Field(default=(), max_length=12)
    supersedes_id: Identifier | None = None
    service_target: RecoveryServiceTarget | None = Field(default=None, exclude_if=lambda value: value is None)
    weather_scope: tuple[Identifier, ...] = Field(default=(), max_length=4, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def distinct_windows_and_sources(self):
        ids = self.reference_source_ids + self.baseline_source_ids + self.post_source_ids + self.component_source_ids
        if len(set(ids)) != len(ids) or len(set(self.required_checks)) != len(self.required_checks):
            raise ValueError("Source IDs and required check IDs must be distinct.")
        if self.reference_from > self.reference_until or self.baseline_from > self.baseline_until:
            raise ValueError("Observation windows must be chronological.")
        if not self.expected_effect.strip():
            raise ValueError("Specify the expected effect.")
        if self.weather_scope and (self.measurement != "weather_consistency" or self.service_target
                                   or len(set(self.weather_scope)) != len(self.weather_scope)):
            raise ValueError("Weather scope requires distinct blocks and no service target.")
        if self.reference_kind == "healthy_history" and self.reference_until >= self.baseline_from:
            raise ValueError("The healthy window must precede the faulted baseline window.")
        return self


class RecoveryComponentProtocol(FrozenRecord):
    check: Identifier
    unit: Identifier
    lower: float = Field(ge=0, le=1e12)
    upper: float = Field(ge=0, le=1e12)

    @model_validator(mode="after")
    def ordered_limits(self):
        if self.upper < self.lower:
            raise ValueError("Component test limits must be ordered.")
        return self


class RecoverySource(FrozenRecord):
    id: Identifier
    run_id: Identifier
    asset_id: Identifier
    kind: SourceKind
    measurement: Measure
    calibration: Identifier
    poa_reference_id: Identifier
    component_protocol: RecoveryComponentProtocol | None = None

    @model_validator(mode="after")
    def bind_component_protocol(self):
        if (self.kind == "component_test") != (self.component_protocol is not None):
            raise ValueError("A component source requires its test protocol.")
        return self


class RecoveryIrradianceOrigin(FrozenRecord):
    observation_id: Identifier
    source_id: Identifier
    provenance: Literal["synthetic", "unavailable"]
    quality: Literal["fixture", "good", "missing", "stale", "not_instrumented"]
    observed_at_farm: AwareDatetime | None


class WeatherBlockPerformance(FrozenRecord):
    asset_id: Identifier
    actual_kw: float | None
    expected_kw: float | None
    normalized: float | None


class WeatherChannelObservation(FrozenRecord):
    id: Identifier
    channel: Identifier
    unit: str
    value: float | str | None
    quality: Literal["fixture", "good", "missing", "stale", "not_instrumented"]
    observed_at_farm: AwareDatetime | None
    scheduled_at_farm: AwareDatetime
    arrived_at: AwareDatetime | None
    source_id: Identifier


class WeatherObservation(FrozenRecord):
    tick: int
    references: tuple[WeatherChannelObservation, ...]
    projected_ghi_wm2: float | None
    controller: WeatherChannelObservation
    export_limit: WeatherChannelObservation
    grid_export: WeatherChannelObservation
    export_quality: Literal["consistent", "incomplete", "discrepant"]
    blocks: tuple[WeatherBlockPerformance, ...]
    contradictions: tuple[Identifier, ...]
    reasons: tuple[Identifier, ...]


class RecoveryObservation(FrozenRecord):
    id: Identifier
    source_id: Identifier
    run_id: Identifier
    asset_id: Identifier
    farm_time: AwareDatetime
    measured: float | None = Field(ge=0, le=1e12)
    expected: float | None = Field(ge=1e-6, le=1e12)
    poa_wm2: float | None = Field(ge=0, le=2500)
    poa_reference_id: Identifier | None
    poa_quality: Literal["trusted", "suspect", "missing"]
    poa_origin: RecoveryIrradianceOrigin | None = None
    quality: Literal["usable", "stale", "incomplete", "contradictory"]
    regime: Identifier
    correlation_group: Identifier
    clipped: bool
    curtailed: bool
    reference_pair: ReferencePair | None = Field(default=None, exclude_if=lambda value: value is None)
    weather: WeatherObservation | None = Field(default=None, exclude_if=lambda value: value is None)


class SampleEligibility(FrozenRecord):
    sample: RecoveryObservation
    phase: Literal["reference", "baseline", "pre_effect", "post"]
    reasons: tuple[str, ...]
    pi: float | None = None


class RecoveryPreEffect(FrozenRecord):
    id: Identifier
    method: Literal["matched-pre-effect-v1"] = "matched-pre-effect-v1"
    start: AwareDatetime
    effect_at: AwareDatetime
    evidence: tuple[SampleEligibility, ...]
    required_independent_samples: int
    independent_samples: int
    support_sample_ids: tuple[Identifier, ...]
    strongest_pi: float | None
    minimum_gain: float | None
    material_rebound: bool


class RecoveryCheck(FrozenRecord):
    id: Identifier
    check: Identifier
    run_id: Identifier
    asset_id: Identifier
    farm_time: AwareDatetime
    outcome: Literal["pass", "fail"]
    evidence_id: Identifier


class RecoveryServiceReceipt(FrozenRecord):
    id: Identifier
    asset_id: Identifier
    attended_at: AwareDatetime
    work_completed_at: AwareDatetime
    returned_to_service_at: AwareDatetime

    @model_validator(mode="after")
    def sequence(self):
        if not self.attended_at <= self.work_completed_at <= self.returned_to_service_at:
            raise ValueError("Attendance, work completion and return to service must be chronological.")
        return self


class RecoveryContract(FrozenRecord):
    id: Identifier
    case_id: Identifier
    run_id: Identifier
    version: int
    registered_at: AwareDatetime
    registered_by: Literal["platform_engineer", "trusted_adapter"]
    registration_task_id: Identifier | None = None
    draft: RecoveryDraft
    criteria: RecoveryCriteria
    calculation_version: Literal["d4-matched-mean-v1", "d4-matched-mean-v2"] = "d4-matched-mean-v1"
    poa_anchor_wm2: float | None = None
    episode_onset_at: AwareDatetime | None = None
    effective_sample_recipe: Literal["one-per-correlation-group-and-time-bucket-v1"] = "one-per-correlation-group-and-time-bucket-v1"
    sources: tuple[RecoverySource, ...]
    component_checks: tuple[Identifier, ...]
    pre_evidence: tuple[SampleEligibility, ...]
    pi_ref: float | None
    pi_before: float | None
    deficit: float | None
    deficit_noise: float | None
    healthy_scatter: float | None
    n_eff_ref: int
    n_eff_pre: int
    limitations: tuple[str, ...]


class RecoveryCalculation(FrozenRecord):
    id: Identifier
    version: Identifier
    pi_ref: float | None
    pi_before: float | None
    pi_after: float | None
    deficit: float | None = None
    gain: float | None = None
    allowed_residual: float | None = None
    residual: float | None = None
    restored_fraction: float | None = None
    minimum_gain: float | None = None
    tau: float | None = None
    deficit_noise: float | None = None
    healthy_scatter: float | None
    n_eff_ref: int
    n_eff_pre: int
    n_eff_post: int


class WeatherCounterevidence(FrozenRecord):
    id: Identifier
    tick: int
    farm_time: AwareDatetime
    observation_ids: tuple[Identifier, ...]


class RecoveryWindow(FrozenRecord):
    ready: bool
    status: VerdictStatus
    limitations: tuple[str, ...]
    calculation: RecoveryCalculation
    post_evidence: tuple[SampleEligibility, ...]
    checks: tuple[RecoveryCheck, ...]
    weather_counterevidence: WeatherCounterevidence | None = Field(default=None, exclude_if=lambda value: value is None)


class RecoveryVerdict(FrozenRecord):
    id: Identifier
    contract_id: Identifier
    trigger: Literal["ready", "expired", "scenario_ended"]
    verified_at: AwareDatetime
    window: RecoveryWindow
    pre_effect_id: Identifier | None = None


class RecoveryInterpretation(FrozenRecord):
    contract_id: Identifier
    verdict_id: Identifier
    calculation_id: Identifier
    finding: Literal[
        "thresholds_met", "excess_residual", "failed_checks", "normalized_consistency", "insufficient_evidence",
        "pre_effect_rebound",
    ]
    evidence_ids: tuple[Identifier, ...] = Field(min_length=1, max_length=12)
    next_test: Literal[
        "inspect_failed_component", "verify_footprint", "obtain_trusted_reference", "collect_eligible_samples",
        "repeat_component_checks", "review_contradictory_evidence", "check_electrical_boundary",
    ] | None


class RecoveryRecord(FrozenRecord):
    contract: RecoveryContract
    state: Literal["registered", "waiting", "superseded", "ready", "expired", "scenario_ended"]
    window_start: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    service: RecoveryServiceReceipt | None = None
    pre_effect: RecoveryPreEffect | None = None
    verdict: RecoveryVerdict | None = None
    post_evidence: tuple[SampleEligibility, ...] = ()
    interpretation: RecoveryInterpretation | None = None


class SupportedManagerDecision(FrozenRecord):
    recipient: Literal["farm_manager"]
    action: Literal["resolve"]
    case_id: Identifier
    run_id: Identifier
    contract_id: Identifier
    verdict_id: Identifier
    interpretation_task_id: Identifier
    evidence_ids: tuple[Identifier, ...] = Field(min_length=1, max_length=12)
    rationale: Annotated[str, Field(min_length=1, max_length=800)]


class ClosureGate(FrozenRecord):
    allowed: bool
    reasons: tuple[str, ...]
