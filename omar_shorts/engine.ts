// Omar's YouTube shorts: data-driven version of the cartoon-3d-short look (flat cards in a toon 3D world).
// Reuses the skill's template modules (downloaded at run time, aliased as "tpl").
import * as THREE from "three";
import { EffectComposer, RenderPass, EffectPass, ToneMappingEffect, ToneMappingMode } from "postprocessing";
import { Pen, bodyFront, SKINS, fxBurst, fxSplash, fxPuff, fxStars, fxRing, type Outfit } from "tpl/toon";
import { addProps, addClutter, extraBase, makeForeground, type PropSpec, type Occ } from "./props";
import { Batch, house } from "tpl/build";
import { makeBody, poseBody, type Body } from "./body3d";
import { grassHD, cobbleHD, planksHD, cloudHD, rep, rng, CLOUD_DAY, CLOUD_GOLD } from "tpl/paint";
import { TONE, twoTone, untone } from "tpl/shade";
import { LIGHTS, LOOK } from "tpl/lights";
import { InkPass, NOINK } from "tpl/ink";
import { LensBlur } from "tpl/lensblur";
import { GradeEffect, GRADES } from "tpl/grade";

type Char = { cast: number; expr: string; expr2?: string; action: string; slot?: string; scale?: number };
type Shot = { start: number; end: number; world: number; camera: string; foreground?: string; focus?: number; shake?: number; dutch?: number; fx?: string; fx_at?: number; characters: Char[] };
type WorldSpec = { place: string; time: "day" | "golden"; ground?: string; sky?: { top: string; mid: string; hor: string }; props: PropSpec[] };
type Spec = { worlds: WorldSpec[]; cast: any[]; scenes: Shot[]; caps: { t0: number; t1: number; text: string }[]; hook?: { text: string; t1: number } | null; char3d?: boolean };

const W = innerWidth, H = innerHeight;
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.setSize(W, H); renderer.shadowMap.enabled = true; document.body.appendChild(renderer.domElement);

const lit = (color: string, map?: THREE.Texture) => twoTone(new THREE.MeshLambertMaterial({ color, map: map ?? null }));
const mesh = (g: THREE.Group, geo: THREE.BufferGeometry, mat: THREE.Material, x: number, y: number, z: number) => {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; g.add(m); return m;
};

