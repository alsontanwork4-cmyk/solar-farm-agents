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
from .recovery_contracts import RecoveryDraft
from .recovery_platform import GET_RECOVERY_INPUTS, REGISTER_RECOVERY, register_proposal
from .recovery_store import RecoveryConflict

ORDER_OPERATIONS = {
    'request_inspection': (InspectionOrder, 'Reserve one quoted inspection unit for the active assignment.'),
    'get_job': (InspectionJobQuery, 'See the same-run status of the job this assignment just accepted.'),
}
RESULT_OPERATIONS = {
    'read_inspection_evidence': (InspectionEvidenceQuery, 'Read the finished job’s scoped observations and any selected pixels.'),
}


def recovery_reports(prior):
    if not prior or prior.disposition != 'scoped_observation':
        return False, None
    kinds = {claim.kind for claim in prior.claims}
    return ('surface_deposit_like' in kinds,
            prior if kinds & {'connector_seating', 'module_test_readings', 'inverter_test_readings', 'reference_difference'} else None)


def inspection_operations(kind, prepare_cleaning=False, electrical_report=None):
    if kind == 'inspection_order':
        return ORDER_OPERATIONS
    if kind == 'inspection_synthesis' and (prepare_cleaning or electrical_report):
        return {
            **RESULT_OPERATIONS,
            GET_RECOVERY_INPUTS: (InspectionEvidenceQuery, 'Read committed baseline, reference and follow-up drafts for the serviced boundary.'),
            REGISTER_RECOVERY: (RecoveryDraft, 'Preregister one exact draft returned by get_recovery_inputs.'),
        }
    return RESULT_OPERATIONS


class InspectionTools:
    def __init__(self, replay, captures, scope: InspectionScope, active_deadline, *, criteria=None, prepare_cleaning=False, electrical_report=None):
        self.replay = replay
        self.captures = captures
        self.scope = scope
        self.active_deadline = active_deadline
        self.operations = inspection_operations(scope.kind, prepare_cleaning, electrical_report)
        self.criteria = criteria
        self.drafts = ()
        self.electrical_report = electrical_report

    def list(self):
        return [Tool(name=name, description=description, inputSchema=contract.model_json_schema(),
                     annotations=ToolAnnotations(readOnlyHint=name not in ('request_inspection', REGISTER_RECOVERY), destructiveHint=False,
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
        except RecoveryConflict as exc:
            return reply(status='refused', code='recovery_contract_required', detail=str(exc))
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
            if job.recovery_problem:
                raise InspectionRefusal('unresolved_job', job.recovery_problem)
            return {'job_id': job.id, 'status': 'waiting_for_event', 'due_at_farm': job.due_at_farm.isoformat()}, ()
        job = assignment_job(db, assignment.id)
        if job and job.recovery_problem:
            raise InspectionRefusal('unresolved_job', job.recovery_problem)
        if name == 'get_job':
            if not job or job.id != args.job_id:
                raise InspectionRefusal('out_of_scope', 'The requested job is outside this assignment.')
            return {'job_id': job.id, 'status': 'waiting_for_event', 'due_at_farm': job.due_at_farm.isoformat()}, ()
        if not job or job.status != 'completed' or job.evidence is None:
            raise InspectionRefusal('missing_input', 'No completed job evidence is available to this task.')
        if name == GET_RECOVERY_INPUTS:
            from .cleaning_replay import cleaning_drafts
            from .replay import site_for_replay

            site = site_for_replay(db)
            if job.quote.inspection_type == 'sensor_check':
                from .sensor_recovery import recovery_drafts

                self.drafts = recovery_drafts(db, clock, case, self.criteria, job, self.electrical_report)
            elif self.electrical_report:
                from .inverter_replay import inverter_case, service_drafts
                from .string_fault_replay import repair_drafts

                build_drafts = service_drafts if inverter_case(db, case) else repair_drafts
                self.drafts = build_drafts(
                    db, site, clock, case, self.criteria, (job, self.electrical_report), consumer=self.scope.root_id,
                )
            else:
                self.drafts = cleaning_drafts(db, site, clock, case, job.evidence.capture,
                                              self.criteria, self.scope.task_id)
            return {'drafts': [draft.model_dump(mode='json') for draft in self.drafts]}, ()
        if name == REGISTER_RECOVERY:
            if args not in self.drafts:
                raise RecoveryConflict('Use an unchanged draft returned by the committed recovery input tool.')
            return register_proposal(db, self.scope, case, self.criteria, args), ()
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
        evidence = job.evidence.model_dump(mode='json')
        if job.evidence.reference_pairs:
            pairs = job.evidence.reference_pairs
            evidence['reference_pairs'] = [pair.model_dump(mode='json') for pair in pairs[-len(covered):]]
            evidence['reference_coverage'] = {
                target: {'eligible_minutes': sum(pair.qualified for pair in pairs if pair.target_id == target),
                         'captured_minutes': sum(pair.target_id == target for pair in pairs)}
                for target in sorted(covered)
            }
        return {
            'job_id': job.id, 'target_id': job.target_id, 'test_type': job.quote.inspection_type,
            'evidence': evidence,
            'images': [{'view': view, 'evidence_id': frame.id, 'sha256': sha256(frame.data).hexdigest(),
                        'byte_count': len(frame.data), 'media_type': frame.media_type} for view, frame in frames],
            'allowed_claim_assets': {kind: None if assets == covered else sorted(assets)
                                     for kind, assets in claim_scopes(job).items()},
        }


def reply(*, images=(), **payload):
    return CallToolResult(isError=payload['status'] != 'ok', content=[
        TextContent(type='text', text=json.dumps({'retryable': False, **payload}, separators=(',', ':'))), *images,
    ])
