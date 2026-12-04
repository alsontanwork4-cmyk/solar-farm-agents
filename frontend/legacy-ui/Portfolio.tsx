import { useEffect, useState } from 'react';
import {
  loadPortfolio, reorderPortfolioResource, requestPortfolioRecord,
} from './api';
import type { PortfolioCommand, PortfolioView, RankedOption, ReplayClock, ScheduleCommand } from './api';
import { caseStages } from './caseLabels';
import { assetHref } from './FarmMap';

const number = new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 });
const usd = (value: number) => `USD ${number.format(value)}`;
const energy = (value: number | null | undefined, boundary?: string | null) =>
  value == null ? 'Unavailable' : `${number.format(value)} kWh${boundary ? ` ${boundary}` : ''}`;
const farm = (time: string) => time.slice(0, 16).replace('T', ' ') + ' farm time';
const wall = (time: string) => new Date(time).toISOString().slice(0, 19).replace('T', ' ') + ' UTC wall time';

export function usePortfolio(persona: string, runId: string | undefined, eventId: number, reconnects: number) {
  const key = `${persona}:${runId}`;
  const [result, setResult] = useState<{ key: string; data?: PortfolioView; error?: string }>();
  const [refreshes, refresh] = useState(0);
  useEffect(() => {
    if (!runId) return;
    const controller = new AbortController();
    loadPortfolio(persona, controller.signal).then((data) => {
      if (!controller.signal.aborted && data.run_id === runId) setResult({ key, data });
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setResult({ key, error: error.message });
    });
    return () => controller.abort();
  }, [key, persona, runId, eventId, reconnects, refreshes]);
  return { data: result?.key === key ? result.data : undefined,
    error: result?.key === key ? result.error : undefined, refresh: () => refresh((count) => count + 1) };
}

type Props = {
  data?: PortfolioView;
  error?: string;
  refresh: () => void;
  persona: string;
  clock: ReplayClock;
  connected: boolean;
};

function Option({ option }: { option: RankedOption }) {
  const value = option.economics;
  const estimate = value?.net_usd == null ? 'Estimate incomplete' : `${usd(value.net_usd)} net`;
  return <li>
    <a href={assetHref(option.asset_id, option.case_id)}>{option.asset_id}</a>
    {' · '}{option.label} · {estimate}
    {value?.net_range_usd && <span> · {usd(value.net_range_usd[0])} to {usd(value.net_range_usd[1])}</span>}
    {option.delay_minutes != null && <span> · starts in {option.delay_minutes} farm min</span>}
    {option.blocked_reason && <p>{option.blocked_reason}</p>}
    {(value?.recoverable_export_kwh != null || option.benefit_hours != null || !!option.assumptions.length) && <details>
      <summary>Estimate basis</summary>
      <div>Projected incremental export {energy(value?.recoverable_export_kwh)}</div>
      <div>Projected physical recovery {energy(value?.physical_recovery_kwh)}</div>
      {option.benefit_hours != null && <div>Benefit period {option.benefit_hours} hours</div>}
      {option.comparison_horizon_hours != null && <div>Comparison window {option.comparison_horizon_hours} hours</div>}
      {value?.break_even_hour != null && <div>Break-even at farm hour {number.format(value.break_even_hour)}</div>}
      {option.comparison_version && <div>{option.comparison_version}</div>}
      {option.estimate_issued_at_farm && <div>Evidence as of {farm(option.estimate_issued_at_farm)}</div>}
      {option.estimate_id && <div><code>{option.estimate_id}</code></div>}
      {option.assumptions.map((item) => <p key={item}>{item}</p>)}
    </details>}
  </li>;
}

