# three.js rules (headless Chrome frame render)

## The page contract

The tools open the page in headless Chrome and drive it through globals:

- `window.DUR`: film length in seconds.
- `window.FPS`: frame rate (default 24 if missing). Set it in `src/film.js` only.
- `window.SHOTS`: `[{id, t0, t1}]` in seconds (used by the sheet).
- `window.W`, `window.H`: frame size (the viewport is matched to it).
- `window.seek(t)`: an async function that sets every value for time `t`, renders, waits one animation
  frame, and resolves. The tools screenshot after it resolves.

The page must not animate on its own: no `requestAnimationFrame` loop, no `clock.getDelta()`,
no `performance.now()`, no `Math.random()` at render time. `seek(3.0)` must give the same picture every
time, whatever was seeked before. Seed every random scatter (the kit has a small seeded generator).

## Deterministic time

- Every uniform and object transform is set from `t` inside `update(t)`.
- Wind, cloud drift, rain fall, grain: all from `t` (rain positions are `fract(seed + dir * speed * t)`).
- Grain uses the frame index `floor(t * 24 + 0.5)`, so it changes every frame but repeats on a re-render.

## The post chain (`src/stage.js`)

scene (HDR, 4x MSAA, float depth) -> depth of field (CoC from depth, near and far gather) -> FX pass
(rain, glows, beams drawn after the DoF, each tests the scene depth) -> sanitize -> bloom -> final
(chromatic aberration, halation, exposure, ACES filmic, lift/gamma/gain, split toning, saturation,
vignette, grain, dither, sRGB).

- **Guard every normalize.** `normalize(vec3(0))` gives NaN. One NaN pixel before the bloom is spread by
  the blur into a **black rectangle**. Check lengths before normalizing (see `bladePoint` in the kit),
  and keep the sanitize pass in front of the bloom.
- Divide by `max(x, 1e-4)`, never by a value that can reach zero (distance to the camera, `1 - b*b`).
- Do beams and fog in shaders with soft falloff (exponential across the beam, distance falloff along it);
  a cone mesh with a gradient reads as a hard-edged junior beam.

## Looks that worked

- Painted sky in a shader on a big back-facing sphere: a horizon-to-zenith gradient, a sun glow, a cloud
  deck projected as `d.xz / (d.y + k)`, rims lit toward the sun.
- Aerial perspective in every material: mix toward the horizon sky colour by distance, brighter toward
  the sun, plus a low mist that hangs in valleys. This is what gives depth layers.
- Grass as instanced curved blades bent in the vertex shader (lean + travelling gust + slow tip whip),
  per-blade colour, translucency when backlit, no specular on far blades (it sparkles).
- Separate grass fields per camera, so each shot gets dense grass where its lens looks.

## Rendering

- `node tools/shoot.js film.html out/style.jpg 1.5,4.5 2 --full`: style frames and a grid.
- `node tools/render.js film.html out/animatic.mp4 --step 4`: animatic.
- `node tools/render.js film.html out/film.mp4 out/score.wav`: final; restart-safe, relaunches Chrome
  every 150 frames, checks the frame count, scans brightness, prints seconds per frame.
- One render at a time, `nice -n 15`. Measured on an Apple M4 laptop: 0.4 to 0.7 s per 1080x1920 frame,
  plus about 0.3 s per frame for the encode.
- If Chrome falls back to software rendering (SwiftShader) it gets 10 to 50 times slower: check the
  first seconds-per-frame line.
