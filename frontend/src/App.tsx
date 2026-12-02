import { Aperture, Cable, Camera, ClipboardList, Clock3, MapPinned, MessageSquare, Radio, SquareStack, Sun } from 'lucide-react';
import { useEffect, useState } from 'react';
import { AssetDetails } from './AssetDetails';
import { CaseQueue } from './CaseQueue';
import { CaseTimeline } from './CaseTimeline';
import { Connectors } from './Connectors';
import { FarmMap, assetHref } from './FarmMap';
import { ImportedInspectionGallery } from './ImportedInspection';
import { FieldOps } from './FieldOps';
import { Portfolio, usePortfolio } from './Portfolio';
import { ReplayPanel } from './ReplayPanel';
import { RecordedPlayback, recordingLabel } from './RecordedPlayback';
import { SolarOperations } from './SolarOperations';
import { loadBootstrap, loadCase, loadCaseQueue, loadRecordings, loadSnapshot } from './api';
import type { Bootstrap, CaseDetail, CaseQueueData, FarmSnapshot, RecordingSummary, ReplayClock } from './api';
import { useWorkspaceEvents } from './useWorkspaceEvents';

function selection() {
  const location = new URLSearchParams(window.location.hash.slice(1));
  return { asset: location.get('asset') ?? undefined, caseId: location.get('case') ?? undefined };
}

