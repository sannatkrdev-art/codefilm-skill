// The lighthouse, as in the Blender film (lib/coast.py lighthouse()): tapered weathered tower with a
// red band, rust and rain streaks, plinth, framed windows and door, iron gallery and railing, glazed
// lantern room with bars, a glowing ringed lens, dome and vent ball.
import * as THREE from 'three';
import { U, COMMON, mat } from './common.js';
import { consts as K } from '../timeline.js';

const VERT = /* glsl */`
  varying vec3 vP; varying vec3 vN;
  void main(){ vec4 wp = modelMatrix * vec4(position, 1.0); vP = wp.xyz; vN = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp; }`;

export function plainMat(alb, rough, spec, extra = '') {
  return mat({
    uniforms: { ...U, uAlb: { value: new THREE.Vector3(...alb) }, uRough: { value: rough }, uSpec: { value: spec } },
    vertexShader: VERT,
    fragmentShader: COMMON + /* glsl */`
      uniform vec3 uAlb; uniform float uRough, uSpec; varying vec3 vP; varying vec3 vN;
      void main(){ vec3 N = normalize(vN); vec3 V = normalize(uCamPos - vP); if (!gl_FrontFacing) N = -N;
        vec3 alb = uAlb; ${extra}
        vec3 col = shade(vP, N, V, alb, uRough, uSpec, 0.0, 1.0);
        gl_FragColor = vec4(applyFog(col, vP), 1.0); }`,
  });
}

