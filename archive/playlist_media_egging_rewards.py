#!/usr/bin/env python3
"""
Playlist Media Egging Rewards System
Rewards CROC tokens to the supplier of the last cracked egg for each video/media file in playlists
"""

import os
import time
import logging
import mimetypes
from typing import Dict, List, Optional, Set
from dataclasses import dataclass
import json

from competitive_egging_system import CompetitiveEggingSystem
from dino_croc_economics import DinoEconomicsEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class MediaFile:
    """Represents a media file in a playlist"""
    file_path: str
    file_name: str
    file_size_mb: float
    mime_type: str
    is_video: bool
    is_audio: bool
    torrent_hash: Optional[str] = None
    playlist_name: Optional[str] = None


@dataclass
class PlaylistEggingSession:
    """Represents an active egging session for a playlist"""
    playlist_name: str
    media_files: List[MediaFile]
    current_file_index: int
    active_download_id: Optional[str]
    completed_files: Set[str]  # Set of completed file paths
    total_croc_awarded: float
    winners_history: List[Dict]  # History of winners for each file


class PlaylistMediaEggingRewards:
    """Manages CROC rewards for media file downloads in playlists"""
    
    def __init__(self, 
                 dino_db_path: str = "dino_economics.db",
                 egging_db_path: str = "competitive_egging.db"):
        
        # Initialize core systems
        self.egging_system = CompetitiveEggingSystem(egging_db_path)
        self.dino_economics = DinoEconomicsEngine(dino_db_path)
        
        # Active playlist sessions
        self.active_playlists: Dict[str, PlaylistEggingSession] = {}
        
        # Media file types we care about
        self.video_extensions = {'.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm', '.m4v'}
        self.audio_extensions = {'.mp3', '.flac', '.wav', '.aac', '.ogg', '.m4a', '.wma'}
        self.media_extensions = self.video_extensions.union(self.audio_extensions)
        
        # CROC reward settings
        self.croc_reward_per_media_file = 1.0  # 1 CROC per media file completed
        self.bonus_croc_for_large_files = 0.5   # Extra 0.5 CROC for files > 1GB
        self.large_file_threshold_mb = 1024     # 1GB threshold
        
        logger.info("Playlist Media Egging Rewards system initialized")
    
    def create_playlist_from_directory(self, directory_path: str, playlist_name: str) -> PlaylistEggingSession:
        """Create a playlist session from media files in a directory"""
        
        if not os.path.exists(directory_path):
            raise ValueError(f"Directory does not exist: {directory_path}")
        
        media_files = []
        
        # Recursively find all media files
        for root, dirs, files in os.walk(directory_path):
            for file in files:
                file_path = os.path.join(root, file)
                file_ext = os.path.splitext(file)[1].lower()
                
                if file_ext in self.media_extensions:
                    # Get file size
                    try:
                        file_size_bytes = os.path.getsize(file_path)
                        file_size_mb = file_size_bytes / (1024 * 1024)
                    except OSError:
                        continue
                    
                    # Determine MIME type
                    mime_type, _ = mimetypes.guess_type(file_path)
                    if not mime_type:
                        mime_type = "application/octet-stream"
                    
                    # Create MediaFile object
                    media_file = MediaFile(
                        file_path=file_path,
                        file_name=file,
                        file_size_mb=file_size_mb,
                        mime_type=mime_type,
                        is_video=file_ext in self.video_extensions,
                        is_audio=file_ext in self.audio_extensions,
                        playlist_name=playlist_name
                    )
                    
                    media_files.append(media_file)
        
        # Sort media files by name for consistent ordering
        media_files.sort(key=lambda x: x.file_name.lower())
        
        # Create playlist session
        playlist_session = PlaylistEggingSession(
            playlist_name=playlist_name,
            media_files=media_files,
            current_file_index=0,
            active_download_id=None,
            completed_files=set(),
            total_croc_awarded=0.0,
            winners_history=[]
        )
        
        self.active_playlists[playlist_name] = playlist_session
        
        logger.info(f"🎵 Created playlist '{playlist_name}' with {len(media_files)} media files")
        
        return playlist_session
    
    def start_next_media_file_download(self, playlist_name: str, client_id: str, 
                                     siphon_power_kbps: float = 1000.0) -> Optional[str]:
        """Start downloading the next media file in the playlist"""
        
        if playlist_name not in self.active_playlists:
            raise ValueError(f"Playlist '{playlist_name}' not found")
        
        session = self.active_playlists[playlist_name]
        
        # Check if playlist is complete
        if session.current_file_index >= len(session.media_files):
            logger.info(f"🏁 Playlist '{playlist_name}' is complete!")
            return None
        
        # Get the current media file
        current_file = session.media_files[session.current_file_index]
        
        # Skip if already completed
        if current_file.file_path in session.completed_files:
            session.current_file_index += 1
            return self.start_next_media_file_download(playlist_name, client_id, siphon_power_kbps)
        
        # Generate torrent hash for the file (simulated)
        torrent_hash = f"hash_{hash(current_file.file_path) % 1000000}"
        current_file.torrent_hash = torrent_hash
        
        # Start competitive egging for this media file
        download_id = f"playlist_{playlist_name}_{session.current_file_index}_{int(time.time())}"
        
        egg_id = self.egging_system.join_download_competition(
            client_id=client_id,
            download_id=download_id,
            torrent_hash=torrent_hash,
            torrent_name=current_file.file_name,
            download_size_mb=current_file.file_size_mb,
            siphon_power_kbps=siphon_power_kbps
        )
        
        session.active_download_id = download_id
        
        logger.info(f"🎬 Started download for media file: {current_file.file_name} ({current_file.file_size_mb:.1f} MB)")
        
        return download_id
    
    def add_client_to_current_download(self, playlist_name: str, client_id: str, 
                                     siphon_power_kbps: float = 1000.0) -> Optional[str]:
        """Add another client to the current media file download competition"""
        
        if playlist_name not in self.active_playlists:
            raise ValueError(f"Playlist '{playlist_name}' not found")
        
        session = self.active_playlists[playlist_name]
        
        if not session.active_download_id:
            logger.warning(f"No active download for playlist '{playlist_name}'")
            return None
        
        current_file = session.media_files[session.current_file_index]
        
        # Add client to existing competition
        egg_id = self.egging_system.join_download_competition(
            client_id=client_id,
            download_id=session.active_download_id,
            torrent_hash=current_file.torrent_hash,
            torrent_name=current_file.file_name,
            download_size_mb=current_file.file_size_mb,
            siphon_power_kbps=siphon_power_kbps
        )
        
        logger.info(f"🥚 Client {client_id} joined competition for {current_file.file_name}")
        
        return egg_id
    
    def update_download_progress(self, playlist_name: str, progress_percentage: float):
        """Update download progress for current media file"""
        
        if playlist_name not in self.active_playlists:
            return
        
        session = self.active_playlists[playlist_name]
        
        if session.active_download_id:
            self.egging_system.process_download_progress(session.active_download_id, progress_percentage)
            
            if progress_percentage >= 100:
                # Download complete, award CROC to winner
                self._complete_media_file_download(playlist_name)
    
    def _complete_media_file_download(self, playlist_name: str):
        """Complete the current media file download and award CROC to winner"""
        
        session = self.active_playlists[playlist_name]
        current_file = session.media_files[session.current_file_index]
        
        # Complete the egging competition
        result = self.egging_system.complete_download(session.active_download_id)
        
        if result.get("winner"):
            winner_client_id = result["winner"]
            
            # Calculate CROC reward
            croc_reward = self.croc_reward_per_media_file
            
            # Bonus for large files
            if current_file.file_size_mb > self.large_file_threshold_mb:
                croc_reward += self.bonus_croc_for_large_files
                logger.info(f"💰 Large file bonus: +{self.bonus_croc_for_large_files} CROC")
            
            # Award CROC tokens to the winner (egg supplier)
            self._award_croc_tokens(
                winner_client_id, 
                croc_reward,
                f"Media egging victory - last egg cracked for {current_file.file_name} in playlist {playlist_name}"
            )
            
            # Record the win
            winner_record = {
                "file_name": current_file.file_name,
                "file_size_mb": current_file.file_size_mb,
                "winner_client_id": winner_client_id,
                "croc_awarded": croc_reward,
                "total_participants": result["total_participants"],
                "winning_siphon_power": result["winning_siphon_power"],
                "timestamp": time.time()
            }
            
            session.winners_history.append(winner_record)
            session.total_croc_awarded += croc_reward
            
            logger.info(f"🏆 MEDIA FILE COMPLETE: {current_file.file_name}")
            logger.info(f"   Winner: {winner_client_id} (supplied the last cracked egg)")
            logger.info(f"   CROC Awarded: {croc_reward}")
            logger.info(f"   File Size: {current_file.file_size_mb:.1f} MB")
            logger.info(f"   Participants: {result['total_participants']}")
            
        else:
            logger.info(f"📁 Media file {current_file.file_name} completed with no egg cracks")
        
        # Mark file as completed
        session.completed_files.add(current_file.file_path)
        session.current_file_index += 1
        session.active_download_id = None
        
        logger.info(f"🎵 Playlist progress: {len(session.completed_files)}/{len(session.media_files)} files completed")
    
    def _award_croc_tokens(self, client_id: str, amount: float, reason: str):
        """Award CROC tokens directly to client by modifying balance"""
        # Get current balance
        balance = self.dino_economics.db.get_token_balance(client_id)
        if not balance:
            self.dino_economics.register_client(client_id)
            balance = self.dino_economics.db.get_token_balance(client_id)
        
        # Award CROC tokens
        balance.croc_balance += amount
        balance.total_earned += amount
        balance.last_updated = time.time()
        
        # Save updated balance
        self.dino_economics.db.save_token_balance(balance)
        
        # Record transaction
        self.dino_economics.db.record_token_transaction(
            client_id=client_id,
            token_type='CROC',
            amount=amount,
            transaction_type='earn',
            source_type='media_egging',
            source_id='playlist_competition',
            metadata={'reason': reason}
        )
        
        logger.info(f"💰 Awarded {amount} CROC to {client_id}: {reason}")
    
    def get_playlist_status(self, playlist_name: str) -> Dict:
        """Get status information for a playlist"""
        
        if playlist_name not in self.active_playlists:
            return {"error": "Playlist not found"}
        
        session = self.active_playlists[playlist_name]
        
        # Get current file info
        current_file = None
        if session.current_file_index < len(session.media_files):
            file_obj = session.media_files[session.current_file_index]
            current_file = {
                "name": file_obj.file_name,
                "size_mb": file_obj.file_size_mb,
                "type": "video" if file_obj.is_video else "audio",
                "mime_type": file_obj.mime_type
            }
        
        # Get active competition info
        active_competition = None
        if session.active_download_id:
            competitions = self.egging_system.get_active_competitions()
            active_competition = competitions.get(session.active_download_id)
        
        return {
            "playlist_name": playlist_name,
            "total_files": len(session.media_files),
            "completed_files": len(session.completed_files),
            "current_file_index": session.current_file_index,
            "current_file": current_file,
            "total_croc_awarded": session.total_croc_awarded,
            "is_complete": session.current_file_index >= len(session.media_files),
            "active_competition": active_competition,
            "recent_winners": session.winners_history[-5:] if session.winners_history else []
        }
    
    def get_client_media_rewards_stats(self, client_id: str) -> Dict:
        """Get media reward statistics for a specific client"""
        
        total_media_wins = 0
        total_croc_from_media = 0.0
        video_wins = 0
        audio_wins = 0
        
        # Check across all playlists
        for session in self.active_playlists.values():
            for winner_record in session.winners_history:
                if winner_record["winner_client_id"] == client_id:
                    total_media_wins += 1
                    total_croc_from_media += winner_record["croc_awarded"]
                    
                    # Find the corresponding media file
                    for media_file in session.media_files:
                        if media_file.file_name == winner_record["file_name"]:
                            if media_file.is_video:
                                video_wins += 1
                            elif media_file.is_audio:
                                audio_wins += 1
                            break
        
        # Get overall egging stats
        egging_stats = self.egging_system.get_client_egging_stats(client_id)
        
        return {
            "client_id": client_id,
            "media_specific_rewards": {
                "total_media_wins": total_media_wins,
                "total_croc_from_media": total_croc_from_media,
                "video_file_wins": video_wins,
                "audio_file_wins": audio_wins
            },
            "overall_egging_stats": egging_stats
        }
    
    def simulate_playlist_download(self, playlist_name: str, clients: List[str], 
                                 simulate_all_files: bool = False) -> Dict:
        """Simulate downloading files in a playlist with competing clients"""
        
        if playlist_name not in self.active_playlists:
            raise ValueError(f"Playlist '{playlist_name}' not found")
        
        session = self.active_playlists[playlist_name]
        simulation_results = []
        
        files_to_process = [session.current_file_index] if not simulate_all_files else range(len(session.media_files))
        
        for file_index in files_to_process:
            if file_index >= len(session.media_files):
                break
                
            session.current_file_index = file_index
            current_file = session.media_files[file_index]
            
            if current_file.file_path in session.completed_files:
                continue
            
            logger.info(f"🎬 Simulating download: {current_file.file_name}")
            
            # Start download with first client
            download_id = self.start_next_media_file_download(
                playlist_name, clients[0], 1000.0 + (file_index * 100)
            )
            
            # Add other clients to competition
            for i, client in enumerate(clients[1:], 1):
                self.add_client_to_current_download(
                    playlist_name, client, 800.0 + (i * 150)
                )
            
            # Simulate download progress
            for progress in [25, 50, 75, 100]:
                self.update_download_progress(playlist_name, progress)
                time.sleep(0.01)  # Small delay
            
            # Get results for this file
            if session.winners_history:
                last_winner = session.winners_history[-1]
                simulation_results.append(last_winner)
        
        return {
            "playlist_name": playlist_name,
            "simulated_files": len(simulation_results),
            "total_croc_awarded": sum(r["croc_awarded"] for r in simulation_results),
            "results": simulation_results
        }


