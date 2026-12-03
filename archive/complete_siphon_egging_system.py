#!/usr/bin/env python3
"""
Complete Siphon-Powered Egging System
Integrates siphon-powered downloads with competitive egging rewards
Server only runs downloads from client-siphoned cracked eggs + awards CROC to last egg crackers
"""

import time
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass
import threading

from siphon_powered_download_server import SiphonPoweredDownloadServer, CrackedEgg
from playlist_media_egging_rewards import PlaylistMediaEggingRewards
from dino_croc_economics import DinoEconomicsEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class IntegratedDownloadSession:
    """Represents a download powered by siphoned eggs with competitive egging rewards"""
    download_id: str
    client_id: str
    file_name: str
    file_size_mb: float
    playlist_name: Optional[str]
    
    # Siphon power requirements
    eggs_required: int
    eggs_consumed: List[str]  # IDs of consumed eggs
    siphon_power_used: float
    
    # Competitive egging info
    egging_session_active: bool
    competing_clients: List[str]
    last_egg_cracked_client: Optional[str]
    
    # Status
    is_active: bool
    started_at: float
    completed_at: Optional[float] = None


class CompleteSiphonEggingSystem:
    """Complete system that powers downloads from siphoned eggs and rewards competitive egging"""
    
    def __init__(self, 
                 dino_db_path: str = "dino_economics.db",
                 egging_db_path: str = "competitive_egging.db"):
        
        # Initialize core systems
        self.siphon_server = SiphonPoweredDownloadServer()
        self.media_egging = PlaylistMediaEggingRewards(dino_db_path, egging_db_path)
        self.dino_economics = DinoEconomicsEngine(dino_db_path)
        
        # Integrated session tracking
        self.integrated_sessions: Dict[str, IntegratedDownloadSession] = {}
        
        # System configuration
        self.require_eggs_for_all_downloads = True  # All downloads need siphoned eggs
        self.egging_competition_threshold_mb = 50   # Files >50MB trigger egging competition
        
        logger.info("🥚⚡ Complete Siphon-Egging System initialized")
    
    def register_siphoning_client(self, client_id: str, siphon_kbps: float):
        """Register client for both siphoning and potential egging competition"""
        
        # Register with siphon server (generates cracked eggs)
        self.siphon_server.register_client_siphon(client_id, siphon_kbps)
        
        # Register with economics engine
        self.dino_economics.register_client(client_id)
        
        logger.info(f"🔌 Client {client_id} registered for siphoning ({siphon_kbps} kbps) and egging")
    
    def request_integrated_download(self, client_id: str, file_name: str, file_size_mb: float, 
                                  torrent_hash: str, playlist_name: Optional[str] = None) -> str:
        """Request download that requires siphoned eggs and may trigger egging competition"""
        
        # Step 1: Check if server has enough siphoned egg power
        eggs_required = max(
            int(file_size_mb * self.siphon_server.power_per_mb_download / self.siphon_server.egg_power_per_crack),
            self.siphon_server.min_eggs_for_download
        )
        
        available_eggs = len([egg for egg in self.siphon_server.cracked_egg_pool if not egg.is_consumed])
        
        if available_eggs < eggs_required:
            logger.warning(f"❌ Insufficient siphoned eggs for {file_name}: need {eggs_required}, have {available_eggs}")
            return None
        
        # Step 2: Start the siphon-powered download
        siphon_request_id = self.siphon_server.request_download(
            client_id, file_name, file_size_mb, torrent_hash
        )
        
        # Step 3: Check if file qualifies for competitive egging
        egging_session_active = file_size_mb >= self.egging_competition_threshold_mb
        competing_clients = []
        
        if egging_session_active and playlist_name:
            # Start competitive egging session
            try:
                egging_download_id = self.media_egging.start_next_media_file_download(
                    playlist_name, client_id, self._get_client_siphon_power(client_id)
                )
                logger.info(f"🥚 Started competitive egging for {file_name} (playlist: {playlist_name})")
                competing_clients = [client_id]  # Initial competitor
            except Exception as e:
                logger.warning(f"Could not start egging competition: {e}")
                egging_session_active = False
        
        # Step 4: Create integrated session
        integrated_session = IntegratedDownloadSession(
            download_id=siphon_request_id,
            client_id=client_id,
            file_name=file_name,
            file_size_mb=file_size_mb,
            playlist_name=playlist_name,
            eggs_required=eggs_required,
            eggs_consumed=[],  # Will be populated as eggs are consumed
            siphon_power_used=0.0,
            egging_session_active=egging_session_active,
            competing_clients=competing_clients,
            last_egg_cracked_client=None,
            is_active=True,
            started_at=time.time()
        )
        
        self.integrated_sessions[siphon_request_id] = integrated_session
        
        logger.info(f"🚀 Integrated download started: {file_name}")
        logger.info(f"   🥚 Requires {eggs_required} siphoned eggs")
        logger.info(f"   🏆 Egging competition: {'Yes' if egging_session_active else 'No'}")
        
        return siphon_request_id
    
    def add_client_to_egging_competition(self, download_id: str, client_id: str):
        """Add another client to the competitive egging for an active download"""
        
        if download_id not in self.integrated_sessions:
            logger.warning(f"Download {download_id} not found")
            return False
        
        session = self.integrated_sessions[download_id]
        
        if not session.egging_session_active or not session.playlist_name:
            logger.warning(f"No active egging competition for {download_id}")
            return False
        
        # Register client for siphoning if not already done
        if client_id not in [s.client_id for s in self.siphon_server.client_siphon_states.values()]:
            logger.info(f"Auto-registering {client_id} for siphoning")
            self.register_siphoning_client(client_id, 1000.0)  # Default siphon power
        
        # Add to egging competition
        try:
            self.media_egging.add_client_to_current_download(
                session.playlist_name, client_id, self._get_client_siphon_power(client_id)
            )
            
            session.competing_clients.append(client_id)
            logger.info(f"🥚 Added {client_id} to egging competition for {session.file_name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to add {client_id} to egging competition: {e}")
            return False
    
    def update_download_progress(self, download_id: str, progress_percentage: float):
        """Update progress for both siphoned download and egging competition"""
        
        if download_id not in self.integrated_sessions:
            return
        
        session = self.integrated_sessions[download_id]
        
        # Update egging competition if active
        if session.egging_session_active and session.playlist_name:
            self.media_egging.update_download_progress(session.playlist_name, progress_percentage)
            
            # Check if any eggs cracked and update last cracker
            if session.playlist_name in self.media_egging.active_playlists:
                playlist_session = self.media_egging.active_playlists[session.playlist_name]
                if playlist_session.active_download_id:
                    egging_session = self.media_egging.egging_system.active_downloads.get(playlist_session.active_download_id)
                    if egging_session and egging_session.last_egg_cracked:
                        # Find which client cracked the last egg
                        for egg in egging_session.active_eggs.values():
                            if egg.egg_id == egging_session.last_egg_cracked:
                                session.last_egg_cracked_client = egg.client_id
                                break
        
        # Complete download if at 100%
        if progress_percentage >= 100:
            self.complete_integrated_download(download_id)
    
    def complete_integrated_download(self, download_id: str):
        """Complete both the siphoned download and award egging rewards"""
        
        if download_id not in self.integrated_sessions:
            return
        
        session = self.integrated_sessions[download_id]
        session.completed_at = time.time()
        session.is_active = False
        
        logger.info(f"🏁 Completing integrated download: {session.file_name}")
        
        # Complete the siphon-powered download
        self.siphon_server.complete_download(download_id)
        
        # Complete egging competition and award CROC if applicable
        if session.egging_session_active and session.playlist_name:
            try:
                # This will automatically award CROC to the last egg cracker
                result = self.media_egging.complete_download_with_rewards(session.playlist_name)
                
                if result.get("winner"):
                    session.last_egg_cracked_client = result["winner"]
                    
                    logger.info(f"🏆 Egging competition winner: {result['winner']}")
                    logger.info(f"💰 CROC reward: {result['reward_amount']} {result['reward_type']}")
                    
            except Exception as e:
                logger.error(f"Failed to complete egging competition: {e}")
        
        # Track consumed eggs from siphon power
        if download_id in self.siphon_server.active_downloads:
            active_download = self.siphon_server.active_downloads[download_id]
            session.eggs_consumed = active_download.eggs_assigned
            
            # Calculate total siphon power used
            for egg_id in session.eggs_consumed:
                for consumed_egg in self.siphon_server.consumed_eggs:
                    if consumed_egg.egg_id == egg_id:
                        session.siphon_power_used += consumed_egg.power_units
        
        logger.info(f"✅ Integrated download completed: {session.file_name}")
        logger.info(f"   🥚 Consumed {len(session.eggs_consumed)} siphoned eggs")
        logger.info(f"   ⚡ Siphon power used: {session.siphon_power_used:.1f} units")
        logger.info(f"   🏆 Egging winner: {session.last_egg_cracked_client or 'None'}")
    
    def create_playlist_and_start_competition(self, playlist_directory: str, playlist_name: str) -> Dict:
        """Create a playlist and prepare it for integrated siphon+egging downloads"""
        
        try:
            playlist = self.media_egging.create_playlist_from_directory(playlist_directory, playlist_name)
            
            return {
                "success": True,
                "playlist_name": playlist_name,
                "total_files": len(playlist.media_files),
                "media_files": [
                    {
                        "name": f.file_name,
                        "size_mb": f.file_size_mb,
                        "type": "video" if f.is_video else "audio"
                    }
                    for f in playlist.media_files
                ]
            }
            
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def get_system_status(self) -> Dict:
        """Get comprehensive status of the integrated system"""
        
        siphon_status = self.siphon_server.get_server_status()
        
        active_sessions = [s for s in self.integrated_sessions.values() if s.is_active]
        completed_sessions = [s for s in self.integrated_sessions.values() if not s.is_active]
        
        return {
            "siphon_server": {
                "cracked_eggs_available": siphon_status["egg_pool"]["total_cracked_eggs"],
                "total_power_available": siphon_status["egg_pool"]["total_power_available"],
                "active_siphoners": siphon_status["clients"]["active_siphoners"],
                "total_siphon_power": siphon_status["clients"]["total_siphon_power"]
            },
            "integrated_downloads": {
                "active_sessions": len(active_sessions),
                "completed_sessions": len(completed_sessions),
                "sessions_with_egging": len([s for s in active_sessions if s.egging_session_active]),
                "total_eggs_consumed": sum(len(s.eggs_consumed) for s in completed_sessions)
            },
            "egging_competitions": {
                "active_playlists": len(self.media_egging.active_playlists),
                "total_croc_awarded": sum(
                    session.total_croc_awarded 
                    for session in self.media_egging.active_playlists.values()
                )
            },
            "statistics": siphon_status["statistics"]
        }
    
    def _get_client_siphon_power(self, client_id: str) -> float:
        """Get client's current siphon power"""
        if client_id in self.siphon_server.client_siphon_states:
            return self.siphon_server.client_siphon_states[client_id].current_siphon_kbps
        return 1000.0  # Default fallback


