"""Human-authored role settings; task grants and verified memory remain separate."""

import json
from dataclasses import replace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .agent_definitions import definitions, memory, shared, soul
from .peer_contracts import AgentID
from .platform_config import PlatformLimits

# The models an operator can give an agent, all served by the local CLI Proxy. Measured on the proxy on 2026-12-05:
# each takes 899,707 input tokens and refuses about 940,000, the same window as gpt-6.2-sol, so one input budget
# holds for all of them. Each accepts these thinking levels.
MODELS = {"gpt-6.1-terra": "Terra", "gpt-6-luna": "Luna", "gpt-6.2-sol": "Sol", "gpt-6.2-astra": "Astra"}
EFFORTS = ("low", "medium", "high", "xhigh", "max")
ModelID = Literal["gpt-6.1-terra", "gpt-6-luna", "gpt-6.2-sol", "gpt-6.2-astra"]
Effort = Literal["low", "medium", "high", "xhigh", "max"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_settings (
    workspace_id TEXT NOT NULL,
    role_id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    soul TEXT NOT NULL,
    memory TEXT NOT NULL,
    disabled_tools TEXT NOT NULL,
    model TEXT,
    effort TEXT,
    PRIMARY KEY (workspace_id, role_id)
);
"""


def upgrade(db):
    """Add the model and thinking-level columns to settings saved before they could be chosen."""
    columns = {column["name"] for column in db.execute("PRAGMA table_info(agent_settings)")}
    for name in ("model", "effort"):
        if name not in columns:
            db.execute(f"ALTER TABLE agent_settings ADD COLUMN {name} TEXT")


class SettingsDocuments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    soul: str = Field(min_length=1, max_length=16000)
    memory: str = Field(max_length=8000)
    disabled_tools: list[str] = Field(max_length=64)


class SettingsEdit(SettingsDocuments):
    # Left out, the agent keeps the model and thinking level it has.
    model: ModelID | None = None
    effort: Effort | None = None


class SettingsTool(BaseModel):
    name: str
    description: str


class ModelOption(BaseModel):
    id: str
    label: str


class AgentSettings(SettingsDocuments):
    role_id: AgentID
    tools: list[SettingsTool]
    # With no choice saved, the model the endpoint is configured with (OPENAI_MODEL), which may be none of MODELS.
    model: str
    effort: str
    models: list[ModelOption]
    efforts: list[Effort]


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
                "disabled_tools": json.loads(row["disabled_tools"]),
                "model": row["model"] if row["model"] in MODELS else None,
                "effort": row["effort"] if row["effort"] in EFFORTS else None}
    return {"revision": 0, "soul": soul(role), "memory": memory(role), "disabled_tools": [], "model": None, "effort": None}


def read_settings(db, workspace, role):
    value, default = documents(db, workspace, role), PlatformLimits.configured()
    return AgentSettings(role_id=role, **{**value, "model": value["model"] or default.model,
                                          "effort": value["effort"] or default.effort},
                         tools=[SettingsTool(name=name, description=text) for name, text in tool_catalog(role).items()],
                         models=[ModelOption(id=key, label=label) for key, label in MODELS.items()],
                         efforts=list(EFFORTS))


def run_limits(db, workspace, role, limits: PlatformLimits) -> PlatformLimits:
    """The limits for one of the role's runs, on the model and thinking level the operator chose for it."""
    value = documents(db, workspace, role)
    return replace(limits, model=value["model"] or limits.model, effort=value["effort"] or limits.effort)


def role_limits(path, workspace, role, limits: PlatformLimits) -> PlatformLimits:
    from .storage import connect

    with connect(path) as db:
        return run_limits(db, workspace, role, limits)


def save_settings(db, workspace, role, edit):
    from .operations_store import ChatError

    if not edit.soul.strip() or len(edit.soul.encode()) > 32000 or len(edit.memory.encode()) > 16000:
        raise ChatError(422, "Use a non-empty soul up to 32 KB and memory notes up to 16 KB.")
    if set(edit.disabled_tools) - tool_catalog(role).keys():
        raise ChatError(422, "Choose tools from this agent's catalog.")
    current = documents(db, workspace, role)
    if current["revision"] != edit.revision:
        raise ChatError(409, "Settings changed in another window. Reload the latest settings before saving.")
    db.execute("""INSERT INTO agent_settings (workspace_id, role_id, revision, soul, memory, disabled_tools, model, effort)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                  ON CONFLICT (workspace_id, role_id) DO UPDATE SET
                  revision=excluded.revision, soul=excluded.soul, memory=excluded.memory,
                  disabled_tools=excluded.disabled_tools, model=excluded.model, effort=excluded.effort""",
               (workspace, role, edit.revision + 1, edit.soul, edit.memory, json.dumps(sorted(set(edit.disabled_tools))),
                edit.model or current["model"], edit.effort or current["effort"]))
    return read_settings(db, workspace, role)


def instructions(db, workspace, role):
    value = documents(db, workspace, role)
    if not value["memory"].strip():
        return value["soul"]
    return value["soul"] + "\n\n" + shared("memory-notes") + "\n" + json.dumps(value["memory"])


def role_instructions(path, workspace, role):
    from .storage import connect

    with connect(path) as db:
        return instructions(db, workspace, role)


def disabled_tools(db, workspace, role):
    row = db.execute("SELECT disabled_tools FROM agent_settings WHERE workspace_id = ? AND role_id = ?",
                     (workspace, role)).fetchone()
    return set(json.loads(row[0])) if row else set()
