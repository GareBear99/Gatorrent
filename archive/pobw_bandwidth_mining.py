#!/usr/bin/env python3
"""
POBW (Proof of Bandwidth Work) Mining System
Revolutionary bandwidth-based mining mechanism with continuous server contribution
"""

import time
import threading
import logging
import psutil
import requests
import json
import hashlib
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class POBWMiningStats:
    """POBW mining statistics and rewards tracking"""
    client_id: str
    total_bandwidth_contributed_mb: float
    mining_sessions_completed: int
    dinos_mined: int
    crocs_mined: int
    gat_rewards: float
    halving_epoch: int
    current_difficulty: float
    mining_rate_kbps: float
    vps_contribution_percentage: float
    egg_power_contributed: float
    last_mining_timestamp: float


@dataclass 
class POBWHalvingSchedule:
    """POBW halving schedule for sustainable economics"""
    epoch: int
    dino_reward_per_torrent: float
    croc_reward_per_url: float
    mining_difficulty: float
    total_supply_cap: int
    current_circulating_supply: int
    market_cap_target_usd: float
    halving_block_interval: int


class POBWBandwidthMiner:
    """Core POBW mining system with continuous bandwidth contribution"""
    
    def __init__(self, client_id: str, server_url: str = "http://localhost:8080"):
        self.client_id = client_id
        self.server_url = server_url
        self.is_mining = False
        self.mining_thread = None
        
        # POBW Configuration
        self.bandwidth_contribution_percentage = 0.001  # 0.001% continuous pull
        self.vps_allocation_percentage = 11.33  # 11.33% goes to VPS/website
        self.egg_distribution_percentage = 88.67  # 88.67% for egg distribution
        
        # Mining stats
        self.mining_stats = POBWMiningStats(
            client_id=client_id,
            total_bandwidth_contributed_mb=0.0,
            mining_sessions_completed=0,
            dinos_mined=0,
            crocs_mined=0,
            gat_rewards=0.0,
            halving_epoch=1,
            current_difficulty=1.0,
            mining_rate_kbps=0.0,
            vps_contribution_percentage=self.vps_allocation_percentage,
            egg_power_contributed=0.0,
            last_mining_timestamp=time.time()
        )
        
        # Halving schedule
        self.halving_schedule = self._initialize_halving_schedule()
        
        # Network monitoring
        self.last_network_stats = None
        self.current_upload_speed = 0.0
        self.current_download_speed = 0.0
        
        logger.info(f"🔨 POBW Bandwidth Miner initialized for client: {client_id}")
        logger.info(f"⚡ Mining rate: {self.bandwidth_contribution_percentage:.3f}% of total bandwidth")
        logger.info(f"🌐 VPS allocation: {self.vps_allocation_percentage:.2f}%")
    
    def _initialize_halving_schedule(self) -> Dict[int, POBWHalvingSchedule]:
        """Initialize the POBW halving schedule similar to Bitcoin"""
        schedule = {}
        
        # Initial values (Epoch 1)
        base_dino_reward = 50.0  # DINOs per torrent download
        base_croc_reward = 25.0  # CROCs per URL download
        base_difficulty = 1.0
        total_cap = 21_000_000  # 21M total supply like Bitcoin
        
        for epoch in range(1, 11):  # 10 halving epochs
            schedule[epoch] = POBWHalvingSchedule(
                epoch=epoch,
                dino_reward_per_torrent=base_dino_reward / (2 ** (epoch - 1)),
                croc_reward_per_url=base_croc_reward / (2 ** (epoch - 1)),
                mining_difficulty=base_difficulty * (1.5 ** (epoch - 1)),
                total_supply_cap=total_cap,
                current_circulating_supply=0,  # Updated dynamically
                market_cap_target_usd=1000000.0 * epoch,  # Increasing market cap targets
                halving_block_interval=210000 * epoch  # Blocks between halvings
            )
        
        return schedule
    
    def start_mining(self):
        """Start continuous POBW bandwidth mining"""
        if self.is_mining:
            logger.warning("POBW mining already running")
            return
        
        self.is_mining = True
        self.mining_thread = threading.Thread(target=self._mining_loop, daemon=True)
        self.mining_thread.start()
        
        logger.info("🚀 POBW Bandwidth Mining started!")
        logger.info(f"⛏️  Contributing {self.bandwidth_contribution_percentage:.3f}% bandwidth continuously")
    
    def stop_mining(self):
        """Stop POBW mining"""
        self.is_mining = False
        if self.mining_thread:
            self.mining_thread.join(timeout=5)
        
        logger.info("⏹️ POBW Bandwidth Mining stopped")
    
    def _mining_loop(self):
        """Main mining loop - continuous bandwidth contribution"""
        logger.info("🔄 POBW mining loop started")
        
        while self.is_mining:
            try:
                # Monitor current bandwidth usage
                self._update_network_stats()
                
                # Calculate mining contribution
                mining_contribution = self._calculate_mining_contribution()
                
                if mining_contribution > 0:
                    # Contribute bandwidth to server
                    success = self._contribute_bandwidth_to_server(mining_contribution)
                    
                    if success:
                        # Update mining stats
                        self._update_mining_stats(mining_contribution)
                        
                        # Check for rewards/eggs earned
                        self._check_mining_rewards()
                
                # Mining interval - check every 5 seconds
                time.sleep(5)
                
            except Exception as e:
                logger.error(f"POBW mining error: {e}")
                time.sleep(10)  # Wait longer on error
    
    def _update_network_stats(self):
        """Update current network speed statistics"""
        try:
            # Get current network I/O stats
            net_io = psutil.net_io_counters()
            current_time = time.time()
            
            if self.last_network_stats:
                # Calculate time delta
                time_delta = current_time - self.last_network_stats['timestamp']
                
                if time_delta > 0:
                    # Calculate upload/download speeds (bytes per second)
                    bytes_sent_delta = net_io.bytes_sent - self.last_network_stats['bytes_sent']
                    bytes_recv_delta = net_io.bytes_recv - self.last_network_stats['bytes_recv']
                    
                    self.current_upload_speed = bytes_sent_delta / time_delta  # Bps
                    self.current_download_speed = bytes_recv_delta / time_delta  # Bps
            
            # Store current stats for next calculation
            self.last_network_stats = {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv, 
                'timestamp': current_time
            }
            
        except Exception as e:
            logger.error(f"Failed to update network stats: {e}")
    
    def _calculate_mining_contribution(self) -> float:
        """Calculate how much bandwidth to contribute for mining (in Kbps)"""
        try:
            # Total current bandwidth usage
            total_bandwidth_bps = self.current_upload_speed + self.current_download_speed
            
            if total_bandwidth_bps < 1024:  # Less than 1KB/s
                # Use minimum mining rate if no activity
                return 1.0  # 1 Kbps minimum
            
            # Calculate 0.001% of total bandwidth
            contribution_bps = total_bandwidth_bps * (self.bandwidth_contribution_percentage / 100.0)
            contribution_kbps = contribution_bps / 1024.0  # Convert to Kbps
            
            # Minimum 0.5 Kbps, maximum 100 Kbps for safety
            contribution_kbps = max(0.5, min(contribution_kbps, 100.0))
            
            self.mining_stats.mining_rate_kbps = contribution_kbps
            return contribution_kbps
            
        except Exception as e:
            logger.error(f"Failed to calculate mining contribution: {e}")
            return 1.0  # Fallback to 1 Kbps
    
    def _contribute_bandwidth_to_server(self, contribution_kbps: float) -> bool:
        """Contribute bandwidth to server for POBW mining"""
        try:
            # Prepare mining contribution data
            mining_data = {
                'client_id': self.client_id,
                'contribution_kbps': contribution_kbps,
                'mining_type': 'POBW',
                'timestamp': time.time(),
                'upload_speed_bps': self.current_upload_speed,
                'download_speed_bps': self.current_download_speed,
                'vps_allocation_percentage': self.vps_allocation_percentage,
                'egg_power_percentage': self.egg_distribution_percentage,
                'halving_epoch': self.mining_stats.halving_epoch,
                'difficulty': self.mining_stats.current_difficulty
            }
            
            # Send mining data to server
            response = requests.post(
                f"{self.server_url}/api/pobw/contribute",
                json=mining_data,
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # Server acknowledges contribution
                if result.get('success'):
                    logger.debug(f"⛏️ POBW contribution accepted: {contribution_kbps:.2f} Kbps")
                    return True
                else:
                    logger.warning(f"Server rejected POBW contribution: {result.get('error')}")
            
            return False
            
        except requests.RequestException:
            # Server not available - continue mining locally
            logger.debug("Server unavailable for POBW contribution - continuing local mining")
            return True  # Don't stop mining if server is down
        except Exception as e:
            logger.error(f"Failed to contribute bandwidth: {e}")
            return False
    
    def _update_mining_stats(self, contribution_kbps: float):
        """Update local mining statistics"""
        # Convert contribution to MB and add to total
        contribution_mb = (contribution_kbps * 5) / 1024.0  # 5 seconds * Kbps -> MB
        self.mining_stats.total_bandwidth_contributed_mb += contribution_mb
        self.mining_stats.last_mining_timestamp = time.time()
        
        # Calculate egg power contributed (88.67% of contribution)
        egg_power = contribution_mb * (self.egg_distribution_percentage / 100.0)
        self.mining_stats.egg_power_contributed += egg_power
        
        # Log periodic updates (every ~5 minutes)
        if int(time.time()) % 300 == 0:
            logger.info(f"⛏️ POBW Mining: {self.mining_stats.total_bandwidth_contributed_mb:.2f}MB contributed")
    
    def _check_mining_rewards(self):
        """Check if any rewards have been earned from mining"""
        try:
            # Query server for pending rewards
            response = requests.get(
                f"{self.server_url}/api/pobw/rewards/{self.client_id}",
                timeout=5
            )
            
            if response.status_code == 200:
                rewards = response.json()
                
                # Update reward counters
                if rewards.get('new_dinos', 0) > 0:
                    self.mining_stats.dinos_mined += rewards['new_dinos']
                    logger.info(f"🦕 Mined {rewards['new_dinos']} DINOs from POBW!")
                
                if rewards.get('new_crocs', 0) > 0:
                    self.mining_stats.crocs_mined += rewards['new_crocs']
                    logger.info(f"🐊 Mined {rewards['new_crocs']} CROCs from POBW!")
                
                if rewards.get('new_gat', 0.0) > 0:
                    self.mining_stats.gat_rewards += rewards['new_gat']
                    logger.info(f"🟢 Earned {rewards['new_gat']:.2f} GAT from POBW!")
                
        except Exception as e:
            logger.debug(f"Could not check mining rewards: {e}")
    
    def get_current_halving_info(self) -> POBWHalvingSchedule:
        """Get current halving epoch information"""
        return self.halving_schedule.get(self.mining_stats.halving_epoch, self.halving_schedule[1])
    
    def get_mining_stats(self) -> Dict[str, Any]:
        """Get comprehensive mining statistics"""
        halving_info = self.get_current_halving_info()
        
        return {
            'client_id': self.client_id,
            'is_mining': self.is_mining,
            'stats': {
                'total_bandwidth_contributed_mb': self.mining_stats.total_bandwidth_contributed_mb,
                'mining_sessions_completed': self.mining_stats.mining_sessions_completed,
                'dinos_mined': self.mining_stats.dinos_mined,
                'crocs_mined': self.mining_stats.crocs_mined,
                'gat_rewards': self.mining_stats.gat_rewards,
                'current_mining_rate_kbps': self.mining_stats.mining_rate_kbps,
                'egg_power_contributed': self.mining_stats.egg_power_contributed
            },
            'halving_info': {
                'current_epoch': halving_info.epoch,
                'dino_reward_per_torrent': halving_info.dino_reward_per_torrent,
                'croc_reward_per_url': halving_info.croc_reward_per_url,
                'mining_difficulty': halving_info.mining_difficulty,
                'total_supply_cap': halving_info.total_supply_cap,
                'market_cap_target_usd': halving_info.market_cap_target_usd
            },
            'network_stats': {
                'current_upload_speed_kbps': self.current_upload_speed / 1024.0,
                'current_download_speed_kbps': self.current_download_speed / 1024.0,
                'vps_allocation_percentage': self.vps_allocation_percentage,
                'egg_distribution_percentage': self.egg_distribution_percentage
            }
        }
    
    def trigger_halving_event(self):
        """Trigger the next halving epoch"""
        current_epoch = self.mining_stats.halving_epoch
        next_epoch = min(current_epoch + 1, 10)  # Maximum 10 epochs
        
        if next_epoch > current_epoch:
            self.mining_stats.halving_epoch = next_epoch
            self.mining_stats.current_difficulty = self.halving_schedule[next_epoch].mining_difficulty
            
            halving_info = self.halving_schedule[next_epoch]
            
            logger.info("🎉 POBW HALVING EVENT! 🎉")
            logger.info(f"📈 Epoch {current_epoch} -> {next_epoch}")
            logger.info(f"🦕 DINO reward: {halving_info.dino_reward_per_torrent:.1f} per torrent")
            logger.info(f"🐊 CROC reward: {halving_info.croc_reward_per_url:.1f} per URL")
            logger.info(f"⚡ Mining difficulty: {halving_info.mining_difficulty:.2f}x")
            
            return True
        
        return False


# Integration class for main application
class POBWSystemIntegration:
    """Integrates POBW mining with the main Gatorrent application"""
    
    def __init__(self, main_app):
        self.main_app = main_app
        self.pobw_miner = None
        self.client_detection_active = False
        
    def initialize_pobw_mining(self):
        """Initialize POBW mining system"""
        try:
            client_id = getattr(self.main_app, 'client_id', 'unknown')
            server_url = getattr(self.main_app, 'server_url', 'http://localhost:8080')
            
            self.pobw_miner = POBWBandwidthMiner(client_id, server_url)
            
            # Start mining automatically
            self.pobw_miner.start_mining()
            
            logger.info("🔨 POBW system integrated with Gatorrent!")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize POBW mining: {e}")
            return False
    
    def get_pobw_stats_for_ui(self) -> Dict[str, Any]:
        """Get POBW stats formatted for UI display"""
        if not self.pobw_miner:
            return {'available': False}
        
        stats = self.pobw_miner.get_mining_stats()
        
        return {
            'available': True,
            'is_mining': stats['is_mining'],
            'bandwidth_contributed_mb': stats['stats']['total_bandwidth_contributed_mb'],
            'dinos_mined': stats['stats']['dinos_mined'],
            'crocs_mined': stats['stats']['crocs_mined'],
            'gat_earned': stats['stats']['gat_rewards'],
            'current_mining_rate_kbps': stats['stats']['current_mining_rate_kbps'],
            'halving_epoch': stats['halving_info']['current_epoch'],
            'dino_reward_rate': stats['halving_info']['dino_reward_per_torrent'],
            'croc_reward_rate': stats['halving_info']['croc_reward_per_url']
        }


if __name__ == "__main__":
    # Demo POBW mining
    print("🔨 POBW (Proof of Bandwidth Work) Mining Demo")
    print("=" * 60)
    
    miner = POBWBandwidthMiner("demo_client_12345")
    
    try:
        miner.start_mining()
        
        # Let it mine for 30 seconds
        time.sleep(30)
        
        stats = miner.get_mining_stats()
        print("\n📊 Mining Statistics:")
        print(f"⛏️  Bandwidth contributed: {stats['stats']['total_bandwidth_contributed_mb']:.2f} MB")
        print(f"🦕 DINOs mined: {stats['stats']['dinos_mined']}")
        print(f"🐊 CROCs mined: {stats['stats']['crocs_mined']}")
        print(f"🟢 GAT earned: {stats['stats']['gat_rewards']:.4f}")
        print(f"📈 Current epoch: {stats['halving_info']['current_epoch']}")
        print(f"⚡ Mining rate: {stats['stats']['current_mining_rate_kbps']:.2f} Kbps")
        
    finally:
        miner.stop_mining()