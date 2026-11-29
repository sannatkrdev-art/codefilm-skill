// Shared uniforms + GLSL for the advanced version: noise, sky (storm -> dawn), lighting, aerial fog.
// Every material reads the same uniform objects, so one update per frame drives the whole world.
import * as THREE from 'three';
import { HASH, SNOISE } from './glsl.js';

const v3 = (x = 0, y = 0, z = 0) => ({ value: new THREE.Vector3(x, y, z) });
const f = (x = 0) => ({ value: x });

export const U = {
  uTime: f(), uWindT: f(), uGust: f(1), uWave: f(1), uRain: f(1),
  uSkyBlend: f(), uStormDrift: f(), uDawnDrift: f(), uFlash: f(),
  uSunDir: v3(0, 0.07, -1), uGapDir: v3(0, 0.06, -1), uLtDir: v3(0, 0.16, -1), uFlashDir: v3(0, 0.8, -0.5),
  uCamPos: v3(), uKeyDir: v3(0, 0.1, -1), uKeyCol: v3(1, 1, 1), uAmbTop: v3(), uAmbBot: v3(),
  uLampPos: v3(), uBeamDir: v3(0, 0, -1), uBeamK: f(), uBeamCos: f(0.995), uLampK: f(), uLens: f(),
  uPoolPos: v3(), uSunK: f(), uFillK: f(), uShadowBnd: f(-1e5), uShadowOn: f(0),
  uFogD: f(0.001), uMistK: f(0), uWet: f(1), uBoatLamp: v3(), uBoatLampK: f(),
  uWindDir: { value: new THREE.Vector2(-0.78, -0.62) }, uFill2Dir: v3(0, 0.5, 1), uFill2Col: v3(),
  uTerrain: { value: null }, uTerrainBox: { value: new THREE.Vector4() },  // x0, z0(three), sizeX, sizeZ
};

export const NOISE_GLSL = HASH + /* glsl */`
float vnoise2(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash21(i), hash21(i + vec2(1, 0)), u.x), mix(hash21(i + vec2(0, 1)), hash21(i + vec2(1, 1)), u.x), u.y) * 2.0 - 1.0; }
float vnoise3(vec3 p){ vec3 i = floor(p), f = fract(p); vec3 u = f * f * (3.0 - 2.0 * f);
  float a = mix(mix(hash31(i), hash31(i + vec3(1,0,0)), u.x), mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), u.x), u.y);
  float b = mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), u.x), mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), u.x), u.y);
  return mix(a, b, u.z) * 2.0 - 1.0; }
float fbm2(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 5; i++){ s += a * vnoise2(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= 0.5; } return s; }
float fbm2_3(vec2 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 3; i++){ s += a * vnoise2(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= 0.5; } return s; }
float fbm3(vec3 p){ float s = 0.0, a = 0.5; for (int i = 0; i < 4; i++){ s += a * vnoise3(p); p = p * 2.03 + vec3(1.7, 9.2, 3.1); a *= 0.5; } return s; }
`;

export const UNIFORMS_GLSL = /* glsl */`
uniform float uTime, uWindT, uGust, uWave, uRain, uSkyBlend, uStormDrift, uDawnDrift, uFlash;
uniform vec3 uSunDir, uGapDir, uLtDir, uFlashDir, uCamPos, uKeyDir, uKeyCol, uAmbTop, uAmbBot;
uniform vec3 uLampPos, uBeamDir, uPoolPos, uBoatLamp;
uniform float uBeamK, uBeamCos, uLampK, uLens, uSunK, uFillK, uShadowBnd, uShadowOn, uFogD, uMistK, uWet, uBoatLampK;
uniform vec2 uWindDir; uniform vec3 uFill2Dir, uFill2Col;
uniform sampler2D uTerrain; uniform vec4 uTerrainBox;
vec2 terrainAt(vec2 xz){ vec2 uv = (xz - uTerrainBox.xy) / uTerrainBox.zw; return texture2D(uTerrain, uv).rg; }  // height, inland
`;