const destinations = [
  { id: 'healthy-replay', label: 'Farm replay', Icon: Clock3 },
  { id: 'farm-map', label: 'Farm map', Icon: MapPinned },
  { id: 'asset-details', label: 'Asset details', Icon: SquareStack },
  { id: 'case-queue', label: 'Case queue', Icon: ClipboardList },
  { id: 'case-timeline', label: 'Case timeline', Icon: ClipboardList },
  { id: 'connectors', label: 'Connectors', Icon: Cable },
];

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
  const [conversationOpen, setConversationOpen] = useState(false);
  const [activeThread, setActiveThread] = useState('solar-operations');
  const [visitedThreads, setVisitedThreads] = useState(new Set(['solar-operations']));
  const [recording, setRecording] = useState(() => new URLSearchParams(window.location.search).get('recording') ?? '');
  const [recordings, setRecordings] = useState<RecordingSummary[]>([]);
  const stream = useWorkspaceEvents(persona, !!bootstrap && !recording);
  const { reconnects, revision, scopeChanges } = stream;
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
    void loadRecordings(persona, controller.signal).then((items) => {
      if (!controller.signal.aborted) setRecordings(items);
    }).catch(() => undefined);
    return () => controller.abort();
  }, [persona]);

  function selectRecording(id: string) {
    const url = new URL(window.location.href);
    if (id) {
      stream.close();
      url.searchParams.set('recording', id);
    } else {
      url.searchParams.delete('recording');
      retry((version) => version + 1);
    }
    window.history.replaceState(null, '', url);
    setRecording(id);
  }

  useEffect(() => {
    if (recording) return;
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
  }, [persona, request, accessGeneration, recording]);

  useEffect(() => {
    if (recording) return;
    const controller = new AbortController();
    setSnapshotError(undefined);
    loadSnapshot(persona, asset, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setSnapshot(data);
          setSnapshotScope(importScope);
          setSnapshotConnection(reconnects);
        }
      })
      .catch((error: Error) => { if (!controller.signal.aborted) setSnapshotError(error.message); });
    return () => controller.abort();
  }, [persona, asset, importScope, revision, reconnects, recording]);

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
  const portfolioActivity = stream.events.reduce((last, { id, kind, payload }) =>
    ((kind === 'portfolio.changed' || kind === 'case.inspection_changed')
      && 'run_id' in payload && payload.run_id === runId) ? id : last, 0);
  const portfolio = usePortfolio(persona, group && !recording ? runId : undefined, portfolioActivity, reconnects + scopeChanges);

  function visit(id: string) {
    setConversationOpen(id === 'solar-operations');
    requestAnimationFrame(() => document.getElementById(id)?.scrollIntoView());
  }

  function openConversation(id: string) {
    setActiveThread(id);
    setVisitedThreads((current) => new Set(current).add(id));
    visit('solar-operations');
  }

  useEffect(() => {
    if (!runId || recording) return;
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
  }, [persona, runId, revision, accessGeneration, request, recording]);

  useEffect(() => {
    if (!caseId || !runId || selectedRevision === undefined || recording) return;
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
  }, [persona, runId, caseId, selectedRevision, caseActivity, accessGeneration, request, stream.factRevision, recording]);

  const error = bootstrapError ?? snapshotError;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><Sun size={23} /></div><span>Solar Operations</span></div>
        <nav className="workspace-nav" aria-label="Workspace">
          {destinations.filter(({ id }) => !recording || id === 'farm-map' || id === 'case-timeline').map(({ id, label, Icon }) => (
            <button key={id} type="button" onClick={() => visit(id)}>
              <Icon size={17} /> {label}
            </button>
          ))}
          {!recording && group && <button type="button" onClick={() => openConversation(group.id)}><MessageSquare size={17} /> Conversation</button>}
          {!recording && conversations.filter((item) => item.audience === persona).map((item) =>
            <button className="workspace-dm" key={item.id} type="button" aria-pressed={activeThread === item.id}
              onClick={() => openConversation(item.id)}><MessageSquare size={16} /> {item.label}</button>)}
          {!recording && canInspectFrames && <button type="button" onClick={() => visit('field-ops')}>
            <Camera size={17} /> Field Ops
          </button>}
          {!recording && canBrowseCatalog && <button type="button" onClick={() => visit('inspection-media')}>
            <Aperture size={17} /> Inspection media
          </button>}
        </nav>
        <div className="sidebar-status">
          <Radio size={16} /><div><strong>Controlled demo</strong>{!recording && canInspectFrames && <span>Field Ops fixture proof available</span>}</div>
        </div>
      </aside>
      <main className="workspace">
        <header className="workspace-header">
          <div>
            <p className="workspace-name">{snapshot?.ancestry[0]?.label ?? snapshot?.asset.label ?? 'Solar Demo Farm'}</p>
            <h1>{recording ? 'Recorded execution' : 'Farm inspector'}</h1>
          </div>
          <div className="workspace-actions">
            <span className="demo-label">Simulation demo</span>
            {!recording && bootstrap && <span className="connection" role="status" aria-label="Event connection" data-status={stream.status}>{stream.status}</span>}
            {(recording || !!recordings.length) && <label className="persona execution-picker"><span>Execution view</span>
              <select value={recording} onChange={(event) => selectRecording(event.target.value)}>
                <option value="">Live workspace</option>
                {recording && !recordings.some((item) => item.id === recording) &&
                  <option value={recording}>Selected recording</option>}
                {recordings.map((item) => <option key={item.id} value={item.id}>{recordingLabel(item.title)}</option>)}
              </select>
            </label>}
            {bootstrap && (
              <label className="persona"><span>Demo persona</span>
                <select value={persona} aria-label="Demo persona" aria-describedby="demo-identity-disclosure" onChange={(event) => {
                  stream.close();
                  changePersona(event.target.value);
                }}>
                  {bootstrap.personas.map((option) => <option key={option.id} value={option.id}>{option.label}</option>)}
                </select>
              </label>
            )}
          </div>
        </header>
        {bootstrap && <p id="demo-identity-disclosure" className="demo-disclosure">
          Anyone with demo access can select Alice or Bob. Production authentication and privacy are unavailable.
        </p>}
        {recording ? <RecordedPlayback key={recording} id={recording} persona={persona} /> : <>
        {error && (
          <div className="card error" role="alert">
            <p>{error}</p>
            {bootstrapError && <button onClick={() => changePersona('alice')}>Use Operator Alice</button>}
            <button onClick={() => { setBootstrapError(undefined); retry(request + 1); }}>Retry</button>
            {asset && <a href={assetHref(bootstrap?.farm_id ?? 'FARM-01')}>Return to farm</a>}
          </div>
        )}
        {!snapshot && !error && <p role="status" className="loading">Loading the canonical farm…</p>}
        {snapshot && (!snapshotError || snapshot.asset.id === (asset ?? bootstrap?.farm_id)) && (
          <>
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
            <FarmSummary snapshot={snapshot} />
            <div className="operations-workspace" data-conversation-open={conversationOpen} data-has-conversation={!!group}>
              <div className="farm-workflow">
                <div className="inspector-grid">
                  <div className="map-and-asset">
                    <FarmMap snapshot={snapshot} selectedCase={selectedCase} affectedBlocks={affectedBlocks} />
                    <AssetDetails snapshot={snapshot} persona={persona} showImports={connected && snapshotScope === importScope} />
                  </div>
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
                {(canInspectFrames || canBrowseCatalog) && <FieldOps
                  persona={persona} events={stream.events} showFixture={!!canInspectFrames}
                  clock={canBrowseCatalog ? replay ?? undefined : undefined} asset={snapshot.asset} reconnects={reconnects}
                />}
                {canBrowseCatalog && (snapshot.asset.kind === 'string' || selectedCase) &&
                  <ImportedInspectionGallery persona={persona} asset={snapshot.asset.id} generation={accessGeneration} />}
                {bootstrap && <Connectors persona={persona} connected={connected} operator={bootstrap.selected.role === 'operator'}
                  scopeChanges={scopeChanges + reconnects} refreshFarm={() => retry((version) => version + 1)} />}
              </div>
              {group && replay && <div className="operations-column" id="solar-operations">
                <button className="operations-back" type="button" onClick={() => visit('farm-map')}>Farm workspace</button>
                {activeThread !== group.id && <button className="operations-group-link" type="button"
                  onClick={() => openConversation(group.id)}>Solar Operations group</button>}
                {conversations.filter((item) => visitedThreads.has(item.id)).map((item) =>
                  <div key={item.id} hidden={item.id !== activeThread}>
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
                      }} />
                  </div>)}
              </div>}
            </div>
          </>
        )}
        </>}
      </main>
    </div>
  );
}

function FarmSummary({ snapshot }: { snapshot: FarmSnapshot }) {
  const { counts, capacity, resources } = snapshot;
  return (
    <dl className="farm-summary" aria-label="Farm at a glance">
      <div><dt>DC nameplate</dt><dd>{capacity.dc_kw / 1000} <small>MWdc</small></dd></div>
      <div><dt>AC capacity</dt><dd>{capacity.ac_kw / 1000} <small>MWac</small></dd></div>
      <div><dt>Fixed-tilt blocks</dt><dd>{counts.block}</dd></div>
      <div><dt>Inverters</dt><dd>{counts.inverter}</dd></div>
      <div><dt>Modules</dt><dd>{counts.module?.toLocaleString('en-US')}</dd></div>
      {resources.length > 0 && (
        <div><dt>Field resources</dt><dd><small>{resources.map(({ kind }) => `1 ${kind}`).join(' · ')}</small></dd></div>
      )}
    </dl>
  );
}
