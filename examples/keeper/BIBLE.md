# The Keeper: film bible

A 12 to 15 second film made only from code: Blender 5.3 driven by Python, no image files, no downloaded assets, no hand modelling. 1080x1920 (9:16), 24 fps. No humans, no animals with faces, no hands, no complex man-made objects in close-up. The subject is nature and light: a lighthouse, a cliff, grass, sea, sky, weather.

## Why this film

Complex organic things built from code (faces, hands, detailed props) tend to look fake. So the brief was: keep it simple, rich from an artistic point of view, with a story and peak detail in nature: a lighthouse, grass, sea, sky. Simple shapes, extraordinary light, atmosphere and surface detail. Everything in frame must be something procedural code does beautifully. If a thing cannot be made convincing, it is cut or kept small and far, never shown close.

## Story (no people on screen)

A storm at dusk. Out on the black sea a small boat's lantern is being thrown about by the waves, lost. On the cliff the old lighthouse is dark. Then its lamp wakes: the great beam sweeps out through the rain, finds the little light, and holds it. The lantern turns toward shore. The storm breaks, and dawn comes up gold over a calm sea, the wet grass shining, the small boat safe at the jetty, the lamp going out.

| # | Time (s) | Shot | Notes |
|---|---|---|---|
| 1 | 0.0–2.2 | Macro in the cliff-top grass: blades and seed heads whipping in the wind, rain drops hitting and running off them. Lightning: for an instant the dark lighthouse stands behind, out of focus. | Very shallow focus; the hook |
| 2 | 2.2–4.4 | The sea at dusk, low over the water: big dark swells, spray, rain; far out one tiny warm light rising and vanishing between waves. | The lantern is a point of light and a simple hull shape, small |
| 3 | 4.4–6.4 | The lighthouse from below against racing storm clouds: dark. Its lamp flickers, catches, and blazes; the beam swings out through the rain. | The turn of the story |
| 4 | 6.4–9.0 | Wide from the cliff: the beam sweeping across rain and sea, lighting spray and wave crests, until it lands on the tiny lantern and stops; the lantern turns toward land. | The widest, most epic frame |
| 5 | 9.0–11.5 | Time passes in one continuous shot from the grass looking out: clouds tear open, rain thins and stops, first gold light races across the sea toward us. | Time-lapse feel |
| 6 | 11.5–14.0 | Dawn. Calm sea, the lighthouse white and gold on the cliff, wet grass sparkling in the foreground with drops, a small boat moored at a stone jetty below, gulls as specks, the lamp fading out. Hold. | The poster frame |

## Look

- Painterly realism: real light and atmosphere, rich natural detail, nothing plastic. Think of the best landscape photography and of romantic sea painting (Turner, Aivazovsky): a low sun, glowing haze, towering clouds, translucent wave crests, wet surfaces.
- Shots 1 to 4: storm dusk: deep blue-grey and slate, cold rim light, the warm lantern and the beam as the only warm colours. Shots 5 and 6: gold, peach and soft blue.
- Detail budget goes to: grass (thousands of varied blades, seed heads, small wild flowers, moss and lichen on rocks, wet droplets), the sea (swells, small wind ripples, foam, spray, translucency in crests, reflections), the sky (layered clouds with depth and lit edges, rain shafts, lightning inside clouds, sun rays through gaps), rock (strata, cracks, wet darkening), the lighthouse seen from mid distance (weathered white paint, a red band or gallery, a glass lantern room with a glowing lens, a small door and windows, streak stains), atmosphere (haze, rain, spray, mist in the beam).
- Depth of field and long-lens compression where it helps; motion blur on rain and grass.
- Film finish: gentle grade, halation on the brightest points, fine grain, slight vignette.

## Rules

- No noise-textured volume boxes in Cycles (measured: far too slow). Use constant-density haze, EEVEE volumetrics, mesh or billboard clouds with procedural shading, or sky-texture tricks.
- Measured on an Apple M4 laptop, 16 GB: Cycles about 100 s per 1080x1920 frame at 256 samples for a simple close-up; EEVEE about 30 s. A 14 s film is 336 frames; the whole film must render in one night at most, so choose the engine per shot and keep previews fast.
- Everything a pure function of the frame number.

## Review gate

Nothing is shown to anyone until it has passed review. A frame passes only if a critical viewer, looking at it on a phone, would not point at anything and say "that looks fake". Known weak elements are fixed, hidden by composition, or cut; they are never excused.
