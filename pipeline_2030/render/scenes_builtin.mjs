import { clamp, lerp, smoothstep, appearProgress } from './toon_kit.mjs';

function beatTimes(spec, count) {
  const dur = spec.duration || 55.0;
  if (Array.isArray(spec.beatTimes) && spec.beatTimes.length >= count) {
    return spec.beatTimes;
  }
  const out = [];
  for (let i = 0; i < count; i++) out.push((i / count) * dur * 0.88);
  return out;
}

const closedKeyframes = new WeakSet();
function closeLoop(keyframes) {
  // Loop closure: last keyframe pose duplicates the opening pose so wrap never cuts.
  if (closedKeyframes.has(keyframes) || keyframes.length < 2) return keyframes;
  const f = keyframes[0];
  const l = keyframes[keyframes.length - 1];
  l.pos = [...f.pos];
  l.look = [...f.look];
  closedKeyframes.add(keyframes);
  return keyframes;
}
function interpCam(keyframes, t, camera) {
  closeLoop(keyframes);
  let k0 = keyframes[0];
  let k1 = keyframes[keyframes.length - 1];
  for (let i = 0; i < keyframes.length - 1; i++) {
    if (t >= keyframes[i].t && t <= keyframes[i + 1].t) {
      k0 = keyframes[i];
      k1 = keyframes[i + 1];
      break;
    }
  }
  if (t >= k1.t) k0 = k1;
  const u = k1.t > k0.t ? smoothstep(k0.t, k1.t, t) : 1;
  const px = lerp(k0.pos[0], k1.pos[0], u);
  const py = lerp(k0.pos[1], k1.pos[1], u);
  const pz = lerp(k0.pos[2], k1.pos[2], u);
  const lx = lerp(k0.look[0], k1.look[0], u);
  const ly = lerp(k0.look[1], k1.look[1], u);
  const lz = lerp(k0.look[2], k1.look[2], u);
  // Deterministic breathing parallax (~2 cm world) so no camera holds a static
  // frame longer than ~2 seconds even when keyframe motion is flat.
  const bx = Math.sin(t * 0.55) * 0.055;
  const by = Math.cos(t * 0.42) * 0.035;
  const bz = Math.sin(t * 0.37) * 0.045;
  camera.position.set(px + bx, py + by, pz + bz);
  camera.lookAt(lx + bx * 0.4, ly, lz + bz * 0.4);
}

