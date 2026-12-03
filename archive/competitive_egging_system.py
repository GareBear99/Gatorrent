#!/usr/bin/env python3
"""
Competitive Egging System
Last egg cracked on download/torrent completion wins CROC/DINO reward
"""

import time
import random
import hashlib
import json
import uuid
import sqlite3
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class ActiveEgg:
    """Represents an active egg processing a download"""
    egg_id: str
    client_id: str
    download_id: str
    siphon_power_kbps: float  # Siphoned bandwidth powering this egg
    processing_speed: float   # How fast this egg processes (based on siphon power)
    crack_probability: float  # Probability this egg will crack per processing cycle
    created_at: float
    last_processed: float
    total_processing_time: float = 0.0
    is_cracked: bool = False
    crack_timestamp: Optional[float] = None


@dataclass
class DownloadSession:
    """Represents an active download with competing eggs"""
    download_id: str
    torrent_hash: str
    torrent_name: str
    download_size_mb: float
    progress_percentage: float
    active_eggs: Dict[str, ActiveEgg]  # egg_id -> ActiveEgg
    last_egg_cracked: Optional[str] = None  # egg_id of last cracked egg
    last_crack_timestamp: Optional[float] = None
    session_start: float = 0.0
    is_completed: bool = False


class CompetitiveEggingSystem:
    """Manages competitive egg cracking during downloads"""
    
    def __init__(self, db_path: str = "competitive_egging.db"):
        self.db_path = db_path
        self.active_downloads: Dict[str, DownloadSession] = {}  # download_id -> DownloadSession
        self.init_database()
        
        # Egging parameters
        self.base_processing_speed = 0.1  # Base processing cycles per second
        self.siphon_speed_multiplier = 0.0001  # kbps -> processing speed conversion
        self.base_crack_probability = 0.05  # 5% base chance to crack per cycle
        self.min_eggs_for_competition = 2  # Minimum eggs needed for competition
        
        # Reward probabilities
        self.croc_probability = 0.6  # 60% chance for CROC
        self.dino_probability = 0.4  # 40% chance for DINO
        
        logger.info("Competitive Egging System initialized")
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Download sessions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS download_sessions (
                download_id TEXT PRIMARY KEY,
                torrent_hash TEXT,
                torrent_name TEXT,
                download_size_mb REAL,
                session_start INTEGER,
                session_end INTEGER,
                last_egg_cracked TEXT,
                last_crack_timestamp INTEGER,
                winner_client_id TEXT,
                winner_reward_type TEXT,
                winner_reward_amount REAL,
                total_eggs_participated INTEGER,
                total_cracks INTEGER
            )
        """)
        
        # Egg cracking events table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS egg_crack_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                download_id TEXT,
                egg_id TEXT,
                client_id TEXT,
                crack_timestamp INTEGER,
                siphon_power_kbps REAL,
                processing_time_seconds REAL,
                was_winning_crack BOOLEAN,
                reward_type TEXT,
                reward_amount REAL
            )
        """)
        
        # Active eggs tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS active_eggs_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                download_id TEXT,
                egg_id TEXT,
                client_id TEXT,
                siphon_power_kbps REAL,
                processing_speed REAL,
                crack_probability REAL,
                created_at INTEGER,
                total_processing_time REAL
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("Competitive egging database initialized")
    
    def join_download_competition(self, client_id: str, download_id: str, torrent_hash: str, 
                                torrent_name: str, download_size_mb: float, siphon_power_kbps: float) -> str:
        """Join a download competition with an egg"""
        
        # Create download session if it doesn't exist
        if download_id not in self.active_downloads:
            self.active_downloads[download_id] = DownloadSession(
                download_id=download_id,
                torrent_hash=torrent_hash,
                torrent_name=torrent_name,
                download_size_mb=download_size_mb,
                progress_percentage=0.0,
                active_eggs={},
                session_start=time.time()
            )
        
        download_session = self.active_downloads[download_id]
        
        # Create a new egg for this client
        egg_id = f"egg_{client_id}_{download_id}_{int(time.time())}"
        
        # Calculate processing speed based on siphoned bandwidth
        processing_speed = self.base_processing_speed + (siphon_power_kbps * self.siphon_speed_multiplier)
        
        # Higher siphon power = higher crack probability
        crack_probability = min(self.base_crack_probability + (siphon_power_kbps / 10000), 0.5)  # Max 50%
        
        new_egg = ActiveEgg(
            egg_id=egg_id,
            client_id=client_id,
            download_id=download_id,
            siphon_power_kbps=siphon_power_kbps,
            processing_speed=processing_speed,
            crack_probability=crack_probability,
            created_at=time.time(),
            last_processed=time.time()
        )
        
        download_session.active_eggs[egg_id] = new_egg
        
        # Log the active egg
        self._log_active_egg(new_egg)
        
        logger.info(f"🥚 Client {client_id} joined download competition '{torrent_name}' with egg {egg_id[:8]}... (siphon: {siphon_power_kbps:.1f} kbps)")
        
        return egg_id
    
    def process_download_progress(self, download_id: str, progress_percentage: float):
        """Process egg cracking as download progresses"""
        if download_id not in self.active_downloads:
            return
        
        download_session = self.active_downloads[download_id]
        download_session.progress_percentage = progress_percentage
        
        current_time = time.time()
        
        # Process each active egg
        for egg_id, egg in download_session.active_eggs.items():
            if egg.is_cracked:
                continue
            
            # Calculate time since last processing
            time_delta = current_time - egg.last_processed
            egg.total_processing_time += time_delta
            egg.last_processed = current_time
            
            # Calculate crack attempts based on processing speed
            crack_attempts = int(time_delta * egg.processing_speed)
            
            # Try to crack the egg
            for _ in range(crack_attempts):
                if random.random() < egg.crack_probability:
                    # Egg cracked!
                    egg.is_cracked = True
                    egg.crack_timestamp = current_time
                    
                    # This becomes the new "last egg cracked"
                    download_session.last_egg_cracked = egg_id
                    download_session.last_crack_timestamp = current_time
                    
                    # Log the crack event
                    self._log_crack_event(egg, False)  # Not yet determined if winning
                    
                    logger.info(f"🥚💥 Egg {egg_id[:8]}... cracked for client {egg.client_id} (siphon: {egg.siphon_power_kbps:.1f} kbps, processing time: {egg.total_processing_time:.1f}s)")
                    break
    
    def complete_download(self, download_id: str) -> Dict:
        """Complete download and award winner"""
        if download_id not in self.active_downloads:
            return {"error": "Download session not found"}
        
        download_session = self.active_downloads[download_id]
        download_session.is_completed = True
        
        # Determine the winner (last egg cracked)
        winner_result = {"winner": None, "reward": None}
        
        if download_session.last_egg_cracked:
            winning_egg = download_session.active_eggs[download_session.last_egg_cracked]
            winner_client_id = winning_egg.client_id
            
            # Determine reward (CROC or DINO)
            if random.random() < self.croc_probability:
                reward_type = "CROC"
                reward_amount = 1.0  # 1 CROC
            else:
                reward_type = "DINO" 
                reward_amount = 0.5  # 0.5 DINO
            
            winner_result = {
                "winner": winner_client_id,
                "winning_egg_id": download_session.last_egg_cracked,
                "reward_type": reward_type,
                "reward_amount": reward_amount,
                "total_participants": len(download_session.active_eggs),
                "winning_siphon_power": winning_egg.siphon_power_kbps,
                "winning_processing_time": winning_egg.total_processing_time
            }
            
            # Update the winning crack event in database
            self._update_winning_crack_event(winning_egg, reward_type, reward_amount)
            
            logger.info(f"🏆 Download '{download_session.torrent_name}' completed! Winner: {winner_client_id} ({reward_amount} {reward_type}) - Last egg cracked: {download_session.last_egg_cracked[:8]}...")
        
        else:
            logger.info(f"📥 Download '{download_session.torrent_name}' completed with no egg cracks")
        
        # Save session to database
        self._save_download_session(download_session, winner_result)
        
        # Clean up active download
        del self.active_downloads[download_id]
        
        return winner_result
    
    def get_active_competitions(self) -> Dict:
        """Get information about active download competitions"""
        competitions = {}
        
        for download_id, session in self.active_downloads.items():
            competitions[download_id] = {
                "torrent_name": session.torrent_name,
                "download_size_mb": session.download_size_mb,
                "progress_percentage": session.progress_percentage,
                "active_eggs": len(session.active_eggs),
                "total_cracks": len([egg for egg in session.active_eggs.values() if egg.is_cracked]),
                "last_egg_cracked": session.last_egg_cracked,
                "participants": [
                    {
                        "client_id": egg.client_id,
                        "egg_id": egg.egg_id[:8] + "...",
                        "siphon_power_kbps": egg.siphon_power_kbps,
                        "is_cracked": egg.is_cracked,
                        "processing_time": egg.total_processing_time
                    }
                    for egg in session.active_eggs.values()
                ]
            }
        
        return competitions
    
    def _log_active_egg(self, egg: ActiveEgg):
        """Log active egg to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO active_eggs_log 
            (download_id, egg_id, client_id, siphon_power_kbps, processing_speed, 
             crack_probability, created_at, total_processing_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            egg.download_id, egg.egg_id, egg.client_id, egg.siphon_power_kbps,
            egg.processing_speed, egg.crack_probability, int(egg.created_at), 
            egg.total_processing_time
        ))
        
        conn.commit()
        conn.close()
    
    def _log_crack_event(self, egg: ActiveEgg, was_winning_crack: bool, 
                        reward_type: str = None, reward_amount: float = None):
        """Log egg crack event to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO egg_crack_events 
            (download_id, egg_id, client_id, crack_timestamp, siphon_power_kbps, 
             processing_time_seconds, was_winning_crack, reward_type, reward_amount)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            egg.download_id, egg.egg_id, egg.client_id, int(egg.crack_timestamp or time.time()),
            egg.siphon_power_kbps, egg.total_processing_time, was_winning_crack,
            reward_type, reward_amount
        ))
        
        conn.commit()
        conn.close()
    
    def _update_winning_crack_event(self, winning_egg: ActiveEgg, reward_type: str, reward_amount: float):
        """Update the winning crack event with reward information"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE egg_crack_events 
            SET was_winning_crack = ?, reward_type = ?, reward_amount = ?
            WHERE egg_id = ? AND download_id = ?
        """, (True, reward_type, reward_amount, winning_egg.egg_id, winning_egg.download_id))
        
        conn.commit()
        conn.close()
    
    def _save_download_session(self, session: DownloadSession, winner_result: Dict):
        """Save completed download session to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        total_cracks = len([egg for egg in session.active_eggs.values() if egg.is_cracked])
        
        cursor.execute("""
            INSERT OR REPLACE INTO download_sessions 
            (download_id, torrent_hash, torrent_name, download_size_mb, session_start, 
             session_end, last_egg_cracked, last_crack_timestamp, winner_client_id, 
             winner_reward_type, winner_reward_amount, total_eggs_participated, total_cracks)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            session.download_id, session.torrent_hash, session.torrent_name, session.download_size_mb,
            int(session.session_start), int(time.time()), session.last_egg_cracked,
            int(session.last_crack_timestamp or 0), winner_result.get("winner"),
            winner_result.get("reward_type"), winner_result.get("reward_amount"),
            len(session.active_eggs), total_cracks
        ))
        
        conn.commit()
        conn.close()
    
    def get_client_egging_stats(self, client_id: str) -> Dict:
        """Get egging statistics for a specific client"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get wins
        cursor.execute("""
            SELECT COUNT(*) as wins, SUM(winner_reward_amount) as total_rewards,
                   winner_reward_type, COUNT(*) as count
            FROM download_sessions 
            WHERE winner_client_id = ?
            GROUP BY winner_reward_type
        """, (client_id,))
        
        wins_data = cursor.fetchall()
        
        # Get total participations
        cursor.execute("""
            SELECT COUNT(DISTINCT download_id) as total_competitions
            FROM active_eggs_log 
            WHERE client_id = ?
        """, (client_id,))
        
        total_competitions = cursor.fetchone()["total_competitions"]
        
        # Get total cracks
        cursor.execute("""
            SELECT COUNT(*) as total_cracks
            FROM egg_crack_events 
            WHERE client_id = ?
        """, (client_id,))
        
        total_cracks = cursor.fetchone()["total_cracks"]
        
        conn.close()
        
        # Process wins data
        croc_wins = 0
        dino_wins = 0
        total_rewards = 0
        
        for win in wins_data:
            if win["winner_reward_type"] == "CROC":
                croc_wins += win["count"]
            elif win["winner_reward_type"] == "DINO":
                dino_wins += win["count"]
            total_rewards += win["total_rewards"] or 0
        
        total_wins = croc_wins + dino_wins
        win_rate = (total_wins / max(total_competitions, 1)) * 100
        
        return {
            "client_id": client_id,
            "total_competitions": total_competitions,
            "total_wins": total_wins,
            "croc_wins": croc_wins,
            "dino_wins": dino_wins,
            "total_cracks": total_cracks,
            "win_rate_percentage": win_rate,
            "total_rewards_value": total_rewards
        }


# Example usage and testing
if __name__ == "__main__":
    print("🥚 Testing Competitive Egging System")
    print("=" * 50)
    
    # Initialize the system
    egging_system = CompetitiveEggingSystem()
    
    # Simulate a download with multiple competing eggs
    download_id = "test_download_001"
    torrent_name = "Big Movie File"
    
    # Multiple clients join the competition
    clients = [
        {"id": "client_a", "siphon_kbps": 1200},
        {"id": "client_b", "siphon_kbps": 800},
        {"id": "client_c", "siphon_kbps": 1500},
        {"id": "client_d", "siphon_kbps": 600}
    ]
    
    print(f"🏁 Starting competition for '{torrent_name}'...")
    
    for client in clients:
        egg_id = egging_system.join_download_competition(
            client["id"], download_id, "hash123", torrent_name, 1000.0, client["siphon_kbps"]
        )
    
    # Simulate download progress
    for progress in [25, 50, 75, 90, 100]:
        print(f"📊 Download progress: {progress}%")
        egging_system.process_download_progress(download_id, progress)
        time.sleep(0.1)  # Small delay for processing
    
    # Complete the download
    winner_result = egging_system.complete_download(download_id)
    
    print(f"\n🏆 Competition Results:")
    if winner_result.get("winner"):
        print(f"   Winner: {winner_result['winner']}")
        print(f"   Reward: {winner_result['reward_amount']} {winner_result['reward_type']}")
        print(f"   Winning siphon power: {winner_result['winning_siphon_power']:.1f} kbps")
        print(f"   Total participants: {winner_result['total_participants']}")
    else:
        print("   No eggs cracked during this download")
    
    # Show client stats
    for client in clients:
        stats = egging_system.get_client_egging_stats(client["id"])
        print(f"\n📊 Stats for {client['id']}: {stats['total_wins']} wins / {stats['total_competitions']} competitions ({stats['win_rate_percentage']:.1f}% win rate)")