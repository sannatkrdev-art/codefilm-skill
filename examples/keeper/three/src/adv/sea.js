// Ocean: a camera-centred polar grid displaced by a sum of Gerstner swells (heavy in the storm,
// calm at dawn), detail normals, Fresnel sky reflection, green translucent crests, foam, shore surf,
// the beam's gold pool, the dawn sun path and the boat lantern's glint.
import * as THREE from 'three';
import { U, COMMON, mat } from './common.js';

// swell set: direction (deg, three xz), wavelength (m), amplitude (m), steepness
const WAVES = [
  [-35, 68, 1.25, 0.4], [-10, 47, 0.9, 0.45], [-55, 33, 0.6, 0.55], [-25, 21, 0.38, 0.7],
  [5, 14, 0.24, 0.7], [-70, 9.5, 0.15, 0.7], [-40, 6.2, 0.09, 0.7], [-15, 4.1, 0.05, 0.6],
];
const WG = WAVES.map(([deg, L, A, Q], i) => {
  const a = (deg + 90) * Math.PI / 180;        // swells travel toward the land (+z three)
  return `{ vec2 D = vec2(${Math.cos(a).toFixed(4)}, ${Math.sin(a).toFixed(4)}); float k = ${(2 * Math.PI / L).toFixed(5)};
    float w = sqrt(9.81 * k); float A = ${A.toFixed(3)} * amp; float Q = ${Q.toFixed(2)};
    float ph = k * dot(D, p) - w * t + ${(i * 2.39996 % 6.2832).toFixed(4)};
    float c = cos(ph), s = sin(ph);
    off.xz += Q * A * D * c; off.y += A * s;
    dPdx += vec3(-Q * A * D.x * D.x * k * s, A * k * D.x * c, -Q * A * D.x * D.y * k * s);
    dPdz += vec3(-Q * A * D.x * D.y * k * s, A * k * D.y * c, -Q * A * D.y * D.y * k * s);
    crest += A * max(s, 0.0) * k * Q; }`;
}).join('\n');

// the same swells on the CPU (vertical part only) so the boat can ride them
export function seaHeight(x, z, t, amp) {
  let y = 0;
  WAVES.forEach(([deg, L, A], i) => {
    const a = (deg + 90) * Math.PI / 180, k = 2 * Math.PI / L, w = Math.sqrt(9.81 * k);
    const ph = k * (Math.cos(a) * x + Math.sin(a) * z) - w * t + (i * 2.39996 % 6.2832);
    y += A * amp * Math.sin(ph);
  });
  return y;
}

export const GERSTNER_GLSL = /* glsl */`
// returns displacement; outputs the surface normal and a crest/foam measure
vec3 gerstner(vec2 p, float t, float amp, out vec3 nrm, out float crest){
  vec3 off = vec3(0.0); vec3 dPdx = vec3(1.0, 0.0, 0.0); vec3 dPdz = vec3(0.0, 0.0, 1.0); crest = 0.0;
  ${WG}
  nrm = normalize(cross(dPdz, dPdx));
  return off;
}`;

