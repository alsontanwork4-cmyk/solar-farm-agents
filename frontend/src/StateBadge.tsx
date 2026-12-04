import { formatState } from './vsfFormat';

/** How loudly a state reads: attention for waiting on a decision, danger for a failure, quiet for routine completion. */
const tones: Record<string, 'attention' | 'danger' | 'live' | 'quiet'> = {
  pending: 'attention', pending_approval: 'attention', awaiting_approval: 'attention', needs_evidence: 'attention',
  failed: 'danger', rejected: 'danger', expired: 'danger',
  in_progress: 'live', active: 'live', investigating: 'live', technician_arrived: 'live',
  completed: 'quiet', resolved: 'quiet', closed: 'quiet', approved: 'quiet', applied: 'quiet', verified: 'quiet', cancelled: 'quiet',
};

/**
 * A state badge that names its object ("Task · Completed", "Incident · Open"), so a task's, an
 * anomaly's and an incident's states are never read as one (manual §1.5). Null is "unknown".
 */
export function StateBadge({ object, labels, value }: { object: string; labels: Record<string, string>; value: string | null | undefined }) {
  const label = value ? labels[value] ?? formatState(value) : 'unknown';
  return <span className="state-badge" data-tone={value ? tones[value] ?? 'open' : 'unknown'}>{object} · {label}</span>;
}
