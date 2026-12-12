// 3D stage v2 - driven from Python/Playwright:  await window.__load(spec)  then  window.__frame({...})  renders one frame.
// Views: "world" (Sculta scenery + cast), "hero" (hero object on a podium, turntable), "terrain" (cut-away landscape for process explainers).
// PBR materials + procedural environment light, soft shadows, ACES tone mapping, 3D particles, stick-figure or toon cast.
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { makePost } from "./post.js";
import { makeFigure, applyFace as applyToon, poseFigure as poseToon, TOD, SKIN, HAIR, CLOTH, GROUND, EMO } from "./toon.js";

const W = 540, H = 960;
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
document.body.appendChild(renderer.domElement);
const post = makePost(renderer, W, H);
const pmrem = new THREE.PMREMGenerator(renderer);
const ENV = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
const loader = new GLTFLoader();
let scene, cam, cast = [], spec = null, fxs = [], heroObj = null, terr = null;

// ---------- procedural textures
function canvasTex(w, h, draw, repeat = [1, 1]) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...repeat); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; return t;
}
const rnd = (() => { let s = 12345; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; })();
const tex = {
  wood: (base) => canvasTex(256, 256, (g, w, h) => { g.fillStyle = base; g.fillRect(0, 0, w, h); for (let i = 0; i < 8; i++) { g.fillStyle = `rgba(0,0,0,${.05 + rnd() * .08})`; g.fillRect(0, i * 32, w, 32 * rnd()); g.fillStyle = "rgba(0,0,0,.35)"; g.fillRect(0, i * 32, w, 2); } for (let i = 0; i < 260; i++) { g.fillStyle = `rgba(0,0,0,${rnd() * .1})`; g.fillRect(rnd() * w, rnd() * h, 30 + rnd() * 60, 1); } }),
  speckle: (base, n = 900, a = .16) => canvasTex(256, 256, (g, w, h) => { g.fillStyle = base; g.fillRect(0, 0, w, h); for (let i = 0; i < n; i++) { const d = rnd() > .5; g.fillStyle = d ? `rgba(0,0,0,${rnd() * a})` : `rgba(255,255,255,${rnd() * a})`; g.fillRect(rnd() * w, rnd() * h, 1 + rnd() * 3, 1 + rnd() * 3); } }),
  stone: (base) => canvasTex(256, 256, (g, w, h) => { g.fillStyle = base; g.fillRect(0, 0, w, h); for (let y = 0; y < 8; y++) for (let x = 0; x < 4; x++) { const ox = (y % 2) * 32; g.fillStyle = `rgba(${rnd() > .5 ? "0,0,0" : "255,255,255"},${rnd() * .08})`; g.fillRect(x * 64 + ox, y * 32, 64, 32); g.strokeStyle = "rgba(0,0,0,.35)"; g.lineWidth = 2; g.strokeRect(x * 64 + ox, y * 32, 64, 32); } }),
  soilLayers: () => canvasTex(64, 256, (g, w, h) => { const bands = [["#3a2418", 0], ["#5a3622", .16], ["#8a5a38", .36], ["#a9764a", .62], ["#7a6a60", .86]]; bands.forEach(([c, y], i) => { g.fillStyle = c; g.fillRect(0, y * h, w, (i < bands.length - 1 ? bands[i + 1][1] : 1) * h - y * h + 1); }); for (let i = 0; i < 400; i++) { g.fillStyle = `rgba(${rnd() > .5 ? "0,0,0" : "255,235,200"},${rnd() * .25})`; g.fillRect(rnd() * w, rnd() * h, 1 + rnd() * 3, 1 + rnd() * 3); } }),
};
const sprite = (() => { const c = document.createElement("canvas"); c.width = c.height = 64; const g = c.getContext("2d"); const r = g.createRadialGradient(32, 32, 0, 32, 32, 32); r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(.4, "rgba(255,255,255,.55)"); r.addColorStop(1, "rgba(255,255,255,0)"); g.fillStyle = r; g.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(c); })();

const pbr = (color, rough = .8, metal = 0, map = null) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, map });
const hash = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return x - Math.floor(x); };

