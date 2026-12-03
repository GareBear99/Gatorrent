#!/usr/bin/env python3

import asyncio
from fixed_youtube_playlist_downloader import FixedYouTubePlaylistDownloader

async def test_playlist_fixes():
    print('🧪 Testing YouTube Playlist Download Fixes')
    print('=' * 60)
    
    downloader = FixedYouTubePlaylistDownloader()
    
    if not downloader.ytdlp_path:
        print('⚠️ yt-dlp not available - install with: pip install yt-dlp')
        return
        
    # Test 1: Single video (should be detected properly)
    print('\n📹 Test 1: Single video detection')
    single_video = 'https://www.youtube.com/watch?v=jNQXAC9IVRw'
    
    result1 = await downloader.create_or_get_playlist(
        client_id='test_single',
        playlist_url=single_video, 
        available_power=50.0
    )
    
    if result1['success']:
        print(f'✅ Single video: {result1["title"]}')
        print(f'   Videos: {result1["total_videos"]} (should be 1)')
        print(f'   Message: {result1["message"]}')
        
        # Start download
        print('\n🚀 Starting download for single video...')
        download1 = await downloader.start_downloads(result1['playlist_id'])
        
        if download1['success']:
            print(f'✅ Download initiated: {download1["downloads_started"]} videos')
            
            # Wait a moment then check status
            await asyncio.sleep(2)
            status1 = downloader.get_playlist_status(result1['playlist_id'])
            print(f'📊 Status: {status1["status"]}')
            print(f'   Progress: {status1.get("videos_downloaded", 0)}/{status1.get("total_videos", 0)}')
        else:
            print(f'❌ Download failed: {download1["error"]}')
    else:
        print(f'❌ Single video test failed: {result1["error"]}')
    
    # Test 2: Check queue management
    print('\n📋 Test 2: Queue and status management')
    playlists = downloader.list_playlists()
    print(f'Total playlists: {playlists["total_playlists"]}')
    
    for playlist in playlists['playlists']:
        print(f'  📹 {playlist["title"]}')
        print(f'      Status: {playlist["status"]}')
        print(f'      Progress: {playlist["videos_downloaded"]}/{playlist["total_videos"]}')
        print(f'      Last updated: {playlist["last_updated"]}')
        
        # Get detailed status
        detailed = downloader.get_playlist_status(playlist['playlist_id'])
        if detailed['success']:
            print(f'      Status counts: {detailed.get("status_counts", {})}')
    
    print('\n🎉 Test complete!')

if __name__ == '__main__':
    asyncio.run(test_playlist_fixes())