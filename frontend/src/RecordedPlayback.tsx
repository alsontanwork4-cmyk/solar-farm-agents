import { useEffect, useState } from 'react';
import { CaseTimeline } from './CaseTimeline';
import { FarmMap } from './FarmMap';
import { ManagerDecisions } from './ManagerDecisions';
import { RecoveryVerification, type RecoveryView } from './RecoveryVerification';
import { loadRecording, recordedArtifactUrl } from './api';
import type { CaseTask, FarmEvent, RecordedRun } from './api';
import { eventLabels } from './useWorkspaceEvents';
import { WeatherDropEvidence } from './WeatherEvidence';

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

function scopedEvents(events: FarmEvent[], detail: RecordedRun['ledger']['detail']) {
  return events.filter(({ payload }) => 'case_id' in payload && payload.case_id === detail.id &&
    payload.run_id === detail.run_id && payload.asset_id === detail.asset_id);
}

function jobChanged(events: FarmEvent[], jobId: string, transition: string) {
  return events.some(({ kind, payload }) => kind === 'case.inspection_changed' &&
    'inspection_job_id' in payload && payload.inspection_job_id === jobId && payload.inspection_transition === transition);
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
  const visibleCaseEvents = scopedEvents(events, detail);
  const weather = detail.category === 'weather';
  const allCaseEvents = scopedEvents(record.events, detail);
  const jobs = record.ledger.work.jobs.flatMap((job) => {
    if (final || jobChanged(visibleCaseEvents, job.id, job.status)) return [job];
    if (jobChanged(visibleCaseEvents, job.id, 'attending')) return [{ ...job, status: 'attending' as const, charged_usd: 0 }];
    if (jobChanged(visibleCaseEvents, job.id, 'scheduled')) return [{ ...job, status: 'scheduled' as const, charged_usd: 0 }];
    return [];
  });
  const captures = new Map(jobs.map((job) => {
    const capture = job.evidence?.capture;
    const available = capture && (final || visibleCaseEvents.some(({ farm_time, payload }) =>
      'inspection_job_id' in payload && payload.inspection_job_id === job.id &&
      payload.inspection_transition === 'completed' && Date.parse(capture.captured_at_farm) <= Date.parse(farm_time),
    ));
    return [job.id, available ? capture : undefined];
  }));
  const visibleImages = new Set(Array.from(captures.values(), (capture) => capture?.views.rgb_wide));
  const artifacts = record.artifacts.filter((artifact) => final ||
    (artifact.kind === 'image' && visibleImages.has(artifact.id)));
  const recovery = (detail.recovery ?? []).flatMap<RecoveryView>((item) => {
    if (final) return [item];
    const { contract, service, interpretation } = item;
    const contractChanged = (kind: string) => visibleCaseEvents.some((event) => event.kind === kind &&
      'recovery_contract_id' in event.payload && event.payload.recovery_contract_id === contract.id);
    const verdict = item.verdict && visibleCaseEvents.some(({ payload }) =>
      'recovery_verdict_id' in payload && payload.recovery_verdict_id === item.verdict?.id) ? item.verdict : undefined;
    if (!verdict && !contractChanged('case.verification_registered')) return [];
    const started = contractChanged('case.verification_started');
    // Earlier recordings can establish return through the verification start.
    const returned = service && (jobChanged(visibleCaseEvents, service.id, 'returned') ||
      (started && !jobChanged(allCaseEvents, service.id, 'returned')));
    const attended = service && (returned || jobChanged(visibleCaseEvents, service.id, 'attending'));
    const completed = service && (returned || jobChanged(visibleCaseEvents, service.id, 'completed'));
    const activeWindow = started && (!service || returned);
    const interpretationTask = tasks.find((task) => task.kind === 'recovery_interpretation' &&
      task.parent_id === `${contract.id}:verification_wait` && task.last_outcome?.status === 'validated_success');
    const interpreted = verdict && interpretation?.verdict_id === verdict.id && interpretationTask?.last_outcome &&
      visibleCaseEvents.some((event) => event.kind === 'case.diagnostic_activity' &&
        recordedWallTime(event.wall_time) >= recordedWallTime(interpretationTask.last_outcome!.recorded_at));

    return [{
      ...item, state: verdict?.trigger ?? (activeWindow ? 'waiting' : 'registered'), verdict,
      interpretation: interpreted ? interpretation : undefined,
      service: service && (attended || completed || returned) ? {
        id: service.id, asset_id: service.asset_id,
        attended_at: attended ? service.attended_at : undefined,
        work_completed_at: completed ? service.work_completed_at : undefined,
        returned_to_service_at: returned ? service.returned_to_service_at : undefined,
      } : undefined,
      expires_at: activeWindow ? item.expires_at : undefined, window_start: activeWindow ? item.window_start : undefined,
      pre_effect: returned ? item.pre_effect : undefined,
      post_evidence: weather && activeWindow ? (item.verdict?.window.post_evidence ?? item.post_evidence ?? []).filter(({ sample }) =>
        visibleCaseEvents.some((recorded) => recorded.kind === 'case.verification_evidence' &&
          'recovery_contract_id' in recorded.payload && recorded.payload.recovery_contract_id === contract.id &&
          Date.parse(recorded.farm_time) === Date.parse(sample.farm_time))) : [],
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
      affectedBlocks={weather ? recovery.at(-1)?.contract.draft.weather_scope : undefined}
      recordedNavigation={{ assets: record.map.map(({ asset: mapAsset }) => mapAsset.id), select: setAsset }} />}
    <CaseTimeline events={events} revision={event?.workspace_revision ?? detail.revision} runId={detail.run_id}
      hasCases persona={persona} refresh={noop} canBrowse={false} inspectionActivity={0}
      recordedPane={<div className="case-details">
        <div className="case-detail-heading">
          <div><h3>{detail.title}</h3><p>{detail.asset_path.join(' › ')} · {detail.asset_id}</p></div>
        </div>
        <p className="case-rule-note"><code>{detail.id}</code> · Replay <code>{detail.run_id}</code> v{detail.replay_version}</p>
        {weather && <WeatherDropEvidence tasks={tasks} requests={detail.evidence.filter((item) => final ||
          visibleCaseEvents.some((recorded) => ['case.opened', 'case.evidence_added'].includes(recorded.kind) &&
            Date.parse(recorded.farm_time) >= Date.parse(item.farm_time)))} />}
        <RecoveryVerification records={recovery} caseAsset={detail.asset_id} />
        {!!decisions.length && <ManagerDecisions detail={{ ...detail, decisions, tasks, manager_available: false }}
          persona={persona} refresh={noop} />}
        {jobs.map((job) => {
          const capture = captures.get(job.id);
          const frame = capture && artifacts.find((item) => item.kind === 'image' && item.id === capture.views.rgb_wide);
          const image = frame ? recordedArtifactUrl(persona, id, frame.id) : undefined;
          return <article className="inspection-job" aria-label={`${job.quote.label} · ${job.target_id}`} key={job.id}>
            <header><strong>{job.quote.label} · {job.target_id}</strong><span>{job.status}</span></header>
            <p>Simulated USD {job.charged_usd} charged · <code>{job.id}</code></p>
            {job.problem && ['failed', 'cancelled'].includes(job.status) && <p className="case-problem">{job.problem}</p>}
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
    {runtime?.yield_reason && <p>{runtime.yield_reason}</p>}
    {task.assignee_account && <p>{task.assignee_account.findings}</p>}
    {task.inspection_account?.observation && <p>{task.inspection_account.observation}</p>}
    {output && <details><summary>Recorded model result</summary><pre className="diagnostic-record">
      {JSON.stringify(output, null, 2)}</pre></details>}
    {[...(runtime?.prior_partial_outputs ?? []), ...(runtime?.partial_output ? [runtime.partial_output] : [])].map((text, index) =>
      <details key={index}><summary>Partial or unvalidated model output</summary><pre className="diagnostic-record">{text}</pre></details>)}
    {runtime && <details>
      <summary>{runtime.requests.length} request receipts · {runtime.tools.length} tool attempts</summary>
      {runtime.root_model_limit != null && runtime.root_tool_limit != null &&
        <p>Original run allowance {runtime.root_model_limit} model requests and {runtime.root_tool_limit} tool attempts.</p>}
      {runtime.accounted_microusd != null && <p>Configured allowance used USD {(runtime.accounted_microusd / 1_000_000).toFixed(6)}.
        {(runtime.unconfirmed_microusd ?? 0) > 0 && ` Includes USD ${((runtime.unconfirmed_microusd ?? 0) / 1_000_000)
          .toFixed(6)} in unconfirmed reservations.`} Provider billing unavailable.</p>}
      {runtime.requests.map((request) => <p key={request.number}>{request.number} · {request.model_requested}
        {' · '}{request.response_id ?? 'Response ID unavailable'} · {request.response_status ?? 'Result unavailable'}
        {' · '}{request.usage?.total_tokens ?? 'Unavailable'} tokens</p>)}
      {runtime.tools.map((tool) => <p key={tool.number}>{tool.operation} · {tool.status} · {tool.code ?? tool.evidence_id}
        {' · '}<time dateTime={tool.recorded_at}>{tool.recorded_at}</time>{tool.detail && ` · ${tool.detail}`}</p>)}
    </details>}
  </article>;
}
