import { Clock3, Pause, Play, RotateCcw, SkipForward } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { changeReplayMode, commandReplay, loadReplayHistory, loadReplayRecovery } from './api';
import type { ObservationFrame, ReplayAction, ReplayClock, ReplayMode, ReplayRecovery, ReplaySkip } from './api';
import { assetHref } from './FarmMap';

const stateLabels: Record<ReplayClock['state'], string> = {
  ready: 'Ready', running: 'Running', paused: 'Paused', finished: 'Finished',
};
const actions: Partial<Record<ReplayClock['state'], ReplayAction>> = {
  ready: 'start', running: 'pause', paused: 'resume',
};
const actionLabels: Record<ReplayAction, string> = {
  start: 'Start', pause: 'Pause', resume: 'Resume', reset: 'Reset', skip: 'Skip to next event',
};
const scenarioLabels: Record<ReplayClock['scenario_id'], string> = {
  'healthy-day': 'Healthy day replay', 'soiling-recovery': 'Soiling recovery replay', 'string-fault': 'String fault replay',
  'inverter-trip': 'Inverter trip replay',
  'weather-drop': 'Weather drop replay',
};
const modeLabels: Record<ReplayMode, string> = {
  adaptive: 'Adaptive idle', interactive: 'Interactive',
};
const reasonLabels: Record<ReplaySkip['reasons'][number], string> = {
  detector_case: 'New detector case', resource_event: 'Job or resource updated',
  operator_decision: 'Operator decision requested', manager_decision: 'Farm Manager decision due',
  sunrise: 'Sunrise', verification_eligible: 'Verification samples now eligible',
  verification_ready: 'Verification verdict ready', verification_expired: 'Verification deadline reached',
  verification_scenario_ended: 'Verification ended with the scenario',
  scenario_end: 'Scenario ended', inference: 'Agent needs the committed farm snapshot', paused: 'Paused',
  stopped: 'Case work stopped', reset: 'Replay reset', restarted: 'Server restarted', mode_changed: 'Clock mode changed',
};

export function ReplaySkipDetails({ skip, civilZone = skip.through_farm_time.slice(-6) }: {
  skip: ReplaySkip;
  civilZone?: string;
}) {
  return <>
    <strong>{skip.trigger === 'adaptive' ? 'Adaptive skip' : 'Manual skip'}</strong>{' · '}
    <time dateTime={skip.from_farm_time}>{skip.from_farm_time.slice(0, 16).replace('T', ' ')}</time>
    {' → '}<time dateTime={skip.through_farm_time}>{skip.through_farm_time.slice(0, 16).replace('T', ' ')} {civilZone}</time>
    {' · '}{skip.reasons.map((reason) => reasonLabels[reason]).join(', ')}
  </>;
}

const windowMinutes = 60;

type Series = {
  channel: string;
  label: string;
  color: string;
  dash?: string;
};

const productionSeries: Series[] = [
  { channel: 'inverter_ac_total', label: 'Inverter AC total', color: '#5a409d' },
  { channel: 'grid_export', label: 'Grid export', color: '#087c73', dash: '5 3' },
];
const weatherSeries: Series[] = [
  { channel: 'poa_east', label: 'POA East', color: '#a95d13' },
  { channel: 'poa_west', label: 'POA West', color: '#5a409d', dash: '5 3' },
  { channel: 'ghi', label: 'Horizontal GHI', color: '#216793', dash: '2 3' },
];

function reading(frame: ObservationFrame | undefined, channel: string) {
  return frame?.observations.find((observation) => observation.channel === channel);
}

function displayValue(value: number, digits: number) {
  return value.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
}

