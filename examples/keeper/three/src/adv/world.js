// Sky dome, boats, gulls.
import * as THREE from 'three';
import { U, COMMON, mat } from './common.js';
import { plainMat } from './lighthouse.js';

export function buildSky(scene) {
  const m = mat({
    side: THREE.BackSide, depthWrite: false,
    vertexShader: `varying vec3 vD; void main(){ vD = position; vec4 w = modelMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: COMMON + `varying vec3 vD; void main(){ vec3 d = normalize(vD); gl_FragColor = vec4(skyColor(d, true), 1.0); }`,
  });
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(9000, 96, 48), m);
  mesh.renderOrder = -10;
  mesh.frustumCulled = false;
  scene.add(mesh);
  return mesh;
}

// the film's small open boat (lib/coast.py small_boat): lofted hull, mast, optional furled sail, lantern
export function buildBoat(scene, { scale = 1, sail = false, lanternR = 0.35 } = {}) {
  const L = 5.5 * scale, B = 1.9 * scale, D = 0.8 * scale;
  const NU = 40, NV = 14;
  const pos = [];
  for (let i = 0; i < NU; i++) {
    const u = -1 + 2 * i / (NU - 1);
    for (let j = 0; j < NV; j++) {
      const v = j / (NV - 1);
      const half = B / 2 * Math.pow(Math.max(1 - Math.pow(Math.abs(u), 2.2), 0), 0.8);
      const ang = v * Math.PI;
      const X = u * L / 2, Y = -Math.cos(ang) * half;
      const Z = -Math.sin(ang) * D * (1 - 0.3 * Math.pow(Math.abs(u), 3)) + D * 0.35 * u * u + 0.35 * scale;
      pos.push(X, Z, -Y);       // blender local (X, Y, Z) -> three (X, Z, -Y)
    }
  }
  const idx = [];
  for (let i = 0; i < NU - 1; i++) for (let j = 0; j < NV - 1; j++) {
    const a = i * NV + j, b = a + 1, c = a + NV, d = c + 1;
    idx.push(a, b, c, b, d, c);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setIndex(idx);
  g.computeVertexNormals();
  const hullM = plainMat([0.14, 0.09, 0.055], 0.6, 0.15,
    'float pl = 0.5 + 0.5 * sin(vP.y * 25.0); alb *= 0.8 + 0.3 * pl; alb = mix(alb, vec3(0.16, 0.035, 0.03), smoothstep(0.2, 0.05, vP.y - uBoatWater));'
      .replace('uBoatWater', '0.0'));
  const G = new THREE.Group();
  G.add(new THREE.Mesh(g, hullM));
  const wood = plainMat([0.12, 0.08, 0.05], 0.6, 0.1);
  const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.05 * scale, 0.05 * scale, 4.2 * scale, 8), wood);
  mast.position.set(L * 0.18, 0.1 + 2.1 * scale, 0);
  G.add(mast);
  if (sail) {
    const sailM = plainMat([0.55, 0.45, 0.33], 0.9, 0.05);
    const roll = new THREE.Mesh(new THREE.CylinderGeometry(0.09 * scale, 0.13 * scale, L * 0.5, 10), sailM);
    roll.rotation.z = Math.PI / 2 - 0.09;
    roll.position.set(L * 0.18 - L * 0.25, 0.1 + 1.2 * scale, 0);
    G.add(roll);
  }
  const lanM = new THREE.ShaderMaterial({
    uniforms: { ...U, uI: { value: 1 } },
    vertexShader: `varying vec3 vP; void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vP = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform float uI; void main(){ gl_FragColor = vec4(vec3(1.0, 0.5, 0.16) * uI, 1.0); }`,
  });
  const lantern = new THREE.Mesh(new THREE.SphereGeometry(lanternR * scale, 16, 10), lanM);
  lantern.position.set(-L * 0.3, 1.3 * scale, 0);
  G.add(lantern);
  scene.add(G);
  return {
    group: G, lantern, lanM,
    lanternWorld() { lantern.updateWorldMatrix(true, false); return new THREE.Vector3().setFromMatrixPosition(lantern.matrixWorld).toArray(); },
  };
}

export function buildGulls(scene) {
  const m = plainMat([0.10, 0.095, 0.09], 0.8, 0.05);
  const out = [];
  for (let k = 0; k < 5; k++) {
    const g = new THREE.Mesh(new THREE.BufferGeometry(), m);
    g.frustumCulled = false;
    scene.add(g);
    out.push(g);
  }
  return {
    update(gulls) {
      out.forEach((mesh, k) => {
        const gu = gulls && gulls[k];
        mesh.visible = !!gu;
        if (!gu) return;
        const [x, y, z] = gu.p, s = gu.span, f = gu.flap;
        // wing polyline as in the film: tips, elbows, body; a thin ribbon each side
        const P = [[-s, 0, f * 0.4], [-s * 0.45, 0, f], [0, 0, 0], [s * 0.45, 0, f], [s, 0, f * 0.4]]
          .map(([a, b, c]) => [x + a, y + c, z - b]);
        const pos = [];
        for (let i = 0; i < 4; i++) {
          const p = P[i], q = P[i + 1], w = 0.06;
          pos.push(p[0], p[1] - w, p[2] + w, q[0], q[1] - w, q[2] + w, p[0], p[1] + w, p[2] - w,
            q[0], q[1] - w, q[2] + w, q[0], q[1] + w, q[2] - w, p[0], p[1] + w, p[2] - w);
        }
        mesh.geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
        mesh.geometry.computeVertexNormals();
      });
    },
  };
}