// ---------- stick-figure cast (doodle explainer style)
const INKM = new THREE.MeshBasicMaterial({ color: 0x15101c, side: THREE.BackSide });
function ink(geo, mat, sc = 1.06) { const g = new THREE.Group(); const m = new THREE.Mesh(geo, mat); m.castShadow = true; g.add(m); const o = new THREE.Mesh(geo, INKM); o.scale.setScalar(sc); g.add(o); return g; }
function makeStick(c) {
  const skin = new THREE.Color(SKIN[c.skin] || SKIN.light).lerp(new THREE.Color("#ffffff"), .45), coat = CLOTH[c.outfit_color] || CLOTH.cobalt, acc = CLOTH[c.accent_color] || CLOTH.mustard;
  const hair = HAIR[c.hair_color] || HAIR.brown, limb = pbr("#26222c", .7), cm = pbr(coat, .65, 0), sk = pbr(skin, .6);
  const f = new THREE.Group(), parts = {};
  for (const s of [-1, 1]) {
    const leg = new THREE.Mesh(new THREE.CylinderGeometry(.055, .05, .95, 8), limb); leg.position.set(s * .13, .55, 0); leg.castShadow = true;
    const lg = new THREE.Group(); lg.position.set(s * .13, 1.02, 0); leg.position.set(0, -.47, 0); lg.add(leg);
    const shoe = ink(new THREE.SphereGeometry(.13, 12, 8), pbr("#18141a", .5)); shoe.scale.set(1, .5, 1.5); shoe.position.set(0, -.95, .06); lg.add(shoe);
    f.add(lg); parts["leg" + s] = lg;
  }
  const long = c.outfit === "dress" || c.outfit === "robe" || c.outfit === "apron";
  const torso = ink(new THREE.CylinderGeometry(.26, long ? .46 : .24, long ? 1.4 : 1.0, 20), cm); torso.position.y = long ? 1.45 : 1.55; f.add(torso);
  const belt = new THREE.Mesh(new THREE.CylinderGeometry(.25, .25, .07, 20), pbr("#2a1e18", .6)); belt.position.y = 1.2; f.add(belt);
  const col = new THREE.Mesh(new THREE.TorusGeometry(.2, .035, 8, 20), pbr(acc, .5)); col.rotation.x = Math.PI / 2; col.position.y = 2.03; f.add(col);
  for (let i = 0; i < 3; i++) { const b = new THREE.Mesh(new THREE.SphereGeometry(.028, 8, 6), pbr(acc, .3, .6)); b.position.set(.05, 1.85 - i * .22, .25); f.add(b); }
  for (const s of [-1, 1]) {
    const arm = new THREE.Group(); arm.position.set(s * .3, 1.98, 0);
    const up = new THREE.Mesh(new THREE.CylinderGeometry(.05, .045, .85, 8), cm); up.position.y = -.42; up.castShadow = true; arm.add(up);
    const hand = ink(new THREE.SphereGeometry(.085, 10, 8), sk); hand.position.y = -.88; arm.add(hand);
    f.add(arm); parts["arm" + s] = arm;
  }
  const head = new THREE.Group(); head.position.y = 2.62; f.add(head); parts.head = head;
  const sc = ink(new THREE.SphereGeometry(.52, 28, 22), sk, 1.045); sc.scale.set(.95, 1, .95); head.add(sc);
  const eyes = [], brows = [];
  for (const s of [-1, 1]) {
    const e = new THREE.Group(); e.position.set(s * .19, .06, .47);
    const w = new THREE.Mesh(new THREE.SphereGeometry(.105, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffffff })); w.scale.set(1, 1.15, .5); e.add(w);
    const p = new THREE.Mesh(new THREE.SphereGeometry(.052, 12, 10), new THREE.MeshBasicMaterial({ color: 0x15101c })); p.position.z = .05; p.scale.set(1, 1, .6); e.add(p);
    const lid = new THREE.Mesh(new THREE.SphereGeometry(.112, 16, 12), pbr(skin, .6)); lid.scale.set(1, 1.18, .55); lid.visible = false; e.add(lid);
    head.add(e); eyes.push({ e, p, lid, s });
    const b = new THREE.Mesh(new THREE.BoxGeometry(.2, .05, .04), new THREE.MeshBasicMaterial({ color: 0x15101c })); b.position.set(s * .19, .27, .49); head.add(b); brows.push({ b, s });
  }
  const mouth = new THREE.Mesh(new THREE.CircleGeometry(.09, 20), new THREE.MeshBasicMaterial({ color: 0x4a1620 })); mouth.position.set(0, -.2, .5); head.add(mouth);
  const nose = new THREE.Mesh(new THREE.SphereGeometry(.045, 8, 6), sk); nose.position.set(0, -.04, .52); head.add(nose);
  if (c.hair && c.hair !== "bald" && !["helmet", "bandana", "hood", "crown", "bonnet"].includes(c.headwear)) {
    const cap = new THREE.Mesh(new THREE.SphereGeometry(.545, 22, 14, 0, Math.PI * 2, 0, Math.PI * (c.hair === "long" ? .6 : .42)), pbr(hair, .8)); cap.scale.set(.96, 1.03, .97); cap.rotation.x = -.2; head.add(cap);
    if (c.hair === "long") { const back = new THREE.Mesh(new THREE.CylinderGeometry(.5, .42, 1.0, 16, 1, true), pbr(hair, .8)); back.material.side = THREE.DoubleSide; back.position.set(0, -.3, -.15); head.add(back); }
    if (c.hair === "spiky") for (let i = 0; i < 6; i++) { const sp = new THREE.Mesh(new THREE.ConeGeometry(.11, .32, 6), pbr(hair, .8)); const a = -.8 + i * .32; sp.position.set(Math.sin(a) * .4, .52 + Math.cos(a) * .1, 0); sp.rotation.z = -a * .6; head.add(sp); }
  }
  const hat = c.headwear, dark = pbr("#2b2733", .5), M = (g, m, y) => { const o = ink(g, m, 1.05); o.position.y = y; head.add(o); return o; };
  if (hat === "top_hat") { M(new THREE.CylinderGeometry(.3, .32, .55, 18), dark, .75); M(new THREE.CylinderGeometry(.58, .58, .05, 24), dark, .5); }
  else if (hat === "bowler") { M(new THREE.SphereGeometry(.38, 18, 12, 0, Math.PI * 2, 0, Math.PI / 2), dark, .5); M(new THREE.CylinderGeometry(.54, .54, .05, 24), dark, .5); }
  else if (hat === "cap" || hat === "navy_hat") { const m = pbr(hat === "navy_hat" ? "#222c5c" : coat, .6); const h = M(new THREE.SphereGeometry(.56, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2), m, .18); h.scale.y = .75; const v = M(new THREE.CylinderGeometry(.44, .44, .05, 20, 1, false, -1.2, 2.4), m, .2); v.position.z = .34; }
  else if (hat === "crown") M(new THREE.CylinderGeometry(.4, .34, .3, 8), pbr("#f0c438", .3, .8), .62);
  else if (hat === "helmet") M(new THREE.SphereGeometry(.6, 20, 12, 0, Math.PI * 2, 0, Math.PI * .55), pbr("#6b7458", .5, .4), .03);
  else if (hat === "bandana") { const b = M(new THREE.SphereGeometry(.57, 20, 12, 0, Math.PI * 2, 0, Math.PI * .38), pbr("#c43832", .7), .03); const st = new THREE.Mesh(new THREE.TorusGeometry(.5, .045, 6, 24), pbr("#ffffff", .7)); st.rotation.x = Math.PI / 2; st.position.y = .33; head.add(st); }
  else if (hat === "hood") M(new THREE.SphereGeometry(.62, 20, 12, 0, Math.PI * 2, 0, Math.PI * .75), pbr(coat, .8), 0);
  if (c.facial_hair === "mustache" || c.facial_hair === "beard") { const m = new THREE.Mesh(new THREE.CapsuleGeometry(.04, .24, 4, 8), pbr(hair, .8)); m.rotation.z = Math.PI / 2; m.position.set(0, -.12, .5); head.add(m); }
  if (c.facial_hair === "beard" || c.facial_hair === "goatee") { const b = new THREE.Mesh(new THREE.SphereGeometry(.36, 14, 10), pbr(hair, .85)); b.scale.set(c.facial_hair === "goatee" ? .35 : .85, .65, .5); b.position.set(0, -.36, .22); head.add(b); }
  if (c.glasses) for (const s of [-1, 1]) { const g = new THREE.Mesh(new THREE.TorusGeometry(.12, .014, 8, 24), new THREE.MeshBasicMaterial({ color: 0x15101c })); g.position.set(s * .19, .06, .55); head.add(g); }
  f.traverse((o) => { if (o.isMesh) o.castShadow = true; });
  f.userData = { parts, eyes, brows, mouth, c, stick: true, head };
  return f;
}
function faceStick(f, emo, blink, talk, t) {
  const { eyes, brows, mouth } = f.userData; const [bi, bo, es, st] = EMO[emo] || EMO.neutral;
  for (const { e, p, lid, s } of eyes) { e.scale.set(es, es, 1); lid.visible = blink; p.position.x = Math.sin(t * .7) * .012; }
  for (const { b, s } of brows) { b.rotation.z = -s * (bi * 3.2) + (st === 4 && s > 0 ? .25 : 0); b.position.y = .27 - bo * .5 + (emo === "surprised" || emo === "scared" ? .07 : 0) + (st === 4 && s > 0 ? .04 : 0); }
  const open = talk === 0 ? (st === 3 ? .5 : 0) : talk === 1 ? .55 : 1;
  mouth.scale.set(talk ? 1 : (st === 3 ? .6 : 1.15), Math.max(.12, open), 1); mouth.position.y = -.2 - (talk === 2 ? .02 : 0); mouth.rotation.z = st === 4 && !talk ? .15 : 0;
}
function poseStick(f, pose, t) {
  const { parts } = f.userData; const sw = Math.sin(t * 2.2);
  parts["arm-1"].rotation.set(0, 0, .12); parts["arm1"].rotation.set(0, 0, -.12); parts["leg-1"].rotation.x = 0; parts["leg1"].rotation.x = 0;
  if (pose === "point") parts["arm1"].rotation.set(-1.45, 0, -.2);
  else if (pose === "hands_up") { parts["arm-1"].rotation.set(0, 0, 2.7); parts["arm1"].rotation.set(0, 0, -2.7); }
  else if (pose === "hold") { parts["arm-1"].rotation.set(-1.0, 0, .5); parts["arm1"].rotation.set(-1.0, 0, -.5); }
  else if (pose === "walk") { parts["arm-1"].rotation.x = sw * .6; parts["arm1"].rotation.x = -sw * .6; parts["leg-1"].rotation.x = -sw * .5; parts["leg1"].rotation.x = sw * .5; }
  f.position.y = (pose === "walk" ? Math.abs(sw) * .05 : 0) + Math.sin(t * 2) * .012;
}

