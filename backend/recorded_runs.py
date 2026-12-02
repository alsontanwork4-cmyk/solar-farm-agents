import gzip
import json
import zlib
from collections.abc import Callable
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from starlette.datastructures import Headers, QueryParams

from .case_contracts import CaseDetail
from .contracts import ApiError, FarmEvent, FarmSnapshot
from .demo import FarmReadScope
from .inspection_jobs_contracts import InspectionCaseView, InspectionOption
from .seed import WORKSPACE_ID

EVIDENCE = Path(__file__).resolve().parents[1] / "docs" / "evidence"
INDEX = EVIDENCE / "sol12" / "recordings.v1.json"


class RecordingSummary(BaseModel):
    id: str
    title: str
    provider: Literal["cli-proxy"]
    source_revision: str | None
    outcome: str


class RecordedArtifact(BaseModel):
    id: str
    kind: Literal["case_ledger", "events", "image", "public_history", "sdk_spans", "capture_metadata"]
    sha256: str
    provenance: str


class RecordedWork(InspectionCaseView):
    # Earlier ledgers did not retain the live options form.
    options: list[InspectionOption] = Field(default_factory=list)


class RecordedLedger(BaseModel):
    detail: CaseDetail
    work: RecordedWork


class RecordedRun(RecordingSummary):
    manifest_version: Literal[1]
    source_versions: dict[str, str]
    limitations: list[str]
    artifacts: list[RecordedArtifact]
    map: list[FarmSnapshot]
    ledger: RecordedLedger
    events: list[FarmEvent]


class StoredArtifact(RecordedArtifact):
    model_config = ConfigDict(extra="forbid", frozen=True)
    path: str


class StoredRecording(RecordingSummary):
    model_config = ConfigDict(extra="forbid", frozen=True)
    source_versions: dict[str, str]
    limitations: list[str]
    artifacts: list[StoredArtifact]
    topology_path: str | None = None
    topology_sha256: str | None = None


