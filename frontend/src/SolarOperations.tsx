import { ArrowDown, ArrowUp, MessageSquare, SendHorizontal } from 'lucide-react';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { loadConversation, sendMessage, stopReply } from './api';
import type { AgentID, CaseSummary, ChatCommand, ChatMessage, ChatTurn, OperationsGroup } from './api';
import { assetHref } from './FarmMap';
import './operations.css';

const toolLabels: Record<string, string> = {
  get_farm_context: 'Read farm context',
  get_case_evidence: 'Read case evidence',
  get_field_method: 'Read field method',
  search_history: 'Search conversation history',
};

type Props = {
  group: OperationsGroup;
  persona: string;
  epoch: number;
  activity: number;
  reconnects: number;
  selectedCase?: CaseSummary;
  assetId: string;
  canStartCase: boolean;
  openCase: (id: string, assetId: string) => void;
};

function clientMessageId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, '0')).join('');
}

export function SolarOperations({ group, persona, epoch, activity, reconnects, selectedCase, assetId, canStartCase, openCase }: Props) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [before, setBefore] = useState<string | null>();
  const [reload, setReload] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState('');
  const [text, setText] = useState('');
  const [mentions, setMentions] = useState<AgentID[]>([]);
  const [purpose, setPurpose] = useState<NonNullable<ChatCommand['intent']>>('question');
  const [linkedCaseId, setLinkedCaseId] = useState<string>();
  const [correction, setCorrection] = useState(false);
  const [resolution, setResolution] = useState<string>();
  const [failed, setFailed] = useState<ChatCommand>();
  const [sending, setSending] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [follow, setFollow] = useState(true);
  const [announcement, setAnnouncement] = useState('');
  const scroll = useRef<HTMLDivElement>(null);
  const composer = useRef<HTMLTextAreaElement>(null);
  const olderHeight = useRef<number | undefined>(undefined);
  const knownTasks = useRef(new Map<string, string>());
  const linkedCase = selectedCase?.id === linkedCaseId ? selectedCase : undefined;
  const labels = Object.fromEntries(group.members.map(({ id, label }) => [id, label]));

  function merge(items: ChatTurn[]) {
    setTurns((current) => {
      const byId = new Map(current.map((turn) => [turn.request.id, turn]));
      for (const item of items) {
        const previous = byId.get(item.request.id);
        if (!previous || item.revision >= previous.revision) byId.set(item.request.id, item);
      }
      return [...byId.values()].sort((a, b) => a.request.wall_time.localeCompare(b.request.wall_time));
    });
  }

  useEffect(() => {
    const controller = new AbortController();
    loadConversation(persona, group.id, controller.signal).then((page) => {
      if (controller.signal.aborted || page.context_epoch !== epoch) return;
      merge(page.turns);
      setBefore((current) => current === undefined ? page.next_before_message_id ?? null : current);
      setLoaded(true);
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setProblem(error.message);
    });
    return () => controller.abort();
  }, [persona, group.id, epoch, activity, reconnects, reload]);

  useLayoutEffect(() => {
    const list = scroll.current;
    if (!list) return;
    if (olderHeight.current !== undefined) {
      list.scrollTop = list.scrollHeight - olderHeight.current;
      olderHeight.current = undefined;
    } else if (follow) {
      list.scrollTop = list.scrollHeight;
    }
  }, [turns, follow]);

  useEffect(() => {
    for (const turn of turns) {
      if (!turn.task) continue;
      const previous = knownTasks.current.get(turn.task.id);
      knownTasks.current.set(turn.task.id, turn.task.state);
      if (previous && previous !== 'done' && turn.task.state === 'done') {
        setAnnouncement(`${labels[turn.task.recipient_id]} replied to ${turn.request.text.slice(0, 80)}`);
      }
    }
  }, [turns, group]);

  async function loadOlder() {
    if (!before) return;
    setLoadingOlder(true);
    try {
      const page = await loadConversation(persona, group.id, undefined, before);
      if (page.context_epoch !== epoch) return;
      setBefore(page.next_before_message_id ?? null);
      if (scroll.current) olderHeight.current = scroll.current.scrollHeight - scroll.current.scrollTop;
      merge(page.turns);
    } catch {
      setProblem('Could not load earlier messages.');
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
        setTurns((current) => current.map((turn) => command.resolves?.includes(turn.request.id)
          ? { ...turn, unresolved_correction: false } : turn));
      }
      setText('');
      setMentions([]);
      setPurpose('question');
      setCorrection(false);
      setResolution(undefined);
      setFailed(undefined);
      setFollow(true);
      setReload((count) => count + 1);
    } catch (error) {
      setFailed(command);
      setProblem(error instanceof Error ? error.message : 'Could not confirm this message.');
    } finally {
      setSending(false);
      composer.current?.focus();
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

  return (
    <section className="operations card" id="solar-operations" aria-labelledby="operations-title">
      <header className="operations-header">
        <h2 id="operations-title"><MessageSquare size={17} aria-hidden="true" />{group.label}</h2>
        <details className="operations-members" open>
          <summary>Members</summary>
          <ul aria-label="Solar Operations members">
            {group.members.map((member) => <li key={member.id}>{member.label}</li>)}
          </ul>
        </details>
      </header>
      <div className="operations-thread" ref={scroll} aria-label="Conversation messages" tabIndex={0}
        onScroll={({ currentTarget: list }) => setFollow(list.scrollHeight - list.clientHeight - list.scrollTop < 24)}>
        {before && <button className="operations-load" type="button" disabled={loadingOlder} onClick={loadOlder}>
          <ArrowUp size={14} aria-hidden="true" /> Earlier messages
        </button>}
        {loaded && !turns.length && <p className="operations-empty">Ask about the farm or mention an agent for a direct reply.</p>}
        {turns.map((turn) => (
          <Turn key={turn.request.id} turn={turn} labels={labels} stop={stop} openCase={openCase}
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
      <span className="operations-sr" role="status">{announcement}</span>
      <form className="operations-composer" onSubmit={(event) => {
        event.preventDefault();
        if (sending || failed || !text.trim()) return;
        void submit({
          text, mentions, intent: purpose, correction,
          case_id: linkedCase?.id, asset_id: linkedCase?.asset_id ?? assetId,
          resolves: resolution ? [resolution] : [], context_epoch: epoch, client_message_id: clientMessageId(),
        });
      }}>
        {problem && <p role="alert" className="operations-problem">{problem}</p>}
        {failed && <div className="operations-controls">
          <button type="button" disabled={sending} onClick={() => void submit(failed)}>Retry same message</button>
          <button type="button" disabled={sending} onClick={() => { setFailed(undefined); setProblem(''); }}>Edit draft</button>
        </div>}
        <fieldset disabled={sending || !!failed}>
          <div className="operations-mentions" role="group" aria-label="Mention agents">
            {group.members.filter((member) => member.kind === 'agent').map((member) => {
              const id = member.id as AgentID;
              return <button key={id} type="button" aria-pressed={mentions.includes(id)} onClick={() =>
                setMentions((current) => current.includes(id) ? current.filter((item) => item !== id) : [...current, id])
              }>@{member.label}</button>;
            })}
          </div>
          <textarea ref={composer} aria-label="Message" placeholder={purpose === 'investigate' ? 'What should the case investigate?' : 'Message Solar Operations…'}
            value={text} maxLength={16000} rows={3} onChange={(event) => setText(event.target.value)} required />
          <div className="operations-controls">
            <label>
              <span className="operations-sr">Message purpose</span>
              <select value={purpose} onChange={(event) => {
                const next = event.target.value as NonNullable<ChatCommand['intent']>;
                setPurpose(next);
                if (next === 'investigate') { setCorrection(false); setResolution(undefined); }
              }}>
                <option value="question">Question</option>
                {(canStartCase || selectedCase) && <option value="investigate">Investigate</option>}
              </select>
            </label>
            {selectedCase && <label><input type="checkbox" checked={!!linkedCase} onChange={(event) =>
              setLinkedCaseId(event.target.checked ? selectedCase.id : undefined)} /> Link selected case</label>}
            {purpose === 'question' && <label><input type="checkbox" checked={correction}
              onChange={(event) => setCorrection(event.target.checked)} /> Keep as correction</label>}
            {resolution && <button type="button" onClick={() => setResolution(undefined)}>Clear correction resolution</button>}
            <button className="operations-send" type="submit" disabled={!text.trim()}>
              <SendHorizontal size={14} aria-hidden="true" /> Send
            </button>
          </div>
        </fieldset>
      </form>
    </section>
  );
}

function Turn({ turn, labels, stop, resolve, openCase }: {
  turn: ChatTurn;
  labels: Record<string, string>;
  stop: (taskId: string) => Promise<void>;
  resolve?: () => void;
  openCase: Props['openCase'];
}) {
  const { request, accepted, reply, task, runtime_observed: observed } = turn;
  const { case_id: caseId, case_asset_id: caseAssetId } = accepted;
  const active = task?.state === 'ready' || task?.state === 'running';
  const tools = observed?.tools ?? [];
  return (
    <article className="operations-turn" aria-label={`Message from ${labels[request.actor_id]}`}>
      <Message message={request} label={labels[request.actor_id]} />
      {resolve && <button className="operations-inline" type="button" onClick={resolve}>Resolve correction</button>}
      {caseId && caseAssetId && <p className="operations-note">
        <a href={assetHref(caseAssetId, caseId)} onClick={(event) => {
          if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          openCase(caseId, caseAssetId);
        }}>Case · {caseAssetId}</a>
        {accepted.case_task_recipient_id && <> · Attached to {labels[accepted.case_task_recipient_id]}’s case task</>}
      </p>}
      {accepted.consultation && <p className="operations-note">Specialist consultation is unavailable.</p>}
      {active && task && <div className="operations-note operations-turn-control">
        <span>{labels[task.recipient_id]} · {task.state === 'ready' ? 'Queued' : 'Replying'}</span>
        <button type="button" className="operations-inline" onClick={() => void stop(task.id)}>Stop reply</button>
      </div>}
      {reply && <Message message={reply} label={labels[reply.actor_id]} />}
      {task?.detail && (task.state === 'blocked' || task.state === 'cancelled') &&
        <p className="operations-problem">{labels[task.recipient_id]} · {task.detail}</p>}
      {!!tools.length && <details className="operations-tools">
        <summary>{tools.length} tool {tools.length === 1 ? 'call' : 'calls'}</summary>
        <ul>{tools.map((tool) => <li key={tool.number}>
          <div>{toolLabels[tool.operation] ?? tool.operation} · {tool.status}</div>
          {tool.evidence_id && <code>{tool.evidence_id}</code>}
          {tool.detail && <p>{tool.detail}</p>}
          {tool.evidence && <pre>{JSON.stringify(tool.evidence, null, 2)}</pre>}
        </li>)}</ul>
      </details>}
    </article>
  );
}

function Message({ message, label }: { message: ChatMessage; label?: string }) {
  return <div className="operations-message" data-kind={message.actor_kind}>
    <div>
      <strong>{label ?? message.actor_id}</strong>
      <time dateTime={message.farm_time} title={`Farm ${message.farm_time} · Wall ${message.wall_time}`}>
        {message.farm_time.slice(11, 16)} farm
      </time>
    </div>
    <p>{message.text}</p>
  </div>;
}
