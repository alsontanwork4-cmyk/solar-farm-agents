import { ArrowDown, ArrowUp, ArrowUpRight, SendHorizontal, Settings2, SlidersHorizontal } from 'lucide-react';
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AgentProfilePanel } from './AgentProfilePanel';
import { AgentAvatar } from './AgentAvatar';
import type { SettingsTab } from './AgentSettingsEditor';
import type { CorrectionSelection } from './AgentProfilePanel';
import { loadConversation, sendMessage, stopReply } from './api';
import type { AgentID, ChatCommand, ChatMessage, ChatTurn, OperationsGroup } from './api';
import type { ImportedSelection } from './connectorApi';
import { ImportedInspectionObservations, InspectionFrameChoices, useInspectionImports } from './ImportedInspection';
import type { SubscribeConversation } from './useWorkspaceEvents';
import './operations.css';

const MAX_MESSAGE_IDS = 30;

const toolLabels: Record<string, string> = {
  consult_peer: 'Consult specialist',
  get_plant_status: 'Read plant status',
  query_supabase: 'Query Supabase',
  get_selected_frames: 'Read selected inspection frames',
  search_history: 'Search platform history',
  search_chat_history: 'Search conversation history',
};

type Props = {
  group: OperationsGroup;
  persona: string;
  epoch: number;
  roles?: Array<{ id: string; label: string }>;
  subscribeConversation: SubscribeConversation;
  reconnects: number;
  scopeChanges: number;
  connected: boolean;
  epochConfirmed: boolean;
  /** The platform device the operator selected on the farm map, or the plant. */
  assetId?: string;
  canSelectInspection: boolean;
  operator: boolean;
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
  group, persona, epoch, roles, subscribeConversation, reconnects,
  scopeChanges, connected, epochConfirmed, assetId, canSelectInspection, operator,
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
  const [mentions, setMentions] = useState<AgentID[]>([]);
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
  const labels = Object.fromEntries([...(roles ?? []), ...group.members].map(({ id, label }) => [id, label]));
  const isDM = group.audience !== 'workspace';
  const fieldOpsDM = isDM && group.members.some((member) => member.id === 'field_ops_manager' && member.kind === 'agent');
  const canAttachFrames = canSelectInspection && fieldOpsDM && !correction && !resolution;
  const frameScope = `${assetId}:${generation}:${epoch}`;
  const [frameSelection, setFrameSelection] = useState<{ scope: string; ids: string[] }>();
  const captures = useInspectionImports(persona, canAttachFrames ? assetId : undefined, generation);
  const selectedFrames = canAttachFrames && frameSelection?.scope === frameScope
    ? frameSelection.ids.filter((id) => captures.some((capture) => capture.frames.some((frame) => frame.id === id))) : [];
  const staleFrames = !!frameSelection?.ids.length && selectedFrames.length !== frameSelection.ids.length;
  const agentId = group.members.find((member) => member.kind === 'agent')?.id;
  const agentDescription = !isDM ? 'One conversation. Three specialists.' : agentId === 'platform_engineer'
    ? 'Production analysis & recovery verification' : agentId === 'field_ops_manager'
      ? 'Inspection evidence & field operations' : 'Your farm coordinator';
  const suggestions = !isDM ? ['Where are we losing output?', 'What should we investigate next?', 'Explain how the team works']
    : agentId === 'platform_engineer' ? ['Compare output with expected production', 'What evidence would confirm recovery?']
      : agentId === 'field_ops_manager' ? ['What can a drone inspection tell us?', 'Which cleaning method fits this farm?']
        : ['Summarize the current farm situation', 'Help me prioritize the open incidents'];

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
      setBefore((current) => current === undefined ? page.next_before_message_id ?? null : current);
      setLoaded(true);
    }).catch((error: Error) => {
      if (!controller.signal.aborted && generation === accessGeneration.current) setProblem(error.message);
    });
    return () => controller.abort();
  }, [persona, group.id, epoch, generation, reload, mergeTranscriptPage]);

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
      if (command.memory_correction) {
        setMemoryCorrection(undefined);
        setAnnouncement('Memory correction recorded.');
      } else {
        setText('');
        setFrameSelection(undefined);
        setMentions([]);
        setCorrection(false);
        setResolution(undefined);
      }
      setFailed(undefined);
      setFollow(true);
      setReload((count) => count + 1);
    } catch (error) {
      setFailed(command);
      setProblem(error instanceof Error ? error.message : 'Could not confirm this message.');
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
      <div className="operations-thread" ref={scroll} aria-label="Conversation messages" tabIndex={0}
        onScroll={({ currentTarget: list }) => setFollow(list.scrollHeight - list.clientHeight - list.scrollTop < 24)}>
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
            stop={stop}
            resolve={turn.unresolved_correction && turn.request.actor_id === persona ? () => {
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
        void submit({
          text, mentions, intent: 'question', correction, asset_id: assetId,
          inspection_frame_ids: selectedFrames.length ? selectedFrames : undefined,
          resolves: resolution ? [resolution] : [], context_epoch: epoch, client_message_id: clientMessageId(),
        });
      }}>
        {problem && <p role="alert" className="operations-problem">{problem}</p>}
        {failed && <div className="operations-controls">
          <button type="button" disabled={sending} onClick={() => void submit(failed)}>Retry same message</button>
          <button type="button" disabled={sending} onClick={() => {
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
              return <button key={id} type="button" aria-pressed={mentions.includes(id)} onClick={() =>
                setMentions((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id])
              }>@{member.label}</button>;
            })}
          </div>}
          <textarea ref={composer} aria-label="Message" placeholder={`Message ${group.label.replace(/ DM$/, '')}…`}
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
          <div className="operations-controls">
            <details className="composer-options"><summary><SlidersHorizontal size={14} /> Options</summary><div>
              {isDM && <button className="operations-inline operations-preference" type="button" onClick={() =>
                selectMemory({ role: group.members.find((member) => member.kind === 'agent')!.id as AgentID,
                  scope: 'private', id: '', revision: 0, text: '' })
              }>Private preference</button>}
              {<label><input type="checkbox" checked={correction}
                onChange={(event) => setCorrection(event.target.checked)} /> Keep as correction</label>}
            {resolution && <button type="button" onClick={() => setResolution(undefined)}>Clear correction resolution</button>}
            </div></details>
            <button className="operations-send" type="submit"
              disabled={!text.trim() || staleFrames}>
              <SendHorizontal size={14} aria-hidden="true" /> Send
            </button>
          </div>
        </fieldset>}
      </form>
      <p className="composer-caption">{isDM ? 'Private to your demo persona' : 'Farm Manager coordinates · @mention a specialist for a direct reply'}</p>
    </section>
      {settingsOpen && panelRole && <AgentProfilePanel key={`${panelRole}:${profileRequest}:${persona}:${assetId}`}
        role={panelRole} label={labels[panelRole] ?? panelRole} persona={persona} conversationId={group.id}
        initialTab={profileTab} selectRole={setProfileRole} agents={group.members.filter((member) => member.kind === 'agent').map((member) => ({ id: member.id as AgentID, label: member.label }))}
        assetId={assetId} connected={connected} accessGeneration={generation} epoch={epoch} operator={operator} close={closeProfile}
        subscribeConversation={subscribeConversation} correct={selectMemory} />}
    </div>
  );
}

