#!/usr/bin/env node
// node tools/peek.js <page.html> <t> <out.png> [js expression evaluated after seek; prints result]
import { launch, openFilm, fail } from './lib.js';
const [page_, t, out, expr] = process.argv.slice(2);
const b = await launch();
try {
  const f = await openFilm(b, page_);
  await f.page.evaluate((t) => window.seek(t), +t);
  if (expr) console.log(JSON.stringify(await f.page.evaluate(expr), null, 1));
  if (out && out !== '-') await f.page.screenshot({ path: out });
} finally { await b.close(); }
