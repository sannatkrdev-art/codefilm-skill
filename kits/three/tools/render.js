#!/usr/bin/env node
// node tools/render.js <page.html> <out.mp4> [audio.wav] [--step N] [--keep]
// Renders every frame (window.DUR seconds at window.FPS, default 24) to out/frames/<name>/NNNNN.png.
// Restart-safe:
//  - frames that already exist are skipped (written to .tmp.png first, so a crash never leaves half a frame)
//  - the browser is relaunched if it dies or hangs, and restarted every 150 frames
// --step N renders only every Nth frame and holds it (an animatic). Then checks the frame count,
// encodes H.264 (crf 16, yuv420p, faststart) with optional AAC 192k audio normalised to -14 LUFS,
// scans every frame's brightness, prints seconds per frame, and writes shots.json for tools/sheet.js.
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { spawnSync } from 'node:child_process';
import { launch, openFilm, filmInfo, ff, fail, mkdirp, ROOT, FFPROBE } from './lib.js';

const RESTART_EVERY = 150;
const FRAME_TIMEOUT = 90000;
const MAX_TRIES = 5;
const DARK = 25;      // average luma (0-255) below this = warning
const JUMP = 28;      // luma jump vs. both neighbours above this = warning

const withTimeout = (p, ms, what) => Promise.race([
  p, new Promise((_, rej) => setTimeout(() => rej(new Error(`timeout after ${ms} ms: ${what}`)), ms)),
]);

class Session {
  constructor(page) { this.pageFile = page; this.browser = null; this.film = null; this.count = 0; }
  async open() {
    this.browser = await launch();
    this.died = new Promise((_, rej) => this.browser.on('disconnected', () => { this.film = null; rej(new Error('browser disconnected')); }));
    this.died.catch(() => {});
    this.film = await openFilm(this.browser, this.pageFile, { quiet: true });
    this.count = 0;
  }
  async close() {
    const b = this.browser;
    this.browser = null; this.film = null;
    if (!b) return;
    try { await withTimeout(b.close(), 10000, 'browser.close'); }
    catch { try { b.process() && b.process().kill('SIGKILL'); } catch {} }
  }
  async ensure() {
    if (this.film && this.browser && this.browser.connected && this.count < RESTART_EVERY) return;
    if (this.browser) await this.close();
    await this.open();
  }
}

const frameName = (i) => String(i).padStart(5, '0') + '.png';

async function renderFrames(pageFile, dir, step) {
  const s = new Session(pageFile);
  await s.open();
  const info = await filmInfo(s.film.page);
  if (!(info.DUR > 0)) fail('window.DUR is missing or not positive: ' + info.DUR);
  const FPS = info.FPS;
  const total = Math.round(info.DUR * FPS);
  fs.writeFileSync(path.join(dir, 'shots.json'), JSON.stringify({ fps: FPS, dur: info.DUR, shots: info.SHOTS }, null, 1));
  for (const f of fs.readdirSync(dir)) if (f.endsWith('.tmp.png')) fs.rmSync(path.join(dir, f));
  const want = [];
  for (let i = 0; i < total; i++) if (i % step === 0) want.push(i);
  const have = want.filter((i) => fs.existsSync(path.join(dir, frameName(i))) && fs.statSync(path.join(dir, frameName(i))).size > 0);
  console.log(`DUR=${info.DUR}s at ${FPS} fps = ${total} frames${step > 1 ? `, every ${step}th (${want.length})` : ''}; ${have.length} already on disk in ${path.relative(process.cwd(), dir) || dir}/`);

  const t0 = Date.now();
  let done = 0, relaunches = 0;
  for (const i of want) {
    const file = path.join(dir, frameName(i));
    if (fs.existsSync(file) && fs.statSync(file).size > 0) continue;
    for (let tries = 1; ; tries++) {
      try {
        await s.ensure();
        const tmp = file.replace(/\.png$/, '.tmp.png');
        await withTimeout(Promise.race([s.film.page.evaluate((t) => window.seek(t), i / FPS), s.died]), FRAME_TIMEOUT, `seek(${i / FPS})`);
        await withTimeout(Promise.race([s.film.page.screenshot({ path: tmp, type: 'png' }), s.died]), FRAME_TIMEOUT, 'screenshot');
        fs.renameSync(tmp, file);
        s.count++; done++;
        break;
      } catch (e) {
        console.error(`frame ${i}: try ${tries} failed: ${String(e.message || e).split('\n')[0]}`);
        if (tries >= MAX_TRIES) { await s.close(); throw new Error(`frame ${i} failed ${MAX_TRIES} times, giving up`); }
        relaunches++;
        await s.close();
      }
    }
    if (done % 24 === 0) process.stdout.write(`  frame ${i + 1}/${total}  (${((Date.now() - t0) / 1000 / done).toFixed(2)} s per frame)\n`);
  }
  await s.close();
  const secs = (Date.now() - t0) / 1000;
  if (done) console.log(`rendered ${done} new frames in ${secs.toFixed(1)} s = ${(secs / done).toFixed(2)} s per frame (use this with estimate.py --calibrate), ${relaunches} relaunch(es)`);
  return { info, total, want };
}

