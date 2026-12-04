import {panelTexture,panelGeometry,frameGeometry,panelMaterial} from './pv-module.js';
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { Sky } from 'three/addons/objects/Sky.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { clone as cloneSkinned } from 'three/addons/utils/SkeletonUtils.js';

const V3 = THREE.Vector3;
const $ = (id) => document.getElementById(id);
let seed = 7;
const rnd = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };

/* ---------------- renderer / scene ---------------- */
const host = $('scene');
const renderer = new THREE.WebGLRenderer({ antialias: true });
const PR = Math.min(window.devicePixelRatio, 1.35);
renderer.setPixelRatio(PR);
renderer.setSize(host.clientWidth, host.clientHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.shadowMap.autoUpdate = false;   // the sun never moves: redraw shadows only a few times a second (see frame loop)
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 0.85;
host.appendChild(renderer.domElement);
const canvas = renderer.domElement;

const scene = new THREE.Scene();
const SUN_DIR = new V3().setFromSphericalCoords(1, THREE.MathUtils.degToRad(66), THREE.MathUtils.degToRad(70));
const sky = new Sky();
sky.scale.setScalar(1500);
{
  const u = sky.material.uniforms;
  u.turbidity.value = 6; u.rayleigh.value = 2.2; u.mieCoefficient.value = 0.006; u.mieDirectionalG.value = 0.86;
  u.sunPosition.value.copy(SUN_DIR);
}
scene.add(sky);
scene.fog = new THREE.FogExp2(0xd8ccb2, 0.0026);
const pmrem = new THREE.PMREMGenerator(renderer);
{
  const envScene = new THREE.Scene();
  envScene.add(sky.clone());
  const g = new THREE.Mesh(new THREE.CircleGeometry(400, 32), new THREE.MeshBasicMaterial({ color: 0x5e8a3e }));
  g.rotation.x = -Math.PI / 2; g.position.y = -2; envScene.add(g);
  scene.environment = pmrem.fromScene(envScene, 0.02).texture;
}
scene.environmentIntensity = 0.12;

const camera = new THREE.PerspectiveCamera(34, host.clientWidth / host.clientHeight, 0.5, 2000);
const HOME_T = new V3(0, 0, -6);
const HOME_P = new V3().setFromSphericalCoords(150, THREE.MathUtils.degToRad(61), THREE.MathUtils.degToRad(-24))   // a person's-eye three-quarter view of the whole farm, not a high bird's-eye.add(HOME_T);
camera.position.copy(HOME_P);
const controls = new OrbitControls(camera, canvas);
controls.target.copy(HOME_T);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 5;
controls.maxDistance = 190;
controls.maxPolarAngle = 1.38;
controls.update();

const hemi = new THREE.HemisphereLight(0xb9cfe6, 0x5b5636, 0.55);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffedca, 3.3);
sun.position.copy(SUN_DIR).multiplyScalar(160);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
Object.assign(sun.shadow.camera, { left: -105, right: 105, top: 95, bottom: -95, near: 10, far: 400 });
sun.shadow.radius = 3;
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.03;

/* Weather: 0 = clear, 1 = heavy cloud cover. The dashboard sets the target from irradiance; the scene eases towards it. */
const CLEAR = {
  exposure: 0.85, sun: 3.3, hemi: 0.55, env: 0.12, fogDensity: 0.0026,
  fog: new THREE.Color(0xd8ccb2), hemiSky: new THREE.Color(0xb9cfe6), sunColor: new THREE.Color(0xffedca),
  turbidity: 6, rayleigh: 2.2, mie: 0.006,
};
const CLOUDY = {
  exposure: 0.5, sun: 1.25, hemi: 0.42, env: 0.06, fogDensity: 0.0046,
  fog: new THREE.Color(0x7d858c), hemiSky: new THREE.Color(0x8e99a3), sunColor: new THREE.Color(0xc9d2dc),
  turbidity: 20, rayleigh: 0.5, mie: 0.035,
};
const weather = { now: 0, want: 0 };
// Cloud layer: invisible to the camera, but its blobs cast moving shadows across the farm.
const cloudTex = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 512; const g = c.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, 512, 512);
  let seed = 11; const r = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let i = 0; i < 70; i++) {
    const x = r() * 512, y = r() * 512, rad = 30 + r() * 70;
    for (const [dx, dy] of [[0, 0], [512, 0], [-512, 0], [0, 512], [0, -512]]) {
      const gr = g.createRadialGradient(x + dx, y + dy, 0, x + dx, y + dy, rad);
      gr.addColorStop(0, 'rgba(255,255,255,0.9)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = gr; g.beginPath(); g.arc(x + dx, y + dy, rad, 0, Math.PI * 2); g.fill();
    }
  }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(2, 2); return t;
})();
const cloudLayer = new THREE.Mesh(new THREE.PlaneGeometry(520, 520).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false, transparent: true, opacity: 0 }));
cloudLayer.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, alphaMap: cloudTex, alphaTest: 0.55 });
cloudLayer.position.y = 14; cloudLayer.castShadow = true; cloudLayer.visible = false; cloudLayer.renderOrder = -1;
scene.add(cloudLayer);
function applyWeather(dt) {
  weather.now += (weather.want - weather.now) * (1 - Math.exp(-dt * 1.6));
  const k = weather.now, mix = (a, b) => a + (b - a) * k;
  renderer.toneMappingExposure = mix(CLEAR.exposure, CLOUDY.exposure);
  sun.intensity = mix(CLEAR.sun, CLOUDY.sun); sun.color.copy(CLEAR.sunColor).lerp(CLOUDY.sunColor, k);
  hemi.intensity = mix(CLEAR.hemi, CLOUDY.hemi); hemi.color.copy(CLEAR.hemiSky).lerp(CLOUDY.hemiSky, k);
  scene.environmentIntensity = mix(CLEAR.env, CLOUDY.env);
  scene.fog.color.copy(CLEAR.fog).lerp(CLOUDY.fog, k); scene.fog.density = mix(CLEAR.fogDensity, CLOUDY.fogDensity);
  const u = sky.material.uniforms;
  u.turbidity.value = mix(CLEAR.turbidity, CLOUDY.turbidity); u.rayleigh.value = mix(CLEAR.rayleigh, CLOUDY.rayleigh); u.mieCoefficient.value = mix(CLEAR.mie, CLOUDY.mie);
  cloudLayer.visible = k > 0.05;
  cloudTex.offset.x += dt * 0.004; cloudTex.offset.y += dt * 0.0015;
  cloudLayer.customDepthMaterial.alphaTest = 1 - 0.5 * k;   // more cloud cover as it darkens
}
scene.add(sun);

const std = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.85, metalness: 0, ...o });
function mesh(geo, mat, x = 0, y = 0, z = 0, parent = scene, cast = true) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z); m.castShadow = cast; m.receiveShadow = true;
  parent.add(m); return m;
}

