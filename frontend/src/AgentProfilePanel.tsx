import { useEffect, useRef, useState } from 'react';
import { loadAgentProfile } from './api';
import type { AgentID, AgentProfile } from './api';
import { assetHref } from './FarmMap';
import type { SubscribeConversation } from './useWorkspaceEvents';
import { AgentAvatar } from './AgentAvatar';
import { activityLabels, useAgentStatus } from './agentStatus';
import { platformTime } from './vsfFormat';
import { AgentSettingsEditor } from './AgentSettingsEditor';
import type { SettingsTab } from './AgentSettingsEditor';
import { Connectors } from './Connectors';

export type CorrectionSelection = {
  role: AgentID;
  scope: 'private' | 'shared';
  id: string;
  revision: number;
  text: string;
};

type Props = {
  role: AgentID;
  label: string;
  persona: string;
  conversationId: string;
  caseId?: string;
  assetId: string;
  connected: boolean;
  epoch: number;
  caseProgressRevision: number;
  caseRevision?: number;
  subscribeConversation: SubscribeConversation;
  operator: boolean;
  close: () => void;
  correct: (selection: CorrectionSelection) => void;
  openCase: (caseId: string, assetId: string) => void;
  initialTab?: SettingsTab;
  accessGeneration: number;
  agents?: { id: AgentID; label: string }[];
  selectRole?: (role: AgentID) => void;
};

function display(value: string) {
  return value.replaceAll('_', ' ');
}

/** On the platform: what the agent's runtime last published, or paused while the platform is unavailable. */
function PlatformAgentStatus({ role }: { role: AgentID }) {
  const status = useAgentStatus(role);
  if (!status) return null;
  const since = status.activity === 'paused' ? undefined : platformTime(status.time);
  return <p className="agent-status-line" role="status" aria-label="Agent status" data-activity={status.activity}>
    <span className="agent-status-dot" aria-hidden="true" />
    {status.activity === 'paused' ? 'Paused · platform unavailable' : status.activity === 'unknown' ? activityLabels.unknown : <>
      {activityLabels[status.activity]}
      {status.incidentId && <> · <code>{status.incidentId}</code></>}
      {since && <> · since <time dateTime={status.time}>{since.time} {since.zone}</time></>}
    </>}
  </p>;
}

