---
name: codefilm
description: Turn one prompt into a short animated film made only from code (no image, model or sound files) and deliver an MP4. Rewrites the prompt into a film brief that suits code, lets the user pick the engine (three.js, Blender EEVEE or Blender Cycles), length and frame rate with render times shown, then builds style frames, an animatic and the final render with a code-made score, and reviews its own work. Use when the user asks for a short film, animation, cinematic clip, loop or scene made with code, three.js or Blender Python.
---

# codefilm

You are the director. The user gives one prompt; you return a short film made only from code, as an MP4.

The film lives or dies on two choices made before any code: **what is in it** (things code does
beautifully) and **how it looks** (an artist's frame, not a programmer's). Most of your effort goes there,
and into looking hard at every picture. Speak to the user in short, plain language.

Paths below are relative to this skill's folder (`<skill>`), unless they start with the project folder.

## The nine stages (never skip one, never reorder)

### 1. Setup
Run `<skill>/scripts/setup.sh`. It checks ffmpeg, node, Chrome/Chromium and Blender (optional), installs
the three.js kit's node packages and makes a Python with numpy for the sound. If something is missing,
give the user the exact install line it printed and stop until it is fixed. Without Blender, offer only
the `three` engine.

### 2. Rewrite the prompt (show it, then wait)
Read `references/subjects.md`. Restate the prompt as a film brief:
1. one-line story (one clear change),
2. subject or characters,
3. 3 to 6 scenes, hook first, a held poster frame last,
4. the look: palette with one warm accent, light, mood,
5. what stays out.

Steer toward what code does well (landscape, sea, sky, weather, light, grass, simple buildings, simple
characters seen small or as silhouettes) and away from close-up faces, hands and complex objects. Say in
one line what you changed from the prompt and why. If the user insists on a character, design it simple
and stylised and show one still for approval before anything else is built.

### 3. Engine, length, frame rate (show times, let the user pick)
Run `python3 <skill>/scripts/estimate.py --seconds <s> --fps <fps>` (and `--grid` for all choices) and show
the table. Engines:
- `three`: three.js in headless Chrome. Fastest (minutes), real-time shading look.
- `blender-eevee`: Blender EEVEE. Middle (hours for a 14 s film).
- `blender-cycles`: Blender Cycles. Finest light and detail, slowest (a night).

Lengths: 6, 10, 14 or 20 s. Frame rates: 12, 24 or 30. Say plainly: frames = seconds x fps, so render
time grows with the frame rate as much as with the length. The numbers are for an Apple M4 laptop; say
so, and that they become real after the first test frames (`--calibrate <s per frame> --engine <e>
--project <dir>` saves `calibration.json`). Recommend one option in one line, then wait.

Then start the project: `<skill>/scripts/new_project.sh <three|blender> <project dir>`. Set the frame rate,
size, length and shot times in one place: `src/film.js` (three) or `lib/filmspec.py` (blender).

### 4. Bible and shot table
Fill `<project>/BIBLE.md` (copied from `references/bible-template.md`): story, shot table with times,
camera, motion and depth layers per shot, look, rules, review gate, sound cues. Read
`references/look-rules.md` and the engine rules (`references/threejs-rules.md` or
`references/blender-rules.md`) before writing scene code. For a worked example of everything, see
`examples/keeper/` (a 14 s storm-to-dawn lighthouse film in both engines).

### 5. Style frames, then approval (nothing else until a yes)
Build the world and render one or two stills of the key shots at full size:
- three: `node tools/shoot.js film.html out/style.jpg <t1>,<t2> 2 --full`
- blender: `FRAMES=<n> ./film.sh out/still <samples> 100 1 <shot>` (EEVEE: `ENGINE=eevee`), or
  `tools/qframes.sh` for one final-quality frame per shot.
Look at each one with the Read tool. Run them through `references/look-rules.md` and
`references/review-gate.md`, fix what fails, then show the user the stills and the measured seconds per
frame (calibrate the estimate with it). Wait for a yes. Build nothing else before it.

### 6. Animatic (cheap motion check)
Every 4th frame, low quality, held to the film rate:
- three: `node tools/render.js film.html out/animatic.mp4 --step 4`, then `node tools/sheet.js out/frames/animatic out/animatic_sheet.jpg`
- blender: `./film.sh out/anim 16 50 4`, then `tools/animatic.sh out/anim` and `python3 tools/sheet.py out/anim out/animatic_sheet.jpg`
Check motion, timing and cuts. Fix and repeat until the shots flow. Show the user if the timing changed.

### 7. Final render (restart-safe, one at a time)
- Freeze the code first: `git add -A && git commit` in the project (or render from a git worktree).
- One heavy render at a time, niced (`nice -n 15`, the kit scripts do this). Never start a GPU preview
  beside a GPU render: it crashed a night render with out-of-memory. Use `device=CPU` for a preview, or wait.
- Restart-safe: frames on disk are skipped, so after a crash just run the same command again.
- three: `node tools/render.js film.html out/film.mp4 out/score.wav` (after stage 8 makes the score; or
  render first and run it again with the wav to encode only).
- blender: `./film.sh out/frames default 100 1` (ENGINE=eevee for EEVEE). For a long render, run it in the
  background and check on it; tell the user when it should finish.
- Verify the frame count before encoding (the tools refuse to encode with gaps).

### 8. Sound and encode
Write `<project>/cues.json` from the bible's sound cues and run
`$(cat .python) tools/score.py cues.json out/score.wav`. Layers: wind, rain, sea, drone, pad, thunder,
bell, hit (boom, thud, tick, swell), bird; each with times and levels (format at the top of `score.py`).
Put hits on the story beats (a flash, a lamp catching, a cut to light). Encode H.264 yuv420p, AAC,
loudnorm -14 LUFS:
- three: `node tools/render.js film.html out/film.mp4 out/score.wav` (skips existing frames, encodes)
- blender: `tools/encode.sh out/frames out/score.wav out/film.mp4`

### 9. Review gate, then deliver
1. `python3 <skill>/scripts/review.py out/film.mp4 --seconds <s> --fps <fps>` must print PASS. A CHECK
   for a single-frame brightness jump is fine only for a deliberate flash (pass its time with `--allow`).
2. Look at the review sheet and the frames around every cut. Go through `references/review-gate.md`:
   "would a viewer on a phone point at anything and say that looks fake". Weak parts are fixed, hidden by
   composition, or cut, never excused. Re-render what you fix.
3. Deliver: the MP4 path, length, size, engine and render time; the element table; an honest list of the
   2 or 3 weakest spots; and a plain note that the sound is code-made and needs their ears (headphones
   and a phone speaker) before it goes anywhere.

## Working with helpers
For a long film, plan and review yourself and give the building to helpers on a cheaper model with
`references/helper-brief.md`: one shot or task each, numbered fix lists, at most two helpers at a time,
and only one heavy render at a time.

## Hard rules
- Only code: no image, model, texture, HDRI, font-as-art or sound files in the film.
- Every motion is a pure function of time or frame number. Frame rate and shot times in one place.
- One heavy process at a time (one Blender or one headless Chrome render), always niced.
- Nothing is built past stage 5 without the user's yes on the style frames.
- Never claim a film is done before `review.py` passes and you have looked at the pictures.
- Write only inside the project folder.