/* ---------------- ground ---------------- */
const DETAIL_MEAN = { value: new THREE.Vector3(0.12, 0.17, 0.05) };
const DETAIL_TEX = (() => {
  const img = new Image();
  const t = new THREE.Texture(img);
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16;
  img.onload = () => {
    t.needsUpdate = true;
    const c = document.createElement('canvas'); c.width = c.height = 16;
    const g = c.getContext('2d'); g.drawImage(img, 0, 0, 16, 16);
    const d = g.getImageData(0, 0, 16, 16).data; let r = 0, gg = 0, b = 0;
    for (let i = 0; i < d.length; i += 4) { r += d[i]; gg += d[i + 1]; b += d[i + 2]; }
    const n = d.length / 4, col = new THREE.Color(r / n / 255, gg / n / 255, b / n / 255).convertSRGBToLinear();
    DETAIL_MEAN.value.set(col.r, col.g, col.b);
  };
  img.src = window.__GRASS_URI || '';
  return t;
})();
{
  const geo = new THREE.PlaneGeometry(460, 380, 140, 110);
  geo.rotateX(-Math.PI / 2);
  const p = geo.attributes.position;
  const col = new Float32Array(p.count * 3);
  const c = new THREE.Color();
  const n = (x, z) => Math.sin(x * 0.09) * 0.5 + Math.sin(z * 0.11 + 1.3) * 0.5 + Math.sin((x + z) * 0.05) * 0.6 + Math.sin(x * 0.31 - z * 0.27) * 0.18;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), z = p.getZ(i);
    const d = Math.max(Math.abs(x) - 82, -56 - z, z - 48, 0);
    const nz = n(x, z);
    p.setY(i, d > 0 ? Math.min(d * 0.05, 4.5) * (0.7 + 0.3 * nz) : 0);
    if (d > 0) { const f = Math.min(1, d / 60); c.setRGB(0.86 - f * 0.18 + nz * 0.04, 0.9 - f * 0.12 + nz * 0.03, 0.74 - f * 0.1); }
    else c.setRGB(1, 1, 1);
    col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
  }
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.computeVertexNormals();
  const W = 2048, Hh = 1692;
  const cv = document.createElement('canvas'); cv.width = W; cv.height = Hh;
  const x2 = cv.getContext('2d');
  const PX = (x) => ((x + 230) / 460) * W, PZ = (z) => ((z + 190) / 380) * Hh;
  x2.fillStyle = '#6f8a3e'; x2.fillRect(0, 0, W, Hh);
  for (let i = 0; i < 60000; i++) {
    const r = rnd();
    x2.fillStyle = r < 0.33 ? 'rgba(128,140,74,0.5)' : r < 0.66 ? 'rgba(82,96,46,0.55)' : 'rgba(150,146,92,0.35)';
    x2.fillRect(rnd() * W, rnd() * Hh, 1 + rnd() * 3, 1 + rnd() * 3);
  }
  for (let x = -80, k = 0; x < 80; x += 5, k++) { if (k % 2) { x2.fillStyle = 'rgba(255,240,200,0.035)'; x2.fillRect(PX(x), PZ(-52), PX(x + 5) - PX(x), PZ(44) - PZ(-52)); } }
  for (let i = 0; i < 6; i++) for (const bx of [-47.5, 12.2]) { x2.fillStyle = 'rgba(60,70,40,0.0)'; x2.fillRect(PX(bx), PZ(-36 + i * 8.4 - 2.4), PX(bx + 35.4) - PX(bx), PZ(2.6) - PZ(-2.4)); }
  x2.fillStyle = 'rgba(160,150,128,0.5)';
  x2.fillRect(PX(-79), PZ(10), PX(79) - PX(-79), PZ(16) - PZ(10));
  x2.fillRect(PX(-2.8), PZ(-45), PX(2.8) - PX(-2.8), PZ(12) - PZ(-45));
  for (const [x, z, rx, rz] of [[-42, 30, 9, 4], [44, 24, 7, 6], [-12, 26, 12, 4]]) { x2.beginPath(); x2.ellipse(PX(x), PZ(z), PX(rx) - PX(0), PZ(rz) - PZ(0), 0, 0, Math.PI * 2); x2.fillStyle = 'rgba(168,140,98,0.28)'; x2.fill(); }
  const gt = new THREE.CanvasTexture(cv); gt.colorSpace = THREE.SRGBColorSpace; gt.anisotropy = 8;
  const groundMat = new THREE.MeshStandardMaterial({ map: gt, vertexColors: true, roughness: 1 });
  groundMat.onBeforeCompile = (sh) => {
    sh.uniforms.detailMap = { value: DETAIL_TEX }; sh.uniforms.detailMean = DETAIL_MEAN;
    sh.fragmentShader = 'uniform sampler2D detailMap; uniform vec3 detailMean;\n' + sh.fragmentShader.replace('#include <map_fragment>',
      '#include <map_fragment>\n vec3 dt1 = texture2D(detailMap, vMapUv * 115.0).rgb; vec3 dt2 = texture2D(detailMap, vMapUv * 19.0).rgb;\n diffuseColor.rgb *= mix(vec3(1.0), (dt1 * 0.7 + dt2 * 0.3) / detailMean, 0.85);');
  };
  const g = new THREE.Mesh(geo, groundMat);
  g.receiveShadow = true;
  scene.add(g);
}

/* roads (laterite) */
const GRAVEL = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = '#9a9080'; g.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 26000; i++) {
    const v = 110 + rnd() * 90, w = 1 + rnd() * 3.2;
    g.fillStyle = `rgba(${v + 8},${v},${v - 14},${0.5 + rnd() * 0.5})`;
    g.beginPath(); g.ellipse(rnd() * 512, rnd() * 512, w, w * (0.6 + rnd() * 0.4), rnd() * 3, 0, Math.PI * 2); g.fill();
  }
  for (let i = 0; i < 900; i++) { g.fillStyle = 'rgba(40,36,30,0.35)'; g.fillRect(rnd() * 512, rnd() * 512, 1.5, 1.5); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 16;
  return t;
})();
function road(cx, cz, w, d) {
  const t = GRAVEL.clone(); t.needsUpdate = true; t.repeat.set(w / 5, d / 5);
  mesh(new THREE.BoxGeometry(w, 0.06, d), new THREE.MeshStandardMaterial({ map: t, roughness: 0.95 }), cx, 0.03, cz, scene, false);
}
road(0, 13, 158, 5);
road(0, -16, 4.5, 58);
road(-42, 20, 4, 10);
road(44, 18.5, 4, 7);

/* fence */
{
  const posts = [];
  const X = 80, Z0 = -52, Z1 = 44;
  for (let x = -X; x <= X; x += 4) { posts.push([x, Z0]); posts.push([x, Z1]); }
  for (let z = Z0 + 4; z < Z1; z += 4) { posts.push([-X, z]); posts.push([X, z]); }
  const im = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.08, 0.08, 2.2, 6), std('#7d8893', { metalness: 0.5, roughness: 0.5 }), posts.length);
  const m4 = new THREE.Matrix4();
  posts.forEach((p, i) => { m4.makeTranslation(p[0], 1.1, p[1]); im.setMatrixAt(i, m4); });
  im.castShadow = true; scene.add(im);
  const pts = [];
  for (const h of [0.7, 1.4, 2.1]) {
    const c = [[-X, Z0], [X, Z0], [X, Z1], [-X, Z1], [-X, Z0]];
    for (let i = 0; i < 4; i++) { pts.push(new V3(c[i][0], h, c[i][1]), new V3(c[i + 1][0], h, c[i + 1][1])); }
  }
  scene.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: 0x8a96a3 })));
}

