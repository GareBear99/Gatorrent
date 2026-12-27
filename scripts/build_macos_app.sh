#!/bin/bash
# Gatorrent LOCAL macOS Intel test build: PyInstaller + stable signing.
#
# Pipeline (order matters):
#   1. Preflight: macOS, Intel (x86_64) python, PyQt5 +
#      PyQtWebEngine importable.  A bundle built without
#      PyQtWebEngine still launches (Main.py catches the import)
#      and only shows "WebEngine Not Available" when the browser
#      pane opens -- so missing WebEngine aborts the build here,
#      before anything is produced.
#   2. PyInstaller with Gatorrent.spec (collects
#      QtWebEngineWidgets/Core, the QtWebEngineProcess helper and
#      Chromium resources; onedir + BUNDLE, bundle id
#      com.garebear.gatorrent).
#   3. Verify the finished .app actually contains
#      QtWebEngineProcess and qtwebengine_resources.pak; fail if
#      not, rather than handing Gary another broken bundle.
#   4. Sign with scripts/build_macos_local.sh: the stable
#      self-signed "Gatorrent Local Signing" identity, never
#      ad-hoc, so the macOS Downloads-folder (TCC) grant persists
#      across rebuilds.  Then verify the final signature is not
#      ad-hoc.
#
# LOCAL test build only: self-signed, not notarized, not a
# release.  Release needs Developer ID + notarization and Gary's
# explicit approval.
#
# Usage: scripts/build_macos_app.sh
#   PYTHON=/path/to/python3 scripts/build_macos_app.sh
#   (default: python3 on PATH; use the venv python that has
#    requirements.txt + PyInstaller installed)
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
APP="dist/Gatorrent.app"

if [ "$(uname)" != "Darwin" ]; then
  echo "macOS only: PyInstaller cannot cross-build a Mac .app." >&2
  exit 1
fi

# 1. Preflight -------------------------------------------------------------
# Gary's Mac mini is Intel; an arm64 python would emit a bundle
# that cannot launch there ("bad CPU type in executable").
ARCH="$("$PYTHON" -c 'import platform; print(platform.machine())')"
if [ "$ARCH" != "x86_64" ]; then
  echo "Refusing to build: $PYTHON is $ARCH, need x86_64 (Intel)." >&2
  echo "Use an Intel python (e.g. /usr/local/bin/python3 on the mini)." >&2
  exit 1
fi

if ! "$PYTHON" -c 'import PyQt5.QtWebEngineCore, PyQt5.QtWebEngineWidgets' 2>/dev/null; then
  echo "Refusing to build: PyQtWebEngine is not importable by $PYTHON." >&2
  echo "The bundle would show 'WebEngine Not Available'. Fix with:" >&2
  echo "  $PYTHON -m pip install -r requirements.txt" >&2
  exit 1
fi
if ! "$PYTHON" -c 'import PyInstaller' 2>/dev/null; then
  echo "PyInstaller not installed for $PYTHON. Fix with:" >&2
  echo "  $PYTHON -m pip install pyinstaller" >&2
  exit 1
fi
if ! "$PYTHON" -c 'import libtorrent' 2>/dev/null; then
  echo "Refusing to build: libtorrent is not importable by $PYTHON." >&2
  echo "The bundle would accept magnets then fail to initialize." >&2
  exit 1
fi

# 2. Build -----------------------------------------------------------------
"$PYTHON" -m PyInstaller --noconfirm --clean Gatorrent.spec

if [ ! -d "$APP" ]; then
  echo "Build failed: $APP was not produced." >&2
  exit 1
fi

# 3. Verify WebEngine really made it into the bundle -----------------------
if ! find "$APP" -name QtWebEngineProcess -type f | grep -q .; then
  echo "Build failed: QtWebEngineProcess missing from $APP." >&2
  echo "Do not ship this bundle; the browser pane would be dead." >&2
  exit 1
fi
if ! find "$APP" -name 'qtwebengine_resources.pak' | grep -q .; then
  echo "Build failed: qtwebengine_resources.pak missing from $APP." >&2
  exit 1
fi
if ! find "$APP" \( -name 'libtorrent*' -o -path '*libtorrent/*' \) | grep -q .; then
  echo "Build failed: libtorrent missing from $APP." >&2
  echo "Do not ship this bundle; magnet adds would fail." >&2
  exit 1
fi
echo "libtorrent verified in bundle"
echo "WebEngine verified in bundle:"
find "$APP" \( -name QtWebEngineProcess -o \
  -name 'qtwebengine_resources.pak' \) -print

# 4. Stable signing (never ad-hoc) -----------------------------------------
# Stamps CFBundleIdentifier + NSDownloadsFolderUsageDescription
# into Info.plist and deep-signs with the stable local identity.
scripts/build_macos_local.sh "$APP"

# Final guard: the signature Gary runs must not be ad-hoc, or TCC
# re-asks for Downloads on the next rebuild.
if codesign -dvv "$APP" 2>&1 | grep -q 'Signature=adhoc'; then
  echo "Build failed: $APP is ad-hoc signed after stable signing." >&2
  exit 1
fi
codesign --verify --deep --strict "$APP"

echo "Done (local test build, not a release): $APP"
