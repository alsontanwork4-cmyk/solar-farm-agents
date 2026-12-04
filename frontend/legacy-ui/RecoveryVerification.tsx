import { useState } from 'react';
import type { components } from './api.generated';
import { GateWeatherSeries } from './WeatherEvidence';

type RecoveryRecord = components['schemas']['RecoveryRecord'];
export type RecoveryView = Omit<RecoveryRecord, 'service'> & {
  service?: Pick<NonNullable<RecoveryRecord['service']>, 'id' | 'asset_id'> & Partial<NonNullable<RecoveryRecord['service']>> | null;
};
type SampleEligibility = components['schemas']['SampleEligibility'];

const serviceLabels: Record<NonNullable<RecoveryRecord['contract']['draft']['service_target']>['action'], string> = {
  connector_repair: 'connector repair',
  module_replace: 'module replacement',
  inverter_reset: 'Inverter reset',
  inverter_cooling_service: 'Inverter cooling service',
  inverter_component_repair: 'Inverter component repair',
  sensor_recalibrate: 'sensor recalibration',
};

const verdicts = {
  recovered: 'Recovered',
  not_recovered: 'Not recovered',
  inconclusive: 'Inconclusive',
  consistent: 'Reference consistency confirmed',
} as const;

const pending = {
  registered: 'Awaiting service',
  waiting: 'Waiting for comparable sunlight',
  superseded: 'Superseded before observation',
  ready: 'Evidence ready',
  expired: 'Window expired',
  scenario_ended: 'Scenario ended',
} as const;

const measures = {
  ac_pi: 'AC production performance',
  dc_pi: 'DC electrical performance',
  reference_consistency: 'Reference and data quality',
  weather_consistency: 'Normalized weather consistency',
  irradiance_channel_agreement: 'Installed and portable irradiance agreement',
} as const;

const rejectionLabels: Record<string, string> = {
  source_outside_contract: 'Source outside contract',
  wrong_run: 'Different replay',
  wrong_footprint: 'Outside measurement footprint',
  outside_observation_window: 'Outside observation window or settling time',
  quality_stale: 'Stale observation',
  quality_incomplete: 'Incomplete observation',
  quality_contradictory: 'Contradictory evidence',
  poa_reference_mismatch: 'Different POA reference',
  untrusted_poa: 'Untrusted POA',
  poa_outside_envelope: 'POA outside operating envelope',
  incomparable_poa: 'Incomparable POA',
  outside_selected_poa_support: 'Outside the selected comparable set',
  incomparable_operating_regime: 'Incomparable operating regime',
  missing_measurement: 'Missing measurement',
  before_weather_follow_up: 'Before the weather follow-up',
  ac_clipping: 'AC clipping',
  ac_curtailment: 'AC curtailment',
  duplicate_observation_time: 'Duplicate observation time',
  outside_selected_sample_count: 'Beyond the selected sample count',
  sensor_committed_observation_mismatch: 'Reading does not match the original check and the committed interval',
};

const findings = {
  thresholds_met: 'The measured gain, restored fraction and residual met the frozen thresholds.',
  excess_residual: 'A residual deficit remained beyond the registered tolerance and noise band.',
  failed_checks: 'A required component check failed at the registered footprint.',
  normalized_consistency: 'The normalized observations and required checks support reference consistency.',
  insufficient_evidence: 'The observations did not support a definitive outcome at the registered boundary.',
  pre_effect_rebound: 'Comparable production had already improved before the cleaning effect.',
} as const;

const followUps = {
  inspect_failed_component: 'Inspect the component that failed its check.',
  verify_footprint: 'Confirm which footprint was serviced and which measurements cover it.',
  obtain_trusted_reference: 'Obtain a comparable healthy history or unaffected peer reference.',
  collect_eligible_samples: 'Collect comparable samples within the frozen measurement boundary.',
  repeat_component_checks: 'Complete the outstanding required component checks.',
  review_contradictory_evidence: 'Investigate the contradictory observations at the measurement boundary.',
  check_electrical_boundary: 'Check the affected electrical boundary with a scoped component test.',
} as const;

