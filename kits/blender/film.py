"""Film driver. Builds one shot's scene once, then renders the requested frames, updating
motion per frame. Every motion is a pure function of the film time t = frame / FPS.

  blender -b --factory-startup --python-exit-code 1 -P film.py -- shot=s1 \
      [frames=all|10-40|12,30] [step=4] [samples=64] [scale=50] [engine=cycles|eevee] \
      [out=out/frames] [device=CPU] [o_<option>=value ...]

Use film.sh rather than calling this by hand. Restart-safe: frames whose final PNG exists and is
not empty are skipped, and the scene is not even built when nothing is missing.

A shot script in shots/<name>.py provides:
    build(opts) -> ctx           build the scene, camera and render settings (call core.setup_render)
    update(ctx, t, lt, shot)     set everything that moves for film time t (lt = time since shot start)
    POST = "default"             optional: a preset name in lib/post.py PRESETS
"""
import os
import sys
import time
import runpy

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import bpy  # noqa: E402
from lib import post  # noqa: E402
from lib.filmspec import FPS, WIDTH, HEIGHT, SHOTS, SAMPLES, frame_range  # noqa: E402


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    return dict(kv.split("=", 1) for kv in argv if "=" in kv)


def frame_list(o, f0, f1):
    spec = o.get("frames", "all")
    if spec == "all":
        fr = list(range(f0, f1 + 1))
    elif "-" in spec:
        a, b = spec.split("-")
        fr = list(range(max(f0, int(a)), min(f1, int(b)) + 1))
    else:
        fr = [int(x) for x in spec.split(",") if f0 <= int(x) <= f1]
    step = int(o.get("step", 1))
    if step > 1:
        fr = [f for f in fr if f % step == 0 or f == f0]
    return fr


def out_path(outdir, f):
    return os.path.join(outdir, f"f{f:04d}.png")


def main():
    o = args()
    shot = o["shot"]
    if shot not in SHOTS:
        raise SystemExit(f"unknown shot {shot}; shots are {list(SHOTS)}")
    f0, f1 = frame_range(shot)
    script, sopts = SHOTS[shot][2], SHOTS[shot][3]
    outdir = os.path.abspath(o.get("out", os.path.join(ROOT, "out", "frames")))
    rawdir = outdir + "_raw"
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(rawdir, exist_ok=True)
    todo = [f for f in frame_list(o, f0, f1)
            if not (os.path.exists(out_path(outdir, f)) and os.path.getsize(out_path(outdir, f)) > 0)]
    if not todo:
        print(f"[film] {shot}: nothing to do")
        return
    engine = o.get("engine", "cycles").upper()
    engine = "BLENDER_EEVEE" if engine in ("EEVEE", "BLENDER_EEVEE", "BLENDER-EEVEE") else "CYCLES"
    opts = dict(sopts)
    opts.update(samples=int(o.get("samples", SAMPLES.get(shot, 128) if engine == "CYCLES" else 64)),
                scale=int(o.get("scale", 100)), engine=engine, res=(WIDTH, HEIGHT),
                out=os.path.join(rawdir, "tmp.png"), t=f0 / FPS, shot=shot)
    for k in ("device", "threads", "athresh"):
        if k in o:
            opts[k] = o[k]
    for k in o:                       # o_<option>=value tries a scene option without editing code
        if k.startswith("o_"):
            opts[k[2:]] = o[k]

    tb = time.time()
    g = runpy.run_path(os.path.join(ROOT, "shots", script + ".py"), run_name="__film__")
    ctx = g["build"](opts)
    sc = bpy.context.scene
    sc.render.use_persistent_data = True          # Cycles keeps the built scene between frames
    preset = g.get("POST", "default")
    params = dict(post.PRESETS["default"])
    params.update(post.PRESETS.get(preset, {}))
    print(f"[film] {shot}: built in {time.time() - tb:.1f}s, {len(todo)} frames to render ({engine}, "
          f"{opts['samples']} samples, {opts['scale']}%)", flush=True)
    for f in todo:
        t0 = time.time()
        t = f / FPS
        g["update"](ctx, t, t - f0 / FPS, shot)
        raw = out_path(rawdir, f)
        sc.render.filepath = raw
        bpy.ops.render.render(write_still=True)
        tr = time.time() - t0
        a = post.finish(post.load(raw), params, seed=f)
        tmp = out_path(outdir, f) + ".tmp.png"
        post.save(a, tmp, "PNG")
        os.replace(tmp, out_path(outdir, f))      # atomic: a crash never leaves half a frame
        print(f"[film] {shot} frame {f} render {tr:.1f}s total {time.time() - t0:.1f}s", flush=True)


main()
