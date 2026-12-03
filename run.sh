#!/bin/bash

# Gatorrent Run Script for Unix-like systems (macOS, Linux)
# This script handles platform-specific requirements and runs the application.
# run.sh is the single supported launch path (Phase 6).

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}Starting Gatorrent...${NC}"

# Resolve the Python to run with: $VIRTUAL_ENV, ./venv, ../venv, else python3.
# (Phase 6: the old script required ./venv and pointed at setup.py, which
# is not in the shipped tree.)
if [ -n "${VIRTUAL_ENV:-}" ] && [ -x "$VIRTUAL_ENV/bin/python" ]; then
    GAT_PYTHON="$VIRTUAL_ENV/bin/python"
elif [ -x "$SCRIPT_DIR/venv/bin/python" ]; then
    GAT_PYTHON="$SCRIPT_DIR/venv/bin/python"
elif [ -x "$SCRIPT_DIR/../venv/bin/python" ]; then
    GAT_PYTHON="$SCRIPT_DIR/../venv/bin/python"
else
    echo -e "${YELLOW}No virtual environment found (looked for ./venv and ../venv).${NC}"
    echo "Falling back to system python3 — install requirements first: python3 -m pip install -r requirements.txt"
    GAT_PYTHON="python3"
fi

# Set Python path
export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"

# Platform-specific setup
if [[ "$OSTYPE" == "darwin"* ]]; then
    # macOS specific
    echo "Running on macOS"
    
    # Check if VLC is available
    if ! command -v vlc &> /dev/null && [ ! -d "/Applications/VLC.app" ]; then
        echo -e "${YELLOW}Warning: VLC not found. Some features may not work.${NC}"
        echo "Please install VLC from https://www.videolan.org/vlc/"
    fi
    
    # Set VLC library path for python-vlc on macOS
    if [ -d "/Applications/VLC.app/Contents/MacOS/lib" ]; then
        export VLC_PLUGIN_PATH="/Applications/VLC.app/Contents/MacOS/plugins"
        export DYLD_LIBRARY_PATH="/Applications/VLC.app/Contents/MacOS/lib:$DYLD_LIBRARY_PATH"
    fi
    
elif [[ "$OSTYPE" == "linux-gnu"* ]]; then
    # Linux specific
    echo "Running on Linux"
    
    # Check for required packages
    if ! command -v vlc &> /dev/null; then
        echo -e "${YELLOW}Warning: VLC not found. Please install it:${NC}"
        echo "Ubuntu/Debian: sudo apt-get install vlc"
        echo "Fedora: sudo dnf install vlc"
        echo "Arch: sudo pacman -S vlc"
    fi
    
    # Set library paths for Linux
    export LD_LIBRARY_PATH="/usr/lib/vlc:$LD_LIBRARY_PATH"
fi

# Run the application. `exec` so this script IS the app process: a SIGTERM
# (or the smoke test's terminate) reaches Python directly instead of
# killing only the wrapper and orphaning the app.
exec "$GAT_PYTHON" Main.py "$@"