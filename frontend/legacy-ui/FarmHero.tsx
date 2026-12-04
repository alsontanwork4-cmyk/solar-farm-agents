import { Factory, Gauge, Sun } from 'lucide-react';
import { useLayoutEffect, useRef, useState, type ReactElement } from 'react';
import type { FarmSnapshot, Observation, ReplayClock, VsfPlant, VsfPlantStatus, VsfPlayback } from './api';
import { assetHref, knownBlocks } from './FarmMap';
import type { Insets } from './farmScene';
import type { PlatformStatus } from './useWorkspaceEvents';
import {
  UNKNOWN, formatCount, formatMeasure, formatMoney, formatNumber, formatPlatformTime, formatPower, formatState, platformTime,
} from './vsfFormat';

const stateLabels: Record<ReplayClock['state'], string> = {
  ready: 'Ready', running: 'Running', paused: 'Paused', finished: 'Finished',
};

function minutes(time: string) {
  const [hours = 0, mins = 0] = time.split(':').map(Number);
  return hours * 60 + mins;
}

function greeting(solarTime: string) {
  const hour = minutes(solarTime) / 60;
  return hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
}

function power(kw: number) {
  return Math.abs(kw) >= 1000
    ? { value: (kw / 1000).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }), unit: 'MW' }
    : { value: kw.toLocaleString('en-US', { maximumFractionDigits: 1 }), unit: 'kW' };
}

function formatReading(observation: Observation) {
  if (typeof observation.value !== 'number') return { value: String(observation.value ?? '—'), unit: observation.unit ?? '' };
  if (observation.unit === 'kW') return power(observation.value);
  return { value: observation.value.toLocaleString('en-US', { maximumFractionDigits: 1 }), unit: observation.unit ?? '' };
}

const primaryChannels = ['inverter_ac_total', 'inverter_ac', 'grid_export', 'module_power', 'string_power', 'mppt_power'];