// ---------- particles (deterministic functions of time)
const FXDEF = {
  sparks: { n: 90, size: .09, add: true, col: 0xffb040, fn: (i, t, o) => { const T = (t * .8 + hash(i)) % 1; const a = hash(i, 1) * 6.28, v = 1.5 + hash(i, 2) * 2.5; o.set(Math.cos(a) * v * T, 1.2 + Math.sin(a * .5) * v * T - 3 * T * T, Math.sin(a) * v * T * .6); return 1 - T; } },
  embers: { n: 70, size: .07, add: true, col: 0xff7a30, fn: (i, t, o) => { const T = (t * .25 + hash(i)) % 1; o.set((hash(i, 1) - .5) * 6 + Math.sin(t + i) * .3, T * 5, (hash(i, 2) - .5) * 3); return Math.sin(T * 3.14); } },
  steam: { n: 40, size: .9, add: false, col: 0xf2f4f8, op: .22, fn: (i, t, o) => { const T = (t * .35 + hash(i)) % 1; o.set(.6 + (hash(i, 1) - .5) * .5 + Math.sin(T * 6 + i) * .15, .8 + T * 2.6, (hash(i, 2) - .5) * .5); return Math.sin(T * 3.14); } },
  smoke: { n: 36, size: 1.5, add: false, col: 0x4a4650, op: .35, fn: (i, t, o) => { const T = (t * .18 + hash(i)) % 1; o.set((hash(i, 1) - .5) * 1.2 + T * 1.2, .6 + T * 4.5, (hash(i, 2) - .5) * 1.2); return Math.sin(T * 3.14); } },
  dust: { n: 120, size: .08, add: false, col: 0xe8d2a8, op: .5, fn: (i, t, o) => { const T = (t * .1 + hash(i)) % 1; o.set(-5 + T * 10, hash(i, 1) * 3, (hash(i, 2) - .5) * 5); return .7; } },
  rain: { n: 340, size: .07, add: false, col: 0xbcd8ff, op: .75, fn: (i, t, o) => { const T = (t * 1.6 + hash(i)) % 1; o.set((hash(i, 1) - .5) * 14, 7 - T * 7.5, (hash(i, 2) - .5) * 10); return 1; } },
  snow: { n: 200, size: .09, add: false, col: 0xffffff, op: .9, fn: (i, t, o) => { const T = (t * .22 + hash(i)) % 1; o.set((hash(i, 1) - .5) * 12 + Math.sin(t + i) * .3, 6 - T * 6.5, (hash(i, 2) - .5) * 8); return 1; } },
  glow: { n: 6, size: 5, add: true, col: 0xffc060, op: .16, fn: (i, t, o) => { o.set(0, 1.3, -.5 - i * .1); return .6 + .4 * Math.sin(t * 2 + i); } },
};
function makeFx(kind) {
  const d = FXDEF[kind]; if (!d) return null;
  const geo = new THREE.BufferGeometry(); geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(d.n * 3), 3));
  const m = new THREE.PointsMaterial({ color: d.col, size: d.size, map: sprite, transparent: true, opacity: d.op ?? 1, depthWrite: false, blending: d.add ? THREE.AdditiveBlending : THREE.NormalBlending, sizeAttenuation: true });
  const p = new THREE.Points(geo, m); p.frustumCulled = false; p.userData = { d, base: d.op ?? 1 }; return p;
}
function updateFx(t) {
  const o = new THREE.Vector3();
  for (const p of fxs) { const a = p.geometry.attributes.position; let fade = 1; for (let i = 0; i < p.userData.d.n; i++) { fade = p.userData.d.fn(i, t, o); a.setXYZ(i, o.x, o.y, o.z); } a.needsUpdate = true; if (p.userData.d.add) p.material.opacity = Math.max(.1, Math.min(1, p.userData.base * (p.userData.d.add ? 1 : fade))); }
}

