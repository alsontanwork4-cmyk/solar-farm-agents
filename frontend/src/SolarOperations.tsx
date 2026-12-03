import { ArrowDown, ArrowUp, ArrowUpRight, SendHorizontal, Settings2, SlidersHorizontal } from 'lucide-react';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { AgentProfilePanel } from './AgentProfilePanel';
import { AgentAvatar } from './AgentAvatar';
import type { SettingsTab } from './AgentSettingsEditor';
import type { CorrectionSelection } from './AgentProfilePanel';
import { caseVersion, loadConversation, loadPrivateEvidence, sendMessage, stopReply } from './api';
import type { AgentID, CaseSummary, ChatCommand, ChatMessage, ChatTurn, OperationalFact, OperationsGroup, ReplayClock } from './api';
import { snapshotEvidenceUrl } from './connectorApi';
import type { ImportedObservation, ImportedSelection } from './connectorApi';
import { ImportedInspectionObservations, InspectionFrameChoices, useInspectionImports } from './ImportedInspection';
import { SnapshotEvidence } from './SnapshotEvidence';
import { assetHref } from './FarmMap';
import type { SubscribeConversation } from './useWorkspaceEvents';
import './operations.css';

const MAX_MESSAGE_IDS = 30;

const toolLabels: Record<string, string> = {
  read_portfolio_record: 'Read portfolio record',
  consult_peer: 'Consult specialist',
  get_farm_context: 'Read farm context',
  get_case_evidence: 'Read case evidence',
  get_field_method: 'Read field method',
  get_private_evidence: 'Read private evidence',
  get_snapshot_evidence: 'Read snapshot evidence',
  get_selected_frames: 'Read selected inspection frames',
  get_custom_meter_reading: 'Read custom MCP meter',
  get_custom_meter_evidence: 'Read pinned MCP meter evidence',
  search_history: 'Search conversation history',
};

type Props = {
  group: OperationsGroup;
  persona: string;
  epoch: number;
  farmTime: string;
  factRevision: number;
  caseProgressRevision: number;
  roles?: Array<{ id: string; label: string }>;
  subscribeConversation: SubscribeConversation;
  reconnects: number;
  scopeChanges: number;
  connected: boolean;
  epochConfirmed: boolean;
  selectedCase?: CaseSummary;
  replay: ReplayClock;
  assetId: string;
  canStartCase: boolean;
  canSelectInspection: boolean;
  operator: boolean;
  portfolio?: ReactNode;
  openCase: (id: string, assetId: string) => void;
  openReplay: () => void;
  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;
};

function clientMessageId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

function awaitingReply(turn: ChatTurn) {
  return turn.task?.state === 'ready' || turn.task?.state === 'running';
}

type CachedTurn = ChatTurn & { verifiedAt?: number };
type ToolActivity = NonNullable<ChatTurn['runtime_observed']>['tools'][number];

