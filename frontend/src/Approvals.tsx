import { ShieldCheck } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { vsf } from './api';
import type { VsfApproval, VsfCommand, VsfIncident, VsfIsolation, VsfTask } from './api';
import { approvalStatuses, commandStatuses, finalIncident, platformRoles, taskStatuses } from './caseLabels';
import { aborted, problem, useEventRevision } from './platformEvents';
import { IsolationItem } from './PlatformIncidents';
import { StateBadge } from './StateBadge';
import type { PlatformStream } from './useWorkspaceEvents';
import { formatMeasure, formatMoney, formatNumber, formatPlatformTime, formatState, platformTime, UNKNOWN } from './vsfFormat';

/** A pending approval expires 120 simulated minutes after it was created (manual §1.5). */
export const APPROVAL_TTL_MINUTES = 120;
const OPERATOR = 'alice';
const role = (id: string | null | undefined) => id ? platformRoles[id] ?? id : UNKNOWN;

function duration(minutes: number) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return hours ? `${hours} h${rest ? ` ${rest} min` : ''}` : `${rest} min`;
}

/** The expiry countdown in simulated time: platform "now" is the reply's as_of, never the wall clock. */
function expiry(createdAt: string, now: string | null) {
  const created = platformTime(createdAt);
  const clock = created
    ? `${String(Math.floor((created.minutes + APPROVAL_TTL_MINUTES) / 60) % 24).padStart(2, '0')}:${String((created.minutes + APPROVAL_TTL_MINUTES) % 60).padStart(2, '0')} ${created.zone}`
    : UNKNOWN;
  const remaining = now ? Math.round((Date.parse(createdAt) + APPROVAL_TTL_MINUTES * 60_000 - Date.parse(now)) / 60_000) : NaN;
  if (!Number.isFinite(remaining)) return { text: `Expires at ${clock}`, urgent: false };
  return remaining > 0
    ? { text: `Expires in ${duration(remaining)} · ${clock}`, urgent: remaining <= 30 }
    : { text: `Expiry reached · ${clock}`, urgent: true };
}

type Subject = { kind: 'command'; item: VsfCommand } | { kind: 'task'; item: VsfTask };

/** The task or command an approval is about, read by its own GET and re-read when `revision` moves. */
function useSubject(persona: string, approval: VsfApproval, revision: number) {
  const [subject, setSubject] = useState<Subject>();
  const { kind, id } = approval.subject;
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    const read: Promise<Subject | undefined> = kind === 'command'
      ? vsf.command(persona, id, signal).then(({ data }) => ({ kind: 'command', item: data }))
      : kind === 'task' ? vsf.task(persona, id, signal).then(({ data }) => ({ kind: 'task', item: data })) : Promise.resolve(undefined);
    read.then(setSubject).catch(() => {
      // The approval itself still renders; its subject line says unknown.
    });
    return () => controller.abort();
  }, [persona, kind, id, revision]);
  return subject;
}

/** What each choice does, from the subject's own fields. */
function consequences(subject: Subject | undefined) {
  if (subject?.kind === 'command') {
    const { params } = subject.item;
    const limit = typeof params.limit_kw === 'number' ? formatMeasure(params.limit_kw, 'kW', 0) : 'an unknown';
    const until = typeof params.until === 'string' ? formatPlatformTime(params.until) : UNKNOWN;
    return { approve: `applies a ${limit} plant power limit until ${until}.`, reject: 'leaves the plant without a limit.' };
  }
  if (subject?.kind === 'task') {
    const { item } = subject;
    return {
      approve: `queues ${formatState(item.type).toLowerCase()} of ${item.targets.length} ${item.targets.length === 1 ? 'string' : 'strings'}${item.asset_id ? ` with ${item.asset_id}` : ''}. Weather can still hold it in the queue.`,
      reject: 'cancels the task.',
    };
  }
  return undefined;
}

