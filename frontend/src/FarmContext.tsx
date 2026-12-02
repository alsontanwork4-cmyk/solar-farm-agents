import { ArrowUpRight, CircleDot, MapPin, Sun } from 'lucide-react';
import type { CaseSummary, FarmSnapshot, ReplayClock } from './api';

export function FarmContext({ snapshot, replay, selectedCase, cases, visit }: {
  snapshot: FarmSnapshot;
  replay: ReplayClock;
  selectedCase?: CaseSummary;
  cases: number;
  visit: (id: string) => void;
}) {
  return <aside className="farm-context" aria-label="Farm context">
    <div className="context-heading"><span>In this workspace</span><span className="context-badge">SIMULATION</span></div>
    <div className="context-site">
      <div className="context-site-icon"><Sun size={24} strokeWidth={1.3} /></div>
      <h2>Solar Demo Farm</h2>
      <p><MapPin size={12} /> Fixed-tilt solar · Grid export</p>
    </div>
    <dl className="context-metrics">
      <div><dt>Installed DC</dt><dd>{snapshot.capacity.dc_kw / 1000}<small> MWdc</small></dd></div>
      <div><dt>AC capacity</dt><dd>{snapshot.capacity.ac_kw / 1000}<small> MWac</small></dd></div>
      <div><dt>Inverters</dt><dd>{snapshot.counts.inverter}</dd></div>
      <div><dt>Modules</dt><dd>{snapshot.counts.module?.toLocaleString('en-US')}</dd></div>
    </dl>
    <button className="context-link" onClick={() => visit('farm-map')}>Open farm overview <ArrowUpRight size={14} /></button>
    <section className="context-section">
      <h3>Current context</h3>
      <p className="context-asset"><CircleDot size={14} />{snapshot.asset.label}</p>
      <span className="context-id">{snapshot.asset.id}</span>
      {selectedCase ? <button className="context-case" onClick={() => visit('case-timeline')}>
        <span className="context-case-caption">Selected case <ArrowUpRight size={13} /></span>
        <strong>{selectedCase.asset_id}</strong>
        <span>{selectedCase.stage.replaceAll('_', ' ')}</span>
      </button> : <p className="context-note">Select an asset or case to bring its evidence into the conversation.</p>}
      <button className="context-link" onClick={() => visit('case-queue')}>View cases <span>{cases} <ArrowUpRight size={14} /></span></button>
    </section>
    <section className="context-section context-replay">
      <h3>Farm clock <span className="context-state">{replay.state}</span></h3>
      <div className="context-time">{replay.solar_time}<span>Local solar time</span></div>
      <p className="context-note">{replay.state === 'paused' ? 'Replay is paused. Resume the farm clock to run queued agent work.' : 'Readings and activity follow the simulated farm clock.'}</p>
      <button className="context-link" onClick={() => visit('healthy-replay')}>Replay controls <ArrowUpRight size={14} /></button>
    </section>
    <p className="context-footnote">Real agent reasoning.<br />Simulated farm and field operations.</p>
  </aside>;
}
