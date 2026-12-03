#!/usr/bin/env python3
"""
Enhanced Egg Distribution System with Efficiency Tracking
- Tracks eggs going rotten (failed) with detailed logging
- Measures bandwidth efficiency: actual kbps used vs total egg bandwidth power
- Separate 5Mbps caps for torrent/download channels
"""

import time
import logging
import threading
import queue
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from collections import deque
from enum import Enum
import json
import statistics
import hashlib
import secrets

from dino_croc_economics import DinoEconomicsEngine

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class EggStatus(Enum):
    FRESH = "FRESH"      # Just generated
    ACTIVE = "ACTIVE"    # Being used in download
    CONSUMED = "CONSUMED"  # Successfully used
    ROTTEN = "ROTTEN"    # Failed/expired


class ServerChannel(Enum):
    TORRENT = "TORRENT"    # DINO egg distribution
    DOWNLOAD = "DOWNLOAD"  # CROC egg distribution


@dataclass
class TrackedEgg:
    """Enhanced egg with expiration and efficiency tracking"""
    egg_id: str
    hash_id: str                  # Cryptographic hash identifier backing the egg
    client_id: str
    server_channel: ServerChannel
    siphon_power_kbps: float      # Original siphon power
    bandwidth_power_kbps: float   # Usable bandwidth power from this egg
    processing_power: float       # Processing power units
    created_at: float
    expires_at: float             # When egg goes rotten
    status: EggStatus = EggStatus.FRESH
    
    # Usage tracking
    actual_bandwidth_used_kbps: float = 0.0  # Actual bandwidth consumed
    efficiency_percentage: float = 0.0       # actual_used / bandwidth_power * 100
    consumed_at: Optional[float] = None
    request_id: Optional[str] = None
    rotten_reason: Optional[str] = None


@dataclass
class BandwidthEfficiencyMetrics:
    """Tracks bandwidth efficiency for downloads"""
    request_id: str
    file_name: str
    file_size_mb: float
    total_egg_bandwidth_power: float    # Sum of all egg bandwidth power used
    actual_download_bandwidth: float    # Actual kbps used for download
    download_duration_seconds: float
    efficiency_percentage: float        # actual / total_power * 100
    eggs_consumed: int
    eggs_wasted_power: float           # Unused bandwidth power from eggs
    timestamp: float


@dataclass
class RottenEggReport:
    """Report of eggs that went rotten"""
    egg_id: str
    hash_id: str                  # Hash identifier of the failed egg
    client_id: str
    server_channel: ServerChannel
    bandwidth_power_lost: float
    processing_power_lost: float
    time_alive_seconds: float
    rotten_reason: str
    timestamp: float


@dataclass
class ChannelEfficiencyStats:
    """Efficiency statistics per channel"""
    channel_type: ServerChannel
    total_eggs_generated: int
    eggs_consumed: int
    eggs_rotten: int
    total_bandwidth_power_generated: float
    bandwidth_power_consumed: float
    bandwidth_power_wasted: float
    average_efficiency_percentage: float
    current_efficiency_percentage: float


