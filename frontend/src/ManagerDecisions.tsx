import { useRef, useState } from 'react';
import { requestManagerDecision, resumeManagerDecision } from './api';
import type { CaseDetail, ManagerDecision, ReplayClock } from './api';

const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const number = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });

function farmStamp(value: string) {
  return <time dateTime={value}>{value.slice(0, 10)} at {value.slice(11, 16)} farm time</time>;
}

function DecisionCard({ decision, replacedTimer }: { decision: ManagerDecision; replacedTimer?: boolean }) {
  const { estimate, next_trigger: trigger, chosen } = decision;
  const sourceTaskId = trigger.source_task_id;
  const hours = trigger.reconsider_minutes / 60;
  return (
    <article className="case-task manager-decision" aria-label="Farm Manager decision record" id={decision.id}>
      <div><strong>Farm Manager</strong><span>{chosen.label}{chosen.target_id && ` · ${chosen.target_id}`}</span></div>
      <p>{decision.rationale}</p>
      {decision.assignment_id && <p><button className="capture-link" type="button"
        onClick={() => document.getElementById(decision.assignment_id!)?.scrollIntoView()}>View Field Ops objective</button>
        {' · '}{chosen.duration_minutes} farm minutes · {usd.format(chosen.quote_usd ?? 0)} simulated</p>}
      {trigger.kind === 'verification_result' && trigger.due_at_farm ? <p>Follow-up deadline · {farmStamp(trigger.due_at_farm)}</p>
        : trigger.due_at_farm && (replacedTimer ? <p>Original timer · {farmStamp(trigger.due_at_farm)}</p> : <p>
        {trigger.kind === 'inspection_result' && 'Review material inspection findings or a blocked job. '}
        Reconsider after {hours >= 1 ? `${number.format(hours)} farm hours` : `${trigger.reconsider_minutes} farm minutes`} · {farmStamp(trigger.due_at_farm)}
      </p>)}
      {trigger.kind === 'verification_result' && <p>Next decision follows the qualifying-window verdict and Platform interpretation.</p>}
      {trigger.kind === 'operator_review' && <p>{sourceTaskId ? 'Waiting for an operator review of the failed prerequisite.' : 'Waiting for operator review.'}
        {sourceTaskId && <> <button type="button" className="capture-link"
          onClick={() => document.getElementById(sourceTaskId)?.scrollIntoView()}>View prerequisite</button></>}
      </p>}
      {!!decision.unresolved_questions.length && <ul>{decision.unresolved_questions.map((item) => <li key={item}>{item}</li>)}</ul>}
      <p>Simulated USD · {usd.format(estimate.comparison.incurred_usd)} already incurred</p>
      <details className="case-hypothesis">
        <summary>Comparison and assumptions</summary>
        <p>{estimate.comparison.version} · {estimate.comparison.horizon_hours / 24}-day common timeline</p>
        <div className="manager-options">
          {estimate.comparison.options.map((option) => {
            const plan = estimate.options.find((item) => item.id === option.id);
            return <section key={option.id} aria-label={plan?.label ?? option.id}>
              <strong>{plan?.label ?? option.id}</strong>
              <p>{plan?.target_id}{plan?.target_id && ' · '}
                {plan?.implemented === false ? 'Planning only' : plan?.kind === 'wait' ? 'Counterfactual'
                  : plan?.kind === 'restoration' ? 'Simulated service' : 'Inspection'}
                {plan?.benefit_hours ? ` · up to ${number.format(plan.benefit_hours / 24)} benefit days` : ''}
                {plan?.resource_delay_minutes ? ` · ${plan.resource_delay_minutes} min until start` : ''}
              </p>
              {plan?.unavailable_reason && <p>{plan.unavailable_reason}</p>}
              {option.missing_fields?.length ? <p>Incomplete · {option.missing_fields.join(', ')}</p> :
                <p>{number.format(option.recoverable_export_kwh ?? 0)} forecast additional exported kWh
                  {option.physical_recovery_kwh ? ` · ${number.format(option.physical_recovery_kwh)} forecast physical kWh` : ''}
                  {option.downtime_cost_usd ? ` · ${usd.format(option.downtime_cost_usd)} downtime` : ''}
                  {option.export_value_usd ? ` · ${usd.format(option.export_value_usd)} export value` : ''}
                </p>}
              {option.future_cost_usd != null && <p>Intervention {usd.format(option.future_cost_usd)}
                {option.net_usd != null && ` · net ${usd.format(option.net_usd)}`}
                {option.net_range_usd && ` · range ${option.net_range_usd.map(usd.format).join(' to ')}`}</p>}
              {plan?.kind === 'restoration' && option.net_usd != null && <p>{option.break_even_hour == null
                ? 'No break-even within this horizon' : `Break-even after ${number.format(option.break_even_hour)} farm hours`}</p>}
              {option.rain_sensitivity_usd && <p>Rain sensitivity {option.rain_sensitivity_usd.map(usd.format).join(' to ')}</p>}
            </section>;
          })}
        </div>
        {estimate.forecast && <p>Public forecast {estimate.forecast.source_id} · {estimate.forecast.quality}
          {' · issued '}{farmStamp(estimate.forecast.issued_at)}{' · valid through '}{farmStamp(estimate.forecast.valid_through)}</p>}
        <ul>{estimate.assumptions.map((assumption) => <li key={assumption}>{assumption}</li>)}</ul>
        <p>Remaining physical allowance {usd.format(estimate.remaining_simulated_case_usd)} case
          {' · '}{usd.format(estimate.remaining_simulated_workspace_usd)} workspace</p>
        <p>Original caps {usd.format(estimate.original_simulated_case_cap_usd ?? 800)} case
          {' · '}{usd.format(estimate.original_simulated_replay_cap_usd ?? 2400)} replay</p>
        <p className="manager-references">Estimate <code>{estimate.id}</code></p>
        <div className="manager-references">Evidence {decision.evidence_ids.map((id) =>
          <a key={id} href={`#${id}`} onClick={() => {
            const evidence = document.getElementById(id);
            if (evidence instanceof HTMLDetailsElement) evidence.open = true;
          }}>{id}</a>)}</div>
      </details>
    </article>
  );
}

