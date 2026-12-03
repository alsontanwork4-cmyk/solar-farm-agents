import { useState } from 'react';
import type { FormEvent } from 'react';
import { editConnector, removeConnector, testRemoteMcp } from './connectorApi';
import type { RemoteMCPConnector, RemoteMCPSetup, SnapshotEdit, SnapshotGrant, SupabaseSetup } from './connectorApi';
import { ConnectorRow } from './ConnectorRow';
import { grantSummary, identities, roles } from './SnapshotSetup';

type Save = (config: RemoteMCPSetup | SupabaseSetup) => void;

function takeSecret(form: HTMLFormElement) {
  const field = form.elements.namedItem('credential') as HTMLInputElement | null;
  const value = field?.value;
  if (field) field.value = '';
  return value ? { secret: value } : {};
}

export function SupabaseForm({ connector, busy, save, cancel }: {
  connector?: RemoteMCPConnector; reconnect?: boolean; busy: boolean; save: Save; cancel: () => void;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save({ kind: 'supabase', name: String(data.get('name')).trim(), project_ref: String(data.get('project_ref')).trim(),
      ...takeSecret(event.currentTarget) });
  }
  return <form className="snapshot-form" onSubmit={submit} autoComplete="off" aria-label={connector ? 'Reconnect Supabase' : 'New Supabase connector'}>
    <fieldset disabled={busy}>
      <legend>{connector ? 'Reconnect Supabase' : 'Connect Supabase'}</legend>
      <div className="snapshot-fields">
        <label>Connector name<input name="name" defaultValue={connector?.name ?? 'Supabase'} maxLength={80} required /></label>
        <label>Project ref<input name="project_ref" defaultValue={connector?.config.project_ref ?? ''} required
          pattern="[a-z0-9]{20}" maxLength={20} placeholder="abcdefghijklmnopqrst" /></label>
        <label>Personal access token<input name="credential" type="password" autoComplete="new-password" maxLength={512} required /></label>
      </div>
      <p className="muted">Find the project ref in your Supabase project URL. Create a token under Account → Access Tokens.
        The connection always runs in Supabase read-only mode, and agents only get the tools you approve after a test.</p>
      <div className="snapshot-actions">
        <button type="submit" className="primary-action">{connector ? 'Save credential' : 'Save disabled'}</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

export function RemoteMcpForm({ connector, reconnect, busy, save, cancel }: {
  connector?: RemoteMCPConnector; reconnect?: boolean; busy: boolean; save: Save; cancel: () => void;
}) {
  const [auth, setAuth] = useState<NonNullable<RemoteMCPSetup['auth']>>(connector?.config.auth ?? 'bearer');
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save({ kind: 'remote_mcp', name: String(data.get('name')).trim(), endpoint: String(data.get('endpoint')).trim(), auth,
      ...takeSecret(event.currentTarget) });
  }
  return <form className="snapshot-form" onSubmit={submit} autoComplete="off"
    aria-label={reconnect ? 'Reconnect MCP server' : connector ? 'Edit MCP server' : 'New MCP server connector'}>
    <fieldset disabled={busy}>
      <legend>{reconnect ? 'Reconnect MCP server' : connector ? 'Edit MCP server' : 'Connect an MCP server'}</legend>
      <div className="snapshot-fields">
        <label>Connector name<input name="name" defaultValue={connector?.name} maxLength={80} required /></label>
        <label>Server URL<input name="endpoint" type="url" defaultValue={connector?.config.endpoint} maxLength={500} required
          placeholder="https://example.com/mcp" /></label>
        <label>Authentication<select value={auth} onChange={(event) => setAuth(event.target.value as typeof auth)}>
          <option value="bearer">Bearer token</option><option value="api_key">X-API-Key header</option>
          <option value="none">No authentication</option>
        </select></label>
        {auth !== 'none' && <label>Access token<input name="credential" type="password" autoComplete="new-password" maxLength={512}
          required={!!reconnect || !connector || auth !== connector.config.auth} /></label>}
      </div>
      <p className="muted">Use the server's Streamable HTTP URL over HTTPS. Keep tokens out of the URL. Agents only get tools the
        server declares read-only and that you approve after a test.</p>
      <div className="snapshot-actions">
        <button type="submit" className="primary-action">{reconnect ? 'Save credential' : connector ? 'Save changes' : 'Save disabled'}</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

function ToolAccess({ connector, busy, save, cancel, agentRole }: {
  connector: RemoteMCPConnector; busy: boolean; save: (edit: SnapshotEdit) => void; cancel: () => void;
  agentRole?: SnapshotGrant['role'];
}) {
  const tools = connector.last_test?.passed ? connector.last_test.tools ?? [] : [];
  const [approved, setApproved] = useState(connector.capabilities);
  const [grants, setGrants] = useState(connector.grants);
  const shared = !!agentRole && connector.grants.some((grant) => grant.role !== agentRole);

  function toggleRole(role: SnapshotGrant['role'], identity: SnapshotGrant['identities'][number]) {
    const others = grants.filter((grant) => grant.role !== role);
    const current = grants.find((grant) => grant.role === role)?.identities ?? [];
    const next = current.includes(identity) ? current.filter((id) => id !== identity) : [...current, identity];
    setGrants(next.length ? [...others, { role, identities: next }] : others);
  }

  return <form className="snapshot-form" aria-label="Tools and agent access" onSubmit={(event) => {
    event.preventDefault();
    save({ revision: connector.revision, capabilities: approved, grants });
  }}>
    <fieldset disabled={busy}>
      <legend>Tools and agent access</legend>
      {!tools.length && <p>Pass the connection test to review this server's tools.</p>}
      {shared && <p className="muted">Other agents use this source. Change its approved tools from the main Connectors page.</p>}
      {!!tools.length && <div className="remote-tools" role="group" aria-label="Approved tools">
        {tools.map((tool) => <label className="remote-tool" key={tool.name} data-grantable={tool.grantable}>
          <input type="checkbox" aria-label={tool.name} checked={approved.includes(tool.name)} disabled={!tool.grantable || shared}
            onChange={() => setApproved(approved.includes(tool.name) ? approved.filter((name) => name !== tool.name) : [...approved, tool.name])} />
          <span><strong>{tool.name}</strong><small>{tool.description || 'No description.'}</small>
            <small className="remote-tool-review">{tool.grantable ? 'Read-only' : 'Not available'} · {tool.review}</small></span>
        </label>)}
      </div>}
      {!!tools.length && <div><h4>Agents</h4>{(Object.keys(roles) as SnapshotGrant['role'][]).filter((role) => !agentRole || role === agentRole)
        .flatMap((role) => (['alice', 'bob'] as const).map((identity) => <label className="snapshot-check" key={`${role}:${identity}`}>
          <input type="checkbox" checked={!!grants.find((grant) => grant.role === role)?.identities.includes(identity)}
            onChange={() => toggleRole(role, identity)} /> {roles[role]} · {identities[identity]}
        </label>))}</div>}
      <div className="snapshot-actions">
        <button type="submit" className="primary-action" disabled={!tools.length}>Save access</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

export function RemoteMcpCard({ connector, persona, refresh, replace, expanded, agentRole }: {
  connector: RemoteMCPConnector; persona: string; refresh: () => void; replace: (next?: RemoteMCPConnector) => void;
  expanded?: boolean; agentRole?: SnapshotGrant['role'];
}) {
  const [panel, setPanel] = useState<'edit' | 'reconnect' | 'access' | 'remove'>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const test = connector.last_test;
  const issue = connector.runtime_issue ?? test?.issue;
  const supabase = connector.kind === 'supabase';
  const canEnable = !!test?.passed && connector.capabilities.length > 0 && connector.grants.length > 0;
  let host = connector.config.endpoint;
  try { host = new URL(connector.config.endpoint).host; } catch { /* keep the raw endpoint */ }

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
      if (result.kind === 'remote_mcp' || result.kind === 'supabase') replace(result);
    });
  }

  const Form = supabase ? SupabaseForm : RemoteMcpForm;
  return <ConnectorRow name={connector.name} id={connector.id} kind={connector.kind} enabled={connector.enabled}
    health={issue ? 'failed' : connector.health} expanded={expanded}
    subtitle={supabase ? `Supabase · ${connector.config.project_ref} · read-only` : `MCP server · ${host}`}>
    <dl className="connector-meta">
      <div><dt>{supabase ? 'Project' : 'Server URL'}</dt><dd>{supabase ? connector.config.project_ref : connector.config.endpoint}</dd></div>
      <div><dt>Last test</dt><dd>{test ? `${test.passed ? 'Passed' : 'Failed'} · ${new Date(test.tested_at).toLocaleString()}` : 'No test yet'}</dd></div>
      {test?.server_name && <div><dt>Server</dt><dd>{test.server_name} {test.server_version} · MCP {test.protocol}</dd></div>}
      <div><dt>Approved tools</dt><dd>{connector.capabilities.join(', ') || 'None approved'}</dd></div>
      <div><dt>Agents</dt><dd>{connector.grants.map(grantSummary).join(' · ') || 'None selected'}</dd></div>
    </dl>
    {issue && <p role="alert" className="snapshot-issues">{issue.detail}</p>}
    <div className="snapshot-actions">
      <button type="button" disabled={busy} onClick={() => void perform(async () => { await testRemoteMcp(persona, connector); })}>Test</button>
      {!agentRole && <button type="button" disabled={busy} onClick={() => show('edit')}>Edit</button>}
      {issue?.code === 'source_auth' && <button type="button" disabled={busy} onClick={() => show('reconnect')}>Reconnect</button>}
      <button type="button" disabled={busy} onClick={() => show('access')}>Tools and access</button>
      {connector.enabled ? !agentRole && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, enabled: false })}>Disable</button>
        : <button type="button" className="primary-action" disabled={busy || !canEnable}
          onClick={() => update({ revision: connector.revision, enabled: true })}>Enable connector</button>}
      {agentRole ? connector.grants.some((grant) => grant.role === agentRole) && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, grants: connector.grants.filter((grant) => grant.role !== agentRole) })}>Disconnect agent</button>
        : <button type="button" disabled={busy} onClick={() => show('remove')}>Remove</button>}
    </div>
    {(panel === 'edit' || panel === 'reconnect') && <Form key={panel} connector={connector} reconnect={panel === 'reconnect'}
      busy={busy} cancel={() => show()} save={(config) => update({ revision: connector.revision, config })} />}
    {panel === 'access' && <ToolAccess key={connector.revision} connector={connector} busy={busy} save={update}
      cancel={() => show()} agentRole={agentRole} />}
    {panel === 'remove' && <div className="snapshot-form">
      <p>Remove {connector.name}, delete its saved token and revoke its agent access?</p>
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