function world(place: string, seed: number) {
  const g = new THREE.Group(), r = rng(seed);
  if (extraBase(place, g, r)) return g;
  const groundMat = place === "town" || place === "harbor" ? lit("#ffffff", rep(cobbleHD(), 80, 80))
    : place === "room" || place === "bridge" || place === "ship" ? lit("#ffffff", rep(planksHD(), place === "room" ? 90 : 40, place === "room" ? 90 : 40))
    : place === "desert" ? lit("#e3c488") : place === "snow" ? lit("#eef3fa") : lit("#a9b88f", rep(grassHD(), 80, 80));
  const ground = mesh(g, new THREE.PlaneGeometry(place === "bridge" ? 9 : place === "ship" ? 10 : 400, place === "bridge" ? 140 : place === "ship" ? 18 : 400), groundMat, 0, 0, place === "bridge" ? -40 : place === "ship" ? -2 : 0);
  ground.rotation.x = -Math.PI / 2; ground.castShadow = false;
  const tree = (x: number, z: number, s: number) => {
    mesh(g, new THREE.CylinderGeometry(0.18 * s, 0.28 * s, 2.2 * s, 8), lit("#8a5a3c"), x, 1.1 * s, z);
    mesh(g, new THREE.IcosahedronGeometry(1.3 * s, 1), lit(["#62ae4c", "#56a447", "#72b853"][Math.floor(r() * 3)]), x, 3 * s, z);
  };
  if (place === "town" || place === "harbor") {
    const b = new Batch(); let i = seed;
    for (const side of [-1, 1]) for (let z = 6; z > -70; z -= 8.5)
      house(b, side * 9.5, z, -side * Math.PI / 2, 7.5, 6, [7, 8.4, 9.8][++i % 3], i, 0);
    for (let x = -14; x <= 14; x += 9) house(b, x, -82, 0, 8, 6, 8.4, ++i, 0);
    b.build(g);
  }
  if (place === "harbor") {
    const water = mesh(g, new THREE.PlaneGeometry(14, 90), new THREE.MeshBasicMaterial({ color: untone("#167fb2") }), 0, 0.03, -52);
    water.rotation.x = -Math.PI / 2;
    mesh(g, new THREE.BoxGeometry(3, 1.2, 7), lit("#8a5a3c"), 1, 0.6, -24);
    mesh(g, new THREE.CylinderGeometry(0.12, 0.12, 7, 8), lit("#7a4f33"), 1, 4, -24);
    mesh(g, new THREE.BoxGeometry(3.6, 3, 0.1), lit("#f1efe6"), 1, 5.4, -24);
  }
  if (place === "field" || place === "park" || place === "mountain") {
    for (let i = 0; i < (place === "park" ? 34 : 16); i++) {
      const side = r() < 0.5 ? -1 : 1;
      tree(side * (5 + r() * 18), 4 - r() * 60, 0.8 + r() * 0.7);
    }
    for (let i = 0; i < 9; i++) {
      const rad = 12 + r() * 14, peak = place === "mountain";
      mesh(g, peak ? new THREE.ConeGeometry(rad, rad * 1.7, 7) : new THREE.SphereGeometry(rad, 24, 12), lit(peak ? "#8f97a8" : "#6aab4f"),
        -70 + i * 18 + r() * 8, peak ? rad * 0.8 : -rad * 0.55, -75 - r() * 30);
    }
  }
  if (place === "room") {
    mesh(g, new THREE.BoxGeometry(16, 8, 0.3), lit("#d8a95f"), 0, 4, -9);
    for (const s of [-1, 1]) mesh(g, new THREE.BoxGeometry(0.3, 8, 20), lit("#ecdab2"), s * 6.5, 4, 0);
    for (const x of [-3, 3]) { mesh(g, new THREE.BoxGeometry(2, 2.4, 0.2), lit("#7a4f33"), x, 4, -8.8); mesh(g, new THREE.BoxGeometry(1.7, 2.1, 0.1), new THREE.MeshBasicMaterial({ color: untone("#9cbfea") }), x, 4, -8.65); }
    mesh(g, new THREE.BoxGeometry(2.6, 0.2, 1.3), lit("#a8724a"), 3, 1, -5);
    for (const x of [1.9, 4.1]) mesh(g, new THREE.BoxGeometry(0.15, 1, 0.15), lit("#7a4f33"), x, 0.5, -5);
  }
  if (place === "bridge") {
    const water = mesh(g, new THREE.PlaneGeometry(400, 400), new THREE.MeshBasicMaterial({ color: untone("#167fb2") }), 0, -5, 0);
    water.rotation.x = -Math.PI / 2; water.castShadow = false;
    for (const z of [10, -50]) for (const sx of [-1, 1]) mesh(g, new THREE.BoxGeometry(0.9, 9, 0.9), lit("#4a4f5c"), sx * 4.6, 4, z);
    for (const sx of [-1, 1]) {
      mesh(g, new THREE.BoxGeometry(0.12, 0.12, 140), lit("#4a4f5c"), sx * 4.4, 1.0, -40);
      for (let z = 12; z > -110; z -= 3) mesh(g, new THREE.BoxGeometry(0.1, 1.0, 0.1), lit("#4a4f5c"), sx * 4.4, 0.5, z);
    }
    for (let i = 0; i < 8; i++) { const sz = 18 + r() * 10; mesh(g, new THREE.SphereGeometry(sz, 20, 10), lit("#6aab4f"), (i % 2 ? -1 : 1) * (50 + r() * 40), -sz * 0.7, -40 - i * 20); }
  }
  if (place === "ship") {
    const water = mesh(g, new THREE.PlaneGeometry(600, 600), new THREE.MeshBasicMaterial({ color: untone("#1c86be") }), 0, -0.6, 0);
    water.rotation.x = -Math.PI / 2; water.castShadow = false;
    mesh(g, new THREE.CylinderGeometry(0.2, 0.26, 12, 8), lit("#7a4f33"), 0, 6, -6);
    mesh(g, new THREE.BoxGeometry(5.5, 7, 0.1), lit("#f1efe6"), 0, 6.8, -5.8);
    for (const sx of [-1, 1]) mesh(g, new THREE.BoxGeometry(0.2, 0.9, 16), lit("#8a5a3c"), sx * 4.9, 0.45, -2);
  }
  if (place === "desert") {
    for (let i = 0; i < 12; i++) { const side = r() < 0.5 ? -1 : 1, x = side * (5 + r() * 25), z = 3 - r() * 60, h = 1.6 + r() * 1.5;
      mesh(g, new THREE.CylinderGeometry(0.25, 0.3, h, 8), lit("#5f9a4a"), x, h / 2, z); mesh(g, new THREE.CylinderGeometry(0.16, 0.18, 0.9, 8), lit("#5f9a4a"), x + 0.45, h * 0.65, z); }
    for (let i = 0; i < 6; i++) { const w = 14 + r() * 14; mesh(g, new THREE.BoxGeometry(w, 10 + r() * 14, 10), lit(["#c8713f", "#b9633a", "#d98a52"][i % 3]), -90 + i * 36, 6, -110 - r() * 20); }
  }
  if (place === "snow") {
    for (let i = 0; i < 26; i++) { const side = r() < 0.5 ? -1 : 1, x = side * (4 + r() * 24), z = 5 - r() * 70, k = 0.9 + r() * 0.8;
      mesh(g, new THREE.CylinderGeometry(0.15 * k, 0.2 * k, 1.2 * k, 6), lit("#6b4a33"), x, 0.6 * k, z); mesh(g, new THREE.ConeGeometry(1.5 * k, 4 * k, 8), lit("#3f7f5e"), x, 3.0 * k, z); mesh(g, new THREE.ConeGeometry(0.9 * k, 2 * k, 8), lit("#f2f6fb"), x, 4.6 * k, z); }
    for (let i = 0; i < 7; i++) { const rad = 14 + r() * 14; mesh(g, new THREE.ConeGeometry(rad, rad * 1.8, 7), lit("#dfe7f2"), -80 + i * 28, rad * 0.8, -95 - r() * 25); }
  }
  return g;
}

