import { useState } from 'react';
import { editConnector, removeConnector, testSupabase } from './connectorApi';
import type { SnapshotEdit, SupabaseConnector } from './connectorApi';
import { grantSummary, SnapshotAccess } from './SnapshotSetup';
import { ConnectorRow, type RowStatus } from './ConnectorRow';
import type { ConnectStep } from './SupabaseConnect';
import type { AgentID } from './api';

export function supabaseStatus(connector: SupabaseConnector): RowStatus {
  const issue = connector.runtime_issue ?? connector.last_test?.issue;
  if (!connector.signed_in || issue?.code === 'source_auth') return { tone: 'warning', label: 'Needs sign-in' };
  if (!connector.config.project_ref) return { tone: 'attention', label: 'Choose a project' };
  if (issue || connector.health === 'failed') return { tone: 'warning', label: 'Needs attention' };
  return connector.enabled ? { tone: 'connected', label: 'Connected' } : { tone: 'neutral', label: 'Not enabled' };
}

/** A connected Supabase project. Setup steps reopen the connect dialog; the card keeps the everyday controls. */
export function SupabaseCard({ connector, persona, refresh, replace, expanded, agentRole, signIn, setUp }: {
  connector: SupabaseConnector; persona: string; refresh: () => void; replace: (next?: SupabaseConnector) => void;
  expanded?: boolean; agentRole?: AgentID;
  signIn?: (connector: SupabaseConnector) => void; setUp?: (connector: SupabaseConnector, step: ConnectStep) => void;
}) {
  const [panel, setPanel] = useState<'access' | 'remove'>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const test = connector.last_test;
  const issue = connector.runtime_issue ?? test?.issue;
  const status = supabaseStatus(connector);
  const ref = connector.config.project_ref;
  const passed = !!test?.passed && connector.health === 'healthy';
  const hidden = test?.capabilities?.filter((item) => !item.reviewed).length ?? 0;

  function show(next?: typeof panel) { setPanel(next); setError(''); }

  async function perform(action: () => Promise<void>) {
    setBusy(true); setError('');
    try { await action(); setPanel(undefined); }
    catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); refresh(); }
  }

  function update(edit: SnapshotEdit) {
    void perform(async () => {
      const result = await editConnector(persona, connector.id, edit);
      if (result.kind === 'supabase') replace(result);
    });
  }

  const next = status.label === 'Needs sign-in' ? signIn && <button type="button" className="primary-action" disabled={busy}
      onClick={() => signIn(connector)}>Sign in to Supabase</button>
    : !ref ? setUp && <button type="button" className="primary-action" disabled={busy}
      onClick={() => setUp(connector, 'project')}>Choose a project</button>
    : !connector.enabled && setUp ? <button type="button" className="primary-action" disabled={busy}
      onClick={() => setUp(connector, passed ? 'access' : 'project')}>Finish setup</button>
    : null;

  return <ConnectorRow name={connector.name} id={connector.id} kind="supabase" enabled={connector.enabled}
    status={status} expanded={expanded}
    subtitle={ref ? `Supabase · ${ref} · read only` : 'Supabase · no project yet'}>
    <dl className="connector-meta">
      <div><dt>Project</dt><dd>{ref ? `${connector.name} · ${ref}` : 'Not chosen'}</dd></div>
      <div><dt>Signed in</dt><dd>{!connector.signed_in ? 'No' : connector.config.auth === 'oauth' ? 'With Supabase' : 'With an access token'}</dd></div>
      <div><dt>Agents can</dt><dd>List tables and run SELECT queries{hidden ? ` · ${hidden} other ${hidden === 1 ? 'tool' : 'tools'} not offered` : ''}</dd></div>
      {passed && <div><dt>Tables</dt><dd>{test?.tables?.join(', ') || 'No public tables'}</dd></div>}
      <div><dt>Agents</dt><dd>{connector.grants.map(grantSummary).join(' · ') || 'None yet'}</dd></div>
    </dl>
    {issue && <p role="alert" className="snapshot-issues">{issue.detail}</p>}
    <div className="snapshot-actions">
      {!agentRole && next}
      {!agentRole && setUp && connector.signed_in && ref && <button type="button" disabled={busy}
        onClick={() => setUp(connector, 'project')}>Change project</button>}
      {ref && connector.signed_in && <button type="button" disabled={busy}
        onClick={() => void perform(async () => { await testSupabase(persona, connector); })}>Check connection</button>}
      {passed && <button type="button" disabled={busy} onClick={() => agentRole || !setUp ? show('access') : setUp(connector, 'access')}>Agent access</button>}
      {!agentRole && connector.enabled && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, enabled: false })}>Disable</button>}
      {!agentRole && !connector.enabled && passed && connector.grants.length > 0 && connector.resources.length > 0 && <button type="button"
        disabled={busy} onClick={() => update({ revision: connector.revision, enabled: true })}>Enable</button>}
      {agentRole ? connector.grants.some((grant) => grant.role === agentRole) && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, grants: connector.grants.filter((grant) => grant.role !== agentRole) })}>Disconnect agent</button>
        : <button type="button" disabled={busy} onClick={() => show('remove')}>Remove</button>}
    </div>
    {panel === 'access' && <SnapshotAccess key={connector.revision} connector={connector} busy={busy} save={update}
      cancel={() => show()} agentRole={agentRole} />}
    {panel === 'remove' && <div className="snapshot-form">
      <p>Remove {connector.name}, revoke its agent access and delete its stored sign-in?</p>
      <div className="snapshot-actions">
        <button type="button" className="primary-action" disabled={busy} onClick={() => void perform(async () => {
          await removeConnector(persona, connector); replace();
        })}>Remove connector</button>
        <button type="button" disabled={busy} onClick={() => show()}>Cancel</button>
      </div>
    </div>}
    {error && <p role="alert" className="snapshot-issues">{error}</p>}
  </ConnectorRow>;
}