// ---------- ground / world
function groundFor(loc) {
  const t = { harbor: ["wood", "#8c623e"], ship_deck: ["wood", "#96683f"], city_street: ["stone", "#6a6a7a"], old_town: ["stone", "#9a7a62"], desert: ["speckle", "#eeb670"], snow: ["speckle", "#e8eefa"], forest: ["speckle", "#46703f"], mountains: ["speckle", "#467a5a"], battlefield: ["speckle", "#705c4c"], interior: ["wood", "#704688"], library: ["wood", "#5a3a2a"], office: ["speckle", "#5c608c"], courtroom: ["wood", "#6e4632"], lab: ["speckle", "#bcc6cc"] }[loc] || ["speckle", "#5c5c6c"];
  const map = tex[t[0]](t[1]); map.repeat.set(24, 24);
  const m = pbr(0xffffff, loc === "sea" ? .15 : .85, loc === "sea" ? .1 : 0, map); if (loc === "sea") { m.map = null; m.color = new THREE.Color("#1e5a96"); }
  return m;
}
function addLights(T, shadowR = 9) {
  scene.add(new THREE.HemisphereLight(new THREE.Color(T.top).lerp(new THREE.Color("#ffffff"), .5), new THREE.Color(T.bot).multiplyScalar(.7), T.amb * 1.1));
  const sun = new THREE.DirectionalLight(T.sun, T.si * 1.2); sun.position.set(...T.dir); sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024); const c = sun.shadow.camera; c.left = -shadowR; c.right = shadowR; c.top = shadowR; c.bottom = -shadowR; c.near = 1; c.far = 60; sun.shadow.bias = -.0006; sun.shadow.normalBias = .03;
  scene.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, .7); fill.position.set(1, 3, 9); scene.add(fill);
}
function skyBg(T) {
  const cv = document.createElement("canvas"); cv.width = 4; cv.height = 256; const g = cv.getContext("2d");
  const gr = g.createLinearGradient(0, 0, 0, 256); gr.addColorStop(0, T.top); gr.addColorStop(1, T.bot); g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return t;
}
function fitGLB(root, size) {
  const b = new THREE.Box3().setFromObject(root), s = b.getSize(new THREE.Vector3()), c = b.getCenter(new THREE.Vector3());
  const k = size / Math.max(s.x, s.y, s.z, 1e-3); root.scale.setScalar(k); root.position.set(-c.x * k, -b.min.y * k, -c.z * k);
}
const loadGLB = (url) => new Promise((res) => loader.load(url, (g) => res(g.scene), undefined, () => res(null)));

