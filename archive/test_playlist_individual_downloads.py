#!/usr/bin/env python3

import asyncio
from fixed_youtube_playlist_downloader import FixedYouTubePlaylistDownloader

async def test_playlist_individual_downloads():
    print('🧪 Testing Playlist Individual Video Downloads')
    print('=' * 60)
    
    downloader = FixedYouTubePlaylistDownloader()
    
    if not downloader.ytdlp_path:
        print('⚠️ yt-dlp not available - install with: pip install yt-dlp')
        return
        
    # Test with an actual playlist URL (this one has multiple short videos)
    playlist_url = 'https://www.youtube.com/playlist?list=PLQVvvaa0QuDfKTOs3Keq_kaG2P55YRn5v'
    
    print(f'📋 Testing playlist: {playlist_url}')
    
    # Create playlist
    result = await downloader.create_or_get_playlist(
        client_id='test_playlist',
        playlist_url=playlist_url,
        available_power=100.0
    )
    
    if result['success']:
        print(f'✅ Playlist ready: {result["title"]}')
        print(f'   📹 Total videos: {result["total_videos"]}')
        print(f'   💬 Message: {result["message"]}')
        
        playlist_id = result['playlist_id']
        
        # Get detailed status to see individual videos
        status = downloader.get_playlist_status(playlist_id)
        if status['success']:
            playlist = downloader.active_playlists[playlist_id]
            print(f'\n📹 Individual videos in playlist:')
            for i, video in enumerate(playlist.videos[:5]):  # Show first 5 videos
                print(f'   {i+1}. {video.title}')
                print(f'      📺 ID: {video.video_id}')
                print(f'      🔗 URL: {video.url}')
                print(f'      📊 Status: {video.download_status}')
        
        # Start downloads
        print(f'\n🚀 Starting downloads (limited to 1 concurrent)...')
        download_result = await downloader.start_downloads(playlist_id, max_concurrent=1)
        
        if download_result['success']:
            print(f'✅ Downloads started: {download_result["downloads_started"]} videos')
            
            # Monitor progress for a bit
            print(f'\n📊 Monitoring progress...')
            for i in range(10):  # Check 10 times
                await asyncio.sleep(3)  # Wait 3 seconds between checks
                
                current_status = downloader.get_playlist_status(playlist_id)
                if current_status['success']:
                    counts = current_status.get('status_counts', {})
                    completed = counts.get('completed', 0)
                    downloading = counts.get('downloading', 0)
                    pending = counts.get('pending', 0)
                    failed = counts.get('failed', 0)
                    
                    print(f'   📈 Progress: ✅{completed} 🔄{downloading} ⏸️{pending} ❌{failed}')
                    
                    # Show specific video being downloaded
                    playlist = downloader.active_playlists[playlist_id]
                    for video in playlist.videos:
                        if video.download_status == 'downloading':
                            print(f'      🔄 Currently downloading: {video.title}')
                            break
                    
                    if downloading == 0 and pending == 0:
                        print(f'   🎉 All downloads completed or failed!')
                        break
                        
            # Final status
            final_status = downloader.get_playlist_status(playlist_id)
            if final_status['success']:
                print(f'\n📋 Final Status:')
                print(f'   📊 Overall status: {final_status["status"]}')
                print(f'   ✅ Completed: {final_status["videos_downloaded"]}/{final_status["total_videos"]}')
                print(f'   📁 Download directory: {final_status["download_dir"]}')
                
                # Show completed downloads
                playlist = downloader.active_playlists[playlist_id]
                completed_videos = [v for v in playlist.videos if v.download_status == 'completed']
                if completed_videos:
                    print(f'\n✅ Completed downloads:')
                    for video in completed_videos:
                        print(f'   • {video.title}')
                        print(f'     📁 Path: {video.download_path}')
                        print(f'     📏 Size: {video.file_size_mb:.1f} MB')
        else:
            print(f'❌ Failed to start downloads: {download_result["error"]}')
    else:
        print(f'❌ Failed to create playlist: {result["error"]}')
    
    print(f'\n🎉 Test complete!')

if __name__ == '__main__':
    asyncio.run(test_playlist_individual_downloads())