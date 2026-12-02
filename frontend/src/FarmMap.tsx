import { ChevronRight, Compass, Layers3, MapPinned } from 'lucide-react';
import { caseStages } from './caseLabels';
import type { Asset, CaseSummary, FarmSnapshot } from './api';

export const assetHref = (assetId: string, caseId?: string) =>
  `#asset=${encodeURIComponent(assetId)}${caseId ? `&case=${encodeURIComponent(caseId)}` : ''}`;

function shortId(asset: Asset) {
  return asset.kind === 'module' || asset.kind === 'string' ? asset.id.split('-').at(-1) : asset.label;
}

export function FarmMap({ snapshot, selectedCase, affectedBlocks, recordedNavigation }: {
  snapshot: FarmSnapshot;
  selectedCase?: CaseSummary;
  affectedBlocks?: string[];
  recordedNavigation?: { assets: string[]; select: (id: string) => void };
}) {
  const { asset, ancestry, children, map_peers: peers } = snapshot;
  const display = peers.length ? peers : children;
  const isAffectedAsset = selectedCase?.asset_id === asset.id && selectedCase.category !== 'weather';
  const extent = peers.length ? ancestry.at(-1)?.position ?? asset.position : asset.position;
  const canSelect = (id: string) => !recordedNavigation || recordedNavigation.assets.includes(id);
  const navigate = (id: string) => recordedNavigation?.select(id);
  const jump = display.filter(({ id }) => canSelect(id));

  return (
    <section className="card map-card" id="farm-map" aria-labelledby="map-title">
      <div className="section-top">
        <div className="section-title"><MapPinned size={19} /><h2 id="map-title">Farm map</h2></div>
        <span className="quiet-label">Physical schematic</span>
      </div>
      <nav className="breadcrumb" aria-label="Electrical path">
        {ancestry.map((parent) => (
          <span key={parent.id}>
            <a href={assetHref(parent.id, selectedCase?.id)} title={parent.id} onClick={(event) => {
              if (recordedNavigation) { event.preventDefault(); navigate(parent.id); }
            }}>{parent.label}</a><ChevronRight size={13} />
          </span>
        ))}
        {isAffectedAsset ? (
          <a className="scope-marker case-stage" href={recordedNavigation ? undefined : assetHref(asset.id, selectedCase.id)} aria-current="location">
            {asset.label} · {asset.id} · {caseStages[selectedCase.stage]}
          </a>
        ) : <span aria-current="page">{asset.label}</span>}
      </nav>
      <div className="map-canvas" data-kind={asset.kind} data-case-boundary={isAffectedAsset ? 'true' : undefined}>
        <div className="map-north" aria-hidden="true"><Compass size={17} /> N</div>
        {display.length === 0 && <div className="map-terminal"><MapPinned size={26} />{asset.label}</div>}
        {display.map((child) => {
          const { x, y, width, height } = child.position;
          const active = child.id === asset.id;
          const affected = selectedCase && (child.id === selectedCase.asset_id || affectedBlocks?.includes(child.id));
          return (
            <a
              key={child.id}
              className="map-asset"
              data-kind={child.kind}
              href={canSelect(child.id) ? assetHref(child.id, selectedCase?.id) : undefined}
              aria-disabled={canSelect(child.id) ? undefined : true}
              onClick={(event) => {
                if (recordedNavigation) { event.preventDefault(); if (canSelect(child.id)) navigate(child.id); }
              }}
              aria-label={`${child.label} · ${child.id}${affected ? ` · ${caseStages[selectedCase.stage]}` : ''}`}
              data-affected={affected ? 'true' : undefined}
              aria-current={active ? 'location' : undefined}
              style={{
                left: `${(x - extent.x) / extent.width * 100}%`,
                top: `${(y - extent.y) / extent.height * 100}%`,
                width: `${width / extent.width * 100}%`,
                height: `${height / extent.height * 100}%`,
              }}
            >
              <span>{shortId(child)}{child.kind === 'block' && <small>{child.id}</small>}
                {affected && <small className="map-case-state">{caseStages[selectedCase.stage]}</small>}</span>
            </a>
          );
        })}
      </div>
      <div className="map-footer">
        {selectedCase && !isAffectedAsset && <span className="map-case-scope"><MapPinned size={14} />{selectedCase.asset_id} · {caseStages[selectedCase.stage]}</span>}
        <span className="legend"><span className="swatch" /> PV equipment</span>
        {jump.length > 0 && (
          <label className="asset-jump">
            <Layers3 size={14} />
            <span>Find on map</span>
            <select value={peers.length ? asset.id : ''} onChange={(e) => {
              if (recordedNavigation) navigate(e.target.value);
              else window.location.hash = assetHref(e.target.value, selectedCase?.id);
            }}>
              {peers.length === 0 && <option value="" disabled>Select asset</option>}
              {jump.map((child) => <option key={child.id} value={child.id}>{child.label} · {child.id}</option>)}
            </select>
          </label>
        )}
      </div>
    </section>
  );
}
