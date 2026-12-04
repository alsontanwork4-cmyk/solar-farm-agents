import { Activity, ChevronLeft, Info, SquareStack } from 'lucide-react';
import type { FarmSnapshot, Observation, VsfDevice, VsfInverterRealtime, VsfStringReading } from './api';
import { assetHref } from './FarmMap';
import { stringName } from './platformMap';
import { SnapshotEvidence } from './SnapshotEvidence';
import {
  UNKNOWN, formatCount, formatMeasure, formatPlatformTime, formatPower, formatRatio, formatState, formatYesNo,
} from './vsfFormat';

const qualities: Record<Observation['quality'], string> = {
  fixture: 'Synthetic sample',
  good: 'Synthetic sample',
  stale: 'Stale sample',
  missing: 'Sample missing',
  not_instrumented: 'Sensor not installed',
};

function formatReading(observation: Observation) {
  if (observation.value === null) return '—';
  return typeof observation.value === 'number'
    ? `${observation.value.toLocaleString('en-US', { maximumFractionDigits: 2 })} ${observation.unit}`
    : observation.value;
}

export function AssetDetails({ snapshot, persona, showImports }: { snapshot: FarmSnapshot; persona: string; showImports: boolean }) {
  const { asset, ancestry, observations } = snapshot;
  const scopes = new Map<string, Observation[]>();
  for (const observation of observations) {
    const group = scopes.get(observation.asset_id) ?? [];
    group.push(observation);
    scopes.set(observation.asset_id, group);
  }

  return (
    <section className="card detail-card" id="asset-details" aria-labelledby="detail-title">
      <div className="section-top">
        <div className="section-title"><SquareStack size={18} /><h2 id="detail-title">Asset details</h2></div>
      </div>
      <div className="detail-body">
        <div className="asset-heading">
          <h3>{asset.label}</h3>
          <code>{asset.id}</code>
        </div>
        <dl className="asset-facts">
          {asset.dc_kw !== null && <div><dt>DC nameplate</dt><dd>{asset.dc_kw.toLocaleString('en-US')} kW</dd></div>}
          {asset.ac_kw !== null && <div><dt>AC nameplate</dt><dd>{asset.ac_kw.toLocaleString('en-US')} kW</dd></div>}
          {asset.position.row_id && <div><dt>Physical row</dt><dd><code>{asset.position.row_id}</code></dd></div>}
        </dl>
        <div className="reading-section">
          <div className="reading-header"><Activity size={17} /><h4>Measurements & evidence</h4></div>
          {scopes.size === 0 && <p className="muted">No samples are available for this asset.</p>}
          {Array.from(scopes, ([scopeId, rows]) => {
            const scopeLabel = ancestry.find((parent) => parent.id === scopeId)?.label
              ?? (scopeId === snapshot.export_meter_id ? 'grid export meter' : scopeId);
            return (
              <div className="reading-group" key={scopeId}>
                {scopeId !== asset.id && <h5>Observed at {scopeLabel}</h5>}
                <dl className="readings">
                  {rows.map((row) => (
                    <div key={row.id}>
                      <dt>{row.label}<small>{qualities[row.quality]}</small></dt>
                      <dd>{formatReading(row)}</dd>
                    </div>
                  ))}
                </dl>
                <details className="provenance">
                  <summary>Reading provenance</summary>
                  {rows.map((row) => (
                    <dl className="provenance-facts" key={row.id}>
                      <div><dt>Channel</dt><dd><code>{row.channel}</code></dd></div>
                      <div><dt>Asset scope</dt><dd><code>{row.asset_id}</code></dd></div>
                      <div><dt>Source</dt><dd>{row.source_id}</dd></div>
                      <div><dt>Observed civil time</dt><dd>{row.observed_at_farm ?? 'Unavailable'}</dd></div>
                      {row.scheduled_at_farm && <div><dt>Scheduled civil time</dt><dd>{row.scheduled_at_farm}</dd></div>}
                      <div><dt>Arrival time</dt><dd>{row.arrived_at ?? 'Unavailable'}</dd></div>
                    </dl>
                  ))}
                </details>
              </div>
            );
          })}
          {showImports && <SnapshotEvidence rows={snapshot.imported_observations ?? []} persona={persona} />}
          {(asset.kind === 'module' || asset.kind === 'string') && (
            <p className="scope-note"><Info size={16} /> MPPT readings cover both strings. Locating a fault here requires finer evidence.</p>
          )}
        </div>
      </div>
    </section>
  );
}

function lowStrings(reading: VsfInverterRealtime | undefined) {
  const summary = reading?.strings_summary;
  if (!summary || typeof summary.total !== 'number' || typeof summary.low !== 'number' || typeof summary.zero !== 'number') {
    return UNKNOWN;
  }
  return `${summary.low + summary.zero} of ${summary.total}`;
}

