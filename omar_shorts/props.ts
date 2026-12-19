// Story-driven set dressing: the director (LLM) lists props by kind/zone/colour/label and this file builds them from primitives.
import * as THREE from "three";
import { twoTone, untone } from "tpl/shade";
import { rep, rng, brick } from "tpl/paint";

export const lit = (color: string, map?: THREE.Texture) => twoTone(new THREE.MeshLambertMaterial({ color, map: map ?? null }));
const flat = (color: string) => new THREE.MeshBasicMaterial({ color: untone(color) });
const WOOD = "#8a5a3c", DARK = "#4a4f5c";

const labelCache: Record<string, THREE.Texture> = {};
export function labelTex(text: string, bg = "#e8c880", fg = "#3a2414") {
  const key = text + bg + fg;
  if (labelCache[key]) return labelCache[key];
  const c = document.createElement("canvas"); c.width = 512; c.height = 256;
  const g = c.getContext("2d")!;
  g.fillStyle = bg; g.fillRect(0, 0, 512, 256);
  g.strokeStyle = fg; g.lineWidth = 14; g.strokeRect(10, 10, 492, 236);
  let size = 120; g.font = `900 ${size}px Impact, 'Arial Black', 'Liberation Sans', 'DejaVu Sans', sans-serif`;
  while (g.measureText(text).width > 430 && size > 30) { size -= 6; g.font = `900 ${size}px Impact, 'Arial Black', 'Liberation Sans', 'DejaVu Sans', sans-serif`; }
  g.fillStyle = fg; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text.toUpperCase(), 256, 134);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return (labelCache[key] = t);
}
const labelPlane = (text: string, w: number, h: number, bg?: string, fg?: string) =>
  new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: labelTex(text, bg, fg) }));

