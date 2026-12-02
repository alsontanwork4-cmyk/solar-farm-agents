import { useEffect, useState } from 'react';
import { assetHref } from './FarmMap';
import {
  captureFrameUrl, loadCase, loadInspections, queueInspection, resumeInspection, stopInspection,
  type CaseDetail, type CaseTask, type InspectionCase, type InspectionDemoRequest, type InspectionJob, type ReplayClock,
} from './api';

type Props = {
  detail: CaseDetail;
  persona: string;
  clock: ReplayClock;
  activity: number;
  canBrowse: boolean;
  operator: boolean;
  refresh: () => void;
};

const localTime = (time: string) => time.slice(11, 16);
const dollars = (amount: number) => '$' + amount.toLocaleString('en-US');
const optionKey = (option: InspectionCase['options'][number]) => `${option.quote.inspection_type}|${option.target_id}`;
const roleName = (task: CaseTask) => task.recipient === 'field_ops_manager' ? 'Field Ops Manager' : 'Platform Engineer';
const stepLabels = {
  inspection_order: 'Inspection order', inspection_interpretation: 'Field interpretation', inspection_synthesis: 'Case synthesis',
};

export function CaseInspections({ detail, persona, clock, activity, canBrowse, operator, refresh }: Props) {
  const [view, setView] = useState<InspectionCase>();
  const [selected, setSelected] = useState('');
  const [queueIfBusy, setQueueIfBusy] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [loadError, setLoadError] = useState<string>();
  const [changed, setChanged] = useState(0);
  const [pendingCommand, setPendingCommand] = useState<InspectionDemoRequest>();
  const steps = detail.tasks.filter((task) => task.kind in stepLabels);
  const stopGeneration = detail.holds?.find((hold) => hold.id === `${detail.id}:inspection-stop` && !hold.released_at)?.stop_generation;
  const ready = detail.tasks.some((task) => task.kind === 'diagnostic' && task.last_outcome?.status === 'validated_success');
  const option = view?.options.find((item) => optionKey(item) === selected);
  const holds = detail.operator_direction === 'wait' || detail.holds?.some((hold) => !hold.released_at && hold.affects?.includes('field_work') &&
    !(detail.category === 'reference' && option?.quote.inspection_type === 'sensor_check' && hold.id.endsWith(':trusted-evidence')));
  const demoOptions = view?.options.filter((item) => !item.quote.inspection_type.startsWith('cleaning_')
    && item.quote.inspection_type !== 'sensor_recalibrate') ?? [];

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
        quantity: 1, expires_in_farm_minutes: 120, queue_if_busy: queueIfBusy,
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

  async function control(action: () => Promise<void>) {
    setBusy(true);
    setError(undefined);
    try {
      await action();
      setChanged((value) => value + 1);
      refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not change the inspection workflow.');
      refresh();
    } finally {
      setBusy(false);
    }
  }

  if (!canBrowse && !steps.length) return null;
  return <section className="case-inspections" aria-label="Assigned inspections">
    <h3>Assigned inspections</h3>
    {loadError && <p className="case-problem" role="alert">{loadError}</p>}
    {error && <p className="case-problem" role="alert">{error}</p>}
    {canBrowse && !!demoOptions.length && <div className="inspection-order-controls">
      <label>Controlled demo assignment
        <select value={selected} onChange={(event) => { setSelected(event.target.value); setPendingCommand(undefined); }}>
          <option value="">Choose one quoted unit</option>
          {demoOptions.map((item) => <option key={optionKey(item)} value={optionKey(item)}>
            {item.quote.label} · {item.target_id}
          </option>)}
        </select>
      </label>
      {option && <p>{option.quote.target_unit} · {option.quote.farm_minutes} farm min · ${option.quote.cost_usd} simulated
        {option.quote.isolation && ' · Includes string isolation'}. {option.quote.observes}</p>}
      {option && <label><input type="checkbox" checked={queueIfBusy}
        onChange={(event) => { setQueueIfBusy(event.target.checked); setPendingCommand(undefined); }} />
        Queue after existing reservations if the quote fits before expiry
      </label>}
      <button type="button" onClick={() => void queue()} disabled={!option || busy || !ready || holds || clock.state !== 'running'}>
        {busy ? 'Updating…' : 'Authorize demo assignment'}
      </button>
      <small>{ready ? 'Authorize each quoted unit separately.' : 'Available after a validated Platform diagnosis.'}</small>
    </div>}
    {canBrowse && operator && stopGeneration && <button type="button" disabled={busy}
      onClick={() => void control(() => resumeInspection(persona, detail.id, clock, stopGeneration))}>
      Resume case work
    </button>}
    {view && <dl className="case-milestones inspection-calendar" aria-label="Shared resource calendar">
      {view.calendar.map((slot) => <div key={slot.resource}>
        <dt>{slot.resource === 'drone' ? 'Drone' : 'Crew'}</dt>
        <dd>{slot.scheduled_job_id ? `Reserved until ${localTime(slot.next_available_at_farm)} farm time` : 'Available'}</dd>
      </div>)}
    </dl>}
    {view && <p aria-label="Simulated field allowance">
      {dollars(view.incurred_case_usd)} incurred · {dollars(view.reserved_case_usd)} reserved · {dollars(view.remaining_case_usd)} available
      {' · '}{dollars(view.case_cap_usd)} original case cap · {dollars(view.replay_cap_usd)} original replay cap
      {' · '}{dollars(view.remaining_replay_usd)} replay available · simulated USD
    </p>}
    {view?.assignments.map((assignment) => {
      const job = view.jobs.find((item) => item.assignment_id === assignment.id);
      const priorCapture = job?.evidence?.comparison_capture_id;
      const before = priorCapture ? view.jobs.find((item) => item.evidence?.capture?.capture_id === priorCapture)
        ?.evidence?.capture : undefined;
      return <article className="inspection-assignment" aria-label={`Assignment for ${assignment.target_ids.join(', ')}`}
        id={assignment.id} key={assignment.id}>
        <header><strong>{assignment.target_ids.join(', ')}</strong><span>{assignment.origin === 'farm_manager' ? 'Manager objective' : 'Demo assignment'} v{assignment.version}</span></header>
        <p>{assignment.objective}</p>
        <p className="case-rule-note">Authorized by {assignment.authorized_by} · {assignment.quantity_cap} unit · ${assignment.cost_cap_usd} cap
          {' · Expires '}{localTime(assignment.expires_at_farm)} farm time</p>
        {job && <JobCard job={job} before={before} persona={persona} />}
        {steps.filter((task) => task.causation_id === assignment.id).map((task) => <StepCard key={task.id} task={task}
          disabled={busy} stop={() => void control(() => stopInspection(persona, task, clock))} />)}
      </article>;
    })}
    {!canBrowse && steps.map((task) => <StepCard key={task.id} task={task} disabled={busy} stop={() => void control(() => stopInspection(persona, task, clock))} />)}
  </section>;
}