export function ManagerDecisions({ detail, persona, clock, refresh }: {
  detail: CaseDetail; persona: string; clock?: ReplayClock; refresh: () => void;
}) {
  const [requesting, setRequesting] = useState(false);
  const [error, setError] = useState<string>();
  const commandId = useRef<string | undefined>(undefined);
  const records = [...(detail.decisions ?? [])].reverse();
  const latest = records[0];
  const pendingReview = detail.tasks.find((task) => task.manager_trigger === 'operator_review' &&
    task.state === 'waiting' && !task.manager_resume_pending);
  const managerStop = detail.holds?.find((hold) => hold.id.endsWith(':manager-stop') && !hold.released_at);
  const mayResume = managerStop?.stop_generation && detail.manager_available && persona === 'alice' &&
    clock?.run_id === detail.run_id;
  const mayRequest = !managerStop && detail.manager_available && persona === 'alice' &&
    clock?.run_id === detail.run_id && (clock.state === 'running' || clock.state === 'finished') &&
    !['resolved', 'closed_unresolved', 'triage'].includes(detail.stage) &&
    !(detail.category === 'weather' && detail.stage === 'awaiting_verification') &&
    (pendingReview || latest?.next_trigger.kind === 'operator_review' ||
      detail.tasks.some((task) => task.kind === 'diagnostic' && task.last_outcome?.status === 'validated_success')) &&
    !detail.tasks.some((task) => task.kind === 'decision' && ['ready', 'running'].includes(task.state));

  async function request(resume = false) {
    if (!clock) return;
    setRequesting(true);
    setError(undefined);
    try {
      if (resume && managerStop?.stop_generation) {
        await resumeManagerDecision(persona, detail, clock, managerStop.stop_generation);
      } else if (!resume) {
        commandId.current ??= crypto.randomUUID();
        await requestManagerDecision(persona, detail, clock, commandId.current);
        commandId.current = undefined;
      }
      refresh();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'The decision request failed.');
    } finally {
      setRequesting(false);
    }
  }

  return <>
    {latest && <DecisionCard decision={latest} replacedTimer={pendingReview?.parent_id === latest.task_id} />}
    {records.length > 1 && <details className="case-hypothesis"><summary>Earlier Manager decisions</summary>
      {records.slice(1).map((decision) => <DecisionCard key={decision.id} decision={decision} />)}
    </details>}
    {mayRequest && <button className="case-command" type="button" disabled={requesting} onClick={() => void request()}>
      {requesting ? 'Requesting…' : 'Request Manager decision'}
    </button>}
    {mayResume && <button className="case-command" type="button" disabled={requesting} onClick={() => void request(true)}>
      {requesting ? 'Resuming…' : 'Resume Manager decision'}
    </button>}
    {error && <p role="alert" className="case-problem">{error}</p>}
  </>;
}
