// Post stack for the explainer look (ink outlines on the 3D world, thin-lens depth of field, warm/violet grade, vignette).
// Plain three.js (no postprocessing package). Pipeline per frame:
//   1. normal+depth pass of the WORLD only (cast and particles hidden)      -> rtN
//   2. main colour pass (HalfFloat, depth texture)                          -> rtC
//   3. ink: depth steps (near side inked) + normal creases, drawn over rtC  -> rtI
//   4. DOF gather using rtC depth, then grade + ACES + sRGB                 -> screen
import * as THREE from "three";

const FSQ = new THREE.Mesh(new THREE.PlaneGeometry(2, 2));
const FS_CAM = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
const VERT = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0., 1.); }`;
const mat = (frag, uniforms) => new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: frag, uniforms, depthTest: false, depthWrite: false });
const LIN = `
uniform float near, far;
float lin(float d){ float z = d * 2. - 1.; return 2. * near * far / (far + near - z * (far - near)); }`;

export function makePost(renderer, W, H) {
  const mk = (depth) => { const t = new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter }); if (depth) { t.depthTexture = new THREE.DepthTexture(W, H); t.depthTexture.type = THREE.UnsignedIntType; } return t; };
  const rtC = mk(true), rtN = mk(true), rtI = mk(false);
  const normalMat = new THREE.MeshNormalMaterial();
  const ink = mat(`
    precision highp float; varying vec2 vUv;
    uniform sampler2D tC, tN, dN, dC; uniform vec2 px; uniform float width, strength, creaseAt;
    ${LIN}
    float zN(vec2 uv){ float d = texture2D(dN, uv).r; return d >= .99999 ? 1e4 : lin(d); }
    void main(){
      vec4 c = texture2D(tC, vUv); float zc = zN(vUv); vec3 nc = texture2D(tN, vUv).xyz * 2. - 1.; float cov = texture2D(tN, vUv).a;
      float zMain = lin(texture2D(dC, vUv).r);
      float e = 0.; float w = width * clamp(1.25 - log2(max(zc, 1.)) * .07, .55, 1.25);
      if (zc < 1e3 && zMain > zc * .985) {
        for (int i = 0; i < 8; i++) {
          float a = float(i) * .7853982; vec2 o = vec2(cos(a), sin(a)) * px * w;
          vec2 uv = vUv + o; float zn = zN(uv);
          float rel = (zn - zc) / zc;               // neighbour farther than me -> I am the near side
          e = max(e, smoothstep(.035, .10, rel));
          vec3 nn = texture2D(tN, uv).xyz * 2. - 1.;
          if (abs(zn - zc) / zc < .04) e = max(e, smoothstep(creaseAt, creaseAt - .35, dot(nc, nn)) * .85);
        }
      }
      vec3 col = mix(c.rgb, vec3(.035, .03, .045), e * strength);
      gl_FragColor = vec4(col, 1.);
    }`, { tC: { value: rtC.texture }, tN: { value: rtN.texture }, dN: { value: rtN.depthTexture }, dC: { value: rtC.depthTexture }, px: { value: new THREE.Vector2(1 / W, 1 / H) }, width: { value: 1.35 }, strength: { value: .9 }, creaseAt: { value: .62 }, near: { value: .1 }, far: { value: 200 } });
  const fin = mat(`
    precision highp float; varying vec2 vUv;
    uniform sampler2D tI, dC; uniform vec2 px; uniform float focus, cInf, nearK, maxC, exposure, sat, contrast, vig, shadeTint, t;
    ${LIN}
    vec3 aces(vec3 x){ return clamp((x * (2.51 * x + .03)) / (x * (2.43 * x + .59) + .14), 0., 1.); }
    void main(){
      float d = texture2D(dC, vUv).r; float z = d >= .99999 ? 400. : lin(d);
      float coc = cInf * abs(1. - focus / z); if (z < focus) coc *= nearK; coc = min(coc, maxC);
      vec3 acc = texture2D(tI, vUv).rgb; float wsum = 1.;
      if (coc > .6) {
        for (int i = 1; i < 28; i++) {
          float r = sqrt(float(i) / 28.) * coc; float a = float(i) * 2.39996;
          vec2 uv = vUv + vec2(cos(a), sin(a)) * r * px;
          float d2 = texture2D(dC, uv).r; float z2 = d2 >= .99999 ? 400. : lin(d2);
          float wgt = (z2 < z - .3 * z && z2 < focus) ? .0 : 1.;      // a blurred far pixel may not bleed over a sharp near one
          acc += texture2D(tI, uv).rgb * wgt; wsum += wgt;
        }
      }
      vec3 c = acc / wsum * exposure;
      c = aces(c);
      c = pow(c, vec3(1. / 2.2));
      float l = dot(c, vec3(.299, .587, .114));
      c = mix(vec3(l), c, sat);
      c = (c - .5) * contrast + .5;
      c = mix(c, c * vec3(.80, .82, 1.10) + vec3(.02, .01, .06), shadeTint * (1. - smoothstep(.1, .6, l)));   // violet-blue shadows
      c = mix(c, c * vec3(1.06, 1.0, .9), .5 * smoothstep(.55, .95, l));                                       // warm highlights
      vec2 q = vUv - .5; c *= 1. - vig * dot(q, q) * 1.6;
      gl_FragColor = vec4(clamp(c, 0., 1.), 1.);
    }`, { tI: { value: rtI.texture }, dC: { value: rtC.depthTexture }, px: { value: new THREE.Vector2(1 / W, 1 / H) }, focus: { value: 6 }, cInf: { value: 6 }, nearK: { value: 1.6 }, maxC: { value: 9 }, exposure: { value: 1.05 }, sat: { value: 1.22 }, contrast: { value: 1.07 }, vig: { value: .28 }, shadeTint: { value: .55 }, t: { value: 0 }, near: { value: .1 }, far: { value: 200 } });

  function setCam(cam) { for (const m of [ink, fin]) { m.uniforms.near.value = cam.near; m.uniforms.far.value = cam.far; } }
  function pass(m, target) { FSQ.material = m; renderer.setRenderTarget(target); renderer.render(FSQ, FS_CAM); }
  return {
    params: (p) => { if (p.focus != null) fin.uniforms.focus.value = p.focus; if (p.cInf != null) fin.uniforms.cInf.value = p.cInf; if (p.ink != null) ink.uniforms.strength.value = p.ink; if (p.sat != null) fin.uniforms.sat.value = p.sat; },
    render(scene, cam, hide = []) {
      setCam(cam);
      const bg = scene.background, fog = scene.fog;
      hide.forEach((o) => { o._v = o.visible; o.visible = false; });
      scene.background = null; scene.fog = null; scene.overrideMaterial = normalMat;
      renderer.setClearColor(0x808080, 0); renderer.setRenderTarget(rtN); renderer.clear(); renderer.render(scene, cam);
      scene.overrideMaterial = null; scene.background = bg; scene.fog = fog;
      hide.forEach((o) => { o.visible = o._v; });
      renderer.setRenderTarget(rtC); renderer.clear(); renderer.render(scene, cam);
      pass(ink, rtI);
      pass(fin, null);
    },
  };
}
