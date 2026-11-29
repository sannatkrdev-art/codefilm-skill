#!/bin/bash
# codefilm setup: checks the tools, installs the three.js kit's node packages, and makes a small
# Python env with numpy for the sound toolkit. Safe to run again.
#   scripts/setup.sh
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
OK=1; BLENDER_OK=0
say() { printf '%-10s %s\n' "$1" "$2"; }
mac() { [ "$(uname)" = "Darwin" ]; }

# --- ffmpeg / ffprobe
if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
  say ffmpeg "ok ($(ffmpeg -version | head -1 | awk '{print $3}'))"
  ffmpeg -hide_banner -filters 2>/dev/null | grep -q " drawtext " || say "" "note: this ffmpeg has no drawtext filter; sheets will have no labels"
else
  OK=0; say ffmpeg "MISSING"
  if mac; then echo "           install: brew install ffmpeg"; else echo "           install: sudo apt install ffmpeg"; fi
fi

# --- node
if command -v node >/dev/null && [ "$(node -p 'process.versions.node.split(".")[0]')" -ge 18 ]; then
  say node "ok ($(node -v))"
else
  OK=0; say node "MISSING or older than 18"
  if mac; then echo "           install: brew install node"; else echo "           install: see https://nodejs.org (version 18 or newer)"; fi
fi

# --- Chrome / Chromium (headless frame render for the three.js engine)
CH="${CHROME:-}"
for p in "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "/Applications/Chromium.app/Contents/MacOS/Chromium" \
         /usr/bin/google-chrome /usr/bin/google-chrome-stable /usr/bin/chromium /usr/bin/chromium-browser; do
  [ -z "$CH" ] && [ -x "$p" ] && CH="$p"
done
[ -z "$CH" ] && CH="$(command -v google-chrome || command -v chromium || command -v chromium-browser || true)"
if [ -n "$CH" ]; then say chrome "ok ($CH)"; else
  OK=0; say chrome "MISSING"
  if mac; then echo "           install: brew install --cask google-chrome   (or set CHROME=/path/to/chrome)"
  else echo "           install: sudo apt install chromium   (or set CHROME=/path/to/chrome)"; fi
fi

# --- Blender (optional: without it only the three.js engine is offered)
BL="${BLENDER:-$(command -v blender || true)}"
[ -z "$BL" ] && [ -x /Applications/Blender.app/Contents/MacOS/Blender ] && BL=/Applications/Blender.app/Contents/MacOS/Blender
if [ -n "$BL" ] && [ -x "$BL" ]; then
  V=$("$BL" --version 2>/dev/null | head -1 | awk '{print $2}')
  say blender "ok ($V at $BL)"; BLENDER_OK=1
  case "$V" in 4.[0-1]*|3.*|2.*) echo "           note: the Blender kit is tested on 5.3; 4.2 or newer should work" ;; esac
else
  say blender "not found (optional). Only the three.js engine will be offered."
  if mac; then echo "           install: brew install --cask blender   (or set BLENDER=/path/to/blender)"
  else echo "           install: https://www.blender.org/download/   (or set BLENDER=/path/to/blender)"; fi
fi

# --- node packages for the three.js kit (shared by every project through a symlink)
if command -v npm >/dev/null; then
  if [ -d "$SKILL/kits/three/node_modules/three" ] && [ -d "$SKILL/kits/three/node_modules/puppeteer-core" ]; then
    say npm "ok (three.js kit packages present)"
  else
    echo "npm        installing three + puppeteer-core into kits/three ..."
    (cd "$SKILL/kits/three" && npm install --no-audit --no-fund --loglevel=error) && say npm "ok" || { OK=0; say npm "install FAILED"; }
  fi
  [ -e "$SKILL/examples/keeper/three/node_modules" ] || ln -s ../../../kits/three/node_modules "$SKILL/examples/keeper/three/node_modules"
fi

# --- Python with numpy (sound toolkit). Uses the skill's .venv; falls back to Blender's own Python.
PY=""
if [ -x "$SKILL/.venv/bin/python" ] && "$SKILL/.venv/bin/python" -c "import numpy" 2>/dev/null; then PY="$SKILL/.venv/bin/python"; fi
if [ -z "$PY" ]; then
  for c in python3.13 python3.12 python3.11 python3.10 python3; do
    command -v $c >/dev/null || continue
    $c -m venv "$SKILL/.venv" 2>/dev/null && "$SKILL/.venv/bin/python" -m pip install -q numpy 2>/dev/null \
      && "$SKILL/.venv/bin/python" -c "import numpy" 2>/dev/null && { PY="$SKILL/.venv/bin/python"; break; }
    rm -rf "$SKILL/.venv"
  done
fi
if [ -z "$PY" ] && [ "$BLENDER_OK" = 1 ]; then
  BP=$(ls "$(dirname "$BL")"/../Resources/*/python/bin/python3* 2>/dev/null | head -1)
  [ -n "$BP" ] && "$BP" -c "import numpy" 2>/dev/null && PY="$BP"
fi
if [ -n "$PY" ]; then
  echo "$PY" > "$SKILL/.python"; say python "ok, numpy ready ($PY)"
else
  OK=0; say python "no Python with numpy for the sound toolkit"
  echo "           install: python3 -m pip install numpy   (then run setup again)"
fi

echo
if [ $OK = 1 ]; then
  echo "READY. Engines: three$( [ $BLENDER_OK = 1 ] && echo ', blender-eevee, blender-cycles')"
else
  echo "NOT READY: install what is MISSING above, then run scripts/setup.sh again."; exit 1
fi
