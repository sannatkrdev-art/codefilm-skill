// Cliff land: the film's heightfield, displaced into blocky strata rock on the faces, with a
// shader that paints turf on the flats and layered, cracked, lichen-spotted wet rock on the faces.
import * as THREE from 'three';
import { terrain } from '../timeline.js';
import { U, COMMON, mat } from './common.js';

// value noise on the CPU (static mesh displacement)
function hash3(x, y, z) {
  let h = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453;
  return h - Math.floor(h);
}
function vn3(x, y, z) {
  const ix = Math.floor(x), iy = Math.floor(y), iz = Math.floor(z);
  const fx = x - ix, fy = y - iy, fz = z - iz;
  const ux = fx * fx * (3 - 2 * fx), uy = fy * fy * (3 - 2 * fy), uz = fz * fz * (3 - 2 * fz);
  const l = (a, b, t) => a + (b - a) * t;
  const c = (dx, dy, dz) => hash3(ix + dx, iy + dy, iz + dz);
  return l(l(l(c(0, 0, 0), c(1, 0, 0), ux), l(c(0, 1, 0), c(1, 1, 0), ux), uy),
    l(l(c(0, 0, 1), c(1, 0, 1), ux), l(c(0, 1, 1), c(1, 1, 1), ux), uy), uz) * 2 - 1;
}
function fbm3(x, y, z, o = 4) { let s = 0, a = 0.5; for (let i = 0; i < o; i++) { s += a * vn3(x, y, z); x *= 2.03; y *= 2.03; z *= 2.03; a *= 0.5; } return s; }

export function terrainTexture() {
  const { nx, ny } = terrain;
  const data = new Float32Array(nx * ny * 4);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const k = j * nx + i;
    data[k * 4] = terrain.zArr[k] * terrain.zscale;
    data[k * 4 + 1] = terrain.sArr[k] * terrain.sscale;
  }
  // texture rows run along Blender +y = three -z; flip so uv.y grows with three z
  const flipped = new Float32Array(nx * ny * 4);
  for (let j = 0; j < ny; j++) flipped.set(data.subarray((ny - 1 - j) * nx * 4, (ny - j) * nx * 4), j * nx * 4);
  const tex = new THREE.DataTexture(flipped, nx, ny, THREE.RGBAFormat, THREE.FloatType);
  tex.minFilter = tex.magFilter = THREE.LinearFilter;
  tex.needsUpdate = true;
  const x0 = terrain.x0, sx = (nx - 1) * terrain.step, z0 = -(terrain.y0 + (ny - 1) * terrain.step), sz = (ny - 1) * terrain.step;
  // uv = (xz - box.xy) / box.zw, centred on texels
  U.uTerrainBox.value.set(x0 - 0.5 * terrain.step, z0 - 0.5 * terrain.step, sx + terrain.step, sz + terrain.step);
  U.uTerrain.value = tex;
  return tex;
}

