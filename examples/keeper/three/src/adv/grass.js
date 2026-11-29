// Grass: hundreds of thousands of instanced curved blades with a custom shader. Each blade is a
// circular arc whose bend comes from its own lean + travelling wind gusts + tip whip (a pure function
// of the film's wind time). Colour varies per blade between greens and straw; the shader adds wet
// highlights, sliding rain beads, and translucency when backlit. Seed heads and small flowers ride the
// tips of taller stems using the same bend function.
import * as THREE from 'three';
import { U, COMMON, mat } from './common.js';
import { terrain, consts as K } from '../timeline.js';

export const BLADE_GLSL = /* glsl */`
attribute vec3 iRoot; attribute vec4 iA; attribute vec4 iB;
// iA: height, width, facing angle, seed      iB: lean, lean angle, type (0 blade, 1 stem), colour
float windAmp(vec2 wp, float seed, float stiff){
  float gust = fbm2_3(wp * 0.06 - uWindDir * uWindT * 0.45) * 0.5 + 0.5;       // gusts sweep downwind
  gust = smoothstep(0.25, 0.85, gust);
  float whip = sin(uWindT * (4.5 + 3.0 * seed) + seed * 40.0 + dot(wp, vec2(0.9, 0.6)) * 1.7) * 0.6
             + vnoise2(wp * 0.9 + vec2(uWindT * 1.3, -uWindT * 0.9)) * 0.6;
  return uGust * ((0.06 + 0.42 * gust) + whip * 0.07) * stiff;
}
// centre line point at v (0 root .. 1 tip), its tangent, and the blade's side vector
vec3 bladePoint(float v, out vec3 T, out vec3 side, out vec2 bdir){
  float h = iA.x, seed = iA.w;
  float stiff = iB.z > 0.5 ? 0.55 : 1.0;
  vec2 lean = vec2(cos(iB.y), sin(iB.y)) * iB.x;
  vec2 bend = lean + uWindDir * windAmp(iRoot.xz, seed, stiff);
  float th = clamp(length(bend), 0.0, 1.45);
  bdir = length(bend) > 1e-4 ? bend / length(bend) : vec2(1.0, 0.0);
  float a = th * v;
  float x, y;
  if (th > 1e-3) { x = h * (1.0 - cos(a)) / th; y = h * sin(a) / th; } else { x = 0.0; y = h * v; }
  T = normalize(vec3(bdir.x * sin(a), cos(a), bdir.y * sin(a)));
  float fa = iA.z + seed * 1.5 * v;                                              // slight twist
  side = vec3(-sin(fa), 0.0, cos(fa));
  side = normalize(side - T * dot(side, T));
  return iRoot + vec3(bdir.x * x, y, bdir.y * x);
}
`;

const BLADE_SEG = 7;
function bladeGeometry() {
  const n = (BLADE_SEG + 1) * 2;
  const v = new Float32Array(n * 3);
  const idx = [];
  for (let i = 0; i <= BLADE_SEG; i++) {
    const t = Math.pow(i / BLADE_SEG, 0.85);
    v.set([t, -1, 0], (i * 2) * 3); v.set([t, 1, 0], (i * 2 + 1) * 3);
    if (i < BLADE_SEG) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  }
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(v, 3));     // (v, side, 0)
  g.setIndex(idx);
  return g;
}

