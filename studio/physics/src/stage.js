// 3D stage: Sculta set pieces (GLB) + procedural cartoon cast, toon-shaded. Driven from Python/Playwright:
//   await window.__load(spec)  then  window.__frame({u, talk, blink, beat, t})  renders exactly one frame.
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

const W = 540, H = 960;
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H);
document.body.appendChild(renderer.domElement);
const grad = (() => { const t = new THREE.DataTexture(new Uint8Array([90, 160, 255]), 3, 1, THREE.RedFormat); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t; })();
const toon = (c) => new THREE.MeshToonMaterial({ color: c, gradientMap: grad });
const INK = new THREE.MeshBasicMaterial({ color: 0x1b1520, side: THREE.BackSide });

const TOD = {
  day: { top: "#62b0ec", bot: "#d6eefa", amb: 1.0, sun: 0xfff0c8, si: 2.2, dir: [4, 8, 6] },
  sunset: { top: "#423a8a", bot: "#ff9870", amb: .8, sun: 0xffb070, si: 2.4, dir: [-6, 3, 6] },
  dusk: { top: "#26266c", bot: "#c46284", amb: .6, sun: 0xd890b0, si: 1.6, dir: [5, 4, 6] },
  night: { top: "#0e1034", bot: "#383478", amb: .55, sun: 0x9fb0ff, si: 1.5, dir: [5, 8, 5] },
  dawn: { top: "#6070c4", bot: "#ffbe98", amb: .85, sun: 0xffd2a0, si: 2.0, dir: [6, 3, 6] },
  overcast: { top: "#78829a", bot: "#c4cad6", amb: .9, sun: 0xdfe4ee, si: 1.2, dir: [2, 8, 4] },
};
const SKIN = { fair: "#f8dac4", light: "#eec49e", tan: "#d8a272", brown: "#aa724e", dark: "#704834" };
const HAIR = { black: "#1e1a22", brown: "#623c26", auburn: "#8c4026", blond: "#deb862", grey: "#aaaab2", white: "#e8e6e2", red: "#b44424" };
const CLOTH = { cobalt: "#3458b2", salmon: "#e87a66", mustard: "#e8b234", teal: "#269896", orange: "#e4702a", navy: "#243062", brick: "#a43e34", olive: "#707c3a", plum: "#703e7c", cream: "#eae0c6", black: "#2a2a34", grey: "#7c828e" };
const GROUND = { sea: "#1e5a96", harbor: "#8c623e", ship_deck: "#96683f", city_street: "#5c5c6c", old_town: "#8c6e5a", interior: "#704688", office: "#5c608c", courtroom: "#6e4632", library: "#704688", lab: "#bcc6cc", desert: "#eeb670", mountains: "#467a5a", snow: "#e8eefa", forest: "#46703f", battlefield: "#705c4c" };
const EMO = { neutral: [0, 0, 1, 0], angry: [.06, -.03, .9, 1], worried: [-.06, .03, 1.05, 2], scared: [-.07, .02, 1.3, 3], surprised: [-.03, -.02, 1.3, 3], smug: [0, -.01, .85, 4], happy: [-.01, -.02, 1, 5], sad: [-.06, .04, .9, 2], thinking: [0, -.01, .95, 4] };

let scene, cam, rig, cast = [], dust = null, spec = null;
const loader = new GLTFLoader();

function mk(sp, hex) { return new THREE.Color(hex); }
function inked(geo, color, scale = 1.05) {
  const g = new THREE.Group();
  g.add(new THREE.Mesh(geo, toon(color)));
  const o = new THREE.Mesh(geo, INK); o.scale.setScalar(scale); g.add(o);
  return g;
}

