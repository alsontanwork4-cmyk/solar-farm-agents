import { useState } from 'react';
import { stopDiagnosis, stopManagerDecision } from './api';
import type { CaseDetail, CaseEvidence, CaseTask, ReplayClock } from './api';
import { CaseControls } from './CaseControls';
import { caseStages, evidenceQuality } from './caseLabels';
import { CaseInspections } from './CaseInspections';
import { RecoveryVerification } from './RecoveryVerification';
import { assetHref } from './FarmMap';
import { ManagerDecisions } from './ManagerDecisions';
import { WeatherDropEvidence } from './WeatherEvidence';

const milestoneLabels: Record<keyof CaseDetail['milestones'], string> = {
  detected_at: 'Detected',
  attended_at: 'Attended',
  work_completed_at: 'Work completed',
  returned_to_service_at: 'Returned to service',
  verified_outcome_at: 'Verified outcome',
};

const taskStates: Record<CaseDetail['tasks'][number]['state'], string> = {
  ready: 'Ready', running: 'Running', waiting: 'Waiting', blocked: 'Blocked', done: 'Done', cancelled: 'Cancelled',
};

const metrics: Record<string, string> = {
  expected_kw: 'Expected power',
  measured_kw: 'Measured power',
  baseline_kw: 'Before drop',
  calibration_ac_kw: 'Comparable calibration power',
  loss_fraction: 'Production loss',
  drop_fraction: 'Raw drop',
  residual_fraction: 'Meter residual',
  irradiance_match_difference: 'Power and irradiance difference',
  measured_export_kw: 'Measured grid export',
  covered_inverters: 'Aligned inverters',
  total_inverters: 'Installed inverters',
};