const winCache: Record<string, THREE.Texture> = {};
const windowsTex = (col: string, glass: string) => {
  const key = col + glass; if (winCache[key]) return winCache[key];
  const c = document.createElement("canvas"); c.width = 256; c.height = 512; const g = c.getContext("2d")!;
  g.fillStyle = col; g.fillRect(0, 0, 256, 512);
  for (let y = 0; y < 10; y++) for (let x = 0; x < 5; x++) { g.fillStyle = glass; g.fillRect(14 + x * 48, 14 + y * 50, 30, 34); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return (winCache[key] = t);
};

type PartFn = (geo: THREE.BufferGeometry, mat: THREE.Material, x: number, y: number, z: number, rx?: number, ry?: number, rz?: number) => THREE.Mesh;
export type PropSpec = { kind: string; zone?: string; count?: number; scale?: number; color?: string; color2?: string; label?: string };

const BUILDERS: Record<string, (g: THREE.Group, p: PartFn, o: PropSpec, r: () => number) => void> = {
  barrel(g, p, o) {
    const c = o.color ?? "#9a6238";
    p(new THREE.CylinderGeometry(0.5, 0.44, 1.0, 14), lit(c), 0, 0.5, 0);
    for (const y of [0.22, 0.78]) p(new THREE.CylinderGeometry(0.52, 0.52, 0.07, 14), lit(DARK), 0, y, 0);
    if (o.label) { const m = labelPlane(o.label, 0.8, 0.4); m.position.set(0, 0.5, 0.5); g.add(m); }
  },
  crate(g, p, o) {
    p(new THREE.BoxGeometry(1.1, 1, 1.1), lit(o.color ?? "#b98a52"), 0, 0.5, 0);
    for (const s of [-1, 1]) p(new THREE.BoxGeometry(0.1, 1.02, 1.14), lit(WOOD), s * 0.5, 0.5, 0);
    if (o.label) { const m = labelPlane(o.label, 0.9, 0.45); m.position.set(0, 0.5, 0.56); g.add(m); }
  },
  chest(g, p, o) {
    p(new THREE.BoxGeometry(1.3, 0.6, 0.8), lit(o.color ?? "#7a4b2a"), 0, 0.3, 0);
    p(new THREE.CylinderGeometry(0.4, 0.4, 1.3, 12, 1, false, 0, Math.PI), lit(o.color ?? "#7a4b2a"), 0, 0.6, 0, 0, 0, Math.PI / 2).rotation.set(0, 0, Math.PI / 2);
    p(new THREE.BoxGeometry(0.2, 0.25, 0.1), lit("#e8c45a"), 0, 0.55, 0.42);
  },
  cannon(g, p, o) {
    p(new THREE.CylinderGeometry(0.3, 0.38, 2.2, 14), lit(o.color ?? "#555b68"), 0, 0.95, 0, Math.PI / 2 - 0.12);
    p(new THREE.SphereGeometry(0.4, 12, 10), lit(o.color ?? "#555b68"), 0, 0.95, 1.05);
    p(new THREE.BoxGeometry(1.0, 0.35, 1.6), lit("#8a5a3c"), 0, 0.5, 0.1);
    for (const s of [-1, 1]) p(new THREE.CylinderGeometry(0.45, 0.45, 0.15, 14), lit("#7a4f33"), s * 0.6, 0.45, 0.1, 0, 0, Math.PI / 2);
  },
  cannonballs(g, p, o, r) {
    const pts: [number, number, number][] = [[0, 0, 0], [0.5, 0, 0], [-0.5, 0, 0], [0.25, 0, 0.45], [-0.25, 0, 0.45], [0, 0.42, 0.15], [0.25, 0.42, 0.3], [-0.25, 0.42, 0.3]];
    for (const [x, y, z] of pts.slice(0, 5 + Math.floor(r() * 4))) p(new THREE.SphereGeometry(0.24, 12, 10), lit(o.color ?? "#2c2f38"), x, 0.24 + y, z);
  },
  bomb(g, p, o) {
    p(new THREE.SphereGeometry(0.5, 16, 12), lit(o.color ?? "#23262e"), 0, 0.5, 0);
    p(new THREE.CylinderGeometry(0.05, 0.05, 0.35, 6), lit("#a07a4a"), 0.1, 1.08, 0, 0, 0, -0.5);
    p(new THREE.SphereGeometry(0.09, 8, 6), flat("#ffb22e"), 0.26, 1.25, 0);
  },
  tree(g, p, o, r) {
    p(new THREE.CylinderGeometry(0.18, 0.28, 2.2, 8), lit("#8a5a3c"), 0, 1.1, 0);
    p(new THREE.IcosahedronGeometry(1.3, 1), lit(o.color ?? ["#62ae4c", "#56a447", "#72b853"][Math.floor(r() * 3)]), 0, 3, 0);
  },
  palm(g, p, o) {
    p(new THREE.CylinderGeometry(0.14, 0.22, 3.4, 8), lit("#a77c4e"), 0.3, 1.7, 0, 0, 0, -0.14);
    for (let i = 0; i < 7; i++) { const a = (i / 7) * Math.PI * 2; const m = p(new THREE.ConeGeometry(0.28, 2.0, 4), lit(o.color ?? "#4c9f47"), 0.55 + Math.cos(a) * 0.8, 3.5, Math.sin(a) * 0.8); m.rotation.set(Math.sin(a) * 1.2, 0, -Math.cos(a) * 1.2); m.scale.set(1, 1, 0.35); }
  },
  house(g, p, o) {
    p(new THREE.BoxGeometry(4, 3, 3.4), lit(o.color ?? "#e2c9a0"), 0, 1.5, 0);
    p(new THREE.ConeGeometry(3.2, 1.8, 4), lit(o.color2 ?? "#b5523b"), 0, 3.9, 0, 0, Math.PI / 4, 0);
    p(new THREE.BoxGeometry(0.9, 1.7, 0.1), lit(WOOD), 0, 0.85, 1.72);
    for (const x of [-1.3, 1.3]) p(new THREE.BoxGeometry(0.8, 0.8, 0.1), flat("#9cbfea"), x, 1.9, 1.72);
  },
  hut(g, p, o) { // brick furnace / workshop with a sign
    const bm = lit("#ffffff", rep(brick(), 2, 2));
    p(new THREE.BoxGeometry(3.4, 2.6, 2.6), bm, 0, 1.3, 0);
    p(new THREE.SphereGeometry(1.8, 16, 8, 0, Math.PI * 2, 0, Math.PI / 2), lit(o.color2 ?? "#d9532e"), 0, 2.6, 0).scale.set(1, 0.7, 0.8);
    p(new THREE.BoxGeometry(0.7, 3.4, 0.7), bm, 1.0, 3.4, -0.6);
    p(new THREE.BoxGeometry(1.3, 0.9, 0.1), flat("#1b1210"), 0, 1.2, 1.32);
    p(new THREE.BoxGeometry(1.0, 0.4, 0.1), flat("#ff9a2e"), 0, 1.05, 1.34);
    const m = labelPlane(o.label ?? "WORKSHOP", 2.0, 0.6); m.position.set(0, 2.2, 1.33); g.add(m);
  },
  tower(g, p, o) {
    p(new THREE.CylinderGeometry(1.6, 1.9, 6, 14), lit(o.color ?? "#cfc2a8"), 0, 3, 0);
    for (let i = 0; i < 8; i++) { const a = (i / 8) * Math.PI * 2; p(new THREE.BoxGeometry(0.6, 0.7, 0.6), lit(o.color ?? "#cfc2a8"), Math.cos(a) * 1.55, 6.3, Math.sin(a) * 1.55); }
  },
  rock(g, p, o, r) { const m = p(new THREE.IcosahedronGeometry(1, 0), lit(o.color ?? "#8f97a8"), 0, 0.6, 0); m.scale.set(1.3, 0.8 + r() * 0.5, 1); m.rotation.y = r() * 6; },
  sea_stack(g, p, o, r) {
    const h = 9 + r() * 8, rad = 2 + r() * 1.6;
    p(new THREE.CylinderGeometry(rad * 0.8, rad, h, 9), lit(o.color ?? "#c99568"), 0, h / 2, 0);
    p(new THREE.SphereGeometry(rad * 1.0, 12, 8), lit("#5aa84a"), 0, h + 0.1, 0).scale.set(1, 0.5, 1);
  },
  mast(g, p, o) {
    p(new THREE.CylinderGeometry(0.16, 0.22, 11, 8), lit(WOOD), 0, 5.5, 0);
    p(new THREE.CylinderGeometry(0.08, 0.08, 5.2, 8), lit(WOOD), 0, 8.6, 0, 0, 0, Math.PI / 2);
    p(new THREE.BoxGeometry(4.8, 4.2, 0.08), lit(o.color ?? "#f1efe6"), 0, 6.4, 0.1);
  },
  ship(g, p, o) {
    p(new THREE.BoxGeometry(3, 1.1, 9), lit(o.color2 ?? "#6b3f26"), 0, 0.5, 0);
    p(new THREE.CylinderGeometry(0.14, 0.18, 8, 8), lit(WOOD), 0, 5, 0);
    p(new THREE.BoxGeometry(4.4, 4.6, 0.08), lit(o.color ?? "#f1efe6"), 0, 5.4, 0.15);
    p(new THREE.CylinderGeometry(0.1, 0.14, 6, 8), lit(WOOD), 0, 4, 3);
    p(new THREE.BoxGeometry(3, 3.2, 0.08), lit(o.color ?? "#f1efe6"), 0, 4.4, 3.1);
  },
  flag(g, p, o) { p(new THREE.CylinderGeometry(0.06, 0.06, 4, 6), lit("#cfd2d8"), 0, 2, 0); p(new THREE.BoxGeometry(1.4, 0.9, 0.05), flat(o.color ?? "#d4413a"), 0.75, 3.5, 0); },
  lighthouse(g, p, o) {
    for (let i = 0; i < 4; i++) p(new THREE.CylinderGeometry(1.3 - i * 0.18, 1.45 - i * 0.18, 2.2, 14), lit(i % 2 ? "#d4413a" : "#f4f1ea"), 0, 1.1 + i * 2.2, 0);
    p(new THREE.SphereGeometry(0.8, 12, 8), flat("#fff2a8"), 0, 9.4, 0); p(new THREE.ConeGeometry(1.3, 1.2, 12), lit("#4a4f5c"), 0, 10.4, 0);
  },
  fence(g, p, o) { for (let i = -3; i <= 3; i++) p(new THREE.BoxGeometry(0.14, 1.0, 0.14), lit(o.color ?? WOOD), i * 0.6, 0.5, 0); for (const y of [0.35, 0.75]) p(new THREE.BoxGeometry(4.4, 0.1, 0.08), lit(o.color ?? WOOD), 0, y, 0); },
  bench(g, p, o) { p(new THREE.BoxGeometry(2.0, 0.12, 0.6), lit(o.color ?? WOOD), 0, 0.6, 0); for (const s of [-1, 1]) p(new THREE.BoxGeometry(0.12, 0.6, 0.5), lit(WOOD), s * 0.85, 0.3, 0); },
  table(g, p, o) { p(new THREE.BoxGeometry(2.4, 0.12, 1.2), lit(o.color ?? WOOD), 0, 1.0, 0); for (const sx of [-1, 1]) for (const sz of [-1, 1]) p(new THREE.BoxGeometry(0.12, 1.0, 0.12), lit(WOOD), sx * 1.05, 0.5, sz * 0.5); },
  lamp(g, p, o) { p(new THREE.CylinderGeometry(0.07, 0.09, 3.6, 6), lit(DARK), 0, 1.8, 0); p(new THREE.SphereGeometry(0.3, 10, 8), flat("#ffe9a6"), 0, 3.7, 0); },
  sign(g, p, o) { p(new THREE.CylinderGeometry(0.07, 0.07, 2.2, 6), lit(WOOD), 0, 1.1, 0); const m = labelPlane(o.label ?? "SIGN", 1.8, 0.9, o.color ?? "#e8c880"); m.position.set(0, 2.1, 0.06); g.add(m); },
  tent(g, p, o) { p(new THREE.ConeGeometry(2.0, 2.6, 4), lit(o.color ?? "#d9a441"), 0, 1.3, 0, 0, Math.PI / 4, 0); },
  hay(g, p, o) { p(new THREE.CylinderGeometry(0.8, 0.8, 1.2, 14), lit(o.color ?? "#d9b45a"), 0, 0.8, 0, Math.PI / 2, 0, 0); },
  campfire(g, p, o) { for (let i = 0; i < 4; i++) p(new THREE.CylinderGeometry(0.08, 0.08, 0.9, 6), lit(WOOD), Math.cos(i * 1.6) * 0.2, 0.15, Math.sin(i * 1.6) * 0.2, Math.PI / 2, i * 1.6, 0); p(new THREE.ConeGeometry(0.4, 1.0, 8), flat("#ff9a2e"), 0, 0.6, 0); p(new THREE.ConeGeometry(0.2, 0.6, 8), flat("#ffe27a"), 0, 0.5, 0); },
  cart(g, p, o) { p(new THREE.BoxGeometry(2.0, 0.7, 1.2), lit(o.color ?? WOOD), 0, 0.8, 0); for (const s of [-1, 1]) p(new THREE.CylinderGeometry(0.5, 0.5, 0.12, 14), lit("#6b4a2c"), 0, 0.5, s * 0.65, Math.PI / 2, 0, 0); },
  tank(g, p, o) { p(new THREE.CylinderGeometry(2.2, 2.2, 3.6, 18), lit(o.color ?? "#9aa3ad"), 0, 1.8, 0); p(new THREE.CylinderGeometry(0.2, 0.2, 1.4, 8), lit(DARK), 0, 4.2, 0); if (o.label) { const m = labelPlane(o.label, 2.4, 1.2, "#d9d4c4"); m.position.set(0, 1.9, 2.22); g.add(m); } },
  smokestack(g, p, o) { p(new THREE.CylinderGeometry(0.7, 0.95, 9, 12), lit(o.color ?? "#b5653f"), 0, 4.5, 0); p(new THREE.CylinderGeometry(0.78, 0.78, 0.5, 12), lit("#2c2f38"), 0, 9.1, 0); },
  skyscraper(g, p, o) { const m = p(new THREE.BoxGeometry(4, 16, 4), lit("#ffffff", windowsTex(o.color ?? "#8a96ab", "#cfe6ff")), 0, 8, 0); },
  balloon(g, p, o) {
    p(new THREE.SphereGeometry(1.8, 18, 14), lit(o.color ?? "#d4413a"), 0, 4.4, 0).scale.set(1, 1.2, 1);
    p(new THREE.BoxGeometry(0.8, 0.6, 0.8), lit(WOOD), 0, 1.4, 0);
    for (const s of [-1, 1]) p(new THREE.CylinderGeometry(0.03, 0.03, 2, 4), lit("#6b4a2c"), s * 0.4, 2.3, 0, 0, 0, s * 0.35);
  },
  rocket(g, p, o) {
    p(new THREE.CylinderGeometry(0.7, 0.8, 5, 14), lit(o.color ?? "#f4f1ea"), 0, 2.5, 0);
    p(new THREE.ConeGeometry(0.7, 1.6, 14), lit(o.color2 ?? "#d4413a"), 0, 5.8, 0);
    for (let i = 0; i < 3; i++) { const a = (i / 3) * Math.PI * 2; p(new THREE.BoxGeometry(0.1, 1.2, 0.9), lit(o.color2 ?? "#d4413a"), Math.cos(a) * 0.85, 0.7, Math.sin(a) * 0.85, 0, -a, 0); }
  },
  airplane(g, p, o) {
    p(new THREE.CylinderGeometry(0.55, 0.4, 5, 12), lit(o.color ?? "#f1efe6"), 0, 1.6, 0, Math.PI / 2, 0, 0);
    p(new THREE.BoxGeometry(6.4, 0.1, 1.1), lit(o.color2 ?? "#3a6fb5"), 0, 1.7, 0.3);
    p(new THREE.BoxGeometry(2.2, 0.1, 0.7), lit(o.color2 ?? "#3a6fb5"), 0, 1.8, 2.3);
    p(new THREE.BoxGeometry(0.1, 1.0, 0.8), lit(o.color2 ?? "#3a6fb5"), 0, 2.2, 2.3);
  },
  whale(g, p, o) {
    p(new THREE.SphereGeometry(1.6, 18, 12), lit(o.color ?? "#6f7d90"), 0, 1.3, 0).scale.set(2.6, 0.9, 1);
    p(new THREE.ConeGeometry(0.6, 2.4, 8), lit(o.color ?? "#6f7d90"), 4.6, 1.5, 0, 0, 0, -Math.PI / 2);
    p(new THREE.BoxGeometry(0.4, 1.8, 0.1), lit(o.color ?? "#6f7d90"), 6.1, 2.3, 0);
  },
  wave(g, p, o) { p(new THREE.BoxGeometry(6, 2.6, 1.6), flat(o.color ?? "#2c8bbf"), 0, 1.7, 0); p(new THREE.CylinderGeometry(1.2, 1.2, 8, 14, 1, false, 0, Math.PI), flat("#bfeaf5"), 0, 3.5, 0, 0, 0, Math.PI / 2); },
  airship(g, p, o) {
    p(new THREE.SphereGeometry(1.7, 20, 14), lit(o.color ?? "#cfd3da"), 0, 7, 0).scale.set(1, 0.8, 4.6);
    p(new THREE.BoxGeometry(0.15, 1.8, 1.4), lit(o.color2 ?? "#4a4f5c"), 0, 7.9, -6.6); p(new THREE.BoxGeometry(2.6, 0.15, 1.2), lit(o.color2 ?? "#4a4f5c"), 0, 7, -6.6);
    p(new THREE.BoxGeometry(0.9, 0.7, 2.6), lit("#6b4a2c"), 0, 4.9, 0.5);
  },
  dock(g, p, o) { p(new THREE.BoxGeometry(3, 0.3, 8), lit(o.color ?? "#8a5a3c"), 0, 0.15, 0); for (const sx of [-1, 1]) for (const z of [-3, 0, 3]) p(new THREE.CylinderGeometry(0.15, 0.15, 1.6, 6), lit("#6b4a2c"), sx * 1.4, 0.4, z); },
  bush(g, p, o, r) { p(new THREE.IcosahedronGeometry(0.7, 1), lit(o.color ?? "#4f9e45"), 0, 0.5, 0).scale.set(1.3, 0.8, 1); p(new THREE.IcosahedronGeometry(0.5, 1), lit(o.color ?? "#5cae4c"), 0.6, 0.35, 0.2); },
  flower(g, p, o, r) { for (let i = 0; i < 4; i++) { const x = (r() - 0.5) * 0.7, z = (r() - 0.5) * 0.7; p(new THREE.CylinderGeometry(0.02, 0.02, 0.4, 4), lit("#4f9e45"), x, 0.2, z); p(new THREE.SphereGeometry(0.1, 8, 6), flat(["#f2c230", "#e2453c", "#f4f1ea", "#c06ad0"][i]), x, 0.45, z); } },
  computer(g, p, o) {
    p(new THREE.BoxGeometry(1.9, 0.1, 0.9), lit(o.color ?? "#9a7a55"), 0, 0.95, 0);
    for (const sx of [-1, 1]) p(new THREE.BoxGeometry(0.1, 0.95, 0.8), lit("#6b4a2c"), sx * 0.85, 0.47, 0);
    p(new THREE.BoxGeometry(0.95, 0.65, 0.08), lit("#2c2f38"), 0, 1.55, -0.2); p(new THREE.BoxGeometry(0.8, 0.5, 0.02), flat(o.color2 ?? "#7ad0ff"), 0, 1.55, -0.15);
    p(new THREE.BoxGeometry(0.7, 0.04, 0.25), lit("#c9ccd3"), 0, 1.02, 0.2);
  },
  shelf(g, p, o, r) {
    p(new THREE.BoxGeometry(2.2, 2.6, 0.5), lit(o.color ?? "#8a5a3c"), 0, 1.3, 0);
    for (let i = 0; i < 4; i++) { p(new THREE.BoxGeometry(2.0, 0.5, 0.4), flat("#3a2a20"), 0, 0.45 + i * 0.6, 0.1); for (let k = 0; k < 6; k++) p(new THREE.BoxGeometry(0.22, 0.38, 0.3), lit(["#d4413a", "#3a6fb5", "#e8c45a", "#4c9f47", "#8a5ab5"][Math.floor(r() * 5)]), -0.8 + k * 0.32, 0.45 + i * 0.6, 0.18); }
  },
  whiteboard(g, p, o) {
    p(new THREE.BoxGeometry(2.8, 1.7, 0.1), lit("#8a96ab"), 0, 1.9, 0); const m = labelPlane(o.label ?? "PLAN", 2.6, 1.5, "#f6f6f0", "#2a4a8a"); m.position.set(0, 1.9, 0.06); g.add(m);
    for (const s of [-1, 1]) p(new THREE.CylinderGeometry(0.05, 0.05, 1.1, 6), lit(DARK), s * 1.2, 0.55, 0);
  },
  ladder(g, p, o) { for (const s of [-1, 1]) p(new THREE.BoxGeometry(0.1, 3, 0.1), lit(WOOD), s * 0.35, 1.5, 0); for (let i = 0; i < 6; i++) p(new THREE.BoxGeometry(0.7, 0.08, 0.08), lit(WOOD), 0, 0.4 + i * 0.5, 0); },
};
export const PROP_KINDS = Object.keys(BUILDERS);

const ZONES: Record<string, [number, number, number, number]> = {
  left: [-9, -4.6, -4, 0.5], right: [4.6, 9, -4, 0.5], left_back: [-12, -5, -10, -5], right_back: [5, 12, -10, -5], back: [-4, 4, -12, -7],
  mid_left: [-14, -7, -16, -8], mid_right: [7, 14, -16, -8], far: [-34, 34, -50, -26], far_left: [-50, -16, -70, -36], far_right: [16, 50, -70, -36], scatter: [-16, 16, -30, -6],
};

const BIG = new Set(["tower", "tank", "hut", "wave", "skyscraper", "airship", "whale", "ship", "lighthouse", "smokestack", "rocket", "balloon", "airplane", "mast", "sea_stack", "house", "tent", "dock"]);
export type Occ = { g: THREE.Object3D; r: number };

export function addProps(root: THREE.Group, props: PropSpec[], seed: number) {
  const r = rng(seed);
  const occ: Occ[] = (root.userData.occ ??= []);
  for (const o of props) {
    const b = BUILDERS[o.kind]; if (!b) continue;
    let zn = o.zone ?? "scatter";
    if (BIG.has(o.kind) && (zn === "left" || zn === "right" || zn === "scatter")) zn = zn === "left" ? "left_back" : zn === "right" ? "right_back" : "back";  // big things never stand in the camera's lane
    if (o.kind === "wave" && !zn.startsWith("far") && !zn.startsWith("mid")) zn = "mid_right";  // a wall of water never fills the lens
    const z = ZONES[zn] ?? ZONES.scatter, n = Math.min(8, Math.max(1, o.count ?? 1));
    for (let k = 0; k < n; k++) {
      const g = new THREE.Group();
      const part: PartFn = (geo, mat, x, y, zz, rx = 0, ry = 0, rz = 0) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, zz); m.rotation.set(rx, ry, rz); m.castShadow = m.receiveShadow = true; g.add(m); return m; };
      b(g, part, o, r);
      const left = (z[0] + z[1]) / 2 < 0;
      g.position.set(z[0] + r() * (z[1] - z[0]), 0, z[2] + r() * (z[3] - z[2]));
      g.rotation.y = (o.zone ?? "").startsWith("far") ? 0 : (left ? 0.5 : -0.5) + (r() - 0.5) * 0.4;
      g.scale.setScalar((o.scale ?? 1) * (0.9 + r() * 0.25) * (BIG.has(o.kind) && !zn.startsWith("far") && !zn.startsWith("mid") ? 0.85 : 1));
      root.add(g);
      g.updateMatrixWorld(true);
      const bb = new THREE.Box3().setFromObject(g), sz = bb.getSize(new THREE.Vector3());
      if (!zn.startsWith("far")) occ.push({ g, r: Math.max(sz.x, sz.z) * 0.45 });
    }
  }
}

