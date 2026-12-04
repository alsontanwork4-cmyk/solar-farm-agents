import { ArrowUpRight, Cable, Camera, ChevronDown, ChevronRight, ClipboardList, Menu, MessageSquare, PanelRight, Sun, TriangleAlert, X } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { Connectors } from './Connectors';
import { assetHref } from './FarmMap';
import { ImportedInspectionGallery } from './ImportedInspection';
import { SolarOperations } from './SolarOperations';
import { loadBootstrap, vsf } from './api';
import type { Bootstrap } from './api';
import { PlatformFarm } from './PlatformFarm';
import { useWorkspaceEvents } from './useWorkspaceEvents';
import type { PlatformStatus } from './useWorkspaceEvents';
import { AgentActivityTag, AgentStatusContext, useAgentStatuses } from './agentStatus';
import { AgentAvatar } from './AgentAvatar';
import type { AgentID } from './api';

function selection() {
  const location = new URLSearchParams(window.location.hash.slice(1));
  return { asset: location.get('asset') ?? undefined };
}

type WorkspaceView = 'chat' | 'farm' | 'inspection' | 'connectors';

/**
 * Where the farm view reads: the Solar-Farm platform when this server is configured for it
 * (/api/vsf/status is ready or unavailable). Without it the farm view says so and chat still answers.
 */
type FarmSource = { kind: 'disabled' } | { kind: 'platform'; plantId: string };

/** A platform string ID (INV-09.PV07): inspection frames are imported and selected per string. */
const isString = (asset: string | undefined) => !!asset && /^[A-Z0-9-]+\.[A-Z0-9-]+$/.test(asset);

/** Shown on every view while a platform-configured server reports the platform as anything but ready. */
const PLATFORM_UNAVAILABLE = 'Platform unavailable — agents paused';
/** How often /api/vsf/status is re-read on the platform, besides every change of the platform event stream. */
const PLATFORM_STATUS_MS = 5_000;

/**
 * Whether the platform is ready, from /api/vsf/status (the same health check the role runtimes wait
 * on before they run). Re-read periodically and whenever the platform event stream changes state, so
 * an outage and a recovery both show within seconds. Undefined until the first answer or when disabled.
 */
function usePlatformReady(persona: string, enabled: boolean, streamStatus: PlatformStatus) {
  const [ready, setReady] = useState<boolean>();
  useEffect(() => {
    if (!enabled) {
      setReady(undefined);
      return;
    }
    let controller: AbortController | undefined;
    const check = () => {
      controller?.abort();
      const current = new AbortController();
      controller = current;
      vsf.status(persona, current.signal).then((status) => {
        if (!current.signal.aborted) setReady(status.platform === 'ready');
      }).catch((reason: unknown) => {
        if (!(reason instanceof DOMException && reason.name === 'AbortError')) setReady(false);
      });
    };
    check();
    const timer = setInterval(check, PLATFORM_STATUS_MS);
    return () => {
      clearInterval(timer);
      controller?.abort();
    };
  }, [persona, enabled, streamStatus]);
  return ready;
}

function initialView(): WorkspaceView {
  const view = new URLSearchParams(window.location.search).get('view');
  return view === 'chat' || view === 'farm' || view === 'inspection' || view === 'connectors'
    ? view : selection().asset ? 'farm' : 'chat';
}

export function App() {
  const [persona, setPersona] = useState(() => new URLSearchParams(window.location.search).get('persona') ?? 'alice');
  const [{ asset }, setSelection] = useState(selection);
  useEffect(() => {
    const update = () => setSelection(selection());
    window.addEventListener('hashchange', update);
    return () => window.removeEventListener('hashchange', update);
  }, []);

  function changePersona(next: string) {
    const url = new URL(window.location.href);
    url.searchParams.set('persona', next);
    window.history.replaceState(null, '', url);
    setPersona(next);
  }

  return <Workspace key={persona} persona={persona} asset={asset} changePersona={changePersona} />;
}

