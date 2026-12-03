import {
  ACESFilmicToneMapping, BoxGeometry, BufferGeometry, CanvasTexture, Color, DirectionalLight, Fog, Group,
  HemisphereLight, LineBasicMaterial, LineSegments, Material, Mesh, MeshPhysicalMaterial, MeshStandardMaterial,
  PCFShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, RepeatWrapping, Scene, SRGBColorSpace,
  Vector3, WebGLRenderer, EdgesGeometry, BackSide, MeshBasicMaterial, SphereGeometry, type Texture,
} from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

/** A footprint in farm schematic units: x grows east, y grows south. */
export type Rect = { x: number; y: number; width: number; height: number };
export type SceneState = 'normal' | 'affected' | 'current' | 'muted';
export type SceneItem = Rect & { id: string; kind: string; state: SceneState };
export type Insets = { top: number; right: number; bottom: number; left: number };
export type Layout = { extent: Rect; site?: Rect; items: SceneItem[]; context: SceneItem[]; insets: Insets };
export type Projection = { points: [number, number][]; box: Rect; anchor: [number, number] };

const PV_KINDS = new Set(['block', 'inverter', 'mppt', 'string', 'module']);
const MODULE_PITCH = 0.4;
const MODULE_GAP = 0.1; // share of a pitch left as a gap between modules
const ROW_DEPTH = 2.25;
const ROW_PITCH = 2.5;
const TILT = (12 * Math.PI) / 180;
const PANEL_BASE = 0.42; // height of the south (low) edge
const PANEL_MID = PANEL_BASE + Math.sin(TILT) * ROW_DEPTH / 2;
const PITCH = (44 * Math.PI) / 180; // camera elevation
const YAW = (-13 * Math.PI) / 180;

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);

type Pose = { target: Vector3; distance: number; offsetX: number; offsetY: number };

/** A dusk sky with a bright horizon band and soft boxes, so glass panels carry long reflections. */
function skyEnvironment() {
  const canvas = document.createElement('canvas');
  canvas.width = 16;
  canvas.height = 256;
  const g = canvas.getContext('2d')!;
  const gradient = g.createLinearGradient(0, 0, 0, 256);
  // v = 0.5 - elevation / 180. Panels tilted toward the oblique camera reflect sky 55-80 degrees up.
  gradient.addColorStop(0, '#202733');
  gradient.addColorStop(0.07, '#aeb9c6');
  gradient.addColorStop(0.11, '#e8edf3');
  gradient.addColorStop(0.17, '#6c7786');
  gradient.addColorStop(0.26, '#1a212c');
  gradient.addColorStop(0.5, '#0e1013');
  gradient.addColorStop(1, '#040405');
  g.fillStyle = gradient;
  g.fillRect(0, 0, 16, 256);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  const scene = new Scene();
  const dome = new Mesh(new SphereGeometry(50, 32, 32), new MeshBasicMaterial({ map: texture, side: BackSide }));
  scene.add(dome);
  const softbox = new MeshBasicMaterial({ color: new Color(6, 6, 6) });
  for (const [x, y, z, w, h] of [[-10, 40, -18, 26, 5], [12, 37, -21, 9, 9], [-24, 30, 10, 12, 4]] as const) {
    const panel = new Mesh(new PlaneGeometry(w, h), softbox);
    panel.position.set(x, y, z);
    panel.lookAt(0, 0, 0);
    scene.add(panel);
  }
  return {
    scene,
    dispose() {
      texture.dispose();
      scene.traverse((node) => {
        if (node instanceof Mesh) { node.geometry.dispose(); (node.material as Material).dispose(); }
      });
    },
  };
}