/** Measure the hero's head and cards so the map frames its footprints in the space they leave. */
function useHeroInsets() {
  const heroRef = useRef<HTMLElement>(null);
  const headRef = useRef<HTMLDivElement>(null);
  const cardsRef = useRef<HTMLDivElement>(null);
  const [insets, setInsets] = useState<Insets>({ top: 160, right: 24, bottom: 24, left: 24 });

  useLayoutEffect(() => {
    const hero = heroRef.current;
    const head = headRef.current;
    const cards = cardsRef.current;
    if (!hero || !head || !cards) return;
    const measure = () => {
      const frame = hero.getBoundingClientRect();
      const headBox = head.getBoundingClientRect();
      const top = headBox.bottom - frame.top + 44; // leave room for the pins above the nearest footprints
      const cardBox = cards.getBoundingClientRect();
      const beside = cardBox.top < frame.bottom - 40 && cardBox.left > frame.left + frame.width * 0.45;
      const next = { top, right: beside ? frame.right - cardBox.left + 18 : 24, bottom: 66, left: 24 };
      setInsets((current) => JSON.stringify(current) === JSON.stringify(next) ? current : next);
    };
    measure();
    const observer = new ResizeObserver(measure);
    [hero, head, cards].forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);
  return { heroRef, headRef, cardsRef, insets };
}

/** The farm-wide header and live cards that float over the 3D site view. */
export function FarmHero({ snapshot, replay, persona, cases, map }: {
  snapshot: FarmSnapshot;
  replay?: ReplayClock;
  persona?: string;
  cases: number;
  map: (insets: Insets) => ReactElement;
}) {
  const { heroRef, headRef, cardsRef, insets } = useHeroInsets();
  const farm = snapshot.ancestry[0]?.kind === 'farm' ? snapshot.ancestry[0] : snapshot.asset;
  const { capacity, counts, site } = snapshot;
  const blocks = knownBlocks();
  const scope = new Set([snapshot.asset.id, ...snapshot.ancestry.map(({ id }) => id)]);
  const name = persona?.split(' ').at(-1);

  return (
    <section className="farm-hero" ref={heroRef} aria-label="Farm overview">
      {map(insets)}
      <div className="hero-head" ref={headRef}>
        <p className="hero-greeting">{replay ? greeting(replay.solar_time) : 'Welcome'}{name && <>, <strong>{name}</strong></>}</p>
        <p className="hero-sub">
          {cases ? `${cases} open ${cases === 1 ? 'case' : 'cases'} need attention.` : 'No open cases.'}
          {' '}Simulated farm, real agent reasoning.
        </p>
        <h2 className="hero-title">{farm.label}</h2>
        <dl className="hero-stats" aria-label="Farm at a glance">
          <div><dt>DC nameplate</dt><dd>{capacity.dc_kw / 1000} <small>MWdc</small></dd></div>
          <div><dt>AC capacity</dt><dd>{capacity.ac_kw / 1000} <small>MWac</small></dd></div>
          <div><dt>Blocks</dt><dd>{counts.block} <small>blocks</small></dd></div>
          <div><dt>Inverters</dt><dd>{counts.inverter} <small>inverters</small></dd></div>
          <div><dt>Modules</dt><dd>{counts.module?.toLocaleString('en-US')} <small>modules</small></dd></div>
          <div><dt>Mount</dt><dd>{site.tilt_deg}° fixed tilt</dd></div>
        </dl>
        {blocks.length > 0 && <nav className="hero-chips" aria-label="Blocks">
          <a href={assetHref(farm.id)} aria-current={snapshot.asset.id === farm.id ? 'page' : undefined}>All blocks</a>
          {blocks.map((block) => <a key={block.id} href={assetHref(block.id)} aria-current={scope.has(block.id) ? 'page' : undefined}
            title={block.label}>{block.label.replace(/ block$/, '')}</a>)}
        </nav>}
      </div>
      <div className="hero-cards" ref={cardsRef}>
        {replay && <ClockCard caption="Farm clock · solar time" time={replay.solar_time} minutes={minutes(replay.solar_time)}
          state={replay.state} stateLabel={stateLabels[replay.state]}
          detail={<>{replay.solar_date}<br />{replay.farm_seconds_per_wall_second}× wall time</>}
          sunLabel={`Sun position at ${replay.solar_time} local solar time`} />}
        <ReadingsCard snapshot={snapshot} />
      </div>
    </section>
  );
}

function ClockCard({ caption, time, minutes: now, state, stateLabel, detail, sunLabel }: {
  caption: string;
  time: string;
  minutes: number;
  state: string;
  stateLabel: string;
  detail: ReactElement;
  sunLabel: string;
}) {
  const sunrise = 6 * 60;
  const sunset = 18 * 60;
  const progress = Math.min(1, Math.max(0, (now - sunrise) / (sunset - sunrise)));
  const angle = Math.PI * (1 - progress);
  const sunX = 100 + Math.cos(angle) * 84;
  const sunY = 62 - Math.sin(angle) * 50;
  const daylight = now >= sunrise && now <= sunset;
  return (
    <article className="glass-card clock-card" aria-label="Farm clock">
      <header>
        <span>{caption}</span>
        <span className="state-chip" data-state={state}>{stateLabel}</span>
      </header>
      <div className="clock-readout">
        <span className="dot-number">{time}</span>
        <span className="clock-date">{detail}</span>
        <Sun className="clock-sun" size={26} strokeWidth={1.6} aria-hidden="true" data-daylight={daylight} />
      </div>
      <svg className="sun-path" viewBox="0 0 200 74" role="img" aria-label={sunLabel}>
        <path d="M16 62 A84 50 0 0 1 184 62" className="sun-path-track" />
        <path d="M16 62 A84 50 0 0 1 184 62" className="sun-path-done" pathLength={1} strokeDasharray={`${progress} 1`} />
        <line x1="8" x2="192" y1="62" y2="62" className="sun-path-horizon" />
        {daylight && <circle cx={sunX} cy={sunY} r="5.5" className="sun-path-sun" />}
        <text x="16" y="73">06:00</text><text x="100" y="73" textAnchor="middle">noon</text><text x="184" y="73" textAnchor="end">18:00</text>
      </svg>
    </article>
  );
}

function ReadingsCard({ snapshot }: { snapshot: FarmSnapshot }) {
  const { asset, observations } = snapshot;
  const powerReadings = observations.filter((item) => item.unit === 'kW' && typeof item.value === 'number');
  const primary = primaryChannels.map((channel) => powerReadings.find((item) => item.channel === channel)).find(Boolean)
    ?? powerReadings[0];
  const capacity = asset.ac_kw ?? asset.dc_kw ?? undefined;
  const share = primary && capacity && typeof primary.value === 'number' ? Math.min(1, Math.max(0, primary.value / capacity)) : undefined;
  const rest = observations.filter((item) => item !== primary).slice(0, 3);
  const ticks = 44;
  const lit = share === undefined ? 0 : Math.round(share * ticks);
  const headline = primary ? formatReading(primary) : undefined;
  return (
    <article className="glass-card readings-card" aria-label="Live readings">
      <header>
        <span><Gauge size={14} aria-hidden="true" /> Live readings</span>
        <span className="readings-scope" title={asset.id}>{asset.label}</span>
      </header>
      <div className="readings-gauge">
        <svg viewBox="0 0 220 120" aria-hidden="true">
          {Array.from({ length: ticks }, (_, index) => {
            const a = Math.PI * (1 - index / (ticks - 1));
            const inner = index % 4 === 0 ? 74 : 80;
            return <line key={index} data-lit={index < lit ? 'true' : undefined}
              x1={110 + Math.cos(a) * inner} y1={112 - Math.sin(a) * inner}
              x2={110 + Math.cos(a) * 96} y2={112 - Math.sin(a) * 96} />;
          })}
        </svg>
        <div className="readings-headline">
          {headline ? <><span className="dot-number">{headline.value}</span><span className="readings-unit">{headline.unit}</span></>
            : <span className="readings-empty">No power reading</span>}
          <span className="readings-caption">
            {primary?.label ?? 'Power is not reported at this level'}
            {share !== undefined && <> · <strong>{Math.round(share * 100)}%</strong> of {asset.ac_kw ? 'AC' : 'DC'} capacity</>}
          </span>
        </div>
      </div>
      {rest.length > 0 && <dl className="readings-list">
        {rest.map((item) => {
          const reading = formatReading(item);
          return <div key={item.id}><dt>{item.label}</dt><dd>{reading.value} <small>{reading.unit}</small></dd></div>;
        })}
      </dl>}
    </article>
  );
}

/** The platform plant's header and live cards over its schematic map. */
export function PlatformHero({ plant, status, playback, inverters, strings, events, persona, map }: {
  plant?: VsfPlant;
  status?: VsfPlantStatus;
  playback?: VsfPlayback | null;
  inverters: number;
  strings: number | undefined;
  events: PlatformStatus;
  persona?: string;
  map: (insets: Insets) => ReactElement;
}) {
  const { heroRef, headRef, cardsRef, insets } = useHeroInsets();
  const clock = platformTime(playback?.time);
  const name = persona?.split(' ').at(-1);
  const incidents = status?.open_incidents;
  const capacity = plant?.capacity_kwp;
  return (
    <section className="farm-hero" ref={heroRef} aria-label="Farm overview">
      {map(insets)}
      <div className="hero-head" ref={headRef}>
        <p className="hero-greeting">{clock ? greeting(clock.time) : 'Welcome'}{name && <>, <strong>{name}</strong></>}</p>
        <p className="hero-sub">
          {typeof incidents !== 'number' ? 'Open incidents are unknown.'
            : incidents ? `${incidents} open ${incidents === 1 ? 'incident needs' : 'incidents need'} attention.` : 'No open incidents.'}
          {' '}Virtual Solar Farm platform, real agent reasoning.
        </p>
        <h2 className="hero-title">{plant?.name ?? status?.plant_id ?? 'Plant'}</h2>
        <dl className="hero-stats" aria-label="Plant at a glance">
          <div><dt>DC capacity</dt><dd>{typeof capacity === 'number' ? <>{formatNumber(capacity / 1000, 2)} <small>MWp</small></> : UNKNOWN}</dd></div>
          <div><dt>Inverters</dt><dd>{inverters} <small>inverters</small></dd></div>
          <div><dt>Strings</dt><dd>{formatCount(strings)} <small>strings</small></dd></div>
          <div><dt>Irradiance</dt><dd>{formatMeasure(status?.irradiance_w_m2, 'W/m²', 0)}</dd></div>
          {/* The label is visually hidden in this line, so the value names the grid: "Grid disconnected", not a bare state. */}
          <div><dt>Grid</dt><dd><small>Grid</small> {formatState(status?.grid_connection_state).toLowerCase()}</dd></div>
        </dl>
      </div>
      <div className="hero-cards" ref={cardsRef}>
        {playback && clock && <ClockCard caption={`Farm clock · ${clock.zone}`} time={clock.time} minutes={clock.minutes}
          state={playback.end_of_data ? 'finished' : playback.paused ? 'paused' : 'running'}
          stateLabel={playback.end_of_data ? 'End of data' : playback.paused ? 'Paused' : 'Running'}
          detail={<>{clock.date}<br />{formatNumber(playback.speed)}× speed</>}
          sunLabel={`Sun position at ${clock.time} ${clock.zone}`} />}
        <PlantCard plant={plant} status={status} events={events} />
      </div>
    </section>
  );
}

const eventLabels: Record<PlatformStatus, string> = {
  Off: 'Off', Connecting: 'Connecting', Live: 'Live', Reconnecting: 'Reconnecting',
};

/** Plant output, energy and revenue today, open incidents and the time the platform measured them. */
function PlantCard({ plant, status, events }: { plant?: VsfPlant; status?: VsfPlantStatus; events: PlatformStatus }) {
  const ac = status?.ac_power_kw;
  // Compare against the plant's DC capacity only when both are reported.
  const capacity = plant?.capacity_kwp;
  const share = typeof ac === 'number' && typeof capacity === 'number' && capacity > 0
    ? Math.min(1, Math.max(0, ac / capacity)) : undefined;
  const ticks = 44;
  const lit = share === undefined ? 0 : Math.round(share * ticks);
  const [value, unit] = formatPower(ac).split(' ');
  return (
    <article className="glass-card readings-card plant-card" aria-label="Plant status">
      <header>
        <span><Factory size={14} aria-hidden="true" /> Plant status</span>
        <span className="state-chip" data-state={events === 'Live' ? 'running' : undefined} role="status"
          aria-label="Platform events">{eventLabels[events]}</span>
      </header>
      <div className="readings-gauge">
        <svg viewBox="0 0 220 120" aria-hidden="true">
          {Array.from({ length: ticks }, (_, index) => {
            const a = Math.PI * (1 - index / (ticks - 1));
            const inner = index % 4 === 0 ? 74 : 80;
            return <line key={index} data-lit={index < lit ? 'true' : undefined}
              x1={110 + Math.cos(a) * inner} y1={112 - Math.sin(a) * inner}
              x2={110 + Math.cos(a) * 96} y2={112 - Math.sin(a) * 96} />;
          })}
        </svg>
        <dl className="readings-headline">
          <dt className="readings-caption">AC power</dt>
          <dd>{ac === null || ac === undefined ? <span className="readings-empty">{UNKNOWN}</span>
            : <><span className="dot-number">{value}</span> <span className="readings-unit">{unit}</span></>}</dd>
          {share !== undefined && <dd className="readings-caption"><strong>{Math.round(share * 100)}%</strong> of DC capacity</dd>}
        </dl>
      </div>
      <dl className="readings-list">
        <div><dt>Export power</dt><dd>{formatPower(status?.export_power_kw)}</dd></div>
        <div><dt>Energy today</dt><dd>{formatMeasure(status?.energy_today_kwh, 'kWh')}</dd></div>
        <div><dt>Revenue today</dt><dd>{formatMoney(status?.revenue_today, plant?.currency)}</dd></div>
        <div><dt>Open incidents</dt><dd>{formatCount(status?.open_incidents)}</dd></div>
        <div className="plant-as-of"><dt>As of</dt><dd>{formatPlatformTime(status?.as_of)}</dd></div>
      </dl>
    </article>
  );
}
