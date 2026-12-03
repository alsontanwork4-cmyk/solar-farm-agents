import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { editConnector, loadConnectors, removeConnector, saveConnector, setupPreviewUrl, snapshotEvidenceUrl, testConnector, testInspectionMedia } from './connectorApi';
import type { InspectionImportConfig, InspectionImportConnector, MCPConnector, MCPSetup, RemoteMCPConnector, RemoteMCPSetup, SimulatorConnector,
  SnapshotConfig, SnapshotConnector, SnapshotEdit, SupabaseConnector } from './connectorApi';
import { CustomMcpCard, CustomMcpForm } from './CustomMcpSetup';
import { RemoteMcpCard, RemoteMcpForm } from './RemoteMcpSetup';
import { SupabaseCard } from './SupabaseSetup';
import { SupabaseConnect, type ConnectStart, type ConnectStep } from './SupabaseConnect';
import { openSignInWindow, signInReturn } from './supabaseSignIn';
import { provenanceLabels } from './SnapshotEvidence';
import { grantSummary, Preview, roles, SnapshotAccess, SnapshotForm } from './SnapshotSetup';
import { InspectionImportForm, InspectionUpload } from './InspectionImportSetup';
import { InspectionSnapshot } from './ImportedInspection';
import { ConnectorRow, kindCategory, type ConnectorCategory, type ConnectorKind } from './ConnectorRow';
import { catalog, ConnectedStack, ConnectorGallery, ConnectorToolbar, type SetupKind } from './ConnectorGallery';
import type { AgentID } from './api';
import './connectors.css';

type ImportedConnector = SnapshotConnector | InspectionImportConnector;
type AnyConnector = SimulatorConnector | ImportedConnector | MCPConnector | SupabaseConnector | RemoteMCPConnector;

const kindLabels: Record<ConnectorKind, string> = {
  simulator: 'Built in simulator', supabase: 'Supabase database MCP server', remote_mcp: 'Remote MCP server', mcp: 'Demo meter MCP server', telemetry: 'Telemetry file', weather: 'Weather file', inspection_media: 'Inspection media',
};

function matches(item: { name: string; kind: ConnectorKind }, query: string, category: 'all' | ConnectorCategory) {
  if (category !== 'all' && kindCategory[item.kind] !== category) return false;
  const needle = query.trim().toLowerCase();
  return !needle || `${item.name} ${kindLabels[item.kind]}`.toLowerCase().includes(needle);
}

