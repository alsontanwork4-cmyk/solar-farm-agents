"""Read-only anatomy assembled from the same role definitions and runtime ledger."""

from datetime import UTC, datetime
from hashlib import sha256
from json import loads
from typing import Literal

from pydantic import BaseModel

from .case_correlation import CLOSED_STAGES
from .case_store import case_summary
from .connector_reads import receipt_is_current, snapshot_scope_grants
from .manager_tools import OPERATIONS as MANAGER_TOOLS
from .operations_access import permitted_sources_sql
from .operations_store import CHAT_SOURCE, ChatError, require_conversation
from .operations_tasks import SOULS, ChatScope, shared_role_sources
from .operations_tools import ChatReads
from .peer_contracts import AgentID
from .peer_runtime import CHILD_SECONDS, CHILD_TURNS, MAX_CONSULTATIONS, MAX_DEPTH
from .platform_ledger import balances
from .platform_reads import OPERATIONS as PLATFORM_TOOLS, PlaybookArguments, playbook_text
from .role_memory import MemoryUsage, RoleMemory, facts, private_preferences, private_usage, usage


class AuthoredDocument(BaseModel):
    id: str
    revision: str
    text: str


class ProfileTask(BaseModel):
    id: str
    kind: str
    state: str
    deadline: datetime | None = None
    tools: list[str] = []
    source_ids: list[str] = []


class ProfileCheckpoint(BaseModel):
    case_id: str
    asset_id: str
    revision: int
    stage: str
    budget_id: str
    remaining: dict[str, int]
    physical_cap_usd: int
    evidence_ids: list[str]
    recorded_holds: int


class ProfileLimits(BaseModel):
    config_revision: str
    root_turns: int
    root_tools: int
    root_seconds: float
    request_seconds: float
    inactivity_seconds: float
    input_budget: int
    case_starts: int
    case_turns: int
    case_tools: int
    case_microusd: int
    workspace_microusd: int
    consultation_depth: int
    consultation_starts: int
    consultation_turns: int
    consultation_seconds: int
    stop_control: str


class ProfileSnapshotGrant(BaseModel):
    source_id: str
    asset_id: str
    configuration_revision: int


class AgentProfile(BaseModel):
    role_id: AgentID
    label: str
    run_id: str
    context_epoch: int
    audience: str
    soul: AuthoredDocument
    playbooks: list[AuthoredDocument]
    source_ids: list[str]
    snapshot_grants: list[ProfileSnapshotGrant]
    tools: list[str]
    limits: ProfileLimits
    memory: RoleMemory
    current_task: ProfileTask | None = None
    checkpoint: ProfileCheckpoint | None = None
    consultations: list[ProfileTask]
    learning_outcome: Literal["learned", "full", "ineligible"] | None = None


PLAYBOOKS = PlaybookArguments.model_json_schema()["properties"]["id"]["enum"]


def document(identity, text):
    return AuthoredDocument(id=identity, text=text, revision=sha256(text.encode("utf-8")).hexdigest())


