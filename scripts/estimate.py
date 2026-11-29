#!/usr/bin/env python3
"""Render-time table for the engine choice. Plain python3, no packages.

  estimate.py --seconds 14 --fps 24                 every engine for one length and frame rate
  estimate.py --grid                                every length x frame rate, per engine
  estimate.py --engine blender-cycles --calibrate 75 --project DIR
                                                    replace the default with a measured number
                                                    (seconds per final frame) and save it in
                                                    DIR/calibration.json for later tables
  estimate.py --project DIR ...                     use DIR/calibration.json when it exists

Frames = seconds x fps, so render time grows with the frame rate as much as with the length.
Defaults are for 1080x1920 final quality on an Apple M4 laptop (16 GB); the calibrate step makes
them real for this machine and this film.
"""
import argparse
import json
import os

DEFAULTS = {  # seconds per final 1080x1920 frame, measured on an Apple M4 laptop, 16 GB
    "three": (0.6, "0.4 to 0.7 s measured (headless Chrome, full post chain)"),
    "blender-eevee": (30.0, "about 30 s measured"),
    "blender-cycles": (90.0, "50 to 160 s measured; dense grass, volumes and big seas are the slow end"),
}
LOOK = {
    "three": "real-time shading; fastest; good light and atmosphere, softer surface detail",
    "blender-eevee": "middle: rasterised with screen-space ray tracing and volumes",
    "blender-cycles": "finest: path-traced light, true soft shadows, translucent grass, glossy water",
}
ENCODE = 0.3   # s per frame for the final H.264 encode + checks (measured, preset slow)
BUILD = {"three": 5.0, "blender-eevee": 30.0, "blender-cycles": 30.0}   # scene build per shot (s)
ANIMATIC = {"three": 1.0, "blender-eevee": 0.12, "blender-cycles": 0.1}  # cost of one animatic frame (half size, low samples) vs a final one


def human(sec):
    if sec < 90:
        return f"{sec:.0f} s"
    if sec < 5400:
        return f"{sec / 60:.0f} min"
    return f"{sec / 3600:.1f} h"


def load(project):
    rates = {k: v[0] for k, v in DEFAULTS.items()}
    src = {k: "default (M4 laptop)" for k in DEFAULTS}
    if project:
        p = os.path.join(project, "calibration.json")
        if os.path.exists(p):
            for k, v in json.load(open(p)).items():
                if k in rates:
                    rates[k] = float(v)
                    src[k] = "measured here (calibration.json)"
    return rates, src


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seconds", type=float, default=14.0)
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--shots", type=int, default=5, help="number of shots (each builds its scene once)")
    ap.add_argument("--engine", choices=list(DEFAULTS))
    ap.add_argument("--calibrate", type=float, metavar="SEC_PER_FRAME")
    ap.add_argument("--project", help="project folder holding calibration.json")
    ap.add_argument("--grid", action="store_true", help="all lengths (6, 10, 14, 20 s) x fps (12, 24, 30)")
    ap.add_argument("--no-blender", action="store_true", help="hide the Blender engines")
    a = ap.parse_args()

    rates, src = load(a.project)
    if a.calibrate is not None:
        if not a.engine:
            ap.error("--calibrate needs --engine")
        rates[a.engine] = a.calibrate
        src[a.engine] = "measured (--calibrate)"
        if a.project:
            p = os.path.join(a.project, "calibration.json")
            data = json.load(open(p)) if os.path.exists(p) else {}
            data[a.engine] = a.calibrate
            json.dump(data, open(p, "w"), indent=1)
            print(f"saved {a.engine} = {a.calibrate} s per frame in {p}\n")
    engines = [e for e in DEFAULTS if not (a.no_blender and e.startswith("blender"))]
    if a.engine and a.calibrate is None:
        engines = [a.engine]

    if a.grid:
        for e in engines:
            print(f"{e}  ({rates[e]:g} s per frame, {src[e]})")
            print("  length  " + "".join(f"{f:>3} fps: frames / time     " for f in (12, 24, 30)))
            for s in (6, 10, 14, 20):
                row = ""
                for f in (12, 24, 30):
                    n = int(round(s * f))
                    row += f"        {n:>4} / {human(n * (rates[e] + ENCODE) + a.shots * BUILD[e]):<9}"
                print(f"  {s:>4} s{row}")
            print()
    else:
        n = int(round(a.seconds * a.fps))
        print(f"Film: {a.seconds:g} s at {a.fps} fps = {n} frames, 1080x1920, {a.shots} shots\n")
        print(f"{'engine':<16}{'frames':>7}{'s/frame':>9}{'final render':>14}{'animatic':>10}   source  (final includes the encode)")
        for e in engines:
            fin = n * (rates[e] + ENCODE) + a.shots * BUILD[e]
            ani = (n / 4) * rates[e] * ANIMATIC[e] + a.shots * BUILD[e]      # every 4th frame
            print(f"{e:<16}{n:>7}{rates[e]:>9g}{human(fin):>14}{human(ani):>10}   {src[e]}")
        print()
        for e in engines:
            print(f"  {e}: {LOOK[e]}. Default: {DEFAULTS[e][1]}.")
    print("\nNotes: frames = seconds x fps, so 30 fps costs 25% more than 24 and 12 fps half as much.")
    print("Defaults are for an Apple M4 laptop (16 GB). After the first real test frames, run")
    print("--calibrate <measured seconds per frame> --engine <engine> --project <dir> to make these real.")
    print("Add about 20% for style frames, re-renders and the encode.")


if __name__ == "__main__":
    main()
