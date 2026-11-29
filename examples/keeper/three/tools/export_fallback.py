"""Fallback timeline for the three.js versions, computed from the Blender film's own code.

Mirrors ../blender/film.py (Shot.u_s1..u_s6) and the camera set-up in shots/storm.py and
shots/dawn.py, using the real terrain function from lib/coast.py (bpy is stubbed out; only numpy is
needed). Writes data/fallback.js:  export default { meta, consts, frames[], terrain }.

All positions are in BLENDER coordinates (Z up). src/timeline.js converts to three.js (Y up).

Run with any python that has numpy, e.g. Blender's bundled interpreter (no Blender, no GPU):
  python3 tools/export_fallback.py   (Blender's bundled Python works)
"""
import base64
import json
import math
import os
import sys
import types

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEPER = os.path.join(os.path.dirname(HERE), "blender")
sys.modules["bpy"] = types.ModuleType("bpy")          # coast/geo/nodes import bpy at module level
sys.path.insert(0, KEEPER)
from lib import coast as C, geo  # noqa: E402
from lib.filmspec import FPS, DURATION, SHOT_TIMES, frame_range  # noqa: E402

C.HILL = 2.5
C.HEADLAND = 5.0


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def lerp(a, b, x):
    return a + (b - a) * x


def smooth_noise(t, seed=0, freq=1.0):
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 2 * np.pi, 4)
    fr = freq * np.array([1.0, 1.7, 2.9, 4.3])
    am = np.array([0.5, 0.25, 0.15, 0.1])
    return float(np.sum(am * np.sin(2 * np.pi * fr * t + ph)))


def flash_curve(t, t0):
    d = (t - t0) * 24.0
    seq = {0: 1.0, 1: 0.35, 2: 0.85, 3: 0.15}
    k = int(math.floor(d))
    return seq.get(k, 0.0) if d >= 0 else 0.0


def lamp_flicker(t, t_on):
    if t < t_on - 0.55:
        return 0.0
    if t < t_on:
        k = int((t - (t_on - 0.55)) * 24)
        pattern = [0.0, 0.25, 0.0, 0.05, 0.4, 0.1, 0.0, 0.6, 0.2, 0.75, 0.3, 0.9, 0.5, 0.0]
        return pattern[k % len(pattern)]
    return min(1.0, 0.55 + 0.45 * ease((t - t_on) / 0.4))


def th(x, y):
    z, s = C.terrain_height(np.array([float(x)]), np.array([float(y)]))
    return float(z[0]), float(s[0])


