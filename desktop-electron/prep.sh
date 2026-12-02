#!/bin/sh
set -e
cd "$(dirname "$0")"
SITE=".."
OUT="dist"
rm -rf "$OUT" && mkdir -p "$OUT/data"
cp -r "$SITE/index.html" "$SITE/css" "$SITE/js" "$SITE/img" "$OUT/"
cp "$SITE/data/released-meta.json" "$SITE/data/tracker-index.json" "$SITE/data/eras.json" "$SITE/data/about.json" "$OUT/data/"
rm -rf "$OUT/js/radio" "$OUT/css/radio"
echo "prepped $OUT"
 