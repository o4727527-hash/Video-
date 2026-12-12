// Omar's YouTube shorts: data-driven version of the cartoon-3d-short look (flat cards in a toon 3D world).
// Reuses the skill's template modules (downloaded at run time, aliased as "tpl").
import * as THREE from "three";
import { EffectComposer, RenderPass, EffectPass, ToneMappingEffect, ToneMappingMode } from "postprocessing";
import { Pen, bodyFront, townsfolk, soldier, KID, PARENT, OFFICER, fxBurst, fxSplash, fxPuff, fxStars, fxRing } from "tpl/toon";
import { Batch, house } from "tpl/build";
import { grassHD, cobbleHD, planksHD, cloudHD, rep, rng, CLOUD_DAY, CLOUD_GOLD } from "tpl/paint";
import { TONE, twoTone, untone } from "tpl/shade";
import { LIGHTS, LOOK } from "tpl/lights";
import { InkPass, NOINK } from "tpl/ink";
import { LensBlur } from "tpl/lensblur";
import { GradeEffect, GRADES } from "tpl/grade";

type Char = { look: string; expr: string; expr2?: string; action: string };
type Scene = { fx?: string; fx_at?: number; place: string; time: "day" | "golden"; camera: string; characters: Char[]; start: number; end: number };

const W = innerWidth, H = innerHeight;
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true });
renderer.setSize(W, H); renderer.shadowMap.enabled = true; document.body.appendChild(renderer.domElement);

const lit = (color: string, map?: THREE.Texture) => twoTone(new THREE.MeshLambertMaterial({ color, map: map ?? null }));
const mesh = (g: THREE.Group, geo: THREE.BufferGeometry, mat: THREE.Material, x: number, y: number, z: number) => {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = m.receiveShadow = true; g.add(m); return m;
};

function world(place: string, seed: number) {
  const g = new THREE.Group(), r = rng(seed);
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

const outfit = (look: string, i: number) =>
  look === "soldier" ? soldier(i) : look === "officer" ? OFFICER : look === "kid" ? KID : look === "parent" ? PARENT : townsfolk(look === "woman" ? i * 2 + 1 : i * 2);

// ---- flat character cards: 600x1000 canvas, soles at y = 975 ----
function card() {
  const c = document.createElement("canvas"); c.width = 600; c.height = 1000;
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1.3, 2.16), new THREE.MeshBasicMaterial({ map: tex, transparent: true, alphaTest: 0.5 }));
  m.layers.set(NOINK);
  const shadow = new THREE.Mesh(new THREE.CircleGeometry(0.42, 24), new THREE.MeshBasicMaterial({ color: "#000000", transparent: true, opacity: 0.32, depthWrite: false }));
  shadow.rotation.x = -Math.PI / 2; shadow.scale.y = 0.55; shadow.layers.set(NOINK);
  return { g: c.getContext("2d")!, tex, m, shadow };
}

const FXSIZE: Record<string, [number, number, number]> = { burst: [500, 500, 1.7], splash: [800, 800, 3.2], puff: [300, 300, 1.3], stars: [420, 210, 1.6], ring: [600, 600, 2.4] };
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

let built: { fx: ReturnType<typeof fxCard> | null; scene: THREE.Scene; sun: THREE.DirectionalLight; cards: ReturnType<typeof card>[]; composer: EffectComposer; lens: LensBlur; cam: THREE.PerspectiveCamera } | null = null;
let current = -1;

function setup(s: Scene, idx: number) {
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(42, W / H, 0.3, 1500);
  const L = LIGHTS[s.time], K = LOOK[s.time];
  TONE.uLitCol.value.set(...L.lit); TONE.uShadeCol.value.set(...L.shade); TONE.uShadeLift.value.set(...L.lift);
  TONE.uLambert.value = L.lambert; TONE.uSideK.value = L.sideK; TONE.uTerm.value = L.term; TONE.uBounce.value.set(...K.bounce); TONE.uSat.value = K.sat;
  scene.fog = new THREE.Fog(untone(L.fog), L.fogNear, L.fogFar);
  skyMat.uniforms.a.value.copy(untone(K.sky.c[0])); skyMat.uniforms.b.value.copy(untone(K.sky.c[2])); skyMat.uniforms.c.value.copy(untone(K.sky.c[4]));
  const sky = new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), skyMat); sky.layers.set(NOINK); scene.add(sky);
  const r = rng(idx + 5);
  for (let i = 0; i < 7; i++) {
    const cl = new THREE.Mesh(new THREE.PlaneGeometry(90, 45), new THREE.MeshBasicMaterial({ map: cloudHD(i % 3, s.time === "day" ? CLOUD_DAY : CLOUD_GOLD), transparent: true, depthWrite: false, fog: false }));
    cl.position.set(-190 + i * 62 + r() * 30, 50 + r() * 100, -330); cl.layers.set(NOINK); scene.add(cl);
  }
  scene.add(world(s.place, idx * 7 + 3));
  const sun = new THREE.DirectionalLight(L.sunCol, L.sunI);
  const el = THREE.MathUtils.degToRad(Math.max(L.el, 18)), az = THREE.MathUtils.degToRad(s.time === "day" ? 75 : 40);
  sun.position.set(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el)).multiplyScalar(120);
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = L.bias; sun.shadow.normalBias = 0.04;
  Object.assign(sun.shadow.camera, { left: -45, right: 45, top: 45, bottom: -45, far: 300 }); sun.shadow.camera.updateProjectionMatrix();
  scene.add(sun);
  const cards = s.characters.slice(0, 5).map(() => { const c = card(); c.m.material.color.setRGB(...L.charTint); scene.add(c.m, c.shadow); return c; });
  const composer = new EffectComposer(renderer, { frameBufferType: THREE.HalfFloatType, multisampling: 4 });
  const ink = new InkPass(scene, cam), lens = new LensBlur({ maxCoC: 24, nearScale: 1.2 });
  composer.addPass(new RenderPass(scene, cam));
  composer.addPass(ink);
  composer.addPass(new EffectPass(cam, lens.pre));
  composer.addPass(new EffectPass(cam, lens.main));
  composer.addPass(new EffectPass(cam, new ToneMappingEffect({ mode: ToneMappingMode.NEUTRAL }), new GradeEffect(GRADES[s.time], 1)));
  const fx = s.fx && FXSIZE[s.fx] ? fxCard(s.fx) : null;
  if (fx) scene.add(fx.m);
  built = { fx, scene, sun, cards, composer, lens, cam };
}

