from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .connector_contracts import ImportedObservation
from .field_ops_contracts import InspectionRun
from .operations_contracts import ChatEvent, OperationalFactEvent, OperationsGroup
from .replay_contracts import ReplayClock
from .portfolio_event import PortfolioEvent

PanelKind = Literal["block", "inverter", "mppt", "string", "module"]
AssetKind = Literal[
    "farm", "block", "inverter", "mppt", "string", "module",
    "weather_station", "grid_meter", "plant_controller",
]


class Position(BaseModel):
    x: float
    y: float
    width: float
    height: float
    row_id: str | None


class Asset(BaseModel):
    id: str
    parent_id: str | None
    kind: AssetKind
    label: str
    position: Position
    dc_kw: float | None
    ac_kw: float | None


class Capacity(BaseModel):
    dc_kw: float
    ac_kw: float
    mount: Literal["fixed_tilt"]


class Site(BaseModel):
    latitude_deg: float
    longitude_deg: float
    tilt_deg: float
    azimuth_deg: float
    timezone: str


class Resource(BaseModel):
    id: str
    kind: Literal["drone", "crew"]
    label: str


SourceID = Literal[
    "farm-topology", "synthetic-telemetry", "field-resources", "field-ops-fixtures", "inspection-media", "operations-group",
]


class Workspace(BaseModel):
    id: str
    label: str
    mode: Literal["controlled_demo"]


class Persona(BaseModel):
    id: str
    label: str
    role: Literal["operator", "engineer"]


class Role(BaseModel):
    id: str
    label: str


class Scope(BaseModel):
    task_id: str
    source_ids: list[SourceID]


class Bootstrap(BaseModel):
    workspace: Workspace
    personas: list[Persona]
    selected: Persona
    roles: list[Role]
    conversations: list[OperationsGroup]
    scope: Scope
    execution: Literal["inactive"]
    farm_id: str
    revision: int
    event_cursor: int


class EventPayload(BaseModel):
    farm_id: str
    replay: ReplayClock | None = None
    run_id: str | None = None
    case_id: str | None = None
    causation_id: str | None = None
    asset_id: str | None = None
    inspection_transition: Literal['assigned', 'scheduled', 'rescheduled', 'attending', 'completed', 'returned', 'cancelled', 'failed', 'reasoning', 'stopped', 'resumed'] | None = None
    inspection_job_id: str | None = None
    inspection_assignment_id: str | None = None
    manager_task_id: str | None = None
    manager_decision_id: str | None = None
    steering_revision: int | None = None
    assignment_revision: int | None = None


class RecoveryEventPayload(EventPayload):
    recovery_contract_id: str
    recovery_verdict_id: str | None = None


class FarmEvent(BaseModel):
    id: int
    workspace_id: str
    kind: Literal[
        "farm.seeded", "resources.seeded", "scenario.state_changed", "scenario.skipped", "farm.observed",
        "field_ops.run", "case.opened", "case.evidence_added", "case.diagnostic_activity", "case.inspection_changed",
        "case.manager_decision", "case.steering_changed", "case.operator_request", "conversation.activity",
        "farm.operational_fact", "portfolio.changed",
        "case.verification_registered", "case.verification_started", "case.verification_evidence",
        "case.verification_window_ready", "case.verification_window_expired", "case.verification_window_scenario_ended",
    ]
    audience: Literal["workspace", "operator", "alice", "bob"]
    source_id: SourceID
    entity_id: str
    entity_revision: int
    workspace_revision: int
    farm_time: datetime
    wall_time: datetime
    payload: EventPayload | RecoveryEventPayload | InspectionRun | ChatEvent | OperationalFactEvent | PortfolioEvent


class ApiError(BaseModel):
    detail: str


class Observation(BaseModel):
    id: str
    asset_id: str
    channel: str
    label: str
    value: float | str | None
    unit: Literal["V", "A", "kW", "kWh", "°C", "W/m²", "m/s", "mm", "state"]
    source_id: Literal["synthetic-telemetry"]
    provenance: Literal["synthetic", "unavailable"]
    quality: Literal["fixture", "good", "missing", "stale", "not_instrumented"]
    observed_at_farm: datetime | None
    arrived_at: datetime | None
    interval_start_farm: datetime | None = None
    scheduled_at_farm: datetime | None = None


class FarmSnapshot(BaseModel):
    revision: int
    asset: Asset
    ancestry: list[Asset]
    children: list[Asset]
    map_peers: list[Asset]
    capacity: Capacity
    site: Site
    counts: dict[PanelKind, int]
    export_meter_id: str
    resources: list[Resource]
    observations: list[Observation]
    imported_observations: list[ImportedObservation] = Field(default_factory=list)
    replay: ReplayClock | None = None


class ObservationFrame(BaseModel):
    tick: int
    farm_time: datetime
    solar_time: str
    observations: list[Observation]


class ReplayHistory(BaseModel):
    dataset: Literal["run", "calibration"]
    dataset_id: str
    frames: list[ObservationFrame]
