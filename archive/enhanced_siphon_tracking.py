#!/usr/bin/env python3
"""
Enhanced Siphon Tracking System
Provides accurate bandwidth monitoring, real-time statistics, and website integration
"""

import time
import json
import threading
import os
import psutil
import requests
import hashlib
import uuid
import random
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
import websocket
from dataclasses import dataclass, asdict
import queue
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class SiphonSession:
    """Detailed siphon session tracking"""
    session_id: str
    download_id: str
    download_name: str
    siphon_type: str  # "download", "url_download", "seeding"
    platform: str  # "torrent", "youtube", "soundcloud", etc.
    
    # Bandwidth tracking
    total_bandwidth_mb: float = 0.0
    siphon_bandwidth_mb: float = 0.0
    current_speed_mbps: float = 0.0
    siphon_speed_mbps: float = 0.0
    current_speed_kbps: float = 0.0
    siphon_speed_kbps: float = 0.0
    siphon_percentage: float = 0.0
    
    # Timing
    start_time: float = 0.0
    last_update: float = 0.0
    duration_seconds: float = 0.0
    
    # Rewards
    eggs_generated: float = 0.0
    gat_earned: float = 0.0
    contribution_score: float = 0.0
    
    # Status
    is_active: bool = True
    status: str = "active"  # "active", "paused", "completed", "error"


