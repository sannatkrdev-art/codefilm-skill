#!/bin/bash
# Render film frames, restart-safe (existing frames are skipped).
#   ./film.sh <out_dir> <samples|default> <scale> <step> [shots...]
#   ./film.sh out/frames default 100 1            # the full night render
#   ./film.sh out/anim 16 50 4                    # animatic (every 4th frame)
cd "$(dirname "$0")"
OUT=${1:-out/frames}; SAMP=${2:-default}; SCALE=${3:-100}; STEP=${4:-1}
shift 4 2>/dev/null
SHOTS=${*:-s1 s2 s3 s4 s5 s6}
BL=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
mkdir -p "$OUT" out/logs
for s in $SHOTS; do
  EXTRA=""
  [ "$SAMP" != "default" ] && EXTRA="samples=$SAMP"
  T0=$(date +%s)
  nice -n ${NICE:-15} "$BL" -b --factory-startup --python-exit-code 1 -P film.py -- shot=$s out="$OUT" \
     scale=$SCALE step=$STEP $EXTRA > "out/logs/${s}_$(basename $OUT).log" 2>&1
  echo "$s done in $(( $(date +%s) - T0 ))s (exit $?)"
  grep "\[film\]" "out/logs/${s}_$(basename $OUT).log" | tail -2
done
