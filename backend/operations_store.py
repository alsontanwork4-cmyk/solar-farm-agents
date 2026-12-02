"""Membership and message persistence for the shared operations group."""

from datetime import UTC, datetime
from uuid import uuid4

from .demo import INSPECTION_TASK
from .operations_access import SCHEMA as ACCESS_SCHEMA, permitted_sources_sql
from .operations_contracts import (
    ChatEvent, ChatMessage, ChatPage, ChatTask, ChatTurn, GroupMember, MessageAccepted, OperationsGroup,
)
from .platform_ledger import observed
from .portfolio_scope import shared_sources_sql
from .seed import WORKSPACE_ID
from .storage import connect

GROUP_ID = "solar-operations"
CHAT_KIND = "group_chat"
CHAT_SOURCE = "operations-group"

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    workspace_id TEXT NOT NULL REFERENCES demo_workspace(id),
    id TEXT NOT NULL,
    label TEXT NOT NULL,
    audience TEXT NOT NULL,
    PRIMARY KEY (workspace_id, id)
);
CREATE TABLE IF NOT EXISTS conversation_members (
    workspace_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    member_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('human', 'agent')),
    PRIMARY KEY (workspace_id, conversation_id, member_id),
    FOREIGN KEY (workspace_id, conversation_id) REFERENCES conversations(workspace_id, id)
);
CREATE TABLE IF NOT EXISTS conversation_turns (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    conversation_id TEXT NOT NULL,
    caller_id TEXT NOT NULL,
    client_message_id TEXT NOT NULL,
    recipient_id TEXT NOT NULL,
    audience TEXT NOT NULL,
    run_id TEXT NOT NULL,
    context_epoch INTEGER NOT NULL,
    replay_version INTEGER NOT NULL,
    task_id TEXT NOT NULL REFERENCES case_tasks(id),
    command TEXT NOT NULL,
    accepted TEXT NOT NULL,
    request TEXT NOT NULL,
    reply TEXT,
    correction_open INTEGER NOT NULL,
    resolved_by TEXT,
    revision INTEGER NOT NULL DEFAULT 0,
    UNIQUE (workspace_id, conversation_id, caller_id, client_message_id),
    FOREIGN KEY (workspace_id, conversation_id) REFERENCES conversations(workspace_id, id)
);
CREATE INDEX IF NOT EXISTS conversation_context ON conversation_turns
    (workspace_id, conversation_id, audience, run_id, context_epoch, recipient_id);