export function Portfolio({ data, error, refresh, persona, clock, connected, mode }: Props & { mode: 'queue' | 'group' }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState('');
  const [retry, setRetry] = useState<
    { action: 'reports' | 'priorities'; body: PortfolioCommand } | { action: 'schedule'; body: ScheduleCommand }
  >();
  const enabled = connected && !!data && !busy;
  const priority = data?.priority_stale ? undefined : data?.priority;
  const request = (id: string) => ({ command_id: id, run_id: clock.run_id, replay_version: clock.version });

  async function submit(command: NonNullable<typeof retry>) {
    setBusy(true);
    setProblem('');
    try {
      if (command.action === 'schedule') await reorderPortfolioResource(persona, command.body);
      else await requestPortfolioRecord(persona, command.action, command.body);
      setRetry(undefined);
      refresh();
    } catch (reason) {
      setProblem(reason instanceof Error ? reason.message : 'Could not confirm the request.');
      setRetry(command);
      refresh();
    } finally {
      setBusy(false);
    }
  }

  return <div className="portfolio-panel">
    {mode === 'group' && <div className="portfolio-actions">
      <button type="button" className="case-command" disabled={!enabled || !!retry}
        onClick={() => void submit({ action: 'reports', body: request(crypto.randomUUID()) })}>Generate farm report</button>
      <button type="button" className="case-command" disabled={!enabled || !!retry}
        onClick={() => void submit({ action: 'priorities', body: request(crypto.randomUUID()) })}>Ask Manager about priorities</button>
    </div>}
    {(problem || error) && <p role="alert" className="case-problem">{problem || error}</p>}
    {retry && <div className="portfolio-actions">
      <button type="button" className="case-command" disabled={!enabled} onClick={() => void submit(retry)}>Retry request</button>
      <button type="button" className="case-command" onClick={() => { setRetry(undefined); setProblem(''); }}>Dismiss</button>
    </div>}
    <details className="portfolio-details">
      <summary>{mode === 'queue' ? 'Priorities and resources' : 'Portfolio updates'}
        {priority && ` · ${priority.case_count} open`}
      </summary>
      {priority && <>
        <p>Next review <time dateTime={priority.next_review_at_farm}>{farm(priority.next_review_at_farm)}</time></p>
        <p>Recorded {farm(priority.farm_time)} · {wall(priority.wall_time)}</p>
        <p>{usd(priority.remaining_replay_usd)} remaining of {usd(priority.original_replay_cap_usd)} simulated replay allowance</p>
        {priority.ranked_reservations.length > 0 && <><h3>Unstarted reservation ranking</h3>
          <ol>{priority.ranked_reservations.map((item) => <Option key={item.option_id} option={item} />)}</ol></>}
        {priority.ranked_options.length > 0 && <><h3>Feasible options by estimated net benefit</h3>
          <ol>{priority.ranked_options.map((item) => <Option key={`${item.case_id}:${item.option_id}`} option={item} />)}</ol></>}
        {priority.other_options.length > 0 && <details><summary>Unavailable and incomplete options</summary>
          <ul>{priority.other_options.map((item) => <Option key={`${item.case_id}:${item.option_id}`} option={item} />)}</ul>
        </details>}
        {priority.cases.map((item) => <p key={item.case_id}>
          <a href={assetHref(item.asset_id, item.case_id)}>{item.asset_id}</a>
          {' · '}{caseStages[item.stage]} · {usd(item.incurred_usd)} incurred · {usd(item.reserved_usd)} reserved ·{' '}
          {usd(item.remaining_usd)} of {usd(item.cap_usd)} remaining
          {item.next_trigger && <span> · {item.next_trigger.replaceAll('_', ' ')}
            {item.next_trigger_at_farm && ` at ${farm(item.next_trigger_at_farm)}`}</span>}
        </p>)}
        <ul>{priority.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
      </>}
      {!priority && <p>{data?.priority_stale ? 'Priority needs a refresh before it is current.' : 'No committed priority review.'}</p>}
      {mode === 'queue' && data?.calendar?.map((resource) => <section key={resource.resource}>
        <h3>{resource.resource === 'crew' ? 'Crew' : 'Drone'} calendar</h3>
        <p>Next slot {farm(resource.next_available_at_farm)}</p>
        <ol>{resource.reservations.map((slot) => <li key={slot.job_id}>
          <a href={assetHref(slot.asset_id, slot.case_id)}>{slot.asset_id}</a>
          {' · '}{slot.action.replaceAll('_', ' ')} · {slot.status}
          <p>{farm(slot.starts_at_farm)} to {farm(slot.due_at_farm)} · {usd(slot.reserved_usd)} reserved</p>
          {slot.status === 'scheduled' && slot !== resource.reservations.find((item) => item.status === 'scheduled') &&
            <button type="button" className="case-command" disabled={!enabled || !!retry || clock.state !== 'running'}
              onClick={() => void submit({ action: 'schedule', body: {
                ...request(crypto.randomUUID()), resource: resource.resource,
                expected_revision: resource.revision, first_job_id: slot.job_id,
              } })}>Move to first unstarted slot</button>}
        </li>)}</ol>
      </section>)}
      {!!data?.recent_cases.length && mode === 'queue' && <><h3>Recent case history</h3>
        <ul>{data.recent_cases.map((item) => <li key={item.id}>
          <a href={assetHref(item.asset_id, item.id)}>{item.asset_id}</a> · {caseStages[item.stage]}
        </li>)}</ul></>}
      {data?.schedule_changes.map((record) => <article key={record.id}>
        <h3>{record.resource === 'crew' ? 'Crew' : 'Drone'} schedule updated</h3>
        <p>{record.actor_id === 'alice' ? 'Operator Alice' : record.actor_id} · {farm(record.farm_time)} · {wall(record.wall_time)}</p>
        <ul>{record.changes.map((item) => <li key={item.job_id}>
          <code>{item.job_id}</code> · {farm(item.old_start_farm)} → {farm(item.start_farm)}
          {item.after_economics?.net_usd != null &&
            ` · revised estimate ${usd(item.after_economics.net_usd)} net`}
        </li>)}</ul>
      </article>)}
    </details>
    {mode === 'group' && !!data?.reports.length && <div className="portfolio-reports">
      {data.reports.map((report) => <details key={report.id}>
        <summary>{report.kind === 'daily' ? 'Daily farm report' : 'On-demand farm report'}
          {' · '}<span>{usd(report.charged_work_usd)} simulated field charges</span>
        </summary>
        <p>{farm(report.from_farm)} to {farm(report.through_farm)}</p>
        <p>Report calculator · {wall(report.wall_time)}</p>
        <p>{report.unresolved_count} unresolved of {report.case_count} cases · {report.charged_job_count} charged jobs</p>
        <ul>{report.case_outcomes.map((item) => <li key={item.case_id}>
          <a href={assetHref(item.asset_id, item.case_id)}>{item.asset_id}</a> · {caseStages[item.stage]}
          <dl>
            <dt>Estimated lost energy</dt><dd>{energy(item.lost_energy_kwh, item.loss_boundary)}
              {item.loss_window_minutes != null && ` · ${item.lost_minutes} of ${item.loss_window_minutes} committed minutes qualified`}</dd>
            <dt>Estimated recovered energy</dt><dd>{energy(item.recovered_energy_kwh, item.recovery_boundary)}{item.recovery_asset_id && ` · ${item.recovery_asset_id}`}</dd>
            <dt>Verified deficit restoration</dt><dd>{item.restored_fraction == null ? 'Unavailable' : `${number.format(item.restored_fraction * 100)}%`}</dd>
            <dt>Same-minute simulated export change</dt><dd>{item.measured_incremental_export_kw == null
              ? 'Unavailable' : `${number.format(item.measured_incremental_export_kw)} kW · ${item.export_comparison_asset_id}`}</dd>
          </dl>
          {item.evidence?.map((fact) => <p key={fact.id}>{fact.author_id} · {fact.source_id}{fact.evidence_kind === 'operator_report' ? ' · operator report' : ''} · <code>{fact.id}</code></p>)}
        </li>)}</ul>
        {report.work_evidence.map((fact) => <p key={fact.id}>
          {usd(fact.charged_usd)} · {fact.outcome} · {fact.asset_id} · {fact.author_id} · <code>{fact.id}</code>
        </p>)}
        <ul>{report.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
      </details>)}
    </div>}
  </div>;
}
