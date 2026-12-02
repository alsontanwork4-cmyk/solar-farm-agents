import { useEffect, useState } from 'react';
import {
  captureFrameUrl, controlInspection, loadCase, loadInspections, queueInspection,
  type CaseDetail, type CaseTask, type InspectionCase, type InspectionDemoRequest, type InspectionJob, type ReplayClock,
} from './api';

type Props = {
  detail: CaseDetail;
  persona: string;
  clock: ReplayClock;
  activity: number;
  canBrowse: boolean;
  refresh: () => void;
};

const localTime = (time: string) => time.slice(11, 16);
const optionKey = (option: InspectionCase['options'][number]) => `${option.quote.inspection_type}|${option.target_id}`;
const roleName = (task: CaseTask) => task.recipient === 'field_ops_manager' ? 'Field Ops Manager' : 'Platform Engineer';
const stepLabels = {
  inspection_order: 'Inspection order', inspection_interpretation: 'Field interpretation', inspection_synthesis: 'Case synthesis',
};

export function CaseInspections({ detail, persona, clock, activity, canBrowse, refresh }: Props) {
  const [view, setView] = useState<InspectionCase>();
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [loadError, setLoadError] = useState<string>();
  const [changed, setChanged] = useState(0);
  const [pendingCommand, setPendingCommand] = useState<InspectionDemoRequest>();
  const steps = detail.tasks.filter((task) => task.kind in stepLabels);
  const order = steps.find((task) => task.kind === 'inspection_order');
  const stopped = detail.holds?.some((hold) => hold.id === `${detail.id}:inspection-stop` && !hold.released_at);
  const holds = detail.holds?.some((hold) => !hold.released_at && hold.affects?.includes('field_work'));
  const ready = detail.tasks.some((task) => task.kind === 'diagnostic' && task.last_outcome?.status === 'validated_success');
  const option = view?.options.find((item) => optionKey(item) === selected);

  useEffect(() => {
    if (!canBrowse) return;
    const controller = new AbortController();
    loadInspections(persona, detail.id, controller.signal).then((result) => {
      setView(result);
      setLoadError(undefined);
    }).catch((reason: Error) => {
      if (!controller.signal.aborted) setLoadError(reason.message);
    });
    return () => controller.abort();
  }, [detail.id, persona, activity, canBrowse, changed]);

  async function queue() {
    if (!option) return;
    setBusy(true);
    setError(undefined);
    try {
      const current = await loadCase(persona, detail.id, new AbortController().signal);
      const draft: InspectionDemoRequest = {
        command_id: crypto.randomUUID(), run_id: clock.run_id, replay_version: clock.version,
        case_revision: current.revision, inspection_type: option.quote.inspection_type, target_id: option.target_id,
        quantity: 1, expires_in_farm_minutes: 120,
      };
      const command = pendingCommand?.target_id === draft.target_id && pendingCommand?.inspection_type === draft.inspection_type
        ? pendingCommand : draft;
      setPendingCommand(command);
      await queueInspection(persona, detail.id, command);
      setPendingCommand(undefined);
      setChanged((value) => value + 1);
      refresh();
    } catch (reason) {
      if (reason instanceof Error && reason.message.includes('revision')) setPendingCommand(undefined);
      setError(reason instanceof Error ? reason.message : 'Could not authorize the demo assignment.');
      refresh();
    } finally {
      setBusy(false);
    }
  }

  async function control(task: CaseTask, action: 'stop' | 'resume') {
    setBusy(true);
    setError(undefined);
    try {
      await controlInspection(persona, task, clock, action);
      setChanged((value) => value + 1);
      refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not change the inspection workflow.');
    } finally {
      setBusy(false);
    }
  }

  if (!canBrowse && !steps.length) return null;
  return <section className="case-inspections" aria-label="Assigned inspections">
    <h3>Assigned inspections</h3>
    {loadError && <p className="case-problem" role="alert">{loadError}</p>}
    {error && <p className="case-problem" role="alert">{error}</p>}
    {canBrowse && !!view?.options.length && <div className="inspection-order-controls">
      <label>Controlled demo assignment
        <select value={selected} onChange={(event) => { setSelected(event.target.value); setPendingCommand(undefined); }}>
          <option value="">Choose one quoted unit</option>
          {view.options.map((item) => <option key={optionKey(item)} value={optionKey(item)}>
            {item.quote.label} · {item.target_id}
          </option>)}
        </select>
      </label>
      {option && <p>{option.quote.target_unit} · {option.quote.farm_minutes} farm min · ${option.quote.cost_usd} simulated
        {option.quote.isolation && ' · Includes string isolation'}. {option.quote.observes}</p>}
      <button type="button" onClick={() => void queue()} disabled={!option || busy || !ready || holds || clock.state !== 'running'}>
        {busy ? 'Updating…' : 'Authorize demo assignment'}
      </button>
      <small>{ready ? 'Authorize each quoted unit separately.' : 'Available after a validated Platform diagnosis.'}</small>
    </div>}
    {canBrowse && stopped && order && <button type="button" disabled={busy} onClick={() => void control(order, 'resume')}>
      Resume case work
    </button>}
    {view && <dl className="case-milestones inspection-calendar" aria-label="Shared resource calendar">
      {view.calendar.map((slot) => <div key={slot.resource}>
        <dt>{slot.resource === 'drone' ? 'Drone' : 'Crew'}</dt>
        <dd>{slot.scheduled_job_id ? `Reserved until ${localTime(slot.next_available_at_farm)} farm time` : 'Available'}</dd>
      </div>)}
    </dl>}
    {view?.assignments.map((assignment) => {
      const job = view.jobs.find((item) => item.assignment_id === assignment.id);
      return <article className="inspection-assignment" aria-label={`Assignment for ${assignment.target_ids.join(', ')}`}
        id={assignment.id} key={assignment.id}>
        <header><strong>{assignment.target_ids.join(', ')}</strong><span>Demo assignment v{assignment.version}</span></header>
        <p>{assignment.objective}</p>
        <p className="case-rule-note">Authorized by {assignment.authorized_by} · {assignment.quantity_cap} unit · ${assignment.cost_cap_usd} cap
          {' · Expires '}{localTime(assignment.expires_at_farm)} farm time</p>
        {job && <JobCard job={job} persona={persona} />}
        {steps.filter((task) => task.causation_id === assignment.id).map((task) => <StepCard key={task.id} task={task}
          disabled={busy} stop={() => void control(task, 'stop')} />)}
      </article>;
    })}
    {!canBrowse && steps.map((task) => <StepCard key={task.id} task={task} disabled={busy} stop={() => void control(task, 'stop')} />)}
  </section>;
}

