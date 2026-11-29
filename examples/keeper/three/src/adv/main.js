// The Keeper in three.js, pushed hard. Same shots, cameras, timing and motion as the Blender film
// (src/timeline.js); everything is a pure function of t.
import * as THREE from 'three';
import { createStage } from './stage.js';
import { loadTimeline, at, consts as K, SOURCE, ease, extra as TX, FPS, SHOTS } from '../timeline.js';
import { U } from './common.js';
import { terrainTexture, buildLand } from './land.js';
import { buildSea } from './sea.js';
import { buildLighthouse, TOWER_K } from './lighthouse.js';
import { buildGrass } from './grass.js';
import { buildBeam, buildRain, buildGlow, buildSpray } from './fx.js';
import { GERSTNER_GLSL, seaHeight } from './sea.js';
import { buildSky, buildBoat, buildGulls } from './world.js';

const stage = createStage({ canvas: document.getElementById('c') });
stage.camera.near = 0.05; stage.camera.far = 16000; stage.camera.updateProjectionMatrix();
stage.camFwd = { value: new THREE.Vector3(0, 0, -1) };
const scene = stage.scene;

await loadTimeline();
terrainTexture();
buildSky(scene);
buildLand(scene);
const sea = buildSea(scene);
buildLighthouse(scene);
const grass = buildGrass(scene, at);
const boatStorm = buildBoat(scene, { lanternR: 0.35 });
const boatS2 = buildBoat(scene, { lanternR: TX.lanternR.s2 });
const boatFar = buildBoat(scene, { scale: 1.6, sail: true, lanternR: 0.14 });
const gulls = buildGulls(scene);
const beam = buildBeam(stage);
const rain = buildRain(stage, K.rainDir);
const spray = buildSpray(stage, GERSTNER_GLSL);
const lampGlow = buildGlow(stage, [1.0, 0.62, 0.3]);
const lanternGlow = buildGlow(stage, [1.0, 0.5, 0.16]);
console.log('timeline:', SOURCE, 'grass instances:', grass.total);

const V3 = (a) => new THREE.Vector3(...a);
const lerp = (a, b, k) => a + (b - a) * k;
const lerp3 = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);
const dirFromAzEl = (az, el) => { const a = az * Math.PI / 180, e = el * Math.PI / 180; return [Math.sin(a) * Math.cos(e), Math.sin(e), -Math.cos(a) * Math.cos(e)]; };

// grades (see stage.setGrade): storm = cool slate, warm highlights; dawn = gold/peach, soft blue shadows
const GRADE = {
  storm: { lift: [0.010, 0.012, 0.030], gamma: [1, 1, 1], gain: [1.0, 0.98, 1.0], shadowTint: [-0.01, 0.0, 0.035], highTint: [0.03, 0.012, -0.02], saturation: 1.06, contrast: 0.14, vignette: 0.55, grain: 0.024, halation: 0.45, ca: 0.008 },
  dawn: { lift: [0.012, 0.010, 0.020], gamma: [1, 1, 1], gain: [1.02, 0.99, 0.95], shadowTint: [-0.005, 0.0, 0.02], highTint: [0.03, 0.012, -0.03], saturation: 1.08, contrast: 0.12, vignette: 0.45, grain: 0.018, halation: 0.35, ca: 0.008 },
};
function grade(b) {
  const o = {};
  for (const k of Object.keys(GRADE.storm)) {
    const a = GRADE.storm[k], c = GRADE.dawn[k];
    o[k] = Array.isArray(a) ? lerp3(a, c, b) : lerp(a, c, b);
  }
  stage.setGrade(o);
}

