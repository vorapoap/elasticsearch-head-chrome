#!/usr/bin/env bash
# Build the store packages from the repo root:
#   dist/meh-<version>-chrome.zip   upload to the Chrome Web Store dashboard
#   dist/meh-<version>-edge.zip     upload to Microsoft Partner Center
# The Edge manifest drops "update_url" (Edge rejects it) and says
# "browser extension" instead of "Chrome extension" in the description.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

VERSION="$(node -p 'require("./manifest.json").version')"
DIST="$ROOT/dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

node --check elasticsearch-head/app.js
node --check elasticsearch-head/health.js

# Everything except tests, store art, mockups, build tooling, output, docs and dotfiles.
rsync -a \
  --exclude='.*' \
  --exclude='/tests/' \
  --exclude='/store-assets/' \
  --exclude='/scripts/' \
  --exclude='/dist/' \
  --exclude='/doc/' \
  --exclude='/mockups/' \
  --exclude='/docs/' \
  --exclude='*.md' \
  --exclude='/docker-compose.yml' \
  --exclude='__pycache__/' \
  --exclude='node_modules/' \
  "$ROOT/" "$STAGE/chrome/"

cp -R "$STAGE/chrome" "$STAGE/edge"
node -e '
  const fs = require("fs");
  const p = process.argv[1];
  const m = JSON.parse(fs.readFileSync(p, "utf8"));
  delete m.update_url;
  m.description = m.description.replace("Chrome extension", "browser extension");
  fs.writeFileSync(p, JSON.stringify(m, null, 4) + "\n");
' "$STAGE/edge/manifest.json"

mkdir -p "$DIST"
for target in chrome edge; do
  out="$DIST/meh-$VERSION-$target.zip"
  rm -f "$out"
  (cd "$STAGE/$target" && zip -qrX "$out" .)
  echo "$out ($(unzip -l "$out" | tail -1 | awk '{print $2}') files)"
done
