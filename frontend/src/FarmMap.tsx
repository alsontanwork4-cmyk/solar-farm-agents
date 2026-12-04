import { ChevronRight, Compass, Layers3, MapPinned } from 'lucide-react';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { caseStages } from './caseLabels';
import type { Asset, CaseSummary, FarmSnapshot } from './api';
import type { FarmScene, Insets, Layout, Projection, Rect, SceneItem } from './farmScene';

export const assetHref = (assetId: string, caseId?: string) =>
  `#asset=${encodeURIComponent(assetId)}${caseId ? `&case=${encodeURIComponent(caseId)}` : ''}`;

const PV_AREAS = new Set(['block', 'inverter', 'mppt', 'string']);
const knownAssets = new Map<string, Asset>();

/** What the map draws: the current asset, its path down from the farm, and the footprints around it. */
export type MapView = Pick<FarmSnapshot, 'asset' | 'ancestry' | 'children' | 'map_peers'>;

/** Keep geometry the operator has already loaded so neighbouring areas render as context. */
export function rememberAssets(snapshot: MapView) {
  for (const asset of [snapshot.asset, ...snapshot.ancestry, ...snapshot.children, ...snapshot.map_peers]) {
    knownAssets.set(asset.id, asset);
  }
}

export function knownBlocks() {
  return [...knownAssets.values()].filter((asset) => asset.kind === 'block').sort((a, b) => a.id.localeCompare(b.id));
}

function shortId(asset: Asset) {
  return asset.kind === 'module' || asset.kind === 'string' ? asset.id.split(/[-.]/).at(-1) : asset.label;
}

const intersects = (a: Rect, b: Rect) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
const contains = (outer: Rect, inner: Rect) =>
  inner.x >= outer.x && inner.y >= outer.y && inner.x + inner.width <= outer.x + outer.width
  && inner.y + inner.height <= outer.y + outer.height;

function contextAssets(display: Asset[], extent: Rect) {
  const shown = new Set(display.map(({ id }) => id));
  const candidates = [...knownAssets.values()].filter((asset) =>
    PV_AREAS.has(asset.kind) && !shown.has(asset.id) && !intersects(asset.position, extent));
  return candidates.filter((asset) => !candidates.some((other) => other !== asset && contains(asset.position, other.position)));
}

function prefersReducedMotion() {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
}

const cardInsets: Insets = { top: 20, right: 20, bottom: 20, left: 20 };

