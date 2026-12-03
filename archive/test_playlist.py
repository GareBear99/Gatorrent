#!/usr/bin/env python3

import subprocess
import json

def test_playlist_detection(url):
    """Test what yt-dlp returns for the playlist URL"""
    print(f"Testing URL: {url}")
    
    try:
        # Test what get_media_info actually does
        result = subprocess.run([
            'yt-dlp', '--dump-json', '--no-download', url
        ], capture_output=True, text=True, timeout=60)
        
        if result.returncode != 0:
            print(f"ERROR: yt-dlp failed: {result.stderr}")
            return None
        
        # Show stderr even on success (warnings)
        if result.stderr.strip():
            print(f"STDERR (warnings): {result.stderr[:200]}...")
        
        # Parse JSON output (may be multiple lines for playlists)
        lines = result.stdout.strip().split('\n')
        print(f"Number of JSON lines returned: {len(lines)}")
        
        if len(lines) == 1:
            # Single video
            info = json.loads(lines[0])
            print("Detected as: SINGLE VIDEO")
            print(f"Title: {info.get('title', 'Unknown')}")
            print(f"_type: {info.get('_type', 'Unknown')}")
            return info
        else:
            # Playlist - return playlist info
            print("Detected as: PLAYLIST")
            entries = []
            playlist_title = None
            
            for i, line in enumerate(lines):
                if line.strip():
                    try:
                        entry = json.loads(line)
                        entries.append(entry)
                        
                        # Get playlist title from first entry
                        if i == 0:
                            if 'playlist_title' in entry:
                                playlist_title = entry['playlist_title']
                                print(f"Playlist title: {playlist_title}")
                            elif 'playlist' in entry:
                                playlist_title = entry['playlist']
                                print(f"Playlist title: {playlist_title}")
                    except json.JSONDecodeError:
                        continue
            
            playlist_info = {
                '_type': 'playlist',
                'entries': entries,
                'title': playlist_title or 'YouTube Playlist'
            }
            
            print(f"Final playlist info:")
            print(f"  Title: {playlist_info['title']}")
            print(f"  Entries: {len(playlist_info['entries'])}")
            print(f"  _type: {playlist_info['_type']}")
            
            return playlist_info
            
    except subprocess.TimeoutExpired:
        print("ERROR: Request timed out")
        return None
    except Exception as e:
        print(f"ERROR: Exception occurred: {e}")
        return None

if __name__ == "__main__":
    # Test the playlist URL
    url = "https://www.youtube.com/playlist?list=PLaYwqg3nCf6UtSe0MPZ7IxU7wgEavewdI"
    
    print("=" * 60)
    print("TESTING PLAYLIST DETECTION")
    print("=" * 60)
    
    result = test_playlist_detection(url)
    
    if result:
        print("\n" + "=" * 60)
        print("RESULT:")
        if result.get('_type') == 'playlist':
            print("✓ Successfully detected as playlist")
        else:
            print("✗ NOT detected as playlist")
        print("=" * 60)
    else:
        print("\n✗ FAILED to get any result")