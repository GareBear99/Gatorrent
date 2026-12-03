#!/usr/bin/env python3
"""
Egg-Based Download Rate Limiter
Downloads are limited by the rate at which users have eggs available
"""

import time
import threading
import json
import os
from typing import Dict, Optional, Tuple
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EggBasedDownloadLimiter:
    """Controls download speeds based on egg availability"""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.egg_wallet_file = f"egg_wallet_{user_id}.json"
        
        # Egg inventory
        self.egg_inventory = {
            "total_eggs": 0,
            "reserved_eggs": 0,  # Eggs reserved for ongoing downloads
            "available_eggs": 0,  # Eggs available for new downloads
            "last_updated": time.time()
        }
        
        # Active downloads and their egg consumption
        self.active_downloads = {}  # download_id -> download_info
        
        # Egg consumption rates (eggs per MB downloaded)
        self.egg_consumption_rates = {
            "torrent": 0.1,      # 0.1 eggs per MB for torrents
            "youtube": 0.15,     # 0.15 eggs per MB for YouTube (higher quality)
            "direct": 0.08,      # 0.08 eggs per MB for direct downloads
            "streaming": 0.2     # 0.2 eggs per MB for streaming (premium)
        }
        
        # Speed limits based on egg availability
        self.speed_tiers = {
            "no_eggs": 0.1,      # 0.1 MB/s (very slow) when no eggs
            "few_eggs": 1.0,     # 1 MB/s when < 10 eggs
            "some_eggs": 5.0,    # 5 MB/s when 10-50 eggs
            "many_eggs": 15.0,   # 15 MB/s when 50+ eggs
            "unlimited": 50.0    # 50 MB/s when 200+ eggs
        }
        
        # Load existing egg inventory
        self._load_egg_inventory()
        
        # Background thread for egg consumption
        self.consumption_thread = None
        self.is_running = False
        
        logger.info(f"Egg-based download limiter initialized for user {user_id}")
        logger.info(f"Current egg inventory: {self.egg_inventory['available_eggs']} available")
    
    def _load_egg_inventory(self):
        """Load egg inventory from file"""
        try:
            if os.path.exists(self.egg_wallet_file):
                with open(self.egg_wallet_file, 'r') as f:
                    saved_data = json.load(f)
                    self.egg_inventory.update(saved_data)
                    logger.info(f"Loaded {self.egg_inventory['total_eggs']} eggs from inventory")
            else:
                # Start with 10 free eggs for new users
                self.egg_inventory = {
                    "total_eggs": 10,
                    "reserved_eggs": 0,
                    "available_eggs": 10,
                    "last_updated": time.time()
                }
                self._save_egg_inventory()
                logger.info("New user - granted 10 starter eggs")
        except Exception as e:
            logger.error(f"Failed to load egg inventory: {e}")
    
    def _save_egg_inventory(self):
        """Save egg inventory to file"""
        try:
            with open(self.egg_wallet_file, 'w') as f:
                json.dump(self.egg_inventory, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save egg inventory: {e}")
    
    def add_eggs(self, count: int, source: str = "unknown"):
        """Add eggs to inventory"""
        self.egg_inventory['total_eggs'] += count
        self.egg_inventory['available_eggs'] += count
        self.egg_inventory['last_updated'] = time.time()
        self._save_egg_inventory()
        
        logger.info(f"🥚 +{count} eggs added from {source} (Total: {self.egg_inventory['total_eggs']})")
    
    def get_download_speed_limit(self, download_type: str = "torrent") -> float:
        """Get maximum download speed based on available eggs"""
        available = self.egg_inventory['available_eggs']
        
        if available >= 200:
            return self.speed_tiers["unlimited"]
        elif available >= 50:
            return self.speed_tiers["many_eggs"]
        elif available >= 10:
            return self.speed_tiers["some_eggs"]
        elif available >= 1:
            return self.speed_tiers["few_eggs"]
        else:
            return self.speed_tiers["no_eggs"]
    
    def can_start_download(self, download_id: str, download_type: str, estimated_size_mb: float) -> Tuple[bool, str]:
        """Check if user has enough eggs to start a download"""
        consumption_rate = self.egg_consumption_rates.get(download_type, 0.1)
        estimated_eggs_needed = estimated_size_mb * consumption_rate
        
        if self.egg_inventory['available_eggs'] < 1:
            return False, f"Need at least 1 egg to start download (have {self.egg_inventory['available_eggs']})"
        
        # Reserve minimum eggs for the download
        eggs_to_reserve = min(estimated_eggs_needed, self.egg_inventory['available_eggs'] * 0.5)
        
        if eggs_to_reserve < 0.5:
            return False, f"Not enough eggs for {download_type} download ({estimated_eggs_needed:.1f} needed, {self.egg_inventory['available_eggs']:.1f} available)"
        
        return True, f"Can start download (will reserve {eggs_to_reserve:.1f} eggs)"
    
    def start_download(self, download_id: str, download_type: str, estimated_size_mb: float, name: str) -> Dict:
        """Start a download and reserve eggs for it"""
        can_start, message = self.can_start_download(download_id, download_type, estimated_size_mb)
        
        if not can_start:
            return {"success": False, "error": message}
        
        consumption_rate = self.egg_consumption_rates.get(download_type, 0.1)
        estimated_eggs_needed = estimated_size_mb * consumption_rate
        eggs_to_reserve = min(estimated_eggs_needed, self.egg_inventory['available_eggs'] * 0.5)
        
        # Reserve eggs for this download
        self.egg_inventory['available_eggs'] -= eggs_to_reserve
        self.egg_inventory['reserved_eggs'] += eggs_to_reserve
        
        # Track the download
        download_info = {
            "download_id": download_id,
            "name": name,
            "type": download_type,
            "estimated_size_mb": estimated_size_mb,
            "downloaded_mb": 0.0,
            "eggs_consumed": 0.0,
            "eggs_reserved": eggs_to_reserve,
            "consumption_rate": consumption_rate,
            "max_speed": self.get_download_speed_limit(download_type),
            "started_at": time.time(),
            "last_update": time.time()
        }
        
        self.active_downloads[download_id] = download_info
        self._save_egg_inventory()
        
        logger.info(f"🚀 Started download: {name}")
        logger.info(f"   Reserved {eggs_to_reserve:.1f} eggs (Rate: {consumption_rate} eggs/MB)")
        logger.info(f"   Max speed: {download_info['max_speed']:.1f} MB/s")
        
        # Start consumption monitoring if not already running
        if not self.is_running:
            self.start_consumption_monitoring()
        
        return {
            "success": True,
            "download_info": download_info,
            "max_speed_mbps": download_info['max_speed']
        }
    
    def update_download_progress(self, download_id: str, downloaded_mb: float) -> Optional[float]:
        """Update download progress and consume eggs. Returns new speed limit or None if download should stop"""
        if download_id not in self.active_downloads:
            return None
        
        download_info = self.active_downloads[download_id]
        
        # Calculate eggs consumed for new data
        new_data_mb = downloaded_mb - download_info['downloaded_mb']
        eggs_consumed = new_data_mb * download_info['consumption_rate']
        
        # Check if we have enough reserved eggs
        if download_info['eggs_reserved'] >= eggs_consumed:
            # Consume eggs from reserved amount
            download_info['eggs_reserved'] -= eggs_consumed
            download_info['eggs_consumed'] += eggs_consumed
            download_info['downloaded_mb'] = downloaded_mb
            download_info['last_update'] = time.time()
            
            # Update reserved eggs in inventory
            self.egg_inventory['reserved_eggs'] -= eggs_consumed
            
            # Get current speed limit based on remaining eggs
            current_speed_limit = self.get_download_speed_limit(download_info['type'])
            download_info['max_speed'] = current_speed_limit
            
            self._save_egg_inventory()
            
            return current_speed_limit
        else:
            # Not enough eggs - slow down dramatically or stop
            logger.warning(f"⚠️ Low eggs for {download_info['name']} - slowing download")
            return self.speed_tiers["no_eggs"]
    
    def finish_download(self, download_id: str, final_size_mb: float = None):
        """Complete a download and release any unused reserved eggs"""
        if download_id not in self.active_downloads:
            return
        
        download_info = self.active_downloads[download_id]
        
        # Release unused reserved eggs back to available
        unused_eggs = download_info['eggs_reserved']
        if unused_eggs > 0:
            self.egg_inventory['available_eggs'] += unused_eggs
            self.egg_inventory['reserved_eggs'] -= unused_eggs
        
        # Final size update if provided
        if final_size_mb:
            self.update_download_progress(download_id, final_size_mb)
        
        total_eggs_used = download_info['eggs_consumed']
        
        logger.info(f"✅ Finished download: {download_info['name']}")
        logger.info(f"   Total eggs consumed: {total_eggs_used:.2f}")
        logger.info(f"   Unused eggs returned: {unused_eggs:.2f}")
        
        # Remove from active downloads
        del self.active_downloads[download_id]
        self._save_egg_inventory()
    
    def start_consumption_monitoring(self):
        """Start background thread for egg consumption monitoring"""
        if self.is_running:
            return
        
        self.is_running = True
        self.consumption_thread = threading.Thread(target=self._consumption_loop, daemon=True)
        self.consumption_thread.start()
        logger.info("Started egg consumption monitoring")
    
    def stop_consumption_monitoring(self):
        """Stop background monitoring"""
        self.is_running = False
        if self.consumption_thread and self.consumption_thread.is_alive():
            self.consumption_thread.join(timeout=5)
        logger.info("Stopped egg consumption monitoring")
    
    def _consumption_loop(self):
        """Background loop to monitor egg consumption"""
        while self.is_running:
            try:
                current_time = time.time()
                
                # Check for stale downloads and clean them up
                stale_downloads = []
                for download_id, download_info in self.active_downloads.items():
                    if current_time - download_info['last_update'] > 300:  # 5 minutes stale
                        stale_downloads.append(download_id)
                
                # Clean up stale downloads
                for download_id in stale_downloads:
                    logger.warning(f"🧹 Cleaning up stale download: {self.active_downloads[download_id]['name']}")
                    self.finish_download(download_id)
                
                # Update speed limits for active downloads based on current egg levels
                for download_info in self.active_downloads.values():
                    new_speed = self.get_download_speed_limit(download_info['type'])
                    if new_speed != download_info['max_speed']:
                        download_info['max_speed'] = new_speed
                        logger.info(f"🔄 Speed updated for {download_info['name']}: {new_speed:.1f} MB/s")
                
                time.sleep(10)  # Check every 10 seconds
                
            except Exception as e:
                logger.error(f"Error in consumption monitoring: {e}")
                time.sleep(5)
    
    def get_status(self) -> Dict:
        """Get current status of egg-based download system"""
        return {
            "user_id": self.user_id,
            "egg_inventory": self.egg_inventory.copy(),
            "active_downloads": len(self.active_downloads),
            "download_details": list(self.active_downloads.values()),
            "speed_tiers": self.speed_tiers.copy(),
            "consumption_rates": self.egg_consumption_rates.copy(),
            "current_max_speed": self.get_download_speed_limit()
        }


if __name__ == "__main__":
    # Test the egg-based download limiter
    print("🥚 Testing Egg-Based Download Limiter")
    
    limiter = EggBasedDownloadLimiter("test_user")
    
    # Add some eggs
    limiter.add_eggs(25, "testing")
    
    # Test download start
    result = limiter.start_download("test_dl", "torrent", 100.0, "Test Movie.mkv")
    print(f"Start result: {result}")
    
    # Simulate download progress
    for progress in [10, 25, 50, 75, 90, 100]:
        speed = limiter.update_download_progress("test_dl", progress)
        print(f"Progress {progress}MB - Speed limit: {speed:.1f} MB/s")
    
    # Finish download
    limiter.finish_download("test_dl", 100.0)
    
    # Show final status
    status = limiter.get_status()
    print(f"Final status: {status}")