function JobCard({ job, persona }: { job: InspectionJob; persona: string }) {
  const evidence = job.evidence;
  const capture = evidence?.capture;
  return <section className="inspection-job" aria-label={`${job.quote.label} job`}>
    <header><strong>{job.quote.label} · {job.target_id}</strong><span role="status">{job.status}</span></header>
    <p>Field Ops Manager · {job.quote.resource} · ${job.reserved_usd} reserved · ${job.charged_usd} charged (simulated)</p>
    <dl className="case-milestones" aria-label="Inspection farm times">
      {([
        ['Scheduled start', job.starts_at_farm], ['Estimated completion', job.due_at_farm], ['Attended', job.attended_at_farm],
        ['Completed', job.completed_at_farm], ['Returned to service', job.returned_at_farm],
      ] as const).filter(([label, time]) => time || label !== 'Returned to service' || job.quote.isolation)
        .map(([label, time]) => <div key={label}><dt>{label}</dt><dd>{time ? <time dateTime={time}>{localTime(time)} farm</time> : 'Pending'}</dd></div>)}
    </dl>
    {job.problem && <p className="case-problem">{job.problem}</p>}
    {evidence && <div className="inspection-job-evidence">
      <h4>Inspection evidence · {evidence.quality}</h4>
      {capture && <div className="inspection-job-images">
        <a href={captureFrameUrl(persona, capture.capture_id, capture.views.rgb_wide)} target="_blank" rel="noreferrer">
          <img alt={`Sampled RGB image of ${capture.asset_ids[0]}`} src={captureFrameUrl(persona, capture.capture_id, capture.views.rgb_wide)} />
        </a>
        {job.quote.inspection_type === 'drone_thermal' && capture.views.ir_wide && <a href={captureFrameUrl(persona, capture.capture_id, capture.views.ir_wide)}
          target="_blank" rel="noreferrer">
          <img alt={`Sampled colorized IR image of ${capture.asset_ids[0]}`} src={captureFrameUrl(persona, capture.capture_id, capture.views.ir_wide)} />
        </a>}
      </div>}
      {capture && job.quote.inspection_type === 'drone_thermal' && <p>Radiometry {capture.radiometry_provenance}
        {capture.delta_t_c != null ? ` · Mapped temperature difference ${capture.delta_t_c} °C` : ''}</p>}
      {capture?.thermal_operating_point && <p className="case-rule-note">
        Simulated capture load · target {capture.thermal_operating_point.target_current_a} A
        {' · reference '}{capture.thermal_operating_point.reference_current_a} A
        {' · '}{capture.thermal_operating_point.state}
      </p>}
      {!!evidence.readings?.length && <dl className="inspection-readings">
        {evidence.readings.map((read) => <div key={`${read.asset_id}:${read.channel}`}>
          <dt>{read.asset_id} · {read.channel}</dt><dd>{read.value ?? 'Unavailable'} {read.value != null && read.unit}
            {read.quality === 'inconclusive' && <span className="case-rule-note"> · Inconclusive</span>}
          </dd>
        </div>)}
      </dl>}
      {!!evidence.conditions?.length && <p className="case-rule-note">{evidence.conditions.map((condition) =>
        `${condition.channel} ${condition.value ?? 'unavailable'}${condition.unit === 'state' ? '' : ` ${condition.unit}`}`).join(' · ')}</p>}
      {evidence.limitations.map((limitation) => <p key={limitation}>{limitation}</p>)}
      {!!evidence.covered_asset_ids.length && <details>
        <summary>Exact coverage · {evidence.covered_asset_ids.length} assets</summary>
        <p>{evidence.covered_asset_ids.join(', ')}</p>
      </details>}
    </div>}
  </section>;
}

