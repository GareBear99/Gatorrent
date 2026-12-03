#!/usr/bin/env python3
"""
POBW Enhanced Bandwidth Dampener System
- 0.00178% continuous bandwidth contribution tracking
- 78% bandwidth dampener during active downloads
- Dynamic server allocation reduction to boost user speeds
- Boost effects modify dampener intensity
- Real-time dashboard with download speed optimization
"""

import time
import json
import hashlib
import threading
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from collections import defaultdict
from flask import Flask, jsonify, render_template_string
from server_bandwidth_tracker import ServerBandwidthTracker, MockBandwidthClient

@dataclass
class ActiveDownload:
    """Represents an active download with bandwidth allocation"""
    download_id: str
    client_id: str
    download_type: str  # 'torrent' or 'url'
    file_size_mb: float
    downloaded_mb: float
    download_speed_kbps: float
    base_speed_kbps: float  # Original speed without boost
    boost_multiplier: float  # Current boost from dampener
    server_allocation_returned: float  # kbps returned from server
    started_timestamp: float
    estimated_completion: float
    priority: int  # 1-5, higher = more boost allocation

@dataclass
class BandwidthBoost:
    """Represents a bandwidth boost item/powerup"""
    boost_id: str
    boost_type: str  # 'speed_boost', 'priority_boost', 'dampener_reduction'
    multiplier: float  # How much it affects the dampener
    duration_seconds: float
    applied_timestamp: float
    client_id: str
    active: bool = True

@dataclass
class MiningPoolLuck:
    """Tracks mining pool style luck for allocation priority"""
    client_id: str
    total_shares: int  # Total bandwidth shares contributed
    successful_downloads: int  # Downloads that completed successfully
    failed_downloads: int  # Downloads that failed/timed out
    total_bandwidth_contributed: float  # Total kbps contributed over time
    current_luck_factor: float  # Current luck percentage (100% = average, >100% = lucky)
    allocation_priority: float  # Priority multiplier based on luck (1.0 = normal)
    streak_count: int  # Current success/failure streak
    last_updated: float

