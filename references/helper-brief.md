# Directing a helper

A long film is a lot of code and a lot of looking. Split the work:

- **The main model plans and reviews pictures.** It writes the brief and the bible, picks the engine,
  sets the shot table, looks at every style frame, sheet and animatic, and decides what is fixed, hidden
  or cut. It does not write most of the code.
- **A helper (a cheaper model) builds.** It writes and runs the scene code for one shot or one task,
  renders the agreed test frames, and reports back with paths and timings.
- **At most two helpers at a time,** and only one of them may run a heavy render (one Blender or one
  headless Chrome render at a time, niced). The other may write code or run cheap checks.

## The brief you give a helper

Fill in the parts in <> and give the whole thing.

You are building <shot id / task> for the film in <project path>. Read `BIBLE.md` first, then
`<skill>/references/look-rules.md` and `<skill>/references/<blender-rules.md | threejs-rules.md>`.

- Engine: <three | blender-eevee | blender-cycles>. Frame rate and shot times live in
  <lib/filmspec.py | src/film.js>; do not hard-code them anywhere else.
- Your shot: <id>, <start> to <end> s. What we see: <...>. Camera: <...>. Motion: <...>.
- Look: <palette, light, the warm accent>. Depth layers: <near / mid / far>.
- Stays out: <...>.
- Done means: <style frame at t=... | an animatic of the shot | final frames rendered>.

Rules
- Every motion is a pure function of the film time. No clocks, no unseeded random.
- One heavy render at a time, always `nice -n 15`. Never start a GPU preview while a GPU render runs.
- Test small first: half size, low samples, one frame. Only then the agreed render.
- Write only inside the project folder.
- Do not judge your own frames as final. Report them; the main model looks.

Report (short)
- Paths of every picture you made, with the time and settings of each (engine, samples, size, s per frame).
- What you changed and why, in a list.
- Anything you could not make look right, said plainly.

## Fix lists

After looking at the helper's pictures, send back a **numbered fix list**, most important first, each
item one concrete change with a way to check it:

1. The beam starts on the tower wall, not at the lamp: raise the haze top above the lamp; check the shaft
   leaves the lens in frame t=5.2.
2. The far ridge is as dark as the near one: give it more haze; check it is visibly paler at phone size.
3. The grass near the lens is sharp: move focus to 3 m; check the nearest blades are soft.

Ask for the same frames again, so before and after can be compared side by side. Two or three rounds is
normal. If a part still looks fake after three rounds, hide it by composition or cut it.
