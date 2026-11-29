#!/bin/bash
# Frames + score -> out/keeper.mp4 (H.264 yuv420p at the film rate in lib/filmspec.py, crf 16, AAC 192k, loudnorm -14 LUFS).
#   tools/encode.sh [frames_dir] [score.wav] [out.mp4]
cd "$(dirname "$0")/.."
FR=${1:-out/frames}; AU=${2:-out/score.wav}; OUT=${3:-out/keeper.mp4}
FPS=$(python3 lib/filmspec.py fps); NF=$(python3 lib/filmspec.py n)
N=$(ls "$FR"/f*.png 2>/dev/null | grep -v tmp | wc -l | tr -d ' ')
[ "$N" -lt "$NF" ] && echo "warning: only $N of $NF frames in $FR"
ffmpeg -hide_banner -y -framerate $FPS -start_number 0 -i "$FR/f%04d.png" -i "$AU" \
  -c:v libx264 -preset slow -crf 16 -pix_fmt yuv420p -vf "scale=1080:1920:flags=lanczos" \
  -af "loudnorm=I=-14:TP=-1.5:LRA=11" -c:a aac -b:a 192k -ar 48000 -shortest -movflags +faststart "$OUT"
echo "wrote $OUT"
