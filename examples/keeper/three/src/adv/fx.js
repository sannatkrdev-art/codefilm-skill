// FX drawn after the depth of field into the HDR buffer (they test the scene depth themselves):
//   - the beam: ray-marched through a soft cone with distance falloff and drifting mist
//   - rain: instanced streaks around the camera and along the beam path, lit gold inside the beam
//   - glows: halation sprites on the lamp and the boat lantern
import * as THREE from 'three';
import { U, NOISE_GLSL, UNIFORMS_GLSL, SKY_GLSL, LIGHT_GLSL } from './common.js';
import { FX_GLSL } from './stage.js';

const FXU = (stage, extra = {}) => ({ ...stage.fxUniforms, ...U, uCamFwd: stage.camFwd, ...extra });
const HEAD = NOISE_GLSL + UNIFORMS_GLSL + SKY_GLSL + LIGHT_GLSL + FX_GLSL + 'uniform vec3 uCamFwd;\n';

// ------------------------------------------------------------------------------- beam
export function buildBeam(stage) {
  // a full-screen pass: each pixel builds its view ray and marches only the part of it near the beam
  const g = new THREE.PlaneGeometry(2, 2);
  const m = new THREE.ShaderMaterial({
    uniforms: FXU(stage, { uTan: { value: Math.tan(3.2 * Math.PI / 180) }, uCamRight: { value: new THREE.Vector3() },
      uCamUp: { value: new THREE.Vector3() }, uTanHalf: { value: new THREE.Vector2() }, uDebug: { value: 0 } }),
    transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `varying vec2 vNdc; void main(){ vNdc = position.xy; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
    fragmentShader: HEAD + /* glsl */`
      uniform float uTan, uDebug; uniform vec3 uCamRight, uCamUp; uniform vec2 uTanHalf; varying vec2 vNdc;
      void main(){
        vec3 ro = uCamPos;
        vec3 rd = normalize(uCamFwd + uCamRight * vNdc.x * uTanHalf.x + uCamUp * vNdc.y * uTanHalf.y);
        vec2 suv = gl_FragCoord.xy / uRes;
        float tmax = sceneDist(suv) / max(dot(rd, uCamFwd), 0.05);
        vec3 bd = uBeamDir;
        vec3 w0 = ro - uLampPos;
        float b = dot(rd, bd), d = dot(rd, w0), e = dot(bd, w0);
        float den = max(1.0 - b * b, 1e-4);
        float tc = (b * e - d) / den;
        float sc = max(e + tc * b, 0.0);
        vec3 pc = ro + rd * max(tc, 0.0) - uLampPos;
        float sp = max(dot(pc, bd), 0.0);
        float rc = length(pc - bd * sp);
        float W = 0.7 + sp * uTan;
        if (uDebug > 0.5) { gl_FragColor = vec4(fract(max(tc, 0.0) / 200.0), fract(sp / 200.0), rc < 3.0 * W ? 0.5 : 0.0, 1.0); return; }
        if (rc > 4.0 * W + 2.0) discard;
        float hw = min(4.0 * W / sqrt(den), 3000.0);
        float t0 = max(tc - hw, 0.0), t1 = min(tc + hw, tmax);
        if (t1 <= t0) discard;
        const int N = 48;
        float dt = (t1 - t0) / float(N);
        float acc = 0.0;
        float jitter = hash21(gl_FragCoord.xy + fract(uTime * 7.0) * 100.0);
        for (int i = 0; i < N; i++){
          float t = t0 + (float(i) + jitter) * dt;
          vec3 p = ro + rd * t;
          vec3 lp = p - uLampPos;
          float s = dot(lp, bd);
          if (s < 0.2) continue;
          float r2 = max(dot(lp, lp) - s * s, 0.0);
          float Ws = 0.7 + s * uTan;
          float core = exp(-r2 / (Ws * Ws * 0.45));
          float halo = exp(-r2 / (Ws * Ws * 2.5)) * 0.04;
          float fall = exp(-s / 380.0) * (1.0 + 3.0 * exp(-s / 12.0)) / (1.0 + s * 0.0015);
          float mist = 0.55 + 0.9 * max(fbm3(p * 0.045 + vec3(uTime * 0.9, -uTime * 0.25, uTime * 0.6)), -0.5);
          acc += (core + halo) * fall * mist * dt;
        }
        float od = acc * uBeamK * 0.32 * (0.6 + 0.6 * uRain) * clamp(sqrt(den) * 2.2, 0.12, 1.0);
        vec3 col = vec3(1.0, 0.42, 0.10) * 0.75 * (1.0 - exp(-od * 1.4 / 0.75));          // saturates instead of blowing out
        gl_FragColor = vec4(col, 1.0);
      }`,
  });
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  stage.addFX(mesh);
  return {
    mesh, m,
    update(v, lamp, cam) {
      mesh.visible = v.beam > 0.001 && !!v.beamTarget;
      if (!mesh.visible) return;
      const e = cam.matrixWorld.elements;
      m.uniforms.uCamRight.value.set(e[0], e[1], e[2]);
      m.uniforms.uCamUp.value.set(e[4], e[5], e[6]);
      const ty = Math.tan(cam.fov * Math.PI / 360);
      m.uniforms.uTanHalf.value.set(ty * cam.aspect, ty);
    },
  };
}

// ------------------------------------------------------------------------------- rain
function rng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

function rainLayer(stage, n, size, seed, opts) {
  const R = rng(seed);
  const base = new THREE.InstancedBufferGeometry();
  base.setAttribute('position', new THREE.BufferAttribute(new Float32Array([0, -1, 0, 0, 1, 0, 1, -1, 0, 1, 1, 0]), 3));
  base.setIndex([0, 2, 1, 1, 2, 3]);
  const s = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) s.set([R(), R(), R(), R()], i * 4);
  base.setAttribute('iS', new THREE.InstancedBufferAttribute(s, 4));
  base.instanceCount = n;
  const m = new THREE.ShaderMaterial({
    uniforms: FXU(stage, { uSize: { value: new THREE.Vector3(...size) }, uCenter: { value: new THREE.Vector3() }, uLen: { value: opts.len },
      uK: { value: 1 }, uSpeed: { value: opts.speed }, uMinD: { value: opts.minD || 0 }, uDir: { value: new THREE.Vector3(...opts.dir).normalize() } }),
    transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: NOISE_GLSL + UNIFORMS_GLSL + /* glsl */`
      uniform vec3 uSize, uCenter, uDir; uniform float uLen, uSpeed, uMinD; uniform vec2 uRes;
      attribute vec4 iS; varying float vA; varying vec3 vP; varying float vZ; varying float vU;
      void main(){
        vec3 flow = uDir * uSpeed * uTime;
        vec3 p = uCenter + (fract((iS.xyz * uSize + flow - uCenter) / uSize) - 0.5) * uSize;
        float len = uLen * (0.6 + 0.8 * iS.w);
        vec3 a = p, b = p + uDir * len;
        vec4 ca = projectionMatrix * viewMatrix * vec4(a, 1.0), cb = projectionMatrix * viewMatrix * vec4(b, 1.0);
        float dist = length(p - uCamPos);
        vA = smoothstep(uMinD, uMinD * 1.6 + 0.5, dist) * (ca.w > 0.1 && cb.w > 0.1 ? 1.0 : 0.0);
        vec2 sa = ca.xy / ca.w * uRes * 0.5, sb = cb.xy / cb.w * uRes * 0.5;
        vec2 dir2 = sb - sa; float l2 = length(dir2); dir2 = l2 > 1e-4 ? dir2 / l2 : vec2(0.0, 1.0);
        vec2 nrm = vec2(-dir2.y, dir2.x);
        // physical width of a drop streak ~1.5 mm; never thinner than ~1 px (fade instead)
        float wpx = 0.0015 * uRes.y * projectionMatrix[1][1] * 0.5 / max(ca.w, 1e-3);
        float w = max(wpx, 0.9);
        vA *= clamp(wpx / 0.9, 0.08, 1.0) * clamp(l2 / 3.0, 0.2, 1.0);
        vec4 c = position.x < 0.5 ? ca : cb;
        c.xy += nrm * position.y * w / (uRes * 0.5) * c.w;
        gl_Position = c;
        vP = mix(a, b, position.x); vZ = c.w; vU = position.y;
      }`,
    fragmentShader: HEAD + /* glsl */`
      uniform float uK; varying float vA; varying vec3 vP; varying float vZ; varying float vU;
      void main(){
        if (vA < 0.002) discard;
        vec2 suv = gl_FragCoord.xy / uRes;
        float vis = depthVis(suv, vZ, 0.5);
        if (vis < 0.01) discard;
        float prof = 1.0 - vU * vU;
        vec3 V = normalize(uCamPos - vP);
        vec3 c = (uAmbTop * 0.5 + uKeyCol * 0.25 * pow(max(dot(-V, uKeyDir), 0.0), 6.0) * 4.0) * 0.6;
        c += uFlash * vec3(0.8, 0.85, 1.0) * 1.2;
        if (uBeamK > 0.001) {
          vec3 lp = vP - uLampPos; float s = dot(lp, uBeamDir);
          float r2 = dot(lp, lp) - s * s; float Ws = 0.7 + max(s, 0.0) * 0.056;
          float inb = exp(-r2 / (Ws * Ws * 0.8)) * step(0.0, s);
          c += vec3(1.0, 0.5, 0.18) * uBeamK * inb * 0.9 * (0.3 + 1.5 * exp(-s / 30.0)) / (1.0 + s * 0.004);
        }
        if (uLampK > 0.001) { vec3 Ll; c += pointLight(vP, uLampPos, uLampK, vec3(1.0, 0.62, 0.3), 5.0, Ll) * 0.3; }
        float a = vA * prof * vis * uK * uRain;
        gl_FragColor = vec4(c * a, 1.0);
      }`,
  });
  const mesh = new THREE.Mesh(base, m);
  mesh.frustumCulled = false;
  stage.addFX(mesh);
  return mesh;
}

export function buildRain(stage, rainDir) {
  const near = rainLayer(stage, 26000, [36, 30, 36], 5, { len: 0.55, speed: 9.0, dir: rainDir, minD: 2.5 });
  const mid = rainLayer(stage, 30000, [160, 90, 160], 6, { len: 1.6, speed: 9.0, dir: rainDir, minD: 15 });
  const beam = rainLayer(stage, 50000, [420, 160, 700], 7, { len: 2.6, speed: 9.0, dir: rainDir, minD: 40 });
  return {
    update(v, cam, beamMid) {
      const storm = v.skyBlend < 1;
      near.visible = mid.visible = storm;
      near.material.uniforms.uCenter.value.set(...cam);
      mid.material.uniforms.uCenter.value.set(cam[0], cam[1] + 10, cam[2]);
      const rk = { s1: 0.45, s2: 0.5, s3: 0.7, s4: 0.75 }[v.shot] ?? 0.8;
      near.material.uniforms.uK.value = rk;
      mid.material.uniforms.uK.value = rk;
      beam.visible = !!beamMid && v.beam > 0.001;
      if (beam.visible) beam.material.uniforms.uCenter.value.set(...beamMid);
    },
  };
}

// ------------------------------------------------------------------------------- glows
export function buildGlow(stage, color) {
  const m = new THREE.ShaderMaterial({
    uniforms: FXU(stage, { uC: { value: new THREE.Vector3(...color) }, uI: { value: 0 }, uR: { value: 1 }, uPos: { value: new THREE.Vector3() } }),
    transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: `uniform vec3 uPos; uniform float uR; varying vec2 vUv; varying float vZ;
      void main(){ vUv = position.xy; vec4 c = viewMatrix * vec4(uPos, 1.0); vZ = -c.z; c.xy += position.xy * uR; gl_Position = projectionMatrix * c; }`,
    fragmentShader: HEAD + `uniform vec3 uC; uniform float uI; varying vec2 vUv; varying float vZ;
      void main(){ vec2 suv = gl_FragCoord.xy / uRes;
        vec2 cuv = suv; float vis = depthVis(suv, vZ - 2.5, 1.5);
        float r = length(vUv);
        float g = exp(-r * r * 14.0) * 1.0 + exp(-r * 5.0) * 0.18;
        g *= smoothstep(1.0, 0.7, r);
        gl_FragColor = vec4(uC * uI * g * vis, 1.0); }`,
  });
  const g = new THREE.PlaneGeometry(2, 2);
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  stage.addFX(mesh);
  return {
    mesh,
    set(pos, intensity, radius) {
      m.uniforms.uPos.value.set(...pos); m.uniforms.uI.value = intensity; m.uniforms.uR.value = radius;
      mesh.visible = intensity > 1e-4;
    },
  };
}

// ------------------------------------------------------------------------------- spray (shot 2)
// soft spindrift blown off the swell crests: sprites placed on the same Gerstner surface as the sea,
// shown only where a crest is high, drifting downwind and fading as they lift.
export function buildSpray(stage, GERSTNER) {
  const n = 9000;
  const R = rng(77);
  const base = new THREE.InstancedBufferGeometry();
  base.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-1, -1, 0, 1, -1, 0, -1, 1, 0, 1, 1, 0]), 3));
  base.setIndex([0, 1, 2, 1, 3, 2]);
  const s = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) s.set([R(), R(), R(), R()], i * 4);
  base.setAttribute('iS', new THREE.InstancedBufferAttribute(s, 4));
  base.instanceCount = n;
  const m = new THREE.ShaderMaterial({
    uniforms: FXU(stage, { uK: { value: 0 } }),
    transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending,
    vertexShader: NOISE_GLSL + UNIFORMS_GLSL + GERSTNER + /* glsl */`
      attribute vec4 iS; uniform vec3 uCamFwd; varying vec2 vUv; varying float vA; varying float vZ; varying vec3 vP;
      void main(){
        // a wedge in front of the camera, 8..260 m
        float d = 8.0 * pow(260.0 / 8.0, iS.x);
        vec3 f = normalize(vec3(uCamFwd.x, 0.0, uCamFwd.z) + 1e-5);
        vec3 sd = vec3(-f.z, 0.0, f.x);
        float life = fract(uTime * (0.35 + 0.3 * iS.w) + iS.z);
        vec2 p = uCamPos.xz + f.xz * d + sd.xz * (iS.y - 0.5) * d * 0.9;
        vec3 nrm; float crest;
        vec3 off = gerstner(p, uTime - life * 1.2, uWave, nrm, crest);
        vec3 P = vec3(p.x, 0.0, p.y) + off;
        P.xz += uWindDir * life * 6.0;
        P.y += life * 1.6;
        float k = smoothstep(0.55, 0.95, crest * 1.6) * sin(life * 3.1416);
        float size = (0.4 + 1.2 * iS.w) * (1.0 + life * 1.5);
        vec4 c = viewMatrix * vec4(P, 1.0);
        vZ = -c.z; vP = P;
        c.xy += position.xy * size;
        vUv = position.xy; vA = k;
        gl_Position = projectionMatrix * c;
      }`,
    fragmentShader: HEAD + /* glsl */`
      uniform float uK; varying vec2 vUv; varying float vA; varying float vZ; varying vec3 vP;
      void main(){
        if (vA < 0.01) discard;
        vec2 suv = gl_FragCoord.xy / uRes;
        float vis = depthVis(suv, vZ, 1.0);
        float r = length(vUv);
        float g = exp(-r * r * 3.5) * smoothstep(1.0, 0.6, r) * (0.6 + 0.4 * vnoise2(vUv * 3.0 + vP.xz));
        vec3 c = uAmbTop * 0.9 + uKeyCol * 0.3 + uFlash * 0.6;
        gl_FragColor = vec4(c * g * vA * vis * uK * 0.35, 1.0);
      }`,
  });
  const mesh = new THREE.Mesh(base, m);
  mesh.frustumCulled = false;
  stage.addFX(mesh);
  return { set(k) { m.uniforms.uK.value = k; mesh.visible = k > 0; } };
}