async function buildWorld(s, T) {
  scene.background = skyBg(T); scene.fog = new THREE.Fog(new THREE.Color(T.bot), 30, 100);
  addLights(T);
  if (s.tod === "night" || s.tod === "dusk") { const m = new THREE.Mesh(new THREE.SphereGeometry(2.2, 24, 18), new THREE.MeshBasicMaterial({ color: 0xf6f0ce, fog: false })); m.position.set(14, 17, -42); scene.add(m); }
  const gnd = new THREE.Mesh(new THREE.CircleGeometry(80, 48), groundFor(s.loc)); gnd.rotation.x = -Math.PI / 2; gnd.position.y = -.02; gnd.receiveShadow = true; scene.add(gnd);
  if (s.glb) { const g = await loadGLB(s.glb); if (g) { g.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; if (o.material && o.material.emissive && o.material.emissive.getHex() > 0) { o.material = new THREE.MeshBasicMaterial({ color: o.material.emissive.clone().add(o.material.color.clone().multiplyScalar(.25)) }); } else if (o.material) { o.material.roughness = Math.max(.55, o.material.roughness ?? .8); } } }); scene.add(g); } }
}
async function buildHero(s, T) {
  const warm = { day: ["#e9b36a", "#8d5a2a"], sunset: ["#f0a458", "#7a3a22"], dusk: ["#a0507a", "#2a1a44"], night: ["#27306a", "#0a0c24"], dawn: ["#f2bc8a", "#8a5a62"], overcast: ["#9aa3b4", "#4a5062"] }[s.tod] || ["#e9b36a", "#8d5a2a"];
  const cv = document.createElement("canvas"); cv.width = 4; cv.height = 256; const g = cv.getContext("2d"); const gr = g.createLinearGradient(0, 0, 0, 256); gr.addColorStop(0, warm[0]); gr.addColorStop(1, warm[1]); g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
  const bg = new THREE.CanvasTexture(cv); bg.colorSpace = THREE.SRGBColorSpace; scene.background = bg; scene.fog = new THREE.Fog(new THREE.Color(warm[1]), 14, 40);
  scene.add(new THREE.HemisphereLight(0xfff0e0, new THREE.Color(warm[1]), .9));
  const key = new THREE.SpotLight(0xfff0d8, 90, 30, .6, .5); key.position.set(3.5, 6, 4); key.target.position.set(0, 1, 0); key.castShadow = true; key.shadow.mapSize.set(1024, 1024); key.shadow.bias = -.0004; scene.add(key, key.target);
  const rim = new THREE.DirectionalLight(0xffb070, 2.2); rim.position.set(-5, 3, -4); scene.add(rim);
  const pod = new THREE.Mesh(new THREE.CylinderGeometry(1.45, 1.55, .42, 48), pbr("#17151c", .22, .5)); pod.position.y = -.21; pod.receiveShadow = true; scene.add(pod);
  const ring = new THREE.Mesh(new THREE.TorusGeometry(1.45, .03, 8, 64), pbr("#e8b234", .3, .9)); ring.rotation.x = Math.PI / 2; scene.add(ring);
  const floor = new THREE.Mesh(new THREE.CircleGeometry(40, 48), pbr(warm[1], .9)); floor.rotation.x = -Math.PI / 2; floor.position.y = -.42; floor.receiveShadow = true; scene.add(floor);
  if (s.glb) { const g2 = await loadGLB(s.glb); if (g2) { g2.traverse((o) => { if (o.isMesh) { o.castShadow = o.receiveShadow = true; if (o.material) o.material.envMapIntensity = 1.2; } }); const holder = new THREE.Group(); holder.add(g2); fitGLB(g2, s.heroSize || 1.6); scene.add(holder); heroObj = holder; } }
}
function buildTerrain(s, T) {
  const P = s.terrain || {}; const slope = P.slope ?? .5; { const cv = document.createElement("canvas"); cv.width = 4; cv.height = 256; const g = cv.getContext("2d"); const gr = g.createLinearGradient(0, 0, 0, 256); gr.addColorStop(0, "#4f95e0"); gr.addColorStop(.6, "#bfe3f5"); gr.addColorStop(1, "#f6efd2"); g.fillStyle = gr; g.fillRect(0, 0, 4, 256); const bt = new THREE.CanvasTexture(cv); bt.colorSpace = THREE.SRGBColorSpace; scene.background = bt; } scene.fog = new THREE.Fog(new THREE.Color("#cfe8f0"), 30, 90);
  addLights({ ...T, si: 2.6, amb: 1.0, dir: [-6, 9, 5] }, 12); scene.environment = ENV;
  const Wd = 16, D = 10, surf = (x, z) => slope * (D / 2 - z) * .55 + .15 * Math.sin(x * .55 + z * .4) + .08 * Math.sin(x * 1.3 - z);
  const geo = new THREE.PlaneGeometry(Wd, D, 64, 40); geo.rotateX(-Math.PI / 2); const p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) p.setY(i, surf(p.getX(i), p.getZ(i))); geo.computeVertexNormals();
  const soil = tex.speckle(P.crop === false ? "#7a5030" : "#6e4528", 1400, .22); soil.repeat.set(6, 4);
  const top = new THREE.Mesh(geo, pbr(0xffffff, .95, 0, soil)); top.receiveShadow = top.castShadow = true; scene.add(top);
  const prof = []; for (let k = 0; k <= 40; k++) { const z = -D / 2 + (k / 40) * D; prof.push(new THREE.Vector2(z, surf(-Wd / 2, z))); }
  const sh = new THREE.Shape(); sh.moveTo(prof[0].x, -3.2); prof.forEach((q) => sh.lineTo(q.x, q.y)); sh.lineTo(prof[prof.length - 1].x, -3.2); sh.closePath();
  const sg = new THREE.ShapeGeometry(sh); const sl = tex.soilLayers(); sl.repeat.set(.001, 1 / 6.6); sl.offset.set(0, 3.5 / 6.6); const wall = new THREE.Mesh(sg, pbr(0xffffff, 1, 0, sl)); wall.rotation.y = Math.PI / 2; wall.position.x = -Wd / 2; scene.add(wall);
  const sl2 = tex.soilLayers(); sl2.repeat.set(.001, 1); const front = new THREE.Mesh(new THREE.PlaneGeometry(Wd, 3.4), pbr(0xffffff, 1, 0, sl2)); front.position.set(0, surf(0, D / 2) - 1.7, D / 2); scene.add(front);
  if (P.grass !== false) {
    const n = 1800, gm = new THREE.InstancedMesh(new THREE.ConeGeometry(.045, .55, 4), pbr(0xffffff, .8), n), d = new THREE.Object3D(), col = new THREE.Color();
    for (let i = 0; i < n; i++) { const x = (hash(i, 1) - .5) * Wd, z = (hash(i, 2) - .5) * D, h = .5 + hash(i, 3) * .7; d.position.set(x, surf(x, z) + .27 * h, z); d.scale.set(1, h, 1); d.rotation.set((hash(i, 4) - .5) * .35, 0, (hash(i, 5) - .5) * .35); d.updateMatrix(); gm.setMatrixAt(i, d.matrix); gm.setColorAt(i, col.setHSL(.27 + hash(i, 6) * .06, .6, .05 + hash(i, 7) * .1)); }
    gm.castShadow = true; scene.add(gm);
  }
  const L = P.lines ?? 0; terr = { lines: [] };
  for (let k = 0; k < L; k++) {
    const z = -D / 2 + 1 + (k + .5) * ((D - 2) / Math.max(1, L)); const pts = []; for (let i = 0; i <= 60; i++) { const x = -Wd / 2 + (i / 60) * Wd; pts.push(new THREE.Vector3(x, surf(x, z + .5 * Math.sin(x * .35 + k)) + .05, z + .5 * Math.sin(x * .35 + k))); }
    const tube = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 120, .045, 6), new THREE.MeshBasicMaterial({ color: 0x86ffae })); tube.userData.count = tube.geometry.index.count; scene.add(tube); terr.lines.push(tube);
  }
  terr.surf = surf;
}

