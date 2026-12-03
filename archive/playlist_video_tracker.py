#!/usr/bin/env python3
"""
Playlist Video Tracker with Individual Egg Distribution
Tracks each video in a playlist separately and distributes rewards to egg providers per video
"""

import time
import json
import hashlib
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class VideoDownloadTracker:
    """Tracks individual video download within a playlist"""
    video_id: str
    video_title: str
    video_url: str
    video_size_mb: float
    playlist_name: str
    download_order: int
    download_started: float
    download_completed: Optional[float]
    final_egg_hash: Optional[str]
    egg_provider_client_id: Optional[str]
    egg_provider_key_id: Optional[str]
    rewards_distributed: bool
    dinos_awarded: int
    crocs_awarded: int
    gat_bonus: float
    download_type: str  # 'torrent' or 'url'
    is_torrent: bool


@dataclass
class PlaylistTrackingSession:
    """Manages tracking for an entire playlist"""
    session_id: str
    playlist_name: str
    client_id: str
    total_videos: int
    videos_completed: int
    video_trackers: List[VideoDownloadTracker]
    session_started: float
    session_completed: Optional[float]
    total_dinos_distributed: int
    total_crocs_distributed: int
    total_gat_distributed: float
    unique_egg_providers: set


class PlaylistVideoTracker:
    """Main class for tracking individual video downloads in playlists"""
    
    def __init__(self, enhanced_egging_system=None):
        self.enhanced_egging = enhanced_egging_system
        self.active_sessions: Dict[str, PlaylistTrackingSession] = {}
        self.completed_sessions: Dict[str, PlaylistTrackingSession] = {}
        
        # Storage
        self.storage_path = Path("playlist_tracking_data")
        self.storage_path.mkdir(exist_ok=True)
        
        logger.info("📼 Playlist Video Tracker initialized")
    
    def start_playlist_tracking(self, client_id: str, playlist_name: str, 
                              video_list: List[Dict[str, Any]]) -> str:
        """Start tracking a new playlist download session"""
        session_id = f"playlist_{int(time.time())}_{hashlib.md5(playlist_name.encode()).hexdigest()[:8]}"
        
        # Create video trackers for each video in the playlist
        video_trackers = []
        for i, video_info in enumerate(video_list):
            # Determine if this video is from a torrent source
            is_torrent = self._is_torrent_video(video_info)
            
            tracker = VideoDownloadTracker(
                video_id=video_info.get('id', f"video_{i}"),
                video_title=video_info.get('title', f"Video {i+1}"),
                video_url=video_info.get('url', ''),
                video_size_mb=video_info.get('filesize_mb', 0.0),
                playlist_name=playlist_name,
                download_order=i + 1,
                download_started=0.0,  # Set when download actually starts
                download_completed=None,
                final_egg_hash=None,
                egg_provider_client_id=None,
                egg_provider_key_id=None,
                rewards_distributed=False,
                dinos_awarded=0,
                crocs_awarded=0,
                gat_bonus=0.0,
                download_type='torrent' if is_torrent else 'url',
                is_torrent=is_torrent
            )
            video_trackers.append(tracker)
        
        # Create tracking session
        session = PlaylistTrackingSession(
            session_id=session_id,
            playlist_name=playlist_name,
            client_id=client_id,
            total_videos=len(video_list),
            videos_completed=0,
            video_trackers=video_trackers,
            session_started=time.time(),
            session_completed=None,
            total_dinos_distributed=0,
            total_crocs_distributed=0,
            total_gat_distributed=0.0,
            unique_egg_providers=set()
        )
        
        self.active_sessions[session_id] = session
        self._save_session(session)
        
        logger.info(f"📼 Started playlist tracking: {playlist_name}")
        logger.info(f"   Session ID: {session_id}")
        logger.info(f"   Total videos: {len(video_list)}")
        logger.info(f"   Torrent videos: {sum(1 for v in video_trackers if v.is_torrent)}")
        logger.info(f"   URL videos: {sum(1 for v in video_trackers if not v.is_torrent)}")
        
        return session_id
    
    def start_video_download(self, session_id: str, video_index: int) -> Optional[VideoDownloadTracker]:
        """Mark a specific video as starting download"""
        if session_id not in self.active_sessions:
            logger.error(f"Session {session_id} not found")
            return None
        
        session = self.active_sessions[session_id]
        
        if video_index >= len(session.video_trackers):
            logger.error(f"Video index {video_index} out of range")
            return None
        
        video_tracker = session.video_trackers[video_index]
        video_tracker.download_started = time.time()
        
        logger.info(f"▶️ Started video download: {video_tracker.video_title}")
        logger.info(f"   Type: {'🦕 TORRENT' if video_tracker.is_torrent else '🐊 URL'}")
        logger.info(f"   Size: {video_tracker.video_size_mb:.1f} MB")
        
        self._save_session(session)
        return video_tracker
    
    def complete_video_download(self, session_id: str, video_index: int, 
                              final_egg_hash: str, egg_provider_client_id: str) -> bool:
        """Complete a video download and distribute rewards"""
        if session_id not in self.active_sessions:
            logger.error(f"Session {session_id} not found")
            return False
        
        session = self.active_sessions[session_id]
        
        if video_index >= len(session.video_trackers):
            logger.error(f"Video index {video_index} out of range")
            return False
        
        video_tracker = session.video_trackers[video_index]
        
        # Update completion info
        video_tracker.download_completed = time.time()
        video_tracker.final_egg_hash = final_egg_hash
        video_tracker.egg_provider_client_id = egg_provider_client_id
        
        # Get egg provider's key ID if available
        if self.enhanced_egging and egg_provider_client_id in self.enhanced_egging.client_key_mappings:
            video_tracker.egg_provider_key_id = self.enhanced_egging.client_key_mappings[egg_provider_client_id].client_key_id
        
        # Calculate and distribute rewards
        self._calculate_video_rewards(video_tracker)
        self._distribute_video_rewards(session, video_tracker)
        
        # Update session stats
        session.videos_completed += 1
        session.unique_egg_providers.add(egg_provider_client_id)
        
        # Check if playlist is complete
        if session.videos_completed >= session.total_videos:
            self._complete_playlist_session(session)
        
        self._save_session(session)
        return True
    
    def _is_torrent_video(self, video_info: Dict[str, Any]) -> bool:
        """Determine if a video comes from a torrent source"""
        url = video_info.get('url', '').lower()
        
        # Check for torrent indicators
        torrent_indicators = [
            'magnet:', '.torrent', 'btih:', 'tracker',
            'torrent', 'peer', 'seed'
        ]
        
        return any(indicator in url for indicator in torrent_indicators)
    
    def _calculate_video_rewards(self, video_tracker: VideoDownloadTracker):
        """Calculate rewards for individual video completion"""
        size_mb = video_tracker.video_size_mb
        
        if video_tracker.is_torrent:
            # DINO rewards for torrent videos
            video_tracker.dinos_awarded = max(1, int(size_mb / 100.0))  # 1 DINO per 100MB
            video_tracker.crocs_awarded = 0
            reward_type = "DINO"
        else:
            # CROC rewards for URL videos  
            video_tracker.crocs_awarded = max(1, int(size_mb / 75.0))   # 1 CROC per 75MB
            video_tracker.dinos_awarded = 0
            reward_type = "CROC"
        
        # Bonus GAT for larger videos
        if size_mb > 500.0:  # Videos larger than 500MB get GAT bonus
            video_tracker.gat_bonus = size_mb / 100.0  # 1 GAT per 100MB for large videos
        
        logger.info(f"💰 Calculated rewards for {video_tracker.video_title}:")
        logger.info(f"   🦕 DINOs: {video_tracker.dinos_awarded}")
        logger.info(f"   🐊 CROCs: {video_tracker.crocs_awarded}")
        logger.info(f"   🟢 GAT Bonus: {video_tracker.gat_bonus:.2f}")
        logger.info(f"   Provider: {video_tracker.egg_provider_client_id[:12]}...")
    
    def _distribute_video_rewards(self, session: PlaylistTrackingSession, 
                                video_tracker: VideoDownloadTracker):
        """Distribute rewards to the egg provider for this video"""
        if not video_tracker.egg_provider_client_id:
            logger.error("No egg provider specified for reward distribution")
            return
        
        try:
            # Use enhanced egging system if available
            if self.enhanced_egging:
                # Award tokens to the egg provider
                if video_tracker.dinos_awarded > 0:
                    # Award DINOs for torrent video
                    reward_result = self.enhanced_egging.award_tokens_to_siphon_egg_provider(
                        video_tracker.final_egg_hash,
                        video_tracker.egg_provider_client_id,
                        'torrent',
                        video_tracker.video_size_mb,
                        None  # No distribution object needed for individual video rewards
                    )
                    
                    if reward_result:
                        logger.info(f"🦕 Awarded {reward_result['reward_amount']} DINOs to {video_tracker.egg_provider_client_id[:12]}...")
                
                elif video_tracker.crocs_awarded > 0:
                    # Award CROCs for URL video
                    reward_result = self.enhanced_egging.award_tokens_to_siphon_egg_provider(
                        video_tracker.final_egg_hash,
                        video_tracker.egg_provider_client_id,
                        'url',
                        video_tracker.video_size_mb,
                        None
                    )
                    
                    if reward_result:
                        logger.info(f"🐊 Awarded {reward_result['reward_amount']} CROCs to {video_tracker.egg_provider_client_id[:12]}...")
            
            # Update session totals
            session.total_dinos_distributed += video_tracker.dinos_awarded
            session.total_crocs_distributed += video_tracker.crocs_awarded
            session.total_gat_distributed += video_tracker.gat_bonus
            
            video_tracker.rewards_distributed = True
            
            # Log comprehensive reward distribution
            logger.info("")
            logger.info("=" * 80)
            logger.info("📼 VIDEO REWARD DISTRIBUTION")
            logger.info(f"   Video: {video_tracker.video_title}")
            logger.info(f"   Playlist: {session.playlist_name}")
            logger.info(f"   Video {video_tracker.download_order}/{session.total_videos}")
            logger.info(f"   Type: {'🦕 TORRENT' if video_tracker.is_torrent else '🐊 URL'}")
            logger.info(f"   Size: {video_tracker.video_size_mb:.1f} MB")
            logger.info(f"   Egg Provider: {video_tracker.egg_provider_client_id}")
            logger.info(f"   Egg Hash: {video_tracker.final_egg_hash[:16]}...")
            
            if video_tracker.dinos_awarded > 0:
                logger.info(f"   🦕 DINOs Awarded: {video_tracker.dinos_awarded}")
            if video_tracker.crocs_awarded > 0:
                logger.info(f"   🐊 CROCs Awarded: {video_tracker.crocs_awarded}")
            if video_tracker.gat_bonus > 0:
                logger.info(f"   🟢 GAT Bonus: {video_tracker.gat_bonus:.2f}")
            
            logger.info("=" * 80)
            logger.info("")
            
        except Exception as e:
            logger.error(f"Failed to distribute video rewards: {e}")
    
    def _complete_playlist_session(self, session: PlaylistTrackingSession):
        """Complete the entire playlist session"""
        session.session_completed = time.time()
        session_duration = session.session_completed - session.session_started
        
        # Move to completed sessions
        self.completed_sessions[session.session_id] = session
        if session.session_id in self.active_sessions:
            del self.active_sessions[session.session_id]
        
        # Log playlist completion summary
        logger.info("")
        logger.info("🎊" * 20 + " PLAYLIST COMPLETED! " + "🎊" * 20)
        logger.info(f"📼 Playlist: {session.playlist_name}")
        logger.info(f"🆔 Session ID: {session.session_id}")
        logger.info(f"📹 Videos Downloaded: {session.videos_completed}/{session.total_videos}")
        logger.info(f"⏱️  Total Duration: {session_duration/60:.1f} minutes")
        logger.info(f"👥 Unique Egg Providers: {len(session.unique_egg_providers)}")
        logger.info(f"🦕 Total DINOs Distributed: {session.total_dinos_distributed}")
        logger.info(f"🐊 Total CROCs Distributed: {session.total_crocs_distributed}")
        logger.info(f"🟢 Total GAT Bonuses: {session.total_gat_distributed:.2f}")
        logger.info("🎊" * 60)
        logger.info("")
    
    def get_session_status(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get status of a tracking session"""
        session = self.active_sessions.get(session_id) or self.completed_sessions.get(session_id)
        
        if not session:
            return None
        
        return {
            'session_id': session.session_id,
            'playlist_name': session.playlist_name,
            'client_id': session.client_id,
            'total_videos': session.total_videos,
            'videos_completed': session.videos_completed,
            'progress_percentage': (session.videos_completed / session.total_videos) * 100,
            'is_complete': session.session_completed is not None,
            'session_started': session.session_started,
            'session_completed': session.session_completed,
            'total_dinos_distributed': session.total_dinos_distributed,
            'total_crocs_distributed': session.total_crocs_distributed,
            'total_gat_distributed': session.total_gat_distributed,
            'unique_egg_providers': len(session.unique_egg_providers),
            'current_video': None if session.videos_completed >= session.total_videos else session.video_trackers[session.videos_completed],
            'video_breakdown': [
                {
                    'order': v.download_order,
                    'title': v.video_title,
                    'type': 'TORRENT' if v.is_torrent else 'URL',
                    'size_mb': v.video_size_mb,
                    'completed': v.download_completed is not None,
                    'egg_provider': v.egg_provider_client_id[:12] + '...' if v.egg_provider_client_id else None,
                    'rewards': {
                        'dinos': v.dinos_awarded,
                        'crocs': v.crocs_awarded,
                        'gat_bonus': v.gat_bonus
                    }
                }
                for v in session.video_trackers
            ]
        }
    
    def _save_session(self, session: PlaylistTrackingSession):
        """Save session data to disk"""
        try:
            session_file = self.storage_path / f"{session.session_id}.json"
            
            # Convert session to JSON-serializable format
            session_data = {
                'session_id': session.session_id,
                'playlist_name': session.playlist_name,
                'client_id': session.client_id,
                'total_videos': session.total_videos,
                'videos_completed': session.videos_completed,
                'session_started': session.session_started,
                'session_completed': session.session_completed,
                'total_dinos_distributed': session.total_dinos_distributed,
                'total_crocs_distributed': session.total_crocs_distributed,
                'total_gat_distributed': session.total_gat_distributed,
                'unique_egg_providers': list(session.unique_egg_providers),
                'video_trackers': []
            }
            
            # Add video trackers
            for tracker in session.video_trackers:
                session_data['video_trackers'].append({
                    'video_id': tracker.video_id,
                    'video_title': tracker.video_title,
                    'video_url': tracker.video_url,
                    'video_size_mb': tracker.video_size_mb,
                    'playlist_name': tracker.playlist_name,
                    'download_order': tracker.download_order,
                    'download_started': tracker.download_started,
                    'download_completed': tracker.download_completed,
                    'final_egg_hash': tracker.final_egg_hash,
                    'egg_provider_client_id': tracker.egg_provider_client_id,
                    'egg_provider_key_id': tracker.egg_provider_key_id,
                    'rewards_distributed': tracker.rewards_distributed,
                    'dinos_awarded': tracker.dinos_awarded,
                    'crocs_awarded': tracker.crocs_awarded,
                    'gat_bonus': tracker.gat_bonus,
                    'download_type': tracker.download_type,
                    'is_torrent': tracker.is_torrent
                })
            
            with open(session_file, 'w') as f:
                json.dump(session_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save session data: {e}")


if __name__ == "__main__":
    # Demo playlist tracking
    print("📼 Playlist Video Tracker Demo")
    print("=" * 50)
    
    tracker = PlaylistVideoTracker()
    
    # Create demo playlist
    demo_videos = [
        {'id': 'vid1', 'title': 'Linux ISO Download', 'url': 'magnet:?xt=urn:btih:abc123', 'filesize_mb': 4500.0},
        {'id': 'vid2', 'title': 'Tutorial Video', 'url': 'https://youtube.com/watch?v=xyz789', 'filesize_mb': 250.0},
        {'id': 'vid3', 'title': 'Music Track', 'url': 'https://soundcloud.com/track/song123', 'filesize_mb': 15.0},
        {'id': 'vid4', 'title': 'Movie Torrent', 'url': 'magnet:?xt=urn:btih:def456', 'filesize_mb': 1800.0}
    ]
    
    # Start tracking
    session_id = tracker.start_playlist_tracking("demo_client", "Demo Playlist", demo_videos)
    
    # Simulate video downloads
    for i, video in enumerate(demo_videos):
        # Start video download
        video_tracker = tracker.start_video_download(session_id, i)
        
        # Simulate download completion with different egg providers
        egg_provider = f"provider_client_{i+1}"
        egg_hash = f"completion_hash_{i+1}_{int(time.time())}"
        
        tracker.complete_video_download(session_id, i, egg_hash, egg_provider)
        
        time.sleep(1)  # Brief delay between videos
    
    # Show final status
    status = tracker.get_session_status(session_id)
    if status:
        print(f"\n📊 Final Status:")
        print(f"Playlist: {status['playlist_name']}")
        print(f"Videos: {status['videos_completed']}/{status['total_videos']}")
        print(f"DINOs distributed: {status['total_dinos_distributed']}")
        print(f"CROCs distributed: {status['total_crocs_distributed']}")
        print(f"GAT bonuses: {status['total_gat_distributed']:.2f}")
        print(f"Unique providers: {status['unique_egg_providers']}")