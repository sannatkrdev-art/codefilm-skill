// Shared timeline for the three.js page: shot times, cameras and every animated value.
// Source of truth, in order:
//   1. ../blender/out/timeline.json  (exported by the Blender film, per frame) when present
//   2. data/fallback.js                       (tools/export_fallback.py: a mirror of film.py's motion)
// Values are stored per frame in Blender coordinates (Z up) and converted here to three.js (Y up):
//   three(x, y, z) = blender(x, z, -y)
import fallback from '../data/fallback.js';

export const FPS = 24;
export const DUR = 14.0;
export const NFRAMES = 336;
export const SHOTS = [
  { id: 's1', t0: 0.0, t1: 2.2 },
  { id: 's2', t0: 2.2, t1: 4.4 },
  { id: 's3', t0: 4.4, t1: 6.4 },
  { id: 's4', t0: 6.4, t1: 9.0 },
  { id: 's5', t0: 9.0, t1: 11.5 },
  { id: 's6', t0: 11.5, t1: 14.0 },
];

// Blender (Z up) -> three (Y up)
export const b2t = (v) => (v ? [v[0], v[2], -v[1]] : null);

export function shotAt(t) {
  const f = frameIndex(t);
  for (const s of SHOTS) if (f >= Math.ceil(s.t0 * FPS - 1e-9) && f <= Math.ceil(s.t1 * FPS - 1e-9) - 1) return s;
  return SHOTS[SHOTS.length - 1];
}
export function frameIndex(t) { return Math.max(0, Math.min(NFRAMES - 1, Math.floor(t * FPS + 1e-4))); }

const ease = (x) => { x = Math.min(Math.max(x, 0), 1); return x * x * (3 - 2 * x); };

// ---------------------------------------------------------------- terrain (Blender XY grid)
function decodeI16(b64) {
  const bin = atob(b64);
  const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return new Int16Array(u8.buffer);
}
const T = fallback.terrain;
const TZ = decodeI16(T.z), TS = decodeI16(T.s);
function bilerp(arr, scale, bx, by) {
  const gx = Math.min(Math.max((bx - T.x0) / T.step, 0), T.nx - 1.001);
  const gy = Math.min(Math.max((by - T.y0) / T.step, 0), T.ny - 1.001);
  const ix = Math.floor(gx), iy = Math.floor(gy), fx = gx - ix, fy = gy - iy;
  const i = iy * T.nx + ix;
  const a = arr[i], b = arr[i + 1], c = arr[i + T.nx], d = arr[i + T.nx + 1];
  return ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy) * scale;
}
export const terrain = {
  ...T, zArr: TZ, sArr: TS,
  // height (metres) and signed distance from the cliff edge (+ inland) at Blender (x, y)
  heightB: (bx, by) => bilerp(TZ, T.zscale, bx, by),
  inlandB: (bx, by) => bilerp(TS, T.sscale, bx, by),
  // same, at three.js (x, z)
  height: (x, z) => bilerp(TZ, T.zscale, x, -z),
  inland: (x, z) => bilerp(TS, T.sscale, x, -z),
};

// ---------------------------------------------------------------- constants (converted)
const K = fallback.consts;
export const consts = {
  lighthouse: [K.lighthouse[0], K.lh_ground, -K.lighthouse[1]],   // base centre on the ground
  lhGround: K.lh_ground,
  towerH: K.tower_h,
  lamp: b2t(K.lamp),
  boatStorm: b2t(K.boat_storm),
  boatS2: b2t(K.boat_s2),
  boatHeading: K.boat_heading,          // radians about the up axis, Blender convention
  farBoat: b2t(K.far_boat),
  farBoatHeading: K.far_boat_heading,
  // sun direction (toward the sun) at dawn; azimuth 0 = +Y blender = -Z three, 90 = +X
  sunDir: (() => {
    const e = K.sun_el * Math.PI / 180, a = K.sun_az * Math.PI / 180;
    return [Math.sin(a) * Math.cos(e), Math.sin(e), -Math.cos(a) * Math.cos(e)];
  })(),
  stormGapDir: (() => {
    const e = K.storm_gap_el * Math.PI / 180, a = K.storm_gap_az * Math.PI / 180;
    return [Math.sin(a) * Math.cos(e), Math.sin(e), -Math.cos(a) * Math.cos(e)];
  })(),
  windDir: [K.wind_dir[0], -K.wind_dir[1]],   // in three XZ
  rainDir: b2t(K.rain_dir),
  coast: K.coast.map((p) => [p[0], -p[1]]),   // three XZ
  dawnCam: b2t(K.dawn_cam),
  plateau: K.plateau,
};