window.__load = async (s) => {
  spec = s; scene = new THREE.Scene(); cast = []; fxs = []; heroObj = null; terr = null; scene.environment = ENV;
  const T = TOD[s.tod] || TOD.sunset; const view = s.view || "world";
  if (view === "hero") await buildHero(s, T); else if (view === "terrain") buildTerrain(s, T); else await buildWorld(s, T);
  const chars = view === "hero" ? [] : (s.characters || []), n = chars.length, stick = (s.castStyle || "stick") === "stick";
  chars.forEach((ch, i) => {
    const f = stick ? makeStick(ch.spec) : makeFigure(ch.spec); const x = n === 1 ? 0 : (i - (n - 1) / 2) * (s.shot === "wide" ? 2.2 : 1.7);
    if (view === "terrain") { f.position.set(5 + i * 1.4, terr.surf(5 + i * 1.4, 1) , 1); f.scale.setScalar(.8); } else f.position.x = x;
    f.rotation.y = n === 1 ? 0 : (i - (n - 1) / 2) * -.28; f.userData.base = x; f.userData.emo = ch.emotion || "neutral"; f.userData.pose = ch.pose || "idle";
    scene.add(f); cast.push(f);
  });
  for (const k of (s.fx3d || []).slice(0, 3)) { const p = makeFx(k); if (p) { if (view === "hero" && k !== "glow") p.position.set(0, .3, 0); scene.add(p); fxs.push(p); } }
  cam = new THREE.PerspectiveCamera(40, W / H, .1, 200);
  window.__ready = true;
};

