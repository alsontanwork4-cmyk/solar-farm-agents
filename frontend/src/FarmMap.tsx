import { ChevronRight, Compass, Layers3, MapPinned } from 'lucide-react';
import type { Asset, FarmSnapshot } from './api';

export const assetHref = (assetId: string) => `#asset=${assetId}`;

function shortId(asset: Asset) {
  return asset.kind === 'module' || asset.kind === 'string' ? asset.id.split('-').at(-1) : asset.label;
}

export function FarmMap({ snapshot }: { snapshot: FarmSnapshot }) {
  const { asset, ancestry, children, map_peers: peers } = snapshot;
  const display = peers.length ? peers : children;
  const extent = peers.length ? ancestry.at(-1)?.position ?? asset.position : asset.position;

  return (
    <section className="card map-card" id="farm-map" aria-labelledby="map-title">
      <div className="section-top">
        <div className="section-title"><MapPinned size={19} /><h2 id="map-title">Farm map</h2></div>
        <span className="quiet-label">Physical schematic</span>
      </div>
      <nav className="breadcrumb" aria-label="Electrical path">
        {ancestry.map((parent) => (
          <span key={parent.id}>
            <a href={assetHref(parent.id)} title={parent.id}>{parent.label}</a><ChevronRight size={13} />
          </span>
        ))}
        <span aria-current="page">{asset.label}</span>
      </nav>
      <div className="map-canvas" data-kind={asset.kind}>
        <div className="map-north" aria-hidden="true"><Compass size={17} /> N</div>
        {display.length === 0 && <div className="map-terminal"><MapPinned size={26} />{asset.label}</div>}
        {display.map((child) => {
          const { x, y, width, height } = child.position;
          const active = child.id === asset.id;
          return (
            <a
              key={child.id}
              className="map-asset"
              data-kind={child.kind}
              href={assetHref(child.id)}
              aria-label={`${child.label} · ${child.id}`}
              aria-current={active ? 'location' : undefined}
              style={{
                left: `${(x - extent.x) / extent.width * 100}%`,
                top: `${(y - extent.y) / extent.height * 100}%`,
                width: `${width / extent.width * 100}%`,
                height: `${height / extent.height * 100}%`,
              }}
            >
              <span>{shortId(child)}{child.kind === 'block' && <small>{child.id}</small>}</span>
            </a>
          );
        })}
      </div>
      <div className="map-footer">
        <span className="legend"><span className="swatch" /> PV equipment</span>
        {display.length > 0 && (
          <label className="asset-jump">
            <Layers3 size={14} />
            <span>Find on map</span>
            <select value={peers.length ? asset.id : ''} onChange={(e) => { window.location.hash = assetHref(e.target.value); }}>
              {peers.length === 0 && <option value="" disabled>Select asset</option>}
              {display.map((child) => <option key={child.id} value={child.id}>{child.label} · {child.id}</option>)}
            </select>
          </label>
        )}
      </div>
    </section>
  );
}