function PendingItem({ approval, now, persona, currency, onDecided }: {
  approval: VsfApproval;
  now: string | null;
  persona: string;
  currency: string | null | undefined;
  onDecided: (id: string) => void;
}) {
  const subject = useSubject(persona, approval, 0);
  const [busy, setBusy] = useState<'approve' | 'reject'>();
  const [error, setError] = useState<string>();
  const due = expiry(approval.created_at, now);
  const effects = consequences(subject);
  const routed = approval.approver_role !== 'mgr';
  const payback = approval.benefit?.payback_days;

  async function decide(decision: 'approve' | 'reject') {
    setBusy(decision);
    setError(undefined);
    try {
      await vsf.decideApproval(persona, approval.approval_id, { decision });
      onDecided(approval.approval_id);
    } catch (reason) {
      setError(problem(reason, 'The platform did not record the decision.'));
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <article className="approval-item" aria-label={`Approval ${approval.approval_id}`} data-urgent={due.urgent || undefined}>
      <div className="linked-head">
        <strong>{formatState(approval.subject.kind)} {approval.subject.id} <code>{approval.approval_id}</code></strong>
        <StateBadge object="Approval" labels={approvalStatuses} value={approval.status} />
      </div>
      <p className="linked-meta">Requested by {role(approval.requested_by)}{approval.incident_id && ` · ${approval.incident_id}`}</p>
      {subject && 'reason' in subject.item && typeof subject.item.reason === 'string' && <p className="linked-note">{subject.item.reason}</p>}
      <dl className="linked-facts">
        <div><dt>Cost</dt><dd>{formatMoney(approval.cost, currency)}</dd></div>
        <div><dt>Projected 30-day benefit</dt><dd>{formatMoney(approval.benefit?.projected_30d_benefit, currency)}</dd></div>
        {payback != null && <div><dt>Payback</dt><dd>{formatNumber(payback)} days</dd></div>}
        <div><dt>Expiry</dt><dd data-urgent={due.urgent || undefined}>{due.text}</dd></div>
      </dl>
      {effects && <ul className="approval-effects">
        <li><strong>Approve</strong> {effects.approve}</li>
        <li><strong>Reject</strong> {effects.reject}</li>
      </ul>}
      {routed && persona === OPERATOR && <div className="approval-actions">
        <button type="button" className="approval-approve" disabled={!!busy} onClick={() => void decide('approve')}>
          {busy === 'approve' ? 'Approving…' : 'Approve'}</button>
        <button type="button" className="approval-reject" disabled={!!busy} onClick={() => void decide('reject')}>
          {busy === 'reject' ? 'Rejecting…' : 'Reject'}</button>
      </div>}
      {routed && persona !== OPERATOR && <p className="linked-note">Only Operator Alice can approve or reject this.</p>}
      {!routed && <p className="linked-note">The Farm Manager decides: cost is within RM 300 and the 30-day benefit covers it.</p>}
      {error && <p role="alert" className="case-problem">{error}</p>}
    </article>
  );
}

/** An approval that left the pending list in this session, with its subject's resulting state. */
function DecidedItem({ id, persona, stream }: { id: string; persona: string; stream: PlatformStream }) {
  const approvalRevision = useEventRevision(stream, (event) => event.type.startsWith('approval.'));
  const subjectRevision = useEventRevision(stream, (event) => event.type.startsWith('command.') || event.type.startsWith('task.'));
  const [approval, setApproval] = useState<VsfApproval>();
  useEffect(() => {
    const controller = new AbortController();
    vsf.approval(persona, id, controller.signal).then(({ data }) => setApproval(data)).catch(() => undefined);
    return () => controller.abort();
  }, [persona, id, approvalRevision]);
  return approval ? <DecidedBody approval={approval} persona={persona} revision={subjectRevision + approvalRevision} />
    : <p className="timeline-empty">Loading {id}…</p>;
}

function DecidedBody({ approval, persona, revision }: { approval: VsfApproval; persona: string; revision: number }) {
  const subject = useSubject(persona, approval, revision);
  const decision = approval.decision;
  return (
    <article className="approval-item" aria-label={`Approval ${approval.approval_id}`} data-decided="true">
      <div className="linked-head">
        <strong>{formatState(approval.subject.kind)} {approval.subject.id} <code>{approval.approval_id}</code></strong>
      </div>
      <div className="badge-row">
        <StateBadge object="Approval" labels={approvalStatuses} value={approval.status} />
        {subject?.kind === 'command' && <StateBadge object="Command" labels={commandStatuses} value={subject.item.status} />}
        {subject?.kind === 'task' && <StateBadge object="Task" labels={taskStatuses} value={subject.item.status} />}
      </div>
      <p className="linked-meta">{decision ? `${formatState(decision.decision === 'approve' ? 'approved' : 'rejected')} by ${role(decision.by)}`
        : approval.status === 'expired' ? 'Expired without a decision' : 'No decision recorded'}
        {decision?.comment && ` · “${decision.comment}”`}</p>
    </article>
  );
}

/** Pending isolations: no list endpoint exists, so they are found through open incidents' linked IDs. */
function useIsolationRequests(persona: string, incidents: VsfIncident[] | undefined, stream: PlatformStream) {
  const changed = useEventRevision(stream, (event) => event.type.startsWith('isolation.') || event.type === 'incident.created'
    || event.type === 'module.replacement_completed', 500);
  const open = (incidents ?? []).filter((item) => !finalIncident(item.status)).map((item) => item.incident_id).join(',');
  const [isolations, setIsolations] = useState<VsfIsolation[]>([]);
  useEffect(() => {
    if (!open) {
      setIsolations([]);
      return;
    }
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all(open.split(',').map((id) => vsf.incident(persona, id, signal).then(({ data }) => data.linked.isolations)))
      .then((lists) => Promise.all(lists.flat().map((id) => vsf.isolation(persona, id, signal).then(({ data }) => data))))
      .then((items) => setIsolations(items.filter((item) => item.status === 'pending_approval' || item.status === 'active')))
      .catch(() => {
        // Keep the last good list; the next isolation event reads again.
      });
    return () => controller.abort();
  }, [persona, open, changed]);
  return isolations;
}

/**
 * Pending approvals by who decides them, isolation requests, and what was decided in this session.
 * Approve and reject appear only on human-routed items and only for the operator; the gateway refuses
 * anyone else regardless.
 */
export function Approvals({ persona, currency, stream, incidents }: {
  persona: string;
  currency: string | null | undefined;
  stream: PlatformStream;
  incidents: VsfIncident[] | undefined;
}) {
  const requested = useEventRevision(stream, (event) => event.type.startsWith('approval.'));
  const [pending, setPending] = useState<{ items: VsfApproval[]; asOf: string | null; truncated: boolean }>();
  const [decided, setDecided] = useState<string[]>([]);
  const [error, setError] = useState<string>();
  const [refresh, setRefresh] = useState(0);
  const seen = useRef(new Set<string>());
  const isolations = useIsolationRequests(persona, incidents, stream);

  useEffect(() => {
    const controller = new AbortController();
    vsf.approvals(persona, 'pending', controller.signal).then(({ data, as_of }) => {
      const ids = new Set(data.items.map((item) => item.approval_id));
      // Anything that left the pending list (decided elsewhere or expired) moves to Decided.
      const left = [...seen.current].filter((id) => !ids.has(id));
      seen.current = ids;
      if (left.length) setDecided((current) => [...left.filter((id) => !current.includes(id)), ...current]);
      setPending({ items: data.items, asOf: as_of, truncated: !!data.next_cursor });
      setError(undefined);
    }).catch((reason: unknown) => {
      if (!aborted(reason)) setError(problem(reason, 'Could not load the approvals.'));
    });
    return () => controller.abort();
  }, [persona, stream.revision, requested, refresh]);

  function decidedHere(id: string) {
    seen.current.delete(id);
    setDecided((current) => [id, ...current.filter((item) => item !== id)]);
    setPending((current) => current && { ...current, items: current.items.filter((item) => item.approval_id !== id) });
    setRefresh((value) => value + 1);
  }

  const forOperator = pending?.items.filter((item) => item.approver_role !== 'mgr') ?? [];
  const forManager = pending?.items.filter((item) => item.approver_role === 'mgr') ?? [];

  return (
    <section className="card approvals-card" id="approvals" aria-labelledby="approvals-title">
      <div className="section-top">
        <div className="section-title"><ShieldCheck size={18} /><h2 id="approvals-title">Approvals</h2></div>
        {pending && <span className="quiet-label" data-attention={forOperator.length > 0 || undefined}>
          {forOperator.length} need{forOperator.length === 1 ? 's' : ''} the operator</span>}
      </div>
      <div className="queue-body">
        {error && <div role="alert" className="case-problem">{error} <button type="button" className="case-command"
          onClick={() => setRefresh((value) => value + 1)}>Retry</button></div>}
        {!pending && !error && <p className="timeline-empty">Loading approvals…</p>}

        <h3 className="approval-section">Needs operator</h3>
        {pending && forOperator.length === 0 && <p className="timeline-empty">Nothing is waiting for the operator.</p>}
        <ul className="approval-list" aria-label="Needs operator">
          {forOperator.map((approval) => <li key={approval.approval_id}>
            <PendingItem approval={approval} now={pending?.asOf ?? null} persona={persona} currency={currency} onDecided={decidedHere} />
          </li>)}
        </ul>

        {forManager.length > 0 && <>
          <h3 className="approval-section">With Farm Manager</h3>
          <ul className="approval-list" aria-label="With Farm Manager">
            {forManager.map((approval) => <li key={approval.approval_id}>
              <PendingItem approval={approval} now={pending?.asOf ?? null} persona={persona} currency={currency} onDecided={decidedHere} />
            </li>)}
          </ul>
        </>}
        {pending?.truncated && <p className="linked-note">More than 50 approvals are pending; the oldest 50 are shown.</p>}

        <h3 className="approval-section">Isolation requests</h3>
        <p className="linked-note">The Farm Manager decides string isolations; the window starts when approved.</p>
        {isolations.length === 0 && <p className="timeline-empty">No isolation is pending or active.</p>}
        <ul className="approval-list" aria-label="Isolation requests">
          {isolations.map((isolation) => <li key={isolation.isolation_id}><IsolationItem isolation={isolation} /></li>)}
        </ul>

        {decided.length > 0 && <>
          <h3 className="approval-section">Decided</h3>
          <ul className="approval-list" aria-label="Decided">
            {decided.map((id) => <li key={id}><DecidedItem id={id} persona={persona} stream={stream} /></li>)}
          </ul>
        </>}
      </div>
    </section>
  );
}
