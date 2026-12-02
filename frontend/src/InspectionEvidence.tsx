import { Aperture, Play, Square } from 'lucide-react';
import { useEffect, useState } from 'react';
import { captureFrameUrl, capturePageSize, captureString, loadCapture, loadCaptures } from './api';
import type { Asset, CaptureFieldOpsRun, CaptureMetadata, InspectionRun, ReplayClock } from './api';
import { assetHref } from './FarmMap';
import { InspectionReport } from './InspectionReport';

const views = [
  ['rgb_wide', 'RGB wide'], ['ir_wide', 'IR wide'],
  ['rgb_detail', 'RGB detail'], ['ir_detail', 'IR detail'],
] as const;

function mergeCaptures(first: CaptureMetadata[], second: CaptureMetadata[]) {
  const ids = new Set(first.map(({ capture_id }) => capture_id));
  return [...first, ...second.filter(({ capture_id }) => !ids.has(capture_id))];
}

function farmTime(value: string) {
  return value.replace('T', ' ');
}

export function InspectionEvidence({
  persona, clock, asset, reconnects, reports, running, runDisabled, runError, onRun,
}: {
  persona: string;
  clock: ReplayClock;
  asset: Asset;
  reconnects: number;
  reports: ReadonlyMap<string, InspectionRun>;
  running?: CaptureFieldOpsRun;
  runDisabled: boolean;
  runError?: string;
  onRun: (captureId: string) => void;
}) {
  const [captures, setCaptures] = useState<CaptureMetadata[]>([]);
  const [restoredCapture, setRestoredCapture] = useState<CaptureMetadata>();
  const [hasOlder, setHasOlder] = useState(false);
  const [selection, setSelection] = useState<string>();
  const [pending, setPending] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();
  const [regions, setRegions] = useState(false);
  const activeCaptureId = running?.capture_id;
  // Keep the restored capture outside the paged list so it never advances the next offset.
  const browsable = restoredCapture ? mergeCaptures(captures, [restoredCapture]) : captures;
  const selected = browsable.find(({ capture_id }) => capture_id === (activeCaptureId ?? selection))
    ?? (activeCaptureId ? undefined : captures[0]);
  const runCaptureId = activeCaptureId ?? selected?.capture_id;

  useEffect(() => {
    const controller = new AbortController();
    loadCaptures(persona, controller.signal).then((data) => {
      if (controller.signal.aborted) return;
      const current = data.filter((item) => item.simulation_run_id === clock.run_id && item.context_epoch === clock.context_epoch);
      setCaptures((items) => mergeCaptures(current, items));
      setHasOlder(current.length === capturePageSize);
      setLoading(false);
    }).catch((problem: Error) => {
      if (controller.signal.aborted) return;
      setError(problem.message);
      setLoading(false);
    });
    return () => controller.abort();
  }, [persona, reconnects, clock.run_id, clock.context_epoch]);

  useEffect(() => {
    if (!activeCaptureId) return;
    const controller = new AbortController();
    loadCapture(persona, activeCaptureId, controller.signal).then((item) => {
      if (controller.signal.aborted || item.capture_id !== activeCaptureId
          || item.simulation_run_id !== clock.run_id || item.context_epoch !== clock.context_epoch) return;
      setRestoredCapture(item);
      setSelection(item.capture_id);
    }).catch((problem: Error) => {
      if (!controller.signal.aborted) setError(problem.message);
    });
    return () => controller.abort();
  }, [persona, reconnects, activeCaptureId, clock.run_id, clock.context_epoch]);

  async function capture() {
    setError(undefined);
    setPending(true);
    try {
      const item = await captureString(persona, asset.id, clock);
      setCaptures((items) => mergeCaptures([item], items));
      setSelection(item.capture_id);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not capture inspection media.');
    } finally {
      setPending(false);
    }
  }

  async function loadOlder() {
    setError(undefined);
    setPending(true);
    try {
      const page = await loadCaptures(persona, undefined, captures.length);
      const current = page.filter((item) => item.simulation_run_id === clock.run_id && item.context_epoch === clock.context_epoch);
      setCaptures((items) => mergeCaptures(items, current));
      setHasOlder(current.length === capturePageSize);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : 'Could not load older captures.');
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="card field-ops inspection-media" id="inspection-media" aria-labelledby="inspection-media-title">
      <div className="section-top">
        <div className="section-title"><Aperture size={18} /><h2 id="inspection-media-title">Inspection media</h2></div>
        <span className="quiet-label">Simulation evidence</span>
      </div>
      <div className="field-ops-body">
        <div className="field-ops-controls">
          <div className="capture-controls">
            <button type="button" className="field-ops-command" onClick={capture} disabled={asset.kind !== 'string' || pending}>
              Capture selected string
            </button>
            {asset.kind === 'string' ? <code>{asset.id}</code> :
              <button type="button" className="capture-link" onClick={() => document.getElementById('farm-map')?.scrollIntoView()}>
                Select a string on the farm map
              </button>}
          </div>
          {runCaptureId && <button type="button" className="field-ops-command" onClick={() => onRun(runCaptureId)}
            data-active={!!running} disabled={runDisabled || running?.status === 'stopping'}>
            {running ? <Square size={14} /> : <Play size={14} />} {running ? 'Stop inspection' : 'Run Field Ops'}
          </button>}
        </div>
        {(error ?? runError) && <p className="field-ops-problem" role="alert">{error ?? runError}</p>}
        {selected ? (
          <>
            <div className="capture-browse">
              <label>Saved capture
                <select value={selected.capture_id} disabled={!!running} onChange={(event) => setSelection(event.target.value)}>
                  {browsable.map((item) => (
                    <option key={item.capture_id} value={item.capture_id}>
                      {item.asset_ids[0]} · {farmTime(item.captured_at_farm)} · {item.capture_id.slice(-8)}
                    </option>
                  ))}
                </select>
              </label>
              {hasOlder && <button type="button" className="field-ops-command" data-active="true" disabled={pending} onClick={loadOlder}>Older captures</button>}
              <label className="capture-regions"><input type="checkbox" checked={regions} onChange={(event) => setRegions(event.target.checked)} /> Show mapped regions</label>
            </div>
            <div className="capture-workspace">
              <div>
                <div className="field-ops-frames capture-frames">
                  {views.map(([view, label]) => {
                    const frame = selected.frame_geometry[view];
                    const frameId = selected.views[view];
                    if (!frame || !frameId) return null;
                    const url = captureFrameUrl(persona, selected.capture_id, frameId);
                    return <figure key={view}>
                      <a href={url} target="_blank" rel="noreferrer" aria-label={`Open ${label} frame`}>
                        <img src={url} alt={`${label} evidence`} width={frame.width_px} height={frame.height_px} />
                        {regions && <>
                          <Region box={frame.target_roi} frame={frame} tone="target" />
                          {frame.reference_roi && <Region box={frame.reference_roi} frame={frame} tone="reference" />}
                          {view === 'ir_detail' && selected.radiometry_roi &&
                            <Region box={selected.radiometry_roi} frame={frame} tone="radiometry" />}
                        </>}
                      </a>
                      <figcaption>{label}{frame.modality === 'IR' && ' · Colorized'}</figcaption>
                    </figure>;
                  })}
                </div>
                {regions && <p className="field-ops-capture">White outlines show the target, teal the reference, and yellow the radiometry region when available.</p>}
              </div>
              <div className="capture-annotations">
                <CaptureConditions item={selected} />
                <InspectionReport run={reports.get(selected.capture_id)} />
              </div>
            </div>
          </>
        ) : <p className="capture-empty">{running ? 'Inspection in progress.' :
          loading ? 'Loading inspection captures…' : 'No captures in this simulation run.'}</p>}
      </div>
    </section>
  );
}

