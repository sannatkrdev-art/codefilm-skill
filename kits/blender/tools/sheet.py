"""Contact sheet: start, middle and end frame of every shot from a frames dir, one row per shot,
labelled "<shot>  f<frame>  t=<s>". Missing frames use the nearest one on disk (works on animatics).
    python3 tools/sheet.py [frames_dir] [out.jpg]          (plain python3 + ffmpeg; no Blender)"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib.filmspec import FPS, SHOTS, frame_range  # noqa: E402

FONTS = ["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"]
FONT = next((f for f in [os.environ.get("FONT")] + FONTS if f and os.path.exists(f)), None)


def ff(*a):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *a], check=True)


def main():
    fr = sys.argv[1] if len(sys.argv) > 1 else "out/frames"
    out = sys.argv[2] if len(sys.argv) > 2 else "out/sheet.jpg"
    have = sorted(int(f[1:5]) for f in os.listdir(fr) if f.startswith("f") and f.endswith(".png")
                  and not f.endswith(".tmp.png") and os.path.getsize(os.path.join(fr, f)) > 0)
    if not have:
        sys.exit(f"no frames in {fr}")
    tmp = tempfile.mkdtemp()
    n = 0
    for s in SHOTS:
        a, b = frame_range(s)
        m = min(4, (b - a) // 4)
        for want in (a + m, (a + b) // 2, b - m):
            pool = [x for x in have if a <= x <= b] or have     # prefer frames of this shot
            f = min(pool, key=lambda x: abs(x - want))
            vf = "scale=300:-2:flags=lanczos"
            if FONT:
                vf += (f",drawtext=fontfile='{FONT}':text='{s}  f{f}  t={f / FPS:.2f}s':x=8:y=8:fontsize=17:"
                       "fontcolor=0xfffaf0:box=1:boxcolor=0x101018@0.7:boxborderw=4")
            ff("-i", os.path.join(fr, f"f{f:04d}.png"), "-vf", vf, os.path.join(tmp, f"c{n:03d}.png"))
            n += 1
    ff("-framerate", "1", "-i", os.path.join(tmp, "c%03d.png"), "-vf",
       f"tile=3x{len(SHOTS)}:padding=4:margin=4:color=0x101018", "-frames:v", "1", "-q:v", "3", out)
    print("wrote", out)


if __name__ == "__main__":
    main()
