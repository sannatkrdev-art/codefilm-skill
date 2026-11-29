"""Contact sheet: Blender -b --factory-startup -P tools/sheet.py -- out.jpg a.jpg b.jpg ..."""
import sys
import numpy as np
import bpy
argv = sys.argv[sys.argv.index("--") + 1:]
dst, srcs = argv[0], argv[1:]
arrs = []
for f in srcs:
    im = bpy.data.images.load(f)
    w, h = im.size
    a = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(a)
    arrs.append(a.reshape(h, w, 4))
H = max(a.shape[0] for a in arrs)
W = sum(a.shape[1] for a in arrs) + 8 * (len(arrs) - 1)
out = np.zeros((H, W, 4), np.float32)
out[..., 3] = 1
x = 0
for a in arrs:
    out[H - a.shape[0]:, x:x + a.shape[1]] = a
    x += a.shape[1] + 8
img = bpy.data.images.new("sheet", W, H)
img.pixels.foreach_set(out.ravel())
img.filepath_raw = dst
img.file_format = "JPEG"
img.save()