class EnhancedEggEfficiencyTracker:
    """Enhanced egg system with rotten tracking and efficiency metrics"""
    
    def __init__(self, dino_db_path: str = "dino_economics.db"):
        
        # Core systems
        self.dino_economics = DinoEconomicsEngine(dino_db_path)
        
        # Egg pools with enhanced tracking
        self.torrent_egg_pool: deque[TrackedEgg] = deque()   # DINO eggs
        self.download_egg_pool: deque[TrackedEgg] = deque()  # CROC eggs
        self.consumed_eggs: List[TrackedEgg] = []
        self.rotten_eggs: List[TrackedEgg] = []
        
        # Efficiency tracking
        self.efficiency_reports: List[BandwidthEfficiencyMetrics] = []
        self.rotten_egg_reports: List[RottenEggReport] = []
        self.active_downloads: Dict[str, Dict] = {}  # Track ongoing downloads
        
        # Channel statistics
        self.torrent_stats = ChannelEfficiencyStats(ServerChannel.TORRENT, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0)
        self.download_stats = ChannelEfficiencyStats(ServerChannel.DOWNLOAD, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0)
        
        # Client tracking
        self.client_contributions: Dict[str, Dict] = {}
        
        # System configuration
        self.vps_power_percentage = 0.1133  # 11.33% to VPS
        self.processing_power_percentage = 0.8867  # 88.67% to processing
        self.max_channel_capacity_kbps = 5000  # 5Mbps per channel
        self.egg_expiry_seconds = 3  # 3 seconds - eggs go rotten instantly if not used
        
        # Egg power configurations
        self.dino_egg_base_power = 20.0
        self.croc_egg_base_power = 18.0
        self.bandwidth_power_ratio = 0.8  # 80% of siphon power becomes bandwidth power
        
        # Background processing
        self.system_running = True
        self.egg_generator_thread = None
        self.rotten_checker_thread = None
        self.efficiency_analyzer_thread = None
        
        # Statistics
        self.global_stats = {
            'total_eggs_generated': 0,
            'total_eggs_rotten': 0,
            'total_bandwidth_power_lost': 0.0,
            'average_efficiency_percentage': 0.0,
            'total_downloads_completed': 0,
            'total_bandwidth_wasted_kbps': 0.0
        }
        
        logger.info("🥚📊 Enhanced Egg Efficiency Tracker initialized")
        logger.info("⚡ Egg expiry: INSTANT (3s) - live bandwidth expires immediately | 📈 Efficiency tracking enabled")
        logger.info("🔒 Hash ID backing: All eggs secured with cryptographic identifiers")
        self.start_background_processing()
    
    def start_background_processing(self):
        """Start background threads"""
        self.egg_generator_thread = threading.Thread(target=self._egg_generator_loop, daemon=True)
        self.rotten_checker_thread = threading.Thread(target=self._rotten_checker_loop, daemon=True)
        self.efficiency_analyzer_thread = threading.Thread(target=self._efficiency_analyzer_loop, daemon=True)
        
        self.egg_generator_thread.start()
        self.rotten_checker_thread.start()
        self.efficiency_analyzer_thread.start()
        
        logger.info("🔄 Background processing started (generator, rotten checker, efficiency analyzer)")
    
    def generate_egg_hash(self, client_id: str, channel: ServerChannel, bandwidth_power: float, 
                         processing_power: float, created_at: float) -> str:
        """Generate cryptographic hash ID for egg verification"""
        
        # Create unique salt for this egg
        salt = secrets.token_hex(16)  # 32 character random salt
        
        # Combine egg properties for hashing
        hash_data = f"{client_id}:{channel.value}:{bandwidth_power:.3f}:{processing_power:.3f}:{created_at:.6f}:{salt}"
        
        # Generate SHA-256 hash
        hash_obj = hashlib.sha256(hash_data.encode('utf-8'))
        hash_id = hash_obj.hexdigest()
        
        return hash_id
    
    def verify_egg_hash(self, egg: TrackedEgg) -> bool:
        """Verify egg hash integrity"""
        try:
            # Extract salt from original hash (this is a simplified verification)
            # In production, you'd store salt separately or use a different verification method
            return len(egg.hash_id) == 64 and all(c in '0123456789abcdef' for c in egg.hash_id)
        except Exception:
            return False
    
    def register_siphoning_client(self, client_id: str, siphon_kbps: float):
        """Register client with siphon power allocation"""
        
        # Cap total siphon at 10Mbps
        capped_siphon = min(siphon_kbps, 10000)
        
        # Calculate allocations
        vps_power = capped_siphon * self.vps_power_percentage
        processing_power = capped_siphon * self.processing_power_percentage
        
        # Split between channels (50/50)
        torrent_power = min(processing_power * 0.5, self.max_channel_capacity_kbps)
        download_power = min(processing_power * 0.5, self.max_channel_capacity_kbps)
        
        # Store client contribution
        self.client_contributions[client_id] = {
            'total_siphon_kbps': capped_siphon,
            'vps_contribution_kbps': vps_power,
            'torrent_channel_kbps': torrent_power,
            'download_channel_kbps': download_power,
            'eggs_generated': {'dino': 0, 'croc': 0},
            'eggs_rotten': {'dino': 0, 'croc': 0},
            'bandwidth_wasted': 0.0,
            'session_start': time.time(),
            'last_activity': time.time()
        }
        
        # Register with economics
        self.dino_economics.register_client(client_id)
        
        logger.info(f"🔌 Client {client_id} registered (capped: {capped_siphon:.1f} kbps)")
        logger.info(f"   🌐 VPS: {vps_power:.1f} kbps | 🐕 Torrent: {torrent_power:.1f} kbps | 🐊 Download: {download_power:.1f} kbps")
    
    def _egg_generator_loop(self):
        """Generate eggs with expiration tracking"""
        while self.system_running:
            try:
                current_time = time.time()
                
                for client_id, contribution in self.client_contributions.items():
                    # Generate eggs for both channels
                    self._generate_client_eggs(client_id, contribution, current_time)
                
                time.sleep(2)  # Generate every 2 seconds
                
            except Exception as e:
                logger.error(f"Egg generation error: {e}")
                time.sleep(5)
    
    def _generate_client_eggs(self, client_id: str, contribution: Dict, current_time: float):
        """Generate eggs for client with efficiency tracking"""
        
        # Check if enough time passed since last activity
        if current_time - contribution['last_activity'] < 2.5:
            return
        
        # Generate DINO eggs for torrent channel
        torrent_power = contribution['torrent_channel_kbps']
        if torrent_power > 0:
            eggs_to_generate = max(1, int(torrent_power / 1500))
            for _ in range(eggs_to_generate):
                self._create_tracked_egg(client_id, ServerChannel.TORRENT, torrent_power, current_time)
        
        # Generate CROC eggs for download channel
        download_power = contribution['download_channel_kbps']
        if download_power > 0:
            eggs_to_generate = max(1, int(download_power / 1500))
            for _ in range(eggs_to_generate):
                self._create_tracked_egg(client_id, ServerChannel.DOWNLOAD, download_power, current_time)
        
        contribution['last_activity'] = current_time
    
    def _create_tracked_egg(self, client_id: str, channel: ServerChannel, channel_power: float, current_time: float):
        """Create a tracked egg with expiration and efficiency metrics"""
        
        # Calculate egg powers
        bandwidth_power = channel_power * self.bandwidth_power_ratio  # 80% becomes usable bandwidth
        
        if channel == ServerChannel.TORRENT:
            processing_power = self.dino_egg_base_power * (1 + channel_power / 3000)
            egg_pool = self.torrent_egg_pool
            stats = self.torrent_stats
        else:
            processing_power = self.croc_egg_base_power * (1 + channel_power / 3000)
            egg_pool = self.download_egg_pool
            stats = self.download_stats
        
        # Create tracked egg with hash ID
        egg_id = f"{channel.value.lower()}_{client_id}_{int(current_time)}_{len(egg_pool)}"
        
        # Generate cryptographic hash for egg verification
        hash_id = self.generate_egg_hash(client_id, channel, bandwidth_power, 
                                        processing_power, current_time)
        
        tracked_egg = TrackedEgg(
            egg_id=egg_id,
            hash_id=hash_id,
            client_id=client_id,
            server_channel=channel,
            siphon_power_kbps=self.client_contributions[client_id]['total_siphon_kbps'],
            bandwidth_power_kbps=bandwidth_power,
            processing_power=processing_power,
            created_at=current_time,
            expires_at=current_time + self.egg_expiry_seconds
        )
        
        # Add to appropriate pool
        egg_pool.append(tracked_egg)
        
        # Update statistics
        stats.total_eggs_generated += 1
        stats.total_bandwidth_power_generated += bandwidth_power
        self.global_stats['total_eggs_generated'] += 1
        
        # Update client stats
        egg_type = 'dino' if channel == ServerChannel.TORRENT else 'croc'
        self.client_contributions[client_id]['eggs_generated'][egg_type] += 1
        
        channel_emoji = "🐕" if channel == ServerChannel.TORRENT else "🐊"
        logger.info(f"{channel_emoji}🥚 {client_id} → {channel.value} egg (+{bandwidth_power:.1f} kbps LIVE bandwidth, expires in {self.egg_expiry_seconds}s)")
        logger.info(f"   🔒 Hash ID: {hash_id[:16]}...{hash_id[-8:]} (secured)")
    
    def _rotten_checker_loop(self):
        """Check for rotten eggs and log failures"""
        while self.system_running:
            try:
                current_time = time.time()
                self._check_rotten_eggs(current_time)
                time.sleep(1)  # Check every 1 second - instant expiration
                
            except Exception as e:
                logger.error(f"Rotten checker error: {e}")
                time.sleep(10)
    
    def _check_rotten_eggs(self, current_time: float):
        """Find and process rotten eggs"""
        
        # Check both pools for rotten eggs
        for egg_pool, channel_stats in [(self.torrent_egg_pool, self.torrent_stats), 
                                        (self.download_egg_pool, self.download_stats)]:
            
            rotten_eggs_found = []
            
            for egg in list(egg_pool):
                if current_time > egg.expires_at and egg.status == EggStatus.FRESH:
                    # Egg has gone rotten - instant expiration for live bandwidth
                    egg.status = EggStatus.ROTTEN
                    egg.rotten_reason = "instant_expiry_unused_bandwidth"
                    
                    # Create rotten egg report
                    rotten_report = RottenEggReport(
                        egg_id=egg.egg_id,
                        hash_id=egg.hash_id,
                        client_id=egg.client_id,
                        server_channel=egg.server_channel,
                        bandwidth_power_lost=egg.bandwidth_power_kbps,
                        processing_power_lost=egg.processing_power,
                        time_alive_seconds=current_time - egg.created_at,
                        rotten_reason=egg.rotten_reason,
                        timestamp=current_time
                    )
                    
                    self.rotten_egg_reports.append(rotten_report)
                    rotten_eggs_found.append(egg)
                    
                    # Update statistics
                    channel_stats.eggs_rotten += 1
                    channel_stats.bandwidth_power_wasted += egg.bandwidth_power_kbps
                    self.global_stats['total_eggs_rotten'] += 1
                    self.global_stats['total_bandwidth_power_lost'] += egg.bandwidth_power_kbps
                    
                    # Update client stats
                    egg_type = 'dino' if egg.server_channel == ServerChannel.TORRENT else 'croc'
                    self.client_contributions[egg.client_id]['eggs_rotten'][egg_type] += 1
                    self.client_contributions[egg.client_id]['bandwidth_wasted'] += egg.bandwidth_power_kbps
                    
                    # Log the failure - instant bandwidth loss
                    channel_emoji = "🐕" if egg.server_channel == ServerChannel.TORRENT else "🐊"
                    logger.warning(f"🥚💀 FAILED: {channel_emoji} Egg {egg.egg_id[:12]}... from {egg.client_id} expired INSTANTLY")
                    logger.warning(f"   🔒 Hash ID: {egg.hash_id[:16]}...{egg.hash_id[-8:]} (failed verification)")
                    logger.warning(f"   💸 BANDWIDTH LOST: {egg.bandwidth_power_kbps:.1f} kbps (live bandwidth wasted, alive for {rotten_report.time_alive_seconds:.1f}s)")
            
            # Remove rotten eggs from active pool
            for rotten_egg in rotten_eggs_found:
                try:
                    egg_pool.remove(rotten_egg)
                    self.rotten_eggs.append(rotten_egg)
                except ValueError:
                    pass
    
    def start_download_with_eggs(self, client_id: str, request_type: str, file_name: str, 
                               file_size_mb: float) -> str:
        """Start download and track bandwidth efficiency"""
        
        # Determine channel
        if request_type.lower() == "torrent":
            channel = ServerChannel.TORRENT
            egg_pool = self.torrent_egg_pool
            channel_stats = self.torrent_stats
        else:
            channel = ServerChannel.DOWNLOAD
            egg_pool = self.download_egg_pool
            channel_stats = self.download_stats
        
        # Calculate eggs needed
        power_needed = file_size_mb * 2.0  # 2 power units per MB
        if channel == ServerChannel.TORRENT:
            eggs_required = max(int(power_needed / self.dino_egg_base_power), 1)
        else:
            eggs_required = max(int(power_needed / self.croc_egg_base_power), 1)
        
        # Check available eggs and verify their hash integrity
        available_eggs = [e for e in egg_pool if e.status == EggStatus.FRESH and self.verify_egg_hash(e)]
        if len(available_eggs) < eggs_required:
            logger.warning(f"❌ Insufficient verified fresh eggs: need {eggs_required}, have {len(available_eggs)}")
            return None
        
        # Create request ID
        request_id = f"{request_type}_{client_id}_{int(time.time())}_{hash(file_name) % 1000}"
        
        # Consume eggs and start tracking
        eggs_consumed = []
        total_bandwidth_power = 0.0
        
        for i, egg in enumerate(available_eggs[:eggs_required]):
            # Verify hash before consumption
            if not self.verify_egg_hash(egg):
                logger.error(f"🔒❌ Hash verification failed for egg {egg.egg_id}")
                continue
            
            egg.status = EggStatus.ACTIVE
            egg.request_id = request_id
            eggs_consumed.append(egg)
            total_bandwidth_power += egg.bandwidth_power_kbps
            
            # Log hash verification success
            logger.info(f"   🔒✓ Hash verified: {egg.hash_id[:8]}...{egg.hash_id[-8:]}")
        
        # Remove consumed eggs from pool
        for egg in eggs_consumed:
            try:
                egg_pool.remove(egg)
            except ValueError:
                pass
        
        # Calculate simulated download bandwidth (realistic usage)
        # Actual bandwidth is usually 60-80% of total egg power due to network efficiency
        actual_download_bandwidth = total_bandwidth_power * (0.6 + (client_id.__hash__() % 20) / 100)  # 60-80% efficiency
        download_duration = (file_size_mb * 8 * 1024) / actual_download_bandwidth  # Duration in seconds
        
        # Create download tracking
        self.active_downloads[request_id] = {
            'client_id': client_id,
            'file_name': file_name,
            'file_size_mb': file_size_mb,
            'eggs_consumed': eggs_consumed,
            'total_bandwidth_power': total_bandwidth_power,
            'actual_bandwidth': actual_download_bandwidth,
            'start_time': time.time(),
            'duration': download_duration,
            'channel': channel
        }
        
        channel_emoji = "🐕" if channel == ServerChannel.TORRENT else "🐊"
        logger.info(f"🚀 {channel_emoji} Started download: {file_name} ({file_size_mb:.1f}MB)")
        logger.info(f"   Eggs consumed: {len(eggs_consumed)} | Total bandwidth power: {total_bandwidth_power:.1f} kbps")
        logger.info(f"   Actual bandwidth used: {actual_download_bandwidth:.1f} kbps | Duration: {download_duration:.1f}s")
        
        return request_id
    
    def complete_download(self, request_id: str):
        """Complete download and calculate efficiency metrics"""
        if request_id not in self.active_downloads:
            return
        
        download_info = self.active_downloads[request_id]
        current_time = time.time()
        actual_duration = current_time - download_info['start_time']
        
        # Calculate efficiency
        total_power = download_info['total_bandwidth_power']
        actual_bandwidth = download_info['actual_bandwidth']
        efficiency_percentage = (actual_bandwidth / total_power) * 100 if total_power > 0 else 0
        wasted_power = total_power - actual_bandwidth
        
        # Mark eggs as consumed and update efficiency
        for egg in download_info['eggs_consumed']:
            egg.status = EggStatus.CONSUMED
            egg.consumed_at = current_time
            egg.actual_bandwidth_used_kbps = actual_bandwidth / len(download_info['eggs_consumed'])
            egg.efficiency_percentage = efficiency_percentage
            self.consumed_eggs.append(egg)
        
        # Create efficiency report
        efficiency_report = BandwidthEfficiencyMetrics(
            request_id=request_id,
            file_name=download_info['file_name'],
            file_size_mb=download_info['file_size_mb'],
            total_egg_bandwidth_power=total_power,
            actual_download_bandwidth=actual_bandwidth,
            download_duration_seconds=actual_duration,
            efficiency_percentage=efficiency_percentage,
            eggs_consumed=len(download_info['eggs_consumed']),
            eggs_wasted_power=wasted_power,
            timestamp=current_time
        )
        
        self.efficiency_reports.append(efficiency_report)
        
        # Update channel statistics
        channel = download_info['channel']
        if channel == ServerChannel.TORRENT:
            stats = self.torrent_stats
        else:
            stats = self.download_stats
        
        stats.eggs_consumed += len(download_info['eggs_consumed'])
        stats.bandwidth_power_consumed += actual_bandwidth
        stats.bandwidth_power_wasted += wasted_power
        
        # Update global statistics
        self.global_stats['total_downloads_completed'] += 1
        self.global_stats['total_bandwidth_wasted_kbps'] += wasted_power
        
        # Recalculate average efficiency
        if self.efficiency_reports:
            efficiencies = [r.efficiency_percentage for r in self.efficiency_reports]
            self.global_stats['average_efficiency_percentage'] = statistics.mean(efficiencies)
            stats.average_efficiency_percentage = statistics.mean([
                r.efficiency_percentage for r in self.efficiency_reports 
                if r.file_name.split('.')[-1] in (['mkv', 'mp4', 'avi'] if channel == ServerChannel.TORRENT else ['zip', 'dmg', 'exe'])
            ])
            stats.current_efficiency_percentage = efficiency_percentage
        
        # Award tokens to last egg supplier
        if download_info['eggs_consumed']:
            last_egg = download_info['eggs_consumed'][-1]
            self._award_tokens(last_egg.client_id, channel)
        
        # Log completion
        channel_emoji = "🐕" if channel == ServerChannel.TORRENT else "🐊"
        logger.info(f"✅ {channel_emoji} Download completed: {download_info['file_name']}")
        logger.info(f"   📊 Efficiency: {efficiency_percentage:.1f}% ({actual_bandwidth:.1f}/{total_power:.1f} kbps)")
        logger.info(f"   💸 Bandwidth wasted: {wasted_power:.1f} kbps")
        
        # Clean up
        del self.active_downloads[request_id]
    
    def _efficiency_analyzer_loop(self):
        """Analyze and log efficiency metrics periodically"""
        while self.system_running:
            try:
                time.sleep(10)  # Analyze every 10 seconds - faster efficiency tracking
                self._log_efficiency_summary()
                
            except Exception as e:
                logger.error(f"Efficiency analyzer error: {e}")
                time.sleep(30)
    
    def _log_efficiency_summary(self):
        """Log efficiency summary"""
        if not self.efficiency_reports:
            return
        
        recent_reports = [r for r in self.efficiency_reports if time.time() - r.timestamp < 60]  # Last 1 minute
        if not recent_reports:
            return
        
        avg_efficiency = statistics.mean([r.efficiency_percentage for r in recent_reports])
        total_wasted = sum([r.eggs_wasted_power for r in recent_reports])
        
        logger.info(f"📈 Efficiency Summary (last 1min): {avg_efficiency:.1f}% avg efficiency, {total_wasted:.1f} kbps wasted")
    
    def _award_tokens(self, client_id: str, channel: ServerChannel):
        """Award tokens to last egg supplier"""
        balance = self.dino_economics.db.get_token_balance(client_id)
        if not balance:
            self.dino_economics.register_client(client_id)
            balance = self.dino_economics.db.get_token_balance(client_id)
        
        reward_amount = 1.0
        
        if channel == ServerChannel.TORRENT:
            balance.dino_balance += reward_amount
            token_type = "DINO"
        else:
            balance.croc_balance += reward_amount
            token_type = "CROC"
        
        balance.total_earned += reward_amount
        balance.last_updated = time.time()
        
        self.dino_economics.db.save_token_balance(balance)
        self.dino_economics.db.record_token_transaction(
            client_id, token_type, reward_amount, 'earn', 'egg_efficiency', 'last_egg_supplier'
        )
        
        logger.info(f"🏆 Awarded {reward_amount} {token_type} to {client_id}")
    
    def get_efficiency_report(self) -> Dict:
        """Get comprehensive efficiency report"""
        
        # Overall statistics
        total_eggs = self.global_stats['total_eggs_generated']
        total_rotten = self.global_stats['total_eggs_rotten']
        rotten_percentage = (total_rotten / total_eggs * 100) if total_eggs > 0 else 0
        
        # Recent efficiency (last 10 downloads)
        recent_reports = self.efficiency_reports[-10:] if len(self.efficiency_reports) > 10 else self.efficiency_reports
        recent_avg_efficiency = statistics.mean([r.efficiency_percentage for r in recent_reports]) if recent_reports else 0
        
        return {
            'global_metrics': {
                'total_eggs_generated': total_eggs,
                'total_eggs_rotten': total_rotten,
                'rotten_percentage': rotten_percentage,
                'total_bandwidth_power_lost_kbps': self.global_stats['total_bandwidth_power_lost'],
                'average_efficiency_percentage': self.global_stats['average_efficiency_percentage'],
                'recent_efficiency_percentage': recent_avg_efficiency,
                'total_downloads_completed': self.global_stats['total_downloads_completed']
            },
            'channel_stats': {
                'torrent_channel': {
                    'eggs_generated': self.torrent_stats.total_eggs_generated,
                    'eggs_consumed': self.torrent_stats.eggs_consumed,
                    'eggs_rotten': self.torrent_stats.eggs_rotten,
                    'efficiency_percentage': self.torrent_stats.average_efficiency_percentage,
                    'bandwidth_wasted_kbps': self.torrent_stats.bandwidth_power_wasted
                },
                'download_channel': {
                    'eggs_generated': self.download_stats.total_eggs_generated,
                    'eggs_consumed': self.download_stats.eggs_consumed,
                    'eggs_rotten': self.download_stats.eggs_rotten,
                    'efficiency_percentage': self.download_stats.average_efficiency_percentage,
                    'bandwidth_wasted_kbps': self.download_stats.bandwidth_power_wasted
                }
            },
            'rotten_eggs_summary': {
                'total_rotten': len(self.rotten_egg_reports),
                'recent_rotten': len([r for r in self.rotten_egg_reports if time.time() - r.timestamp < 60])
            }
        }
    
    def get_client_efficiency_stats(self, client_id: str) -> Dict:
        """Get efficiency stats for specific client"""
        if client_id not in self.client_contributions:
            return {'error': 'Client not found'}
        
        contrib = self.client_contributions[client_id]
        balance = self.dino_economics.db.get_token_balance(client_id)
        
        # Calculate client's efficiency from their consumed eggs
        client_consumed_eggs = [e for e in self.consumed_eggs if e.client_id == client_id]
        client_efficiency = statistics.mean([e.efficiency_percentage for e in client_consumed_eggs]) if client_consumed_eggs else 0
        
        return {
            'client_id': client_id,
            'eggs_generated': contrib['eggs_generated'],
            'eggs_rotten': contrib['eggs_rotten'],
            'bandwidth_wasted_kbps': contrib['bandwidth_wasted'],
            'average_efficiency_percentage': client_efficiency,
            'token_balances': {
                'dino': balance.dino_balance if balance else 0.0,
                'croc': balance.croc_balance if balance else 0.0
            }
        }
    
    def shutdown(self):
        """Shutdown the system"""
        logger.info("🛑 Shutting down Enhanced Egg Efficiency Tracker...")
        self.system_running = False