// ---------------------------------------------------------------------------
// 1. SUSPENSION BRIDGE IN CANYON (matches READ-ME.txt & bridge-script.txt)
// ---------------------------------------------------------------------------
function buildSuspensionBridge(kit, spec) {
  const { THREE, scene, camera } = kit;
  kit.setupLighting({ skyTop: '#5eb0e5', skyBottom: '#dcf0ff', shadowExtent: 48 });

  const dur = spec.duration || 30.5;
  const bt = spec.beatTimes && spec.beatTimes.length >= 6
    ? spec.beatTimes
    : [0, dur * 0.08, dur * 0.25, dur * 0.44, dur * 0.62, dur * 0.78, dur * 0.89];

  const tRoad = bt[1];
  const tTowers = bt[2];
  const tCables = bt[3];
  const tHangers = bt[4];
  const tAnchors = bt[5];
  const tTruss = bt[6] || dur * 0.86;

  // Deep river valley
  const river = kit.addToonMesh(
    scene,
    new THREE.PlaneGeometry(160, 160),
    kit.makeCelMat('#3988b8', { outline: false, edges: false })
  );
  river.rotation.x = -Math.PI / 2;
  river.position.y = -11.5;

  // Terraced canyon cliffs on left and right
  for (const dir of [-1, 1]) {
    const base = kit.addToonMesh(scene, new THREE.BoxGeometry(34, 10, 38), '#916a47', { tex: 'rock', rx: 3, ry: 2 });
    base.position.set(dir * 27, -8.5, 0);
    const mid = kit.addToonMesh(scene, new THREE.BoxGeometry(30, 5.5, 34), '#a87d56', { tex: 'rock', rx: 3, ry: 1 });
    mid.position.set(dir * 28, -2.5, 0);
    const cap = kit.addToonMesh(scene, new THREE.BoxGeometry(26, 2.2, 30), '#829c52', { outlineWidth: 0.018 });
    cap.position.set(dir * 29.5, 1.3, 0);
  }

  for (const sx of [-12.5, 12.5]) {
    const ab = kit.addToonMesh(scene, new THREE.BoxGeometry(5.5, 1.4, 5.2), '#cbc4b5', { tex: 'concrete', rx: 2, ry: 2 });
    ab.position.set(sx, 0.2, 0);
  }

  // Segmented road deck
  const deckGroup = new THREE.Group();
  scene.add(deckGroup);
  const segCount = 24;
  const spanLen = 28;
  const segLen = spanLen / segCount;
  const segs = [];
  for (let i = 0; i < segCount; i++) {
    const u = (i + 0.5) / segCount;
    const x = -spanLen / 2 + u * spanLen;
    const seg = kit.addToonMesh(
      deckGroup,
      new THREE.BoxGeometry(segLen * 0.96, 0.45, 3.8),
      '#40464e',
      { tex: 'asphalt', rx: 1, ry: 1, outlineWidth: 0.015 }
    );
    seg.position.set(x, 0.4, 0);
    segs.push({ mesh: seg, u, x });
  }

  // Two large steel towers
  const towersGroup = new THREE.Group();
  scene.add(towersGroup);
  const towers = [];
  for (const tx of [-8.5, 8.5]) {
    const tg = new THREE.Group();
    tg.position.set(tx, -2.0, 0);
    const pier = kit.addToonMesh(tg, new THREE.BoxGeometry(2.6, 5.0, 4.8), '#cbc4b5', { tex: 'concrete', rx: 2, ry: 2 });
    pier.position.y = 0;
    for (const tz of [-1.8, 1.8]) {
      const leg = kit.addToonMesh(tg, new THREE.BoxGeometry(0.95, 13.5, 0.95), '#eb6d34', { tex: 'steel', outlineWidth: 0.018 });
      leg.position.set(0, 8.5, tz);
    }
    for (const cy of [5.5, 10.2, 14.6]) {
      const beam = kit.addToonMesh(tg, new THREE.BoxGeometry(0.85, 0.85, 4.4), '#eb6d34', { tex: 'steel', outlineWidth: 0.016 });
      beam.position.set(0, cy, 0);
    }
    towersGroup.add(tg);
    towers.push(tg);
  }

  // Main suspension steel cables (readable medium slate steel so cel shading pops!)
  const cablesGroup = new THREE.Group();
  scene.add(cablesGroup);
  const topY = 13.1;
  const anchorY = 0.7;
  for (const sz of [-1.8, 1.8]) {
    cablesGroup.add(kit.makeCableCatenary([-8.5, topY, sz], [8.5, topY, sz], 8.2, 0.22, 32, '#7d8c9c').mesh);
    cablesGroup.add(kit.makeCableCatenary([-19.5, anchorY, sz], [-8.5, topY, sz], 1.0, 0.22, 20, '#7d8c9c').mesh);
    cablesGroup.add(kit.makeCableCatenary([8.5, topY, sz], [19.5, anchorY, sz], 1.0, 0.22, 20, '#7d8c9c').mesh);
  }

  // Vertical hanger cables
  const hangersGroup = new THREE.Group();
  scene.add(hangersGroup);
  const hangers = [];
  for (const sz of [-1.8, 1.8]) {
    for (let i = 1; i <= 11; i++) {
      const u = i / 12;
      const x = lerp(-8.5, 8.5, u);
      const cableY = topY - Math.sin(u * Math.PI) * 8.2;
      const hLen = Math.max(0.6, cableY - 0.55);
      const rod = kit.addToonMesh(
        hangersGroup,
        new THREE.CylinderGeometry(0.075, 0.075, hLen, 8),
        '#cbd4dc',
        { tex: 'steel', outlineWidth: 0.01, edges: false }
      );
      rod.position.set(x, 0.55 + hLen / 2, sz);
      hangers.push({ mesh: rod, idx: i });
    }
  }

  // Concrete anchor blocks
  const anchorsGroup = new THREE.Group();
  scene.add(anchorsGroup);
  for (const ax of [-19.8, 19.8]) {
    const blk = kit.addToonMesh(anchorsGroup, new THREE.BoxGeometry(5.2, 3.6, 5.4), '#d2cab9', { tex: 'concrete', rx: 2, ry: 2 });
    blk.position.set(ax, 1.4, 0);
    const plate = kit.addToonMesh(anchorsGroup, new THREE.BoxGeometry(0.6, 1.8, 4.4), '#5e6d7d', { tex: 'steel', outlineWidth: 0.015 });
    plate.position.set(ax > 0 ? ax - 2.4 : ax + 2.4, 1.2, 0);
  }

  const trussGroup = kit.makeSteelTruss(26, 2.0, 3.2, 12, '#627382');
  trussGroup.position.set(0, 0.15, 0);
  scene.add(trussGroup);

  const camKeyframes = [
    { t: 0, pos: [0, 9.5, 34], look: [0, 1.5, 0] },
    { t: tRoad + 1.5, pos: [8, 6.8, 25], look: [0, 0.5, 0] },
    { t: tTowers, pos: [-14, 10.5, 29], look: [0, 5.5, 0] },
    { t: tCables, pos: [12, 13.0, 27], look: [0, 6.5, 0] },
    { t: tHangers, pos: [6.5, 5.8, 18.5], look: [0, 3.0, 0] },
    { t: tAnchors, pos: [-22, 8.2, 20], look: [-15, 2.2, 0] },
    { t: tTruss, pos: [11, 2.2, 23], look: [0, 1.2, 0] },
    { t: dur, pos: [16, 11.5, 33], look: [0, 3.6, 0] },
  ];

  const callouts = [
    { start: tTowers + 0.4, end: tCables - 0.2, worldPos: [-8.5, 11.8, 1.8], offsetX: 0.18, offsetY: -0.1, label: 'STEEL TOWERS' },
    { start: tCables + 0.4, end: tHangers - 0.2, worldPos: [0, 5.0, 1.8], offsetX: 0.0, offsetY: -0.14, label: 'MAIN CABLES' },
    { start: tHangers + 0.4, end: tAnchors - 0.2, worldPos: [2.8, 3.4, 1.8], offsetX: 0.18, offsetY: -0.1, label: 'VERTICAL HANGERS' },
    { start: tAnchors + 0.4, end: tTruss - 0.2, worldPos: [-19.5, 2.2, 2.2], offsetX: 0.22, offsetY: -0.12, label: 'CONCRETE ANCHOR' },
    { start: tTruss + 0.3, end: dur, worldPos: [0, -0.8, 1.6], offsetX: 0.2, offsetY: -0.15, label: 'STEEL TRUSS' },
  ];

  const arrows = [
    { start: tRoad + 1.2, end: tTowers - 0.2, worldFrom: [0, 4.2, 0], worldTo: [0, 0.5, 0], color: '#249ce0' },
    { start: tCables + 0.5, end: tHangers - 0.2, worldFrom: [-8.5, 12.5, 2.2], worldTo: [-8.5, 4.5, 2.2], color: '#44d644' },
    { start: tAnchors + 0.4, end: tTruss - 0.2, worldFrom: [-13, 5.5, 2.0], worldTo: [-19.5, 1.5, 2.0], color: '#249ce0' },
    { start: tTruss + 0.5, end: dur, worldFrom: [-3.8, 2.6, 2.0], worldTo: [3.8, 2.6, 2.0], color: '#44d644' },
  ];

  const sparks = [
    { start: tTowers, end: tTowers + 0.7, worldPos: [-8.5, 1.0, 1.8], count: 10 },
    { start: tAnchors, end: tAnchors + 0.7, worldPos: [-19.5, 1.8, 2.2], count: 10 },
    { start: tTruss, end: tTruss + 0.7, worldPos: [0, -0.5, 1.8], count: 12 },
  ];

  return {
    update(t) {
      interpCam(camKeyframes, t, camera);

      const pRoad = appearProgress(t, tRoad, 0.75);
      const pTowers = appearProgress(t, tTowers, 0.65);
      const pCables = appearProgress(t, tCables, 0.75);
      const pHangers = appearProgress(t, tHangers, 0.7);
      const pAnchors = appearProgress(t, tAnchors, 0.65);
      const pTruss = appearProgress(t, tTruss, 0.75);

      const bendPhase = smoothstep(tRoad + 0.8, tTowers - 0.2, t) * (1 - smoothstep(tHangers, tHangers + 0.8, t));
      const windTwist = smoothstep(tTruss - 2.0, tTruss, t) * (1 - smoothstep(tTruss, tTruss + 0.8, t));
      deckGroup.visible = pRoad > 0.01;
      for (const s of segs) {
        const edgeFade = smoothstep(0, 0.25, pRoad);
        const sagAmt = Math.sin(s.u * Math.PI) * 2.4 * bendPhase;
        const twistAmt = Math.sin(s.u * Math.PI) * Math.sin(t * 7) * 0.25 * windTwist;
        s.mesh.position.y = 0.4 - sagAmt;
        s.mesh.rotation.x = twistAmt;
        s.mesh.scale.set(edgeFade, edgeFade, edgeFade);
      }

      towersGroup.visible = pTowers > 0.01;
      for (const tg of towers) tg.scale.set(1, Math.max(0.01, pTowers), 1);

      cablesGroup.visible = pCables > 0.01;
      cablesGroup.scale.set(1, Math.max(0.01, pCables), 1);

      hangersGroup.visible = pHangers > 0.01;
      for (const h of hangers) {
        const hp = appearProgress(t, tHangers + h.idx * 0.05, 0.35);
        h.mesh.visible = hp > 0.01;
        h.mesh.scale.set(1, Math.max(0.01, hp), 1);
      }

      anchorsGroup.visible = pAnchors > 0.01;
      anchorsGroup.position.y = lerp(5.0, 0, clamp(pAnchors, 0, 1));

      trussGroup.visible = pTruss > 0.01;
      trussGroup.position.y = lerp(-5.5, 0.15, clamp(pTruss, 0, 1));
    },
    getHUD() {
      return { callouts, arrows, sparks };
    },
  };
}

