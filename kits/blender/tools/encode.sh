#!/bin/bash
# Frames + score -> MP4: H.264 yuv420p at the film rate in lib/filmspec.py, crf 16, AAC 192k, -14 LUFS.
#   tools/encode.sh [frames_dir] [score.wav] [out.mp4]
# Refuses to encode if any frame is missing (a gap would shorten the film without warning).
cd "$(dirname "$0")/.."
FR=${1:-out/frames}; AU=${2:-out/score.wav}; OUT=${3:-out/film.mp4}
FPS=$(python3 lib/filmspec.py fps); NF=$(python3 lib/filmspec.py n); read W H <<< "$(python3 lib/filmspec.py size)"
missing=0
for f in $(seq 0 $((NF - 1))); do p="$FR/$(printf f%04d.png $f)"; [ -s "$p" ] || { [ $missing -lt 10 ] && echo "MISSING $p"; missing=$((missing + 1)); }; done
[ $missing -eq 0 ] || { echo "$missing of $NF frames missing in $FR: render them first (film.sh skips what exists)"; exit 1; }
AUD=(); AF=()
if [ -s "$AU" ]; then AUD=(-i "$AU"); AF=(-map 0:v:0 -map 1:a:0 -af "loudnorm=I=-14:TP=-1.5:LRA=11" -c:a aac -b:a 192k -ar 48000 -shortest)
else echo "note: no $AU, encoding without sound"; fi
nice -n ${NICE:-15} ffmpeg -hide_banner -loglevel error -y -framerate $FPS -start_number 0 -i "$FR/f%04d.png" "${AUD[@]}" \
  -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -vf "scale=$W:$H:flags=lanczos" "${AF[@]}" \
  -frames:v $NF -movflags +faststart "$OUT" && echo "wrote $OUT ($NF frames at $FPS fps)"
