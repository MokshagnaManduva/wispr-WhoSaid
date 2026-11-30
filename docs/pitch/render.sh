#!/bin/sh
# Render the pitch deck PDF with the live link filled in.
# Usage: docs/pitch/render.sh https://your-live-link
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
URL="${1:?usage: render.sh LIVE_URL}"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
TMP="$(mktemp -d)"
sed "s|{{LIVE_URL}}|$URL|g" "$DIR/deck.html" > "$TMP/deck.html"
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf="$DIR/WhoSaid-pitch-deck.pdf" "file://$TMP/deck.html" 2>/dev/null
rm -rf "$TMP"
echo "wrote $DIR/WhoSaid-pitch-deck.pdf"
