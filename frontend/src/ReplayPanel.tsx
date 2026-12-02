import { Clock3, Pause, Play, RotateCcw } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { commandReplay, loadReplayHistory } from './api';
import type { ObservationFrame, ReplayAction, ReplayClock } from './api';

const stateLabels: Record<ReplayClock['state'], string> = {
  ready: 'Ready', running: 'Running', paused: 'Paused', finished: 'Finished',
};
const actions: Partial<Record<ReplayClock['state'], ReplayAction>> = {
  ready: 'start', running: 'pause', paused: 'resume',
};
const actionLabels: Record<ReplayAction, string> = {
  start: 'Start', pause: 'Pause', resume: 'Resume', reset: 'Reset',
};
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

export function ReplayPanel({ snapshotClock, persona, operator, connection, refresh, civilZone }: {
  snapshotClock: ReplayClock;
  persona: string;
  operator: boolean;
  connection: string;
  refresh: () => void;
  civilZone: string;
}) {
  const [confirmed, setConfirmed] = useState<ReplayClock>();
  const [pending, setPending] = useState(false);
  const [actionError, setActionError] = useState<string>();
  const clock = confirmed && confirmed.version > snapshotClock.version ? confirmed : snapshotClock;
  const { frames, historyError } = useHistory(persona, clock, connection);
  const latest = frames.at(-1);
  const energy = reading(latest, 'energy');
  const primary = actions[clock.state];
  const Icon = primary === 'pause' ? Pause : Play;
  const disabled = pending || connection !== 'Connected';

  async function act(action: ReplayAction) {
    setPending(true);
    setActionError(undefined);
    try {
      setConfirmed(await commandReplay(persona, clock, action));
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Could not change the replay state.');
    } finally {
      refresh();
      setPending(false);
    }
  }

  return (
    <section className="card replay-card" id="healthy-replay" aria-labelledby="replay-title">
      <div className="section-top replay-header">
        <div className="section-title"><Clock3 size={18} /><h2 id="replay-title">Healthy day replay</h2></div>
        <div className="replay-controls">
          <span className="replay-state" role="status" aria-label="Replay state" data-state={clock.state}>{stateLabels[clock.state]}</span>
          {operator && primary && (
            <button type="button" className="replay-primary" disabled={disabled} onClick={() => void act(primary)}>
              <Icon size={15} aria-hidden="true" /> {actionLabels[primary]}
            </button>
          )}
          {operator && (
            <button type="button" disabled={disabled} onClick={() => void act('reset')}>
              <RotateCcw size={14} aria-hidden="true" /> Reset
            </button>
          )}
        </div>
      </div>
      <div className="replay-body">
        {clock.diagnostic_hold_task_id && <p className="case-rule-note" role="status">
          Farm time held for Platform Engineer diagnosis.
        </p>}
        <dl className="replay-readouts">
          <div><dt>Local solar time</dt><dd><time aria-label="Local solar time" dateTime={clock.solar_time}>{clock.solar_time}</time></dd></div>
          <div><dt>Simulated civil time</dt><dd><time dateTime={clock.farm_time}>{clock.farm_time.slice(11, 16)} {civilZone}</time></dd></div>
          <div><dt>Playback rate</dt><dd>{clock.farm_seconds_per_wall_second}× <small>wall time</small></dd></div>
          <div><dt>Metered energy since Start</dt><dd>{typeof energy?.value === 'number'
            ? <>{displayValue(energy.value, 1)} <small>kWh</small></> : '—'}</dd></div>
        </dl>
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
