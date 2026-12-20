// Real 3D bodies (torso, arms, legs, boots) for the characters: the head, face and hat stay the 2D drawing on a camera-facing card,
// so every hat and expression keeps working, while the body turns, leans and moves in true perspective like the reference.
import * as THREE from "three";
import { lit } from "./props";
import { frontMetrics, type Outfit } from "tpl/toon";

const K = 0.00216;  // metres per card pixel (the card is 600 x 1000 px = 1.3 x 2.16 m)
export type Body = {
  root: THREE.Group; hip: THREE.Group; yHip: number;
  arm: Record<"l" | "r", { sh: THREE.Group; el: THREE.Group }>; leg: Record<"l" | "r", { th: THREE.Group; kn: THREE.Group }>;
  hammer: THREE.Group; M: ReturnType<typeof frontMetrics>;
};
const dark = (hex: string, k: number) => new THREE.Color(hex).lerp(new THREE.Color("#241726"), k).getStyle();

function limb(len: number, r: number, color: string) {
  const g = new THREE.Group();
  const geo = new THREE.CylinderGeometry(r, r, len, 8); geo.translate(0, -len / 2, 0);
  const m = new THREE.Mesh(geo, lit(color)); m.castShadow = true; g.add(m);
  return g;
}
const stripeTex = (jacket: string, stripe: string) => {
  const c = document.createElement("canvas"); c.width = 64; c.height = 256; const g = c.getContext("2d")!;
  for (let i = 0; i < 9; i++) { g.fillStyle = i % 2 ? stripe : jacket; g.fillRect(0, (i * 256) / 9, 64, 256 / 9 + 1); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
};

export function makeBody(o: Outfit, seed: number): Body {
  const M = frontMetrics(o, seed, 0), Y = (py: number) => (M.sole - py) * K;
  const root = new THREE.Group(), hip = new THREE.Group(), yHip = Y(M.hipY);
  hip.position.set(0, yHip, 0); root.add(hip);
  // torso: an egg of the jacket colour (striped if the story's character wears stripes)
  const topPx = M.chin + 0.02 * M.HH, rx = M.torsoHalfW * K, ry = ((M.torsoBot - topPx) / 2) * K;  // the egg stops just under the chin, so it never covers the 2D face
  const tm = o.stripe ? lit("#ffffff", stripeTex(o.jacket, o.stripe)) : lit(o.jacket);
  const torso = new THREE.Mesh(new THREE.SphereGeometry(1, 24, 16), tm);
  torso.scale.set(rx, ry, rx * 0.78); torso.position.set(0, Y((M.torsoBot + topPx) / 2) - yHip, 0); torso.castShadow = true; hip.add(torso);
  for (let i = 0; i < 3; i++) { const b = new THREE.Mesh(new THREE.SphereGeometry(0.012, 8, 6), lit("#1b1520")); b.position.set(0, torso.position.y + ry * (0.45 - i * 0.4), rx * 0.78 * 0.96 * Math.sqrt(Math.max(0.05, 1 - Math.pow(0.45 - i * 0.4, 2)))); hip.add(b); }
  // arms: shoulder + elbow joints
  const armR = 0.016, ua = 0.5 * M.HH * K, fa = 0.55 * M.HH * K, armCol = dark(o.jacket, 0.5);
  const arm = {} as Body["arm"];
  for (const [key, side] of [["l", -1], ["r", 1]] as const) {
    const sh = new THREE.Group(); sh.position.set(side * 0.85 * M.torsoHalfW * K, Y(M.chin + 0.12 * M.HH) - yHip, 0); hip.add(sh);
    sh.add(limb(ua, armR, armCol));
    const el = new THREE.Group(); el.position.set(0, -ua, 0); sh.add(el);
    el.add(limb(fa, armR, armCol));
    const hand = new THREE.Mesh(new THREE.SphereGeometry(0.03, 10, 8), lit(armCol)); hand.position.set(0, -fa, 0); el.add(hand);
    arm[key] = { sh, el };
  }
  // legs: thigh + knee, boots
  const legLen = (M.sole - 4 * M.u - M.hipY) * K, legR = 0.019, legCol = dark(o.pants, 0.55), leg = {} as Body["leg"];
  for (const [key, side] of [["l", -1], ["r", 1]] as const) {
    const th = new THREE.Group(); th.position.set(side * 15 * M.u * K, 0, 0); hip.add(th);
    th.add(limb(legLen / 2, legR, legCol));
    const kn = new THREE.Group(); kn.position.set(0, -legLen / 2, 0); th.add(kn);
    kn.add(limb(legLen / 2, legR, legCol));
    const boot = new THREE.Mesh(new THREE.SphereGeometry(1, 12, 8), lit(o.boots)); boot.scale.set(0.05, 0.032, 0.09); boot.position.set(0, -legLen / 2 + 0.02, 0.035); kn.add(boot);
    leg[key] = { th, kn };
  }
  // a hammer for the hammer action (hidden otherwise)
  const hammer = new THREE.Group(); hammer.visible = false;
  const handle = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.36, 6), lit("#8a5a3c")); handle.position.y = -0.1; hammer.add(handle);
  const head = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.07, 0.07), lit("#8f97a8")); head.position.y = -0.28; hammer.add(head);
  arm.r.el.add(hammer); hammer.position.set(0, -fa, 0);
  root.traverse((m) => { if ((m as THREE.Mesh).isMesh) (m as THREE.Mesh).receiveShadow = true; });
  return { root, hip, yHip, arm, leg, hammer, M };
}

export type BodyPose = { l: [number, number]; r: [number, number]; phase: number; moving: boolean; fast: boolean; tilt: number; hammer: boolean };
const rad = (d: number) => (d * Math.PI) / 180;
export function poseBody(b: Body, p: BodyPose) {
  b.hip.rotation.z = -rad(p.tilt);
  b.arm.l.sh.rotation.z = -rad(p.l[0]); b.arm.l.el.rotation.z = -rad(p.l[1]);
  b.arm.r.sh.rotation.z = rad(p.r[0]); b.arm.r.el.rotation.z = rad(p.r[1]);
  const swing = p.moving ? Math.sin(2 * Math.PI * p.phase) : 0, amp = p.fast ? 0.95 : 0.6;
  b.arm.l.sh.rotation.x = p.moving ? swing * 0.6 : 0; b.arm.r.sh.rotation.x = p.moving ? -swing * 0.6 : 0;
  for (const [key, ph] of [["l", 0], ["r", 0.5]] as const) {
    const s = p.moving ? Math.sin(2 * Math.PI * (p.phase + ph)) * amp : 0;
    b.leg[key].th.rotation.x = -s * 0.8; b.leg[key].kn.rotation.x = Math.max(0, s) * 1.1;
  }
  b.hammer.visible = p.hammer;
}
