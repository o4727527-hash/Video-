import * as THREE from "three";
import { Batch, boxGeo, buildTown, flagTex, kitClone, Kit, lam, Ray, V } from "./build";
import { blobMaterial, CARD_K, cardShade } from "./cardshade";
import { NOINK } from "./ink";
import { LIGHTS, LightPreset, LOOK } from "./lights";
import {
  bed,
  CLOUD_DAY,
  CLOUD_GOLD,
  cloudHD,
  cobbleHD,
  ctex,
  grassHD,
  planksHD,
  stoneHD,
  waterFar,
  waterNear,
} from "./paint";
import { CHAR, LFB, TONE, twoTone, untone } from "./shade";
import {
  ActorBeatSpec,
  camForShot,
  clamp01,
  D0,
  FPS,
  LandmarkPropSpec,
  ShotSpec,
  smooth,
  StorySpec,
} from "./story";
import {
  bodyFront,
  bodySide,
  Expr,
  fxBlob,
  fxBurst,
  fxCreak,
  fxNote,
  fxPuff,
  fxRing,
  fxSplash,
  fxStars,
  Outfit,
  Pen,
} from "./toon";

type Entry = { cv: HTMLCanvasElement; tex: THREE.CanvasTexture; w: number; h: number };
type Req = { key: string; w: number; h: number; k: number; draw: (p: Pen) => void; tex?: THREE.CanvasTexture };

const makeEntry = (w: number, h: number): Entry => {
  const cv = document.createElement("canvas");
  cv.width = w;
  cv.height = h;
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return { cv, tex, w, h };
};

class Pool {
  private live = new Map<string, Entry>();
  private free: Entry[] = [];
  private reqs: Req[] = [];

  req(key: string, w: number, h: number, k: number, draw: (p: Pen) => void) {
    const r: Req = { key: `${w}x${h}|${key}`, w, h, k, draw };
    this.reqs.push(r);
    return r;
  }

  flush() {
    const want = new Map<string, Req[]>();
    for (const r of this.reqs) {
      const l = want.get(r.key);
      if (l) l.push(r);
      else want.set(r.key, [r]);
    }
    for (const [key, e] of this.live) {
      if (!want.has(key)) {
        this.live.delete(key);
        this.free.push(e);
      }
    }
    for (const [key, rs] of want) {
      let e = this.live.get(key);
      if (!e) {
        const r = rs[0];
        const i = this.free.findIndex((x) => x.w === r.w && x.h === r.h);
        e = i >= 0 ? this.free.splice(i, 1)[0] : makeEntry(r.w, r.h);
        const g = e.cv.getContext("2d")!;
        g.setTransform(1, 0, 0, 1, 0, 0);
        g.clearRect(0, 0, e.w, e.h);
        g.setTransform(r.k, 0, 0, r.k, 0, 0);
        r.draw(new Pen(g));
        e.tex.needsUpdate = true;
        this.live.set(key, e);
      }
      for (const r of rs) r.tex = e.tex;
    }
    this.reqs = [];
  }
}

const blank = (() => {
  const c = document.createElement("canvas");
  c.width = c.height = 2;
  return new THREE.CanvasTexture(c);
})();

const SU = 0.00216;
const BODY_GEO = (() => {
  const g = new THREE.PlaneGeometry(600 * SU, 1000 * SU);
  g.translate(0, (975 - 500) * SU, 0);
  return g;
})();
const CARD_GEO = new THREE.PlaneGeometry(1, 1);

class ActorSprite {
  mesh: THREE.Mesh;
  mat: THREE.MeshLambertMaterial;
  dmat: THREE.MeshDepthMaterial;
  r: Req | null = null;

  constructor(parent: THREE.Object3D) {
    this.mat = cardShade(new THREE.MeshLambertMaterial({ map: blank, alphaTest: 0.5, side: THREE.DoubleSide }));
    this.mat.alphaToCoverage = false;
    this.dmat = new THREE.MeshDepthMaterial({
      depthPacking: THREE.RGBADepthPacking,
      map: blank,
      alphaTest: 0.5,
      side: THREE.DoubleSide,
    });
    this.mesh = new THREE.Mesh(BODY_GEO, this.mat);
    this.mesh.customDepthMaterial = this.dmat;
    this.mesh.onBeforeRender = (r) => {
      const rt = r.getRenderTarget();
      CARD_K.uPx.value = (rt ? rt.height : r.domElement.height) / 1920;
    };
    this.mesh.castShadow = false;
    this.mesh.receiveShadow = true;
    this.mesh.visible = false;
    this.mesh.rotation.order = "YXZ";
    this.mesh.renderOrder = 1;
    this.mesh.layers.set(NOINK);
    parent.add(this.mesh);
  }

  bind() {
    const t = this.r?.tex;
    if (t) {
      this.mat.map = t;
      this.dmat.map = t;
    }
  }
}

class FxSprite {
  mesh: THREE.Mesh;
  mat: THREE.MeshBasicMaterial;
  soft: THREE.MeshBasicMaterial;
  blob: THREE.MeshBasicMaterial;
  r: Req | null = null;