/* oil palms (instanced, alpha-cut fronds) */
const clouds = [];
{
  const leaf = document.createElement('canvas'); leaf.width = 128; leaf.height = 512;
  const g = leaf.getContext('2d');
  g.lineCap = 'round';
  g.fillStyle = 'rgba(62,96,40,0.85)';
  g.beginPath(); g.moveTo(64, 512);
  for (let y = 512; y >= 0; y -= 16) { const t = 1 - y / 512; g.lineTo(64 + 54 * Math.pow(Math.sin(Math.PI * Math.min(1, t * 1.05)), 0.8), y - 18); }
  for (let y = 0; y <= 512; y += 16) { const t = 1 - y / 512; g.lineTo(64 - 54 * Math.pow(Math.sin(Math.PI * Math.min(1, t * 1.05)), 0.8), y - 18); }
  g.closePath(); g.fill();
  for (let y = 500; y > 8; y -= 7) {
    const t = 1 - y / 512;
    const L = 60 * Math.pow(Math.sin(Math.PI * Math.min(1, t * 1.05)), 0.7) + 4;
    for (const s of [-1, 1]) {
      const sh = 0.75 + rnd() * 0.25;
      g.strokeStyle = `rgba(${Math.round(70 * sh)},${Math.round(112 * sh)},${Math.round(44 * sh)},1)`;
      g.lineWidth = 5 * (1 - t * 0.45);
      g.beginPath(); g.moveTo(64, y); g.quadraticCurveTo(64 + s * L * 0.5, y - 10, 64 + s * L, y - 26 - rnd() * 6); g.stroke();
    }
  }
  g.strokeStyle = '#6b6a3a'; g.lineWidth = 4; g.beginPath(); g.moveTo(64, 512); g.lineTo(64, 4); g.stroke();
  const leafTex = new THREE.CanvasTexture(leaf); leafTex.colorSpace = THREE.SRGBColorSpace; leafTex.anisotropy = 8;

  const bark = document.createElement('canvas'); bark.width = 64; bark.height = 256;
  const b = bark.getContext('2d');
  b.fillStyle = '#3f372e'; b.fillRect(0, 0, 64, 256);
  for (let y = 0; y < 256; y += 16) for (let x = (y / 16) % 2 ? 0 : 8; x < 64; x += 16) {
    b.fillStyle = `rgba(${70 + rnd() * 25},${60 + rnd() * 18},${46 + rnd() * 12},1)`;
    b.beginPath(); b.moveTo(x, y + 8); b.lineTo(x + 8, y); b.lineTo(x + 16, y + 8); b.lineTo(x + 8, y + 16); b.fill();
  }
  const barkTex = new THREE.CanvasTexture(bark); barkTex.colorSpace = THREE.SRGBColorSpace; barkTex.wrapS = barkTex.wrapT = THREE.RepeatWrapping; barkTex.repeat.set(2, 3);

  const fg = new THREE.PlaneGeometry(2.4, 5.4, 4, 16);
  fg.rotateX(-Math.PI / 2); fg.translate(0, 0, 2.7);
  const fp = fg.attributes.position;
  for (let i = 0; i < fp.count; i++) {
    const x = fp.getX(i), z = fp.getZ(i), t = z / 5.4;
    fp.setY(i, fp.getY(i) + t * 1.1 - t * t * 2.6 + Math.abs(x) * 0.32 * (1 - t * 0.6));
    fp.setX(i, x * (0.35 + 0.65 * Math.sin(Math.PI * Math.min(1, t * 1.1 + 0.08))));
  }
  fg.computeVertexNormals();
  const frondMat = new THREE.MeshStandardMaterial({ map: leafTex, alphaTest: 0.32, side: THREE.DoubleSide, roughness: 0.75, color: '#e6efd6' });
  const trunkGeo = new THREE.CylinderGeometry(0.3, 0.42, 1, 10, 4); trunkGeo.translate(0, 0.5, 0);
  const trunkMat = new THREE.MeshStandardMaterial({ map: barkTex, roughness: 0.95 });

  const spots = [];
  for (let x = -120; x <= 120; x += 10) for (let z = -66; z >= -124; z -= 9) spots.push([x + (rnd() - 0.5) * 1.5, z + (rnd() - 0.5) * 1.5]);
  for (let z = -46; z <= 44; z += 11) { spots.push([-94 - rnd() * 6, z]); spots.push([94 + rnd() * 6, z]); spots.push([-106 - rnd() * 6, z + 5]); spots.push([106 + rnd() * 6, z + 5]); }
  for (let x = -100; x <= 100; x += 13) if (Math.abs(x) > 8) spots.push([x + rnd() * 3, 58 + rnd() * 6]);
  const FR = 15;
  const trunks = new THREE.InstancedMesh(trunkGeo, trunkMat, spots.length);
  const fronds = new THREE.InstancedMesh(fg, frondMat, spots.length * FR);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), sc = new V3(), col = new THREE.Color();
  spots.forEach(([x, z], i) => {
    const h = 4.5 + rnd() * 3, w = 1.15 + rnd() * 0.3;
    const lean = new THREE.Euler((rnd() - 0.5) * 0.08, 0, (rnd() - 0.5) * 0.08);
    q.setFromEuler(lean);
    m4.compose(new V3(x, 0, z), q, new V3(w, h, w)); trunks.setMatrixAt(i, m4);
    const top = new V3(0, h, 0).applyEuler(lean).add(new V3(x, 0, z));
    for (let k = 0; k < FR; k++) {
      const ring = k % 3;
      e.set(-0.55 + ring * 0.32 + (rnd() - 0.5) * 0.15, (k / FR) * Math.PI * 2 + rnd() * 0.3, (rnd() - 0.5) * 0.25, 'YXZ');
      q.setFromEuler(e);
      const s = (0.85 + rnd() * 0.3) * (ring === 0 ? 0.85 : 1);
      m4.compose(top, q, sc.set(s, s, s));
      fronds.setMatrixAt(i * FR + k, m4);
      col.setRGB(0.85 + rnd() * 0.2, 0.9 + rnd() * 0.15, 0.8 + rnd() * 0.15);
      fronds.setColorAt(i * FR + k, col);
    }
  });
  trunks.castShadow = fronds.castShadow = true;
  trunks.receiveShadow = fronds.receiveShadow = true;
  scene.add(trunks, fronds);

  const bushMat = std('#3f5a2b', { roughness: 0.9 });
  const bushGeo = new THREE.SphereGeometry(1, 18, 12);
  for (const [x, z, s] of [[-52, 28, 1.2], [-50, 31, 0.9], [-31, 21, 1], [52, 28, 1.1], [57, 30, 0.8], [-60, 18, 1.3], [60, 16, 1]]) {
    for (let k = 0; k < 4; k++) {
      const r = s * (0.55 + rnd() * 0.4);
      const m = mesh(bushGeo, bushMat, x + (rnd() - 0.5) * s * 1.6, r * 0.75, z + (rnd() - 0.5) * s * 1.6);
      m.scale.set(r, r * 0.8, r);
    }
  }
}

