# The Keeper: style-frame round log

Machine: Apple M4 laptop (8-core GPU, Metal), 16 GB. Blender 5.3, Cycles GPU. Preview = 16-64 spp at 40-50 % (or a 100 % border crop); times are render-only.

## Storm (shot 4)

| # | change | preview | still wrong |
|---|--------|---------|-------------|
| 1 | first build: heightfield cliffs + headland, Ocean modifier, lighthouse, boat, painted world sky, spot beam, grass | 9 s | sky flat pale, grass a wall, camera below the plateau |
| 2-3 | sky-only harness (sky.sh); found clouds compressed to nothing near the horizon; camera onto a raised hill | 2-6 s | lighthouse on a slab, sea tiles repeat |
| 4-9 | cloud rewrite: towering "wall" layer in azimuth/elevation space, ragged low gap, scud, lightning, rain curtains; debug masks | 2-4 s | puffs read fair-weather; haze box washed the sky |
| 10-12 | haze limited to a low layer; beam finally visible after the lens mesh stopped shadowing the spot light; boat moved into frame | 4 s | beam-air box edges visible |
| 13-22 | ragged stepped cliff terrain, darker land, edge-grass band, camera to the lip, composition: lighthouse right, beam to the boat lantern | 7-9 s | monochrome and too dark (review note) |
| 23-28 | COLOUR pass: indigo/violet cloud bodies, teal low cloud, gold-rose-lavender gap, amber beam, AgX Punchy + "storm" grade; rich clumped meadow (140k blades), warm spill light | 7 s | grass flash-lit; beam lost after the exposure lift |
| 29-36 | flowers on stems, seed heads above the grass, sea pinks, rocks; narrower gap; neutral haze (teal haze turned the amber beam green) | 9-15 s | green pool under the boat |
| 37-38 | found it: the flat far-sea plane showed through wave troughs; dropped it to -15 m | 9 s | sea flat away from the beam |
| 39-45 | cool sea-side fill, sky light linked to the sea only (lifted whitecaps without lighting the rain), streaky whitecaps, headland and far meadows | 9-19 s | pool reads green next to violet |
| 46-50 | measured the pool (actually cream, R>G>B): neutral sea body + warm-highlight boost in post so it reads gold | 13 s | - |
| first final | 1080x1920, Cycles GPU, 256 spp, adaptive 0.01 | 100.1 s | review: beam origin, pool, sea, headland, odd shape, top-left glow |
| R1-R10 | haze raised above the lantern (beam leaves the lens); soft pool spot linked to the sea, main beam linked away from it; teal sea light, bigger whitecaps; rock displacement + subdivision on the cliffs, warm pool bounce linked to land; lightning cut; rocks removed; smaller orange boat lantern | 10-16 s | - |
| FINAL | 1080x1920, Cycles GPU, 256 spp max, adaptive 0.01, OIDN | **185.1 s render, 191 s total, +4 s post, max RSS 4.9 GB** (slower: displaced subdivided terrain, extra linked lights) | see review.md |

## Dawn (shot 6)

| # | change | preview | still wrong |
|---|--------|---------|-------------|
| 1-3 | first build from the storm world: dawn sky, calm sea, low camera | 7-8 s | milky sky, camera buried in grass / inside the cliff face |
| 4-5 | dawn sky debug: clouds there but washed out; darker bodies, lit undersides | 1-2 s (sky only) | no pink/gold |
| 6-9 | tried the east promontory looking across the cove: jetty visible but the cliff face filled the frame and read as wicker, then as drawn cracks | 5 s | sun/face lighting conflict |
| 10-15 | back to the west lip: sun and its path left, lighthouse right; jetty moved three times to get it into frame | 5-6 s | jetty a crude floating slab, boat hidden |
| 16-18 | jetty and boat CUT; luminous backlit grass (more translucency), near-lens blades with dew; camera moved along the coast so the headland is large | 7-8 s | rock faces faceted, sun a big blob, ray streaks like scratches |
| 19-20 | terrain subdivided, rock displacement on steep faces only (vertex group), ocean extended to the horizon (seam gone), sun core sharpened, ray streaks cut, softer bloom | 13-20 s | ocean tile lattice |
| 21 | ocean tiles 400 m (lattice gone) | - | - |
| FINAL | 1080x1920, Cycles GPU, 256 spp max, adaptive 0.01, OIDN | **113.9 s render, 119 s total, +4 s post, max RSS 5.0 GB** | see review.md |

## Dawn: optional touch
| change | result |
|---|---|
| sun lamp 3.5 -> 2.6, water roughness 0.07 -> 0.10, ripple 0.55 -> 0.75, warm-highlight boost 0.6 in the dawn grade | path is wider glitter with fewer dark blobs; centre still near white but warmer. Final 146.4 s render (152 s total), 4.9 GB |