export function RecoveryVerification({ records, caseAsset }: { records: RecoveryView[]; caseAsset: string }) {
  const [selected, setSelected] = useState<number>();
  const record = records.find(({ contract }) => contract.version === selected) ?? records.at(-1);
  if (!record) return null;
  const { contract, verdict, service, interpretation, pre_effect: preEffect } = record;
  const { draft, criteria } = contract;
  const window = verdict?.window;
  const calculation = window?.calculation;
  const post = window?.post_evidence ?? record.post_evidence ?? [];
  const allSamples = [...contract.pre_evidence, ...post];
  const rejected = allSamples.filter((item) => item.reasons.length);
  const limitations = window?.limitations ?? contract.limitations;
  const production = draft.measurement === 'ac_pi' || draft.measurement === 'dc_pi';
  const sensor = draft.measurement === 'irradiance_channel_agreement';
  const weather = draft.measurement === 'weather_consistency';
  const target = sensor ? draft.service_target?.target_id : draft.weather_scope?.join(' · ') || draft.asset_id;
  const title = sensor ? 'Reference verification' : weather ? 'Weather non-fault gate' : 'Recovery verification';
  let status: string = window ? verdicts[window.status] : pending[record.state];
  if (sensor && window?.status === 'consistent') status = 'Channel agreement confirmed';
  if (sensor && record.state === 'waiting') status = 'Waiting for independent follow-up';
  if (weather && window) status = `Code result · ${window.status === 'consistent' ? 'Normalized performance consistent' : status}`;
  if (weather && record.state === 'waiting') status = 'Waiting for comparable weather follow-up';
  const baseline = contract.pre_evidence.filter((item) => item.phase === 'baseline' && item.pi != null).at(-1);
  const followUp = post.filter((item) => item.pi != null).at(-1);
  return (
    <section className="recovery-verification" aria-labelledby="recovery-title">
      <header className="recovery-heading">
        <div>
          <h3 id="recovery-title">{title}</h3>
          <p>{measures[draft.measurement]} · <strong>{target}</strong></p>
        </div>
        {records.length > 1 && <label className="recovery-version">Contract version
          <select value={record.contract.version} onChange={(event) => setSelected(Number(event.target.value))}>
            {records.map(({ contract: version }) => <option key={version.id} value={version.version}>Version {version.version}</option>)}
          </select>
        </label>}
      </header>
      <p className="recovery-status">{status}
        {record.state === 'expired' && <small> · Window expired</small>}
        {record.state === 'scenario_ended' && <small> · Scenario ended before the contract deadline</small>}
      </p>
      {record.state === 'waiting' && <p>{post.filter((item) => item.pi != null).length} of {criteria.post_samples} eligible samples.
        {' '}{sensor ? 'The window compares aligned installed and portable readings.'
          : `The window uses comparable irradiance and operating conditions at ${draft.asset_id}.`}</p>}
      {sensor && <p>Generated energy and grid export are unchanged by sensor recalibration.</p>}
      {draft.asset_id !== caseAsset && <p className="case-problem">This result covers {draft.asset_id}. Case footprint {caseAsset} still requires verification.</p>}
      {draft.service_target ? <p>{record.state === 'registered' ? 'Preregistered' : 'Authorized'} {serviceLabels[draft.service_target.action]}
        {' · '}{draft.service_target.target_id}</p>
        : service && service.asset_id !== draft.asset_id && <p className="case-problem">Service receipt footprint {service.asset_id}</p>}
      <dl className="recovery-values">
        <Ratio label={sensor ? 'Agreement target' : weather ? 'Pre-drop normalized reference' : 'Healthy reference PI'} value={contract.pi_ref} />
        {!weather && <Ratio label={sensor ? 'Installed / portable before' : 'Before PI'} value={contract.pi_before} />}
        <Ratio label={sensor ? 'Installed / portable after' : weather ? 'Normalized follow-up' : 'After PI'} value={calculation?.pi_after} />
      </dl>
      {weather && <>
        <p>Weather-driven production changes carry no maintenance recovery credit.</p>
        <GateWeatherSeries samples={allSamples} />
      </>}
      {preEffect && <details className="case-hypothesis">
        <summary>Production before the {contract.draft.service_target ? 'repair' : 'cleaning'} effect</summary>
        {preEffect.material_rebound && <p className="case-problem">
          The earlier increase prevents attributing the measured gain to {draft.service_target ? 'the repair' : 'cleaning'}.
        </p>}
        <p>Committed observations from <FarmTime time={preEffect.start} /> until the effect at <FarmTime time={preEffect.effect_at} />.</p>
        <p>{preEffect.independent_samples} independent comparable samples · {preEffect.required_independent_samples} needed to assess a material increase.</p>
        <dl className="recovery-values">
          <Ratio label="Highest comparable pre-effect PI" value={preEffect.strongest_pi} />
          <Ratio label="Minimum detectable increase" value={preEffect.minimum_gain} />
        </dl>
        <Samples label="Matched pre-effect support" samples={preEffect.evidence.filter((row) =>
          preEffect.support_sample_ids.includes(row.sample.id))} />
        <Samples label="All pre-effect observations" samples={preEffect.evidence} />
      </details>}
      {production && <table className="recovery-production" aria-label="Scoped production measurements">
        <thead><tr><th scope="col">{draft.asset_id}</th><th scope="col">Actual kW</th><th scope="col">Expected kW</th></tr></thead>
        <tbody>
          <PowerRow label="Before" observation={baseline} />
          <PowerRow label="After" observation={followUp} />
        </tbody>
      </table>}
      <dl className="case-milestones" aria-label="Contract milestones">
        {!weather && <><Milestone label="Attended" time={service?.attended_at} />
          <Milestone label="Work completed" time={service?.work_completed_at} />
          <Milestone label="Returned to service" time={service?.returned_to_service_at} /></>}
        <Milestone label={weather || contract.draft.service_target?.action.startsWith('inverter_') ? 'Verification result' : 'Verified outcome'}
          time={verdict?.verified_at} />
      </dl>
      {limitations.length > 0 && <ul className="recovery-limitations">{limitations.map((item) => <li key={item}>{item}</li>)}</ul>}
      {interpretation && <div className="recovery-interpretation">
        <strong>Platform interpretation</strong>
        <p>{findings[interpretation.finding]}</p>
        {interpretation.next_test && <p>{sensor && interpretation.next_test === 'obtain_trusted_reference'
          ? 'Collect a qualified co-located independent irradiance measurement.' : followUps[interpretation.next_test]}</p>}
        <p className="case-rule-note">Evidence {interpretation.evidence_ids.map((id) => <code key={id}>{id}</code>)}</p>
      </div>}
      <details className="case-hypothesis">
        <summary>Frozen contract · version {contract.version}</summary>
        <p>{draft.expected_effect}</p>
        <p>Registered <FarmTime time={contract.registered_at} />{record.expires_at && <> · Contract deadline <FarmTime time={record.expires_at} /></>}</p>
        <p>Reference <FarmTime time={draft.reference_from} /> to <FarmTime time={draft.reference_until} />
          {' · '}{sensor ? 'Co-located portable reference' : draft.reference_kind === 'healthy_history' ? 'Healthy history' : 'Calibrated unaffected peers'}</p>
        {contract.episode_onset_at && <p>Observed episode onset <FarmTime time={contract.episode_onset_at} /></p>}
        {draft.baseline_source_ids.length > 0 && <p>Faulted baseline <FarmTime time={draft.baseline_from} /> to <FarmTime time={draft.baseline_until} /></p>}
        <p>{weather ? `${criteria.reference_samples} reference minutes · ${criteria.post_samples} follow-up minutes`
          : `${criteria.pre_samples} pre samples · ${criteria.post_samples} post samples · ${criteria.settling_minutes} farm minutes settling`}
          {' · '}{criteria.expiry_minutes} farm minutes to expiry</p>
        <p>POA {criteria.minimum_poa}–{draft.max_poa} W/m² · within {draft.max_poa_difference} W/m² of matched observations · {draft.regime} operating regime</p>
        {contract.poa_anchor_wm2 != null && <p>Matched POA anchor {contract.poa_anchor_wm2.toFixed(0)} W/m²</p>}
        <p>Calibration <code>{draft.calibration}</code> · Calculator <code>{contract.calculation_version}</code></p>
        <p>Effective samples <code>{contract.effective_sample_recipe}</code> · {criteria.independence_minutes} farm-minute buckets</p>
        <p>Contract <code>{contract.id}</code>{verdict && <> · Verdict <code>{verdict.id}</code></>}</p>
        <p>Required checks {contract.component_checks.length ? contract.component_checks.join(', ') : 'None registered'}</p>
        <ul>{contract.sources.map((source) => <li key={source.id}>
          <code>{source.id}</code> · {source.kind.replaceAll('_', ' ')} · {source.asset_id}
          {source.component_protocol
            ? <> · {source.component_protocol.check} · {source.component_protocol.lower}–{source.component_protocol.upper} {source.component_protocol.unit}</>
            : <> · POA <code>{source.poa_reference_id}</code></>}
        </li>)}</ul>
        <p>Proposed synthetic tolerances · {criteria.version}</p>
        {sensor ? <p>Installed to portable agreement within {(criteria.consistency_tolerance * 100).toFixed(1)}% of the reference.</p>
          : weather ? <p>Normalized consistency tolerance ±{criteria.consistency_tolerance.toFixed(2)}.</p> : <>
          <p>{(100 * criteria.minimum_restored).toFixed(0)}% deficit restoration · {(100 * criteria.reference_residual_fraction).toFixed(0)}% reference
            or {(100 * criteria.deficit_residual_fraction).toFixed(0)}% deficit residual allowance, whichever is larger</p>
          <p>Residual noise floor {criteria.residual_noise_floor} · Gain floor {criteria.minimum_gain_floor} · Scatter multiplier {criteria.scatter_multiplier}</p>
        </>}
      </details>
      {calculation && <details className="case-hypothesis">
        <summary>{sensor ? 'Independent reference and data-quality checks' : weather ? 'Calculation and weather evidence checks' : 'Calculation and component checks'}</summary>
        {!sensor && <dl className="recovery-values">
          <Ratio label="Frozen deficit" value={calculation.deficit} />
          <Ratio label="Gain" value={calculation.gain} />
          <Ratio label="Restored fraction" value={calculation.restored_fraction} percent />
          <Ratio label="Residual" value={calculation.residual} />
          <Ratio label="Allowed residual" value={calculation.allowed_residual} />
          <Ratio label="Noise band" value={calculation.tau} />
          <Ratio label="Minimum gain" value={calculation.minimum_gain} />
          <Ratio label="Healthy scatter" value={calculation.healthy_scatter} />
        </dl>}
        <p>Effective samples {calculation.n_eff_ref} reference · {calculation.n_eff_pre} before · {calculation.n_eff_post} after</p>
        <p><code>{calculation.id}</code></p>
        {window?.checks.map((check) => <p key={check.id}><strong>{check.check} · {check.outcome}</strong> · <code>{check.evidence_id}</code></p>)}
      </details>}
      <Samples label="Eligible samples" samples={allSamples.filter((item) => item.pi != null)} />
      <Samples label="Rejected samples" samples={rejected} />
    </section>
  );
}