/** Platform devices: the plant's inverters, or one inverter with its strings against their baseline. */
export function PlatformAssetDetails({ plantId, plantName, inverters, readings, inverter, strings, stringId, stringsError, error }: {
  plantId: string;
  plantName: string;
  inverters: VsfDevice[];
  readings: VsfInverterRealtime[];
  inverter?: VsfDevice;
  strings?: VsfStringReading[];
  stringId?: string;
  stringsError?: string;
  error?: string;
}) {
  const reading = (id: string) => readings.find((item) => item.device_id === id);
  return (
    <section className="card detail-card platform-details" id="asset-details" aria-labelledby="detail-title">
      <div className="section-top">
        <div className="section-title"><SquareStack size={18} /><h2 id="detail-title">Asset details</h2></div>
        {inverter && <a className="detail-back" href={assetHref(plantId)}><ChevronLeft size={14} aria-hidden="true" /> All inverters</a>}
      </div>
      <div className="detail-body">
        {error && <p className="detail-problem" role="alert">{error}</p>}
        {inverter
          ? <InverterDetails inverter={inverter} reading={reading(inverter.device_id)} strings={strings} stringId={stringId}
            error={stringsError} />
          : <>
            <div className="asset-heading"><h3>{plantName}</h3><code>{plantId}</code></div>
            <div className="platform-table-wrap">
              <table className="platform-table" aria-labelledby="inverters-title">
                <caption id="inverters-title">Inverters</caption>
                <thead><tr>
                  <th scope="col">Inverter</th><th scope="col">State</th><th scope="col">AC power</th>
                  <th scope="col">Energy today</th><th scope="col">Low strings</th><th scope="col">As of</th>
                </tr></thead>
                <tbody>
                  {inverters.map((device) => {
                    const row = reading(device.device_id);
                    const low = (row?.strings_summary?.low ?? 0) + (row?.strings_summary?.zero ?? 0);
                    return <tr key={device.device_id} data-attention={row?.online === false || low > 0 ? 'true' : undefined}>
                      <th scope="row"><a href={assetHref(device.device_id)}>{device.name ?? device.device_id}</a></th>
                      <td>{row?.online === false ? 'Offline' : formatState(row?.state)}</td>
                      <td>{formatPower(row?.ac_power_kw)}</td>
                      <td>{formatMeasure(row?.energy_today_kwh, 'kWh')}</td>
                      <td className="attention-cell">{lowStrings(row)}</td>
                      <td>{formatPlatformTime(row?.as_of)}</td>
                    </tr>;
                  })}
                </tbody>
              </table>
            </div>
            <p className="scope-note"><Info size={16} /> Unknown means the platform has no observed value. It is never shown as 0.</p>
          </>}
      </div>
    </section>
  );
}

function InverterDetails({ inverter, reading, strings, stringId, error }: {
  inverter: VsfDevice;
  reading?: VsfInverterRealtime;
  strings?: VsfStringReading[];
  stringId?: string;
  error?: string;
}) {
  const id = inverter.device_id;
  return <>
    <div className="asset-heading"><h3>{inverter.name ?? id}</h3><code>{id}</code></div>
    <dl className="asset-facts">
      <div><dt>Model</dt><dd>{inverter.model ?? UNKNOWN}</dd></div>
      <div><dt>Rated power</dt><dd>{formatPower(inverter.rated_power_kw)}</dd></div>
      <div><dt>State</dt><dd>{reading?.online === false ? 'Offline' : formatState(reading?.state)}</dd></div>
      <div><dt>AC power</dt><dd>{formatPower(reading?.ac_power_kw)}</dd></div>
      <div><dt>DC power</dt><dd>{formatPower(reading?.dc_power_kw)}</dd></div>
      <div><dt>Efficiency</dt><dd>{formatRatio(reading?.efficiency)}</dd></div>
      <div><dt>Internal temperature</dt><dd>{formatMeasure(reading?.internal_temp_c, '°C')}</dd></div>
      <div><dt>Energy today</dt><dd>{formatMeasure(reading?.energy_today_kwh, 'kWh')}</dd></div>
      <div><dt>As of</dt><dd>{formatPlatformTime(reading?.as_of)}</dd></div>
    </dl>
    <div className="reading-section">
      <div className="reading-header"><Activity size={17} /><h4 id="strings-title">Strings of {id}</h4></div>
      {error && <p className="detail-problem" role="alert">{error}</p>}
      {!error && !strings && <p className="muted" role="status">Loading strings…</p>}
      {strings && <div className="platform-table-wrap">
        <table className="platform-table" aria-labelledby="strings-title">
          <thead><tr>
            <th scope="col">String</th><th scope="col">MPPT</th><th scope="col">Power</th><th scope="col">Baseline ratio</th>
            <th scope="col">Peer ratio</th><th scope="col">Comparable</th><th scope="col">Status</th>
          </tr></thead>
          <tbody>
            {strings.map((row) => <tr key={row.string_id} aria-current={row.string_id === stringId ? 'true' : undefined}
              data-attention={row.status === 'low' || row.status === 'zero' ? 'true' : undefined}>
              <th scope="row"><a href={assetHref(row.string_id)} title={row.string_id}>{stringName(row.string_id, id)}</a></th>
              <td>{formatCount(row.mppt)}</td>
              <td>{formatPower(row.power_kw)}</td>
              <td>{formatRatio(row.baseline_ratio)}</td>
              <td>{formatRatio(row.peer_ratio)}</td>
              <td>{formatYesNo(row.comparable)}</td>
              <td className="attention-cell">{formatState(row.status)}</td>
            </tr>)}
          </tbody>
        </table>
      </div>}
      <p className="scope-note"><Info size={16} /> Baseline ratio compares each string with its own history; a ratio
        is only meaningful where the platform marks it comparable.</p>
    </div>
  </>;
}
