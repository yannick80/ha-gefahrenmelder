#!/bin/sh
# Renders the README preview image with headless Chrome (macOS path by default).
# Usage from the repo root:  sh docs/render-preview.sh
set -e
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
PROFILE="$(mktemp -d)"
PORT=8790
python3 -m http.server "$PORT" --bind 127.0.0.1 >/dev/null 2>&1 &
SERVER=$!
trap 'kill $SERVER; rm -rf "$PROFILE"' EXIT
sleep 1
"$CHROME" --headless=new --hide-scrollbars --force-device-scale-factor=2 --window-size=1440,1500 \
  --virtual-time-budget=5000 --user-data-dir="$PROFILE" --screenshot=docs/preview.png \
  "http://127.0.0.1:$PORT/docs/preview.html" 2>/dev/null
