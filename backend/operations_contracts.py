from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

from .case_contracts import CaseStage, TaskState
from .memory_corrections import MemoryAudit, MemoryCorrection
from .platform_contracts import PlatformObserved, PlatformToolActivity
from .steering_contracts import HumanInstruction, SteeringInput

from .peer_contracts import AgentID, AssigneeAccount, ConversationAudience, Identifier, PeerResult, PeerTask

from .inspection_contracts import ImageID
from .inspection_import_contracts import MAX_FRAMES

ChatState = Literal["ready", "running", "blocked", "done", "cancelled"]


class GroupMember(BaseModel):
    id: str
    label: str
    kind: Literal["human", "agent"]


class OperationsGroup(BaseModel):
    id: str
    label: str
    audience: ConversationAudience = "workspace"
    members: list[GroupMember]


class CrewReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available: StrictBool
    expected_revision: int | None = Field(default=None, ge=1, strict=True)


class OperationalFact(BaseModel):
    id: str
    run_id: str
    context_epoch: int
    farm_id: str
    resource_id: Literal["CREW-01"] = "CREW-01"
    statement: str
    available: bool
    reported_by: Literal["alice"] = "alice"
    status: Literal["operator_reported"] = "operator_reported"
    valid_from: datetime
    valid_until: datetime
    reported_at: datetime
    revision: int
    supersedes_id: str | None = None


class OperationalFactEvent(BaseModel):
    fact: OperationalFact


class MessageCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_message_id: Identifier
    context_epoch: int = Field(ge=1)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=16000)] | None = None
    mentions: list[AgentID] = Field(default_factory=list, max_length=3)
    intent: Literal["question", "investigate"] = "question"
    case_id: Identifier | None = None
    asset_id: Identifier | None = None
    correction: bool = False
    resolves: list[Identifier] = Field(default_factory=list, max_length=12)
    attachment: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)] | None = None
    crew_report: CrewReport | None = None
    steering: SteeringInput | None = None
    memory_correction: MemoryCorrection | None = None
    inspection_frame_ids: list[ImageID] = Field(default_factory=list, max_length=MAX_FRAMES)

    @model_validator(mode="after")
    def validate_command(self):
        if self.inspection_frame_ids and (
            len(set(self.inspection_frame_ids)) != len(self.inspection_frame_ids)
            or not (self.case_id or self.asset_id) or self.intent != "question"
            or self.steering or self.memory_correction or self.crew_report or self.attachment or self.correction or self.resolves
        ):
            raise ValueError("Select distinct inspection frames for a standalone Field Ops question on an asset or case.")
        if self.steering and (
            not (self.case_id or self.asset_id) or self.intent != "question" or self.mentions
            or self.correction or self.resolves or self.attachment is not None or self.crew_report or self.memory_correction
        ):
            raise ValueError("Send a standalone steering instruction for an existing case or asset.")
        if self.memory_correction:
            if (self.text is not None or self.crew_report or self.intent != "question" or self.case_id
                    or self.asset_id or self.correction or self.resolves or self.attachment is not None):
                raise ValueError("A memory correction is a separate structured chat command.")
        elif self.crew_report:
            if (self.text is not None or self.mentions or self.intent != "question" or self.case_id or self.asset_id
                    or self.correction or self.resolves or self.attachment is not None):
                raise ValueError("A confirmed crew report is a separate structured message.")
        elif self.text is None:
            raise ValueError("Enter a message or submit a structured crew report.")
        if len(set(self.mentions)) != len(self.mentions) or len(set(self.resolves)) != len(self.resolves):
            raise ValueError("Mention and correction IDs must be unique.")
        if self.intent == "investigate" and (not (self.case_id or self.asset_id) or self.correction or self.resolves):
            raise ValueError("An investigation requires a case or asset. Send corrections as a separate message.")
        if self.intent == "investigate" and self.mentions:
            raise ValueError("Use Question to address an agent. Investigate submits a case command.")
        return self


class PrivateArtifact(BaseModel):
    id: str
    case_id: str


class ChatMessage(BaseModel):
    id: str
    actor_id: str
    actor_kind: Literal["human", "agent"]
    text: str
    audience: ConversationAudience = "workspace"
    farm_time: datetime
    wall_time: datetime
    revision: int = 1
    client_message_id: str | None = None
    mentions: list[AgentID] = Field(default_factory=list)
    correction: bool = False
    resolves: list[str] = Field(default_factory=list)
    attachment: PrivateArtifact | None = None


class MessageAccepted(BaseModel):
    client_message_id: str
    message_id: str
    task_id: str
    recipient_id: AgentID
    consultation: Literal["available", "unavailable"] | None = None
    case_id: str | None = None
    case_asset_id: str | None = None
    case_task_recipient_id: AgentID | None = None
    context_epoch: int
    shared_fact: OperationalFact | None = None
    steering_instruction_id: str | None = None
    memory_correction: MemoryAudit | None = None
    memory_clarification: str | None = None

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
    checkpoint_invalidated_by: str | None = None


class CaseChatProgress(BaseModel):
    stage: CaseStage
    revision: int
    task_state: TaskState


class ChatTurn(BaseModel):
    accepted: MessageAccepted
    request: ChatMessage
    task: ChatTask | None = None
    reply: ChatMessage | None = None
    runtime_observed: PlatformObserved | None = None
    consultations: list[PeerResult] = Field(default_factory=list)
    case_progress: CaseChatProgress | None = None
    steering: HumanInstruction | None = None
    unresolved_correction: bool
    source_dependent: bool
    revision: int


class ChatPage(BaseModel):
    context_epoch: int
    turns: list[ChatTurn]
    next_before_message_id: str | None = None
    shared_facts: list[OperationalFact] = Field(default_factory=list)


class ChatEvent(BaseModel):
    conversation_id: str
    context_epoch: int
    run_id: str
    message_id: str
    task_id: str
    actor_id: str
    message: ChatMessage | None = None
    task: ChatTask | None = None
    consultation: PeerTask | None = None
    assignee_account: AssigneeAccount | None = None
    tools: list[PlatformToolActivity] = Field(default_factory=list)
