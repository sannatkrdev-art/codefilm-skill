#!/bin/bash
# One full-quality frame per shot (final samples, 100 %), copied to out/q_<shot>.jpg; prints times.
cd "$(dirname "$0")/.."
BL=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
for spec in ${SPECS:-s1:12 s2:70 s3:140 s4:205 s5:250 s6:300}; do
  s=${spec%%:*}; f=${spec##*:}
  nice -n ${NICE:-15} "$BL" -b --factory-startup --python-exit-code 1 -P film.py -- shot=$s frames=$f out=out/q \
     > out/logs/q_$s.log 2>&1
  grep "\[film\]" out/logs/q_$s.log | tail -2
  ffmpeg -hide_banner -loglevel error -y -i out/q/$(printf f%04d.png $f) -q:v 2 out/q_$s.jpg
done