function Turn({ turn, labels, persona, stop, resolve }: {
  turn: ChatTurn;
  labels: Record<string, string>;
  persona: string;
  stop: (taskId: string) => Promise<void>;
  resolve?: () => void;
}) {
  const { request, accepted, reply, task, runtime_observed: observed } = turn;
  const active = task?.state === 'ready' || task?.state === 'running';
  const partial = !active && task?.state !== 'done' ? observed?.partial_output : undefined;
  const tools = observed?.tools ?? [];
  return (
    <article className="operations-turn" aria-label={`Message from ${labels[request.actor_id]}`}>
      <Message message={request} label={labels[request.actor_id]} />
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
        const media = tool.operation === 'get_selected_frames' && Array.isArray(tool.evidence?.selection)
          ? tool.evidence.selection as ImportedSelection[] : undefined;
        return <li key={tool.number}>
          <div>{toolLabels[tool.operation] ?? tool.operation} · {tool.status}</div>
          {tool.evidence_id && <code>{tool.evidence_id}</code>}
          {tool.detail && <p>{tool.detail}</p>}
          {media?.length ? <ImportedInspectionObservations selected={media} persona={persona} />
            : tool.evidence && <pre>{JSON.stringify(tool.evidence, null, 2)}</pre>}
        </li>;
      })}</ul>
    </details>
  );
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