def norm(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


# ------------------------------------------------------------------ static set
LH = C.LIGHTHOUSE
LH_GROUND = th(*LH)[0]
H_TOWER = 17.0
LAMP = np.array([LH[0], LH[1], LH_GROUND + H_TOWER + 0.3 + 1.2])
BOAT_STORM = np.array([68.0, 820.0, 0.0])


def storm_cam(cx=-3.0, cy=10.0, ch=2.0, tx=28.0, ty=262.0, tz=30.0, level=1, pitch_m=0.0, camz_abs=None,
              lens_mm=70.0, fstop=8.0, focus_d=24.0):
    cam = np.array([cx, cy, th(cx, cy)[0] + ch])
    if camz_abs is not None:
        cam[2] = camz_abs
    tgt = np.array([tx, ty, tz])
    if level:
        tgt[2] = cam[2] + pitch_m
    return dict(cam=cam, target=tgt, lens=lens_mm, fstop=fstop, focus=focus_d)


S = {
    "s1": storm_cam(cx=36, cy=150, ch=0.55, tx=60, ty=262, level=1, pitch_m=6.0, lens_mm=50, fstop=5.6, focus_d=1.5),
    "s2": storm_cam(cx=-20, cy=460, ch=0, camz_abs=5.0, tx=49, ty=813, level=1, pitch_m=-2, lens_mm=70, fstop=2.8),
    "s3": storm_cam(cx=44, cy=236, ch=1.3, tx=60, ty=262, level=0, tz=62, lens_mm=32, fstop=8, focus_d=30),
    "s4": storm_cam(),
}
S["s2"]["boat"] = np.array([15.0, 605.0, 0.0])
for k in ("s1", "s3", "s4"):
    S[k]["boat"] = BOAT_STORM.copy()

# dawn camera (shots 5, 6)
xs_ = np.linspace(-30, 30, 601)
_, ss_ = C.terrain_height(xs_, np.full_like(xs_, 115.0))
DCAM = np.array([xs_[np.argmax(ss_ >= 6.0)], 115.0, 0.0])
DCAM[2] = th(DCAM[0], DCAM[1])[0] + 1.3
_ta = math.radians(4.0)
DTGT = DCAM + np.array([100 * math.sin(_ta), 100 * math.cos(_ta), -12.0])
SUN_AZ, SUN_EL = 4.0 - 11.0, 4.0
for k in ("s5", "s6"):
    S[k] = dict(cam=DCAM.copy(), target=DTGT.copy(), lens=40.0, fstop=11.0, focus=4.0)
sa = math.radians(SUN_AZ)
FAR_BOAT = DCAM + np.array([math.sin(sa), math.cos(sa), 0.0]) * 520.0
FAR_BOAT[2] = 0.1


def gulls(shot):
    rng = np.random.default_rng(23)
    if shot == "s5":                 # the rain strands consume the generator first
        Nr = 40000
        rng.uniform(0, 1, Nr); rng.uniform(-1, 1, Nr); rng.uniform(-0.6, 1.0, Nr); rng.uniform(0.4, 1.0, Nr)
    out = []
    for k in range(5):
        gp = np.array([rng.uniform(-40, 40), rng.uniform(140, 320), rng.uniform(55, 85)])
        span = rng.uniform(0.6, 0.8)
        flap = rng.uniform(0.1, 0.35)
        out.append(dict(p=gp, span=span, flap=flap))
    return out


GULLS = {"s5": gulls("s5"), "s6": gulls("s6")}


def bob(t, amp, period, z0=0.0):
    return z0 + amp * math.sin(2 * math.pi * t / period) + 0.4 * amp * math.sin(2 * math.pi * t / 2.3 + 1)


def shot_of(f):
    for k in SHOT_TIMES:
        a, b = frame_range(k)
        if a <= f <= b:
            return k
    return "s6"


def frame(f):
    t = f / FPS
    sh = shot_of(f)
    lt = t - frame_range(sh)[0] / FPS
    g = S[sh]
    cam0, tgt0 = g["cam"], g["target"]
    v = dict(f=f, t=t, shot=sh, lt=lt, flash=0.0, lamp=0.0, beam=0.0, lens=0.0, sky_blend=0.0,
             storm_drift=0.0, dawn_drift=0.0, rain=1.0, wave_scale=1.0, gust=1.0, wind_t=t, sun=0.0,
             cliff_fill=0.0, exposure=1.0, shadow_bnd=None, beam_target=None, pool_target=None,
             boat=None, boat_turn=0.0, boat_roll=0.0, fstop=g["fstop"], focus=g["focus"], lens_mm=g["lens"])
    lens_mm = g["lens"]
    if sh == "s1":
        v["gust"] = 1.25
        v["storm_drift"] = 0.012 * t
        v["flash"] = flash_curve(t, 1.25)
        fwd = norm(tgt0 - cam0)
        buffet = np.array([smooth_noise(t, 1, 2.0), 0, smooth_noise(t, 2, 2.3)]) * 0.006
        loc = cam0 + fwd * (0.18 * ease(lt / 2.2)) + buffet
        d_lh = float(np.linalg.norm(np.array([LH[0], LH[1], loc[2]]) - loc))
        rk = ease((t - 1.25 - 0.05) / 0.45)
        v["focus"] = math.exp(lerp(math.log(g["focus"]), math.log(d_lh), rk))
        tgt = tgt0 + buffet * 40
        v["boat"] = g["boat"] + [0, 0, -0.2]
    elif sh == "s2":
        v["storm_drift"] = 0.012 * t
        boat = g["boat"]
        v["boat"] = boat + [0, 0, -0.2 + bob(t, 2.0, 3.6, 1.6)]
        loc = cam0 + np.array([5.0 * ease(lt / 2.2), 0, 0])
        loc[2] = 5.0 + 0.6 * math.sin(2 * math.pi * t / 4.0) + smooth_noise(t, 5, 1.5) * 0.12
        tgt = boat + np.array([0, 0, 13.0]) + np.array([smooth_noise(t, 6, 1.0), 0, smooth_noise(t, 7, 1.2)]) * 2.0
        v["focus"] = float(np.linalg.norm(boat - loc))
    elif sh == "s3":
        v["storm_drift"] = 0.05 * t
        v["gust"] = 1.1
        v["flash"] = flash_curve(t, 4.62) * (7.0 / 22.0)
        k = lamp_flicker(t, 5.2)
        v["lamp"] = k
        v["beam"] = k * 0.25
        v["lens"] = 80.0 * k
        a = lerp(math.radians(150.0), math.radians(78), ease((t - 5.2) / 1.2))
        d = np.array([math.sin(a), math.cos(a), 0.06])
        v["beam_target"] = LAMP + d * 100.0
        v["pool_target"] = LAMP + d * 100.0
        tz = lerp(LAMP[2] - 9.0, LAMP[2] + 1.0, ease(lt / 2.0))
        tgt = np.array([LH[0], LH[1], tz])
        loc = cam0 + np.array([0, 0, 0.25 * ease(lt / 2.0)])
        v["boat"] = g["boat"] + [0, 0, -0.2]
    elif sh == "s4":
        v["storm_drift"] = 0.012 * t
        v["flash"] = flash_curve(t, 7.05)
        v["lamp"] = 1.0
        v["beam"] = 1.0
        v["lens"] = 80.0
        boat = g["boat"]
        x = ease((t - 6.4) / (8.4 - 6.4))
        a1 = math.atan2(boat[0] - LAMP[0], boat[1] - LAMP[1])
        a = lerp(a1 + math.radians(38), a1, x)
        dist = float(np.linalg.norm(boat[:2] - LAMP[:2]))
        p = np.array([LAMP[0] + math.sin(a) * dist, LAMP[1] + math.cos(a) * dist, 0.0])
        v["beam_target"] = p + [0, 0, 22.0]
        v["pool_target"] = p + [0, 0, -2.0]
        v["boat"] = boat + [0, 0, -0.2 + bob(t, 1.2, 4.7)]
        v["boat_turn"] = math.radians(-50) * ease((t - 8.6) / 0.4)
        v["boat_roll"] = 0.06 * math.sin(t * 2.1)
        fwd = norm(tgt0 - cam0)
        loc = cam0 + fwd * (4.0 * ease(lt / 2.6))
        tgt = tgt0
    elif sh == "s5":
        b = ease((lt - 0.2) / 2.0)
        v["sky_blend"] = b
        v["storm_drift"] = 0.012 * 9.0 + 0.25 * lt
        v["dawn_drift"] = 0.08 * lt
        v["wind_t"] = t * 1.6
        v["gust"] = lerp(1.1, 0.35, b)
        v["rain"] = 1.0 - ease((lt - 0.3) / 1.3)
        v["wave_scale"] = lerp(1.6, 0.5, ease(lt / 2.3))
        v["lamp"] = 1.0
        v["lens"] = 6.0
        v["sun"] = ease((lt - 0.8) / 0.6)
        v["cliff_fill"] = 1.0 - ease((lt - 0.5) / 1.6)
        v["exposure"] = lerp(2.3, 0.4, b)
        v["shadow_bnd"] = lerp(2500.0, -80.0, ease((lt - 0.9) / 1.4))
        loc, tgt = cam0, tgt0
        v["boat"] = None                  # the far boat exists only in shot 6 (boat_far=1)
    else:  # s6
        v["sky_blend"] = 1.0
        v["dawn_drift"] = 0.012 * lt
        v["gust"] = 0.35
        v["rain"] = 0.0
        v["wave_scale"] = 0.5
        v["sun"] = 1.0
        v["exposure"] = 0.4
        v["lamp"] = 1.0 - ease((lt - 0.6) / 1.3)
        v["lens"] = 6.0 * v["lamp"]
        v["shadow_bnd"] = -80.0
        loc = cam0 + np.array([0, 0, 0.6 * ease(lt / 2.5)])
        tgt = tgt0 + np.array([0, 0, 3.0 * ease(lt / 2.5)])
        v["boat"] = FAR_BOAT + [0, 0, bob(t, 0.15, 6.0)]
    if sh in ("s5", "s6"):
        gl = []
        for k, gu in enumerate(GULLS[sh]):
            p = gu["p"]
            if sh == "s6":
                p = p + np.array([3.5 * lt * (1 if k % 2 else -1), 1.0 * lt, 0.3 * math.sin(lt * 2 + k)])
            gl.append([*p.tolist(), gu["span"], gu["flap"]])
        v["gulls"] = gl
    fwd = norm(tgt - loc)
    side = norm(np.cross(fwd, [0, 0, 1.0]))
    up = np.cross(side, fwd)
    v["cam"] = dict(pos=loc.tolist(), fwd=fwd.tolist(), up=up.tolist(),
                    fov=math.degrees(2 * math.atan(18.0 / lens_mm)))
    for k_, x_ in list(v.items()):
        if isinstance(x_, np.ndarray):
            v[k_] = x_.tolist()
    return v


def terrain_grid(x0=-160, x1=360, y0=-40, y1=460, step=1.0):
    xs = np.arange(x0, x1 + 1e-6, step)
    ys = np.arange(y0, y1 + 1e-6, step)
    X, Y = np.meshgrid(xs, ys)
    Z, Sd = C.terrain_height(X, Y)
    zq = np.clip(np.round(Z * 100), -32000, 32000).astype("<i2")
    sq = np.clip(np.round(Sd * 50), -32000, 32000).astype("<i2")
    return dict(x0=x0, y0=y0, step=step, nx=len(xs), ny=len(ys), zscale=0.01, sscale=0.02,
                z=base64.b64encode(zq.tobytes()).decode(), s=base64.b64encode(sq.tobytes()).decode())


def main():
    n = int(round(DURATION * FPS))
    frames = [frame(f) for f in range(n)]
    consts = dict(lighthouse=LH.tolist(), lh_ground=LH_GROUND, tower_h=H_TOWER, lamp=LAMP.tolist(),
                  boat_storm=BOAT_STORM.tolist(), boat_s2=S["s2"]["boat"].tolist(), boat_heading=0.6,
                  far_boat=FAR_BOAT.tolist(), far_boat_heading=sa + 1.2, sun_az=SUN_AZ, sun_el=SUN_EL,
                  storm_gap_az=9.0, storm_gap_el=3.5, wind_dir=[-0.75, 0.6], rain_dir=[-0.35, 0.15, -1.0],
                  coast=C.COAST.tolist(), dawn_cam=DCAM.tolist(), plateau=C.PLATEAU)
    shots = {k: dict(t0=a, t1=b, f0=frame_range(k)[0], f1=frame_range(k)[1]) for k, (a, b) in SHOT_TIMES.items()}
    out = dict(meta=dict(source="keeper film.py mirror (tools/export_fallback.py)", fps=FPS, duration=DURATION,
                         nframes=n, up="Z"), shots=shots, consts=consts, frames=frames, terrain=terrain_grid())
    p = os.path.join(HERE, "data", "fallback.js")
    with open(p, "w") as fh:
        fh.write("// generated by tools/export_fallback.py - do not edit\nexport default ")
        json.dump(out, fh, separators=(",", ":"))
        fh.write(";\n")
    print("wrote", p, os.path.getsize(p), "bytes; lamp", LAMP.tolist(), "dawn cam", DCAM.tolist(),
          "s4 cam", S["s4"]["cam"].tolist(), "s1 cam", S["s1"]["cam"].tolist())


main()
