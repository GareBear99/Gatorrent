#!/bin/bash

# Gatorrent launcher (legacy name — kept working).
#
# Phase 6: the hardcoded /Users/TheRustySpoon/miniconda3 path and the
# output-discarding `nohup ... > /dev/null 2>&1 &` launch are gone. This
# is now a thin shim over run.sh, the single supported launch path.
# Output stays on the terminal so failures are visible.
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

exec "$SCRIPT_DIR/run.sh" "$@"
