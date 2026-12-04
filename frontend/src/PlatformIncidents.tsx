import { ClipboardList, History } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { vsf } from './api';
import type {
  VsfAnomaly, VsfApproval, VsfCommand, VsfEvent, VsfIncident, VsfIncidentDetail, VsfIsolation, VsfTask, VsfTimelineEntry,
  VsfVendorTicket,
} from './api';
import {
  anomalyStatuses, approvalStatuses, commandStatuses, finalIncident, incidentStatuses, isolationStatuses, platformRoles,
  ticketStatuses,
} from './caseLabels';
import { assetHref } from './FarmMap';
import { aborted, problem, useEventRevision } from './platformEvents';
import { StateBadge } from './StateBadge';
import { TaskResult } from './TaskResult';
import type { PlatformStream } from './useWorkspaceEvents';
import { formatMeasure, formatMoney, formatPlatformTime, formatState, platformTime, UNKNOWN } from './vsfFormat';

const role = (id: string | null | undefined) => id ? platformRoles[id] ?? id : UNKNOWN;
const TIMELINE_LIMIT = 50; // get_incident returns the latest 50 entries only (manual §2)

/**
 * The platform's incidents and anomalies. The list is a plain REST read with no side effect, so it
 * follows the throttled platform `revision` (every event, at most once per 5 s).
 */
export function usePlatformIncidents(persona: string, plantId: string, revision: number) {
  const [incidents, setIncidents] = useState<VsfIncident[]>();
  const [anomalies, setAnomalies] = useState<VsfAnomaly[]>([]);
  const [error, setError] = useState<string>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([vsf.incidents(persona, {}, signal), vsf.anomalies(persona, plantId, signal)]).then(([incidentPage, anomalyPage]) => {
      setIncidents(incidentPage.data.items);
      setAnomalies(anomalyPage.data.items);
      setError(undefined);
    }).catch((reason: unknown) => {
      if (!aborted(reason)) setError(problem(reason, 'Could not load the incidents.'));
    });
    return () => controller.abort();
  }, [persona, plantId, revision, retry]);
  return { incidents, anomalies, error, retry: () => setRetry((value) => value + 1) };
}

/** The asset an incident's link opens: the one inverter all its targets share, else the plant. */
function scopeOf(incident: VsfIncident, plantId: string) {
  const inverters = new Set(incident.targets.map((target) => target.split('.')[0]));
  const [inverter] = inverters;
  return inverters.size === 1 && inverter ? inverter : plantId;
}

function targetSummary(targets: string[]) {
  if (targets.length <= 2) return targets.join(', ') || UNKNOWN;
  const inverters = new Set(targets.map((target) => target.split('.')[0]));
  return inverters.size === 1 ? `${[...inverters][0]} · ${targets.length} strings` : `${targets.length} targets`;
}

const hashCase = () => new URLSearchParams(window.location.hash.slice(1)).get('case') ?? undefined;

function anomalyFor(incident: VsfIncident, anomalies: VsfAnomaly[]) {
  return incident.trigger?.kind === 'anomaly'
    ? anomalies.find((item) => item.anomaly_id === incident.trigger?.id)
    : anomalies.find((item) => item.incident_id === incident.incident_id);
}

