import { Activity, Info, SquareStack } from 'lucide-react';
import type { FarmSnapshot, Observation } from './api';
import { SnapshotEvidence } from './SnapshotEvidence';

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
