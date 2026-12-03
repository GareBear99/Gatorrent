#!/usr/bin/env python3

import subprocess
import json

def test_flat_playlist(url):
    """Test the flat-playlist extraction"""
    print(f"Testing flat-playlist for: {url}")
    
    try:
        result = subprocess.run([
            'yt-dlp', 
            '--flat-playlist',
            '--dump-json', 
            '--no-download',
            url
        ], capture_output=True, text=True, timeout=45)
        
        if result.returncode != 0:
            print(f"ERROR: {result.stderr}")
            return None
        
        lines = result.stdout.strip().split('\n')
        print(f"Total lines: {len(lines)}")
        
        entries = []
        playlist_title = 'Unknown Playlist'
        
        for i, line in enumerate(lines):
            if line.strip():
                try:
                    entry = json.loads(line)
                    entries.append(entry)
                    
                    if i == 0:  # First entry
                        print(f"First entry keys: {list(entry.keys())}")
                        print(f"Entry _type: {entry.get('_type')}")
                        print(f"Entry title: {entry.get('title')}")
                        if 'playlist_title' in entry:
                            playlist_title = entry['playlist_title']
                            print(f"Found playlist_title: {playlist_title}")
                        elif 'playlist' in entry:
                            playlist_title = entry['playlist']
                            print(f"Found playlist: {playlist_title}")
                        
                except json.JSONDecodeError as e:
                    print(f"JSON decode error on line {i}: {e}")
                    continue
        
        print(f"Successfully parsed {len(entries)} entries")
        print(f"Final playlist title: {playlist_title}")
        
        return {
            '_type': 'playlist',
            'entries': entries,
            'title': playlist_title
        }
        
    except Exception as e:
        print(f"Exception: {e}")
        return None

if __name__ == "__main__":
    url = "https://www.youtube.com/playlist?list=PLaYwqg3nCf6UtSe0MPZ7IxU7wgEavewdI"
    result = test_flat_playlist(url)
    
    if result:
        print(f"\n✓ SUCCESS:")
        print(f"  Type: {result['_type']}")
        print(f"  Title: {result['title']}")
        print(f"  Entries: {len(result['entries'])}")
    else:
        print("\n✗ FAILED")