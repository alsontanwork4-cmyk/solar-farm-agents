from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field

from .inspection_contracts import Box, CaptureID, FootprintBounds, FrameGeometry, Identity, ImageID, ThermalOperatingPoint
from .observation_contracts import Observation

InspectionType = Literal[
    'drone_rgb', 'drone_thermal', 'ground_visual', 'string_current_clamp',
    'iv_curve_test', 'insulation_test', 'sensor_check',
    'cleaning_test_section', 'cleaning_block', 'connector_repair', 'module_replace',
    'inverter_reset', 'inverter_cooling_service', 'inverter_component_repair', 'sensor_recalibrate',
]
InspectionResource = Literal['drone', 'crew']
SingleUnit = Annotated[int, Field(strict=True, ge=1, le=1)]
InspectionOutcomeCode = Literal[
    'assignment_expired', 'failed_prerequisite', 'resource_busy', 'action_conflict', 'logical_action_conflict',
    'case_hold', 'case_closed', 'replay_not_running', 'replay_ending', 'quote_invalid', 'physical_budget',
    'invalid_arguments', 'assignment_missing', 'invalid_read', 'read_result_limit', 'transient_read',
    'recovery_contract_required', 'restoration_unavailable', 'closure_held', 'assignment_conflict',
    'repeat_without_new_basis',
    'unresolved_job',
    'notification_registration_failed',
]


class InspectionQuote(BaseModel):
    version: Literal[1] = 1
    inspection_type: InspectionType
    label: str
    target_unit: str
    farm_minutes: int
    cost_usd: int
    resource: InspectionResource
    isolation: bool = False
    observes: str
    limitations: str

    @computed_field
    @property
    def id(self) -> str:
        return f'{self.inspection_type}:quote:v{self.version}'


class DemoInspectionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    command_id: Identity
    run_id: Identity
    replay_version: Annotated[int, Field(ge=1)]
    case_revision: Annotated[int, Field(ge=1)]
    inspection_type: InspectionType
    target_id: Identity
    quantity: SingleUnit = 1
    expires_in_farm_minutes: Annotated[int, Field(strict=True, ge=1, le=120)] = 120
    queue_if_busy: bool = False


class InspectionRepeatBasis(BaseModel):
    kind: Literal['operator_authorization', 'changed_irradiance', 'recurrent_trip']
    prior_assignment_id: Identity
    previous_poa_w_m2: float | None = None
    current_poa_w_m2: float | None = None


class InspectionAssignment(BaseModel):
    id: Identity
    version: Literal[1] = 1
    origin: Literal['controlled_demo', 'farm_manager'] = 'controlled_demo'
    authorized_by: Identity
    case_id: Identity
    run_id: Identity
    context_epoch: int
    target_ids: tuple[Identity, ...]
    allowed_types: tuple[InspectionType, ...]
    quantity_cap: int
    cost_cap_usd: int
    expires_at_farm: datetime
    objective: str
    queue_if_busy: bool = False
    case_revision: int | None = None
    replay_version: int | None = None
    quote_version: int | None = None
    evidence_condition: str | None = None
    completion_condition: str | None = None
    repeat_basis: InspectionRepeatBasis | None = None
    recovery_contract_id: Identity | None = None
    recovery_contract_version: int | None = None


class InspectionOption(BaseModel):
    target_id: Identity
    quote: InspectionQuote