class BandwidthDampenerSystem:
    """Manages the 78% bandwidth dampener for server egg processing and boost system for user speeds"""
    
    def __init__(self):
        # Dampener configuration (redirects to SERVER for more egg processing)
        self.base_dampener_rate = 0.78  # 78% of egg power redirected to server processing
        self.min_dampener_rate = 0.45   # Minimum dampener (with penalties)
        self.max_dampener_rate = 0.85   # Maximum dampener (with penalties)
        
        # Download tracking
        self.active_downloads: Dict[str, ActiveDownload] = {}
        self.download_queue: List[str] = []
        self.completed_downloads: List[ActiveDownload] = []
        
        # Boost system (redirects to USER for speed increases)
        self.active_boosts: Dict[str, BandwidthBoost] = {}
        self.user_speed_boosts: Dict[str, float] = {}  # Direct speed boosts per client
        self.boost_effects: Dict[str, float] = {}  # Client boost effects for dampener calculation
        
        # Mining pool luck system
        self.client_luck: Dict[str, MiningPoolLuck] = {}
        self.luck_window_hours = 24  # Calculate luck over last 24 hours
        self.max_allocation_priority = 3.0  # Maximum priority multiplier for very lucky clients
        self.min_allocation_priority = 0.3  # Minimum priority multiplier for unlucky clients
        
        # Server processing allocation
        self.server_base_allocation = 0.1133  # 11.33% base server allocation
        self.server_egg_processing_power = 1.0  # Base egg processing capacity
        self.dampener_processing_boost = 0.0  # Extra processing from 78% dampener
        
        self.lock = threading.Lock()
        
        print("🌊 POBW Bandwidth Dampener System Initialized (CORRECTED + LUCK)")
        print(f"   78% dampener → SERVER egg processing boost")
        print(f"   Boost items → USER speed increases")
        print(f"   Mining pool luck → Allocation priority (0.3x - 3.0x)")
        print(f"   Base server allocation: {self.server_base_allocation * 100}%")
        print(f"   Luck calculation window: {self.luck_window_hours} hours")
        
    def start_download(self, client_id: str, download_type: str, file_size_mb: float, 
                      base_speed_kbps: float, priority: int = 3) -> str:
        """Start a new download - dampener boosts server, boost items boost user, luck affects priority"""
        download_id = f"{download_type}_{int(time.time())}_{random.randint(1000, 9999)}"
        
        # Record bandwidth share for mining pool luck
        self.record_bandwidth_share(client_id, base_speed_kbps)
        
        # Get client's luck-based allocation priority
        luck_priority = self.calculate_client_luck(client_id)
        
        # Check for user speed boosts from boost items (NOT from dampener)
        user_boost_multiplier = self.user_speed_boosts.get(client_id, 1.0)
        
        # Apply luck-based priority to user boost (lucky clients get better boosts)
        final_user_multiplier = user_boost_multiplier * luck_priority
        
        download = ActiveDownload(
            download_id=download_id,
            client_id=client_id,
            download_type=download_type,
            file_size_mb=file_size_mb,
            downloaded_mb=0.0,
            download_speed_kbps=base_speed_kbps * final_user_multiplier,
            base_speed_kbps=base_speed_kbps,
            boost_multiplier=final_user_multiplier,
            server_allocation_returned=0.0,  # Now tracks server processing boost instead
            started_timestamp=time.time(),
            estimated_completion=time.time() + (file_size_mb * 8 * 1000) / (base_speed_kbps * final_user_multiplier),
            priority=int(priority * luck_priority)  # Priority affected by luck
        )
        
        with self.lock:
            self.active_downloads[download_id] = download
            self.download_queue.append(download_id)
            
        # Apply dampener effect (boosts SERVER processing, not user speed)
        self._apply_dampener_effect()
        
        current_dampener = self.calculate_current_dampener_rate()
        
        luck_info = self.client_luck.get(client_id)
        
        print(f"🚀 Started download: {download_type} ({file_size_mb} MB)")
        print(f"   Client: {client_id}")
        print(f"   Base speed: {base_speed_kbps} kbps")
        print(f"   User speed (with luck): {download.download_speed_kbps:.1f} kbps ({final_user_multiplier:.2f}x)")
        print(f"   78% dampener → Server processing boost: {current_dampener * 100:.1f}%")
        print(f"   Priority (with luck): {download.priority}/5 (luck: {luck_priority:.2f}x)")
        if luck_info:
            print(f"   Mining luck: {luck_info.current_luck_factor:.1f}% (shares: {luck_info.total_shares})")
        
        return download_id
    
    def _ensure_client_luck(self, client_id: str) -> MiningPoolLuck:
        """Ensure client has luck tracking initialized"""
        if client_id not in self.client_luck:
            self.client_luck[client_id] = MiningPoolLuck(
                client_id=client_id,
                total_shares=0,
                successful_downloads=0,
                failed_downloads=0,
                total_bandwidth_contributed=0.0,
                current_luck_factor=100.0,  # Start at 100% (average)
                allocation_priority=1.0,     # Start at 1.0x (normal)
                streak_count=0,
                last_updated=time.time()
            )
        return self.client_luck[client_id]
    
    def calculate_client_luck(self, client_id: str) -> float:
        """Calculate mining pool style luck for client allocation priority"""
        luck = self._ensure_client_luck(client_id)
        
        if luck.total_shares == 0:
            return 1.0  # No history = normal priority
            
        # Calculate success rate
        total_attempts = luck.successful_downloads + luck.failed_downloads
        if total_attempts == 0:
            success_rate = 0.5  # Default to 50%
        else:
            success_rate = luck.successful_downloads / total_attempts
            
        # Calculate luck factor based on success rate vs expected (50%)
        expected_success_rate = 0.5
        if expected_success_rate > 0:
            luck_percentage = (success_rate / expected_success_rate) * 100
        else:
            luck_percentage = 100.0
            
        # Apply streak bonuses/penalties
        streak_bonus = 1.0
        if luck.streak_count > 0:  # Success streak
            streak_bonus = min(1.5, 1.0 + (luck.streak_count * 0.1))  # Up to +50%
        elif luck.streak_count < 0:  # Failure streak
            streak_bonus = max(0.5, 1.0 + (luck.streak_count * 0.05))  # Down to -50%
            
        # Calculate final allocation priority
        base_priority = luck_percentage / 100.0
        final_priority = base_priority * streak_bonus
        
        # Apply constraints
        final_priority = max(self.min_allocation_priority, 
                           min(self.max_allocation_priority, final_priority))
        
        # Update luck tracking
        luck.current_luck_factor = luck_percentage
        luck.allocation_priority = final_priority
        luck.last_updated = time.time()
        
        return final_priority
    
    def record_bandwidth_share(self, client_id: str, bandwidth_kbps: float):
        """Record a bandwidth share contribution (like mining pool shares)"""
        luck = self._ensure_client_luck(client_id)
        
        # Each 100 kbps = 1 share
        shares_earned = max(1, int(bandwidth_kbps / 100))
        
        luck.total_shares += shares_earned
        luck.total_bandwidth_contributed += bandwidth_kbps
        
        # Recalculate luck
        self.calculate_client_luck(client_id)
        
    def record_download_outcome(self, client_id: str, success: bool):
        """Record download success/failure for luck calculation"""
        luck = self._ensure_client_luck(client_id)
        
        if success:
            luck.successful_downloads += 1
            if luck.streak_count <= 0:
                luck.streak_count = 1  # Start success streak
            else:
                luck.streak_count += 1  # Continue success streak
        else:
            luck.failed_downloads += 1
            if luck.streak_count >= 0:
                luck.streak_count = -1  # Start failure streak
            else:
                luck.streak_count -= 1  # Continue failure streak
                
        # Recalculate luck after outcome
        priority = self.calculate_client_luck(client_id)
        
        print(f"🎲 Luck updated for {client_id}:")
        print(f"   Success: {success} (streak: {luck.streak_count})")
        print(f"   Success rate: {luck.successful_downloads}/{luck.successful_downloads + luck.failed_downloads}")
        print(f"   Luck factor: {luck.current_luck_factor:.1f}%")
        print(f"   Allocation priority: {priority:.2f}x")
        
    def apply_boost(self, client_id: str, boost_type: str, multiplier: float, 
                   duration_seconds: float) -> str:
        """Apply a boost item that increases USER download speed (separate from dampener)"""
        boost_id = f"boost_{int(time.time())}_{random.randint(100, 999)}"
        
        boost = BandwidthBoost(
            boost_id=boost_id,
            boost_type=boost_type,
            multiplier=multiplier,
            duration_seconds=duration_seconds,
            applied_timestamp=time.time(),
            client_id=client_id
        )
        
        self.active_boosts[boost_id] = boost
        
        # Apply boost to USER speed (not dampener)
        if boost_type in ['speed_boost', 'priority_boost']:
            self.user_speed_boosts[client_id] = self.user_speed_boosts.get(client_id, 1.0) * multiplier
            
            # Update any active downloads for this client
            for download in self.active_downloads.values():
                if download.client_id == client_id:
                    download.boost_multiplier = self.user_speed_boosts[client_id]
                    download.download_speed_kbps = download.base_speed_kbps * download.boost_multiplier
        
        print(f"⚡ Applied USER boost: {boost_type}")
        print(f"   Client: {client_id}")
        print(f"   Speed multiplier: {multiplier:.2f}x")
        print(f"   Duration: {duration_seconds}s")
        print(f"   Client's total speed boost: {self.user_speed_boosts.get(client_id, 1.0):.2f}x")
        
        return boost_id
        
    def calculate_current_dampener_rate(self) -> float:
        """Calculate current dampener rate based on active boosts"""
        if not self.active_downloads:
            return 0.0  # No dampener if no active downloads
            
        # Start with base dampener
        current_rate = self.base_dampener_rate
        
        # Apply boost effects
        total_boost_effect = 1.0
        for client_id, effect in self.boost_effects.items():
            # Check if client has active downloads
            if any(dl.client_id == client_id for dl in self.active_downloads.values()):
                total_boost_effect *= effect
                
        # Boosts reduce the dampener rate (more bandwidth back to users)
        if total_boost_effect > 1.0:
            reduction_factor = min(0.4, (total_boost_effect - 1.0) * 0.3)  # Max 40% reduction
            current_rate *= (1.0 - reduction_factor)
        elif total_boost_effect < 1.0:
            increase_factor = min(0.1, (1.0 - total_boost_effect) * 0.2)  # Max 10% increase
            current_rate *= (1.0 + increase_factor)
            
        # Apply constraints
        current_rate = max(self.min_dampener_rate, min(self.max_dampener_rate, current_rate))
        
        return current_rate
        
    def _apply_dampener_effect(self):
        """Apply 78% dampener - redirects egg power to SERVER processing (not user speed)"""
        if not self.active_downloads:
            self.server_egg_processing_power = 1.0
            self.dampener_processing_boost = 0.0
            return
            
        current_dampener = self.calculate_current_dampener_rate()
        
        # Calculate server processing boost from 78% dampener
        # 78% of egg power consumed gets redirected to server for more egg processing
        total_egg_consumption = sum(dl.file_size_mb * 0.01 for dl in self.active_downloads.values())  # Simulate egg consumption
        dampener_egg_power = total_egg_consumption * current_dampener  # 78% redirected to server
        
        # Apply 11.33% VPS split to the dampener power
        vps_allocation = dampener_egg_power * self.server_base_allocation  # 11.33% to VPS
        egg_processing_boost = dampener_egg_power * (1.0 - self.server_base_allocation)  # 88.67% to egg processing
        
        # Update server processing capacity
        self.server_egg_processing_power = 1.0 + (egg_processing_boost * 0.1)  # 10% processing boost per unit
        self.dampener_processing_boost = egg_processing_boost
        
        with self.lock:
            for download_id, download in self.active_downloads.values():
                # Track how much egg power this download contributed to server boost
                download_contribution = (download.file_size_mb * 0.01) * current_dampener
                download.server_allocation_returned = download_contribution
                
        print(f"🌊 78% Dampener applied: {current_dampener * 100:.1f}%")
        print(f"   Egg power redirected to server: {dampener_egg_power:.2f} units")
        print(f"   VPS allocation: {vps_allocation:.2f} units (11.33%)")
        print(f"   Server processing boost: {egg_processing_boost:.2f} units")
        print(f"   New server capacity: {self.server_egg_processing_power:.2f}x")
        
    def update_download_progress(self, download_id: str, downloaded_mb: float) -> bool:
        """Update download progress and check for completion"""
        if download_id not in self.active_downloads:
            return False
            
        download = self.active_downloads[download_id]
        download.downloaded_mb = downloaded_mb
        
        # Check if download is complete
        if downloaded_mb >= download.file_size_mb:
            return self.complete_download(download_id)
            
        return True
        
    def complete_download(self, download_id: str) -> bool:
        """Complete a download and remove dampener effect"""
        if download_id not in self.active_downloads:
            return False
            
        download = self.active_downloads[download_id]
        download.downloaded_mb = download.file_size_mb
        completion_time = time.time()
        
        # Calculate actual download time and average speed
        actual_duration = completion_time - download.started_timestamp
        actual_avg_speed = (download.file_size_mb * 8 * 1000) / actual_duration  # kbps
        
        # Determine if download was successful (completed reasonably fast)
        expected_duration = download.estimated_completion - download.started_timestamp
        success = actual_duration <= (expected_duration * 1.5)  # Within 150% of expected time
        
        # Record outcome for mining pool luck
        self.record_download_outcome(download.client_id, success)
        
        with self.lock:
            # Move to completed downloads
            self.completed_downloads.append(download)
            del self.active_downloads[download_id]
            
            # Remove from queue
            if download_id in self.download_queue:
                self.download_queue.remove(download_id)
                
        # Reapply dampener effect (may reduce or remove it)
        self._apply_dampener_effect()
        
        print(f"✅ Download completed: {download.download_type} ({download.file_size_mb} MB)")
        print(f"   Client: {download.client_id}")
        print(f"   Duration: {actual_duration:.1f}s")
        print(f"   Average speed: {actual_avg_speed:.1f} kbps")
        print(f"   Boost achieved: {download.boost_multiplier:.2f}x")
        print(f"   Server bandwidth returned: {download.server_allocation_returned:.2f} kbps")
        
        return True
        
    def expire_boosts(self):
        """Remove expired USER speed boosts and recalculate effects"""
        current_time = time.time()
        expired_boosts = []
        
        for boost_id, boost in self.active_boosts.items():
            if boost.active and (current_time - boost.applied_timestamp) > boost.duration_seconds:
                boost.active = False
                expired_boosts.append(boost_id)
                
                # Remove USER speed boost effect
                if boost.client_id in self.user_speed_boosts:
                    self.user_speed_boosts[boost.client_id] /= boost.multiplier
                    if abs(self.user_speed_boosts[boost.client_id] - 1.0) < 0.01:
                        del self.user_speed_boosts[boost.client_id]
                        
                    # Update active downloads for this client
                    for download in self.active_downloads.values():
                        if download.client_id == boost.client_id:
                            new_multiplier = self.user_speed_boosts.get(boost.client_id, 1.0)
                            download.boost_multiplier = new_multiplier
                            download.download_speed_kbps = download.base_speed_kbps * new_multiplier
                        
        # Clean up expired boosts
        for boost_id in expired_boosts:
            del self.active_boosts[boost_id]
            
        if expired_boosts:
            print(f"⏰ Expired {len(expired_boosts)} user speed boosts")
            
    def get_dampener_status(self) -> Dict:
        """Get current dampener system status"""
        current_dampener = self.calculate_current_dampener_rate()
        
        return {
            'dampener': {
                'current_rate': current_dampener,
                'base_rate': self.base_dampener_rate,
                'min_rate': self.min_dampener_rate,
                'max_rate': self.max_dampener_rate,
                'server_processing_power': self.server_egg_processing_power,
                'server_base_allocation': self.server_base_allocation,
                'processing_boost': self.dampener_processing_boost
            },
            'downloads': {
                'active_count': len(self.active_downloads),
                'queued_count': len(self.download_queue),
                'completed_count': len(self.completed_downloads),
                'active_downloads': [
                    {
                        'id': dl.download_id,
                        'client_id': dl.client_id,
                        'type': dl.download_type,
                        'size_mb': dl.file_size_mb,
                        'downloaded_mb': dl.downloaded_mb,
                        'progress': (dl.downloaded_mb / dl.file_size_mb) * 100,
                        'speed_kbps': dl.download_speed_kbps,
                        'base_speed_kbps': dl.base_speed_kbps,
                        'boost_multiplier': dl.boost_multiplier,
                        'priority': dl.priority,
                        'server_processing_contributed': dl.server_allocation_returned
                    } for dl in self.active_downloads.values()
                ]
            },
            'boosts': {
                'active_count': len([b for b in self.active_boosts.values() if b.active]),
                'active_boosts': [
                    {
                        'id': boost.boost_id,
                        'type': boost.boost_type,
                        'multiplier': boost.multiplier,
                        'client_id': boost.client_id,
                        'remaining_seconds': max(0, boost.duration_seconds - (time.time() - boost.applied_timestamp))
                    } for boost in self.active_boosts.values() if boost.active
                ]
            },
            'mining_luck': {
                'tracked_clients': len(self.client_luck),
                'client_luck_stats': [
                    {
                        'client_id': luck.client_id,
                        'total_shares': luck.total_shares,
                        'successful_downloads': luck.successful_downloads,
                        'failed_downloads': luck.failed_downloads,
                        'success_rate': luck.successful_downloads / max(1, luck.successful_downloads + luck.failed_downloads) * 100,
                        'luck_factor': luck.current_luck_factor,
                        'allocation_priority': luck.allocation_priority,
                        'streak_count': luck.streak_count,
                        'total_bandwidth_contributed': luck.total_bandwidth_contributed
                    } for luck in self.client_luck.values()
                ]
            }
        }
    
    def get_client_luck_display_info(self, client_id: str) -> Dict:
        """Get mining pool luck info for main app display (replaces sparkles system)"""
        luck = self._ensure_client_luck(client_id)
        
        return {
            'available': True,
            'luck_percentage': luck.current_luck_factor,  # Actual mining pool luck percentage
            'allocation_priority': luck.allocation_priority,
            'sparkles': 0,  # Keep for compatibility, but use 0 since we're replacing sparkles
            'eggs_won': luck.successful_downloads,
            'total_shares': luck.total_shares,
            'success_rate': (luck.successful_downloads / max(1, luck.successful_downloads + luck.failed_downloads)) * 100,
            'streak_count': luck.streak_count,
            'total_bandwidth_contributed': luck.total_bandwidth_contributed,
            'crocs_balance': 0,  # Will be integrated with token system
            'dinos_balance': 0,  # Will be integrated with token system
            'gat_balance': 0.0,  # Will be integrated with token system
            'server_synced': True  # Mining pool luck is always server-calculated
        }