function grassMaterial() {
  return mat({
    side: THREE.DoubleSide,
    vertexShader: COMMON + BLADE_GLSL + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying vec2 vUV; varying vec4 vA; varying vec4 vB; varying float vClump;
      void main(){
        vClump = fbm2_3(iRoot.xz * 0.35) * 0.5 + 0.5;
        float v = position.x, s = position.y;
        vec3 T, side; vec2 bd;
        vec3 C = bladePoint(v, T, side, bd);
        float w = iA.y * (1.0 - pow(v, 2.2)) * (0.8 + 0.35 * sin(v * 3.1416));
        vec3 N = normalize(cross(side, T));
        vec3 P = C + side * s * w + N * (abs(s) * w * 0.25);                    // folded V cross-section
        vP = P; vN = normalize(N - side * s * 0.55); vUV = vec2(v, s); vA = iA; vB = iB;
        gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0);
      }`,
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying vec2 vUV; varying vec4 vA; varying vec4 vB; varying float vClump;
      void main(){
        vec3 V = normalize(uCamPos - vP);
        vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N;
        float seed = vA.w, cv = vB.w, v = vUV.x;
        // palette: deep green -> fresh green -> yellow-green -> straw, per blade
        vec3 g0 = vec3(0.03, 0.075, 0.015), g1 = vec3(0.075, 0.17, 0.03), g2 = vec3(0.20, 0.28, 0.05), st = vec3(0.50, 0.38, 0.16);
        vec3 alb = mix(g0, g1, smoothstep(0.0, 0.45, cv));
        alb = mix(alb, g2, smoothstep(0.45, 0.8, cv));
        alb = mix(alb, st, smoothstep(0.82, 0.97, cv));
        alb = mix(alb, mix(st, g2, 0.4), smoothstep(0.55, 1.0, v) * 0.35 * step(0.5, fract(seed * 7.7)));   // dry tips
        alb *= (0.8 + 0.4 * fract(seed * 13.1)) * (0.3 + 1.0 * vClump);
        alb = mix(alb, st * 0.9, smoothstep(0.55, 0.85, fract(seed * 3.3 + vClump)) * 0.45);
        alb = mix(alb, alb * vec3(0.8, 0.95, 0.75), uSkyBlend);
        // vein + fine streaks along the blade
        alb *= 0.9 + 0.1 * sin(vUV.y * 3.1416 * 2.0 + 1.57) ;
        float ao = mix(0.25, 1.0, smoothstep(0.0, 0.6, v));
        float wet = uWet;
        vec3 col = shade(vP, N, V, alb, mix(0.55, 0.22, wet), mix(0.15, 0.7, wet), mix(0.55, 0.75, uSkyBlend), ao);
        // rain beads sliding down the blade
        if (wet > 0.05) {
          float cell = v * vA.x / 0.035 + uTime * (0.4 + seed);
          float id = floor(cell);
          float h = hash21(vec2(id, seed * 91.0));
          if (h > 0.82) {
            vec2 q = vec2(fract(cell) - 0.5, vUV.y * 0.6);
            float r = length(q);
            float bead = smoothstep(0.32, 0.18, r);
            vec3 bn = normalize(N + side_dummy_fix(q));
            vec3 R = reflect(-V, bn);
            vec3 env = skyColor(normalize(vec3(R.x, abs(R.y) + 0.05, R.z)), false);
            vec3 H = normalize(uKeyDir + V);
            col = mix(col, env * 0.9 + uKeyCol * pow(max(dot(bn, H), 0.0), 300.0) * 14.0 + uFlash * 2.0, bead * wet * 0.85);
          }
        }
        gl_FragColor = vec4(applyFog(col, vP), 1.0);
      }`.replace('side_dummy_fix(q)', 'vec3(q.x, 0.4, q.y) * 1.2'),
  });
}