  constructor(parent: THREE.Object3D) {
    this.mat = new THREE.MeshBasicMaterial({ map: blank, alphaTest: 0.5, side: THREE.DoubleSide });
    this.mat.alphaToCoverage = false;
    this.soft = new THREE.MeshBasicMaterial({ map: blank, transparent: true, depthWrite: false, side: THREE.DoubleSide });
    this.blob = blobMaterial(blank);
    this.mesh = new THREE.Mesh(CARD_GEO, this.mat);
    this.mesh.visible = false;
    this.mesh.layers.set(NOINK);
    parent.add(this.mesh);
  }

  use(mode: "cut" | "soft" | "blob") {
    this.mesh.material = mode === "blob" ? this.blob : mode === "soft" ? this.soft : this.mat;
    this.mesh.renderOrder = mode === "blob" ? 0 : 2;
  }

  bind() {
    const t = this.r?.tex;
    if (t) {
      this.mat.map = t;
      this.soft.map = t;
      this.blob.map = t;
    }
  }
}

const quadUp = (x0: number, x1: number, z0: number, z1: number, u: number, v: number, dy = 0) => {
  const y = D0 + dy;
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute([x0, y, z1, x1, y, z1, x1, y, z0, x0, y, z1, x1, y, z0, x0, y, z0], 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(Array(6).fill([0, 1, 0]).flat(), 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, u, 0, u, v, 0, 0, u, v, 0, v], 2));
  return g;
};

const wallQuad = (x0: number, x1: number, z: number, dir: number) => {
  const g = new THREE.BufferGeometry();
  const y0 = -0.6;
  const y1 = D0;
  g.setAttribute("position", new THREE.Float32BufferAttribute([x0, y0, z, x1, y0, z, x1, y1, z, x0, y0, z, x1, y1, z, x0, y1, z], 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(Array(6).fill([0, 0, dir]).flat(), 3));
  const u = Math.abs(x1 - x0) / 4;
  const v = (y1 - y0) / 4;
  g.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, u, 0, u, v, 0, 0, u, v, 0, v], 2));
  return g;
};

const discTex = () =>
  ctex("sunDisc2027", 128, 128, (g) => {
    const gr = g.createRadialGradient(64, 64, 58, 64, 64, 64);
    gr.addColorStop(0, "rgba(255,255,255,1)");
    gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr;
    g.fillRect(0, 0, 128, 128);
  });

const haloTex = () =>
  ctex("sunHalo2027", 256, 256, (g) => {
    const im = g.createImageData(256, 256);
    for (let y = 0; y < 256; y++) {
      for (let x = 0; x < 256; x++) {
        const u = Math.hypot(x - 127.5, y - 127.5) / 128;
        const a = (0.55 * Math.exp(-((u / 0.25) ** 2)) + 0.35 * Math.exp(-((u / 0.6) ** 2))) * (1 - clamp01((u - 0.8) / 0.2));
        const i = (y * 256 + x) * 4;
        im.data[i] = im.data[i + 1] = im.data[i + 2] = 255;
        im.data[i + 3] = Math.round(255 * Math.min(1, a));
      }
    }
    g.putImageData(im, 0, 0);
  });

const WATER_DECL = `#include <common>
varying vec3 vWP;
uniform vec3 wNearC, wMidC, wFarC, wCrest, wTrough, wGlint, wShade;
uniform sampler2D wNearTex, wFarTex;
uniform float wTime;`;

const WATER_COL = `
  vec3 wV = vWP - cameraPosition;
  float wd = length(wV);
  float wDep = asin(clamp(-wV.y / max(wd, 0.001), 0.0, 1.0));
  float wf = 1.0 - smoothstep(0.0, 0.42, wDep);
  vec3 wc = mix(mix(wNearC, wMidC, smoothstep(0.0, 0.55, wf)), wFarC, smoothstep(0.55, 1.0, wf));
  vec2 wp = vWP.xz + vec2(0.35 * wTime, 0.0);
  vec4 mk = mix(texture2D(wNearTex, wp / 8.0), texture2D(wFarTex, wp / 40.0 + 0.37), smoothstep(25.0, 90.0, wd));
  wc = mix(wc, wTrough, mk.g * 0.6);
  wc = mix(wc, wCrest, mk.r * 0.7);
  wc = mix(wc, wGlint, mk.b * (0.3 + 0.5 * wf));
  diffuseColor.rgb = wc;`;