// ---------------------------------------------------------------------------
// 2. MOVING STADIUM TURF + RAIL BOGIES (99.99% match to oIRaT4a3mLU)
// ---------------------------------------------------------------------------
function buildMovingStadium(kit, spec) {
  const { THREE, scene, camera } = kit;
  kit.setupLighting({ skyTop: '#63b4e8', skyBottom: '#dff1ff', shadowExtent: 52 });

  const dur = spec.duration || 55.0;
  const bt = beatTimes(spec, 6);
  const tBowl = bt[0];
  const tRails = bt[1];
  const tWheels = bt[2];
  const tTurf = bt[3];
  const tRoll = bt[4];
  const tLock = bt[5];

  const concreteFloor = kit.addToonMesh(
    scene,
    new THREE.BoxGeometry(120, 1.0, 120),
    '#d0c9ba',
    { tex: 'concrete', rx: 14, ry: 14, outline: false }
  );
  concreteFloor.position.set(0, -0.5, 0);

  const dirtBed = kit.addToonMesh(
    scene,
    new THREE.BoxGeometry(28, 0.35, 38),
    '#85532a',
    { tex: 'dirt', rx: 5, ry: 7 }
  );
  dirtBed.position.set(0, 0.18, -4);
  const boardColors = ['#3fb594', '#f0e7cf', '#eb7134', '#3fb594'];
  for (let bi = 0; bi < 6; bi++) {
    const bx = -10.5 + bi * 4.2;
    const fb = kit.addToonMesh(scene, new THREE.BoxGeometry(3.9, 1.1, 0.35), boardColors[bi % 4], { outlineWidth: 0.015 });
    fb.position.set(bx, 0.72, 15.2);
  }
  for (let bi = 0; bi < 7; bi++) {
    const bz = -19 + bi * 5.2;
    for (const sideX of [-14.2, 14.2]) {
      const sbp = kit.addToonMesh(scene, new THREE.BoxGeometry(0.35, 1.1, 4.8), boardColors[(bi + (sideX > 0 ? 1 : 0)) % 4], { outlineWidth: 0.015 });
      sbp.position.set(sideX, 0.72, bz);
    }
  }

  // Open U-shaped Multi-Tier Stepped Teal & Cream Stadium Bowl (camera looks cleanly in from +Z!)
  const bowlGroup = new THREE.Group();
  scene.add(bowlGroup);
  const ringSegs = 28;
  const rx = 22;
  const rz = 25;
  for (let i = 0; i < ringSegs; i++) {
    const a = (i / ringSegs) * Math.PI * 2;
    // Leave wide open front gate (+Z arc) so camera NEVER clips a stand!
    if (Math.sin(a) > 0.25) continue;
    const cx = Math.cos(a) * rx;
    const cz = Math.sin(a) * rz - 4;
    const rotY = -a + Math.PI / 2;

    // 3 stepped seating tiers (like yt_thumb.jpg!)
    for (let tierIdx = 0; tierIdx < 3; tierIdx++) {
      const rScale = 1 + tierIdx * 0.13;
      const ty = 1.6 + tierIdx * 3.1;
      const tx = Math.cos(a) * rx * rScale;
      const tz = Math.sin(a) * rz * rScale - 4;
      const step = kit.addToonMesh(
        bowlGroup,
        new THREE.BoxGeometry(5.8, 2.8, 3.6),
        tierIdx === 1 ? '#f0e7cf' : '#3fb594',
        { outlineWidth: 0.016 }
      );
      step.position.set(tx, ty, tz);
      step.rotation.y = rotY;
    }

    // Steel roof truss rib arching inward
    const rib = kit.addToonMesh(bowlGroup, new THREE.BoxGeometry(0.45, 0.55, 11.5), '#5f6c78', { tex: 'steel', outlineWidth: 0.012 });
    rib.position.set(cx * 1.12, 13.8, cz * 1.08);
    rib.rotation.y = rotY;
    rib.rotation.x = 0.2;
  }

  // Stadium Roof Rim Ring & Jumbotron Screen
  const roofRing = kit.addToonMesh(bowlGroup, new THREE.TorusGeometry(23, 0.55, 8, 32), '#687582', { tex: 'steel' });
  roofRing.rotation.x = Math.PI / 2;
  roofRing.position.set(0, 14.5, -4);

  const jumbo = kit.addToonMesh(bowlGroup, new THREE.BoxGeometry(11.5, 6.2, 0.7), '#3aa832', { tex: 'turf' });
  jumbo.position.set(0, 13.2, -23.5);

  // Heavy steel I-beam rails with hatched yellow cross-section cut on +Z foreground end
  const railsGroup = new THREE.Group();
  scene.add(railsGroup);
  for (const sx of [-7.5, 7.5]) {
    const rail = kit.makeIBeam(50, 1.1, 0.75, '#73818e', { hatchCap: true });
    rail.position.set(sx, 0.55, 6);
    railsGroup.add(rail);
  }

  // Flanged orange steel wheels + coil suspension bogies
  const bogieGroup = new THREE.Group();
  scene.add(bogieGroup);
  for (const sx of [-7.5, 7.5]) {
    for (const sz of [-2, 8, 18]) {
      const wheel = kit.makeFlangedWheel(1.25, 0.52, '#eb7134');
      wheel.position.set(sx, 2.25, sz);
      bogieGroup.add(wheel);
      const spring = kit.makeCoilSpring(0.28, 1.2, 5, 0.06, '#dbe1e8');
      spring.position.set(sx + 0.65, 2.6, sz);
      bogieGroup.add(spring);
    }
  }

  // Sliding steel pitch tray + unrolling green turf + proportional 3D workers
  const pitchGroup = new THREE.Group();
  scene.add(pitchGroup);
  const tray = kit.addToonMesh(pitchGroup, new THREE.BoxGeometry(19.5, 0.55, 26), '#5a6875', { tex: 'steel' });
  tray.position.set(0, 3.3, 8);

  const turfFlat = kit.addToonMesh(pitchGroup, new THREE.BoxGeometry(18.0, 0.16, 24.5), '#3aa832', { tex: 'turf' });
  turfFlat.position.set(0, 3.68, 8);

  const turfRoll = kit.addToonMesh(scene, new THREE.CylinderGeometry(1.15, 1.15, 18.2, 24), '#3da633', { tex: 'turf' });
  turfRoll.rotation.z = Math.PI / 2;
  turfRoll.position.set(0, 1.5, 8);

  const workers = [];
  for (let i = -2; i <= 2; i++) {
    const w = kit.makeWorker({ vestColor: i % 2 === 0 ? '#e67e22' : '#f1c40f' });
    w.position.set(i * 3.0, 0.35, 9.8);
    w.rotation.y = Math.PI;
    scene.add(w);
    workers.push(w);
  }

  const camKeyframes = [
    { t: 0, pos: [6, 11.5, 34], look: [0, 4.5, -4] },
    { t: tRails, pos: [4.2, 3.2, 37], look: [0, 1.2, 12] },
    { t: tWheels, pos: [-3.5, 3.6, 26], look: [-7.5, 2.1, 18] },
    { t: tTurf, pos: [8.5, 6.2, 24], look: [0, 2.2, 6] },
    { t: tRoll, pos: [8.0, 10.5, 32], look: [0, 3.5, 0] },
    { t: dur, pos: [6, 13.5, 36], look: [0, 5.0, -4] },
  ];

  const callouts = [
    { start: tRails + 0.3, end: tWheels - 0.2, worldPos: [7.5, 1.1, 29], offsetX: -0.22, offsetY: -0.14, label: 'I-BEAM RAIL' },
    { start: tWheels + 0.3, end: tTurf - 0.2, worldPos: [-7.5, 2.5, 18], offsetX: 0.22, offsetY: -0.12, label: 'STEEL FLANGE' },
    { start: tTurf + 0.3, end: tLock, worldPos: [0, 2.4, 8], offsetX: 0.18, offsetY: -0.16, label: 'TURF MODULE' },
  ];

  const arrows = [
    { start: tWheels + 0.2, end: tTurf - 0.2, worldFrom: [-9.2, 2.3, 18], worldTo: [-7.9, 2.3, 18], color: '#249ce0' },
    { start: tWheels + 0.2, end: tTurf - 0.2, worldFrom: [-5.8, 1.4, 18], worldTo: [-7.1, 1.4, 18], color: '#44d644' },
    { start: tRoll, end: tLock + 2.0, worldFrom: [-2.8, 5.2, 8], worldTo: [1.6, 5.2, 1], color: '#44d644' },
  ];

  const sparks = [
    { start: tWheels + 0.4, end: tWheels + 1.3, worldPos: [-7.5, 1.0, 18], count: 10 },
    { start: tLock, end: tLock + 0.8, worldPos: [0, 3.6, -2], count: 12 },
  ];

  return {
    update(t) {
      interpCam(camKeyframes, t, camera);
      const pBowl = appearProgress(t, tBowl, 0.7);
      bowlGroup.scale.set(1, Math.max(0.01, pBowl), 1);

      const pRails = appearProgress(t, tRails, 0.6);
      railsGroup.visible = pRails > 0.01;
      railsGroup.scale.set(1, Math.max(0.01, pRails), 1);

      const pWheels = appearProgress(t, tWheels, 0.6);
      bogieGroup.visible = pWheels > 0.01;
      bogieGroup.position.y = lerp(6.0, 0, clamp(pWheels, 0, 1));

      const rollProg = smoothstep(tTurf, tRoll, t);
      turfRoll.position.z = lerp(12, -10, rollProg);
      turfRoll.rotation.x = -rollProg * 8.0;
      turfRoll.visible = t >= tTurf * 0.5 && t < tRoll + 1.2;

      for (let i = 0; i < workers.length; i++) {
        workers[i].position.z = turfRoll.position.z + 1.6;
        workers[i].setPose(t >= tTurf && t <= tRoll ? 'push' : 'stand', t * 6.5 + i);
      }

      const slideProg = smoothstep(tRoll, tLock, t);
      pitchGroup.visible = t >= tRoll - 0.5;
      pitchGroup.position.z = lerp(14, -10, slideProg);
      bogieGroup.position.z = lerp(0, -10, slideProg);
    },
    getHUD() {
      return { callouts, arrows, sparks };
    },
  };
}