class POBWEnhancedSystem:
    """Complete POBW system with bandwidth dampener"""
    
    def __init__(self, bandwidth_port: int = 8886, dashboard_port: int = 5002):
        # Core systems
        self.bandwidth_tracker = ServerBandwidthTracker(port=bandwidth_port)
        self.dampener_system = BandwidthDampenerSystem()
        
        # Configuration
        self.contribution_rate = 0.0000178  # 0.00178%
        self.dashboard_port = dashboard_port
        self.running = False
        
        # Flask dashboard
        self.flask_app = Flask(__name__)
        self.dashboard_thread = None
        self.update_thread = None
        
        # Statistics
        self.stats = {
            'total_downloads': 0,
            'total_bandwidth_saved': 0.0,
            'total_speed_boosts_applied': 0,
            'avg_download_boost': 0.0
        }
        
        self._setup_flask_dashboard()
        
        print("🚀 POBW Enhanced System with Bandwidth Dampener Initialized")
        print(f"   Contribution rate: {self.contribution_rate * 100:.5f}%")
        print(f"   Mining pool luck system: Active")
        print(f"   Dashboard: http://localhost:{dashboard_port}")
        
    def _setup_flask_dashboard(self):
        """Setup enhanced dashboard with dampener visualization"""
        
        @self.flask_app.route('/')
        def dashboard():
            return render_template_string(DAMPENER_DASHBOARD_HTML)
            
        @self.flask_app.route('/api/dampener_stats')
        def dampener_stats():
            # Get bandwidth stats
            bandwidth_stats = self.bandwidth_tracker.get_total_bandwidth_stats()
            active_clients = self.bandwidth_tracker.get_active_clients()
            
            # Get dampener status
            dampener_status = self.dampener_system.get_dampener_status()
            
            return jsonify({
                'bandwidth': {
                    'total_kbps': bandwidth_stats.get('total_bandwidth_kbps', 0),
                    'server_allocation_kbps': bandwidth_stats.get('server_allocation_kbps', 0),
                    'server_processing_boost': dampener_status['dampener']['processing_boost'],
                    'qualified_clients': len([c for c in active_clients if c['qualified_for_pobw']])
                },
                'dampener': dampener_status,
                'stats': self.stats
            })
            
    def start_system(self):
        """Start the enhanced POBW system"""
        if self.running:
            return
            
        print("\n🚀 Starting POBW Enhanced System...")
        
        # Start bandwidth tracking
        self.bandwidth_tracker.start_server()
        print("✅ Bandwidth tracker started")
        
        # Start dashboard
        self.dashboard_thread = threading.Thread(
            target=lambda: self.flask_app.run(
                host='0.0.0.0',
                port=self.dashboard_port,
                debug=False,
                use_reloader=False
            ),
            daemon=True
        )
        self.dashboard_thread.start()
        print(f"✅ Dashboard started on http://localhost:{self.dashboard_port}")
        
        # Start update thread
        self.update_thread = threading.Thread(target=self._update_loop, daemon=True)
        self.update_thread.start()
        print("✅ Update loop started")
        
        self.running = True
        
        # Start some mock clients
        self._start_mock_clients()
        
        print(f"\n🌟 Enhanced POBW System Ready!")
        print(f"   📊 Dashboard: http://localhost:{self.dashboard_port}")
        print(f"   🌊 Bandwidth dampener: Active")
        print(f"   ⚡ Speed boost system: Active")
        
    def _start_mock_clients(self):
        """Start mock clients for demonstration"""
        print("\n📡 Starting mock clients...")
        
        self.mock_clients = []
        for i in range(4):
            client = MockBandwidthClient(f"enhanced_client_{i+1}")
            client.connect_and_stream(duration=300)
            self.mock_clients.append(client)
            time.sleep(1)
            
    def _update_loop(self):
        """Main update loop for downloads and boosts"""
        while self.running:
            try:
                # Expire old boosts
                self.dampener_system.expire_boosts()
                
                # Simulate download progress
                self._simulate_download_progress()
                
                time.sleep(2)  # Update every 2 seconds
                
            except Exception as e:
                print(f"❌ Update loop error: {e}")
                
    def _simulate_download_progress(self):
        """Simulate download progress for demo purposes"""
        for download_id, download in list(self.dampener_system.active_downloads.items()):
            # Simulate download progress based on speed
            progress_mb = download.download_speed_kbps * 2 / (8 * 1000)  # 2 seconds of progress
            new_downloaded = min(download.file_size_mb, download.downloaded_mb + progress_mb)
            
            self.dampener_system.update_download_progress(download_id, new_downloaded)
            
    def simulate_download_session(self):
        """Simulate a complete download session with boosts"""
        print(f"\n🎬 SIMULATING DOWNLOAD SESSION WITH DAMPENER...")
        
        # Start multiple downloads
        download_sessions = [
            {"client": "enhanced_client_1", "type": "torrent", "size_mb": 500, "base_speed": 1000, "priority": 5},
            {"client": "enhanced_client_2", "type": "url", "size_mb": 150, "base_speed": 800, "priority": 3},
            {"client": "enhanced_client_3", "type": "torrent", "size_mb": 1200, "base_speed": 1500, "priority": 4},
        ]
        
        download_ids = []
        for session in download_sessions:
            download_id = self.dampener_system.start_download(
                session["client"], session["type"], session["size_mb"],
                session["base_speed"], session["priority"]
            )
            download_ids.append(download_id)
            time.sleep(1)
            
        # Apply some boosts
        print(f"\n⚡ APPLYING SPEED BOOSTS...")
        
        # Speed boost for client 1
        self.dampener_system.apply_boost("enhanced_client_1", "speed_boost", 1.5, 30)
        
        # Dampener reduction boost for client 3
        self.dampener_system.apply_boost("enhanced_client_3", "dampener_reduction", 1.3, 45)
        
        # Show status updates
        print(f"\n📊 DOWNLOAD SESSION PROGRESS:")
        for i in range(10):  # Monitor for 20 seconds
            time.sleep(2)
            status = self.dampener_system.get_dampener_status()
            
            print(f"\nUpdate {i+1}:")
            print(f"   🌊 Dampener rate: {status['dampener']['current_rate'] * 100:.1f}%")
            print(f"   🏢 Server allocation: {status['dampener']['server_allocation'] * 100:.1f}%")
            print(f"   📥 Active downloads: {status['downloads']['active_count']}")
            
            if status['downloads']['active_downloads']:
                for dl in status['downloads']['active_downloads'][:2]:  # Show first 2
                    print(f"      • {dl['type']}: {dl['progress']:.1f}% @ {dl['speed_kbps']:.0f} kbps ({dl['boost_multiplier']:.2f}x)")
                    
        return download_ids
        
    def get_system_status(self) -> Dict:
        """Get complete system status"""
        bandwidth_stats = self.bandwidth_tracker.get_total_bandwidth_stats()
        dampener_status = self.dampener_system.get_dampener_status()
        
        return {
            'bandwidth': bandwidth_stats,
            'dampener': dampener_status,
            'stats': self.stats,
            'system': {
                'running': self.running,
                'contribution_rate': self.contribution_rate
            }
        }
        
    def stop_system(self):
        """Stop the enhanced POBW system"""
        if not self.running:
            return
            
        print("\n🛑 Stopping Enhanced POBW System...")
        
        self.running = False
        
        # Stop mock clients
        for client in self.mock_clients:
            client.stop()
            
        self.bandwidth_tracker.stop_server()
        print("✅ System stopped")
    
    def get_luck_info(self, client_id: str = None) -> Dict:
        """Get luck info for main app display (replaces old sparkles system)"""
        try:
            # Use default client ID if not provided
            if not client_id:
                client_id = getattr(self, 'default_client_id', 'DEFAULT_CLIENT')
            
            # Get mining pool luck info from dampener system
            return self.dampener_system.get_client_luck_display_info(client_id)
            
        except Exception as e:
            print(f"Error getting luck info: {e}")
            return {
                'available': False,
                'luck_percentage': 0.0,
                'sparkles': 0,
                'eggs_won': 0
            }