function update(t) {
  const v = at(t);
  const b = v.skyBlend;
  const dawnShot = v.shot === 's5' || v.shot === 's6';
  // ---- camera
  const c = v.cam, cam = stage.camera;
  cam.position.set(...c.pos);
  cam.up.set(...c.up);
  cam.lookAt(c.pos[0] + c.fwd[0], c.pos[1] + c.fwd[1], c.pos[2] + c.fwd[2]);
  const focal = 18 / Math.tan(c.fov * Math.PI / 360);
  stage.setFocus(Math.max(v.focus, 0.1), v.fstop, focal);
  stage.camFwd.value.set(...c.fwd);
  U.uCamPos.value.set(...c.pos);
  sea.extra.uViewAz.value = Math.atan2(c.fwd[0], -c.fwd[2]);

  // ---- time + weather
  U.uTime.value = t;
  U.uWindT.value = v.windT;
  U.uGust.value = v.gust * (dawnShot ? 1.0 : 1.0);
  U.uSkyBlend.value = b;
  U.uStormDrift.value = v.stormDrift;
  U.uDawnDrift.value = v.dawnDrift;
  U.uFlash.value = v.flash;
  U.uRain.value = dawnShot ? v.rain : 1.0;
  U.uWave.value = dawnShot ? 0.12 + 0.88 * Math.min(Math.max((v.waveScale - 0.5) / 1.1, 0), 1) : (v.shot === 's2' ? 1.15 : 1.0);
  U.uWet.value = lerp(1.0, 0.75, b);
  U.uSunDir.value.set(...K.sunDir);
  U.uGapDir.value.set(...K.stormGapDir);
  U.uLtDir.value.set(...(v.shot === 's3' ? dirFromAzEl(40, 40) : dirFromAzEl(1.5, 9.5)));
  U.uFlashDir.value.set(-0.196, 0.819, -0.539).normalize();

  // ---- lights: storm dusk rim from the gap -> the low gold sun
  const gapKey = V3(K.stormGapDir).add(new THREE.Vector3(0, 0.12, 0)).normalize();
  const sunKey = V3(K.sunDir);
  U.uKeyDir.value.copy(gapKey.lerp(sunKey, ease((b - 0.3) / 0.4))).normalize();
  const stormKey = [0.62, 0.42, 0.40], dawnKey = [2.3, 1.5, 0.85];
  const kSun = dawnShot ? v.sun : 0;
  U.uKeyCol.value.set(...stormKey.map((x, i) => x * (1 - b) + dawnKey[i] * kSun));
  const ambTop = lerp3([0.12, 0.11, 0.2], [0.30, 0.31, 0.40], b), ambBot = lerp3([0.022, 0.024, 0.03], [0.16, 0.12, 0.09], b);
  const fill = dawnShot ? v.cliffFill : 0;
  U.uAmbTop.value.set(ambTop[0] + 0.05 * fill, ambTop[1] + 0.07 * fill, ambTop[2] + 0.12 * fill);
  U.uAmbBot.value.set(...ambBot);
  U.uShadowOn.value = v.shot === 's5' ? 1 : 0;
  U.uShadowBnd.value = v.shadowBnd ?? -1e5;
  U.uFogD.value = v.shot === 's2' ? 0.0022 : lerp(0.0009, 0.00009, b);
  U.uMistK.value = lerp(0.3, 0.03, b);
  {
    const fd = new THREE.Vector3(-c.fwd[0], 0.9, -c.fwd[2]).normalize().add(new THREE.Vector3(-0.3, 0, 0)).normalize();
    U.uFill2Dir.value.copy(fd);
    const fk = (1 - b) * (v.shot === 's2' ? 0 : 1);
    const fs = v.shot === 's4' ? 1.6 : (v.shot === 's1' ? 1.5 : 1.0);
    U.uFill2Col.value.set(0.34 * fk * fs, 0.25 * fk * fs, 0.13 * fk * fs);
  }

  TOWER_K.value = v.shot === 's1' || v.shot === 's2' ? 0.07 : (v.shot === 's3' ? 0.55 + 0.45 * Math.min(1, v.lamp) : (dawnShot ? 1.0 : 0.8));
  sea.extra.uFoamK.value = v.shot === 's2' ? 0.15 : (v.shot === 's4' ? 0.5 : 1.0);
  sea.extra.uGapGlint.value = v.shot === 's2' ? 1.0 : 0.35;
  sea.extra.uPoolK.value = 1.0;
  if (v.poolTarget) sea.extra.uPoolDir.value.copy(V3(v.poolTarget).sub(V3(K.lamp)).normalize());
  // ---- lamp + beam
  const lamp = K.lamp;
  U.uLampPos.value.set(...lamp);
  U.uLens.value = v.lens;
  U.uLampK.value = v.lamp * (dawnShot ? 0.08 : 1.0);
  U.uBeamK.value = v.beam;
  let beamMid = null;
  if (v.beamTarget && v.beam > 0) {
    const d = V3(v.beamTarget).sub(V3(lamp)).normalize();
    U.uBeamDir.value.copy(d);
    beamMid = V3(lamp).addScaledVector(d, 330).toArray();
  }
  cam.updateMatrixWorld();
  beam.update(v, lamp, cam);
  lampGlow.set(lamp, v.lens * (dawnShot ? 0.05 : 0.02), dawnShot ? 2.5 : 3.5);

  // ---- boats
  const storm = !dawnShot;
  boatStorm.group.visible = v.shot === 's4';   // in shots 1 and 3 it would only be a stray dot behind the grass
  boatS2.group.visible = v.shot === 's2';
  boatFar.group.visible = v.shot === 's6';
  const bt = v.shot === 's2' ? boatS2 : (dawnShot ? boatFar : boatStorm);
  if (v.boat) {
    bt.group.position.set(...v.boat);
    if (!dawnShot) {   // ride the swell of this sea (the export bobs on Blender's own waves)
      const amp = U.uWave.value;
      const y0 = seaHeight(v.boat[0], v.boat[2], t, amp);
      const dx = seaHeight(v.boat[0] + 2, v.boat[2], t, amp) - seaHeight(v.boat[0] - 2, v.boat[2], t, amp);
      const dz = seaHeight(v.boat[0], v.boat[2] + 2, t, amp) - seaHeight(v.boat[0], v.boat[2] - 2, t, amp);
      bt.group.position.y = y0 - 0.2;
      bt.group.userData.tilt = [dx / 4, dz / 4];
    }
    const head = dawnShot ? K.farBoatHeading : K.boatHeading;
    bt.group.rotation.set(0, head + (v.boatTurn || 0), 0);
    bt.group.rotateX(v.boatRoll || 0);
    if (!dawnShot && bt.group.userData.tilt) { bt.group.rotation.z += Math.atan(bt.group.userData.tilt[0]) * 0.8; bt.group.rotation.x += -Math.atan(bt.group.userData.tilt[1]) * 0.8; }
  }
  const lw = bt.lanternWorld();
  const lk = dawnShot ? 0.05 : 1.0;
  bt.lanM.uniforms.uI.value = dawnShot ? 2.0 : (v.shot === 's2' ? 120.0 : 60.0);
  U.uBoatLamp.value.set(...lw);
  U.uBoatLampK.value = lk;
  const s2k = Math.sqrt(TX.lanternStrength.s2 / 2500);
  lanternGlow.set(lw, (dawnShot || v.shot === 's1' || v.shot === 's3') ? 0 : (v.shot === 's2' ? 1.6 : 1.4), v.shot === 's2' ? 1.6 : 1.3);

  spray.set(v.shot === 's2' ? 1 : 0);
  gulls.update(v.gulls);
  rain.update(v, c.pos, beamMid);

  // ---- grass group for this shot
  for (const id of ['s1', 's3', 's4', 's5']) grass[id].visible = false;
  if (grass[v.shot]) grass[v.shot].visible = true;

  // ---- post
  grade(b);
  const exp = { s1: 0.95, s2: 1.05, s3: 1.0, s4: 0.95, s5: 1.0, s6: 0.85 }[v.shot];
  stage.setExposure(dawnShot ? lerp(1.15, exp, b) : exp);
  stage.setBloom(dawnShot ? 0.16 : 0.38, dawnShot ? 0.3 : 0.45, dawnShot ? 1.6 : 1.2);
  stage.setMaxCoc(v.shot === 's1' ? 40 : 24);
}

window.DUR = 14; window.FPS = FPS; window.SHOTS = SHOTS; window.W = 1080; window.H = 1920;
window.seek = async (t) => {
  update(t);
  stage.render(t);
  await new Promise((r) => requestAnimationFrame(() => r()));
};
window.__stage = stage; window.__beam = beam; window.__U = U; window.__at = at;
await window.seek(0);
