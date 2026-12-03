#!/usr/bin/env python3
"""
Startup Auto-Resume System
Loads and resumes all incomplete downloads on application startup
"""

import os
import sys
import asyncio
from pathlib import Path

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

try:
    from fixed_youtube_playlist_downloader import FixedYouTubePlaylistDownloader
    PLAYLIST_SYSTEM_AVAILABLE = True
except ImportError:
    PLAYLIST_SYSTEM_AVAILABLE = False
    print("⚠️ YouTube playlist system not available")

try:
    from torrent_state_manager import TorrentStateManager
    STATE_MANAGER_AVAILABLE = True
except ImportError:
    STATE_MANAGER_AVAILABLE = False
    print("⚠️ Torrent state manager not available")


class StartupAutoResume:
    """Auto-resume system for startup"""
    
    def __init__(self, app=None):
        self.app = app
        self.youtube_downloader = None
        self.state_manager = None
        
        # Initialize systems
        if PLAYLIST_SYSTEM_AVAILABLE:
            self.youtube_downloader = FixedYouTubePlaylistDownloader()
        
        if STATE_MANAGER_AVAILABLE:
            self.state_manager = TorrentStateManager()
    
    def log(self, message):
        """Log message"""
        print(message)
        try:
            from __main__ import log_event
            log_event(message)
        except:
            pass
    
    async def auto_resume_all(self):
        """Auto-resume all incomplete downloads"""
        self.log("[AUTO_RESUME] ========================================")
        self.log("[AUTO_RESUME] Starting auto-resume on application startup")
        self.log("[AUTO_RESUME] ========================================")
        
        # Resume YouTube playlists
        await self.resume_youtube_playlists()
        
        # Resume torrents (if state manager is integrated)
        self.resume_torrents()
        
        self.log("[AUTO_RESUME] ========================================")
        self.log("[AUTO_RESUME] Auto-resume complete")
        self.log("[AUTO_RESUME] ========================================")
    
    async def resume_youtube_playlists(self):
        """Resume YouTube playlist downloads"""
        if not self.youtube_downloader:
            self.log("[AUTO_RESUME] YouTube playlist system not available")
            return
        
        self.log("[AUTO_RESUME] Checking for YouTube playlists...")
        
        # Get all playlists
        playlists_result = self.youtube_downloader.list_playlists()
        
        if not playlists_result['success']:
            self.log("[AUTO_RESUME] Failed to list playlists")
            return
        
        playlists = playlists_result['playlists']
        
        if not playlists:
            self.log("[AUTO_RESUME] No YouTube playlists found")
            return
        
        self.log(f"[AUTO_RESUME] Found {len(playlists)} YouTube playlists")
        
        # Check each playlist
        resumable_playlists = []
        for playlist_info in playlists:
            playlist_id = playlist_info['playlist_id']
            title = playlist_info['title']
            status = playlist_info['status']
            completed = playlist_info['videos_downloaded']
            total = playlist_info['total_videos']
            
            self.log(f"[AUTO_RESUME] Playlist: {title}")
            self.log(f"[AUTO_RESUME]   Status: {status}")
            self.log(f"[AUTO_RESUME]   Progress: {completed}/{total}")
            
            # Check if needs resuming
            if status in ['downloading', 'paused'] or completed < total:
                resumable_playlists.append({
                    'id': playlist_id,
                    'title': title,
                    'completed': completed,
                    'total': total
                })
                self.log(f"[AUTO_RESUME]   ✓ Will resume this playlist")
            else:
                self.log(f"[AUTO_RESUME]   ✓ Already complete")
        
        # Resume playlists
        if resumable_playlists:
            self.log(f"[AUTO_RESUME] Resuming {len(resumable_playlists)} playlists...")
            
            for playlist in resumable_playlists:
                self.log(f"[AUTO_RESUME] Starting downloads for: {playlist['title']}")
                
                result = await self.youtube_downloader.start_downloads(
                    playlist['id'],
                    max_concurrent=2
                )
                
                if result['success']:
                    self.log(f"[AUTO_RESUME]   ✓ Started {result['downloads_started']} downloads")
                else:
                    self.log(f"[AUTO_RESUME]   ✗ Failed: {result.get('error', 'Unknown error')}")
        else:
            self.log("[AUTO_RESUME] No playlists need resuming")
    
    def resume_torrents(self):
        """Resume torrent downloads"""
        if not self.state_manager:
            self.log("[AUTO_RESUME] Torrent state manager not available")
            return
        
        self.log("[AUTO_RESUME] Checking for stopped torrents...")
        
        # Get resumable torrents
        resumable = self.state_manager.get_resumable_torrents()
        
        if not resumable:
            self.log("[AUTO_RESUME] No torrents need resuming")
            return
        
        self.log(f"[AUTO_RESUME] Found {len(resumable)} resumable torrents")
        
        # Log each torrent
        for state in resumable:
            self.log(f"[AUTO_RESUME] Torrent: {state.name}")
            self.log(f"[AUTO_RESUME]   Status: {state.status}")
            self.log(f"[AUTO_RESUME]   Progress: {state.progress:.1f}%")
            self.log(f"[AUTO_RESUME]   Type: {'Media' if state.is_media else 'Torrent'}")
            if state.platform:
                self.log(f"[AUTO_RESUME]   Platform: {state.platform}")
            
            # TODO: Actually resume the torrent
            # This requires integration with Main.py's add_torrent/add_media_url methods
            self.log(f"[AUTO_RESUME]   ⚠️  Torrent resume not yet integrated with Main.py")
    
    def get_resume_statistics(self):
        """Get statistics about what needs resuming"""
        stats = {
            'youtube_playlists': 0,
            'youtube_pending_videos': 0,
            'torrents': 0,
            'media_downloads': 0
        }
        
        # YouTube stats
        if self.youtube_downloader:
            playlists_result = self.youtube_downloader.list_playlists()
            if playlists_result['success']:
                for playlist_info in playlists_result['playlists']:
                    if (playlist_info['status'] in ['downloading', 'paused'] or 
                        playlist_info['videos_downloaded'] < playlist_info['total_videos']):
                        stats['youtube_playlists'] += 1
                        pending = playlist_info['total_videos'] - playlist_info['videos_downloaded']
                        stats['youtube_pending_videos'] += pending
        
        # Torrent stats
        if self.state_manager:
            resumable = self.state_manager.get_resumable_torrents()
            for state in resumable:
                if state.is_media:
                    stats['media_downloads'] += 1
                else:
                    stats['torrents'] += 1
        
        return stats


async def run_startup_auto_resume(app=None):
    """Run auto-resume on startup"""
    auto_resume = StartupAutoResume(app)
    await auto_resume.auto_resume_all()
    return auto_resume


def run_auto_resume_sync(app=None):
    """Synchronous wrapper for auto-resume"""
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    return loop.run_until_complete(run_startup_auto_resume(app))


if __name__ == "__main__":
    # Test the auto-resume system
    print("🔄 Testing Auto-Resume System")
    print("="*60)
    
    auto_resume = run_auto_resume_sync()
    
    print("\n📊 Resume Statistics:")
    stats = auto_resume.get_resume_statistics()
    for key, value in stats.items():
        print(f"  {key}: {value}")
