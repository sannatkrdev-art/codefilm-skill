// The example world: a grass hill at golden hour, far ridges in haze, a painted sky with drifting cloud,
// a low sun, a few birds. Shared uniforms (U) drive every material, so one update per frame moves it all.
// Replace this file with your own world; keep the pattern (uniforms in, pure functions of t).
import * as THREE from 'three';
import { HASH } from './glsl.js';

const v3 = (x = 0, y = 0, z = 0) => ({ value: new THREE.Vector3(x, y, z) });
const f = (x = 0) => ({ value: x });

export const U = {
  uTime: f(), uWindT: f(), uGust: f(1), uCloudT: f(),
  uSunDir: v3(0, 0.1, -1), uSunCol: v3(2.2, 1.45, 0.8), uAmbTop: v3(0.28, 0.32, 0.45), uAmbBot: v3(0.12, 0.09, 0.07),
  uCamPos: v3(), uFogD: f(0.0016), uMistK: f(0.35),
  uWindDir: { value: new THREE.Vector2(0.8, -0.6).normalize() },
};

// ------------------------------------------------------------------------------- GLSL
export const NOISE_GLSL = HASH + /* glsl */`
float vnoise2(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash21(i), hash21(i + vec2(1, 0)), u.x), mix(hash21(i + vec2(0, 1)), hash21(i + vec2(1, 1)), u.x), u.y) * 2.0 - 1.0; }
float fbm2(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 5; i++){ s += a * vnoise2(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= 0.5; } return s; }
float fbm2_3(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 3; i++){ s += a * vnoise2(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= 0.5; } return s; }
`;

export const UNIFORMS_GLSL = /* glsl */`
uniform float uTime, uWindT, uGust, uCloudT, uFogD, uMistK;
uniform vec3 uSunDir, uSunCol, uAmbTop, uAmbBot, uCamPos;
uniform vec2 uWindDir;
`;

// sky: peach horizon, blue-violet zenith, warm glow round a low sun, broken cloud lit from below
export const SKY_GLSL = /* glsl */`
vec3 skyColor(vec3 d, bool withSun){
  float h = max(d.y, 0.0);
  float sunC = max(dot(normalize(d + vec3(0.0, 1e-4, 0.0)), uSunDir), 0.0);
  vec3 zen = vec3(0.10, 0.17, 0.40), mid = vec3(0.42, 0.38, 0.55), hor = vec3(1.0, 0.60, 0.38);
  vec3 col = mix(hor, mid, smoothstep(0.0, 0.16, h));
  col = mix(col, zen, smoothstep(0.06, 0.5, h));
  col += vec3(1.1, 0.55, 0.22) * pow(sunC, 8.0) * 0.55 + vec3(1.6, 0.9, 0.45) * pow(sunC, 120.0) * 0.6;
  // clouds on a deck: two octave groups, streaked along the wind, drifting with uCloudT
  vec2 p = d.xz / (h + 0.08);
  vec2 q = p * vec2(0.45, 0.9) + vec2(0.6, 0.2) * uCloudT;
  float n = fbm2(q + fbm2_3(q * 0.5 + 3.1) * 0.9) + fbm2(q * 3.2 + 7.0) * 0.3;
  float dens = smoothstep(0.08, 0.5, n) * smoothstep(0.0, 0.07, d.y) * (1.0 - smoothstep(0.35, 0.8, h));
  float edge = smoothstep(0.08, 0.25, n) - smoothstep(0.25, 0.55, n);           // thin lit rims
  vec3 body = mix(vec3(0.36, 0.30, 0.42), vec3(0.22, 0.22, 0.34), smoothstep(0.05, 0.4, h));
  vec3 lit = vec3(1.4, 0.75, 0.42) * (0.35 + 1.4 * pow(sunC, 6.0));
  vec3 cloud = body + lit * (edge * 0.9 + 0.12);
  col = mix(col, cloud, dens * 0.85);
  if (withSun) col += vec3(24.0, 16.0, 8.0) * smoothstep(0.99975, 0.99988, sunC) * (1.0 - 0.7 * dens);
  if (d.y < 0.0) col = mix(col, hor * 0.55, smoothstep(0.0, -0.04, d.y));
  return col;
}
`;