# Enhanced Dashboard HTML
DAMPENER_DASHBOARD_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>POBW Bandwidth Dampener Dashboard</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 0; padding: 20px; background: #0a0a0a; color: #fff; }
        .dashboard { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
        .card { background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%); padding: 20px; border-radius: 15px; box-shadow: 0 8px 32px rgba(0,0,0,0.3); }
        .card h3 { margin-top: 0; color: #00ff88; border-bottom: 2px solid #00ff88; padding-bottom: 10px; text-align: center; }
        .metric { display: flex; justify-content: space-between; margin: 15px 0; padding: 10px; background: rgba(0,0,0,0.2); border-radius: 8px; }
        .metric-label { color: #ccc; font-weight: 500; }
        .metric-value { font-weight: bold; color: #00ff88; }
        .dampener-indicator { text-align: center; padding: 15px; background: linear-gradient(90deg, #ff6b35 0%, #f7931e 50%, #00ff88 100%); border-radius: 10px; margin: 10px 0; }
        .dampener-value { font-size: 2em; font-weight: bold; color: #fff; text-shadow: 2px 2px 4px rgba(0,0,0,0.5); }
        .download-item { padding: 10px; margin: 5px 0; background: rgba(0,255,136,0.1); border-radius: 8px; border-left: 4px solid #00ff88; }
        .boost-item { padding: 8px; margin: 4px 0; background: rgba(255,165,0,0.2); border-radius: 6px; border-left: 3px solid #ffa500; }
        h1 { text-align: center; color: #00ff88; margin-bottom: 30px; font-size: 2.5em; text-shadow: 0 0 20px rgba(0,255,136,0.5); }
        .live-wave { display: inline-block; width: 12px; height: 12px; background: #00ff88; border-radius: 50%; margin-right: 8px; animation: wave 2s infinite; }
        @keyframes wave { 0% { transform: scale(1); opacity: 1; } 50% { transform: scale(1.2); opacity: 0.7; } 100% { transform: scale(1); opacity: 1; } }
        .progress-bar { width: 100%; height: 20px; background: rgba(0,0,0,0.3); border-radius: 10px; overflow: hidden; margin: 5px 0; }
        .progress-fill { height: 100%; background: linear-gradient(90deg, #00ff88, #00cc77); transition: width 0.3s ease; }
    </style>
</head>
<body>
    <h1>🌊 POBW Bandwidth Dampener Dashboard</h1>
    
    <div class="dashboard">
        <div class="card">
            <h3><span class="live-wave"></span>78% Bandwidth Dampener</h3>
            <div class="dampener-indicator">
                <div class="dampener-value" id="dampener-rate">--</div>
                <div>Current Dampener Rate</div>
            </div>
            <div class="metric">
                <span class="metric-label">Base Rate:</span>
                <span class="metric-value" id="base-dampener">78.0%</span>
            </div>
            <div class="metric">
                <span class="metric-label">Server Processing:</span>
                <span class="metric-value" id="server-processing">--</span>
            </div>
            <div class="metric">
                <span class="metric-label">Processing Boost:</span>
                <span class="metric-value" id="processing-boost">-- units</span>
            </div>
        </div>

        <div class="card">
            <h3>🚀 Active Downloads</h3>
            <div class="metric">
                <span class="metric-label">Active:</span>
                <span class="metric-value" id="active-downloads">--</span>
            </div>
            <div class="metric">
                <span class="metric-label">Completed:</span>
                <span class="metric-value" id="completed-downloads">--</span>
            </div>
            <div class="client-list" id="download-list" style="max-height: 250px; overflow-y: auto;">
                <div style="text-align: center; color: #666;">No active downloads</div>
            </div>
        </div>

        <div class="card">
            <h3>⚡ Speed Boosts</h3>
            <div class="metric">
                <span class="metric-label">Active Boosts:</span>
                <span class="metric-value" id="active-boosts">--</span>
            </div>
            <div class="metric">
                <span class="metric-label">Avg Speed Increase:</span>
                <span class="metric-value" id="avg-boost">--</span>
            </div>
            <div class="client-list" id="boost-list" style="max-height: 200px; overflow-y: auto;">
                <div style="text-align: center; color: #666;">No active boosts</div>
            </div>
        </div>

        <div class="card">
            <h3>📊 Bandwidth Stats</h3>
            <div class="metric">
                <span class="metric-label">Total Bandwidth:</span>
                <span class="metric-value" id="total-bandwidth">-- kbps</span>
            </div>
            <div class="metric">
                <span class="metric-label">Qualified Clients:</span>
                <span class="metric-value" id="qualified-clients">--</span>
            </div>
            <div class="metric">
                <span class="metric-label">Server Processing:</span>
                <span class="metric-value" id="server-processing-power">--</span>
            </div>
            <div class="metric">
                <span class="metric-label">User Speed Boosts:</span>
                <span class="metric-value" id="user-speed-boosts">--</span>
            </div>
        </div>
    </div>

    <script>
        function updateDashboard() {
            fetch('/api/dampener_stats')
                .then(response => response.json())
                .then(data => {
                    // Dampener stats
                    const dampenerRate = data.dampener.dampener.current_rate * 100;
                    document.getElementById('dampener-rate').textContent = dampenerRate.toFixed(1) + '%';
                    document.getElementById('server-processing').textContent = data.dampener.dampener.server_processing_power.toFixed(2) + 'x';
                    document.getElementById('processing-boost').textContent = data.dampener.dampener.processing_boost.toFixed(2) + ' units';
                    
                    // Download stats
                    document.getElementById('active-downloads').textContent = data.dampener.downloads.active_count;
                    document.getElementById('completed-downloads').textContent = data.dampener.downloads.completed_count;
                    
                    // Update download list
                    const downloadList = document.getElementById('download-list');
                    if (data.dampener.downloads.active_downloads && data.dampener.downloads.active_downloads.length > 0) {
                        downloadList.innerHTML = data.dampener.downloads.active_downloads.map(dl => {
                            const progressPercent = dl.progress.toFixed(1);
                            return `<div class="download-item">
                                <strong>${dl.type.toUpperCase()}</strong> (${dl.size_mb}MB)<br>
                                <div class="progress-bar">
                                    <div class="progress-fill" style="width: ${progressPercent}%"></div>
                                </div>
                                ${progressPercent}% @ ${dl.speed_kbps.toFixed(0)} kbps (${dl.boost_multiplier.toFixed(2)}x boost)
                            </div>`;
                        }).join('');
                    } else {
                        downloadList.innerHTML = '<div style="text-align: center; color: #666;">No active downloads</div>';
                    }
                    
                    // Boost stats
                    document.getElementById('active-boosts').textContent = data.dampener.boosts.active_count;
                    
                    // Update boost list
                    const boostList = document.getElementById('boost-list');
                    if (data.dampener.boosts.active_boosts && data.dampener.boosts.active_boosts.length > 0) {
                        boostList.innerHTML = data.dampener.boosts.active_boosts.map(boost => 
                            `<div class="boost-item">
                                <strong>${boost.type}</strong><br>
                                ${boost.multiplier.toFixed(2)}x - ${Math.ceil(boost.remaining_seconds)}s left
                            </div>`
                        ).join('');
                        
                        const avgBoost = data.dampener.boosts.active_boosts.reduce((sum, b) => sum + b.multiplier, 0) / data.dampener.boosts.active_boosts.length;
                        document.getElementById('avg-boost').textContent = avgBoost.toFixed(2) + 'x';
                    } else {
                        boostList.innerHTML = '<div style="text-align: center; color: #666;">No active boosts</div>';
                        document.getElementById('avg-boost').textContent = '1.00x';
                    }
                    
                    // Bandwidth stats
                    document.getElementById('total-bandwidth').textContent = data.bandwidth.total_kbps.toFixed(1) + ' kbps';
                    document.getElementById('qualified-clients').textContent = data.bandwidth.qualified_clients;
                    document.getElementById('server-processing-power').textContent = data.dampener.dampener.server_processing_power.toFixed(2) + 'x';
                    document.getElementById('user-speed-boosts').textContent = data.dampener.boosts.active_count;
                })
                .catch(error => {
                    console.error('Error updating dashboard:', error);
                });
        }
        
        // Update every 2 seconds for real-time feel
        setInterval(updateDashboard, 2000);
        
        // Initial load
        updateDashboard();
    </script>
</body>
</html>
'''

def main():
    """Demo of POBW system with 78% bandwidth dampener"""
    print("🌊 POBW BANDWIDTH DAMPENER SYSTEM DEMO")
    print("=" * 60)
    print("Features:")
    print("• 0.00178% continuous bandwidth contribution")
    print("• 78% bandwidth dampener during downloads")
    print("• Dynamic server allocation reduction")
    print("• Speed boosts affecting dampener intensity")
    print("• Real-time download speed optimization")
    print("=" * 60)
    
    # Initialize enhanced system
    system = POBWEnhancedSystem()
    
    try:
        # Start the system
        system.start_system()
        time.sleep(5)
        
        # Run download session demo
        download_ids = system.simulate_download_session()
        
        # Show final status
        print(f"\n📊 FINAL DAMPENER SYSTEM STATUS:")
        status = system.get_system_status()
        
        dampener_status = status['dampener']['dampener']
        print(f"   🌊 Dampener rate: {dampener_status['current_rate'] * 100:.1f}%")
        print(f"   🏢 Server allocation: {dampener_status['server_allocation'] * 100:.1f}%")
        print(f"   📈 Bandwidth returned to users: {dampener_status['allocation_reduction'] * 100:.1f}%")
        print(f"   📥 Downloads completed: {status['dampener']['downloads']['completed_count']}")
        print(f"   ⚡ Speed boosts applied: {status['dampener']['boosts']['active_count']}")
        
        # Keep running for demo
        print(f"\n🌐 Enhanced dashboard: http://localhost:{system.dashboard_port}")
        print(f"✨ Bandwidth dampener system active!")
        print(f"Press Ctrl+C to stop...")
        
        while True:
            time.sleep(10)
            live_status = system.dampener_system.get_dampener_status()
            active_downloads = live_status['downloads']['active_count']
            current_dampener = live_status['dampener']['current_rate'] * 100
            print(f"📈 Live: {active_downloads} downloads active, {current_dampener:.1f}% dampener rate")
            
    except KeyboardInterrupt:
        print(f"\n🛑 Stopping dampener system...")
        
    finally:
        system.stop_system()
        print(f"✅ POBW Bandwidth Dampener Demo completed!")

if __name__ == "__main__":
    main()