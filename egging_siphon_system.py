#!/usr/bin/env python3
"""
Egging Siphon System
Manages continuous bandwidth allocation for egging during downloads and seeding
with percentage-based distribution and speed caps
"""

import time
import json
import math
import threading
import os
import psutil
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import queue
from gatorrent_common import STATE_HOME, TripleBuffer
from speed_ring import SpeedRing, megabytes_from_mbps_seconds

# Import existing systems if available
try:
    from integrated_egging_node_system import CompleteEggingSystem
    INTEGRATED_EGGING_AVAILABLE = True
except ImportError:
    INTEGRATED_EGGING_AVAILABLE = False

try:
    from client_vps_integration import VPSClientIntegration
    VPS_INTEGRATION_AVAILABLE = True
except ImportError:
    VPS_INTEGRATION_AVAILABLE = False


class EggingSiphonManager:
    """Manages egging siphons for continuous feeding during downloads"""
    
    def __init__(self, user_id: str, vps_client=None):
        self.user_id = user_id
        # Single state home (was CWD-relative).
        self.config_file = str(STATE_HOME / "egging_siphon_config.json")
        self.config = self.load_config()
        
        # Siphon settings come from the saved config, bounded by
        # Gary's fixed model: 2% siphon, 5 Mbps cap (cap, not take).
        cfg = self.config if isinstance(self.config, dict) else {}
        self.siphon_percentage = max(0.0, min(2.0, float(
            cfg.get("siphon_percentage", 2.0))))
        self.max_upload_speed = max(0.1, min(5.0, float(
            cfg.get("max_upload_speed", 5.0))))
        self.max_download_speed = max(0.1, min(5.0, float(
            cfg.get("max_download_speed", 5.0))))
        self.max_seeding_speed = max(0.1, min(5.0, float(
            cfg.get("max_seeding_speed", 5.0))))
        stats0 = cfg.get("statistics", {}) if isinstance(
            cfg.get("statistics"), dict) else {}
        self._lifetime_eggs_fed = float(stats0.get("total_eggs_fed", 0))
        self._lifetime_bandwidth = float(
            stats0.get("total_bandwidth_contributed", 0.0))
        self._session_count = int(stats0.get("session_count", 0)) + 1
        
        # Active downloads and siphons
        self.active_downloads = {}    # download_id -> download_info
        self.active_siphons = {}      # siphon_id -> siphon_info
        self.seeding_torrents = {}    # torrent_id -> seeding_info
        
        # Bandwidth monitoring
        self.total_bandwidth_allocated = 0.0
        self.current_upload_siphon = 0.0
        self.current_download_siphon = 0.0
        self.current_seeding_siphon = 0.0
        
        # Statistics
        self.total_eggs_fed = 0
        self.total_bandwidth_contributed = 0.0
        self.session_start_time = time.time()
        
        # Threading
        self.monitoring_thread = None
        self.is_running = False
        self.siphon_queue = queue.Queue()

        # S6: triple buffer holding the latest immutable siphon-status
        # snapshot. The monitoring loop (5 s) is the single writer; UI
        # readers take `latest` via get_siphon_status().
        self.status_buffer = TripleBuffer()
        
        # Integration systems
        self.egging_system = None
        self.vps_integration = None
        self.egg_discovery_system = None
        self.luck_system = None
        
        # Contribution tracking for luck. NOTE: there is NO shared
        # last-contribution timer any more. The old code kept one
        # self.last_contribution_time for ALL siphons, so every siphon after
        # the first in a 5-second tick divided by ~0.0005 s and recorded
        # ~1.3M "Mbps". Durations are per-siphon, from each siphon_info's
        # own last_update (see update_siphon_progress). The attribute below
        # is kept only so old saved/logged references do not break.
        self.last_contribution_time = time.time()
        self.contribution_session_start = time.time()

        # Speed ring (attached by the app): the siphon refreshes each
        # siphon's base speed from the ring's latest real snapshot every
        # cycle instead of trusting the speed recorded when the siphon was
        # added. None until attached -- siphons then stay at 0 ("no data").
        self.speed_ring = None

        # DINO/CROC economics engine (attached by the app; same instance
        # the speed manager feeds). record_torrent_completion() forwards
        # completed-torrent milestones to it.
        self.economics_engine = None
        self.economics_client_id = None
        
        if INTEGRATED_EGGING_AVAILABLE:
            self.egging_system = CompleteEggingSystem(user_id)
        
        # Phase 5: one shared VPS client. Main.py passes its own instance;
        # standalone use still constructs one. A shared instance is owned by
        # its creator: start/stop_monitoring only manage it when we built it.
        self._vps_shared = vps_client is not None
        if vps_client is not None:
            self.vps_integration = vps_client
        elif VPS_INTEGRATION_AVAILABLE:
            self.vps_integration = VPSClientIntegration()
        
        print(f"🌊 Egging Siphon Manager initialized")
        print(f"   Siphon percentage: {self.siphon_percentage}%")
        print(f"   Speed caps: {self.max_upload_speed}/{self.max_download_speed}/{self.max_seeding_speed} Mbps")
    
    def connect_egg_discovery_system(self, egg_discovery_system):
        """Connect the egg discovery system for real egg generation"""
        self.egg_discovery_system = egg_discovery_system
        
        # Connect VPS integration to egg discovery system for server reporting
        if self.vps_integration and hasattr(self.vps_integration, 'connect_egg_discovery_system'):
            self.vps_integration.connect_egg_discovery_system(egg_discovery_system)
        
        # Connect VPS integration to siphon manager for DINO earnings reporting
        if self.vps_integration and hasattr(self.vps_integration, 'connect_siphon_manager'):
            self.vps_integration.connect_siphon_manager(self)
        
        print("✅ Egg discovery system connected to siphon manager")
    
    def connect_luck_system(self, luck_system, client_id: str):
        """Connect the luck & sparkles system for contribution tracking"""
        self.luck_system = luck_system
        self.client_id = client_id

        # Register this client in the luck system
        self.luck_system.register_client(client_id)

        print(f"✨ Luck system connected for client: {client_id}")

    def attach_speed_ring(self, speed_ring: SpeedRing):
        """Attach the app's speed ring (real libtorrent snapshots).

        The monitoring loop refreshes every siphon's base speed from the
        ring each cycle, so siphon math always runs on measured speed.
        """
        self.speed_ring = speed_ring

    def attach_economics_engine(self, engine, client_id: str):
        """Attach the DINO/CROC engine for completion milestones."""
        self.economics_engine = engine
        self.economics_client_id = client_id

    def record_torrent_completion(self, torrent_hash: str, torrent_name: str,
                                  activity_type: str, bytes_transferred: float,
                                  duration_seconds: float,
                                  peers_connected: int = 1):
        """Forward a completed torrent to the economics engine (CROC path).

        Returns the engine's result, or None when no engine is attached.
        """
        if self.economics_engine is None or not self.economics_client_id:
            return None
        try:
            return self.economics_engine.record_torrent_activity(
                self.economics_client_id, torrent_hash, torrent_name,
                activity_type, bytes_transferred, duration_seconds,
                peers_connected)
        except Exception as e:
            print(f"⚠️ Economy completion record failed: {e}")
            return None
    
    def load_config(self) -> Dict:
        """Load siphon configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading siphon config: {e}")
        
        return {
            "siphon_percentage": 2.0,
            "max_upload_speed": 5.0,
            "max_download_speed": 5.0,
            "max_seeding_speed": 5.0,
            "auto_adjust_enabled": True,
            "statistics": {
                "total_eggs_fed": 0,
                "total_bandwidth_contributed": 0.0,
                "session_count": 0
            }
        }
    
    def save_config(self):
        """Save siphon configuration"""
        try:
            config_data = {
                "siphon_percentage": self.siphon_percentage,
                "max_upload_speed": self.max_upload_speed,
                "max_download_speed": self.max_download_speed,
                "max_seeding_speed": self.max_seeding_speed,
                "auto_adjust_enabled": True,
                "statistics": {
                    # Lifetime = stored base + this session's delta;
                    # saving never resets totals or recounts sessions.
                    "total_eggs_fed": self._lifetime_eggs_fed + self.total_eggs_fed,
                    "total_bandwidth_contributed": self._lifetime_bandwidth + self.total_bandwidth_contributed,
                    "session_count": self._session_count
                },
                "last_updated": time.time()
            }
            
            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving siphon config: {e}")
    
    def set_siphon_percentage(self, percentage: float):
        """Set the global siphon percentage (0-2% max per server validation)"""
        self.siphon_percentage = max(0.0, min(percentage, 2.0))  # Max 2% as per VPS server config
        print(f"🌊 Siphon percentage set to {self.siphon_percentage}%")
        self.save_config()
    
    def set_speed_caps(self, upload_mbps: float, download_mbps: float, seeding_mbps: float):
        """Set speed caps for different types of siphoning"""
        self.max_upload_speed = max(0.1, min(upload_mbps, 5.0))       # Gary cap: 5 Mbps
        self.max_download_speed = max(0.1, min(download_mbps, 5.0))   # Gary cap: 5 Mbps  
        self.max_seeding_speed = max(0.1, min(seeding_mbps, 5.0))     # Gary cap: 5 Mbps
        
        print(f"🚀 Speed caps updated: {self.max_upload_speed}/{self.max_download_speed}/{self.max_seeding_speed} Mbps")
        self.save_config()
    
    def start_monitoring(self):
        """Start the siphon monitoring system"""
        if self.is_running:
            return
        
        self.is_running = True
        self.monitoring_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self.monitoring_thread.start()
        
        # Start VPS integration if available (only when we own it; a
        # shared instance passed in by Main.py is already running).
        if self.vps_integration:
            self.vps_integration.set_vps_siphon(self.siphon_percentage)
            if not self._vps_shared:
                self.vps_integration.start_integration()
        
        print("🌊 Egging siphon monitoring started")
    
    def stop_monitoring(self):
        """Stop the siphon monitoring system"""
        self.is_running = False
        
        if self.monitoring_thread:
            self.monitoring_thread.join(timeout=5)
        
        # Stop VPS integration (only when we own it)
        if self.vps_integration and not self._vps_shared:
            self.vps_integration.stop_integration()
        
        print("🌊 Egging siphon monitoring stopped")
    
    def add_download_siphon(self, download_id: str, download_name: str, 
                           estimated_size_mb: float, download_speed: float) -> Dict:
        """Add a download to the siphon system.

        Loader-lockup fix: re-adding the same download used to orphan the
        previous timestamped siphon entry (active_downloads was replaced
        but the old active_siphons entry stayed forever). The old siphon
        is removed first now, so one download never leaves more than one
        siphon behind.
        """
        if download_id in self.active_downloads:
            old = self.active_downloads[download_id]
            self.remove_siphon(old.get("siphon_id", ""))

        siphon_id = f"download_{download_id}_{int(time.time())}"
        
        # Calculate siphon allocation
        base_siphon_speed = download_speed * (self.siphon_percentage / 100.0)
        actual_siphon_speed = min(base_siphon_speed, self.max_download_speed)
        
        siphon_info = {
            "siphon_id": siphon_id,
            "type": "download",
            "download_id": download_id,
            "name": download_name,
            "estimated_size_mb": estimated_size_mb,
            "base_speed": download_speed,
            "siphon_speed": actual_siphon_speed,
            "bandwidth_contributed": 0.0,
            "eggs_generated": 0,
            "created_at": time.time(),
            "last_update": time.time(),
            # Expiry clock (see _cleanup_expired_siphons): refreshed ONLY
            # when the siphon actually moves bandwidth, never by the
            # monitoring cycle tick itself. Without this the cycle kept
            # every siphon "active" forever and cleanup could never fire.
            "last_activity": time.time(),
            "status": "active"
        }
        
        self.active_downloads[download_id] = siphon_info
        self.active_siphons[siphon_id] = siphon_info
        
        # Update total allocation
        self.current_download_siphon += actual_siphon_speed
        
        print(f"🌊 Added download siphon: {download_name}")
        print(f"   Speed: {download_speed:.2f} Mbps → Siphon: {actual_siphon_speed:.2f} Mbps")
        
        return siphon_info
    
    def add_url_download_siphon(self, url: str, platform: str, estimated_size_mb: float) -> Dict:
        """Add URL download (YouTube, SoundCloud, etc.) to siphon system.

        The speed comes from the attached speed ring (real measured
        libtorrent/transfer speed), NOT from the old hardcoded per-platform
        table (YouTube 2.0, TikTok 3.0, Spotify 1.0 Mbps...). When no real
        speed has been measured yet the siphon is created idle at 0 Mbps
        with status "waiting_for_speed" -- it picks up the real speed on
        the next monitoring cycle. A fake number is never reported.
        """
        download_id = f"url_{platform}_{int(time.time())}"
        siphon_id = f"url_{download_id}"

        # Loader-lockup fix: dedupe like add_download_siphon -- a
        # re-added URL download must not orphan the previous entry.
        if download_id in self.active_downloads:
            old = self.active_downloads[download_id]
            self.remove_siphon(old.get("siphon_id", ""))

        # Real speed from the ring when available; otherwise no data.
        estimated_speed = None
        if self.speed_ring is not None:
            latest = self.speed_ring.latest()
            if latest is not None:
                estimated_speed = latest.download_mbps

        if estimated_speed is None:
            actual_siphon_speed = 0.0
            status = "waiting_for_speed"
        else:
            base_siphon_speed = estimated_speed * (self.siphon_percentage / 100.0)
            actual_siphon_speed = min(base_siphon_speed, self.max_download_speed)
            status = "active"

        siphon_info = {
            "siphon_id": siphon_id,
            "type": "url_download",
            "download_id": download_id,
            "url": url,
            "platform": platform,
            "name": f"{platform.title()} Download",
            "estimated_size_mb": estimated_size_mb,
            "estimated_speed": estimated_speed,
            "base_speed": estimated_speed,
            "siphon_speed": actual_siphon_speed,
            "bandwidth_contributed": 0.0,
            "eggs_generated": 0,
            "created_at": time.time(),
            "last_update": time.time(),
            # Expiry clock: refreshed ONLY when the siphon actually moves
            # bandwidth (see _cleanup_expired_siphons).
            "last_activity": time.time(),
            "status": status
        }

        self.active_downloads[download_id] = siphon_info
        self.active_siphons[siphon_id] = siphon_info

        self.current_download_siphon += actual_siphon_speed

        if estimated_speed is None:
            print(f"🌊 Added URL download siphon: {platform.title()} (no measured speed yet -- siphon idle)")
        else:
            print(f"🌊 Added URL download siphon: {platform.title()}")
            print(f"   Measured speed: {estimated_speed:.2f} Mbps → Siphon: {actual_siphon_speed:.2f} Mbps")

        return siphon_info
    
    def add_seeding_siphon(self, torrent_id: str, torrent_name: str, 
                          upload_speed: float) -> Dict:
        """Add seeding torrent to continuous DINO processing siphon system.

        Loader-lockup fix: dedupe -- re-adding the same torrent used to
        orphan the previous timestamped siphon entry. The old siphon is
        removed first now.
        """
        if torrent_id in self.seeding_torrents:
            old = self.seeding_torrents[torrent_id]
            self.remove_siphon(old.get("siphon_id", ""))

        siphon_id = f"seeding_{torrent_id}_{int(time.time())}"
        
        # Calculate siphon allocation  
        base_siphon_speed = upload_speed * (self.siphon_percentage / 100.0)
        actual_siphon_speed = min(base_siphon_speed, self.max_seeding_speed)
        
        siphon_info = {
            "siphon_id": siphon_id,
            "type": "seeding",
            "torrent_id": torrent_id,
            "name": torrent_name,
            "base_upload_speed": upload_speed,
            "siphon_speed": actual_siphon_speed,
            "bandwidth_contributed": 0.0,
            "eggs_generated": 0,
            "created_at": time.time(),
            "last_update": time.time(),
            # Expiry clock: refreshed ONLY when the siphon actually moves
            # bandwidth (see _cleanup_expired_siphons).
            "last_activity": time.time(),
            "status": "active"
        }
        
        self.seeding_torrents[torrent_id] = siphon_info
        self.active_siphons[siphon_id] = siphon_info
        
        self.current_seeding_siphon += actual_siphon_speed
        
        print(f"🌱 Added seeding siphon: {torrent_name}")
        print(f"   Upload speed: {upload_speed:.2f} Mbps → Siphon: {actual_siphon_speed:.2f} Mbps")
        
        return siphon_info
    
    def remove_siphon(self, siphon_id: str) -> bool:
        """Remove a siphon from the system"""
        if siphon_id not in self.active_siphons:
            return False
        
        siphon_info = self.active_siphons[siphon_id]
        siphon_type = siphon_info["type"]
        
        # Update bandwidth allocation
        if siphon_type in ["download", "url_download"]:
            self.current_download_siphon -= siphon_info["siphon_speed"]
            if "download_id" in siphon_info:
                self.active_downloads.pop(siphon_info["download_id"], None)
        elif siphon_type == "seeding":
            self.current_seeding_siphon -= siphon_info["siphon_speed"]
            if "torrent_id" in siphon_info:
                self.seeding_torrents.pop(siphon_info["torrent_id"], None)
        
        # Remove from active siphons
        del self.active_siphons[siphon_id]
        
        print(f"🌊 Removed siphon: {siphon_info['name']}")
        return True

    def remove_siphons_for_download(self, download_id: str) -> int:
        """Remove every siphon belonging to one download, by its download
        id or torrent id. Called when the download is deleted, so a deleted
        torrent stops leaving a permanent siphon behind (loader-lockup
        leak). Returns how many siphons were removed."""
        removed = 0
        for siphon_id, info in list(self.active_siphons.items()):
            if info.get("download_id") == download_id or info.get("torrent_id") == download_id:
                if self.remove_siphon(siphon_id):
                    removed += 1
        return removed
    
    def update_siphon_progress(self, siphon_id: str, bandwidth_used_mb: float):
        """Update bandwidth usage for a siphon.

        Two old bugs are fixed here:

        1. Time unit: bandwidth_mbps was (MB * 8) / (seconds / 3600) --
           megabits divided by HOURS, i.e. 3600x too large. It is now
           (MB * 8) / seconds, plain Mbps.
        2. Shared timer: duration used to come from one manager-wide
           self.last_contribution_time, so every siphon after the first in
           a 5-second tick divided by ~0.0005 s. Duration now comes from
           THIS siphon's own last_update, read before it is overwritten.
           A zero/negative duration is skipped, never divided by.
        """
        if siphon_id not in self.active_siphons:
            return

        siphon_info = self.active_siphons[siphon_id]
        current_time = time.time()

        # Waste audit: an idle cycle (bandwidth <= 0 or non-finite)
        # records NOTHING -- no luck add_contribution, no egg/DINO/CROC
        # accrual, no totals change. The monitoring loop calls this
        # every cycle for every siphon, so zero cycles used to append a
        # zero luck record and trigger a luck save each time. Only the
        # cycle clock advances, so a later real cycle is credited for
        # its own interval, not the whole idle stretch; last_activity
        # is deliberately NOT refreshed (expiry must still fire).
        if not (math.isfinite(bandwidth_used_mb) and bandwidth_used_mb > 0):
            siphon_info["last_update"] = current_time
            return

        siphon_info["bandwidth_contributed"] += bandwidth_used_mb
        # Per-siphon duration: time since THIS siphon last reported.
        duration_seconds = current_time - siphon_info.get("last_update", current_time)
        siphon_info["last_update"] = current_time
        # Loader-lockup fix: the expiry clock (last_activity) is refreshed
        # ONLY when the siphon actually moves bandwidth. The monitoring
        # cycle calls this every 5 s even for an idle siphon, so refreshing
        # it here kept every siphon "active" forever and the expiry
        # cleanup could never fire. A siphon that moves no bandwidth for
        # its whole timeout window is expired by _cleanup_expired_siphons.
        # (A widget that still exists re-adds its download siphon via
        # DownloadItem.update_egging_status when speed resumes, so expiry
        # is self-healing for live downloads.)
        if bandwidth_used_mb > 0:
            siphon_info["last_activity"] = current_time

        # Track contribution for luck system (like mining pool shares).
        # bandwidth_used_mb > 0 is already guaranteed by the idle-cycle
        # gate above; stated again so the per-cycle rule is explicit:
        # add_contribution only when this cycle moved bandwidth.
        if (bandwidth_used_mb > 0 and self.luck_system
                and hasattr(self, 'client_id')):
            if duration_seconds > 0:
                # Megabits moved / seconds = Mbps (seconds, not hours).
                bandwidth_mbps = (bandwidth_used_mb * 8) / duration_seconds

                # Add contribution to luck system
                sparkles_earned = self.luck_system.add_contribution(
                    self.client_id,
                    bandwidth_mbps,
                    duration_seconds,
                    self.siphon_percentage
                )

                # Sparkles tracking removed to reduce spam
            # else: no measurable interval -- skip rather than divide by ~0.

        # Egg generation: this calls the (possibly discovery-overridden)
        # _generate_eggs_from_contribution hook with REAL bandwidth. The old
        # code never called it ("Egg generation disabled"), so the siphon
        # fed the luck lottery and nothing else.
        self._generate_eggs_from_contribution(siphon_id, bandwidth_used_mb)

        # DINO/CROC accrual: these helpers existed but were never called.
        # Seeding siphons earn DINO, download siphons earn CROC, from the
        # real megabytes this cycle moved.
        siphon_type = siphon_info.get("type")
        if siphon_type == "seeding":
            # One award path only; the old second continuous path
            # double-counted the same megabytes at a second rate.
            self._award_dino_for_seeding(siphon_id, bandwidth_used_mb)
        elif siphon_type in ("download", "url_download"):
            self._process_continuous_croc_egging(siphon_id, bandwidth_used_mb)

        self.total_bandwidth_contributed += bandwidth_used_mb
    
    def _generate_eggs_from_contribution(self, siphon_id: str, bandwidth_mb: float):
        """Accrue eggs at the ledger rate: 1 egg per 10 MB siphoned.

        bandwidth_mb here is already siphoned megabytes, so eggs are
        bandwidth_mb * 0.1, matching earning_ledger.EGG_PER_SIPHONED_MB.
        """
        if bandwidth_mb <= 0:
            return 0.0
        eggs = bandwidth_mb * 0.1
        self.total_eggs_earned = getattr(self, "total_eggs_earned", 0.0) + eggs
        info = self.active_siphons.get(siphon_id)
        if info is not None:
            info["eggs_earned"] = info.get("eggs_earned", 0.0) + eggs
        return eggs

    def _track_egg_lifecycle(self, siphon_id: str, bandwidth_mb: float):
        """Lifecycle is the accrual above; no separate hidden state."""
        return self._generate_eggs_from_contribution(siphon_id, bandwidth_mb)
    
    def _award_dino_for_seeding(self, siphon_id: str, bandwidth_mb: float) -> float:
        """Award DINO tokens for seeding bandwidth contribution"""
        try:
            siphon_info = self.active_siphons.get(siphon_id)
            if not siphon_info or siphon_info["type"] != "seeding":
                return 0.0
            
            # DINO earning rate: 0.01 DINO per MB contributed through seeding
            # This represents helping complete torrent downloads for others
            base_dino_rate = 0.001  # DINO per siphoned MB (earning_ledger rate)
            
            # Apply multipliers for better seeding performance
            multiplier = 1.0
            
            # Speed bonus: Higher upload speeds get better rates
            siphon_speed = siphon_info.get("siphon_speed", 0.0)
            if siphon_speed >= 5.0:  # 5+ Mbps
                pass  # no invented multiplier; ledger rate only
            elif siphon_speed >= 2.0:  # 2+ Mbps
                pass  # no invented multiplier; ledger rate only
            
            # Premium user bonus
            if getattr(self, 'is_premium', False):
                pass  # no invented multiplier; ledger rate only
            
            # VPS siphon bonus (if connected to VPS)
            if self.vps_integration and hasattr(self.vps_integration, 'vps_siphon_percentage'):
                vps_percentage = self.vps_integration.vps_siphon_percentage
                if vps_percentage > 0:
                    vps_bonus = 1.0 + (vps_percentage / 2.0)  # Up to 2x bonus for 2% VPS siphon
                    pass  # no invented multiplier; ledger rate only
            
            # Calculate final DINO reward
            dino_earned = bandwidth_mb * base_dino_rate * multiplier
            
            # Track total DINO earned
            if not hasattr(self, 'total_dino_earned'):
                self.total_dino_earned = 0.0
            self.total_dino_earned += dino_earned
            
            # Award through economics system if available
            if self.egging_system and hasattr(self.egging_system, 'award_dino_tokens'):
                try:
                    self.egging_system.award_dino_tokens(self.user_id, dino_earned, 'seeding_contribution')
                except Exception as e:
                    print(f"⚠️ Could not award DINO through economics system: {e}")
            
            return dino_earned
            
        except Exception as e:
            print(f"❌ Error awarding DINO for seeding: {e}")
            return 0.0
    
    def _process_continuous_croc_egging(self, siphon_id: str, bandwidth_mb: float) -> float:
        """Process continuous CROC token earning during download siphoning"""
        try:
            siphon_info = self.active_siphons.get(siphon_id)
            if not siphon_info or siphon_info["type"] == "seeding":
                return 0.0
            
            # Continuous CROC earning rate: 0.003 CROC per MB siphoned during downloads
            base_croc_rate = 0.01  # CROC per siphoned MB (earning_ledger rate)
            
            # Apply continuous multipliers
            multiplier = 1.0
            
            # Platform bonus for URL downloads
            if siphon_info["type"] == "url_download":
                platform = siphon_info.get("platform", "unknown")
                if platform in ["youtube", "soundcloud", "spotify"]:
                    pass  # no invented multiplier; ledger rate only
            
            # Siphon speed bonus
            siphon_speed = siphon_info.get("siphon_speed", 0.0)
            if siphon_speed >= 1.0:
                pass  # no invented multiplier; ledger rate only
            
            # Premium user bonus
            if getattr(self, 'is_premium', False):
                pass  # no invented multiplier; ledger rate only
            
            # Calculate CROC earned for this contribution
            croc_earned = bandwidth_mb * base_croc_rate * multiplier
            
            # Track in siphon info
            if "croc_earned" not in siphon_info:
                siphon_info["croc_earned"] = 0.0
            siphon_info["croc_earned"] += croc_earned
            
            # Update total CROC tracking
            if not hasattr(self, 'total_croc_earned'):
                self.total_croc_earned = 0.0
            self.total_croc_earned += croc_earned
            
            return croc_earned
            
        except Exception as e:
            print(f"❌ Error processing continuous CROC egging: {e}")
            return 0.0
    
    def _refresh_siphon_speed_from_ring(self, siphon_info: Dict) -> None:
        """Refresh a siphon's base speed from the ring's latest snapshot.

        Download/URL siphons track download Mbps, seeding siphons track
        upload Mbps. A siphon created while no speed was measured
        ("waiting_for_speed") becomes active here once data exists. When
        the ring has no data the siphon keeps its last speed (0 if never
        measured) -- no invented speed is ever substituted.
        """
        if self.speed_ring is None:
            return
        latest = self.speed_ring.latest()
        if latest is None:
            return
        # A stale snapshot is no data: siphons must not keep earning
        # at the last measured speed after the poller stops.
        stale = latest.age_seconds() > 10.0
        if siphon_info.get("type") == "seeding":
            total_speed = 0.0 if stale else latest.upload_mbps
            cap = self.max_seeding_speed
            peers = sum(1 for v in self.active_siphons.values()
                        if v.get("type") == "seeding") or 1
        else:
            total_speed = 0.0 if stale else latest.download_mbps
            cap = self.max_download_speed
            peers = sum(1 for v in self.active_siphons.values()
                        if v.get("type") != "seeding") or 1
        # The ring measures the whole connection; split it across
        # concurrent siphons instead of crediting each with the total.
        base_speed = total_speed / peers
        old_siphon_speed = siphon_info.get("siphon_speed", 0.0)
        siphon_info["base_speed"] = base_speed
        new_siphon_speed = min(
            base_speed * (self.siphon_percentage / 100.0), cap)
        siphon_info["siphon_speed"] = new_siphon_speed
        if siphon_info.get("status") == "waiting_for_speed" and base_speed > 0:
            siphon_info["status"] = "active"
        # Keep the manager-level allocation totals consistent.
        if siphon_info.get("type") == "seeding":
            self.current_seeding_siphon += new_siphon_speed - old_siphon_speed
        else:
            self.current_download_siphon += new_siphon_speed - old_siphon_speed

    def _monitoring_loop(self):
        """Main monitoring loop for siphon management"""
        while self.is_running:
            try:
                current_time = time.time()
                
                # Update all active siphons
                for siphon_id, siphon_info in list(self.active_siphons.items()):
                    self._process_siphon_cycle(siphon_info, current_time)
                
                # Clean up expired siphons
                self._cleanup_expired_siphons(current_time)
                
                # Update VPS integration
                if self.vps_integration:
                    self._update_vps_integration()
                
                # Process queued actions
                self._process_siphon_queue()

                # S6: publish the latest status snapshot for UI readers.
                self.status_buffer.publish(self._build_siphon_status())

                time.sleep(5 if self.active_siphons else 30)  # idle: no busy monitoring
                
            except Exception as e:
                print(f"❌ Siphon monitoring error: {e}")
                time.sleep(10)
    
    def _process_siphon_cycle(self, siphon_info: Dict, current_time: float):
        """Process one cycle of a siphon"""
        # Refresh the base speed from the ring first: the speed recorded
        # when the siphon was added is stale within seconds, and a siphon
        # created with no measured speed starts contributing here.
        self._refresh_siphon_speed_from_ring(siphon_info)

        time_delta = current_time - siphon_info["last_update"]
        if time_delta < 1.0:  # Only process every second
            return

        # Calculate bandwidth contribution for this cycle.
        # siphon_speed is Mbps; Mbps / 8 = MB/s; MB = MB/s * seconds.
        siphon_speed_mbps = siphon_info["siphon_speed"]
        cycle_contribution = megabytes_from_mbps_seconds(
            siphon_speed_mbps, time_delta)

        # Update siphon progress. A zero cycle still goes through so
        # last_update advances (no idle-stretch over-credit later), but
        # update_siphon_progress records no luck contribution (or any
        # accrual) unless cycle_contribution > 0.
        self.update_siphon_progress(siphon_info["siphon_id"], cycle_contribution)
    
    def _cleanup_expired_siphons(self, current_time: float):
        """Clean up expired or inactive siphons.

        Loader-lockup fix: expiry is measured from last_activity (the
        last time the siphon actually moved bandwidth), NOT from
        last_update. last_update is refreshed by the monitoring cycle
        itself every 5 s, so expiring on it could never fire -- the loop
        kept every siphon "active" forever.
        """
        expired_siphons = []
        
        for siphon_id, siphon_info in self.active_siphons.items():
            # Inactive = no bandwidth moved since last_activity. Fall back
            # to created_at for siphons built before last_activity existed.
            last_active = siphon_info.get(
                "last_activity", siphon_info.get("created_at", current_time))
            inactive_time = current_time - last_active
            
            # Different timeout rules by type
            timeout_seconds = 300  # 5 minutes default
            if siphon_info["type"] == "seeding":
                timeout_seconds = 1800  # 30 minutes for seeding
            elif siphon_info["type"] == "url_download":
                timeout_seconds = 600   # 10 minutes for URL downloads
            
            if inactive_time > timeout_seconds:
                expired_siphons.append(siphon_id)
        
        # Remove expired siphons
        for siphon_id in expired_siphons:
            self.remove_siphon(siphon_id)
    
    def _update_vps_integration(self):
        """Update VPS integration with current siphon status"""
        if not self.vps_integration:
            return
        
        try:
            # Get current bandwidth usage
            stats = self.vps_integration.get_bandwidth_usage()
            
            # Update siphon percentage if needed
            current_percentage = self.vps_integration.vps_siphon_percentage
            if abs(current_percentage - self.siphon_percentage) > 0.1:
                self.vps_integration.set_vps_siphon(self.siphon_percentage)
            
        except Exception as e:
            print(f"❌ VPS integration update error: {e}")
    
    def _process_siphon_queue(self):
        """Process queued siphon actions"""
        try:
            while not self.siphon_queue.empty():
                action = self.siphon_queue.get_nowait()
                self._execute_siphon_action(action)
        except queue.Empty:
            pass
    
    def _execute_siphon_action(self, action: Dict):
        """Execute a queued siphon action"""
        action_type = action.get("type")
        
        if action_type == "add_download":
            self.add_download_siphon(**action["params"])
        elif action_type == "add_url_download":
            self.add_url_download_siphon(**action["params"])
        elif action_type == "add_seeding":
            self.add_seeding_siphon(**action["params"])
        elif action_type == "remove_siphon":
            self.remove_siphon(action["siphon_id"])
    
    def get_siphon_status(self) -> Dict:
        """Get comprehensive siphon system status (S6: buffer snapshot first)."""
        snapshot = self.status_buffer.snapshot()
        if snapshot is not None:
            return snapshot
        return self._build_siphon_status()

    def _build_siphon_status(self) -> Dict:
        """Build a fresh (immutable-after-publish) siphon status snapshot."""
        current_time = time.time()
        session_duration = current_time - self.session_start_time
        
        # Calculate totals
        total_active_siphons = len(self.active_siphons)
        total_siphon_speed = sum(s["siphon_speed"] for s in self.active_siphons.values())
        
        # Break down by type
        download_siphons = [s for s in self.active_siphons.values() if s["type"] in ["download", "url_download"]]
        seeding_siphons = [s for s in self.active_siphons.values() if s["type"] == "seeding"]
        
        return {
            "session_duration": session_duration,
            "siphon_percentage": self.siphon_percentage,
            "speed_source": (
                {"has_data": True,
                 "source": self.speed_ring.latest().source}
                if self.speed_ring is not None
                and self.speed_ring.latest() is not None
                else {"has_data": False, "source": None}
            ),
            "speed_caps": {
                "upload": self.max_upload_speed,
                "download": self.max_download_speed,
                "seeding": self.max_seeding_speed
            },
            "active_siphons": {
                "total": total_active_siphons,
                "downloads": len(download_siphons),
                "seeding": len(seeding_siphons),
                "total_speed": total_siphon_speed
            },
            "bandwidth_allocation": {
                "download_siphon": self.current_download_siphon,
                "seeding_siphon": self.current_seeding_siphon,
                "total_allocated": total_siphon_speed
            },
            "statistics": {
                "total_eggs_fed": self.total_eggs_fed,
                "total_bandwidth_contributed": self.total_bandwidth_contributed,
                "total_dino_earned": getattr(self, 'total_dino_earned', 0.0),
                "avg_eggs_per_mb": self.total_eggs_fed / max(self.total_bandwidth_contributed, 1.0),
                "avg_dino_per_mb": getattr(self, 'total_dino_earned', 0.0) / max(self.total_bandwidth_contributed, 1.0)
            },
            "integrations": {
                "egging_system_available": self.egging_system is not None,
                "vps_integration_available": self.vps_integration is not None
            }
        }
    
    def get_continuous_egging_stats(self) -> Dict:
        """Get continuous egging processing statistics"""
        return {
            "dino_earned": getattr(self, 'total_dino_earned', 0.0),
            "croc_earned": getattr(self, 'total_croc_earned', 0.0),
            "active_dino_siphons": len([s for s in self.active_siphons.values() if s["type"] == "seeding"]),
            "active_croc_siphons": len([s for s in self.active_siphons.values() if s["type"] != "seeding"]),
            "total_processing_speed": sum(s["siphon_speed"] for s in self.active_siphons.values())
        }
    
    def queue_download_siphon(self, download_id: str, download_name: str, 
                             estimated_size_mb: float, download_speed: float):
        """Queue a download siphon to be added"""
        action = {
            "type": "add_download",
            "params": {
                "download_id": download_id,
                "download_name": download_name,
                "estimated_size_mb": estimated_size_mb,
                "download_speed": download_speed
            }
        }
        self.siphon_queue.put(action)
    
    def queue_url_siphon(self, url: str, platform: str, estimated_size_mb: float):
        """Queue a URL download siphon to be added"""
        action = {
            "type": "add_url_download",
            "params": {
                "url": url,
                "platform": platform,
                "estimated_size_mb": estimated_size_mb
            }
        }
        self.siphon_queue.put(action)
    
    def queue_seeding_siphon(self, torrent_id: str, torrent_name: str, upload_speed: float):
        """Queue a seeding siphon to be added"""
        action = {
            "type": "add_seeding",
            "params": {
                "torrent_id": torrent_id,
                "torrent_name": torrent_name,
                "upload_speed": upload_speed
            }
        }
        self.siphon_queue.put(action)


def test_egging_siphon_system():
    """Test the egging siphon system"""
    print("🧪 Testing Egging Siphon System...")
    
    manager = EggingSiphonManager("test_user")
    manager.start_monitoring()
    
    try:
        # Test download siphon
        print("\n🔽 Testing download siphon...")
        download_siphon = manager.add_download_siphon(
            "test_download_1", "Test Movie.mkv", 1024.0, 10.0
        )
        print(f"Created: {download_siphon}")
        
        # Test URL download siphon
        print("\n🌐 Testing URL download siphon...")
        url_siphon = manager.add_url_download_siphon(
            "https://youtube.com/watch?v=test", "youtube", 50.0
        )
        print(f"Created: {url_siphon}")
        
        # Test seeding siphon
        print("\n🌱 Testing seeding siphon...")
        seeding_siphon = manager.add_seeding_siphon(
            "test_torrent_1", "Test Upload.zip", 5.0
        )
        print(f"Created: {seeding_siphon}")
        
        # Wait and show status
        import time
        time.sleep(10)
        
        print("\n📊 System Status:")
        status = manager.get_siphon_status()
        for key, value in status.items():
            print(f"   {key}: {value}")
            
    finally:
        manager.stop_monitoring()
        print("✅ Test completed")


if __name__ == "__main__":
    test_egging_siphon_system()