from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, PlainTextResponse

from .agent_profiles import AgentProfile, profile
from .agent_settings import AgentSettings, SettingsEdit, read_settings, save_settings
from .connector_contracts import ImportedObservation
from .case_steering import SteeringRefusal
from .connector_reads import exact as exact_snapshot_evidence
from .contracts import ApiError
from .custom_mcp_contracts import MCPEvidence
from .custom_mcp_reads import EVIDENCE_PREFIX, exact as exact_mcp_evidence
from .supabase_contracts import EVIDENCE_PREFIX as SUPABASE_EVIDENCE
from .supabase_reads import exact as exact_supabase_evidence
from .demo import FarmReadScope
from .inspection_import_store import exact as exact_import_artifact
from .operations_contracts import ChatPage, ChatTask, Identifier, MessageAccepted, MessageCommand
from .operations_store import ChatError, accept, page, private_artifact
from .operations_tasks import stop
from .peer_contracts import AgentID
from .replay import read_clock, site_for_replay
from .seed import FARM_ID
from .storage import connect
from .steering_contracts import SteeringError


def operations_router(replay, persona_scope, link_case, runtime):
    router = APIRouter(prefix="/api", responses={
        status: {"model": ApiError} for status in (403, 404, 409)
    })

    @router.get("/agents/{role_id}/settings")
    def get_settings(role_id: AgentID, response: Response,
                     scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> AgentSettings:
        response.headers["Cache-Control"] = "no-store"
        with connect(replay.path) as db:
            return read_settings(db, scope.workspace_id, role_id)

    @router.patch("/agents/{role_id}/settings")
    def update_settings(role_id: AgentID, edit: SettingsEdit, response: Response,
                        scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> AgentSettings:
        response.headers["Cache-Control"] = "no-store"
        if scope.persona.role != "operator":
            raise HTTPException(403, "Select Operator Alice to change shared agent settings.")
        try:
            with connect(replay.path) as db, db:
                db.execute("BEGIN IMMEDIATE")
                return save_settings(db, scope.workspace_id, role_id, edit)
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from None

    @router.get("/agents/{role_id}/profile")
    def get_profile(role_id: AgentID, response: Response,
                    scope: Annotated[FarmReadScope, Depends(persona_scope)],
                    conversation_id: Identifier = "solar-operations", case_id: Identifier | None = None,
                    asset_id: Identifier = FARM_ID) -> AgentProfile:
        response.headers["Cache-Control"] = "no-store"
        try:
            with connect(replay.path) as db:
                db.execute("BEGIN")
                return profile(db, replay.path, read_clock(db, site_for_replay(db)), scope, role_id,
                               conversation_id, case_id, asset_id, runtime.limits)
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from None

    @router.get("/conversations/{conversation_id}/messages")
    def get_messages(
        conversation_id: str, response: Response, scope: Annotated[FarmReadScope, Depends(persona_scope)],
        before_message_id: str | None = None, limit: Annotated[int, Query(ge=1, le=50)] = 30,
        message_ids: Annotated[list[Identifier] | None, Query(min_length=1, max_length=30)] = None,
    ) -> ChatPage:
        if before_message_id is not None and message_ids is not None:
            raise HTTPException(422, "Use either a transcript cursor or specific message IDs.")
        response.headers["Cache-Control"] = "no-store"
        try:
            with connect(replay.path) as db:
                db.execute("BEGIN")
                return page(db, read_clock(db, site_for_replay(db)), scope, conversation_id, before_message_id, limit, message_ids)
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from None

    @router.post("/conversations/{conversation_id}/messages", status_code=202,
                 responses={409: {"model": ApiError | SteeringError}})
    def post_message(conversation_id: str, command: MessageCommand,
                     scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> MessageAccepted:
        if command.client_message_id.startswith("portfolio:"):
            raise HTTPException(422, "This message ID is reserved for portfolio activity.")
        try:
            return replay.case_transaction(lambda db, clock: accept(
                db, clock, scope, conversation_id, command, link_case,
            ))
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from None
        except SteeringRefusal as exc:
            raise HTTPException(exc.status, exc.error.model_dump(mode="json", exclude_none=True)) from None

    @router.get("/evidence/{artifact_id}/content", responses={200: {
        "model": ImportedObservation | MCPEvidence, "content": {
            "text/plain": {"schema": {"type": "string"}},
            "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
            "application/octet-stream": {"schema": {"type": "string", "format": "binary"}},
        },
    }})
    def get_evidence(artifact_id: Identifier, scope: Annotated[FarmReadScope, Depends(persona_scope)]):
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        with connect(replay.path) as db:
            db.execute("BEGIN")
            if artifact_id.startswith("snapshot-"):
                observation = exact_snapshot_evidence(db, scope, artifact_id)
                if observation:
                    return JSONResponse(observation.model_dump(mode="json"), headers=headers)
            if artifact_id.startswith(SUPABASE_EVIDENCE):
                record = exact_supabase_evidence(db, scope.workspace_id, scope.persona.id, artifact_id)
                if record:
                    return JSONResponse(record, headers=headers)
            if artifact_id.startswith(EVIDENCE_PREFIX):
                observation = exact_mcp_evidence(db, scope.workspace_id, scope.persona.id, artifact_id)
                if observation:
                    return Response(observation["record"], media_type="application/json", headers=headers)
            if artifact_id.startswith("img_"):
                imported = exact_import_artifact(db, scope, artifact_id)
                if imported:
                    return Response(imported["pixels"], media_type=imported["media_type"], headers=headers)
            artifact = private_artifact(db, artifact_id, scope.workspace_id, scope.persona.id)
            if artifact:
                return PlainTextResponse(artifact["content"], headers=headers)
        raise HTTPException(404, "Evidence unavailable for this demo persona and replay.")

    @router.post("/conversations/{conversation_id}/tasks/{task_id}/stop")
    async def stop_reply(conversation_id: str, task_id: str,
                         scope: Annotated[FarmReadScope, Depends(persona_scope)]) -> ChatTask:
        try:
            result = await run_in_threadpool(replay.case_transaction, lambda db, clock: stop(
                db, clock, scope, conversation_id, task_id,
            ), stop_skip=True)
        except ChatError as exc:
            raise HTTPException(exc.status, str(exc)) from None
        runtime.cancel_stale()
        return result

    return router