export function SolarOperations({
  group, persona, epoch, farmTime, factRevision, caseProgressRevision, roles, subscribeConversation, reconnects,
  scopeChanges, connected, epochConfirmed, selectedCase, replay, assetId, canStartCase, canSelectInspection, operator, openCase, openReplay, portfolio,
  settingsOpen, setSettingsOpen,
}: Props) {
  const [turns, setTurns] = useState<CachedTurn[]>([]);
  const loadedTurns = useRef(new Map<string, CachedTurn>());
  const refreshLoaded = useRef<(select: (turn: ChatTurn) => unknown) => void>(() => {});
  const loadedIds = useRef(new Set<string>());
  const generation = scopeChanges + reconnects;
  const accessGeneration = useRef(generation);
  const visibleTurns = useMemo(() => connected && !epochConfirmed ? [] : turns.filter((turn) =>
    !turn.source_dependent || (connected && turn.verifiedAt === generation)), [turns, connected, epochConfirmed, generation]);
  const [before, setBefore] = useState<string | null>();
  const [reload, setReload] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState('');
  const [text, setText] = useState('');
  const [attachment, setAttachment] = useState('');
  const [sharedFacts, setSharedFacts] = useState<OperationalFact[]>([]);
  const [report, setReport] = useState<{ revision?: number; availability: string }>();
  const [mentions, setMentions] = useState<AgentID[]>([]);
  const [purpose, setPurpose] = useState<NonNullable<ChatCommand['intent']> | 'steer'>('question');
  const [direction, setDirection] = useState<NonNullable<ChatCommand['steering']>['direction'] | ''>('');
  const [linkedCaseId, setLinkedCaseId] = useState<string>();
  const [correction, setCorrection] = useState(false);
  const [resolution, setResolution] = useState<string>();
  const [failed, setFailed] = useState<ChatCommand>();
  const [sending, setSending] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [follow, setFollow] = useState(true);
  const [announcement, setAnnouncement] = useState('');
  const [profileRole, setProfileRole] = useState<AgentID>();
  const [profileTab, setProfileTab] = useState<SettingsTab>('soul');
  const [profileRequest, setProfileRequest] = useState(0);
  const profileOpener = useRef<HTMLButtonElement | null>(null);
  const [memoryCorrection, setMemoryCorrection] = useState<CorrectionSelection>();
  const memoryInput = useRef<HTMLTextAreaElement>(null);
  const memoryIdInput = useRef<HTMLInputElement>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const olderHeight = useRef<number | undefined>(undefined);
  const knownTasks = useRef(new Map<string, string>());
  const linkedCase = selectedCase?.id === linkedCaseId ? selectedCase : undefined;
  const labels = Object.fromEntries([...(roles ?? []), ...group.members].map(({ id, label }) => [id, label]));
  const isDM = group.audience !== 'workspace';
  const fieldOpsDM = isDM && group.members.some((member) => member.id === 'field_ops_manager' && member.kind === 'agent');
  const canAttachFrames = canSelectInspection && fieldOpsDM && purpose === 'question' && !correction && !resolution && !attachment.trim();
  const frameScope = `${assetId}:${generation}:${epoch}`;
  const [frameSelection, setFrameSelection] = useState<{ scope: string; ids: string[] }>();
  const captures = useInspectionImports(persona, canAttachFrames ? assetId : undefined, generation);
  const selectedFrames = canAttachFrames && frameSelection?.scope === frameScope
    ? frameSelection.ids.filter((id) => captures.some((capture) => capture.frames.some((frame) => frame.id === id))) : [];
  const staleFrames = !!frameSelection?.ids.length && selectedFrames.length !== frameSelection.ids.length;
  const today = farmTime.slice(0, 10);
  const agentId = group.members.find((member) => member.kind === 'agent')?.id;
  const agentDescription = !isDM ? 'One conversation. Three specialists.' : agentId === 'platform_engineer'
    ? 'Production analysis & recovery verification' : agentId === 'field_ops_manager'
      ? 'Inspection evidence & field operations' : 'Your farm coordinator';
  const suggestions = !isDM ? ['Where are we losing output?', 'What should we investigate next?', 'Explain how the team works']
    : agentId === 'platform_engineer' ? ['Compare output with expected production', 'What evidence would confirm recovery?']
      : agentId === 'field_ops_manager' ? ['What can a drone inspection tell us?', 'Which cleaning method fits this farm?']
        : ['Summarize the current farm situation', 'Help me prioritize the open cases'];
  const currentFact = !connected || epochConfirmed
    ? sharedFacts.find((fact) => fact.valid_from.slice(0, 10) === today) : undefined;

  const merge = useCallback((items: ChatTurn[], reconciledIds: string[] = [], verifiedAt?: number) => {
    const byId = loadedTurns.current;
    if (reconciledIds.length) {
      const visible = new Set(items.map((item) => item.request.id));
      for (const id of reconciledIds) {
        if (!visible.has(id)) byId.delete(id);
      }
    }
    for (const item of items) {
      loadedIds.current.add(item.request.id);
      const previous = byId.get(item.request.id);
      if (previous && item.revision < previous.revision) continue;
      byId.set(item.request.id, {
        ...item,
        verifiedAt: verifiedAt ?? previous?.verifiedAt,
        unresolved_correction: item.unresolved_correction && previous?.unresolved_correction !== false,
        case_progress: previous?.case_progress && item.case_progress
          && previous.case_progress.revision > item.case_progress.revision ? previous.case_progress : item.case_progress,
      });
    }
    setTurns([...byId.values()].sort((a, b) => a.request.wall_time.localeCompare(b.request.wall_time)));
  }, []);

  const mergeTranscriptPage = useCallback((items: ChatTurn[], verifiedAt: number) => {
    merge(items, [], verifiedAt);
    // A terminal SSE can arrive before a stale page first makes its turn visible.
    const pendingIds = new Set(items.filter(awaitingReply).map((turn) => turn.request.id));
    if (pendingIds.size) refreshLoaded.current((turn) => pendingIds.has(turn.request.id) && awaitingReply(turn));
  }, [merge]);

  useLayoutEffect(() => {
    accessGeneration.current = generation;
    setBefore(undefined);
    setAnnouncement('');
  }, [generation]);

  function openProfile(opener: HTMLButtonElement, role: AgentID, tab: SettingsTab) {
    profileOpener.current = opener;
    setProfileTab(tab);
    setProfileRole(role);
    setProfileRequest((request) => request + 1);
    setSettingsOpen(true);
  }

  function closeProfile() {
    setSettingsOpen(false);
    requestAnimationFrame(() => profileOpener.current?.focus());
  }

  function selectMemory(selection: CorrectionSelection) {
    setMemoryCorrection(selection);
    setFollow(true);
    // Focus moves a frame later, once the form exists. Leave it alone if the user has already clicked into a field.
    const opener = document.activeElement;
    requestAnimationFrame(() => {
      if (document.activeElement !== opener && document.activeElement !== document.body) return;
      (selection.revision === 0 ? memoryIdInput.current : memoryInput.current)?.focus();
    });
  }

  useEffect(() => {
    const controller = new AbortController();
    loadConversation(persona, group.id, { signal: controller.signal }).then((page) => {
      if (controller.signal.aborted || page.context_epoch !== epoch || generation !== accessGeneration.current) return;
      mergeTranscriptPage(page.turns, generation);
      setSharedFacts((current) => (page.shared_facts?.[0]?.revision ?? 0) >= (current[0]?.revision ?? 0)
        ? page.shared_facts ?? [] : current);
      setBefore((current) => current === undefined ? page.next_before_message_id ?? null : current);
      setLoaded(true);
    }).catch((error: Error) => {
      if (!controller.signal.aborted && generation === accessGeneration.current) setProblem(error.message);
    });
    return () => controller.abort();
  }, [persona, group.id, epoch, generation, reload, mergeTranscriptPage, factRevision]);

  useEffect(() => {
    const controller = new AbortController();
    const current = () => !controller.signal.aborted && generation === accessGeneration.current;
    const pending = new Set<string>();
    let latestNeeded = false;
    let reading = false;
    let timer: number | undefined;

    function schedule() {
      if (current() && !reading && timer === undefined) {
        timer = window.setTimeout(() => {
          timer = undefined;
          void reconcile();
        }, 25);
      }
    }

    async function reconcile() {
      if (!current()) return;
      reading = true;
      if (latestNeeded) {
        latestNeeded = false;
        setReload((count) => count + 1);
      }
      try {
        while (pending.size && current()) {
          const messageIds = [...pending].slice(0, MAX_MESSAGE_IDS);
          messageIds.forEach((id) => pending.delete(id));
          try {
            const result = await loadConversation(persona, group.id, { messageIds, signal: controller.signal });
            if (current() && result.context_epoch === epoch) merge(result.turns, messageIds, generation);
          } catch (error) {
            if (current()) merge([], messageIds);
            throw error;
          }
        }
      } catch (error) {
        if (current()) setProblem(error instanceof Error ? error.message : 'Could not refresh conversation replies.');
      } finally {
        reading = false;
        if (latestNeeded || pending.size) schedule();
      }
    }

    const unsubscribe = subscribeConversation((activity) => {
      if (activity.conversation_id !== group.id || activity.context_epoch !== epoch) return;
      if (loadedTurns.current.has(activity.message_id)) pending.add(activity.message_id);
      else if (activity.message?.actor_kind === 'human') latestNeeded = true;
      for (const id of activity.message?.resolves ?? []) {
        if (loadedTurns.current.has(id)) pending.add(id);
      }
      if (latestNeeded || pending.size) schedule();
    });

    refreshLoaded.current = (select) => {
      for (const turn of loadedTurns.current.values()) {
        if (select(turn)) pending.add(turn.request.id);
      }
      if (pending.size) schedule();
    };
    if (generation) {
      for (const id of loadedIds.current) pending.add(id);
      if (pending.size) schedule();
    }
    return () => {
      unsubscribe();
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [persona, group.id, epoch, generation, merge, subscribeConversation]);

  useEffect(() => {
    if (caseProgressRevision) refreshLoaded.current((turn) => turn.case_progress || turn.steering);
  }, [caseProgressRevision]);

  useEffect(() => {
    if (factRevision) refreshLoaded.current((turn) => turn.task);
  }, [factRevision]);

  useLayoutEffect(() => {
    const list = scroll.current;
    if (!list) return;
    if (olderHeight.current !== undefined) {
      list.scrollTop = list.scrollHeight - olderHeight.current;
      olderHeight.current = undefined;
    } else if (follow) {
      list.scrollTop = list.scrollHeight;
    }
  }, [visibleTurns, follow]);

  useEffect(() => {
    for (const turn of visibleTurns) {
      if (!turn.task) continue;
      const previous = knownTasks.current.get(turn.task.id);
      knownTasks.current.set(turn.task.id, turn.task.state);
      if (previous && previous !== 'done' && turn.task.state === 'done') {
        setAnnouncement(`${labels[turn.task.recipient_id]} replied to ${turn.request.text.slice(0, 80)}`);
      }
    }
  }, [visibleTurns, group]);

  async function loadOlder() {
    if (!before) return;
    setLoadingOlder(true);
    const generation = accessGeneration.current;
    try {
      const page = await loadConversation(persona, group.id, { before });
      if (page.context_epoch !== epoch || generation !== accessGeneration.current) return;
      setBefore(page.next_before_message_id ?? null);
      if (scroll.current) olderHeight.current = scroll.current.scrollHeight - scroll.current.scrollTop;
      mergeTranscriptPage(page.turns, generation);
    } catch {
      if (generation === accessGeneration.current) setProblem('Could not load earlier messages.');
    } finally {
      setLoadingOlder(false);
    }
  }

  async function submit(command: ChatCommand) {
    setSending(true);
    setProblem('');
    try {
      await sendMessage(persona, group.id, command);
      if (command.resolves?.length) {
        merge([...loadedTurns.current.values()].filter((turn) => command.resolves?.includes(turn.request.id))
          .map((turn) => ({ ...turn, unresolved_correction: false })));
      }
      if (command.crew_report) {
        setReport(undefined);
      } else if (command.memory_correction) {
        setMemoryCorrection(undefined);
        setAnnouncement('Memory correction recorded.');
      } else {
        setText('');
        setAttachment('');
        setFrameSelection(undefined);
        setMentions([]);
        setPurpose('question');
        setDirection('');
        setCorrection(false);
        setResolution(undefined);
      }
      setFailed(undefined);
      setFollow(true);
      setReload((count) => count + 1);
    } catch (error) {
      setFailed(command);
      setProblem(error instanceof Error ? error.message : 'Could not confirm this message.');
      if (command.crew_report) setReload((count) => count + 1);
    } finally {
      setSending(false);
      if (command.memory_correction && memoryInput.current) memoryInput.current.focus();
      else composer.current?.focus();
    }
  }

  async function stop(taskId: string) {
    try {
      await stopReply(persona, group.id, taskId);
      setReload((count) => count + 1);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'Could not stop this reply.');
    }
  }

  const panelRole = profileRole ?? agentId as AgentID | undefined;
  return (
    <div className="operations-layout">
    <section className="operations card" aria-labelledby={`${group.id}-title`}>
      <header className="operations-header">
        <div className="thread-heading"><AgentAvatar role={agentId as AgentID} size={40} />
          <div><h2 id={`${group.id}-title`}>{group.label}</h2><p>{agentDescription}</p></div>
          <button type="button" className="agent-settings-opener" onClick={(event) =>
            openProfile(event.currentTarget, agentId as AgentID, 'soul')}><Settings2 size={15} /> Agent settings</button>
        </div>
        <details className="operations-members" open>
          <summary>Members</summary>
          <ul aria-label={`${group.label} members`}>
            {group.members.map((member) => <li key={member.id}>
              {member.kind === 'agent' ? <button type="button" className="operations-inline"
                aria-label={`${member.label} profile`} onClick={(event) =>
                  openProfile(event.currentTarget, member.id as AgentID, 'activity')}>{member.label}</button> : member.label}
            </li>)}
          </ul>
        </details>
      </header>
      {portfolio && <details className="conversation-actions"><summary><SlidersHorizontal size={13} /> Farm reports & priorities</summary>{portfolio}</details>}
      <div className="operations-thread" ref={scroll} aria-label="Conversation messages" tabIndex={0}
        onScroll={({ currentTarget: list }) => setFollow(list.scrollHeight - list.clientHeight - list.scrollTop < 24)}>
        {!!sharedFacts.length && <details className="operations-facts" open>
          <summary>Shared crew availability</summary>
          {sharedFacts.map((fact) => <div key={fact.id}>
            <strong>{fact.statement}</strong>
            <p className="operations-note">
              Operator-reported by Operator Alice · {fact.resource_id} · {fact.valid_from.slice(0, 10)} farm day · revision {fact.revision}
              {sharedFacts.some((entry) => entry.supersedes_id === fact.id) ? ' · Superseded'
                : fact.valid_from.slice(0, 10) !== today ? ' · Expired' : ''}
              {fact.supersedes_id ? ' · Correction' : ''}
            </p>
          </div>)}
        </details>}
        {before && <button className="operations-load" type="button" disabled={loadingOlder} onClick={loadOlder}>
          <ArrowUp size={14} aria-hidden="true" /> Earlier messages
        </button>}
        {loaded && !turns.length && <div className="conversation-welcome">
          <AgentAvatar role={agentId as AgentID} size={64} />
          <p className="welcome-eyebrow">{isDM ? group.label.replace(/ DM$/, '') : 'SOLAR OPERATIONS'}</p>
          <h3>{isDM ? 'Let’s take a closer look.' : 'Your farm. Working together.'}</h3>
          <p className="operations-empty">{isDM ? 'Ask a question, follow the evidence, and work through the next step.'
            : 'Understand production, investigate losses, and coordinate field work with your agent team.'}</p>
          <div className="conversation-starters">{suggestions.map((prompt) => <button key={prompt} type="button" onClick={() => {
            setText(prompt); composer.current?.focus();
          }}>{prompt}<ArrowUpRight size={14} /></button>)}</div>
        </div>}
        {visibleTurns.map((turn) => (
          <Turn key={turn.request.id} turn={turn} labels={labels} persona={persona}
            scopeChanges={generation} stop={stop} openCase={openCase}
            resolve={turn.unresolved_correction && turn.request.actor_id === persona ? () => {
              setPurpose('question');
              setResolution(turn.request.id);
              setMentions(turn.request.mentions ?? []);
              composer.current?.focus();
            } : undefined} />
        ))}
      </div>
      {!follow && <button className="operations-latest" type="button" onClick={() => setFollow(true)}>
        <ArrowDown size={14} aria-hidden="true" /> Jump to latest
      </button>}
      <span className="operations-sr" role="status">{connected ? announcement : ''}</span>
      <form className="operations-composer" onSubmit={(event) => {
        event.preventDefault();
        if (memoryCorrection) {
          if (sending || failed || !memoryCorrection.id || !memoryCorrection.text.trim()) return;
          const { id, revision, scope, role, text: value } = memoryCorrection;
          void submit({
            context_epoch: epoch, client_message_id: clientMessageId(), mentions: isDM ? [] : [role],
            intent: 'question', correction: false,
            memory_correction: scope === 'shared' ? { scope, fact_id: id, expected_revision: revision, reason: value }
              : { scope, fact_id: id, expected_revision: revision, text: value },
          });
          return;
        }
        if (sending || failed || staleFrames || !text.trim()) return;
        if (purpose === 'steer') {
          if (!selectedCase || !direction) return;
          void submit({
            text, intent: 'question', correction: false, case_id: selectedCase.id,
            context_epoch: epoch, client_message_id: clientMessageId(),
            steering: { direction, ...caseVersion(selectedCase, replay) },
          });
          return;
        }
        void submit({
          text, mentions: purpose === 'investigate' ? [] : mentions, intent: purpose, correction,
          case_id: linkedCase?.id, asset_id: linkedCase?.asset_id ?? assetId,
          attachment: isDM && (linkedCase || purpose === 'investigate') ? attachment.trim() || undefined : undefined,
          inspection_frame_ids: selectedFrames.length ? selectedFrames : undefined,
          resolves: resolution ? [resolution] : [], context_epoch: epoch, client_message_id: clientMessageId(),
        });
      }}>
        {problem && <p role="alert" className="operations-problem">{problem}</p>}
        {replay.state === 'paused' && <div className="conversation-paused"><span>Farm paused · New replies wait for Resume.</span>
          <button type="button" onClick={openReplay}>Replay controls <ArrowUpRight size={12} /></button></div>}
        {failed && <div className="operations-controls">
          <button type="button" disabled={sending} onClick={() => void submit(failed)}>Retry same message</button>
          <button type="button" disabled={sending} onClick={() => {
            if (failed.crew_report) setReport(undefined);
            setFailed(undefined);
            setProblem('');
          }}>Edit draft</button>
        </div>}
        {memoryCorrection ? <fieldset disabled={sending || !!failed} aria-label="Memory correction">
          <p className="operations-note">{memoryCorrection.scope === 'private' ? 'Private preference' : 'Retract shared fact'}
            {memoryCorrection.revision > 0 && <> · {memoryCorrection.id} · revision {memoryCorrection.revision}</>}
          </p>
          {memoryCorrection.revision === 0 && <label>Preference ID
            <input ref={memoryIdInput} aria-label="Preference ID" required pattern={'[a-zA-Z0-9:_\\-]+'} maxLength={128}
              value={memoryCorrection.id} onChange={(event) =>
                setMemoryCorrection({ ...memoryCorrection, id: event.target.value })} />
          </label>}
          <textarea aria-label={memoryCorrection.scope === 'private' ? 'Preference' : 'Correction reason'}
            ref={memoryInput} required maxLength={memoryCorrection.scope === 'private' ? 4000 : 800}
            value={memoryCorrection.text} onChange={(event) =>
              setMemoryCorrection({ ...memoryCorrection, text: event.target.value })} />
          <div className="operations-controls">
            <button type="button" onClick={() => setMemoryCorrection(undefined)}>Cancel correction</button>
            {memoryCorrection.scope === 'private' && memoryCorrection.revision > 0 && <button type="button" onClick={() =>
              void submit({ context_epoch: epoch, client_message_id: clientMessageId(), intent: 'question', correction: false,
                memory_correction: { scope: 'private', fact_id: memoryCorrection.id,
                  expected_revision: memoryCorrection.revision, text: null } })
            }>Withdraw preference</button>}
            <button className="operations-send" type="submit">Record correction</button>
          </div>
        </fieldset> : <fieldset disabled={sending || !!failed}>
          {!isDM && <div className="operations-mentions" role="group" aria-label="Mention agents">
            {group.members.filter((member) => member.kind === 'agent').map((member) => {
              const id = member.id as AgentID;
              return <button key={id} type="button" disabled={purpose !== 'question'} aria-pressed={mentions.includes(id)} onClick={() =>
                setMentions((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id])
              }>@{member.label}</button>;
            })}
          </div>}
          <textarea ref={composer} aria-label="Message" placeholder={purpose === 'investigate' ? 'What should the case investigate?' : `Message ${group.label.replace(/ DM$/, '')}…`}
            value={text} maxLength={16000} rows={2} onChange={(event) => setText(event.target.value)} required
            onKeyDown={(event) => {
              if (event.key !== 'Enter' || event.shiftKey || event.altKey || event.nativeEvent.isComposing) return;
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }} />
          {staleFrames && <p role="status">The inspection selection is no longer current.{' '}
            <button type="button" onClick={() => setFrameSelection(undefined)}>Clear selected frames</button></p>}
          {canAttachFrames && <InspectionFrameChoices captures={captures} selected={selectedFrames}
            setSelected={(ids) => setFrameSelection({ scope: frameScope, ids })} />}
          {isDM && purpose !== 'steer' && (linkedCase || purpose === 'investigate') && <details className="operations-tools">
            <summary>Attach private evidence note</summary>
            <textarea aria-label="Private evidence note" maxLength={800} rows={2} value={attachment}
              onChange={(event) => setAttachment(event.target.value)} />
          </details>}
          <div className="operations-controls">
            <label>
              <span className="operations-sr">Message purpose</span>
              <select value={purpose} onChange={(event) => {
                const next = event.target.value as typeof purpose;
                setPurpose(next);
                if (next !== 'question') { setMentions([]); setCorrection(false); setResolution(undefined); }
              }}>
                <option value="question">Question</option>
                {(canStartCase || selectedCase) && <option value="investigate">Investigate</option>}
                {selectedCase && <option value="steer">Steer case</option>}
              </select>
            </label>
            {purpose === 'steer' && <label>Direction for {selectedCase?.asset_id}
              <select aria-label="Case direction" required value={direction}
                onChange={(event) => setDirection(event.target.value as typeof direction)}>
                <option value="">Select a direction</option>
                <option value="clean">Consider cleaning</option>
                <option value="wait">Wait</option>
                <option value="clarify">Needs clarification</option>
              </select>
            </label>}
            {selectedCase && purpose !== 'steer' && <label><input type="checkbox" checked={!!linkedCase} onChange={(event) =>
              setLinkedCaseId(event.target.checked ? selectedCase.id : undefined)} /> Link selected case</label>}
            <details className="composer-options"><summary><SlidersHorizontal size={14} /> Options</summary><div>
              {isDM && <button className="operations-inline operations-preference" type="button" onClick={() =>
                selectMemory({ role: group.members.find((member) => member.kind === 'agent')!.id as AgentID,
                  scope: 'private', id: '', revision: 0, text: '' })
              }>Private preference</button>}
              {purpose === 'question' && <label><input type="checkbox" checked={correction}
                onChange={(event) => setCorrection(event.target.checked)} /> Keep as correction</label>}
            {resolution && <button type="button" onClick={() => setResolution(undefined)}>Clear correction resolution</button>}
            {isDM && persona === 'alice' && <button type="button" aria-expanded={!!report}
              onClick={() => setReport((active) => active ? undefined : { revision: currentFact?.revision, availability: '' })}>
              Report crew availability
            </button>}
            </div></details>
            <button className="operations-send" type="submit"
              disabled={!text.trim() || staleFrames || (purpose === 'steer' && (!direction || !selectedCase))}>
              <SendHorizontal size={14} aria-hidden="true" /> Send
            </button>
          </div>
          {report && <div className="operations-controls">
            <label>Cleaning crew availability
              <select value={report.availability} onChange={(event) =>
                setReport({ ...report, availability: event.target.value })}>
                <option value="">Select for this farm day</option>
                <option value="available">Available</option>
                <option value="unavailable">Unavailable</option>
              </select>
            </label>
            <button type="button" disabled={!report.availability} onClick={() => void submit({
              crew_report: { available: report.availability === 'available', expected_revision: report.revision },
              context_epoch: epoch, client_message_id: clientMessageId(), intent: 'question', correction: false,
            })}>{report.revision ? 'Share correction' : 'Share report'}</button>
          </div>}
        </fieldset>}
      </form>
      <p className="composer-caption">{isDM ? 'Private to your demo persona' : 'Farm Manager coordinates · @mention a specialist for a direct reply'}</p>
    </section>
      {settingsOpen && panelRole && <AgentProfilePanel key={`${panelRole}:${profileRequest}:${persona}:${selectedCase?.id ?? ''}:${assetId}`}
        role={panelRole} label={labels[panelRole] ?? panelRole} persona={persona} conversationId={group.id}
        initialTab={profileTab} selectRole={setProfileRole} agents={group.members.filter((member) => member.kind === 'agent').map((member) => ({ id: member.id as AgentID, label: member.label }))}
        caseId={selectedCase?.id} assetId={assetId} connected={connected} accessGeneration={generation} epoch={epoch} operator={operator} close={closeProfile}
        caseRevision={selectedCase?.revision} caseProgressRevision={caseProgressRevision} subscribeConversation={subscribeConversation}
        correct={selectMemory} openCase={openCase} />}
    </div>
  );
}

function Turn({ turn, labels, persona, scopeChanges, stop, resolve, openCase }: {
  turn: ChatTurn;
  labels: Record<string, string>;
  persona: string;
  scopeChanges: number;
  stop: (taskId: string) => Promise<void>;
  resolve?: () => void;
  openCase: Props['openCase'];
}) {
  const { request, accepted, reply, task, runtime_observed: observed } = turn;
  const { case_id: caseId, case_asset_id: caseAssetId } = accepted;
  const active = task?.state === 'ready' || task?.state === 'running';
  const partial = !active && task?.state !== 'done' ? observed?.partial_output : undefined;
  const tools = observed?.tools ?? [];
  return (
    <article className="operations-turn" aria-label={`Message from ${labels[request.actor_id]}`}>
      <Message message={request} label={labels[request.actor_id]} />
      {turn.steering && <p className="operations-note" role="status">
        {turn.steering.state === 'pending' ? 'Queued for next step' : turn.steering.state === 'applied' ? 'Applied' :
          turn.steering.state === 'acknowledged' ? 'Recorded' :
          turn.steering.state === 'rejected' ? 'Needs clarification' : 'Superseded'} · {turn.steering.detail}
      </p>}
      {request.attachment && <EvidenceNote key={scopeChanges} persona={persona} id={request.attachment.id} />}
      {accepted.shared_fact && <p className="operations-note">Shared with Solar Operations</p>}
      {accepted.memory_clarification && <p className="operations-note">{accepted.memory_clarification}</p>}
      {accepted.memory_correction && <details className="operations-tools">
        <summary>Correction audit</summary>
        <p>{labels[accepted.memory_correction.actor_id]} · {accepted.memory_correction.scope} · {labels[accepted.memory_correction.role_id]}</p>
        <dl>
          <div><dt>Before</dt><dd>{auditValue(accepted.memory_correction.before)}</dd></div>
          <div><dt>After</dt><dd>{auditValue(accepted.memory_correction.after)}</dd></div>
        </dl>
        {accepted.memory_correction.reason && <p>{accepted.memory_correction.reason}</p>}
      </details>}
      {resolve && <button className="operations-inline" type="button" onClick={resolve}>Resolve correction</button>}
      {caseId && caseAssetId && <p className="operations-note">
        <a href={assetHref(caseAssetId, caseId)} onClick={(event) => {
          if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          openCase(caseId, caseAssetId);
        }}>Case · {caseAssetId}</a>
        {accepted.case_task_recipient_id && <>
          {' · '}{labels[accepted.case_task_recipient_id]} case task <code>{accepted.task_id}</code>
        </>}
        {turn.case_progress && <> · {turn.case_progress.stage.replaceAll('_', ' ')} · task {turn.case_progress.task_state}</>}
      </p>}
      {active && task && <div className="operations-note operations-turn-control">
        <span>{labels[task.recipient_id]} · {task.state === 'ready' ? 'Queued' : 'Replying'}</span>
        <button type="button" className="operations-inline" onClick={() => void stop(task.id)}>Stop reply</button>
      </div>}
      {(turn.consultations ?? []).map((consultation) =>
        <Consultation key={consultation.task.id} consultation={consultation} labels={labels} persona={persona} />)}
      {reply && <Message message={partial ? { ...reply, text: partial } : reply} label={labels[reply.actor_id]}
        partial={!!partial} />}
      {!reply && partial && <div className="operations-message">
        <p className="operations-note">Partial, unvalidated reply</p><p>{partial}</p>
      </div>}
      {task?.checkpoint_invalidated_by && <p className="operations-note">A later crew report superseded this reply’s context.</p>}
      {task?.detail && (task.state === 'blocked' || task.state === 'cancelled') &&
        <p className="operations-problem">{labels[task.recipient_id]} · {task.detail}</p>}
      <ToolCalls tools={tools} persona={persona} />
      {observed && <RuntimeUsage observed={observed} descendantTools={(turn.consultations ?? []).reduce(
        (total, entry) => total + (entry.runtime_observed?.tools.length ?? 0), 0,
      )} />}
    </article>
  );
}

function auditValue(value: { revision: number; text?: string | null; status?: string } | null | undefined) {
  if (!value) return 'No previous revision.';
  const state = 'text' in value ? value.text ?? 'Withdrawn' : value.status;
  return <><span>Revision {value.revision}</span><p>{state}</p></>;
}


function Consultation({ consultation, labels, persona }: {
  consultation: NonNullable<ChatTurn['consultations']>[number];
  labels: Record<string, string>;
  persona: string;
}) {
  const { task, assignee_account: account, runtime_observed: observed } = consultation;
  const specialist = labels[task.recipient_id] ?? task.recipient_id;
  return (
    <section className="operations-consultation" data-depth={task.depth} aria-label={`${specialist} consultation`}>
      <p className="operations-note">{labels[task.requester_id] ?? task.requester_id} asked {specialist}</p>
      <div className="operations-message">
        <div><strong>{specialist}</strong>
          <span className="operations-note">{account ? 'Specialist finding' : task.state === 'running'
            ? 'Consulting' : task.state === 'cancelled' ? 'Cancelled' : 'Finding unavailable'}</span>
        </div>
        {account && <p>{account.summary}</p>}
        {!account && task.detail && <p>{task.detail}</p>}
      </div>
      <details className="operations-tools">
        <summary>Consultation details</summary>
        <code>{task.id}</code>
        <p>{task.brief}</p>
        {account && <>
          <p>Uncertainty · {account.uncertainty}</p>
          <p>Suggested next step · {account.suggested_next_step}</p>
          {!!account.claims.length && <ul>{account.claims.map((claim, index) => <li key={index}>
            {claim.statement}
            {claim.evidence_ids.map((id) => <div key={id}><code>{id}</code></div>)}
          </li>)}</ul>}
        </>}
        {observed?.partial_output && task.state !== 'running' &&
          <div><p>Unvalidated output</p><pre>{observed.partial_output}</pre></div>}
        <ToolCalls tools={observed?.tools ?? []} persona={persona} />
        {observed && <RuntimeUsage observed={observed} />}
      </details>
    </section>
  );
}

function RuntimeUsage({ observed, descendantTools = 0 }: {
  observed: NonNullable<ChatTurn['runtime_observed']>;
  descendantTools?: number;
}) {
  const { requests, tools, root_model_limit: modelLimit, root_tool_limit: toolLimit } = observed;
  const accounted = (observed.accounted_microusd ?? 0) / 1_000_000;
  const unconfirmed = (observed.unconfirmed_microusd ?? 0) / 1_000_000;
  return <details className="operations-tools">
    <summary>Runtime and usage · {requests.length}{modelLimit != null ? `/${modelLimit}` : ''}
      {' model requests · '}{tools.length + descendantTools}{toolLimit != null ? `/${toolLimit}` : ''} tool attempts</summary>
    {descendantTools > 0 && <p>Includes {descendantTools} specialist tool attempts.</p>}
    <p>AI allowance used ${accounted.toFixed(6)} at the configured ceiling.
      {unconfirmed > 0 && ` Includes $${unconfirmed.toFixed(6)} in unconfirmed reservations.`}</p>
    <p>{requests.reduce((total, request) => total + (request.usage?.total_tokens ?? 0), 0).toLocaleString()}
      {' reported tokens across '}{requests.filter((request) => request.usage).length} requests.</p>
  </details>;
}

function ToolCalls({ tools, persona }: { tools: ToolActivity[]; persona: string }) {
  if (!tools.length) return null;
  return (
    <details className="operations-tools">
      <summary>{tools.length} tool {tools.length === 1 ? 'call' : 'calls'}</summary>
      <ul>{tools.map((tool) => {
        const snapshots = tool.operation === 'get_snapshot_evidence' && Array.isArray(tool.evidence?.observations)
          ? tool.evidence.observations as ImportedObservation[] : undefined;
        const media = tool.operation === 'get_selected_frames' && Array.isArray(tool.evidence?.selection)
          ? tool.evidence.selection as ImportedSelection[] : undefined;
        const custom = tool.evidence?.source_kind === 'custom_mcp' && typeof tool.evidence.value === 'number';
        return <li key={tool.number}>
          <div>{toolLabels[tool.operation] ?? tool.operation} · {tool.status}</div>
          {tool.evidence_id && (custom ? <a href={snapshotEvidenceUrl(persona, tool.evidence_id)} target="_blank" rel="noreferrer">{tool.evidence_id}</a>
            : <code>{tool.evidence_id}</code>)}
          {tool.detail && <p>{tool.detail}</p>}
          {snapshots?.length ? <SnapshotEvidence rows={snapshots} persona={persona} />
            : media?.length ? <ImportedInspectionObservations selected={media} persona={persona} />
            : custom ? <p>{String(tool.evidence?.value)} kW · Synthetic demo · {String(tool.evidence?.asset_id)} · {String(tool.evidence?.measured_at)}</p>
            : tool.evidence && <pre>{JSON.stringify(tool.evidence, null, 2)}</pre>}
        </li>;
      })}</ul>
    </details>
  );
}

function EvidenceNote({ persona, id }: { persona: string; id: string }) {
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState<string>();
  const [error, setError] = useState(false);
  useEffect(() => {
    if (!open || note !== undefined) return;
    const controller = new AbortController();
    setError(false);
    loadPrivateEvidence(persona, id, controller.signal).then((content) => {
      if (!controller.signal.aborted) setNote(content);
    }).catch(() => {
      if (!controller.signal.aborted) setError(true);
    });
    return () => controller.abort();
  }, [persona, id, note, open]);

  return <div className="operations-tools">
    <button type="button" aria-expanded={open} onClick={() => setOpen((shown) => !shown)}>{open ? 'Hide' : 'View'} private evidence</button>
    {open && (error ? <p role="alert">Private evidence is unavailable.</p>
      : note === undefined ? <p role="status">Loading evidence…</p> : <pre>{note}</pre>)}
  </div>;
}

function Message({ message, label, partial }: { message: ChatMessage; label?: string; partial?: boolean }) {
  return <div className="operations-message" data-kind={message.actor_kind}>
    <div>
      <strong>{label ?? message.actor_id}</strong>
      <time dateTime={message.farm_time} title={`Farm ${message.farm_time} · Wall ${message.wall_time}`}>
        {message.farm_time.slice(11, 16)} farm
      </time>
    </div>
    {partial && <p className="operations-note">Partial, unvalidated reply</p>}
    <p>{message.text}</p>
  </div>;
}