type SurveyCapture = NonNullable<NonNullable<InspectionJob['evidence']>['capture']>;

function ComparisonFrame({ label, capture, persona }: { label: string; capture: SurveyCapture; persona: string }) {
  const url = captureFrameUrl(persona, capture.capture_id, capture.views.rgb_wide);
  return <figure>
    <a href={url} target="_blank" rel="noreferrer">
      <img alt={`${label} sampled RGB image of ${capture.asset_ids[0]}`} src={url} />
    </a>
    <figcaption>{label} · {localTime(capture.captured_at_farm)} farm · {capture.media_provenance}
      <br />{capture.asset_ids.join(', ')} · {capture.frame_geometry.rgb_wide?.target_module_ids.length ?? 0} mapped modules
    </figcaption>
  </figure>;
}

function JobCard({ job, before, persona }: { job: InspectionJob; before?: SurveyCapture | null; persona: string }) {
  const evidence = job.evidence;
  const capture = evidence?.capture;
  const service = job.recovery_contract_id;
  const cleaning = job.quote.inspection_type.startsWith('cleaning_');
  const targetAsset = job.target_id.split(':')[0]!;
  const comparison = job.service_comparison;
  const referencePairs = evidence?.reference_pairs ?? [];
  return <section className="inspection-job" aria-label={`${job.quote.label} job`}>
    <header><strong>{cleaning ? 'Simulated cleaning · ' : service ? 'Simulated service · ' : ''}{job.quote.label} · <a href={assetHref(targetAsset, job.case_id)}>{job.target_id}</a></strong><span role="status">{job.recovery_problem ? 'unresolved' : job.status}</span></header>
    <p>Field Ops Manager · {job.quote.resource} · ${job.reserved_usd} reserved · ${job.charged_usd} charged (simulated)</p>
    {service && <p className="case-rule-note">Quote <code>{job.quote.id}</code> · {job.quantity} unit · Recovery contract v{job.recovery_contract_version}
      {job.quote.inspection_type === 'sensor_recalibrate' && ` · ${job.quote.farm_minutes} farm min of crew time`}
      {job.quote.isolation && ` · ${job.quote.farm_minutes} farm min of scoped ${job.quote.inspection_type.startsWith('inverter_') ? 'inverter' : 'string'} downtime`}</p>}
    {comparison && <p>At return to service · {comparison.footprint_id} · modeled available DC change {comparison.physical_dc_delta_kw.toFixed(1)} kW
      {' · '}incremental delivered farm export {comparison.delivered_export_delta_kw.toFixed(1)} kW
      {' · '}same-minute simulated comparison</p>}
    <dl className="case-milestones" aria-label="Inspection farm times">
      {([
        ['Scheduled start', job.starts_at_farm], ['Estimated completion', job.due_at_farm], ['Attended', job.attended_at_farm],
        ['Completed', job.completed_at_farm], ['Returned to service', job.returned_at_farm],
      ] as const).filter(([label, time]) => time || label !== 'Returned to service' || job.quote.isolation || service)
        .map(([label, time]) => <div key={label}><dt>{label}</dt><dd>{time ? <time dateTime={time}>{localTime(time)} farm</time> : 'Pending'}</dd></div>)}
    </dl>
    {job.problem && <p className="case-problem">{job.problem}</p>}
    {job.recovery_problem && <p className="case-problem">{job.recovery_problem}</p>}
    {evidence && <div className="inspection-job-evidence">
      <h4>{cleaning ? 'Mapped surface capture' : service ? 'Work and return evidence' : 'Inspection evidence'} · {evidence.quality}</h4>
      {capture && service && <section className="inspection-job-images return-comparison" aria-label="Work return comparison">
        {before && <ComparisonFrame label="Before" capture={before} persona={persona} />}
        <ComparisonFrame label="After" capture={capture} persona={persona} />
      </section>}
      {capture && !service && <><div className="inspection-job-images">
        <a href={captureFrameUrl(persona, capture.capture_id, capture.views.rgb_wide)} target="_blank" rel="noreferrer">
          <img alt={`Sampled RGB image of ${capture.asset_ids[0]}`} src={captureFrameUrl(persona, capture.capture_id, capture.views.rgb_wide)} />
        </a>
        {job.quote.inspection_type === 'drone_thermal' && capture.views.ir_wide && <a href={captureFrameUrl(persona, capture.capture_id, capture.views.ir_wide)}
          target="_blank" rel="noreferrer">
          <img alt={`Sampled colorized IR image of ${capture.asset_ids[0]}`} src={captureFrameUrl(persona, capture.capture_id, capture.views.ir_wide)} />
        </a>}
      </div><p className="case-rule-note">{capture.media_provenance} · {capture.asset_ids.join(', ')}
        {' · '}{localTime(capture.captured_at_farm)} farm · {evidence.source_id}</p></>}
      {capture?.quality === 'inconclusive' && <p>Overview image inconclusive. {capture.quality_caveats.join(' ')}</p>}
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
      {!!referencePairs.length && <div>
        {evidence.covered_asset_ids.map((target) => {
          const pairs = referencePairs.filter((pair) => pair.target_id === target);
          const latest = pairs.at(-1);
          if (!latest) return null;
          return <p key={target}>{target} · {pairs.filter((pair) => pair.qualified && pair.independent).length}/{pairs.length} qualified independent minutes
            {' · '}{latest.calibration}{latest.reference.observed_at_farm && <> · <time dateTime={latest.reference.observed_at_farm}>{localTime(latest.reference.observed_at_farm)} farm</time></>}
          </p>;
        })}
      </div>}
      {!!evidence.conditions?.length && <p className="case-rule-note">{evidence.conditions.map((condition) =>
        `${condition.channel} ${condition.value ?? 'unavailable'}${condition.unit === 'state' ? '' : ` ${condition.unit}`}` +
        (condition.source_quality && condition.source_quality !== 'good' ? ` (${condition.source_quality})` : '')).join(' · ')}</p>}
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
    {task.wait_condition && <p>{task.wait_condition}</p>}
    {runtime?.yield_reason && <p>{runtime.yield_reason}</p>}
    {task.last_outcome && <p role="status" className={task.state === 'blocked' ? 'case-problem' : undefined}>{task.last_outcome.detail}</p>}
    {report?.claims && <><p>{report.disposition === 'inconclusive' && <strong>Inconclusive · </strong>}{report.observation}</p>
      <p>{report.limitations}</p><p>{report.next_evidence}</p></>}
    {report && !report.claims && <details><summary>Historical, unvalidated claim scope</summary><p>{report.observation}</p></details>}
    {active && <button className="case-stop" type="button" onClick={stop} disabled={disabled}>Stop case inspections</button>}
    {runtime && <details>
      <summary>{runtime.requests.length}{runtime.root_model_limit != null ? `/${runtime.root_model_limit}` : ''}
        {' model requests · '}{runtime.tools.length}{runtime.root_tool_limit != null ? `/${runtime.root_tool_limit}` : ''} tool attempts</summary>
      {!report && runtime.partial_output && <pre className="diagnostic-record">{runtime.partial_output}</pre>}
      {runtime.prior_partial_outputs?.map((output, index) =>
        <pre key={index} className="diagnostic-record">{output}</pre>)}
      {runtime.tools.map((tool) => <p key={tool.number}>{tool.operation} · {tool.status}{tool.detail && ` · ${tool.detail}`}</p>)}
      <p>AI allowance used ${((runtime.accounted_microusd ?? 0) / 1_000_000).toFixed(6)} at configured ceilings.
        {(runtime.unconfirmed_microusd ?? 0) > 0 && ' Includes reservations for requests with unconfirmed usage.'}</p>
    </details>}
  </div>;
}
