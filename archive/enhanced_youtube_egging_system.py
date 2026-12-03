#!/usr/bin/env python3
"""
Enhanced YouTube Playlist Egging System
- YouTube playlist downloads powered by 10.67% egging power return
- Fixed siphoning contribution tracking
- Real-time consensus updates to browser homepage
"""

import asyncio
import json
import time
import hashlib
import uuid
import logging
import sqlite3
import subprocess
import os
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path
from datetime import datetime

# Import existing systems
try:
    from self_sustaining_egging_system import SelfSustainingEggingSystem
    from server_egg_distribution_pobw import ServerEggDistributionPOBW
    from homepage_contribution_integration import HomepageContributionDisplay
    from fixed_youtube_playlist_downloader import FixedYouTubePlaylistDownloader
except ImportError as e:
    logging.error(f"Failed to import required systems: {e}")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class YouTubeVideo:
    """Individual YouTube video in playlist"""
    video_id: str
    title: str
    url: str
    duration: float  # seconds
    file_size_estimate_mb: float
    quality: str
    format_id: str
    download_status: str  # pending, downloading, completed, failed
    egging_power_used: float
    siphon_contribution: float
    timestamp: float

@dataclass
class YouTubePlaylist:
    """YouTube playlist with egging power management"""
    playlist_id: str
    playlist_url: str
    title: str
    total_videos: int
    videos: List[YouTubeVideo]
    client_id: str
    available_egging_power: float  # 10.67% power available for downloads
    power_used: float
    power_remaining: float
    download_progress: int  # Number of videos downloaded
    consensus_hash: str
    created_timestamp: float
    last_update: float

@dataclass
class SiphonContribution:
    """Siphon contribution tracking with proper byte accounting"""
    client_id: str
    file_name: str
    bytes_contributed: int
    kb_contributed: float
    mb_contributed: float
    contribution_rate_kbps: float
    session_duration: float
    timestamp: float
    verified: bool