export function AgentProfilePanel({ role, label, persona, conversationId, caseId, assetId, connected, accessGeneration, epoch, operator, close, correct,
  openCase, caseProgressRevision, caseRevision, subscribeConversation, initialTab = 'activity', agents, selectRole }: Props) {
  const panel = useRef<HTMLElement>(null);
  const [taskRevision, advanceTaskRevision] = useState(0);
  const [tab, setTab] = useState<SettingsTab>(initialTab);
  const requestRevision = `${taskRevision}:${caseProgressRevision}:${caseRevision ?? ''}:${accessGeneration}`;
  const [result, setResult] = useState<{ revision: string; profile?: AgentProfile; error?: string }>();
  const current = result?.revision === requestRevision;
  const profile = result?.profile;

  useEffect(() => {
    function dismiss(event: KeyboardEvent) {
      const element = panel.current;
      if (event.key !== 'Escape' || event.defaultPrevented || !element?.checkVisibility()) return;
      const active = document.activeElement;
      if (active && active !== document.body && !element.contains(active)) return;
      event.preventDefault();
      close();
    }
    document.addEventListener('keydown', dismiss);
    return () => document.removeEventListener('keydown', dismiss);
  }, [close]);

  useEffect(() => subscribeConversation((activity) => {
    if (activity.conversation_id !== conversationId || activity.context_epoch !== epoch) return;
    if (activity.task?.recipient_id === role || activity.consultation?.recipient_id === role
      || activity.consultation?.requester_id === role) {
      advanceTaskRevision((revision) => revision + 1);
    }
  }), [conversationId, epoch, role, subscribeConversation]);

  useEffect(() => {
    if (!connected) return;
    const controller = new AbortController();
    loadAgentProfile(persona, role, conversationId, caseId, assetId, controller.signal).then((value) => {
      if (!controller.signal.aborted && value.context_epoch === epoch) {
        setResult({ revision: requestRevision, profile: value });
      }
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setResult({ revision: requestRevision, error: error.message });
    });
    return () => controller.abort();
  }, [persona, role, conversationId, caseId, assetId, connected, epoch, requestRevision]);

  return <aside ref={panel} className="agent-profile agent-settings-panel" aria-label={`${label} profile`}>
    <header>
      <div className="settings-agent-identity"><AgentAvatar role={role} size={44} showStatus /><div><span>Agent settings</span><h2>{label}</h2>
        <PlatformAgentStatus role={role} /></div></div>
      <button type="button" onClick={close}>Close profile</button>
    </header>
    {agents && agents.length > 1 && <label className="settings-agent-picker">Agent
      <select aria-label="Agent to configure" value={role} onChange={(event) => selectRole?.(event.target.value as AgentID)}>
        {agents.map((agent) => <option key={agent.id} value={agent.id}>{agent.label}</option>)}
      </select></label>}
    <nav className="agent-settings-tabs" aria-label="Agent settings sections">
      {([['soul', 'SOUL.md'], ['memory', 'MEMORY.md'], ['tools', 'Tools'], ['connectors', 'Connectors'], ['activity', 'Activity']] as const).map(([id, title]) =>
        <button type="button" key={id} aria-pressed={tab === id} onClick={() => setTab(id)}>{title}</button>)}
    </nav>
    <AgentSettingsEditor role={role} persona={persona} operator={operator} connected={connected} tab={tab}
      saved={() => advanceTaskRevision((revision) => revision + 1)} />
    {tab === 'connectors' && <Connectors agentRole={role} persona={persona} operator={operator} connected={connected}
      scopeChanges={taskRevision + accessGeneration} refreshFarm={() => advanceTaskRevision((revision) => revision + 1)} />}
    {!connected && <p role="status">Reconnecting…</p>}
    {connected && current && result.error && <p role="alert">{result.error}</p>}
    {connected && !current && <p role="status">Loading profile…</p>}
    {connected && profile && <div hidden={!current}>
      <section hidden={tab !== 'activity'}>
        <h3>Current assignment</h3>
        {profile.current_task ? <p>
          {display(profile.current_task.kind)} · {profile.current_task.state} · <code>{profile.current_task.id}</code>
          {profile.current_task.deadline && <> · deadline <time>{new Date(profile.current_task.deadline).toLocaleTimeString()}</time></>}
        </p> : <p>No active assignment in this view.</p>}
        {profile.current_task?.tools.length ? <p>Task tools · {profile.current_task.tools.map(display).join(', ')}</p> : null}
        {profile.current_task?.source_ids.length ? <p>Task sources · {profile.current_task.source_ids.join(', ')}</p> : null}
        {profile.checkpoint && <details>
          <summary>Case checkpoint</summary>
          <p>{profile.checkpoint.asset_id} · {display(profile.checkpoint.stage)} · revision {profile.checkpoint.revision}</p>
          <p>{profile.checkpoint.recorded_holds} active holds · ${profile.checkpoint.physical_cap_usd} original physical cap</p>
          <p><code>{profile.checkpoint.budget_id}</code></p>
          <dl>{Object.entries(profile.checkpoint.remaining).map(([key, value]) =>
            <div key={key}><dt>{display(key)}</dt><dd>{value.toLocaleString()}</dd></div>)}</dl>
          <ul>{profile.checkpoint.evidence_ids.map((id) => <li key={id}><code>{id}</code></li>)}</ul>
        </details>}
        {!!profile.consultations.length && <details>
          <summary>Scoped consultations</summary>
          <ul>{profile.consultations.map((task) => <li key={task.id}>{task.state} · <code>{task.id}</code></li>)}</ul>
        </details>}
        <details>
          <summary>Conversation tools and grants</summary>
          <p>Sources · {profile.source_ids.join(', ')}</p>
          <ul>{profile.tools.map((tool) => <li key={tool}>{display(tool)}</li>)}</ul>
          {[...profile.snapshot_grants, ...profile.inspection_grants].map((grant) => <p key={`${grant.source_id}:${grant.asset_id}`}>
            <code>{grant.source_id}</code> · {grant.asset_id} · configuration {grant.configuration_revision}
          </p>)}
        </details>
        <details>
          <summary>Stop and limits</summary>
          <p>{profile.limits.stop_control}</p>
          <dl>
            <div><dt>Original root</dt><dd>{profile.limits.root_turns} turns · {profile.limits.root_tools} tools · {profile.limits.root_seconds}s</dd></div>
            <div><dt>Request / inactivity</dt><dd>{profile.limits.request_seconds}s / {profile.limits.inactivity_seconds}s</dd></div>
            <div><dt>Input budget</dt><dd>{profile.limits.input_budget.toLocaleString()} tokens</dd></div>
            <div><dt>Episode allowance</dt><dd>{profile.limits.case_starts} starts · {profile.limits.case_turns} turns · {profile.limits.case_tools} tools</dd></div>
            <div><dt>Episode / workspace model caps</dt><dd>${profile.limits.case_microusd / 1e6} / ${profile.limits.workspace_microusd / 1e6}</dd></div>
            <div><dt>Consultations</dt><dd>{profile.limits.consultation_starts} starts · depth {profile.limits.consultation_depth} · {profile.limits.consultation_turns} turns / {profile.limits.consultation_seconds}s per child</dd></div>
          </dl>
        </details>
      </section>
      <section hidden={tab !== 'activity'}>
        <h3>Instructions</h3>
        <details>
          <summary>Static playbooks</summary>
          {profile.playbooks.map((playbook) => <details key={playbook.id}>
            <summary>{playbook.id}</summary>
            <p>Revision <code>{playbook.revision}</code></p>
            <pre>{playbook.text}</pre>
          </details>)}
        </details>
      </section>
      <section hidden={tab !== 'memory'}>
        <h3>Verified outcome memory</h3>
        <p>{profile.memory.usage.entries} / {profile.memory.usage.max_entries} role entries · {profile.memory.usage.bytes.toLocaleString()} / {profile.memory.usage.max_bytes.toLocaleString()} UTF-8 bytes</p>
        {profile.memory.usage.full_cases > 0 && <p>Memory full for {profile.memory.usage.full_cases} closed outcomes. The case records are available in history.</p>}
        {profile.learning_outcome === 'full' && <p>The selected case reached the role’s memory limit. Its evidence remains in the case.</p>}
        {profile.learning_outcome === 'ineligible' && <p>The selected case has no eligible verified lesson for this role.</p>}
        {!profile.memory.facts.length && <p>No verified outcomes for this scope.</p>}
        {profile.memory.facts.map((fact) => <details key={fact.id}>
          <summary>{fact.asset_id} · {display(fact.action)} · {fact.result} · {fact.status}</summary>
          <p>Historical outcome · {fact.verified_at} · cause {fact.cause_status} · revision {fact.revision}</p>
          <p><code>{fact.id}</code></p>
          <p>Footprint · {fact.affected_footprint.join(', ')}</p>
          {fact.service_target_id && <p>Service target · {fact.service_target_id}</p>}
          <p>Comparable post samples · {fact.calculation.n_eff_post}
            {fact.calculation.pi_after != null && <> · post-service performance index {fact.calculation.pi_after.toFixed(3)}</>}
          </p>
          {fact.limitations.map((line) => <p key={line}>{line}</p>)}
          {fact.run_id === profile.run_id ? <a href={assetHref(fact.asset_id, fact.case_id)} onClick={(event) => {
            if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault();
            openCase(fact.case_id, fact.asset_id);
          }}>Source case · {fact.case_id}</a> : <p>Historical source case · <code>{fact.case_id}</code></p>}
          <details>
            <summary>Evidence and configuration</summary>
            <ul>{fact.evidence_ids.map((id) => {
              const disposition = fact.cause_attributions?.find((item) => item.hypothesis_id === id)?.disposition;
              return <li key={id}>
                {id === fact.closure_decision_id && <>Committed closure · </>}
                {disposition && <>Platform attribution · {disposition} · </>}
                <code>{id}</code>
              </li>;
            })}</ul>
            {fact.observation_source_ids?.length ? <p>Observation sources · {fact.observation_source_ids.join(', ')}</p> : null}
            <dl>{Object.entries(fact.configuration).map(([key, value]) =>
              <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
          </details>
          {operator && profile.audience === 'workspace' && fact.status === 'verified' && <button type="button"
            onClick={() => correct({ role, scope: 'shared', id: fact.id, revision: fact.revision, text: '' })}>
            Correct this fact in chat
          </button>}
        </details>)}
      </section>
      {profile.audience !== 'workspace' && <section hidden={tab !== 'memory'}>
        <h3>Private preferences</h3>
        <p>{profile.memory.private_bytes.toLocaleString()} / {profile.memory.private_max_bytes.toLocaleString()} UTF-8 bytes</p>
        {!profile.memory.private_preferences.length && <p>No private preferences recorded.</p>}
        {profile.memory.private_preferences.map((preference) => <div className="agent-preference" key={preference.id}>
          <strong>{preference.id} · revision {preference.revision}</strong>
          <p>{preference.text}</p>
          <button type="button" onClick={() => correct({ role, scope: 'private', id: preference.id,
            revision: preference.revision, text: preference.text ?? '' })}>Correct {preference.id} in chat</button>
        </div>)}
      </section>}
    </div>}
  </aside>;
}
