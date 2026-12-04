import * as THREE from 'three';
export function panelTexture(rnd) {
  const W = 300, Hh = 504;
  const c = document.createElement('canvas'); c.width = W; c.height = Hh;
  const g = c.getContext('2d');
  g.fillStyle = '#2b3038'; g.fillRect(0, 0, W, Hh);
  const cw = (W - 14) / 6, ch = (Hh - 22) / 10;
  for (let i = 0; i < 6; i++) for (let j = 0; j < 10; j++) {
    const x = 7 + i * cw + 1.2, y = 11 + j * ch + 1.2, w = cw - 2.4, h = ch - 2.4, k = 5;
    const v = 0.9 + rnd() * 0.1;
    g.fillStyle = `rgb(${Math.round(132 * v)},${Math.round(150 * v)},${Math.round(188 * v)})`;
    g.beginPath(); g.moveTo(x + k, y); g.lineTo(x + w - k, y); g.lineTo(x + w, y + k); g.lineTo(x + w, y + h - k); g.lineTo(x + w - k, y + h); g.lineTo(x + k, y + h); g.lineTo(x, y + h - k); g.lineTo(x, y + k); g.closePath(); g.fill();
    g.strokeStyle = 'rgba(160,175,205,0.16)'; g.lineWidth = 0.6;
    for (let fy = y + 2; fy < y + h; fy += 2.6) { g.beginPath(); g.moveTo(x, fy); g.lineTo(x + w, fy); g.stroke(); }
    g.strokeStyle = 'rgba(235,240,248,0.75)'; g.lineWidth = 0.9;
    for (let b = 1; b <= 9; b++) { const bx = x + (w * b) / 10; g.beginPath(); g.moveTo(bx, y); g.lineTo(bx, y + h); g.stroke(); }
  }
  g.fillStyle = 'rgba(220,225,232,0.6)'; g.fillRect(W / 2 - 18, 2, 36, 5);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 16;
  return t;
}
export const panelGeometry = () => new THREE.BoxGeometry(.95,.04,1.6);
export const frameGeometry = () => new THREE.BoxGeometry(1,.035,1.66);
export const panelMaterial = map => new THREE.MeshPhysicalMaterial({map,roughness:.28,metalness:.1,clearcoat:1,clearcoatRoughness:.03,envMapIntensity:6});
