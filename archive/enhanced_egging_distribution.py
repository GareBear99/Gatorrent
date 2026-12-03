#!/usr/bin/env python3
"""
Enhanced Egging Distribution System
Manages equal distribution among active eggers not in queue, with simultaneous seeding/egging for torrents
"""

import time
import json
import threading
import os
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime
from enum import Enum

class ActivityState(Enum):
    IDLE = "idle"
    DOWNLOADING = "downloading" 
    SEEDING_ONLY = "seeding_only"
    SEEDING_AND_EGGING = "seeding_and_egging"
    EGGING_ONLY = "egging_only"

class EggingDistributionManager:
    """Manages egging distribution with queue awareness and activity states"""
    
    def __init__(self, server_sync_manager, app_instance=None):
        self.server_sync = server_sync_manager
        self.app = app_instance
        self.config_file = "egging_distribution_config.json"
        self.config = self.load_config()
        
        # Activity tracking
        self.active_downloads = {}  # download_id -> download_info
        self.active_seeds = {}      # torrent_id -> seed_info
        self.active_eggers = set()  # Set of client_ids actively egging
        self.download_queue = []    # List of queued downloads
        
        # Egging settings per client
        self.client_settings = {
            "egging_on_downloads": True,   # Checkbox: Enable egging during downloads
            "seeding_enabled": True,       # Checkbox: Enable seeding for torrents
            "simultaneous_seeding_egging": True  # Split bandwidth between seeding and egging
        }
        
        # Bandwidth allocation
        self.bandwidth_splits = {
            "download_egging_ratio": 0.78,    # 78% of download speed for egging during active downloads
            "seeding_split_ratio": 0.5,       # 50% seeding, 50% egging when both active
            "pure_egging_allocation": 5.0,    # 5 Mbps when only egging
            "active_queue_feedback_ratio": 0.78,  # 78% base ratio for active download queue egging
            "base_feedback_percentage": 78.0   # Base percentage before boost adjustments
        }
        
        # Distribution tracking
        self.egg_distribution_pool = 0.0    # Total eggs available for distribution
        self.last_distribution_time = 0
        self.distribution_interval = 10.0   # Distribute every 10 seconds
        self.distribution_history = []
        
        # Boost tracking system
        self.active_boosts = self.config.get("active_boosts", {})  # client_id -> boost_info
        self.boost_types = self.config.get("boost_types", {
            "30_day_starter": {"name": "30-Day Starter Bonus", "percentage": 20.0, "duration": 30 * 24 * 3600},
            "premium_boost": {"name": "Premium Speed Boost", "percentage": 15.0, "duration": 7 * 24 * 3600},
            "achievement_boost": {"name": "Achievement Bonus", "percentage": 10.0, "duration": 24 * 3600},
            "lucky_boost": {"name": "Lucky Sparkle Boost", "percentage": 25.0, "duration": 3600}
        })
        
        # Threading
        self.distribution_thread = None
        self.is_running = False
        
        print(f"🥚 Enhanced Egging Distribution Manager initialized")
        print(f"   Settings: Downloads={self.client_settings['egging_on_downloads']}, Seeding={self.client_settings['seeding_enabled']}")
    
    def load_config(self) -> Dict:
        """Load egging distribution configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading egging distribution config: {e}")
        
        return {
            "client_settings": {
                "egging_on_downloads": True,
                "seeding_enabled": True,
                "simultaneous_seeding_egging": True
            },
            "bandwidth_splits": {
                "download_egging_ratio": 0.78,
                "seeding_split_ratio": 0.5,
                "pure_egging_allocation": 5.0,
                "active_queue_feedback_ratio": 0.78,
                "base_feedback_percentage": 78.0
            },
            "distribution_history": [],
            "total_eggs_distributed": 0.0,
            "active_egger_stats": {},
            "active_boosts": {},
            "boost_types": {
                "30_day_starter": {"name": "30-Day Starter Bonus", "percentage": 20.0, "duration": 30 * 24 * 3600},
                "premium_boost": {"name": "Premium Speed Boost", "percentage": 15.0, "duration": 7 * 24 * 3600},
                "achievement_boost": {"name": "Achievement Bonus", "percentage": 10.0, "duration": 24 * 3600},
                "lucky_boost": {"name": "Lucky Sparkle Boost", "percentage": 25.0, "duration": 3600}
            }
        }
    
    def save_config(self):
        """Save egging distribution configuration"""
        try:
            config_data = {
                "client_settings": self.client_settings,
                "bandwidth_splits": self.bandwidth_splits,
                "distribution_history": self.distribution_history[-100:],  # Keep last 100
                "total_eggs_distributed": sum([d.get("total_distributed", 0) for d in self.distribution_history]),
                "active_egger_stats": self.get_egger_statistics(),
                "active_boosts": self.active_boosts,
                "boost_types": self.boost_types,
                "last_updated": time.time()
            }
            
            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving egging distribution config: {e}")
    
    def update_client_settings(self, settings: Dict):
        """Update client egging settings"""
        self.client_settings.update(settings)
        self.save_config()
        print(f"⚙️ Updated egging settings: {settings}")
    
    def get_client_activity_state(self, client_id: str) -> ActivityState:
        """Determine current activity state for a client"""
        # Check if client is in active download queue
        is_downloading = any(d.get("client_id") == client_id for d in self.active_downloads.values())
        
        if is_downloading:
            if self.client_settings["egging_on_downloads"]:
                return ActivityState.DOWNLOADING  # Will egg during download
            else:
                return ActivityState.IDLE  # No egging during downloads
        
        # Check if client is seeding
        is_seeding = any(s.get("client_id") == client_id for s in self.active_seeds.values())
        
        if is_seeding:
            if self.client_settings["seeding_enabled"]:
                if self.client_settings["simultaneous_seeding_egging"]:
                    return ActivityState.SEEDING_AND_EGGING  # Both activities
                else:
                    return ActivityState.SEEDING_ONLY  # Only seeding
            else:
                return ActivityState.IDLE  # Seeding disabled
        
        # Client is idle, can do pure egging
        return ActivityState.EGGING_ONLY
    
    def get_eligible_eggers(self) -> List[str]:
        """Get list of clients eligible for egging based on activity state"""
        eligible = []
        active_queue_eggers = []
        non_queue_eggers = []
        
        for client_id in self.active_eggers:
            state = self.get_client_activity_state(client_id)
            is_in_queue = any(d.get("client_id") == client_id for d in self.active_downloads.values())
            
            # Only include clients that can egg in their current state
            if state in [ActivityState.DOWNLOADING, ActivityState.SEEDING_AND_EGGING, ActivityState.EGGING_ONLY]:
                if is_in_queue and state == ActivityState.DOWNLOADING:
                    # Clients in active download queue with egging enabled
                    active_queue_eggers.append(client_id)
                else:
                    # Clients not in queue or doing other activities
                    non_queue_eggers.append(client_id)
        
        # Return combined list with priority: active queue eggers first
        eligible = active_queue_eggers + non_queue_eggers
        
        print(f"🥚 Eligible eggers: {len(eligible)} total ({len(active_queue_eggers)} in queue, {len(non_queue_eggers)} not in queue)")
        return eligible
    
    def add_boost(self, client_id: str, boost_type: str, custom_percentage: float = None, custom_duration: float = None):
        """Add a boost to a client"""
        if boost_type in self.boost_types:
            boost_info = self.boost_types[boost_type].copy()
        else:
            boost_info = {"name": "Custom Boost", "percentage": 10.0, "duration": 3600}
        
        if custom_percentage is not None:
            boost_info["percentage"] = custom_percentage
        if custom_duration is not None:
            boost_info["duration"] = custom_duration
            
        boost_info["start_time"] = time.time()
        boost_info["expires_at"] = time.time() + boost_info["duration"]
        boost_info["boost_type"] = boost_type
        
        if client_id not in self.active_boosts:
            self.active_boosts[client_id] = []
        
        self.active_boosts[client_id].append(boost_info)
        
        print(f"🚀 Added {boost_info['name']} ({boost_info['percentage']}%) to {client_id} for {boost_info['duration']/3600:.1f} hours")
        self.save_config()
    
    def get_active_boosts(self, client_id: str) -> List[Dict]:
        """Get all active boosts for a client"""
        if client_id not in self.active_boosts:
            return []
        
        current_time = time.time()
        active = []
        
        for boost in self.active_boosts[client_id]:
            if boost["expires_at"] > current_time:
                active.append(boost)
        
        # Clean expired boosts
        self.active_boosts[client_id] = active
        
        return active
    
    def calculate_total_boost_percentage(self, client_id: str) -> float:
        """Calculate total boost percentage for a client (boosts stack)"""
        active_boosts = self.get_active_boosts(client_id)
        total_boost = sum(boost["percentage"] for boost in active_boosts)
        return total_boost
    
    def calculate_adjusted_egging_percentage(self, client_id: str) -> float:
        """Calculate adjusted egging percentage after boost reductions"""
        base_percentage = self.bandwidth_splits["base_feedback_percentage"]  # 78%
        boost_percentage = self.calculate_total_boost_percentage(client_id)
        
        # Boosts reduce the egging percentage (you keep more bandwidth)
        adjusted_percentage = max(0.0, base_percentage - boost_percentage)
        
        return adjusted_percentage
    
    def calculate_active_queue_egging_contribution(self, client_id: str, current_download_speed: float) -> float:
        """Calculate egging contribution from a client in active download queue with boost adjustments"""
        if not any(d.get("client_id") == client_id for d in self.active_downloads.values()):
            return 0.0
        
        # Get adjusted percentage based on active boosts
        adjusted_percentage = self.calculate_adjusted_egging_percentage(client_id)
        feedback_ratio = adjusted_percentage / 100.0  # Convert to decimal
        
        egging_contribution = current_download_speed * feedback_ratio
        
        # Log the calculation
        boost_percentage = self.calculate_total_boost_percentage(client_id)
        if boost_percentage > 0:
            print(f"📊 {client_id}: {current_download_speed:.2f} Mbps × {adjusted_percentage:.1f}% (78% - {boost_percentage:.1f}% boost) = {egging_contribution:.2f} Mbps egging")
        else:
            print(f"📊 {client_id}: {current_download_speed:.2f} Mbps × {adjusted_percentage:.1f}% = {egging_contribution:.2f} Mbps egging")
        
        # Cap at 5 Mbps
        return min(egging_contribution, 5.0)
    
    def calculate_bandwidth_allocation(self, client_id: str, base_speed: float, is_in_active_queue: bool = None) -> Dict[str, float]:
        """Calculate bandwidth allocation for a client based on activity state with active queue feedback"""
        state = self.get_client_activity_state(client_id)
        
        # Check if client is in active download queue if not explicitly provided
        if is_in_active_queue is None:
            is_in_active_queue = any(d.get("client_id") == client_id for d in self.active_downloads.values())
        
        allocation = {
            "total_available": base_speed,
            "egging_bandwidth": 0.0,
            "seeding_bandwidth": 0.0,
            "download_bandwidth": 0.0,
            "activity_state": state.value,
            "is_in_active_queue": is_in_active_queue,
            "active_queue_egging_feedback": 0.0
        }
        
        if state == ActivityState.DOWNLOADING:
            # During download: allocate adjusted percentage for egging based on boosts
            adjusted_percentage = self.calculate_adjusted_egging_percentage(client_id)
            boost_percentage = self.calculate_total_boost_percentage(client_id)
            
            feedback_ratio = adjusted_percentage / 100.0
            active_queue_egging = base_speed * feedback_ratio
            
            # Cap the egging allocation at 5 Mbps maximum
            egging_allocation = min(active_queue_egging, 5.0)
            
            allocation["egging_bandwidth"] = egging_allocation
            allocation["download_bandwidth"] = base_speed - egging_allocation
            allocation["active_queue_egging_feedback"] = egging_allocation
            allocation["boost_percentage"] = boost_percentage
            allocation["adjusted_egging_percentage"] = adjusted_percentage
            
            if boost_percentage > 0:
                print(f"📥 Active queue egging: {client_id} - {egging_allocation:.2f} Mbps ({adjusted_percentage:.1f}% of {base_speed:.1f} Mbps, reduced by {boost_percentage:.1f}% boost)")
            else:
                print(f"📥 Active queue egging: {client_id} - {egging_allocation:.2f} Mbps ({adjusted_percentage:.1f}% of {base_speed:.1f} Mbps)")
            
        elif state == ActivityState.SEEDING_AND_EGGING:
            # Split bandwidth between seeding and egging
            split_ratio = self.bandwidth_splits["seeding_split_ratio"]
            allocation["seeding_bandwidth"] = base_speed * split_ratio
            allocation["egging_bandwidth"] = base_speed * (1 - split_ratio)
            
        elif state == ActivityState.SEEDING_ONLY:
            # All bandwidth for seeding
            allocation["seeding_bandwidth"] = base_speed
            
        elif state == ActivityState.EGGING_ONLY:
            # All available bandwidth for egging (up to limit)
            allocation["egging_bandwidth"] = min(base_speed, self.bandwidth_splits["pure_egging_allocation"])
            
        return allocation
    
    def add_active_download(self, download_id: str, client_id: str, download_info: Dict):
        """Add a download to active queue"""
        self.active_downloads[download_id] = {
            "client_id": client_id,
            "download_id": download_id,
            "start_time": time.time(),
            "download_info": download_info
        }
        
        print(f"📥 Added active download: {download_id} for client {client_id}")
        self.update_egger_states()
    
    def update_download_speed(self, download_id: str, current_speed_mbps: float):
        """Update current download speed for active queue egging feedback calculation"""
        if download_id in self.active_downloads:
            self.active_downloads[download_id]["current_speed"] = current_speed_mbps
            self.active_downloads[download_id]["last_speed_update"] = time.time()
            
            client_id = self.active_downloads[download_id]["client_id"]
            
            # Calculate immediate egging feedback
            egging_feedback = self.calculate_active_queue_egging_contribution(client_id, current_speed_mbps)
            
            print(f"⚡ Download speed update: {download_id} - {current_speed_mbps:.2f} Mbps → {egging_feedback:.2f} Mbps egging feedback")
            
            # Record the speed for server sync tracking
            if self.server_sync:
                self.server_sync.record_download_speed(current_speed_mbps)
    
    def remove_active_download(self, download_id: str):
        """Remove a download from active queue"""
        if download_id in self.active_downloads:
            client_id = self.active_downloads[download_id]["client_id"]
            
            # Log final egging contribution before removal
            final_speed = self.active_downloads[download_id].get("current_speed", 0.0)
            if final_speed > 0:
                total_contribution = self.calculate_active_queue_egging_contribution(client_id, final_speed)
                print(f"📥 Download completed: {download_id} - Final egging contribution: {total_contribution:.2f} Mbps")
            
            del self.active_downloads[download_id]
            print(f"📥 Removed active download: {download_id} for client {client_id}")
            self.update_egger_states()
    
    def add_active_seed(self, torrent_id: str, client_id: str, seed_info: Dict):
        """Add a torrent to active seeding"""
        self.active_seeds[torrent_id] = {
            "client_id": client_id,
            "torrent_id": torrent_id,
            "start_time": time.time(),
            "seed_info": seed_info
        }
        
        print(f"🌱 Added active seed: {torrent_id} for client {client_id}")
        self.update_egger_states()
    
    def remove_active_seed(self, torrent_id: str):
        """Remove a torrent from active seeding"""
        if torrent_id in self.active_seeds:
            client_id = self.active_seeds[torrent_id]["client_id"]
            del self.active_seeds[torrent_id]
            print(f"🌱 Removed active seed: {torrent_id} for client {client_id}")
            self.update_egger_states()
    
    def register_egger(self, client_id: str):
        """Register a client as an active egger"""
        self.active_eggers.add(client_id)
        print(f"🥚 Registered egger: {client_id}")
        self.update_egger_states()
    
    def unregister_egger(self, client_id: str):
        """Unregister a client from active egging"""
        self.active_eggers.discard(client_id)
        print(f"🥚 Unregistered egger: {client_id}")
        self.update_egger_states()
    
    def update_egger_states(self):
        """Update all egger states and redistribute if needed"""
        if time.time() - self.last_distribution_time > self.distribution_interval:
            self.distribute_eggs()
    
    def distribute_eggs(self):
        """Distribute available eggs equally among eligible eggers"""
        eligible_eggers = self.get_eligible_eggers()
        
        if not eligible_eggers:
            return
        
        # Calculate total eggs available for distribution
        server_data = self.server_sync.get_ui_display_data()
        available_eggs = server_data.get("dinos", 0) + server_data.get("crocs", 0)
        
        if available_eggs <= 0:
            return
        
        # Equal distribution among eligible eggers
        eggs_per_egger = available_eggs / len(eligible_eggers)
        
        # Create distribution record
        distribution = {
            "timestamp": time.time(),
            "total_available": available_eggs,
            "eligible_eggers": len(eligible_eggers),
            "eggs_per_egger": eggs_per_egger,
            "egger_allocations": {},
            "total_distributed": 0.0
        }
        
        # Calculate total active queue egging contributions
        total_active_queue_contribution = 0.0
        active_queue_contributions = {}
        
        # Allocate eggs to each eligible egger
        for client_id in eligible_eggers:
            state = self.get_client_activity_state(client_id)
            is_in_active_queue = any(d.get("client_id") == client_id for d in self.active_downloads.values())
            
            # Get client's current bandwidth allocation
            avg_speed = self.server_sync.get_average_download_speed()
            
            # If client is actively downloading, use their current download speed for calculation
            current_speed = avg_speed
            if is_in_active_queue:
                # Try to get actual current download speed for this client
                download_info = next((d for d in self.active_downloads.values() if d.get("client_id") == client_id), None)
                if download_info and "current_speed" in download_info:
                    current_speed = download_info["current_speed"]
            
            bandwidth_allocation = self.calculate_bandwidth_allocation(client_id, current_speed, is_in_active_queue)
            
            # Calculate egging contribution and actual allocation
            egging_bandwidth = bandwidth_allocation["egging_bandwidth"]
            active_queue_feedback = bandwidth_allocation.get("active_queue_egging_feedback", 0.0)
            
            # For active queue clients, their egging power comes from their download feedback
            if is_in_active_queue and state == ActivityState.DOWNLOADING:
                # Active queue clients contribute 11.33% of their download speed back to egging
                queue_contribution = self.calculate_active_queue_egging_contribution(client_id, current_speed)
                active_queue_contributions[client_id] = queue_contribution
                total_active_queue_contribution += queue_contribution
                
                # Their allocation is based on their feedback contribution
                bandwidth_multiplier = min(queue_contribution / 5.0, 1.0) if queue_contribution > 0 else 0.0
                actual_egg_allocation = eggs_per_egger * bandwidth_multiplier
                
                print(f"📥 Active queue egger {client_id}: {queue_contribution:.2f} Mbps feedback → {actual_egg_allocation:.2f} eggs")
            else:
                # Non-queue clients use standard bandwidth allocation
                bandwidth_multiplier = min(egging_bandwidth / 5.0, 1.0) if egging_bandwidth > 0 else 0.0
                actual_egg_allocation = eggs_per_egger * bandwidth_multiplier
            
            distribution["egger_allocations"][client_id] = {
                "base_allocation": eggs_per_egger,
                "bandwidth_allocation": egging_bandwidth,
                "bandwidth_multiplier": bandwidth_multiplier,
                "actual_allocation": actual_egg_allocation,
                "activity_state": state.value,
                "is_in_active_queue": is_in_active_queue,
                "active_queue_feedback": active_queue_feedback,
                "queue_contribution": active_queue_contributions.get(client_id, 0.0)
            }
            
            distribution["total_distributed"] += actual_egg_allocation
        
        # Add active queue statistics to distribution
        distribution["active_queue_stats"] = {
            "total_contribution": total_active_queue_contribution,
            "active_queue_eggers": len(active_queue_contributions),
            "contributions": active_queue_contributions
        }
        
        # Record the distribution
        self.distribution_history.append(distribution)
        self.last_distribution_time = time.time()
        
        print(f"🥚 Distributed {available_eggs} eggs among {len(eligible_eggers)} eggers")
        print(f"   Eggs per egger: {eggs_per_egger:.2f}")
        print(f"   Total distributed: {distribution['total_distributed']:.2f}")
        
        # Notify server sync system of the distribution
        self.server_sync.notify_callbacks("egg_distribution", distribution)
        
        self.save_config()
        return distribution
    
    def get_egger_statistics(self) -> Dict:
        """Get statistics for all active eggers"""
        stats = {}
        
        for client_id in self.active_eggers:
            state = self.get_client_activity_state(client_id)
            avg_speed = self.server_sync.get_average_download_speed()
            bandwidth_allocation = self.calculate_bandwidth_allocation(client_id, avg_speed)
            
            # Calculate recent distributions for this egger
            recent_distributions = []
            for dist in self.distribution_history[-10:]:  # Last 10 distributions
                if client_id in dist.get("egger_allocations", {}):
                    recent_distributions.append(dist["egger_allocations"][client_id]["actual_allocation"])
            
            stats[client_id] = {
                "activity_state": state.value,
                "bandwidth_allocation": bandwidth_allocation,
                "recent_egg_allocations": recent_distributions,
                "average_allocation": sum(recent_distributions) / len(recent_distributions) if recent_distributions else 0.0,
                "total_allocations": len(recent_distributions),
                "is_downloading": any(d.get("client_id") == client_id for d in self.active_downloads.values()),
                "is_seeding": any(s.get("client_id") == client_id for s in self.active_seeds.values())
            }
        
        return stats
    
    def start_distribution_manager(self):
        """Start the automatic egg distribution system"""
        if self.is_running:
            return
        
        self.is_running = True
        self.distribution_thread = threading.Thread(target=self._distribution_loop, daemon=True)
        self.distribution_thread.start()
        
        print(f"🥚 Egg distribution manager started")
    
    def stop_distribution_manager(self):
        """Stop the automatic egg distribution system"""
        self.is_running = False
        if self.distribution_thread:
            self.distribution_thread.join(timeout=10)
        
        print(f"🥚 Egg distribution manager stopped")
    
    def _distribution_loop(self):
        """Main distribution loop"""
        while self.is_running:
            try:
                self.distribute_eggs()
                time.sleep(self.distribution_interval)
            except Exception as e:
                print(f"❌ Distribution loop error: {e}")
                time.sleep(self.distribution_interval)
    
    def get_current_status(self) -> Dict:
        """Get current distribution system status"""
        eligible_eggers = self.get_eligible_eggers()
        
        return {
            "active_eggers": len(self.active_eggers),
            "eligible_eggers": len(eligible_eggers),
            "active_downloads": len(self.active_downloads),
            "active_seeds": len(self.active_seeds),
            "last_distribution": self.last_distribution_time,
            "distribution_interval": self.distribution_interval,
            "client_settings": self.client_settings,
            "bandwidth_splits": self.bandwidth_splits,
            "recent_distributions": len(self.distribution_history[-10:]),
            "is_running": self.is_running,
            "egger_stats": self.get_egger_statistics()
        }
    
    def force_distribution(self) -> Dict:
        """Force immediate egg distribution"""
        print("🥚 Forcing immediate egg distribution...")
        return self.distribute_eggs()
    
    def demo_boost_system(self, client_id: str):
        """Demonstrate the boost system with examples"""
        print(f"\n🚀 Boost System Demo for {client_id}:")
        
        # Show baseline (no boosts)
        base_percentage = self.calculate_adjusted_egging_percentage(client_id)
        print(f"  Base egging: {base_percentage:.1f}% (no boosts)")
        
        # Add 30-day starter boost
        self.add_boost(client_id, "30_day_starter")
        starter_percentage = self.calculate_adjusted_egging_percentage(client_id)
        print(f"  With 30-day starter (20%): {starter_percentage:.1f}% egging")
        
        # Add premium boost on top
        self.add_boost(client_id, "premium_boost")
        premium_percentage = self.calculate_adjusted_egging_percentage(client_id)
        total_boosts = self.calculate_total_boost_percentage(client_id)
        print(f"  With stacked boosts ({total_boosts:.0f}%): {premium_percentage:.1f}% egging")
        
        # Show example with download speed
        example_speed = 50.0  # 50 Mbps download
        egging_contribution = self.calculate_active_queue_egging_contribution(client_id, example_speed)
        print(f"  Example: {example_speed} Mbps download → {egging_contribution:.2f} Mbps to egging")
        print(f"  User keeps: {example_speed - egging_contribution:.2f} Mbps for downloading\n")
