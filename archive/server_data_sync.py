#!/usr/bin/env python3
"""
Server Data Synchronization System
Manages dynamic updates of DINOs/CROCs based on server-backed data linked to client IDs
"""

import json
import time
import threading
import requests
import os
from typing import Dict, Optional, List, Callable
from datetime import datetime

class ServerDataSyncManager:
    """Manages synchronization of client ID data with server"""
    
    def __init__(self, user_id_manager, app_instance=None):
        self.user_id_manager = user_id_manager
        self.app = app_instance
        self.config_file = "server_sync_config.json"
        self.config = self.load_config()
        
        # Server data cache
        self.server_data = {
            "dinos": 0,
            "crocs": 0,
            "gat_tokens": 0.0,
            "sparkles": 0.0,
            "luck_percentage": 0.0,
            "total_contributions": 0.0,
            "last_activity": 0,
            "client_rank": 0,
            "achievements": []
        }
        
        # Sync settings
        self.sync_interval = 5.0  # Sync every 5 seconds
        self.is_syncing = False
        self.sync_thread = None
        self.last_sync_time = 0
        self.sync_failures = 0
        self.max_sync_failures = 5
        
        # Speed tracking for adaptive siphon percentage
        self.download_speeds = []  # Store recent download speeds
        self.upload_speeds = []    # Store recent upload speeds
        self.max_speed_samples = 20  # Keep last 20 speed measurements
        
        # Callbacks for UI updates
        self.update_callbacks = []
        
        # Server endpoints
        self.server_endpoints = [
            "https://gatorrent-server.com/api/sync",
            "https://backup-gat-server.com/api/sync", 
            "http://localhost:8080/api/sync"
        ]
        
        print(f"🔄 Server Data Sync Manager initialized")
        print(f"   User ID: {self.user_id_manager.user_id}")
        print(f"   Sync interval: {self.sync_interval}s")
    
    def load_config(self) -> Dict:
        """Load sync configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading sync config: {e}")
        
        return {
            "last_sync_time": 0,
            "sync_failures": 0,
            "total_syncs": 0,
            "average_download_speed": 0.0,
            "average_upload_speed": 0.0,
            "adaptive_siphon_percentage": 2.0,
            "sync_history": []
        }
    
    def save_config(self):
        """Save sync configuration"""
        try:
            config_data = {
                "last_sync_time": self.last_sync_time,
                "sync_failures": self.sync_failures,
                "total_syncs": self.config.get("total_syncs", 0) + 1,
                "average_download_speed": self.get_average_download_speed(),
                "average_upload_speed": self.get_average_upload_speed(),
                "adaptive_siphon_percentage": self.calculate_adaptive_siphon_percentage(),
                "sync_history": self.config.get("sync_history", [])[-50:],  # Keep last 50 syncs
                "last_updated": time.time(),
                "server_data_cache": self.server_data
            }
            
            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving sync config: {e}")
    
    def register_update_callback(self, callback: Callable):
        """Register a callback for when data updates occur"""
        self.update_callbacks.append(callback)
    
    def unregister_update_callback(self, callback: Callable):
        """Unregister an update callback"""
        if callback in self.update_callbacks:
            self.update_callbacks.remove(callback)
    
    def notify_callbacks(self, data_type: str, new_data: Dict):
        """Notify all registered callbacks of data updates"""
        for callback in self.update_callbacks:
            try:
                callback(data_type, new_data)
            except Exception as e:
                print(f"⚠️ Error in update callback: {e}")
    
    def record_download_speed(self, speed_mbps: float):
        """Record a download speed measurement"""
        if speed_mbps > 0:
            self.download_speeds.append(speed_mbps)
            if len(self.download_speeds) > self.max_speed_samples:
                self.download_speeds.pop(0)
            print(f"📊 Recorded download speed: {speed_mbps:.2f} Mbps")
    
    def record_upload_speed(self, speed_mbps: float):
        """Record an upload speed measurement"""
        if speed_mbps > 0:
            self.upload_speeds.append(speed_mbps)
            if len(self.upload_speeds) > self.max_speed_samples:
                self.upload_speeds.pop(0)
            print(f"📊 Recorded upload speed: {speed_mbps:.2f} Mbps")
    
    def get_average_download_speed(self) -> float:
        """Get average download speed from recent measurements"""
        if not self.download_speeds:
            return 0.0
        return sum(self.download_speeds) / len(self.download_speeds)
    
    def get_average_upload_speed(self) -> float:
        """Get average upload speed from recent measurements"""
        if not self.upload_speeds:
            return 0.0
        return sum(self.upload_speeds) / len(self.upload_speeds)
    
    def calculate_adaptive_siphon_percentage(self) -> float:
        """Calculate adaptive siphon percentage based on average speeds"""
        avg_download = self.get_average_download_speed()
        avg_upload = self.get_average_upload_speed()
        
        if avg_download == 0 and avg_upload == 0:
            return 2.0  # Default 2%
        
        # Use the higher of download or upload speed for calculation
        primary_speed = max(avg_download, avg_upload)
        
        # Calculate percentage based on speed (higher speed = lower percentage for same absolute bandwidth)
        # Target: Allocate up to 5 Mbps, but cap at 2% of total speed
        target_allocation_mbps = 5.0  # Max 5 Mbps allocation
        percentage = min((target_allocation_mbps / primary_speed) * 100, 2.0) if primary_speed > 0 else 2.0
        
        # Ensure minimum of 0.5% and maximum of 2%
        return max(0.5, min(percentage, 2.0))
    
    def get_speed_caps(self) -> Dict[str, float]:
        """Get speed caps based on download type and current speeds"""
        avg_download = self.get_average_download_speed()
        avg_upload = self.get_average_upload_speed()
        
        # Base caps
        url_download_cap = 5.0  # 5 Mbps for URL downloads
        torrent_download_cap = 5.0  # 5 Mbps for torrent downloads
        upload_cap = 5.0  # 5 Mbps for uploads
        
        # If we have speed data, adjust caps to be reasonable percentage
        if avg_download > 0:
            adaptive_download_cap = min(avg_download * 0.02, 5.0)  # Max 2% of average, capped at 5 Mbps
            url_download_cap = min(url_download_cap, adaptive_download_cap)
            torrent_download_cap = min(torrent_download_cap, adaptive_download_cap)
        
        if avg_upload > 0:
            adaptive_upload_cap = min(avg_upload * 0.02, 5.0)  # Max 2% of average, capped at 5 Mbps
            upload_cap = min(upload_cap, adaptive_upload_cap)
        
        return {
            "url_download": url_download_cap,
            "torrent_download": torrent_download_cap,
            "upload": upload_cap,
            "adaptive_percentage": self.calculate_adaptive_siphon_percentage()
        }
    
    def start_sync(self):
        """Start the synchronization thread"""
        if self.is_syncing:
            return
        
        self.is_syncing = True
        self.sync_thread = threading.Thread(target=self._sync_loop, daemon=True)
        self.sync_thread.start()
        
        print(f"🔄 Server data synchronization started")
    
    def stop_sync(self):
        """Stop the synchronization thread"""
        self.is_syncing = False
        if self.sync_thread:
            self.sync_thread.join(timeout=10)
        
        print(f"🔄 Server data synchronization stopped")
    
    def _sync_loop(self):
        """Main synchronization loop"""
        while self.is_syncing:
            try:
                self.sync_with_server()
                time.sleep(self.sync_interval)
            except Exception as e:
                print(f"❌ Sync loop error: {e}")
                time.sleep(self.sync_interval)
    
    def sync_with_server(self) -> Dict:
        """Synchronize data with server"""
        if not self.user_id_manager.user_id:
            return {"success": False, "error": "No user ID available"}
        
        sync_data = {
            "user_id": self.user_id_manager.user_id,
            "server_key": self.user_id_manager.server_key,
            "client_info": {
                "version": "1.0.0",
                "platform": "desktop",
                "last_activity": time.time()
            },
            "speed_data": {
                "average_download_speed": self.get_average_download_speed(),
                "average_upload_speed": self.get_average_upload_speed(),
                "recent_download_speeds": self.download_speeds[-5:],  # Last 5 measurements
                "recent_upload_speeds": self.upload_speeds[-5:]
            },
            "request_data": [
                "dinos",
                "crocs", 
                "gat_tokens",
                "sparkles",
                "luck_percentage",
                "total_contributions",
                "client_rank",
                "achievements"
            ],
            "timestamp": time.time()
        }
        
        # Try each server endpoint
        for endpoint in self.server_endpoints:
            try:
                response = requests.post(
                    endpoint,
                    json=sync_data,
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get("success"):
                        # Update server data
                        old_data = self.server_data.copy()
                        self.server_data.update(data.get("client_data", {}))
                        
                        # Check for changes and notify callbacks
                        changes = self._detect_changes(old_data, self.server_data)
                        if changes:
                            self.notify_callbacks("server_data_updated", {
                                "changes": changes,
                                "full_data": self.server_data
                            })
                        
                        # Update sync statistics
                        self.last_sync_time = time.time()
                        self.sync_failures = 0
                        
                        # Record sync history
                        sync_record = {
                            "timestamp": time.time(),
                            "endpoint": endpoint,
                            "data_received": list(changes.keys()) if changes else [],
                            "status": "success"
                        }
                        
                        if "sync_history" not in self.config:
                            self.config["sync_history"] = []
                        self.config["sync_history"].append(sync_record)
                        
                        self.save_config()
                        
                        print(f"✅ Synced with server ({endpoint})")
                        if changes:
                            for key, change in changes.items():
                                print(f"   {key}: {change['old']} → {change['new']}")
                        
                        return {
                            "success": True,
                            "changes": changes,
                            "server_data": self.server_data,
                            "endpoint": endpoint
                        }
                    else:
                        print(f"⚠️ Server sync failed: {data.get('error')}")
                        continue
                
            except requests.exceptions.RequestException as e:
                print(f"⚠️ Sync failed to {endpoint}: {e}")
                continue
        
        # If all servers failed
        self.sync_failures += 1
        if self.sync_failures >= self.max_sync_failures:
            print(f"❌ Max sync failures reached ({self.max_sync_failures})")
            # Could implement exponential backoff here
        
        return {"success": False, "error": "All sync endpoints failed"}
    
    def _detect_changes(self, old_data: Dict, new_data: Dict) -> Dict:
        """Detect changes between old and new data"""
        changes = {}
        
        for key in ["dinos", "crocs", "gat_tokens", "sparkles", "luck_percentage", "total_contributions", "client_rank"]:
            old_value = old_data.get(key, 0)
            new_value = new_data.get(key, 0)
            
            if old_value != new_value:
                changes[key] = {
                    "old": old_value,
                    "new": new_value,
                    "change": new_value - old_value if isinstance(new_value, (int, float)) else None
                }
        
        return changes
    
    def get_current_data(self) -> Dict:
        """Get current synchronized data"""
        speed_caps = self.get_speed_caps()
        
        return {
            "server_data": self.server_data.copy(),
            "sync_status": {
                "last_sync_time": self.last_sync_time,
                "sync_failures": self.sync_failures,
                "is_syncing": self.is_syncing,
                "sync_interval": self.sync_interval
            },
            "speed_data": {
                "average_download_speed": self.get_average_download_speed(),
                "average_upload_speed": self.get_average_upload_speed(),
                "adaptive_siphon_percentage": self.calculate_adaptive_siphon_percentage(),
                "speed_caps": speed_caps,
                "recent_downloads": self.download_speeds[-5:],
                "recent_uploads": self.upload_speeds[-5:]
            },
            "user_info": {
                "user_id": self.user_id_manager.user_id,
                "validation_status": self.user_id_manager.validation_status
            }
        }
    
    def force_sync(self) -> Dict:
        """Force an immediate sync with server"""
        print("🔄 Forcing immediate server sync...")
        return self.sync_with_server()
    
    def get_ui_display_data(self) -> Dict:
        """Get data formatted for UI display"""
        current_data = self.get_current_data()
        server_data = current_data["server_data"]
        speed_data = current_data["speed_data"]
        sync_status = current_data["sync_status"]
        
        # Format display strings
        last_sync_str = "Never"
        if sync_status["last_sync_time"] > 0:
            sync_age = time.time() - sync_status["last_sync_time"]
            if sync_age < 60:
                last_sync_str = f"{int(sync_age)}s ago"
            elif sync_age < 3600:
                last_sync_str = f"{int(sync_age/60)}m ago"
            else:
                last_sync_str = f"{int(sync_age/3600)}h ago"
        
        return {
            "dinos": int(server_data.get("dinos", 0)),
            "crocs": int(server_data.get("crocs", 0)),
            "gat_tokens": float(server_data.get("gat_tokens", 0.0)),
            "sparkles": float(server_data.get("sparkles", 0.0)),
            "luck_percentage": float(server_data.get("luck_percentage", 0.0)),
            "client_rank": int(server_data.get("client_rank", 0)),
            "adaptive_siphon_percentage": speed_data["adaptive_siphon_percentage"],
            "speed_caps": speed_data["speed_caps"],
            "average_speeds": {
                "download": speed_data["average_download_speed"],
                "upload": speed_data["average_upload_speed"]
            },
            "sync_info": {
                "last_sync": last_sync_str,
                "failures": sync_status["sync_failures"],
                "is_active": sync_status["is_syncing"]
            }
        }