// seed heads: a drooping panicle of grains at a stem tip
function headGeometry() {
  const NG = 14;
  const pos = [], idx = [];
  for (let k = 0; k < NG; k++) {
    const along = k / (NG - 1);
    const b = k * 4;
    for (const [x, y] of [[0, -1], [1, 0], [0, 1], [-1, 0]]) pos.push(along, k, x, y);
    idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
  }
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 4));
  g.setIndex(idx);
  return g;
}
function headMaterial() {
  return mat({
    side: THREE.DoubleSide,
    vertexShader: COMMON + BLADE_GLSL + /* glsl */`
      attribute vec4 position4;
      varying vec3 vP; varying vec3 vN; varying vec2 vQ; varying float vSeed;
      void main(){
        vec4 g = vec4(position.xyz, 0.0);
        float along = position.x, k = position.y; vec2 q = position.zw;
        vec3 T, side; vec2 bd;
        vec3 tip = bladePoint(1.0, T, side, bd);
        float L = 0.10 + 0.05 * fract(iA.w * 5.3);
        // the head continues the stem and droops
        vec3 ax = normalize(T + vec3(bd.x, -0.9, bd.y) * along * 0.9);
        float spread = 0.012 * sin(along * 3.1416) + 0.004;
        float ang = k * 2.39996 + iA.w * 10.0;
        vec3 sd = normalize(cross(ax, vec3(0.0, 1.0, 0.0)) + 1e-4);
        vec3 up = cross(sd, ax);
        vec3 C = tip + ax * along * L + (sd * cos(ang) + up * sin(ang)) * spread;
        vec3 P = C + ax * q.y * 0.0065 + sd * q.x * 0.0022;
        vP = P; vN = normalize(up * cos(ang) - sd * sin(ang) + 1e-4); vQ = q; vSeed = iA.w;
        gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0);
      }`.replace('attribute vec4 position4;', '').replace('vec4 g = vec4(position.xyz, 0.0);', '')
      .replace('float along = position.x, k = position.y; vec2 q = position.zw;', 'float along = position.x, k = position.y; vec2 q = vec2(position.z, aQ);'),
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying vec2 vQ; varying float vSeed;
      void main(){
        vec3 V = normalize(uCamPos - vP); vec3 N = normalize(vN); if (dot(N, V) < 0.0) N = -N;
        vec3 alb = mix(vec3(0.42, 0.33, 0.16), vec3(0.58, 0.48, 0.26), fract(vSeed * 3.1));
        alb = mix(alb, vec3(0.25, 0.30, 0.10), 0.3 * step(0.6, fract(vSeed * 9.0)));
        vec3 col = shade(vP, N, V, alb, 0.35, 0.6 * uWet + 0.1, 0.7, 1.0);
        gl_FragColor = vec4(applyFog(col, vP), 1.0);
      }`,
  });
}

// flowers: five petals around a centre, facing up toward the light
function flowerGeometry() {
  const pos = [], idx = [];
  for (let p = 0; p < 5; p++) {
    const a = p / 5 * Math.PI * 2;
    const b = pos.length / 3;
    const c = Math.cos(a), s = Math.sin(a), c2 = Math.cos(a + 0.45), s2 = Math.sin(a + 0.45), c3 = Math.cos(a - 0.45), s3 = Math.sin(a - 0.45);
    pos.push(0, 0, 0, c2 * 0.55, s2 * 0.55, 1, c * 1.0, s * 1.0, 1, c3 * 0.55, s3 * 0.55, 1);
    idx.push(b, b + 1, b + 2, b, b + 2, b + 3);
  }
  const b = pos.length / 3;
  for (let k = 0; k < 6; k++) { const a = k / 6 * Math.PI * 2; pos.push(Math.cos(a) * 0.22, Math.sin(a) * 0.22, 2); }
  for (let k = 1; k < 5; k++) idx.push(b, b + k, b + k + 1);
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos), 3));
  g.setIndex(idx);
  return g;
}
function flowerMaterial() {
  return mat({
    side: THREE.DoubleSide,
    vertexShader: COMMON + BLADE_GLSL + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying float vPart; varying float vSeed; varying float vR;
      void main(){
        vec3 T, side; vec2 bd;
        vec3 tip = bladePoint(1.0, T, side, bd);
        vec3 n = normalize(T + vec3(0.0, 0.6, 0.0) + vec3(sin(iA.w * 30.0), 0.0, cos(iA.w * 30.0)) * 0.4);
        vec3 a = normalize(cross(n, vec3(0.31, 0.0, 0.95)) + 1e-4), b = cross(n, a);
        float sz = 0.011 + 0.008 * fract(iA.w * 7.1);
        float cup = position.z > 1.5 ? 0.15 : position.z * 0.25;
        vec3 P = tip + (a * position.x + b * position.y) * sz + n * sz * cup;
        vP = P; vN = n; vPart = position.z > 1.5 ? 1.0 : 0.0; vSeed = iA.w; vR = length(position.xy);
        gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0);
      }`,
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying float vPart; varying float vSeed; varying float vR;
      void main(){
        vec3 V = normalize(uCamPos - vP); vec3 N = normalize(vN); if (dot(N, V) < 0.0) N = -N;
        float k = fract(vSeed * 17.3);
        vec3 pet = k < 0.45 ? vec3(0.85, 0.85, 0.82) : (k < 0.75 ? vec3(0.42, 0.40, 0.85) : (k < 0.9 ? vec3(0.90, 0.75, 0.15) : vec3(0.85, 0.45, 0.62)));
        vec3 alb = vPart > 0.5 ? vec3(0.85, 0.65, 0.12) : pet * mix(0.75, 1.0, vR);
        vec3 col = shade(vP, N, V, alb, 0.5, 0.2, 0.6, 1.0);
        gl_FragColor = vec4(applyFog(col, vP), 1.0);
      }`,
  });
}

// ------------------------------------------------------------------------------- placement
function rng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// A field of blades in a wedge in front of a camera position (three coords), log-uniform in distance
// so the blades are evenly dense on screen; blades widen with distance to stay about 2 px wide.
function field(out, o) {
  const R = rng(o.seed);
  const [cx, , cz] = o.cam;
  const az = o.az;
  let made = 0, tries = 0;
  const lmin = Math.log(o.dmin), lmax = Math.log(o.dmax);
  while (made < o.count && tries < o.count * 6) {
    tries++;
    const d = Math.exp(lmin + (lmax - lmin) * Math.pow(R(), o.bias || 1));
    const a = az + (R() * 2 - 1) * o.half;
    // clumps: a few blades around each sample
    const per = o.per || 4;
    const x0 = cx + Math.sin(a) * d, z0 = cz - Math.cos(a) * d;
    const s0 = terrain.inland(x0, z0);
    if (s0 < (o.minInland ?? 4.5)) continue;
    if (o.mask && !o.mask(x0, z0)) continue;
    const cr = (o.clump || 0.06) * (1 + d * 0.02);
    for (let k = 0; k < per && made < o.count; k++) {
      const x = x0 + (R() * 2 - 1) * cr, z = z0 + (R() * 2 - 1) * cr;
      const y = terrain.height(x, z) - 0.02;
      const h = o.hmin + (o.hmax - o.hmin) * Math.pow(R(), 1.3);
      const w = Math.max(o.wmin + (o.wmax - o.wmin) * R(), d * (o.pxw || 0.0009));
      const isStem = o.stems ? 1 : 0;
      out.push(x, y, z, h, w, R() * Math.PI * 2, R(), R() * (o.lean ?? 0.6), R() * Math.PI * 2, isStem, Math.pow(R(), o.cpow || 1));
      made++;
    }
  }
  return made;
}

function makeInstanced(geo, m, arr) {
  const n = arr.length / 11;
  const g = geo.clone();
  const root = new Float32Array(n * 3), A = new Float32Array(n * 4), B = new Float32Array(n * 4);
  for (let i = 0; i < n; i++) {
    const o = i * 11;
    root.set([arr[o], arr[o + 1], arr[o + 2]], i * 3);
    A.set([arr[o + 3], arr[o + 4], arr[o + 5], arr[o + 6]], i * 4);
    B.set([arr[o + 7], arr[o + 8], arr[o + 9], arr[o + 10]], i * 4);
  }
  g.setAttribute('iRoot', new THREE.InstancedBufferAttribute(root, 3));
  g.setAttribute('iA', new THREE.InstancedBufferAttribute(A, 4));
  g.setAttribute('iB', new THREE.InstancedBufferAttribute(B, 4));
  g.instanceCount = n;
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  return mesh;
}

// one group per camera set-up; the film shows only the one for the current shot
export function buildGrass(scene, at) {
  const bladeG = bladeGeometry(), headG = headGeometry(), flowerG = flowerGeometry();
  // the head geometry's 4-component position: split into position (xyz) + aQ
  {
    const p4 = headG.attributes.position.array, n = p4.length / 4;
    const p3 = new Float32Array(n * 3), q = new Float32Array(n);
    for (let i = 0; i < n; i++) { p3[i * 3] = p4[i * 4]; p3[i * 3 + 1] = p4[i * 4 + 1]; p3[i * 3 + 2] = p4[i * 4 + 2]; q[i] = p4[i * 4 + 3]; }
    headG.setAttribute('position', new THREE.BufferAttribute(p3, 3));
    headG.setAttribute('aQ', new THREE.BufferAttribute(q, 1));
  }
  const bladeM = grassMaterial(), headM = headMaterial(), flowerM = flowerMaterial();
  headM.vertexShader = 'attribute float aQ;\n' + headM.vertexShader;
  const groups = {};
  const azOf = (c) => Math.atan2(c.fwd[0], -c.fwd[2]);
  const lh = K.lighthouse;
  const notTower = (x, z) => Math.hypot(x - lh[0], z - lh[2]) > 3.8;
  const setups = {
    s1: { t: 0.0, fields: [
      { dmin: 1.0, dmax: 4.5, count: 45000, half: 0.45, hmin: 0.25, hmax: 0.72, wmin: 0.003, wmax: 0.006, per: 3, seed: 11, lean: 0.35, pxw: 0.0007 },
      { dmin: 4, dmax: 45, count: 110000, half: 0.26, hmin: 0.25, hmax: 0.65, wmin: 0.004, wmax: 0.008, per: 6, seed: 12, clump: 0.15 },
      { dmin: 40, dmax: 160, count: 50000, half: 0.24, hmin: 0.3, hmax: 0.75, wmin: 0.01, wmax: 0.02, per: 8, seed: 13, clump: 0.3, minInland: 3.0, mask: notTower },
    ], stems: { dmin: 1.2, dmax: 5, count: 220, half: 0.4, hmin: 0.6, hmax: 0.95 }, flowers: { dmin: 1.2, dmax: 5, count: 50, half: 0.45 } },
    s3: { t: 4.4, fields: [
      { dmin: 0.8, dmax: 40, count: 90000, half: 0.7, hmin: 0.3, hmax: 0.8, wmin: 0.004, wmax: 0.009, per: 5, seed: 21, minInland: 3.0, mask: notTower, clump: 0.12 },
    ], stems: { dmin: 1.5, dmax: 15, count: 160, half: 0.6, hmin: 0.7, hmax: 1.0 }, flowers: { dmin: 1.5, dmax: 10, count: 60, half: 0.6 } },
    s4: { t: 6.4, fields: [
      { dmin: 2.0, dmax: 45, count: 170000, half: 0.24, hmin: 0.2, hmax: 0.65, wmin: 0.004, wmax: 0.009, per: 5, seed: 31, clump: 0.12 },
      { dmin: 40, dmax: 170, count: 60000, half: 0.2, hmin: 0.3, hmax: 0.75, wmin: 0.012, wmax: 0.022, per: 8, seed: 32, clump: 0.3, minInland: 3.5 },
      { dmin: 200, dmax: 300, count: 50000, half: 0.06, hmin: 0.35, hmax: 0.8, wmin: 0.05, wmax: 0.08, per: 8, seed: 33, clump: 0.4, minInland: 3.0, mask: notTower, azOff: 0.13 },
    ], stems: { dmin: 2.5, dmax: 25, count: 400, half: 0.22, hmin: 0.6, hmax: 0.95 }, flowers: { dmin: 2.5, dmax: 12, count: 120, half: 0.22 } },
    s5: { t: 9.0, fields: [
      { dmin: 0.5, dmax: 6, count: 80000, half: 0.45, hmin: 0.1, hmax: 0.35, wmin: 0.003, wmax: 0.006, per: 4, seed: 51, lean: 0.3, minInland: 5.0 },
      { dmin: 5, dmax: 45, count: 150000, half: 0.32, hmin: 0.15, hmax: 0.45, wmin: 0.004, wmax: 0.008, per: 6, seed: 52, clump: 0.12, lean: 0.35, minInland: 4.0 },
      { dmin: 40, dmax: 175, count: 70000, half: 0.3, hmin: 0.3, hmax: 0.65, wmin: 0.012, wmax: 0.02, per: 8, seed: 53, clump: 0.3, minInland: 3.0, mask: notTower, lean: 0.35 },
      { dmin: 0.7, dmax: 2.2, count: 1800, half: 0.4, hmin: 0.6, hmax: 1.0, wmin: 0.004, wmax: 0.007, per: 5, seed: 54, lean: 0.3, minInland: 5.5, pxw: 0.0004 },
    ], stems: { dmin: 1.0, dmax: 14, count: 300, half: 0.35, hmin: 0.4, hmax: 0.7 }, flowers: { dmin: 0.8, dmax: 12, count: 900, half: 0.4 } },
  };
  setups.s5.fields.forEach((f) => (f.cpow = 0.8));
  let total = 0;
  for (const [id, su] of Object.entries(setups)) {
    const v = at(su.t + 0.05);   // first frame of the shot (4.4 s etc. fall between frames)
    const cam = v.cam.pos, az = azOf(v.cam);
    const blades = [], stems = [], flowers = [];
    for (const f of su.fields) total += field(blades, { ...f, cam, az: az + (f.azOff || 0) });
    const so = su.stems;
    field(stems, { ...so, cam, az, wmin: 0.0018, wmax: 0.0028, per: 1, seed: 900 + total % 97, stems: true, lean: 0.35, pxw: 0.0003, mask: notTower });
    const fo = su.flowers;
    field(flowers, { ...fo, cam, az, hmin: 0.18, hmax: 0.45, wmin: 0.0015, wmax: 0.002, per: 1, seed: 700 + total % 89, stems: true, lean: 0.3, pxw: 0.0003, mask: notTower });
    const g = new THREE.Group();
    g.add(makeInstanced(bladeG, bladeM, blades));
    g.add(makeInstanced(bladeG, bladeM, stems));
    g.add(makeInstanced(headG, headM, stems));
    g.add(makeInstanced(bladeG, bladeM, flowers));
    g.add(makeInstanced(flowerG, flowerM, flowers));
    g.visible = false;
    scene.add(g);
    groups[id] = g;
    total += stems.length / 11 + flowers.length / 11;
  }
  groups.s6 = groups.s5;
  groups.total = total;
  return groups;
}
