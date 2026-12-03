import { useState } from 'react';
import type { FormEvent } from 'react';
import { editConnector, removeConnector, testCustomMcp } from './connectorApi';
import type { MCPConnector, MCPSetup, SnapshotEdit } from './connectorApi';
import { grantSummary, SnapshotAccess } from './SnapshotSetup';
import { ConnectorRow } from './ConnectorRow';
import type { AgentID } from './api';

export function CustomMcpForm({ connector, reconnect, busy, save, cancel, chooseSnapshot }: {
  connector?: MCPConnector; reconnect?: boolean; busy: boolean; save: (config: MCPSetup) => void;
  cancel: () => void; chooseSnapshot?: () => void;
}) {
  const [auth, setAuth] = useState<NonNullable<MCPSetup['auth']>>(connector?.config.auth ?? 'none');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const credential = form.elements.namedItem('credential') as HTMLInputElement | null;
    const secret = credential?.value;
    if (credential) credential.value = '';
    save({ name: String(data.get('name')).trim(), endpoint: String(data.get('endpoint')).trim(),
      kind: 'mcp', auth, ...(secret ? { secret } : {}) });
  }

  return <form className="snapshot-form" onSubmit={submit} autoComplete="off"
    aria-label={reconnect ? 'Reconnect custom MCP' : connector ? 'Edit custom MCP' : 'New custom MCP connector'}>
    <fieldset disabled={busy}>
      <legend>{reconnect ? 'Reconnect custom MCP' : connector ? 'Streamable HTTP setup' : 'Add custom MCP connector'}</legend>
      <div className="snapshot-fields">
        {chooseSnapshot && <label>Connector type<select value="mcp" onChange={(event) => { if (event.target.value !== 'mcp') chooseSnapshot(); }}>
          <option value="snapshot">Telemetry or weather snapshot</option><option value="mcp">Custom MCP (Streamable HTTP)</option>
        </select></label>}
        <label>Connector name<input name="name" defaultValue={connector?.name} maxLength={80} required /></label>
        <label>Streamable HTTP endpoint<input name="endpoint" type="url" defaultValue={connector?.config.endpoint}
          placeholder="http://127.0.0.1:8769/mcp" maxLength={300} required /></label>
        <label>Authentication<select value={auth} onChange={(event) => setAuth(event.target.value as typeof auth)}>
          <option value="none">No authentication</option><option value="bearer">Bearer token</option>
          <option value="api_key">X-API-Key header</option>
        </select></label>
        {auth !== 'none' && <label>Source credential<input name="credential" type="password" autoComplete="new-password"
          maxLength={512} required={!!reconnect || !connector || auth !== connector.config.auth} /></label>}
      </div>
      <p className="muted">Use a backend-approved HTTPS endpoint or the configured local demo listener.</p>
      {auth !== 'none' && connector && !reconnect && <p className="muted">Leave the credential blank to keep it for this endpoint.</p>}
      <div className="snapshot-actions">
        <button type="submit" className="primary-action">{reconnect ? 'Save credential' : connector ? 'Save changes' : 'Save disabled'}</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

export function CustomMcpCard({ connector, persona, refresh, replace, expanded, agentRole }: {
  connector: MCPConnector; persona: string; refresh: () => void; replace: (next?: MCPConnector) => void;
  expanded?: boolean; agentRole?: AgentID;
}) {
  const [panel, setPanel] = useState<'edit' | 'reconnect' | 'access' | 'remove'>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const test = connector.last_test;
  const issue = connector.runtime_issue ?? test?.issue;
  const canEnable = !!test?.passed && connector.health === 'healthy' && connector.capabilities.length > 0 &&
    connector.resources.length > 0 && connector.grants.length > 0;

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
      if (result.kind === 'mcp') replace(result);
    });
  }

  return <ConnectorRow name={connector.name} id={connector.id} kind="mcp" enabled={connector.enabled}
    health={issue ? 'failed' : connector.health} expanded={expanded} subtitle="Custom MCP · Streamable HTTP"
    description="MCP server over Streamable HTTP. A passing Test lists its tools; agents can call only reviewed tools on the resources you grant.">
    <dl className="connector-meta">
      <div><dt>Endpoint</dt><dd>{connector.config.endpoint}</dd></div>
      <div><dt>Configuration</dt><dd>Revision {connector.configuration_revision}</dd></div>
      <div><dt>Health</dt><dd>{{ healthy: 'Passed', failed: 'Failed', untested: 'Untested' }[connector.health]}</dd></div>
      <div><dt>Last test</dt><dd>{test ? `${test.passed ? 'Passed' : 'Failed'} · ${test.tested_at}` : 'No test yet'}</dd></div>
      {test?.server_name && <div><dt>Server</dt><dd>{test.server_name} {test.server_version} · MCP {test.protocol}</dd></div>}
      <div><dt>Capabilities</dt><dd>{test?.capabilities?.length ? <ul>{test.capabilities.map((item) =>
        <li key={item.name}>{item.name} · {item.reviewed ? connector.capabilities.includes('read_demo_meter') ? 'Granted' : 'Reviewed read' : 'Unsupported'}</li>)}</ul> : 'Test to discover'}</dd></div>
      <div><dt>Resources</dt><dd>{connector.resources.join(', ') || 'None selected'}</dd></div>
      <div><dt>Agent grants</dt><dd>{connector.grants.map(grantSummary).join(' · ') || 'None selected'}</dd></div>
    </dl>
    {issue && <p role="alert" className="snapshot-issues">{issue.detail}</p>}
    <div className="snapshot-actions">
      <button type="button" disabled={busy} onClick={() => void perform(async () => { await testCustomMcp(persona, connector); })}>Test</button>
      {!agentRole && <button type="button" disabled={busy} onClick={() => show('edit')}>Edit</button>}
      {issue?.code === 'source_auth' && <button type="button" disabled={busy} onClick={() => show('reconnect')}>Reconnect</button>}
      <button type="button" disabled={busy} onClick={() => show('access')}>Agent access</button>
      {connector.enabled ? !agentRole && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, enabled: false })}>Disable</button>
        : <button type="button" className="primary-action" disabled={busy || !canEnable}
          onClick={() => update({ revision: connector.revision, enabled: true })}>Enable connector</button>}
      {agentRole ? connector.grants.some((grant) => grant.role === agentRole) && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, grants: connector.grants.filter((grant) => grant.role !== agentRole) })}>Disconnect agent</button>
        : <button type="button" disabled={busy} onClick={() => show('remove')}>Remove</button>}
    </div>
    {(panel === 'edit' || panel === 'reconnect') && <CustomMcpForm key={panel} connector={connector} reconnect={panel === 'reconnect'}
      busy={busy} cancel={() => show()} save={(config) => update({ revision: connector.revision, config })} />}
    {panel === 'access' && <SnapshotAccess key={connector.revision} connector={connector} busy={busy} save={update} cancel={() => show()} agentRole={agentRole} />}
    {panel === 'remove' && <div className="snapshot-form">
      <p>Remove {connector.name} and revoke its current grants?</p>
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
