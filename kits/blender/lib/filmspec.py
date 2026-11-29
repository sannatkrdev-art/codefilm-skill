"""The film's timing in one place: frame rate, size and shot times in SECONDS.
Change FPS here and every script follows (frame ranges, encode, animatic, sheet).
Runs under plain python3 too (no bpy): `python3 lib/filmspec.py` prints the frame table.

SHOTS maps a shot id to (start s, end s, scene script in shots/, scene options).
One scene script can serve several shots with different options (camera, light, weather)."""
import math

FPS = 24
WIDTH, HEIGHT = 1080, 1920
DURATION = 6.0
SHOTS = {
    "s1": (0.0, 3.0, "hill", dict(cam="wide")),
    "s2": (3.0, 6.0, "hill", dict(cam="low")),
}
SAMPLES = {"s1": 128, "s2": 128}      # final Cycles samples per shot (EEVEE uses its own default)
NFRAMES = int(round(DURATION * FPS))


def frame_range(shot):
    t0, t1 = SHOTS[shot][0], SHOTS[shot][1]
    return int(math.ceil(t0 * FPS - 1e-9)), int(math.ceil(t1 * FPS - 1e-9)) - 1


if __name__ == "__main__":
    import sys
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "fps":
        print(FPS)
    elif arg == "n":
        print(NFRAMES)
    elif arg == "size":
        print(f"{WIDTH} {HEIGHT}")
    elif arg == "shots":
        print(" ".join(SHOTS))
    else:
        for s in SHOTS:
            a, b = frame_range(s)
            print(s, a, b)
