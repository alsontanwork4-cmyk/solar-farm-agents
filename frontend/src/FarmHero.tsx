import { Gauge, Sun } from 'lucide-react';
import { useLayoutEffect, useRef, useState, type ReactElement } from 'react';
import type { FarmSnapshot, Observation, ReplayClock } from './api';
import { assetHref, knownBlocks } from './FarmMap';
import type { Insets } from './farmScene';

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

/** The farm-wide header and live cards that float over the 3D site view. */
export function FarmHero({ snapshot, replay, persona, cases, map }: {
  snapshot: FarmSnapshot;
  replay?: ReplayClock;
  persona?: string;
  cases: number;
  map: (insets: Insets) => ReactElement;
}) {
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
        {replay && <ClockCard replay={replay} />}
        <ReadingsCard snapshot={snapshot} />
      </div>
    </section>
  );
}

function ClockCard({ replay }: { replay: ReplayClock }) {
  const now = minutes(replay.solar_time);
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
        <span>Farm clock · solar time</span>
        <span className="state-chip" data-state={replay.state}>{stateLabels[replay.state]}</span>
      </header>
      <div className="clock-readout">
        <span className="dot-number">{replay.solar_time}</span>
        <span className="clock-date">{replay.solar_date}<br />{replay.farm_seconds_per_wall_second}× wall time</span>
        <Sun className="clock-sun" size={26} strokeWidth={1.6} aria-hidden="true" data-daylight={daylight} />
      </div>
      <svg className="sun-path" viewBox="0 0 200 74" role="img" aria-label={`Sun position at ${replay.solar_time} local solar time`}>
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