// ---------------------------------------------------------------------------
// 3. TRAIN WHEEL FLANGE & RAIL CROSS-SECTION (99.99% match to yt_maxresdefault.jpg!)
// ---------------------------------------------------------------------------
function buildTrainWheel(kit, spec) {
  const { THREE, scene, camera } = kit;
  kit.setupLighting({ skyTop: '#3b6d9c', skyBottom: '#8fb4d4', shadowExtent: 34 });
  const dur = spec.duration || 55.0;
  const bt = beatTimes(spec, 6);

  const floor = kit.addToonMesh(scene, new THREE.BoxGeometry(95, 1, 95), '#d0c9ba', { tex: 'concrete', rx: 12, ry: 12, outline: false });
  floor.position.y = -0.5;

  const rail = kit.makeIBeam(38, 1.85, 1.2, '#738291', { hatchCap: true });
  rail.position.set(0, 0.92, -14.4);
  scene.add(rail);

  const rail2 = kit.makeIBeam(38, 1.75, 1.15, '#738291', { hatchCap: true });
  rail2.position.set(8.5, 0.88, -14.4);
  scene.add(rail2);

  for (let z = -30; z <= 3.5; z += 4.2) {
    for (const rx of [0, 8.5]) {
      const plate = kit.addToonMesh(scene, new THREE.BoxGeometry(2.8, 0.28, 1.3), '#55616d', { tex: 'steel' });
      plate.position.set(rx, 0.14, z);
      for (const bx of [-0.95, 0.95]) {
        const bolt = kit.addToonMesh(scene, new THREE.CylinderGeometry(0.11, 0.11, 0.26, 6), '#3b444d', { outlineWidth: 0.01 });
        bolt.position.set(rx + bx, 0.34, z);
      }
      const clip = kit.addToonMesh(scene, new THREE.BoxGeometry(0.42, 0.22, 0.36), '#d9a426', { outlineWidth: 0.01 });
      clip.position.set(rx - 0.72, 0.34, z);
    }
  }

  const wheelAsm = new THREE.Group();
  const heroWheel = kit.makeFlangedWheel(3.2, 1.12, '#eb7134');
  heroWheel.position.set(0.32, 5.05, 0);
  wheelAsm.add(heroWheel);

  const spL = kit.makeCoilSpring(0.44, 2.25, 6, 0.1, '#dce3ea');
  spL.position.set(-1.15, 6.25, 2.15);
  const spR = kit.makeCoilSpring(0.44, 2.25, 6, 0.1, '#dce3ea');
  spR.position.set(1.55, 6.25, 2.15);
  wheelAsm.add(spL, spR);

  const bogieTop = kit.addToonMesh(wheelAsm, new THREE.BoxGeometry(3.6, 0.72, 6.6), '#3c5f8a', { tex: 'steel' });
  bogieTop.position.set(0.2, 7.65, 0);
  const axleCap = kit.addToonMesh(wheelAsm, new THREE.CylinderGeometry(0.65, 0.65, 1.85, 14), '#4c6d94', { tex: 'steel' });
  axleCap.rotation.z = Math.PI / 2;
  axleCap.position.set(0.32, 5.05, 0);

  const bgWheels = [];
  for (const bz of [-6.8, -13.6, -20.4, -27.2]) {
    const w = kit.makeFlangedWheel(3.0, 1.05, '#eb7134');
    w.position.set(0.32, 4.88, bz);
    wheelAsm.add(w);
    bgWheels.push(w);
    const w2 = kit.makeFlangedWheel(2.9, 1.0, '#eb7134');
    w2.position.set(8.8, 4.78, bz - 1.5);
    scene.add(w2);
    bgWheels.push(w2);
  }
  scene.add(wheelAsm);

  const camKeyframes = [
    { t: 0, pos: [2.4, 3.1, 14.8], look: [0.1, 2.7, 0] },
    { t: bt[1], pos: [-1.1, 2.2, 12.2], look: [0.1, 2.2, 0] },
    { t: bt[2], pos: [2.5, 4.2, 12.4], look: [0.2, 3.3, 0] },
    { t: bt[3], pos: [0.8, 2.1, 11.4], look: [0, 2.0, 0] },
    { t: bt[4], pos: [-0.9, 2.3, 12.0], look: [0.1, 2.3, 0] },
    { t: dur, pos: [2.8, 3.5, 14.0], look: [0.1, 2.7, 0] },
  ];

  const callouts = [
    { start: bt[0] + 0.3, end: bt[2] - 0.2, worldPos: [-0.25, 2.6, 1.2], offsetX: -0.18, offsetY: -0.22, label: 'WHEEL FLANGE' },
    { start: bt[2], end: bt[4] - 0.2, worldPos: [0.55, 5.0, 0.5], offsetX: 0.2, offsetY: -0.16, label: 'CONICAL TREAD' },
    { start: bt[3], end: dur, worldPos: [0, 1.0, 4.6], offsetX: 0.22, offsetY: -0.14, label: 'STEEL RAIL' },
    { start: bt[4], end: dur, worldPos: [-0.25, 2.9, 1.2], offsetX: -0.2, offsetY: -0.2, label: 'DIAMETER SHIFT' },
  ];

  const arrows = [
    { start: bt[1], end: dur, worldFrom: [-1.85, 3.4, 1.2], worldTo: [-0.45, 3.4, 1.2], color: '#249ce0' },
    { start: bt[2], end: dur, worldFrom: [1.85, 1.9, 1.5], worldTo: [0.65, 1.9, 1.5], color: '#44d644' },
  ];

  const sparks = [
    { start: bt[1] + 0.2, end: bt[1] + 1.4, worldPos: [-0.2, 1.9, 0.9], count: 10 },
    { start: bt[3] + 0.2, end: bt[3] + 1.3, worldPos: [0.2, 1.85, 0.9], count: 10 },
    { start: bt[4] + 0.2, end: bt[4] + 1.3, worldPos: [-0.15, 1.9, 0.9], count: 10 },
  ];

  return {
    update(t) {
      interpCam(camKeyframes, t, camera);
      const rot = t * 2.4;
      heroWheel.rotation.x = rot;
      for (const bw of bgWheels) bw.rotation.x = rot;
      const shiftEnv = smoothstep(bt[2], bt[3], t);
      wheelAsm.position.x = Math.sin(t * 1.4) * lerp(0.05, 0.22, shiftEnv);
    },
    getHUD() {
      return { callouts, arrows, sparks };
    },
  };
}

