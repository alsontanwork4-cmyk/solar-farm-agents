import { useEffect, useState } from 'react';
import { CaseTimeline } from './CaseTimeline';
import { FarmMap } from './FarmMap';
import { ManagerDecisions } from './ManagerDecisions';
import { RecoveryVerification } from './RecoveryVerification';
import { loadRecording, recordedArtifactUrl } from './api';
import type { CaseTask, RecordedRun } from './api';
import { eventLabels } from './useWorkspaceEvents';

const noop = () => undefined;
const roles: Record<string, string> = {
  farm_manager: 'Farm Manager', platform_engineer: 'Platform Engineer', field_ops_manager: 'Field Ops Manager',
};

export function recordingLabel(title: string) {
  return title.split(' · ', 1)[0];
}

function recordedWallTime(timestamp: string) {
  // Date.parse alone drops the microseconds used by the archived ledger.
  const fractional = timestamp.match(/\.(\d+)/)?.[1]?.slice(3) ?? '';
  return Date.parse(timestamp) + Number(`0.${fractional}`);
}

export function RecordedPlayback({ id, persona }: { id: string; persona: string }) {
  const [record, setRecord] = useState<RecordedRun>();
  const [error, setError] = useState<string>();
  const [asset, setAsset] = useState('FARM-01');
  const [position, setPosition] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [attempt, retry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    loadRecording(persona, id, controller.signal).then((result) => {
      if (!controller.signal.aborted) { setRecord(result); setError(undefined); }
    }).catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message); });
    return () => controller.abort();
  }, [id, persona, attempt]);

  const last = Math.max(0, (record?.events.length ?? 0) - 1);
  useEffect(() => {
    if (!playing || position >= last) return;
    const timeout = window.setTimeout(() => {
      setPosition(position + 1);
      if (position + 1 === last) setPlaying(false);
    }, 700);
    return () => window.clearTimeout(timeout);
  }, [last, playing, position]);

  if (error) return <section className="card error" role="alert">
    <p>{error}</p><button onClick={() => { setError(undefined); retry(attempt + 1); }}>Retry</button>
  </section>;
  if (!record) return <p role="status" className="loading">Loading archived execution…</p>;

  const { detail } = record.ledger;
  const events = record.events.slice(0, position + 1);
  const event = events.at(-1);
  const snapshot = record.map.find((map) => map.asset.id === asset) ?? record.map[0];
  const final = position === last;
  const wall = Math.max(...events.map(({ wall_time }) => recordedWallTime(wall_time)));
  const tasks = detail.tasks.filter((task) => final || (
    ['done', 'blocked', 'cancelled'].includes(task.state) && task.last_outcome &&
    recordedWallTime(task.last_outcome.recorded_at) <= wall
  ));
  const jobs = record.ledger.work.jobs.filter((job) => final || events.some(({ payload }) =>
    'inspection_job_id' in payload && payload.inspection_job_id === job.id &&
    ['completed', 'failed', 'cancelled'].includes(job.status) && payload.inspection_transition === job.status,
  ));
  const captures = new Map(jobs.map((job) => {
    const capture = job.evidence?.capture;
    const available = capture && (final || events.some(({ farm_time, payload }) =>
      'inspection_job_id' in payload && payload.inspection_job_id === job.id &&
      payload.inspection_transition === 'completed' && Date.parse(capture.captured_at_farm) <= Date.parse(farm_time),
    ));
    return [job.id, available ? capture : undefined];
  }));
  const visibleImages = new Set(Array.from(captures.values(), (capture) => capture?.views.rgb_wide));
  const artifacts = record.artifacts.filter((artifact) => final ||
    (artifact.kind === 'image' && visibleImages.has(artifact.id)));
  const recovery = (detail.recovery ?? []).flatMap((item) => {
    if (final) return [item];
    const { contract, verdict, interpretation } = item;
    if (!verdict || !events.some(({ payload }) =>
      'recovery_verdict_id' in payload && payload.recovery_verdict_id === verdict.id)) return [];
    const wait = tasks.find((task) => task.kind === 'verification_wait' && task.causation_id === contract.id);
    const interpreted = wait && interpretation?.verdict_id === verdict.id && tasks.some((task) =>
      task.kind === 'recovery_interpretation' && task.parent_id === wait.id &&
      task.last_outcome?.status === 'validated_success',
    );
    const started = events.some(({ kind, payload }) => kind === 'case.verification_started' &&
      'recovery_contract_id' in payload && payload.recovery_contract_id === contract.id);
    return [{
      ...item, state: verdict.trigger, interpretation: interpreted ? interpretation : undefined,
      service: jobs.some((job) => job.status === 'completed' && job.id === item.service?.id) ? item.service : undefined,
      expires_at: started ? item.expires_at : undefined,
      pre_effect: item.pre_effect?.id === verdict.pre_effect_id ? item.pre_effect : undefined,
    }];
  });
  const decisions = (detail.decisions ?? []).filter((decision) => final || events.some(({ payload }) =>
    'manager_decision_id' in payload && payload.manager_decision_id === decision.id,
  ));

  return <>
    <section className="card recorded-controls" aria-label="Playback controls">
      <div className="section-top"><h2>{final ? record.title : recordingLabel(record.title)}</h2>
        {final && <span className="case-stage">{record.outcome}</span>}</div>
      <p>CLI Proxy · {record.source_revision ? <code>{record.source_revision}</code> : 'Source revision unavailable'}</p>
      <div className="recorded-scrubber">
        <button type="button" disabled={last === 0} onClick={() => {
          if (playing) setPlaying(false);
          else { if (final) setPosition(0); setPlaying(true); }
        }}>{playing ? 'Pause playback' : 'Play recording'}</button>
        <button type="button" disabled={last === 0} onClick={() => { setPlaying(false); setPosition(0); }}>Replay from beginning</button>
        <button type="button" disabled>Recorded actions unavailable</button>
        <label>Recorded event position
          <input type="range" min={0} max={last} value={position} disabled={last === 0} onChange={(change) => {
            setPlaying(false);
            setPosition(Number(change.target.value));
          }} />
        </label>
      </div>
      <p aria-label="Recorded position">{event ? <>
        {eventLabels[event.kind]} · Event {event.id} · {position + 1}/{record.events.length}
        {' · '}Farm <time dateTime={event.farm_time}>{event.farm_time}</time>
        {' · '}Wall <time dateTime={event.wall_time}>{event.wall_time}</time>
      </> : 'Terminal case snapshot'}</p>
      <details className="case-hypothesis">
        <summary>Sources and capture limits</summary>
        <ul>{record.limitations.map((limit) => <li key={limit}>{limit}</li>)}</ul>
        <dl className="recorded-provenance">
          {Object.entries(record.source_versions).map(([name, version]) =>
            <div key={name}><dt>{name}</dt><dd><code>{version}</code></dd></div>)}
          {artifacts.map((artifact) => <div key={artifact.id}><dt>
            <a href={recordedArtifactUrl(persona, id, artifact.id)} target="_blank" rel="noreferrer">
              {artifact.kind === 'sdk_spans' ? 'Sanitized SDK trace' : artifact.provenance}
            </a>
          </dt><dd><code>SHA-256 {artifact.sha256}</code></dd></div>)}
        </dl>
      </details>
    </section>
    {snapshot && <FarmMap snapshot={snapshot} selectedCase={final ? detail : undefined}
      recordedNavigation={{ assets: record.map.map(({ asset: mapAsset }) => mapAsset.id), select: setAsset }} />}
    <CaseTimeline events={events} revision={event?.workspace_revision ?? detail.revision} runId={detail.run_id}
      hasCases persona={persona} refresh={noop} canBrowse={false} inspectionActivity={0}
      recordedPane={<div className="case-details">
        <div className="case-detail-heading">
          <div><h3>{detail.title}</h3><p>{detail.asset_path.join(' › ')} · {detail.asset_id}</p></div>
        </div>
        <p className="case-rule-note"><code>{detail.id}</code> · Replay <code>{detail.run_id}</code> v{detail.replay_version}</p>
        <RecoveryVerification records={recovery} caseAsset={detail.asset_id} />
        {!!decisions.length && <ManagerDecisions detail={{ ...detail, decisions, tasks, manager_available: false }}
          persona={persona} refresh={noop} />}
        {jobs.map((job) => {
          const capture = captures.get(job.id);
          const frame = capture && artifacts.find((item) => item.kind === 'image' && item.id === capture.views.rgb_wide);
          const image = frame ? recordedArtifactUrl(persona, id, frame.id) : undefined;
          return <article className="inspection-job" key={job.id}>
            <header><strong>{job.quote.label} · {job.target_id}</strong><span>{job.status}</span></header>
            <p>Simulated USD {job.charged_usd} charged · <code>{job.id}</code></p>
            {job.problem && <p className="case-problem">{job.problem}</p>}
            {capture && <figure className="recorded-evidence">
              {image ? <a href={image} target="_blank" rel="noreferrer"><img src={image}
                alt={`Sampled RGB image of ${capture.asset_ids.join(', ')}`} /></a> : <p>Recorded image unavailable.</p>}
              <figcaption>{capture.media_provenance} · {capture.asset_ids.join(', ')}
                {' · '}<time dateTime={capture.captured_at_farm}>{capture.captured_at_farm}</time> · <code>{capture.capture_id}</code>
              </figcaption>
            </figure>}
          </article>;
        })}
        {tasks.map((task) => <RecordedTask task={task} key={task.id} />)}
      </div>} />
  </>;
}