class InspectionOrder(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    assignment_id: Identity
    assignment_version: SingleUnit
    quote_version: SingleUnit
    action_id: Identity
    inspection_type: InspectionType
    target_id: Identity
    quantity: SingleUnit


class InspectionReading(BaseModel):
    asset_id: str
    channel: str
    unit: str
    value: float | str | None
    quality: Literal['usable', 'inconclusive', 'unavailable'] = 'usable'
    source_quality: Literal['good', 'fixture', 'stale', 'missing', 'not_instrumented'] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
    observed_at_farm: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


class SurveyViews(BaseModel):
    rgb_wide: ImageID
    rgb_detail: ImageID
    ir_wide: ImageID | None = None
    ir_detail: ImageID | None = None


class SurveyCapture(BaseModel):
    capture_id: CaptureID
    quality: Literal["usable", "inconclusive"] | None = Field(default=None, exclude_if=lambda value: value is None)
    asset_ids: tuple[Identity, ...]
    reference_asset_id: Identity
    captured_at_farm: datetime
    target_footprint: FootprintBounds
    reference_footprint: FootprintBounds
    views: SurveyViews
    frame_geometry: dict[Literal['rgb_wide', 'rgb_detail', 'ir_wide', 'ir_detail'], FrameGeometry]
    media_provenance: Literal['generated', 'prerecorded']
    radiometry_provenance: Literal['simulated', 'measured', 'unavailable']
    radiometry_scope: str | None
    radiometry_roi: Box | None
    radiometry_asset_ids: tuple[Identity, ...] | None
    t_min_c: float | None
    t_max_c: float | None
    t_ref_median_c: float | None
    delta_t_c: float | None
    emissivity: float | None
    thermal_operating_point: ThermalOperatingPoint | None = None
    quality_caveats: tuple[str, ...]


class PortableIrradianceReading(BaseModel):
    source_id: str
    observed_at_farm: datetime | None
    arrived_at: datetime | None
    value: float | None
    quality: Literal['good', 'missing', 'suspect']


class ReferencePair(BaseModel):
    target_id: Identity
    installed: Observation
    reference: PortableIrradianceReading
    calibration: str
    independent: bool
    qualified: bool
    limitations: tuple[str, ...] = ()


class InspectionEvidence(BaseModel):
    id: str
    source_id: Literal['inspection-media', 'synthetic-telemetry']
    captured_at_farm: datetime
    quality: Literal['usable', 'inconclusive', 'unavailable']
    covered_asset_ids: list[str]
    conditions: list[InspectionReading] = Field(default_factory=list)
    readings: list[InspectionReading] = Field(default_factory=list)
    limitations: list[str]
    capture: SurveyCapture | None = None
    comparison_capture_id: CaptureID | None = None
    reference_pairs: list[ReferencePair] = Field(default_factory=list, exclude_if=lambda value: not value)


class ServiceComparison(BaseModel):
    version: Literal['simulated-same-minute-v1'] = 'simulated-same-minute-v1'
    measured_at_farm: datetime
    footprint_id: Identity
    physical_dc_delta_kw: float
    delivered_export_delta_kw: float


class InspectionJob(BaseModel):
    id: str
    case_id: str
    run_id: str
    assignment_id: str
    action_id: str
    target_id: str
    quote: InspectionQuote
    requested_by: Literal['field_ops_manager'] = 'field_ops_manager'
    status: Literal['scheduled', 'attending', 'completed', 'failed', 'cancelled'] = 'scheduled'
    reserved_usd: int
    charged_usd: int = 0
    starts_at_farm: datetime
    due_at_farm: datetime
    attended_at_farm: datetime | None = None
    completed_at_farm: datetime | None = None
    returned_at_farm: datetime | None = None
    evidence: InspectionEvidence | None = None
    problem: str | None = None
    recovery_problem: str | None = Field(default=None, exclude_if=lambda value: value is None)
    recovery_contract_id: Identity | None = None
    recovery_contract_version: int | None = None
    quantity: SingleUnit = 1
    assignment_version: SingleUnit = 1
    case_revision: int | None = None
    replay_version: int | None = None
    service_comparison: ServiceComparison | None = None


class ResourceAvailability(BaseModel):
    resource: InspectionResource
    next_available_at_farm: datetime
    scheduled_job_id: str | None = None


class InspectionCaseView(BaseModel):
    assignments: list[InspectionAssignment]
    jobs: list[InspectionJob]
    calendar: list[ResourceAvailability]
    options: list[InspectionOption]
    case_cap_usd: int
    replay_cap_usd: int
    incurred_case_usd: int
    reserved_case_usd: int
    remaining_case_usd: int
    remaining_replay_usd: int


ClaimKind = Literal[
    'surface_deposit_like', 'surface_shadow_like', 'surface_damage_like', 'surface_no_distinct_pattern',
    'thermal_pattern', 'thermal_readings', 'current_readings', 'current_difference',
    'inverter_test_readings', 'iv_readings', 'connector_seating', 'module_test_readings', 'insulation_readings', 'reference_readings', 'reference_difference', 'uncertain',
]
ReportDisposition = Literal['scoped_observation', 'inconclusive']
MAX_CLAIM_ASSETS = 26


class InspectionClaim(BaseModel):
    model_config = ConfigDict(extra='forbid')

    kind: ClaimKind
    asset_ids: Annotated[list[Identity], Field(min_length=1, max_length=MAX_CLAIM_ASSETS)]


class InspectionReportResult(BaseModel):
    model_config = ConfigDict(extra='forbid')

    evidence_id: Identity
    disposition: ReportDisposition
    claims: Annotated[list[InspectionClaim], Field(min_length=1, max_length=3)]


class InspectionReport(BaseModel):
    model_config = ConfigDict(extra='forbid')

    evidence_id: Identity
    observation: str
    limitations: str
    next_evidence: str
    disposition: ReportDisposition | None = None
    claims: list[InspectionClaim] | None = None


class InspectionOrderAck(BaseModel):
    model_config = ConfigDict(extra='forbid')

    job_id: Identity


class InspectionJobQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')

    job_id: Identity


class InspectionEvidenceQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')


class InspectionControl(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

    run_id: Identity
    replay_version: Annotated[int, Field(ge=1)]


class InspectionResume(InspectionControl):
    stop_generation: Identity