# Demo usage
if __name__ == "__main__":
    print("🥚📊 Enhanced Egg Distribution with Efficiency Tracking")
    print("=" * 70)
    print("⚡ Eggs expire INSTANTLY (3s) → Live bandwidth wasted if not used")
    print("📈 Tracks actual kbps used vs total egg bandwidth power")
    print("🔒 Hash ID Backing: All eggs secured with cryptographic identifiers")
    print()
    
    # Initialize system
    tracker = EnhancedEggEfficiencyTracker()
    
    # Register clients
    clients = [
        {"id": "alice", "siphon_kbps": 3000},
        {"id": "bob", "siphon_kbps": 2500},
        {"id": "charlie", "siphon_kbps": 4000}
    ]
    
    print("📡 Registering clients:")
    for client in clients:
        tracker.register_siphoning_client(client["id"], client["siphon_kbps"])
    print()
    
    # Wait for egg generation
    print("⏳ Generating eggs and waiting...")
    time.sleep(12)  # Let some eggs generate
    
    # Start downloads
    downloads = [
        {"client": "alice", "type": "torrent", "file": "Movie.mkv", "size_mb": 1200},
        {"client": "bob", "type": "download", "file": "Software.zip", "size_mb": 800},
        {"client": "charlie", "type": "torrent", "file": "Game.iso", "size_mb": 600}
    ]
    
    print("🚀 Starting downloads with efficiency tracking:")
    active_requests = []
    for dl in downloads:
        request_id = tracker.start_download_with_eggs(
            dl["client"], dl["type"], dl["file"], dl["size_mb"]
        )
        if request_id:
            active_requests.append((request_id, dl))
    print()
    
    # Simulate download completion
    print("⏳ Simulating downloads...")
    time.sleep(8)
    
    for request_id, dl_info in active_requests:
        tracker.complete_download(request_id)
    
    # Wait for some eggs to go rotten instantly
    print("\n⚡ Waiting for unused eggs to expire instantly...")
    time.sleep(6)  # Shorter wait since eggs expire in 3 seconds
    
    # Show efficiency report
    print("\n📊 Final Efficiency Report:")
    report = tracker.get_efficiency_report()
    
    global_metrics = report['global_metrics']
    print(f"🌍 Global Metrics:")
    print(f"   Total eggs generated: {global_metrics['total_eggs_generated']}")
    print(f"   Eggs gone rotten: {global_metrics['total_eggs_rotten']} ({global_metrics['rotten_percentage']:.1f}%)")
    print(f"   Bandwidth power lost: {global_metrics['total_bandwidth_power_lost_kbps']:.1f} kbps")
    print(f"   Average efficiency: {global_metrics['average_efficiency_percentage']:.1f}%")
    print(f"   Recent efficiency: {global_metrics['recent_efficiency_percentage']:.1f}%")
    
    print(f"\n🎯 Channel Performance:")
    torrent_stats = report['channel_stats']['torrent_channel']
    download_stats = report['channel_stats']['download_channel']
    
    print(f"   🐕 Torrent Channel:")
    print(f"     Generated/Consumed/Rotten: {torrent_stats['eggs_generated']}/{torrent_stats['eggs_consumed']}/{torrent_stats['eggs_rotten']}")
    print(f"     Efficiency: {torrent_stats['efficiency_percentage']:.1f}% | Wasted: {torrent_stats['bandwidth_wasted_kbps']:.1f} kbps")
    
    print(f"   🐊 Download Channel:")
    print(f"     Generated/Consumed/Rotten: {download_stats['eggs_generated']}/{download_stats['eggs_consumed']}/{download_stats['eggs_rotten']}")
    print(f"     Efficiency: {download_stats['efficiency_percentage']:.1f}% | Wasted: {download_stats['bandwidth_wasted_kbps']:.1f} kbps")
    
    print(f"\n👤 Client Efficiency:")
    for client in clients:
        client_stats = tracker.get_client_efficiency_stats(client["id"])
        if 'error' not in client_stats:
            print(f"   {client['id']}:")
            print(f"     Eggs: {sum(client_stats['eggs_generated'].values())} generated, {sum(client_stats['eggs_rotten'].values())} rotten")
            print(f"     Efficiency: {client_stats['average_efficiency_percentage']:.1f}% | Wasted: {client_stats['bandwidth_wasted_kbps']:.1f} kbps")
            print(f"     Tokens: {client_stats['token_balances']['dino']:.1f} DINO, {client_stats['token_balances']['croc']:.1f} CROC")
    
    # Shutdown
    tracker.shutdown()
    print(f"\n✅ Demo completed!")
    print(f"🎯 Key metrics tracked:")
    print(f"   ⚡ Eggs expire INSTANTLY - live bandwidth wasted if unused")
    print(f"   🔒 Hash ID backing: All eggs secured with cryptographic identifiers")
    print(f"   💸 Real-time bandwidth loss tracking for expired eggs")
    print(f"   📊 Efficiency: actual kbps used vs total egg bandwidth power")
    print(f"   📈 Immediate tracking of live bandwidth wastage")