function makeFigure(c) {
  const skin = SKIN[c.skin] || SKIN.light, hair = HAIR[c.hair_color] || HAIR.brown, coat = CLOTH[c.outfit_color] || CLOTH.cobalt;
  const f = new THREE.Group(), parts = {};
  const legc = c.outfit === "dress" ? skin : "#34344a";
  for (const s of [-1, 1]) {
    const leg = inked(new THREE.CylinderGeometry(.17, .15, .85, 16), legc); leg.position.set(s * .2, .43, 0); f.add(leg); parts["leg" + s] = leg;
    const shoe = inked(new THREE.SphereGeometry(.2, 14, 10), "#362628"); shoe.scale.set(1, .5, 1.5); shoe.position.set(s * .2, .08, .08); f.add(shoe);
  }
  if (c.outfit === "dress" || c.outfit === "robe" || c.outfit === "apron") { const sk = inked(new THREE.CylinderGeometry(.3, .62, .8, 20), coat); sk.position.y = .62; f.add(sk); }
  const torso = inked(new THREE.CylinderGeometry(.5, .42, 1.05, 20), coat); torso.position.y = 1.3; f.add(torso); parts.torso = torso;
  if (c.outfit === "uniform" || c.outfit === "suit" || c.outfit === "coat") {
    for (let i = 0; i < 3; i++) { const b = new THREE.Mesh(new THREE.SphereGeometry(.04, 8, 8), toon("#e8b234")); b.position.set(.06, 1.55 - i * .27, .5 - i * .02); f.add(b); }
  }
  for (const s of [-1, 1]) {
    const arm = new THREE.Group(); arm.position.set(s * .58, 1.7, 0);
    const up = inked(new THREE.CylinderGeometry(.12, .1, .75, 12), coat); up.position.y = -.36; arm.add(up);
    const hand = inked(new THREE.SphereGeometry(.12, 12, 10), skin); hand.position.y = -.78; arm.add(hand);
    f.add(arm); parts["arm" + s] = arm;
  }
  const head = new THREE.Group(); head.position.y = 2.28; f.add(head); parts.head = head;
  const skull = inked(new THREE.SphereGeometry(.56, 28, 22), skin, 1.04); skull.scale.set(.9, 1, .92); head.add(skull);
  for (const s of [-1, 1]) { const ear = inked(new THREE.SphereGeometry(.09, 10, 8), skin); ear.position.set(s * .5, 0, 0); head.add(ear); }
  if (c.hair !== "bald") {
    const cap = new THREE.Mesh(new THREE.SphereGeometry(.585, 24, 16, 0, Math.PI * 2, 0, Math.PI * (c.hair === "long" ? .62 : .46)), toon(hair)); cap.scale.set(.93, 1.02, .96); cap.position.y = .02; cap.rotation.x = -.18; head.add(cap);
    if (c.hair === "long") { const back = new THREE.Mesh(new THREE.CylinderGeometry(.5, .45, 1.1, 18, 1, true), toon(hair)); back.material.side = THREE.DoubleSide; back.position.set(0, -.35, -.2); head.add(back); }
    if (c.hair === "bun") { const bun = inked(new THREE.SphereGeometry(.18, 12, 10), hair); bun.position.set(0, .62, -.1); head.add(bun); }
    if (c.hair === "spiky") for (let i = 0; i < 7; i++) { const sp = new THREE.Mesh(new THREE.ConeGeometry(.12, .35, 6), toon(hair)); const a = -.9 + i * .3; sp.position.set(Math.sin(a) * .42, .56 + Math.cos(a) * .12, 0); sp.rotation.z = -a * .6; head.add(sp); }
  }
  const hat = c.headwear;
  if (hat === "top_hat") { const h = inked(new THREE.CylinderGeometry(.34, .36, .6, 20), "#2a2630"); h.position.y = .78; head.add(h); const br = inked(new THREE.CylinderGeometry(.62, .62, .06, 24), "#2a2630"); br.position.y = .5; head.add(br); }
  else if (hat === "bowler") { const h = inked(new THREE.SphereGeometry(.4, 18, 12, 0, Math.PI * 2, 0, Math.PI / 2), "#2a2630"); h.position.y = .52; head.add(h); const br = inked(new THREE.CylinderGeometry(.56, .56, .05, 24), "#2a2630"); br.position.y = .5; head.add(br); }
  else if (hat === "cap" || hat === "navy_hat") { const col = hat === "navy_hat" ? "#222c5c" : coat; const h = inked(new THREE.SphereGeometry(.5, 20, 12, 0, Math.PI * 2, 0, Math.PI / 2), col); h.position.y = .3; h.scale.set(1, .8, 1); head.add(h); const v = inked(new THREE.CylinderGeometry(.42, .42, .05, 20, 1, false, -1.2, 2.4), col); v.position.set(0, .3, .35); head.add(v); }
  else if (hat === "crown") { const h = inked(new THREE.CylinderGeometry(.4, .34, .3, 8), "#f0c438"); h.position.y = .68; head.add(h); }
  else if (hat === "helmet") { const h = inked(new THREE.SphereGeometry(.6, 20, 12, 0, Math.PI * 2, 0, Math.PI * .55), "#7c828e"); h.position.y = .02; head.add(h); }
  else if (hat === "bandana") { const h = inked(new THREE.SphereGeometry(.58, 20, 12, 0, Math.PI * 2, 0, Math.PI * .36), "#c43832"); h.position.y = .05; head.add(h); }
  if (c.facial_hair === "beard" || c.facial_hair === "goatee") { const b = inked(new THREE.SphereGeometry(.4, 16, 12), c.age === "old" ? "#aaaab2" : hair); b.scale.set(c.facial_hair === "goatee" ? .4 : .9, .7, .5); b.position.set(0, -.38, .26); head.add(b); }
  if (c.facial_hair === "mustache" || c.facial_hair === "beard") { const m = new THREE.Mesh(new THREE.CapsuleGeometry(.045, .26, 4, 8), toon(hair)); m.rotation.z = Math.PI / 2; m.position.set(0, -.2, .5); head.add(m); }
  const eyes = [], brows = [];
  for (const s of [-1, 1]) {
    const e = new THREE.Mesh(new THREE.SphereGeometry(.105, 16, 12), new THREE.MeshBasicMaterial({ color: 0xfcfaf6 })); e.scale.set(1, 1.1, .5); e.position.set(s * .2, .06, .5); head.add(e);
    const p = new THREE.Mesh(new THREE.SphereGeometry(.055, 12, 10), new THREE.MeshBasicMaterial({ color: 0x20182a })); p.position.set(0, 0, .09); p.scale.set(1, 1, .6); e.add(p);
    const lid = new THREE.Mesh(new THREE.SphereGeometry(.112, 16, 12), toon(skin)); lid.scale.set(1, 1.15, .52); lid.position.set(0, 0, .0); lid.visible = false; e.add(lid);
    eyes.push({ e, p, lid, s });
    const b = new THREE.Mesh(new THREE.BoxGeometry(.2, .05, .05), toon(hair)); b.position.set(s * .2, .24, .52); head.add(b); brows.push({ b, s });
  }
  const nose = inked(new THREE.SphereGeometry(.07, 10, 8), skin); nose.position.set(0, -.04, .55); head.add(nose);
  const mouth = new THREE.Mesh(new THREE.CircleGeometry(.1, 20), new THREE.MeshBasicMaterial({ color: 0x5a1e2a })); mouth.position.set(0, -.22, .525); head.add(mouth);
  f.userData = { parts, eyes, brows, mouth, c, base: 0, head };
  return f;
}

