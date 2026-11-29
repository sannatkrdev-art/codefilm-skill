// Shared helpers for the film tools (headless Chrome + ffmpeg). ES module, run with node.
// Chrome is found via the CHROME env var, then the usual install paths, then PATH.
// ffmpeg and ffprobe come from FFMPEG / FFPROBE env vars, else PATH.
import path from 'node:path';
import fs from 'node:fs';
import { spawnSync } from 'node:child_process';
import { pathToFileURL, fileURLToPath } from 'node:url';
import puppeteer from 'puppeteer-core';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function which(name) {
  const r = spawnSync('/bin/sh', ['-c', `command -v "${name}"`], { encoding: 'utf8' });
  return r.status === 0 ? r.stdout.trim() : null;
}

export function findChrome() {
  if (process.env.CHROME && fs.existsSync(process.env.CHROME)) return process.env.CHROME;
  const known = [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary',
    '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser',
  ];
  for (const p of known) if (fs.existsSync(p)) return p;
  for (const n of ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome']) {
    const p = which(n);
    if (p) return p;
  }
  return null;
}

export const FFMPEG = process.env.FFMPEG || which('ffmpeg') || 'ffmpeg';
export const FFPROBE = process.env.FFPROBE || which('ffprobe') || 'ffprobe';
export const ROOT = path.resolve(__dirname, '..');

// A bold font for labels on sheets. Labels are skipped when none is found.
export const FONT = [
  process.env.FONT,
  '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
  '/System/Library/Fonts/Helvetica.ttc',
  '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
  '/usr/share/fonts/TTF/DejaVuSans-Bold.ttf',
].find((p) => p && fs.existsSync(p)) || null;

// drawtext filter for a label, or '' when there is no font
export function label(text, size = 22) {
  if (!FONT) return '';
  const t = String(text).replace(/\\/g, '\\\\').replace(/:/g, '\\:').replace(/'/g, '');
  return `,drawtext=fontfile='${FONT}':text='${t}':x=8:y=8:fontsize=${size}:fontcolor=0xfffaf0:box=1:boxcolor=0x101018@0.7:boxborderw=5`;
}

export async function launch({ width = 1080, height = 1920 } = {}) {
  const exe = findChrome();
  if (!exe) fail('Chrome or Chromium not found. Install Google Chrome, or set CHROME=/path/to/chrome');
  return puppeteer.launch({
    executablePath: exe,
    headless: true,
    args: [
      '--allow-file-access-from-files',
      '--hide-scrollbars',
      '--autoplay-policy=no-user-gesture-required',
      '--enable-unsafe-swiftshader',
      '--ignore-gpu-blocklist',
    ],
    defaultViewport: { width, height, deviceScaleFactor: 1 },
    protocolTimeout: 180000,
  });
}

// Opens a page, prints page errors, waits for window.seek. Returns { page, errors }.
export async function openFilm(browser, file, { quiet = false } = {}) {
  const page = await browser.newPage();
  const errors = [];
  const optional = (s) => /timeline\.json|ERR_FILE_NOT_FOUND|favicon/.test(s);
  page.on('pageerror', (e) => { errors.push(String(e && e.message || e)); console.error('[page error]', e && e.message || e); });
  page.on('console', (m) => {
    if (m.type() === 'error' && optional(m.text())) return;
    if (m.type() === 'error') { errors.push(m.text()); console.error('[console error]', m.text()); }
    else if (!quiet && (m.type() === 'warn' || m.type() === 'warning')) console.warn('[console warn]', m.text());
  });
  page.on('requestfailed', (r) => { if (optional(r.url())) return; errors.push('request failed: ' + r.url()); console.error('[request failed]', r.url(), r.failure() && r.failure().errorText); });
  const url = pathToFileURL(path.resolve(file)).href;
  await page.goto(url, { waitUntil: 'load', timeout: 120000 });
  await page.waitForFunction('typeof window.seek === "function"', { timeout: 120000 });
  // the page may declare its own frame size (window.W, window.H); match the viewport to it
  const size = await page.evaluate(() => [window.W || 0, window.H || 0]);
  const vp = page.viewport();
  if (size[0] > 0 && size[1] > 0 && (size[0] !== vp.width || size[1] !== vp.height)) {
    await page.setViewport({ width: size[0], height: size[1], deviceScaleFactor: 1 });
  }
  return { page, errors };
}

// The film's contract, read from the page: DUR (s), FPS, SHOTS [{id, t0, t1}], W, H.
export async function filmInfo(page) {
  return page.evaluate(() => ({
    DUR: window.DUR, FPS: window.FPS || 24, SHOTS: window.SHOTS || null,
    W: window.W || window.innerWidth, H: window.H || window.innerHeight,
  }));
}

export function ff(args, { quiet = true } = {}) {
  const r = spawnSync(FFMPEG, ['-hide_banner', '-y', ...args], { encoding: 'utf8', maxBuffer: 1 << 28 });
  if (r.status !== 0) {
    if (!quiet) console.error(r.stderr);
    const err = new Error('ffmpeg failed: ' + (r.stderr || '').split('\n').slice(-8).join('\n'));
    err.stderr = r.stderr;
    throw err;
  }
  return r;
}

export function fail(msg) { console.error('ERROR: ' + msg); process.exit(1); }

export function mkdirp(d) { fs.mkdirSync(d, { recursive: true }); }
