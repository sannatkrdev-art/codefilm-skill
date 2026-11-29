#!/bin/bash
# Animatic: hold each rendered frame until the next one (every Nth frame, held to the film rate),
# with the score.   tools/animatic.sh [frames_dir] [out.mp4]
cd "$(dirname "$0")/.."
FR=${1:-out/anim}; OUT=${2:-out/animatic.mp4}
FPS=$(python3 lib/filmspec.py fps); N=$(python3 lib/filmspec.py n)
TMP=$(mktemp -d); last=""
for f in $(seq 0 $((N - 1))); do
  p="$FR/$(printf f%04d.png $f)"; [ -s "$p" ] && last="$PWD/$p"
  [ -n "$last" ] && ln -s "$last" "$TMP/$(printf h%04d.png $f)"
done
ffmpeg -hide_banner -loglevel error -y -framerate $FPS -i "$TMP/h%04d.png" -i out/score.wav \
  -c:v libx264 -crf 20 -pix_fmt yuv420p -vf "scale=540:960" -af "loudnorm=I=-14:TP=-1.5" \
  -c:a aac -b:a 160k -shortest "$OUT"
rm -rf "$TMP"; echo "wrote $OUT"
