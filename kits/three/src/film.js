// The film's timing and every animated value, in one place.
// Rule: everything is a pure function of the film time t (seconds). No clocks, no Math.random at
// render time, no state carried from the last frame. seek(t) must give the same picture every time.

export const FPS = 24;          // change it here only; the tools read window.FPS
export const DUR = 6.0;         // seconds
export const W = 1080, H = 1920;
export const SHOTS = [          // id, start, end (seconds)
  { id: 's1', t0: 0.0, t1: 3.0 },
  { id: 's2', t0: 3.0, t1: 6.0 },
];

export const clamp01 = (x) => Math.min(Math.max(x, 0), 1);
export const ease = (x) => { x = clamp01(x); return x * x * (3 - 2 * x); };
export const lerp = (a, b, k) => a + (b - a) * k;
export const lerp3 = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);

// smooth noise in -1..1 from a few sines: a pure function of t (camera breathing, gusts)
export function wobble(t, seed = 0, freq = 1) {
  const f = [1.0, 1.7, 2.9, 4.3], a = [0.5, 0.25, 0.15, 0.1];
  let s = 0;
  for (let i = 0; i < 4; i++) s += a[i] * Math.sin(2 * Math.PI * f[i] * freq * t + seed * 12.9898 * (i + 1));
  return s;
}

export function shotAt(t) {
  const f = Math.floor(t * FPS + 1e-4);
  for (const s of SHOTS) if (f >= Math.ceil(s.t0 * FPS - 1e-9) && f <= Math.ceil(s.t1 * FPS - 1e-9) - 1) return s;
  return SHOTS[SHOTS.length - 1];
}