function RecordedTask({ task }: { task: CaseTask }) {
  const runtime = task.runtime_observed;
  const output = task.assignee_account ?? task.inspection_account;
  return <article className="case-task" aria-label={`${roles[task.recipient] ?? task.recipient} recorded task`} id={task.id}>
    <div><strong>{roles[task.recipient] ?? task.recipient}</strong><span>{task.kind.replaceAll('_', ' ')} · {task.state}</span></div>
    {task.last_outcome && <><p>{task.last_outcome.detail}</p>
      <p className="case-rule-note">{task.last_outcome.code} · <time dateTime={task.last_outcome.recorded_at}>
        {task.last_outcome.recorded_at}</time> · <code>{task.id}</code></p></>}
    {task.wait_condition && <p>{task.wait_condition}</p>}
    {task.assignee_account && <p>{task.assignee_account.findings}</p>}
    {task.inspection_account?.observation && <p>{task.inspection_account.observation}</p>}
    {output && <details><summary>Recorded model result</summary><pre className="diagnostic-record">
      {JSON.stringify(output, null, 2)}</pre></details>}
    {[...(runtime?.prior_partial_outputs ?? []), ...(runtime?.partial_output ? [runtime.partial_output] : [])].map((text, index) =>
      <details key={index}><summary>Partial or unvalidated model output</summary><pre className="diagnostic-record">{text}</pre></details>)}
    {runtime && <details>
      <summary>{runtime.requests.length} request receipts · {runtime.tools.length} tool attempts</summary>
      {runtime.accounted_microusd != null && <p>Configured allowance used USD {(runtime.accounted_microusd / 1_000_000).toFixed(6)}.
        Provider billing unavailable.</p>}
      {runtime.requests.map((request) => <p key={request.number}>{request.number} · {request.model_requested}
        {' · '}{request.response_id ?? 'Response ID unavailable'} · {request.response_status ?? 'Result unavailable'}
        {' · '}{request.usage?.total_tokens ?? 'Unavailable'} tokens</p>)}
      {runtime.tools.map((tool) => <p key={tool.number}>{tool.operation} · {tool.status} · {tool.code ?? tool.evidence_id}
        {' · '}<time dateTime={tool.recorded_at}>{tool.recorded_at}</time>{tool.detail && ` · ${tool.detail}`}</p>)}
    </details>}
  </article>;
}
