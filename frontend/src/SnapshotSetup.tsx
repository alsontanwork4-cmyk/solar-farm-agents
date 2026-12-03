import { useState } from 'react';
import type { FormEvent } from 'react';
import type { InspectionImportConnector, MCPConnector, SupabaseConnector, SnapshotConfig, SnapshotConnector, SnapshotEdit, SnapshotGrant, SnapshotPreview } from './connectorApi';
import { formatSnapshotValue, metricLabels, provenanceLabels } from './SnapshotEvidence';

export const roles: Record<SnapshotGrant['role'], string> = {
  farm_manager: 'Farm Manager', platform_engineer: 'Platform Engineer', field_ops_manager: 'Field Ops Manager',
};
export const identities: Record<SnapshotGrant['identities'][number], string> = {
  alice: 'Operator Alice', bob: 'Engineer Bob', 'farm-service': 'Farm service',
};
type Metric = SnapshotConfig['mapping']['metric'];
const metrics: Record<SnapshotConfig['kind'], [Metric, ...Metric[]]> = {
  telemetry: ['power_ac', 'energy_ac', 'voltage_dc', 'current_dc'],
  weather: ['irradiance', 'temperature', 'wind_speed', 'rainfall'],
};
const initial: SnapshotConfig = {
  name: '', kind: 'telemetry', format: 'csv', provenance: 'operator_upload', source_reference: '',
  mapping: { asset: 'asset_id', measured_at: 'measured_at', value: 'value', unit: 'unit', metric: 'power_ac', max_age_seconds: 86_400 },
};

function parseAliases(raw: string) {
  const aliases: [string, string][] = [];
  for (const line of raw.split('\n').filter((item) => item.trim())) {
    const [source, target, extra] = line.split('=').map((item) => item.trim());
    if (!source || !target || extra !== undefined || aliases.some(([key]) => key === source)) {
      throw new Error('Enter one unique source ID and farm ID per line, such as meter-west=GRID-01.');
    }
    aliases.push([source, target]);
  }
  return Object.fromEntries(aliases);
}