export function CaseDetails({ detail, persona, refresh, clock, canBrowse, operator, inspectionActivity }: {
  detail: CaseDetail; persona: string; refresh: () => void; clock?: ReplayClock; canBrowse: boolean; operator: boolean; inspectionActivity: number;
}) {
  const latest = [...detail.evidence].reverse();
  const loss = latest.find((item) => item.asset_id === detail.asset_id && (item.rule === 'loss' || item.rule === 'unexpected_zero')
    && item.metrics?.measured_kw != null && item.metrics.expected_kw != null);
  const retrip = latest.find((item) => item.rule === 'alarm' && item.summary.startsWith('Trip recurred after simulated reset.'));
  const coverage = latest.find((item) => item.rule === 'meter_coverage' && item.metrics?.total_inverters != null);
  const meter = coverage?.samples?.find((item) => item.sample_id === 'GRID-01:grid_export');
  const inverterRecovery = detail.recovery?.some((record) => record.contract.draft.service_target?.action.startsWith('inverter_'));
  const weather = detail.category === 'weather';
  const managerCanStop = !!detail.manager_available &&
    !detail.holds?.some((hold) => hold.id.endsWith(':manager-stop') && !hold.released_at);
  return (
    <div className="case-details">
      <div className="case-detail-heading">
        <div>
          <h3>{detail.title}</h3>
          <p>{detail.asset_path.join(' › ')} · {detail.asset_id}</p>
        </div>
        <span className="case-stage">{caseStages[detail.stage]}</span>
      </div>
      {clock?.run_id === detail.run_id && <CaseControls detail={detail} persona={persona} clock={clock} refresh={refresh} />}
      {detail.recurrence_of && <p className="case-rule-note">
        Recurrence of case {detail.recurrence_from_prior_replay ? <code>{detail.recurrence_of} · prior replay</code>
          : <a href={assetHref(detail.asset_id, detail.recurrence_of)}>{detail.recurrence_of}</a>}
      </p>}
      {retrip && <p className="case-rule-note">
        {retrip.summary} <time dateTime={retrip.farm_time}>{retrip.farm_time.slice(11, 16)} civil</time>
      </p>}
      {coverage && <>
        <dl className="case-milestones" aria-label="Inverter and export coverage">
          <div><dt>Measured grid export</dt><dd>{coverage.metrics?.measured_export_kw == null
            ? 'Unavailable' : `${coverage.metrics.measured_export_kw.toFixed(1)} kW`}</dd></div>
          <div><dt>Incomplete coverage</dt><dd>{coverage.metrics?.covered_inverters} of {coverage.metrics?.total_inverters} aligned inverters</dd></div>
          {meter?.interval_start && <div><dt>Measurement interval</dt><dd>
            <time dateTime={meter.interval_start}>{meter.interval_start.slice(11, 16)}</time>–
            <time dateTime={coverage.farm_time}>{coverage.farm_time.slice(11, 16)} farm</time>
          </dd></div>}
        </dl>
        <p>Farm export measures output at the grid meter. Individual inverter output remains unknown during the coverage gap.</p>
      </>}
      {loss && !detail.recovery?.length && <dl className="case-milestones" aria-label={`Production at ${detail.asset_id}`}>
        <div><dt>Actual power</dt><dd>{loss.metrics?.measured_kw?.toFixed(1)} kW</dd></div>
        <div><dt>Expected power</dt><dd>{loss.metrics?.expected_kw?.toFixed(1)} kW</dd></div>
        <div><dt>Farm measurement</dt><dd><time dateTime={loss.farm_time}>{loss.farm_time.slice(11, 16)} civil</time></dd></div>
      </dl>}
      {weather && <WeatherDropEvidence requests={detail.evidence} tasks={detail.tasks} />}
      {!weather && <dl className="case-milestones" aria-label="Visit and outcome milestones">
        {(Object.entries(milestoneLabels) as [keyof CaseDetail['milestones'], string][]).map(([key, label]) => {
          const timestamp = detail.milestones[key];
          return <div key={key}><dt>{inverterRecovery && key === 'verified_outcome_at' ? 'Verification result' : label}</dt>
            <dd>{timestamp ? <time dateTime={timestamp}>{timestamp.slice(11, 16)} civil</time> : 'Pending'}</dd>
          </div>;
        })}
      </dl>}
      <RecoveryVerification records={detail.recovery ?? []} caseAsset={detail.asset_id} />
      <ManagerDecisions detail={detail} persona={persona} clock={clock} refresh={refresh} />
      {detail.tasks.filter((task) => !task.kind.startsWith('inspection_'))
        .map((task) => <TaskActivity task={task} persona={persona} refresh={refresh} key={task.id}
          managerCanStop={managerCanStop} />)}
      {detail.holds?.filter((hold) => !hold.released_at).map((hold) => <p key={hold.id} className="case-problem">
        {hold.reason} {hold.clearing_condition}
      </p>)}
      {detail.hypotheses?.map((hypothesis) => <details key={hypothesis.id} className="case-hypothesis">
        <summary>{hypothesis.cause} · {hypothesis.state}</summary>
        <p className="case-rule-note">{hypothesis.author_id === 'platform_engineer' ? 'Platform Engineer' : 'Detector'}</p>
        <p>{hypothesis.next_discriminating_test}</p>
        {hypothesis.limitations.map((limitation) => <p key={limitation}>{limitation}</p>)}
        <EvidenceReferences label="Supporting evidence" ids={hypothesis.evidence_for} />
        <EvidenceReferences label="Contrary evidence" ids={hypothesis.evidence_against} />
      </details>)}
      {clock?.run_id === detail.run_id && <CaseInspections detail={detail} persona={persona} clock={clock}
        canBrowse={canBrowse} operator={operator} activity={inspectionActivity} refresh={refresh} />}
      <h3>Evidence</h3>
      <p className="case-rule-note">Proposed demo rules · {evidenceQuality[detail.evidence_quality]}</p>
      <ol className="case-evidence">
        {latest.slice(0, 8).map((item) => <Evidence key={item.id} item={item} />)}
      </ol>
      {latest.length > 8 && <details className="case-hypothesis">
        <summary>Earlier evidence ({latest.length - 8})</summary>
        <ol className="case-evidence">{latest.slice(8).map((item) => <Evidence key={item.id} item={item} />)}</ol>
      </details>}
    </div>
  );
}

