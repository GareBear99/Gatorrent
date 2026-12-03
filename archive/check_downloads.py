#!/usr/bin/env python3
import json
import os

cfg = json.load(open(os.path.expanduser('~/.eerie_torrenter/data/config.json')))
downloads = cfg.get('downloads', [])

print(f'Total downloads: {len(downloads)}')
print('\nDownloads with existing files:')

found_count = 0
for i, d in enumerate(downloads):
    name = d.get('name', 'Unnamed')[:60]
    path = d.get('path', '')
    stopped = d.get('stopped', False)
    progress = d.get('progress', 0)
    dtype = d.get('type', 'torrent')
    
    # Check if path exists
    if not path or not os.path.exists(path):
        continue
    
    # Check for media files
    try:
        files = []
        for root, dirs, filenames in os.walk(path):
            for f in filenames:
                ext = os.path.splitext(f.lower())[1]
                if ext in ['.mp4', '.mkv', '.avi', '.mp3', '.wav', '.flac', '.m4a', '.mov']:
                    files.append(os.path.join(root, f))
            if len(files) >= 5:
                break
        
        if files:
            found_count += 1
            print(f'\n{found_count}. {name}')
            print(f'   Type: {dtype}')
            print(f'   Stopped: {stopped}')
            print(f'   Progress: {progress}')
            print(f'   Path: {path}')
            print(f'   Media files: {len(files)}')
            if len(files) <= 5:
                for f in files:
                    print(f'      - {os.path.basename(f)}')
            else:
                for f in files[:3]:
                    print(f'      - {os.path.basename(f)}')
                print(f'      ... and {len(files) - 3} more')
            
            if found_count >= 3:
                break
                
    except Exception as e:
        pass

if found_count == 0:
    print('\nNo downloads with media files found.')
    print('All downloads may be stopped before completion.')
