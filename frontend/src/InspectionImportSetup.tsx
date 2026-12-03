import { useState } from 'react';
import type { FormEvent } from 'react';
import type { InspectionImportConfig, InspectionImportConnector } from './connectorApi';
import { viewNames } from './ImportedInspection';

type Mapping = InspectionImportConfig['frames'][number];

export function InspectionImportForm({ connector, save, cancel, busy, chooseSnapshot }: {
  connector?: InspectionImportConnector;
  save: (config: InspectionImportConfig, replace: boolean) => void;
  cancel: () => void;
  busy: boolean;
  chooseSnapshot?: () => void;
}) {
  const config = connector?.config;
  const [format, setFormat] = useState(config?.format ?? 'jpeg');
  const [frameCount, setFrameCount] = useState(config?.frames.length ?? 1);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? '').trim();
    const optionalNumber = (name: string) => text(name) ? Number(text(name)) : null;
    save({
      name: text('name'), kind: 'inspection_media', format, asset_id: text('asset'),
      captured_at: text('captured') || null,
      media_provenance: text('provenance') === 'generated' ? 'generated' : 'prerecorded',
      radiometry_provenance: 'unavailable',
      poa_w_m2: optionalNumber('poa'), wind_m_s: optionalNumber('wind'), viewing_angle_deg: optionalNumber('angle'),
      frames: Array.from({ length: frameCount }, (_, index) => ({
        view: text(`view-${index}`) as Mapping['view'],
        target_roi: text(`roi-${index}`).split(',').map(Number) as Mapping['target_roi'],
        target_module_ids: text(`modules-${index}`).split(/[\s,]+/),
        offset_ms: format === 'y4m' ? Number(text(`offset-${index}`)) : null,
      })),
    }, data.has('replace'));
  }

  return <form className="snapshot-form" onSubmit={submit} aria-label={connector ? 'Edit inspection setup' : 'New inspection connector'}>
    <fieldset disabled={busy}>
      <legend>{connector ? 'Inspection media setup' : 'Add inspection media'}</legend>
      <div className="snapshot-fields">
        {chooseSnapshot && <label>Connector type<select value="inspection_media" onChange={(event) => { if (event.target.value !== 'inspection_media') chooseSnapshot(); }}>
          <option value="inspection_media">Inspection media</option>
          <option value="snapshot">Telemetry, weather or custom MCP</option>
        </select></label>}
        <label>Connector name<input name="name" maxLength={80} defaultValue={config?.name} required /></label>
        <label>Media format<select name="format" value={format} onChange={(event) => setFormat(event.target.value === 'y4m' ? 'y4m' : 'jpeg')}>
          <option value="jpeg">JPEG frames</option><option value="y4m">Y4M video · 4 fps</option>
        </select></label>
        <label>String asset ID<input name="asset" maxLength={64} defaultValue={config?.asset_id}
          placeholder="B02-I03-M04-S01" required /></label>
        <label>Capture civil time<input name="captured" maxLength={36} defaultValue={config?.captured_at ?? ''}
          placeholder="2026-12-02T09:05:00+08:00" /></label>
        <label>Media provenance<select name="provenance" defaultValue={config?.media_provenance ?? 'prerecorded'}>
          <option value="prerecorded">Prerecorded</option><option value="generated">Generated</option>
        </select></label>
        <label>Plane-of-array irradiance (W/m²)<input name="poa" type="number" min="0" step="any" defaultValue={config?.poa_w_m2 ?? ''} /></label>
        <label>Wind speed (m/s)<input name="wind" type="number" min="0" step="any" defaultValue={config?.wind_m_s ?? ''} /></label>
        <label>Viewing angle from panel normal (°)<input name="angle" type="number" min="0" max="90" step="any"
          defaultValue={config?.viewing_angle_deg ?? ''} /></label>
      </div>
      <p className="muted">Time and conditions are operator-declared. Leave unknown values blank. Radiometry is unavailable.</p>
      {Array.from({ length: frameCount }, (_, index) => {
        const frame = config?.frames[index];
        return <fieldset key={index} className="snapshot-form">
          <legend>{format === 'y4m' ? 'Selected offset' : 'Frame'} {index + 1}</legend>
          <div className="snapshot-fields">
            <label>View role<select name={`view-${index}`} key={format}
              defaultValue={format === 'y4m' && frame?.view.startsWith('ir') ? 'rgb_wide' : frame?.view ?? 'rgb_wide'}>
              {Object.entries(viewNames).filter(([view]) => format !== 'y4m' || view.startsWith('rgb')).map(([view, label]) =>
                <option value={view} key={view}>{label}</option>)}
            </select></label>
            {format === 'y4m' && <label>Source offset (ms)<input type="number" name={`offset-${index}`} min="0" max="3750" step="250"
              defaultValue={frame?.offset_ms ?? index * 250} required /></label>}
            <label>Target modules<input name={`modules-${index}`} defaultValue={frame?.target_module_ids.join(', ')} required
              maxLength={780} placeholder="B02-I03-M04-S01-P01" /></label>
            <label>Target ROI<input name={`roi-${index}`} defaultValue={frame?.target_roi.join(', ')}
              maxLength={48} pattern="\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+\s*" placeholder="left, top, right, bottom"
              title="Four pixel coordinates in left, top, right, bottom order" required /></label>
          </div>
        </fieldset>;
      })}
      <div className="snapshot-actions">
        <button type="button" disabled={frameCount >= 4} onClick={() => setFrameCount(frameCount + 1)}>Add {format === 'y4m' ? 'offset' : 'frame'}</button>
        {frameCount > 1 && <button type="button" onClick={() => setFrameCount(frameCount - 1)}>Remove last selection</button>}
      </div>
      {connector?.ingestion && <label className="snapshot-check"><input type="checkbox" name="replace" /> Start a replacement snapshot revision</label>}
      <div className="snapshot-actions">
        <button type="submit" className="primary-action">{connector ? 'Save changes' : 'Save disabled'}</button>
        <button type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

export function InspectionUpload({ connector }: { connector: InspectionImportConnector }) {
  const video = connector.config.format === 'y4m';
  return <>
    {video ? <label>Y4M video<input type="file" name="inspection-media" accept=".y4m" required /></label>
      : connector.config.frames.map((frame, index) =>
        <label key={frame.view}>JPEG frame {index + 1}<span className="muted"> {viewNames[frame.view]}</span>
          <input aria-label={`JPEG frame ${index + 1}`} type="file" name="inspection-media" accept="image/jpeg,.jpg,.jpeg" required />
        </label>)}
    <p className="muted">{video
      ? 'Y4M · Progressive 4 fps, 8-bit limited-range 4:2:0, square pixels · Up to 6 MiB and 4 seconds'
      : 'Upright RGB or grayscale JPEG · Up to 512 KiB per frame'}. Maximum frame size 960 × 544.</p>
  </>;
}
