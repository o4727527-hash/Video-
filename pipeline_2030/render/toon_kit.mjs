// Cel-shaded Semi-Realistic 3D Engineering Toolkit (Three.js 0.169.0)
// Replicates crisp ink outlines, weathered procedural textures, hatched cross-sections,
// outlined force arrows, yellow leader-line callouts, sparks, and word-synced subtitles.

export function clamp(v, lo, hi) {
  return Math.max(lo, Math.min(hi, v));
}

export function lerp(a, b, t) {
  return a + (b - a) * t;
}

export function smoothstep(edge0, edge1, x) {
  if (edge1 === undefined && x === undefined) {
    const t = clamp(Number(edge0) || 0, 0, 1);
    return t * t * (3 - 2 * t);
  }
  const t = clamp((Number(x) - Number(edge0)) / Math.max(1e-6, Number(edge1) - Number(edge0)), 0, 1);
  return t * t * (3 - 2 * t);
}

export function easeOutBack(x) {
  const t = clamp(x, 0, 1);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

export function appearProgress(t, start, dur = 0.55) {
  if (t < start) return 0;
  if (t >= start + dur) return 1;
  return easeOutBack((t - start) / Math.max(0.05, dur));
}

// ---- Shorts safe area + HUD overflow accounting (gap #11, #15) ----
// Defaults mirror plan_2030.SAFE_AREA; callers may override via spec.safeArea.
const DEFAULT_SAFE_AREA = { leftPct: 6, rightPct: 6, topPct: 12, bottomPct: 22 };
const hudBoundsStats = { overflow_count: 0, items: [] };
let hudSafeBounds = null;

export function resetHudBounds() {
  hudBoundsStats.overflow_count = 0;
  hudBoundsStats.items = [];
}

export function getHudBounds() {
  return {
    overflow_count: hudBoundsStats.overflow_count,
    overflowCount: hudBoundsStats.overflow_count,
    items: hudBoundsStats.items.slice(0, 40),
    safe_area: DEFAULT_SAFE_AREA,
  };
}

export function safeRect(spec, W, H) {
  const sa = (spec && spec.safeArea) || DEFAULT_SAFE_AREA;
  return {
    l: (W * (sa.leftPct ?? 6)) / 100,
    r: W - (W * (sa.rightPct ?? 6)) / 100,
    t: (H * (sa.topPct ?? 12)) / 100,
    b: H - (H * (sa.bottomPct ?? 22)) / 100,
  };
}

function noteOverflow(kind, x, y, bounds) {
  const b = bounds || hudSafeBounds;
  if (!b) return;
  if (x < b.l - 1 || x > b.r + 1 || y < b.t - 1 || y > b.b + 1) {
    hudBoundsStats.overflow_count += 1;
    hudBoundsStats.items.push({ kind, x: Math.round(x), y: Math.round(y) });
  }
}

// Standalone zoom helper for scenes: returns the smoothstep zoom scale for [t0,t1].
export function zoomCamera(t0, t1, t, scale = 1.0) {
  const u = smoothstep(t0, t1, t);
  return lerp(1.0, scale, u);
}

function seededRand(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

export function createToonKit(THREE, scene, camera, renderer) {
  const texCache = new Map();

  // 4-step crisp cel gradient texture
  const gradData = new Uint8Array([92, 160, 218, 255]);
  const gradientMap = new THREE.DataTexture(gradData, 4, 1, THREE.RedFormat);
  gradientMap.minFilter = THREE.NearestFilter;
  gradientMap.magFilter = THREE.NearestFilter;
  gradientMap.needsUpdate = true;

  // Inverted-hull silhouette ink shader (screen-consistent crisp black line)
  const outlineMatCache = new Map();
  function getOutlineMaterial(thickness = 0.018, inkHex = 0x14110f) {
    const key = `${thickness}_${inkHex}`;
    if (outlineMatCache.has(key)) return outlineMatCache.get(key);
    const mat = new THREE.ShaderMaterial({
      side: THREE.BackSide,
      uniforms: {
        uThickness: { value: thickness },
        uColor: { value: new THREE.Color(inkHex) },
      },
      vertexShader: `
        uniform float uThickness;
        void main() {
          vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
          vec3 mvNorm = normalize(normalMatrix * normal);
          float dist = max(1.0, -mvPos.z);
          mvPos.xyz += mvNorm * uThickness * clamp(dist * 0.065, 0.35, 3.2);
          gl_Position = projectionMatrix * mvPos;
        }
      `,
      fragmentShader: `
        uniform vec3 uColor;
        void main() {
          gl_FragColor = vec4(uColor, 1.0);
        }
      `,
    });
    outlineMatCache.set(key, mat);
    return mat;
  }

  function makeCanvasTexture(key, size, drawFn, repeatX = 1, repeatY = 1) {
    const fullKey = `${key}_${repeatX}_${repeatY}`;
    if (texCache.has(fullKey)) return texCache.get(fullKey);
    const c = document.createElement('canvas');
    c.width = size;
    c.height = size;
    const ctx = c.getContext('2d');
    drawFn(ctx, size, size);
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeatX, repeatY);
    tex.anisotropy = 4;
    texCache.set(fullKey, tex);
    return tex;
  }

  function makeConcreteTex(rx = 4, ry = 4) {
    return makeCanvasTexture('concrete', 512, (ctx, w, h) => {
      const rnd = seededRand(101);
      ctx.fillStyle = '#cdc6b7';
      ctx.fillRect(0, 0, w, h);
      // Subtle weathered patches
      for (let i = 0; i < 65; i++) {
        ctx.fillStyle = rnd() > 0.5 ? 'rgba(130,122,108,0.08)' : 'rgba(245,240,228,0.08)';
        ctx.beginPath();
        ctx.arc(rnd() * w, rnd() * h, 18 + rnd() * 55, 0, Math.PI * 2);
        ctx.fill();
      }
      // Fine grit speckles
      for (let i = 0; i < 900; i++) {
        ctx.fillStyle = rnd() > 0.4 ? 'rgba(85,78,68,0.22)' : 'rgba(240,235,220,0.25)';
        ctx.fillRect(rnd() * w, rnd() * h, 2, 2);
      }
      // Crisp expansion joint grid
      ctx.strokeStyle = 'rgba(72,66,56,0.58)';
      ctx.lineWidth = 3;
      const step = w / 2;
      for (let g = 0; g <= w; g += step) {
        ctx.beginPath(); ctx.moveTo(g, 0); ctx.lineTo(g, h); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(0, g); ctx.lineTo(w, g); ctx.stroke();
      }
    }, rx, ry);
  }

  function makeSteelTex(hex = '#d9632b', rx = 1, ry = 1) {
    return makeCanvasTexture(`steel_${hex}`, 256, (ctx, w, h) => {
      const rnd = seededRand(hex.split('').reduce((a, c) => a + c.charCodeAt(0), 7));
      ctx.fillStyle = hex;
      ctx.fillRect(0, 0, w, h);
      for (let i = 0; i < 45; i++) {
        ctx.fillStyle = rnd() > 0.5 ? 'rgba(255,255,255,0.09)' : 'rgba(25,20,16,0.12)';
        const x = rnd() * w;
        const y = rnd() * h;
        ctx.fillRect(x, y, 8 + rnd() * 34, 2 + rnd() * 5);
      }
      // Subtle scuff specks
      for (let i = 0; i < 200; i++) {
        ctx.fillStyle = 'rgba(30,22,18,0.14)';
        ctx.fillRect(rnd() * w, rnd() * h, 2, 2);
      }
    }, rx, ry);
  }

  function makeDirtTex(rx = 6, ry = 6) {
    return makeCanvasTexture('dirt', 512, (ctx, w, h) => {
      const rnd = seededRand(303);
      ctx.fillStyle = '#7b4c26';
      ctx.fillRect(0, 0, w, h);
      for (let i = 0; i < 120; i++) {
        ctx.fillStyle = rnd() > 0.5 ? 'rgba(55,32,14,0.2)' : 'rgba(155,104,58,0.18)';
        ctx.beginPath();
        ctx.arc(rnd() * w, rnd() * h, 8 + rnd() * 28, 0, Math.PI * 2);
        ctx.fill();
      }
      for (let i = 0; i < 1600; i++) {
        ctx.fillStyle = rnd() > 0.45 ? 'rgba(35,20,9,0.45)' : 'rgba(165,120,72,0.35)';
        ctx.fillRect(rnd() * w, rnd() * h, 2 + rnd() * 2, 2 + rnd() * 2);
      }
    }, rx, ry);
  }

  function makeTurfTex(rx = 1, ry = 1) {
    return makeCanvasTexture('turf', 512, (ctx, w, h) => {
      const rnd = seededRand(404);
      const stripes = 10;
      const sh = h / stripes;
      for (let i = 0; i < stripes; i++) {
        ctx.fillStyle = i % 2 === 0 ? '#3aa832' : '#319529';
        ctx.fillRect(0, i * sh, w, sh + 1);
      }
      for (let i = 0; i < 1200; i++) {
        ctx.fillStyle = rnd() > 0.5 ? 'rgba(255,255,255,0.06)' : 'rgba(15,55,12,0.1)';
        ctx.fillRect(rnd() * w, rnd() * h, 2, 3);
      }
      // Crisp white football pitch lines
      ctx.strokeStyle = 'rgba(248,250,245,0.92)';
      ctx.lineWidth = 5;
      ctx.strokeRect(18, 18, w - 36, h - 36);
      ctx.beginPath();
      ctx.moveTo(18, h / 2);
      ctx.lineTo(w - 18, h / 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(w / 2, h / 2, 54, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeRect(w / 2 - 90, 18, 180, 62);
      ctx.strokeRect(w / 2 - 90, h - 80, 180, 62);
    }, rx, ry);
  }

  function makeAsphaltTex(rx = 6, ry = 1) {
    return makeCanvasTexture('asphalt', 512, (ctx, w, h) => {
      const rnd = seededRand(505);
      ctx.fillStyle = '#3d4248';
      ctx.fillRect(0, 0, w, h);
      for (let i = 0; i < 1400; i++) {
        ctx.fillStyle = rnd() > 0.5 ? 'rgba(255,255,255,0.07)' : 'rgba(10,12,15,0.16)';
        ctx.fillRect(rnd() * w, rnd() * h, 2, 2);
      }
      // Yellow center dashed lane line + white shoulder edges
      ctx.fillStyle = '#f2f0e6';
      ctx.fillRect(0, 18, w, 12);
      ctx.fillRect(0, h - 30, w, 12);
      ctx.fillStyle = '#f5c52c';
      for (let x = 24; x < w; x += 128) {
        ctx.fillRect(x, h / 2 - 6, 72, 12);
      }
    }, rx, ry);
  }

  function makeRockTex(rx = 3, ry = 3) {
    return makeCanvasTexture('rock', 512, (ctx, w, h) => {
      const rnd = seededRand(606);
      ctx.fillStyle = '#9c734f';
      ctx.fillRect(0, 0, w, h);
      // Geological strata bands
      for (let y = 0; y < h; y += 36) {
        ctx.fillStyle = rnd() > 0.5 ? 'rgba(125,86,54,0.28)' : 'rgba(195,152,108,0.2)';
        ctx.fillRect(0, y, w, 14 + rnd() * 22);
      }
      for (let i = 0; i < 900; i++) {
        ctx.fillStyle = 'rgba(42,28,16,0.18)';
        ctx.fillRect(rnd() * w, rnd() * h, 3, 2);
      }
    }, rx, ry);
  }

  function makeHatchTex(rx = 4, ry = 4) {
    return makeCanvasTexture('hatch', 256, (ctx, w, h) => {
      ctx.fillStyle = '#ffc81c';
      ctx.fillRect(0, 0, w, h);
      ctx.strokeStyle = '#ff6a00';
      ctx.lineWidth = 10;
      for (let i = -w; i < w * 2; i += 24) {
        ctx.beginPath();
        ctx.moveTo(i, 0);
        ctx.lineTo(i + h, h);
        ctx.stroke();
      }
    }, rx, ry);
  }

  function makeCelMat(color = '#cccccc', opts = {}) {
    let map = opts.map || null;
    if (!map && opts.tex === 'concrete') map = makeConcreteTex(opts.rx || 4, opts.ry || 4);
    else if (!map && opts.tex === 'steel') map = makeSteelTex(typeof color === 'string' ? color : '#d9632b', opts.rx || 1, opts.ry || 1);
    else if (!map && opts.tex === 'dirt') map = makeDirtTex(opts.rx || 6, opts.ry || 6);
    else if (!map && opts.tex === 'turf') map = makeTurfTex(opts.rx || 1, opts.ry || 1);
    else if (!map && opts.tex === 'asphalt') map = makeAsphaltTex(opts.rx || 6, opts.ry || 1);
    else if (!map && opts.tex === 'rock') map = makeRockTex(opts.rx || 3, opts.ry || 3);
    else if (!map && opts.tex === 'hatch') map = makeHatchTex(opts.rx || 3, opts.ry || 3);

    const mat = new THREE.MeshToonMaterial({
      color: map && opts.tex && opts.tex !== 'steel' ? 0xffffff : color,
      map,
      gradientMap,
      side: opts.doubleSide ? THREE.DoubleSide : THREE.FrontSide,
      transparent: !!opts.transparent,
      opacity: opts.opacity !== undefined ? opts.opacity : 1.0,
    });
    if (opts.emissive) {
      mat.emissive = new THREE.Color(opts.emissive);
      mat.emissiveIntensity = opts.emissiveIntensity || 0.45;
    }
    return mat;
  }

  function addToonMesh(parent, geo, colorOrMat, opts = {}) {
    const mat = colorOrMat && colorOrMat.isMaterial ? colorOrMat : makeCelMat(colorOrMat, opts);
    const mesh = new THREE.Mesh(geo, mat);
    mesh.castShadow = opts.castShadow !== false;
    mesh.receiveShadow = opts.receiveShadow !== false;

    if (opts.outline !== false) {
      const thickness = opts.outlineWidth !== undefined ? opts.outlineWidth : 0.022;
      const outMesh = new THREE.Mesh(geo, getOutlineMaterial(thickness, opts.inkHex || 0x14110f));
      outMesh.castShadow = false;
      outMesh.receiveShadow = false;
      mesh.add(outMesh);
    }

    if (opts.edges !== false) {
      const edgeGeo = new THREE.EdgesGeometry(geo, opts.edgeAngle || 24);
      const edgeLine = new THREE.LineSegments(
        edgeGeo,
        new THREE.LineBasicMaterial({ color: opts.inkHex || 0x14110f })
      );
      mesh.add(edgeLine);
    }

    if (parent) parent.add(mesh);
    return mesh;
  }

  function setupLighting(opts = {}) {
    // Rich sunlit sky dome + clean horizon fog
    const skyTop = opts.skyTop || '#66b5e8';
    const skyBottom = opts.skyBottom || '#dceeff';
    const skyTex = makeCanvasTexture(`sky_${skyTop}_${skyBottom}`, 256, (ctx, w, h) => {
      const g = ctx.createLinearGradient(0, 0, 0, h);
      g.addColorStop(0, skyTop);
      g.addColorStop(0.68, skyBottom);
      g.addColorStop(1, '#f4efe2');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }, 1, 1);
    scene.background = skyTex;
    if (opts.fog !== false) {
      scene.fog = new THREE.Fog(opts.fogColor || '#d7e7f2', opts.fogNear || 55, opts.fogFar || 185);
    }

    const hemi = new THREE.HemisphereLight(0xdff1ff, 0x7a654f, opts.hemiIntensity || 0.92);
    scene.add(hemi);

    const sun = new THREE.DirectionalLight(0xfff5de, opts.sunIntensity || 1.48);
    sun.position.set(opts.sunX || 28, opts.sunY || 44, opts.sunZ || 24);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    const d = opts.shadowExtent || 36;
    sun.shadow.camera.left = -d;
    sun.shadow.camera.right = d;
    sun.shadow.camera.top = d;
    sun.shadow.camera.bottom = -d;
    sun.shadow.camera.near = 2;
    sun.shadow.camera.far = 140;
    sun.shadow.bias = -0.00055;
    sun.shadow.normalBias = 0.025;
    scene.add(sun);

    const rim = new THREE.DirectionalLight(0xaad4ff, 0.42);
    rim.position.set(-25, 18, -22);
    scene.add(rim);

    return { hemi, sun, rim };
  }

  // ---- Engineering Mechanical & Structural Primitives ----

  function makeIBeam(length, height = 1.0, width = 0.65, color = '#606d78', opts = {}) {
    const hw = width / 2;
    const hh = height / 2;
    const tf = height * 0.17;
    const tw = width * 0.16;
    const s = new THREE.Shape();
    s.moveTo(-hw, -hh);
    s.lineTo(hw, -hh);
    s.lineTo(hw, -hh + tf);
    s.lineTo(tw, -hh + tf);
    s.lineTo(tw, hh - tf);
    s.lineTo(hw, hh - tf);
    s.lineTo(hw, hh);
    s.lineTo(-hw, hh);
    s.lineTo(-hw, hh - tf);
    s.lineTo(-tw, hh - tf);
    s.lineTo(-tw, -hh + tf);
    s.lineTo(-hw, -hh + tf);
    s.closePath();

    const geo = new THREE.ExtrudeGeometry(s, {
      depth: length,
      bevelEnabled: true,
      bevelThickness: 0.015,
      bevelSize: 0.012,
      bevelSegments: 1,
    });
    geo.translate(0, 0, -length / 2);

    const g = new THREE.Group();
    const beamMesh = addToonMesh(g, geo, color, { tex: opts.tex || 'steel', outlineWidth: 0.016 });

    if (opts.hatchCap) {
      const capGeo = new THREE.ShapeGeometry(s);
      const capMat = makeCelMat('#ffd426', { tex: 'hatch', emissive: '#ff9900', emissiveIntensity: 0.35, doubleSide: true });
      const cap = addToonMesh(g, capGeo, capMat, { outline: false, edges: true });
      cap.position.z = length / 2 + 0.02;
    }
    return g;
  }

  function makeCoilSpring(radius = 0.32, height = 1.4, turns = 6, wireR = 0.075, color = '#d6dce2') {
    const pts = [];
    const steps = turns * 14;
    for (let i = 0; i <= steps; i++) {
      const u = i / steps;
      const a = u * turns * Math.PI * 2;
      pts.push(new THREE.Vector3(Math.cos(a) * radius, (u - 0.5) * height, Math.sin(a) * radius));
    }
    const curve = new THREE.CatmullRomCurve3(pts);
    const geo = new THREE.TubeGeometry(curve, steps, wireR, 8, false);
    return addToonMesh(null, geo, color, { tex: 'steel', outlineWidth: 0.014, edges: false });
  }

  function makeFlangedWheel(radius = 1.7, width = 0.65, rimColor = '#df612a') {
    const g = new THREE.Group();
    // Main silver steel tread cylinder
    const treadGeo = new THREE.CylinderGeometry(radius, radius * 0.96, width, 32);
    treadGeo.rotateZ(Math.PI / 2);
    addToonMesh(g, treadGeo, '#aeb7bf', { tex: 'steel', outlineWidth: 0.02 });

    // Outer painted safety-orange flange disc
    const flangeGeo = new THREE.CylinderGeometry(radius * 1.18, radius * 1.18, width * 0.24, 32);
    flangeGeo.rotateZ(Math.PI / 2);
    const flange = addToonMesh(g, flangeGeo, rimColor, { tex: 'steel', outlineWidth: 0.02 });
    flange.position.x = -width * 0.48;

    // Hub axle + bolts
    const hubGeo = new THREE.CylinderGeometry(radius * 0.36, radius * 0.36, width * 1.25, 18);
    hubGeo.rotateZ(Math.PI / 2);
    addToonMesh(g, hubGeo, '#5d6770', { tex: 'steel', outlineWidth: 0.016 });

    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * Math.PI * 2;
      const boltGeo = new THREE.CylinderGeometry(0.08, 0.08, width * 1.32, 6);
      boltGeo.rotateZ(Math.PI / 2);
      const bolt = addToonMesh(g, boltGeo, '#7c5338', { outlineWidth: 0.01 });
      bolt.position.set(0, Math.cos(a) * radius * 0.52, Math.sin(a) * radius * 0.52);
    }
    return g;
  }

  function makeSteelTruss(length, height = 1.8, width = 2.6, bays = 8, color = '#4c5b69') {
    const g = new THREE.Group();
    const step = length / bays;
    const x0 = -length / 2;

    // Top and bottom longitudinal chords
    for (const sx of [-width / 2, width / 2]) {
      for (const sy of [0, -height]) {
        const chord = addToonMesh(g, new THREE.BoxGeometry(length, 0.18, 0.18), color, { tex: 'steel', outlineWidth: 0.012 });
        chord.position.set(0, sy, sx);
      }
      // Vertical posts & Warren diagonals
      for (let i = 0; i <= bays; i++) {
        const px = x0 + i * step;
        const post = addToonMesh(g, new THREE.BoxGeometry(0.14, height, 0.14), color, { tex: 'steel', outlineWidth: 0.01 });
        post.position.set(px, -height / 2, sx);
        if (i < bays) {
          const dx = step;
          const dy = height;
          const diagLen = Math.hypot(dx, dy);
          const diag = addToonMesh(g, new THREE.BoxGeometry(diagLen, 0.12, 0.12), color, { tex: 'steel', outlineWidth: 0.01 });
          diag.position.set(px + step / 2, -height / 2, sx);
          diag.rotation.z = (i % 2 === 0 ? 1 : -1) * Math.atan2(dy, dx);
        }
      }
    }
    // Cross-bracing ties
    for (let i = 0; i <= bays; i++) {
      const px = x0 + i * step;
      const tie = addToonMesh(g, new THREE.BoxGeometry(0.14, 0.14, width), color, { tex: 'steel', outlineWidth: 0.01 });
      tie.position.set(px, -height, 0);
    }
    return g;
  }

  function makeCableCatenary(p1, p2, sag = 3.5, radius = 0.14, segments = 32, color = '#3c454f') {
    const pts = [];
    for (let i = 0; i <= segments; i++) {
      const u = i / segments;
      const x = lerp(p1[0], p2[0], u);
      const z = lerp(p1[2], p2[2], u);
      const yBase = lerp(p1[1], p2[1], u);
      const y = yBase - Math.sin(u * Math.PI) * sag;
      pts.push(new THREE.Vector3(x, y, z));
    }
    const curve = new THREE.CatmullRomCurve3(pts);
    const geo = new THREE.TubeGeometry(curve, segments, radius, 10, false);
    const mesh = addToonMesh(null, geo, color, { tex: 'steel', outlineWidth: 0.016, edges: false });
    return { mesh, curve };
  }

  // Proportional 3D engineering worker (NO stick figures, NO giant round chibi head)
  function makeWorker(opts = {}) {
    const g = new THREE.Group();
    const vestColor = opts.vestColor || '#f28b20';
    const shirtColor = opts.shirtColor || '#2f5d8a';
    const pantColor = opts.pantColor || '#2b3642';
    const hatColor = opts.hatColor || '#f5d22e';
    const skinColor = opts.skinColor || '#e8b994';

    // Boots & legs
    const legGeo = new THREE.CylinderGeometry(0.11, 0.1, 0.72, 10);
    const bootGeo = new THREE.BoxGeometry(0.24, 0.16, 0.34);
    const leftLeg = new THREE.Group();
    leftLeg.position.set(-0.15, 0.72, 0);
    const lShin = addToonMesh(leftLeg, legGeo, pantColor, { outlineWidth: 0.012 });
    lShin.position.y = -0.34;
    const lBoot = addToonMesh(leftLeg, bootGeo, '#231b15', { outlineWidth: 0.012 });
    lBoot.position.set(0, -0.66, 0.05);

    const rightLeg = new THREE.Group();
    rightLeg.position.set(0.15, 0.72, 0);
    const rShin = addToonMesh(rightLeg, legGeo, pantColor, { outlineWidth: 0.012 });
    rShin.position.y = -0.34;
    const rBoot = addToonMesh(rightLeg, bootGeo, '#231b15', { outlineWidth: 0.012 });
    rBoot.position.set(0, -0.66, 0.05);
    g.add(leftLeg, rightLeg);

    // Torso with safety vest
    const torso = new THREE.Group();
    torso.position.set(0, 1.1, 0);
    addToonMesh(torso, new THREE.CylinderGeometry(0.26, 0.22, 0.72, 12), shirtColor, { outlineWidth: 0.014 });
    const vest = addToonMesh(torso, new THREE.CylinderGeometry(0.275, 0.235, 0.54, 12), vestColor, { outlineWidth: 0.014 });
    vest.position.y = 0.03;

    // Proportional Head + Hard Hat
    const head = new THREE.Group();
    head.position.set(0, 0.56, 0);
    addToonMesh(head, new THREE.SphereGeometry(0.19, 14, 12), skinColor, { outlineWidth: 0.012, edges: false });
    const helmet = addToonMesh(head, new THREE.SphereGeometry(0.215, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.55), hatColor, { outlineWidth: 0.014 });
    helmet.position.y = 0.03;
    const brim = addToonMesh(head, new THREE.CylinderGeometry(0.25, 0.25, 0.035, 14), hatColor, { outlineWidth: 0.01 });
    brim.position.set(0, 0.03, 0.04);
    torso.add(head);

    // Arms
    const armGeo = new THREE.CylinderGeometry(0.085, 0.075, 0.62, 10);
    const leftArm = new THREE.Group();
    leftArm.position.set(-0.33, 0.28, 0);
    const lArmM = addToonMesh(leftArm, armGeo, shirtColor, { outlineWidth: 0.012 });
    lArmM.position.y = -0.26;
    const rightArm = new THREE.Group();
    rightArm.position.set(0.33, 0.28, 0);
    const rArmM = addToonMesh(rightArm, armGeo, shirtColor, { outlineWidth: 0.012 });
    rArmM.position.y = -0.26;
    torso.add(leftArm, rightArm);

    g.add(torso);
    g.userData = { leftLeg, rightLeg, leftArm, rightArm, torso };

    g.setPose = (mode, phase = 0) => {
      if (mode === 'push') {
        torso.rotation.x = 0.36;
        leftArm.rotation.x = -1.25 + Math.sin(phase) * 0.08;
        rightArm.rotation.x = -1.25 - Math.sin(phase) * 0.08;
        leftLeg.rotation.x = Math.sin(phase) * 0.45;
        rightLeg.rotation.x = -Math.sin(phase) * 0.45;
      } else if (mode === 'walk') {
        torso.rotation.x = 0.05;
        leftArm.rotation.x = -Math.sin(phase) * 0.42;
        rightArm.rotation.x = Math.sin(phase) * 0.42;
        leftLeg.rotation.x = Math.sin(phase) * 0.45;
        rightLeg.rotation.x = -Math.sin(phase) * 0.45;
      } else {
        torso.rotation.x = 0;
        leftArm.rotation.x = -0.15;
        rightArm.rotation.x = -0.15;
        leftLeg.rotation.x = 0;
        rightLeg.rotation.x = 0;
      }
    };
    return g;
  }

  function makeBogieAssembly(opts = {}) {
    const g = new THREE.Group();
    const rimColor = opts.rimColor || '#eb7134';
    const wRadius = opts.wheelRadius || 1.65;
    const wWidth = opts.wheelWidth || 0.58;
    const wheel = makeFlangedWheel(wRadius, wWidth, rimColor);
    g.add(wheel);
    const spL = makeCoilSpring(wRadius * 0.17, wRadius * 0.72, 5, 0.06, '#dce3ea');
    spL.position.set(0.25, wRadius * 0.55, wRadius * 0.68);
    const spR = makeCoilSpring(wRadius * 0.17, wRadius * 0.72, 5, 0.06, '#dce3ea');
    spR.position.set(0.25, wRadius * 0.55, -wRadius * 0.68);
    g.add(spL, spR);
    const yoke = addToonMesh(g, new THREE.BoxGeometry(wWidth * 1.4, 0.34, wRadius * 1.9), '#3c5f8a', { tex: 'steel', outlineWidth: 0.015 });
    yoke.position.set(0.15, wRadius * 1.0, 0);
    g.userData = { wheel, spL, spR, yoke };
    return g;
  }
  // ---- New What-If teaching tools (gap #9; names do not collide with existing API) ----
  // Stylized cross-section: wraps a mesh and draws a hatched cut face on the chosen axis.
  function makeCrossSection(mesh, opts = {}) {
    const g = new THREE.Group();
    if (mesh) g.add(mesh);
    const axis = opts.plane || 'x';
    const size = opts.size || [2.6, 2.6];
    const face = addToonMesh(
      g,
      new THREE.PlaneGeometry(size[0], size[1]),
      '#ffd426',
      { tex: 'hatch', outline: false, edges: false, transparent: true, opacity: 0.96 }
    );
    if (axis === 'x') face.rotation.y = Math.PI / 2;
    else if (axis === 'z') face.rotation.y = 0;
    face.visible = false;
    g.userData = {
      mesh,
      face,
      setCut(progress) {
        const p = clamp(progress, 0, 1);
        face.visible = p > 0.02;
        face.scale.set(Math.max(0.02, p), Math.max(0.02, p), 1);
      },
    };
    return g;
  }
  // Explodable: child parts separate along an axis with progress p in [0,1].
  function makeExplodable(group, opts = {}) {
    const axis = opts.axis || 'y';
    const gap = opts.gap ?? 1.2;
    const kids = (group ? group.children : []).slice();
    const base = kids.map((c) => c.position.clone());
    const setExplode = (p) => {
      const n = Math.max(1, kids.length - 1);
      kids.forEach((c, i) => {
        const off = (i - n / 2) * gap * clamp(p, 0, 1);
        c.position[axis] = base[i][axis] + off;
      });
    };
    return { group, setExplode };
  }
  // Human-scale reference figure at a real height (default 1.8 m).
  function makeScaleFigure(heightM = 1.8, opts = {}) {
    const fig = makeWorker(opts);
    const approxM = 1.85;
    const s = heightM / approxM;
    fig.scale.set(s, s, s);
    fig.userData.heightM = heightM;
    fig.userData.setHeight = (h) => {
      fig.scale.set(h / approxM, h / approxM, h / approxM);
      fig.userData.heightM = h;
    };
    return fig;
  }
  function zoomCam(t0, t1, t, scale = 1.0) {
    return zoomCamera(t0, t1, t, scale);
  }

  return {
    THREE,
    scene,
    camera,
    renderer,
    makeCelMat,
    addToonMesh,
    setupLighting,
    makeIBeam,
    makeCoilSpring,
    makeFlangedWheel,
    makeSteelTruss,
    makeCableCatenary,
    makeWorker,
    makeBogieAssembly,
    makeCrossSection,
    makeExplodable,
    makeScaleFigure,
    zoomCam,
    makeConcreteTex,
    makeSteelTex,
    makeDirtTex,
    makeTurfTex,
    makeAsphaltTex,
    makeRockTex,
    makeHatchTex,
  };
}

// ---- Subtitle Grouping & 2D Engineering Overlays ----

export function buildWordChunks(words) {
  if (!Array.isArray(words) || words.length === 0) return [];
  const chunks = [];
  let cur = [];
  let charCount = 0;

  for (let i = 0; i < words.length; i++) {
    const w = words[i];
    const txt = String(w.word || '').trim();
    if (!txt) continue;
    cur.push({ start: Number(w.start), end: Number(w.end), word: txt });
    charCount += txt.length + 1;

    const endsSentence = /[.?!,;:\u2014]$/.test(txt);
    const nextGap = i + 1 < words.length ? Number(words[i + 1].start) - Number(w.end) : 1.0;

    // Shorts subtitles: at most TWO words per on-screen chunk (bold, readable).
    if (cur.length >= 2 || charCount >= 16 || endsSentence || nextGap > 0.25) {
      chunks.push({
        start: cur[0].start,
        end: cur[cur.length - 1].end,
        text: cur.map((x) => x.word).join(' '),
      });
      cur = [];
      charCount = 0;
    }
  }
  if (cur.length > 0) {
    chunks.push({
      start: cur[0].start,
      end: cur[cur.length - 1].end,
      text: cur.map((x) => x.word).join(' '),
    });
  }
  return chunks;
}

function project3D(THREE, camera, pos, W, H) {
  const v = new THREE.Vector3(pos[0], pos[1], pos[2]);
  v.project(camera);
  if (v.z > 1.0) return null; // behind camera
  return {
    x: (v.x * 0.5 + 0.5) * W,
    y: (-v.y * 0.5 + 0.5) * H,
  };
}

function drawOutlinedArrow(ctx, x1, y1, x2, y2, color, scale = 1.0, alpha = 1.0) {
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len < 12) return;

  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(x1, y1);
  ctx.rotate(Math.atan2(dy, dx));
  ctx.scale(scale, scale);

  const shaftH = 22;
  const headW = 52;
  const headH = 48;
  const shaftL = Math.max(28, len - headW);

  ctx.beginPath();
  ctx.moveTo(0, -shaftH);
  ctx.lineTo(shaftL, -shaftH);
  ctx.lineTo(shaftL, -headH);
  ctx.lineTo(len, 0);
  ctx.lineTo(shaftL, headH);
  ctx.lineTo(shaftL, shaftH);
  ctx.lineTo(0, shaftH);
  ctx.closePath();

  // Outer thick black outline
  ctx.lineJoin = 'miter';
  ctx.lineWidth = 13;
  ctx.strokeStyle = '#12100e';
  ctx.stroke();

  // Bright fill (cyan / lime / amber)
  ctx.fillStyle = color || '#249ce0';
  ctx.fill();

  // Subtle inner highlight bevel
  ctx.lineWidth = 3;
  ctx.strokeStyle = 'rgba(255,255,255,0.32)';
  ctx.stroke();

  ctx.restore();
}

function drawCalloutTag(ctx, targetX, targetY, boxX, boxY, label, popScale = 1.0, bounds = null) {
  if (popScale < 0.06) return;
  ctx.save();
  ctx.font = '900 34px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
  const padX = 26;
  const boxH = 62;
  // Ellipsize long callout labels so the pill never crosses the safe-area side bounds.
  if (bounds) {
    const avail = bounds.r - bounds.l - 140;
    let lab = label;
    while (lab.length > 1 && ctx.measureText(lab + '…').width > avail) lab = lab.slice(0, -1);
    if (lab !== label) label = lab + '…';
  }
  const textW = ctx.measureText(label).width;
  const boxW = textW + padX * 2;

  const minX = bounds ? bounds.l + boxW / 2 + 8 : boxW / 2 + 32;
  const maxX = bounds ? bounds.r - boxW / 2 - 8 : 1080 - boxW / 2 - 32;
  const minY = bounds ? bounds.t + boxH / 2 + 8 : boxH / 2 + 135;
  const maxY = bounds ? bounds.b - boxH / 2 - 70 : 1180;
  const bx = clamp(boxX, minX, maxX);
  const by = clamp(boxY, minY, maxY);
  if (bounds) noteOverflow('callout', bx, by);

  // Leader line from pill edge to 3D target dot
  ctx.strokeStyle = '#14110f';
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(bx, by);
  ctx.lineTo(targetX, targetY);
  ctx.stroke();

  // Target anchor dot
  ctx.fillStyle = '#fff5cc';
  ctx.strokeStyle = '#14110f';
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.arc(targetX, targetY, 9 * popScale, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();

  // Yellow rounded pill
  ctx.translate(bx, by);
  ctx.scale(popScale, popScale);
  const rx = -boxW / 2;
  const ry = -boxH / 2;
  const r = 14;
  ctx.beginPath();
  ctx.roundRect(rx, ry, boxW, boxH, r);
  ctx.fillStyle = '#ffe066';
  ctx.fill();
  ctx.lineWidth = 6;
  ctx.strokeStyle = '#14110f';
  ctx.stroke();

  ctx.fillStyle = '#14110f';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(label, 0, 2);
  ctx.restore();
}

function drawSparkBurst(ctx, x, y, progress, count = 8) {
  if (progress <= 0 || progress >= 1) return;
  ctx.save();
  ctx.translate(x, y);
  const alpha = 1 - progress;
  ctx.globalAlpha = alpha;
  for (let i = 0; i < count; i++) {
    const a = (i / count) * Math.PI * 2 + 0.35;
    const r0 = 14 + progress * 48;
    const r1 = r0 + 26 * (1 - progress * 0.5);
    ctx.strokeStyle = i % 2 === 0 ? '#fff6a6' : '#ffffff';
    ctx.lineWidth = 6;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
    ctx.lineTo(Math.cos(a) * r1, Math.sin(a) * r1);
    ctx.stroke();
  }
  ctx.restore();
}

export function drawEngineeringHUD(ctx, W, H, t, THREE, camera, hudData, wordChunks, spec) {
  resetHudBounds();
  const bounds = safeRect(spec, W, H);
  hudSafeBounds = bounds;
  const dur = (spec && spec.duration) || 55.5;
  const clampPt = (p) => ({
    x: clamp(p.x, bounds.l + 8, bounds.r - 8),
    y: clamp(p.y, bounds.t + 8, bounds.b - 8),
  });

  // 1. Outlined Force/Motion Arrows (clamped inside the safe area)
  const arrows = hudData?.arrows || [];
  for (const ar of arrows) {
    if (t < ar.start || t > ar.end) continue;
    const p = appearProgress(t, ar.start, 0.32);
    const fadeOut = ar.end - t < 0.25 ? clamp((ar.end - t) / 0.25, 0, 1) : 1;
    let p1, p2;
    if (ar.worldFrom && ar.worldTo) {
      p1 = project3D(THREE, camera, ar.worldFrom, W, H);
      p2 = project3D(THREE, camera, ar.worldTo, W, H);
    } else if (ar.screenFrom && ar.screenTo) {
      p1 = { x: ar.screenFrom[0] * W, y: ar.screenFrom[1] * H };
      p2 = { x: ar.screenTo[0] * W, y: ar.screenTo[1] * H };
    }
    if (p1 && p2) {
      p1 = clampPt(p1);
      p2 = clampPt(p2);
      noteOverflow('arrow', p2.x, p2.y);
      const dx = p2.x - p1.x;
      const dy = p2.y - p1.y;
      const len = Math.hypot(dx, dy);
      const ang = len > 4 ? Math.atan2(dy, dx) : 0.22;
      if (len < 165) {
        p1 = { x: p2.x - Math.cos(ang) * 175, y: p2.y - Math.sin(ang) * 175 };
      } else if (len > 295) {
        p1 = { x: p2.x - Math.cos(ang) * 285, y: p2.y - Math.sin(ang) * 285 };
      }
      const pulse = 1 + 0.045 * Math.sin((t - ar.start) * 7.5);
      drawOutlinedArrow(ctx, p1.x, p1.y, p2.x, p2.y, ar.color || '#249ce0', p * pulse, fadeOut);
    }
  }

  // 2. Callout Yellow Tags with Leader Lines (safe-area clamped)
  const callouts = hudData?.callouts || [];
  for (const co of callouts) {
    if (t < co.start || t > co.end) continue;
    const p = appearProgress(t, co.start, 0.3);
    const target = project3D(THREE, camera, co.worldPos, W, H);
    if (target) {
      const ox = (co.offsetX || 0) * W;
      const oy = (co.offsetY || -0.14) * H;
      drawCalloutTag(ctx, target.x, target.y, target.x + ox, target.y + oy,
        String(co.label || '').toUpperCase(), p, bounds);
    }
  }

  // 3. Sparks
  const sparks = hudData?.sparks || [];
  for (const sp of sparks) {
    if (t < sp.start || t > sp.end) continue;
    const pt = project3D(THREE, camera, sp.worldPos, W, H);
    if (pt) {
      const prog = (t - sp.start) / Math.max(0.1, sp.end - sp.start);
      drawSparkBurst(ctx, pt.x, pt.y, prog, sp.count || 8);
    }
  }

  // 4. Hook question card (0-3s): "WHAT IF" label + two-line question, bold white with
  // thick black outline; smooth alpha fade after 3s (narration voice is NOT faded).
  const hookTitle = spec?.hookTitle || spec?.topic || '';
  if (hookTitle && t < 3.35) {
    let alpha = 1;
    if (t < 0.25) alpha = t / 0.25;
    else if (t > 2.85) alpha = clamp((3.35 - t) / 0.5, 0, 1);
    const pop = appearProgress(t, 0.0, 0.35);
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.translate(W / 2, H * 0.22);
    ctx.scale(lerp(0.92, 1.0, pop), lerp(0.92, 1.0, pop));
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.font = '900 40px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    ctx.lineWidth = 10;
    ctx.strokeStyle = '#0d0b09';
    ctx.fillStyle = '#ffb02e';
    ctx.strokeText('WHAT IF', 0, -58);
    ctx.fillText('WHAT IF', 0, -58);
    // Wrap question into at most two lines inside the safe width.
    ctx.font = '900 58px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    const maxW = bounds.r - bounds.l - 60;
    const words = hookTitle.replace(/^what if\s*/i, '').split(/\s+/);
    const lines = [];
    let line = '';
    for (const w of words) {
      const test = line ? line + ' ' + w : w;
      if (ctx.measureText(test).width > maxW && line) {
        lines.push(line);
        line = w;
      } else line = test;
    }
    if (line) lines.push(line);
    lines.slice(0, 2).forEach((ln, i) => {
      const y = 4 + i * 66;
      ctx.lineWidth = 14;
      ctx.strokeStyle = '#0d0b09';
      ctx.strokeText(ln, 0, y);
      ctx.fillStyle = '#ffffff';
      ctx.fillText(ln, 0, y);
    });
    ctx.restore();
    noteOverflow('hookCard', W / 2, H * 0.205);
  }

  // 5. Time-escalation counter chip anchored top-right INSIDE the safe rect; label and
  // value are truncated/ellipsized when they would overflow the chip width.
  const counterBeats = spec?.counter?.beats || [];
  if (counterBeats.length) {
    let idx = 0;
    const rewinding = t > dur - 3.0;
    if (!rewinding) {
      for (let i = 0; i < counterBeats.length; i++) if (t >= counterBeats[i].t) idx = i;
    }
    const cb = counterBeats[idx];
    const appear = appearProgress(t, cb.t || 0, 0.3);
    ctx.save();
    ctx.globalAlpha = appear;
    const maxW = Math.min(280, bounds.r - bounds.l - 36);
    let labelText = String(cb.label || '').toUpperCase();
    const rawLabel = labelText;
    ctx.font = '700 22px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    while (labelText.length > 4 && ctx.measureText(labelText + '…').width > maxW - 28) {
      labelText = labelText.slice(0, -1);
    }
    if (labelText !== rawLabel) labelText += '…';
    const valueText = String(rewinding ? 'REWIND' : cb.value || '');
    ctx.font = '900 38px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    const chipW = Math.max(140, Math.min(maxW, Math.max(
      ctx.measureText(valueText).width + 44,
      ctx.measureText(labelText).width + 44,
    )));
    const chipH = 78;
    const cx = clamp(bounds.r - chipW / 2 - 10, bounds.l + chipW / 2 + 8, bounds.r - chipW / 2 - 10);
    const cy = bounds.t + chipH / 2 + 8;
    ctx.beginPath();
    ctx.roundRect(cx - chipW / 2, cy - chipH / 2, chipW, chipH, 20);
    ctx.fillStyle = 'rgba(18,16,14,0.72)';
    ctx.fill();
    ctx.lineWidth = 5;
    ctx.strokeStyle = rewinding ? '#ffb02e' : '#249ce0';
    ctx.stroke();
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.font = '900 38px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    ctx.fillStyle = rewinding ? '#ffb02e' : '#ffffff';
    ctx.fillText(valueText, cx, cy - 13);
    ctx.font = '700 21px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.fillText(labelText, cx, cy + 22);
    ctx.restore();
    noteOverflow('counter', cx, cy);
  }

  // 6. Tiny gray source strip under the active beat's callout (if sources exist);
  // deliberately small and clamped inside the safe rect so it never crowds the hook card.
  const beatTimes = spec?.beatTimes || [];
  const beats = spec?.beats || [];
  let activeBeat = 0;
  for (let i = 0; i < beatTimes.length; i++) if (t >= beatTimes[i]) activeBeat = i;
  const activeSrc = beats[activeBeat]?.sources?.[0];
  if (activeSrc && activeSrc.url) {
    let host = '';
    try { host = new URL(activeSrc.url).hostname.replace(/^www\./, ''); } catch { host = activeSrc.url; }
    ctx.save();
    ctx.globalAlpha = 0.85;
    ctx.font = '600 16px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    let label = 'SOURCE: ' + host;
    const maxLabelW = bounds.r - bounds.l - 60;
    while (label.length > 8 && ctx.measureText(label + '…').width > maxLabelW) {
      label = label.slice(0, -1);
    }
    if (label !== 'SOURCE: ' + host) label += '…';
    const w = Math.min(maxLabelW, ctx.measureText(label).width + 26);
    const sx = clamp(W / 2, bounds.l + w / 2 + 6, bounds.r - w / 2 - 6);
    const sy = bounds.t + 146;
    ctx.beginPath();
    ctx.roundRect(sx - w / 2, sy - 14, w, 28, 10);
    ctx.fillStyle = 'rgba(70,72,76,0.5)';
    ctx.fill();
    ctx.fillStyle = 'rgba(240,240,240,0.92)';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(label, sx, sy + 1);
    ctx.restore();
  }

  // 7. Bottom subtitles: at most two words per chunk, bold white + black stroke,
  // inside the bottom safe band; font auto-fit to safe width.
  const active = wordChunks.find((c) => t >= c.start - 0.04 && t <= c.end + 0.14);
  if (active) {
    const pop = appearProgress(t, active.start, 0.11);
    const sc = lerp(0.86, 1.0, pop);
    ctx.save();
    const subY = H * 0.70;
    ctx.translate(W / 2, subY);
    ctx.scale(sc, sc);
    ctx.font = '900 68px "Liberation Sans", "DejaVu Sans", Arial, sans-serif';
    let fit = 1.0;
    const measured = ctx.measureText(active.text).width;
    const avail = (bounds.r - bounds.l) - 40;
    if (measured > avail) fit = avail / measured;
    ctx.scale(fit, fit);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.lineJoin = 'round';
    ctx.miterLimit = 2;
    ctx.shadowColor = 'rgba(0,0,0,0.55)';
    ctx.shadowBlur = 12;
    ctx.shadowOffsetY = 6;
    ctx.lineWidth = 16;
    ctx.strokeStyle = '#0d0b09';
    ctx.strokeText(active.text, 0, 0);
    ctx.shadowBlur = 0;
    ctx.shadowOffsetY = 0;
    ctx.fillStyle = '#ffffff';
    ctx.fillText(active.text, 0, 0);
    ctx.restore();
    noteOverflow('subtitle', W / 2, subY);
  }
}
