#!/bin/bash
# out/motion (12 consecutive frames of shot 1 and of shot 4) -> out/motion_test.mp4 at the film rate,
# plus a per-frame change report (mean absolute difference between neighbours).
cd "$(dirname "$0")/.."
BL=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
M1=${1:-20}; M4=${2:-180}
TMP=$(mktemp -d); i=0
FPS=$(python3 lib/filmspec.py fps)
for f in $(seq $M1 $((M1 + 11))) $(seq $M4 $((M4 + 11))); do
  p=out/motion/$(printf f%04d.png $f); [ -s "$p" ] && { ln -s "$PWD/$p" "$TMP/$(printf m%03d.png $i)"; i=$((i+1)); }
done
nice -n 15 ffmpeg -hide_banner -loglevel error -y -framerate $FPS -i "$TMP/m%03d.png" -c:v libx264 -crf 16 -pix_fmt yuv420p out/motion_test.mp4
rm -rf "$TMP"
nice -n 15 "$BL" -b --factory-startup --python-expr "
import bpy, numpy as np
def L(f):
    im=bpy.data.images.load('$PWD/out/motion/f%04d.png'%f); im.colorspace_settings.name='Non-Color'
    w,h=im.size; a=np.empty(w*h*4,np.float32); im.pixels.foreach_get(a); a=a.reshape(h,w,4)[...,:3].mean(-1); bpy.data.images.remove(im); return a
for rng in (range($M1,$M1+12), range($M4,$M4+12)):
    prev=None; out=[]
    for f in rng:
        a=L(f)
        if prev is not None: out.append('%.4f'%np.abs(a-prev).mean())
        prev=a
    print('DIFF', list(rng)[0], ' '.join(out))
" 2>/dev/null | grep DIFF
echo "wrote out/motion_test.mp4"