CREATE INDEX IF NOT EXISTS conversation_task ON conversation_turns(task_id);
"""


class ChatError(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status


def initialize(path):
    with connect(path) as db:
        db.executescript(SCHEMA + ACCESS_SCHEMA)
        with db:
            db.execute("INSERT OR IGNORE INTO conversations VALUES (?, ?, 'Solar Operations', 'workspace')",
                       (WORKSPACE_ID, GROUP_ID))
            db.execute("""
                INSERT OR IGNORE INTO conversation_members
                SELECT workspace_id, ?, id, 'human' FROM demo_personas WHERE workspace_id = ?
            """, (GROUP_ID, WORKSPACE_ID))
            db.execute("""
                INSERT OR IGNORE INTO conversation_members
                SELECT ?, ?, id, 'agent' FROM agent_roles
                WHERE id IN ('farm_manager', 'platform_engineer', 'field_ops_manager') ORDER BY rowid
            """, (WORKSPACE_ID, GROUP_ID))
            db.execute("""
                INSERT OR IGNORE INTO demo_grants
                SELECT workspace_id, role, ?, ? FROM demo_personas WHERE workspace_id = ?
            """, (INSPECTION_TASK, CHAT_SOURCE, WORKSPACE_ID))


def list_groups(db, workspace_id, caller_id):
    groups = db.execute("""
        SELECT c.* FROM conversations c JOIN conversation_members m
            ON m.workspace_id = c.workspace_id AND m.conversation_id = c.id
        WHERE c.workspace_id = ? AND m.member_id = ? AND m.kind = 'human'
    """, (workspace_id, caller_id))
    return [OperationsGroup(id=group["id"], label=group["label"], audience=group["audience"], members=[
        GroupMember(**dict(member)) for member in db.execute("""
            SELECT m.member_id AS id, coalesce(p.label, r.label) AS label, m.kind
            FROM conversation_members m
            LEFT JOIN demo_personas p ON m.kind = 'human' AND p.id = m.member_id AND p.workspace_id = m.workspace_id
            LEFT JOIN agent_roles r ON m.kind = 'agent' AND r.id = m.member_id
            WHERE m.workspace_id = ? AND m.conversation_id = ? ORDER BY m.rowid
        """, (workspace_id, group["id"]))
    ]) for group in groups]


def require_group(db, scope, conversation_id):
    group = next((group for group in list_groups(db, scope.workspace_id, scope.persona.id)
                  if group.id == conversation_id), None)
    if group is None or not scope.allows(scope.workspace_id, CHAT_SOURCE):
        raise ChatError(404, "Conversation unavailable for this demo persona.")
    return group


def accept(db, clock, scope, conversation_id, command, link_case):
    group = require_group(db, scope, conversation_id)
    payload = command.model_dump_json()
    caller = scope.persona.id
    prior = db.execute("""
        SELECT command, accepted FROM conversation_turns
        WHERE workspace_id = ? AND conversation_id = ? AND caller_id = ? AND client_message_id = ?
    """, (scope.workspace_id, group.id, caller, command.client_message_id)).fetchone()
    if prior:
        if prior["command"] != payload:
            raise ChatError(409, "This client message ID already identifies a different request.")
        return MessageAccepted.model_validate_json(prior["accepted"])
    if command.context_epoch != clock.context_epoch:
        raise ChatError(409, "The replay changed. Review your message before submitting it to the current replay.")

    if not set(command.mentions) <= {member.id for member in group.members if member.kind == "agent"}:
        raise ChatError(422, "Mention an agent who belongs to Solar Operations.")
    now = datetime.now(UTC)
    message = ChatMessage(
        id=f"msg_{uuid4().hex}", actor_id=caller, actor_kind="human", text=command.text,
        farm_time=clock.farm_time, wall_time=now, client_message_id=command.client_message_id,
        mentions=command.mentions, correction=command.correction, resolves=command.resolves,
    )
    case, existing_task = link_case(db, clock, scope, command, message.id)
    recipient = existing_task.recipient if existing_task else (
        command.mentions[0] if len(command.mentions) == 1 else "farm_manager"
    )
    consultation = "unavailable" if len(command.mentions) > 1 else None
    for resolved in command.resolves:
        cleared = db.execute("""
            UPDATE conversation_turns SET correction_open = 0, resolved_by = ?
            WHERE id = ? AND workspace_id = ? AND conversation_id = ? AND audience = ?
                AND run_id = ? AND context_epoch = ? AND recipient_id = ? AND caller_id = ?
                AND correction_open = 1
        """, (message.id, resolved, scope.workspace_id, group.id, group.audience, clock.run_id, clock.context_epoch,
              recipient, caller)).rowcount
        if not cleared:
            raise ChatError(422, "Select an unresolved correction you authored for this role and replay.")
    if existing_task:
        task_id = existing_task.id
    else:
        task = ChatTask(
            id=f"chat_{uuid4().hex}", caller_id=caller, recipient_id=recipient, state="ready",
            purpose="discussion" if consultation else "conversation",
        )
        task_id = task.id
        db.execute("INSERT INTO case_tasks VALUES (?, NULL, ?, ?, ?)",
                   (task_id, CHAT_KIND, task.state, task.model_dump_json()))
    receipt = MessageAccepted(
        client_message_id=command.client_message_id, message_id=message.id, task_id=task_id,
        recipient_id=recipient, consultation=consultation, case_id=case.id if case else None,
        case_asset_id=case.asset_id if case else None, context_epoch=clock.context_epoch,
        case_task_recipient_id=existing_task.recipient if existing_task else None,
    )
    db.execute("""
        INSERT INTO conversation_turns (
            id, workspace_id, conversation_id, caller_id, client_message_id, recipient_id, audience,
            run_id, context_epoch, replay_version, task_id, command, accepted, request, correction_open
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (message.id, scope.workspace_id, group.id, caller, command.client_message_id, recipient,
          group.audience, clock.run_id, clock.context_epoch, clock.version, task_id, payload,
          receipt.model_dump_json(), message.model_dump_json(), command.correction))
    publish(db, clock, receipt.message_id, caller, message=message, task=None if existing_task else task)
    return receipt