export function FarmMap({ snapshot, selectedCase, affectedBlocks, attention, schematic, recordedNavigation, variant = 'card',
  insets = cardInsets }: {
  snapshot: MapView;
  selectedCase?: CaseSummary;
  affectedBlocks?: string[];
  /** Assets that need attention outside a case, with a short reason for their pin, for example "low". */
  attention?: Record<string, string>;
  /** The footprints are drawn from the electrical hierarchy, not surveyed positions. */
  schematic?: boolean;
  recordedNavigation?: { assets: string[]; select: (id: string) => void };
  variant?: 'hero' | 'card';
  insets?: Insets;
}) {
  const { asset, ancestry, children, map_peers: peers } = snapshot;
  const display = peers.length ? peers : children;
  const isAffectedAsset = selectedCase?.asset_id === asset.id && selectedCase.category !== 'weather';
  const extent = peers.length ? ancestry.at(-1)?.position ?? asset.position : asset.position;
  const canSelect = (id: string) => !recordedNavigation || recordedNavigation.assets.includes(id);
  const navigate = (id: string) => recordedNavigation?.select(id);
  const jump = display.filter(({ id }) => canSelect(id));
  const inCase = (id: string) => !!selectedCase && (id === selectedCase.asset_id || !!affectedBlocks?.includes(id));
  const isAffected = (id: string) => inCase(id) || !!attention?.[id];
  // The pin and link name the case stage for case scope, otherwise the attention reason.
  const reason = (id: string) => inCase(id) ? caseStages[selectedCase!.stage] : attention?.[id];

  const stageRef = useRef<HTMLDivElement>(null);
  const dockRef = useRef<HTMLDivElement>(null);
  const sceneRef = useRef<FarmScene>(null);
  const [webgl, setWebgl] = useState<boolean>();
  // Until the first 3D frame is drawn (shaders compile off-thread), the links show the flat panel fill.
  const [drawn, setDrawn] = useState(false);
  const [projections, setProjections] = useState<Map<string, Projection>>(new Map());
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [dockHeight, setDockHeight] = useState(0);
  const [hovered, setHovered] = useState<string>();

  rememberAssets(snapshot);

  useLayoutEffect(() => {
    const host = stageRef.current;
    if (!host) return;
    let scene: FarmScene | undefined;
    let cancelled = false;
    // three.js loads as its own chunk so the rest of the workspace is not held up by it.
    void import('./farmScene').then(({ FarmScene }) => {
      if (cancelled) return;
      scene = new FarmScene(host, prefersReducedMotion());
      scene.onProject = setProjections;
      scene.onFirstFrame = () => setDrawn(true);
      sceneRef.current = scene;
      setWebgl(scene.webgl);
    });
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(host);
    const dock = dockRef.current;
    const dockObserver = new ResizeObserver(([entry]) => { if (entry) setDockHeight(entry.contentRect.height); });
    if (dock && variant === 'hero') dockObserver.observe(dock);
    return () => {
      observer.disconnect();
      dockObserver.disconnect();
      cancelled = true;
      scene?.dispose();
      sceneRef.current = null;
      setWebgl(undefined);
      setDrawn(false);
    };
  }, [variant]);

  const site = (ancestry[0]?.kind === 'farm' ? ancestry[0] : asset.kind === 'farm' ? asset : undefined)?.position;
  const layout = useMemo<Layout>(() => {
    const items: SceneItem[] = display.map((child) => ({
      id: child.id, kind: child.kind, ...child.position,
      state: isAffected(child.id) ? 'affected' : child.id === asset.id && peers.length ? 'current' : 'normal',
    }));
    const context = contextAssets(display, extent).map((item) => ({ id: item.id, kind: item.kind, ...item.position, state: 'muted' as const }));
    return {
      extent, site, items, context,
      insets: variant === 'hero' ? { ...insets, bottom: insets.bottom + dockHeight } : insets,
    };
    // Keyed by content: a new snapshot object with the same layout must not restart the camera flight.
  }, [JSON.stringify([display.map(({ id }) => id), extent, site, asset.id, selectedCase?.asset_id, affectedBlocks, attention, insets, dockHeight, variant])]);

  const loaded = webgl !== undefined;
  useEffect(() => {
    const scene = sceneRef.current;
    if (!scene || size.width < 2 || size.height < 2) return;
    scene.resize(size.width, size.height);
  }, [size, loaded]);

  const ready = size.width > 1 && size.height > 1;
  useEffect(() => {
    if (ready) sceneRef.current?.setLayout(layout);
  }, [layout, ready, loaded]);

  const dense = display.length > 16;
  const compact = size.width < 620;
  const hoveredPoints = hovered ? projections.get(hovered)?.points : undefined;

  return (
    <section className="farm-map" data-variant={variant} id="farm-map" aria-labelledby="map-title">
      <div className="farm-stage" ref={stageRef} data-webgl={webgl === undefined ? undefined : String(webgl && drawn)}
        data-kind={asset.kind} data-case-boundary={isAffectedAsset ? 'true' : undefined}>
        <div className="farm-stage-shade" aria-hidden="true" />
        <div className="map-north" aria-hidden="true"><Compass size={15} /> N</div>
        {display.length === 0 && <div className="map-terminal"><MapPinned size={26} />{asset.label}</div>}
        {display.map((child) => {
          const projection = projections.get(child.id);
          const active = child.id === asset.id;
          const affected = isAffected(child.id);
          const box = projection?.box;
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
              onPointerEnter={() => setHovered(child.id)}
              onPointerLeave={() => setHovered((current) => current === child.id ? undefined : current)}
              onFocus={() => setHovered(child.id)}
              onBlur={() => setHovered((current) => current === child.id ? undefined : current)}
              aria-label={`${child.label} · ${child.id}${affected ? ` · ${reason(child.id)}` : ''}`}
              data-affected={affected ? 'true' : undefined}
              aria-current={active ? 'location' : undefined}
              style={box ? {
                left: box.x, top: box.y, width: Math.max(box.width, 1), height: Math.max(box.height, 1),
                clipPath: `polygon(${projection.points.map(([x, y]) => `${(x - box.x).toFixed(1)}px ${(y - box.y).toFixed(1)}px`).join(', ')})`,
              } : { width: 0, height: 0 }}
            />
          );
        })}
        {hoveredPoints && <svg className="map-focus" aria-hidden="true" width={size.width} height={size.height}>
          <polygon points={hoveredPoints.map(([x, y]) => `${x},${y}`).join(' ')} />
        </svg>}
        <div className="map-pins" aria-hidden="true">
          {display.map((child) => {
            const projection = projections.get(child.id);
            if (!projection) return null;
            const affected = isAffected(child.id);
            const current = child.id === asset.id && peers.length > 0;
            if (dense && !affected && !current && hovered !== child.id) return null;
            const [x, y] = projection.anchor;
            if (x < 0 || y < 0 || x > size.width || y > size.height) return null;
            const state = affected ? 'affected' : current ? 'current' : PV_AREAS.has(child.kind) || child.kind === 'module' ? 'normal' : 'equipment';
            return <span key={child.id} className="map-pin" data-state={state} data-hover={hovered === child.id ? 'true' : undefined}
              style={{ transform: `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)` }}>
              <span className="map-pin-label">
                <i />{compact && (child.kind === 'block' || state === 'equipment') ? child.id : shortId(child)}
                {child.kind === 'block' && !compact && <small>{child.id}</small>}
                {affected && <small>{reason(child.id)}</small>}
              </span>
            </span>;
          })}
        </div>
      </div>
      <div className="map-dock" ref={dockRef}>
        <div className="map-dock-row">
          <h2 id="map-title">Farm map</h2>
          <nav className="breadcrumb" aria-label="Electrical path">
            {ancestry.map((parent) => (
              <span key={parent.id}>
                <a href={assetHref(parent.id, selectedCase?.id)} title={parent.id} onClick={(event) => {
                  if (recordedNavigation) { event.preventDefault(); navigate(parent.id); }
                }}>{parent.label}</a><ChevronRight size={12} aria-hidden="true" />
              </span>
            ))}
            {isAffectedAsset ? (
              <a className="scope-marker case-stage" href={recordedNavigation ? undefined : assetHref(asset.id, selectedCase.id)} aria-current="location">
                {asset.label} · {asset.id} · {caseStages[selectedCase.stage]}
              </a>
            ) : <span aria-current="page">{asset.label}</span>}
          </nav>
        </div>
        <div className="map-dock-row map-footer">
          {selectedCase && !isAffectedAsset && <span className="map-case-scope"><MapPinned size={14} />{selectedCase.asset_id} · {caseStages[selectedCase.stage]}</span>}
          <span className="legend"><span className="swatch" /> PV equipment{selectedCase && <><span className="swatch" data-state="affected" /> Case scope</>}
            {!selectedCase && attention && Object.keys(attention).length > 0 && <><span className="swatch" data-state="affected" /> Needs attention</>}
            {schematic && <span className="legend-note" title="The platform reports no positions, so rows follow the electrical hierarchy.">Schematic layout</span>}</span>
          {jump.length > 0 && (
            <label className="asset-jump">
              <Layers3 size={14} aria-hidden="true" />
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
      </div>
    </section>
  );
}