// light: sky ambient (top/bottom), the low sun, thin translucency for grass
export const LIGHT_GLSL = /* glsl */`
vec3 shade(vec3 P, vec3 N, vec3 V, vec3 alb, float rough, float spec, float trans, float ao){
  vec3 col = alb * mix(uAmbBot, uAmbTop, 0.5 + 0.5 * N.y) * ao;
  vec3 L = uSunDir;
  float ndl = dot(N, L);
  col += alb * uSunCol * max(ndl, 0.0);
  col += alb * uSunCol * trans * (pow(max(dot(-V, L), 0.0), 4.0) * 1.4 + max(-ndl, 0.0) * 0.4);   // backlit leaves glow
  vec3 Hh = normalize(L + V);
  float sh = mix(600.0, 8.0, rough);
  col += uSunCol * spec * pow(max(dot(N, Hh), 0.0), sh) * (sh + 8.0) / 25.0 * step(0.0, ndl);
  return col;
}
// aerial perspective toward the horizon sky colour in that direction, plus low valley mist
vec3 applyFog(vec3 col, vec3 P){
  vec3 dv = P - uCamPos; float dist = length(dv);
  vec3 d = dv / max(dist, 1e-4);
  float fogK = 1.0 - exp(-dist * uFogD);
  float mist = uMistK * (1.0 - exp(-dist * 0.004)) * exp(-max(P.y + 12.0, 0.0) / 6.0);
  vec3 fd = normalize(vec3(d.x, max(d.y, 0.0) * 0.3 + 0.015, d.z));
  float toSun = pow(max(dot(fd, uSunDir), 0.0), 4.0);
  vec3 fc = skyColor(fd, false) * mix(0.62, 0.95, toSun);                 // haze is brighter toward the sun
  return mix(col, fc, clamp(fogK + mist, 0.0, 1.0));
}
`;

export const COMMON = NOISE_GLSL + UNIFORMS_GLSL + SKY_GLSL + LIGHT_GLSL;
const mat = (opts) => new THREE.ShaderMaterial({ uniforms: U, ...opts });

// ------------------------------------------------------------------------------- terrain (CPU)
function h2(x, y) { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); }
function vn2(x, y) {
  const ix = Math.floor(x), iy = Math.floor(y), fx = x - ix, fy = y - iy;
  const ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy);
  const a = h2(ix, iy), b = h2(ix + 1, iy), c = h2(ix, iy + 1), d = h2(ix + 1, iy + 1);
  return ((a + (b - a) * ux) * (1 - uy) + (c + (d - c) * ux) * uy) * 2 - 1;
}
export function fbm(x, y, o = 4) { let s = 0, a = 0.5; for (let i = 0; i < o; i++) { s += a * vn2(x, y); const nx = 1.6 * x - 1.2 * y, ny = 1.2 * x + 1.6 * y; x = nx; y = ny; a *= 0.5; } return s; }
const smooth = (a, b, x) => { const t = Math.min(Math.max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t); };

// ground height (metres) at (x, z): a crest under the camera that falls away into a valley toward -z
export function height(x, z) {
  const crest = 6.0 * Math.exp(-((x - 3) ** 2) / (2 * 60 * 60) - ((z - 2) ** 2) / (2 * 26 * 26));
  const fall = -14.0 * smooth(10, 220, -z);
  const roll = fbm(x * 0.018, z * 0.018) * 5.0 + fbm(x * 0.15, z * 0.15, 3) * 0.35;
  return crest + fall + roll * smooth(0, 30, Math.hypot(x, z) + 8);
}

