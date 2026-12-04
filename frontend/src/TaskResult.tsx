import type { ReactNode } from 'react';
import type { VsfTask } from './api';
import { platformRoles, taskStatuses } from './caseLabels';
import { StateBadge } from './StateBadge';
import { formatCount, formatMoney, formatPlatformTime, formatRatio, formatState, formatYesNo, UNKNOWN } from './vsfFormat';

const taskTypes: Record<string, string> = { drone_inspection: 'Drone inspection', robot_cleaning: 'Robot cleaning', crew_visit: 'Crew visit' };

const text = (value: unknown) => typeof value === 'string' && value ? value : undefined;
const number = (value: unknown) => typeof value === 'number' ? value : undefined;
const flag = (value: unknown) => typeof value === 'boolean' ? value : undefined;

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return <div><dt>{label}</dt><dd>{children}</dd></div>;
}

/** A drone result is structured simulated evidence: it has an image only when image_url is a URL. */
function InspectionResult({ result }: { result: Record<string, unknown> }) {
  const image = text(result.image_url);
  return <>
    <dl className="linked-facts">
      <Fact label="Finding">{formatState(text(result.finding))}</Fact>
      <Fact label="Coverage">{formatRatio(number(result.coverage))}</Fact>
      <Fact label="Cracks">{formatYesNo(flag(result.cracks))}</Fact>
      <Fact label="Hotspots">{formatCount(number(result.hotspots))}</Fact>
    </dl>
    {image
      ? <p className="linked-note"><a href={image} target="_blank" rel="noreferrer">Open the inspection image</a></p>
      : <p className="linked-note">No image: the platform reports structured findings only.</p>}
  </>;
}

function CleaningResult({ result }: { result: Record<string, unknown> }) {
  const strings = Array.isArray(result.strings) ? result.strings.filter((item): item is string => typeof item === 'string') : [];
  return <>
    <dl className="linked-facts">
      <Fact label="Cleaned">{formatYesNo(flag(result.cleaned))}</Fact>
      <Fact label="Strings">{strings.length ? strings.join(', ') : UNKNOWN}</Fact>
    </dl>
    <p className="linked-note">Cleaning finished. Recovery is a separate measurement on the anomaly.</p>
  </>;
}

/** Any other result type: its fields as the platform sent them, without interpretation. */
function OtherResult({ result }: { result: Record<string, unknown> }) {
  return <dl className="linked-facts">
    {Object.entries(result).map(([key, value]) =>
      <Fact key={key} label={formatState(key)}>{value === null || value === undefined ? UNKNOWN
        : typeof value === 'object' ? JSON.stringify(value) : String(value)}</Fact>)}
  </dl>;
}

/** One platform task: its state, schedule and, once complete, its result rendered by task type. */
export function TaskResult({ task }: { task: VsfTask }) {
  const result = task.result;
  const finished = ['completed', 'failed', 'cancelled'].includes(task.status);
  return (
    <article className="linked-item" aria-label={`Task ${task.task_id}`}>
      <div className="linked-head">
        <strong>{taskTypes[task.type] ?? formatState(task.type)} <code>{task.task_id}</code></strong>
        <StateBadge object="Task" labels={taskStatuses} value={task.status} />
      </div>
      <p className="linked-meta">
        {task.targets.join(', ')}{task.asset_id && ` · ${task.asset_id}`}
        {' · '}requested by {platformRoles[task.created_by] ?? task.created_by}
        {task.est_cost != null && task.est_cost > 0 && ` · ${formatMoney(task.est_cost, task.currency)}`}
      </p>
      {task.waiting_reason && task.status === 'queued' && <p className="linked-note" data-tone="attention">{task.waiting_reason}</p>}
      {task.status === 'in_progress' && <p className="linked-meta">
        {formatRatio(task.progress)} done · started {formatPlatformTime(task.started_at)} · due {formatPlatformTime(task.eta)}
      </p>}
      {task.completed_at && <p className="linked-meta">Finished {formatPlatformTime(task.completed_at)}</p>}
      {result
        ? task.type === 'drone_inspection' ? <InspectionResult result={result} />
          : task.type === 'robot_cleaning' ? <CleaningResult result={result} /> : <OtherResult result={result} />
        : <p className="linked-note">{finished ? 'The platform returned no result.' : 'No result yet.'}</p>}
    </article>
  );
}
