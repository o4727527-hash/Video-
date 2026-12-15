import { Expr, Outfit, Prop } from "./toon";

export const FPS = 30;
export const D0 = 6.0;
export type V3 = [number, number, number];

export const clamp01 = (x: number) => Math.max(0, Math.min(1, x));
export const smooth = (x: number) => {
  const u = clamp01(x);
  return u * u * (3 - 2 * u);
};
export const smoother = (x: number) => {
  const u = clamp01(x);
  return u * u * u * (u * (u * 6 - 15) + 10);
};
export const easeOut = (u: number) => 1 - (1 - clamp01(u)) ** 4;

export type EnvironmentKind =
  | "town_bridge"
  | "harbor_sea"
  | "plaza_palace"
  | "park_meadow"
  | "canyon_road";

export type ActorRoleSpec = {
  id: string;
  name: string;
  outfit: Outfit;
  scale?: number;
};

export type ActorBeatSpec = {
  id: string;
  x: number;
  y?: number;
  z: number;
  endX?: number;
  endZ?: number;
  mode: "march" | "stroll" | "stand" | "sit" | "fall";
  expr: Expr;
  sideView?: boolean;
  facing?: -1 | 0 | 1;
  prop?: Prop;
  tilt?: number;
  wave?: number;
};

export type LandmarkPropSpec = {
  kind:
    | "ship"
    | "cart"
    | "crate"
    | "tower"
    | "monument"
    | "cannon"
    | "arch"
    | "stage"
    | "pendulum"
    | "flagpole"
    | "barrel"
    | "balloon";
  x: number;
  y?: number;
  z: number;
  endX?: number;
  endZ?: number;
  scale?: number;
  yaw?: number;
  color?: string;
  sway?: boolean;
};

export type FxCueSpec = {
  kind: "burst" | "splash" | "puff" | "stars" | "creak" | "ring" | "note";
  atFrame: number;
  durFrames: number;
  x: number;
  y: number;
  z: number;
  scale?: number;
  color?: string;
};

export type ShotSpec = {
  id: number;
  beat: string;
  a: number;
  b: number;
  light: "day" | "golden";
  xfade?: number;
  cInf: number;
  camStart: { pos: V3; look: V3; fov: number; roll: number };
  camEnd: { pos: V3; look: V3; fov: number; roll: number };
  pushInRate?: number;
  kickAt?: number[];
  foreground?: { kind: "bush" | "post" | "crate" | "pillar"; x: number; y: number; z: number; h: number }[];
  actors: ActorBeatSpec[];
  crowdCount?: number;
  crowdCenter?: [number, number];
  crowdMode?: "march" | "stroll" | "stand";
  props?: LandmarkPropSpec[];
  fx?: FxCueSpec[];
  signText?: string;
  sunAz?: number;
  sunEl?: number;
};

export type StorySpec = {
  title: string;
  description: string;
  hashtags: string[];
  topic: string;
  year: string;
  place: string;
  environment: EnvironmentKind;
  totalFrames: number;
  durationSeconds: number;
  flashAt: number;
  musicMood: "march" | "capriccio" | "heroic" | "mystery";
  bpm: number;
  cast: ActorRoleSpec[];
  shots: ShotSpec[];
  analogyShotId: number;
  captions?: { text: string; a: number; b: number }[];
};

export const shotAt = (spec: StorySpec, f: number): ShotSpec =>
  spec.shots.find((s) => f >= s.a && f < s.b) ?? spec.shots[spec.shots.length - 1];

export const layersAt = (spec: StorySpec, f: number): { id: number; alpha: number }[] => {
  for (let i = 1; i < spec.shots.length; i++) {
    const s = spec.shots[i];
    const x = s.xfade ?? 0;
    if (x > 0 && f >= s.a - x / 2 && f < s.a + x / 2) {
      return [
        { id: spec.shots[i - 1].id, alpha: 1 },
        { id: s.id, alpha: (f - (s.a - x / 2) + 1) / (x + 1) },
      ];
    }
  }
  return [{ id: shotAt(spec, f).id, alpha: 1 }];
};

export const camForShot = (s: ShotSpec, f: number) => {
  const span = Math.max(1, s.b - s.a);
  const u = smoother((f - s.a) / span);
  const lerp3 = (p0: V3, p1: V3): V3 => [
    p0[0] + (p1[0] - p0[0]) * u,
    p0[1] + (p1[1] - p0[1]) * u,
    p0[2] + (p1[2] - p0[2]) * u,
  ];
  let pos = lerp3(s.camStart.pos, s.camEnd.pos);
  const look = lerp3(s.camStart.look, s.camEnd.look);
  let fov = s.camStart.fov + (s.camEnd.fov - s.camStart.fov) * u;
  let roll = s.camStart.roll + (s.camEnd.roll - s.camStart.roll) * u;

  const push = (s.pushInRate ?? 0.0022) * (f - s.a);
  fov = Math.max(24, fov * Math.max(0.84, 1 - push * 0.4));

  if (s.kickAt) {
    for (const kf of s.kickAt) {
      const df = f - kf;
      if (df >= 0 && df < 7) {
        const amp = (1 - df / 7) * 0.18 * (df % 2 === 0 ? 1 : -1);
        pos = [pos[0] + amp * 0.7, pos[1] + amp, pos[2]];
        roll += amp * 4.0;
      }
    }
  }
  return { pos, look, fov, roll };
};
