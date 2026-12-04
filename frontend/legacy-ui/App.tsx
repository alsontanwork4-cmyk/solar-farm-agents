import { ArrowUpRight, Cable, Camera, ChevronDown, ChevronRight, ClipboardList, Menu, MessageSquare, PanelRight, Sun, TriangleAlert, X } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { AssetDetails } from './AssetDetails';
import { CaseQueue } from './CaseQueue';
import { CaseTimeline } from './CaseTimeline';
import { Connectors } from './Connectors';
import { FarmMap, assetHref } from './FarmMap';
import { ImportedInspectionGallery } from './ImportedInspection';
import { FieldOps } from './FieldOps';
import { Portfolio, usePortfolio } from './Portfolio';
import { ReplayPanel } from './ReplayPanel';
import { SolarOperations } from './SolarOperations';
import { loadBootstrap, loadCase, loadCaseQueue, loadSnapshot, vsf } from './api';
import type { Bootstrap, CaseDetail, CaseQueueData, FarmSnapshot, ReplayClock } from './api';
import { PlatformFarm } from './PlatformFarm';
import { useWorkspaceEvents } from './useWorkspaceEvents';
import type { PlatformStatus } from './useWorkspaceEvents';
import { AgentActivityTag, AgentStatusContext, useAgentStatuses } from './agentStatus';
import { FarmHero } from './FarmHero';
import { AgentAvatar } from './AgentAvatar';
import type { AgentID } from './api';

function selection() {
  const location = new URLSearchParams(window.location.hash.slice(1));
  return { asset: location.get('asset') ?? undefined, caseId: location.get('case') ?? undefined };
}

type WorkspaceView = 'chat' | 'farm' | 'inspection' | 'connectors';

/**
 * Where the farm view reads: the Solar-Farm platform when this server is configured for it
 * (/api/vsf/status is ready or unavailable), otherwise the legacy simulator until it is removed.
 */
type FarmSource = { kind: 'legacy' } | { kind: 'platform'; plantId: string };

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
  const [{ asset, caseId }, setSelection] = useState(selection);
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

  return <Workspace key={persona} persona={persona} asset={asset} caseId={caseId} changePersona={changePersona} />;
}

