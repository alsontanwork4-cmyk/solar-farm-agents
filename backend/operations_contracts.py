from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from .platform_contracts import PlatformObserved, PlatformToolActivity

AgentID = Literal["farm_manager", "platform_engineer", "field_ops_manager"]
ChatState = Literal["ready", "running", "blocked", "done", "cancelled"]
Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9:_-]+$")]


class GroupMember(BaseModel):
    id: str
    label: str
    kind: Literal["human", "agent"]


class OperationsGroup(BaseModel):
    id: str
    label: str
    audience: Literal["workspace"] = "workspace"
    members: list[GroupMember]


class MessageCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_message_id: Identifier
    context_epoch: int = Field(ge=1)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16000)]
    mentions: list[AgentID] = Field(default_factory=list, max_length=3)
    intent: Literal["question", "investigate"] = "question"
    case_id: Identifier | None = None
    asset_id: Identifier | None = None
    correction: bool = False
    resolves: list[Identifier] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def validate_command(self):
        if len(set(self.mentions)) != len(self.mentions) or len(set(self.resolves)) != len(self.resolves):
            raise ValueError("Mention and correction IDs must be unique.")
        if self.intent == "investigate" and (not (self.case_id or self.asset_id) or self.correction or self.resolves):
            raise ValueError("An investigation requires a case or asset. Send corrections as a separate message.")
        if self.intent == "investigate" and self.mentions:
            raise ValueError("Use Question to address an agent. Investigate submits a case command.")
        return self


class ChatMessage(BaseModel):
    id: str
    actor_id: str
    actor_kind: Literal["human", "agent", "system"]
    text: str
    audience: Literal["workspace"] = "workspace"
    farm_time: datetime
    wall_time: datetime
    revision: int = 1
    client_message_id: str | None = None
    mentions: list[AgentID] = Field(default_factory=list)
    correction: bool = False
    resolves: list[str] = Field(default_factory=list)


class MessageAccepted(BaseModel):
    client_message_id: str
    message_id: str
    task_id: str
    recipient_id: AgentID
    consultation: Literal["unavailable"] | None = None
    case_id: str | None = None
    case_asset_id: str | None = None
    case_task_recipient_id: AgentID | None = None
    context_epoch: int

    @model_validator(mode="after")
    def identify_case_task_recipient(self):
        # Older stored receipts may label a case task as a chat reply.
        if self.case_task_recipient_id:
            self.recipient_id = self.case_task_recipient_id
            self.consultation = None
        return self


class ChatTask(BaseModel):
    id: str
    state: ChatState
    revision: int = 1
    caller_id: str
    recipient_id: AgentID
    role_revision: str | None = None
    source_ids: list[str] = Field(default_factory=list)
    purpose: Literal["conversation", "discussion"]
    deadline: datetime | None = None
    code: str | None = None
    detail: str | None = None
    stopped_by: str | None = None


class ChatTurn(BaseModel):
    accepted: MessageAccepted
    request: ChatMessage
    task: ChatTask | None = None
    reply: ChatMessage | None = None
    runtime_observed: PlatformObserved | None = None
    unresolved_correction: bool
    revision: int


class ChatPage(BaseModel):
    context_epoch: int
    turns: list[ChatTurn]
    next_before_message_id: str | None = None


class ChatEvent(BaseModel):
    conversation_id: str
    context_epoch: int
    run_id: str
    message_id: str
    task_id: str
    actor_id: str
    message: ChatMessage | None = None
    task: ChatTask | None = None
    tools: list[PlatformToolActivity] = Field(default_factory=list)
