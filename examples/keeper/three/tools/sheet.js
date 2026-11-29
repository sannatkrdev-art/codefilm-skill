#!/usr/bin/env node
// node tools/sheet.js <frames dir> <out.jpg>
// Contact sheet from rendered frames (00000.png ...): one row per shot (early, middle, late), each cell
// labelled "<shot>  f<frame>  t=<s>". Shots come from shots.json in the frames dir (render.js writes it
// from window.SHOTS); without it, 9 frames spread over the film. Missing frames use the nearest one on disk
// (so an animatic made with --step works too).
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { ff, fail, label } from './lib.js';

const [dir, out] = process.argv.slice(2);
if (!dir || !out) fail('usage: node tools/sheet.js <frames dir> <out.jpg>');
const have = fs.readdirSync(dir).filter((f) => /^\d{5}\.png$/.test(f)).map((f) => parseInt(f, 10)).sort((a, b) => a - b);
if (!have.length) fail('no frames in ' + dir);
const meta = fs.existsSync(path.join(dir, 'shots.json')) ? JSON.parse(fs.readFileSync(path.join(dir, 'shots.json'), 'utf8')) : {};
const FPS = meta.fps || 24;
const last = have[have.length - 1];
let shots = meta.shots && meta.shots.length ? meta.shots : null;
if (!shots) { const d = (last + 1) / FPS; shots = [0, 1, 2].map((k) => ({ id: `part ${k + 1}`, t0: d * k / 3, t1: d * (k + 1) / 3 })); }
const nearest = (f, a, b) => {           // prefer frames inside this shot
  const pool = have.filter((x) => x >= a && x <= b);
  const p = pool.length ? pool : have;
  return p.reduce((m, x) => (Math.abs(x - f) < Math.abs(m - f) ? x : m), p[0]);
};

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'sheet-'));
let n = 0;
for (const s of shots) {
  const f0 = Math.ceil(s.t0 * FPS - 1e-9), f1 = Math.max(f0, Math.ceil(s.t1 * FPS - 1e-9) - 1);
  const m = Math.min(4, Math.floor((f1 - f0) / 4));
  for (const want of [f0 + m, Math.round((f0 + f1) / 2), f1 - m]) {
    const f = nearest(want, f0, f1);
    const src = path.join(dir, String(f).padStart(5, '0') + '.png');
    ff(['-i', src, '-vf', `scale=300:-2:flags=lanczos${label(`${s.id}  f${f}  t=${(f / FPS).toFixed(2)}s`, 17)}`,
      path.join(tmp, `c_${String(n++).padStart(3, '0')}.png`)]);
  }
}
ff(['-framerate', '1', '-i', path.join(tmp, 'c_%03d.png'), '-vf', `tile=3x${shots.length}:padding=4:margin=4:color=0x101018`, '-frames:v', '1', '-q:v', '3', out]);
fs.rmSync(tmp, { recursive: true, force: true });
console.log('wrote', out);
