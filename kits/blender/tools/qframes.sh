#!/bin/bash
# One full-quality frame per shot (final samples, 100 %), to out/q_<shot>.jpg, with times.
# Use it as the style-frame check before the night render. SPECS="s1:30 s2:100" picks the frames
# (default: the middle of each shot). ENGINE=eevee for EEVEE.
cd "$(dirname "$0")/.."
BL=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
mkdir -p out/logs
if [ -z "$SPECS" ]; then SPECS=$(python3 lib/filmspec.py | awk '{printf "%s:%d ", $1, ($2+$3)/2}'); fi
for spec in $SPECS; do
  s=${spec%%:*}; f=${spec##*:}
  nice -n ${NICE:-15} "$BL" -b --factory-startup --python-exit-code 1 -P film.py -- shot=$s frames=$f out=out/q \
     engine=${ENGINE:-cycles} > out/logs/q_$s.log 2>&1 || { tail -20 out/logs/q_$s.log; exit 1; }
  grep "\[film\]" out/logs/q_$s.log | tail -1
  ffmpeg -hide_banner -loglevel error -y -i out/q/$(printf f%04d.png $f) -q:v 2 out/q_$s.jpg && echo "wrote out/q_$s.jpg"
done
