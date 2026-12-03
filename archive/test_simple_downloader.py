#!/usr/bin/env python3
"""
Simple test for just the fixed YouTube downloader
"""

import asyncio
from fixed_youtube_playlist_downloader import FixedYouTubePlaylistDownloader

async def test_simple_download():
    """Test a simple download"""
    print("🧪 Testing Simple YouTube Downloader")
    print("=" * 50)
    
    # Initialize downloader
    downloader = FixedYouTubePlaylistDownloader()
    
    if not downloader.ytdlp_path:
        print("❌ yt-dlp not available")
        return
    
    # Test URL - a very short video
    test_url = "https://www.youtube.com/watch?v=jNQXAC9IVRw"  # "Me at the zoo" - 19 seconds
    
    print(f"📥 Testing download of: {test_url}")
    
    # Create playlist
    result = await downloader.create_or_get_playlist(
        client_id="test_simple",
        playlist_url=test_url,
        available_power=100.0
    )
    
    if not result['success']:
        print(f"❌ Failed to create playlist: {result['error']}")
        return
    
    playlist_id = result['playlist_id']
    print(f"✅ Playlist created: {result['title']}")
    print(f"   🆔 ID: {playlist_id}")
    print(f"   🎬 Videos: {result['total_videos']}")
    
    # Start download
    print(f"\n🚀 Starting download...")
    download_result = await downloader.start_downloads(playlist_id, max_concurrent=1)
    
    if download_result['success']:
        print(f"✅ Download started: {download_result['downloads_started']} videos")
        
        # Wait a bit and check status
        print(f"\n⏳ Waiting 30 seconds for download to complete...")
        await asyncio.sleep(30)
        
        status = downloader.get_playlist_status(playlist_id)
        if status['success']:
            print(f"📊 Final status:")
            print(f"   📝 Title: {status['title']}")
            print(f"   📊 Status: {status['status']}")
            print(f"   📥 Downloaded: {status['videos_downloaded']}/{status['total_videos']}")
            print(f"   📁 Directory: {status['download_dir']}")
            
            status_counts = status['status_counts']
            for status_type, count in status_counts.items():
                print(f"   {status_type}: {count}")
        else:
            print(f"❌ Failed to get status: {status['error']}")
    else:
        print(f"❌ Download failed: {download_result['error']}")
    
    print(f"\n🎉 Test complete!")

if __name__ == "__main__":
    asyncio.run(test_simple_download())