export function Connectors({ persona, operator, scopeChanges, connected, refreshFarm, agentRole }: {
  persona: string; operator: boolean; scopeChanges: number; connected: boolean; refreshFarm: () => void;
  agentRole?: AgentID;
}) {
  const [items, setItems] = useState<AnyConnector[]>();
  const [verifiedScope, setVerifiedScope] = useState<number>();
  const [adding, setAdding] = useState<Exclude<SetupKind, 'supabase'>>();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState<'all' | ConnectorCategory>('all');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loadError, setLoadError] = useState('');
  const [reload, setReload] = useState(0);
  const [createdId, setCreatedId] = useState<string>();
  const [showAvailable, setShowAvailable] = useState(false);
  const [connecting, setConnecting] = useState<ConnectStart>();
  // A sign-in that came back to this whole page (its window was blocked) resumes the connect dialog.
  const [returned, setReturned] = useState(() => agentRole ? undefined : signInReturn());

  useEffect(() => {
    if (!returned || !items) return;
    const source = items.find((item): item is SupabaseConnector => item.id === returned.source && item.kind === 'supabase');
    if (source) {
      setCreatedId(source.id);
      setConnecting(returned.outcome === 'signed_in' ? { source, step: 'project' }
        : { source, step: 'signing-in', error: 'Sign-in didn’t finish. It was turned down, failed or took too long.' });
    }
    setReturned(undefined);
    // Drop the one-time sign-in result so a reload or shared link does not repeat it.
    const url = new URL(window.location.href);
    url.searchParams.delete('supabase');
    url.hash = '';
    window.history.replaceState(window.history.state, '', url);
  }, [returned, items]);

  useEffect(() => {
    const controller = new AbortController();
    loadConnectors(persona, controller.signal).then((registry) => {
      if (!controller.signal.aborted) {
        setItems(registry);
        setVerifiedScope(scopeChanges);
        setLoadError('');
      }
    }).catch((reason: Error) => {
      if (!controller.signal.aborted) setLoadError(reason.message);
    });
    return () => controller.abort();
  }, [persona, reload, scopeChanges]);

  function refresh() {
    setReload((value) => value + 1);
    refreshFarm();
  }

  const connectorChanged = useCallback((next?: SupabaseConnector) => {
    if (next) setItems((current) => current?.map((entry) => entry.id === next.id ? next : entry));
    setReload((value) => value + 1);
  }, []);

  /** Connect Supabase like an app: no form, straight to Supabase sign-in in its own window. */
  function connectSupabase() {
    const popup = openSignInWindow();
    setError(''); setBusy(true);
    saveConnector(persona, { kind: 'supabase', name: 'Supabase', auth: 'oauth' }).then((connector) => {
      if (connector.kind !== 'supabase') return;
      setItems((current) => current && [...current, connector]);
      setCreatedId(connector.id);
      setConnecting({ source: connector, step: 'signing-in', fresh: true, popup });
    }).catch((reason: Error) => {
      popup?.close(); setError(reason.message);
    }).finally(() => setBusy(false));
  }

  function signInAgain(source: SupabaseConnector) {
    setConnecting({ source, step: 'signing-in', popup: openSignInWindow() });
  }

  function setUpSupabase(source: SupabaseConnector, step: ConnectStep) {
    setConnecting({ source, step });
  }

  async function save(config: SnapshotConfig | InspectionImportConfig | MCPSetup | RemoteMCPSetup) {
    setError(''); setBusy(true);
    try {
      const connector = await saveConnector(persona, config);
      setCreatedId(connector.id);
      setItems((current) => current && [...current, connector]);
      setAdding(undefined); refresh();
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function cancel() { setAdding(undefined); setError(''); }

  function replace(id: string, next?: ImportedConnector | MCPConnector | SupabaseConnector | RemoteMCPConnector) {
    setItems((current) => current?.flatMap((entry) => entry.id === id ? next ? [next] : [] : [entry]));
  }

  const assigned = items?.filter((item) => !agentRole || showAvailable || item.id === createdId
    || item.grants.some((grant) => grant.role === agentRole));
  const visibleItems = agentRole ? assigned : assigned?.filter((item) => matches(item, query, category));
  const gallery = catalog.filter((entry) => matches(entry, query, category));
  const connectedKinds = (items ?? []).filter((item) => item.enabled).map((item) => item.kind);
  const headingId = agentRole ? `connectors-${agentRole}` : 'connectors-title';
  const selected = catalog.find((entry) => entry.kind === adding);
  return <section className="connectors" id={agentRole ? undefined : 'connectors'} aria-labelledby={headingId} data-mode={agentRole ? 'agent' : 'page'}>
    <div className="connector-page-heading">
      <div><h2 id={headingId}>{agentRole ? 'Agent connectors' : 'Connectors'}</h2>
        <p>{agentRole ? `Sources available to ${roles[agentRole]}.` : 'Connect MCP servers, data files and inspection media, then choose what each agent can read.'}</p></div>
      <div className="connector-heading-actions">
        {!agentRole && <ConnectedStack kinds={connectedKinds} />}
        {operator && <button type="button" className="primary-action" onClick={() => setAdding('telemetry')} disabled={!!adding}>+ Add connector</button>}
      </div>
    </div>
    {!agentRole && <ConnectorToolbar query={query} setQuery={setQuery} category={category} setCategory={setCategory} />}
    {agentRole && operator && <label className="connector-available"><input type="checkbox" checked={showAvailable}
      onChange={(event) => setShowAvailable(event.target.checked)} /> Show other workspace connectors to assign</label>}
    {adding && <div className="connector-sheet">
      {selected && <p className="connector-sheet-hint">{selected.detail}</p>}
      {adding === 'remote_mcp' ? <RemoteMcpForm busy={busy} cancel={cancel} save={save} />
        : adding === 'mcp' ? <CustomMcpForm busy={busy} cancel={cancel} chooseSnapshot={() => setAdding('telemetry')} save={save} />
        : adding === 'inspection_media'
          ? <InspectionImportForm busy={busy} cancel={cancel} chooseSnapshot={() => setAdding('telemetry')} save={save} />
          : <SnapshotForm key={adding} initialKind={adding} busy={busy} cancel={cancel} chooseCustom={() => setAdding('mcp')}
              chooseMedia={() => setAdding('inspection_media')} save={save} />}
      {error && <p role="alert">{error}</p>}
    </div>}
    {error && !adding && <p role="alert" className="connector-notice" data-outcome="failed">{error}
      <button type="button" onClick={() => setError('')}>Dismiss</button></p>}
    {connecting && <SupabaseConnect key={`${connecting.source.id}:${connecting.step}`} start={connecting} persona={persona}
      changed={connectorChanged} close={() => { setConnecting(undefined); refresh(); }} />}
    {!agentRole && <div className="connector-section-head"><h3>Connected</h3>{visibleItems && <span>{visibleItems.length}</span>}</div>}
    <div className="connector-list">
      {loadError && <p role="alert">{loadError} <button type="button" onClick={refresh}>Retry</button></p>}
      {!items && !loadError && <p role="status">Loading connectors…</p>}
      {items && !visibleItems?.length && <p className="connector-empty">{agentRole ? 'No sources assigned to this agent yet.' : 'No connected sources match.'}</p>}
      {visibleItems?.map((item) => item.kind === 'simulator'
        ? <Simulator key={item.id} connector={item} agentRole={agentRole} />
        : item.kind === 'supabase'
          ? <SupabaseCard key={item.id} connector={item} persona={persona} refresh={refresh} expanded={item.id === createdId}
              agentRole={agentRole} replace={(next) => replace(item.id, next)}
              signIn={operator && !agentRole ? signInAgain : undefined} setUp={operator && !agentRole ? setUpSupabase : undefined} />
        : item.kind === 'remote_mcp'
          ? <RemoteMcpCard key={item.id} connector={item} persona={persona} refresh={refresh} expanded={item.id === createdId}
              agentRole={agentRole} replace={(next) => replace(item.id, next)} />
        : item.kind === 'mcp'
          ? <CustomMcpCard key={item.id} connector={item} persona={persona} refresh={refresh} expanded={item.id === createdId}
              agentRole={agentRole} replace={(next) => replace(item.id, next)} />
          : <SnapshotCard key={item.id} connector={item} persona={persona} operator={operator} previewCurrent={connected && verifiedScope === scopeChanges}
              expanded={item.id === createdId} agentRole={agentRole}
              refresh={refresh} replace={(next) => replace(item.id, next)} />)}
    </div>
    {operator && !!gallery.length && <ConnectorGallery entries={gallery} disabled={!!adding || busy || !!connecting} connect={(kind) => {
      if (kind === 'supabase') { connectSupabase(); return; }
      setError(''); setAdding(kind);
    }} />}
  </section>;
}

function Simulator({ connector, agentRole }: { connector: SimulatorConnector; agentRole?: AgentID }) {
  return <ConnectorRow name={connector.name} kind="simulator" enabled subtitle="Farm telemetry, weather and simulated operations"
    description="Built-in source for the simulated farm. Agents read its telemetry and weather; Field Ops runs only the simulated actions assigned below.">
    <dl className="connector-meta"><div><dt>Resources</dt><dd>{connector.resources.join(', ')}</dd></div></dl>
      <h4>Agent access</h4>
      <dl className="simulator-grants">{connector.grants.filter((grant) => !agentRole || grant.role === agentRole).map((grant) => <div key={grant.role}>
        <dt>{roles[grant.role]}</dt>
        <dd>{grant.reads.join(' · ')}</dd>
        {!!grant.assigned_actions.length && <dd>Assigned simulated actions <ul>
          {grant.assigned_actions.map((action) => <li key={action}>{action}</li>)}
        </ul></dd>}
      </div>)}</dl>
  </ConnectorRow>;
}

function SnapshotCard({ connector, persona, operator, previewCurrent, refresh, replace, expanded, agentRole }: {
  connector: ImportedConnector; persona: string; operator: boolean; previewCurrent: boolean; refresh: () => void;
  expanded?: boolean; agentRole?: AgentID;
  replace: (next?: ImportedConnector) => void;
}) {
  const [panel, setPanel] = useState<'test' | 'edit' | 'access' | 'remove'>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const committed = connector.ingestion?.configuration_revision === connector.configuration_revision;
  const health = { healthy: 'Passed', failed: 'Failed', untested: 'Untested' }[connector.health];

  function show(next?: typeof panel) {
    setPanel(next);
    setError('');
  }

  async function perform(action: () => Promise<void>, close = true) {
    setBusy(true);
    setError('');
    try {
      await action();
      if (close) setPanel(undefined);
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      refresh();
      setBusy(false);
    }
  }

  function update(edit: SnapshotEdit) {
    void perform(async () => {
      const result = await editConnector(persona, connector.id, edit);
      if (result.kind !== 'mcp' && result.kind !== 'supabase' && result.kind !== 'remote_mcp') replace(result);
    });
  }

  function runTest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    const entry = fields.get('snapshot');
    void perform(async () => {
      if (connector.kind === 'inspection_media') {
        const files = fields.getAll('inspection-media').filter((file): file is File => file instanceof File);
        const limit = connector.config.format === 'jpeg' ? 512 * 1024 : 6 * 1024 * 1024;
        if (files.some((file) => !file.size || file.size > limit)) {
          throw new Error(`Choose non-empty files of at most ${limit / 1024} KiB each.`);
        }
        const preview = await testInspectionMedia(persona, connector, files);
        replace({ ...connector, revision: preview.revision, last_test: preview, health: preview.passed ? 'healthy' : 'failed' });
        return;
      }
      const preview = await testConnector(persona, connector, entry instanceof File && entry.size ? entry : undefined);
      replace({ ...connector, revision: preview.revision, last_test: preview, health: preview.passed ? 'healthy' : 'failed' });
    }, false);
  }

  const media = connector.kind === 'inspection_media';
  const mediaPreview = media && previewCurrent && (!committed || (
    connector.enabled && connector.resources.includes(connector.config.asset_id)
    && connector.grants.some((grant) => grant.role === 'field_ops_manager' && grant.identities.some((identity) => identity === persona))
  ));
  return <ConnectorRow name={connector.name} id={connector.id} kind={connector.kind} enabled={connector.enabled}
    expanded={expanded} health={connector.health}
    description={media ? 'Imported inspection frames. Field Ops can describe and cite the frames you select once the source is enabled and granted.'
      : 'Imported file snapshot. Agents read its committed observations as evidence, with provenance and freshness kept on every reading.'}
    subtitle={media ? `Inspection snapshot · ${connector.config.format.toUpperCase()}` :
      `${connector.kind === 'weather' ? 'Weather' : 'Telemetry'} snapshot · ${provenanceLabels[connector.config.provenance]}`}>
    <dl className="connector-meta">
      <div><dt>Configuration</dt><dd>Revision {connector.configuration_revision}</dd></div>
      <div><dt>Health</dt><dd>{health}</dd></div>
      <div><dt>Capabilities</dt><dd>{media ? 'Read selected frames' : 'Read observations'}</dd></div>
      <div><dt>Resources</dt><dd>{connector.resources.join(', ') || 'None selected'}</dd></div>
      <div><dt>Agent grants</dt><dd>{connector.grants.map(grantSummary).join(' · ') || 'None selected'}</dd></div>
      <div><dt>Ingestion</dt><dd>{connector.ingestion
        ? `${connector.ingestion.row_count} committed ${media ? 'frames' : 'rows'} · revision ${connector.ingestion.configuration_revision} · ${connector.ingestion.committed_at}`
        : 'No snapshot committed'}</dd></div>
    </dl>
    {operator && <div className="snapshot-actions">
      <button type="button" onClick={() => show('test')} disabled={busy}>Test</button>
      {!agentRole && <button type="button" onClick={() => show('edit')} disabled={busy}>Edit</button>}
      <button type="button" onClick={() => show('access')} disabled={busy}>Agent access</button>
      {agentRole ? connector.grants.some((grant) => grant.role === agentRole) && <button type="button" disabled={busy}
        onClick={() => update({ revision: connector.revision, grants: connector.grants.filter((grant) => grant.role !== agentRole) })}>Disconnect agent</button>
        : <>{connector.enabled && <button type="button" onClick={() => update({ revision: connector.revision, enabled: false, replace_snapshot: false })} disabled={busy}>Disable</button>}
          <button type="button" onClick={() => show('remove')} disabled={busy}>Remove</button></>}
    </div>}
    {panel === 'test' && <form className="snapshot-form" onSubmit={runTest}>
      <fieldset disabled={busy}>
        <legend>{media ? 'Test inspection media' : 'Test snapshot'}</legend>
        {committed ? <p>Check the committed snapshot for this revision. Use Edit to upload a replacement.</p> : media ? <InspectionUpload connector={connector} /> : <>
          <label>Snapshot file<input type="file" name="snapshot"
            accept={connector.config.format === 'json' ? '.json,application/json' : '.csv,text/csv'} required /></label>
          <p className="muted">UTF-8 · Up to 128 KiB and 500 rows</p>
        </>}
        <div className="snapshot-actions"><button type="submit" className="primary-action">{media ? 'Test media' : 'Test snapshot'}</button>
          <button type="button" onClick={() => show()}>Close test</button></div>
      </fieldset>
    </form>}
    {panel === 'edit' && (media
      ? <InspectionImportForm connector={connector} busy={busy} cancel={() => show()}
          save={(config, replace_snapshot) => update({ revision: connector.revision, config, replace_snapshot })} />
      : <SnapshotForm connector={connector} busy={busy} cancel={() => show()}
          save={(config, replace_snapshot) => update({ revision: connector.revision, config, replace_snapshot })} />)}
    {panel === 'access' && <SnapshotAccess key={connector.revision} connector={connector} busy={busy} save={update} cancel={() => show()} agentRole={agentRole} />}
    {panel === 'remove' && <div className="snapshot-form">
      <p>Remove {connector.name} and revoke its current grants?</p>
      <div className="snapshot-actions">
        <button type="button" className="primary-action" disabled={busy} onClick={() => void perform(async () => {
          await removeConnector(persona, connector); replace();
        })}>Remove connector</button>
        <button type="button" onClick={() => show()} disabled={busy}>Cancel</button>
      </div>
    </div>}
    {error && <p role="alert" className="snapshot-issues">{error}</p>}
    {connector.last_test && <details className="snapshot-preview" open={panel === 'test'}>
      <summary>Last test · {connector.last_test.passed ? 'Passed' : 'Failed'} · {connector.last_test.tested_at}</summary>
      {media ? <>
        {connector.last_test.issues.map((issue) => <p key={issue.code} role="alert">{issue.detail}</p>)}
        {mediaPreview && connector.last_test.capture &&
          <InspectionSnapshot capture={connector.last_test.capture}
            frameUrl={(id) => committed ? snapshotEvidenceUrl(persona, id) : setupPreviewUrl(persona, connector, id)} />}
      </> : <Preview preview={connector.last_test} />}
    </details>}
  </ConnectorRow>;
}