const makePropMesh = (p: LandmarkPropSpec, mats: Record<string, THREE.MeshLambertMaterial>): THREE.Object3D => {
  const g = new THREE.Group();
  const s = p.scale ?? 1;
  const colMat = p.color ? twoTone(new THREE.MeshLambertMaterial({ color: p.color })) : mats.wood;

  if (p.kind === "ship") {
    const hull = new THREE.Mesh(boxGeo(V(-2.2, 0, -5.5), V(2.2, 1.6, 5.5), 1, true), mats.wood);
    const prow = new THREE.Mesh(new THREE.ConeGeometry(1.8, 3.0, 4), mats.wood);
    prow.rotation.x = -Math.PI / 2;
    prow.rotation.z = Math.PI / 4;
    prow.position.set(0, 0.9, -6.5);
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.18, 7.5, 8), mats.wood);
    mast.position.set(0, 5.0, 0);
    const sail = new THREE.Mesh(new THREE.BoxGeometry(3.8, 4.2, 0.14), mats.cream);
    sail.position.set(0, 5.3, -0.2);
    g.add(hull, prow, mast, sail);
  } else if (p.kind === "cart") {
    const body = new THREE.Mesh(boxGeo(V(-1.1, 0.55, -1.6), V(1.1, 1.45, 1.6), 1, true), colMat);
    g.add(body);
    for (const wx of [-1.2, 1.2]) {
      for (const wz of [-1.0, 1.0]) {
        const w = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 0.22, 14), mats.iron);
        w.rotation.z = Math.PI / 2;
        w.position.set(wx, 0.55, wz);
        g.add(w);
      }
    }
  } else if (p.kind === "tower") {
    const base = new THREE.Mesh(boxGeo(V(-1.6, 0, -1.6), V(1.6, 8.5, 1.6), 2, true), mats.stone);
    const roof = new THREE.Mesh(new THREE.ConeGeometry(2.3, 2.8, 4), mats.roofRed);
    roof.rotation.y = Math.PI / 4;
    roof.position.set(0, 9.9, 0);
    g.add(base, roof);
  } else if (p.kind === "monument") {
    const plinth = new THREE.Mesh(boxGeo(V(-1.8, 0, -1.8), V(1.8, 1.4, 1.8), 2, true), mats.cope);
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.65, 0.9, 6.2, 12), mats.stone);
    shaft.position.set(0, 4.5, 0);
    const top = new THREE.Mesh(new THREE.SphereGeometry(0.95, 12, 10), colMat);
    top.position.set(0, 8.1, 0);
    g.add(plinth, shaft, top);
  } else if (p.kind === "cannon") {
    const base = new THREE.Mesh(boxGeo(V(-0.65, 0, -0.9), V(0.65, 0.7, 0.9), 1, true), mats.wood);
    const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.34, 2.6, 12), mats.iron);
    barrel.rotation.x = Math.PI / 2 - 0.22;
    barrel.position.set(0, 1.05, -0.4);
    g.add(base, barrel);
  } else if (p.kind === "arch") {
    for (const sx of [-2.4, 2.4]) {
      const col = new THREE.Mesh(boxGeo(V(sx - 0.65, 0, -0.7), V(sx + 0.65, 5.4, 0.7), 2, true), mats.stone);
      g.add(col);
    }
    const lintel = new THREE.Mesh(boxGeo(V(-3.3, 5.4, -0.9), V(3.3, 6.8, 0.9), 2, true), mats.cope);
    g.add(lintel);
  } else if (p.kind === "stage") {
    const deck = new THREE.Mesh(boxGeo(V(-3.8, 0, -2.5), V(3.8, 0.9, 2.5), 1, true), mats.wood);
    const podium = new THREE.Mesh(boxGeo(V(-0.55, 0.9, -1.3), V(0.55, 2.1, -0.6), 1, true), colMat);
    g.add(deck, podium);
  } else if (p.kind === "pendulum") {
    for (const sx of [-1.8, 1.8]) {
      const leg = new THREE.Mesh(boxGeo(V(sx - 0.14, 0, -0.14), V(sx + 0.14, 4.4, 0.14)), mats.wood);
      g.add(leg);
    }
    const bar = new THREE.Mesh(boxGeo(V(-2.0, 4.3, -0.15), V(2.0, 4.6, 0.15)), mats.wood);
    const wire = new THREE.Mesh(boxGeo(V(-0.04, 1.3, -0.04), V(0.04, 4.3, 0.04)), mats.iron);
    const bob = new THREE.Mesh(new THREE.SphereGeometry(0.55, 14, 12), colMat);
    bob.position.set(0, 1.2, 0);
    bob.name = "bob";
    g.add(bar, wire, bob);
  } else if (p.kind === "flagpole") {
    const pole = new THREE.Mesh(boxGeo(V(-0.08, 0, -0.08), V(0.08, 6.2, 0.08)), mats.wood);
    const flag = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.0, 0.06), mats.flag);
    flag.position.set(0.85, 5.4, 0);
    g.add(pole, flag);
  } else if (p.kind === "balloon") {
    const env = new THREE.Mesh(new THREE.SphereGeometry(2.1, 16, 14), colMat);
    env.position.set(0, 4.6, 0);
    const basket = new THREE.Mesh(boxGeo(V(-0.6, 0, -0.6), V(0.6, 1.0, 0.6), 1, true), mats.wood);
    g.add(env, basket);
  } else if (p.kind === "barrel") {
    const cyl = new THREE.Mesh(new THREE.CylinderGeometry(0.52, 0.48, 1.15, 12), mats.wood);
    cyl.position.set(0, 0.58, 0);
    g.add(cyl);
  } else {
    const crate = new THREE.Mesh(boxGeo(V(-0.65, 0, -0.65), V(0.65, 1.3, 0.65), 1, true), colMat);
    g.add(crate);
  }

  g.scale.setScalar(s);
  g.traverse((o) => {
    const m = o as THREE.Mesh;
    if (m.isMesh) {
      m.castShadow = true;
      m.receiveShadow = true;
    }
  });
  return g;
};

