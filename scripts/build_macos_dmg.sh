#!/bin/bash
# Gatorrent macOS Intel DMG build (local/release-candidate artefact).
#
# Builds dist/Gatorrent.app through scripts/build_macos_app.sh, then
# packages it with an Applications symlink into a compressed DMG and
# verifies the DMG. This script never publishes anything.
#
# Required environment:
#   PYTHON=/path/to/intel/python3   (default: python3)
#   POOL_TRUST=/path/to/pool_trust.json
#       Public trust material only. It is validated with the client's
#       own verify-trust command before copying, copied into the
#       build tree only for PyInstaller to bundle, and removed from
#       the build tree afterwards. It is gitignored and never
#       committed. Owner/root seeds must never be passed here.
# Optional:
#   OUTPUT=/path/to/Gatorrent-V1.0.1-Alpha-macOS-Intel.dmg
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
OUTPUT="${OUTPUT:-$PWD/dist/Gatorrent-V1.0.1-Alpha-macOS-Intel.dmg}"
APP="$PWD/dist/Gatorrent.app"

if [ "$(uname)" != "Darwin" ]; then
  echo "macOS only: PyInstaller cannot cross-build a Mac .app." >&2
  exit 1
fi
if [ -z "${POOL_TRUST:-}" ] || [ ! -f "$POOL_TRUST" ]; then
  echo "POOL_TRUST must name the public pool_trust.json to bundle." >&2
  exit 1
fi
# Refuse a crippled bundle: every runtime the download section needs
# must be present in the build environment and therefore collected.
"$PYTHON" - <<'PY'
import importlib
import shutil
import sys
missing = []
for module in ("PyQt5.QtWebEngineWidgets", "libtorrent", "yt_dlp"):
    try:
        importlib.import_module(module)
    except Exception as exc:
        missing.append(f"{module}: {exc}")
if not shutil.which("ffmpeg"):
    missing.append("ffmpeg executable")
if missing:
    print("Refusing DMG build; missing runtime(s):", file=sys.stderr)
    for item in missing:
        print(" -", item, file=sys.stderr)
    raise SystemExit(1)
PY
# Validate public trust material before it enters the bundle. The
# validator rejects secret-bearing configs.
"$PYTHON" pooled_server.py verify-trust --trust "$POOL_TRUST"

cleanup_trust=0
if [ ! -f pool_trust.json ]; then
  cp "$POOL_TRUST" pool_trust.json
  cleanup_trust=1
elif ! cmp -s "$POOL_TRUST" pool_trust.json; then
  echo "Existing pool_trust.json differs from POOL_TRUST; refusing." >&2
  exit 1
fi
cleanup() {
  if [ "$cleanup_trust" = "1" ]; then
    rm -f pool_trust.json
  fi
}
trap cleanup EXIT

PYTHON="$PYTHON" scripts/build_macos_app.sh

# Structural checks on the exact app that will enter the DMG.
test -d "$APP"
find "$APP" -name QtWebEngineProcess -type f | grep -q .
find "$APP" -name 'qtwebengine_resources.pak' | grep -q .
find "$APP" -name 'pool_trust.json' | grep -q .
find "$APP" -name 'ffmpeg' -type f | grep -q .
find "$APP" \( -name 'libtorrent*' -o -path '*libtorrent/*' \) | grep -q .
codesign --verify --deep --strict "$APP"
if codesign -dvv "$APP" 2>&1 | grep -q 'Signature=adhoc'; then
  echo "Refusing DMG: app is ad-hoc signed." >&2
  exit 1
fi
file "$APP/Contents/MacOS/Gatorrent"

STAGE="$(mktemp -d "${TMPDIR:-/tmp}/gatorrent-dmg.XXXXXX")"
trap 'rm -rf "$STAGE"; cleanup' EXIT
cp -R "$APP" "$STAGE/Gatorrent.app"
ln -s /Applications "$STAGE/Applications"
mkdir -p "$(dirname "$OUTPUT")"
rm -f "$OUTPUT"
hdiutil create -volname "Gatorrent" -srcfolder "$STAGE" \
  -ov -format UDZO "$OUTPUT"
hdiutil verify "$OUTPUT"
shasum -a 256 "$OUTPUT"
stat -f 'DMG bytes: %z' "$OUTPUT"
echo "Done (local artefact, not published): $OUTPUT"
