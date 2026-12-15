import React, { useEffect, useMemo } from "react";
import * as THREE from "three";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import { EffectComposer } from "@react-three/postprocessing";
import { BlendFunction, BloomEffect, ToneMappingEffect, ToneMappingMode } from "postprocessing";
import { StoryWorld } from "./engine/story_world";
import { InkPass, noInkFallback } from "./engine/ink";
import { LensBlur } from "./engine/lensblur";
import { GradeEffect, GRADES, GRADE_STRENGTH, gradeFor } from "./engine/grade";
import { layersAt, shotAt, StorySpec } from "./engine/story";

const makeBloom = () => {
  const b = new BloomEffect({
    blendFunction: BlendFunction.ADD,
    intensity: 0.5,
    luminanceThreshold: 1.0,
    luminanceSmoothing: 0.2,
    mipmapBlur: true,
    levels: 6,
    radius: 0.6,
  });
  const mip = b.mipmapBlurPass;
  const setSize = mip.setSize.bind(mip);
  mip.setSize = (w: number, h: number) => setSize(Math.round((1920 * w) / Math.max(h, 1)), 1920);
  return b;
};

const fwd = new THREE.Vector3();
const fpt = new THREE.Vector3();

const Inner: React.FC<{ id: number; spec: StorySpec }> = ({ id, spec }) => {
  const f = useCurrentFrame();
  const { camera, scene } = useThree();
  const world = useMemo(() => new StoryWorld(spec), [spec]);
  const target = useMemo(() => new THREE.Vector3(), []);

  const fx = useMemo(
    () => ({
      ink: new InkPass(scene, camera as THREE.PerspectiveCamera),
      lens: new LensBlur({ maxCoC: 24, nearScale: 1.2 }),
      bloom: makeBloom(),
      tone: new ToneMappingEffect({ mode: ToneMappingMode.NEUTRAL }),
      grade: new GradeEffect(GRADES.day, GRADE_STRENGTH.day),
    }),
    [camera, scene]
  );

  useEffect(() => () => fx.ink.dispose(), [fx]);

  const post = useMemo(
    () => (
      <EffectComposer multisampling={0}>
        <primitive object={fx.ink} dispose={null} />
        <primitive object={fx.lens.pre} dispose={null} />
        <primitive object={fx.lens.main} dispose={null} />
        <primitive object={fx.bloom} dispose={null} />
        <primitive object={fx.tone} dispose={null} />
        <primitive object={fx.grade} dispose={null} />
      </EffectComposer>
    ),
    [fx]
  );

  const cam = camera as THREE.PerspectiveCamera;
  target.copy(world.update(id, f, cam, scene));
  noInkFallback(world.root);

  const shot = spec.shots.find((s) => s.id === id) ?? shotAt(spec, f);
  cam.getWorldDirection(fwd);
  fpt.copy(target);
  fx.lens.focus = Math.max(0.3, fpt.sub(cam.position).dot(fwd));
  fx.lens.cInf = shot.cInf;
  gradeFor(fx.grade, shot.light);

  return (
    <>
      <primitive object={world.root} dispose={null} />
      {post}
    </>
  );
};

const ShotView: React.FC<{ id: number; spec: StorySpec; alpha: number }> = ({ id, spec, alpha }) => (
  <AbsoluteFill style={{ opacity: alpha }}>
    <ThreeCanvas
      width={1080}
      height={1920}
      shadows
      gl={{
        antialias: false,
        stencil: false,
        powerPreference: "high-performance",
        toneMappingExposure: 1.0,
      }}
      camera={{ fov: 40, near: 0.2, far: 1500 }}
    >
      <Inner id={id} spec={spec} />
    </ThreeCanvas>
  </AbsoluteFill>
);

export const Short2027: React.FC<{ storySpec: StorySpec }> = ({ storySpec }) => {
  const f = useCurrentFrame();
  const flash =
    f >= storySpec.flashAt && f < storySpec.flashAt + 4
      ? [1, 0.75, 0.45, 0.2][f - storySpec.flashAt]
      : 0;

  return (
    <AbsoluteFill style={{ background: "#cfe3f2" }}>
      {layersAt(storySpec, f).map((l, i) => (
        <ShotView key={i ? "over" : "base"} id={l.id} spec={storySpec} alpha={l.alpha} />
      ))}
      {flash > 0 && <AbsoluteFill style={{ background: "#ffffff", opacity: flash }} />}
    </AbsoluteFill>
  );
};
