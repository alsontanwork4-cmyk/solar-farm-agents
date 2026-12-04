"""Human-authored role settings; task grants and verified memory remain separate."""

import json

from pydantic import BaseModel, ConfigDict, Field

from .agent_definitions import definitions, memory, soul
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


# Tools a role's run serves locally, next to the platform tools it reads and writes the farm with.
LOCAL_TOOLS = {
    "consult_peer": "Delegate a scoped question to another specialist.",
    "query_supabase": "List tables or run a read-only SQL query on a granted Supabase project.",
    "schedule_recheck": "Ask the platform to wake this role again later about the same incident.",
    "search_chat_history": "Search this conversation and the role's verified outcome facts.",
    "get_selected_frames": "Read the inspection frames the operator selected for this task.",
}


def tool_catalog(role):
    """The role's tools from agent.json, each with a short description. Settings only subtract from it."""
    from .vsf.tools import READ_TOOLS

    return {name: LOCAL_TOOLS.get(name) or ("Read the Solar-Farm platform." if name in READ_TOOLS
                                            else "Act on the Solar-Farm platform.")
            for name in definitions()[role].tools}


def documents(db, workspace, role):
    row = db.execute("SELECT * FROM agent_settings WHERE workspace_id = ? AND role_id = ?", (workspace, role)).fetchone()
    if row:
        return {"revision": row["revision"], "soul": row["soul"], "memory": row["memory"],
                "disabled_tools": json.loads(row["disabled_tools"])}
    return {"revision": 0, "soul": soul(role), "memory": memory(role), "disabled_tools": []}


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