const ease = (u: number) => { const x = Math.min(1, Math.max(0, u)); return x * x * (3 - 2 * x); };

(window as any).draw = (scenes: Scene[], frame: number) => {
  const t = frame / 30;
  let i = scenes.findIndex((s) => t < s.end); if (i < 0) i = scenes.length - 1;
  const s = scenes[i];
  if (i !== current) { built?.composer.dispose(); setup(s, i); current = i; }
  const { cards, composer, lens, cam, fx } = built!;
  const local = t - s.start, p = local / (s.end - s.start), n = cards.length;

  // camera: every hold creeps (no static hold)
  const e = ease(p);
  const shots: Record<string, [number[], number[]]> = {
    wide: [[0, 3.4, 12 - 2 * e], [0, 1.9, -4]],
    medium: [[0.5 - e, 1.9, 7 - 0.9 * e], [0, 1.35, 0]],
    close: [[0.25 * e, 1.75, 4.4 - 0.5 * e], [0, 1.55, 0]],
    low: [[-1.6 + e, 0.8, 7 - e], [0, 1.6, 0]],
    high: [[2 - 2 * e, 6.5 - e, 10], [0, 0.8, -1]],
    orbit: [[6.5 * Math.sin(-0.55 + 1.1 * e), 2.0, 6.5 * Math.cos(-0.55 + 1.1 * e)], [0, 1.3, 0]],
    push: [[0.2, 1.7, 10 - 6.4 * e], [0, 1.5, 0]],
  };
  const [pos, look] = shots[s.camera] ?? shots.medium;
  cam.position.set(pos[0], pos[1], pos[2]); cam.lookAt(look[0], look[1], look[2]);

  cards.forEach((c, k) => {
    const ch = s.characters[k], g = c.g;
    const spread = Math.min(1.15, 3.2 / Math.max(n, 1));
    let x = (k - (n - 1) / 2) * spread, z = k % 2 ? -0.7 : 0, lift = 0;
    const walking = ch.action === "march" || ch.action === "walk" || ch.action === "run";
    if (walking) x += (ch.action === "run" ? -1.6 + 3.2 * p : -0.9 + 1.8 * p);
    if (ch.action === "jump") lift = Math.abs(Math.sin(local * 5 + k)) * 0.45;
    if (ch.action === "fall") lift = -0.35 * ease((p - 0.4) * 3);
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 600, 1000);
    bodyFront(new Pen(g), outfit(ch.look, k), {
      expr: ((ch.expr2 && p > 0.55 ? ch.expr2 : ch.expr) as any), mode: walking ? (ch.action === "march" ? "march" : "stroll") : ch.action === "fall" ? "fall" : "stand",
      phase: walking ? (local * (ch.action === "march" ? 1 : ch.action === "run" ? 1.7 : 0.8)) % 1 : 0, blink: (local + k * 0.7) % 2.3 < 0.13,
      seed: k * 3 + 1, headTilt: Math.sin(local * 2.2 + k) * 0.04,
    });
    c.tex.needsUpdate = true;
    const breathe = 1 + Math.sin(local * 3 + k) * 0.006;
    c.m.scale.set(1, breathe, 1); c.m.position.set(x, 1.026 * breathe + lift, z);
    c.m.rotation.y = Math.atan2(cam.position.x - x, cam.position.z - z);
    c.shadow.position.set(x, 0.05, z);
  });

  if (fx) {
    const at = s.start + (s.end - s.start) * Math.min(0.8, Math.max(0.1, s.fx_at ?? 0.4)), u = (t - at) / 0.9;
    fx.m.visible = u >= 0 && u <= 1;
    if (fx.m.visible) {
      const pen = new Pen(fx.g); fx.g.setTransform(1, 0, 0, 1, 0, 0); fx.g.clearRect(0, 0, fx.cw, fx.ch);
      ({ burst: fxBurst, splash: fxSplash, puff: fxPuff, stars: fxStars, ring: fxRing } as any)[fx.kind](pen, u);
      fx.tex.needsUpdate = true;
      const c0 = cards[0].m.position, hy = fx.kind === "stars" ? 2.45 : fx.kind === "burst" ? 1.4 : fx.kind === "ring" ? 0.04 : fx.kind === "puff" ? 0.55 : 1.6;
      fx.m.position.set(c0.x, hy, c0.z + (fx.kind === "ring" ? 0 : 0.35));
      if (fx.kind === "ring") fx.m.rotation.set(-Math.PI / 2, 0, 0); else fx.m.rotation.y = Math.atan2(cam.position.x - c0.x, cam.position.z - c0.z);
    }
  }
  cam.updateMatrixWorld();
  lens.focus = cam.position.distanceTo(new THREE.Vector3(0, 1.5, 0));
  lens.cInf = (s.camera === "close" ? 13 : s.camera === "medium" ? 10 : 0) * (H / 1920);
  composer.render(1 / 30);
  return renderer.domElement.toDataURL("image/jpeg", 0.94);
};
