import { snapshotEvidenceUrl } from './connectorApi';
import type { ImportedObservation } from './connectorApi';

export const metricLabels: Record<ImportedObservation['metric'], string> = {
  power_ac: 'AC power', energy_ac: 'AC energy', voltage_dc: 'DC voltage', current_dc: 'DC current',
  irradiance: 'Irradiance', temperature: 'Temperature', wind_speed: 'Wind speed', rainfall: 'Rainfall',
};

export const provenanceLabels: Record<ImportedObservation['provenance'], string> = {
  operator_upload: 'Operator upload', synthetic: 'Synthetic', public: 'Public',
};

export function formatSnapshotValue(row: ImportedObservation) {
  return row.value === null ? 'Missing' : `${row.value.toLocaleString('en-US', { maximumSignificantDigits: 7 })} ${row.unit}`;
}

export function SnapshotEvidence({ rows, persona }: { rows: ImportedObservation[]; persona: string }) {
  if (!rows.length) return null;
  return (
    <section className="reading-group" aria-label="Imported snapshots">
      <h5>Imported snapshots</h5>
      <dl className="readings">
        {rows.map((row) => (
          <div key={row.id}>
            <dt>{metricLabels[row.metric]}<small>{row.source_name} · {provenanceLabels[row.provenance]} snapshot · {row.quality}</small></dt>
            <dd>{formatSnapshotValue(row)}</dd>
          </div>
        ))}
      </dl>
      <details className="provenance">
        <summary>Snapshot provenance</summary>
        {rows.map((row) => (
          <dl className="provenance-facts" key={row.id}>
            <div><dt>Asset</dt><dd>{row.asset_id}</dd></div>
            <div><dt>Source</dt><dd>{row.source_name} · {row.source_reference} · revision {row.configuration_revision}</dd></div>
            <div><dt>Measured (UTC)</dt><dd>{row.measured_at}</dd></div>
            <div><dt>Original measurement time</dt><dd>{row.measured_at_original}{row.timezone && ` (${row.timezone})`}</dd></div>
            <div><dt>Captured (UTC)</dt><dd>{row.captured_at ?? 'Unavailable'}</dd></div>
            <div><dt>Retrieved (UTC)</dt><dd>{row.retrieved_at}</dd></div>
            <div><dt>Evidence</dt><dd><a href={snapshotEvidenceUrl(persona, row.id)} target="_blank" rel="noreferrer">{row.id}</a></dd></div>
          </dl>
        ))}
      </details>
    </section>
  );
}
