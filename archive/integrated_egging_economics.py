#!/usr/bin/env python3
"""
Integrated Egging Economics
Connects competitive egging system with DINO-CROC economics and bandwidth siphoning
"""

import logging
import time
from typing import Dict, Optional

from competitive_egging_system import CompetitiveEggingSystem, ActiveEgg
from dino_croc_economics import DinoEconomicsEngine
from enhanced_siphon_tracking import EnhancedSiphonTracker
from bandwidth_contribution import BandwidthContribution

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class IntegratedEggingEconomics:
    """Integrates competitive egging with DINO-CROC economics and bandwidth tracking"""
    
    def __init__(self, dino_db_path: str = "dino_economics.db", 
                 egging_db_path: str = "competitive_egging.db"):
        
        # Initialize core systems
        self.egging_system = CompetitiveEggingSystem(egging_db_path)
        self.dino_economics = DinoEconomicsEngine(dino_db_path)
        self.siphon_tracker = EnhancedSiphonTracker()
        self.bandwidth_tracker = BandwidthContribution()
        
        # Server amplification settings
        self.server_amplification_enabled = True
        self.base_server_amplification = 1.2  # 20% base amplification
        self.max_server_amplification = 3.0   # Maximum 300% amplification
        
        logger.info("Integrated Egging Economics system initialized")
    
    def start_download_egging_session(self, client_id: str, torrent_hash: str, 
                                    torrent_name: str, download_size_mb: float) -> str:
        """Start a new download session with egg competition"""
        
        # Get client's current siphon rate
        client_siphon_kbps = self._get_client_siphon_power(client_id)
        
        # Apply server amplification if enabled
        if self.server_amplification_enabled:
            amplified_siphon_kbps = self._apply_server_amplification(client_siphon_kbps)
            logger.info(f"🔋 Server amplification: {client_siphon_kbps:.1f} kbps → {amplified_siphon_kbps:.1f} kbps")
        else:
            amplified_siphon_kbps = client_siphon_kbps
        
        # Generate unique download ID
        download_id = f"download_{int(time.time())}_{hash(torrent_hash) % 10000}"
        
        # Join the competitive egging system
        egg_id = self.egging_system.join_download_competition(
            client_id=client_id,
            download_id=download_id,
            torrent_hash=torrent_hash,
            torrent_name=torrent_name,
            download_size_mb=download_size_mb,
            siphon_power_kbps=amplified_siphon_kbps
        )
        
        # Log the session start in DINO economics
        self.dino_economics.log_transaction(
            client_id, "session_start", 0.0, 
            f"Started egging competition for {torrent_name}", 
            {"download_id": download_id, "egg_id": egg_id, "siphon_kbps": amplified_siphon_kbps}
        )
        
        logger.info(f"🥚 Started download egging session: {download_id} for client {client_id}")
        
        return download_id
    
    def update_download_progress(self, download_id: str, progress_percentage: float, 
                               current_siphon_kbps: Optional[float] = None):
        """Update download progress and process egg cracking"""
        
        # Process egg cracking based on progress
        self.egging_system.process_download_progress(download_id, progress_percentage)
        
        # Update siphon tracking if new rate provided
        if current_siphon_kbps is not None:
            # Find the download session and update egg siphon powers
            if download_id in self.egging_system.active_downloads:
                session = self.egging_system.active_downloads[download_id]
                
                for egg in session.active_eggs.values():
                    # Apply current siphon power to the egg
                    if self.server_amplification_enabled:
                        amplified_siphon = self._apply_server_amplification(current_siphon_kbps)
                    else:
                        amplified_siphon = current_siphon_kbps
                    
                    # Update egg processing parameters based on new siphon power
                    egg.siphon_power_kbps = amplified_siphon
                    egg.processing_speed = (self.egging_system.base_processing_speed + 
                                          (amplified_siphon * self.egging_system.siphon_speed_multiplier))
                    egg.crack_probability = min(
                        self.egging_system.base_crack_probability + (amplified_siphon / 10000), 
                        0.5
                    )
        
        logger.debug(f"📊 Updated download {download_id} progress: {progress_percentage}%")
    
    def complete_download_with_rewards(self, download_id: str) -> Dict:
        """Complete download and distribute CROC/DINO rewards through economics engine"""
        
        # Complete the egging competition
        egging_result = self.egging_system.complete_download(download_id)
        
        if not egging_result.get("winner"):
            logger.info(f"📥 Download {download_id} completed with no winner")
            return {"status": "completed", "winner": None, "reward": None}
        
        winner_client_id = egging_result["winner"]
        reward_type = egging_result["reward_type"]
        reward_amount = egging_result["reward_amount"]
        
        # Award tokens through DINO economics engine
        try:
            if reward_type == "CROC":
                # Award CROC tokens
                self.dino_economics.award_croc_tokens(
                    winner_client_id, reward_amount,
                    f"Competitive egging victory - last egg cracked in {download_id}"
                )
                
            elif reward_type == "DINO":
                # Award DINO tokens  
                self.dino_economics.award_dino_tokens(
                    winner_client_id, reward_amount,
                    f"Competitive egging victory - last egg cracked in {download_id}"
                )
            
            # Log the victory in DINO economics
            self.dino_economics.log_transaction(
                winner_client_id, "egging_victory", reward_amount,
                f"Won {reward_amount} {reward_type} - last egg cracked",
                {
                    "download_id": download_id,
                    "reward_type": reward_type,
                    "total_participants": egging_result["total_participants"],
                    "winning_siphon_power": egging_result["winning_siphon_power"],
                    "winning_egg_id": egging_result["winning_egg_id"]
                }
            )
            
            # Update bandwidth contribution stats
            self.bandwidth_tracker.log_siphon_contribution(
                winner_client_id, egging_result["winning_siphon_power"] / 1000  # Convert to Mbps
            )
            
            logger.info(f"🏆 Awarded {reward_amount} {reward_type} to {winner_client_id} for winning egging competition")
            
            return {
                "status": "completed",
                "winner": winner_client_id,
                "reward_type": reward_type,
                "reward_amount": reward_amount,
                "total_participants": egging_result["total_participants"],
                "winning_siphon_power": egging_result["winning_siphon_power"]
            }
            
        except Exception as e:
            logger.error(f"Failed to award {reward_type} tokens to {winner_client_id}: {e}")
            return {"status": "error", "message": str(e)}
    
    def get_integrated_client_stats(self, client_id: str) -> Dict:
        """Get comprehensive client statistics across all systems"""
        
        # Get egging stats
        egging_stats = self.egging_system.get_client_egging_stats(client_id)
        
        # Get DINO economics stats
        balances = self.dino_economics.get_client_balances(client_id)
        
        # Get current siphon power
        current_siphon_kbps = self._get_client_siphon_power(client_id)
        
        # Calculate amplified siphon power
        amplified_siphon_kbps = self._apply_server_amplification(current_siphon_kbps)
        
        return {
            "client_id": client_id,
            "token_balances": {
                "dino": balances.get("dino_balance", 0.0),
                "croc": balances.get("croc_balance", 0.0)
            },
            "siphon_power": {
                "current_kbps": current_siphon_kbps,
                "amplified_kbps": amplified_siphon_kbps,
                "amplification_factor": amplified_siphon_kbps / max(current_siphon_kbps, 1)
            },
            "egging_performance": {
                "total_competitions": egging_stats["total_competitions"],
                "total_wins": egging_stats["total_wins"],
                "croc_wins": egging_stats["croc_wins"],
                "dino_wins": egging_stats["dino_wins"],
                "win_rate_percentage": egging_stats["win_rate_percentage"],
                "total_cracks": egging_stats["total_cracks"]
            },
            "server_power_contribution": {
                "enabled": self.server_amplification_enabled,
                "base_amplification": self.base_server_amplification,
                "max_amplification": self.max_server_amplification
            }
        }
    
    def get_active_competitions_with_economics(self) -> Dict:
        """Get active competitions with economic data"""
        
        competitions = self.egging_system.get_active_competitions()
        
        # Enhance with economic data
        enhanced_competitions = {}
        
        for download_id, competition in competitions.items():
            enhanced_participants = []
            
            for participant in competition["participants"]:
                client_id = participant["client_id"]
                balances = self.dino_economics.get_client_balances(client_id)
                
                enhanced_participant = {
                    **participant,
                    "token_balances": {
                        "dino": balances.get("dino_balance", 0.0),
                        "croc": balances.get("croc_balance", 0.0)
                    }
                }
                enhanced_participants.append(enhanced_participant)
            
            enhanced_competitions[download_id] = {
                **competition,
                "participants": enhanced_participants
            }
        
        return enhanced_competitions
    
    def _get_client_siphon_power(self, client_id: str) -> float:
        """Get client's current siphon power in kbps"""
        try:
            # Try to get from siphon tracker first
            total_siphon_mbps = self.siphon_tracker.get_total_siphon_rate_mbps()
            total_siphon_kbps = self.siphon_tracker.get_total_siphon_rate_kbps()
            
            if total_siphon_kbps > 0:
                return total_siphon_kbps
            
            # Fallback to bandwidth tracker
            try:
                bandwidth_mbps = self.bandwidth_tracker.get_total_siphon_rate()
                return bandwidth_mbps * 1000  # Convert to kbps
            except:
                pass
            
            # Default fallback based on client activity
            return 500.0  # 500 kbps default
            
        except Exception as e:
            logger.warning(f"Could not get siphon power for {client_id}: {e}")
            return 500.0  # Default fallback
    
    def _apply_server_amplification(self, base_siphon_kbps: float) -> float:
        """Apply server-side amplification to siphon power"""
        if not self.server_amplification_enabled:
            return base_siphon_kbps
        
        # Calculate amplification based on total network activity
        try:
            total_network_siphon = self.bandwidth_tracker.get_total_siphon_rate() * 1000  # Convert to kbps
            
            # Higher network activity = higher amplification
            network_factor = min(total_network_siphon / 10000, 2.0)  # Scale factor based on network
            
            amplification = self.base_server_amplification + (network_factor * 0.5)
            amplification = min(amplification, self.max_server_amplification)
            
            return base_siphon_kbps * amplification
            
        except Exception as e:
            logger.warning(f"Server amplification calculation failed: {e}")
            return base_siphon_kbps * self.base_server_amplification
    
    def configure_server_amplification(self, enabled: bool, base_amplification: float = 1.2, 
                                     max_amplification: float = 3.0):
        """Configure server amplification settings"""
        self.server_amplification_enabled = enabled
        self.base_server_amplification = base_amplification
        self.max_server_amplification = max_amplification
        
        logger.info(f"🔋 Server amplification configured: enabled={enabled}, base={base_amplification}, max={max_amplification}")