// ---------------------------------------------------------------- per-frame values
let FRAMES = fallback.frames.map(convertFallback);
export let SOURCE = 'fallback (film.py mirror)';

function convertFallback(v) {
  return {
    f: v.f, t: v.t, shot: v.shot, lt: v.lt,
    cam: { pos: b2t(v.cam.pos), fwd: b2t(v.cam.fwd), up: b2t(v.cam.up), fov: v.cam.fov },
    focus: v.focus, fstop: v.fstop, lensMM: v.lens_mm,
    flash: v.flash, lamp: v.lamp, beam: v.beam, lens: v.lens,
    beamTarget: b2t(v.beam_target), poolTarget: b2t(v.pool_target),
    boat: b2t(v.boat), boatTurn: v.boat_turn, boatRoll: v.boat_roll,
    skyBlend: v.sky_blend, stormDrift: v.storm_drift, dawnDrift: v.dawn_drift,
    rain: v.rain, waveScale: v.wave_scale, gust: v.gust, windT: v.wind_t,
    sun: v.sun, cliffFill: v.cliff_fill, exposure: v.exposure, shadowBnd: v.shadow_bnd,
    gulls: v.gulls ? v.gulls.map((g) => ({ p: b2t(g.slice(0, 3)), span: g[3], flap: g[4] })) : null,
  };
}