const HATS = new Set(["tricorn", "bandana", "cap", "tophat", "hardhat", "peaked", "helmet", "bowler", "cowboy", "sailor", "chef", "crown", "beret", "beanie", "shako", "shako_tall", "hair", "bonnet"]);
const hexOk = (v: any, d?: string): string | undefined => (typeof v === "string" && /^#[0-9a-fA-F]{6}$/.test(v) ? v : d);

/** story-driven outfit: every colour / hat / accessory comes from the director's cast list */
function outfitFrom(c: any): Outfit {
  const build = ["adult", "stout", "kid"].includes(c.build) ? c.build : "adult";
  const o: Outfit = { jacket: hexOk(c.jacket, "#3f6fb5")!, pants: hexOk(c.pants, "#3b3f52")!, boots: hexOk(c.boots, "#4a3426")!, build };
  o.skin = hexOk(c.skin) ?? SKINS[Math.abs(Number(c.skin) || 0) % 4];
  const hat = HATS.has(c.hat) ? c.hat : null;
  if (hat) {
    o.hat = hat;
    if (hat === "cap") o.cap = hexOk(c.hat_color, "#e2453c");
    else if (hat === "hair") o.hair = hexOk(c.hat_color ?? c.hair, "#5a3b2a");
    else if (hat !== "shako" && hat !== "shako_tall") o.hatCol = hexOk(c.hat_color);
  }
  o.stripe = hexOk(c.stripe); o.beard = hexOk(c.beard); o.moustache = hexOk(c.moustache); o.scarf = hexOk(c.scarf); o.apron = hexOk(c.apron);
  o.glasses = !!c.glasses; o.patch = !!c.patch; o.dress = hexOk(c.dress); o.belt = hexOk(c.belt) ?? null;
  return o;
}

// ---- flat character cards: 600x1000 canvas, soles at y = 975 ----
function card() {
  const c = document.createElement("canvas"); c.width = 600; c.height = 1000;
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1.3, 2.16), new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.5 }));
  m.layers.set(NOINK);
  const shadow = new THREE.Mesh(new THREE.CircleGeometry(0.42, 24), new THREE.MeshBasicMaterial({ color: "#000000", transparent: true, opacity: 0.32, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2; shadow.scale.y = 0.55; shadow.layers.set(NOINK);
  return { g: c.getContext("2d")!, tex, m, shadow, body: null as Body | null };
}

const FXSIZE: Record<string, [number, number, number]> = { burst: [500, 500, 1.7], splash: [800, 800, 3.2], puff: [300, 300, 1.3], stars: [420, 210, 1.6], ring: [600, 600, 2.4], boom: [700, 700, 3.0], smoke: [500, 500, 2.0] };
const INKC = "#241726";
function fxBoom(g: CanvasRenderingContext2D, u: number, kind: string) {
  g.clearRect(0, 0, 700, 700);
  const grow = 1 - Math.pow(1 - Math.min(1, u * 1.6), 3);
  g.lineJoin = "round";
  const cx = kind === "boom" ? 350 : 250, cy = kind === "boom" ? 360 : 300, R = (kind === "boom" ? 250 : 170) * grow;
  // each colour layer is drawn as one merged shape: outline pass first, fill pass on top, so only the outer contour shows
  const layer = (blobs: [number, number, number][], fill: string, w: number) => {
    g.fillStyle = INKC; for (const [x, y, r] of blobs) { g.beginPath(); g.arc(x, y, Math.max(1, r) + w, 0, Math.PI * 2); g.fill(); }
    g.fillStyle = fill; for (const [x, y, r] of blobs) { g.beginPath(); g.arc(x, y, Math.max(1, r), 0, Math.PI * 2); g.fill(); }
  };
  const ring = (n: number, d: number, r: number, off = 0, wob = 0.2): [number, number, number][] => Array.from({ length: n }, (_, i) => { const a = (i / n) * Math.PI * 2 + off, dd = d * (1 + wob * Math.sin(i * 2.7)); return [cx + Math.cos(a) * dd, cy + Math.sin(a) * dd * 0.92 - u * 50, r]; });
  layer(ring(9, R * 0.62 + u * 40, R * 0.38, 0.4), "#8d869c", 9);
  if (kind === "boom") {
    layer(ring(10, R * 0.5, R * 0.36), "#e8582a", 8);
    layer(ring(7, R * 0.3, R * 0.28, 0.3), "#ff9a2e", 7);
    layer([[cx, cy - u * 20, R * 0.3]], "#ffe27a", 6);
    if (u < 0.18) { g.globalAlpha = 1 - u / 0.18; g.fillStyle = "#fff6d0"; g.beginPath(); g.arc(cx, cy, R * 1.05, 0, Math.PI * 2); g.fill(); g.globalAlpha = 1; }
  }
}
function fxCard(kind: string) {
  const [cw, ch, w] = FXSIZE[kind];
  const c = document.createElement("canvas"); c.width = cw; c.height = ch;
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, (w * ch) / cw), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false, fog: false }));
  m.layers.set(NOINK); m.visible = false;
  return { g: c.getContext("2d")!, tex, m, kind, cw, ch, w };
}

