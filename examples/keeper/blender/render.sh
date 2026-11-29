#!/bin/bash
# Usage: ./render.sh <shot> [samples] [scale%] [engine] [extra key=val ...]
#   ./render.sh a_eyes 32 50          fast Cycles preview (540x960)
#   ./render.sh a_eyes 384 100        final Cycles frame (1080x1920)
#   ./render.sh b_iron 64 100 eevee   EEVEE comparison
#   ./render.sh a_eyes 16 50 cycles clay=1   clay render (grey override)
# Writes out/<shot>_raw.png (straight from Blender), out/<shot>.png and out/<shot>.jpg
# (after the film finishing pass), and prints wall-clock time and peak memory.
set -euo pipefail
cd "$(dirname "$0")"
SHOT=${1:?shot name, e.g. a_eyes}
SAMPLES=${2:-32}
SCALE=${3:-50}
ENGINE=${4:-cycles}
shift $(( $# < 4 ? $# : 4 ))
EXTRA="$*"
BL=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
TAG=${TAG:-$SHOT}
mkdir -p out
RAW="out/${TAG}_raw.png"
LOG="out/${TAG}_render.log"

T0=$(date +%s)
/usr/bin/time -l "$BL" -b --factory-startup --python-exit-code 1 -P "shots/${SHOT}.py" -- \
  "$SAMPLES" "$SCALE" "$ENGINE" "$PWD/$RAW" $EXTRA > "$LOG" 2>&1 || { tail -40 "$LOG"; exit 1; }
T1=$(date +%s)
"$BL" -b --factory-startup -P lib/post.py -- "$PWD/$RAW" "$PWD/out/${TAG}.png" "$PWD/out/${TAG}.jpg" "${POST:-$SHOT}" \
  > "out/${TAG}_post.log" 2>&1 || { tail -20 "out/${TAG}_post.log"; exit 1; }
T2=$(date +%s)

RS=$(grep -o 'RENDER_SECONDS [0-9.]*' "$LOG" | tail -1 | awk '{print $2}')
PEAK=$(grep -o 'Peak [0-9.]*[MG]' "$LOG" | tail -1 || true)
RSS=$(grep 'maximum resident set size' "$LOG" | awk '{printf "%.0f MB", $1/1048576}')
echo "shot=$SHOT engine=$ENGINE samples=$SAMPLES scale=${SCALE}% extra='$EXTRA'"
echo "render_only=${RS}s  blender_total=$((T1-T0))s  post=$((T2-T1))s  blender_mem='$PEAK' max_rss=$RSS"
