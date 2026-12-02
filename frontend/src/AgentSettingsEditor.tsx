import { useEffect, useState } from 'react';
import { loadAgentSettings, saveAgentSettings } from './api';
import type { AgentID, AgentSettings, SettingsEdit } from './api';

export type SettingsTab = 'activity' | 'soul' | 'memory' | 'tools' | 'connectors';

export function AgentSettingsEditor({ role, persona, operator, connected, tab, saved }: {
  role: AgentID; persona: string; operator: boolean; connected: boolean; tab: SettingsTab; saved: () => void;
}) {
  const [settings, setSettings] = useState<AgentSettings>();
  const [draft, setDraft] = useState<SettingsEdit>();
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    loadAgentSettings(persona, role, controller.signal).then((value) => {
      if (controller.signal.aborted) return;
      setSettings(value);
      setDraft({ revision: value.revision, soul: value.soul, memory: value.memory, disabled_tools: value.disabled_tools });
      setError('');
    }).catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message); });
    return () => controller.abort();
  }, [persona, role, reload]);
  const visible = ['soul', 'memory', 'tools'].includes(tab);
  const changed = !!settings && !!draft && (settings.soul !== draft.soul || settings.memory !== draft.memory
    || settings.disabled_tools.join() !== draft.disabled_tools.join());

  async function save() {
    if (!draft) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const next = await saveAgentSettings(persona, role, draft);
      setSettings(next); setDraft({ revision: next.revision, soul: next.soul, memory: next.memory, disabled_tools: next.disabled_tools });
      setNotice('Saved. Instructions apply to new runs.'); saved();
    } catch (reason) { setError((reason as Error).message); }
    finally { setBusy(false); }
  }
  return <div className="agent-settings-editor" hidden={!visible}>
    {error && <p role="alert">{error} <button onClick={() => setReload((value) => value + 1)}>Reload saved settings</button></p>}
    {!draft && !error && <p role="status">Loading settings…</p>}
    {settings && draft && <>
      <fieldset disabled={!operator || !connected || busy}>
        <div hidden={tab !== 'soul'}>
          <h3>Personality & instructions</h3>
          <p>Define how this agent works, communicates and makes decisions.</p>
          <label className="document-label">soul.md<textarea aria-label="soul.md" spellCheck={false} value={draft.soul} maxLength={16000}
            onChange={(event) => { setDraft({ ...draft, soul: event.target.value }); setNotice(''); }} /></label>
        </div>
        <div hidden={tab !== 'memory'}>
          <h3>Memory notes</h3>
          <p>Shared context for this agent. Verified outcomes and private preferences are shown separately below.</p>
          <label className="document-label">memory.md<textarea aria-label="memory.md" spellCheck={false} value={draft.memory} maxLength={8000}
            placeholder="Site knowledge, team preferences and things this agent should remember…"
            onChange={(event) => { setDraft({ ...draft, memory: event.target.value }); setNotice(''); }} /></label>
        </div>
        <div hidden={tab !== 'tools'}>
          <h3>Tool permissions</h3><p>Choose the tools this agent may use. Each task also requires the relevant source access.</p>
          <div className="agent-tool-list">{settings.tools.map((tool) => <label className="agent-tool" key={tool.name}>
            <span><strong>{tool.name.replaceAll('_', ' ')}</strong><small>{tool.description}</small></span>
            <input type="checkbox" aria-label={tool.name} checked={!draft.disabled_tools.includes(tool.name)}
              onChange={(event) => { setDraft({ ...draft, disabled_tools: event.target.checked
                ? draft.disabled_tools.filter((name) => name !== tool.name) : [...draft.disabled_tools, tool.name] }); setNotice(''); }} />
          </label>)}</div>
        </div>
      </fieldset>
      {operator ? <div className="agent-settings-save">
        <span>{changed ? 'Unsaved changes' : `Revision ${settings.revision}`}</span>
        <button type="button" className="primary-action" disabled={!changed || busy || !connected || !draft.soul.trim()} onClick={() => void save()}>
          {busy ? 'Saving…' : 'Save settings'}</button>
      </div> : <p>Select Operator Alice to edit shared settings.</p>}
      {notice && <p className="settings-saved" role="status" aria-label="Settings save">{notice}</p>}
    </>}
  </div>;
}
