import { useState } from 'react';
import type { InspectionImportConnector, SupabaseConnector, SnapshotEdit, SnapshotGrant } from './connectorApi';

export const roles: Record<SnapshotGrant['role'], string> = {
  farm_manager: 'Farm Manager', platform_engineer: 'Platform Engineer', field_ops_manager: 'Field Ops Manager',
};
export const identities: Record<SnapshotGrant['identities'][number], string> = {
  alice: 'Operator Alice', bob: 'Engineer Bob', 'farm-service': 'Farm service',
};
export function SnapshotAccess({ connector, save, cancel, busy, agentRole }: {
  connector: InspectionImportConnector | SupabaseConnector; save: (edit: SnapshotEdit) => void;
  cancel: () => void; busy: boolean;
  agentRole?: SnapshotGrant['role'];
}) {
  const [resources, setResources] = useState(connector.resources);
  const [grants, setGrants] = useState(connector.grants);
  const assets = !connector.last_test?.passed ? []
    : connector.kind === 'supabase' ? connector.assets : connector.last_test.discovered_assets ?? [];
  const media = connector.kind === 'inspection_media';
  const sharedSource = !!agentRole && connector.grants.some((grant) => grant.role !== agentRole);
  const ready = assets.length > 0 && resources.length > 0 && grants.length > 0;

  function toggleRole(role: SnapshotGrant['role'], identity: SnapshotGrant['identities'][number]) {
    const others = grants.filter((grant) => grant.role !== role);
    const current = grants.find((grant) => grant.role === role)?.identities ?? [];
    const next = current.includes(identity) ? current.filter((id) => id !== identity) : [...current, identity];
    setGrants(next.length ? [...others, { role, identities: next }] : others);
  }

  return <form className="snapshot-form" onSubmit={(event) => {
    event.preventDefault();
    save({ revision: connector.revision, resources, grants,
      enabled: true });
  }}>
    <fieldset disabled={busy}>
      <legend>Agent access</legend>
      {!assets.length && <p>{connector.kind === 'supabase' ? 'Pass the connection Test to choose which farm assets this project describes.'
          : 'Test the inspection media to choose its asset.'}</p>}
      {sharedSource && <p className="muted">Other agents use this source. Change its shared assets and capabilities from the main Connectors page.</p>}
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
        <button type="submit" className="primary-action" disabled={!connector.enabled && !ready}>
          {connector.enabled ? 'Save access' : 'Enable connector'}</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

export function grantSummary(grant: SnapshotGrant) {
  return `${roles[grant.role]} · ${grant.identities.map((id) => identities[id]).join(', ')}`;
}
