#!/bin/bash

echo "=== Smart Startup Test ==="
echo ""

CONFIG_FILE="$HOME/.eerie_torrenter/data/config.json"

echo "1. Checking config before startup..."
python3 -c "
import json
cfg = json.load(open('$CONFIG_FILE'))
print(f'Smart startup mode: {cfg.get(\"smart_startup_mode\", \"NOT SET\")}')
print(f'Total downloads: {len(cfg.get(\"downloads\", []))}')
print(f'Stopped downloads: {sum(1 for d in cfg.get(\"downloads\", []) if d.get(\"stopped\", False))}')
"

echo ""
echo "2. Checking torrent states..."
python3 -c "
import json
from pathlib import Path

state_file = Path('torrent_states/torrents.json')
if state_file.exists():
    states = json.load(open(state_file))
    print(f'Total torrent states: {len(states)}')
    
    status_counts = {}
    for state in states:
        status = state.get('status', 'unknown')
        status_counts[status] = status_counts.get(status, 0) + 1
    
    for status, count in sorted(status_counts.items()):
        print(f'  {status}: {count}')
else:
    print('No torrent state file found')
"

echo ""
echo "=== Test Complete ==="
