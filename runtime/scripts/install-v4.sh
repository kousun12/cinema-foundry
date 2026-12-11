#!/usr/bin/env bash
# Installs Cinema Foundry v2 runtime v4 lib, scaffold, catalog, and CLI tools
# from a checkout of kousun12/cinema-foundry into /opt/cinema-foundry.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
ROOT="/opt/cinema-foundry"

mkdir -p "$ROOT/lib" "$ROOT/scaffold" "$ROOT/tools" "$ROOT/catalog"
rm -rf "$ROOT/lib"/* "$ROOT/scaffold"/* "$ROOT/catalog"/*
cp -a "$REPO_DIR/runtime/lib"/. "$ROOT/lib/"
cp -a "$REPO_DIR/runtime/scaffold"/. "$ROOT/scaffold/"
cp -a "$REPO_DIR/runtime/tools"/. "$ROOT/tools/"
cp -a "$REPO_DIR/catalog"/. "$ROOT/catalog/"
cp -a "$REPO_DIR/THIRD_PARTY_NOTICES.md" "$ROOT/THIRD_PARTY_NOTICES.md"

chmod +x "$ROOT/tools"/cf-*.py "$ROOT/tools"/cf-*.mjs
ln -sf "$ROOT/tools/cf-init.py" /usr/local/bin/cf-init
ln -sf "$ROOT/tools/cf-build.py" /usr/local/bin/cf-build
ln -sf "$ROOT/tools/cf-capture.mjs" /usr/local/bin/cf-capture
ln -sf "$ROOT/tools/cf-grid.py" /usr/local/bin/cf-grid
ln -sf "$ROOT/tools/cf-motion-strip.mjs" /usr/local/bin/cf-motion-strip
ln -sf "$ROOT/tools/cf-audio-check.mjs" /usr/local/bin/cf-audio-check
ln -sf "$ROOT/tools/cf-audio-grid.py" /usr/local/bin/cf-audio-grid
ln -sf "$ROOT/tools/cf-verify.py" /usr/local/bin/cf-verify
ln -sf "$ROOT/tools/cf-export-mp4.mjs" /usr/local/bin/cf-export-mp4
ln -sf "$ROOT/tools/cf-cc0-fetch.py" /usr/local/bin/cf-cc0-fetch
ln -sf "$ROOT/tools/cf-audio-sync-test.mjs" /usr/local/bin/cf-audio-sync-test

rm -rf /tmp/cf-three-cache
echo "Installed Cinema Foundry runtime v4 into $ROOT"
