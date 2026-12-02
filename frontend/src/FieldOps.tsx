import { Camera, Play, Square } from 'lucide-react';
import { useEffect, useState } from 'react';
import { frameUrl, loadFieldOps, startFieldOps, stopFieldOps } from './api';
import type { FarmEvent, FieldOpsRun, Fixture } from './api';
import { assetHref } from './FarmMap';

const statusLabels: Record<FieldOpsRun['status'], string> = {
  running: 'Inspecting', stopping: 'Stopping', completed: 'Completed', failed: 'Failed', stopped: 'Stopped', timed_out: 'Timed out',
};

function newestRun(local: FieldOpsRun | undefined, streamed: FieldOpsRun | undefined) {
  if (!local || !streamed) return local ?? streamed;
  if (local.id === streamed.id) return streamed.revision >= local.revision ? streamed : local;
  return Date.parse(streamed.started_at) >= Date.parse(local.started_at) ? streamed : local;
}

export function FieldOps({ persona, events }: { persona: string; events: FarmEvent[] }) {
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [selection, setSelection] = useState<Fixture['id']>();
  const [localRun, setLocalRun] = useState<FieldOpsRun>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string>();
  const lastPayload = events.filter((event) => event.kind === 'field_ops.run').at(-1)?.payload;
  const run = newestRun(localRun, lastPayload && 'trace_id' in lastPayload ? lastPayload : undefined);
  const active = run?.status === 'running' || run?.status === 'stopping';
  const fixture = fixtures.find(({ id }) => id === (active ? run.fixture_id : selection ?? run?.fixture_id)) ?? fixtures[0];
  const visibleRun = run?.fixture_id === fixture?.id ? run : undefined;

  useEffect(() => {
    const controller = new AbortController();
    loadFieldOps(persona, controller.signal).then(({ fixtures: catalog, latest }) => {
      if (controller.signal.aborted) return;
      setFixtures(catalog);
      setLocalRun((current) => newestRun(current, latest));
    }).catch((problem: Error) => {
      if (!controller.signal.aborted) setError(problem.message);
    });
    return () => controller.abort();
  }, [persona]);

  async function issueCommand() {
    if (!fixture) return;
    setPending(true);
    setError(undefined);
    try {
      const updated = active ? await stopFieldOps(persona, run.id) : await startFieldOps(persona, fixture.id);
      setLocalRun(updated);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'The Field Ops command failed.');
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="card field-ops" id="field-ops" aria-labelledby="field-ops-title">
      <div className="section-top">
        <div className="section-title"><Camera size={18} /><h2 id="field-ops-title">Field Ops inspection</h2></div>
        <span className="quiet-label">Standalone fixture proof · Read only</span>
      </div>
      <div className="field-ops-body">
        <div className="field-ops-controls">
          <label><span>Inspection fixture</span>
            <select value={fixture?.id ?? ''} disabled={!fixture || active || pending}
              onChange={(e) => setSelection(fixtures.find(({ id }) => id === e.target.value)?.id)}>
              {fixtures.map(({ id }) => <option key={id}>{id}</option>)}
            </select>
          </label>
          <button type="button" className="field-ops-command" data-active={active} onClick={issueCommand}
            disabled={!fixture || pending || run?.status === 'stopping'}>
            {active ? <Square size={14} /> : <Play size={14} />} {active ? 'Stop' : 'Run inspection'}
          </button>
        </div>
        {error && <p role="alert" className="field-ops-problem">{error}</p>}
        <div className="field-ops-grid">
          <div className="field-ops-evidence">
            {fixture && (
              <>
                <div className="field-ops-frames">
                  {fixture.frames.map((frame) => (
                    <figure key={frame.id}>
                      <a href={frameUrl(persona, frame.id)} aria-label={`Open ${frame.modality} frame ${frame.id}`}>
                        <img src={frameUrl(persona, frame.id)} alt={`${frame.modality} evidence`} width={frame.width_px} height={frame.height_px} />
                      </a>
                      <figcaption>{frame.modality === 'IR' ? 'Colorized IR' : 'RGB'} <code>{frame.id}</code></figcaption>
                    </figure>
                  ))}
                </div>
                <p className="field-ops-capture"><a href={assetHref(fixture.asset_id)}>{fixture.asset_id}</a> · {fixture.captured_at.slice(11, 16)} fixture time · No radiometry</p>
              </>
            )}
          </div>
          <article className="field-ops-observation" aria-label="Field Ops observation">
            <header>
              <h3>Field Ops Manager</h3>
              {visibleRun && <span data-state={visibleRun.status} role="status">{statusLabels[visibleRun.status]}</span>}
            </header>
            {visibleRun?.observation && <p className="field-ops-text">{visibleRun.observation}</p>}
            {visibleRun?.problem && <p className="field-ops-problem" role="alert">{visibleRun.problem}</p>}
            {visibleRun && <Trace run={visibleRun} />}
          </article>
        </div>
      </div>
    </section>
  );
}

function Trace({ run }: { run: FieldOpsRun }) {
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
