# Playlist Download Workflow

## Overview
When a playlist (YouTube, SoundCloud, Spotify, etc.) is downloaded, the system:
1. ✅ **Extracts all URLs** from the playlist
2. ✅ **Creates a numbered text file** with all songs/videos
3. ✅ **Deletes old text files** before creating new ones
4. ✅ **Downloads each URL individually** (NOT as a playlist)
5. ✅ **Saves to same directory** with numerical prefixes

## Current Implementation

### Step 1: Extract Playlist Information
```python
# In MediaWorker.run()
media_list = self.extract_media_list()
# Returns: [{'number': 1, 'title': 'Song Name', 'url': 'https://...', ...}, ...]
```

### Step 2: Clean Up Old Files & Create New Text File
```python
# In create_numbered_playlist_file()
self._cleanup_old_playlist_files(download_dir)  # DELETE OLD FILES
playlist_path = os.path.join(download_dir, f"{platform}_playlist_{timestamp}.txt")
```

**Text File Format:**
```
YouTube Download List
Generated: 2025-10-23 06:05:00
Source: https://youtube.com/playlist?list=...
Download Format: MP3
Total Items: 50

================================================================================

001. Song Title One
     ID: abc123
     Duration: 3:45
     File Size: 8.5 MB
     Format: MP3
     Uploader: Artist Name
     URL: https://www.youtube.com/watch?v=abc123

002. Song Title Two
     ID: def456
     Duration: 4:12
     File Size: 9.8 MB
     Format: MP3
     Uploader: Artist Name
     URL: https://www.youtube.com/watch?v=def456

...

================================================================================
End of playlist - Ready for sequential download

Download Instructions:
- Each video will be downloaded individually
- Files will be numbered in sequence (001, 002, etc.)
- All files saved to same folder for sequential playback
```

### Step 3: Download Each URL Individually
```python
# In download_items_from_playlist_file()
urls_with_info = self._extract_urls_from_playlist_file(playlist_file_path)

for url_info in urls_with_info:
    item_number = url_info['number']  # 001, 002, 003, etc.
    item_title = url_info['title']
    item_url = url_info['url']
    
    # Download as SINGLE VIDEO (not playlist)
    self.download_single_item_with_retry(item_info, download_dir, item_number, total_items)
```

### Step 4: Build yt-dlp Command (KEY FEATURE)
```python
# In _build_download_command()
cmd = ['yt-dlp']
cmd.extend(['--no-playlist'])  # ✅ FORCE SINGLE ITEM DOWNLOAD

# Numbered filename matching playlist order
filename_template = f'{item_index:03d} - %(title)s.%(ext)s'
cmd.extend(['-o', filename_template])

cmd.append(item_url)  # Individual URL from text file
```

**Key Flag: `--no-playlist`**
- This flag ensures that even if the URL is part of a playlist, only the single video is downloaded
- Without this flag, yt-dlp might download the entire playlist when given a playlist URL

### Step 5: Result
Files are downloaded with numerical prefixes:
```
youtube_downloads/playlist_abc123/
├── youtube_playlist_20251023_060500.txt    ← Text file with all URLs
├── 001 - First Song Title.mp3
├── 002 - Second Song Title.mp3
├── 003 - Third Song Title.mp3
└── ...
```

## Verification

### Test that `--no-playlist` works:
```bash
# Without --no-playlist (downloads entire playlist):
yt-dlp "https://www.youtube.com/watch?v=VIDEO_ID&list=PLAYLIST_ID"
# Result: All videos in playlist downloaded

# With --no-playlist (downloads only single video):
yt-dlp --no-playlist "https://www.youtube.com/watch?v=VIDEO_ID&list=PLAYLIST_ID"
# Result: Only VIDEO_ID downloaded ✅
```

## Code Flow Summary

```
User adds playlist URL
    ↓
MediaWorker.run()
    ↓
extract_media_list() → Get all URLs from playlist
    ↓
_cleanup_old_playlist_files() → Delete old .txt files
    ↓
create_numbered_playlist_file() → Create new .txt with URLs
    ↓
download_items_from_playlist_file() → Read .txt file
    ↓
For each URL in .txt:
    ↓
    download_single_item_with_retry()
        ↓
        _build_download_command()
            ↓
            Add --no-playlist flag ✅
            ↓
            Add numbered filename: "001 - Song.mp3"
        ↓
        Execute yt-dlp with URL
        ↓
        Verify file created
    ↓
    Move to next URL
    ↓
All downloads complete
```

## Platform Support

This workflow works for all supported platforms:
- ✅ **YouTube** - Playlists, channels, user uploads
- ✅ **SoundCloud** - Playlists, sets, user tracks
- ✅ **Spotify** - Playlists (via yt-dlp's spotify support)
- ✅ **Instagram** - Multiple posts
- ✅ **TikTok** - User profiles
- ✅ **Facebook** - Video collections

Each platform's URLs are extracted and downloaded individually.

## Error Handling

### Already Downloaded Files
```python
# Skip if already downloaded
if item_number in completed_indices:
    log_event(f"⏭ Skipping {item_number}/{total_items}: already downloaded")
    continue
```

### Failed Downloads
```python
# Retry up to max_retries times
for attempt in range(1, self.max_retries + 1):
    success = download_single_item()
    if success:
        break
    time.sleep(retry_delay)  # Exponential backoff
```

### Age-Restricted Content
```python
# On retry, try browser cookies
if attempt_num > 1:
    cmd.extend(['--cookies-from-browser', 'chrome'])
    cmd.extend(['--age-limit', '99'])
```

## Resume Support

If download is interrupted:
1. Text file persists with all URLs
2. `resume_info` tracks completed items
3. On resume, skips already downloaded files
4. Continues from last incomplete item

Example resume:
```python
resume_info = {
    'completed_count': 15,
    'next_item': 16,
    'completed_items': [
        {'index': 1, 'filename': '001 - Song.mp3'},
        {'index': 2, 'filename': '002 - Song.mp3'},
        ...
    ]
}
```

## Testing

To verify the system is working:

1. **Add a small playlist** (3-5 videos)
2. **Check the text file** is created with all URLs
3. **Verify each video** downloads individually (not as playlist)
4. **Check filenames** are numbered: `001 - Title.mp3`, `002 - Title.mp3`, etc.
5. **Pause and resume** to test resume functionality

## Common Issues & Solutions

### Issue: Downloads entire playlist instead of individual videos
**Solution:** Ensure `--no-playlist` flag is present in `_build_download_command()`

### Issue: Old text files accumulate
**Solution:** `_cleanup_old_playlist_files()` removes them before creating new ones

### Issue: Files not numbered correctly
**Solution:** Use `{item_index:03d}` format in filename template (line 4007)

### Issue: Playlist URLs not extracted
**Solution:** Check `_extract_urls_from_playlist_file()` regex patterns (line 3695)

## Future Enhancements

- [ ] **Parallel downloads** - Download multiple songs simultaneously (with rate limiting)
- [ ] **Thumbnail extraction** - Save video thumbnails as album art
- [ ] **Metadata tagging** - Add track numbers, album info to MP3 tags
- [ ] **Playlist sync** - Update when playlist changes
- [ ] **Export formats** - Generate M3U, PLS playlist files
