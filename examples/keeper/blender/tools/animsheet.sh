#!/bin/bash
# Contact sheet: 3 frames per shot (start, middle, end) from a frame dir, labelled.
#   tools/animsheet.sh out/anim out/animatic_sheet.jpg
cd "$(dirname "$0")/.."
FR=${1:-out/anim}; OUT=${2:-out/animatic_sheet.jpg}
TMP=$(mktemp -d)
FONT=/System/Library/Fonts/Helvetica.ttc
i=0
pick() {  # nearest existing frame at or after $1, not beyond $2
  for f in $(seq $1 $2); do [ -s "$FR/$(printf f%04d.png $f)" ] && { echo $f; return; }; done
  for f in $(seq $2 -1 $1); do [ -s "$FR/$(printf f%04d.png $f)" ] && { echo $f; return; }; done
}
FPS=$(python3 lib/filmspec.py fps)
python3 lib/filmspec.py | while read s a b; do
  m=$(( (a + b) / 2 ))
  for f in $(pick $a $m) $(pick $m $b) $(pick $(( b - 4 )) $b); do
    ffmpeg -hide_banner -loglevel error -y -i "$FR/$(printf f%04d.png $f)" \
      -vf "scale=270:480,drawtext=fontfile=$FONT:text='$s  f$f  t=$(printf %.2f $(echo "$f/$FPS" | bc -l))s':x=8:y=8:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.55" \
      "$TMP/$(printf %02d $i).png"
    i=$((i+1))
  done
done
ffmpeg -hide_banner -loglevel error -y -framerate 1 -i "$TMP/%02d.png" -vf "tile=3x6:padding=4:color=black" -frames:v 1 -q:v 3 "$TMP/sheet.jpg"
# one row per shot: start, middle, end
ffmpeg -hide_banner -loglevel error -y -i "$TMP/sheet.jpg" "$OUT"
rm -rf "$TMP"
echo "wrote $OUT"
