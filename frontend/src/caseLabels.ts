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