function Workspace({ persona, asset, caseId, changePersona }: {
  persona: string;
  asset: string | undefined;
  caseId: string | undefined;
  changePersona: (id: string) => void;
}) {
  const [bootstrap, setBootstrap] = useState<Bootstrap>();
  const [source, setSource] = useState<FarmSource>();
  const [snapshot, setSnapshot] = useState<FarmSnapshot>();
  const [snapshotScope, setSnapshotScope] = useState<string>();
  const [snapshotConnection, setSnapshotConnection] = useState(-1);
  const [confirmedClock, setConfirmedClock] = useState<ReplayClock>();
  const [bootstrapScope, setBootstrapScope] = useState(-1);
  const [bootstrapError, setBootstrapError] = useState<string>();
  const [snapshotError, setSnapshotError] = useState<string>();
  const [caseQueue, setCaseQueue] = useState<CaseQueueData>();
  const [queueScope, setQueueScope] = useState(-1);
  const [caseError, setCaseError] = useState<string>();
  const [caseDetail, setCaseDetail] = useState<CaseDetail>();
  const [caseScope, setCaseScope] = useState(-1);
  const [detailError, setDetailError] = useState<{ caseId: string; message: string }>();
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
  const { reconnects, revision, scopeChanges } = stream;
  const platformReady = usePlatformReady(persona, !!platform, stream.platform.status);
  const agentStatuses = useAgentStatuses(stream.platform);
  const agentBoard = useMemo(() => platform ? { statuses: agentStatuses, platformReady: platformReady !== false } : undefined,
    [platform, agentStatuses, platformReady]);
  // On the platform farm view the header reports the platform's event stream; elsewhere the workspace stream.
  const shownConnection = platform && view === 'farm' ? stream.platform.status : stream.status;
  const accessGeneration = reconnects + scopeChanges;
  const connected = stream.status === 'Connected';
  const canInspectFrames = connected && bootstrapScope === accessGeneration && bootstrap?.scope.source_ids.includes('field-ops-fixtures');
  const canBrowseCatalog = connected && bootstrapScope === accessGeneration && bootstrap?.scope.source_ids.includes('inspection-media');
  const latestReplay = stream.events.flatMap(({ payload }) => 'farm_id' in payload && payload.replay ? [payload.replay] : []).at(-1);
  const replay = [snapshot?.replay, latestReplay, confirmedClock].reduce<ReplayClock | undefined>((current, candidate) =>
    candidate && (!current || candidate.version > current.version) ? candidate : current, undefined);
  const runId = replay?.run_id;
  const epochConfirmed = snapshotConnection === reconnects && snapshot?.replay?.run_id === runId;
  const importScope = `${asset ?? ''}:${runId ?? ''}:${accessGeneration}:${request}`;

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
      setSource(status.platform !== 'disabled' && status.plant_id ? { kind: 'platform', plantId: status.plant_id } : { kind: 'legacy' });
    }).catch(() => {
      // A server without the gateway, or a refused persona, keeps the simulator view.
      if (!controller.signal.aborted) setSource({ kind: 'legacy' });
    });
    return () => controller.abort();
  }, [persona]);

  // On the platform, the hash names a platform device; the simulator's snapshot stays at farm level for the other views.
  const snapshotAsset = platform ? undefined : asset;
  useEffect(() => {
    if (!source) return;
    const controller = new AbortController();
    setSnapshotError(undefined);
    loadSnapshot(persona, snapshotAsset, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setSnapshot(data);
          setSnapshotScope(importScope);
          setSnapshotConnection(reconnects);
        }
      })
      .catch((error: Error) => { if (!controller.signal.aborted) setSnapshotError(error.message); });
    return () => controller.abort();
  }, [persona, snapshotAsset, source, importScope, revision, reconnects]);

  const queue = queueScope === accessGeneration && caseQueue?.run_id === runId ? caseQueue : undefined;
  const selectedCase = queue?.cases.find((item) => item.id === caseId);
  const selectedRevision = selectedCase?.revision;
  const caseActivity = stream.events.reduce((last, { id, kind, payload }) =>
    (kind === 'case.diagnostic_activity' || kind === 'case.inspection_changed'
      || kind === 'case.manager_decision' || kind === 'case.steering_changed' || kind === 'case.operator_request'
      || kind.startsWith('case.verification_'))
      && 'farm_id' in payload && payload.run_id === runId && payload.case_id === caseId
      ? id : last, 0);
  const affectedBlocks = selectedCase?.category === 'weather'
    ? queue?.weather_episodes.find((episode) => episode.id === selectedCase.weather_episode_id)?.affected_blocks
    : undefined;
  const detail = caseScope === accessGeneration && caseDetail?.run_id === runId && caseDetail?.id === caseId
    ? caseDetail : undefined;
  const conversations = bootstrap?.conversations ?? [];
  const group = conversations.find((item) => item.audience === 'workspace');
  const visibleThread = conversations.some((item) => item.id === activeThread) ? activeThread : group?.id;
  const portfolioActivity = stream.events.reduce((last, { id, kind, payload }) =>
    ((kind === 'portfolio.changed' || kind === 'case.inspection_changed')
      && 'run_id' in payload && payload.run_id === runId) ? id : last, 0);
  const portfolio = usePortfolio(persona, group ? runId : undefined, portfolioActivity, reconnects + scopeChanges);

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

  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    loadCaseQueue(persona, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setCaseQueue(data);
      setQueueScope(accessGeneration);
      setCaseError(undefined);
    }).catch((reason: Error) => {
      if (!controller.signal.aborted) setCaseError(reason.message);
    });
    return () => controller.abort();
  }, [persona, runId, revision, accessGeneration, request]);

  useEffect(() => {
    if (!caseId || !runId || selectedRevision === undefined) return;
    const controller = new AbortController();
    loadCase(persona, caseId, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      setCaseDetail(data);
      setCaseScope(accessGeneration);
      setDetailError(undefined);
    }).catch((reason: Error) => {
      if (!controller.signal.aborted) setDetailError({ caseId, message: reason.message });
    });
    return () => controller.abort();
  }, [persona, runId, caseId, selectedRevision, caseActivity, accessGeneration, request, stream.factRevision]);

  const error = bootstrapError ?? snapshotError;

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
            <ClipboardList size={17} /> Cases <span className="nav-count">{platform ? platformIncidents ?? 0 : queue?.cases.length ?? 0}</span>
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
          {(canInspectFrames || canBrowseCatalog) && <button type="button" aria-label="Field Ops" aria-pressed={view === 'inspection'} onClick={() => visit('field-ops')}>
            <Camera size={17} /> Inspections
          </button>}
          {<button type="button" aria-pressed={view === 'connectors'} onClick={() => visit('connectors')}><Cable size={17} /> Connectors</button>}
        </nav>
        <div className="sidebar-footer">
          <div className="sidebar-farm"><span className="farm-dot" /><span>Solar Demo Farm<small>Utility-scale · Simulation</small></span><ArrowUpRight size={14} /></div>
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
            {asset && <a href={assetHref(platform?.plantId ?? bootstrap?.farm_id ?? 'FARM-01')}>Return to farm</a>}
          </div>
        )}
        {!snapshot && !error && <p role="status" className="loading">Loading the canonical farm…</p>}
        {snapshot && (!snapshotError || snapshot.asset.id === (snapshotAsset ?? bootstrap?.farm_id)) && (
          <div className="workspace-body">
            {platform && <div className="farm-workflow surface-scroll" hidden={view !== 'farm'}>
              <PlatformFarm persona={persona} plantId={platform.plantId} asset={asset} stream={stream.platform}
                operator={bootstrap?.selected.role === 'operator'}
                onOpenIncidents={setPlatformIncidents}
                personaLabel={bootstrap?.personas.find((option) => option.id === persona)?.label} />
            </div>}
            {!platform && <div className="farm-workflow surface-scroll" hidden={view !== 'farm'}>
              <FarmHero snapshot={snapshot} replay={replay} cases={queue?.cases.length ?? 0}
                persona={bootstrap?.personas.find((option) => option.id === persona)?.label}
                map={(insets) => <FarmMap snapshot={snapshot} selectedCase={selectedCase} affectedBlocks={affectedBlocks}
                  variant="hero" insets={insets} />} />
              <div className="farm-panels">
                {replay && (
                  <ReplayPanel
                    clock={replay}
                    persona={persona}
                    operator={bootstrap?.selected.role === 'operator'}
                    connection={stream.status}
                    onChange={(clock) => {
                      if (clock) setConfirmedClock(clock);
                      retry((version) => version + 1);
                    }}
                    authorization={accessGeneration + revision}
                    civilZone={snapshot.site.timezone === 'Asia/Kuala_Lumpur' ? 'MYT' : replay.farm_time.slice(-6)}
                  />
                )}
                <div className="inspector-grid">
                  <AssetDetails snapshot={snapshot} persona={persona} showImports={connected && snapshotScope === importScope} />
                  {replay && <CaseQueue key={runId} queue={queue} selected={caseId} persona={persona}
                    operator={bootstrap?.selected.role === 'operator'} clock={replay}
                    connected={connected} error={caseError}
                    portfolio={group && <Portfolio key={persona} {...portfolio} mode="queue"
                      persona={persona} clock={replay} connected={connected} />}
                    selectCase={(item) => {
                      window.location.hash = assetHref(item.asset_id, item.id);
                      retry((version) => version + 1);
                    }} />}
                </div>
                <CaseTimeline
                  events={stream.events} revision={snapshot.revision} detail={detail} runId={runId}
                  hasCases={!!queue?.cases.length} error={detailError?.caseId === caseId ? detailError?.message : undefined}
                  persona={persona} refresh={() => retry((version) => version + 1)}
                  clock={replay ?? undefined} canBrowse={!!canBrowseCatalog}
                  operator={bootstrap?.selected.role === 'operator'} inspectionActivity={caseActivity + reconnects}
                />
              </div>
            </div>}
            <div className="inspection-workflow surface-scroll" hidden={view !== 'inspection'}>
                {connected && bootstrapScope === accessGeneration && !canInspectFrames && !canBrowseCatalog &&
                  <div className="view-empty"><Camera size={26} strokeWidth={1.3} /><h2>No inspection sources available</h2>
                    <p>This demo persona has no inspection source access. Select another workspace view from the sidebar.</p></div>}
                {(canInspectFrames || canBrowseCatalog) && <FieldOps
                  persona={persona} events={stream.events} showFixture={!!canInspectFrames}
                  clock={canBrowseCatalog ? replay ?? undefined : undefined} asset={snapshot.asset} reconnects={reconnects}
                />}
                {canBrowseCatalog && (snapshot.asset.kind === 'string' || selectedCase) &&
                  <ImportedInspectionGallery persona={persona} asset={snapshot.asset.id} generation={accessGeneration} />}
            </div>
            <div className="connectors-workflow surface-scroll" hidden={view !== 'connectors'}>
                {bootstrap && <Connectors persona={persona} connected={connected} operator={bootstrap.selected.role === 'operator'}
                  scopeChanges={scopeChanges + reconnects} refreshFarm={() => retry((version) => version + 1)} />}
              </div>
              {group && replay && <div className="operations-column" id="solar-operations" hidden={view !== 'chat'}>
                {conversations.filter((item) => visitedThreads.has(item.id)).map((item) =>
                  <div key={item.id} hidden={item.id !== visibleThread}>
                    <SolarOperations key={replay.context_epoch} group={item} persona={persona} epoch={replay.context_epoch}
                      roles={bootstrap?.roles} scopeChanges={scopeChanges} connected={connected}
                      epochConfirmed={epochConfirmed}
                      portfolio={item.id === group.id ? <Portfolio key={persona} {...portfolio} mode="group"
                        persona={persona} clock={replay} connected={connected} /> : undefined}
                      farmTime={replay.farm_time} factRevision={stream.factRevision} caseProgressRevision={stream.caseProgressRevision}
                      subscribeConversation={stream.subscribeConversation} reconnects={reconnects}
                      selectedCase={detail ?? selectedCase} replay={replay}
                      assetId={snapshot.asset.id} canSelectInspection={!!canBrowseCatalog && (snapshot.asset.kind === 'string' || !!selectedCase)} operator={bootstrap?.selected.role === 'operator'}
                      canStartCase={bootstrap?.selected.role === 'operator'
                        && ['block', 'inverter', 'mppt'].includes(snapshot.asset.kind)}
                      openCase={(id, assetId) => {
                        window.location.hash = assetHref(assetId, id);
                        visit('case-timeline');
                      }} openReplay={() => visit('healthy-replay')}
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
