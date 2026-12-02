from datetime import datetime
from typing import Literal

from pydantic import Field

from .case_contracts import CaseStage, CaseSummary
from .manager_contracts import Identifier, ManagerRecord
from .manager_economics import OptionEstimate

from .portfolio_event import PortfolioKind


class PortfolioCommand(ManagerRecord):
    command_id: Identifier
    run_id: Identifier
    replay_version: int = Field(ge=1, strict=True)


class PortfolioRecord(ManagerRecord):
    id: str
    run_id: str
    context_epoch: int
    kind: PortfolioKind
    farm_time: datetime
    wall_time: datetime
    actor_id: str
    audience: Literal["workspace"] = "workspace"
    explanation_task_id: str | None = None


class EvidenceRef(ManagerRecord):
    id: str
    source_id: Literal["synthetic-telemetry", "field-ledger", "manager-ledger", "operations-group", "operator-ledger"]
    evidence_kind: Literal["operator_report", "simulated_observation", "ledger_record"] | None = None
    author_id: str
    asset_id: str
    farm_time: datetime


class WorkCharge(EvidenceRef):
    charged_usd: int
    outcome: Literal["completed", "failed", "cancelled", "scheduled", "attending"]


class CaseOutcome(ManagerRecord):
    case_id: str
    asset_id: str
    stage: CaseStage
    lost_energy_kwh: float | None = None
    loss_boundary: Literal["AC", "DC"] | None = None
    lost_minutes: int = 0
    loss_window_minutes: int | None = None
    recovered_energy_kwh: float | None = None
    recovery_asset_id: str | None = None
    recovery_boundary: Literal["AC", "DC"] | None = None
    recovered_minutes: int = 0
    restored_fraction: float | None = None
    export_comparison_asset_id: str | None = None
    measured_incremental_export_kw: float | None = None
    evidence: list[EvidenceRef] = Field(default_factory=list)


class FarmReport(PortfolioRecord):
    kind: Literal["daily", "on_demand"]
    from_farm: datetime
    through_farm: datetime
    unresolved_count: int
    case_count: int
    case_outcomes: list[CaseOutcome]
    charged_work_usd: int
    charged_job_count: int
    work_evidence: list[WorkCharge]
    limitations: list[str]


class RankedOption(ManagerRecord):
    case_id: str
    asset_id: str
    estimate_id: str | None = None
    estimate_issued_at_farm: datetime | None = None
    option_id: str
    label: str
    economics: OptionEstimate | None = None
    delay_minutes: int | None = None
    benefit_hours: int | None = None
    comparison_horizon_hours: int | None = None
    comparison_version: str | None = None
    blocked_reason: str | None = None
    assumptions: tuple[str, ...] = ()


class CasePriority(ManagerRecord):
    case_id: str
    asset_id: str
    stage: CaseStage
    budget_id: str
    cap_usd: int
    incurred_usd: int
    reserved_usd: int
    remaining_usd: int
    next_trigger: str | None = None
    next_trigger_at_farm: datetime | None = None
    evidence_ids: tuple[str, ...] = ()


class PriorityRecord(PortfolioRecord):
    kind: Literal["priority"] = "priority"
    trigger: Literal["material_evidence", "cadence", "schedule", "operator"]
    next_review_at_farm: datetime
    case_count: int
    cases: list[CasePriority]
    ranked_options: list[RankedOption]
    ranked_reservations: list[RankedOption]
    other_options: list[RankedOption]
    original_replay_cap_usd: int
    remaining_replay_usd: int
    limitations: list[str]


class ScheduleCommand(PortfolioCommand):
    resource: Literal["crew", "drone"]
    expected_revision: int = Field(ge=0, strict=True)
    first_job_id: Identifier


class ReservationChange(ManagerRecord):
    job_id: str
    case_id: str
    old_start_farm: datetime
    old_due_farm: datetime
    start_farm: datetime
    due_farm: datetime
    estimate_id: str | None = None
    before_economics: OptionEstimate | None = None
    after_economics: OptionEstimate | None = None


class ScheduleRecord(PortfolioRecord):
    kind: Literal["schedule"] = "schedule"
    resource: Literal["crew", "drone"]
    revision: int
    changes: list[ReservationChange]


class ReservationSlot(ManagerRecord):
    job_id: str
    case_id: str
    asset_id: str
    action: str
    status: Literal["scheduled", "attending"]
    starts_at_farm: datetime
    due_at_farm: datetime
    reserved_usd: int


class ResourceCalendar(ManagerRecord):
    resource: Literal["crew", "drone"]
    revision: int
    next_available_at_farm: datetime
    reservations: list[ReservationSlot]
    truncated: bool


class PortfolioView(ManagerRecord):
    run_id: str
    farm_time: datetime
    priority: PriorityRecord | None = None
    priority_stale: bool = False
    reports: list[FarmReport]
    schedule_changes: list[ScheduleRecord]
    recent_cases: list[CaseSummary]
    calendar: list[ResourceCalendar] | None = None