function FarmTime({ time }: { time: string }) {
  return <time dateTime={time} title={time}>{time.slice(0, 10)} {time.slice(11, 16)} civil</time>;
}

function Milestone({ label, time }: { label: string; time?: string | null }) {
  return <div><dt>{label}</dt><dd>{time ? <FarmTime time={time} /> : 'Pending'}</dd></div>;
}

function Ratio({ label, value, percent = false }: { label: string; value?: number | null; percent?: boolean }) {
  return <div><dt>{label}</dt><dd>{value == null ? 'Unavailable' : percent ? `${(value * 100).toFixed(1)}%` : value.toFixed(3)}</dd></div>;
}

function PowerRow({ label, observation }: { label: string; observation?: SampleEligibility }) {
  const sample = observation?.sample;
  return <tr>
    <th scope="row">{label}{sample && <> · <FarmTime time={sample.farm_time} /></>}</th>
    <td>{sample?.measured?.toFixed(1) ?? 'Pending'}</td><td>{sample?.expected?.toFixed(1) ?? 'Pending'}</td>
  </tr>;
}

function Samples({ label, samples }: { label: string; samples: SampleEligibility[] }) {
  return <details className="case-hypothesis">
    <summary>{label} ({samples.length})</summary>
    <ul className="recovery-samples">
      {samples.map(({ sample, phase, reasons, pi }) => (
        <li key={`${phase}-${sample.id}`}>
          <code>{sample.id}</code> · {phase} · <FarmTime time={sample.farm_time} />
          {pi != null && <> · {sample.reference_pair ? 'Installed / portable' : 'PI'} {pi.toFixed(3)}</>}
          {sample.reference_pair && <> · Installed {sample.measured ?? 'unavailable'} · portable {sample.expected ?? 'unavailable'} W/m²
            {' · '}{sample.reference_pair.installed.quality} / {sample.reference_pair.reference.quality}
            {sample.reference_pair.limitations.map((limitation) => <span key={limitation}>{limitation}</span>)}
          </>}
          {phase === 'pre_effect' && sample.measured != null && <> · {sample.measured.toFixed(1)} kW measured</>}
          {sample.poa_origin && <> · <code>{sample.poa_origin.observation_id}</code> · {sample.poa_origin.quality}
            {sample.poa_wm2 != null && ` · ${sample.poa_wm2.toFixed(1)} W/m²`}</>}
          {reasons.length > 0 && <span>{reasons.map((reason) => rejectionLabels[reason] ?? reason).join(' · ')}</span>}
        </li>
      ))}
    </ul>
  </details>;
}
