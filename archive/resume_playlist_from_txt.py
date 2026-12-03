#!/usr/bin/env python3
"""
Resume Playlist Downloads from TXT File
Reads a playlist .txt file and downloads each URL sequentially
"""

import asyncio
import os
import sys
import re
from pathlib import Path
from fixed_youtube_playlist_downloader import FixedYouTubePlaylistDownloader

def extract_urls_from_txt(txt_file_path):
    """Extract YouTube URLs from playlist .txt file"""
    urls = []
    
    try:
        with open(txt_file_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                
                # Look for URL lines
                if '     URL: ' in line:
                    url = line.split('     URL: ')[-1].strip()
                    if 'youtube.com' in url or 'youtu.be' in url:
                        urls.append(url)
                        
    except Exception as e:
        print(f"❌ Error reading file: {e}")
    
    return urls


async def resume_playlist_from_txt(txt_file_path, download_dir=None):
    """Resume playlist downloads from a .txt file"""
    
    print("🎬 YouTube Playlist Resumer")
    print("="*60)
    print(f"📄 Reading playlist file: {txt_file_path}")
    
    # Extract URLs from txt file
    urls = extract_urls_from_txt(txt_file_path)
    
    if not urls:
        print("❌ No URLs found in txt file!")
        return
    
    print(f"✅ Found {len(urls)} URLs")
    
    # Determine download directory
    if not download_dir:
        # Use same directory as txt file
        download_dir = os.path.dirname(txt_file_path)
    
    print(f"📁 Download directory: {download_dir}")
    
    # Create downloader
    downloader = FixedYouTubePlaylistDownloader(
        download_dir=download_dir,
        playlist_info_dir="playlist_info"
    )
    
    if not downloader.ytdlp_path:
        print("❌ yt-dlp not available!")
        print("   Install with: pip install yt-dlp")
        return
    
    # Create a "playlist" from the URLs
    # Use the first URL to check if it's from a playlist
    first_url = urls[0]
    
    if 'list=' in first_url:
        # It's a real playlist URL
        playlist_url = first_url
    else:
        # It's individual videos - we'll process them one by one
        print("📹 Processing individual videos...")
        
        # Download each video individually
        for i, url in enumerate(urls, 1):
            print(f"\n📥 [{i}/{len(urls)}] Downloading: {url}")
            
            # Create a single-video "playlist"
            result = await downloader.create_or_get_playlist(
                client_id="txt_resumer",
                playlist_url=url,
                available_power=100.0
            )
            
            if result['success']:
                playlist_id = result['playlist_id']
                print(f"✅ Playlist created: {result['title']}")
                
                # Start download
                download_result = await downloader.start_downloads(
                    playlist_id,
                    max_concurrent=1
                )
                
                if download_result['success']:
                    print(f"✅ Download started")
                    
                    # Wait for completion
                    while True:
                        await asyncio.sleep(2)
                        status = downloader.get_playlist_status(playlist_id)
                        
                        if status['success']:
                            if status['status'] in ['completed', 'completed_with_failures', 'paused']:
                                print(f"✅ Download complete: {status['videos_downloaded']}/{status['total_videos']}")
                                break
                            else:
                                print(f"⏳ Status: {status['status']} - {status['videos_downloaded']}/{status['total_videos']}")
                        else:
                            print("⚠️ Could not get status")
                            break
                else:
                    print(f"❌ Failed to start download: {download_result.get('error', 'Unknown error')}")
            else:
                print(f"❌ Failed to create playlist: {result.get('error', 'Unknown error')}")
        
        print(f"\n✅ All {len(urls)} videos processed!")
        return
    
    # If it's a real playlist, use the normal playlist flow
    print(f"📋 Creating/resuming playlist: {playlist_url}")
    
    result = await downloader.create_or_get_playlist(
        client_id="txt_resumer",
        playlist_url=playlist_url,
        available_power=100.0
    )
    
    if not result['success']:
        print(f"❌ Failed to create playlist: {result['error']}")
        return
    
    playlist_id = result['playlist_id']
    print(f"✅ Playlist: {result['title']}")
    print(f"   Total videos: {result['total_videos']}")
    print(f"   Downloaded: {result['videos_downloaded']}")
    
    # Start downloads
    print(f"\n🚀 Starting downloads...")
    download_result = await downloader.start_downloads(
        playlist_id,
        max_concurrent=2
    )
    
    if download_result['success']:
        print(f"✅ Started {download_result['downloads_started']} downloads")
        
        # Monitor progress
        print("\n📊 Monitoring progress...")
        while True:
            await asyncio.sleep(5)
            
            status = downloader.get_playlist_status(playlist_id)
            if status['success']:
                completed = status['videos_downloaded']
                total = status['total_videos']
                percent = (completed / total * 100) if total > 0 else 0
                
                print(f"   Progress: {completed}/{total} ({percent:.1f}%) - Status: {status['status']}")
                
                if status['status'] in ['completed', 'completed_with_failures']:
                    print(f"\n✅ Playlist download complete!")
                    break
            else:
                print("⚠️ Could not get status")
                break
    else:
        print(f"❌ Failed to start downloads: {download_result.get('error', 'Unknown error')}")


async def fix_stuck_downloads():
    """Fix any stuck downloads in existing playlists"""
    print("🔧 Fixing Stuck Downloads")
    print("="*60)
    
    downloader = FixedYouTubePlaylistDownloader()
    
    if not downloader.ytdlp_path:
        print("❌ yt-dlp not available!")
        return
    
    # List all playlists
    playlists_result = downloader.list_playlists()
    
    if not playlists_result['success']:
        print("❌ Could not list playlists")
        return
    
    playlists = playlists_result['playlists']
    
    if not playlists:
        print("📭 No playlists found")
        return
    
    print(f"📋 Found {len(playlists)} playlists\n")
    
    for playlist_info in playlists:
        playlist_id = playlist_info['playlist_id']
        title = playlist_info['title']
        status = playlist_info['status']
        completed = playlist_info['videos_downloaded']
        total = playlist_info['total_videos']
        
        print(f"📋 {title}")
        print(f"   Status: {status}")
        print(f"   Progress: {completed}/{total}")
        
        # Check for stuck downloads
        if status == 'downloading' or completed < total:
            print(f"   🔄 Attempting to resume...")
            
            # Resume downloads
            result = await downloader.start_downloads(playlist_id, max_concurrent=2)
            
            if result['success']:
                print(f"   ✅ Resumed {result['downloads_started']} downloads")
            else:
                print(f"   ❌ Failed to resume: {result.get('error', 'Unknown')}")
        else:
            print(f"   ✅ No action needed")
        
        print()


async def main():
    """Main entry point"""
    print("🎬 YouTube Playlist TXT Resumer")
    print("="*60)
    print()
    
    # Check for command line arguments
    if len(sys.argv) > 1:
        txt_file = sys.argv[1]
        
        if not os.path.exists(txt_file):
            print(f"❌ File not found: {txt_file}")
            return
        
        await resume_playlist_from_txt(txt_file)
    else:
        # Look for txt files in current directory
        txt_files = list(Path('.').glob('**/youtube_playlist_*.txt'))
        
        if not txt_files:
            print("📭 No YouTube playlist .txt files found")
            print()
            print("Usage:")
            print(f"  python {sys.argv[0]} <path_to_playlist.txt>")
            print()
            print("Or place this script in a folder with YouTube playlist .txt files")
            print()
            
            # Try to fix stuck downloads instead
            await fix_stuck_downloads()
            return
        
        print(f"📄 Found {len(txt_files)} playlist txt file(s):\n")
        for i, txt_file in enumerate(txt_files, 1):
            print(f"  {i}. {txt_file}")
        
        print()
        choice = input("Enter number to resume (or 'all' for all, or 'fix' to fix stuck): ").strip().lower()
        
        if choice == 'fix':
            await fix_stuck_downloads()
        elif choice == 'all':
            for txt_file in txt_files:
                print(f"\n{'='*60}")
                await resume_playlist_from_txt(str(txt_file))
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(txt_files):
                await resume_playlist_from_txt(str(txt_files[idx]))
            else:
                print("❌ Invalid choice")
        else:
            print("❌ Invalid choice")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⏹️ Stopped by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