class RecordingIndex(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    manifest_version: Literal[1]
    topology_path: str
    topology_sha256: str
    runs: list[StoredRecording]


class PublicHistory(BaseModel):
    run_id: str
    pre_effect_id: str
    frames: list[dict]


class SdkSpans(BaseModel):
    sdk: Literal["openai-agents"]
    traces: dict[str, dict]
    spans: dict[str, dict]


class CaptureMetadata(BaseModel):
    source_revision: str
    outcome: str
    clock: str
    clock_start_tick: int
    clock_last_observed_tick: int
    wait_wall_seconds: float


TOPOLOGY = TypeAdapter(Annotated[list[FarmSnapshot], Field(min_length=1)])
JSON_ARTIFACTS = {
    "case_ledger": TypeAdapter(RecordedLedger),
    "events": TypeAdapter(list[FarmEvent]),
    "public_history": TypeAdapter(PublicHistory),
    "sdk_spans": TypeAdapter(SdkSpans),
    "capture_metadata": TypeAdapter(CaptureMetadata),
}


class ReadOnlyRecordedContext:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (scope["type"] == "http" and scope["path"].startswith("/api/")
                and scope["method"] not in {"GET", "HEAD", "OPTIONS"}
                and ("x-solar-recorded-run" in Headers(scope=scope)
                     or "recorded_run_id" in QueryParams(scope["query_string"]))):
            response = JSONResponse({"detail": "Recorded execution is read-only."}, status_code=409)
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def artifact_bytes(path: str, digest: str) -> bytes:
    # Paths come only from the checked-in recording inventory.
    source = (EVIDENCE / path).resolve()
    if not source.is_relative_to(EVIDENCE):
        raise HTTPException(503, "Recording artifact is outside the evidence store.")
    try:
        data = source.read_bytes()
    except OSError:
        raise HTTPException(503, "Recording artifact is unavailable.") from None
    if sha256(data).hexdigest() != digest:
        raise HTTPException(503, "Recording artifact failed its integrity check.")
    return data


def finite_number(number: str) -> float:
    value = float(number)
    if not isfinite(value):
        raise ValueError("Non-finite archive number.")
    return value


def archive_json(data: bytes, schema: TypeAdapter, *, compressed: bool = False):
    try:
        raw = gzip.decompress(data) if compressed else data
        schema.validate_json(raw, strict=True)
        # Check the wire format without filling defaults or changing timestamps.
        return json.loads(raw, parse_float=finite_number, parse_constant=finite_number)
    except (ValueError, OSError, EOFError, zlib.error):
        raise HTTPException(503, "Recording artifact is unavailable.") from None


def read_artifact(artifact: StoredArtifact):
    return archive_json(artifact_bytes(artifact.path, artifact.sha256), JSON_ARTIFACTS[artifact.kind],
                        compressed=artifact.path.endswith(".gz"))


def read_events(run: StoredRecording):
    artifact = next((row for row in run.artifacts if row.kind == "events"), None)
    return read_artifact(artifact) if artifact else []


def recording_router(inspection_scope: Callable[..., FarmReadScope]) -> APIRouter:
    router = APIRouter(prefix="/api/recorded-runs",
                       responses={503: {"model": ApiError, "description": "Recording archive unavailable"}})

    def recording_scope(scope: Annotated[FarmReadScope, Depends(inspection_scope)]) -> FarmReadScope:
        # Each archived ledger includes inspection and resource receipts.
        required = ("farm-topology", "synthetic-telemetry", "inspection-media", "field-resources")
        if not all(scope.allows(WORKSPACE_ID, source) for source in required):
            raise HTTPException(403, "Recorded runs are outside this demo persona's source scope.")
        return scope

    def recording_indexes() -> tuple[RecordingIndex, ...]:
        optional = [EVIDENCE / issue / "recordings.v1.json" for issue in ("sol13", "sol14", "sol15")]
        paths = (INDEX, *(path for path in optional if path.is_file()))
        try:
            indexes = tuple(RecordingIndex.model_validate_json(path.read_bytes()) for path in paths)
            ids = [run.id for index in indexes for run in index.runs]
            if len(set(ids)) != len(ids):
                raise ValueError("Duplicate recorded execution IDs")
            return indexes
        except (OSError, ValueError):
            raise HTTPException(503, "Recording inventory is unavailable.") from None

    def resolve_recording(
        run_id: str, _scope: Annotated[FarmReadScope, Depends(recording_scope)],
        indexes: Annotated[tuple[RecordingIndex, ...], Depends(recording_indexes)],
    ) -> tuple[RecordingIndex, StoredRecording]:
        for index in indexes:
            for run in index.runs:
                if run.id == run_id:
                    return index, run
        raise HTTPException(404, "Recorded run not found.")

    @router.get("", response_model=list[RecordingSummary])
    def list_recordings(
        _scope: Annotated[FarmReadScope, Depends(recording_scope)],
        indexes: Annotated[tuple[RecordingIndex, ...], Depends(recording_indexes)],
    ):
        return [run for index in indexes for run in index.runs]

    @router.get("/{run_id}", response_model=RecordedRun)
    def get_recording(recording: Annotated[tuple[RecordingIndex, StoredRecording], Depends(resolve_recording)]):
        index, run = recording
        if bool(run.topology_path) != bool(run.topology_sha256):
            raise HTTPException(503, "Recording topology is unavailable.")
        traces = [row for row in run.artifacts if row.kind == "case_ledger"]
        if len(traces) != 1:
            raise HTTPException(503, "Recording artifact is unavailable.")
        # Return the stored wire data. Defaults and timestamp normalization from
        # today's live contracts would change observations in older recordings.
        return JSONResponse({
            **run.model_dump(exclude={"artifacts", "topology_path", "topology_sha256"}),
            "manifest_version": index.manifest_version,
            "artifacts": [row.model_dump(exclude={"path"}) for row in run.artifacts],
            "map": archive_json(artifact_bytes(run.topology_path or index.topology_path,
                                               run.topology_sha256 or index.topology_sha256), TOPOLOGY),
            "ledger": read_artifact(traces[0]),
            "events": read_events(run),
        }, headers={"Cache-Control": "no-cache"})

    def validated_events(
        recording: Annotated[tuple[RecordingIndex, StoredRecording], Depends(resolve_recording)],
    ) -> list[dict]:
        return read_events(recording[1])

    @router.get("/{run_id}/events", response_class=EventSourceResponse, responses={200: {"model": FarmEvent}})
    def get_events(
        events: Annotated[list[dict], Depends(validated_events)],
        after: Annotated[int, Query(ge=0)] = 0,
        last_event_id: Annotated[int | None, Header(ge=0)] = None,
    ):
        cursor = after if last_event_id is None else last_event_id
        for event in events:
            if event["id"] > cursor:
                yield ServerSentEvent(event=event["kind"], id=str(event["id"]), raw_data=json.dumps(event))
        yield ServerSentEvent(comment="caught up")

    @router.get("/{run_id}/artifacts/{artifact_id}")
    def get_artifact(
        recording: Annotated[tuple[RecordingIndex, StoredRecording], Depends(resolve_recording)], artifact_id: str,
    ):
        for artifact in recording[1].artifacts:
            if artifact.id == artifact_id:
                media_type = {
                    ".gz": "application/gzip", ".json": "application/json", ".jpg": "image/jpeg",
                }.get(Path(artifact.path).suffix, "application/octet-stream")
                data = artifact_bytes(artifact.path, artifact.sha256)
                if artifact.kind in JSON_ARTIFACTS:
                    archive_json(data, JSON_ARTIFACTS[artifact.kind], compressed=artifact.path.endswith(".gz"))
                return Response(data, media_type=media_type,
                                headers={"ETag": f'"{artifact.sha256}"', "Cache-Control": "private, no-cache"})
        raise HTTPException(404, "Recorded artifact not found.")

    return router