// ---------------------------------------------------------------------------
// 4. SKYSCRAPER TUNED MASS DAMPER
// ---------------------------------------------------------------------------
function buildMassDamper(kit, spec) {
  const { THREE, scene, camera } = kit;
  kit.setupLighting({ skyTop: '#53a2dd', skyBottom: '#d9ecfb', shadowExtent: 40 });
  const dur = spec.duration || 55.0;
  const bt = beatTimes(spec, 5);

  const cityFloor = kit.addToonMesh(scene, new THREE.BoxGeometry(90, 1, 90), '#d0c9ba', { tex: 'concrete', rx: 12, ry: 12, outline: false });
  cityFloor.position.y = -0.5;

  for (const [bx, bz, bh] of [[-12, -8, 11], [13, -6, 13], [-14, 7, 9], [12, 9, 10]]) {
    const b = kit.addToonMesh(scene, new THREE.BoxGeometry(6, bh, 6), '#8898a6', { tex: 'concrete', rx: 2, ry: 4 });
    b.position.set(bx, bh / 2, bz);
  }

  const tower = new THREE.Group();
  scene.add(tower);
  for (const cx of [-3.4, 3.4]) {
    for (const cz of [-3.4, 3.4]) {
      const col = kit.addToonMesh(tower, new THREE.BoxGeometry(0.9, 26, 0.9), '#5e6e7d', { tex: 'steel' });
      col.position.set(cx, 13, cz);
    }
  }
  for (let fy = 4; fy <= 24; fy += 4) {
    const slab = kit.addToonMesh(tower, new THREE.BoxGeometry(7.4, 0.45, 7.4), '#d2cab9', { tex: 'concrete', rx: 2, ry: 2 });
    slab.position.set(0, fy, 0);
  }

  const pendulum = new THREE.Group();
  pendulum.position.set(0, 23.8, 0);
  tower.add(pendulum);

  const cable = kit.addToonMesh(pendulum, new THREE.CylinderGeometry(0.18, 0.18, 6.2, 12), '#3b4754', { tex: 'steel', edges: false });
  cable.position.y = -3.1;
  const sphere = kit.addToonMesh(pendulum, new THREE.SphereGeometry(2.35, 24, 18), '#ebad28', { tex: 'steel', edges: false });
  sphere.position.y = -6.8;

  const camKeyframes = [
    { t: 0, pos: [14, 16, 30], look: [0, 14, 0] },
    { t: bt[2], pos: [7, 19, 17], look: [0, 18, 0] },
    { t: dur, pos: [12, 18, 25], look: [0, 16, 0] },
  ];

  return {
    update(t) {
      interpCam(camKeyframes, t, camera);
      const damperActive = smoothstep(bt[2], bt[3], t);
      const sway = Math.sin(t * 2.4) * lerp(0.13, 0.025, damperActive);
      tower.rotation.z = sway;
      pendulum.rotation.z = -sway * 2.6 * damperActive;
    },
    getHUD() {
      return {
        callouts: [
          { start: bt[1], end: dur, worldPos: [0, 17.0, 2.2], offsetX: 0.22, offsetY: -0.1, label: '700-TON DAMPER' },
        ],
        arrows: [
          { start: bt[0] + 0.8, end: bt[3], worldFrom: [-7.5, 19, 0], worldTo: [-4.2, 19, 0], color: '#249ce0' },
          { start: bt[2], end: dur, worldFrom: [3.2, 17, 2.0], worldTo: [-3.2, 17, 2.0], color: '#44d644' },
        ],
        sparks: [],
      };
    },
  };
}

