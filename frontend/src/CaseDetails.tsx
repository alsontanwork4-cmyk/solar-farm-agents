import type { CaseDetail, CaseEvidence } from './api';
import { caseStages, evidenceQuality } from './caseLabels';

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
};

export function CaseDetails({ detail }: { detail: CaseDetail }) {
  const latest = [...detail.evidence].reverse();
  return (
    <div className="case-details">
      <div className="case-detail-heading">
        <div>
          <h3>{detail.title}</h3>
          <p>{detail.asset_path.join(' › ')} · {detail.asset_id}</p>
        </div>
        <span className="case-stage">{caseStages[detail.stage]}</span>
      </div>
      <dl className="case-milestones" aria-label="Visit and outcome milestones">
        {(Object.entries(milestoneLabels) as [keyof CaseDetail['milestones'], string][]).map(([key, label]) => {
          const timestamp = detail.milestones[key];
          return <div key={key}><dt>{label}</dt>
            <dd>{timestamp ? <time dateTime={timestamp}>{timestamp.slice(11, 16)} civil</time> : 'Pending'}</dd>
          </div>;
        })}
      </dl>
      {detail.tasks.map((task) => <div className="case-task" key={task.id}>
        <div><strong>{task.recipient === 'platform_engineer' ? 'Platform Engineer' : task.recipient}</strong>
          <span>{taskStates[task.state]} · Diagnostic assessment</span></div>
        <p>{task.brief}</p>
      </div>)}
      {detail.holds?.filter((hold) => !hold.released_at).map((hold) => <p key={hold.id} className="case-problem">
        {hold.reason} {hold.clearing_condition}
      </p>)}
      {detail.hypotheses?.map((hypothesis) => <details key={hypothesis.id} className="case-hypothesis">
        <summary>{hypothesis.cause} · {hypothesis.state}</summary>
        <p>{hypothesis.next_discriminating_test}</p>
        {hypothesis.limitations.map((limitation) => <p key={limitation}>{limitation}</p>)}
      </details>)}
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

function Evidence({ item }: { item: CaseEvidence }) {
  return (
    <li>
      <details>
        <summary>
          <time dateTime={item.farm_time}>{item.farm_time.slice(11, 16)} civil</time>
          <span>{item.summary}</span>
          <small>{item.asset_id} · {evidenceQuality[item.quality]}</small>
        </summary>
        <dl className="evidence-metrics">
          {Object.entries(item.metrics ?? {}).map(([key, value]) => {
            const percent = key.endsWith('_fraction') || key === 'irradiance_match_difference';
            return <div key={key}><dt>{metrics[key] ?? key.replaceAll('_', ' ')}</dt>
              <dd>{percent ? `${(value * 100).toFixed(1)}%` : `${value.toFixed(1)} ${key.endsWith('_wm2') ? 'W/m²' : 'kW'}`}</dd>
            </div>;
          })}
        </dl>
        {item.trusted_reference && <p>Trusted reference <code>{item.trusted_reference}</code></p>}
        {item.samples?.map((sample, index) => <p className="evidence-sample" key={index}>
          <code>{sample.sample_id}</code> · {sample.dataset_id ?? 'Replay observation'}
          {sample.observed_at && <> · <time dateTime={sample.observed_at}>{sample.observed_at.slice(11, 16)} civil</time></>}
        </p>)}
      </details>
    </li>
  );
}
