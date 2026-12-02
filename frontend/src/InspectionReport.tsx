import type { InspectionRun } from './api';

const statusLabels: Record<InspectionRun['status'], string> = {
  running: 'Inspecting', stopping: 'Stopping', completed: 'Completed', failed: 'Failed', blocked: 'Blocked', stopped: 'Stopped', timed_out: 'Timed out',
};

export function InspectionReport({ run }: { run: InspectionRun | undefined }) {
  return (
    <article className="field-ops-observation" aria-label="Field Ops observation">
      <header>
        <h3>Field Ops Manager</h3>
        {run && <span data-state={run.status} role="status">{statusLabels[run.status]}</span>}
      </header>
      {run?.observation && <p className="field-ops-text">{run.observation}</p>}
      {run?.problem && <p className="field-ops-problem" role="alert">{run.problem}</p>}
      {run && <Trace run={run} />}
    </article>
  );
}

function Trace({ run }: { run: InspectionRun }) {
  const { usage } = run;
  return (
    <details className="field-ops-trace">
      <summary>Run evidence and usage</summary>
      <dl>
        <div><dt>Trace</dt><dd><code>{run.trace_id}</code></dd></div>
        <div><dt>Run</dt><dd><code>{run.id}</code></dd></div>
        <div><dt>Frames</dt><dd><code>{run.evidence_ids.join(' · ')}</code></dd></div>
        {run.tool_call_id && <div><dt>Solar MCP call</dt><dd><code>{run.tool_call_id}</code></dd></div>}
        <div><dt>Model usage</dt><dd>{usage.requests} {usage.requests === 1 ? 'request' : 'requests'} · {usage.total_tokens.toLocaleString()} tokens{usage.complete ? '' : ' reported so far'}</dd></div>
      </dl>
    </details>
  );
}