export function buildLand(scene) {
  const step = 0.5;
  const X0 = terrain.x0, X1 = terrain.x0 + (terrain.nx - 1) * terrain.step;
  const Y0 = terrain.y0, Y1 = terrain.y0 + (terrain.ny - 1) * terrain.step;
  const nx = Math.round((X1 - X0) / step) + 1, ny = Math.round((Y1 - Y0) / step) + 1;
  const pos = new Float32Array(nx * ny * 3);
  const steepA = new Float32Array(nx * ny);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const bx = X0 + i * step, by = Y0 + j * step;
    const z = terrain.heightB(bx, by);
    const k = j * nx + i;
    pos[k * 3] = bx; pos[k * 3 + 1] = z; pos[k * 3 + 2] = -by;
  }
  // steepness from the raw heightfield
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const k = j * nx + i;
    const zx = pos[(j * nx + Math.min(i + 1, nx - 1)) * 3 + 1] - pos[(j * nx + Math.max(i - 1, 0)) * 3 + 1];
    const zy = pos[(Math.min(j + 1, ny - 1) * nx + i) * 3 + 1] - pos[(Math.max(j - 1, 0) * nx + i) * 3 + 1];
    const g = Math.hypot(zx, zy) / (2 * step);
    steepA[k] = Math.min(Math.max((g - 0.8) / 1.5, 0), 1);
  }
  // rock displacement on the faces: horizontal push along the gradient (blocks + strata ledges)
  for (let j = 1; j < ny - 1; j++) for (let i = 1; i < nx - 1; i++) {
    const k = j * nx + i, st = steepA[k];
    if (st <= 0) continue;
    const x = pos[k * 3], y = pos[k * 3 + 1], z = pos[k * 3 + 2];
    const zx = pos[(k + 1) * 3 + 1] - pos[(k - 1) * 3 + 1], zy = pos[(k + nx) * 3 + 1] - pos[(k - nx) * 3 + 1];
    const gl = Math.hypot(zx, zy) + 1e-6;
    // outward normal (toward the sea) in three xz: -grad, with blender y -> -z
    const ox = -zx / gl, oz = zy / gl;
    const blocks = Math.abs(fbm3(x * 0.18, y * 0.35, z * 0.18, 3));
    const strata = Math.sin(y * 1.7 + fbm3(x * 0.05, 0, z * 0.05, 2) * 4) * 0.5;
    const fine = fbm3(x * 0.9, y * 0.9, z * 0.9, 3);
    const d = st * st * (blocks * 0.8 + strata * 0.7 + fine * 0.3);
    pos[k * 3] += ox * d; pos[k * 3 + 2] += oz * d;
    pos[k * 3 + 1] += st * fine * 0.25;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('steep', new THREE.BufferAttribute(steepA, 1));
  const idx = new Uint32Array((nx - 1) * (ny - 1) * 6);
  let n = 0;
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    const a = j * nx + i, b = a + 1, c = a + nx, d = c + 1;
    idx[n++] = a; idx[n++] = b; idx[n++] = c; idx[n++] = b; idx[n++] = d; idx[n++] = c;
  }
  g.setIndex(new THREE.BufferAttribute(idx, 1));
  g.computeVertexNormals();

  const m = mat({
    vertexShader: /* glsl */`
      attribute float steep; varying vec3 vP; varying vec3 vN; varying float vSteep;
      void main(){ vP = position; vN = normal; vSteep = steep;
        gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); }`,
    fragmentShader: COMMON + /* glsl */`
      varying vec3 vP; varying vec3 vN; varying float vSteep;
      void main(){
        vec3 P = vP; vec3 N = normalize(vN); vec3 V = normalize(uCamPos - P);
        float dist = length(uCamPos - P);
        float rockK = smoothstep(0.35, 0.75, 1.0 - N.y) ;
        rockK = max(rockK, smoothstep(0.2, 0.7, vSteep) * 0.8);
        // --- rock: strata bands, blocks, cracks, lichen, salt, wet
        float wob = fbm3(P * vec3(0.04, 0.0, 0.04)) * 3.0;
        float band = fract(P.y * 0.55 + wob);
        float bandId = floor(P.y * 0.55 + wob);
        vec3 rA = vec3(0.26, 0.21, 0.16), rB = vec3(0.15, 0.12, 0.10), rC = vec3(0.34, 0.27, 0.19);
        vec3 rock = mix(rA, rB, hash11(bandId * 7.13));
        rock = mix(rock, rC, smoothstep(0.55, 0.9, hash11(bandId * 3.7 + 1.0)) * 0.6);
        float grain = fbm3(P * 1.7);
        rock *= 0.75 + 0.5 * (0.5 + 0.5 * grain);
        float ledge = smoothstep(0.0, 0.06, band) * smoothstep(1.0, 0.9, band);
        rock *= mix(0.35, 1.0, ledge);                          // dark seams between beds
        float crack = 1.0 - smoothstep(0.0, 0.035, abs(fbm3(P * vec3(0.5, 0.15, 0.5))));
        rock *= 1.0 - 0.6 * crack * smoothstep(60.0, 10.0, dist * 0.2);
        float lich = smoothstep(0.35, 0.6, fbm3(P * 0.8 + 11.0)) * smoothstep(0.2, 0.8, N.y + 0.6);
        rock = mix(rock, vec3(0.42, 0.40, 0.20), lich * 0.45);
        rock = mix(rock, vec3(0.46, 0.46, 0.43), smoothstep(6.0, 0.0, P.y) * 0.35);   // salt near the sea
        // --- turf
        float tn = fbm3(P * 0.25);
        vec3 turf = mix(vec3(0.07, 0.12, 0.03), vec3(0.16, 0.18, 0.06), 0.5 + 0.5 * tn);
        turf = mix(turf, vec3(0.20, 0.16, 0.08), smoothstep(0.3, 0.7, fbm3(P * 0.08 + 4.0)) * 0.4);
        vec3 alb = mix(turf, rock, rockK);
        // turf hangs over the lip
        float wet = uWet;
        alb *= mix(1.0, 0.8, wet * rockK);
        // detail normal on rock
        vec3 dn = vec3(fbm3(P * 2.1), 0.0, fbm3(P * 2.1 + 5.0));
        N = normalize(N + rockK * dn * 0.5 * vec3(1.0, 0.0, 1.0));
        float rough = mix(0.9, mix(0.8, 0.35, wet), rockK);
        vec3 col = shade(P, N, V, alb * mix(1.0, 1.5, uSkyBlend * rockK), rough, rockK * wet * mix(0.5, 0.15, uSkyBlend) + 0.04, 0.0, 1.0);
        gl_FragColor = vec4(applyFog(col, P), 1.0);
      }`,
  });
  const mesh = new THREE.Mesh(g, m);
  mesh.frustumCulled = false;
  scene.add(mesh);
  return mesh;
}
