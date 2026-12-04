import type { CaseSummary } from './api';

export const caseStages: Record<CaseSummary['stage'], string> = {
  triage: 'Triage',
  investigating: 'Investigating',
  decision_ready: 'Decision ready',
  awaiting_work: 'Awaiting work',
  work_in_progress: 'Work in progress',
  awaiting_verification: 'Awaiting verification',
  resolved: 'Resolved',
  closed_unresolved: 'Closed unresolved',
};

export const evidenceQuality: Record<CaseSummary['evidence_quality'], string> = {
  usable: 'Usable evidence',
  stale: 'Stale evidence',
  missing: 'Missing evidence',
  incomplete: 'Incomplete evidence',
  inconclusive: 'Inconclusive evidence',
};

// Platform state names (manual §1.5). Task completed, anomaly closed and incident resolved are
// different facts, so every badge names its object: "Task · Completed", never a bare "Done".

type Labels = Record<string, string>;

export const incidentStatuses: Labels = {
  open: 'Open', investigating: 'Investigating', awaiting_field: 'Awaiting field work',
  awaiting_approval: 'Awaiting approval', in_progress: 'In progress', resolved: 'Resolved', closed: 'Closed',
};
export const anomalyStatuses: Labels = { open: 'Open', closed: 'Closed' };
export const taskStatuses: Labels = {
  pending_approval: 'Pending approval', queued: 'Queued', in_progress: 'In progress',
  completed: 'Completed', failed: 'Failed', cancelled: 'Cancelled',
};
export const approvalStatuses: Labels = { pending: 'Pending', approved: 'Approved', rejected: 'Rejected', expired: 'Expired' };
export const commandStatuses: Labels = {
  pending_approval: 'Pending approval', applied: 'Applied', verified: 'Verified', failed: 'Failed', rejected: 'Rejected',
};
export const ticketStatuses: Labels = {
  submitted: 'Submitted', needs_evidence: 'Needs evidence', visit_scheduled: 'Visit scheduled',
  technician_arrived: 'Technician arrived', closed: 'Closed',
};
export const isolationStatuses: Labels = {
  pending_approval: 'Pending approval', active: 'Active', rejected: 'Rejected', completed: 'Completed', expired: 'Expired',
};

/** Incidents that still need work; resolved and closed are final. */
export const finalIncident = (status: string) => status === 'resolved' || status === 'closed';

/** Platform roles as the team names them. */
export const platformRoles: Labels = {
  pe: 'Platform Engineer', ops: 'Field Ops Manager', mgr: 'Farm Manager', human: 'Operator', platform: 'Platform',
};
