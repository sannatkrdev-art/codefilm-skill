#!/bin/bash
# Start a film project from a kit.
#   scripts/new_project.sh <three|blender> <project dir>
# Copies the kit, adds BIBLE.md from the template, links the shared node packages (three.js),
# and makes the folder a git repo so the code can be frozen (committed) before a long render.
set -e
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
ENGINE=${1:?usage: new_project.sh <three|blender> <project dir>}
DIR=${2:?usage: new_project.sh <three|blender> <project dir>}
case "$ENGINE" in
  three|threejs) KIT=three ;;
  blender|blender-eevee|blender-cycles|eevee|cycles) KIT=blender ;;
  *) echo "engine must be three or blender (got $ENGINE)"; exit 1 ;;
esac
if [ -e "$DIR" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ]; then echo "$DIR exists and is not empty; pick a new folder"; exit 1; fi
mkdir -p "$DIR"
DIR="$(cd "$DIR" && pwd)"
# copy the kit without installed packages or renders
( cd "$SKILL/kits/$KIT" && tar --exclude node_modules --exclude out --exclude __pycache__ -cf - . ) | ( cd "$DIR" && tar -xf - )
cp "$SKILL/references/bible-template.md" "$DIR/BIBLE.md"
mkdir -p "$DIR/out"
if [ $KIT = three ]; then
  if [ -d "$SKILL/kits/three/node_modules" ]; then ln -s "$SKILL/kits/three/node_modules" "$DIR/node_modules"
  else echo "note: run $SKILL/scripts/setup.sh first (node packages are missing)"; fi
fi
printf 'out/\n.python\nnode_modules\n__pycache__/\n*.blend1\n.DS_Store\n' > "$DIR/.gitignore"
if command -v git >/dev/null; then (cd "$DIR" && git init -q 2>/dev/null && echo "git repo made (commit before every long render)"); fi
[ -f "$SKILL/.python" ] && cp "$SKILL/.python" "$DIR/.python"
echo "project ready: $DIR  (engine kit: $KIT)"
if [ $KIT = three ]; then
  echo "  style frames: node tools/shoot.js film.html out/style.jpg 1.5,4.5 2 --full"
  echo "  animatic:     node tools/render.js film.html out/animatic.mp4 --step 4"
  echo "  final:        node tools/render.js film.html out/film.mp4 out/score.wav"
else
  echo "  style frame:  ./film.sh out/still 64 50 1 s1   (or frames=<n>, see film.sh)"
  echo "  animatic:     ./film.sh out/anim 16 50 4 && tools/animatic.sh"
  echo "  final:        ./film.sh out/frames default 100 1 && tools/encode.sh"
fi
