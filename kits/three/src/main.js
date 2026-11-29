// The film page: builds the world once, then update(t) sets every value for time t.
// Contract with the tools: window.DUR (seconds), window.FPS, window.SHOTS, window.W/H, and
// window.seek(t) -> Promise that resolves when the frame for time t is drawn.
import * as THREE from 'three';
import { createStage } from './stage.js';
import { FPS, DUR, W, H, SHOTS, shotAt, ease, lerp, lerp3, wobble } from './film.js';
import { U, buildSky, buildLand, buildRidges, buildGrass, buildBirds, height } from './world.js';

const stage = createStage({ canvas: document.getElementById('c'), width: W, height: H });
stage.camera.near = 0.05; stage.camera.far = 16000; stage.camera.updateProjectionMatrix();
const scene = stage.scene;

buildSky(scene);
buildLand(scene);
buildRidges(scene);
const grassA = buildGrass(scene, { count: 150000, center: [-1.0, 4.0], rMin: 0.0, rNear: 6, nearFrac: 0.3, rMax: 70, hMin: 0.15, hMax: 0.5, seed: 7 });   // shot 1
const grassB = buildGrass(scene, { count: 150000, center: [2.0, -1.2], rMin: 0.8, rNear: 3, nearFrac: 0.25, rMax: 45, hMin: 0.12, hMax: 0.36, seed: 19 });  // shot 2
const birds = buildBirds(scene);

const dirAzEl = (az, el) => { const a = az * Math.PI / 180, e = el * Math.PI / 180; return [Math.sin(a) * Math.cos(e), Math.sin(e), -Math.cos(a) * Math.cos(e)]; };
const SUN_AZ = -26, SUN_EL = 4.5;

// camera per shot: position, look direction (azimuth, elevation in degrees), lens, focus, f-stop
function cameraAt(t) {
  const s = shotAt(t), k = (t - s.t0) / (s.t1 - s.t0);
  if (s.id === 's1') {           // wide from the crest: slow push toward the valley, sun low on the left
    const x = lerp(-1.2, -0.7, ease(k)), z = lerp(7.5, 5.0, ease(k));
    const y = height(x, z) + 1.7 + wobble(t, 1, 0.3) * 0.02;
    return { pos: [x, y, z], az: -6 + wobble(t, 2, 0.2) * 0.3, el: -9.5, mm: 24, focus: 30, fstop: 8 };
  }
  // shot 2: low in the grass, looking into the sun; a slow slide sideways, near blades soft
  const x = lerp(2.3, 1.7, ease(k)), z = -1.2;
  const y = height(x, z) + 0.5 + wobble(t, 3, 0.4) * 0.008;
  return { pos: [x, y, z], az: SUN_AZ + 9 + lerp(0, -2, ease(k)), el: -6, mm: 50, focus: 3.0, fstop: 2.8 };
}

function update(t) {
  const s = shotAt(t);
  const c = cameraAt(t), cam = stage.camera;
  const fwd = dirAzEl(c.az, c.el);
  cam.position.set(...c.pos);
  cam.up.set(0, 1, 0);
  cam.lookAt(c.pos[0] + fwd[0], c.pos[1] + fwd[1], c.pos[2] + fwd[2]);
  stage.setFocus(c.focus, c.fstop, c.mm);
  U.uCamPos.value.set(...c.pos);

  U.uTime.value = t;
  U.uWindT.value = t;
  U.uGust.value = 1.0 + 0.35 * wobble(t, 5, 0.25);
  U.uCloudT.value = 0.05 * t;
  U.uSunDir.value.set(...dirAzEl(SUN_AZ, SUN_EL));
  U.uSunCol.value.set(2.3, 1.45, 0.78);
  U.uAmbTop.value.set(0.26, 0.30, 0.46);
  U.uAmbBot.value.set(0.10, 0.08, 0.07);
  U.uFogD.value = 0.0006;
  U.uMistK.value = 0.2;

  grassA.mesh.visible = s.id === 's1';
  grassB.mesh.visible = s.id === 's2';
  birds.update(t);

  stage.setMaxCoc(s.id === 's2' ? 36 : 20);
  stage.setExposure(s.id === 's2' ? 0.85 : 0.95);
  stage.setBloom(0.22, 0.4, 1.4);
  stage.setGrade({
    lift: [0.012, 0.010, 0.022], gain: [1.03, 0.99, 0.94], shadowTint: [-0.006, 0.0, 0.025], highTint: [0.03, 0.012, -0.03],
    saturation: 1.06, contrast: 0.12, vignette: 0.45, grain: 0.02, halation: 0.35, ca: 0.008,
  });
}

window.DUR = DUR; window.FPS = FPS; window.SHOTS = SHOTS; window.W = W; window.H = H;
window.seek = async (t) => {
  update(t);
  stage.render(t);
  await new Promise((r) => requestAnimationFrame(() => r()));
};
await window.seek(0);
console.log('ready: grass', grassA.total + grassB.total);