def profile(db, path, clock, caller, role_id, conversation_id, case_id, asset_id, limits):
    conversation = require_conversation(db, caller, conversation_id)
    if not any(member.kind == "agent" and member.id == role_id for member in conversation.members):
        raise ChatError(404, "This role is outside the selected conversation.")
    workspace_id = caller.workspace_id
    sources = shared_role_sources(db, {
        "workspace_id": workspace_id, "conversation_id": conversation.id, "recipient_id": role_id,
    })
    if CHAT_SOURCE not in sources:
        raise ChatError(404, "This role is unavailable to the conversation audience.")
    task = db.execute("""
        SELECT t.id, t.kind, t.state, t.record, json_extract(t.record, '$.deadline') deadline,
               coalesce(json_extract(c.accepted, '$.case_asset_id'), json_extract(c.command, '$.asset_id')) asset_id,
               json_extract(c.accepted, '$.case_id') case_id
        FROM conversation_turns c JOIN case_tasks t ON c.task_id = t.id AND t.kind = 'group_chat'
        WHERE c.workspace_id = ? AND c.conversation_id = ? AND c.audience = ?
          AND c.run_id = ? AND c.context_epoch = ? AND c.recipient_id = ?
          AND t.state IN ('ready', 'running') AND (? IS NULL OR case_id = ?)
          AND EXISTS (
              SELECT 1 FROM conversation_members m WHERE m.workspace_id = c.workspace_id
              AND m.conversation_id = c.conversation_id AND m.kind = 'human' AND m.member_id = c.caller_id
          ) AND
    """ + permitted_sources_sql("c.id", "c.workspace_id", "c.conversation_id") + """
        ORDER BY t.state = 'running' DESC, c.rowid DESC LIMIT 1
    """, (workspace_id, conversation.id, conversation.audience, clock.run_id, clock.context_epoch,
          role_id, case_id, case_id)).fetchone()
    peer_rows = db.execute("""
        SELECT t.id, t.state, t.kind, t.record, json_extract(t.record, '$.deadline') deadline
        FROM peer_consultations p JOIN case_tasks t ON t.id = p.task_id
        JOIN conversation_turns c ON c.id = p.origin_message_id
        WHERE c.workspace_id = ? AND c.conversation_id = ? AND c.audience = ?
          AND c.run_id = ? AND c.context_epoch = ?
          AND (json_extract(t.record, '$.recipient_id') = ? OR c.recipient_id = ?)
          AND (? IS NULL OR json_extract(t.record, '$.case_id') = ?) AND
    """ + permitted_sources_sql("c.id", "c.workspace_id", "c.conversation_id") + """
        ORDER BY t.state = 'running' DESC, p.rowid DESC LIMIT 4
    """, (workspace_id, conversation.id, conversation.audience, clock.run_id, clock.context_epoch,
          role_id, role_id, case_id, case_id)).fetchall()
    checkpoint = None
    charter = db.execute("SELECT label FROM agent_roles WHERE id = ?", (role_id,)).fetchone()
    selected_case = case_id or (task["case_id"] if task else None)
    if selected_case and "synthetic-telemetry" in sources:
        row = db.execute("""
            SELECT * FROM operational_cases WHERE workspace_id = ? AND run_id = ? AND id = ?
        """, (workspace_id, clock.run_id, selected_case)).fetchone()
        if row:
            case = case_summary(row)
            evidence = db.execute("""
                SELECT json_extract(record, '$.id') id FROM case_evidence WHERE case_id = ?
                ORDER BY tick DESC, asset_id LIMIT 8
            """, (case.id,))
            checkpoint = ProfileCheckpoint(
                case_id=case.id, asset_id=case.asset_id, revision=case.revision, stage=case.stage,
                budget_id=case.budget_id, physical_cap_usd=case.physical_cap_usd,
                remaining=balances(db, workspace_id, case.budget_id, limits, datetime.now(UTC)),
                evidence_ids=[item["id"] for item in evidence],
                recorded_holds=db.execute("""SELECT count(*) FROM case_holds WHERE case_id = ?
                    AND json_extract(record, '$.released_at') IS NULL""", (case.id,)).fetchone()[0],
            )
            if task is None and case.stage not in CLOSED_STAGES:
                task = db.execute("""
                    SELECT id, json_extract(record, '$.kind') kind, state, record,
                           json_extract(record, '$.deadline') deadline FROM case_tasks
                    WHERE case_id = ? AND state IN ('ready', 'running', 'waiting', 'paused', 'blocked')
                      AND kind <> 'group_chat' AND json_extract(record, '$.recipient') = ?
                    ORDER BY state = 'running' DESC, rowid DESC LIMIT 1
                """, (case.id, role_id)).fetchone()
    scope = ChatScope(workspace_id, conversation.id, conversation.audience, caller.persona.id, role_id,
                      "", "", "", clock.run_id, clock.context_epoch, clock.version, "",
                      checkpoint.case_id if checkpoint else None, checkpoint.asset_id if checkpoint else asset_id, sources, 0)
    preferences = private_preferences(db, workspace_id, role_id, caller.persona.id) if conversation.audience != "workspace" else []
    snapshots = snapshot_profile_grants(db, scope, conversation, task)
    portfolio = task and task["kind"] == "group_chat" and db.execute(
        "SELECT 1 FROM portfolio_records WHERE task_id = ?", (task["id"],),
    ).fetchone()
    chat_tools = [*ChatReads(path, scope, lambda: None, portfolio=bool(portfolio), snapshots=bool(snapshots)).operations,
                  *([] if preferences or portfolio else ["consult_peer"])]
    playbooks = [document(name, playbook_text(name)) for name in PLAYBOOKS]
    if role_id != "farm_manager":
        playbooks.append(document("inspection", (SOULS / role_id / "inspection.md").read_text(encoding="utf-8")))
    current = task_profile(task, sources, chat_tools) if task else None
    outcome = db.execute("SELECT outcome FROM role_memory_outcomes WHERE case_id = ? AND role_id = ?",
                         (checkpoint.case_id, role_id)).fetchone() if checkpoint else None
    return AgentProfile(
        role_id=role_id, label=charter["label"], audience=conversation.audience,
        run_id=clock.run_id, context_epoch=clock.context_epoch,
        soul=document("soul", (SOULS / role_id / "soul.md").read_text(encoding="utf-8")),
        playbooks=playbooks, source_ids=sorted(sources), tools=chat_tools, snapshot_grants=snapshots,
        limits=ProfileLimits(
            config_revision=limits.config_stamp, root_turns=limits.root_turns, root_tools=limits.root_tools,
            root_seconds=limits.root_seconds, request_seconds=limits.request_seconds,
            inactivity_seconds=limits.inactivity_seconds, input_budget=limits.input_budget, case_starts=limits.case_starts,
            case_turns=limits.case_turns, case_tools=limits.case_tools, case_microusd=limits.case_microusd,
            workspace_microusd=limits.workspace_microusd,
            consultation_depth=MAX_DEPTH, consultation_starts=MAX_CONSULTATIONS, consultation_turns=CHILD_TURNS,
            consultation_seconds=CHILD_SECONDS,
            stop_control="Stop in the active conversation or case. A stop cancels pending descendants.",
        ),
        current_task=current,
        checkpoint=checkpoint,
        consultations=[task_profile(peer, sources, ()) for peer in peer_rows],
        learning_outcome=outcome["outcome"] if outcome else None,
        memory=RoleMemory(facts=facts(db, workspace_id, role_id, sources,
                                     asset_id=checkpoint.asset_id if checkpoint else None),
                          usage=usage(db, workspace_id, role_id) if "synthetic-telemetry" in sources
                          else MemoryUsage(entries=0, bytes=0, full_cases=0), private_preferences=preferences,
                          private_bytes=private_usage(preferences)),
    )


