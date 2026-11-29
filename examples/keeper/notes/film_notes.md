# The Keeper: stage 1-2 notes

## Measured render time at final settings (1080x1920, Cycles GPU, OIDN, adaptive 0.02)

| shot | frames | samples | s/frame (render + post) | shot total |
|---|---|---|---|---|
| s1 macro grass + flash + rack | 53 | 96 | 78.6 | 69 min |
| s2 sea, lost lantern | 53 | 96 | 45.9 | 41 min |
| s3 tower from below, lamp wakes | 48 | 96 | 49.6 | 40 min |
| s4 wide, beam finds the boat | 62 | 128 | 88.0 | 91 min |
| s5 time-lapse storm to dawn | 60 | 128 | 111.5 | 112 min |
| s6 dawn poster, lamp out | 60 | 128 | 80.4 | 80 min |
| builds (once per shot) | | | | about 2 min |
| **total** | **336** | | | **about 7.3 h** |

Measured on single frames (out/logs/q_*.log); later frames reuse persistent data. No motion blur (motion is driven per frame from Python, so Cycles has no motion data; rain is already modelled as streaks).

## Animatic review (gate)

| shot | element | rating | note |
|---|---|---|---|
| s1 | grass, rain, flash, rack to the dark lighthouse | PASS | tower reads pale grey, not black; lamp is off |
| s2 | swell, rain, lantern far out | PASS (marginal) | crests a little peaky up close; lantern is a single warm point on the horizon |
| s3 | tower from below, flicker, beam | PASS (marginal) | beam softened near the lens; sky overhead is plain indigo, "racing clouds" barely read |
| s4 | beam sweep, landing, boat turn | PASS | as the approved style frame, with a slow push-in |
| s5 | storm tears open to dawn, rain stops, gold races in | PASS | same framing as s6, so 5 to 6 plays as one look-out (no dissolve needed) |
| s6 | dawn hold, lamp fades, gulls, far sail | PASS | the far boat is a tiny speck in the sun path |
