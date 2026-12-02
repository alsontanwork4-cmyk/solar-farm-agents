"""Public connector configuration and the reviewed demo meter contract."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StringConstraints

from .connector_contracts import AssetID, READ_METER, ConnectorFailure, ConnectorInput, MCPConfig, SnapshotGrant

SERVER_NAME = "solar-demo-meter"
SERVER_VERSION = "1.0.0"
DEMO_ASSET = "GRID-01"
READ_CUSTOM = "get_custom_meter_reading"
MCPID = Annotated[str, StringConstraints(pattern=r"^mcp-[a-f0-9]{32}$")]


class MeterArguments(ConnectorInput):
    asset_id: Literal[DEMO_ASSET]


class MeterReading(ConnectorInput):
    asset_id: Literal[DEMO_ASSET]
    measured_at: AwareDatetime
    value: float = Field(ge=0, le=10_000, allow_inf_nan=False)
    unit: Literal["kW"]
    quality: Literal["synthetic"]


class MCPCapability(ConnectorInput):
    name: str
    reviewed: bool


class MCPTest(ConnectorInput):
    revision: int
    configuration_revision: int
    tested_at: AwareDatetime
    passed: bool
    server_name: Literal[SERVER_NAME] | None = None
    server_version: Literal[SERVER_VERSION] | None = None
    protocol: str | None = None
    capabilities: list[MCPCapability] = Field(default_factory=list)
    discovered_assets: list[AssetID] = Field(default_factory=list)
    issue: ConnectorFailure | None = None


class MCPConnector(ConnectorInput):
    id: MCPID
    name: str
    kind: Literal["mcp"] = "mcp"
    revision: int
    configuration_revision: int
    config: MCPConfig
    enabled: bool
    health: Literal["untested", "healthy", "failed"]
    capabilities: list[Literal[READ_METER]]
    resources: list[AssetID]
    grants: list[SnapshotGrant]
    last_test: MCPTest | None
    runtime_issue: ConnectorFailure | None = None


class MCPRead(ConnectorInput):
    source_id: MCPID | None = None
    asset_id: AssetID


class MCPEvidence(MeterReading):
    id: str
    source_id: MCPID
    configuration_revision: int
    source_kind: Literal["custom_mcp"] = "custom_mcp"
    provenance: Literal["synthetic"] = "synthetic"
    server_name: Literal[SERVER_NAME] = SERVER_NAME
    server_version: Literal[SERVER_VERSION] = SERVER_VERSION
    protocol: str
    retrieved_at: AwareDatetime
