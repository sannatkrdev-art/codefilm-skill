#!/usr/bin/env node
// node tools/shoot.js <page.html> <out.jpg> <t1,t2,...> [cols] [--full]
// Opens the page in headless Chrome, seeks to each time, screenshots, and tiles the frames into one
// grid JPG (cells 360 px wide, time label burnt in). With --full it also keeps each frame at full size
// next to the sheet as <out>_t<time>.png (use this for style frames).
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { launch, openFilm, ff, fail, mkdirp, label } from './lib.js';

async function main() {
  const argv = process.argv.slice(2);
  const full = argv.includes('--full');
  const [page_, out, times_, cols_] = argv.filter((a) => a !== '--full');
  if (!page_ || !out || !times_) fail('usage: node tools/shoot.js <page.html> <out.jpg> <t1,t2,...> [cols] [--full]');
  if (!fs.existsSync(page_)) fail('page not found: ' + page_);
  const times = times_.split(',').map((s) => s.trim()).filter(Boolean).map(Number);
  if (!times.length || times.some((t) => !Number.isFinite(t))) fail('bad time list: ' + times_);
  const cols = Math.max(1, Math.min(times.length, cols_ ? parseInt(cols_, 10) : 3));
  const rows = Math.ceil(times.length / cols);

  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'shoot-'));
  const browser = await launch();
  let errors = [];
  const t0 = Date.now();
  try {
    const film = await openFilm(browser, page_);
    errors = film.errors;
    for (let i = 0; i < times.length; i++) {
      await film.page.evaluate((t) => window.seek(t), times[i]);
      const f = path.join(tmp, `raw_${String(i).padStart(3, '0')}.png`);
      await film.page.screenshot({ path: f, type: 'png' });
    }
  } finally {
    await browser.close().catch(() => {});
  }
  const secs = (Date.now() - t0) / 1000;

  mkdirp(path.dirname(path.resolve(out)));
  for (let i = 0; i < times.length; i++) {
    const raw = path.join(tmp, `raw_${String(i).padStart(3, '0')}.png`);
    if (full) fs.copyFileSync(raw, out.replace(/\.[^.]+$/, '') + `_t${times[i].toFixed(2)}.png`);
    ff(['-i', raw, '-vf', `scale=360:-2:flags=lanczos${label(`t=${times[i].toFixed(2)}s`, 24)}`,
      path.join(tmp, `cell_${String(i).padStart(3, '0')}.png`)]);
  }
  ff(['-framerate', '1', '-i', path.join(tmp, 'cell_%03d.png'),
    '-vf', `tile=${cols}x${rows}:padding=4:margin=4:color=0x101018`, '-frames:v', '1', '-q:v', '3', out]);
  fs.rmSync(tmp, { recursive: true, force: true });

  console.log(`wrote ${out}  (${times.length} frames, ${cols}x${rows}, page open + shots ${secs.toFixed(1)} s)`);
  if (errors.length) fail(`${errors.length} page error(s), see above`);
}

main().catch((e) => fail(e.stack || String(e)));