class EnhancedSiphonTracker:
    """Enhanced siphon tracking with real-time monitoring and website integration"""
    
    def __init__(self, user_id: str, website_url: str = None, api_token: str = None):
        self.user_id = user_id
        self.website_url = website_url or "https://gatorrent.com"
        self.api_token = api_token
        self.client_id = str(uuid.uuid4())
        
        # Session tracking
        self.active_sessions: Dict[str, SiphonSession] = {}
        self.completed_sessions: List[SiphonSession] = []
        self.session_history_file = "siphon_sessions.json"
        
        # Real-time monitoring
        self.monitoring_thread = None
        self.is_monitoring = False
        self.update_interval = 1.0  # Update every second for accuracy
        
        # Statistics
        self.session_stats = {
            "total_sessions": 0,
            "total_bandwidth_contributed": 0.0,
            "total_eggs_generated": 0.0,
            "total_gat_earned": 0.0,
            "session_duration": 0.0,
            "average_siphon_percentage": 0.0,
            "last_sync_time": 0.0
        }
        
        # Website integration
        self.websocket_connection = None
        self.sync_queue = queue.Queue()
        self.is_connected_to_website = False
        self.last_heartbeat = 0.0
        
        # System monitoring
        self.system_monitor = SystemResourceMonitor()
        
        logger.info(f"Enhanced Siphon Tracker initialized for user {user_id}")
        
    def start_monitoring(self):
        """Start real-time siphon monitoring"""
        if self.is_monitoring:
            return
            
        self.is_monitoring = True
        self.monitoring_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self.monitoring_thread.start()
        
        # Start website connection if available
        if self.api_token:
            threading.Thread(target=self._connect_to_website, daemon=True).start()
            
        logger.info("Enhanced siphon monitoring started")
        
    def stop_monitoring(self):
        """Stop siphon monitoring"""
        self.is_monitoring = False
        self.is_connected_to_website = False
        
        if self.websocket_connection:
            self.websocket_connection.close()
            
        if self.monitoring_thread:
            self.monitoring_thread.join(timeout=5)
            
        # Save final session data
        self._save_session_history()
        
        logger.info("Enhanced siphon monitoring stopped")
        
    def start_siphon_session(self, download_id: str, download_name: str, 
                           siphon_type: str, platform: str = "unknown",
                           siphon_percentage: float = 2.0) -> str:
        """Start tracking a new siphon session"""
        session_id = f"{download_id}_{int(time.time())}_{random.randint(1000,9999)}"
        
        session = SiphonSession(
            session_id=session_id,
            download_id=download_id,
            download_name=download_name,
            siphon_type=siphon_type,
            platform=platform,
            siphon_percentage=siphon_percentage,
            start_time=time.time(),
            last_update=time.time()
        )
        
        self.active_sessions[session_id] = session
        self.session_stats["total_sessions"] += 1
        
        logger.info(f"Started siphon session: {download_name} ({siphon_type})")
        
        # Notify website if connected
        self._queue_website_update("session_started", {
            "session_id": session_id,
            "download_name": download_name,
            "siphon_type": siphon_type,
            "platform": platform
        })
        
        return session_id
        
    def update_siphon_session(self, session_id: str, current_speed_mbps: float,
                            total_bytes_transferred: int = 0):
        """Update siphon session with real-time data"""
        if session_id not in self.active_sessions:
            return
            
        session = self.active_sessions[session_id]
        current_time = time.time()
        time_delta = current_time - session.last_update
        
        # Update speed and bandwidth
        session.current_speed_mbps = current_speed_mbps
        session.siphon_speed_mbps = current_speed_mbps * (session.siphon_percentage / 100.0)
        
        # Also track in kbps for detailed monitoring
        session.current_speed_kbps = current_speed_mbps * 1000.0
        session.siphon_speed_kbps = session.siphon_speed_mbps * 1000.0
        
        # Calculate bandwidth contribution for this update cycle
        if time_delta > 0:
            bandwidth_mb_this_cycle = (session.siphon_speed_mbps / 8.0) * time_delta  # Mbps to MB/s
            session.siphon_bandwidth_mb += bandwidth_mb_this_cycle
            session.total_bandwidth_mb = total_bytes_transferred / (1024 * 1024) if total_bytes_transferred else session.siphon_bandwidth_mb
            
            # Update statistics
            self.session_stats["total_bandwidth_contributed"] += bandwidth_mb_this_cycle
            
        # Update timing
        session.last_update = current_time
        session.duration_seconds = current_time - session.start_time
        
        # Calculate rewards (simplified formula)
        session.eggs_generated = session.siphon_bandwidth_mb * 0.1  # 0.1 eggs per MB
        session.gat_earned = session.eggs_generated * 0.01  # 0.01 GAT per egg
        session.contribution_score = session.siphon_bandwidth_mb * session.duration_seconds / 3600  # MB*hours
        
        # Update global stats
        self.session_stats["total_eggs_generated"] = sum(s.eggs_generated for s in self.active_sessions.values())
        self.session_stats["total_gat_earned"] = sum(s.gat_earned for s in self.active_sessions.values())
        
    def complete_siphon_session(self, session_id: str, status: str = "completed"):
        """Complete and archive a siphon session"""
        if session_id not in self.active_sessions:
            return
            
        session = self.active_sessions[session_id]
        session.is_active = False
        session.status = status
        session.duration_seconds = time.time() - session.start_time
        
        # Move to completed sessions
        self.completed_sessions.append(session)
        del self.active_sessions[session_id]
        
        logger.info(f"Completed siphon session: {session.download_name} - {session.siphon_bandwidth_mb:.2f} MB contributed")
        
        # Notify website
        self._queue_website_update("session_completed", {
            "session_id": session_id,
            "bandwidth_contributed": session.siphon_bandwidth_mb,
            "eggs_generated": session.eggs_generated,
            "duration": session.duration_seconds
        })
        
        # Save to history
        self._save_session_history()
        
    def get_total_siphon_rate_kbps(self) -> float:
        """Get current total siphon rate in kbps across all active sessions"""
        return sum(s.siphon_speed_kbps for s in self.active_sessions.values())
    
    def get_real_time_stats(self) -> Dict:
        """Get comprehensive real-time statistics"""
        current_time = time.time()
        
        # Calculate active session stats
        active_speed_total = sum(s.siphon_speed_mbps for s in self.active_sessions.values())
        active_speed_total_kbps = sum(s.siphon_speed_kbps for s in self.active_sessions.values())
        active_bandwidth_total = sum(s.siphon_bandwidth_mb for s in self.active_sessions.values())
        
        # Calculate session duration
        total_session_time = sum(s.duration_seconds for s in self.active_sessions.values())
        if self.completed_sessions:
            total_session_time += sum(s.duration_seconds for s in self.completed_sessions)
            
        # System resources
        system_stats = self.system_monitor.get_current_stats()
        
        return {
            "client_id": self.client_id,
            "user_id": self.user_id,
            "timestamp": current_time,
            "active_sessions": {
                "count": len(self.active_sessions),
                "total_speed_mbps": active_speed_total,
                "total_speed_kbps": active_speed_total_kbps,
                "total_bandwidth_mb": active_bandwidth_total,
                "sessions": [asdict(session) for session in self.active_sessions.values()]
            },
            "session_totals": {
                "completed_sessions": len(self.completed_sessions),
                "total_sessions": len(self.active_sessions) + len(self.completed_sessions),
                "total_bandwidth_contributed": self.session_stats["total_bandwidth_contributed"],
                "total_eggs_generated": self.session_stats["total_eggs_generated"],
                "total_gat_earned": self.session_stats["total_gat_earned"],
                "total_session_time": total_session_time
            },
            "system_stats": system_stats,
            "website_connection": {
                "connected": self.is_connected_to_website,
                "last_heartbeat": self.last_heartbeat,
                "last_sync": self.session_stats["last_sync_time"]
            }
        }
        
    def _monitoring_loop(self):
        """Main monitoring loop for real-time updates"""
        while self.is_monitoring:
            try:
                current_time = time.time()
                
                # Update all active sessions
                for session_id in list(self.active_sessions.keys()):
                    session = self.active_sessions[session_id]
                    
                    # Check for inactive sessions (no updates for 30 seconds)
                    if current_time - session.last_update > 30:
                        logger.warning(f"Session {session_id} appears inactive, completing...")
                        self.complete_siphon_session(session_id, "timeout")
                        continue
                        
                # Send heartbeat to website
                if self.is_connected_to_website and current_time - self.last_heartbeat > 30:
                    self._send_heartbeat()
                    
                # Process website sync queue
                self._process_sync_queue()
                
                time.sleep(self.update_interval)
                
            except Exception as e:
                logger.error(f"Monitoring loop error: {e}")
                time.sleep(5)
                
    def _connect_to_website(self):
        """Connect to website WebSocket for real-time updates"""
        if not self.api_token:
            return
            
        try:
            ws_url = f"{self.website_url.replace('http', 'ws')}/ws/client/{self.client_id}"
            
            def on_message(ws, message):
                try:
                    data = json.loads(message)
                    self._handle_website_message(data)
                except Exception as e:
                    logger.error(f"WebSocket message error: {e}")
                    
            def on_error(ws, error):
                logger.error(f"WebSocket error: {error}")
                self.is_connected_to_website = False
                
            def on_close(ws, close_status_code, close_msg):
                logger.info("WebSocket connection closed")
                self.is_connected_to_website = False
                
            def on_open(ws):
                logger.info("Connected to website WebSocket")
                self.is_connected_to_website = True
                self.last_heartbeat = time.time()
                
                # Send authentication
                ws.send(json.dumps({
                    "type": "authenticate",
                    "token": self.api_token,
                    "client_id": self.client_id,
                    "user_id": self.user_id
                }))
                
            self.websocket_connection = websocket.WebSocketApp(
                ws_url,
                header={"Authorization": f"Bearer {self.api_token}"},
                on_open=on_open,
                on_message=on_message,
                on_error=on_error,
                on_close=on_close
            )
            
            self.websocket_connection.run_forever()
            
        except Exception as e:
            logger.error(f"Failed to connect to website: {e}")
            self.is_connected_to_website = False
            
    def _handle_website_message(self, data: Dict):
        """Handle messages from website"""
        message_type = data.get("type")
        
        if message_type == "auth_success":
            logger.info("Successfully authenticated with website")
            self._send_initial_sync()
            
        elif message_type == "sync_request":
            self._send_full_stats_sync()
            
        elif message_type == "siphon_config_update":
            # Update siphon configuration from website
            config = data.get("config", {})
            self._apply_siphon_config(config)
            
        elif message_type == "ping":
            # Respond to ping
            self.websocket_connection.send(json.dumps({"type": "pong"}))
            
    def _send_heartbeat(self):
        """Send heartbeat to website"""
        if not self.websocket_connection or not self.is_connected_to_website:
            return
            
        try:
            heartbeat_data = {
                "type": "heartbeat",
                "timestamp": time.time(),
                "client_id": self.client_id,
                "active_sessions": len(self.active_sessions),
                "total_bandwidth": self.session_stats["total_bandwidth_contributed"]
            }
            
            self.websocket_connection.send(json.dumps(heartbeat_data))
            self.last_heartbeat = time.time()
            
        except Exception as e:
            logger.error(f"Heartbeat error: {e}")
            self.is_connected_to_website = False
            
    def _send_full_stats_sync(self):
        """Send complete statistics to website"""
        if not self.websocket_connection or not self.is_connected_to_website:
            return
            
        try:
            stats = self.get_real_time_stats()
            sync_data = {
                "type": "full_sync",
                "timestamp": time.time(),
                "stats": stats
            }
            
            self.websocket_connection.send(json.dumps(sync_data))
            self.session_stats["last_sync_time"] = time.time()
            
        except Exception as e:
            logger.error(f"Stats sync error: {e}")
            
    def _queue_website_update(self, update_type: str, data: Dict):
        """Queue update for website"""
        update = {
            "type": update_type,
            "timestamp": time.time(),
            "data": data
        }
        
        try:
            self.sync_queue.put_nowait(update)
        except queue.Full:
            logger.warning("Sync queue full, dropping update")
            
    def _process_sync_queue(self):
        """Process queued website updates"""
        if not self.is_connected_to_website:
            return
            
        try:
            while not self.sync_queue.empty():
                update = self.sync_queue.get_nowait()
                self.websocket_connection.send(json.dumps(update))
        except queue.Empty:
            pass
        except Exception as e:
            logger.error(f"Sync queue processing error: {e}")
            
    def _save_session_history(self):
        """Save session history to file"""
        try:
            history_data = {
                "user_id": self.user_id,
                "client_id": self.client_id,
                "last_updated": time.time(),
                "completed_sessions": [asdict(s) for s in self.completed_sessions[-100:]],  # Keep last 100
                "statistics": self.session_stats
            }
            
            with open(self.session_history_file, 'w') as f:
                json.dump(history_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save session history: {e}")
            
    def _load_session_history(self):
        """Load session history from file"""
        try:
            if os.path.exists(self.session_history_file):
                with open(self.session_history_file, 'r') as f:
                    history_data = json.load(f)
                    
                # Load completed sessions
                for session_data in history_data.get("completed_sessions", []):
                    session = SiphonSession(**session_data)
                    self.completed_sessions.append(session)
                    
                # Load statistics
                saved_stats = history_data.get("statistics", {})
                self.session_stats.update(saved_stats)
                
                logger.info(f"Loaded {len(self.completed_sessions)} completed sessions from history")
                
        except Exception as e:
            logger.error(f"Failed to load session history: {e}")


class SystemResourceMonitor:
    """Monitor system resources for siphon impact analysis"""
    
    def __init__(self):
        self.last_net_io = psutil.net_io_counters()
        self.last_check_time = time.time()
        
    def get_current_stats(self) -> Dict:
        """Get current system resource statistics"""
        try:
            # CPU and memory
            cpu_percent = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()
            
            # Network I/O
            net_io = psutil.net_io_counters()
            current_time = time.time()
            time_delta = current_time - self.last_check_time
            
            # Calculate network speeds
            bytes_sent_per_sec = 0
            bytes_recv_per_sec = 0
            
            if time_delta > 0 and self.last_net_io:
                bytes_sent_per_sec = (net_io.bytes_sent - self.last_net_io.bytes_sent) / time_delta
                bytes_recv_per_sec = (net_io.bytes_recv - self.last_net_io.bytes_recv) / time_delta
                
            # Update for next calculation
            self.last_net_io = net_io
            self.last_check_time = current_time
            
            return {
                "cpu_percent": cpu_percent,
                "memory_percent": memory.percent,
                "memory_available_gb": memory.available / (1024**3),
                "network_upload_mbps": (bytes_sent_per_sec * 8) / (1024**2),
                "network_download_mbps": (bytes_recv_per_sec * 8) / (1024**2),
                "total_network_sent_gb": net_io.bytes_sent / (1024**3),
                "total_network_recv_gb": net_io.bytes_recv / (1024**3)
            }
            
        except Exception as e:
            logger.error(f"System monitoring error: {e}")
            return {}


# Global instance for integration with existing siphon system
enhanced_tracker = None

def get_enhanced_tracker(user_id: str, website_url: str = None, api_token: str = None) -> EnhancedSiphonTracker:
    """Get or create enhanced siphon tracker instance"""
    global enhanced_tracker
    
    if enhanced_tracker is None:
        enhanced_tracker = EnhancedSiphonTracker(user_id, website_url, api_token)
        enhanced_tracker.start_monitoring()
        
    return enhanced_tracker