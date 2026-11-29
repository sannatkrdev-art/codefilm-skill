# Review gate

The one question for every frame: **would a viewer on a phone point at anything and say "that looks fake"?**

Weak parts are fixed, hidden by composition, or cut. They are never excused. A list of reasons why a
weak part is "acceptable for code" is a fail.

## When the gate runs

1. On the style frames (before the user sees them).
2. On the animatic (motion and cuts).
3. On the final film (before delivery).

## How to look

- Look at the whole frame at phone size first (about 400 px tall). Then at full size in crops: top,
  middle, bottom. Fakeness hides in the corners and at the horizon.
- Look at the contact sheet from `review.py` for jumps in colour, exposure and framing between shots.
- Look at the frames around every cut and every flash.
- Play the film at full speed at least twice: once for the picture, once for the motion only.

## Checklist

Picture
- [ ] Nothing in frame looks fake at phone size (faces, hands, smooth objects, repeating patterns, tiling).
- [ ] The subject is off-centre and the eye goes to it first (the warm accent is there).
- [ ] At least three depth layers; far things are paler and cooler.
- [ ] No hard-edged beam, no sharp-edged pool of light, no visible box edges of a haze volume.
- [ ] No black or white rectangles, no flickering pixels, no NaN patches (three.js: check the bloom).
- [ ] Sky has structure (cloud, gradient, glow), not a flat fill.
- [ ] Water has no visible tile repeat to the horizon.
- [ ] Grain, bloom and grade are present but quiet.

Motion
- [ ] Every motion is smooth at the film rate; nothing pops, jitters or teleports between frames.
- [ ] Secondary motion everywhere (wind, cloud, rain, birds), not in sync.
- [ ] Camera moves are slow and eased; no move starts or stops with a jerk.
- [ ] Cuts land on story beats; matching shots match (light, colour, direction of wind).
- [ ] `review.py` shows no single-frame brightness jump except deliberate flashes.

File
- [ ] Frame count = seconds x fps; duration right; 1080x1920 (or the agreed size); H.264 yuv420p.
- [ ] Audio present, about -14 LUFS, true peak under -1 dB.

## Report to the user

For each shot, an element table: element, rating (PASS / PASS marginal / FIXED / HIDDEN / CUT), why.
Then an honest weak-spot list: the 2 or 3 things a sharp viewer might still notice. Then say plainly
that the sound is code-made and needs their ears: on headphones and on a phone speaker.