export const TOWER_K = { value: 1 };
export function buildLighthouse(scene) {
  const G = new THREE.Group();
  const [bx, gy, bz] = K.lighthouse;
  const H = 17;
  const top = gy + H;
  const lr0 = top + 0.3;
  const base = new THREE.Vector3(bx, gy, bz);

  // --- tower paint
  const paint = mat({
    uniforms: { ...U, uBase: { value: base }, uDawnPaint: { value: 0 }, uTowerK: TOWER_K },
    vertexShader: VERT,
    fragmentShader: COMMON + /* glsl */`
      uniform vec3 uBase; uniform float uTowerK; varying vec3 vP; varying vec3 vN;
      void main(){
        vec3 P = vP; vec3 N = normalize(vN); vec3 V = normalize(uCamPos - P);
        float rel = P.y - uBase.y;
        vec2 d = vec2(P.x - uBase.x, -(P.z - uBase.z));
        float ang = atan(d.y, d.x);
        float u = ang * 2.2;                                  // ~metres around the tower
        vec3 white = vec3(0.74, 0.73, 0.69);
        float mott = fbm2(vec2(u, rel) * 1.3);
        vec3 col = white * (0.86 + 0.14 * mott);
        float red = smoothstep(9.58, 9.66, rel) * (1.0 - smoothstep(12.54, 12.62, rel));
        col = mix(col, vec3(0.36, 0.065, 0.045) * (0.85 + 0.25 * mott), red);
        // rain streaks running down from the gallery
        float stN = fbm2(vec2(u * 6.0, rel * 0.08));
        float streak = smoothstep(0.1, 0.45, stN) * smoothstep(1.0, 15.0, rel);
        col = mix(col, col * vec3(0.62, 0.58, 0.52), streak * 0.55);
        // rust bleeding from under the gallery and the windows
        float drip = fbm2(vec2(u * 9.0, rel * 0.12) + 3.0);
        float rust = smoothstep(12.5, 16.8, rel) * smoothstep(0.0, 0.35, drip);
        ${[[5.5, -1.3], [10.8, -1.9], [14.0, -1.45]].map(([zz, a]) => `{
          float da = abs(ang - (${a.toFixed(3)}));
          float under = smoothstep(0.16, 0.04, da) * smoothstep(${(zz - 3.2).toFixed(2)}, ${(zz - 0.2).toFixed(2)}, rel) * (1.0 - smoothstep(${(zz + 0.1).toFixed(2)}, ${(zz + 0.4).toFixed(2)}, rel));
          rust = max(rust, under * smoothstep(-0.1, 0.4, drip)); }`).join('\n')}
        col = mix(col, vec3(0.30, 0.13, 0.05), rust * 0.8);
        // peeling paint, grime and wet at the base
        float peel = smoothstep(0.38, 0.46, fbm2(vec2(u, rel) * 4.0 + 7.0));
        col = mix(col, vec3(0.28, 0.27, 0.25), peel * 0.7);
        col = mix(col, vec3(0.15, 0.14, 0.12), smoothstep(2.5, 0.0, rel) * 0.7);
        float wet = uWet * (1.0 - uSkyBlend);
        col *= mix(1.0, 0.82, wet * smoothstep(4.0, 0.0, rel));
        // fine bump
        float bn = fbm2(vec2(u, rel) * 25.0);
        N = normalize(N + vec3(bn * 0.05) + peel * 0.08 * vec3(1.0, 0.0, 1.0) * bn);
        float rough = mix(mix(0.55, 0.22, wet), 0.85, peel);
        col *= uTowerK;
        vec3 c = shade(P, N, V, col, rough, 0.35 * wet + 0.08, 0.0, mix(0.6, 1.0, smoothstep(0.0, 3.0, rel)));
        gl_FragColor = vec4(applyFog(c, P), 1.0);
      }`,
  });
  const prof = [];
  for (let i = 0; i <= 60; i++) { const Z = H * i / 60; prof.push(new THREE.Vector2(2.6 - 0.9 * Z / H, -1 + Z * (H + 1) / H)); }
  const tower = new THREE.Mesh(new THREE.LatheGeometry(prof, 128), paint);
  tower.position.set(bx, gy, bz);
  G.add(tower);
  const plinth = new THREE.Mesh(new THREE.CylinderGeometry(3.3, 3.4, 1.6, 96), paint);
  plinth.position.set(bx, gy + 0.1, bz);
  G.add(plinth);

  const iron = plainMat([0.028, 0.03, 0.03], 0.42, 0.5);
  const frameM = plainMat([0.09, 0.11, 0.10], 0.45, 0.2, 'alb = mix(alb, vec3(0.55, 0.55, 0.52), uSkyBlend);');
  const glassW = plainMat([0.008, 0.009, 0.012], 0.06, 1.0, 'alb += uLampK * 0.0;');

  // gallery deck, posts, rails
  const deck = new THREE.Mesh(new THREE.CylinderGeometry(2.75, 2.6, 0.3, 96), iron);
  deck.position.set(bx, top + 0.15, bz);
  G.add(deck);
  const postG = new THREE.CylinderGeometry(0.025, 0.025, 1.05, 6);
  const posts = new THREE.InstancedMesh(postG, iron, 28);
  const m4 = new THREE.Matrix4();
  for (let k = 0; k < 28; k++) {
    const a = 2 * Math.PI * k / 28;
    m4.makeTranslation(bx + 2.6 * Math.cos(a), top + 0.3 + 0.525, bz - 2.6 * Math.sin(a));
    posts.setMatrixAt(k, m4);
  }
  G.add(posts);
  for (const hz of [0.65, 1.35]) {
    const r = new THREE.Mesh(new THREE.TorusGeometry(2.6, 0.03, 6, 128), iron);
    r.rotation.x = Math.PI / 2; r.position.set(bx, top + hz, bz);
    G.add(r);
  }
  // corbel ring under the deck
  const corbel = new THREE.Mesh(new THREE.CylinderGeometry(2.55, 1.75, 0.6, 96, 1, true), paint);
  corbel.position.set(bx, top - 0.3, bz);
  G.add(corbel);

  // lantern room: lens (glowing rings), glass, bars, dome, ball
  const lensM = mat({
    uniforms: { ...U },
    vertexShader: VERT,
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN;
      void main(){ float ring = 0.5 + 0.5 * sin(vP.y * 6.0 * 6.2831);
        vec3 V = normalize(uCamPos - vP);
        vec3 e = vec3(1.0, 0.62, 0.28) * uLens * 0.12 * mix(0.6, 1.0, ring);
        vec3 c = shade(vP, normalize(vN), V, vec3(0.5, 0.5, 0.45) * mix(0.12, 1.0, max(uSkyBlend, step(0.01, uLens))), 0.1, 0.8, 0.0, 1.0) + e;
        gl_FragColor = vec4(applyFog(c, vP), 1.0); }`,
  });
  const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.75, 0.75, 1.5, 48), lensM);
  lens.position.set(bx, lr0 + 1.2, bz);
  G.add(lens);
  const glassM = mat({
    uniforms: { ...U }, transparent: true, depthWrite: false,
    vertexShader: VERT,
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN;
      void main(){ vec3 N = normalize(vN); vec3 V = normalize(uCamPos - vP);
        float fr = 0.04 + 0.96 * pow(1.0 - abs(dot(N, V)), 5.0);
        vec3 R = reflect(-V, N); R.y = abs(R.y) + 0.02;
        vec3 refl = skyColor(normalize(R), false);
        vec3 inner = vec3(1.0, 0.6, 0.3) * uLens * 0.02;
        gl_FragColor = vec4(refl * fr * (0.15 + 1.35 * step(0.01, uLens + uSkyBlend)) + inner, clamp(0.12 + fr, 0.0, 1.0)); }`,
  });
  const glass = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 1.6, 2.4, 64, 1, true), glassM);
  glass.position.set(bx, lr0 + 1.2, bz);
  glass.renderOrder = 2;
  G.add(glass);
  const barG = new THREE.CylinderGeometry(0.035, 0.035, 2.4, 6);
  const bars = new THREE.InstancedMesh(barG, iron, 12);
  for (let k = 0; k < 12; k++) {
    const a = 2 * Math.PI * k / 12;
    m4.makeTranslation(bx + 1.62 * Math.cos(a), lr0 + 1.2, bz - 1.62 * Math.sin(a));
    bars.setMatrixAt(k, m4);
  }
  G.add(bars);
  const sill = new THREE.Mesh(new THREE.CylinderGeometry(1.75, 1.75, 0.35, 64), iron);
  sill.position.set(bx, lr0 + 0.05, bz);
  G.add(sill);
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1.85, 64, 16, 0, Math.PI * 2, 0, Math.PI / 2), iron);
  dome.scale.set(1, 1.3 / 1.85, 1);
  dome.position.set(bx, lr0 + 2.45, bz);
  G.add(dome);
  const ball = new THREE.Mesh(new THREE.SphereGeometry(0.25, 24, 12), iron);
  ball.position.set(bx, lr0 + 3.85, bz);
  G.add(ball);
  const vent = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.12, 0.4, 12), iron);
  vent.position.set(bx, lr0 + 3.6, bz);
  G.add(vent);

  // windows + door: recessed dark glass, a painted frame, a sill (positions as in the film)
  const WINDOWS = [[0.0, -1.6], [5.5, -1.3], [10.8, -1.9], [14.0, -1.45]];
  const box = (cx, cy, cz, sx, sy, sz, a, m) => {
    const b = new THREE.Mesh(new THREE.BoxGeometry(sx, sz, sy), m);   // x radial, y up, z tangent
    b.position.set(cx, cy, cz);
    b.rotation.y = a;                                             // blender angle a about +Z = three about +Y
    G.add(b);
  };
  for (const [zz, ang] of WINDOWS) {
    const rr = 2.6 - 0.9 * ((zz + 1) / H);
    const hgt = zz === 0 ? 2.0 : 0.9, wid = zz === 0 ? 0.85 : 0.45;
    const cz = gy + zz + hgt / 2 + 0.2;
    const ca = Math.cos(ang), sa = Math.sin(ang);
    const P = (r, dy) => [bx + r * ca - dy * sa, 0, bz - (r * sa + dy * ca)];   // blender (x, y) -> three (x, -y)
    const at = (r, dy, dz) => { const p = P(r, dy); return [p[0], cz + dz, p[2]]; };
    const g0 = at(rr - 0.06, 0, 0);
    box(g0[0], g0[1], g0[2], 0.12, wid, hgt, ang, zz === 0 ? frameM : glassW);
    const fr = rr + 0.015;
    for (const [dy, dz, sy, sz] of [[0, hgt / 2 + 0.04, wid + 0.16, 0.08], [0, -hgt / 2 - 0.04, wid + 0.16, 0.08],
      [wid / 2 + 0.04, 0, 0.08, hgt + 0.16], [-wid / 2 - 0.04, 0, 0.08, hgt + 0.16]]) {
      const p = at(fr, dy, dz);
      box(p[0], p[1], p[2], 0.07, sy, sz, ang, frameM);
    }
    if (zz !== 0) {   // a cross bar
      const p = at(fr - 0.03, 0, 0); box(p[0], p[1], p[2], 0.05, wid, 0.04, ang, frameM);
    }
    const s = at(rr + 0.06, 0, -hgt / 2 - 0.1);
    box(s[0], s[1], s[2], 0.16, wid + 0.25, 0.06, ang, frameM);
  }
  scene.add(G);
  return { group: G };
}