/** Draw one module pitch: an aluminium frame, two columns of cells and a dark gap. */
function moduleTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 512;
  const g = canvas.getContext('2d')!;
  g.fillStyle = '#030405';
  g.fillRect(0, 0, 128, 512);
  const w = Math.round(128 * (1 - MODULE_GAP));
  g.fillStyle = '#4b535e';
  g.fillRect(0, 0, w, 512);
  const inset = 4;
  const cols = 2;
  const rows = 12;
  const cw = (w - inset * 2) / cols;
  const ch = (512 - inset * 2) / rows;
  for (let c = 0; c < cols; c++) {
    for (let r = 0; r < rows; r++) {
      const x = inset + c * cw;
      const y = inset + r * ch;
      const gradient = g.createLinearGradient(x, y, x + cw, y + ch);
      gradient.addColorStop(0, '#111722');
      gradient.addColorStop(1, '#080b11');
      g.fillStyle = gradient;
      g.fillRect(x + 1.5, y + 1.5, cw - 3, ch - 3);
      g.fillStyle = 'rgba(150, 165, 185, 0.12)';
      g.fillRect(x + cw / 3, y + 1, 1, ch - 2);
      g.fillRect(x + (2 * cw) / 3, y + 1, 1, ch - 2);
    }
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = RepeatWrapping;
  texture.anisotropy = 8;
  return texture;
}

function groundTexture(color: string, speckle: string, size = 256) {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const g = canvas.getContext('2d')!;
  g.fillStyle = color;
  g.fillRect(0, 0, size, size);
  let seed = 7;
  const random = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < size * size * 0.06; i++) {
    g.fillStyle = speckle;
    g.globalAlpha = random() * 0.5;
    g.fillRect(random() * size, random() * size, 1, 1);
  }
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.wrapS = RepeatWrapping;
  texture.wrapT = RepeatWrapping;
  return texture;
}

/** One tilted panel surface whose texture repeats once per module pitch. */
function panelStrip(x: number, y: number, width: number, modules: number, uSpan = 1) {
  const geometry = new PlaneGeometry(width, ROW_DEPTH);
  const uv = geometry.getAttribute('uv');
  for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * modules * uSpan);
  geometry.rotateX(-Math.PI / 2 + TILT);
  geometry.translate(x + width / 2, PANEL_MID, y + ROW_DEPTH / 2);
  return geometry;
}

/** Fill a footprint with rows of fixed-tilt tables on the farm's module grid. */
function fillRows(rect: Rect) {
  const strips: BufferGeometry[] = [];
  const inset = Math.min(0.5, rect.width * 0.04, rect.height * 0.04);
  const usable = rect.width - inset * 2;
  const modules = Math.max(1, Math.floor(usable / MODULE_PITCH));
  const width = modules * MODULE_PITCH;
  const left = rect.x + (rect.width - width) / 2;
  for (let y = rect.y + inset; y + ROW_DEPTH <= rect.y + rect.height - inset * 0.5 + 1e-6; y += ROW_PITCH) {
    strips.push(panelStrip(left, y, width, modules));
  }
  if (!strips.length && rect.height > 0.2) {
    strips.push(panelStrip(left, rect.y + inset * 0.5, width, modules));
  }
  return strips;
}

function rectEdges(rect: Rect, height: number, pad = 0) {
  const geometry = new EdgesGeometry(new BoxGeometry(rect.width + pad * 2, 0.0001, rect.height + pad * 2));
  geometry.translate(rect.x + rect.width / 2, height, rect.y + rect.height / 2);
  return geometry;
}

/**
 * A physically lit, oblique view of the farm. The camera frames the current
 * extent; DOM overlays receive projected footprints so links stay accessible.
 */
/** Probe without three.js, so a refused software context does not log an error. */
function acceleratedWebgl() {
  const gl = document.createElement('canvas').getContext('webgl2', { failIfMajorPerformanceCaveat: true });
  gl?.getExtension('WEBGL_lose_context')?.loseContext();
  return !!gl;
}