function applyFace(f, emo, blink, talk, t) {
  const { eyes, brows, mouth } = f.userData; const [bi, bo, es, st] = EMO[emo] || EMO.neutral;
  for (const { e, p, lid, s } of eyes) {
    e.scale.set(es, 1.1 * es, .5); lid.visible = blink; lid.scale.set(1.0, blink ? 1.2 : 1.15, .6);
    p.position.x = Math.sin(t * .7) * .015;
  }
  for (const { b, s } of brows) { b.rotation.z = -s * (bi * 3.2) + (st === 4 && s > 0 ? .25 : 0); b.position.y = .24 + (emo === "surprised" || emo === "scared" ? .07 : 0) - (bo * .5) + (st === 4 && s > 0 ? .04 : 0); }
  const open = talk === 0 ? (st === 3 ? .5 : 0) : talk === 1 ? .55 : 1;
  const smile = st === 5 ? 1 : 0;
  mouth.scale.set(talk ? 1 : (st === 3 ? .6 : 1.1), Math.max(.12, open * 1.0 + (smile && !talk ? .18 : 0) * 0), 1);
  mouth.position.y = -.22 - (talk === 2 ? .02 : 0);
  mouth.rotation.z = st === 4 && !talk ? .15 : 0;
}

function poseFigure(f, pose, t) {
  const { parts } = f.userData; const sw = Math.sin(t * 2.2);
  parts["arm-1"].rotation.set(0, 0, .1); parts["arm1"].rotation.set(0, 0, -.1);
  parts["leg-1"].rotation.x = 0; parts["leg1"].rotation.x = 0;
  if (pose === "point") { parts["arm1"].rotation.set(-1.45, 0, -.2); }
  else if (pose === "hands_up") { parts["arm-1"].rotation.set(0, 0, 2.7); parts["arm1"].rotation.set(0, 0, -2.7); }
  else if (pose === "hold") { parts["arm-1"].rotation.set(-1.0, 0, .5); parts["arm1"].rotation.set(-1.0, 0, -.5); }
  else if (pose === "walk") { parts["arm-1"].rotation.x = sw * .6; parts["arm1"].rotation.x = -sw * .6; parts["leg-1"].rotation.x = -sw * .5; parts["leg1"].rotation.x = sw * .5; }
  f.position.y = (pose === "walk" ? Math.abs(sw) * .05 : 0) + Math.sin(t * 2) * .012;
}