export function buildSea(scene) {
  // polar grid around the camera, dense near, sparse far (rebuilt into place each frame by uniforms)
  const NR = 760, NA = 560;
  const r0 = 0.6, r1 = 9000;
  const pos = new Float32Array(NR * NA * 3);
  for (let j = 0; j < NR; j++) {
    const r = r0 * Math.pow(r1 / r0, j / (NR - 1));
    for (let i = 0; i < NA; i++) {
      const a = (i / (NA - 1) - 0.5) * 2 * Math.PI * 0.32;    // +-58 deg around the view azimuth
      pos.set([r, a, 0], (j * NA + i) * 3);
    }
  }
  const idx = new Uint32Array((NR - 1) * (NA - 1) * 6);
  let n = 0;
  for (let j = 0; j < NR - 1; j++) for (let i = 0; i < NA - 1; i++) {
    const a = j * NA + i, b = a + 1, c = a + NA, d = c + 1;
    idx[n++] = a; idx[n++] = b; idx[n++] = c; idx[n++] = b; idx[n++] = d; idx[n++] = c;   // faces up
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  const extra = { uViewAz: { value: 0 }, uFoamK: { value: 1 }, uGapGlint: { value: 1 }, uPoolDir: { value: new THREE.Vector3(0, -0.1, -1) }, uPoolK: { value: 1 } };
  const m = mat({
    uniforms: { ...U, ...extra },
    vertexShader: COMMON + GERSTNER_GLSL + /* glsl */`
      uniform float uViewAz;
      varying vec3 vP; varying vec3 vN; varying float vCrest; varying float vR; varying float vH;
      void main(){
        float r = position.x, a = position.y + uViewAz;
        vec2 p = uCamPos.xz + vec2(sin(a), -cos(a)) * r;
        float fade = 1.0 - smoothstep(150.0, 700.0, r);
        vec3 n; float crest;
        vec3 off = gerstner(p, uTime, uWave * fade, n, crest);
        // calm the water inside the shallows (the land texture knows where the shore is)
        vec3 P = vec3(p.x, 0.0, p.y) + off;
        vP = P; vN = n; vCrest = crest * fade; vR = r; vH = off.y;
        gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0);
      }`,
    fragmentShader: COMMON + /* glsl */`
      uniform float uFoamK, uGapGlint, uPoolK; uniform vec3 uPoolDir;
      varying vec3 vP; varying vec3 vN; varying float vCrest; varying float vR; varying float vH;
      void main(){
        vec3 P = vP; vec3 V = normalize(uCamPos - P);
        float dist = length(uCamPos - P);
        vec2 ter = terrainAt(P.xz);
        if (ter.x > P.y + 0.4) discard;                       // under the cliff
        // detail normals: wind ripples, fading with distance (they alias otherwise)
        float t = uTime;
        vec2 q = P.xz;
        float e = 0.12;
        float dfade = 1.0 - smoothstep(80.0, 900.0, dist);
        float rough = mix(0.35, 1.0, uWave * 0.6);
        vec2 w1 = q * 0.35 + vec2(t * 0.25, t * 0.6), w2 = q * 1.3 + vec2(-t * 0.7, t * 0.9), w3 = q * 4.0 + vec2(t * 1.6, -t * 1.1);
        float h0 = fbm2_3(w1) * 0.6 + vnoise2(w2) * 0.3 + vnoise2(w3) * 0.12 * dfade;
        float hx = fbm2_3(w1 + vec2(e * 0.35, 0.0)) * 0.6 + vnoise2(w2 + vec2(e * 1.3, 0.0)) * 0.3 + vnoise2(w3 + vec2(e * 4.0, 0.0)) * 0.12 * dfade;
        float hz = fbm2_3(w1 + vec2(0.0, e * 0.35)) * 0.6 + vnoise2(w2 + vec2(0.0, e * 1.3)) * 0.3 + vnoise2(w3 + vec2(0.0, e * 4.0)) * 0.12 * dfade;
        float rip = mix(0.25, 1.3, uWave) * (0.35 + 0.65 * dfade);
        vec3 N = normalize(vN + vec3(-(hx - h0) / e, 0.0, -(hz - h0) / e) * rip * 0.12);
        if (dot(N, V) < 0.02) N = normalize(N + V * (0.02 - dot(N, V)));
        // reflection
        vec3 R0 = reflect(-V, N);
        vec3 R = R0;
        R.y = max(R.y, 0.004) + mix(0.03, 0.02, uSkyBlend);
        float fres = 0.02 + 0.98 * pow(1.0 - max(dot(N, V), 0.0), 5.0);
        vec3 refl = skyColor(normalize(R), false) * mix(0.22, 0.7, uSkyBlend);
        // body: deep slate-teal, crests translucent green when lit from behind
        vec3 deep = mix(vec3(0.006, 0.016, 0.020), vec3(0.012, 0.030, 0.045), uSkyBlend);
        float crest = clamp(vH / max(uWave * 1.6, 0.2) * 0.5 + 0.5, 0.0, 1.0);
        vec3 back = mix(uKeyCol, vec3(0.8), 0.3) * pow(max(dot(-V, uKeyDir), 0.0), 2.0);
        vec3 sss = vec3(0.006, 0.03, 0.028) * smoothstep(0.6, 1.0, crest) * (0.3 + back * 0.5) * (0.3 + uWave) * (1.0 - uSkyBlend * 0.5);
        vec3 body = deep * (uAmbTop + uAmbBot) * 1.5 + sss;
        vec3 col = mix(body, refl, fres);
        // the sun path / dusk glints: sharp specular from the key light, broken into streaks
        float brk = smoothstep(-0.1, 0.5, fbm2_3(vec2(P.x * 0.06, P.z * 0.5) + vec2(t * 0.2, t * 0.7)));
        vec3 H = normalize(uKeyDir + V);
        float sp = pow(max(dot(N, H), 0.0), mix(mix(1500.0, 120.0, smoothstep(40.0, 1500.0, dist)), 400.0, uWave));
        col += uKeyCol * cloudShadow(P) * sp * mix(1.0, 30.0, uSkyBlend) * mix(1.0, 0.4 + 1.2 * brk, uSkyBlend);
        // broad sheen under the sun
        col += uKeyCol * cloudShadow(P) * pow(max(dot(R0, uKeyDir), 0.0), 400.0) * 1.6 * uSkyBlend * (0.25 + 1.2 * brk);
        col += uKeyCol * cloudShadow(P) * pow(max(dot(R0, uKeyDir), 0.0), 40.0) * 0.08 * uSkyBlend;
        // storm sparkle: tiny glints of the bright gap on the chop
        // glitter path from the gold-rose gap: broken by the chop
        vec3 gd = normalize(uGapDir + vec3(0.0, 0.02, 0.0));
        float gg = pow(max(dot(R0, gd), 0.0), 350.0) * 1.0 + pow(max(dot(R0, gd), 0.0), 2500.0) * 5.0;
        col += vec3(1.0, 0.62, 0.42) * gg * (1.0 - uSkyBlend) * uGapGlint;
        // beam pool: gold glitter and scattering where the beam lands
        if (uBeamK > 0.001) {
          vec3 Lb; vec3 rb = beamLight(P, Lb);
          vec3 Hb = normalize(Lb + V);
          col += rb * (pow(max(dot(N, Hb), 0.0), 300.0) * 6.0 + 0.03 + 0.10 * fres);
          // pool: the linked wide spot aimed at the water (16 deg, soft)
          vec3 lp = normalize(P - uLampPos);
          float pc = dot(lp, uPoolDir);
          float pool = smoothstep(cos(0.16), cos(0.03), pc) * uBeamK;
          float gl = pow(max(dot(N, Hb), 0.0), 60.0);
          col += vec3(1.0, 0.5, 0.16) * pool * (0.05 + 0.9 * gl + 0.35 * fres) * uPoolK;
        }
        // boat lantern glint
        if (uBoatLampK > 0.0) {
          vec3 Ll = uBoatLamp - P; float dl = length(Ll); Ll /= max(dl, 1e-3);
          vec3 Hl = normalize(Ll + V);
          col += vec3(1.0, 0.5, 0.15) * uBoatLampK * pow(max(dot(N, Hl), 0.0), 400.0) * 3000.0 / (dl * dl + 50.0);
        }
        // flash on the water
        col += uFlash * vec3(0.5, 0.55, 0.75) * (fres * 1.5 + 0.04);
        // foam: whitecaps on the steep crests + surf at the cliff foot
        float fn = fbm2(P.xz * 0.35 + vec2(t * 0.3, t * 0.5));
        float lace = vnoise2(P.xz * 2.2 + t * 0.4);
        float cap = smoothstep(0.7, 1.1, vCrest * 1.6 + fn * 0.5) * smoothstep(0.3, 0.9, uWave) * smoothstep(0.1, 0.6, lace);
        float shore = smoothstep(-14.0, -1.0, ter.y) * (0.6 + 0.4 * fn);
        // wind streaks of old foam on the storm sea, stretched downwind
        vec2 wd = normalize(uWindDir); vec2 sq = vec2(dot(P.xz, wd), dot(P.xz, vec2(-wd.y, wd.x)));
        float streak = smoothstep(0.25, 0.6, fbm2(sq * vec2(0.03, 0.45) + vec2(t * 0.4, 0.0))) * smoothstep(0.4, 1.0, uWave) * 0.35;
        cap = max(cap, streak * (0.5 + 0.5 * lace));
        float foam = clamp(cap * (0.55 + 0.45 * lace) + shore * smoothstep(-0.2, 0.6, lace + fn), 0.0, 1.0);
        foam *= 1.0 - smoothstep(400.0, 1500.0, dist) * 0.7;
        vec3 foamCol = vec3(0.75, 0.78, 0.80) * (uAmbTop * 1.3 + uKeyCol * 0.25 * cloudShadow(P)) + uFlash * 0.5;
        if (uBeamK > 0.001) { vec3 Lb; foamCol += beamLight(P, Lb) * 0.6; }
        col = mix(col, foamCol * 0.6, foam * 0.5 * uFoamK);
        gl_FragColor = vec4(applyFog(col, P), 1.0);
      }`,
  });
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  scene.add(mesh);
  mesh.extra = extra;
  return mesh;
}