export class FarmScene {
  readonly webgl: boolean;
  onProject: (projections: Map<string, Projection>) => void = () => undefined;
  /** Called once, after the first 3D frame is on screen. */
  onFirstFrame: () => void = () => undefined;
  private drawn = false;
  private renderer?: WebGLRenderer;
  private scene = new Scene();
  private camera = new PerspectiveCamera(30, 1, 0.5, 4000);
  private sun = new DirectionalLight('#fff3df', 2.6);
  private content = new Group();
  private width = 1;
  private height = 1;
  private layout?: Layout;
  private pose?: Pose;
  private animation?: { from: Pose; to: Pose; start: number; duration: number };
  private frame = 0;
  private shaders: 'pending' | 'compiling' | 'ready' = 'pending';
  private disposed = false;
  private disposables: { dispose: () => void }[] = [];
  private materials: Record<string, Material> = {};
  private textures: Texture[] = [];

  constructor(private host: HTMLElement, private reducedMotion: boolean) {
    try {
      if (!acceleratedWebgl()) throw new Error('No accelerated WebGL');
      // A software renderer would stall the whole workspace for seconds per frame. Refuse it and
      // let the accessible flat map stand in.
      const renderer = new WebGLRenderer({
        antialias: true, alpha: false, powerPreference: 'high-performance', failIfMajorPerformanceCaveat: true,
      });
      if (!renderer.getContext()) throw new Error('WebGL unavailable');
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.outputColorSpace = SRGBColorSpace;
      renderer.toneMapping = ACESFilmicToneMapping;
      renderer.toneMappingExposure = 0.95;
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = PCFShadowMap;
      renderer.setClearColor('#07080a');
      renderer.domElement.setAttribute('aria-hidden', 'true');
      renderer.domElement.className = 'farm-scene-canvas';
      host.prepend(renderer.domElement);
      this.renderer = renderer;
      const pmrem = new PMREMGenerator(renderer);
      const sky = skyEnvironment();
      const environment = pmrem.fromScene(sky.scene, 0.02).texture;
      sky.dispose();
      this.scene.environment = environment;
      this.disposables.push(environment, pmrem);
    } catch {
      this.renderer = undefined;
    }
    this.webgl = !!this.renderer;
    this.buildStage();
  }

  private buildStage() {
    const scene = this.scene;
    scene.background = new Color('#07080a');
    scene.fog = new Fog('#07080a', 200, 900);
    scene.add(new HemisphereLight('#a9bed6', '#050505', 0.35));
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.radius = 3;
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.02;
    scene.add(this.sun, this.sun.target, this.content);

    const panel = moduleTexture();
    const gravel = groundTexture('#121315', '#3a3c40');
    const soil = groundTexture('#0b0c0d', '#25272a');
    this.textures.push(panel, gravel, soil);
    // Every panel state shares one shader program; only uniforms differ, so highlights never recompile.
    const panelMaterial = (tint: string, emissive = '#000000', emissiveIntensity = 0) => new MeshPhysicalMaterial({
      map: panel, color: tint, roughness: 0.24, metalness: 0.25, clearcoat: 1, clearcoatRoughness: 0.04,
      envMapIntensity: 1.25, emissive, emissiveIntensity, emissiveMap: panel,
    });
    this.materials = {
      normal: panelMaterial('#ffffff'),
      affected: panelMaterial('#ffbe55', '#f59e0b', 0.55),
      current: panelMaterial('#e6fff0', '#3ddc84', 0.22),
      muted: panelMaterial('#6b7078'),
      equipment: new MeshStandardMaterial({ color: '#2a2d33', roughness: 0.55, metalness: 0.6, envMapIntensity: 0.6 }),
      equipmentTop: new MeshStandardMaterial({ color: '#3a3e45', roughness: 0.4, metalness: 0.7 }),
      led: new MeshStandardMaterial({ color: '#3ddc84', emissive: '#3ddc84', emissiveIntensity: 2.2 }),
      ground: new MeshStandardMaterial({ map: soil, roughness: 1, metalness: 0 }),
      site: new MeshStandardMaterial({ map: gravel, roughness: 0.95, metalness: 0 }),
      edgeNormal: new LineBasicMaterial({ color: '#6f7783', transparent: true, opacity: 0.35 }),
      edgeAffected: new LineBasicMaterial({ color: '#f5b13d' }),
      edgeCurrent: new LineBasicMaterial({ color: '#ffffff' }),
      fence: new LineBasicMaterial({ color: '#4a4e55', transparent: true, opacity: 0.6 }),
    };
    for (const material of Object.values(this.materials)) this.disposables.push(material);
  }