export function Region({ box, frame, tone }: {
  box: CaptureMetadata['frame_geometry']['rgb_wide']['target_roi'];
  frame: CaptureMetadata['frame_geometry']['rgb_wide'];
  tone: string;
}) {
  const [left, top, right, bottom] = box;
  return <span aria-hidden="true" className="capture-region" data-tone={tone} style={{
    left: `${(left / frame.width_px) * 100}%`, top: `${(top / frame.height_px) * 100}%`,
    width: `${((right - left) / frame.width_px) * 100}%`, height: `${((bottom - top) / frame.height_px) * 100}%`,
  }} />;
}

function reading(value: number | null, unit: string) {
  return value === null ? 'Unavailable' : `${value} ${unit}`;
}

function CaptureConditions({ item }: { item: CaptureMetadata }) {
  const target = item.asset_ids[0]!;
  return (
    <section className="field-ops-observation capture-conditions" aria-label="Capture conditions">
      <header><h3>Capture conditions</h3><span>{item.quality === 'usable' ? 'Usable' : 'Inconclusive'}</span></header>
      <dl>
        <div><dt>Target</dt><dd><a href={assetHref(target)}>{target}</a></dd></div>
        <div><dt>Reference</dt><dd><a href={assetHref(item.reference_asset_id)}>{item.reference_asset_id}</a></dd></div>
        <div><dt>Farm time</dt><dd><time dateTime={item.captured_at_farm}>{farmTime(item.captured_at_farm)}</time></dd></div>
        <div><dt>Media source</dt><dd>{item.media_provenance === 'generated' ? 'Generated imagery' : 'Prerecorded imagery'}</dd></div>
        <div><dt>Plane-of-array irradiance</dt><dd>{reading(item.poa_w_m2, 'W/m²')}</dd></div>
        <div><dt>Wind speed</dt><dd>{reading(item.wind_m_s, 'm/s')}</dd></div>
        <div><dt>Angle from panel normal</dt><dd>{reading(item.viewing_angle_deg, '°')}</dd></div>
      </dl>
      <h4>{item.radiometry_provenance === 'unavailable' ? 'Radiometry unavailable'
        : item.radiometry_provenance === 'simulated' ? 'Simulated radiometry' : 'Measured radiometry'}</h4>
      {item.radiometry_provenance !== 'unavailable' && <dl>
        <div><dt>IR detail region</dt><dd>{item.radiometry_asset_ids?.join(', ')}</dd></div>
        <div><dt>Minimum</dt><dd>{reading(item.t_min_c, '°C')}</dd></div>
        <div><dt>Maximum</dt><dd>{reading(item.t_max_c, '°C')}</dd></div>
        <div><dt>Reference median</dt><dd>{reading(item.t_ref_median_c, '°C')}</dd></div>
        <div><dt>ΔT above reference</dt><dd>{reading(item.delta_t_c, '°C')}</dd></div>
      </dl>}
      <ul>{item.quality_caveats.map((note) => <li key={note}>{note}</li>)}</ul>
    </section>
  );
}
