# YouTube UI Integration Guide

## Overview

The enhanced YouTube egging system has been successfully integrated with the fixed downloader. Your UI can now trigger actual downloads that:

✅ **Only create 1 playlist info file per URL** (prevents duplicates)  
✅ **Actually download videos** using yt-dlp  
✅ **Resume downloads on restart** automatically  
✅ **Track progress** and status in real-time  

## Quick Start

### 1. Install Dependencies

```bash
# Install yt-dlp for actual downloads
brew install yt-dlp
# or
pip install yt-dlp
```

### 2. Basic UI Integration

```python
from enhanced_youtube_egging_system import EnhancedYouTubeEggingSystem

# Initialize (usually once in your main app)
youtube_system = EnhancedYouTubeEggingSystem("youtube_egging.db")
```

### 3. Core UI Methods

#### Create/Get Playlist (handles duplicates automatically)
```python
async def handle_playlist_url(client_id: str, playlist_url: str):
    """When user enters a YouTube playlist URL"""
    
    result = await youtube_system.create_playlist_from_url(
        client_id=client_id,
        playlist_url=playlist_url,
        available_power=100.0  # 10.67% egging power available
    )
    
    if result['success']:
        playlist_id = result['playlist_id']
        
        if 'existing' in result['message']:
            print(f"📋 Found existing playlist: {result['title']}")
            print(f"   Progress: {result['videos_downloaded']}/{result['total_videos']}")
        else:
            print(f"🆕 Created new playlist: {result['title']}")
        
        return playlist_id
    else:
        print(f"❌ Error: {result['error']}")
        return None
```

#### Start Downloads
```python
async def start_playlist_downloads(playlist_id: str):
    """When user clicks 'Start Downloads' button"""
    
    download_result = await youtube_system.start_video_download(playlist_id)
    
    if download_result['success']:
        downloads_started = download_result['downloads_started']
        print(f"🚀 Started {downloads_started} downloads")
        return True
    else:
        print(f"❌ Download failed: {download_result['error']}")
        return False
```

#### Check Status
```python
def get_playlist_status(playlist_id: str):
    """Get current download progress for UI display"""
    
    status = youtube_system.get_playlist_status_from_fixed_downloader(playlist_id)
    
    if status['success']:
        return {
            'title': status['title'],
            'total_videos': status['total_videos'],
            'downloaded': status['videos_downloaded'],
            'status': status['status'],
            'breakdown': status['status_counts'],
            'download_dir': status['download_dir']
        }
    else:
        return None
```

#### List All Playlists
```python
def get_all_playlists():
    """Get all playlists for UI display"""
    
    result = youtube_system.list_all_playlists()
    
    if result['success']:
        return result['playlists']
    else:
        return []
```

## Complete UI Integration Example