# Example usage and integration testing
if __name__ == "__main__":
    print("🚀 Testing Integrated Egging Economics")
    print("=" * 60)
    
    # Initialize integrated system
    integrated_system = IntegratedEggingEconomics()
    
    # Test clients
    test_clients = ["client_alpha", "client_beta", "client_gamma"]
    
    # Start a download competition
    download_id = integrated_system.start_download_egging_session(
        "client_alpha", "abc123hash", "Test Movie.mkv", 2500.0
    )
    
    # Add more clients to the competition
    for client in test_clients[1:]:
        integrated_system.start_download_egging_session(
            client, "abc123hash", "Test Movie.mkv", 2500.0
        )
    
    # Simulate download progress
    for progress in [10, 25, 50, 75, 90, 100]:
        print(f"📊 Simulating download progress: {progress}%")
        integrated_system.update_download_progress(download_id, progress)
        time.sleep(0.1)
    
    # Complete the download
    result = integrated_system.complete_download_with_rewards(download_id)
    
    print(f"\n🏁 Download completion result:")
    print(f"   Status: {result['status']}")
    if result.get('winner'):
        print(f"   Winner: {result['winner']}")
        print(f"   Reward: {result['reward_amount']} {result['reward_type']}")
        print(f"   Participants: {result['total_participants']}")
    
    # Show integrated stats for all clients
    print(f"\n📈 Integrated Client Statistics:")
    for client in test_clients:
        stats = integrated_system.get_integrated_client_stats(client)
        print(f"\n   {client}:")
        print(f"     DINO: {stats['token_balances']['dino']:.4f}")
        print(f"     CROC: {stats['token_balances']['croc']:.4f}")
        print(f"     Siphon: {stats['siphon_power']['current_kbps']:.1f} kbps → {stats['siphon_power']['amplified_kbps']:.1f} kbps")
        print(f"     Egging wins: {stats['egging_performance']['total_wins']}/{stats['egging_performance']['total_competitions']}")