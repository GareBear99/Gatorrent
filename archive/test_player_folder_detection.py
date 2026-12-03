#!/usr/bin/env python3
"""Test the player's folder detection logic"""
import os
import json

# Load config
cfg = json.load(open(os.path.expanduser('~/.eerie_torrenter/data/config.json')))
base_download = cfg.get('download_path', '/Users/TheRustySpoon/Desktop')

# Test with first download
downloads = cfg.get('downloads', [])
if not downloads:
    print("No downloads found")
    exit(1)

test_download = downloads[0]
torrent_name = test_download.get('name', 'Unnamed')
stored_path = test_download.get('path', '')

print(f"Testing folder detection for: {torrent_name}")
print(f"Base download path: {base_download}")
print(f"Stored path: {stored_path}")
print()

# Simulate the fixed logic
target_folder = None

# 1. Check stored path - but only if it's specific
if stored_path and os.path.exists(stored_path):
    if stored_path != base_download:
        target_folder = stored_path
        print(f"✓ Using stored path (it's specific): {target_folder}")
    else:
        print(f"✗ Stored path is base directory, skipping")
        target_folder = None

# 4. Try to construct torrent subfolder
if not target_folder and torrent_name and torrent_name not in ["Magnet Link", "URL Download", "Unnamed"]:
    torrent_folder = os.path.join(base_download, torrent_name)
    print(f"Trying torrent subfolder: {torrent_folder}")
    if os.path.exists(torrent_folder):
        target_folder = torrent_folder
        print(f"✓ Found torrent subfolder: {target_folder}")
    else:
        print(f"✗ Torrent subfolder doesn't exist")

if target_folder:
    print(f"\nFinal target folder: {target_folder}")
    print(f"\nScanning for media files...")
    
    # Quick scan for media
    media_count = 0
    for root, dirs, files in os.walk(target_folder):
        for f in files:
            ext = os.path.splitext(f.lower())[1]
            if ext in ['.mp4', '.mkv', '.avi', '.mp3', '.wav', '.flac', '.m4a', '.mov']:
                media_count += 1
                if media_count <= 3:
                    print(f"  - {f}")
        if media_count >= 10:
            break
    
    print(f"\nTotal media files found: {media_count}")
else:
    print("\n✗ Could not find target folder")