def task_profile(task, sources, chat_tools):
    record = loads(task["record"])
    kind = task["kind"]
    tools = {
        "group_chat": chat_tools, "decision": MANAGER_TOOLS, "diagnostic": PLATFORM_TOOLS,
        "inspection_order": ["request_inspection"],
        "inspection_interpretation": ["read_inspection_evidence"],
        "inspection_synthesis": ["read_inspection_evidence"],
    }.get(kind, ())
    permitted = set(record.get("source_ids") or sources) & sources
    # For separate case work, this profile exposes the scoped tool family.
    # The task runtime additionally checks its exact contract and remaining allowance.
    return ProfileTask(id=task["id"], kind=kind, state=task["state"], deadline=task["deadline"],
                       tools=list(tools), source_ids=sorted(permitted))


def snapshot_profile_grants(db, scope, conversation, task):
    if task and task["kind"] == "group_chat" and task["state"] == "running":
        receipts = db.execute("""
            SELECT * FROM snapshot_run_receipts WHERE root_id = ? AND role = ? ORDER BY source_id, asset_id
        """, (task["id"], scope.agent_id))
        return [ProfileSnapshotGrant(source_id=row["source_id"], asset_id=row["asset_id"],
                                     configuration_revision=row["configuration_revision"])
                for row in receipts if receipt_is_current(db, scope.workspace_id, row)]
    identities = [member.id for member in conversation.members if member.kind == "human"]
    asset_id = (task["asset_id"] or scope.asset_id) if task and task["kind"] == "group_chat" else scope.asset_id
    return [ProfileSnapshotGrant(source_id=source, asset_id=asset, configuration_revision=revision)
            for (source, asset, role, revision, _), _ in snapshot_scope_grants(
                db, scope.workspace_id, scope.agent_id, identities, asset_id,
            ) if role == scope.agent_id]