// Merge the Blender export over the fallback. Accepts the camera as pos/location + fwd/forward + up
// (+ fov in degrees, or lens in mm with a 36 mm sensor) and any animated value whose key matches ours
// (snake_case or camelCase). Coordinates are assumed Z up unless the file says up: "Y".
// Merge the Blender export (../blender/tools/export_timeline.py) over
// the fallback, frame by frame. Blender world, Z up; converted with b2t. Values the export does not
// carry (gulls, cloud-shadow edge, boat roll) stay from the film.py mirror.
const BEAM_FULL = 2.4e9;      // storm.py beam energy = intensity 1
const GLOW_FULL = 16000;      // storm.py LampGlow energy
const FLASH_FULL = 22;        // film.py flash light power
export const extra = { lanternR: { s2: 0.5, storm: 0.35 }, lanternStrength: { s2: 2500, storm: 300 } };
function mergeBlender(j) {
  const list = j.frames || [];
  const opt = (s, k) => j.shots && j.shots[s] && j.shots[s].options && j.shots[s].options[k];
  if (opt('s2', 'lantern_r') != null) extra.lanternR.s2 = +opt('s2', 'lantern_r');
  if (opt('s2', 'lantern') != null) extra.lanternStrength.s2 = +opt('s2', 'lantern');
  if (!list.length || !list[0].camera) return 0;
  // the dawn sun's brightest value = 1
  let sunMax = 0;
  for (const e of list) if (e.sun && e.sun.intensity > sunMax) sunMax = e.sun.intensity;
  let n = 0;
  for (const e of list) {
    const fr = FRAMES[e.frame];
    if (!fr) continue;
    const c = e.camera;
    fr.cam = { pos: b2t(c.position), fwd: b2t(c.forward), up: b2t(c.up), fov: c.vfov_deg };
    fr.focus = c.focus_distance; fr.fstop = c.fstop; fr.lensMM = c.lens_mm;
    if (e.beam) {
      fr.beam = e.beam.on ? e.beam.intensity / BEAM_FULL : 0;
      const o = e.beam.origin, d = e.beam.direction;
      if (o && d) fr.beamTarget = b2t([o[0] + d[0] * 100, o[1] + d[1] * 100, o[2] + d[2] * 100]);
      const pd = e.beam.pool && e.beam.pool.direction;
      if (o && pd) fr.poolTarget = b2t([o[0] + pd[0] * 100, o[1] + pd[1] * 100, o[2] + pd[2] * 100]);
    }
    if (e.lamp) {
      fr.lens = e.lamp.lens_emission;
      if (e.lamp.lamp_glow_energy != null && fr.shot !== 's5' && fr.shot !== 's6') fr.lamp = e.lamp.lamp_glow_energy / GLOW_FULL;
      if (fr.shot === 's5' || fr.shot === 's6') fr.lamp = e.lamp.lens_emission / 6;
    }
    if (e.lightning) fr.flash = e.lightning.flash_light_energy != null ? e.lightning.flash_light_energy / FLASH_FULL : e.lightning.intensity;
    if (e.rain && e.rain.amount != null) fr.rain = e.rain.amount;
    if (e.wind) { if (e.wind.t != null) fr.windT = e.wind.t; if (e.wind.strength != null) fr.gust = e.wind.strength; }
    if (e.sky) {
      if (e.sky.storm_to_dawn != null) fr.skyBlend = e.sky.storm_to_dawn;
      if (e.sky.storm_drift != null) fr.stormDrift = e.sky.storm_drift;
      if (e.sky.dawn_drift != null) fr.dawnDrift = e.sky.dawn_drift;
    }
    if (e.sun && sunMax > 0) fr.sun = e.sun.intensity / sunMax;
    if (e.exposure != null) fr.exposure = e.exposure;
    // boats: the root follows from the lantern light (coast.small_boat: lantern = root + R(heading) (-0.3 L, 0, 1.3) s)
    const bl = e.boats || {};
    const lant = (fr.shot === 's5' || fr.shot === 's6') ? (bl.FarBoatLanternLight || null) : (bl.BoatLanternLight || null);
    if (lant && lant.position) {
      const far = fr.shot === 's5' || fr.shot === 's6';
      const sc = far ? 1.6 : 1.0, L = 5.5 * sc;
      const h = (far ? K.far_boat_heading : K.boat_heading) + (fr.boatTurn || 0);
      const lp = lant.position;
      fr.boat = b2t([lp[0] + Math.cos(h) * L * 0.3, lp[1] + Math.sin(h) * L * 0.3, lp[2] - 0.01 - 1.3 * sc]);
    }
    const oc = e.ocean && e.ocean.Ocean && e.ocean.Ocean.ocean_modifiers;
    if (oc && oc.length && (fr.shot === 's5' || fr.shot === 's6')) fr.waveScale = oc[0].wave_scale;
    n++;
  }
  return n;
}

export async function loadTimeline() {
  try {
    // XHR, not fetch: Chrome's fetch refuses file:// even with --allow-file-access-from-files
    const txt = await new Promise((res, rej) => {
      const x = new XMLHttpRequest();
      x.open('GET', new URL('../../blender/out/timeline.json', import.meta.url).href);
      x.onload = () => ((x.status === 0 || x.status === 200) && x.responseText ? res(x.responseText) : rej(new Error('no file')));
      x.onerror = () => rej(new Error('no file'));
      x.send();
    });
    {
      const j = JSON.parse(txt);
      const n = mergeBlender(j);
      if (n) SOURCE = `blender/out/timeline.json (${j.generated}, ${n} frames merged over the fallback)`;
    }
  } catch (e) { /* no export yet: keep the fallback */ }
  return SOURCE;
}

export function at(t) {
  const fr = FRAMES[frameIndex(t)];
  return fr;
}

export { ease };
