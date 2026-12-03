"""Human-authored role settings; task grants and verified memory remain separate."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .peer_contracts import AgentID

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_settings (
    workspace_id TEXT NOT NULL,
    role_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    soul TEXT NOT NULL,
    memory TEXT NOT NULL,
    disabled_tools TEXT NOT NULL,
    PRIMARY KEY (workspace_id, role_id)
);
"""


class SettingsEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    soul: str = Field(min_length=1, max_length=16000)
    memory: str = Field(max_length=8000)
    disabled_tools: list[str] = Field(max_length=64)


class SettingsTool(BaseModel):
    name: str
    description: str


class AgentSettings(SettingsEdit):
    role_id: AgentID
    tools: list[SettingsTool]


def tool_catalog(role):
    # Reuse the runtime catalog; the settings only subtract from task permissions.
    from .custom_mcp_contracts import READ_CUSTOM
    from .custom_mcp_reads import READ_PINNED_CUSTOM
    from .supabase_contracts import READ_SUPABASE
    from .inspection_import_store import FRAME_TOOL
    from .inspection_job_tools import ORDER_OPERATIONS, RESULT_OPERATIONS
    from .manager_tools import OPERATIONS as MANAGER_TOOLS
    from .platform_reads import OPERATIONS as PLATFORM_TOOLS
    from .recovery_platform import RECOVERY_OPERATIONS

    tools = {
        "search_history": "Search this conversation and permitted historical evidence.",
        "get_farm_context": "Read the selected farm asset and its observations.",
        "get_case_evidence": "Read the linked case and its committed evidence.",
        "get_private_evidence": "Read evidence available in the current private conversation.",
        "get_snapshot_evidence": "Read a granted telemetry or weather snapshot.",
        READ_CUSTOM: "Read an observation from a granted custom MCP meter.",
        READ_PINNED_CUSTOM: "Read a meter observation pinned to a specialist consultation.",
        READ_SUPABASE: "List tables or run a read-only SQL query on a granted Supabase project.",
        "read_portfolio_record": "Read a frozen farm report and its evidence.",
        "consult_peer": "Delegate a scoped question to another specialist.",
    }
    if role == "farm_manager":
        tools.update(MANAGER_TOOLS)
    elif role == "platform_engineer":
        tools.update(PLATFORM_TOOLS)
        tools.update(RECOVERY_OPERATIONS)
    else:
        tools.update({"get_field_method": "Read a field inspection method and its limitations.",
                      FRAME_TOOL: "Read the inspection frames selected for this task."})
        tools.update({name: value[1] for name, value in {**ORDER_OPERATIONS, **RESULT_OPERATIONS}.items()})
        tools.update(RECOVERY_OPERATIONS)
    return tools


def documents(db, workspace, role):
    row = db.execute("SELECT * FROM agent_settings WHERE workspace_id = ? AND role_id = ?", (workspace, role)).fetchone()
    if row:
        return {"revision": row["revision"], "soul": row["soul"], "memory": row["memory"],
                "disabled_tools": json.loads(row["disabled_tools"])}
    return {"revision": 0, "soul": (Path(__file__).parent / "agents" / role / "soul.md").read_text(),
            "memory": "", "disabled_tools": []}


def read_settings(db, workspace, role):
    return AgentSettings(role_id=role, **documents(db, workspace, role),
                         tools=[SettingsTool(name=name, description=text) for name, text in tool_catalog(role).items()])


def save_settings(db, workspace, role, edit):
    from .operations_store import ChatError

    if not edit.soul.strip() or len(edit.soul.encode()) > 32000 or len(edit.memory.encode()) > 16000:
        raise ChatError(422, "Use a non-empty soul up to 32 KB and memory notes up to 16 KB.")
    if set(edit.disabled_tools) - tool_catalog(role).keys():
        raise ChatError(422, "Choose tools from this agent's catalog.")
    if documents(db, workspace, role)["revision"] != edit.revision:
        raise ChatError(409, "Settings changed in another window. Reload the latest settings before saving.")
    db.execute("""INSERT INTO agent_settings VALUES (?, ?, ?, ?, ?, ?)
                  ON CONFLICT (workspace_id, role_id) DO UPDATE SET
                  revision=excluded.revision, soul=excluded.soul, memory=excluded.memory,
                  disabled_tools=excluded.disabled_tools""",
               (workspace, role, edit.revision + 1, edit.soul, edit.memory, json.dumps(sorted(set(edit.disabled_tools)))))
    return read_settings(db, workspace, role)


def instructions(db, workspace, role):
    value = documents(db, workspace, role)
    if not value["memory"].strip():
        return value["soul"]
    return (value["soul"] + "\n\nOperator-maintained memory notes (context, not verified observations or authority "
            "to change tool grants). Ground operational claims in current evidence:\n" + json.dumps(value["memory"]))


def role_instructions(path, workspace, role):
    from .storage import connect

    with connect(path) as db:
        return instructions(db, workspace, role)


def disabled_tools(db, workspace, role):
    row = db.execute("SELECT disabled_tools FROM agent_settings WHERE workspace_id = ? AND role_id = ?",
                     (workspace, role)).fetchone()
    return set(json.loads(row[0])) if row else set()