function StepCard({ task, stop, disabled }: { task: CaseTask; stop: () => void; disabled: boolean }) {
  const role = roleName(task);
  const label = stepLabels[task.kind as keyof typeof stepLabels];
  const report = task.inspection_account;
  const runtime = task.runtime_observed;
  const active = task.state === 'running' || (task.kind === 'inspection_order' && ['ready', 'waiting'].includes(task.state));
  return <div className="case-task inspection-step" aria-label={`${role} ${label.toLowerCase()}`} role="article">
    <div><strong>{role}</strong><span>{label} · {task.state}</span></div>
    {task.wait_condition && task.kind === 'inspection_order' && <p>{task.wait_condition}</p>}
    {task.last_outcome && <p role="status" className={task.state === 'blocked' ? 'case-problem' : undefined}>{task.last_outcome.detail}</p>}
    {report?.claims && <><p>{report.disposition === 'inconclusive' && <strong>Inconclusive · </strong>}{report.observation}</p>
      <p>{report.limitations}</p><p>{report.next_evidence}</p></>}
    {report && !report.claims && <details><summary>Historical, unvalidated claim scope</summary><p>{report.observation}</p></details>}
    {active && <button className="case-stop" type="button" onClick={stop} disabled={disabled}>Stop case inspections</button>}
    {runtime && <details>
      <summary>{runtime.requests.length} model requests · {runtime.tools.length} tool attempts</summary>
      {!report && runtime.partial_output && <pre className="diagnostic-record">{runtime.partial_output}</pre>}
      {runtime.tools.map((tool) => <p key={tool.number}>{tool.operation} · {tool.status}{tool.detail && ` · ${tool.detail}`}</p>)}
      <p>AI allowance used ${((runtime.accounted_microusd ?? 0) / 1_000_000).toFixed(4)} at configured ceilings.</p>
    </details>}
  </div>;
}