const readLabels: Record<string, string> = {
  get_farm_context: 'Electrical scope and ratings',
  check_data_quality: 'Telemetry quality and operating state',
  reconcile_irradiance: 'POA and GHI comparison',
  compare_peers: 'Electrical peer comparison',
  estimate_expected_output: 'Archive-based expected output',
  estimate_loss: 'Eligible interval shortfall',
  reconcile_meter: 'Grid meter and inverter coverage',
  get_evidence: 'Diagnostic playbook read',
  compare_action_options: 'Economic alternatives',
  get_inspection_catalog: 'Field quotes and resources',
};

function TaskActivity({ task, persona, refresh, managerCanStop }: {
  task: CaseTask; persona: string; refresh: () => void; managerCanStop: boolean;
}) {
  const [stopping, setStopping] = useState(false);
  const [stopError, setStopError] = useState<string>();
  const diagnostic = task.kind === 'diagnostic';
  const interpretation = task.kind === 'recovery_interpretation';
  const platform = diagnostic || interpretation;
  const manager = task.kind === 'decision';
  const canStop = (platform && task.state === 'running') ||
    (manager && managerCanStop && ['ready', 'running', 'waiting'].includes(task.state));
  const reviewSourceId = task.manager_trigger === 'operator_review' ? task.manager_review_source_id : undefined;
  const taskLabel = diagnostic ? 'Diagnostic assessment' : interpretation ? 'Recovery interpretation'
    : task.kind === 'verification_wait' ? 'Verification window' : 'Case decision';
  const taskName = diagnostic ? 'Platform Engineer diagnosis' : interpretation ? 'Platform Engineer interpretation'
    : task.kind === 'verification_wait' ? 'Verification window' : 'Farm Manager decision';
  const observed = task.runtime_observed;
  const account = task.assignee_account;
  const partialOutputs = [...(observed?.prior_partial_outputs ?? []),
    ...(observed?.partial_output && !account ? [observed.partial_output] : [])];
  const metered = observed?.requests.filter((request) => request.usage) ?? [];
  const totalTokens = metered.reduce((sum, request) => sum + (request.usage?.total_tokens ?? 0), 0);
  async function stop() {
    setStopping(true);
    setStopError(undefined);
    try {
      if (manager) await stopManagerDecision(persona, task);
      else await stopDiagnosis(persona, task);
      refresh();
    } catch (error) {
      setStopError(error instanceof Error ? error.message : 'Could not stop this task.');
    } finally {
      setStopping(false);
    }
  }
  return (
    <article className="case-task" aria-label={taskName} id={task.id}>
      <div><strong>{platform ? 'Platform Engineer' : task.kind === 'verification_wait' ? 'Recovery service' : 'Farm Manager'}</strong>
        <span>{taskStates[task.state]} · {taskLabel}</span></div>
      <p>{task.brief}</p>
      {canStop && <button className="case-stop" type="button" onClick={() => void stop()} disabled={stopping}>
        {stopping ? 'Stopping…' : manager ? 'Stop Manager decision' : diagnostic ? 'Stop Platform diagnosis' : 'Stop Platform interpretation'}
      </button>}
      {stopError && <p role="alert" className="case-problem">{stopError}</p>}
      {task.last_outcome && <p role="status" className={task.last_outcome.status === 'validated_success' ? undefined : 'case-problem'}>
        {task.last_outcome.detail}
      </p>}
      {task.wait_condition && <p className="case-problem">{task.wait_condition}
        {reviewSourceId &&
          <> <button type="button" className="capture-link"
            onClick={() => document.getElementById(reviewSourceId)?.scrollIntoView()}>
            View original failed prerequisite
          </button></>}
      </p>}
      {account && <p><strong>{account.disposition === 'inconclusive' ? 'Inconclusive' : 'Assessment'}</strong> · {account.findings}</p>}
      {!!partialOutputs.length && <details className="case-hypothesis">
        <summary>Partial, unvalidated output</summary>
        {partialOutputs.map((output, index) => <pre className="diagnostic-record" key={index}>{output}</pre>)}
      </details>}
      {observed?.tools.map((tool) => <details className="case-hypothesis" id={tool.evidence_id ?? undefined} key={tool.number}>
        <summary>{readLabels[tool.operation] ?? 'Scoped read'} · {tool.status}</summary>
        {tool.detail && <p>{tool.detail}</p>}
        {tool.evidence_id && <p><code>{tool.evidence_id}</code></p>}
        {tool.evidence && <pre className="diagnostic-record">{JSON.stringify(tool.evidence, null, 2)}</pre>}
      </details>)}
      {observed && <details className="case-hypothesis">
        <summary>Runtime and usage · {observed.requests.length}{observed.root_model_limit ? `/${observed.root_model_limit}` : ''}
          {' model requests · '}{observed.tools.length}{observed.root_tool_limit ? `/${observed.root_tool_limit}` : ''} tool attempts</summary>
        <p>{totalTokens.toLocaleString()} reported tokens across {metered.length} requests.</p>
        <p>AI allowance used ${((observed.accounted_microusd ?? 0) / 1_000_000).toFixed(4)} at the configured ceiling.
          {(observed.unconfirmed_microusd ?? 0) > 0 && ' Includes reservations for requests with unconfirmed usage.'}</p>
        {observed.requests.map((request) => <p key={request.number}>
          Request {request.number} · {request.model_returned ?? request.model_requested} · {request.input_token_ceiling.toLocaleString()}/
          {request.input_budget.toLocaleString()} estimated input tokens · {request.service_tier_returned ?? 'tier unconfirmed'}
          {request.usage_over_reserve && <strong className="case-problem"> · Provider usage exceeded reservation</strong>}
        </p>)}
      </details>}
    </article>
  );
}

