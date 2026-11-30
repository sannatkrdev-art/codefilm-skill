# codefilm

<p align="center"><img src="assets/demo.gif" alt="Basic prompt vs codefilm" width="480"></p>

A Claude Code skill that turns one prompt into a short animated film made only from code, and gives you an MP4.

No image files, no 3D models, no sound files. Everything you see and hear is made by code: three.js
shaders, or Blender driven by Python, and a small synthesiser for the sound.

## What it does
1. **Rewrites your prompt** into a film brief that suits code: landscape, sea, sky, weather, light,
   grass, simple buildings, small or silhouetted characters. It tells you what it changed and why.
2. **Shows render times** for each engine, length and frame rate, and lets you pick.
3. **Plans the film**: a bible with a shot table, a look and a review gate.
4. **Shows you style frames first.** Nothing else is built until you say yes.
5. **Checks motion** with a cheap animatic.
6. **Renders the final film**, restart-safe, one render at a time.
7. **Makes the sound** from a cue list (wind, rain, sea, thunder, bells, pads, hits) and encodes for phones.
8. **Reviews its own work**: frame count, loudness, brightness jumps, a contact sheet, and the question
   "would a viewer on a phone point at anything and say that looks fake?" Then it tells you the weak spots.

## Install
```bash
git clone https://github.com/sannatkrdev-art/codefilm-skill.git ~/.claude/skills/codefilm
```
```bash
~/.claude/skills/codefilm/scripts/setup.sh
```
Needs ffmpeg, Node 18+, Chrome or Chromium, and Python 3. Blender (4.2+, tested on 5.3) is optional;
without it you get the three.js engine only. Built and tested on macOS (Apple Silicon); Linux should work.

## Use
In Claude Code, say: "Make a short film: a lighthouse in a storm finds a lost boat." The skill asks a
few questions and takes it from there.

## Engines and render time
For a 14 s film at 24 fps (336 frames, 1080x1920), on an Apple M4 laptop:

| Engine | Look | Per frame | Whole film |
|---|---|---|---|
| `three` | real-time shading, fastest | 0.4 to 0.7 s | a few minutes |
| `blender-eevee` | middle | about 30 s | about 3 hours |
| `blender-cycles` | finest light and detail | 50 to 160 s | a night |

Frames = seconds x fps, so 30 fps costs 25% more than 24. `scripts/estimate.py` prints the table for
any length and frame rate, and `--calibrate` replaces these numbers with ones measured on your machine.

## What is inside
- `SKILL.md`: the nine stages the skill follows.
- `references/`: subjects that suit code, look rules (junior vs artist), bible template, Blender and
  three.js rules, review gate, how to brief a helper model.
- `kits/three/`: a starter film page (stage, post chain, seek contract, a grass hill at golden hour)
  and the render tools (`shoot`, `render`, `sheet`).
- `kits/blender/`: a starter Blender project (`film.py`, `film.sh`, a `lib/` of scene helpers, a grass
  hill example shot) and tools (encode, animatic, sheet, quality frames, score).
- `examples/keeper/`: a finished 14 s film, "The Keeper", in both engines, with its bible and notes.
- `scripts/`: `setup.sh`, `estimate.py`, `new_project.sh`, `review.py`.

## Licence

MIT, see [LICENSE](LICENSE).
