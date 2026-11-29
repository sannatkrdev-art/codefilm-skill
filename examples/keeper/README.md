# Worked example: The Keeper

A 14 s, 1080x1920, 24 fps film made only from code: a storm at dusk, a dark lighthouse, a lost boat's
lantern; the lamp wakes, the beam finds the boat, the storm breaks into a gold dawn.

- `BIBLE.md`: the brief, story, shot table, look, rules and review gate.
- `notes/`: render times per shot, the style-frame log (what was tried and what was still wrong), and
  the review table (PASS, FIXED, HIDDEN, CUT per element). Read these for the lessons.
- `blender/`: the Blender + Python film (Cycles). `./film.sh out/frames default 100 1` renders all
  336 frames (about 7 hours on an Apple M4 laptop); `./film.sh out/anim 16 50 4` makes the animatic;
  `tools/score.py` makes the sound; `tools/encode.sh` encodes.
- `three/`: the same film as one three.js page (`advanced.html`, `src/`). Its timeline comes from
  `data/fallback.js`, computed from the Blender film's own motion by `tools/export_fallback.py`.
  `node tools/render.js advanced.html out/keeper.mp4` renders it in a few minutes (run
  `scripts/setup.sh` first, it links `node_modules`).
