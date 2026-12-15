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
    levels: 4,
    radius: 0.6,
  });
  const mip = b.mipmapBlurPass;
  const setSize = mip.setSize.bind(mip);
  mip.setSize = (w: number, h: number) => setSize(Math.round((960 * w) / Math.max(h, 1)), 960);
  return b;
};

const fwd = new THREE.Vector3();
const fpt = new THREE.Vector3();

const Inner: React.FC<{ id: number; spec: StorySpec }> = ({ id, spec }) => {
  const f = useCurrentFrame();
  const { camera, scene } = useThree();
  const world = useMemo(() => new StoryWorld(spec), [spec]);
  const target = useMemo(() => new THREE.Vector3(), []);

  const fx = useMemo(() => {
    const ink = new InkPass(scene, camera as THREE.PerspectiveCamera);
    const lens = new LensBlur({ maxCoC: 16, nearScale: 1.2 });
    return {
      ink,
      disposeInk: () => ink.dispose(),
      lens,
      disposeLens: () => lens.dispose(),
      bloom: makeBloom(),
      tone: new ToneMappingEffect({ mode: ToneMappingMode.NEUTRAL }),
      grade: new GradeEffect(GRADES.day, GRADE_STRENGTH.day),
    };
  }, [camera, scene]);

  useEffect(
    () => () => {
      fx.disposeInk();
      fx.disposeLens();
    },
    [fx]
  );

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
      width={720}
      height={1280}
      style={{ width: "100%", height: "100%" }}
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

const CaptionOverlay: React.FC<{ spec: StorySpec; frame: number }> = ({ spec, frame }) => {
  const cap = spec.captions?.find((c) => frame >= c.a && frame <= c.b);
  if (!cap) return null;
  const age = frame - cap.a;
  const scale = age < 3 ? 0.92 + (age / 3) * 0.1 : age < 6 ? 1.02 - ((age - 3) / 3) * 0.02 : 1;
  return (
    <div
      style={{
        position: "absolute",
        left: 64,
        right: 64,
        bottom: 340,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        transform: `scale(${scale.toFixed(3)})`,
      }}
    >
      <div
        style={{
          fontFamily: "'Trebuchet MS', 'Arial Rounded MT Bold', sans-serif",
          fontWeight: 900,
          fontSize: 64,
          lineHeight: 1.12,
          textAlign: "center",
          color: "#ffffff",
          letterSpacing: "0.01em",
          WebkitTextStroke: "10px #241726",
          paintOrder: "stroke fill",
          textShadow: "0 6px 14px rgba(24, 15, 32, 0.55)",
          textTransform: "uppercase",
        }}
      >
        {cap.text}
      </div>
    </div>
  );
};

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
      <CaptionOverlay spec={storySpec} frame={f} />
      {flash > 0 && <AbsoluteFill style={{ background: "#ffffff", opacity: flash }} />}
    </AbsoluteFill>
  );
};