const skyMat = new THREE.ShaderMaterial({
  uniforms: { a: { value: new THREE.Color() }, b: { value: new THREE.Color() }, c: { value: new THREE.Color() } },
  vertexShader: "varying vec3 v; void main(){ v = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }",
  fragmentShader: "uniform vec3 a,b,c; varying vec3 v; void main(){ float h = clamp(v.y,0.0,1.0); gl_FragColor = vec4(mix(mix(a,b,smoothstep(0.0,0.18,h)),c,smoothstep(0.18,0.65,h)),1.0); }",
  side: THREE.BackSide, depthWrite: false, fog: false,
});

let SPEC: Spec;
const out = document.createElement("canvas"); out.width = W; out.height = H;
const og = out.getContext("2d")!;
let built: { fx: ReturnType<typeof fxCard> | null; scene: THREE.Scene; sun: THREE.DirectionalLight; cards: ReturnType<typeof card>[]; composer: EffectComposer; lens: LensBlur; cam: THREE.PerspectiveCamera; fg: THREE.Group | null; occ: Occ[] } | null = null;
let current = -1;
const PLACES = ["town", "harbor", "field", "park", "mountain", "room", "bridge", "ship", "desert", "snow", "island", "coast", "bay", "factory", "launchpad", "castle", "battlefield"];

function setup(s: Shot, idx: number) {
  const ws = SPEC.worlds[s.world] ?? SPEC.worlds[0];
  const time: "day" | "golden" = ws.time === "golden" ? "golden" : "day";
  const place = PLACES.includes(ws.place) ? ws.place : "field";
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(42, W / H, 0.3, 1500);
  const L = LIGHTS[time], K = LOOK[time];
  TONE.uLitCol.value.set(...L.lit); TONE.uShadeCol.value.set(...L.shade); TONE.uShadeLift.value.set(...L.lift);
  TONE.uLambert.value = L.lambert; TONE.uSideK.value = L.sideK; TONE.uTerm.value = L.term; TONE.uBounce.value.set(...K.bounce); TONE.uSat.value = K.sat;
  scene.fog = new THREE.Fog(untone(L.fog), L.fogNear, L.fogFar);
  const sk = ws.sky;
  skyMat.uniforms.a.value.copy(untone(hexOk(sk?.hor) ?? K.sky.c[0])); skyMat.uniforms.b.value.copy(untone(hexOk(sk?.mid) ?? K.sky.c[2])); skyMat.uniforms.c.value.copy(untone(hexOk(sk?.top) ?? K.sky.c[4]));
  const sky = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), skyMat); sky.layers.set(NOINK); scene.add(sky);
  const r = rng(s.world + 5);
  for (let i = 0; i < 7; i++) {
    const cl = new THREE.Mesh(new THREE.PlaneGeometry(90, 45), new THREE.MeshBasicMaterial({ map: cloudHD(i % 3, time === "day" ? CLOUD_DAY : CLOUD_GOLD), transparent: true, depthWrite: false, fog: false }));
    cl.position.set(-190 + i * 62 + r() * 30, 50 + r() * 100, -330); cl.layers.set(NOINK); scene.add(cl);
  }
  const wg = world(place, s.world * 13 + 5);
  addProps(wg, ws.props ?? [], s.world * 31 + 7);
  addClutter(wg, place, s.world * 17 + 3);
  scene.add(wg);
  const sun = new THREE.DirectionalLight(L.sunCol, L.sunI);
  const el = THREE.MathUtils.degToRad(Math.max(L.el, 18)), az = THREE.MathUtils.degToRad(time === "day" ? 75 : 40);
  sun.position.set(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el)).multiplyScalar(120);
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = L.bias; sun.shadow.normalBias = 0.04;
  Object.assign(sun.shadow.camera, { left: -45, right: 45, top: 45, bottom: -45, far: 300 }); sun.shadow.camera.updateProjectionMatrix();
  scene.add(sun);
  const cards = s.characters.slice(0, 5).map((ch) => {
    const c = card(); c.m.material.color.setRGB(...L.charTint); scene.add(c.m, c.shadow);
    if (SPEC.char3d) { c.body = makeBody(outfitFrom(SPEC.cast[ch.cast] ?? SPEC.cast[0] ?? {}), ((Number(ch.cast) || 0) + 1) * 3 + 1); scene.add(c.body.root); }
    return c;
  });
  const fg = s.foreground ? makeForeground(s.foreground) : null;
  if (fg) scene.add(fg);
  const composer = new EffectComposer(renderer, { frameBufferType: THREE.HalfFloatType, multisampling: 4 });
  const ink = new InkPass(scene, cam), lens = new LensBlur({ maxCoC: 24, nearScale: 1.2 });
  composer.addPass(new RenderPass(scene, cam));
  composer.addPass(ink);
  composer.addPass(new EffectPass(cam, lens.pre));
  composer.addPass(new EffectPass(cam, lens.main));
  composer.addPass(new EffectPass(cam, new ToneMappingEffect({ mode: ToneMappingMode.NEUTRAL }), new GradeEffect(GRADES[time], 1)));
  const fx = s.fx && FXSIZE[s.fx] ? fxCard(s.fx) : null;
  if (fx) scene.add(fx.m);
  built = { fx, scene, sun, cards, composer, lens, cam, fg, occ: wg.userData.occ ?? [] };
}

