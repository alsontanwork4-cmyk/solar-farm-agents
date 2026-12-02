import type { CaseDetail, CaseTask } from './api';
import type { components } from './api.generated';

type WeatherObservation = components['schemas']['WeatherObservation'];
type Block = WeatherObservation['blocks'][number];
type Reading = [number | string | null, string, string | null];
type Minute = {
  tick: number;
  farm_time: string;
  references: Record<string, Reading>;
  projected_ghi_wm2: number | null;
  controller: string | null;
  controller_quality?: string;
  export_limit_kw: number | null;
  export_quality: string;
  export_kw: number | null;
  blocks: Block[];
  contradictory_channels: string[];
  eligibility_limits: string[];
};

const number = (value: number | null | undefined, digits = 1) => value == null ? 'Unavailable' : value.toFixed(digits);

function Reference({ reading }: { reading?: Reading }) {
  if (!reading) return <>Unavailable</>;
  const [value, quality, observed] = reading;
  return <span title={observed ? `Observed ${observed}` : undefined}>
    {typeof value === 'number' ? number(value) : (value ?? 'Unavailable')}{quality !== 'good' && ` · ${quality}`}
  </span>;
}

export function WeatherSeries({ label, minutes }: { label: string; minutes: Minute[] }) {
  if (!minutes.length) return null;
  return <details className="case-hypothesis" open={minutes.length < 4}>
    <summary>{label} · {minutes.length} farm {minutes.length === 1 ? 'minute' : 'minutes'}</summary>
    <div className="weather-series-scroll"><table className="recovery-production" aria-label={label}>
      <thead><tr><th scope="col">Farm time</th><th scope="col">East POA</th><th scope="col">West POA</th>
        <th scope="col">GHI</th><th scope="col">Transposed GHI</th><th scope="col">Controller</th>
        <th scope="col">Grid export / limit · kW</th></tr></thead>
      <tbody>{minutes.map((minute) => <tr key={minute.tick}>
        <th scope="row"><time dateTime={minute.farm_time}>{minute.farm_time.slice(11, 16)} civil</time></th>
        <td><Reference reading={minute.references.poa_east} /></td><td><Reference reading={minute.references.poa_west} /></td>
        <td><Reference reading={minute.references.ghi} /></td><td>{number(minute.projected_ghi_wm2)}</td>
        <td>{minute.controller ?? 'Unavailable'}{minute.controller_quality && minute.controller_quality !== 'good' && ` · ${minute.controller_quality}`}</td>
        <td>{number(minute.export_kw)} / {number(minute.export_limit_kw)} · {minute.export_quality}</td>
      </tr>)}</tbody>
    </table></div>
    <p>Irradiance in W/m². Stale readings retain their source observation time.</p>
    {minutes.map((minute) => <details key={minute.tick} className="case-hypothesis">
      <summary>{minute.farm_time.slice(11, 16)} civil · affected blocks{(minute.contradictory_channels.length > 0 || minute.eligibility_limits.length > 0) && ' · evidence limits'}</summary>
      <table className="recovery-production" aria-label={`Block power at ${minute.farm_time}`}>
        <thead><tr><th scope="col">Block</th><th scope="col">Actual kW</th><th scope="col">Expected kW</th><th scope="col">Actual / expected</th></tr></thead>
        <tbody>{minute.blocks.map((block) => <tr key={block.asset_id}><th scope="row">{block.asset_id}</th>
          <td>{number(block.actual_kw)}</td><td>{number(block.expected_kw)}</td><td>{number(block.normalized, 3)}</td>
        </tr>)}</tbody>
      </table>
      {minute.contradictory_channels.length > 0 && <p className="case-problem">Contradictory channels {minute.contradictory_channels.join(', ')}</p>}
      {minute.eligibility_limits.length > 0 && <p>Evidence limits {minute.eligibility_limits.map((reason) => reason.replaceAll('_', ' ')).join(', ')}</p>}
    </details>)}
  </details>;
}

export function GateWeatherSeries({ samples }: { samples: components['schemas']['SampleEligibility'][] }) {
  const minutes = samples.flatMap(({ sample }) => sample.weather ? [{
    ...sample.weather, farm_time: sample.farm_time,
    references: Object.fromEntries(sample.weather.references.map((reading) =>
      [reading.channel, [reading.value, reading.quality, reading.observed_at_farm]])),
    controller: String(sample.weather.controller.value ?? 'Unavailable'), controller_quality: sample.weather.controller.quality,
    export_limit_kw: typeof sample.weather.export_limit.value === 'number' ? sample.weather.export_limit.value : null,
    export_kw: typeof sample.weather.grid_export.value === 'number' ? sample.weather.grid_export.value : null,
    contradictory_channels: sample.weather.contradictions, eligibility_limits: sample.weather.reasons,
  }] as Minute[] : []);
  return <WeatherSeries label="Frozen reference and follow-up series" minutes={minutes} />;
}

export function WeatherDropEvidence({ requests, tasks }: { requests: CaseDetail['evidence']; tasks: CaseTask[] }) {
  const read = tasks.find((task) => task.kind === 'diagnostic')?.runtime_observed?.tools.find(
    (tool) => tool.operation === 'reconcile_irradiance' && tool.status === 'ok')?.evidence;
  const minutes = read && typeof read.episode_id === 'string' && Array.isArray(read.minutes) ? read.minutes as Minute[] : [];
  return <section aria-label="Production drop evidence">
    {requests.filter((item) => item.rule === 'operator_request').map((item) => <p key={item.id} className="case-rule-note">
      <strong>Operator request</strong> · {item.summary} · <time dateTime={item.farm_time}>{item.farm_time.slice(11, 16)} civil</time>
    </p>)}
    {typeof read?.method === 'string' && minutes.length > 0 && <p>{read.method}</p>}
    <WeatherSeries label="Production drop and independent irradiance" minutes={minutes} />
  </section>;
}