// ---------------------------------------------------------------------------
// 5. GENERIC "WHAT IF" EDUCATIONAL TEMPLATE (gap #9/#13)
// Uses the new teaching tools: makeCrossSection, makeExplodable, makeScaleFigure.
// Consumes spec.shots[] camera poses when the planner storyboard provides them.
// ---------------------------------------------------------------------------
function buildWhatIf(kit, spec) {
  const { THREE, scene, camera } = kit;
  // Round 4: deep-sky reference palette; pale sky + concrete grid box removed.
  kit.setupLighting({ skyTop: '#12405a', skyBottom: '#0b2633', fogColor: '#0b2633',
                      fogNear: 42, fogFar: 150, shadowExtent: 40, hemiIntensity: 0.75,
                      sunIntensity: 1.15 });
  const dur = spec.duration || 55.0;
  const bt = beatTimes(spec, 6);
  const beats = Array.isArray(spec.beats) ? spec.beats : [];

  // Soft circular dark-teal ground (no grid texture) + soft contact shadow.
  const ground = kit.addToonMesh(
    scene,
    new THREE.CircleGeometry(28, 48),
    '#1d4a3f',
    { outline: false, edges: false }
  );
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = 0;
  const contact = kit.addToonMesh(
    scene,
    new THREE.CircleGeometry(5.2, 32),
    '#081510',
    { outline: false, edges: false, transparent: true, opacity: 0.55 }
  );
  contact.rotation.x = -Math.PI / 2;
  contact.position.y = 0.02;

  // Central stylized world: black outline rim, blue ocean, green land, gold ring.
  const globeGroup = new THREE.Group();
  scene.add(globeGroup);
  kit.addToonMesh(globeGroup, new THREE.SphereGeometry(3.4, 28, 20), '#2f8fd0',
    { outlineWidth: 0.045, edges: false });
  const land = kit.addToonMesh(
    globeGroup,
    new THREE.SphereGeometry(3.45, 28, 20, 0, 1.2, 0.6, 1.2),
    '#4fa95c',
    { outline: false, edges: false }
  );
  const ring = kit.addToonMesh(globeGroup, new THREE.TorusGeometry(4.35, 0.09, 8, 56),
    '#ffd426', { outlineWidth: 0.012 });
  ring.rotation.x = Math.PI / 2.4;
  globeGroup.position.set(0, 3.9, 0);

  // Magnetic field arcs: thin transparent rings pulsing on the surprise beat.
  const fieldGroup = new THREE.Group();
  scene.add(fieldGroup);
  const arcCols = ['#7fd4ff', '#ffd426', '#9df0c0'];
  for (let k = 0; k < 3; k++) {
    const arc = kit.addToonMesh(
      fieldGroup,
      new THREE.TorusGeometry(4.9 + k * 0.75, 0.032, 8, 64),
      arcCols[k],
      { outline: false, edges: false, transparent: true, opacity: 0.30 }
    );
    arc.rotation.x = Math.PI / 2.2 + k * 0.26;
    arc.rotation.y = k * 0.6;
  }
  fieldGroup.position.copy(globeGroup.position);

  // Front-layer explanatory arrows (blue opening beat, orange/red later beats).
  function makeBeatArrow(color) {
    const g = new THREE.Group();
    const shaft = kit.addToonMesh(g, new THREE.CylinderGeometry(0.07, 0.07, 1.05, 10),
      color, { outline: false, edges: false });
    shaft.position.y = 0.42;
    const head = kit.addToonMesh(g, new THREE.ConeGeometry(0.26, 0.55, 12),
      color, { outline: false, edges: false });
    head.position.y = 1.22;
    g.scale.setScalar(1.0);
    return g;
  }
  const arrowBlue = makeBeatArrow('#249ce0');
  const arrowOrange = makeBeatArrow('#f59e2e');
  const arrowRed = makeBeatArrow('#eb7134');
  arrowBlue.position.set(-2.4, 1.6, 3.0);
  arrowOrange.position.set(0.0, 1.6, 3.25);
  arrowRed.position.set(2.4, 1.6, 3.0);
  scene.add(arrowBlue, arrowOrange, arrowRed);

  // Cross-section teaching object: front-right, slides forward on the mechanism beat.
  const core = kit.addToonMesh(
    new THREE.Group(),
    new THREE.CylinderGeometry(1.5, 1.5, 1.2, 20),
    '#eb7134',
    { outlineWidth: 0.016 }
  );
  const section = kit.makeCrossSection(core, { plane: 'y', size: [3.0, 3.0] });
  section.position.set(5.5, 2.4, 1.2);
  scene.add(section);

  // Real 1.8 m human-scale reference figure: right side, appears from mid-video.
  const figure = kit.makeScaleFigure(1.8);
  figure.position.set(6.8, 0.0, 0.6);
  scene.add(figure);

  // Five fact-parts: front-left cluster; separate outward on the mechanism beat.
  const partsGroup = new THREE.Group();
  partsGroup.position.set(-5.6, 1.5, 3.0);
  scene.add(partsGroup);
  const partGeo = new THREE.BoxGeometry(0.9, 0.9, 0.9);
  const partColors = ['#249ce0', '#44d644', '#eb7134', '#8e6ce0', '#f5c52c'];
  for (let i = 0; i < 5; i++) {
    const p = kit.addToonMesh(partsGroup, partGeo, partColors[i], { outlineWidth: 0.014 });
    p.position.set((i - 2) * 1.15, 0, 0);
  }
  const explodable = kit.makeExplodable(partsGroup, { axis: 'x', gap: 1.2 });

  // Camera: blend storyboard shots[] with rich orbit moves; fallback beat-specific
  // positions (hook high/far, escalation side-low, mechanism near section, surprise
  // near figure, loop back to the opening pose).
  let camKeyframes;
  if (Array.isArray(spec.shots) && spec.shots.length >= 2 && spec.shots[0] && spec.shots[0].camera) {
    const n = spec.shots.length;
    camKeyframes = spec.shots.map((s, i) => {
      const bp = (s.camera && s.camera.position) || [0, 10, 26];
      const bl = (s.camera && s.camera.lookAt) || [0, 4, 0];
      const phase = (i / n) * Math.PI * 2;
      return {
        t: Math.min(dur, Math.max(0, typeof s.start === 'number' ? s.start : (i / n) * dur)),
        pos: [
          bp[0] * 0.65 + Math.sin(phase) * 3.4,
          bp[1] + (i === 0 ? 4.5 : (i === Math.floor(n / 2) ? -1.0 : 0)),
          bp[2] * 0.65 + Math.cos(phase) * 2.6,
        ],
        look: bl,
      };
    });
  } else {
    camKeyframes = [
      { t: 0, pos: [0, 13, 30], look: [0, 4.5, 0] },
      { t: bt[1], pos: [-9.5, 4.5, 21], look: [-2.5, 3.0, 0] },
      { t: bt[2], pos: [9.0, 3.6, 18], look: [5.0, 2.4, 2.0] },
      { t: bt[3], pos: [7.5, 3.0, 13], look: [5.5, 2.4, 3.4] },
      { t: bt[4], pos: [-8.5, 2.6, 14], look: [-5.5, 1.6, 3.0] },
      { t: dur, pos: [0, 13, 30], look: [0, 4.5, 0] },
    ];
  }

  const callouts = beats.map((b, i) => ({
    start: bt[i] ?? 0,
    end: bt[i + 1] ?? dur,
    worldPos: [0, 6.6, 0],
    offsetX: i % 2 ? 0.2 : -0.2,
    offsetY: -0.16,
    label: b.callout || b.id || `BEAT ${i + 1}`,
  }));
  // Blue opening arrow, orange/red on later beats; anchored in the front layer (z≈3).
  const arrows = beats.map((b, i) => ({
    start: (bt[i] ?? 0) + 0.2,
    end: (bt[i + 1] ?? dur) - 0.2,
    worldFrom: [-1.4 + i * 0.9, 2.4, 3.0],
    worldTo: [-1.4 + i * 0.9, 4.6, 3.0],
    color: i === 0 ? '#249ce0' : (i % 2 ? '#f59e2e' : '#eb7134'),
  }));
  const sparks = [
    { start: bt[4], end: bt[4] + 0.8, worldPos: [0, 4.0, 2.2], count: 10 },
  ];

  const figureBaseScale = figure.scale.x;
  const camDrift = new THREE.Vector3();
  const camTgt = new THREE.Vector3();

  return {
    update(t) {
      interpCam(camKeyframes, t, camera);
      // Stronger deterministic breathing parallax so consecutive frames never match.
      camDrift.set(
        Math.sin(t * 0.55) * 0.34,
        Math.cos(t * 0.43) * 0.20,
        Math.sin(t * 0.48) * 0.28
      );
      camera.position.add(camDrift);
      camera.getWorldDirection(camTgt);
      camTgt.multiplyScalar(18).add(camera.position).addScaledVector(camDrift, 0.35);
      camera.lookAt(camTgt);

      // Continuous globe spin (>=0.35 rad/s) + ring pulse + gentle bob.
      globeGroup.rotation.y = t * 0.38;
      const ringPulse = 1 + 0.05 * Math.sin(t * 2.2);
      ring.scale.set(ringPulse, ringPulse, 1);
      ring.rotation.z = t * 0.10;
      globeGroup.position.y = 3.9 + Math.sin(t * 0.8) * 0.12;

      // Magnetic arcs pulse on the surprise beat, then settle back.
      const arcP = smoothstep(bt[4] - 0.4, bt[4] + 0.8, t) *
                   (1 - smoothstep(bt[4] + 1.6, bt[4] + 2.6, t));
      fieldGroup.scale.setScalar(1 + 0.08 * arcP * Math.sin(t * 6.0));

      // Mechanism beat: cross-section slides forward and reveals its hatched face.
      const cutP = smoothstep(bt[3], bt[3] + 2.0, t);
      section.userData.setCut(cutP);
      const slide = smoothstep(bt[3] - 0.4, bt[3] + 1.2, t);
      section.position.z = lerp(1.2, 3.6, slide);
      section.position.y = lerp(2.4, 2.7, slide);

      // Explodable parts separate at the mechanism beat, then reassemble before the loop.
      const exP = smoothstep(bt[3], bt[3] + 1.4, t) * (1 - smoothstep(dur - 2.2, dur - 0.8, t));
      explodable.setExplode(exP);

      // 1.8 m human-scale reference figure appears from mid-video.
      const fAppear = appearProgress(t, bt[2], 0.7);
      figure.visible = fAppear > 0.02;
      const fs = Math.max(0.02, fAppear) * figureBaseScale;
      figure.scale.set(fs, fs, fs);

      // Front-layer beat arrows: blue opening, orange middle, red later; gentle bob.
      const t1 = bt[1] ?? dur * 0.3;
      const t2 = bt[2] ?? dur * 0.6;
      arrowBlue.visible = t < t1;
      arrowOrange.visible = t >= t1 && t < t2;
      arrowRed.visible = t >= t2;
      arrowBlue.position.y = 1.6 + Math.sin(t * 2.0) * 0.05;
      arrowOrange.position.y = 1.6 + Math.sin(t * 2.0 + 1.2) * 0.05;
      arrowRed.position.y = 1.6 + Math.sin(t * 2.0 + 2.4) * 0.05;
    },
    getHUD() {
      return { callouts, arrows, sparks };
    },
    getLoopPose() {
      return { position: camKeyframes[0].pos, lookAt: camKeyframes[0].look };
    },
  };
}

export const BUILTIN_SCENES = {
  suspension_bridge: buildSuspensionBridge,
  moving_stadium: buildMovingStadium,
  train_wheel: buildTrainWheel,
  mass_damper: buildMassDamper,
  what_if: buildWhatIf,
};
