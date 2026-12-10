// React Three Rapier scene. The page is driven from outside: window.__step(dt) advances physics by exactly dt and renders one frame.
import React, { useEffect, useMemo, useRef } from "react";
import { createRoot } from "react-dom/client";
import { Canvas, useThree } from "@react-three/fiber";
import { Physics, RigidBody, CuboidCollider, useRapier } from "@react-three/rapier";
import * as THREE from "three";

const q = new URLSearchParams(location.search);
const KIND = q.get("kind") || "collapse";
const PALETTE = ["#2c58a8", "#ee8a74", "#e0ac34", "#268a80", "#c85c2a", "#f5e6ca"];
const gradient = (() => {
  const d = new Uint8Array([70, 150, 255]);
  const t = new THREE.DataTexture(d, 3, 1, THREE.RedFormat);
  t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t;
})();

function Toon({ color }) { return <meshToonMaterial color={color} gradientMap={gradient} />; }
function Inked({ size, color }) {            // thin black outline = back-face copy, slightly bigger
  return (<group>
    <mesh><boxGeometry args={size} /><Toon color={color} /></mesh>
    <mesh scale={1.045}><boxGeometry args={size} /><meshBasicMaterial color="#1e171c" side={THREE.BackSide} /></mesh>
  </group>);
}

function Bodies() {
  const { step } = useRapier();   // step() also syncs the meshes (the internal loop is paused so we control time exactly)
  const bodies = useRef([]);
  const items = useMemo(() => {
    const out = []; let n = 0;
    if (KIND === "collapse") {            // a brick tower that gets hit by a heavy ball
      for (let y = 0; y < 9; y++) for (let x = 0; x < 3; x++) out.push({ p: [x * 1.02 - 1 + (y % 2) * 0.5, y * 1.02 + 0.5, 0], s: [1, 1, 1], c: PALETTE[(x + y) % 5] });
      out.push({ p: [-6, 3.5, 0], s: [1.5, 1.5, 1.5], c: "#1e171c", ball: true, v: [17, 4, 0] });
    } else if (KIND === "explosion") {    // a pile blown apart from the centre at t=0.4s
      for (let y = 0; y < 5; y++) for (let x = 0; x < 5; x++) out.push({ p: [x * 1.05 - 2.1, y * 1.05 + 0.5, 0], s: [1, 1, 1], c: PALETTE[(x * 2 + y) % 5], boom: true });
    } else {                              // fall: crates and coins rain down
      for (let i = 0; i < 38; i++) out.push({ p: [((i * 37) % 11) - 5, 8 + (i % 12) * 1.7, ((i * 13) % 5) - 2], s: [0.8 + (i % 3) * 0.3, 0.8, 0.8], c: PALETTE[i % 6] });
    }
    return out;
  }, []);
  useEffect(() => {
    let t = 0;
    window.__step = (dt) => new Promise((res) => {
      t += dt;
      if (KIND === "explosion" && t >= 0.4 && !window.__boom) {
        window.__boom = true;
        bodies.current.forEach((b) => { if (!b) return; const p = b.translation(); const dx = p.x, dy = p.y - 1.2, dz = 0.2 + (p.z || 0); const l = Math.hypot(dx, dy, dz) || 1;
          b.applyImpulse({ x: (dx / l) * 24, y: (dy / l) * 26 + 10, z: (dz / l) * 12 }, true); b.applyTorqueImpulse({ x: 4, y: 3, z: 5 }, true); });
      }
      step(dt);
      requestAnimationFrame(() => requestAnimationFrame(res));
    });
    window.__ready = true;
  }, [step]);
  return items.map((it, i) => (
    <RigidBody key={i} ref={(r) => (bodies.current[i] = r)} position={it.p} colliders="cuboid" linearVelocity={it.v || [0, 0, 0]} restitution={0.15} friction={0.9} mass={it.ball ? 40 : 1}>
      <Inked size={it.s} color={it.c} />
    </RigidBody>
  ));
}

function Rig() { const { camera } = useThree(); useEffect(() => { camera.position.set(0, 8, 24); camera.lookAt(0, 4, 0); }, []); return null; }

function App() {
  return (
    <Canvas frameloop="always" gl={{ preserveDrawingBuffer: true, antialias: true }} camera={{ fov: 42, near: 0.1, far: 200 }} shadows>
      <color attach="background" args={[q.get("bg") || "#264e96"]} />
      <hemisphereLight args={["#ffd9c0", "#3a5aa8", 1.1]} />
      <directionalLight position={[-8, 12, 10]} intensity={2.4} color="#ffb99a" castShadow />
      <Rig />
      <Physics gravity={[0, -18, 0]} timeStep={1 / 60} paused>
        <Bodies />
        <RigidBody type="fixed"><CuboidCollider args={[40, 0.5, 20]} position={[0, -0.5, 0]} />
          <mesh position={[0, -0.5, 0]}><boxGeometry args={[80, 1, 40]} /><Toon color="#c85c2a" /></mesh></RigidBody>
      </Physics>
    </Canvas>
  );
}
createRoot(document.getElementById("root")).render(<App />);