/** one prop in front of the camera (cannon barrel pointing at the scene, barrel rim, ...) for point-of-view shots */
export function makeForeground(kind: string, color?: string) {
  const b = BUILDERS[kind]; if (!b) return null;
  const g = new THREE.Group();
  const part: PartFn = (geo, mat, x, y, zz, rx = 0, ry = 0, rz = 0) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, zz); m.rotation.set(rx, ry, rz); g.add(m); return m; };
  b(g, part, { kind, color }, rng(3));
  return g;
}

/** extra bases the old place list does not have */
/** places made for story settings the first eleven bases could not show (a bay with cliffs, a launch pad, a factory...). A broken build falls back to a plain field. */
const box = (g: THREE.Group, w: number, h: number, d: number, color: string, x: number, y: number, z: number, basic = false) => {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), basic ? flat(color) : lit(color)); m.position.set(x, y + h / 2, z); m.castShadow = m.receiveShadow = true; g.add(m); return m;
};
const sea = (g: THREE.Group, y = -0.4, color = "#1f93c4") => { const w = new THREE.Mesh(new THREE.PlaneGeometry(900, 900), flat(color)); w.rotation.x = -Math.PI / 2; w.position.y = y; g.add(w); };
const pines = (g: THREE.Group, r: () => number, x0: number, x1: number, y: number, z0: number, z1: number, n: number) => {
  for (let i = 0; i < n; i++) { const k = 1 + r() * 1.4, m = new THREE.Mesh(new THREE.ConeGeometry(1.1 * k, 3.4 * k, 7), lit(["#3f7f5e", "#4c9f47", "#357a4a"][Math.floor(r() * 3)])); m.position.set(x0 + r() * (x1 - x0), y + 1.7 * k, z0 + r() * (z1 - z0)); g.add(m); }
};
function newBase(place: string, g: THREE.Group, r: () => number) {
  if (place === "coast") {
    sea(g); box(g, 120, 0.8, 30, "#e7cf98", 0, -0.8, -1);
    box(g, 120, 0.25, 1.6, "#f4f8fb", 0, -0.45, -16.4, true);
    for (const s of [-1, 1]) { box(g, 20, 12, 34, "#b88a5c", s * 46, -0.8, -14); box(g, 20, 1.6, 34, "#5aa84a", s * 46, 11.2, -14); }
    for (let i = 0; i < 9; i++) { const m = new THREE.Mesh(new THREE.IcosahedronGeometry(1 + r(), 0), lit("#8f97a8")); m.scale.y = 0.7; m.position.set(-30 + r() * 60, 0.3, -12 - r() * 3); g.add(m); }
    return true;
  }
  if (place === "bay") {
    sea(g, -0.5, "#1c7fae"); box(g, 28, 0.8, 16, "#e1c890", 0, -0.8, 4);
    for (const s of [-1, 1]) { box(g, 18, 28, 80, "#7a6a52", s * 23, -0.8, -20); box(g, 18, 2.4, 80, "#3f7f4a", s * 23, 26.8, -20); pines(g, r, s * 23 - 8, s * 23 + 8, 29, -55, 10, 16); }
    box(g, 80, 32, 14, "#6e6350", 0, -0.8, -52); box(g, 80, 2.6, 14, "#3f7f4a", 0, 30.8, -52); pines(g, r, -34, 34, 33, -56, -48, 16);
    return true;
  }
  if (place === "factory") {
    box(g, 90, 0.5, 60, "#9aa3ad", 0, -0.5, -10); box(g, 90, 18, 1.2, "#b8a99a", 0, 0, -17);
    for (const s of [-1, 1]) box(g, 1.2, 18, 44, "#a89b8d", s * 18, 0, -4);
    for (let i = -3; i <= 3; i++) box(g, 3, 2.4, 0.3, "#9cbfea", i * 8, 9, -16.3, true);
    for (const y of [3.2, 5.4]) { const m = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 80, 12), lit("#c9693a")); m.rotation.z = Math.PI / 2; m.position.set(0, y, -16); g.add(m); }
    return true;
  }
  if (place === "launchpad") {
    const gr = new THREE.Mesh(new THREE.PlaneGeometry(300, 300), lit("#6aa84f")); gr.rotation.x = -Math.PI / 2; gr.position.y = -0.02; gr.receiveShadow = true; g.add(gr);
    box(g, 34, 0.4, 34, "#b9bcc4", 0, -0.4, -4); box(g, 12, 0.3, 10, "#3a3d46", 0, 0, -9);
    for (const sx of [-1, 1]) for (const sz of [-1, 1]) box(g, 0.5, 22, 0.5, "#d4413a", -11 + sx * 1.6, 0, -11 + sz * 1.6);
    for (let i = 1; i <= 6; i++) box(g, 3.7, 0.35, 0.35, "#d4413a", -11, i * 3.4, -12.8);
    return true;
  }
  if (place === "castle") {
    box(g, 44, 0.5, 36, "#c2baa8", 0, -0.5, -3); box(g, 44, 10, 2, "#b0a48e", 0, 0, -20); box(g, 5, 6, 2.2, "#3a2a20", 0, 0, -19.9, true);
    for (const s of [-1, 1]) box(g, 2, 10, 36, "#b0a48e", s * 21, 0, -3);
    for (let i = -10; i <= 10; i++) box(g, 1.3, 1.2, 2.2, "#b0a48e", i * 2, 10, -20);
    for (const sx of [-1, 1]) { const t = new THREE.Mesh(new THREE.CylinderGeometry(3.2, 3.5, 14, 14), lit("#a99d88")); t.position.set(sx * 21, 7, -20); t.castShadow = true; g.add(t); }
    return true;
  }
  if (place === "battlefield") {
    const gr = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), lit("#7a6544")); gr.rotation.x = -Math.PI / 2; gr.position.y = -0.02; gr.receiveShadow = true; g.add(gr);
    for (let i = 0; i < 14; i++) { const m = new THREE.Mesh(new THREE.SphereGeometry(1.2 + r(), 10, 6), lit("#5e4d33")); m.scale.y = 0.25; m.position.set(-26 + r() * 52, 0, -5 - r() * 22); g.add(m); }
    for (let i = 0; i < 12; i++) { const m = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.09, 1.6, 6), lit("#6b4a2c")); m.position.set(-24 + r() * 48, 0.8, -4 - r() * 18); m.rotation.z = (r() - 0.5) * 0.3; g.add(m); }
    return true;
  }
  return false;
}

