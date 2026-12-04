"""Authored agent folders: backend/agents/<id>/{agent.json, SOUL.md, MEMORY.md, skills/}."""

from functools import cache
from pathlib import Path
from typing import get_args

from pydantic import BaseModel, ConfigDict, Field

from .peer_contracts import AgentID

AGENTS_DIR = Path(__file__).parent / "agents"


class AgentDefinition(BaseModel):
    """agent.json. Operator edits to the soul and memory live in SQLite; this file is the authored default."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: AgentID
    label: str = Field(min_length=1, max_length=64)
    sources: tuple[str, ...]
    tools: tuple[str, ...]
    # The platform tools this agent may call (backend/vsf/tools.py); replaces `tools` when the simulator goes.
    vsf_tools: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()


@cache
def definitions() -> dict[str, AgentDefinition]:
    found = {}
    for role in get_args(AgentID):
        definition = AgentDefinition.model_validate_json((AGENTS_DIR / role / "agent.json").read_text(encoding="utf-8"))
        if definition.id != role:
            raise ValueError(f"backend/agents/{role}/agent.json declares id {definition.id!r}.")
        found[role] = definition
    return found


def soul(role: str) -> str:
    return (AGENTS_DIR / role / "SOUL.md").read_text(encoding="utf-8")


def memory(role: str) -> str:
    return (AGENTS_DIR / role / "MEMORY.md").read_text(encoding="utf-8")


def skill(role: str, name: str) -> str:
    if name not in definitions()[role].skills:
        raise KeyError(f"{role} has no skill {name!r} in agent.json.")
    return (AGENTS_DIR / role / "skills" / f"{name}.md").read_text(encoding="utf-8")