export function ReplayPanel({ clock, persona, operator, connection, onChange, authorization, civilZone }: {
  clock: ReplayClock;
  persona: string;
  operator: boolean;
  connection: string;
  onChange: (clock?: ReplayClock) => void;
  authorization: number;
  civilZone: string;
}) {
  const [pending, setPending] = useState(false);
  const [actionError, setActionError] = useState<string>();
  const { frames, historyError } = useHistory(persona, clock, connection);
  const latest = frames.at(-1);
  const energy = reading(latest, 'energy');
  const primary = actions[clock.state];
  const Icon = primary === 'pause' ? Pause : Play;
  const disabled = pending || connection !== 'Connected';
  const inferenceHeld = !!(clock.diagnostic_hold_task_id || clock.conversation_inference_held);
  const mode = clock.mode ?? 'adaptive';

  async function act(send: () => Promise<ReplayClock>) {
    setPending(true);
    setActionError(undefined);
    try {
      onChange(await send());
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Could not change the replay state.');
      onChange();
    } finally {
      setPending(false);
    }
  }

  const sendAction = (action: ReplayAction) => act(() => commandReplay(persona, clock, action));

  return (
    <section className="card replay-card" id="healthy-replay" aria-labelledby="replay-title">
      <div className="section-top replay-header">
        <div className="section-title"><Clock3 size={18} /><h2 id="replay-title">{scenarioLabels[clock.scenario_id]}</h2></div>
        <div className="replay-controls">
          <span className="replay-state" role="status" aria-label="Replay state" data-state={clock.state}>{stateLabels[clock.state]}</span>
          {operator && primary && (
            <button type="button" className="replay-primary" disabled={disabled} onClick={() => void sendAction(primary)}>
              <Icon size={15} aria-hidden="true" /> {actionLabels[primary]}
            </button>
          )}
          {operator && (
            <>
              <button type="button" disabled={disabled || clock.state !== 'running' || inferenceHeld || !!clock.skipping}
                onClick={() => void sendAction('skip')}>
                <SkipForward size={14} aria-hidden="true" /> {actionLabels.skip}
              </button>
              <button type="button" disabled={disabled} onClick={() => void sendAction('reset')}>
                <RotateCcw size={14} aria-hidden="true" /> Reset
              </button>
            </>
          )}
        </div>
      </div>
      <div className="replay-body">
        {clock.restart_pending && <RecoveryNotice clock={clock} persona={persona} operator={operator}
          connection={connection} authorization={authorization} />}
        {clock.state === 'ready' && clock.context_epoch > 1 && <p className="case-rule-note" role="status">
          A new replay is ready. {operator ? 'Select Start to begin.' : 'Waiting for the operator to start.'}
        </p>}
        {inferenceHeld && <p className="case-rule-note" role="status">
          Farm time held while an agent is working.
        </p>}
        {clock.skipping && <p className="case-rule-note" role="status">Advancing one farm minute at a time</p>}
        <dl className="replay-readouts">
          <div><dt>Local solar time</dt><dd><time aria-label="Local solar time" dateTime={clock.solar_date ? `${clock.solar_date}T${clock.solar_time}` : clock.solar_time}>{clock.solar_time}</time>{' '}
            {clock.solar_date && <small>{clock.solar_date}</small>}</dd></div>
          <div><dt>Simulated civil time</dt><dd><time dateTime={clock.farm_time}>{clock.farm_time.slice(11, 16)} {civilZone}</time>{' '}
            <small>{clock.farm_time.slice(0, 10)}</small></dd></div>
          <div><dt>Clock mode</dt><dd>{operator ? <select aria-label="Clock mode" value={mode}
            disabled={disabled || inferenceHeld}
            onChange={(event) => { const selected = event.currentTarget.value as ReplayMode;
              void act(() => changeReplayMode(persona, clock, selected)); }}>
            {Object.entries(modeLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select> : modeLabels[mode]}</dd></div>
          <div><dt>Interactive rate</dt><dd>{clock.farm_seconds_per_wall_second}× <small>wall time</small></dd></div>
          <div><dt>Metered energy since Start</dt><dd>{typeof energy?.value === 'number'
            ? <>{displayValue(energy.value, 1)} <small>kWh</small></> : '—'}</dd></div>
        </dl>
        {clock.last_skip && <p className="replay-skip-range" role="status" aria-label="Last skipped farm time">
          <ReplaySkipDetails skip={clock.last_skip} civilZone={civilZone} />
        </p>}
        {actionError && <p className="replay-error" role="alert">{actionError}</p>}
        {historyError && <p className="replay-error" role="status">{historyError}</p>}
        <div className="replay-plots">
          <ReplayPlot title="Production and grid export" unit="MW" ceiling={8} multiplier={0.001} frames={frames} series={productionSeries} />
          <ReplayPlot title="Irradiance" unit="W/m²" ceiling={1000} multiplier={1} frames={frames} series={weatherSeries} />
        </div>
      </div>
    </section>
  );
}

function RecoveryNotice({ clock, persona, operator, connection, authorization }: {
  clock: ReplayClock;
  persona: string;
  operator: boolean;
  connection: string;
  authorization: number;
}) {
  const [view, setView] = useState<{ key: string; report?: ReplayRecovery; error?: string }>();
  const key = `${clock.run_id}:${clock.version}:${authorization}`;
  useEffect(() => {
    if (connection !== 'Connected') return;
    const controller = new AbortController();
    loadReplayRecovery(persona, clock.scenario_id, controller.signal).then((report) => {
      if (!controller.signal.aborted && report.run_id === clock.run_id && report.version === clock.version) {
        setView({ key, report });
      }
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setView({ key, error: error.message });
    });
    return () => controller.abort();
  }, [clock.run_id, clock.scenario_id, clock.version, connection, key, persona]);
  const current = connection === 'Connected' && view?.key === key ? view : undefined;
  return <section className="replay-recovery" aria-labelledby="replay-recovery-title">
    <h3 id="replay-recovery-title">Backend restarted</h3>
    <p role="status">Replay paused at the saved farm time. {operator
      ? 'Review retained work, then choose Resume or Reset.' : 'Waiting for the operator to choose Resume or Reset.'}</p>
    {current?.error && <p className="replay-error">{current.error}</p>}
    {current?.report && (current.report.cases.length ? <details open>
      <summary>Retained case work</summary>
      <ul>{current.report.cases.map((item) => <li key={item.id}>
        <a href={assetHref(item.asset_id, item.id)}>{item.title}</a>
        {item.interrupted_steps.map((step, index) => <p key={`${step}:${index}`}>
          Blocked step · {step.replaceAll('_', ' ')}
        </p>)}
        {item.jobs.map((job) => <p key={job.action_id}>
          {job.label} · {job.status} · ${job.reserved_usd} reserved · ${job.charged_usd} charged
          {job.problem && ` · ${job.problem}`}
        </p>)}
        {item.holds.map((hold, index) => <p key={`${hold}:${index}`}>Hold · {hold}</p>)}
      </li>)}</ul>
    </details> : <p>No retained case work needs review.</p>)}
  </section>;
}

function useHistory(persona: string, clock: ReplayClock, connection: string) {
  const cache = useRef<{ runId: string; frames: ObservationFrame[] } | undefined>(undefined);
  const [display, setDisplay] = useState<typeof cache.current>();
  const [historyError, setHistoryError] = useState<string>();
  const { tick, run_id: runId, scenario_id: scenario } = clock;

  useEffect(() => {
    const base = cache.current?.runId === runId ? cache.current.frames : [];
    const lastTick = base.at(-1)?.tick;
    if (lastTick === tick || connection === 'Reconnecting') return;
    const fromTick = Math.max(tick - windowMinutes + 1, (lastTick ?? -1) + 1);
    const controller = new AbortController();

    loadReplayHistory(persona, scenario, runId, tick, fromTick, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      const next = { runId, frames: [...base, ...data.frames].slice(-windowMinutes) };
      cache.current = next;
      setDisplay(next);
      setHistoryError(undefined);
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setHistoryError(error.message);
    });
    return () => controller.abort();
  }, [persona, scenario, runId, tick, connection]);

  return { frames: display?.runId === runId ? display.frames : [], historyError };
}

function ReplayPlot({ title, unit, ceiling, multiplier, frames, series }: {
  title: string;
  unit: string;
  ceiling: number;
  multiplier: number;
  frames: ObservationFrame[];
  series: Series[];
}) {
  const start = frames[0];
  const end = frames.at(-1);
  const tickSpan = Math.max(1, (end?.tick ?? 0) - (start?.tick ?? 0));
  const ticks = [ceiling, ceiling / 2, 0];
  const x = (tick: number) => 44 + (tick - (start?.tick ?? tick)) / tickSpan * 358;
  const y = (value: number) => 106 - value / ceiling * 82;

  return (
    <figure className="replay-plot">
      <figcaption><strong>{title}</strong> <span>{unit}</span></figcaption>
      <svg viewBox="0 0 420 138" role="img" aria-label={`${title} over local solar time`}>
        {ticks.map((value) => (
          <g key={value}>
            <line x1="44" x2="402" y1={y(value)} y2={y(value)} className="plot-grid" />
            <text x="36" y={y(value) + 4} textAnchor="end">{value}</text>
          </g>
        ))}
        {series.map(({ channel, color, dash }) => {
          let continues = false;
          const path = frames.map((frame) => {
            const sample = reading(frame, channel);
            if (sample?.quality !== 'good' || typeof sample.value !== 'number') {
              continues = false;
              return '';
            }
            const point = `${continues ? 'L' : 'M'}${x(frame.tick)},${y(sample.value * multiplier)}`;
            continues = true;
            return point;
          }).join(' ');
          const latest = reading(end, channel);
          return (
            <g key={channel}>
              <path d={path} data-series={channel} fill="none" stroke={color} strokeWidth="2" strokeDasharray={dash} />
              {end && latest?.quality === 'good' && typeof latest.value === 'number' &&
                <circle cx={x(end.tick)} cy={y(latest.value * multiplier)} r="3" fill={color} />}
            </g>
          );
        })}
        {start && <text x={x(start.tick)} y="127">{start.solar_time}</text>}
        {end && end !== start && <text x={x(end.tick)} y="127" textAnchor="end">{end.solar_time}</text>}
        <text x="223" y="127" textAnchor="middle">Local solar time</text>
      </svg>
      <dl className="replay-legend">
        {series.map(({ channel, label, color }) => {
          const sample = reading(end, channel);
          const value = sample?.quality === 'stale' ? 'Stale'
            : typeof sample?.value === 'number' ? displayValue(sample.value * multiplier, multiplier === 1 ? 0 : 2)
            : '—';
          return (
            <div key={channel}>
              <dt><span aria-hidden="true" style={{ backgroundColor: color }} />{label}</dt>
              <dd>{value}</dd>
            </div>
          );
        })}
      </dl>
    </figure>
  );
}