// ------------------------------------------------------------------------------- sky
export function buildSky(scene) {
  const m = mat({
    side: THREE.BackSide, depthWrite: false,
    vertexShader: `varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix * viewMatrix * modelMatrix * vec4(position, 1.0); }`,
    fragmentShader: COMMON + `varying vec3 vD; void main(){ gl_FragColor = vec4(skyColor(normalize(vD), true), 1.0); }`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(9000, 96, 48), m);
  mesh.renderOrder = -10; mesh.frustumCulled = false;
  scene.add(mesh);
  return mesh;
}

// ------------------------------------------------------------------------------- land
const LAND_FRAG = COMMON + /* glsl */`
varying vec3 vP; varying vec3 vN;
void main(){
  vec3 N = normalize(vN), V = normalize(uCamPos - vP);
  float n = fbm2(vP.xz * 0.08), n2 = fbm2(vP.xz * 0.9);
  vec3 turf = mix(vec3(0.05, 0.09, 0.025), vec3(0.13, 0.15, 0.04), smoothstep(-0.3, 0.4, n));
  turf = mix(turf, vec3(0.30, 0.24, 0.11), smoothstep(0.25, 0.6, n2) * 0.45);          // dry straw patches
  turf *= 0.75 + 0.35 * smoothstep(-0.5, 0.5, fbm2(vP.xz * 3.0));
  float steep = 1.0 - N.y;
  turf = mix(turf, vec3(0.20, 0.17, 0.13), smoothstep(0.25, 0.5, steep));             // bare earth on steep banks
#ifdef RIDGE
  turf = vec3(0.045, 0.05, 0.06) * (0.8 + 0.4 * n);                                   // far hills: dark, cool
#endif
  vec3 col = shade(vP, N, V, turf, 0.85, 0.05, 0.0, 1.0);
  gl_FragColor = vec4(applyFog(col, vP), 1.0);
}`;
const LAND_VERT = `varying vec3 vP; varying vec3 vN;
void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vP = w.xyz; vN = normalize(mat3(modelMatrix) * normal); gl_Position = projectionMatrix * viewMatrix * w; }`;

export function buildLand(scene) {
  // a grid that is dense near the camera and coarse far away (u -> u^2 spacing)
  const nx = 420, nz = 320;
  const xs = [], zs = [];
  for (let i = 0; i < nx; i++) { const u = -1 + 2 * i / (nx - 1); xs.push(Math.sign(u) * u * u * 900); }
  for (let j = 0; j < nz; j++) { const v = j / (nz - 1); zs.push(40 - 1100 * v * v); }
  const pos = new Float32Array(nx * nz * 3);
  for (let j = 0; j < nz; j++) for (let i = 0; i < nx; i++) {
    const k = (j * nx + i) * 3;
    pos[k] = xs[i]; pos[k + 1] = height(xs[i], zs[j]); pos[k + 2] = zs[j];
  }
  const idx = [];
  for (let j = 0; j < nz - 1; j++) for (let i = 0; i < nx - 1; i++) {
    const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
    idx.push(a, b, c, b, d, c);           // counter-clockwise seen from above: normals point up
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  const mesh = new THREE.Mesh(g, mat({ vertexShader: LAND_VERT, fragmentShader: LAND_FRAG }));
  mesh.frustumCulled = false;
  scene.add(mesh);
  return mesh;
}

// far ridges: three layers at growing distance; the fog turns each one paler (depth you can read)
export function buildRidges(scene) {
  const layers = [[320, 40, 0.004, 1], [700, 85, 0.0022, 2], [1500, 170, 0.0012, 3]];
  const m = mat({ vertexShader: LAND_VERT, fragmentShader: LAND_FRAG, side: THREE.DoubleSide, defines: { RIDGE: 1 } });
  for (const [D, Hh, sc, seed] of layers) {
    const n = 400, pos = [], idx = [];
    for (let i = 0; i < n; i++) {
      const x = -3500 + 7000 * i / (n - 1);
      const top = Hh * (0.4 + 0.6 * (fbm(x * sc + seed * 17, seed * 3.1, 6) * 0.5 + 0.5) + 0.06 * fbm(x * sc * 9, seed, 3)) - 12;
      const z = -D + fbm(x * sc * 0.7, seed * 9.7, 3) * D * 0.15;
      pos.push(x, -40, z + 30, x, top * 0.6, z + 10, x, top, z);
    }
    for (let i = 0; i < n - 1; i++) for (let r = 0; r < 2; r++) {
      const a = i * 3 + r, b = a + 1, c = a + 3, d = c + 1;
      idx.push(a, c, b, b, c, d);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setIndex(idx);
    g.computeVertexNormals();
    const mesh = new THREE.Mesh(g, m);
    mesh.frustumCulled = false;
    scene.add(mesh);
  }
}

// ------------------------------------------------------------------------------- grass
// instanced curved blades; the bend is lean + travelling gusts + a small tip whip, all functions of uWindT
const BLADE_GLSL = /* glsl */`
attribute vec3 iRoot; attribute vec4 iA; attribute vec4 iB;    // iA: height, width, facing, seed   iB: lean, lean angle, -, colour
float windAmp(vec2 wp, float seed){
  float gust = smoothstep(0.25, 0.85, fbm2_3(wp * 0.07 - uWindDir * uWindT * 0.5) * 0.5 + 0.5);
  float whip = sin(uWindT * (3.5 + 2.0 * seed) + seed * 40.0 + dot(wp, vec2(0.9, 0.6)) * 1.7) * 0.5;
  return uGust * (0.05 + 0.35 * gust + whip * 0.06);
}
vec3 bladePoint(float v, out vec3 T, out vec3 side){
  float h = iA.x, seed = iA.w;
  vec2 bend = vec2(cos(iB.y), sin(iB.y)) * iB.x + uWindDir * windAmp(iRoot.xz, seed);
  float th = clamp(length(bend), 0.0, 1.4);
  vec2 bd = length(bend) > 1e-4 ? bend / length(bend) : vec2(1.0, 0.0);      // guard: never normalise zero
  float a = th * v, x, y;
  if (th > 1e-3) { x = h * (1.0 - cos(a)) / th; y = h * sin(a) / th; } else { x = 0.0; y = h * v; }
  T = normalize(vec3(bd.x * sin(a), cos(a), bd.y * sin(a)));
  float fa = iA.z + seed * 1.5 * v;
  side = vec3(-sin(fa), 0.0, cos(fa));
  side = side - T * dot(side, T);
  side = length(side) > 1e-4 ? normalize(side) : vec3(1.0, 0.0, 0.0);
  return iRoot + vec3(bd.x * x, y, bd.y * x);
}
`;

export function buildGrass(scene, { count = 160000, center = [0, 0], rMin = 0.5, rNear = 4, nearFrac = 0.3, rMax = 55, hMin = 0.12, hMax = 0.4, seed = 7 } = {}) {
  const SEG = 6;
  const v = [], idx = [];
  for (let i = 0; i <= SEG; i++) {
    const t = Math.pow(i / SEG, 0.85);
    v.push(t, -1, 0, t, 1, 0);
    if (i < SEG) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  }
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
  g.setIndex(idx);
  // deterministic random (same film every run)
  let s = seed >>> 0;
  const R = () => { s = (s + 0x6D2B79F5) >>> 0; let t = s; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  const per = 9, nc = Math.floor(count / per);
  const root = new Float32Array(nc * per * 3), A = new Float32Array(nc * per * 4), B = new Float32Array(nc * per * 4);
  let n = 0;
  for (let c = 0; c < nc; c++) {
    // a dense even disc near the centre, then log-uniform distance (even density on screen far away)
    const r = R() < nearFrac ? Math.max(rMin, rNear * Math.sqrt(R())) : rNear * Math.pow(rMax / rNear, R());
    const ang = R() * Math.PI * 2;
    const cx = center[0] + Math.cos(ang) * r, cz = center[1] + Math.sin(ang) * r;
    const ch = (hMin + (hMax - hMin) * R()) * (1 + 0.8 * Math.pow(R(), 6));     // a few tall clumps
    const kind = R();
    const cr = 0.07 + 0.006 * r;
    for (let k = 0; k < per; k++) {
      const a = R() * Math.PI * 2, rr = cr * Math.sqrt(R());
      const x = cx + Math.cos(a) * rr, z = cz + Math.sin(a) * rr;
      root.set([x, height(x, z) - 0.02, z], n * 3);
      A.set([ch * (0.55 + 0.55 * R()), (0.0025 + 0.004 * R()) * (1 + 0.012 * r), R() * 6.283, R()], n * 4);
      B.set([0.08 + 0.22 * R(), 0.9 + 0.6 * (R() - 0.5), 0, Math.min(1, kind * 0.8 + R() * 0.2)], n * 4);
      n++;
    }
  }
  g.setAttribute('iRoot', new THREE.InstancedBufferAttribute(root, 3));
  g.setAttribute('iA', new THREE.InstancedBufferAttribute(A, 4));
  g.setAttribute('iB', new THREE.InstancedBufferAttribute(B, 4));
  g.instanceCount = n;
  const m = mat({
    side: THREE.DoubleSide,
    vertexShader: COMMON + BLADE_GLSL + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying vec2 vUV; varying vec4 vA; varying vec4 vB; varying float vClump;
      void main(){
        vClump = fbm2_3(iRoot.xz * 0.3) * 0.5 + 0.5;
        float v = position.x, s = position.y;
        vec3 T, side; vec3 C = bladePoint(v, T, side);
        float w = iA.y * (1.0 - pow(v, 2.2)) * (0.8 + 0.35 * sin(v * 3.1416));
        vec3 N = normalize(cross(side, T));
        vec3 P = C + side * s * w + N * (abs(s) * w * 0.25);
        vP = P; vN = normalize(N - side * s * 0.55); vUV = vec2(v, s); vA = iA; vB = iB;
        gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0);
      }`,
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying vec2 vUV; varying vec4 vA; varying vec4 vB; varying float vClump;
      void main(){
        vec3 V = normalize(uCamPos - vP);
        vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N;
        float seed = vA.w, cv = vB.w, v = vUV.x;
        vec3 g0 = vec3(0.03, 0.07, 0.02), g1 = vec3(0.08, 0.16, 0.03), g2 = vec3(0.21, 0.26, 0.05), st = vec3(0.52, 0.40, 0.17);
        vec3 alb = mix(g0, g1, smoothstep(0.0, 0.45, cv));
        alb = mix(alb, g2, smoothstep(0.45, 0.8, cv));
        alb = mix(alb, st, smoothstep(0.82, 0.97, cv));
        alb = mix(alb, st, smoothstep(0.6, 1.0, v) * 0.35 * step(0.5, fract(seed * 7.7)));     // dry tips
        alb *= (0.8 + 0.4 * fract(seed * 13.1)) * (0.45 + 0.9 * vClump);
        float ao = mix(0.25, 1.0, smoothstep(0.0, 0.6, v));
        float far = exp(-length(uCamPos - vP) / 25.0);                                     // no sparkle on far, thin blades
        vec3 col = shade(vP, N, V, alb, 0.5, 0.25 * far, 0.8, ao);
        gl_FragColor = vec4(applyFog(col, vP), 1.0);
      }`,
  });
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  scene.add(mesh);
  return { mesh, total: n };
}

// ------------------------------------------------------------------------------- birds
// a few small dark Vs far out; position and wing beat are pure functions of t
export function buildBirds(scene, n = 5) {
  const birds = [];
  const m = new THREE.MeshBasicMaterial({ color: 0x241c1c, side: THREE.DoubleSide, fog: false });
  for (let k = 0; k < n; k++) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(18), 3));
    const mesh = new THREE.Mesh(g, m);
    mesh.frustumCulled = false;
    scene.add(mesh);
    birds.push({ mesh, g, p0: [-60 + 35 * k + 9 * Math.sin(k * 7.1), 38 + 7 * Math.sin(k * 3.3), -160 - 40 * Math.cos(k * 1.7)], ph: k * 1.37 });
  }
  return {
    update(t) {
      for (const b of birds) {
        const x = b.p0[0] + 4.0 * t, y = b.p0[1] + 0.8 * Math.sin(t * 0.7 + b.ph), z = b.p0[2] + 1.5 * t;
        const span = 0.9, flap = Math.sin(t * 7.0 + b.ph * 3.0) * 0.45;
        const P = b.g.attributes.position.array;
        const pts = [[-span, flap, 0], [0, 0, 0.12], [0, 0, -0.12], [span, flap, 0], [0, 0, 0.12], [0, 0, -0.12]];
        pts.forEach((q, i) => { P[i * 3] = x + q[0]; P[i * 3 + 1] = y + q[1]; P[i * 3 + 2] = z + q[2]; });
        b.g.attributes.position.needsUpdate = true;
      }
    },
  };
}