/* grass blades, far hills */
const WIND = { value: 0 };
let GRASS = null;
{
  const pos = [], colr = [], idx = [];
  let base = 0;
  for (let b = 0; b < 9; b++) {
    const yaw = rnd() * Math.PI * 2, r = rnd() * 0.22, ox = Math.cos(yaw) * r, oz = Math.sin(yaw) * r;
    const h = 0.11 + rnd() * 0.2, w = 0.02 + rnd() * 0.012, lean = 0.03 + rnd() * 0.08, ry = rnd() * Math.PI * 2;
    const cy = Math.cos(ry), sy = Math.sin(ry);
    const pts = [[-w, 0], [w, 0], [-w * 0.65, 0.4], [w * 0.65, 0.4], [-w * 0.3, 0.75], [w * 0.3, 0.75], [0, 1]];
    for (const [px, t] of pts) {
      const lz = t * t * lean;
      pos.push(ox + px * cy + lz * sy, t * h, oz - px * sy + lz * cy);
      const k = t;
      colr.push(0.07 + k * 0.13, 0.13 + k * 0.22, 0.03 + k * 0.05);
    }
    idx.push(base, base + 1, base + 2, base + 1, base + 3, base + 2, base + 2, base + 3, base + 4, base + 3, base + 5, base + 4, base + 4, base + 5, base + 6);
    base += 7;
  }
  const bg = new THREE.BufferGeometry();
  bg.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  bg.setAttribute('color', new THREE.Float32BufferAttribute(colr, 3));
  bg.setAttribute('normal', new THREE.Float32BufferAttribute(new Array(pos.length).fill(0).map((_, i) => (i % 3 === 1 ? 1 : 0)), 3));
  bg.setIndex(idx);
  const grassMat = new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.85 });
  grassMat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = WIND;
    sh.vertexShader = 'uniform float uTime;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      vec3 ip = (instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
      float hh = position.y * position.y * 6.0;
      float gust = sin(uTime * 0.6 + ip.x * 0.05) * 0.5 + 0.5;
      transformed.x += sin(uTime * 1.9 + ip.x * 0.35 + ip.z * 0.22) * 0.035 * hh * (0.6 + gust);
      transformed.z += cos(uTime * 1.5 + ip.x * 0.18 + ip.z * 0.3) * 0.02 * hh;`);
  };
  const N = 6500;
  const grass = new THREE.InstancedMesh(bg, grassMat, N);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), col = new THREE.Color();
  let n = 0;
  while (n < N) {
    const x = (rnd() - 0.5) * 182, z = -60 + rnd() * 116;
    if (Math.abs(z - 13) < 2.8 || (Math.abs(x) < 2.4 && z < 13 && z > -45)) continue;
    if (x > -48.5 && x < -35.5 && z > 19.3 && z < 26.8) continue;
    if (Math.abs(z - 23) < 1.4 && x > -23.2 && x < -9.8) continue;
    if (Math.hypot(x - 44, z - 24) < 4.3) continue;
    if (Math.abs(x + 42) < 2.2 && z > 15 && z < 25) continue;
    if (Math.abs(x - 44) < 2.2 && z > 15 && z < 22) continue;
    const s = 0.8 + rnd() * 0.7;
    q.setFromAxisAngle(new V3(0, 1, 0), rnd() * 6.28);
    m4.compose(new V3(x, 0, z), q, new V3(s, s * (0.7 + rnd() * 0.8), s));
    grass.setMatrixAt(n, m4);
    const dry = rnd();
    col.setRGB(0.85 + rnd() * 0.3 + (dry > 0.95 ? 0.4 : 0), 0.85 + rnd() * 0.25 + (dry > 0.95 ? 0.2 : 0), 0.8 + rnd() * 0.2);
    grass.setColorAt(n, col);
    n++;
  }
  grass.receiveShadow = true;
  scene.add(grass);
  GRASS = grass;
  const hillMat = std('#6f8a76', { roughness: 1 });
  const hillGeo = new THREE.IcosahedronGeometry(1, 5);
  for (let i = 0; i < 18; i++) {
    const a = -Math.PI + (i / 17) * Math.PI;
    const r = 380 + rnd() * 120;
    const h = mesh(hillGeo, hillMat, Math.cos(a) * r, -8, Math.sin(a) * r - 40, scene, false);
    const w = 90 + rnd() * 80; h.scale.set(w, 35 + rnd() * 45, w * 0.7); h.rotation.y = rnd() * 3;
  }
}

/* ---------------- solar arrays ---------------- */
const TILT = 0.21, H = 1.7, COLS = 34, MW = 1.02;
const BLOCKS = [{ x0: -47.2, inv0: 1, invX: -11.4 }, { x0: 12.5, inv0: 7, invX: 11.4 }];
const rowZ = (i) => -36 + i * 8.4;
const panelTex = panelTexture(rnd);
const panelCount = 2 * 6 * COLS * 2;
const panels = new THREE.InstancedMesh(
  panelGeometry(),
  panelMaterial(panelTex),
  panelCount
);
const frames = new THREE.InstancedMesh(frameGeometry(), new THREE.MeshStandardMaterial({ color: '#c9ced6', metalness: 0.85, roughness: 0.3 }), panelCount);
frames.castShadow = true; frames.receiveShadow = true; scene.add(frames);
panels.castShadow = true; panels.receiveShadow = true;
scene.add(panels);
const CLEAN = new THREE.Color('#2b4662');
const INVERTERS = [];
{
  const dummy = new THREE.Object3D();
  let idx = 0;
  const railMat = std('#a7adb2', { metalness: 0.75, roughness: 0.42 });
  const postGeo = new THREE.BoxGeometry(0.12, 1, 0.09);
  const postPos = [];
  BLOCKS.forEach((b, bi) => {
    for (let i = 0; i < 6; i++) {
      const z = rowZ(i);
      for (let col = 0; col < COLS; col++) {
        const x = b.x0 + 0.51 + col * MW;
        for (const s of [-0.85, 0.85]) {
          dummy.position.set(x, H - s * Math.sin(TILT), z + s * Math.cos(TILT));
          dummy.rotation.set(TILT, 0, 0);
          dummy.updateMatrix();
          frames.setMatrixAt(idx, dummy.matrix);
          dummy.translateY(0.012); dummy.updateMatrix();
          panels.setMatrixAt(idx, dummy.matrix);
          panels.setColorAt(idx, CLEAN);
          idx++;
        }
      }
      const len = COLS * MW, cx = b.x0 + len / 2;
      mesh(new THREE.BoxGeometry(len, 0.07, 0.07), railMat, cx, 1.36, z + 1.2);
      mesh(new THREE.BoxGeometry(len, 0.07, 0.07), railMat, cx, 1.9, z - 1.2);
      for (let x = b.x0 + 1; x < b.x0 + len; x += 4.3) { postPos.push([x, z + 1.2, 1.36]); postPos.push([x, z - 1.2, 1.9]); }
      // inverter
      const inv = new THREE.Group(); inv.position.set(b.invX, 0, z + 1.5); scene.add(inv);
      mesh(new RoundedBoxGeometry(0.95, 1.25, 0.5, 2, 0.06), std('#eef1f4', { roughness: 0.5 }), 0, 0.95, 0, inv);
      mesh(new THREE.BoxGeometry(0.1, 0.35, 0.1), std('#8a949e'), 0, 0.17, 0, inv);
      const led = mesh(new THREE.SphereGeometry(0.06, 10, 8), new THREE.MeshBasicMaterial({ color: 0x35d07f }), 0.3, 1.38, 0.26, inv, false);
      inv.userData = { id: b.inv0 + i, led };
      INVERTERS.push(inv);
    }
  });
  const pm = new THREE.InstancedMesh(postGeo, railMat, postPos.length);
  const m4 = new THREE.Matrix4();
  postPos.forEach((p, i) => { m4.compose(new V3(p[0], p[2] / 2, p[1]), new THREE.Quaternion(), new V3(1, p[2], 1)); pm.setMatrixAt(i, m4); });
  pm.castShadow = true; scene.add(pm);
  panels.instanceColor.needsUpdate = true;
}
function inv(id) { return INVERTERS.find((v) => v.userData.id === id); }

/* zone highlight */

/* ---------------- buildings ---------------- */
function textPlate(text, w, h, bg, fg) {
  const c = document.createElement('canvas'); c.width = 512; c.height = Math.round(512 * h / w);
  const g = c.getContext('2d');
  g.fillStyle = bg; g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = fg; g.font = `700 ${Math.round(c.height * 0.5)}px Inter, system-ui, sans-serif`;
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, c.width / 2, c.height / 2 + 2);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  return new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: t }));
}
{
  const b = new THREE.Group(); b.position.set(-42, 0, 23); scene.add(b);
  mesh(new THREE.BoxGeometry(12, 4.2, 7), std('#e8e4dc', { roughness: 0.7 }), 0, 2.1, 0, b);
  mesh(new THREE.BoxGeometry(12.8, 0.35, 7.8), std('#3a3f46', { roughness: 0.6 }), 0, 4.35, 0, b);
  const glass = std('#22303c', { roughness: 0.06, metalness: 0.7, emissive: '#ffb56b', emissiveIntensity: 0.08 });
  for (const x of [-4, -1.2, 3.8]) mesh(new THREE.BoxGeometry(2.2, 1.4, 0.08), glass, x, 2.5, 3.52, b);
  mesh(new THREE.BoxGeometry(1.3, 2.4, 0.08), std('#55667a'), 1.4, 1.2, 3.52, b);
  const sign = textPlate('CONTROL ROOM', 4.2, 0.6, '#1f2a37', '#ffffff'); sign.position.set(1.4, 3.35, 3.57); b.add(sign);
  mesh(new THREE.BoxGeometry(1.4, 0.8, 1), std('#d5dbe1'), -3.5, 4.9, -1.5, b);
  mesh(new THREE.BoxGeometry(1.4, 0.8, 1), std('#d5dbe1'), -1.6, 4.9, -1.5, b);
  for (let i = 0; i < 4; i++) { const p = mesh(new THREE.BoxGeometry(1.6, 0.05, 1.0), std('#1d3d78', { metalness: 0.3, roughness: 0.25 }), 2 + i * 1.7, 4.9, 1.2, b); p.rotation.x = 0.25; }
}
{ // ESS containers + transformer
  for (const x of [-20, -13]) {
    const g = new THREE.Group(); g.position.set(x, 0, 23); scene.add(g);
    mesh(new THREE.BoxGeometry(6.06, 2.6, 2.44), std('#dcdeda', { roughness: 0.6 }), 0, 1.3, 0, g);
    for (let k = -2.7; k <= 2.7; k += 0.45) mesh(new THREE.BoxGeometry(0.06, 2.4, 0.04), std('#c9ccc8'), k, 1.3, 1.23, g, false);
    mesh(new THREE.BoxGeometry(6.08, 0.12, 2.46), std('#4f7d63'), 0, 2.2, 0, g, false);
  }
  const t = new THREE.Group(); t.position.set(-4.5, 0, 24); scene.add(t);
  mesh(new THREE.BoxGeometry(2.8, 2.2, 2), std('#7b8e86'), 0, 1.1, 0, t);
  for (let k = -1.2; k <= 1.2; k += 0.3) mesh(new THREE.BoxGeometry(0.05, 1.7, 0.5), std('#6b7d75'), k, 1.1, 1.2, t);
  for (const x of [-0.8, 0, 0.8]) mesh(new THREE.CylinderGeometry(0.1, 0.14, 0.7, 8), std('#c9b98a'), x, 2.5, 0, t);
}
{
  const poleM = std('#8d9399', { metalness: 0.7, roughness: 0.45 });
  const headM = std('#2e3237', { roughness: 0.4 });
  const lensM = new THREE.MeshStandardMaterial({ color: '#fff3dc', emissive: '#ffe2b0', emissiveIntensity: 0.6 });
  for (let x = -66; x <= 66; x += 22) {
    const p = new THREE.Group(); p.position.set(x, 0, 16.8); scene.add(p);
    mesh(new THREE.CylinderGeometry(0.07, 0.11, 7.5, 10), poleM, 0, 3.75, 0, p);
    mesh(new THREE.BoxGeometry(0.08, 0.08, 1.6), poleM, 0, 7.4, -0.75, p);
    mesh(new THREE.BoxGeometry(0.32, 0.12, 0.7), headM, 0, 7.35, -1.5, p);
    mesh(new THREE.BoxGeometry(0.26, 0.02, 0.6), lensM, 0, 7.28, -1.5, p, false);
  }
  for (const [x, z] of [[-79, -51], [79, -51], [-79, 43], [79, 43]]) {
    const p = new THREE.Group(); p.position.set(x, 0, z); scene.add(p);
    mesh(new THREE.CylinderGeometry(0.06, 0.09, 6, 10), poleM, 0, 3, 0, p);
    mesh(new THREE.BoxGeometry(0.22, 0.2, 0.45), std('#e7e8e6', { roughness: 0.35 }), 0, 5.8, 0.15, p);
  }
}
const PAD = new V3(44, 0, 24);
{
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = '#2b323b'; g.fillRect(0, 0, 256, 256);
  g.strokeStyle = '#ffc928'; g.lineWidth = 10; g.beginPath(); g.arc(128, 128, 110, 0, Math.PI * 2); g.stroke();
  g.fillStyle = '#ffffff'; g.fillRect(84, 64, 22, 128); g.fillRect(150, 64, 22, 128); g.fillRect(84, 118, 88, 20);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  mesh(new THREE.CylinderGeometry(4, 4.2, 0.14, 48), std('#2b323b'), PAD.x, 0.07, PAD.z, scene, false);
  const top = new THREE.Mesh(new THREE.CircleGeometry(3.9, 48), new THREE.MeshStandardMaterial({ map: t, roughness: 0.9 }));
  top.rotation.x = -Math.PI / 2; top.position.set(PAD.x, 0.15, PAD.z); top.receiveShadow = true; scene.add(top);
  mesh(new RoundedBoxGeometry(1.6, 1.1, 1.2, 2, 0.1), std('#e3e7eb'), PAD.x + 5.4, 0.55, PAD.z - 1.5);
}

/* ---------------- drone ---------------- */
const drone = new THREE.Group();
const rotors = [];
{
  const white = std('#f4f6f8', { roughness: 0.4 });
  const dark = std('#2a2f36', { roughness: 0.5 });
  mesh(new RoundedBoxGeometry(0.7, 0.2, 0.7, 3, 0.08), white, 0, 0, 0, drone);
  mesh(new THREE.SphereGeometry(0.1, 12, 10), dark, 0, -0.14, 0.26, drone);
  for (let i = 0; i < 4; i++) {
    const a = Math.PI / 4 + (i * Math.PI) / 2;
    const ax = Math.sin(a) * 0.62, az = Math.cos(a) * 0.62;
    const arm = mesh(new THREE.BoxGeometry(0.08, 0.06, 0.62), dark, ax / 2, 0, az / 2, drone); arm.rotation.y = a;
    mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.12, 10), dark, ax, 0.06, az, drone);
    const r = mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.012, 24), new THREE.MeshBasicMaterial({ color: 0x9aa4ae, transparent: true, opacity: 0.45, depthWrite: false }), ax, 0.13, az, drone, false);
    const blade = mesh(new THREE.BoxGeometry(0.62, 0.01, 0.06), dark, 0, 0.005, 0, r, false);
    rotors.push(r);
  }
  const led = mesh(new THREE.SphereGeometry(0.05, 8, 6), new THREE.MeshBasicMaterial({ color: 0x36e08a }), 0, 0.12, -0.34, drone, false);
  drone.userData.led = led;
}
drone.scale.setScalar(2.3);
drone.position.set(PAD.x, 0.6, PAD.z);
scene.add(drone);
const beam = new THREE.Mesh(
  new THREE.ConeGeometry(3.2, 9, 40, 1, true),
  new THREE.MeshBasicMaterial({ color: 0xffc23d, transparent: true, opacity: 0.16, depthWrite: false, side: THREE.DoubleSide })
);
beam.visible = false; scene.add(beam);

/* ---------------- cleaning robot ---------------- */
const ROBOT_PARK = 48.2;
const robot = new THREE.Group();
{
  const z = rowZ(2);
  const n = new V3(0, Math.cos(TILT), Math.sin(TILT));
  robot.position.set(ROBOT_PARK, H, z).addScaledVector(n, 0.2);
  robot.rotation.x = TILT;
  mesh(new RoundedBoxGeometry(0.45, 0.28, 3.8, 2, 0.06), std('#eef1f4', { roughness: 0.5 }), 0, 0.06, 0, robot);
  mesh(new THREE.BoxGeometry(0.47, 0.06, 3.82), std('#1aa3c4'), 0, 0.2, 0, robot, false);
  const brush = mesh(new THREE.CylinderGeometry(0.11, 0.11, 3.7, 12), std('#ff9b3d'), -0.3, -0.05, 0, robot);
  brush.rotation.x = Math.PI / 2;
  robot.userData.brush = brush;
  scene.add(robot);
}

/* ---------------- characters ---------------- */
const gradMap = (() => {
  const t = new THREE.DataTexture(new Uint8Array([120, 120, 120, 255, 190, 190, 190, 255, 255, 255, 255, 255]), 3, 1);
  t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t;
})();
const toon = (color, o = {}) => new THREE.MeshToonMaterial({ color, gradientMap: gradMap, ...o });
const OUT = new THREE.MeshBasicMaterial({ color: 0x1e2230, side: THREE.BackSide });
function part(parent, geo, mat, x, y, z, outline = 0.05) {
  const m = new THREE.Mesh(geo, mat);
  m.position.set(x, y, z); m.castShadow = true; parent.add(m);
  if (outline) { const o = new THREE.Mesh(geo, OUT); o.scale.setScalar(1 + outline); m.add(o); }
  return m;
}

const BLOB_TEX = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const g = c.getContext('2d'); const gr = g.createRadialGradient(64, 64, 4, 64, 64, 62);
  gr.addColorStop(0, 'rgba(20,30,20,0.9)'); gr.addColorStop(1, 'rgba(20,30,20,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
})();
function makeCharacter(cfg) {
  const root = new THREE.Group();
  const body = new THREE.Group(); body.scale.setScalar(1.7); root.add(body);
  const M = (c, r = 0.8, o = {}) => new THREE.MeshStandardMaterial({ color: c, roughness: r, ...o });
  const skin = M(cfg.skin, 0.55), top = M(cfg.top, 0.82), pants = M(cfg.pants, 0.88), shoe = M(cfg.shoes, 0.45), hair = M(cfg.hair, 0.55);
  const sleeve = cfg.sleeve ? M(cfg.sleeve, 0.82) : top;
  const add = (parent, geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true; parent.add(m); return m; };
  const legs = [], knees = [];
  for (const s of [-1, 1]) {
    const hip = new THREE.Group(); hip.position.set(s * 0.09, 0.92, 0); body.add(hip);
    add(hip, new THREE.CapsuleGeometry(0.072, 0.3, 6, 14), pants, 0, -0.21, 0);
    const knee = new THREE.Group(); knee.position.y = -0.43; hip.add(knee);
    add(knee, new THREE.CapsuleGeometry(0.056, 0.3, 6, 14), pants, 0, -0.21, 0);
    add(knee, new RoundedBoxGeometry(0.1, 0.07, 0.25, 3, 0.03), shoe, 0, -0.455, 0.05);
    legs.push(hip); knees.push(knee);
  }
  add(body, new THREE.SphereGeometry(0.15, 24, 16), pants, 0, 0.96, 0).scale.set(1.08, 0.62, 0.78);
  const prof = [[0.001, 0.94], [0.135, 0.955], [0.142, 1.05], [0.158, 1.2], [0.172, 1.33], [0.162, 1.42], [0.1, 1.47], [0.05, 1.49], [0.001, 1.495]].map((p) => new THREE.Vector2(p[0], p[1]));
  add(body, new THREE.LatheGeometry(prof, 32), top, 0, 0, 0).scale.z = 0.7;
  if (cfg.vest) {
    const vp = [[0.15, 1.0], [0.152, 1.05], [0.168, 1.2], [0.182, 1.33], [0.17, 1.42], [0.12, 1.46]].map((p) => new THREE.Vector2(p[0], p[1]));
    const v = add(body, new THREE.LatheGeometry(vp, 32), M(cfg.vest, 0.7, { side: THREE.DoubleSide }), 0, 0, 0); v.scale.z = 0.72;
    const refl = M('#e4e8ea', 0.35, { metalness: 0.4, emissive: '#ffffff', emissiveIntensity: 0.05 });
    for (const y of [1.12, 1.26]) { const r = add(body, new THREE.CylinderGeometry(0.168 + (y - 1.12) * 0.09, 0.166 + (y - 1.12) * 0.09, 0.028, 32, 1, true), refl, 0, y, 0); r.scale.z = 0.73; }
  }
  if (cfg.accent) {
    const sc = add(body, new THREE.TorusGeometry(0.075, 0.022, 10, 24), M(cfg.accent, 0.6), 0, 1.47, 0.01); sc.rotation.x = Math.PI / 2; sc.scale.set(1.1, 1, 1);
  }
  add(body, new THREE.CylinderGeometry(0.042, 0.048, 0.1, 16), skin, 0, 1.53, 0);
  const head = new THREE.Group(); head.position.set(0, 1.645, 0); body.add(head);
  add(head, new THREE.SphereGeometry(0.1, 32, 24), skin, 0, 0, 0).scale.set(0.9, 1.12, 1.0);
  add(head, new THREE.SphereGeometry(0.016, 12, 8), skin, 0, -0.012, 0.098);
  for (const s of [-1, 1]) add(head, new THREE.SphereGeometry(0.02, 10, 8), skin, s * 0.09, 0, 0).scale.set(0.5, 1, 0.8);
  const capGeo = (r, th) => new THREE.SphereGeometry(r, 32, 16, 0, Math.PI * 2, 0, Math.PI * th);
  const backGeo = (r, th) => new THREE.SphereGeometry(r, 32, 16, Math.PI, Math.PI, 0, Math.PI * th);
  if (cfg.style === 'bun') {
    const c = add(head, capGeo(0.104, 0.5), hair, 0, 0.004, -0.004); c.scale.set(0.93, 1.13, 1.03); c.rotation.x = -0.32;
    add(head, backGeo(0.103, 0.7), hair, 0, 0, -0.006).scale.set(0.94, 1.13, 1.02);
    add(head, new THREE.SphereGeometry(0.048, 20, 14), hair, 0, 0.02, -0.12);
  } else if (cfg.style === 'short') {
    const c = add(head, capGeo(0.104, 0.46), hair, 0, 0.008, -0.004); c.scale.set(0.93, 1.13, 1.03); c.rotation.x = -0.25;
    add(head, backGeo(0.102, 0.6), hair, 0, 0, -0.005).scale.set(0.93, 1.13, 1.02);
    const fm = M('#1c1f24', 0.3, { metalness: 0.6 });
    for (const s of [-1, 1]) { const g = add(head, new THREE.TorusGeometry(0.022, 0.0035, 6, 20), fm, s * 0.034, 0.012, 0.094); }
    add(head, new THREE.BoxGeometry(0.02, 0.004, 0.004), fm, 0, 0.014, 0.1);
  } else if (cfg.style === 'helmet') {
    add(head, backGeo(0.102, 0.62), hair, 0, 0, -0.005).scale.set(0.93, 1.13, 1.02);
    const hm = M(cfg.helmet || '#f2f2ee', 0.35);
    add(head, new THREE.SphereGeometry(0.122, 32, 14, 0, Math.PI * 2, 0, Math.PI / 2), hm, 0, 0.035, -0.004).scale.set(0.97, 0.92, 1.06);
    add(head, new THREE.CylinderGeometry(0.135, 0.14, 0.012, 32), hm, 0, 0.038, 0.012).scale.set(1, 1, 1.12);
    add(head, new THREE.BoxGeometry(0.02, 0.025, 0.2), hm, 0, 0.145, -0.005);
  }
  const arms = [], elbows = [];
  for (const s of [-1, 1]) {
    const sh = new THREE.Group(); sh.position.set(s * 0.205, 1.4, 0); body.add(sh);
    add(sh, new THREE.CapsuleGeometry(0.046, 0.2, 6, 12), sleeve, 0, -0.145, 0);
    const el = new THREE.Group(); el.position.y = -0.29; sh.add(el);
    add(el, new THREE.CapsuleGeometry(0.04, 0.19, 6, 12), sleeve, 0, -0.135, 0);
    add(el, new THREE.SphereGeometry(0.042, 14, 10), skin, 0, -0.29, 0.005).scale.set(0.75, 1.1, 0.55);
    arms.push(sh); elbows.push(el);
  }
  let prop = null;
  if (cfg.prop === 'tablet') {
    prop = new THREE.Group(); prop.position.set(-0.07, 1.06, 0.25); prop.rotation.set(-0.95, 0.2, 0); body.add(prop);
    add(prop, new RoundedBoxGeometry(0.19, 0.012, 0.26, 2, 0.006), M('#2a2d33', 0.3, { metalness: 0.6 }), 0, 0, 0);
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.17, 0.24), new THREE.MeshBasicMaterial({ color: 0x9d8cff })); scr.rotation.x = -Math.PI / 2; scr.position.y = 0.007; prop.add(scr);
    prop.userData.screen = scr;
  } else if (cfg.prop === 'laptop') {
    prop = new THREE.Group(); prop.position.set(0, 1.0, 0.28); body.add(prop);
    const al = M('#b9bdc4', 0.3, { metalness: 0.8 });
    add(prop, new RoundedBoxGeometry(0.32, 0.016, 0.22, 2, 0.006), al, 0, 0, 0);
    const lid = new THREE.Group(); lid.position.set(0, 0.008, -0.105); lid.rotation.x = -1.8; prop.add(lid);
    add(lid, new RoundedBoxGeometry(0.32, 0.01, 0.22, 2, 0.004), al, 0, 0, 0.11);
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.29, 0.19), new THREE.MeshBasicMaterial({ color: 0x7fe7ff })); scr.rotation.x = Math.PI / 2; scr.position.set(0, -0.006, 0.11); lid.add(scr);
    prop.userData.screen = scr;
  } else if (cfg.prop === 'remote') {
    prop = new THREE.Group(); prop.position.set(0, 1.05, 0.25); prop.rotation.x = -0.6; body.add(prop);
    add(prop, new RoundedBoxGeometry(0.2, 0.035, 0.1, 2, 0.015), M('#2a2d33', 0.4), 0, 0, 0);
    for (const s of [-1, 1]) add(prop, new THREE.CylinderGeometry(0.011, 0.011, 0.03, 8), M('#8892a0', 0.4), s * 0.055, 0.03, 0);
    const scr = new THREE.Mesh(new THREE.PlaneGeometry(0.07, 0.045), new THREE.MeshBasicMaterial({ color: 0xffc23d })); scr.rotation.x = -Math.PI / 2; scr.position.set(0, 0.019, 0); prop.add(scr);
    prop.userData.screen = scr;
  }
  const blob = new THREE.Mesh(new THREE.PlaneGeometry(2.3, 2.3), new THREE.MeshBasicMaterial({ map: BLOB_TEX, transparent: true, depthWrite: false, opacity: 0.5 }));
  blob.rotation.x = -Math.PI / 2; blob.position.y = 0.05; root.add(blob);
  const ring = new THREE.Mesh(new THREE.RingGeometry(0.85, 0.95, 64), new THREE.MeshBasicMaterial({ color: cfg.color, transparent: true, opacity: 0, depthWrite: false }));
  ring.rotation.x = -Math.PI / 2; ring.position.y = 0.06; root.add(ring);
  const hit = new THREE.Mesh(new THREE.CylinderGeometry(0.95, 0.95, 3.2, 12), new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false }));
  hit.position.y = 1.6; root.add(hit);
  scene.add(root);
  return { root, body, legs, knees, arms, elbows, head, eyes: [], prop, ring, hit };
}

/* ---------------- agents ---------------- */
const AGENTS = {
  mgr: {
    id: 'mgr', name: 'Farm Manager', role: 'AI agent', color: '#7c5ce0',
    blurb: 'Owns the plant numbers. Approves anything that costs money, weighing it against lost yield.',
    tools: ['list_approvals', 'decide_approval', 'get_incident', 'estimate_loss', 'get_energy_report', '+11 more'],
    home: new V3(-37, 0, 30.5), yaw: 0.35,
    cfg: { style: 'bun', skin: '#e9c3a6', hair: '#2b1f1a', top: '#2f3341', pants: '#262931', shoes: '#1d1e22', prop: 'tablet', accent: '#8b74e8' },
    holdL: [-0.25, 0.12, -1.55], holdR: null,
  },
  pe: {
    id: 'pe', name: 'Platform Engineer', role: 'AI agent', color: '#1aa3c4',
    blurb: 'Watches the telemetry, finds the root cause, and asks for help when the data cannot settle it.',
    tools: ['get_inverter_strings', 'rank_strings', 'query_history', 'estimate_loss', 'get_optimizers', 'handoff', '+12 more'],
    home: new V3(-27, 0, 30.5), yaw: -0.25,
    cfg: { style: 'short', skin: '#e2b897', hair: '#16171b', top: '#24434d', pants: '#3a4252', shoes: '#ecebe6', prop: 'laptop' },
    holdL: [-0.32, 0.2, -1.3], holdR: [-0.32, -0.2, -1.3],
  },
  ops: {
    id: 'ops', name: 'Field Ops Manager', role: 'AI agent', color: '#f08a24',
    blurb: 'Runs the field: sends drones to look, then decides whether a cleaning robot or a crew is worth sending.',
    tools: ['list_assets', 'get_weather_forecast', 'create_task', 'get_task', 'handoff', '+8 more'],
    home: new V3(35, 0, 27), yaw: -0.5,
    cfg: { style: 'helmet', skin: '#b98260', hair: '#221a15', top: '#4a5262', pants: '#5b5444', shoes: '#4b3a2a', prop: 'remote', vest: '#ef7d22', helmet: '#f3f2ed' },
    holdL: [-0.3, 0.18, -1.2], holdR: [-0.3, -0.18, -1.2],
  },
};
const agents = Object.values(AGENTS);
const pickables = [];
for (const a of agents) {
  a.char = makeCharacter({ ...a.cfg, color: a.color });
  a.root = a.char.root;
  a.root.traverse((o) => { o.userData.agent = a.id; });
  pickables.push(a.char.hit);
  Object.assign(a, { trace: [], kind: 'idle', task: '', path: [], speed: 3.4, phase: 0, yawNow: a.yaw, yawWant: a.yaw, bubble: null, nextBlink: 2 + rnd() * 3, arrive: null, lookAt: null });
}

/* ---------------- skinned character models ---------------- */
const LOOK = {
  mgr: { body: '#ece8f3', joint: '#6b55c9', glow: '#7c5ce0' },
  pe: { body: '#2b3036', joint: '#1aa3c4', glow: '#1aa3c4' },
  ops: { body: '#e3772b', joint: '#2b2e33', glow: '#000000' },
};
function attachModel(a, gltf) {
  const m = cloneSkinned(gltf.scene);
  m.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(m);
  const s = 2.7 / Math.max(0.01, box.max.y - box.min.y);
  m.scale.setScalar(s); m.position.y = -box.min.y * s;
  const L = LOOK[a.id];
  m.traverse((o) => {
    if (o.isMesh) {
      o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false;
      o.material = o.material.clone();
      if (/joint/i.test(o.material.name)) {
        o.material.color.set(L.joint); o.material.metalness = 0.55; o.material.roughness = 0.3;
        o.material.emissive = new THREE.Color(L.glow); o.material.emissiveIntensity = 0.25;
      } else {
        o.material.color.set(L.body); o.material.metalness = 0.2; o.material.roughness = 0.3;
      }
      o.userData.agent = a.id;
    }
  });
  a.root.add(m);
  a.char.body.visible = false;
  const mixer = new THREE.AnimationMixer(m);
  const clip = (n) => gltf.animations.find((c) => c.name === n);
  const idle = mixer.clipAction(clip('idle')), walk = mixer.clipAction(clip('walk'));
  const ag = clip('agree').clone(); THREE.AnimationUtils.makeClipAdditive(ag);
  const agree = mixer.clipAction(ag); agree.setLoop(THREE.LoopOnce, 1);
  idle.play(); walk.play(); walk.setEffectiveWeight(0);
  idle.time = rnd() * 3;
  let head = null; m.traverse((o) => { if (o.isBone && /Head$/.test(o.name)) head = o; });
  a.model = { m, mixer, idle, walk, agree, head, w: 0, think: 0 };
}
function loadModels() {
  if (!window.__XBOT_B64) return;
  try {
    const bin = atob(window.__XBOT_B64);
    const buf = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) buf[i] = bin.charCodeAt(i);
    new GLTFLoader().parse(buf.buffer, '', (gltf) => { for (const a of agents) attachModel(a, gltf); }, (e) => console.error(e));
  } catch (e) { console.error(e); }
}



import {bounds, stringForCol, markers} from './geometry.js';
export function mountTerrain(onPick) {
  for (const a of agents) { a.root.position.copy(a.home); a.root.rotation.y=a.yaw; }
  loadModels();
  const rect = color => {
    const geo=new THREE.EdgesGeometry(new THREE.BoxGeometry(1,1,1));
    const line=new THREE.LineSegments(geo,new THREE.LineBasicMaterial({color,depthTest:false}));
    line.renderOrder=5; scene.add(line); return line;
  };
  const outline=rect(0xffffff), alert=rect(0xffc34d);
  const soilTarget=bounds({type:'case'},'soil');
  // One drone flight per scenario that sends D-02 out (soiling and string fault).
  const flights={},routes={};
  for(const id of ['soil','fault']){
    const t=bounds({type:'case'},id);
    const waypoints=[new V3(PAD.x,.6,PAD.z),new V3(PAD.x,10,PAD.z),new V3(t.x,10,t.z),new V3(t.x-4,9,t.z),new V3(PAD.x,10,PAD.z),new V3(PAD.x,.6,PAD.z)];
    flights[id]=new THREE.CatmullRomCurve3(waypoints,false,'centripetal');
    const route=new THREE.Line(new THREE.BufferGeometry().setFromPoints(waypoints),new THREE.LineDashedMaterial({color:0xffffad,dashSize:1.5,gapSize:1,depthTest:false}));
    route.computeLineDistances();route.visible=false;scene.add(route);routes[id]=route;
  }
  const ray=new THREE.Raycaster(), ndc=new THREE.Vector2(), project=new V3();
  const tags=document.getElementById('markers');
  let labels=[],state,transition=null,manual=false,down,stageStart=0,last=performance.now();
  // Chase camera: while D-02 flies or R-09 cleans, follow it from a low angle so it stays readable.
  const CHASE_OFFSET=new V3().setFromSphericalCoords(24,THREE.MathUtils.degToRad(58),THREE.MathUtils.degToRad(-24));
  const chaseTag=document.createElement('div');chaseTag.className='pin chase';chaseTag.hidden=true;
  let chasing=false,chaseT0=0;const chaseFromT=new V3(),chaseFromP=new V3();
  // ---- Live agents: they walk to where the work is, speak in bubbles and visibly hand tasks to each other ----
  const ROLE_ID={pe:'pe',ops:'ops',fm:'mgr'};
  const agTags={};
  for(const a of agents){const el=document.createElement('div');el.className='agb';el.style.setProperty('--ac',a.color);el.innerHTML='<i class="hand"></i><span class="say"></span><b></b><i class="pass"></i>';el.hidden=true;agTags[a.id]=el;}

  let crew=null,crewT0=0;
  function setCrew(cw){
    if(!cw)return;
    const first=!crew,changed=first||cw.key!==crew.key;crew=cw;
    if(first)for(const a of agents)a.root.scale.setScalar(1.7);   // larger so they read in the wide farm view
    if(first)for(const a of agents){const sp=cw.spots[a.id==='mgr'?'fm':a.id];if(sp)a.root.position.set(sp[0],0,sp[1]);}
    if(changed){
      crewT0=performance.now();
      const sp=AGENTS[ROLE_ID[cw.active]];if(sp&&sp.model&&sp.model.agree){sp.model.agree.reset();sp.model.agree.play();}
      for(const a of agents){const el=agTags[a.id],on=ROLE_ID[cw.active]===a.id;el.classList.toggle('on',on);
        {const nb=el.querySelector('b');if(nb.dataset.n!==a.name){nb.dataset.n=a.name;nb.innerHTML='';nb.append(a.name);const r=document.createElement('small');r.textContent=a.role;nb.append(r);}}el.querySelector('.say').textContent=on?cw.say:'';
        const fromA=cw.from&&AGENTS[ROLE_ID[cw.from]],hand=el.querySelector('.hand');
        // receiver: who it came from, in the sender's colour; sender: a short "passed to" note under its name
        hand.textContent=on&&fromA?'from '+fromA.name:'';hand.style.setProperty('--fc',fromA?fromA.color:'');
        const pass=el.querySelector('.pass'),isFrom=fromA===a;pass.textContent=isFrom?'→ '+AGENTS[ROLE_ID[cw.active]].name:'';
        pass.style.setProperty('--fc',AGENTS[ROLE_ID[cw.active]].color);el.classList.toggle('passing',isFrom);}
    }
  }
  const angTo=(from,to)=>{let d=to-from;while(d>Math.PI)d-=Math.PI*2;while(d<-Math.PI)d+=Math.PI*2;return d};
  function stepCrew(dt,now){
    if(!crew)return;
    const speaker=AGENTS[ROLE_ID[crew.active]];
    for(const a of agents){
      const sp=crew.spots[a.id==='mgr'?'fm':a.id];if(!sp)continue;
      const d=new V3(sp[0]-a.root.position.x,0,sp[1]-a.root.position.z),L=d.length(),moving=L>.2;
      if(moving){a.root.position.addScaledVector(d.normalize(),Math.min(L,4.2*dt));a.yawWant=Math.atan2(d.x,d.z);}
      else{const look=a===speaker?(crew.look?new V3(crew.look[0],0,crew.look[1]):null):speaker.root.position;
        if(look)a.yawWant=Math.atan2(look.x-a.root.position.x,look.z-a.root.position.z);}
      a.yawNow+=angTo(a.yawNow,a.yawWant)*(1-Math.exp(-dt*6));a.root.rotation.y=a.yawNow;
      const m=a.model;if(m){m.w+=((moving?1:0)-m.w)*(1-Math.exp(-dt*8));m.walk.setEffectiveWeight(m.w);m.idle.setEffectiveWeight(1-m.w);}
      a.char.ring.material.opacity=a===speaker?.55+.25*Math.sin(now/260):0;
      // bubble above the head
      const el=agTags[a.id];project.copy(a.root.position).add(new V3(0,3.3,0)).project(camera);
      const x=(project.x+1)*.5*host.clientWidth,y=(1-project.y)*.5*host.clientHeight;
      el.hidden=project.z>1||x<-40||y<-40||x>host.clientWidth+40||y>host.clientHeight+40;
      el.style.transform='translate('+x+'px,'+y+'px) translate(-50%,-100%)';el.style.zIndex=a===speaker?3:1;
    }
    // the sender keeps a small "→ receiver" note for the whole step, so the hand-off reads without lines
  }
  function setBounds(line,b){line.position.set(b.x,1.9,b.z);line.scale.set(b.w+.2,1.1,b.d);}
  function move(target,position){transition={target,position};}
  function home(){manual=false;move(HOME_T.clone(),HOME_P.clone());}
  function locate(sel,explicit=true){
    if(manual&&!explicit)return;
    const b=bounds(sel,state.id);
    const target=new V3(b.x,1,b.z);
    const distance=Math.max(24, Math.max(b.d,b.w/Math.max(0.5,camera.aspect))*2);
    const offset=camera.position.clone().sub(controls.target).normalize().multiplyScalar(Math.min(175,distance));
    move(target,target.clone().add(offset));
  }
  controls.addEventListener('start',()=>{transition=null;});
  controls.addEventListener('change',()=>{ if(down && down.moved) manual=true; });
  canvas.addEventListener('wheel',()=>{manual=true;transition=null;},{passive:true});
  canvas.addEventListener('pointerdown',e=>{down={x:e.clientX,y:e.clientY,moved:false};});
  canvas.addEventListener('pointermove',e=>{if(down&&Math.hypot(down.x-e.clientX,down.y-e.clientY)>5){down.moved=true;manual=true;transition=null;}});
  canvas.addEventListener('pointercancel',()=>{down=null;});
  canvas.addEventListener('pointerup',e=>{
    if(!down)return;
    const click=!down.moved&&Math.hypot(down.x-e.clientX,down.y-e.clientY)<6;down=null;
    if(!click)return;
    const r=canvas.getBoundingClientRect();
    ndc.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);
    ray.setFromCamera(ndc,camera);
    const h=ray.intersectObjects([panels,...INVERTERS],true)[0];if(!h)return;
    if(h.object===panels){const col=Math.floor(h.instanceId/2)%COLS;onPick({type:'string',inv:1+Math.floor(h.instanceId/(2*COLS)),pv:stringForCol(col)});}
    else {let parent=h.object;while(parent&&!INVERTERS.includes(parent))parent=parent.parent;if(parent)onPick({type:'inverter',inv:parent.userData.id});}
  });
  function update(s){
    if(!state || s.index!==state.index || s.run!==state.run)stageStart=performance.now();
    state=s;tags.replaceChildren();
    labels=markers(s).map(m=>{
      const el=document.createElement('button');el.className='pin';el.textContent=m.label;el.dataset.tone=m.tone||'normal';
      el.onclick=()=>onPick(m.sel);tags.append(el);return {el,point:new V3(...m.pos)};
    });
    tags.append(chaseTag);for(const k in agTags)tags.append(agTags[k]);
    setCrew(s.crew);
    outline.visible=s.sel.type!=='farm';if(outline.visible)setBounds(outline,bounds(s.sel,s.id));
    alert.visible=s.index>=0;setBounds(alert,bounds({type:'case'},s.id));
    alert.material.color.set(s.status==='Resolved'?0x74df95:0xffc359);
    const color=new THREE.Color();
    for(let i=0;i<panelCount;i++){
      const n=Math.floor(i/(2*COLS))+1,pv=stringForCol(Math.floor(i/2)%COLS);
      const target=s.id==='soil'&&n===9&&pv>=7&&pv<=12;
      color.copy(CLEAN);
      if(target&&s.index>=0)color.set(s.index>=7?'#368673':s.index>=5?'#436595':s.index>=3?'#987b54':'#8c7240');
      if(s.id==='weather'&&s.index>=0)color.set(s.status==='Resolved'?'#294d60':'#455a70');
      if(target&&s.dusty&&s.dusty.includes(pv)&&s.index>=5)color.set('#8c7240');   // partial branch: still dusty after cleaning
      if(s.id==='fault'&&s.index>=0&&n===5&&pv===14)color.set(s.status==='Resolved'?'#368673':'#0d0e13');   // dead string
      if(s.sel.type==='string'&&n===s.sel.inv&&pv===s.sel.pv)color.set('#4eabb2');
      panels.setColorAt(i,color);
    }
    panels.instanceColor.needsUpdate=true; for(const id in routes)routes[id].visible=s.id===id&&s.index===2;
    beam.visible=false;drone.position.set(PAD.x,.6,PAD.z);robot.position.x=ROBOT_PARK;
    weather.want=Math.max(0,Math.min(1,s.overcast||0));
  }
  function zoom(factor){manual=true;transition=null;const off=camera.position.clone().sub(controls.target);off.setLength(THREE.MathUtils.clamp(off.length()*factor,controls.minDistance,controls.maxDistance));camera.position.copy(controls.target).add(off);controls.update();}
  function capture(){
    const c=new THREE.PerspectiveCamera(37,camera.aspect,.15,150);
    c.position.set(soilTarget.x+5,7,soilTarget.z+5);c.lookAt(soilTarget.x,1.7,soilTarget.z);
    const old=outline.visible, oldAlert=alert.visible;outline.visible=false;alert.visible=false;
    renderer.render(scene,c);const pic=document.createElement('canvas');pic.width=560;pic.height=Math.round(560/camera.aspect);
    pic.getContext('2d').drawImage(canvas,0,0,pic.width,pic.height);outline.visible=old;alert.visible=oldAlert;renderer.render(scene,camera);
    return pic.toDataURL('image/jpeg',.8);
  }
  function resize(){
    const {clientWidth:w,clientHeight:h}=host;if(!w||!h)return;
    camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);
  }
  new ResizeObserver(resize).observe(host);resize();
  const perf={n:0,k:0,sum:0,tuned:false};
  renderer.shadowMap.needsUpdate=true;
  function frame(now){
    requestAnimationFrame(frame);if(!state || document.hidden || !host.clientWidth)return;
    if(now-last<1000/30)return;
    const dt=Math.min(.1,(now-last)/1000);last=now;
    // performance: shadow map at ~10 Hz instead of every frame, and a lower render resolution if this machine is slow
    if(++perf.n%3===0)renderer.shadowMap.needsUpdate=true;
    if(!perf.tuned){perf.sum+=dt;perf.k++;if(perf.k===90){perf.tuned=true;if(perf.sum/90>1/22){renderer.setPixelRatio(1);resize();}}}
    if(transition){const k=matchMedia('(prefers-reduced-motion: reduce)').matches?1:1-Math.exp(-dt*8);
      controls.target.lerp(transition.target,k);camera.position.lerp(transition.position,k);
      if(camera.position.distanceTo(transition.position)<.03)transition=null;}
    controls.update();
    const progress=Math.max(0,Math.min(1,(now-stageStart)/state.duration)); // rAF time can precede stageStart
    if(flights[state.id]&&state.index===2){drone.position.copy(flights[state.id].getPoint(progress));for(const rotor of rotors)rotor.rotation.y+=dt*25;
      beam.visible=progress>.36&&progress<.64;beam.position.copy(drone.position);beam.position.y-=4.4;}
    if(state.id==='soil'&&state.index===4)robot.position.x=ROBOT_PARK-(ROBOT_PARK-soilTarget.x+soilTarget.w/2)*Math.sin(progress*Math.PI);
    // follow the active machine (skipped once the user has moved the camera)
    const flying=flights[state.id]&&state.index===2&&progress<1, cleaning=state.id==='soil'&&state.index===4&&progress<1;
    const subject=flying?drone:cleaning?robot:null;
    if(subject){
      const t=subject.position.clone();if(!flying)t.y=1.2;
      if(!chasing){chaseT0=now;chaseFromT.copy(controls.target);chaseFromP.copy(camera.position);}
      if(!manual){
        // ease in over ~0.9 s of real time, then lock on: independent of frame rate
        const u=Math.min(1,(now-chaseT0)/900),k=u*u*(3-2*u);transition=null;
        controls.target.lerpVectors(chaseFromT,t,k);camera.position.lerpVectors(chaseFromP,t.clone().add(CHASE_OFFSET),k);
        controls.update();camera.updateMatrixWorld();   // aim now, not next frame
      }
      chaseTag.textContent=flying?'D-02 · inspecting':'R-09 · cleaning';
      project.copy(subject.position).add(new V3(0,flying?2.2:2.4,0)).project(camera);
      const x=(project.x+1)*.5*host.clientWidth,y=(1-project.y)*.5*host.clientHeight;
      chaseTag.hidden=project.z>1;chaseTag.style.transform='translate('+x+'px,'+y+'px) translate(-50%,-100%)';
      chasing=true;
    } else if(chasing){chasing=false;chaseTag.hidden=true;}
    WIND.value+=dt;applyWeather(dt);
    stepCrew(dt,now);
    for(const a of agents)a.model?.mixer.update(dt);
    renderer.render(scene,camera);
    canvas.dataset.lookAt=controls.target.toArray().map(v=>v.toFixed(2)).join(",");
    for(const {point,el} of labels){
      project.copy(point).project(camera);const x=(project.x+1)*.5*host.clientWidth,y=(1-project.y)*.5*host.clientHeight;
      el.hidden=project.z>1||project.z< -1||x<0||y<0||x>host.clientWidth||y>host.clientHeight;
      el.style.transform='translate('+x+'px,'+y+'px) translate(-50%,-100%)';
    }
  }
  requestAnimationFrame(frame);
  return {update,home,locate,zoom,capture,
    // Shift the rendered centre so the farm sits in the area the dashboard panels leave free.
    viewOffset(x,y){const w=host.clientWidth,h=host.clientHeight;if(!w||!h)return;camera.setViewOffset(w,h,x,y,w,h);camera.updateProjectionMatrix();},
    focusFromHome(){resize();transition=null;controls.target.copy(HOME_T);camera.position.copy(HOME_P);controls.update();}};
}
