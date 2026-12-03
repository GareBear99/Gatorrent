#!/usr/bin/env python3
"""
Fixed YouTube Playlist Downloader

This system fixes the issues with the YouTube playlist downloading:
1. Only creates 1 playlist info file per URL (checks for existing)
2. Actually downloads the videos using yt-dlp
3. Resumes downloads on restart
4. Proper egging power integration
"""

import asyncio
import json
import time
import hashlib
import uuid
import logging
import subprocess
import os
import re
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from pathlib import Path
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class PlaylistVideo:
    """Video in a YouTube playlist"""
    video_id: str
    title: str
    url: str
    duration: float
    file_size_mb: float
    download_status: str  # pending, downloading, completed, failed
    download_path: Optional[str]
    egging_power_used: float
    download_started: float
    download_completed: float

@dataclass
class YouTubePlaylistDownloader:
    """YouTube playlist with actual downloading functionality"""
    playlist_id: str
    playlist_url: str
    playlist_hash: str  # Hash of URL for duplicate detection
    title: str
    client_id: str
    download_dir: str
    total_videos: int
    videos_downloaded: int
    videos: List[PlaylistVideo]
    available_power: float
    power_used: float
    created_time: float
    last_updated: float
    status: str  # created, downloading, completed, failed
    
class FixedYouTubePlaylistDownloader:
    """Fixed YouTube playlist system with actual downloading"""
    
    def __init__(self, download_dir: str = "YouTube_Downloads", 
                 playlist_info_dir: str = "playlist_info"):
        self.download_dir = Path(download_dir)
        self.playlist_info_dir = Path(playlist_info_dir)
        
        # Create directories
        self.download_dir.mkdir(exist_ok=True)
        self.playlist_info_dir.mkdir(exist_ok=True)
        
        # Active playlists and state
        self.active_playlists: Dict[str, YouTubePlaylistDownloader] = {}
        self.playlist_hashes: Dict[str, str] = {}  # url_hash -> playlist_id
        
        # Find yt-dlp
        self.ytdlp_path = self._find_ytdlp()
        
        # Load existing playlists on startup
        self._load_existing_playlists()
        
        logger.info("🎬 Fixed YouTube Playlist Downloader initialized")
        logger.info(f"   📁 Download directory: {self.download_dir.absolute()}")
        logger.info(f"   📝 Playlist info directory: {self.playlist_info_dir.absolute()}")
        logger.info(f"   🔧 yt-dlp available: {'Yes' if self.ytdlp_path else 'No'}")
    
    def _find_ytdlp(self) -> Optional[str]:
        """Find yt-dlp or youtube-dl executable"""
        for cmd in ['yt-dlp', 'youtube-dl']:
            try:
                result = subprocess.run([cmd, '--version'], 
                                      capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    logger.info(f"✅ Found {cmd}: {result.stdout.strip()}")
                    return cmd
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue
        
        logger.error("❌ yt-dlp/youtube-dl not found! Please install:")
        logger.error("   pip install yt-dlp")
        logger.error("   or: brew install yt-dlp")
        return None
    
    def _generate_playlist_hash(self, playlist_url: str) -> str:
        """Generate hash for playlist URL to detect duplicates"""
        # Normalize URL (remove extra params, etc.)
        normalized_url = playlist_url.split('&')[0]  # Remove extra parameters
        return hashlib.md5(normalized_url.encode()).hexdigest()[:12]
    
    def _load_existing_playlists(self):
        """Load existing playlists from disk on startup"""
        try:
            playlist_files = list(self.playlist_info_dir.glob("playlist_*.json"))
            
            for playlist_file in playlist_files:
                try:
                    with open(playlist_file, 'r') as f:
                        playlist_data = json.load(f)
                    
                    # Convert back to dataclass
                    videos = [
                        PlaylistVideo(**video_data) 
                        for video_data in playlist_data['videos']
                    ]
                    
                    playlist = YouTubePlaylistDownloader(
                        playlist_id=playlist_data['playlist_id'],
                        playlist_url=playlist_data['playlist_url'],
                        playlist_hash=playlist_data['playlist_hash'],
                        title=playlist_data['title'],
                        client_id=playlist_data['client_id'],
                        download_dir=playlist_data['download_dir'],
                        total_videos=playlist_data['total_videos'],
                        videos_downloaded=playlist_data['videos_downloaded'],
                        videos=videos,
                        available_power=playlist_data['available_power'],
                        power_used=playlist_data['power_used'],
                        created_time=playlist_data['created_time'],
                        last_updated=playlist_data['last_updated'],
                        status=playlist_data['status']
                    )
                    
                    self.active_playlists[playlist.playlist_id] = playlist
                    self.playlist_hashes[playlist.playlist_hash] = playlist.playlist_id
                    
                    logger.info(f"📂 Loaded existing playlist: {playlist.title} ({playlist.videos_downloaded}/{playlist.total_videos} downloaded)")
                    
                except Exception as e:
                    logger.error(f"⚠️ Failed to load playlist {playlist_file}: {e}")
            
            if playlist_files:
                logger.info(f"✅ Loaded {len(self.active_playlists)} existing playlists")
                
        except Exception as e:
            logger.error(f"❌ Failed to load existing playlists: {e}")
    
    def _save_playlist(self, playlist: YouTubePlaylistDownloader):
        """Save playlist info to disk"""
        try:
            playlist_file = self.playlist_info_dir / f"playlist_{playlist.playlist_hash}.json"
            
            # Convert to dict for JSON serialization
            playlist_data = {
                'playlist_id': playlist.playlist_id,
                'playlist_url': playlist.playlist_url,
                'playlist_hash': playlist.playlist_hash,
                'title': playlist.title,
                'client_id': playlist.client_id,
                'download_dir': playlist.download_dir,
                'total_videos': playlist.total_videos,
                'videos_downloaded': playlist.videos_downloaded,
                'videos': [asdict(video) for video in playlist.videos],
                'available_power': playlist.available_power,
                'power_used': playlist.power_used,
                'created_time': playlist.created_time,
                'last_updated': playlist.last_updated,
                'status': playlist.status
            }
            
            with open(playlist_file, 'w') as f:
                json.dump(playlist_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"❌ Failed to save playlist: {e}")
    
    async def create_or_get_playlist(self, client_id: str, playlist_url: str, 
                                   available_power: float = 10.0) -> Dict:
        """Create playlist or get existing one (prevents duplicates)"""
        try:
            if not self.ytdlp_path:
                return {
                    'success': False,
                    'error': 'yt-dlp not available - cannot process playlists'
                }
            
            # Generate hash to check for duplicates
            playlist_hash = self._generate_playlist_hash(playlist_url)
            
            # Check if playlist already exists
            if playlist_hash in self.playlist_hashes:
                existing_playlist_id = self.playlist_hashes[playlist_hash]
                existing_playlist = self.active_playlists[existing_playlist_id]
                
                logger.info(f"📋 Found existing playlist: {existing_playlist.title}")
                logger.info(f"   📊 Progress: {existing_playlist.videos_downloaded}/{existing_playlist.total_videos}")
                
                # Check for any missing/failed videos that need to be added
                await self._check_and_update_playlist(existing_playlist)
                
                return {
                    'success': True,
                    'playlist_id': existing_playlist.playlist_id,
                    'title': existing_playlist.title,
                    'total_videos': existing_playlist.total_videos,
                    'videos_downloaded': existing_playlist.videos_downloaded,
                    'status': existing_playlist.status,
                    'message': 'Using existing playlist - checked for updates'
                }
            
            logger.info(f"🎬 Creating new playlist for client {client_id[:8]}")
            logger.info(f"   🔗 URL: {playlist_url}")
            
            # Fetch playlist info using yt-dlp
            playlist_info = await self._fetch_playlist_info(playlist_url)
            
            if not playlist_info['success']:
                return playlist_info
            
            # Create new playlist
            playlist_id = str(uuid.uuid4())[:8]
            
            # Create video entries
            videos = []
            for i, video_info in enumerate(playlist_info['videos']):
                video = PlaylistVideo(
                    video_id=video_info['id'],
                    title=video_info['title'],
                    url=video_info['url'],
                    duration=video_info.get('duration', 300.0),
                    file_size_mb=video_info.get('filesize_estimate', 50.0),
                    download_status='pending',
                    download_path=None,
                    egging_power_used=0.0,
                    download_started=0.0,
                    download_completed=0.0
                )
                videos.append(video)
            
            # Create playlist object
            playlist = YouTubePlaylistDownloader(
                playlist_id=playlist_id,
                playlist_url=playlist_url,
                playlist_hash=playlist_hash,
                title=playlist_info['title'],
                client_id=client_id,
                download_dir=str(self.download_dir / f"playlist_{playlist_hash}"),
                total_videos=len(videos),
                videos_downloaded=0,
                videos=videos,
                available_power=available_power,
                power_used=0.0,
                created_time=time.time(),
                last_updated=time.time(),
                status='created'
            )
            
            # Create playlist download directory
            Path(playlist.download_dir).mkdir(exist_ok=True, parents=True)
            
            # Store playlist
            self.active_playlists[playlist_id] = playlist
            self.playlist_hashes[playlist_hash] = playlist_id
            self._save_playlist(playlist)
            
            logger.info(f"✅ Created new playlist: {playlist.title}")
            logger.info(f"   🎬 Videos: {len(videos)}")
            logger.info(f"   📁 Download dir: {playlist.download_dir}")
            
            return {
                'success': True,
                'playlist_id': playlist_id,
                'title': playlist.title,
                'total_videos': len(videos),
                'videos_downloaded': 0,
                'status': 'created',
                'message': 'New playlist created successfully'
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to create/get playlist: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _fetch_playlist_info(self, playlist_url: str) -> Dict:
        """Fetch playlist information using yt-dlp"""
        try:
            # Check if this is a single video or playlist
            is_single_video = self._is_single_video_url(playlist_url)
            
            if is_single_video:
                # Handle single video as a "playlist" with one item
                return await self._fetch_single_video_info(playlist_url)
            
            # Handle actual playlist
            cmd = [
                self.ytdlp_path,
                '--flat-playlist',
                '--dump-json',
                '--no-warnings',
                '--playlist-end', '50',  # Limit to first 50 videos
                '--ignore-errors',  # Continue on download errors
                playlist_url
            ]
            
            logger.info(f"🔍 Fetching playlist info...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            
            if result.returncode != 0:
                return {
                    'success': False,
                    'error': f'Failed to fetch playlist: {result.stderr}'
                }
            
            # Parse output
            videos = []
            playlist_title = "Unknown Playlist"
            
            for line_num, line in enumerate(result.stdout.strip().split('\n')):
                if line.strip():
                    try:
                        data = json.loads(line)
                        
                        # Get playlist title from first entry
                        if line_num == 0:
                            playlist_title = data.get('playlist_title', playlist_title)
                        
                        # Process video data
                        if data.get('_type') == 'url' or 'id' in data:
                            video_id = data.get('id', f'video_{line_num}')
                            # Always construct proper YouTube URL for individual videos
                            video_url = f"https://www.youtube.com/watch?v={video_id}"
                            
                            video_info = {
                                'id': video_id,
                                'title': data.get('title', f'Video {line_num + 1}'),
                                'url': video_url,  # Use constructed YouTube URL
                                'duration': data.get('duration', 300.0),
                                'filesize_estimate': max(data.get('duration', 300.0) / 60.0 * 25.0, 10.0)
                            }
                            videos.append(video_info)
                            
                            logger.info(f"📹 Found video: {video_info['title']} ({video_url})")
                            
                    except json.JSONDecodeError:
                        continue
            
            if not videos:
                return {
                    'success': False,
                    'error': 'No videos found in playlist'
                }
            
            return {
                'success': True,
                'title': playlist_title,
                'videos': videos
            }
            
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': 'Playlist fetch timed out - playlist may be too large'
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def _is_single_video_url(self, url: str) -> bool:
        """Detect if URL is a single video vs playlist"""
        # Check if URL contains playlist parameters
        if 'list=' in url and 'watch?v=' in url:
            # This could be either - check if it's explicitly requesting playlist
            if '&list=' in url or 'playlist?list=' in url:
                return False  # It's a playlist
        
        # Single video patterns
        single_video_patterns = [
            'watch?v=',
            'youtu.be/',
            '/v/',
            '/embed/'
        ]
        
        return any(pattern in url for pattern in single_video_patterns) and 'playlist' not in url.lower()
    
    async def _fetch_single_video_info(self, video_url: str) -> Dict:
        """Fetch info for a single video and treat it as a 1-video playlist"""
        try:
            cmd = [
                self.ytdlp_path,
                '--dump-json',
                '--no-warnings',
                video_url
            ]
            
            logger.info(f"🎬 Fetching single video info...")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            
            if result.returncode != 0:
                return {
                    'success': False,
                    'error': f'Failed to fetch video info: {result.stderr}'
                }
            
            # Parse video data
            try:
                video_data = json.loads(result.stdout.strip())
                
                video_info = {
                    'id': video_data.get('id', 'unknown'),
                    'title': video_data.get('title', 'Unknown Video'),
                    'url': video_url,
                    'duration': video_data.get('duration', 300.0),
                    'filesize_estimate': max(video_data.get('duration', 300.0) / 60.0 * 25.0, 10.0)
                }
                
                return {
                    'success': True,
                    'title': video_data.get('title', 'Unknown Video'),
                    'videos': [video_info]
                }
                
            except json.JSONDecodeError as e:
                return {
                    'success': False,
                    'error': f'Failed to parse video info: {e}'
                }
                
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': 'Video info fetch timed out'
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _check_and_update_playlist(self, playlist: YouTubePlaylistDownloader):
        """Check existing playlist for missing videos and update if needed"""
        try:
            # Fetch current playlist info to check for new videos
            current_info = await self._fetch_playlist_info(playlist.playlist_url)
            
            if not current_info['success']:
                logger.warning(f"⚠️ Could not update playlist info: {current_info['error']}")
                return
            
            # Check if new videos were added to the playlist
            current_video_ids = {video['id'] for video in current_info['videos']}
            existing_video_ids = {video.video_id for video in playlist.videos}
            
            new_video_ids = current_video_ids - existing_video_ids
            
            if new_video_ids:
                logger.info(f"📹 Found {len(new_video_ids)} new videos in playlist")
                
                # Add new videos
                for video_info in current_info['videos']:
                    if video_info['id'] in new_video_ids:
                        new_video = PlaylistVideo(
                            video_id=video_info['id'],
                            title=video_info['title'],
                            url=video_info['url'],
                            duration=video_info.get('duration', 300.0),
                            file_size_mb=video_info.get('filesize_estimate', 50.0),
                            download_status='pending',
                            download_path=None,
                            egging_power_used=0.0,
                            download_started=0.0,
                            download_completed=0.0
                        )
                        playlist.videos.append(new_video)
                
                playlist.total_videos = len(playlist.videos)
                playlist.last_updated = time.time()
                self._save_playlist(playlist)
                
        except Exception as e:
            logger.error(f"❌ Failed to check/update playlist: {e}")
    
    async def start_downloads(self, playlist_id: str, max_concurrent: int = 2) -> Dict:
        """Start downloading pending videos from playlist"""
        try:
            if playlist_id not in self.active_playlists:
                return {
                    'success': False,
                    'error': 'Playlist not found'
                }
            
            playlist = self.active_playlists[playlist_id]
            
            # Reset any stuck 'downloading' status videos to 'pending' (in case of restart)
            for video in playlist.videos:
                if video.download_status == 'downloading':
                    video.download_status = 'pending'
                    logger.info(f"🔄 Reset stuck download status for: {video.title}")
            
            # Get pending videos
            pending_videos = [
                video for video in playlist.videos 
                if video.download_status in ['pending', 'failed']
            ]
            
            if not pending_videos:
                return {
                    'success': True,
                    'message': 'No pending downloads',
                    'downloads_started': 0
                }
            
            playlist.status = 'downloading'
            self._save_playlist(playlist)
            
            logger.info(f"🚀 Starting downloads for playlist: {playlist.title}")
            logger.info(f"   📥 Pending videos: {len(pending_videos)}")
            logger.info(f"   🔄 Max concurrent: {max_concurrent}")
            
            # Start concurrent downloads
            download_tasks = []
            semaphore = asyncio.Semaphore(max_concurrent)
            
            for video in pending_videos[:10]:  # Limit to first 10 pending
                task = asyncio.create_task(
                    self._download_video_with_semaphore(semaphore, playlist, video)
                )
                download_tasks.append(task)
            
            # Start the downloads in background
            asyncio.create_task(self._monitor_downloads(playlist, download_tasks))
            
            return {
                'success': True,
                'downloads_started': len(download_tasks),
                'playlist_title': playlist.title,
                'message': f'Started {len(download_tasks)} downloads'
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to start downloads: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _download_video_with_semaphore(self, semaphore: asyncio.Semaphore,
                                           playlist: YouTubePlaylistDownloader,
                                           video: PlaylistVideo):
        """Download a single video with semaphore control"""
        async with semaphore:
            await self._download_single_video(playlist, video)
    
    async def _download_single_video(self, playlist: YouTubePlaylistDownloader, 
                                   video: PlaylistVideo):
        """Download a single video using yt-dlp"""
        try:
            video.download_status = 'downloading'
            video.download_started = time.time()
            
            # Calculate power needed
            power_needed = video.file_size_mb * 0.01  # 1% power per MB
            video.egging_power_used = power_needed
            playlist.power_used += power_needed
            
            logger.info(f"📥 Downloading: {video.title}")
            logger.info(f"   ⚡ Power used: {power_needed:.2f}")
            logger.info(f"   🔗 Video URL: {video.url}")
            
            # Create safe filename
            safe_title = re.sub(r'[<>:"/\\|?*]', '_', video.title)[:80]
            output_template = os.path.join(
                playlist.download_dir,
                f"{video.video_id}_{safe_title}.%(ext)s"
            )
            
            logger.info(f"   📁 Output template: {output_template}")
            
            # yt-dlp download command - simplified
            cmd = [
                self.ytdlp_path,
                '--format', 'best[height<=720]/best',
                '--output', output_template,
                '--no-warnings',
                '--no-playlist',
                '--print', 'after_move:filepath',  # Print final filepath
                video.url
            ]
            
            logger.info(f"   🔧 Command: {' '.join(cmd)}")
            
            # Run download with timeout
            try:
                process = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=os.getcwd()
                )
                
                # Wait for completion with timeout
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), 
                    timeout=300  # 5 minutes timeout
                )
                
                stdout_text = stdout.decode('utf-8').strip()
                stderr_text = stderr.decode('utf-8').strip()
                
                logger.info(f"   📝 Process return code: {process.returncode}")
                if stdout_text:
                    logger.info(f"   📝 STDOUT: {stdout_text}")
                if stderr_text:
                    logger.info(f"   ⚠️ STDERR: {stderr_text}")
                
                if process.returncode == 0:
                    # Look for downloaded files
                    download_dir = Path(playlist.download_dir)
                    
                    # Try multiple patterns to find the file
                    downloaded_files = []
                    patterns = [
                        f"{video.video_id}_*",
                        f"*{video.video_id}*",
                        f"*{safe_title}*"
                    ]
                    
                    for pattern in patterns:
                        files = list(download_dir.glob(pattern))
                        downloaded_files.extend(files)
                        if files:
                            break
                    
                    # Remove duplicates
                    downloaded_files = list(set(downloaded_files))
                    
                    if downloaded_files:
                        # Use the first (usually only) file
                        downloaded_file = downloaded_files[0]
                        video.download_path = str(downloaded_file)
                        video.download_status = 'completed'
                        video.download_completed = time.time()
                        
                        # Get actual file size
                        actual_size = downloaded_file.stat().st_size / (1024 * 1024)
                        video.file_size_mb = actual_size
                        
                        # Update playlist download count properly
                        completed_count = sum(1 for v in playlist.videos if v.download_status == 'completed')
                        playlist.videos_downloaded = completed_count
                        
                        logger.info(f"✅ Downloaded: {video.title}")
                        logger.info(f"   📁 File: {downloaded_file.name}")
                        logger.info(f"   📁 Size: {actual_size:.1f} MB")
                        logger.info(f"   📊 Playlist progress: {completed_count}/{playlist.total_videos}")
                    else:
                        video.download_status = 'failed'
                        logger.error(f"❌ Download completed but file not found: {video.title}")
                        logger.error(f"   📁 Checked directory: {download_dir}")
                        
                        # List all files in directory for debugging
                        try:
                            all_files = list(download_dir.iterdir())
                            logger.error(f"   📁 Directory contents: {[f.name for f in all_files]}")
                        except Exception as e:
                            logger.error(f"   📁 Failed to list directory: {e}")
                else:
                    video.download_status = 'failed'
                    logger.error(f"❌ Download failed: {video.title}")
                    logger.error(f"   🔥 Return code: {process.returncode}")
                    if stderr_text:
                        logger.error(f"   🔥 Error output: {stderr_text}")
                    
            except asyncio.TimeoutError:
                video.download_status = 'failed'
                logger.error(f"❌ Download timeout: {video.title}")
                # Safely kill the process if it's still running
                await self._safely_kill_process(process, video.title)
            except Exception as download_exception:
                video.download_status = 'failed'
                logger.error(f"❌ Download process error for {video.title}: {download_exception}")
                # Try to kill process if it exists
                if 'process' in locals():
                    await self._safely_kill_process(process, video.title)
                
        except Exception as e:
            video.download_status = 'failed'
            logger.error(f"❌ Download error for {video.title}: {e}")
            import traceback
            logger.error(f"   🔥 Traceback: {traceback.format_exc()}")
        
        finally:
            playlist.last_updated = time.time()
            self._save_playlist(playlist)
    
    async def _monitor_downloads(self, playlist: YouTubePlaylistDownloader,
                               download_tasks: List[asyncio.Task]):
        """Monitor download progress and update playlist status"""
        try:
            # Wait for all download tasks to complete (with exceptions)
            results = await asyncio.gather(*download_tasks, return_exceptions=True)
            
            # Log any exceptions from download tasks
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"❌ Download task {i} failed with exception: {result}")
            
            # Update playlist status and counts
            self._update_playlist_status(playlist)
            
            # Continue downloading remaining pending videos if any
            await self._continue_pending_downloads(playlist)
            
        except Exception as e:
            logger.error(f"❌ Error monitoring downloads: {e}")
    
    def _update_playlist_status(self, playlist: YouTubePlaylistDownloader):
        """Update playlist status based on video download states"""
        completed = sum(1 for video in playlist.videos if video.download_status == 'completed')
        failed = sum(1 for video in playlist.videos if video.download_status == 'failed')
        pending = sum(1 for video in playlist.videos if video.download_status == 'pending')
        downloading = sum(1 for video in playlist.videos if video.download_status == 'downloading')
        
        # Update the videos_downloaded count
        playlist.videos_downloaded = completed
        
        # Determine overall playlist status
        if pending == 0 and downloading == 0 and failed == 0:
            playlist.status = 'completed'
        elif pending == 0 and downloading == 0:
            playlist.status = 'completed_with_failures'
        elif downloading > 0:
            playlist.status = 'downloading'
        else:
            playlist.status = 'paused'
        
        playlist.last_updated = time.time()
        self._save_playlist(playlist)
        
        logger.info(f"📊 Updated playlist status: {playlist.title}")
        logger.info(f"   Status: {playlist.status}")
        logger.info(f"   ✅ Completed: {completed}/{playlist.total_videos}")
        logger.info(f"   ❌ Failed: {failed}")
        logger.info(f"   ⏸️ Pending: {pending}")
        logger.info(f"   🔄 Downloading: {downloading}")
    
    async def _continue_pending_downloads(self, playlist: YouTubePlaylistDownloader):
        """Continue downloading any remaining pending videos"""
        pending_videos = [
            video for video in playlist.videos 
            if video.download_status == 'pending'
        ]
        
        if pending_videos:
            logger.info(f"🔄 Continuing with {len(pending_videos)} pending downloads")
            # Start more downloads with a smaller batch
            await self.start_downloads(playlist.playlist_id, max_concurrent=1)
    
    def get_playlist_status(self, playlist_id: str) -> Dict:
        """Get current status of a playlist"""
        try:
            if playlist_id not in self.active_playlists:
                return {
                    'success': False,
                    'error': 'Playlist not found'
                }
            
            playlist = self.active_playlists[playlist_id]
            
            # Count video statuses
            status_counts = {}
            for video in playlist.videos:
                status = video.download_status
                status_counts[status] = status_counts.get(status, 0) + 1
            
            return {
                'success': True,
                'playlist_id': playlist_id,
                'title': playlist.title,
                'status': playlist.status,
                'total_videos': playlist.total_videos,
                'videos_downloaded': playlist.videos_downloaded,
                'power_used': playlist.power_used,
                'download_dir': playlist.download_dir,
                'status_counts': status_counts,
                'last_updated': playlist.last_updated
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }
    
    def list_playlists(self) -> Dict:
        """List all playlists"""
        playlists = []
        
        for playlist in self.active_playlists.values():
            playlists.append({
                'playlist_id': playlist.playlist_id,
                'title': playlist.title,
                'status': playlist.status,
                'total_videos': playlist.total_videos,
                'videos_downloaded': playlist.videos_downloaded,
                'created_time': playlist.created_time,
                'last_updated': playlist.last_updated
            })
        
        return {
            'success': True,
            'playlists': playlists,
            'total_playlists': len(playlists)
        }
    
    def stop_playlist_downloads(self, playlist_id: str) -> Dict:
        """Stop all downloads for a playlist"""
        try:
            if playlist_id not in self.active_playlists:
                return {
                    'success': False,
                    'error': 'Playlist not found'
                }
            
            playlist = self.active_playlists[playlist_id]
            
            # Change downloading videos to pending
            stopped_count = 0
            for video in playlist.videos:
                if video.download_status == 'downloading':
                    video.download_status = 'pending'
                    stopped_count += 1
            
            # Update playlist status
            playlist.status = 'paused'
            playlist.last_updated = time.time()
            self._save_playlist(playlist)
            
            logger.info(f"⏹️ Stopped downloads for playlist: {playlist.title}")
            logger.info(f"   🔄 Videos reset to pending: {stopped_count}")
            
            return {
                'success': True,
                'playlist_id': playlist_id,
                'stopped_count': stopped_count,
                'message': f'Stopped {stopped_count} downloads'
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to stop downloads: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _safely_kill_process(self, process, video_title: str = "Unknown"):
        """Safely kill a subprocess with proper error handling"""
        if not process:
            return
            
        try:
            # Check if process is still running
            if process.returncode is None:
                logger.info(f"⏹️ Terminating process for: {video_title}")
                
                # Try graceful termination first
                try:
                    process.terminate()
                    # Wait up to 5 seconds for graceful termination
                    await asyncio.wait_for(process.wait(), timeout=5.0)
                    logger.info(f"✅ Process terminated gracefully for: {video_title}")
                except asyncio.TimeoutError:
                    # Force kill if graceful termination fails
                    logger.warning(f"⚠️ Forcefully killing process for: {video_title}")
                    process.kill()
                    try:
                        await asyncio.wait_for(process.wait(), timeout=2.0)
                        logger.info(f"✅ Process killed for: {video_title}")
                    except asyncio.TimeoutError:
                        logger.error(f"❌ Failed to kill process for: {video_title}")
                        
        except Exception as e:
            logger.error(f"❌ Error killing process for {video_title}: {e}")
            # Last resort - try basic kill
            try:
                if hasattr(process, 'kill'):
                    process.kill()
            except:
                pass  # Ignore errors in last resort kill

# Test function
async def test_fixed_youtube_downloader():
    """Test the fixed YouTube playlist downloader"""
    print("🧪 Testing Fixed YouTube Playlist Downloader")
    print("=" * 60)
    
    # Initialize downloader
    downloader = FixedYouTubePlaylistDownloader()
    
    if not downloader.ytdlp_path:
        print("⚠️ yt-dlp not available - install with: pip install yt-dlp")
        return
    
    # Test with a short playlist (replace with actual test playlist)
    test_url = "https://www.youtube.com/playlist?list=PLQVvvaa0QuDfKTOs3Keq_kaG2P55YRn5v"
    
    print(f"\n📋 Test 1: Create or get playlist")
    result1 = await downloader.create_or_get_playlist(
        client_id="test_client",
        playlist_url=test_url,
        available_power=100.0
    )
    
    if result1['success']:
        print(f"✅ Playlist ready: {result1['title']}")
        print(f"   📊 Videos: {result1['total_videos']}")
        print(f"   💬 Message: {result1['message']}")
        
        playlist_id = result1['playlist_id']
        
        print(f"\n📥 Test 2: Start downloads")
        result2 = await downloader.start_downloads(playlist_id, max_concurrent=1)
        
        if result2['success']:
            print(f"✅ Downloads started: {result2['downloads_started']}")
            
            # Monitor progress
            await asyncio.sleep(5)  # Wait a bit for downloads to start
            
            status = downloader.get_playlist_status(playlist_id)
            print(f"\n📊 Current status: {status['status']}")
            print(f"   Progress: {status['videos_downloaded']}/{status['total_videos']}")
        else:
            print(f"❌ Failed to start downloads: {result2['error']}")
    else:
        print(f"❌ Failed to create playlist: {result1['error']}")
    
    print(f"\n📋 Test 3: List all playlists")
    playlist_list = downloader.list_playlists()
    print(f"✅ Found {playlist_list['total_playlists']} playlists")
    
    print(f"\n🎉 Test complete!")

if __name__ == "__main__":
    asyncio.run(test_fixed_youtube_downloader())