export function extraBase(place: string, g: THREE.Group, r: () => number) {
  if (["coast", "bay", "factory", "launchpad", "castle", "battlefield"].includes(place)) {
    try { return newBase(place, g, r); } catch (e) { console.error("new base failed, using a field", place, e); g.clear(); return false; }
  }
  if (place !== "island") return false;
  const water = new THREE.Mesh(new THREE.PlaneGeometry(700, 700), flat("#1f93c4")); water.rotation.x = -Math.PI / 2; water.position.y = -0.4; g.add(water);
  const sand = new THREE.Mesh(new THREE.CylinderGeometry(22, 25, 0.8, 40), lit("#e7cf98")); sand.position.y = -0.4; sand.receiveShadow = true; g.add(sand);
  return true;
}

/** small ground clutter so a field never looks bare */
export function addClutter(root: THREE.Group, place: string, seed: number) {
  if (["room", "snow", "desert"].includes(place)) return;
  const kinds = place === "town" || place === "harbor" || place === "ship" || place === "bridge" ? ["crate", "barrel", "rock"] : ["bush", "flower", "rock", "bush"];
  const list: PropSpec[] = kinds.map((k, i) => ({ kind: k, zone: ["left", "right", "left_back", "right_back"][i % 4], count: 3, scale: k === "flower" ? 1.6 : 0.8 }));
  list.push({ kind: kinds[0], zone: "scatter", count: 6, scale: 0.9 });
  addProps(root, list, seed);
}