export class StoryWorld {
  root = new THREE.Group();
  private spec: StorySpec;
  private pool = new Pool();
  private actors: ActorSprite[] = [];
  private fxs: FxSprite[] = [];
  private hemi: THREE.HemisphereLight;
  private sun: THREE.DirectionalLight;
  private sky: THREE.Mesh;
  private skyMat: THREE.ShaderMaterial;
  private fog = new THREE.Fog("#bccbec", 25, 420);
  private WU: Record<string, THREE.IUniform>;
  private sunDisc: THREE.Sprite;
  private sunHalo: THREE.Sprite;
  private sunCache = new Map<number, THREE.Vector3>();
  private cloudMaps: Record<"day" | "golden", THREE.Texture[]>;
  private clouds: THREE.Mesh[] = [];
  private fgs: { o: THREE.Object3D; a: number; b: number }[] = [];
  private shotProps = new Map<number, { spec: LandmarkPropSpec; obj: THREE.Object3D }[]>();
  private signGroup = new THREE.Group();
  private signMat: THREE.MeshBasicMaterial;
  private frustum = new THREE.Frustum();
  private m4 = new THREE.Matrix4();
  private v = new THREE.Vector3();
  private sph = new THREE.Sphere();

  constructor(spec: StorySpec, kit: Kit = {}) {
    this.spec = spec;
    const R = this.root;

    this.skyMat = new THREE.ShaderMaterial({
      uniforms: {
        c0: { value: new THREE.Color() },
        c1: { value: new THREE.Color() },
        c2: { value: new THREE.Color() },
        c3: { value: new THREE.Color() },
        c4: { value: new THREE.Color() },
        e: { value: new THREE.Vector4() },
      },
      vertexShader: "varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
      fragmentShader: `uniform vec3 c0, c1, c2, c3, c4; uniform vec4 e; varying vec3 vP;
        void main(){ float el = asin(clamp(normalize(vP).y, -1.0, 1.0));
          vec3 c = mix(c0, c1, smoothstep(0.0, e.x, el));
          c = mix(c, c2, smoothstep(e.x, e.y, el));
          c = mix(c, c3, smoothstep(e.y, e.z, el));
          c = mix(c, c4, smoothstep(e.z, e.w, el));
          gl_FragColor = vec4(c, 1.0); }`,
      side: THREE.BackSide,
      depthWrite: false,
      fog: false,
    });
    this.sky = new THREE.Mesh(new THREE.SphereGeometry(1100, 48, 24), this.skyMat);
    this.sky.renderOrder = -1;
    this.sky.frustumCulled = false;
    this.sky.layers.set(NOINK);
    R.add(this.sky);

    this.sunDisc = new THREE.Sprite(
      new THREE.SpriteMaterial({ map: discTex(), color: new THREE.Color(6.0, 4.4, 2.4), fog: false, depthWrite: false })
    );
    this.sunHalo = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: haloTex(),
        color: new THREE.Color(1, 1, 1),
        fog: false,
        depthWrite: false,
        depthTest: true,
        transparent: true,
        blending: THREE.AdditiveBlending,
      })
    );
    this.sunDisc.renderOrder = -0.5;
    this.sunHalo.renderOrder = 5;
    for (const m of [this.sunDisc, this.sunHalo]) {
      m.frustumCulled = false;
      m.layers.set(NOINK);
      R.add(m);
    }

    this.hemi = new THREE.HemisphereLight("#cfe6ff", "#6c5c8c", 1.1);
    this.sun = new THREE.DirectionalLight("#fff0d6", 2.6);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    R.add(this.hemi, this.sun, this.sun.target);

    this.cloudMaps = {
      day: [0, 1, 2, 3].map((k) => cloudHD(k, CLOUD_DAY)),
      golden: [0, 1, 2, 3].map((k) => cloudHD(k, CLOUD_GOLD)),
    };
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * Math.PI * 2 + 0.3;
      const d = 620 + (i % 3) * 60;
      const m = new THREE.Mesh(
        new THREE.PlaneGeometry(1, 1),
        new THREE.MeshBasicMaterial({
          map: this.cloudMaps.day[i % 4],
          color: new THREE.Color(1.1, 1.1, 1.1),
          transparent: true,
          depthWrite: false,
          fog: false,
        })
      );
      const w = 130 + (i % 4) * 30;
      m.position.set(Math.cos(a) * d, 120 + (i % 4) * 38, Math.sin(a) * d);
      m.scale.set(w, w / 2, 1);
      m.layers.set(NOINK);
      this.clouds.push(m);
      R.add(m);
    }

    const mats: Record<string, THREE.MeshLambertMaterial> = {
      grass: lam("grassHD27", () => ({ map: grassHD() })),
      cobble: lam("cobbleHD27", () => ({ map: cobbleHD() })),
      stone: lam("stoneHD27", () => ({ map: stoneHD("stoneHD27") })),
      cope: lam("copeHD27", () => ({ map: stoneHD("copeHD27", ["#e6dccd", "#ddd3c3", "#ece4d6", "#d6cbba"], "#aea293") })),
      wood: lam("planksHD27", () => ({ map: planksHD() })),
      bed: lam("bed27", () => ({ map: bed() })),
      iron: twoTone(new THREE.MeshLambertMaterial({ color: "#3d414c" }), 0.15),
      cream: twoTone(new THREE.MeshLambertMaterial({ color: "#f3ead6" })),
      roofRed: twoTone(new THREE.MeshLambertMaterial({ color: "#b64838" })),
      flag: lam("flag27", () => ({ map: flagTex(), side: THREE.DoubleSide })),
    };

    const b = new Batch();
    const env = spec.environment;

    for (const s of [-1, 1]) {
      const zn = s * 30;
      const zf = s * 900;
      b.add(s < 0 ? quadUp(-900, 900, zf, zn, 450, 217.5) : quadUp(-900, 900, zn, zf, 450, 217.5), mats.grass);
      b.add(
        s < 0 ? quadUp(-160, 160, -36.5, -30, 80, 1.625, 0.012) : quadUp(-160, 160, 30, 36.5, 80, 1.625, 0.012),
        mats.cobble
      );
      b.add(
        s < 0 ? quadUp(-8, 8, -170, -36.5, 4, 33.375, 0.012) : quadUp(-8, 8, 36.5, 170, 4, 33.375, 0.012),
        mats.cobble
      );
      b.add(s < 0 ? wallQuad(-900, 900, -30, 1) : wallQuad(900, -900, 30, -1), mats.stone);
      for (const [x0, x1] of [
        [-600, -4.6],
        [4.6, 600],
      ]) {
        b.add(boxGeo(V(x0, D0, s < 0 ? -30.5 : 30), V(x1, D0 + 0.75, s < 0 ? -30 : 30.5), 2), mats.cope);
      }
    }

    if (env === "town_bridge" || env === "canyon_road") {
      b.add(boxGeo(V(-2.6, D0 - 0.45, -30), V(2.6, D0 + 0.02, 30), 2, true), mats.wood);
      for (const zc of [-27, 27]) {
        for (const xc of [-3.3, 3.3]) {
          b.add(boxGeo(V(xc - 0.7, -0.6, zc - 0.8), V(xc + 0.7, 15.2, zc + 0.8), 2), mats.stone);
        }
        b.add(boxGeo(V(-4.0, 15.2, zc - 0.8), V(4.0, 16.8, zc + 0.8), 2, true), mats.cope);
      }
      for (let z = -28; z <= 28; z += 2.0) {
        for (const px of [-2.45, 2.45]) {
          b.add(boxGeo(V(px - 0.08, D0, z - 0.08), V(px + 0.08, D0 + 1.1, z + 0.08)), mats.wood);
        }
      }
      b.add(boxGeo(V(-2.5, D0 + 1.0, -30), V(-2.38, D0 + 1.12, 30)), mats.wood);
      b.add(boxGeo(V(2.38, D0 + 1.0, -30), V(2.5, D0 + 1.12, 30)), mats.wood);
    } else if (env === "plaza_palace") {
      b.add(quadUp(-28, 28, -30, 30, 14, 15, 0.02), mats.cobble);
      b.add(boxGeo(V(-14, D0, -24), V(14, D0 + 1.2, -16), 2, true), mats.cope);
      b.add(boxGeo(V(-10, D0 + 1.2, -23), V(10, D0 + 9.0, -17), 2, true), mats.stone);
    } else if (env === "harbor_sea") {
      b.add(boxGeo(V(-4.0, D0 - 0.4, -30), V(4.0, D0 + 0.05, 6), 2, true), mats.wood);
      for (let z = -28; z <= 4; z += 4) {
        for (const px of [-3.6, 3.6]) {
          b.add(boxGeo(V(px - 0.25, -0.6, z - 0.25), V(px + 0.25, D0 + 0.8, z + 0.25)), mats.wood);
        }
      }
    } else {
      b.add(quadUp(-22, 22, -30, 30, 11, 15, -0.05), mats.grass);
      b.add(quadUp(-3.2, 3.2, -30, 30, 1.6, 15, 0.03), mats.cobble);
    }

    b.add(quadUp(-900, 900, -30, 30, 225, 7.5, -0.6 - D0), mats.bed);
    b.build(R);

    const rays: Ray[] = [];
    for (const sh of spec.shots) {
      const mid = camForShot(sh, Math.round((sh.a + sh.b) / 2));
      for (const camPt of [
        { p: sh.camStart.pos, l: sh.camStart.look },
        { p: mid.pos, l: mid.look },
        { p: sh.camEnd.pos, l: sh.camEnd.look },
      ]) {
        const o = V(...camPt.p);
        const l = V(...camPt.l);
        const diff = l.sub(o);
        const len = diff.length() || 1;
        rays.push({ o, d: diff.normalize(), len, core: true });
      }
    }
    buildTown(R, kit, rays);

    const wNear = waterNear();
    const wFar = waterFar();
    for (const t of [wNear, wFar]) {
      t.colorSpace = THREE.NoColorSpace;
      t.anisotropy = 8;
      t.needsUpdate = true;
    }
    this.WU = {
      wNearC: { value: new THREE.Color() },
      wMidC: { value: new THREE.Color() },
      wFarC: { value: new THREE.Color() },
      wCrest: { value: new THREE.Color() },
      wTrough: { value: new THREE.Color() },
      wGlint: { value: new THREE.Color() },
      wShade: { value: new THREE.Vector3(0.5, 0.56, 0.72) },
      wNearTex: { value: wNear },
      wFarTex: { value: wFar },
      wTime: { value: 0 },
    };
    const waterM = new THREE.MeshLambertMaterial({ color: 0xffffff });
    waterM.onBeforeCompile = (sh) => {
      Object.assign(sh.uniforms, this.WU);
      sh.vertexShader = sh.vertexShader
        .replace("#include <common>", "#include <common>\nvarying vec3 vWP;")
        .replace("#include <project_vertex>", "#include <project_vertex>\nvWP = (modelMatrix * vec4(transformed, 1.0)).xyz;");
      sh.fragmentShader = sh.fragmentShader
        .replace("#include <common>", WATER_DECL)
        .replace("#include <map_fragment>", WATER_COL)
        .replace("#include <lights_fragment_begin>", "float sunVis = 1.0;\n" + LFB)
        .replace(
          "#include <lights_fragment_end>",
          "#include <lights_fragment_end>\n  reflectedLight.directDiffuse = diffuseColor.rgb * mix(wShade, vec3(1.0), sunVis);\n  reflectedLight.indirectDiffuse = vec3(0.0);"
        );
    };
    waterM.customProgramCacheKey = () => "river2027";
    const wm = new THREE.Mesh(quadUp(-900, 900, -30, 30, 1, 1, -D0), waterM);
    wm.receiveShadow = true;
    R.add(wm);

    for (const sh of spec.shots) {
      const list: { spec: LandmarkPropSpec; obj: THREE.Object3D }[] = [];
      for (const pr of sh.props ?? []) {
        const obj = makePropMesh(pr, mats);
        obj.visible = false;
        R.add(obj);
        list.push({ spec: pr, obj });
      }
      this.shotProps.set(sh.id, list);

      for (const fg of sh.foreground ?? []) {
        const vegName = fg.kind === "bush" ? "bush" : fg.kind === "pillar" ? "oak" : "shrub";
        const o = kitClone(kit, vegName, fg.h);
        if (o) {
          o.position.set(fg.x, fg.y, fg.z);
          o.visible = false;
          R.add(o);
          this.fgs.push({ o, a: sh.a, b: sh.b });
        }
      }
    }

    this.signMat = new THREE.MeshBasicMaterial({ color: 0xe6e6e6, alphaTest: 0.5 });
    const board = new THREE.Mesh(new THREE.PlaneGeometry(1.8, 1.15), this.signMat);
    board.layers.set(NOINK);
    board.position.set(0, 1.65, -0.05);
    board.rotation.y = Math.PI;
    const back = new THREE.Mesh(new THREE.BoxGeometry(1.88, 1.22, 0.08), mats.wood);
    back.position.set(0, 1.65, 0);
    const pL = new THREE.Mesh(new THREE.BoxGeometry(0.12, 2.2, 0.12), mats.wood);
    pL.position.set(-0.6, 1.1, 0.07);
    const pR = new THREE.Mesh(new THREE.BoxGeometry(0.12, 2.2, 0.12), mats.wood);
    pR.position.set(0.6, 1.1, 0.07);
    this.signGroup.add(board, back, pL, pR);
    this.signGroup.visible = false;
    R.add(this.signGroup);
  }

  private shotSun(s: ShotSpec, L: LightPreset) {
    let v = this.sunCache.get(s.id);
    if (v) return v;
    const c = camForShot(s, Math.round((s.a + s.b) / 2));
    const dx = c.look[0] - c.pos[0];
    const dz = c.look[2] - c.pos[2];
    const n = Math.hypot(dx, dz) || 1;
    const fx = dx / n;
    const fz = dz / n;
    const az = THREE.MathUtils.degToRad(s.sunAz ?? L.az);
    const el = THREE.MathUtils.degToRad(s.sunEl ?? L.el);
    const hx = fx * Math.cos(az) - fz * Math.sin(az);
    const hz = fz * Math.cos(az) + fx * Math.sin(az);
    v = new THREE.Vector3(hx * Math.cos(el), Math.sin(el), hz * Math.cos(el)).normalize();
    this.sunCache.set(s.id, v);
    return v;
  }

  private actor(i: number) {
    while (this.actors.length <= i) this.actors.push(new ActorSprite(this.root));
    return this.actors[i];
  }

  private fx(i: number) {
    while (this.fxs.length <= i) this.fxs.push(new FxSprite(this.root));
    return this.fxs[i];
  }

  update(id: number, f: number, cam: THREE.PerspectiveCamera, scene: THREE.Scene) {
    const t = f / FPS;
    const s = this.spec.shots.find((x) => x.id === id) ?? this.spec.shots[0];
    const L = LIGHTS[s.light];
    const K = LOOK[s.light];

    const c = camForShot(s, f);
    cam.position.set(...c.pos);
    cam.up.set(0, 1, 0);
    cam.lookAt(...c.look);
    cam.rotateZ(c.roll);
    cam.fov = c.fov;
    cam.near = 0.2;
    cam.far = 1500;
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld();
    const focus = V(...c.look);
    const dist = cam.position.distanceTo(focus);
    cam.layers.enable(NOINK);

    const sunDir = this.shotSun(s, L);
    this.hemi.color.set(L.sky);
    this.hemi.groundColor.set(L.ground);
    this.hemi.intensity = L.hemiI;
    this.sun.color.set(L.sunCol);
    this.sun.intensity = L.sunI;
    const Rr = Math.max(s.light === "golden" ? 30 : 12, THREE.MathUtils.clamp(dist * 1.15 + 7, 12, 95));
    this.sun.position.copy(focus).addScaledVector(sunDir, 220);
    this.sun.target.position.copy(focus);
    const sc = this.sun.shadow.camera;
    sc.left = -Rr;
    sc.right = Rr;
    sc.top = Rr;
    sc.bottom = -Rr;
    sc.near = 20;
    sc.far = 480;
    sc.updateProjectionMatrix();
    this.sun.shadow.bias = L.bias;
    this.sun.shadow.normalBias = L.normalBias * (Rr / 12);

    TONE.uLitCol.value.set(L.lit[0], L.lit[1], L.lit[2]);
    TONE.uShadeCol.value.set(L.shade[0], L.shade[1], L.shade[2]);
    TONE.uShadeLift.value.set(L.lift[0], L.lift[1], L.lift[2]);
    TONE.uLambert.value = L.lambert;
    TONE.uSideK.value = L.sideK;
    TONE.uTerm.value = L.term;
    TONE.uBounce.value.set(K.bounce[0], K.bounce[1], K.bounce[2]);
    TONE.uSat.value = K.sat;
    CHAR.uCharTint.value.set(L.charTint[0], L.charTint[1], L.charTint[2]);
    CHAR.uCharShade.value = L.charShade;
    CHAR.uGrad.value = L.charGrad;
    CHAR.uBodyGrad.value = L.bodyGrad;
    CHAR.uSideTint.value.set(L.sideTint[0], L.sideTint[1], L.sideTint[2]);

    const su = this.skyMat.uniforms;
    K.sky.c.forEach((h, i) => untone(h, su["c" + i].value));
    const e = K.sky.e.map((deg) => THREE.MathUtils.degToRad(deg));
    su.e.value.set(e[1], e[2], e[3], e[4]);
    this.sky.position.copy(cam.position);
    untone(L.fog, this.fog.color);
    this.fog.near = L.fogNear;
    this.fog.far = L.fogFar;
    scene.fog = this.fog;
    scene.background = null;

    const showSun = s.light === "golden";
    this.sunDisc.visible = this.sunHalo.visible = showSun;
    if (showSun) {
      this.sunDisc.position.copy(cam.position).addScaledVector(sunDir, 900);
      this.sunDisc.scale.setScalar(2 * 900 * Math.tan(THREE.MathUtils.degToRad(1.7)));
      this.sunHalo.position.copy(this.sunDisc.position);
      this.sunHalo.scale.setScalar(2 * 900 * Math.tan(THREE.MathUtils.degToRad(24)));
      (this.sunHalo.material as THREE.SpriteMaterial).color.set(L.sunDisc).multiplyScalar(1.3);
    }

    for (let i = 0; i < this.clouds.length; i++) {
      const m = this.clouds[i];
      m.lookAt(cam.position.x, m.position.y, cam.position.z);
      (m.material as THREE.MeshBasicMaterial).map = this.cloudMaps[s.light][i % 4];
    }

    const W = this.WU;
    const wc = K.water;
    untone(wc.near, W.wNearC.value);
    untone(wc.mid, W.wMidC.value);
    untone(wc.far, W.wFarC.value);
    untone(wc.crest, W.wCrest.value);
    untone(wc.trough, W.wTrough.value);
    untone(wc.glint, W.wGlint.value);
    W.wShade.value.set(...wc.shade);
    W.wTime.value = t;

    for (const g of this.fgs) g.o.visible = f >= g.a && f < g.b;
    const uShot = clamp01((f - s.a) / Math.max(1, s.b - s.a));
    for (const [sid, list] of this.shotProps) {
      const vis = sid === id;
      for (const item of list) {
        item.obj.visible = vis;
        if (!vis) continue;
        const p = item.spec;
        const px = p.endX !== undefined ? p.x + (p.endX - p.x) * smooth(uShot) : p.x;
        const pz = p.endZ !== undefined ? p.z + (p.endZ - p.z) * smooth(uShot) : p.z;
        const py = p.y ?? (p.kind === "ship" ? 0.0 : D0);
        item.obj.position.set(px, py + (p.sway ? Math.sin(t * 2.1) * 0.14 : 0), pz);
        item.obj.rotation.y = p.yaw ?? 0;
        item.obj.rotation.z = p.sway ? Math.sin(t * 2.4) * 0.05 : 0;
        if (p.kind === "pendulum") {
          const bob = item.obj.getObjectByName("bob");
          if (bob) bob.position.x = Math.sin(t * 2.6) * 1.1;
        }
      }
    }

    if (s.signText) {
      this.signGroup.visible = true;
      this.signGroup.position.set(4.5, D0, -24);
      this.signMat.map = ctex(`sign_${s.id}_${s.signText}`, 700, 440, (g) => {
        g.fillStyle = "#f2e5c6";
        g.fillRect(0, 0, 700, 440);
        g.strokeStyle = "#241726";
        g.lineWidth = 18;
        g.strokeRect(18, 18, 664, 404);
        g.fillStyle = "#241726";
        g.font = "bold 64px sans-serif";
        g.textAlign = "center";
        g.textBaseline = "middle";
        const words = s.signText!.split(" ");
        const line1 = words.slice(0, Math.ceil(words.length / 2)).join(" ");
        const line2 = words.slice(Math.ceil(words.length / 2)).join(" ");
        g.fillText(line1, 350, line2 ? 170 : 220, 620);
        if (line2) g.fillText(line2, 350, 270, 620);
      });
    } else {
      this.signGroup.visible = false;
    }

    this.frustum.setFromProjectionMatrix(this.m4.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse));
    let ai = 0;
    let fi = 0;
    const usedActors: ActorSprite[] = [];
    const usedFx: FxSprite[] = [];

    const placeActor = (
      key: string,
      x: number,
      y: number,
      z: number,
      outfit: Outfit,
      beat: Partial<ActorBeatSpec>,
      seed: number,
      scale = 1
    ) => {
      if (!this.frustum.intersectsSphere(this.sph.set(this.v.set(x, y + 1.1 * scale, z), 3.5))) return;
      const a = this.actor(ai++);
      const mode = beat.mode ?? "stand";
      const expr: Expr = beat.expr ?? "neutral";
      const phase = ((t * (mode === "march" ? 1.0 : 0.72) + (seed % 7) * 0.14) % 1 + 1) % 1;
      const blink = ((t * 1.1 + (seed % 5) * 0.37) % 1.9) < 0.13 ? 1 : 0;
      const pq = mode === "stand" || mode === "sit" ? 0 : Math.round(phase * 12) % 12;
      const fullKey = `${key}|${mode}|${expr}|${pq}|${blink}|${beat.sideView ? 1 : 0}|${beat.facing ?? 0}`;
      a.r = this.pool.req(fullKey, 300, 500, 0.5, (p) => {
        if (beat.sideView) {
          bodySide(p, outfit, {
            phase,
            expr,
            mode: mode === "march" || mode === "stroll" ? "march" : "stand",
            blink,
            seed,
          });
        } else {
          bodyFront(p, outfit, {
            phase,
            expr,
            mode,
            blink,
            prop: beat.prop ?? null,
            tilt: beat.tilt ?? 0,
            wave: beat.wave ?? 0,
            facing: beat.facing ?? 0,
            seed,
          });
        }
      });
      a.mesh.visible = true;
      a.mesh.position.set(x, y, z);
      a.mesh.rotation.set(0, Math.atan2(cam.position.x - x, cam.position.z - z), 0);
      a.mesh.scale.set(scale, scale, scale);
      a.mesh.castShadow = L.actorShadow;
      usedActors.push(a);

      if (mode !== "fall") {
        const b = this.fx(fi++);
        b.r = this.pool.req("blob27", 96, 96, 1, (p) => fxBlob(p, "#6a6472"));
        b.use("blob");
        b.mesh.visible = true;
        b.mesh.position.set(x, y + 0.018, z);
        b.mesh.rotation.set(-Math.PI / 2, 0, 0);
        b.mesh.scale.set(1.15 * scale, 0.85 * scale, 1);
        usedFx.push(b);
      }
    };

    const roleMap = new Map(this.spec.cast.map((r, idx) => [r.id, { role: r, idx }]));
    for (const ab of s.actors) {
      const entry = roleMap.get(ab.id);
      if (!entry) continue;
      const ax = ab.endX !== undefined ? ab.x + (ab.endX - ab.x) * smooth(uShot) : ab.x;
      const az = ab.endZ !== undefined ? ab.z + (ab.endZ - ab.z) * smooth(uShot) : ab.z;
      const ay = ab.y ?? D0;
      placeActor(ab.id, ax, ay, az, entry.role.outfit, ab, entry.idx + 1, entry.role.scale ?? 1);
    }

    const crowdN = s.crowdCount ?? 0;
    const [cx0, cz0] = s.crowdCenter ?? [0, -14];
    for (let i = 0; i < crowdN; i++) {
      const col = (i % 4) - 1.5;
      const row = Math.floor(i / 4);
      const px = cx0 + col * 1.25 + Math.sin(i * 3.1) * 0.15;
      const pz = cz0 - row * 1.45 - (s.crowdMode === "march" ? uShot * 3.2 : 0);
      const outfit: Outfit = {
        jacket: ["#465978", "#7d4b3b", "#596a48", "#8b6d43"][i % 4],
        pants: "#2d3038",
        boots: "#1d1a18",
        hat: i % 3 === 0 ? "cap" : "hair",
        cap: "#3d3b46",
        hair: "#3c2920",
        head: i % 7,
      };
      placeActor(`crowd_${i % 6}`, px, D0, pz, outfit, { mode: s.crowdMode ?? "stand", expr: "neutral" }, 100 + i, 0.96);
    }

    for (const fx of s.fx ?? []) {
      if (f < fx.atFrame || f >= fx.atFrame + fx.durFrames) continue;
      const u = clamp01((f - fx.atFrame) / Math.max(1, fx.durFrames));
      const e = this.fx(fi++);
      const step = Math.round(u * 10);
      const col = fx.color ?? "#fff3b0";
      e.r = this.pool.req(`fx_${fx.kind}_${step}_${col}`, 256, 256, 1, (p) => {
        if (fx.kind === "burst") fxBurst(p, u, col);
        else if (fx.kind === "splash") fxSplash(p, u);
        else if (fx.kind === "puff") fxPuff(p, u);
        else if (fx.kind === "stars") fxStars(p, u);
        else if (fx.kind === "creak") fxCreak(p, u);
        else if (fx.kind === "ring") fxRing(p, u);
        else fxNote(p, step % 2, col);
      });
      e.use(fx.kind === "puff" ? "soft" : "cut");
      e.mesh.visible = true;
      e.mesh.position.set(fx.x, fx.y, fx.z);
      e.mesh.quaternion.copy(cam.quaternion);
      const sc = fx.scale ?? 1.6;
      e.mesh.scale.set(sc, sc, 1);
      usedFx.push(e);
    }

    for (let i = ai; i < this.actors.length; i++) this.actors[i].mesh.visible = false;
    for (let i = fi; i < this.fxs.length; i++) this.fxs[i].mesh.visible = false;

    this.pool.flush();
    for (const a of usedActors) a.bind();
    for (const e of usedFx) e.bind();
    return focus;
  }
}