export function SnapshotForm({ connector, initialKind, save, cancel, busy, chooseCustom, chooseMedia }: {
  connector?: SnapshotConnector; save: (config: SnapshotConfig, replace: boolean) => void; cancel: () => void; busy: boolean;
  chooseCustom?: () => void;
  chooseMedia?: () => void;
  initialKind?: SnapshotConfig['kind'];
}) {
  const current = connector?.config
    ?? (initialKind ? { ...initial, kind: initialKind, mapping: { ...initial.mapping, metric: metrics[initialKind][0] } } : initial);
  const [kind, setKind] = useState(current.kind);
  const [metric, setMetric] = useState(current.mapping.metric);
  const [error, setError] = useState('');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? '').trim();
    setError('');
    try {
      save({
        name: text('name'), kind, format: text('format') === 'json' ? 'json' : 'csv',
        provenance: text('provenance') as SnapshotConfig['provenance'], source_reference: text('reference'),
        mapping: { asset: text('asset'), measured_at: text('measured'), value: text('value'), unit: text('unit'), metric,
          captured_at: text('capture') || null, quality: text('quality') || null, timezone: text('zone') || null,
          max_age_seconds: Number(text('age')), asset_ids: parseAliases(text('aliases')) },
      }, data.has('replace'));
    } catch (reason) {
      setError((reason as Error).message);
    }
  }

  return <form className="snapshot-form" onSubmit={submit} aria-label={connector ? 'Edit snapshot setup' : 'New snapshot connector'}>
    <fieldset disabled={busy}>
      <legend>{connector ? 'Snapshot setup' : 'Add snapshot connector'}</legend>
      <div className="snapshot-fields">
        <label>Connector name<input name="name" defaultValue={current.name} maxLength={80} required /></label>
        <label>Connector type<select value={kind} onChange={(event) => {
          if (event.target.value === 'inspection_media') { chooseMedia?.(); return; }
          if (event.target.value === 'mcp') { chooseCustom?.(); return; }
          const selected = event.target.value as SnapshotConfig['kind'];
          setKind(selected); setMetric(metrics[selected][0]);
        }}><option value="telemetry">Telemetry snapshot</option><option value="weather">Weather snapshot</option>
          {chooseMedia && <option value="inspection_media">Inspection media</option>}
          {chooseCustom && <option value="mcp">Custom MCP (Streamable HTTP)</option>}</select></label>
        <label>File format<select name="format" defaultValue={current.format}><option value="csv">CSV</option><option value="json">JSON</option></select></label>
        <label>Provenance<select name="provenance" defaultValue={current.provenance}>{Object.entries(provenanceLabels).map(([value, label]) =>
          <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Source reference<input name="reference" defaultValue={current.source_reference} maxLength={200}
          placeholder="Dataset or training fixture name" required /></label>
        <label>Metric<select value={metric} onChange={(event) => setMetric(event.target.value as Metric)}>
          {metrics[kind].map((value) => <option value={value} key={value}>{metricLabels[value]}</option>)}
        </select></label>
      </div>
      <h4>Column mapping</h4>
      <p className="muted">Use the exact CSV headers or JSON keys. Use ISO 8601 times with an offset or supply an IANA time zone.</p>
      <div className="snapshot-fields">
        <label>Asset ID column<input name="asset" defaultValue={current.mapping.asset} maxLength={80} required /></label>
        <label>Measurement time column<input name="measured" defaultValue={current.mapping.measured_at} maxLength={80} required /></label>
        <label>Reading value column<input name="value" defaultValue={current.mapping.value} maxLength={80} required /></label>
        <label>Unit column<input name="unit" defaultValue={current.mapping.unit} maxLength={80} required /></label>
        <label>Capture time column<input name="capture" defaultValue={current.mapping.captured_at ?? ''} maxLength={80} /></label>
        <label>Quality column<input name="quality" defaultValue={current.mapping.quality ?? ''} maxLength={80} /></label>
        <label>Time zone<input name="zone" defaultValue={current.mapping.timezone ?? ''} placeholder="Asia/Kuala_Lumpur" maxLength={80} /></label>
        <label>Stale after (seconds)<input name="age" type="number" min={60} max={31_536_000} defaultValue={current.mapping.max_age_seconds ?? 86_400} required /></label>
        <label>Asset ID aliases<textarea name="aliases" rows={2} maxLength={7500} placeholder="meter-west=GRID-01"
          defaultValue={Object.entries(current.mapping.asset_ids ?? {}).map(([source, target]) => `${source}=${target}`).join('\n')} /></label>
      </div>
      {connector?.ingestion && <label className="snapshot-check">
        <input type="checkbox" name="replace" /> Start a replacement snapshot revision
      </label>}
      {error && <p role="alert">{error}</p>}
      <div className="snapshot-actions"><button type="submit" className="primary-action">{connector ? 'Save changes' : 'Save disabled'}</button>
        <button type="button" onClick={cancel}>Cancel</button></div>
    </fieldset>
  </form>;
}

export function SnapshotAccess({ connector, save, cancel, busy, agentRole }: {
  connector: SnapshotConnector | InspectionImportConnector | MCPConnector | SupabaseConnector; save: (edit: SnapshotEdit) => void;
  cancel: () => void; busy: boolean;
  agentRole?: SnapshotGrant['role'];
}) {
  const [resources, setResources] = useState(connector.resources);
  const [grants, setGrants] = useState(connector.grants);
  const assets = !connector.last_test?.passed ? []
    : connector.kind === 'supabase' ? connector.assets : connector.last_test.discovered_assets ?? [];
  const custom = connector.kind === 'mcp';
  const media = connector.kind === 'inspection_media';
  const sharedSource = !!agentRole && connector.grants.some((grant) => grant.role !== agentRole);
  const [meter, setMeter] = useState(custom && connector.capabilities.includes('read_demo_meter'));
  const ready = assets.length > 0 && resources.length > 0 && grants.length > 0 && (!custom || meter);

  function toggleRole(role: SnapshotGrant['role'], identity: SnapshotGrant['identities'][number]) {
    const others = grants.filter((grant) => grant.role !== role);
    const current = grants.find((grant) => grant.role === role)?.identities ?? [];
    const next = current.includes(identity) ? current.filter((id) => id !== identity) : [...current, identity];
    setGrants(next.length ? [...others, { role, identities: next }] : others);
  }

  return <form className="snapshot-form" onSubmit={(event) => {
    event.preventDefault();
    save({ revision: connector.revision, resources, grants,
      ...(custom ? { capabilities: meter ? ['read_demo_meter'] : [] } : { enabled: true }) });
  }}>
    <fieldset disabled={busy}>
      <legend>Agent access</legend>
      {!assets.length && <p>{custom ? 'Pass the connection test to choose its reviewed capability and asset.'
        : connector.kind === 'supabase' ? 'Pass the connection Test to choose which farm assets this project describes.'
          : 'Test a valid snapshot to choose its assets.'}</p>}
      {sharedSource && <p className="muted">Other agents use this source. Change its shared assets and capabilities from the main Connectors page.</p>}
      {custom && assets.length > 0 && <label className="snapshot-check"><input type="checkbox" checked={meter}
        disabled={sharedSource} onChange={(event) => setMeter(event.target.checked)} /> Read synthetic meter</label>}
      {assets.length > 0 && <div className="snapshot-fields">
        <div><h4>Assets</h4>{assets.map((asset) => <label className="snapshot-check" key={asset}>
          <input type="checkbox" checked={resources.includes(asset)} disabled={sharedSource}
            onChange={() => setResources(resources.includes(asset) ? resources.filter((id) => id !== asset) : [...resources, asset])} /> {asset}
        </label>)}</div>
        <div><h4>Roles and identities</h4>{(Object.keys(roles) as SnapshotGrant['role'][]).filter((role) => (!agentRole || role === agentRole) && (!media || role === 'field_ops_manager')).flatMap((role) =>
          (Object.keys(identities) as SnapshotGrant['identities'][number][]).filter((identity) => media ? identity === 'alice' : identity !== 'farm-service').map((identity) =>
            <label className="snapshot-check" key={`${role}:${identity}`}>
              <input type="checkbox" checked={!!grants.find((grant) => grant.role === role)?.identities.includes(identity)}
                onChange={() => toggleRole(role, identity)} /> {roles[role]} · {identities[identity]}
            </label>))}</div>
      </div>}
      <div className="snapshot-actions">
        <button type="submit" className="primary-action" disabled={custom ? !assets.length : !connector.enabled && !ready}>
          {custom || connector.enabled ? 'Save access' : 'Enable connector'}</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

export function grantSummary(grant: SnapshotGrant) {
  return `${roles[grant.role]} · ${grant.identities.map((id) => identities[id]).join(', ')}`;
}

export function Preview({ preview }: { preview: SnapshotPreview }) {
  return <div>
    <p role="status">{preview.passed ? `${preview.row_count} validated rows` : `${preview.issue_count} validation issues`}</p>
    {!!preview.issues.length && <ul className="snapshot-issues">{preview.issues.map((issue, index) =>
      <li key={index}>{issue.row ? `Row ${issue.row} · ` : ''}{issue.detail}</li>)}</ul>}
    {!!preview.observations.length && <div className="snapshot-table"><table>
      <caption>Preview of {preview.observations.length} observations</caption>
      <thead><tr><th>Row</th><th>Asset</th><th>Measured (UTC)</th><th>Value</th><th>Quality</th></tr></thead>
      <tbody>{preview.observations.map((row) => <tr key={row.id}>
        <td>{row.row}</td><td>{row.asset_id}</td><td>{row.measured_at}</td><td>{formatSnapshotValue(row)}</td><td>{row.quality}</td>
      </tr>)}</tbody>
    </table></div>}
  </div>;
}
