#!/bin/bash

# Gatorrent Launch Script with WebEngine Enabled
# Thin wrapper around run.sh (the single supported launch path): sets the
# WebEngine environment for video support, then launches the app.
#
# Phase 6: the --disable-web-security / --allow-running-insecure-content
# flags were removed (U11 — they must never reach the shipped browser),
# and the wrong-case `python3 main.py` launch line is gone.
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "🐊 Starting Gatorrent with WebEngine Browser..."
echo "================================================"

# Set WebEngine environment variables for video support
export QT_AUTO_SCREEN_SCALE_FACTOR=1
export QT_ENABLE_HIGHDPI_SCALING=1
export QTWEBENGINE_DISABLE_SANDBOX=1
export QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu --disable-software-rasterizer --enable-features=VaapiVideoDecoder --disable-features=VizDisplayCompositor --enable-accelerated-video-decode --enable-gpu-rasterization --autoplay-policy=no-user-gesture-required --allow-cross-origin-auth-prompt"
export QT_QUICK_BACKEND=software

# Video codec and media support
export QTWEBENGINE_MEDIA_CODECS=proprietary
export QTWEBENGINE_ENABLE_VIDEO=1

echo "✅ WebEngine environment configured"
echo "ℹ️  Launching with integrated browser enabled..."
echo ""

exec "$SCRIPT_DIR/run.sh" "$@"
