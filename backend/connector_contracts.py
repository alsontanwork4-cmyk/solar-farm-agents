from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, StringConstraints, model_validator

MAX_BYTES = 128 * 1024
MAX_ROWS = 500
MAX_PREVIEW = 20
MAX_RESULTS = 50
MAX_CONNECTORS = 32
MAX_RESOURCES = 50


class ConnectorError(ValueError):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code

Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Reference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
AssetID = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9-]{1,64}$")]
AgentRole = Literal["farm_manager", "platform_engineer", "field_ops_manager"]
Identity = Literal["alice", "bob", "farm-service"]
Metric = Literal["power_ac", "energy_ac", "voltage_dc", "current_dc", "irradiance", "temperature", "wind_speed", "rainfall"]
Provenance = Literal["operator_upload", "synthetic", "public"]
READ_METER = "read_demo_meter"


class ConnectorInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SnapshotMapping(ConnectorInput):
    asset: Label
    measured_at: Label
    value: Label
    unit: Label
    metric: Metric
    captured_at: Label | None = None
    quality: Label | None = None
    timezone: Label | None = None
    asset_ids: dict[Label, AssetID] = Field(default_factory=dict, max_length=MAX_RESOURCES)
    max_age_seconds: int = Field(default=86400, ge=60, le=31_536_000)


class SnapshotConfig(ConnectorInput):
    name: Label
    kind: Literal["telemetry", "weather"]
    format: Literal["csv", "json"]
    provenance: Provenance
    source_reference: Reference
    mapping: SnapshotMapping


class SnapshotGrant(ConnectorInput):
    role: AgentRole
    identities: list[Identity] = Field(min_length=1, max_length=3)


class MCPConfig(ConnectorInput):
    name: Label
    kind: Literal["mcp"]
    endpoint: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    auth: Literal["none", "bearer", "api_key"] = "none"


class MCPSetup(MCPConfig):
    secret: SecretStr | None = Field(default=None, min_length=1, max_length=512, json_schema_extra={"writeOnly": True})


class ConnectorEdit(ConnectorInput):
    revision: int = Field(ge=1)
    config: SnapshotConfig | MCPSetup | None = None
    replace_snapshot: bool = False
    enabled: bool | None = None
    resources: list[AssetID] | None = Field(default=None, max_length=MAX_RESOURCES)
    grants: list[SnapshotGrant] | None = Field(default=None, max_length=3)
    capabilities: list[Literal[READ_METER]] | None = Field(default=None, max_length=1)


class ImportedObservation(BaseModel):
    id: str
    source_id: str
    source_name: str
    configuration_revision: int
    row: int
    asset_id: AssetID
    metric: Metric
    value: float | None
    unit: str
    original_unit: str
    original_value: float | None
    source_kind: Literal["snapshot"] = "snapshot"
    provenance: Provenance
    source_reference: str
    quality: Literal["good", "missing", "stale"]
    reported_quality: Literal["good", "missing", "stale"] | None = None
    measured_at: AwareDatetime
    measured_at_original: str
    captured_at: AwareDatetime | None = None
    captured_at_original: str | None = None
    timezone: str | None = None
    retrieved_at: AwareDatetime
    fresh_until: AwareDatetime


class PreviewIssue(BaseModel):
    row: int | None = None
    code: str
    detail: str


class SnapshotPreview(BaseModel):
    revision: int
    configuration_revision: int
    tested_at: datetime
    passed: bool
    row_count: int
    issue_count: int
    issues: list[PreviewIssue]
    observations: list[ImportedObservation]
    discovered_assets: list[AssetID]


class SnapshotIngestion(BaseModel):
    configuration_revision: int
    committed_at: datetime
    row_count: int


class SnapshotConnector(BaseModel):
    id: str
    name: str
    kind: Literal["telemetry", "weather"]
    revision: int
    configuration_revision: int
    config: SnapshotConfig
    enabled: bool
    health: Literal["untested", "healthy", "failed"]
    capabilities: list[Literal["read_observations"]] = ["read_observations"]
    resources: list[AssetID]
    grants: list[SnapshotGrant]
    last_test: SnapshotPreview | None
    ingestion: SnapshotIngestion | None


class SimulatorGrant(BaseModel):
    role: AgentRole
    reads: list[str]
    assigned_actions: list[str]


class SimulatorConnector(BaseModel):
    id: Literal["solar-simulator"] = "solar-simulator"
    name: Literal["Solar Simulator"] = "Solar Simulator"
    kind: Literal["simulator"] = "simulator"
    configuration_revision: Literal[1] = 1
    enabled: Literal[True] = True
    health: Literal["built_in"] = "built_in"
    resources: list[AssetID]
    grants: list[SimulatorGrant]


class ConnectorFailure(BaseModel):
    code: str
    detail: str


class ConnectorApiError(BaseModel):
    detail: ConnectorFailure


SnapshotID = Annotated[str, StringConstraints(pattern=r"^snapshot-[a-f0-9]{32}$")]


class SnapshotWindow(ConnectorInput):
    asset_id: AssetID
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    limit: int = Field(default=20, ge=1, le=MAX_RESULTS)


class SnapshotRead(SnapshotWindow):
    source_id: SnapshotID


class SnapshotToolRead(SnapshotWindow):
    source_id: SnapshotID | None = None
    evidence_id: Annotated[str, StringConstraints(pattern=r"^snapshot-[a-f0-9]{32}-r[1-9][0-9]{0,18}-[1-9][0-9]{0,2}$")] | None = None
    limit: int = Field(default=4, ge=1, le=4)

    @model_validator(mode="after")
    def validate_read(self):
        if self.source_id is None and (self.evidence_id or self.start or self.end):
            raise ValueError("Specify the source ID for an evidence ID or timestamp window.")
        if self.evidence_id and (self.start or self.end):
            raise ValueError("Use an exact evidence ID or a timestamp window.")
        return self


class SnapshotEvidence(BaseModel):
    source_id: str
    asset_id: AssetID
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    truncated: bool
    observations: list[ImportedObservation]