/** The incident queue and the selected incident's card. Selection lives in the URL hash (`case=`). */
export function PlatformIncidents({ persona, plantId, currency, stream, incidents, anomalies, error, retry }: {
  persona: string;
  plantId: string;
  currency: string | null | undefined;
  stream: PlatformStream;
  incidents: VsfIncident[] | undefined;
  anomalies: VsfAnomaly[];
  error: string | undefined;
  retry: () => void;
}) {
  const [selected, setSelected] = useState(hashCase);
  useEffect(() => {
    // Other links (map, inverter rows) drop `case` from the hash; the open card stays until another is chosen.
    const follow = () => {
      const id = hashCase();
      if (id) setSelected(id);
    };
    window.addEventListener('hashchange', follow);
    return () => window.removeEventListener('hashchange', follow);
  }, []);
  const ordered = useMemo(() => [...incidents ?? []].sort((a, b) =>
    Number(finalIncident(a.status)) - Number(finalIncident(b.status)) || b.created_at.localeCompare(a.created_at)), [incidents]);
  const open = ordered.filter((item) => !finalIncident(item.status)).length;
  const current = ordered.find((item) => item.incident_id === selected);

  return (
    <section className="card case-queue platform-incidents" id="case-queue" aria-labelledby="incidents-title">
      <div className="section-top">
        <div className="section-title"><ClipboardList size={18} /><h2 id="incidents-title">Incidents</h2></div>
        {incidents && <span className="quiet-label">{open} open · {incidents.length} total</span>}
      </div>
      <div className="queue-body">
        {error && <div role="alert" className="case-problem">{error} <button type="button" className="case-command" onClick={retry}>Retry</button></div>}
        {!incidents && !error && <p className="timeline-empty">Loading incidents…</p>}
        {incidents?.length === 0 && <p className="timeline-empty">No incidents have been opened.</p>}
        {!!ordered.length && <ul className="case-list">
          {ordered.map((incident) => (
            <li key={incident.incident_id}>
              <a className="case-link" href={assetHref(scopeOf(incident, plantId), incident.incident_id)} data-incident={incident.incident_id}
                aria-current={selected === incident.incident_id ? 'true' : undefined}
                onClick={() => setSelected(incident.incident_id)}>
                <strong>{incident.title} <small>{incident.incident_id}</small></strong>
                <span>{targetSummary(incident.targets)} · {role(incident.assignee)}</span>
                <span className="case-row-status">
                  <StateBadge object="Incident" labels={incidentStatuses} value={incident.status} />
                  <span>Opened {formatPlatformTime(incident.created_at)}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>}
        {current && <IncidentCard key={current.incident_id} persona={persona} summary={current} currency={currency}
          anomaly={anomalyFor(current, anomalies)} stream={stream} />}
      </div>
    </section>
  );
}

const touches = (incidentId: string) => (event: VsfEvent) => event.incident_id === incidentId && event.type !== 'telemetry.tick';
const ofKind = (prefix: string) => (event: VsfEvent) => event.type.startsWith(prefix);

/**
 * One incident: badges, facts, linked work and the timeline. It re-reads on events about this
 * incident (never on a timer, because every read is recorded on the platform timeline), and each
 * linked object re-reads only on events of its own kind.
 */
function IncidentCard({ persona, summary, currency, anomaly, stream }: {
  persona: string;
  summary: VsfIncident;
  currency: string | null | undefined;
  anomaly: VsfAnomaly | undefined;
  stream: PlatformStream;
}) {
  const id = summary.incident_id;
  const changed = useEventRevision(stream, touches(id), 1_000);
  const revisions = {
    task: useEventRevision(stream, ofKind('task.')),
    command: useEventRevision(stream, ofKind('command.')),
    approval: useEventRevision(stream, ofKind('approval.')),
    ticket: useEventRevision(stream, ofKind('vendor_ticket.')),
    isolation: useEventRevision(stream, (event) => event.type.startsWith('isolation.') || event.type === 'module.replacement_completed'),
  };
  const [detail, setDetail] = useState<VsfIncidentDetail>();
  const [error, setError] = useState<string>();
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    vsf.incident(persona, id, controller.signal).then(({ data }) => {
      setDetail(data);
      setError(undefined);
    }).catch((reason: unknown) => {
      if (!aborted(reason)) setError(problem(reason, `Could not load ${id}.`));
    });
    return () => controller.abort();
  }, [persona, id, changed, retry]);

  const incident = detail ?? summary;
  const linked = detail?.linked;
  const hypothesis = Array.isArray(incident.hypotheses) ? incident.hypotheses[0] as Record<string, unknown> | undefined : undefined;
  const cause = incident.root_cause?.cause ?? hypothesis?.cause;
  const anyLinked = linked && [linked.tasks, linked.commands, linked.approvals, linked.vendor_tickets, linked.isolations]
    .some((ids) => ids.length > 0);

  return (
    <article className="incident-card" aria-label={`Incident ${id}`} data-incident={id}>
      <div className="incident-heading">
        <h3>{incident.title}</h3>
        <code>{id}</code>
      </div>
      <div className="badge-row">
        <StateBadge object="Incident" labels={incidentStatuses} value={incident.status} />
        {incident.trigger?.kind === 'anomaly' && <StateBadge object="Anomaly" labels={anomalyStatuses} value={anomaly?.status} />}
      </div>
      {anomaly?.remaining_targets?.length ? <p className="linked-note" data-tone="attention">
        Partial recovery: {anomaly.recovered_targets?.join(', ') || 'none'} recovered; {anomaly.remaining_targets.join(', ')} still below baseline.
      </p> : null}
      <dl className="incident-facts">
        <div><dt>Assignee</dt><dd>{role(incident.assignee)}</dd></div>
        <div><dt>Trigger</dt><dd>{incident.trigger ? `${formatState(incident.trigger.kind)}${incident.trigger.id ? ` ${incident.trigger.id}` : ''}` : UNKNOWN}</dd></div>
        <div className="wide"><dt>Targets</dt><dd>{incident.targets.join(', ') || UNKNOWN}</dd></div>
        <div><dt>Estimated loss</dt><dd>{incident.est_loss_kwh == null ? UNKNOWN
          : `${formatMeasure(incident.est_loss_kwh, 'kWh')} · ${formatMoney(incident.est_loss_value, currency)}`}</dd></div>
        <div><dt>Opened</dt><dd>{formatPlatformTime(incident.created_at)}</dd></div>
        <div><dt>Updated</dt><dd>{formatPlatformTime(incident.updated_at)}</dd></div>
        {incident.resolved_at && <div><dt>Resolved</dt><dd>{formatPlatformTime(incident.resolved_at)}</dd></div>}
        <div className="wide"><dt>{incident.root_cause ? 'Root cause' : 'Leading hypothesis'}</dt>
          <dd>{typeof cause === 'string' ? cause : 'None recorded yet'}</dd></div>
      </dl>
      {error && <div role="alert" className="case-problem">{error} <button type="button" className="case-command"
        onClick={() => setRetry((value) => value + 1)}>Retry</button></div>}

      <h4 className="incident-subhead">Linked work</h4>
      {!detail && !error && <p className="timeline-empty">Loading linked work…</p>}
      {detail && !anyLinked && <p className="timeline-empty">No tasks, approvals, tickets or isolations yet.</p>}
      {linked && <div className="linked-list">
        {linked.tasks.map((task) => <Linked key={task} load={(signal) => vsf.task(persona, task, signal)} revision={revisions.task}
          label={`task ${task}`} render={(item: VsfTask) => <TaskResult task={item} />} />)}
        {linked.commands.map((command) => <Linked key={command} load={(signal) => vsf.command(persona, command, signal)}
          revision={revisions.command} label={`command ${command}`} render={(item: VsfCommand) => <CommandItem command={item} />} />)}
        {linked.approvals.map((approval) => <Linked key={approval} load={(signal) => vsf.approval(persona, approval, signal)}
          revision={revisions.approval} label={`approval ${approval}`} render={(item: VsfApproval) => <ApprovalItem approval={item} />} />)}
        {linked.vendor_tickets.map((ticket) => <Linked key={ticket} load={(signal) => vsf.vendorTicket(persona, ticket, signal)}
          revision={revisions.ticket} label={`vendor ticket ${ticket}`} render={(item: VsfVendorTicket) => <TicketItem ticket={item} />} />)}
        {linked.isolations.map((isolation) => <Linked key={isolation} load={(signal) => vsf.isolation(persona, isolation, signal)}
          revision={revisions.isolation} label={`isolation ${isolation}`} render={(item: VsfIsolation) => <IsolationItem isolation={item} />} />)}
      </div>}

      {detail && <Timeline entries={detail.timeline} />}
    </article>
  );
}

/** A linked object read by its own GET, re-read when `revision` moves; the last good copy stays on failure. */
function Linked<T>({ load, revision, label, render }: {
  load: (signal: AbortSignal) => Promise<{ data: T }>;
  revision: number;
  label: string;
  render: (item: T) => ReactNode;
}) {
  const [item, setItem] = useState<T>();
  const [error, setError] = useState<string>();
  // `load` is a new closure on every render; the object's ID is part of `label`.
  const loader = useRef(load);
  loader.current = load;
  useEffect(() => {
    const controller = new AbortController();
    loader.current(controller.signal).then(({ data }) => {
      setItem(data);
      setError(undefined);
    }).catch((reason: unknown) => {
      if (!aborted(reason)) setError(problem(reason, `Could not load ${label}.`));
    });
    return () => controller.abort();
  }, [label, revision]);
  return <>
    {item !== undefined && render(item)}
    {error && <p role="alert" className="case-problem">{error}</p>}
    {item === undefined && !error && <p className="timeline-empty">Loading {label}…</p>}
  </>;
}

function CommandItem({ command }: { command: VsfCommand }) {
  const limit = typeof command.params.limit_kw === 'number' ? formatMeasure(command.params.limit_kw, 'kW', 0) : undefined;
  return <article className="linked-item" aria-label={`Command ${command.command_id}`}>
    <div className="linked-head">
      <strong>{formatState(command.type)} <code>{command.command_id}</code></strong>
      <StateBadge object="Command" labels={commandStatuses} value={command.status} />
    </div>
    <p className="linked-meta">{limit && `${limit} until ${formatPlatformTime(String(command.params.until ?? ''))} · `}
      proposed by {role(command.created_by)}</p>
    <p className="linked-note">{command.reason}</p>
  </article>;
}

function ApprovalItem({ approval }: { approval: VsfApproval }) {
  return <div className="linked-item">
    <div className="linked-head">
      <strong>Approval <code>{approval.approval_id}</code> for {approval.subject.kind} {approval.subject.id}</strong>
      <StateBadge object="Approval" labels={approvalStatuses} value={approval.status} />
    </div>
    <p className="linked-meta">{approval.decision ? `Decided by ${role(approval.decision.by)}`
      : approval.status === 'pending' ? `Waiting for the ${role(approval.approver_role)}` : `Approver: ${role(approval.approver_role)}`}</p>
  </div>;
}

function TicketItem({ ticket }: { ticket: VsfVendorTicket }) {
  return <article className="linked-item" aria-label={`Vendor ticket ${ticket.ticket_id}`}>
    <div className="linked-head">
      <strong>Vendor ticket <code>{ticket.ticket_id}</code></strong>
      <StateBadge object="Ticket" labels={ticketStatuses} value={ticket.status} />
    </div>
    <p className="linked-meta">{ticket.target} · {ticket.symptom}</p>
    {ticket.visit_at && <p className="linked-meta">Visit {formatPlatformTime(ticket.visit_at)}</p>}
  </article>;
}

export function IsolationItem({ isolation }: { isolation: VsfIsolation }) {
  return <article className="linked-item" aria-label={`Isolation ${isolation.isolation_id}`}>
    <div className="linked-head">
      <strong>Isolate {isolation.target} <code>{isolation.isolation_id}</code></strong>
      <StateBadge object="Isolation" labels={isolationStatuses} value={isolation.status} />
    </div>
    <p className="linked-meta">{isolation.duration_minutes} min window · estimated impact {formatMeasure(isolation.estimated_energy_impact_kwh, 'kWh')}
      {' · '}requested by {role(isolation.created_by)}</p>
    {isolation.expires_at && <p className="linked-meta">Expires {formatPlatformTime(isolation.expires_at)}</p>}
    <p className="linked-note">{isolation.reason}</p>
  </article>;
}

/** The platform records this UI's own reads as get_/list_ actions by human; they are echoes, not work. */
function withoutReadEchoes(entries: VsfTimelineEntry[]) {
  const shown: VsfTimelineEntry[] = [];
  let hidden = 0;
  for (let index = 0; index < entries.length; index += 1) {
    const entry = entries[index]!;
    const method = typeof entry.tool_call?.method === 'string' ? entry.tool_call.method : '';
    if (entry.kind === 'action' && entry.agent === 'human' && /^(get|list)_/.test(method)) {
      hidden += 1;
      const next = entries[index + 1];
      if (next?.kind === 'observation' && next.agent === 'human' && next.time === entry.time) index += 1;
      continue;
    }
    shown.push(entry);
  }
  return { shown, hidden };
}

function describe(entry: VsfTimelineEntry) {
  const from = typeof entry.from === 'string' ? entry.from : undefined;
  switch (entry.kind) {
    case 'status':
      return entry.anomaly_id ? `Anomaly ${entry.anomaly_id} ${formatState(entry.status).toLowerCase()}`
        : `Status set to ${entry.status ? incidentStatuses[entry.status] ?? formatState(entry.status) : UNKNOWN}`;
    case 'step':
      return `${formatState(entry.step_kind)}: ${entry.text ?? ''}`;
    case 'handoff':
      return `Handed from ${role(from)} to ${role(entry.to)}${entry.summary ? `: ${entry.summary}` : ''}`;
    case 'action':
      return `Called ${typeof entry.tool_call?.method === 'string' ? entry.tool_call.method : 'a tool'}`;
    case 'link':
      return `Task ${entry.task_id ?? UNKNOWN} ${formatState(entry.status).toLowerCase()}`;
    default:
      return entry.text ?? formatState(entry.kind);
  }
}

function Timeline({ entries }: { entries: VsfTimelineEntry[] }) {
  const { shown, hidden } = withoutReadEchoes(entries);
  return <>
    <h4 className="incident-subhead"><History size={14} /> Timeline</h4>
    <p className="linked-note">
      Shows the latest {TIMELINE_LIMIT} timeline entries only, newest first; the platform has no full history.
      {hidden > 0 && ` ${hidden} operator page ${hidden === 1 ? 'read is' : 'reads are'} hidden.`}
    </p>
    {shown.length === 0 && <p className="timeline-empty">No entries yet.</p>}
    <ol className="incident-timeline" aria-label="Incident timeline">
      {[...shown].reverse().map((entry, index) => {
        const at = platformTime(entry.time);
        const who = entry.agent ?? (entry.kind === 'handoff' && typeof entry.from === 'string' ? entry.from : undefined);
        return <li key={`${entry.time}:${shown.length - index}`} data-kind={entry.kind}>
          <time dateTime={entry.time}>{at ? at.time : UNKNOWN}</time>
          <span className="timeline-who">{role(who)}</span>
          <span className="timeline-what">{describe(entry)}</span>
        </li>;
      })}
    </ol>
  </>;
}