// ------------------------------------------------------------------------------- sky
// One sky that morphs: storm (indigo deck, torn gold-rose gap on the horizon, lightning inside the
// clouds) -> dawn (peach horizon, blue zenith, gold-lit broken cloud, sun disc). The clouds tear open
// as uSkyBlend rises instead of cross-fading.
export const SKY_GLSL = /* glsl */`
vec2 safeDir2(vec2 v){ float l = length(v); return l > 1e-5 ? v / l : vec2(0.0, -1.0); }
float azDist(vec3 d, vec3 ref){ return acos(clamp(dot(safeDir2(d.xz), safeDir2(ref.xz)), -1.0, 1.0)); }
float cloudDensity(vec3 d, float cov, out float thin){
  float el = max(d.y, 0.0);
  vec2 p = d.xz / (el + 0.06);                       // project onto the cloud deck
  vec2 drift = vec2(-0.7, -1.0) * (uStormDrift * 26.0) + vec2(-0.6, -0.3) * (uDawnDrift * 18.0);
  vec2 q = p * vec2(0.55, 0.9) + drift;             // streaks stretched along the wind
  float warp = fbm2_3(q * 0.5 + 3.1);
  float n = fbm2(q + warp * 0.9);
  float n2 = fbm2(q * 3.1 + 7.0 + drift * 0.6) * 0.35;
  float dens = smoothstep(cov - 0.18, cov + 0.22, n + n2);
  thin = smoothstep(cov - 0.18, cov + 0.05, n + n2) - smoothstep(cov + 0.05, cov + 0.3, n + n2);
  return dens * smoothstep(-0.01, 0.06, d.y);
}
vec3 skyColor(vec3 d, bool withSun){
  float b = uSkyBlend;
  float el = clamp(d.y, -0.2, 1.0), h = max(el, 0.0);
  // --- storm base
  vec3 sZen = vec3(0.014, 0.012, 0.036), sHor = vec3(0.055, 0.046, 0.095);
  vec3 storm = mix(sHor, sZen, pow(h, 0.42));
  float gAz = azDist(d, uGapDir);
  float gap = exp(-gAz * gAz / 0.09) * exp(-pow((el - 0.03) / 0.06, 2.0));
  vec3 gapCol = mix(vec3(0.30, 0.20, 0.20), vec3(1.05, 0.58, 0.48), smoothstep(0.0, 0.07, el));
  // --- dawn base
  float sAz = azDist(d, uSunDir);
  float sunC = max(dot(normalize(d + vec3(0.0, 1e-4, 0.0)), uSunDir), 0.0);
  vec3 dZen = vec3(0.13, 0.25, 0.55), dMid = vec3(0.50, 0.45, 0.58), dHor = vec3(1.0, 0.62, 0.40);
  vec3 dawn = mix(dHor, dMid, smoothstep(0.0, 0.18, h));
  dawn = mix(dawn, dZen, smoothstep(0.05, 0.3, h));
  dawn += vec3(1.1, 0.6, 0.28) * pow(sunC, 6.0) * 0.3 + vec3(2.0, 1.2, 0.6) * pow(sunC, 300.0) * 0.8;
  vec3 base = mix(storm + gapCol * gap * 0.55, dawn, b);
  // --- clouds
  float cov = mix(0.02, 0.34, b);                  // storm: nearly overcast; dawn: broken
  float thin;
  float dens = cloudDensity(d, cov, thin);
  // storm cloud: dark slate, lit rims toward the gap, rose underside near the gap
  vec3 sCloud = vec3(0.040, 0.036, 0.068) + vec3(0.09, 0.07, 0.13) * (1.0 - dens) * smoothstep(0.0, 0.5, h);
  sCloud += gapCol * gap * (1.3 * thin + 0.08) * 1.0;
  // lightning: light the cloud deck from inside around the strike
  float lt = max(dot(normalize(d + vec3(0.0, 1e-4, 0.0)), uLtDir), 0.0);
  float ltGlow = pow(lt, 6.0) * 0.9 + pow(lt, 1.5) * 0.12;
  sCloud += uFlash * vec3(0.65, 0.70, 1.0) * ltGlow * (0.25 + 0.7 * dens);
  storm += uFlash * vec3(0.5, 0.55, 0.8) * ltGlow * 0.2;
  // dawn cloud: lavender-grey bodies, gold rims, glowing near the sun
  vec3 dCloud = mix(vec3(0.40, 0.30, 0.36), vec3(1.5, 0.85, 0.40), 0.3 + 0.7 * thin);
  dCloud += vec3(1.3, 0.75, 0.38) * pow(sunC, 8.0) * (0.3 + thin);
  dCloud = mix(dCloud, dCloud * vec3(0.85, 0.8, 0.9), smoothstep(0.2, 0.6, h));
  vec3 cloud = mix(sCloud, dCloud, b);
  vec3 col = mix(base, cloud, dens * mix(0.97, 0.8, b));
  // sun disc (dawn), under thin cloud only
  if (withSun) {
    float disc = smoothstep(0.99985, 0.99992, sunC);
    col += vec3(20.0, 15.0, 9.0) * disc * b * (1.0 - 0.5 * dens);
  }
  // below the horizon: the haze colour of the horizon in that direction
  if (d.y < 0.0) col = mix(col, base * 0.6, smoothstep(0.0, -0.05, d.y));
  return col;
}
`;