const ease = (u: number) => { const x = Math.min(1, Math.max(0, u)); return x * x * (3 - 2 * x); };
const SLOT: Record<string, [number, number]> = { far_left: [-2.8, 0], left: [-1.5, 0], center: [0, 0], right: [1.5, 0], far_right: [2.8, 0], back_left: [-1.2, -1.4], back_right: [1.2, -1.4], back: [0, -1.6] };

function caption(t: number) {
  const c = SPEC.caps.find((k) => t >= k.t0 && t < k.t1);
  if (!c) return;
  const size = Math.round(H * 0.056), age = t - c.t0, pop = 1 + 0.2 * Math.max(0, 1 - age / 0.12);
  og.save(); og.translate(W / 2, H * 0.7);
  og.font = `900 ${size}px 'Arial Black','Liberation Sans','DejaVu Sans',sans-serif`;
  const fit = Math.min(1, (W * 0.9) / Math.max(1, og.measureText(c.text).width));
  og.scale(pop * fit, pop * fit);
  og.textAlign = "center"; og.textBaseline = "middle"; og.lineJoin = "round";
  og.lineWidth = size * 0.24; og.strokeStyle = "#000000"; og.strokeText(c.text, 0, 0);
  og.fillStyle = "#ffffff"; og.fillText(c.text, 0, 0);
  og.restore();
}


// the hook is spoken AND shown: big clear text in the first seconds, so it works even before the sound is heard
function hookText(t: number) {
  const h = SPEC.hook;
  if (!h || t >= h.t1) return;
  const words = h.text.toUpperCase().split(/\s+/).filter(Boolean), maxW = W * 0.88;
  let size = Math.round(H * 0.086), lines: string[][] = [[]];
  const font = (s: number) => `900 ${s}px 'Arial Black','Liberation Sans','DejaVu Sans',sans-serif`;
  for (let tries = 0; tries < 8; tries++) {
    og.font = font(size); lines = [[]];
    for (const w of words) { const cur = [...lines[lines.length - 1], w].join(" "); if (og.measureText(cur).width > maxW && lines[lines.length - 1].length) lines.push([w]); else lines[lines.length - 1].push(w); }
    if (lines.length <= 3) break;
    size = Math.round(size * 0.9);
  }
  const lh = size * 1.14, pop = 1 + 0.25 * Math.max(0, 1 - t / 0.14), fade = Math.min(1, Math.max(0, (h.t1 - t) / 0.25));
  og.save(); og.globalAlpha = fade; og.translate(W / 2, H * 0.2); og.scale(pop, pop);
  og.font = font(size); og.textAlign = "left"; og.textBaseline = "middle"; og.lineJoin = "round";
  lines.forEach((ln, li) => {
    const sp = og.measureText(" ").width, total = ln.reduce((a, w) => a + og.measureText(w).width, 0) + sp * (ln.length - 1);
    let x = -total / 2; const y = (li - (lines.length - 1) / 2) * lh;
    for (const w of ln) {
      og.lineWidth = size * 0.2; og.strokeStyle = "#000000"; og.strokeText(w, x, y);
      og.fillStyle = /\d|DIED|DEAD|KILLED|DEATH|EXPLOD|FLOOD|BURN|CRASH|SANK|DROWN|SURVIV|MILLION|BILLION|THOUSAND/.test(w) ? "#ffd52e" : "#ffffff"; og.fillText(w, x, y);
      x += og.measureText(w).width + sp;
    }
  });
  og.restore();
}

