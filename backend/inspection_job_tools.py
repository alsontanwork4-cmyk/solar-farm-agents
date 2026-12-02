import base64
import json
from datetime import datetime
from hashlib import sha256
from time import monotonic

from mcp.types import CallToolResult, ImageContent, TextContent, Tool, ToolAnnotations
from pydantic import ValidationError

from .inspection_capture import CaptureMissing
from .inspection_claims import claim_scopes
from .inspection_jobs import InspectionRefusal, assignment_job, load_assignment, reserve_job
from .inspection_jobs_contracts import InspectionEvidenceQuery, InspectionJobQuery, InspectionOrder
from .inspection_workflow import InspectionScope, require_active
from .platform_config import DiagnosisHalt

ORDER_OPERATIONS = {
    'request_inspection': (InspectionOrder, 'Reserve one quoted inspection unit for the active assignment.'),
    'get_job': (InspectionJobQuery, 'See the same-run status of the job this assignment just accepted.'),
}
RESULT_OPERATIONS = {
    'read_inspection_evidence': (InspectionEvidenceQuery, 'Read the finished job’s scoped observations and any selected pixels.'),
}


class InspectionTools:
    def __init__(self, replay, captures, scope: InspectionScope, active_deadline):
        self.replay = replay
        self.captures = captures
        self.scope = scope
        self.active_deadline = active_deadline
        self.operations = ORDER_OPERATIONS if scope.kind == 'inspection_order' else RESULT_OPERATIONS

    def list(self):
        return [Tool(name=name, description=description, inputSchema=contract.model_json_schema(),
                     annotations=ToolAnnotations(readOnlyHint=name != 'request_inspection', destructiveHint=False,
                                                 openWorldHint=False))
                for name, (contract, description) in self.operations.items()]

    def call(self, name, arguments):
        try:
            if name not in self.operations:
                raise InspectionRefusal('out_of_scope', 'The inspection task does not grant this operation.')
            args = self.operations[name][0].model_validate(arguments)
            deadline = self.active_deadline()
            data, images = self.replay.case_transaction(lambda db, clock: self.execute(db, clock, name, args, deadline))
        except ValidationError:
            return reply(status='refused', code='invalid_arguments', detail='Use the exact inspection tool parameters.')
        except CaptureMissing:
            return reply(status='failed', code='missing_input', detail='Authorized inspection pixels were unavailable.')
        except (InspectionRefusal, DiagnosisHalt) as exc:
            available = getattr(exc, 'next_available', None)
            return reply(status='refused', code=exc.code, detail=str(exc),
                         next_available_at_farm=available.isoformat() if isinstance(available, datetime) else None)
        return reply(status='ok', data=data, images=images)

    def execute(self, db, clock, name, args, deadline):
        case = require_active(db, self.scope)
        if monotonic() >= deadline:
            raise DiagnosisHalt('timeout', 'The inspection step deadline expired.')
        assignment = load_assignment(db, self.scope.assignment_id)
        if name == 'request_inspection':
            if clock.version != self.scope.replay_version:
                raise DiagnosisHalt('superseded', 'The replay control revision changed before the order could be accepted.')
            job = reserve_job(db, clock, case, assignment, args)
            return {'job_id': job.id, 'status': 'waiting_for_event', 'due_at_farm': job.due_at_farm.isoformat()}, ()
        job = assignment_job(db, assignment.id)
        if name == 'get_job':
            if not job or job.id != args.job_id:
                raise InspectionRefusal('out_of_scope', 'The requested job is outside this assignment.')
            return {'job_id': job.id, 'status': 'waiting_for_event', 'due_at_farm': job.due_at_farm.isoformat()}, ()
        if not job or job.status != 'completed' or job.evidence is None:
            raise InspectionRefusal('missing_input', 'No completed job evidence is available to this task.')
        frames = self.selected_frames(job)
        return self.evidence_payload(job, frames), [
            ImageContent(type='image', mimeType=frame.media_type, data=base64.b64encode(frame.data).decode())
            for _, frame in frames
        ]

    def selected_frames(self, job):
        if self.scope.kind != 'inspection_interpretation' or not job or not job.evidence or not job.evidence.capture:
            return ()
        capture = job.evidence.capture
        return tuple(
            (view, self.captures.get_frame(self.scope.workspace_id, capture.capture_id, frame_id))
            for view in ('rgb_wide', 'ir_wide') if (frame_id := getattr(capture.views, view))
        )

    def evidence_payload(self, job, frames):
        if not job or not job.evidence:
            return None
        covered = set(job.evidence.covered_asset_ids)
        return {
            'job_id': job.id, 'target_id': job.target_id, 'test_type': job.quote.inspection_type,
            'evidence': job.evidence.model_dump(mode='json'),
            'images': [{'view': view, 'evidence_id': frame.id, 'sha256': sha256(frame.data).hexdigest(),
                        'byte_count': len(frame.data), 'media_type': frame.media_type} for view, frame in frames],
            'allowed_claim_assets': {kind: None if assets == covered else sorted(assets)
                                     for kind, assets in claim_scopes(job).items()},
        }


def reply(*, images=(), **payload):
    return CallToolResult(isError=payload['status'] != 'ok', content=[
        TextContent(type='text', text=json.dumps({'retryable': False, **payload}, separators=(',', ':'))), *images,
    ])