function Workspace({ persona, asset, changePersona }: {
  persona: string;
  asset: string | undefined;
  changePersona: (id: string) => void;
}) {
  const [bootstrap, setBootstrap] = useState<Bootstrap>();
  const [source, setSource] = useState<FarmSource>();
  const [bootstrapScope, setBootstrapScope] = useState(-1);
  const [bootstrapError, setBootstrapError] = useState<string>();
  const [request, retry] = useState(0);
  const [platformIncidents, setPlatformIncidents] = useState<number>();
  const [view, setView] = useState<WorkspaceView>(initialView);
  const [navigationOpen, setNavigationOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(() => window.matchMedia('(min-width: 901px)').matches);
  useEffect(() => {
    // The side panel docks beside the chat on wide screens and is an explicit overlay on narrow ones.
    const wide = window.matchMedia('(min-width: 901px)');
    const follow = () => setSettingsOpen(wide.matches);
    wide.addEventListener('change', follow);
    return () => wide.removeEventListener('change', follow);
  }, []);
  const [activeThread, setActiveThread] = useState(() => new URLSearchParams(window.location.search).get('thread') ?? 'solar-operations');
  const [visitedThreads, setVisitedThreads] = useState(() => new Set(['solar-operations', activeThread]));
  useEffect(() => {
    const restoreLocation = () => {
      setView(initialView());
      const thread = new URLSearchParams(window.location.search).get('thread') ?? 'solar-operations';
      setActiveThread(thread);
      setVisitedThreads((current) => new Set(current).add(thread));
    };
    window.addEventListener('hashchange', restoreLocation);
    window.addEventListener('popstate', restoreLocation);
    return () => {
      window.removeEventListener('hashchange', restoreLocation);
      window.removeEventListener('popstate', restoreLocation);
    };
  }, []);
  const platform = source?.kind === 'platform' ? source : undefined;
  const stream = useWorkspaceEvents(persona, !!bootstrap, !!platform);
  const { reconnects, scopeChanges } = stream;
  const platformReady = usePlatformReady(persona, !!platform, stream.platform.status);
  const agentStatuses = useAgentStatuses(stream.platform);
  const agentBoard = useMemo(() => platform ? { statuses: agentStatuses, platformReady: platformReady !== false } : undefined,
    [platform, agentStatuses, platformReady]);
  // On the platform farm view the header reports the platform's event stream; elsewhere the workspace stream.
  const shownConnection = platform && view === 'farm' ? stream.platform.status : stream.status;
  const accessGeneration = reconnects + scopeChanges;
  const connected = stream.status === 'Connected';
  // The bootstrap is re-read after every reconnect and access change, so its context epoch is current once it matches.
  const epochConfirmed = bootstrapScope === accessGeneration;
  // The sidebar keeps the last known access while an access change is revalidated, so its entry does not flicker;
  // the inspection content itself waits for the current access.
  const hasInspectionSource = !!bootstrap?.scope.source_ids.includes('inspection-media');
  const canBrowseCatalog = connected && epochConfirmed && hasInspectionSource;

  useEffect(() => {
    const controller = new AbortController();
    loadBootstrap(persona, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setBootstrap(data);
      setBootstrapScope(accessGeneration);
      setBootstrapError(undefined);
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setBootstrapError(error.message);
    });
    return () => controller.abort();
  }, [persona, request, accessGeneration]);

  useEffect(() => {
    const controller = new AbortController();
    vsf.status(persona, controller.signal).then((status) => {
      if (controller.signal.aborted) return;
      setSource(status.platform !== 'disabled' && status.plant_id ? { kind: 'platform', plantId: status.plant_id } : { kind: 'disabled' });
    }).catch(() => {
      // A server without the gateway, or a refused persona, has no farm view.
      if (!controller.signal.aborted) setSource({ kind: 'disabled' });
    });
    return () => controller.abort();
  }, [persona]);

  const conversations = bootstrap?.conversations ?? [];
  const group = conversations.find((item) => item.audience === 'workspace');
  const visibleThread = conversations.some((item) => item.id === activeThread) ? activeThread : group?.id;
  function visit(id: string) {
    const next: WorkspaceView = id === 'solar-operations' ? 'chat' : id === 'connectors' ? 'connectors'
      : id === 'field-ops' || id === 'inspection-media' ? 'inspection' : 'farm';
    setView(next);
    setNavigationOpen(false);
    const url = new URL(window.location.href);
    url.searchParams.set('view', next);
    window.history.replaceState(null, '', url);
    if (next !== 'chat') requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView({ block: 'start' }));
  }

  function openConversation(id: string) {
    setActiveThread(id);
    setVisitedThreads((current) => new Set(current).add(id));
    visit('solar-operations');
    const url = new URL(window.location.href);
    url.searchParams.set('thread', id);
    window.history.replaceState(null, '', url);
  }

  const error = bootstrapError;
  const operator = bootstrap?.selected.role === 'operator';

  return (
    <AgentStatusContext.Provider value={agentBoard}>
    <div className="app-shell" data-view={view} data-navigation-open={navigationOpen}>
      {navigationOpen && <button className="navigation-scrim" aria-label="Close navigation" onClick={() => setNavigationOpen(false)} />}
      <aside className="sidebar" aria-label="Workspace sidebar">
        <div className="brand"><div className="brand-icon"><Sun size={20} strokeWidth={1.7} /></div><span>Solar Operations<small>Team workspace</small></span><ChevronDown size={14} /></div>
        <nav className="workspace-nav" aria-label="Workspace">
          <span className="nav-label">Workspace</span>
          {group && <button type="button" aria-label="Conversation" aria-pressed={view === 'chat' && visibleThread === group.id}
            onClick={() => openConversation(group.id)}><MessageSquare size={17} /> Team chat <span className="nav-shortcut">3 agents</span></button>}
          <button type="button" aria-label="Farm workspace" aria-pressed={view === 'farm'} onClick={() => visit('farm-map')}>
            <Sun size={17} /> Farm overview
          </button>
          {<button type="button" aria-label="Case queue" onClick={() => visit('case-queue')}>
            <ClipboardList size={17} /> Cases <span className="nav-count">{platformIncidents ?? 0}</span>
          </button>}
          {<span className="nav-label nav-label-agents">Your agents <span>3</span></span>}
          {conversations.filter((item) => item.audience === persona).map((item) => {
            const agent = item.members.find((member) => member.kind === 'agent')?.id as AgentID;
            return <button className="workspace-dm" key={item.id} type="button" aria-label={item.label} aria-pressed={view === 'chat' && visibleThread === item.id}
              onClick={() => openConversation(item.id)}>
              <AgentAvatar role={agent} size={27} showStatus />
              {item.label.replace(/ DM$/, '')}
              <AgentActivityTag role={agent} />
            </button>;
          })}
          {<span className="nav-label nav-label-agents">Resources</span>}
          {hasInspectionSource && <button type="button" aria-label="Field Ops" aria-pressed={view === 'inspection'} onClick={() => visit('field-ops')}>
            <Camera size={17} /> Inspections
          </button>}
          {<button type="button" aria-pressed={view === 'connectors'} onClick={() => visit('connectors')}><Cable size={17} /> Connectors</button>}
        </nav>
        <div className="sidebar-footer">
          <div className="sidebar-farm"><span className="farm-dot" /><span>Solar Demo Farm<small>Utility-scale · Solar-Farm platform</small></span><ArrowUpRight size={14} /></div>
          {bootstrap && <label className="persona persona-footer"><span className="persona-avatar">{persona === 'alice' ? 'AL' : 'BO'}</span>
            <span className="operations-sr">Demo persona</span>
            <select value={persona} aria-label="Demo persona" aria-describedby="demo-identity-disclosure" onChange={(event) => {
              stream.close(); changePersona(event.target.value);
            }}>{bootstrap.personas.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}</select>
          </label>}
          <details className="demo-disclosure"><summary>About this demo</summary><p id="demo-identity-disclosure">
            Anyone with demo access can select Alice or Bob. Production authentication and privacy are unavailable.
          </p></details>
        </div>
      </aside>
      <main className="workspace">
        <header className="workspace-header">
          <div className="workspace-heading">
            <button className="icon-button mobile-navigation" aria-label={navigationOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={navigationOpen}
              onClick={() => setNavigationOpen((open) => !open)}>{navigationOpen ? <X size={18} /> : <Menu size={18} />}</button>
            <span className="workspace-name">Solar Demo Farm</span><ChevronRight size={13} className="workspace-separator" />
            <h1>{view === 'chat' ? 'Agent workspace' : view === 'farm' ? 'Farm inspector' : view === 'inspection' ? 'Inspections' : 'Connectors'}</h1>
          </div>
          <div className="workspace-actions">
            {bootstrap && <span className="connection" role="status" aria-label="Event connection" data-status={shownConnection}>{shownConnection}</span>}
            {view === 'chat' && <button className="icon-button context-toggle" type="button" aria-label="Agent settings panel" aria-pressed={settingsOpen}
              onClick={() => setSettingsOpen((open) => !open)}><PanelRight size={17} /></button>}
          </div>
        </header>
        {platform && platformReady === false && <div className="platform-banner" role="alert">
          <TriangleAlert size={16} aria-hidden="true" /><span>{PLATFORM_UNAVAILABLE}</span>
        </div>}
        {error && (
          <div className="card error" role="alert">
            <p>{error}</p>
            {bootstrapError && <button onClick={() => changePersona('alice')}>Use Operator Alice</button>}
            <button onClick={() => { setBootstrapError(undefined); retry(request + 1); }}>Retry</button>
            {asset && platform && <a href={assetHref(platform.plantId)}>Return to farm</a>}
          </div>
        )}
        {!bootstrap && !error && <p role="status" className="loading">Loading the workspace…</p>}
        {bootstrap && (
          <div className="workspace-body">
            <div className="farm-workflow surface-scroll" hidden={view !== 'farm'}>
              {platform ? <PlatformFarm persona={persona} plantId={platform.plantId} asset={asset} stream={stream.platform}
                operator={operator} onOpenIncidents={setPlatformIncidents}
                personaLabel={bootstrap.personas.find((option) => option.id === persona)?.label} />
                : source && <div className="view-empty"><Sun size={26} strokeWidth={1.3} /><h2>No farm connected</h2>
                  <p>This server is not connected to the Solar-Farm platform. The agents still answer in chat from their own tools.</p></div>}
            </div>
            <div className="inspection-workflow surface-scroll" hidden={view !== 'inspection'}>
              {connected && epochConfirmed && !canBrowseCatalog &&
                <div className="view-empty"><Camera size={26} strokeWidth={1.3} /><h2>No inspection sources available</h2>
                  <p>This demo persona has no inspection source access. Select another workspace view from the sidebar.</p></div>}
              {canBrowseCatalog && (isString(asset)
                ? <ImportedInspectionGallery persona={persona} asset={asset!} generation={accessGeneration} />
                : <div className="view-empty" id="field-ops"><Camera size={26} strokeWidth={1.3} /><h2>Select a string</h2>
                  <p>Open a string on the farm map to see its imported inspection frames.</p></div>)}
            </div>
            <div className="connectors-workflow surface-scroll" hidden={view !== 'connectors'}>
              <Connectors persona={persona} connected={connected} operator={operator}
                scopeChanges={scopeChanges + reconnects} refreshFarm={() => retry((version) => version + 1)} />
            </div>
            {group && <div className="operations-column" id="solar-operations" hidden={view !== 'chat'}>
              {conversations.filter((item) => visitedThreads.has(item.id)).map((item) =>
                <div key={item.id} hidden={item.id !== visibleThread}>
                  <SolarOperations key={bootstrap.context_epoch} group={item} persona={persona} epoch={bootstrap.context_epoch}
                    roles={bootstrap.roles} scopeChanges={scopeChanges} connected={connected} epochConfirmed={epochConfirmed}
                    subscribeConversation={stream.subscribeConversation} reconnects={reconnects}
                    assetId={asset} canSelectInspection={canBrowseCatalog && isString(asset)} operator={operator}
                    settingsOpen={settingsOpen} setSettingsOpen={setSettingsOpen} />
                </div>)}
            </div>}
          </div>
        )}
      </main>
    </div>
    </AgentStatusContext.Provider>
  );
}
