#!/bin/bash
# Render film frames with Blender, restart-safe (frames already on disk are skipped).
#   ./film.sh <out_dir> <samples|default> <scale%> <step> [shots...]      (ENGINE=cycles|eevee, default cycles)
#   ./film.sh out/still 64 50 1 s1                 # style frames: add FRAMES=12 for one frame
#   ./film.sh out/anim 16 50 4                     # animatic: every 4th frame, low samples, half size
#   ./film.sh out/frames default 100 1             # the final render (freeze the code first: git commit)
# One Blender at a time, niced (NICE=15 by default). Never run a GPU preview beside a GPU render.
cd "$(dirname "$0")"
OUT=${1:-out/frames}; SAMP=${2:-default}; SCALE=${3:-100}; STEP=${4:-1}
shift 4 2>/dev/null
SHOTS=${*:-$(python3 lib/filmspec.py shots)}
BL=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
[ -x "$BL" ] || { echo "Blender not found: set BLENDER=/path/to/blender"; exit 1; }
if pgrep -f "Blender.*-P film.py" >/dev/null || pgrep -f "blender.*-P film.py" >/dev/null; then
  echo "another film.py render is running; one heavy render at a time"; exit 1
fi
mkdir -p "$OUT" out/logs
for s in $SHOTS; do
  EXTRA="engine=${ENGINE:-cycles}"
  [ "$SAMP" != "default" ] && EXTRA="$EXTRA samples=$SAMP"
  [ -n "$FRAMES" ] && EXTRA="$EXTRA frames=$FRAMES"
  LOG="out/logs/${s}_$(basename "$OUT").log"
  T0=$(date +%s)
  nice -n ${NICE:-15} "$BL" -b --factory-startup --python-exit-code 1 -P film.py -- shot=$s out="$OUT" \
     scale=$SCALE step=$STEP $EXTRA $OPTS > "$LOG" 2>&1
  RC=$?
  echo "$s done in $(( $(date +%s) - T0 ))s (exit $RC)"
  grep "\[film\]" "$LOG" | tail -2
  [ $RC -ne 0 ] && { tail -25 "$LOG"; exit $RC; }
done
exit 0