function EvidenceReferences({ label, ids }: { label: string; ids: string[] }) {
  if (!ids.length) return null;
  return <p>{label} {ids.map((id) => <button type="button" className="case-evidence-link" key={id} onClick={() => {
    const evidence = document.getElementById(id);
    if (evidence instanceof HTMLDetailsElement) {
      evidence.open = true;
      evidence.querySelector('summary')?.focus();
    }
  }}>{id}</button>)}</p>;
}

function Evidence({ item }: { item: CaseEvidence }) {
  return (
    <li>
      <details id={item.id}>
        <summary>
          <time dateTime={item.farm_time}>{item.farm_time.slice(11, 16)} civil</time>
          <span>{item.summary}</span>
          <small>{item.asset_id} · {evidenceQuality[item.quality]}</small>
        </summary>
        <dl className="evidence-metrics">
          {Object.entries(item.metrics ?? {}).map(([key, value]) => {
            const percent = key.endsWith('_fraction') || key === 'irradiance_match_difference';
            const units = key.endsWith('_wm2') ? ' W/m²' : key.endsWith('_kw') ? ' kW' : '';
            return <div key={key}><dt>{metrics[key] ?? key.replaceAll('_', ' ')}</dt>
              <dd>{percent ? `${(value * 100).toFixed(1)}%` : `${units ? value.toFixed(1) : value}${units}`}</dd>
            </div>;
          })}
        </dl>
        {item.trusted_reference && <p>{item.rule === 'reference_disagreement' ? 'Provisional reference' : 'Trusted reference'} <code>{item.trusted_reference}</code></p>}
        {item.samples?.map((sample, index) => <p className="evidence-sample" key={index}>
          <code>{sample.sample_id}</code> · {sample.dataset_id ?? sample.source_id ?? 'Replay observation'}
          {sample.source_quality && ` · ${sample.source_quality}`}
          {sample.observed_at && <> · <time dateTime={sample.observed_at}>{sample.observed_at.slice(11, 16)} civil</time></>}
          {sample.source_quality === 'stale' && sample.scheduled_at && <> · expected <time dateTime={sample.scheduled_at}>{sample.scheduled_at.slice(11, 16)} civil</time></>}
        </p>)}
      </details>
    </li>
  );
}
