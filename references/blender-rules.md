# Blender rules (Python-driven, Cycles or EEVEE)

Lessons from building a 14 s film this way (see `examples/keeper/notes/`). Most of them were learned by
a render that was slow, broken or fake.

## Structure

- **FPS and shot times in one place** (`lib/filmspec.py`), in seconds. Frame ranges, encode, animatic and
  sheet all read it. Changing 24 to 30 fps must not need any other edit.
- **Every motion is a pure function of the frame number** (t = frame / FPS). No state carried from the
  previous frame, no keyframes baked from a loop, no unseeded random. Then any frame can be rendered
  alone, in any order, on restart.
- **Build once, render many.** `film.py` builds a shot's scene once, then per frame calls `update()` and
  renders. `render.use_persistent_data = True` keeps Cycles from rebuilding its data each frame.
- **Restart-safe.** Skip frames whose PNG exists and is not empty. Write to a temp name and rename, so a
  crash never leaves half a frame.
- **Options from the command line** (`o_<name>=value`) so a preview can try a value without editing code.
- Run Blender with `--factory-startup --python-exit-code 1`, and find it via `BLENDER`, then PATH, then
  the macOS app path.

## Speed

- **No noise-textured volumes in Cycles.** A Principled Volume box with a noise density took minutes per
  frame. Use constant density (Cycles samples it analytically, cheaply), EEVEE volumetrics, or fake the
  look in the world shader.
- **Constant haze for light beams.** A spot light inside a homogeneous haze box makes a soft, believable
  shaft. Make the haze box reach above the lamp, or the shaft starts on the wall instead of at the lens.
- **Painted skies, not volume clouds.** Cloud layers projected onto "ceilings" in the world shader cost
  almost nothing and can be lit from below by sampling the density again toward the sun.
- Adaptive sampling with OIDN denoising; samples per shot in `filmspec.py`. Measured on an Apple M4
  laptop: Cycles 50 to 160 s per 1080x1920 frame, EEVEE about 30 s.
- Test at 50 % size and 16 to 64 samples, or a border crop at 100 %.

## Looks that worked

- **Grass:** clumps, not uniform scatter: 5 to 10 blades per clump sharing height and colour family;
  distances sampled so density stays even on screen (more blades far away, fewer near); separate layers
  for near-lens blades, the mid field and far turf; a dark base, drying tips, translucency for backlight;
  wind as travelling gust displacement plus a small slow tip whip (fast whip reads as shimmer at 24 fps).
- **Ocean:** the Ocean modifier on a dense grid centred on the camera, in world coordinates, with
  smooth shading from the modifier normals. A tile that repeats to the horizon reads as a lattice: use a
  big tile (400 m) or a camera-centred view grid. A flat far-sea plane must sit well below the troughs
  or it shows through them.
- **Light linking:** give a fill light to only the objects that need it (sky light on the sea only, a
  warm bounce on the cliff only, a pool spot on the water only). It fixes local problems without
  re-lighting the whole frame.
- **Lightning:** reads as a moon or a fault in a still; use it only as a few-frame flash in motion, with a
  flicker pattern stepped at 24 per second so it lasts the same time at any frame rate.
- **Rock:** displace only steep faces (a vertex group), subdivide, and colour by strata and wetness;
  smooth heightfield cliffs look like clay.
- **Grade in post, not in materials:** `lib/post.py` (halation, bloom, lift, warm highlight boost,
  vignette, grain) per shot preset. AgX + "Punchy" look before it.

## Running renders

- **One Blender at a time, niced** (`nice -n 15`). Two renders do not finish faster and can run the GPU
  out of memory.
- **Never a GPU preview beside a GPU render.** It crashed the night render with out-of-memory. For a
  preview during a render, use `device=CPU threads=4`, or wait.
- **Freeze the code before a long render:** commit, or render from a separate git worktree, so edits for
  the next shot cannot change frames mid-render.
- **Check the frame count before encoding** (`tools/encode.sh` refuses to encode with gaps).
- Order a night render so the most important shots finish first, then a gap-filling pass over all shots.