  resize(width: number, height: number) {
    if (width < 2 || height < 2) return;
    this.width = width;
    this.height = height;
    this.renderer?.setSize(width, height, false);
    if (this.layout) {
      this.pose = this.fit(this.layout);
      this.animation = undefined;
    }
    this.invalidate();
  }

  setLayout(layout: Layout) {
    const previous = this.layout;
    this.layout = layout;
    this.rebuild(layout);
    const target = this.fit(layout);
    if (this.pose && previous && !this.reducedMotion && this.renderer) {
      this.animation = { from: { ...this.pose, target: this.pose.target.clone() }, to: target, start: performance.now(), duration: 720 };
    } else {
      this.pose = target;
      this.animation = undefined;
    }
    this.invalidate();
  }

  private clearContent() {
    for (const child of this.content.children.slice()) {
      this.content.remove(child);
      child.traverse((node) => {
        if (node instanceof Mesh || node instanceof LineSegments) node.geometry.dispose();
      });
    }
  }

  private rebuild(layout: Layout) {
    this.clearContent();
    const { extent, site, items, context } = layout;
    const span = Math.max(extent.width, extent.height);
    const groundSize = Math.max(span * 40, 4000);
    const ground = new Mesh(new PlaneGeometry(groundSize, groundSize), this.materials.ground);
    const repeat = groundSize / Math.max(span * 0.35, 1);
    (this.materials.ground as MeshStandardMaterial).map?.repeat.set(repeat, repeat);
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(extent.x + extent.width / 2, -0.02, extent.y + extent.height / 2);
    ground.receiveShadow = true;
    this.content.add(ground);

    if (site) {
      const pad = new Mesh(new PlaneGeometry(site.width, site.height), this.materials.site);
      (this.materials.site as MeshStandardMaterial).map?.repeat.set(site.width / 18, site.height / 18);
      pad.rotation.x = -Math.PI / 2;
      pad.position.set(site.x + site.width / 2, 0, site.y + site.height / 2);
      pad.receiveShadow = true;
      this.content.add(pad, new LineSegments(rectEdges(site, 0.02, -1.2), this.materials.fence));
    }

    const groups: Record<SceneState, BufferGeometry[]> = { normal: [], affected: [], current: [], muted: [] };
    const edges: Record<'edgeNormal' | 'edgeAffected' | 'edgeCurrent', BufferGeometry[]> = { edgeNormal: [], edgeAffected: [], edgeCurrent: [] };
    for (const item of [...context.map((entry) => ({ ...entry, state: 'muted' as const })), ...items]) {
      if (item.kind === 'module') {
        groups[item.state].push(panelStrip(item.x, item.y, item.width, 1, 1 - MODULE_GAP));
      } else if (PV_KINDS.has(item.kind)) {
        groups[item.state].push(...fillRows(item));
      } else {
        this.addEquipment(item);
      }
      if (item.state === 'muted') continue;
      const edgeKey: keyof typeof edges = item.state === 'affected' ? 'edgeAffected' : item.state === 'current' ? 'edgeCurrent' : 'edgeNormal';
      const height = PV_KINDS.has(item.kind) ? PANEL_BASE + Math.sin(TILT) * ROW_DEPTH + 0.05 : this.equipmentHeight(item) + 0.05;
      if (item.kind !== 'module' || item.state !== 'normal') edges[edgeKey].push(rectEdges(item, height, item.kind === 'module' ? 0.02 : 0.15));
    }
    for (const [state, geometries] of Object.entries(groups)) {
      if (!geometries.length) continue;
      const merged = mergeGeometries(geometries);
      geometries.forEach((geometry) => geometry.dispose());
      const mesh = new Mesh(merged, this.materials[state]);
      mesh.castShadow = state !== 'muted';
      mesh.receiveShadow = true;
      this.content.add(mesh);
    }
    for (const [key, geometries] of Object.entries(edges)) {
      if (!geometries.length) continue;
      const merged = mergeGeometries(geometries);
      geometries.forEach((geometry) => geometry.dispose());
      this.content.add(new LineSegments(merged, this.materials[key]));
    }
    this.placeSun(extent);
  }

