"""The film's timing in one place: frame rate and shot times in SECONDS.
Change FPS here and every script follows (frame ranges, encode, animatic, sheet).
Runs under plain python3 too (no bpy): `python3 lib/filmspec.py` prints the frame table."""
import math

FPS = 24
DURATION = 14.0
SHOT_TIMES = {  # start, end (seconds)
    "s1": (0.0, 2.2),
    "s2": (2.2, 4.4),
    "s3": (4.4, 6.4),
    "s4": (6.4, 9.0),
    "s5": (9.0, 11.5),
    "s6": (11.5, 14.0),
}
NFRAMES = int(round(DURATION * FPS))


def frame_range(shot):
    t0, t1 = SHOT_TIMES[shot]
    return int(math.ceil(t0 * FPS - 1e-9)), int(math.ceil(t1 * FPS - 1e-9)) - 1


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "fps":
        print(FPS)
    elif len(sys.argv) > 1 and sys.argv[1] == "n":
        print(NFRAMES)
    else:
        for s in SHOT_TIMES:
            a, b = frame_range(s)
            print(s, a, b)