# Example usage and testing
if __name__ == "__main__":
    print("🎬 Testing Playlist Media Egging Rewards System")
    print("=" * 60)
    
    # Initialize the system
    media_egging = PlaylistMediaEggingRewards()
    
    # Create a sample directory structure for testing
    import tempfile
    import shutil
    
    test_dir = tempfile.mkdtemp()
    
    # Create some fake media files
    test_files = [
        "Movie1.mp4", "Episode1.mkv", "Song1.mp3", 
        "Movie2.avi", "Podcast.m4a", "Series_S01E01.webm"
    ]
    
    for file_name in test_files:
        file_path = os.path.join(test_dir, file_name)
        with open(file_path, 'w') as f:
            f.write("fake media content")  # Create dummy files
    
    try:
        # Create playlist from test directory
        playlist = media_egging.create_playlist_from_directory(test_dir, "Test Playlist")
        
        print(f"📁 Created playlist with {len(playlist.media_files)} media files:")
        for i, media_file in enumerate(playlist.media_files):
            file_type = "🎬" if media_file.is_video else "🎵"
            print(f"   {i+1}. {file_type} {media_file.file_name} ({media_file.file_size_mb:.3f} MB)")
        
        # Simulate playlist downloads with competing clients
        test_clients = ["alice", "bob", "charlie", "diana"]
        
        print(f"\n🏁 Simulating downloads with {len(test_clients)} competing clients...")
        
        results = media_egging.simulate_playlist_download("Test Playlist", test_clients, True)
        
        print(f"\n🏆 Simulation Results:")
        print(f"   Files processed: {results['simulated_files']}")
        print(f"   Total CROC awarded: {results['total_croc_awarded']}")
        
        print(f"\n🎖️ Winners by file:")
        for result in results["results"]:
            file_type = "🎬" if any(ext in result["file_name"].lower() for ext in ['.mp4', '.mkv', '.avi', '.webm']) else "🎵"
            print(f"   {file_type} {result['file_name']}: {result['winner_client_id']} won {result['croc_awarded']} CROC")
        
        # Show client stats
        print(f"\n📊 Client Media Reward Statistics:")
        for client in test_clients:
            stats = media_egging.get_client_media_rewards_stats(client)
            media_stats = stats["media_specific_rewards"]
            print(f"   {client}: {media_stats['total_media_wins']} wins, {media_stats['total_croc_from_media']:.1f} CROC")
            print(f"     Videos: {media_stats['video_file_wins']}, Audio: {media_stats['audio_file_wins']}")
        
    finally:
        # Clean up test directory
        shutil.rmtree(test_dir)
        
    print(f"\n✅ Playlist Media Egging Rewards system test complete!")