# Demo of the complete integrated system
if __name__ == "__main__":
    print("🥚⚡ Complete Siphon-Powered Egging System Demo")
    print("=" * 70)
    
    # Initialize complete system
    system = CompleteSiphonEggingSystem()
    
    # Create a demo playlist
    import tempfile
    import shutil
    import os
    
    demo_dir = tempfile.mkdtemp(prefix="integrated_demo_")
    
    # Create sample media files
    demo_files = [
        ("Movie_BlockBuster.mp4", 1200),     # Large file - triggers egging
        ("Episode_Series.mkv", 800),         # Large file - triggers egging  
        ("Song_Hit.mp3", 8),                 # Small file - no egging
        ("Documentary.webm", 400),           # Medium file - triggers egging
    ]
    
    for file_name, size_mb in demo_files:
        file_path = os.path.join(demo_dir, file_name)
        with open(file_path, 'wb') as f:
            f.write(b'0' * (size_mb * 1024))  # Dummy content
    
    try:
        # Create playlist
        playlist_result = system.create_playlist_and_start_competition(demo_dir, "Integrated Demo Playlist")
        print(f"📁 Created playlist: {playlist_result['playlist_name']}")
        print(f"   Files: {playlist_result['total_files']}")
        
        # Register siphoning clients
        clients = [
            {"id": "alice", "siphon_kbps": 1800},
            {"id": "bob", "siphon_kbps": 1200},
            {"id": "charlie", "siphon_kbps": 2500},
            {"id": "diana", "siphon_kbps": 1000}
        ]
        
        print(f"\n📡 Registering siphoning clients:")
        for client in clients:
            system.register_siphoning_client(client["id"], client["siphon_kbps"])
            print(f"   • {client['id']}: {client['siphon_kbps']} kbps")
        
        print(f"\n⏳ Waiting for siphoned eggs to accumulate...")
        time.sleep(8)  # Let eggs generate
        
        # Request integrated downloads
        print(f"\n🚀 Requesting integrated downloads:")
        download_requests = []
        
        for i, (file_name, size_mb) in enumerate(demo_files):
            client = clients[i % len(clients)]
            
            download_id = system.request_integrated_download(
                client["id"], file_name, size_mb, f"hash_{file_name}", "Integrated Demo Playlist"
            )
            
            if download_id:
                download_requests.append((download_id, client["id"], file_name))
                print(f"   ✅ {client['id']}: {file_name} ({size_mb} MB)")
                
                # Add other clients to egging competition for large files
                if size_mb >= system.egging_competition_threshold_mb:
                    for other_client in clients:
                        if other_client["id"] != client["id"]:
                            system.add_client_to_egging_competition(download_id, other_client["id"])
                    
            else:
                print(f"   ❌ {client['id']}: {file_name} - insufficient siphoned eggs")
        
        # Simulate download progress
        print(f"\n📊 Simulating download progress...")
        for progress in [25, 50, 75, 100]:
            print(f"   Progress: {progress}%")
            
            for download_id, client_id, file_name in download_requests:
                system.update_download_progress(download_id, progress)
            
            time.sleep(2)
        
        # Let system process completions
        time.sleep(5)
        
        # Show final system status
        print(f"\n📈 Final System Status:")
        status = system.get_system_status()
        
        print(f"   🥚 Cracked eggs available: {status['siphon_server']['cracked_eggs_available']}")
        print(f"   ⚡ Total power available: {status['siphon_server']['total_power_available']:.1f}")
        print(f"   🚀 Completed downloads: {status['integrated_downloads']['completed_sessions']}")
        print(f"   🏆 Downloads with egging: {status['integrated_downloads']['sessions_with_egging']}")
        print(f"   💰 Total CROC awarded: {status['egging_competitions']['total_croc_awarded']:.1f}")
        
        print(f"\n🏁 Session Details:")
        for session_id, session in system.integrated_sessions.items():
            if not session.is_active:
                print(f"   {session.file_name}:")
                print(f"     🥚 Eggs consumed: {len(session.eggs_consumed)}")
                print(f"     ⚡ Siphon power used: {session.siphon_power_used:.1f}")
                print(f"     🏆 Egging winner: {session.last_egg_cracked_client or 'None'}")
        
    finally:
        # Clean up
        shutil.rmtree(demo_dir)
        system.siphon_server.shutdown()
        
    print(f"\n✅ Complete demo finished!")
    print(f"🎯 Key achievement: Downloads powered entirely by client siphoned eggs")
    print(f"🏆 Plus: CROC rewards for competitive egging on media files!")