(window as any).init = (s: Spec) => { SPEC = s; };
(window as any).draw = (frame: number) => {
  const t = frame / 30, scenes = SPEC.scenes;
  let i = scenes.findIndex((s) => t < s.end); if (i < 0) i = scenes.length - 1;
  const s = scenes[i];
  if (i !== current) { built?.composer.dispose(); setup(s, i); current = i; }
  const { cards, composer, lens, cam, fx, fg, occ } = built!;
  const local = t - s.start, p = local / (s.end - s.start), n = cards.length;

  // ---- characters: positions first (the camera aims at them) ----
  const pos: [number, number, number][] = [];
  cards.forEach((_, k) => {
    const ch = s.characters[k], sc = Math.min(1.8, Math.max(0.5, ch.scale ?? 1));
    const spread = Math.min(1.15, 3.2 / Math.max(n, 1));
    const sl = ch.slot && SLOT[ch.slot];
    let x = sl ? sl[0] : (k - (n - 1) / 2) * spread, z = sl ? sl[1] : k % 2 ? -0.7 : 0, lift = 0;
    if (ch.action === "march" || ch.action === "walk") x += ch.action === "walk" ? -0.9 + 1.8 * p : -0.9 + 1.8 * p;
    if (ch.action === "run") x += -1.6 + 3.2 * p;
    if (ch.action === "flee") x += -0.6 + 4.2 * ease(p);
    if (ch.action === "jump") lift = Math.abs(Math.sin(local * 5 + k)) * 0.45;
    if (ch.action === "fall") lift = -0.35 * ease((p - 0.4) * 3);
    pos.push([x, lift, z]);
  });
  const fi = Math.min(Math.max(0, s.focus ?? -1), n - 1);
  const tx = n ? (s.focus !== undefined && s.focus >= 0 ? pos[fi][0] : pos.reduce((a, q) => a + q[0], 0) / n) : 0;
  const tz = n ? (s.focus !== undefined && s.focus >= 0 ? pos[fi][2] : pos.reduce((a, q) => a + q[2], 0) / n) : 0;
  const fsc = n ? Math.min(1.8, Math.max(0.5, s.characters[Math.max(0, fi)].scale ?? 1)) : 1;

  // ---- camera: every shot moves (no static hold) ----
  const e = ease(p);
  const shots: Record<string, [number[], number[]]> = {
    wide: [[0, 2.0, 8.0 - 1.6 * e], [0, 1.2, -2]],
    medium: [[0.5 - e, 1.7, 4.7 - 0.7 * e], [0, 1.3, 0]],
    medium_close: [[0.4 - 0.6 * e, 1.7 * fsc, 4.6 - 0.5 * e], [0, 1.45 * fsc, 0]],
    close: [[0.25 * e, 1.7 * fsc, 4.5 - 0.5 * e], [0, 1.6 * fsc, 0]],
    extreme_close: [[0.1 * e, 1.95 * fsc, 3.1 - 0.4 * e], [0, 1.9 * fsc, 0]],
    over_shoulder: [[-1.5 + 0.4 * e, 1.6, 3.9 - 0.4 * e], [0.9, 1.4, 0]],
    three_quarter: [[5.2 * Math.sin(0.55 - 0.9 * e), 1.8, 5.2 * Math.cos(0.55 - 0.9 * e)], [0, 1.4, 0]],
    crane_down: [[1.2 - 1.2 * e, 6.0 - 4.2 * e, 8.4 - 3.0 * e], [0, 1.2, 0]],
    tilt_up: [[0.3 - 0.3 * e, 0.4, 4.6 - 0.5 * e], [0, 2.2 + 0.2 * e, 0]],
    low: [[-1.4 + e, 0.6, 5.0 - e], [0, 1.7, 0]],
    high: [[1.8 - 1.8 * e, 6.2 - e, 9.5], [0, 0.7, -1]],
    orbit: [[7 * Math.sin(-0.6 + 1.2 * e), 2.0, 7 * Math.cos(-0.6 + 1.2 * e)], [0, 1.3, 0]],
    push: [[0.2, 1.6, 7.8 - 5.5 * e], [0, 1.5, 0]],
    pull: [[0, 1.6, 3.6 + 5.5 * e], [0, 1.4, 0]],
    whip: [[0, 1.8, 7.5], [-7 * (1 - ease(p * 2.4)), 1.3, 0]],
    pov: [[-1.2, 1.0, 5.4 - 0.6 * e], [0.3, 1.4, 0]],
    side: [[-5 + 10 * e, 1.6, 6.5], [0, 1.4, 0]],
  };
  const [cp, lk] = shots[s.camera] ?? shots.medium;
  let px = tx + cp[0], py = cp[1], pz = tz + cp[2], lx = tx + lk[0], ly = lk[1], lz = tz + lk[2];
  const fxT = s.start + (s.end - s.start) * Math.min(0.8, Math.max(0.1, s.fx_at ?? 0.4));
  const shake = (s.shake ?? (s.fx && s.fx !== "none" ? 0.5 : 0)) * (t > fxT ? Math.exp(-(t - fxT) * 5) : 0) * 0.16;
  if (shake > 0.002) { const sx = Math.sin(t * 61) + Math.sin(t * 43.7), sy = Math.sin(t * 53 + 1) + Math.sin(t * 37.1); px += sx * shake; py += sy * shake; lx += sx * shake * 0.5; ly += sy * shake * 0.5; }
  cam.position.set(px, py, pz); cam.lookAt(lx, ly, lz);
  if (s.dutch) cam.rotateZ((s.dutch * Math.PI) / 180);
  cam.updateMatrixWorld(); cam.matrixWorldInverse.copy(cam.matrixWorld).invert();
  const fovH = Math.tan(THREE.MathUtils.degToRad(cam.fov / 2)) * cam.aspect;
  // anything standing between the lens and the actors is hidden for this frame, so no giant slab ever fills the picture
  const A = cam.position, B = new THREE.Vector3(tx, 1.4, tz), AB = B.clone().sub(A), L2 = AB.lengthSq();
  for (const o of occ) {
    const tt = Math.min(1, Math.max(0, o.g.position.clone().setY(1.4).sub(A).dot(AB) / L2));
    const q = A.clone().addScaledVector(AB, tt), d = q.distanceTo(o.g.position.clone().setY(1.4));
    o.g.visible = !(tt > 0.02 && tt < 0.98 && d < o.r + 0.6) && !(A.distanceTo(o.g.position) < o.r + 1.5);
    if (o.g.visible) {  // screen-space check too: a prop nearer than the actors that would cover the middle of the picture goes away
      const v = new THREE.Vector3(o.g.position.x, 1.4, o.g.position.z).applyMatrix4(cam.matrixWorldInverse), depth = -v.z;
      if (depth > 0.3 && depth < A.distanceTo(B) * 1.15 && Math.abs(v.x / depth / fovH) - o.r / depth / fovH < 0.55) o.g.visible = false;
    }
  }

  if (fg) {
    const fwd = new THREE.Vector3(lx - px, ly - py, lz - pz).normalize(), right = new THREE.Vector3().crossVectors(fwd, new THREE.Vector3(0, 1, 0)).normalize();
    fg.position.copy(cam.position).addScaledVector(fwd, 2.7).addScaledVector(right, -0.85); fg.position.y -= 0.95;
    fg.scale.setScalar(1); fg.updateMatrixWorld(true);
    const fsz = new THREE.Box3().setFromObject(fg).getSize(new THREE.Vector3()), fm = Math.max(fsz.x, fsz.y, fsz.z);
    fg.scale.setScalar(Math.min(1.5, 1.6 / Math.max(0.2, fm)));  // a lens-edge prop is never bigger than ~1.6 m
    fg.lookAt(fg.position.clone().sub(fwd));
  }

  cards.forEach((c, k) => {
    const ch = s.characters[k], g = c.g, sc = Math.min(2.0, Math.max(0.5, (ch.scale ?? 1) * 1.3)), [x, lift, z] = pos[k];
    const cast = SPEC.cast[ch.cast] ?? SPEC.cast[0] ?? {};
    const walking = ch.action === "march" || ch.action === "walk" || ch.action === "run" || ch.action === "flee";
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 600, 1000);
    const mode = walking ? (ch.action === "march" ? "march" : "stroll") : ch.action === "fall" ? "fall" : ch.action === "sit" ? "sit" : "stand";
    // ---- joints and motion: still a flat 2D drawing, but shoulders, elbows, spine, head and squash behave like a rig ----
    const yaw = Math.atan2(cam.position.x - x, cam.position.z - z);
    const partner = n > 1 ? pos[(k + 1) % n] : null;
    const proj = (ox: number, oz: number) => (ox - x) * Math.cos(yaw) - (oz - z) * Math.sin(yaw);
    let want = partner ? Math.max(-1, Math.min(1, proj(partner[0], partner[2]) / 1.6)) * 0.85 : 0.3 * Math.sin(local * 0.9 + k);
    if (ch.action === "walk" || ch.action === "march" || ch.action === "run") want = Math.sign(proj(x + 1, z)) * 0.9;
    if (ch.action === "flee") want = Math.sign(proj(x + 1, z)) * 0.9;
    const turn = ease(local / 0.4), facing = want * turn;
    const expr = (ch.expr2 && p > 0.55 ? ch.expr2 : ch.expr) as any;
    const st = local + k * 0.37, ph = (local * (ch.action === "march" ? 1 : ch.action === "run" || ch.action === "flee" ? 1.7 : 0.8)) % 1, sgn = Math.sin(2 * Math.PI * ph);
    let l: [number, number] = [7 + 3 * Math.sin(st * 1.7), 10], r: [number, number] = [7 + 3 * Math.sin(st * 1.9 + 1), 10], tilt = 1.4 * Math.sin(st * 1.1);
    const gcy = (st * 0.55) % 1;  // a talking gesture every ~2 s: the hand lifts, the elbow follows, the spine leans in
    if (gcy < 0.3 && !walking) { const g2 = Math.sin((Math.PI * gcy) / 0.3); (k % 2 ? l : r)[0] += 72 * g2; (k % 2 ? l : r)[1] += 38 * g2; tilt += 2.2 * g2 * (k % 2 ? -1 : 1); }
    const rise = ease(local / 0.18);
    if (expr === "shock") { l = [10 + 55 * rise, -25 * rise]; r = [10 + 55 * rise, -25 * rise]; tilt = -3 * rise + 1.2 * Math.sin(local * 30) * rise; }
    else if (expr === "laugh") { l = [22, -82]; r = [22, -82]; tilt = 4 * Math.sin(local * 14); }
    else if (expr === "nervous") { l = [18, -98]; r = [18, -98]; tilt = 1.5 * Math.sin(local * 17); }
    else if (expr === "pained" || expr === "dazed") { r = [125, 65]; tilt = 3 * Math.sin(local * 3); }
    else if (expr === "stern") { l = [24, -102]; r = [24, -102]; }
    const A = ch.action;
    if (A === "cheer") { l = [165 + 8 * Math.sin(local * 10), 10]; r = [165 + 8 * Math.sin(local * 10 + 1), 10]; tilt = 2 * Math.sin(local * 10); }
    else if (A === "panic") { l = [140 + 30 * Math.sin(local * 13), 20 * Math.sin(local * 11)]; r = [140 + 30 * Math.sin(local * 13 + 2), 20 * Math.sin(local * 9)]; tilt = 4 * Math.sin(local * 15); }
    else if (A === "point") { r = [95 + 4 * Math.sin(local * 3), -6]; tilt = 3 * turn; }
    else if (A === "shrug") { l = [40, 55 + 8 * Math.sin(local * 5)]; r = [40, 55 + 8 * Math.sin(local * 5)]; }
    else if (A === "clasp") { l = [18, -96]; r = [18, -96]; }
    else if (A === "jump") { l = [150, 15]; r = [150, 15]; tilt = 2 * Math.sin(local * 5); }
    else if (A === "run" || A === "flee") { l = [22 + 38 * sgn, 75]; r = [22 - 38 * sgn, 75]; tilt = 9 * Math.sign(want || 1); }
    else if (A === "walk") { l = [8 + 22 * sgn, 22]; r = [8 - 22 * sgn, 22]; tilt = 2 * Math.sign(want || 1); }
    const rifleLike = A === "march";
    const char3d = !!c.body;  // 3D body below a 2D head: the card keeps only head, face and hat
    bodyFront(new Pen(g), outfitFrom(cast), {
      expr, mode: char3d ? "stand" : mode, phase: !char3d && walking ? ph : 0, blink: (local + k * 0.7) % 2.3 < 0.13,
      seed: ((Number(ch.cast) || 0) + 1) * 3 + 1, headTilt: Math.sin(local * 2.2 + k) * 0.04 + 0.05 * facing, facing, look: facing, tilt,
      wave: !char3d && A === "wave" ? 0.5 + 0.5 * Math.sin(local * 9) : undefined,
      prop: !char3d && A === "hammer" ? (["hammer", 0.5 + 0.5 * Math.sin(local * 7)] as any) : null,
      pose: char3d ? undefined : rifleLike || A === "wave" || A === "hammer" ? (A === "wave" || A === "hammer" ? { l } : undefined) : { l, r },
    });
    if (char3d) { const M = c.body!.M; g.clearRect(0, M.chin + 0.04 * M.HH, 600, 1000); }
    c.tex.needsUpdate = true;
    // squash and stretch + a pop when something shocking happens
    const breathe = 1 + Math.sin(local * 3 + k) * 0.007;
    let sx = 1, sy = breathe;
    if (A === "jump") { const jph = local * 5 + k, lf = Math.abs(Math.sin(jph)); sy *= lf < 0.08 ? 0.88 : 1 + 0.1 * Math.abs(Math.cos(jph)); sx = 1 / Math.sqrt(sy / breathe); }
    if (expr === "shock") { const pop = 1 + 0.1 * Math.exp(-local * 7); sx *= pop; sy *= pop; }
    if (expr === "laugh") sy *= 1 + 0.025 * Math.sin(local * 20);
    c.m.scale.set(sc * sx, sc * sy, 1); c.m.position.set(x, 1.026 * sc * sy + lift, z);
    c.m.rotation.y = yaw;
    if (c.body) { c.m.position.x += Math.sin(yaw) * 0.16 * sc; c.m.position.z += Math.cos(yaw) * 0.16 * sc; }  // the head card stands in front of the 3D torso
    if (c.body) {
      const bd = c.body, rr: [number, number] = A === "wave" ? [150 + 20 * Math.sin(local * 9), 25 * Math.sin(local * 9 + 1)] : A === "hammer" ? [105 - 75 * (0.5 + 0.5 * Math.sin(local * 7)), 12] : r;
      bd.root.position.set(x, lift, z); bd.root.rotation.y = yaw + want * 0.75;  // the body turns toward the partner in real 3D
      bd.root.scale.set(sc * sx, sc * sy, sc * sx);
      poseBody(bd, { l, r: rr, phase: ph, moving: walking, fast: A === "run" || A === "flee", tilt, hammer: A === "hammer" });
    }
    c.shadow.scale.set(sc, 0.55 * sc, 1); c.shadow.position.set(x, 0.05, z);
  });

  if (fx) {
    const dur = fx.kind === "boom" || fx.kind === "smoke" ? 1.3 : 0.9, u = (t - fxT) / dur;
    fx.m.visible = u >= 0 && u <= 1;
    if (fx.m.visible) {
      fx.g.setTransform(1, 0, 0, 1, 0, 0);
      if (fx.kind === "boom" || fx.kind === "smoke") fxBoom(fx.g, u, fx.kind);
      else { const pen = new Pen(fx.g); fx.g.clearRect(0, 0, fx.cw, fx.ch); ({ burst: fxBurst, splash: fxSplash, puff: fxPuff, stars: fxStars, ring: fxRing } as any)[fx.kind](pen, u); }
      fx.tex.needsUpdate = true;
      (fx.m.material as THREE.MeshBasicMaterial).opacity = fx.kind === "boom" || fx.kind === "smoke" ? 1 - Math.max(0, (u - 0.82) / 0.18) : 1;
      const c0 = cards[0]?.m.position ?? new THREE.Vector3(0, 1, 0);
      const hy = fx.kind === "stars" ? 2.45 : fx.kind === "burst" ? 1.4 : fx.kind === "ring" ? 0.04 : fx.kind === "puff" ? 0.55 : fx.kind === "boom" ? 1.9 : fx.kind === "smoke" ? 1.6 : 1.6;
      fx.m.position.set(c0.x, hy, c0.z + (fx.kind === "ring" ? 0 : 0.35));
      if (fx.kind === "ring") fx.m.rotation.set(-Math.PI / 2, 0, 0); else fx.m.rotation.y = Math.atan2(cam.position.x - c0.x, cam.position.z - c0.z);
    }
  }
  lens.focus = cam.position.distanceTo(new THREE.Vector3(tx, 1.5, tz));
  lens.cInf = (["close", "extreme_close", "pov", "medium_close", "over_shoulder"].includes(s.camera) ? 13 : s.camera === "medium" ? 10 : 0) * (H / 1920);
  composer.render(1 / 30);
  og.clearRect(0, 0, W, H); og.drawImage(renderer.domElement, 0, 0, W, H);
  caption(t);
  hookText(t);
  return out.toDataURL("image/jpeg", 0.94);
};
