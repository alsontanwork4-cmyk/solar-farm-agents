import { useState } from 'react';
import { caseVersion, changeCaseControl } from './api';
import type { CaseDetail, OperatorChoice, ReplayClock } from './api';

const people: Record<string, string> = { alice: 'Operator Alice', bob: 'Engineer Bob' };

export function CaseControls({ detail, persona, clock, refresh }: {
  detail: CaseDetail; persona: string; clock: ReplayClock; refresh: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [cap, setCap] = useState('');
  const [option, setOption] = useState<OperatorChoice['choice'] | ''>('');
  const canControl = detail.stage !== 'resolved' && detail.stage !== 'closed_unresolved';
  const activeHolds = detail.holds?.filter((hold) => !hold.released_at) ?? [];
  const stopped = activeHolds.some((hold) => hold.kind === 'user_stop');
  const remainingHolds = activeHolds.filter((hold) => hold.kind !== 'user_stop');
  const pending = detail.operator_requests?.find((request) => request.state === 'pending');
  const actor = people[persona] ?? persona;

  async function submit(action: 'stop' | 'resume' | 'decision' | 'cap') {
    if ((action === 'decision' && (!option || !pending)) || busy) return;
    const command = { ...caseVersion(detail, clock), command_id: crypto.randomUUID() };
    setBusy(true);
    setProblem('');
    try {
      await changeCaseControl(persona, detail.id, command,
        action === 'cap' ? { cap: { ...command, ceiling: 'physical_usd', amount: Number(cap) } }
          : action === 'decision' && option && pending ? { decision: {
              ...command, request_id: pending.id, request_revision: pending.revision, choice: option,
            } }
          : action === 'stop' ? 'stop' : 'resume');
      if (action === 'cap') setCap('');
      if (action === 'decision') setOption('');
    } catch (error) {
      setProblem(error instanceof Error ? error.message : 'Could not confirm this case control.');
    } finally {
      refresh();
      setBusy(false);
    }
  }

  return <section className="case-hypothesis" aria-label="Case controls">
    {canControl && <div className="operations-controls">
      <span>{actor}</span>
      {stopped ? <strong>Case stopped</strong> :
        <button className="case-stop" type="button" disabled={busy} onClick={() => void submit('stop')}>Stop case</button>}
      {stopped && persona === 'alice' && <button type="button" disabled={busy || !!remainingHolds.length}
        onClick={() => void submit('resume')}>Resume case</button>}
    </div>}
    {problem && <p className="case-problem" role="alert">{problem}</p>}
    {!!detail.assignment_revision && <p>Assignment revision {detail.assignment_revision}</p>}
    {detail.operator_direction && <p>Operator Alice directed the case to {
      detail.operator_direction === 'clean' ? 'consider cleaning' : 'wait'
    }.</p>}
    {pending && <div>
      <h4>Waiting for Operator Alice</h4>
      <p>{pending.reason}</p>
      <ul>{pending.instruction_ids.map((id) => {
        const instruction = detail.instructions?.find((item) => item.id === id);
        return instruction && <li key={id}>{people[instruction.actor_id] ?? instruction.actor_id} requested {
          instruction.direction === 'clean' ? 'cleaning' : 'a wait'
        } at {instruction.asset_id} · {instruction.state}</li>;
      })}</ul>
      <ul>{pending.options.map((entry) => <li key={entry.id}>{entry.label}. {entry.consequence}</li>)}</ul>
      {persona === 'alice' && <div className="operations-controls">
        <label>Operator decision
          <select value={option} onChange={(event) => setOption(event.target.value as typeof option)}>
            <option value="">Choose a decision</option>
            {pending.options.map((entry) => <option key={entry.id} value={entry.id}>{entry.label}</option>)}
          </select>
        </label>
        <button type="button" disabled={busy || !option} onClick={() => void submit('decision')}>Confirm decision</button>
      </div>}
    </div>}
    {detail.operator_requests?.filter((item) => item.state !== 'pending').map((item) =>
      <p key={item.id}>Operator Alice {item.state} a conflict request · {
        item.options.find((entry) => entry.id === item.choice)?.label
      } · assignment revision {item.assignment_revision}</p>)}
    {canControl && persona === 'alice' && <details>
      <summary>Case spending ceiling · ${detail.physical_cap_usd}</summary>
      <div className="operations-controls">
        <label>New case physical cap (USD)
          <input type="number" step="1" min={(detail.physical_cap_usd ?? 800) + 1}
            value={cap} onChange={(event) => setCap(event.target.value)} />
        </label>
        <button type="button" onClick={() => void submit('cap')} disabled={busy || !Number.isSafeInteger(Number(cap))
          || Number(cap) <= (detail.physical_cap_usd ?? 800)}>Raise case cap</button>
      </div>
    </details>}
  </section>;
}