window.__load = async (s) => {
  spec = s;
  scene = new THREE.Scene(); cast = [];
  const T = TOD[s.tod] || TOD.sunset;
  const cv = document.createElement("canvas"); cv.width = 4; cv.height = 256; const g = cv.getContext("2d");
  const gr = g.createLinearGradient(0, 0, 0, 256); gr.addColorStop(0, T.top); gr.addColorStop(1, T.bot); g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; scene.background = tex;
  scene.fog = new THREE.Fog(new THREE.Color(T.bot), 28, 95);
  scene.add(new THREE.HemisphereLight(new THREE.Color(T.top).lerp(new THREE.Color("#ffffff"), .5), new THREE.Color(T.bot).multiplyScalar(.7), T.amb * 2.6));
  const fill = new THREE.DirectionalLight(0xffffff, .9); fill.position.set(1, 3, 9); scene.add(fill);
  const sun = new THREE.DirectionalLight(T.sun, T.si); sun.position.set(...T.dir); scene.add(sun);
  if (s.tod === "night" || s.tod === "dusk") { const m = new THREE.Mesh(new THREE.SphereGeometry(2.2, 24, 18), new THREE.MeshBasicMaterial({ color: 0xf6f0ce, fog: false })); m.position.set(14, 17, -42); scene.add(m); }
  // ground (Sculta sets add their own scenery on top)
  const gnd = new THREE.Mesh(new THREE.CircleGeometry(80, 48), toon(GROUND[s.loc] || "#5c5c6c")); gnd.rotation.x = -Math.PI / 2; gnd.position.y = -.02; scene.add(gnd);
  if (s.glb) {
    await new Promise((res) => loader.load(s.glb, (gl) => {
      gl.scene.traverse((o) => { if (o.isMesh) { const c = o.material.color ? o.material.color.clone() : new THREE.Color("#888"); const em = o.material.emissive ? o.material.emissive.clone() : null; const tr = o.material.transparent, op = o.material.opacity;
        o.material = new THREE.MeshToonMaterial({ color: c, gradientMap: grad, transparent: tr, opacity: op }); if (em && em.getHex() > 0) { o.material = new THREE.MeshBasicMaterial({ color: em.clone().multiplyScalar(1.0).add(c.clone().multiplyScalar(.2)) }); } } });
      scene.add(gl.scene); res();
    }, undefined, () => res()));
  }
  const chars = s.characters || []; const n = chars.length;
  chars.forEach((ch, i) => {
    const f = makeFigure(ch.spec); const x = n === 1 ? 0 : (i - (n - 1) / 2) * (s.shot === "wide" ? 2.2 : 1.7);
    f.position.x = x; f.rotation.y = n === 1 ? 0 : (i - (n - 1) / 2) * -.28; f.userData.base = x; f.userData.emo = ch.emotion || "neutral"; f.userData.pose = ch.pose || "idle";
    scene.add(f); cast.push(f);
  });
  cam = new THREE.PerspectiveCamera(40, W / H, .1, 200);
  window.__ready = true;
};

window.__frame = ({ u, talk, blink, beat, t, kind }) => {
  const sh = spec.shot || "medium", n = cast.length || 1;
  let dist = sh === "wide" ? 10.5 : sh === "medium" ? 5.8 : 4.3, h = sh === "wide" ? 2.4 : 2.0, ty = sh === "wide" ? 1.7 : sh === "medium" ? 1.9 : 2.2;
  if (n > 1) dist *= 1.0 + .25 * (n - 1);
  let k = 1, dx = 0, dy = 0, fov = 40;
  if (kind === "push_in") k = 1.0 - .22 * u; else if (kind === "pull_out") k = .8 + .22 * u;
  else if (kind === "pan_left") dx = (.5 - u) * 2.4; else if (kind === "pan_right") dx = (u - .5) * 2.4;
  else if (kind === "tilt_up") dy = (u - .5) * -1.2;
  else if (kind === "crash_zoom") k = 1 - .3 * (1 - Math.exp(-6 * u)); else { dx = Math.sin(u * 6.28) * .5; k = .96 + .04 * Math.sin(u * 3.14); }
  k -= .02 * Math.exp(-(beat || 0) / .11);
  cam.fov = fov; cam.updateProjectionMatrix();
  cam.position.set(dx + .9 * Math.sin(u * .8 - .4) * (sh === "wide" ? 1.5 : 1), h + dy + (sh === "closeup" ? 0 : .2), dist * k);
  cam.lookAt(dx * .5, ty + dy * .4, 0);
  cast.forEach((f, i) => {
    poseFigure(f, f.userData.pose, t + i);
    const speaker = i === 0;
    applyFace(f, f.userData.emo, blink, speaker ? talk : 0, t);
    f.userData.head.rotation.y = Math.sin(t * .6 + i) * .08 + (speaker && talk ? Math.sin(t * 9) * .02 : 0);
    f.userData.head.rotation.x = speaker && talk ? .03 : 0;
    f.scale.setScalar(1 + Math.sin(t * 2 + i) * .006);
  });
  renderer.render(scene, cam);
  return true;
};
