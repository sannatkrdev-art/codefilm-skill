# <Film title>: film bible

<Length> seconds, <W>x<H>, <fps> fps, engine: <three | blender-eevee | blender-cycles>.
Made only from code: no image, model or sound files.

## The brief (as agreed with the user)

- **Story in one line:** <...>
- **Subject:** <what we see; characters only small, far or as silhouettes>
- **Look:** palette <3 to 5 colours + one warm accent>, light <time of day, direction>, mood <...>
- **Stays out:** <close faces, hands, text, logos, anything the user excluded>

## Story

<Three to six sentences. One clear change (dark to light, lost to found, still to moving).>

## Shot table

Times are in seconds; frames follow from the frame rate (frame = time x fps), set in one place only.

| # | Time (s) | Shot | Camera | Motion | Depth layers (near / mid / far) |
|---|---|---|---|---|---|
| 1 | 0.0-<t> | <the hook: the most striking image first> | <lens, height, framing> | <what moves> | <...> |
| 2 | <t>-<t> | <...> | | | |
| 3 | <t>-<t> | <...> | | | |
| 4 | <t>-<end> | <the poster frame: hold> | | | |

## Look

- Palette: <names + rough RGB>. One warm accent: <the sun, a lamp, a window>.
- Light: <key direction and colour>, <fill>, atmosphere <haze, mist, rain>.
- Detail budget goes to: <the 2 or 3 things the eye will rest on>.
- Finish: soft bloom, halation on the hottest points, fine grain, gentle vignette.

## Rules

- Everything is a pure function of the frame number (or film time). No clocks, no unseeded random.
- Frame rate and shot times live in one place (`lib/filmspec.py` or `src/film.js`).
- Read `references/look-rules.md` and the engine rules (`blender-rules.md` or `threejs-rules.md`).
- One heavy render at a time, niced. Commit before any long render.

## Review gate

A frame passes only if a viewer on a phone would not point at anything and say "that looks fake".
Weak parts are fixed, hidden by composition, or cut; never excused. Full checklist: `references/review-gate.md`.

| Element | Rating (PASS / PASS marginal / FIXED / HIDDEN / CUT) | Why |
|---|---|---|
| <...> | | |

## Sound cues (seconds)

| Time | Cue |
|---|---|
| 0.0 | <bed: wind / sea / rain / pad> |
| <t> | <hit / bell / thunder at the turn> |
