#!/bin/sh
# Render the pitch deck PDF from deck.html.
# Usage: docs/pitch/render.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf="$DIR/WhoSaid-pitch-deck.pdf" "file://$DIR/deck.html" 2>/dev/null
echo "wrote $DIR/WhoSaid-pitch-deck.pdf"