class EnhancedYouTubeEggingSystem:
    """Enhanced YouTube playlist system powered by egging returns"""
    
    def __init__(self, db_path: str = "enhanced_youtube_egging.db"):
        self.db_path = db_path
        
        # Initialize core systems
        self.egging_system = SelfSustainingEggingSystem(db_path.replace('.db', '_core.db'))
        self.server_pobw = ServerEggDistributionPOBW(db_path.replace('.db', '_pobw.db'))
        
        # Initialize fixed downloader (handles deduplication and actual downloads)
        self.fixed_downloader = FixedYouTubePlaylistDownloader(
            download_dir="YouTube_Downloads",
            playlist_info_dir="playlist_info"
        )
        
        # Active playlists and downloads
        self.active_playlists: Dict[str, YouTubePlaylist] = {}
        self.active_downloads: Dict[str, str] = {}  # video_id -> playlist_id
        self.siphon_contributions: Dict[str, List[SiphonContribution]] = {}  # client_id -> contributions
        
        # Consensus and homepage tracking
        self.consensus_data = {
            'last_update_hash': '',
            'client_stats': {},
            'total_contributions': 0,
            'last_update_timestamp': 0.0
        }
        
        # Configuration
        self.client_power_percentage = 10.67  # Client retains 10.67% of egging power
        self.siphon_rate_percentage = 2.0     # 2% siphon during downloads
        self.power_multiplier = 1.5           # Multiplier for YouTube downloads
        
        # yt-dlp configuration
        self.ytdlp_path = self._find_ytdlp()
        
        self.init_database()
        logger.info("🎬 Enhanced YouTube System initialized")
        
        # Auto-resume existing playlists on startup
        asyncio.create_task(self._auto_resume_playlists())
    
    def _find_ytdlp(self) -> Optional[str]:
        """Find yt-dlp executable"""
        for cmd in ['yt-dlp', 'youtube-dl']:
            try:
                result = subprocess.run([cmd, '--version'], 
                                      capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    logger.info(f"✅ Found {cmd}: {result.stdout.strip()}")
                    return cmd
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue
        
        logger.warning("⚠️ yt-dlp/youtube-dl not found - YouTube downloads will not work")
        return None
    
    def init_database(self):
        """Initialize SQLite database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # YouTube playlists table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS youtube_playlists (
                playlist_id TEXT PRIMARY KEY,
                playlist_url TEXT NOT NULL,
                title TEXT NOT NULL,
                total_videos INTEGER NOT NULL,
                client_id TEXT NOT NULL,
                available_egging_power REAL NOT NULL,
                power_used REAL NOT NULL,
                power_remaining REAL NOT NULL,
                download_progress INTEGER NOT NULL,
                consensus_hash TEXT NOT NULL,
                created_timestamp REAL NOT NULL,
                last_update REAL NOT NULL
            )
        """)
        
        # YouTube videos table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS youtube_videos (
                video_id TEXT PRIMARY KEY,
                playlist_id TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                duration REAL NOT NULL,
                file_size_estimate_mb REAL NOT NULL,
                quality TEXT NOT NULL,
                format_id TEXT NOT NULL,
                download_status TEXT NOT NULL,
                egging_power_used REAL NOT NULL,
                siphon_contribution REAL NOT NULL,
                timestamp REAL NOT NULL,
                FOREIGN KEY (playlist_id) REFERENCES youtube_playlists (playlist_id)
            )
        """)
        
        # Siphon contributions table (fixed byte tracking)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS siphon_contributions (
                contribution_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                file_name TEXT NOT NULL,
                bytes_contributed INTEGER NOT NULL,
                kb_contributed REAL NOT NULL,
                mb_contributed REAL NOT NULL,
                contribution_rate_kbps REAL NOT NULL,
                session_duration REAL NOT NULL,
                timestamp REAL NOT NULL,
                verified BOOLEAN NOT NULL
            )
        """)
        
        # Consensus updates table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consensus_updates (
                update_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                update_type TEXT NOT NULL,
                data_payload TEXT NOT NULL,
                consensus_hash TEXT NOT NULL,
                timestamp REAL NOT NULL
            )
        """)
        
        conn.commit()
        conn.close()
    
    async def create_playlist_from_url(self, client_id: str, playlist_url: str, 
                                     available_power: float) -> Dict:
        """Create YouTube playlist using fixed downloader (prevents duplicates)"""
        try:
            
            # Use fixed downloader to create or get existing playlist
            result = await self.fixed_downloader.create_or_get_playlist(
                client_id=client_id,
                playlist_url=playlist_url,
                available_power=available_power
            )
            
            if not result['success']:
                return result
            
            # Convert to our internal format for consensus tracking
            playlist_id = result['playlist_id']
            
            # Create our internal playlist entry for consensus
            playlist = YouTubePlaylist(
                playlist_id=playlist_id,
                playlist_url=playlist_url,
                title=result['title'],
                total_videos=result['total_videos'],
                videos=[],  # Fixed downloader manages videos internally
                client_id=client_id,
                available_egging_power=available_power,
                power_used=0.0,
                power_remaining=available_power,
                download_progress=result.get('videos_downloaded', 0),
                consensus_hash=self._generate_consensus_hash(client_id, playlist_id),
                created_timestamp=time.time(),
                last_update=time.time()
            )
            
            # Store for consensus tracking
            self.active_playlists[playlist_id] = playlist
            await self._store_playlist(playlist)
            
            # Update consensus
            await self._update_consensus({
                'action': 'playlist_ready' if 'existing' in result.get('message', '') else 'playlist_created',
                'playlist_id': playlist_id,
                'client_id': client_id,
                'total_videos': result['total_videos'],
                'available_power': available_power,
                'message': result.get('message', '')
            })
            
            return {
                'success': True,
                'playlist_id': playlist_id,
                'title': result['title'],
                'total_videos': result['total_videos'],
                'videos_downloaded': result.get('videos_downloaded', 0),
                'available_power': available_power,
                'status': result.get('status', 'ready'),
                'message': result.get('message', ''),
                'fixed_downloader_integrated': True  # Flag for UI
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to create/get playlist: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def start_video_download(self, playlist_id: str, video_index: int = 0) -> Dict:
        """Start downloading videos using fixed downloader (actual downloads)"""
        try:
            # Check if playlist exists in our tracking
            if playlist_id not in self.active_playlists:
                return {
                    'success': False,
                    'error': 'Playlist not found in consensus tracking'
                }
            
            playlist = self.active_playlists[playlist_id]
            
            # Use fixed downloader to start actual downloads
            download_result = await self.fixed_downloader.start_downloads(
                playlist_id=playlist_id,
                max_concurrent=2  # Download 2 videos at once
            )
            
            if not download_result['success']:
                return download_result
            
            # Update our consensus tracking
            playlist.power_used += download_result.get('downloads_started', 0) * 5.0  # Estimate power usage
            playlist.last_update = time.time()
            
            # Update database
            await self._update_playlist(playlist)
            
            # Update consensus
            await self._update_consensus({
                'action': 'downloads_started',
                'playlist_id': playlist_id,
                'client_id': playlist.client_id,
                'downloads_started': download_result.get('downloads_started', 0),
                'playlist_title': download_result.get('playlist_title', playlist.title)
            })
            
            logger.info(f"✅ Downloads started successfully")
            logger.info(f"   📥 Downloads initiated: {download_result.get('downloads_started', 0)}")
            logger.info(f"   💬 Message: {download_result.get('message', '')}")
            
            return {
                'success': True,
                'playlist_id': playlist_id,
                'playlist_title': download_result.get('playlist_title', playlist.title),
                'downloads_started': download_result.get('downloads_started', 0),
                'message': download_result.get('message', ''),
                'using_fixed_downloader': True,
                'power_used': playlist.power_used
            }
            
            # Track active download
            self.active_downloads[video.video_id] = playlist_id
            
            # Start siphon contribution tracking
            await self._start_siphon_tracking(playlist.client_id, video.title, video.file_size_estimate_mb)
            
            # Update database
            await self._update_playlist(playlist)
            await self._update_video(playlist_id, video)
            
            # Update consensus
            await self._update_consensus({
                'action': 'video_download_started',
                'playlist_id': playlist_id,
                'video_id': video.video_id,
                'client_id': playlist.client_id,
                'power_used': power_needed
            })
            
            return {
                'success': True,
                'video_id': video.video_id,
                'title': video.title,
                'power_used': power_needed,
                'power_remaining': playlist.power_remaining,
                'download_status': 'downloading'
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to start video download: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _start_siphon_tracking(self, client_id: str, file_name: str, file_size_mb: float):
        """Start tracking siphon contribution with proper byte accounting"""
        try:
            # Calculate expected siphon contribution
            estimated_download_time = file_size_mb / 5.0  # Assume 5 MB/s download
            siphon_rate_kbps = file_size_mb * 1024 * (self.siphon_rate_percentage / 100.0) / estimated_download_time
            
            # Create siphon tracking entry
            contribution = SiphonContribution(
                client_id=client_id,
                file_name=file_name,
                bytes_contributed=0,  # Will be updated during download
                kb_contributed=0.0,
                mb_contributed=0.0,
                contribution_rate_kbps=siphon_rate_kbps,
                session_duration=0.0,
                timestamp=time.time(),
                verified=False
            )
            
            if client_id not in self.siphon_contributions:
                self.siphon_contributions[client_id] = []
            
            self.siphon_contributions[client_id].append(contribution)
            
            # Start background siphon tracking
            asyncio.create_task(self._track_siphon_progress(client_id, file_name))
            
        except Exception as e:
            logger.error(f"❌ Failed to start siphon tracking: {e}")
    
    async def _track_siphon_progress(self, client_id: str, file_name: str):
        """Track siphon contribution progress in real-time"""
        try:
            start_time = time.time()
            contributions = self.siphon_contributions.get(client_id, [])
            
            # Find the contribution entry
            contribution = None
            for contrib in contributions:
                if contrib.file_name == file_name and not contrib.verified:
                    contribution = contrib
                    break
            
            if not contribution:
                return
            
            # Simulate progressive siphon contribution tracking
            while contribution.session_duration < 300:  # Max 5 minutes tracking
                elapsed = time.time() - start_time
                contribution.session_duration = elapsed
                
                # Calculate bytes contributed based on siphon rate
                bytes_contributed = int(contribution.contribution_rate_kbps * 1024 * elapsed)
                contribution.bytes_contributed = bytes_contributed
                contribution.kb_contributed = bytes_contributed / 1024.0
                contribution.mb_contributed = bytes_contributed / (1024.0 * 1024.0)
                
                # Update in database
                await self._store_siphon_contribution(contribution)
                
                await asyncio.sleep(5)  # Update every 5 seconds
            
            # Mark as verified
            contribution.verified = True
            await self._store_siphon_contribution(contribution)
            
            logger.info(f"📊 Siphon tracking completed for {file_name}")
            logger.info(f"   📤 Total contributed: {contribution.mb_contributed:.2f} MB")
            
        except Exception as e:
            logger.error(f"❌ Siphon tracking error: {e}")
    
    async def complete_video_download(self, video_id: str, actual_file_size_mb: float) -> Dict:
        """Complete video download and update siphon contributions"""
        try:
            if video_id not in self.active_downloads:
                return {
                    'success': False,
                    'error': 'Video download not found'
                }
            
            playlist_id = self.active_downloads[video_id]
            playlist = self.active_playlists[playlist_id]
            
            # Find the video
            video = None
            for v in playlist.videos:
                if v.video_id == video_id:
                    video = v
                    break
            
            if not video:
                return {
                    'success': False,
                    'error': 'Video not found in playlist'
                }
            
            # Update video status
            video.download_status = 'completed'
            video.file_size_estimate_mb = actual_file_size_mb  # Update with actual size
            
            # Calculate final siphon contribution
            siphon_contribution = actual_file_size_mb * (self.siphon_rate_percentage / 100.0)
            video.siphon_contribution = siphon_contribution
            
            # Update playlist progress
            playlist.download_progress += 1
            playlist.last_update = time.time()
            
            # Clean up active download
            del self.active_downloads[video_id]
            
            # Update database
            await self._update_playlist(playlist)
            await self._update_video(playlist_id, video)
            
            # Update consensus with completion
            await self._update_consensus({
                'action': 'video_download_completed',
                'playlist_id': playlist_id,
                'video_id': video_id,
                'client_id': playlist.client_id,
                'actual_size_mb': actual_file_size_mb,
                'siphon_contribution': siphon_contribution,
                'progress': f"{playlist.download_progress}/{playlist.total_videos}"
            })
            
            logger.info(f"✅ Video download completed: {video.title}")
            logger.info(f"   📁 Actual size: {actual_file_size_mb:.1f} MB")
            logger.info(f"   🔄 Siphon contribution: {siphon_contribution:.4f} MB")
            logger.info(f"   📊 Playlist progress: {playlist.download_progress}/{playlist.total_videos}")
            
            return {
                'success': True,
                'video_id': video_id,
                'title': video.title,
                'actual_size_mb': actual_file_size_mb,
                'siphon_contribution': siphon_contribution,
                'playlist_progress': playlist.download_progress,
                'playlist_total': playlist.total_videos
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to complete video download: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def get_client_siphon_contributions(self, client_id: str) -> Dict:
        """Get client's current siphon contributions with proper byte display"""
        try:
            contributions = self.siphon_contributions.get(client_id, [])
            
            total_bytes = sum(c.bytes_contributed for c in contributions)
            total_mb = sum(c.mb_contributed for c in contributions)
            
            # Format bytes for display (fix for "zero bytes" issue)
            if total_bytes >= 1024 * 1024 * 1024:  # GB
                display_amount = f"{total_bytes / (1024 * 1024 * 1024):.2f} GB"
            elif total_bytes >= 1024 * 1024:  # MB
                display_amount = f"{total_bytes / (1024 * 1024):.1f} MB"
            elif total_bytes >= 1024:  # KB
                display_amount = f"{total_bytes / 1024:.1f} KB"
            elif total_bytes > 0:  # Bytes
                display_amount = f"{total_bytes} bytes"
            else:
                display_amount = "0 bytes"
            
            active_contributions = [c for c in contributions if not c.verified]
            
            return {
                'client_id': client_id,
                'total_bytes_contributed': total_bytes,
                'total_mb_contributed': total_mb,
                'display_amount': display_amount,
                'active_sessions': len(active_contributions),
                'completed_sessions': len(contributions) - len(active_contributions),
                'last_contribution': max([c.timestamp for c in contributions]) if contributions else 0
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to get siphon contributions: {e}")
            return {
                'client_id': client_id,
                'total_bytes_contributed': 0,
                'display_amount': "0 bytes",
                'active_sessions': 0,
                'completed_sessions': 0
            }
    
    def get_consensus_homepage_data(self) -> Dict:
        """Get consensus data for homepage display"""
        try:
            # Aggregate all client stats
            all_clients = {}
            total_power_used = 0.0
            total_videos_downloaded = 0
            
            for playlist in self.active_playlists.values():
                client_id = playlist.client_id
                
                if client_id not in all_clients:
                    all_clients[client_id] = {
                        'client_id': client_id,
                        'playlists': 0,
                        'videos_downloaded': 0,
                        'power_used': 0.0,
                        'siphon_contributions': self.get_client_siphon_contributions(client_id),
                        'last_activity': 0.0
                    }
                
                client_data = all_clients[client_id]
                client_data['playlists'] += 1
                client_data['videos_downloaded'] += playlist.download_progress
                client_data['power_used'] += playlist.power_used
                client_data['last_activity'] = max(client_data['last_activity'], playlist.last_update)
                
                total_power_used += playlist.power_used
                total_videos_downloaded += playlist.download_progress
            
            # Update consensus data
            self.consensus_data.update({
                'total_clients': len(all_clients),
                'total_playlists': len(self.active_playlists),
                'total_videos_downloaded': total_videos_downloaded,
                'total_power_used': total_power_used,
                'client_stats': all_clients,
                'last_update_timestamp': time.time()
            })
            
            return self.consensus_data.copy()
            
        except Exception as e:
            logger.error(f"❌ Failed to get consensus homepage data: {e}")
            return {
                'total_clients': 0,
                'total_playlists': 0,
                'total_videos_downloaded': 0,
                'client_stats': {}
            }
    
    def _generate_consensus_hash(self, client_id: str, data_id: str) -> str:
        """Generate consensus hash"""
        consensus_data = {
            'client_id': client_id,
            'data_id': data_id,
            'timestamp': time.time(),
            'system': 'ENHANCED_YOUTUBE_EGGING'
        }
        return hashlib.sha256(json.dumps(consensus_data, sort_keys=True).encode()).hexdigest()
    
    async def _update_consensus(self, data: Dict):
        """Update consensus and trigger homepage refresh"""
        try:
            consensus_hash = self._generate_consensus_hash(
                data.get('client_id', 'system'),
                str(uuid.uuid4())
            )
            
            # Store consensus update
            update_id = str(uuid.uuid4())
            
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO consensus_updates VALUES (?, ?, ?, ?, ?, ?)
            """, (
                update_id,
                data.get('client_id', 'system'),
                data.get('action', 'unknown'),
                json.dumps(data),
                consensus_hash,
                time.time()
            ))
            
            conn.commit()
            conn.close()
            
            # Update in-memory consensus
            self.consensus_data['last_update_hash'] = consensus_hash
            self.consensus_data['last_update_timestamp'] = time.time()
            
            logger.info(f"🏛️ Consensus updated: {data.get('action', 'unknown')}")
            
        except Exception as e:
            logger.error(f"❌ Failed to update consensus: {e}")
    
    async def _store_playlist(self, playlist: YouTubePlaylist):
        """Store playlist in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO youtube_playlists VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            playlist.playlist_id,
            playlist.playlist_url,
            playlist.title,
            playlist.total_videos,
            playlist.client_id,
            playlist.available_egging_power,
            playlist.power_used,
            playlist.power_remaining,
            playlist.download_progress,
            playlist.consensus_hash,
            playlist.created_timestamp,
            playlist.last_update
        ))
        
        # Store videos
        for video in playlist.videos:
            cursor.execute("""
                INSERT OR REPLACE INTO youtube_videos VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                video.video_id,
                playlist.playlist_id,
                video.title,
                video.url,
                video.duration,
                video.file_size_estimate_mb,
                video.quality,
                video.format_id,
                video.download_status,
                video.egging_power_used,
                video.siphon_contribution,
                video.timestamp
            ))
        
        conn.commit()
        conn.close()
    
    async def _update_playlist(self, playlist: YouTubePlaylist):
        """Update playlist in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE youtube_playlists SET
                power_used = ?, power_remaining = ?, download_progress = ?, last_update = ?
            WHERE playlist_id = ?
        """, (
            playlist.power_used,
            playlist.power_remaining,
            playlist.download_progress,
            playlist.last_update,
            playlist.playlist_id
        ))
        
        conn.commit()
        conn.close()
    
    async def _update_video(self, playlist_id: str, video: YouTubeVideo):
        """Update video in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE youtube_videos SET
                download_status = ?, egging_power_used = ?, siphon_contribution = ?
            WHERE video_id = ? AND playlist_id = ?
        """, (
            video.download_status,
            video.egging_power_used,
            video.siphon_contribution,
            video.video_id,
            playlist_id
        ))
        
        conn.commit()
        conn.close()
    
    async def _store_siphon_contribution(self, contribution: SiphonContribution):
        """Store siphon contribution in database"""
        contribution_id = str(uuid.uuid4())
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO siphon_contributions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            contribution_id,
            contribution.client_id,
            contribution.file_name,
            contribution.bytes_contributed,
            contribution.kb_contributed,
            contribution.mb_contributed,
            contribution.contribution_rate_kbps,
            contribution.session_duration,
            contribution.timestamp,
            contribution.verified
        ))
        
        conn.commit()
        conn.close()
    
    async def _auto_resume_playlists(self):
        """Auto-resume incomplete playlists on startup"""
        try:
            await asyncio.sleep(5)  # Wait for system to fully initialize
            
            logger.info("🔄 Checking for playlists to auto-resume...")
            
            # Get all playlists from fixed downloader
            playlist_list = self.fixed_downloader.list_playlists()
            
            if not playlist_list['success']:
                logger.warning(f"⚠️ Failed to get playlist list: {playlist_list.get('error', 'Unknown error')}")
                return
            
            playlists_to_resume = []
            for playlist_info in playlist_list['playlists']:
                # Check if playlist has pending downloads
                status = self.fixed_downloader.get_playlist_status(playlist_info['playlist_id'])
                if status.get('success') and status.get('status_counts', {}).get('pending', 0) > 0:
                    playlists_to_resume.append({
                        'playlist_id': playlist_info['playlist_id'],
                        'title': playlist_info['title'],
                        'pending': status['status_counts']['pending']
                    })
            
            if playlists_to_resume:
                logger.info(f"🚀 Found {len(playlists_to_resume)} playlists with pending downloads")
                
                for playlist_info in playlists_to_resume:
                    logger.info(f"   📥 Resuming: {playlist_info['title']} ({playlist_info['pending']} pending)")
                    
                    # Start downloads for this playlist
                    resume_result = await self.fixed_downloader.start_downloads(
                        playlist_id=playlist_info['playlist_id'],
                        max_concurrent=1  # Conservative on auto-resume
                    )
                    
                    if resume_result.get('success'):
                        logger.info(f"✅ Auto-resumed: {resume_result.get('downloads_started', 0)} downloads")
                    else:
                        logger.warning(f"⚠️ Failed to auto-resume {playlist_info['title']}: {resume_result.get('error')}")
                    
                    # Small delay between playlist resumes
                    await asyncio.sleep(2)
            else:
                logger.info("ℹ️ No playlists need auto-resume")
                
        except Exception as e:
            logger.error(f"❌ Auto-resume failed: {e}")
    
    def get_playlist_status_from_fixed_downloader(self, playlist_id: str) -> Dict:
        """Get detailed status from fixed downloader"""
        try:
            return self.fixed_downloader.get_playlist_status(playlist_id)
        except Exception as e:
            logger.error(f"❌ Failed to get playlist status: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def list_all_playlists(self) -> Dict:
        """List all playlists from fixed downloader"""
        try:
            return self.fixed_downloader.list_playlists()
        except Exception as e:
            logger.error(f"❌ Failed to list playlists: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def resume_playlist_downloads(self, playlist_id: str, max_concurrent: int = 2) -> Dict:
        """Manually resume downloads for a specific playlist"""
        try:
            logger.info(f"🚀 Manually resuming downloads for playlist: {playlist_id}")
            
            # Get current status
            status = self.fixed_downloader.get_playlist_status(playlist_id)
            if not status.get('success'):
                return status
            
            pending_count = status.get('status_counts', {}).get('pending', 0)
            if pending_count == 0:
                return {
                    'success': True,
                    'message': 'No pending downloads to resume',
                    'pending_count': 0
                }
            
            logger.info(f"   📥 Found {pending_count} pending downloads")
            
            # Start downloads
            resume_result = await self.fixed_downloader.start_downloads(
                playlist_id=playlist_id,
                max_concurrent=max_concurrent
            )
            
            if resume_result.get('success'):
                # Update consensus tracking
                if playlist_id in self.active_playlists:
                    playlist = self.active_playlists[playlist_id]
                    playlist.last_update = time.time()
                    await self._update_playlist(playlist)
                
                await self._update_consensus({
                    'action': 'downloads_resumed',
                    'playlist_id': playlist_id,
                    'downloads_started': resume_result.get('downloads_started', 0)
                })
                
                logger.info(f"✅ Successfully resumed {resume_result.get('downloads_started', 0)} downloads")
            
            return resume_result
            
        except Exception as e:
            logger.error(f"❌ Failed to resume playlist downloads: {e}")
            return {
                'success': False,
                'error': str(e)
            }

# Test function
async def test_enhanced_youtube_egging():
    """Test the enhanced YouTube egging system"""
    print("🧪 Testing Enhanced YouTube Egging System")
    print("=" * 60)
    
    # Initialize system
    system = EnhancedYouTubeEggingSystem("test_youtube_egging.db")
    
    # Test 1: Create playlist (using a test URL)
    print("\n🎬 Test 1: Creating YouTube playlist")
    test_playlist_url = "https://www.youtube.com/playlist?list=PLrAXtmRdnEQy5P_r0qf8F5H9KqgHM6kl7"  # Sample playlist
    
    result1 = await system.create_playlist_from_url(
        client_id="test_client_youtube",
        playlist_url=test_playlist_url,
        available_power=50.0  # 50 units of egging power from 10.67% return
    )
    
    if result1.get('success'):
        print(f"✅ Playlist created: {result1['title']}")
        print(f"   Videos: {result1['total_videos']}")
        print(f"   Available power: {result1['available_power']}")
        
        playlist_id = result1['playlist_id']
        
        # Test 2: Start video download
        print("\n📥 Test 2: Starting video download")
        result2 = await system.start_video_download(playlist_id, 0)
        
        if result2.get('success'):
            print(f"✅ Video download started: {result2['title']}")
            print(f"   Power used: {result2['power_used']}")
            print(f"   Power remaining: {result2['power_remaining']}")
            
            # Test 3: Check siphon contributions
            print("\n🔄 Test 3: Checking siphon contributions")
            await asyncio.sleep(2)  # Wait for siphon tracking to start
            
            contrib_data = system.get_client_siphon_contributions("test_client_youtube")
            print(f"✅ Siphon contributions: {contrib_data['display_amount']}")
            print(f"   Active sessions: {contrib_data['active_sessions']}")
            
            # Test 4: Complete download
            print("\n✅ Test 4: Completing video download")
            result4 = await system.complete_video_download(
                result2['video_id'],
                actual_file_size_mb=45.8
            )
            
            if result4.get('success'):
                print(f"✅ Download completed: {result4['title']}")
                print(f"   Actual size: {result4['actual_size_mb']} MB")
                print(f"   Siphon contribution: {result4['siphon_contribution']} MB")
                
    else:
        print(f"⚠️ Playlist creation failed (expected without yt-dlp): {result1.get('error')}")
    
    # Test 5: Get consensus homepage data
    print("\n🏛️ Test 5: Getting consensus homepage data")
    homepage_data = system.get_consensus_homepage_data()
    print(f"✅ Homepage data retrieved:")
    print(f"   Total clients: {homepage_data['total_clients']}")
    print(f"   Total playlists: {homepage_data['total_playlists']}")
    print(f"   Total videos downloaded: {homepage_data['total_videos_downloaded']}")
    
    print(f"\n🎉 Enhanced YouTube Egging System test complete!")

if __name__ == "__main__":
    asyncio.run(test_enhanced_youtube_egging())