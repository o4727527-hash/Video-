import React from "react";
import { Composition } from "remotion";
import { Short2027 } from "./Short2027";
import { D0, FPS, StorySpec } from "./engine/story";

const DEFAULT_SPEC: StorySpec = {
  title: "Sample 2027 Short",
  description: "Automated 3D cartoon short",
  hashtags: ["#history", "#facts", "#shorts"],
  topic: "Sample Story",
  year: "1831",
  place: "England",
  environment: "town_bridge",
  totalFrames: 1710,
  durationSeconds: 57,
  flashAt: 110,
  musicMood: "march",
  bpm: 120,
  analogyShotId: 4,
  cast: [
    {
      id: "lead",
      name: "Lead",
      outfit: { jacket: "#b6342a", pants: "#2b3040", boots: "#1d1a18", hat: "cap", cap: "#2b3040" },
    },
  ],
  shots: [
    {
      id: 1,
      beat: "hook",
      a: 0,
      b: 110,
      light: "day",
      cInf: 14,
      camStart: { pos: [0, D0 + 2.2, 10], look: [0, D0 + 1.4, 0], fov: 38, roll: 0.03 },
      camEnd: { pos: [0.6, D0 + 2.0, 8.5], look: [0, D0 + 1.4, 0], fov: 35, roll: -0.02 },
      actors: [{ id: "lead", x: 0, z: 0, mode: "march", expr: "grin" }],
    },
    {
      id: 2,
      beat: "ending",
      a: 110,
      b: 1710,
      light: "golden",
      cInf: 10,
      camStart: { pos: [4, D0 + 2.6, 12], look: [0, D0 + 1.4, 0], fov: 40, roll: 0 },
      camEnd: { pos: [-4, D0 + 2.4, 10], look: [0, D0 + 1.4, 0], fov: 36, roll: 0.04 },
      actors: [{ id: "lead", x: 0, z: 0, mode: "stand", expr: "smile" }],
    },
  ],
};

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Short2027"
      component={Short2027}
      durationInFrames={DEFAULT_SPEC.totalFrames}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{ storySpec: DEFAULT_SPEC }}
      calculateMetadata={({ props }) => {
        const sp = props?.storySpec ?? DEFAULT_SPEC;
        return {
          durationInFrames: sp.totalFrames,
          fps: FPS,
          width: 1080,
          height: 1920,
        };
      }}
    />
  );
};