  private equipmentHeight(item: Rect & { kind: string }) {
    const scale = Math.min(item.width, item.height);
    return item.kind === 'weather_station' ? Math.max(scale * 1.6, 1.4) : Math.min(Math.max(scale * 0.42, 0.8), 3.6);
  }

  private addEquipment(item: SceneItem) {
    const height = this.equipmentHeight(item);
    const body = new Mesh(new BoxGeometry(item.width, height, item.height), this.materials.equipment);
    body.position.set(item.x + item.width / 2, height / 2, item.y + item.height / 2);
    body.castShadow = true;
    body.receiveShadow = true;
    const roof = new Mesh(new BoxGeometry(item.width * 1.02, height * 0.06, item.height * 1.04), this.materials.equipmentTop);
    roof.position.set(body.position.x, height, body.position.z);
    roof.castShadow = true;
    const ledWidth = Math.min(item.width * 0.6, 6);
    const led = new Mesh(new BoxGeometry(ledWidth, Math.max(height * 0.05, 0.05), 0.04), this.materials.led);
    led.position.set(body.position.x, height * 0.72, item.y + item.height + 0.03);
    this.content.add(body, roof, led);
  }

  private placeSun(extent: Rect) {
    const span = Math.max(extent.width, extent.height);
    const center = new Vector3(extent.x + extent.width / 2, 0, extent.y + extent.height / 2);
    this.sun.position.copy(center).add(new Vector3(-0.55, 1, 0.75).normalize().multiplyScalar(span * 2));
    this.sun.target.position.copy(center);
    const shadow = this.sun.shadow.camera;
    const half = span * 0.85;
    shadow.left = -half;
    shadow.right = half;
    shadow.top = half;
    shadow.bottom = -half;
    shadow.near = span * 0.5;
    shadow.far = span * 4;
    shadow.updateProjectionMatrix();
    this.sun.shadow.normalBias = span * 0.0004;
    const fog = this.scene.fog as Fog;
    fog.near = span * 2.2;
    fog.far = span * 6;
  }

  /** Find the camera distance and screen offset that frame the extent inside the safe area. */
  private fit({ extent, insets }: Layout): Pose {
    const target = new Vector3(extent.x + extent.width / 2, 0, extent.y + extent.height / 2);
    const safeWidth = Math.max(this.width - insets.left - insets.right, this.width * 0.35);
    const safeHeight = Math.max(this.height - insets.top - insets.bottom, this.height * 0.35);
    const corners = [
      [extent.x, extent.y], [extent.x + extent.width, extent.y],
      [extent.x, extent.y + extent.height], [extent.x + extent.width, extent.y + extent.height],
    ].map(([x, z]) => new Vector3(x, PANEL_MID, z));
    const measure = (distance: number) => {
      this.applyPose({ target, distance, offsetX: 0, offsetY: 0 });
      let minX = Infinity; let maxX = -Infinity; let minY = Infinity; let maxY = -Infinity;
      for (const corner of corners) {
        const [x, y] = this.toScreen(corner);
        minX = Math.min(minX, x); maxX = Math.max(maxX, x);
        minY = Math.min(minY, y); maxY = Math.max(maxY, y);
      }
      return { minX, maxX, minY, maxY };
    };
    let low = 1;
    let high = 20000;
    for (let i = 0; i < 40; i++) {
      const mid = (low + high) / 2;
      const box = measure(mid);
      if (box.maxX - box.minX > safeWidth || box.maxY - box.minY > safeHeight) low = mid;
      else high = mid;
    }
    const box = measure(high);
    const offsetX = (box.minX + box.maxX) / 2 - (insets.left + safeWidth / 2);
    const offsetY = (box.minY + box.maxY) / 2 - (insets.top + safeHeight / 2);
    return { target, distance: high, offsetX, offsetY };
  }