function measure(file) {
  const r = ff(['-nostats', '-i', file, '-af', 'ebur128=peak=true', '-f', 'null', '-']);
  const s = r.stderr.slice(r.stderr.lastIndexOf('Summary:'));
  return { I: +(s.match(/I:\s+(-?[\d.]+) LUFS/) || [])[1], TP: +(s.match(/Peak:\s+(-?[\d.]+) dBFS/) || [])[1] };
}

function encode(listDir, out, wav, fps, dur) {
  const args = ['-framerate', String(fps), '-i', path.join(listDir, '%05d.png')];
  if (wav) args.push('-i', wav);
  args.push('-map', '0:v:0');
  if (wav) args.push('-map', '1:a:0', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000');
  args.push('-c:v', 'libx264', '-preset', 'slow', '-crf', '16', '-pix_fmt', 'yuv420p', '-r', String(fps),
    '-movflags', '+faststart', '-t', String(dur), out);
  ff(args);
}

function probe(out) {
  const r = spawnSync(FFPROBE, ['-v', 'error', '-count_frames', '-show_entries', 'stream=codec_type,codec_name,width,height,nb_read_frames:format=duration', '-of', 'json', out], { encoding: 'utf8' });
  if (r.status !== 0) throw new Error('ffprobe failed: ' + r.stderr);
  return JSON.parse(r.stdout);
}

function brightnessCheck(out, fps) {
  const r = ff(['-nostats', '-i', out, '-vf', 'signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-', '-an', '-f', 'null', '-']);
  const y = [...r.stdout.matchAll(/YAVG=([\d.]+)/g)].map((m) => +m[1]);
  const dark = [], jump = [];
  y.forEach((v, i) => {
    if (v < DARK) dark.push(i);
    if (i > 0 && i < y.length - 1 && Math.abs(v - y[i - 1]) > JUMP && Math.abs(v - y[i + 1]) > JUMP) jump.push(i);
  });
  const fmt = (list) => list.map((i) => `${i} (t=${(i / fps).toFixed(2)}s, Y=${y[i].toFixed(1)})`).join(', ');
  console.log(`brightness: ${y.length} frames, mean Y ${(y.reduce((a, b) => a + b, 0) / Math.max(1, y.length)).toFixed(1)}, min ${Math.min(...y).toFixed(1)}, max ${Math.max(...y).toFixed(1)}`);
  if (dark.length) console.warn(`WARNING: ${dark.length} frame(s) darker than ${DARK}: ${fmt(dark.slice(0, 20))}${dark.length > 20 ? ' ...' : ''}`);
  if (jump.length) console.warn(`WARNING: ${jump.length} single-frame brightness jump(s) > ${JUMP}: ${fmt(jump)}`);
  if (!dark.length && !jump.length) console.log('brightness: no dark frames, no single-frame jumps');
  return y.length;
}

async function main() {
  const argv = process.argv.slice(2);
  let step = 1, keep = false;
  const pos = [];
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--step') step = Math.max(1, parseInt(argv[++i], 10) || 1);
    else if (argv[i] === '--keep') keep = true;
    else pos.push(argv[i]);
  }
  const [pageFile, out, wav] = pos;
  if (!pageFile || !out) fail('usage: node tools/render.js <page.html> <out.mp4> [audio.wav] [--step N] [--keep]');
  if (!fs.existsSync(pageFile)) fail('page not found: ' + pageFile);
  if (wav && !fs.existsSync(wav)) fail('audio not found: ' + wav);
  const name = path.basename(out).replace(/\.[^.]+$/, '');
  const dir = path.join(ROOT, 'out', 'frames', name);
  mkdirp(dir);
  mkdirp(path.dirname(path.resolve(out)));

  const { info, total, want } = await renderFrames(pageFile, dir, step);
  const missing = want.filter((i) => !fs.existsSync(path.join(dir, frameName(i))));
  if (missing.length) fail(`missing frames: ${missing.slice(0, 20).join(', ')}`);

  // with --step, hold each frame until the next one (links in a temp dir)
  let listDir = dir, tmp = null;
  if (step > 1) {
    tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'hold-'));
    for (let i = 0; i < total; i++) fs.symlinkSync(path.join(dir, frameName(i - (i % step))), path.join(tmp, frameName(i)));
    listDir = tmp;
  }
  console.log('encoding ' + out + ' ...');
  encode(listDir, out, wav, info.FPS, info.DUR);
  if (tmp) fs.rmSync(tmp, { recursive: true, force: true });
  const p = probe(out);
  const v = p.streams.find((s) => s.codec_type === 'video');
  const a = p.streams.find((s) => s.codec_type === 'audio');
  if (!v) fail('encode produced no video stream');
  if (wav && !a) fail('encode produced no audio stream');
  console.log(`wrote ${out}: ${(+p.format.duration).toFixed(3)} s, ${v.codec_name} ${v.width}x${v.height}, ${v.nb_read_frames} frames (expected ${total})` + (a ? `, audio ${a.codec_name}` : ', no audio'));
  if (+v.nb_read_frames !== total) console.warn(`WARNING: frame count ${v.nb_read_frames} is not ${total}`);
  if (wav) { const m = measure(out); console.log(`audio: ${m.I} LUFS integrated, true peak ${m.TP} dBFS`); }
  brightnessCheck(out, info.FPS);
  if (!keep) console.log(`frames kept in ${dir} (delete when the film is approved)`);
}

main().catch((e) => fail(e.stack || String(e)));