window.__frame = ({ u, talk, blink, beat, t, kind }) => {
  const view = spec.view || "world", sh = spec.shot || "medium", n = cast.length || 1;
  let k = 1, dx = 0, dy = 0;
  if (kind === "push_in") k = 1.0 - .22 * u; else if (kind === "pull_out") k = .8 + .22 * u;
  else if (kind === "pan_left") dx = (.5 - u) * 2.4; else if (kind === "pan_right") dx = (u - .5) * 2.4;
  else if (kind === "tilt_up") dy = (u - .5) * -1.2; else if (kind === "crash_zoom") k = 1 - .3 * (1 - Math.exp(-6 * u)); else { dx = Math.sin(u * 6.28) * .5; k = .96 + .04 * Math.sin(u * 3.14); }
  k -= .02 * Math.exp(-(beat || 0) / .11);
  if (view === "hero") {
    const close = sh === "closeup" ? .72 : sh === "medium" ? .95 : 1.2; const r = 5.6 * close * k, a = t * .55 + (spec.heroPhase || 0);
    if (heroObj) heroObj.rotation.y = t * .6; cam.fov = 38; cam.updateProjectionMatrix();
    cam.position.set(Math.sin(a * .3) * r * .35 + dx, 1.5 + dy * .8 + (sh === "closeup" ? .1 : .5), r); cam.lookAt(dx * .3, .95 + (sh === "closeup" ? .05 : 0), 0);
  } else if (view === "terrain") {
    const a = -.9 + u * .9 + dx * .1; cam.fov = 42; cam.updateProjectionMatrix();
    const r = (sh === "closeup" ? 8 : sh === "medium" ? 11 : 15) * k; cam.position.set(Math.sin(a) * r - 2, (sh === "closeup" ? 4 : 6.5) + dy, Math.cos(a) * r + 2); cam.lookAt(dx * .4, .3, 0);
    if (terr) terr.lines.forEach((tb, i) => { const f = Math.max(0, Math.min(1, (u * 1.4 - i * .12) / .5)); tb.geometry.setDrawRange(0, Math.floor(tb.userData.count * f)); });
  } else {
    let dist = sh === "wide" ? 10.5 : sh === "medium" ? 5.8 : 4.3, h = sh === "wide" ? 2.4 : 2.0, ty = sh === "wide" ? 1.7 : sh === "medium" ? 1.9 : 2.2;
    if (n > 1) dist *= 1.0 + .25 * (n - 1);
    cam.fov = 40; cam.updateProjectionMatrix();
    cam.position.set(dx + .9 * Math.sin(u * .8 - .4) * (sh === "wide" ? 1.5 : 1), h + dy + (sh === "closeup" ? 0 : .2), dist * k); cam.lookAt(dx * .5, ty + dy * .4, 0);
  }
  cast.forEach((f, i) => {
    const st = f.userData.stick; (st ? poseStick : poseToon)(f, f.userData.pose, t + i);
    (st ? faceStick : applyToon)(f, f.userData.emo, blink, i === 0 ? talk : 0, t);
    f.userData.head.rotation.y = Math.sin(t * .6 + i) * .08 + (i === 0 && talk ? Math.sin(t * 9) * .02 : 0); f.userData.head.rotation.x = i === 0 && talk ? .03 : 0;
    f.scale.setScalar((view === "terrain" ? .8 : 1) * (1 + Math.sin(t * 2 + i) * .006));
  });
  updateFx(t);
  // dutch roll + slow push (reference camera grammar)
  const roll = kind === "tilt_up" ? .07 * (1 - Math.exp(-5 * u)) : kind === "crash_zoom" ? .05 * Math.exp(-4 * u) : .012 * Math.sin(u * 3.1);
  cam.rotateZ(roll);
  const fd = cam.position.distanceTo(new THREE.Vector3(view === "hero" ? 0 : cast.length ? 0 : 0, view === "hero" ? .9 : view === "terrain" ? .3 : 1.7, 0));
  post.params({ focus: fd, cInf: view === "terrain" ? 3 : view === "hero" ? 5.5 : sh === "wide" ? 4 : 7 });
  post.render(scene, cam, [...cast, ...fxs]);
  return true;
};