  private applyPose({ target, distance, offsetX, offsetY }: Pose) {
    const camera = this.camera;
    camera.aspect = this.width / this.height;
    const direction = new Vector3(Math.sin(YAW) * Math.cos(PITCH), Math.sin(PITCH), Math.cos(YAW) * Math.cos(PITCH));
    camera.position.copy(target).addScaledVector(direction, distance);
    camera.near = Math.max(distance * 0.05, 0.05);
    camera.far = distance * 12;
    camera.lookAt(target);
    camera.setViewOffset(this.width, this.height, offsetX, offsetY, this.width, this.height);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
  }

  private toScreen(point: Vector3): [number, number] {
    const ndc = point.clone().project(this.camera);
    return [(ndc.x + 1) / 2 * this.width, (1 - ndc.y) / 2 * this.height];
  }

  private project() {
    const projections = new Map<string, Projection>();
    for (const item of this.layout?.items ?? []) {
      const top = PV_KINDS.has(item.kind) ? PANEL_MID : this.equipmentHeight(item);
      const points = [
        [item.x, item.y], [item.x + item.width, item.y],
        [item.x + item.width, item.y + item.height], [item.x, item.y + item.height],
      ].map(([x, z]) => this.toScreen(new Vector3(x, top, z)));
      const xs = points.map(([x]) => x);
      const ys = points.map(([, y]) => y);
      const box = { x: Math.min(...xs), y: Math.min(...ys), width: Math.max(...xs) - Math.min(...xs), height: Math.max(...ys) - Math.min(...ys) };
      const anchor = this.toScreen(new Vector3(item.x + item.width / 2, top, item.y + item.height / 2));
      projections.set(item.id, { points, box, anchor });
    }
    this.onProject(projections);
  }

  invalidate() {
    if (this.frame) return;
    this.frame = requestAnimationFrame((time) => {
      this.frame = 0;
      this.draw(time);
    });
  }

  private draw(time: number) {
    if (!this.layout || !this.pose) return;
    if (this.animation) {
      const { from, to, start, duration } = this.animation;
      const t = Math.min(1, (time - start) / duration);
      const k = ease(t);
      this.pose = {
        target: from.target.clone().lerp(to.target, k),
        distance: Math.exp(Math.log(from.distance) + (Math.log(to.distance) - Math.log(from.distance)) * k),
        offsetX: from.offsetX + (to.offsetX - from.offsetX) * k,
        offsetY: from.offsetY + (to.offsetY - from.offsetY) * k,
      };
      if (t >= 1) this.animation = undefined;
    }
    this.applyPose(this.pose);
    // Links and pins follow the camera even before the first frame can be drawn.
    this.project();
    if (this.shaders === 'ready' && this.renderer) {
      this.renderer.render(this.scene, this.camera);
      if (!this.drawn) {
        this.drawn = true;
        this.onFirstFrame();
      }
    } else this.compileShaders();
    if (this.animation) this.invalidate();
  }

  /** Compile programs off the main thread where the driver allows, so first paint never blocks input. */
  private compileShaders() {
    const renderer = this.renderer;
    if (!renderer || this.shaders !== 'pending') return;
    this.shaders = 'compiling';
    const finish = () => {
      if (this.disposed) return;
      this.shaders = 'ready';
      this.invalidate();
    };
    renderer.compileAsync(this.scene, this.camera).then(finish, finish);
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.frame);
    this.clearContent();
    this.disposables.forEach((item) => item.dispose());
    this.textures.forEach((texture) => texture.dispose());
    this.renderer?.dispose();
    this.renderer?.domElement.remove();
  }
}

