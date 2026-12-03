#!/usr/bin/env python3
"""Test fuzzy folder matching"""
import os

base_download = "/Users/TheRustySpoon/Desktop"
torrent_name = "Osiris+2025+1080p+AMZN+WEB-DL+DDP5+1+H+264-BYNDR"

print(f"Looking for: {torrent_name}")
print(f"In: {base_download}")
print()

# Get core name without special chars for matching
core_name = torrent_name.replace("+", " ").replace(".", " ").lower()
core_words = [w for w in core_name.split() if len(w) > 3][:5]

print(f"Core name: {core_name}")
print(f"Core words: {core_words}")
print()

if core_words and os.path.exists(base_download):
    print("Checking folders:")
    for item in os.listdir(base_download):
        item_path = os.path.join(base_download, item)
        if os.path.isdir(item_path):
            item_lower = item.lower()
            matches = sum(1 for word in core_words if word in item_lower)
            if matches >= min(3, len(core_words)):
                print(f"✓ MATCH: {item} (matched {matches}/{len(core_words)} words)")
                print(f"   Path: {item_path}")
                
                # Check for media files
                media_count = 0
                for root, dirs, files in os.walk(item_path):
                    for f in files:
                        ext = os.path.splitext(f.lower())[1]
                        if ext in ['.mp4', '.mkv', '.avi', '.mp3', '.wav']:
                            media_count += 1
                            if media_count <= 2:
                                print(f"      - {f}")
                    if media_count >= 5:
                        break
                print(f"   Media files: {media_count}")
                break