def publish(db, clock, message_id, actor_id, *, message=None, task=None, tools=()):
    row = db.execute("""
        UPDATE conversation_turns SET revision = revision + 1 WHERE id = ?
        RETURNING workspace_id, conversation_id, audience, run_id, context_epoch, task_id, revision
    """, (message_id,)).fetchone()
    revision = db.execute("""
        UPDATE farm_state SET revision = revision + 1 WHERE workspace_id = ? RETURNING revision
    """, (row["workspace_id"],)).fetchone()[0]
    payload = ChatEvent(
        conversation_id=row["conversation_id"], run_id=row["run_id"], context_epoch=row["context_epoch"],
        message_id=message_id, task_id=row["task_id"], actor_id=actor_id, message=message, task=task, tools=list(tools),
    )
    db.execute("""
        INSERT INTO farm_events (
            workspace_id, kind, audience, source_id, entity_id, entity_revision, workspace_revision,
            farm_time, wall_time, payload
        ) VALUES (?, 'conversation.activity', ?, ?, ?, ?, ?, ?, ?, ?)
    """, (row["workspace_id"], row["audience"], CHAT_SOURCE, message_id, row["revision"], revision,
          clock.farm_time.isoformat(), datetime.now(UTC).isoformat(), payload.model_dump_json(exclude_none=True)))


def page(db, clock, scope, conversation_id, before, limit, message_ids):
    group = require_group(db, scope, conversation_id)
    where = "c.workspace_id = ? AND c.conversation_id = ? AND c.audience = ? AND c.run_id = ? AND c.context_epoch = ?"
    where += """ AND (NOT EXISTS (SELECT 1 FROM portfolio_records p WHERE p.task_id = c.task_id) OR """
    where += shared_sources_sql("c.workspace_id", "c.conversation_id") + ") AND "
    where += permitted_sources_sql("c.id", "c.workspace_id", "c.conversation_id")
    params = (scope.workspace_id, group.id, group.audience, clock.run_id, clock.context_epoch)
    if message_ids is not None:
        where += " AND c.id IN (" + ", ".join("?" for _ in message_ids) + ")"
        params += tuple(message_ids)
        limit = len(message_ids)
    elif before:
        anchor = db.execute(f"SELECT rowid FROM conversation_turns c WHERE {where} AND c.id = ?",
                            (*params, before)).fetchone()
        if not anchor:
            raise ChatError(404, "Transcript cursor unavailable in this replay.")
        where += " AND c.rowid < ?"
        params += (anchor[0],)
    rows = db.execute(f"""
        SELECT c.*, t.kind, t.record AS task FROM conversation_turns c JOIN case_tasks t ON t.id = c.task_id
        WHERE {where} ORDER BY c.rowid DESC LIMIT ?
    """, (*params, limit + 1)).fetchall()
    return ChatPage(
        context_epoch=clock.context_epoch,
        turns=[ChatTurn(
            accepted=MessageAccepted.model_validate_json(row["accepted"]),
            request=ChatMessage.model_validate_json(row["request"]),
            reply=ChatMessage.model_validate_json(row["reply"]) if row["reply"] else None,
            task=ChatTask.model_validate_json(row["task"]) if row["kind"] == CHAT_KIND else None,
            runtime_observed=observed(db, row["task_id"]) if row["kind"] == CHAT_KIND else None,
            unresolved_correction=bool(row["correction_open"]),
            revision=row["revision"],
        ) for row in reversed(rows[:limit])],
        next_before_message_id=rows[limit - 1]["id"] if len(rows) > limit else None,
    )