// ------------------------------------------------------------------------------- lighting
export const LIGHT_GLSL = /* glsl */`
float cloudShadow(vec3 P){
  if (uShadowOn < 0.5) return 1.0;
  vec2 hd = safeDir2(uSunDir.xz);
  float e = dot(P.xz - uCamPos.xz, hd);
  return smoothstep(uShadowBnd - 25.0, uShadowBnd + 25.0, e);
}
// the beam as a spot light: returns its radiance arriving at P (already masked by the cone)
vec3 beamLight(vec3 P, out vec3 L){
  vec3 lv = uLampPos - P; float d = max(length(lv), 1e-3); L = lv / d;
  float c = dot(-L, uBeamDir);
  float cone = smoothstep(uBeamCos, mix(uBeamCos, 1.0, 0.55), c);
  float wide = smoothstep(uBeamCos - 0.02, 1.0, c) * 0.12;    // soft skirt
  return vec3(1.0, 0.55, 0.18) * uBeamK * (cone + wide) * 9000.0 / (d * d + 400.0);
}
vec3 pointLight(vec3 P, vec3 pos, float k, vec3 col, float r, out vec3 L){
  vec3 lv = pos - P; float d = max(length(lv), 1e-3); L = lv / d;
  return col * k * r * r / (d * d + r * r * 0.1);
}
// alb: albedo, rough 0..1, spec: specular weight, trans: thin translucency (grass)
vec3 shade(vec3 P, vec3 N, vec3 V, vec3 alb, float rough, float spec, float trans, float ao){
  vec3 col = vec3(0.0);
  float sh = 0.5 + 0.5 * N.y;
  col += alb * mix(uAmbBot, uAmbTop, sh) * ao;
  float shininess = mix(900.0, 8.0, rough);
  // key light (dusk rim in the storm, the sun at dawn)
  vec3 L = uKeyDir;
  float cs = cloudShadow(P);
  float ndl = dot(N, L);
  vec3 kc = uKeyCol * cs;
  col += alb * kc * max(ndl, 0.0);
  col += alb * kc * trans * pow(max(dot(-V, L), 0.0), 3.0) * 1.0;          // light through thin leaves
  col += alb * kc * trans * max(-ndl, 0.0) * 0.6;
  vec3 Hh = normalize(L + V);
  float fr = 0.04 + 0.96 * pow(1.0 - max(dot(V, Hh), 0.0), 5.0);
  col += kc * spec * fr * pow(max(dot(N, Hh), 0.0), shininess) * (shininess + 8.0) / 25.0 * step(0.0, ndl);
  // soft warm kick from behind the camera (storm only)
  col += alb * uFill2Col * (max(dot(N, uFill2Dir), 0.0) + trans * 0.35);
  // lightning
  if (uFlash > 0.001) {
    vec3 Lf = uFlashDir;
    col += alb * vec3(0.7, 0.78, 1.0) * uFlash * 0.5 * (max(dot(N, Lf), 0.0) + trans * 0.4 + 0.2);
  }
  // beam spill
  if (uBeamK > 0.001) {
    vec3 Lb; vec3 rb = beamLight(P, Lb);
    col += alb * rb * (max(dot(N, Lb), 0.0) + trans * 0.4);
    vec3 Hb = normalize(Lb + V);
    col += rb * spec * pow(max(dot(N, Hb), 0.0), shininess) * (shininess + 8.0) / 25.0;
  }
  // the lamp room glow (lights the top of the tower)
  if (uLampK > 0.001) {
    vec3 Ll; vec3 rl = pointLight(P, uLampPos, uLampK, vec3(1.0, 0.62, 0.3), 5.0, Ll);
    col += alb * rl * max(dot(N, Ll), 0.0);
  }
  return col;
}
`;

// ------------------------------------------------------------------------------- fog
// Aerial perspective toward the sky colour of the horizon in that direction, plus low sea mist.
export const FOG_GLSL = /* glsl */`
vec3 applyFog(vec3 col, vec3 P){
  vec3 dv = P - uCamPos; float dist = length(dv);
  vec3 d = dv / max(dist, 1e-4);
  float fogK = 1.0 - exp(-dist * uFogD);
  float hgt = max(P.y, 0.0);
  float mist = uMistK * (1.0 - exp(-dist * 0.004)) * exp(-hgt / 25.0);
  vec3 fd = normalize(vec3(d.x, max(d.y, 0.0) * 0.3 + 0.01, d.z));
  vec3 fc = skyColor(fd, false) * mix(0.55, 1.0, uSkyBlend);
  // in-scattered beam light in the haze along the line of sight near the beam
  return mix(col, fc, clamp(fogK + mist, 0.0, 1.0));
}
`;

export const COMMON = NOISE_GLSL + UNIFORMS_GLSL + SKY_GLSL + LIGHT_GLSL + FOG_GLSL;

export function mat(opts) {
  return new THREE.ShaderMaterial({ uniforms: U, ...opts });
}
