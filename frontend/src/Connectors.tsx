import { Cable } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { editConnector, loadConnectors, removeConnector, saveConnector, testConnector } from './connectorApi';
import type { MCPConnector, MCPSetup, SimulatorConnector, SnapshotConfig, SnapshotConnector, SnapshotEdit } from './connectorApi';
import { CustomMcpCard, CustomMcpForm } from './CustomMcpSetup';
import { provenanceLabels } from './SnapshotEvidence';
import { grantSummary, Preview, roles, SnapshotAccess, SnapshotForm } from './SnapshotSetup';
import './connectors.css';

export function Connectors({ persona, operator, scopeChanges, refreshFarm }: {
  persona: string; operator: boolean; scopeChanges: number; refreshFarm: () => void;
}) {
  const [items, setItems] = useState<(SimulatorConnector | SnapshotConnector | MCPConnector)[]>();
  const [adding, setAdding] = useState<'snapshot' | 'mcp'>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [loadError, setLoadError] = useState('');
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    loadConnectors(persona, controller.signal).then((registry) => {
      if (!controller.signal.aborted) {
        setItems(registry);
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

  async function save(config: SnapshotConfig | MCPSetup) {
    setError(''); setBusy(true);
    try {
      const connector = await saveConnector(persona, config);
      setItems((current) => current && [...current, connector]);
      setAdding(undefined); refresh();
    } catch (reason) {
      setError((reason as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function cancel() { setAdding(undefined); setError(''); }

  function replace(id: string, next?: SnapshotConnector | MCPConnector) {
    setItems((current) => current?.flatMap((entry) => entry.id === id ? next ? [next] : [] : [entry]));
  }

  return <section className="card connectors" id="connectors" aria-labelledby="connectors-title">
    <div className="section-top">
      <div className="section-title"><Cable size={18} /><h2 id="connectors-title">Connectors</h2></div>
      {operator && <button type="button" className="primary-action" onClick={() => setAdding('snapshot')} disabled={!!adding}>+ Add connector</button>}
    </div>
    <div className="connector-list">
      {loadError && <p role="alert">{loadError} <button type="button" onClick={refresh}>Retry</button></p>}
      {!items && !loadError && <p role="status">Loading connectors…</p>}
      {adding && <>
        {adding === 'mcp' ? <CustomMcpForm busy={busy} cancel={cancel} chooseSnapshot={() => setAdding('snapshot')} save={save} />
          : <SnapshotForm busy={busy} cancel={cancel} chooseCustom={() => setAdding('mcp')} save={save} />}
        {error && <p role="alert">{error}</p>}
      </>}
      {items?.map((item) => item.kind === 'simulator'
        ? <Simulator key={item.id} connector={item} />
        : item.kind === 'mcp'
          ? <CustomMcpCard key={item.id} connector={item} persona={persona} refresh={refresh} replace={(next) => replace(item.id, next)} />
          : <SnapshotCard key={item.id} connector={item} persona={persona} operator={operator}
              refresh={refresh} replace={(next) => replace(item.id, next)} />)}
    </div>
  </section>;
}

function Simulator({ connector }: { connector: SimulatorConnector }) {
  return <article className="connector-card" aria-label={connector.name}>
    <h3>{connector.name}</h3>
    <p className="muted">Built-in source · Active in this demo · Configuration {connector.configuration_revision}</p>
    <dl className="connector-meta"><div><dt>Resources</dt><dd>{connector.resources.join(', ')}</dd></div></dl>
    <details className="snapshot-form" open>
      <summary>Agent access</summary>
      <dl className="simulator-grants">{connector.grants.map((grant) => <div key={grant.role}>
        <dt>{roles[grant.role]}</dt>
        <dd>{grant.reads.join(' · ')}</dd>
        {!!grant.assigned_actions.length && <dd>Assigned simulated actions <ul>
          {grant.assigned_actions.map((action) => <li key={action}>{action}</li>)}
        </ul></dd>}
      </div>)}</dl>
    </details>
  </article>;
}

function SnapshotCard({ connector, persona, operator, refresh, replace }: {
  connector: SnapshotConnector; persona: string; operator: boolean; refresh: () => void;
  replace: (next?: SnapshotConnector) => void;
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
      if (result.kind !== 'mcp') replace(result);
    });
  }

  function runTest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const entry = new FormData(event.currentTarget).get('snapshot');
    void perform(async () => {
      const preview = await testConnector(persona, connector, entry instanceof File && entry.size ? entry : undefined);
      replace({ ...connector, revision: preview.revision, last_test: preview, health: preview.passed ? 'healthy' : 'failed' });
    }, false);
  }

  return <article className="connector-card" aria-label={connector.name} data-source-id={connector.id}>
    <div className="connector-head">
      <div><h3>{connector.name}</h3>
        <p className="muted">{connector.kind === 'weather' ? 'Weather' : 'Telemetry'} snapshot · {provenanceLabels[connector.config.provenance]} · {connector.config.format.toUpperCase()}</p></div>
      <span className="connector-state" data-enabled={connector.enabled}>{connector.enabled ? 'Enabled' : 'Disabled'}</span>
    </div>
    <dl className="connector-meta">
      <div><dt>Configuration</dt><dd>Revision {connector.configuration_revision}</dd></div>
      <div><dt>Health</dt><dd>{health}</dd></div>
      <div><dt>Capabilities</dt><dd>Read observations</dd></div>
      <div><dt>Resources</dt><dd>{connector.resources.join(', ') || 'None selected'}</dd></div>
      <div><dt>Agent grants</dt><dd>{connector.grants.map(grantSummary).join(' · ') || 'None selected'}</dd></div>
      <div><dt>Ingestion</dt><dd>{connector.ingestion
        ? `${connector.ingestion.row_count} committed rows · revision ${connector.ingestion.configuration_revision} · ${connector.ingestion.committed_at}`
        : 'No snapshot committed'}</dd></div>
    </dl>
    {operator && <div className="snapshot-actions">
      <button type="button" onClick={() => show('test')} disabled={busy}>Test</button>
      <button type="button" onClick={() => show('edit')} disabled={busy}>Edit</button>
      <button type="button" onClick={() => show('access')} disabled={busy}>Agent access</button>
      {connector.enabled && <button type="button" onClick={() => update({ revision: connector.revision, enabled: false, replace_snapshot: false })} disabled={busy}>Disable</button>}
      <button type="button" onClick={() => show('remove')} disabled={busy}>Remove</button>
    </div>}
    {panel === 'test' && <form className="snapshot-form" onSubmit={runTest}>
      <fieldset disabled={busy}>
        <legend>Test snapshot</legend>
        {committed ? <p>Check the committed snapshot for this revision. Use Edit to upload a replacement.</p> : <>
          <label>Snapshot file<input type="file" name="snapshot"
            accept={connector.config.format === 'json' ? '.json,application/json' : '.csv,text/csv'} required /></label>
          <p className="muted">UTF-8 · Up to 128 KiB and 500 rows</p>
        </>}
        <div className="snapshot-actions"><button type="submit" className="primary-action">Test snapshot</button>
          <button type="button" onClick={() => show()}>Close test</button></div>
      </fieldset>
    </form>}
    {panel === 'edit' && <SnapshotForm connector={connector} busy={busy} cancel={() => show()}
      save={(config, replace_snapshot) => update({ revision: connector.revision, config, replace_snapshot })} />}
    {panel === 'access' && <SnapshotAccess key={connector.revision} connector={connector} busy={busy} save={update} cancel={() => show()} />}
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
      <Preview preview={connector.last_test} />
    </details>}
  </article>;
}
