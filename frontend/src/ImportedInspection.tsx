import { useEffect, useState } from 'react';
import { loadInspectionImports, snapshotEvidenceUrl } from './connectorApi';
import type { ImportedCapture, ImportedFrame, ImportedSelection } from './connectorApi';

export const viewNames: Record<ImportedFrame['view'], string> = {
  rgb_wide: 'RGB wide', rgb_detail: 'RGB detail', ir_wide: 'Colorized IR wide', ir_detail: 'Colorized IR detail',
};

export function useInspectionImports(persona: string, asset: string | undefined, generation: number) {
  const key = `${persona}:${asset}:${generation}`;
  const [loaded, setLoaded] = useState<{ key: string; captures: ImportedCapture[] }>();
  useEffect(() => {
    if (!asset) return;
    const controller = new AbortController();
    loadInspectionImports(persona, asset, controller.signal).then((captures) => {
      if (!controller.signal.aborted) setLoaded({ key, captures });
    }).catch(() => {
      if (!controller.signal.aborted) setLoaded({ key, captures: [] });
    });
    return () => controller.abort();
  }, [asset, key, persona]);
  return loaded?.key === key ? loaded.captures : [];
}

function frameLabel(frame: ImportedFrame) {
  const offset = frame.offset_ms == null ? '' : ` · +${frame.offset_ms} ms in source`;
  return `${viewNames[frame.view]}${offset}`;
}

function Frame({ frame, url }: { frame: ImportedFrame; url: string }) {
  return <figure>
    <a href={url} aria-label={`Open ${frameLabel(frame)}`}>
      <img src={url} alt={viewNames[frame.view]} width={frame.geometry.width_px} height={frame.geometry.height_px} />
      <Region box={frame.geometry.target_roi} frame={frame.geometry} tone="target" />
    </a>
    <figcaption>{frameLabel(frame)} · <code>{frame.id}</code></figcaption>
    <small>Declared ROI {frame.geometry.target_roi.join(', ')} · {frame.geometry.target_module_ids.join(', ')}</small>
  </figure>;
}

function Attribution({ capture }: { capture: ImportedSelection['snapshot'] }) {
  return <>
    <p className="muted">{capture.media_provenance === 'generated' ? 'Generated' : 'Prerecorded'} snapshot · {capture.asset_id}
      {' · Capture civil time '}{capture.captured_at ?? 'unknown'} · Configuration {capture.configuration_revision}</p>
    <p className="muted">Operator-declared metadata · Radiometry unavailable · Cross-view alignment unverified
      {capture.video_duration_ms != null && ` · Clip duration ${capture.video_duration_ms} ms`}</p>
    {(capture.poa_w_m2 != null || capture.wind_m_s != null || capture.viewing_angle_deg != null) && <p className="muted">
      {[capture.poa_w_m2 != null && `${capture.poa_w_m2} W/m² POA`,
        capture.wind_m_s != null && `${capture.wind_m_s} m/s wind`,
        capture.viewing_angle_deg != null && `${capture.viewing_angle_deg}° from panel normal`].filter(Boolean).join(' · ')}
    </p>}
  </>;
}

export function InspectionSnapshot({ capture, frameUrl, originalUrl }: {
  capture: ImportedCapture; frameUrl: (id: string) => string; originalUrl?: (id: string) => string;
}) {
  const video = capture.video_duration_ms != null;
  return <div>
    <Attribution capture={capture} />
    <div className="field-ops-frames capture-frames">{capture.frames.map((frame) => <Frame key={frame.id} frame={frame} url={frameUrl(frame.id)} />)}</div>
    {video && originalUrl && capture.originals.map((item) => <p key={item.id}>
      <a href={originalUrl(item.id)} download="inspection-source.y4m">Download source Y4M</a>
    </p>)}
    <p className="muted">{capture.quality_caveats.at(-1)}</p>
  </div>;
}

export function ImportedInspectionGallery({ persona, asset, generation }: { persona: string; asset: string; generation: number }) {
  const captures = useInspectionImports(persona, asset, generation);
  if (!captures.length) return null;
  const url = (id: string) => snapshotEvidenceUrl(persona, id);
  return <section className="card field-ops" aria-label="Imported inspection snapshots">
    <div className="section-top"><h2>Imported inspection snapshots</h2></div>
    <div className="field-ops-body">{captures.map((capture) =>
      <InspectionSnapshot key={capture.id} capture={capture} frameUrl={url} originalUrl={url} />)}</div>
  </section>;
}

export function InspectionFrameChoices({ captures, selected, setSelected }: {
  captures: ImportedCapture[]; selected: string[]; setSelected: (ids: string[]) => void;
}) {
  if (!captures.length) return null;
  return <details className="operations-tools">
    <summary>Select inspection frames{selected.length ? ` · ${selected.length} selected` : ''}</summary>
    <p className="muted">Choose up to four snapshot frames for this Field Ops observation.</p>
    {captures.flatMap((capture) => capture.frames.map((frame) => <label className="snapshot-check" key={frame.id}>
      <input type="checkbox" checked={selected.includes(frame.id)} disabled={selected.length >= 4 && !selected.includes(frame.id)}
        onChange={(event) => setSelected(event.target.checked ? [...selected, frame.id] : selected.filter((id) => id !== frame.id))} />
      {frameLabel(frame)} · {capture.captured_at ?? 'Unknown capture time'} · <code>{frame.id}</code>
    </label>))}
  </details>;
}

export function ImportedInspectionObservations({ selected, persona }: { selected: ImportedSelection[]; persona: string }) {
  const url = (id: string) => snapshotEvidenceUrl(persona, id);
  return <div aria-label="Selected snapshot evidence">
    {selected.map(({ snapshot, frame }) => <div key={frame.id}>
      <Attribution capture={snapshot} />
      <div className="field-ops-frames capture-frames"><Frame frame={frame} url={url(frame.id)} /></div>
    </div>)}
    <p className="muted">Visual observations have limits on fault cause, service and recovery.</p>
  </div>;
}

/** A target box drawn over a frame, in the frame's own pixel coordinates. */
function Region({ box, frame, tone }: {
  box: ImportedFrame['geometry']['target_roi'];
  frame: Pick<ImportedFrame['geometry'], 'width_px' | 'height_px'>;
  tone: string;
}) {
  const [left, top, right, bottom] = box;
  return <span aria-hidden="true" className="capture-region" data-tone={tone} style={{
    left: `${(left / frame.width_px) * 100}%`, top: `${(top / frame.height_px) * 100}%`,
    width: `${((right - left) / frame.width_px) * 100}%`, height: `${((bottom - top) / frame.height_px) * 100}%`,
  }} />;
}
