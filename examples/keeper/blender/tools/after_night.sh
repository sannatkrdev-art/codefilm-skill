#!/bin/bash
# Runs after the main night chain: shot 2 at full quality, a gap-filling pass over every shot
# (restart-safe, so finished frames are skipped), a 336-frame check, then the final encode.
# One niced Blender at a time. Usage (from the frozen night worktree):
#   tools/after_night.sh <commit-for-s2> [worktree dir, default this repo]
cd "${2:-$(dirname "$0")/..}" || exit 1
COMMIT=$1
echo "--- after_night: waiting for the main chain $(date)"
while pgrep -f "film.sh out/frames default 100 1 s6 s5 s1 s3 s4" >/dev/null; do sleep 30; done
echo "--- after_night: main chain done $(date); checking out $COMMIT for shot 2"
git checkout -q "$COMMIT" || { echo "checkout failed"; exit 1; }
NICE=${NICE:-5} ./film.sh out/frames default 100 1 s2
NICE=${NICE:-5} ./film.sh out/frames default 100 1 s1 s2 s3 s4 s5 s6       # fill any gaps
N=$(python3 lib/filmspec.py n)
missing=0
for f in $(seq 0 $((N - 1))); do
  p=out/frames/$(printf f%04d.png $f)
  [ -s "$p" ] || { echo "MISSING $p"; missing=$((missing + 1)); }
done
echo "--- after_night: $missing of $N frames missing $(date)"
[ $missing -eq 0 ] || exit 1
nice -n ${NICE:-5} tools/encode.sh && echo "--- after_night: encoded $(date)"
