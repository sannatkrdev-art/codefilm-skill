#!/bin/bash
# Animatic: every rendered frame is held until the next one (from film.sh ... <step>), at the film
# rate, half size, with the score if there is one.   tools/animatic.sh [frames_dir] [out.mp4]
cd "$(dirname "$0")/.."
FR=${1:-out/anim}; OUT=${2:-out/animatic.mp4}
FPS=$(python3 lib/filmspec.py fps); N=$(python3 lib/filmspec.py n)
TMP=$(mktemp -d); last=""
for f in $(seq 0 $((N - 1))); do
  p="$FR/$(printf f%04d.png $f)"; [ -s "$p" ] && last="$PWD/$p"
  [ -n "$last" ] && ln -s "$last" "$TMP/$(printf h%04d.png $f)"
done
[ -n "$last" ] || { echo "no frames in $FR"; rm -rf "$TMP"; exit 1; }
FIRST=$(ls "$TMP" | head -1 | sed 's/h0*\([0-9]\)/\1/; s/\.png//')
AUD=(); AF=()
[ -s out/score.wav ] && { AUD=(-i out/score.wav); AF=(-af "loudnorm=I=-14:TP=-1.5" -c:a aac -b:a 160k -shortest); }
nice -n ${NICE:-15} ffmpeg -hide_banner -loglevel error -y -framerate $FPS -start_number $FIRST -i "$TMP/h%04d.png" "${AUD[@]}" \
  -c:v libx264 -crf 20 -pix_fmt yuv420p -vf "scale=trunc(iw/4)*2:trunc(ih/4)*2" "${AF[@]}" "$OUT"
rm -rf "$TMP"; echo "wrote $OUT"
