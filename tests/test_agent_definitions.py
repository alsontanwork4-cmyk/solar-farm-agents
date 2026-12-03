from typing import get_args

import pytest

from backend import agent_definitions
from backend.agent_definitions import AGENTS_DIR, AgentDefinition, definitions, memory, skill, soul
from backend.agent_settings import documents, tool_catalog
from backend.operations_store import CHAT_SOURCE, ROLE_IDS
from backend.operations_tasks import ROLE_SOURCES, ROLES
from backend.peer_contracts import AgentID
from backend.platform_reads import PlaybookArguments, playbook_text

KNOWN_SOURCES = {CHAT_SOURCE, "farm-topology", "synthetic-telemetry", "field-resources"}


def test_each_agent_folder_holds_a_profile_soul_memory_and_skills():
    folders = sorted(path.name for path in AGENTS_DIR.iterdir() if path.is_dir())
    assert folders == sorted(get_args(AgentID)) == sorted(ROLE_IDS)
    for role in folders:
        files = {path.name for path in (AGENTS_DIR / role).iterdir()}
        assert {"agent.json", "SOUL.md", "MEMORY.md", "skills"} <= files, role
        assert files <= {"agent.json", "SOUL.md", "MEMORY.md", "skills"}, f"{role} has unexpected files {files}"
        assert soul(role).strip(), role
        assert definitions()[role].id == role


def test_agent_json_names_only_real_tools_sources_and_skills():
    for role, definition in definitions().items():
        assert set(definition.tools) == set(tool_catalog(role)), role
        assert len(definition.tools) == len(set(definition.tools)), role
        assert set(definition.sources) <= KNOWN_SOURCES, role
        listed = {f"{name}.md" for name in definition.skills}
        on_disk = {str(path.relative_to(AGENTS_DIR / role / "skills")) for path in (AGENTS_DIR / role / "skills").rglob("*.md")}
        assert listed == on_disk, role


def test_runtime_reads_labels_sources_prompts_and_skills_from_the_folders():
    assert ROLES == {role: definition.label for role, definition in definitions().items()}
    assert ROLE_SOURCES == {role: set(definition.sources) for role, definition in definitions().items()}
    for role in definitions():
        defaults = documents_without_edits(role)
        assert defaults["soul"] == soul(role)
        assert defaults["memory"] == memory(role)
    playbooks = PlaybookArguments.model_json_schema()["properties"]["id"]["enum"]
    for name in playbooks:
        assert playbook_text(name) == skill("platform_engineer", f"playbooks/{name}").strip()


@pytest.mark.parametrize("change", [
    {"unknown": 1},
    {"id": "night_watch"},
    {"label": ""},
])
def test_agent_json_schema_rejects_unknown_fields_ids_and_empty_labels(change):
    valid = definitions()["farm_manager"].model_dump()
    with pytest.raises(ValueError):
        AgentDefinition.model_validate({**valid, **change})


def test_a_folder_whose_id_disagrees_with_its_name_is_refused(tmp_path, monkeypatch):
    for role in get_args(AgentID):
        folder = tmp_path / role
        (folder / "skills").mkdir(parents=True)
        payload = definitions()[role].model_dump(mode="json")
        if role == "platform_engineer":
            payload["id"] = "farm_manager"
        (folder / "agent.json").write_text(AgentDefinition.model_validate(payload).model_dump_json())
    monkeypatch.setattr(agent_definitions, "AGENTS_DIR", tmp_path)
    agent_definitions.definitions.cache_clear()
    try:
        with pytest.raises(ValueError, match="platform_engineer"):
            agent_definitions.definitions()
    finally:
        agent_definitions.definitions.cache_clear()


def documents_without_edits(role):
    import sqlite3

    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE agent_settings (workspace_id TEXT, role_id TEXT, revision INTEGER, soul TEXT, memory TEXT, "
               "disabled_tools TEXT)")
    return documents(db, "workspace", role)


def test_evaluation_pins_agent_files_at_old_and_current_revisions():
    from subprocess import check_output

    from evaluation.sol12.recordings import ACCEPTED, versions

    sealed = versions(ACCEPTED)
    assert "backend/playbooks/soiling.md" in sealed
    assert "backend/agents/farm_manager/soul.md" in sealed
    head = check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    current = versions(head)
    assert "backend/agents/platform_engineer/skills/playbooks/soiling.md" in current
    assert "backend/agents/farm_manager/SOUL.md" in current
    assert len(current) == len(sealed)