```python
import asyncio
from enhanced_youtube_egging_system import EnhancedYouTubeEggingSystem

class YouTubePlaylistUI:
    def __init__(self):
        self.youtube_system = EnhancedYouTubeEggingSystem()
        self.client_id = "your_client_id_here"
    
    async def add_playlist(self, url: str):
        """Add a YouTube playlist URL"""
        
        # Create/get playlist (prevents duplicates)
        result = await self.youtube_system.create_playlist_from_url(
            client_id=self.client_id,
            playlist_url=url,
            available_power=100.0
        )
        
        if result['success']:
            playlist_id = result['playlist_id']
            
            # Update UI with playlist info
            self.display_playlist_added(
                title=result['title'],
                videos=result['total_videos'],
                downloaded=result.get('videos_downloaded', 0),
                status=result.get('message', 'Ready')
            )
            
            # Automatically start downloads if this is a new playlist
            if 'New playlist created' in result.get('message', ''):
                await self.start_downloads(playlist_id)
            
            return playlist_id
        else:
            self.show_error(f"Failed to add playlist: {result['error']}")
            return None
    
    async def start_downloads(self, playlist_id: str):
        """Start downloading videos from playlist"""
        
        # Show loading state in UI
        self.show_loading("Starting downloads...")
        
        download_result = await self.youtube_system.start_video_download(playlist_id)
        
        self.hide_loading()
        
        if download_result['success']:
            downloads_started = download_result['downloads_started']
            
            if downloads_started > 0:
                self.show_success(f"Started {downloads_started} downloads")
                
                # Start progress monitoring
                self.start_progress_monitoring(playlist_id)
            else:
                self.show_info("No pending downloads to start")
        else:
            self.show_error(f"Download failed: {download_result['error']}")
    
    async def resume_downloads(self, playlist_id: str):
        """Resume paused/failed downloads"""
        
        resume_result = await self.youtube_system.resume_playlist_downloads(
            playlist_id, max_concurrent=2
        )
        
        if resume_result['success']:
            if resume_result.get('downloads_started', 0) > 0:
                self.show_success(f"Resumed {resume_result['downloads_started']} downloads")
            else:
                self.show_info(resume_result.get('message', 'Nothing to resume'))
        else:
            self.show_error(f"Resume failed: {resume_result['error']}")
    
    def start_progress_monitoring(self, playlist_id: str):
        """Monitor download progress (call periodically)"""
        
        status = self.youtube_system.get_playlist_status_from_fixed_downloader(playlist_id)
        
        if status['success']:
            # Update progress bar
            total = status['total_videos']
            downloaded = status['videos_downloaded']
            progress = (downloaded / total) * 100 if total > 0 else 0
            
            self.update_progress_bar(progress)
            
            # Update status text
            breakdown = status['status_counts']
            pending = breakdown.get('pending', 0)
            downloading = breakdown.get('downloading', 0)
            completed = breakdown.get('completed', 0)
            failed = breakdown.get('failed', 0)
            
            status_text = f"Downloaded: {completed}, Downloading: {downloading}, Pending: {pending}"
            if failed > 0:
                status_text += f", Failed: {failed}"
            
            self.update_status_text(status_text)
            
            # Check if downloads are complete
            if pending == 0 and downloading == 0:
                self.on_downloads_complete(completed, failed)
    
    def get_all_playlists_for_display(self):
        """Get formatted playlist data for UI table/list"""
        
        playlists = self.youtube_system.list_all_playlists()
        
        if not playlists.get('success'):
            return []
        
        formatted = []
        for playlist in playlists['playlists']:
            # Get detailed status
            status = self.youtube_system.get_playlist_status_from_fixed_downloader(
                playlist['playlist_id']
            )
            
            formatted.append({
                'id': playlist['playlist_id'],
                'title': playlist['title'],
                'status': playlist['status'],
                'total': playlist['total_videos'],
                'downloaded': playlist['videos_downloaded'],
                'progress': f"{playlist['videos_downloaded']}/{playlist['total_videos']}",
                'download_dir': status.get('download_dir', 'N/A') if status.get('success') else 'N/A'
            })
        
        return formatted
    
    # UI methods (implement based on your UI framework)
    def display_playlist_added(self, title, videos, downloaded, status):
        pass  # Update your UI
    
    def show_error(self, message):
        pass  # Show error message
    
    def show_success(self, message):
        pass  # Show success message
    
    def show_info(self, message):
        pass  # Show info message
    
    def show_loading(self, message):
        pass  # Show loading indicator
    
    def hide_loading(self):
        pass  # Hide loading indicator
    
    def update_progress_bar(self, progress):
        pass  # Update progress bar (0-100)
    
    def update_status_text(self, status):
        pass  # Update status text
    
    def on_downloads_complete(self, completed, failed):
        pass  # Handle completion
```

## Key Features for Your Users

### 1. Duplicate Prevention
- **Same URL = Same Playlist**: Users can paste the same URL multiple times, system will reuse existing playlist
- **No Duplicate Downloads**: Already downloaded videos won't be re-downloaded
- **Status Tracking**: Shows existing progress when URL is re-added

### 2. Auto-Resume on Restart  
- **Startup Recovery**: When app restarts, pending downloads automatically resume
- **Progress Preservation**: All download progress is saved and restored
- **Manual Resume**: Users can manually resume paused/failed downloads

### 3. Real Downloads
- **Actual Files**: Uses yt-dlp to download actual video files
- **Organized Storage**: Downloads go to `YouTube_Downloads/playlist_<hash>/`
- **Progress Tracking**: Real-time status updates during downloads

### 4. Status Monitoring
- **Detailed Breakdown**: Shows pending/downloading/completed/failed counts
- **Progress Percentage**: Calculate completion percentage for progress bars
- **File Locations**: Know where downloaded files are stored

## Testing the Integration

Run the test script to verify everything works:

```bash
python test_enhanced_youtube_integration.py
```

This will test:
- ✅ Playlist creation/deduplication
- ✅ Actual downloads starting  
- ✅ Status tracking
- ✅ Resume functionality
- ✅ Restart/auto-resume
- ✅ Consensus integration

## Troubleshooting

### Downloads Not Starting
```bash
# Check if yt-dlp is installed
yt-dlp --version

# Install if missing
brew install yt-dlp
# or
pip install yt-dlp
```

### Playlist Info Files
- **Location**: `playlist_info/playlist_<hash>.json`
- **One per URL**: Same URL = same file (no duplicates)
- **Persistent**: Survives app restarts

### Download Locations
- **Base Directory**: `YouTube_Downloads/`
- **Per Playlist**: `YouTube_Downloads/playlist_<hash>/`
- **File Names**: `<video_id>_<safe_title>.<ext>`

## Next Steps

1. **Wire into your UI**: Use the example code above
2. **Test with real URLs**: Try the integration test script  
3. **Add progress monitoring**: Call status methods periodically
4. **Handle edge cases**: Network errors, disk space, etc.

Your YouTube playlist system now actually downloads videos and prevents duplicates! 🎉