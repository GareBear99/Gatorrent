#!/usr/bin/env python3
"""
Download Speed Management System
Manages download speed allocation for egging system with premium boost features
"""

import time
import json
import os
from typing import Dict, Optional, Tuple
from datetime import datetime
from gatorrent_common import STATE_HOME
from speed_ring import (
    SpeedRing,
    SpeedSnapshot,
    mbps_to_bytes_per_sec,
    megabytes_from_mbps_seconds,
)


class DownloadSpeedManager:
    """Manages download speed allocation between user and egging system"""
    
    def __init__(self, config_file: str = "speed_config.json"):
        # Single state home (was CWD-relative).
        self.config_file = (config_file if os.path.isabs(config_file)
                            else str(STATE_HOME / config_file))
        self.config = self.load_config()
        
        # Speed allocation settings
        self.egging_allocation_percent = 60  # 60% for egging system
        self.user_allocation_percent = 40    # 40% for user downloads
        
        # Premium boost settings
        self.premium_egging_boost = 20       # 20% bonus boost in premium
        self.is_premium = False
        
        # Speed monitoring
        self.current_download_speed = 0.0    # Current measured speed (Mbps)
        self.allocated_egging_speed = 0.0    # Speed allocated to egging
        self.allocated_user_speed = 0.0      # Speed allocated to user
        self.boost_multiplier = 1.0          # Current boost multiplier
        
        # Statistics
        self.total_egging_contribution = 0.0  # Total MB contributed to egging
        self.total_boost_gained = 0.0         # Total speed boost gained (MB)
        self.active_downloads = {}           # download_id -> download_info

        # Speed ring (triple atomic buffer + SPSC): the single producer is
        # the libtorrent poller (TorrentWorker.run, 1 snapshot/sec of raw
        # bytes/sec); consumers are the economy/siphon/UI via the methods
        # below. Unit conversion happens ONCE, inside the snapshot -- this
        # manager never converts units itself.
        self.speed_ring = SpeedRing()

        # Temporary speed boosts bought with GAT (see apply_temporary_boost).
        # Each entry: {boost_mbps, created_at, expires_at}. Expired entries
        # are pruned on read.
        self.active_boosts = []

        # DINO/CROC economics engine feed (attached by the app; None when
        # the engine is unavailable). publish_torrent_speed() feeds it one
        # sample per second from the ring -- this is the live-app caller
        # update_bandwidth_metrics() previously never had.
        self.economics_engine = None
        self.economics_client_id = None
        self._econ_last_sample = {}  # download_id -> (monotonic, down_bps, up_bps)
        # Batched economics: the engine does ~5 SQLite connects +
        # 4 fsync commits per update_bandwidth_metrics call, and this
        # was called every second per torrent (even at zero rate).
        # Aggregate bytes/dt in memory, flush every 30 s; earnings
        # math is rate x dt, so batching changes nothing if dt is
        # accumulated. download_id -> [dt, up_bytes, down_bytes, since]
        self._econ_pending = {}
        
    def load_config(self) -> Dict:
        """Load speed management configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading speed config: {e}")
        
        return {
            "is_premium": False,
            "egging_enabled": True,
            "user_speed_cap": 100.0,  # Mbps
            "statistics": {
                "total_egging_contribution": 0.0,
                "total_boost_gained": 0.0,
                "downloads_with_egging": 0
            }
        }
    
    def save_config(self):
        """Save speed management configuration"""
        try:
            config_data = {
                "is_premium": self.is_premium,
                "egging_enabled": True,
                "user_speed_cap": self.config.get("user_speed_cap", 100.0),
                "statistics": {
                    "total_egging_contribution": self.total_egging_contribution,
                    "total_boost_gained": self.total_boost_gained,
                    "downloads_with_egging": len(self.active_downloads)
                },
                "last_updated": time.time()
            }
            
            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
                
        except Exception as e:
            print(f"❌ Error saving speed config: {e}")
    
    def set_premium_status(self, is_premium: bool):
        """Set premium status and update boost calculations"""
        self.is_premium = is_premium
        self.config["is_premium"] = is_premium
        
        if is_premium:
            print("🎖️ Premium activated - 20% egging boost enabled")
        else:
            print("📦 Free version - standard egging allocation")
            
        self.save_config()
    
    # -- Speed ring: the one producer/consumer speed path -----------------
    # The producer (TorrentWorker.run) calls publish_torrent_speed() once a
    # second with RAW libtorrent bytes/sec. Every other reader -- siphon,
    # economy, UI, SPEED_DETECT, PoBW -- reads through get_current_speeds()
    # / get_latest_snapshot(), which return the snapshot's already-converted
    # Mbps. Nothing here converts units by hand.

    def publish_torrent_speed(self, download_id: str, download_bytes_per_sec: float,
                              upload_bytes_per_sec: float, peers: int = 0,
                              source: str = "libtorrent") -> SpeedSnapshot:
        """Publish one libtorrent poll into the speed ring (producer side).

        Args are RAW bytes/sec, exactly as ``handle.status()`` reports
        them. Returns the published snapshot (Mbps already converted once,
        inside the snapshot). Also feeds the attached economics engine one
        sample per second and updates ``current_download_speed`` (Mbps).
        """
        snapshot = self.speed_ring.publish_bytes(
            download_bytes_per_sec, upload_bytes_per_sec,
            peers=peers, source=source, download_id=download_id)
        self.current_download_speed = snapshot.download_mbps
        self._feed_economy(download_id, download_bytes_per_sec,
                           upload_bytes_per_sec)
        return snapshot

    def get_latest_snapshot(self) -> Optional[SpeedSnapshot]:
        """Newest published speed snapshot, or None when no data exists."""
        return self.speed_ring.latest()

    def get_current_speeds(self) -> Dict:
        """Current speeds for PoBW / SPEED_DETECT / UI readers.

        Returns Mbps (converted once, in the snapshot) plus the raw
        bytes/sec, peer count, snapshot age and a ``has_data`` flag.
        When nothing has ever been published, ``has_data`` is False and the
        speeds are 0.0 -- callers must report "no data", never invent a
        speed. (PoBW previously always took its random branch because this
        method did not exist.)
        """
        snapshot = self.speed_ring.latest()
        if snapshot is None:
            return {
                "download": 0.0,
                "upload": 0.0,
                "download_mbps": 0.0,
                "upload_mbps": 0.0,
                "download_kbps": 0.0,
                "upload_kbps": 0.0,
                "download_bytes_per_sec": 0.0,
                "upload_bytes_per_sec": 0.0,
                "current_download_mbps": 0.0,
                "current_upload_mbps": 0.0,
                "peers": 0,
                "age_seconds": None,
                "has_data": False,
                "source": None,
            }
        data = snapshot.as_dict()
        data["age_seconds"] = snapshot.age_seconds()
        return data

    def get_speed_ring(self) -> SpeedRing:
        """The underlying ring (for the siphon manager's refresh reads)."""
        return self.speed_ring

    # -- Temporary GAT speed boosts ---------------------------------------
    # crack_eggs_for_speed_boost used to call apply_temporary_boost, which
    # did not exist -- GAT was deducted and then AttributeError was raised.
    # The boost is a recorded, expiring claim of +N Mbps for D seconds.
    # It is enforced by TorrentWorker, which sets the libtorrent session's
    # download_rate_limit to measured + boost while a boost is active (see
    # effective_download_rate_limit_bps). A limit can only raise a cap that
    # exists: with no cap the swarm is the limit, so a boost guarantees the
    # session is never throttled below measured+boost; it cannot conjure
    # swarm speed that is not there. That limit is honest; the old code
    # claimed a boost while changing no libtorrent setting at all.

    def apply_temporary_boost(self, boost_mbps: float,
                              duration_seconds: float) -> Dict:
        """Record a temporary +``boost_mbps`` Mbps boost for ``duration_seconds``.

        Raises ValueError on a non-positive boost/duration (callers must
        NOT deduct GAT when this raises). Returns the recorded boost.
        """
        boost_mbps = float(boost_mbps)
        duration_seconds = float(duration_seconds)
        if not boost_mbps > 0:
            raise ValueError(f"boost_mbps must be positive, got {boost_mbps}")
        if not duration_seconds > 0:
            raise ValueError(
                f"duration_seconds must be positive, got {duration_seconds}")
        self._prune_expired_boosts()
        if len(self.active_boosts) >= 64:
            raise ValueError("too many active boosts (64); refusing before any GAT is deducted")
        now = time.time()
        boost = {
            "boost_mbps": boost_mbps,
            "created_at": now,
            "expires_at": now + duration_seconds,
            "duration_seconds": duration_seconds,
        }
        self.active_boosts.append(boost)
        # NOTE: total_boost_gained is accrued per second of real download in
        # update_download_progress (realised boost), not here -- adding the
        # whole boost up front would double-count it.
        return {
            "success": True,
            "boost_mbps": boost_mbps,
            "duration_seconds": duration_seconds,
            "expires_at": boost["expires_at"],
            "active_boost_mbps": self.get_active_boost_mbps(),
        }

    def _prune_expired_boosts(self) -> None:
        now = time.time()
        self.active_boosts = [b for b in self.active_boosts
                              if b.get("expires_at", 0) > now]

    def get_active_boost_mbps(self) -> float:
        """Currently active boost in Mbps (0.0 when none / all expired)."""
        self._prune_expired_boosts()
        return sum(b.get("boost_mbps", 0.0) for b in self.active_boosts)

    def effective_download_rate_limit_bps(self, measured_download_bps: float) -> int:
        """libtorrent download_rate_limit (bytes/sec) while a boost is active.

        ``measured_download_bps`` is the live measured speed. The limit is
        measured + boost, so the session is never capped below what the
        swarm is already delivering plus the bought boost. Returns 0
        (unlimited) when no boost is active, or when nothing has been
        measured yet (a limit of just the boost would CAP a fresh download
        to the boost size -- the boost applies once speed is measured).
        """
        boost_mbps = self.get_active_boost_mbps()
        if boost_mbps <= 0 or measured_download_bps <= 0:
            return 0
        return int(float(measured_download_bps)
                   + mbps_to_bytes_per_sec(boost_mbps))

    # -- Economics engine feed --------------------------------------------

    def attach_economics_engine(self, engine, client_id: str) -> None:
        """Attach the DINO/CROC engine fed by publish_torrent_speed()."""
        self.economics_engine = engine
        self.economics_client_id = client_id

    def _feed_economy(self, download_id: str, download_bytes_per_sec: float,
                      upload_bytes_per_sec: float) -> None:
        """One economy sample per publish (rates in MB/s, bytes as bytes).

        The engine's update_bandwidth_metrics() previously had no live-app
        caller at all (only test code). It is safe to call from the worker
        thread: the engine opens a fresh SQLite connection per call.
        """
        if self.economics_engine is None or not self.economics_client_id:
            return
        now = time.monotonic()
        prev = self._econ_last_sample.get(download_id)
        self._econ_last_sample[download_id] = (
            now, download_bytes_per_sec, upload_bytes_per_sec)
        if prev is None:
            return  # No interval yet -- nothing to accrue.
        dt = now - prev[0]
        if dt <= 0 or dt > 3600:
            return
        if download_bytes_per_sec <= 0 and upload_bytes_per_sec <= 0:
            return  # idle/seeding-zero: no DB writes for nothing
        pend = self._econ_pending.setdefault(
            download_id, [0.0, 0.0, 0.0, now])
        pend[0] += dt
        pend[1] += upload_bytes_per_sec * dt
        pend[2] += download_bytes_per_sec * dt
        if now - pend[3] < 30.0:
            return
        total_dt, up_bytes, down_bytes = pend[0], pend[1], pend[2]
        del self._econ_pending[download_id]
        if total_dt <= 0:
            return
        try:
            # Average rates over the batch window (MB/s decimal);
            # byte deltas are exact accumulated bytes.
            self.economics_engine.update_bandwidth_metrics(
                self.economics_client_id,
                (up_bytes / total_dt) / 1_000_000.0,
                (down_bytes / total_dt) / 1_000_000.0,
                up_bytes,
                down_bytes,
                elapsed_s=total_dt,
            )
        except Exception as e:
            print(f"⚠️ Economy feed failed: {e}")

    def flush_economy(self, download_id: str = None) -> None:
        """Flush batched economics samples (finish/shutdown)."""
        if self.economics_engine is None or not self.economics_client_id:
            return
        ids = [download_id] if download_id else list(self._econ_pending)
        for did in ids:
            pend = self._econ_pending.pop(did, None)
            if not pend or pend[0] <= 0:
                continue
            total_dt, up_bytes, down_bytes = pend[0], pend[1], pend[2]
            try:
                self.economics_engine.update_bandwidth_metrics(
                    self.economics_client_id,
                    (up_bytes / total_dt) / 1_000_000.0,
                    (down_bytes / total_dt) / 1_000_000.0,
                    up_bytes, down_bytes, elapsed_s=total_dt)
            except Exception as e:
                print(f"⚠️ Economy flush failed: {e}")

    def record_torrent_completion(self, torrent_hash: str, torrent_name: str,
                                  activity_type: str, bytes_transferred: float,
                                  duration_seconds: float,
                                  peers_connected: int = 1) -> Optional[Dict]:
        """Record a completed torrent with the economics engine (CROC path).

        This is the live-app caller record_torrent_activity() previously
        never had (only test code). Returns the engine's result, or None
        when no engine is attached.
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

    def calculate_speed_allocation(self, measured_speed: float) -> Tuple[float, float, float]:
        """
        Calculate speed allocation between user downloads and egging system
        
        Args:
            measured_speed: Current measured download speed in Mbps
            
        Returns:
            Tuple of (user_speed, egging_speed, boost_speed)
        """
        self.current_download_speed = measured_speed
        
        # Base allocation (60% egging, 40% user)
        base_egging_speed = measured_speed * (self.egging_allocation_percent / 100)
        base_user_speed = measured_speed * (self.user_allocation_percent / 100)
        
        # Calculate premium boost
        boost_speed = 0.0
        if self.is_premium:
            # 20% boost to compensate for the 60% egging allocation
            boost_speed = measured_speed * (self.premium_egging_boost / 100)
            self.boost_multiplier = 1.0 + (self.premium_egging_boost / 100)
        else:
            self.boost_multiplier = 1.0
        
        # Apply boost to user speed
        final_user_speed = base_user_speed + boost_speed
        final_egging_speed = base_egging_speed
        
        # Ensure we don't exceed total available speed
        total_allocated = final_user_speed + final_egging_speed
        if total_allocated > measured_speed:
            # Scale down proportionally
            scale_factor = measured_speed / total_allocated
            final_user_speed *= scale_factor
            final_egging_speed *= scale_factor
            boost_speed *= scale_factor
        
        self.allocated_user_speed = final_user_speed
        self.allocated_egging_speed = final_egging_speed
        
        return final_user_speed, final_egging_speed, boost_speed
    
    def start_download(self, download_id: str, download_name: str, 
                      total_size_mb: float) -> Dict:
        """Start tracking a new download with speed management"""
        download_info = {
            "id": download_id,
            "name": download_name,
            "total_size_mb": total_size_mb,
            "downloaded_mb": 0.0,
            "egging_contributed_mb": 0.0,
            "start_time": time.time(),
            "last_update": time.time(),
            "average_speed": 0.0,
            "user_speed": 0.0,
            "egging_speed": 0.0,
            "boost_gained": 0.0
        }
        
        self.active_downloads[download_id] = download_info
        
        print(f"📥 Started download: {download_name}")
        print(f"   📊 Size: {total_size_mb:.1f} MB")
        print(f"   🐊 Egging allocation: {self.egging_allocation_percent}%")
        if self.is_premium:
            print(f"   🎖️ Premium boost: +{self.premium_egging_boost}%")
        
        return download_info
    
    def update_download_progress(self, download_id: str, current_speed: float, 
                               downloaded_mb: float) -> Dict:
        """Update download progress and speed allocation"""
        if download_id not in self.active_downloads:
            return {}
        
        download_info = self.active_downloads[download_id]
        
        # Calculate speed allocation for this download
        user_speed, egging_speed, boost_speed = self.calculate_speed_allocation(current_speed)
        
        # Update download info
        download_info["downloaded_mb"] = downloaded_mb
        download_info["last_update"] = time.time()
        download_info["user_speed"] = user_speed
        download_info["egging_speed"] = egging_speed
        download_info["boost_gained"] = boost_speed
        
        # Calculate time delta for contribution calculation
        time_delta = time.time() - download_info.get("last_speed_update", time.time())
        download_info["last_speed_update"] = time.time()
        
        # Calculate egging contribution (speed * time).
        # egging_speed is Mbps; Mbps * seconds / 8 = MB. (The old formula,
        # Mbps * (seconds/3600) * 8/1024, mixed hours with a bogus factor.)
        egging_contribution = megabytes_from_mbps_seconds(egging_speed, time_delta)
        download_info["egging_contributed_mb"] += egging_contribution
        self.total_egging_contribution += egging_contribution

        # Update statistics (total_boost_gained is MB, like the contribution).
        self.total_boost_gained += megabytes_from_mbps_seconds(
            boost_speed, time_delta)
        
        return {
            "download_id": download_id,
            "user_speed": user_speed,
            "egging_speed": egging_speed,
            "boost_speed": boost_speed,
            "total_speed": current_speed,
            "egging_contributed": download_info["egging_contributed_mb"],
            "progress_percent": (downloaded_mb / download_info["total_size_mb"]) * 100
        }
    
    def finish_download(self, download_id: str) -> Optional[Dict]:
        """Finish tracking a download and generate final stats"""
        if download_id not in self.active_downloads:
            return None
        
        self.flush_economy(download_id)
        download_info = self.active_downloads[download_id]
        download_info["end_time"] = time.time()
        download_info["total_duration"] = download_info["end_time"] - download_info["start_time"]
        
        # Calculate final statistics (speeds in MB/s, not MB/hour).
        final_stats = {
            "download_name": download_info["name"],
            "total_size_mb": download_info["total_size_mb"],
            "total_duration_minutes": download_info["total_duration"] / 60,
            "average_total_speed": download_info["total_size_mb"] / download_info["total_duration"] if download_info["total_duration"] > 0 else 0,
            "egging_contributed_mb": download_info["egging_contributed_mb"],
            "egging_percentage": (download_info["egging_contributed_mb"] / download_info["total_size_mb"]) * 100 if download_info["total_size_mb"] > 0 else 0,
            "boost_gained_mb": megabytes_from_mbps_seconds(download_info["boost_gained"], download_info["total_duration"]),
            "is_premium": self.is_premium
        }
        
        # Remove from active downloads
        del self.active_downloads[download_id]
        
        # Update persistent statistics
        self.save_config()
        
        print(f"✅ Download completed: {download_info['name']}")
        print(f"   📊 Total: {final_stats['total_size_mb']:.1f} MB")
        print(f"   🐊 Egging contributed: {final_stats['egging_contributed_mb']:.1f} MB ({final_stats['egging_percentage']:.1f}%)")
        if self.is_premium:
            print(f"   🎖️ Premium boost gained: {final_stats['boost_gained_mb']:.1f} MB")
        
        return final_stats
    
    def get_current_allocation_info(self) -> Dict:
        """Get current speed allocation information"""
        return {
            "current_speed": self.current_download_speed,
            "user_allocation": {
                "percent": self.user_allocation_percent,
                "speed": self.allocated_user_speed,
                "boost": self.allocated_user_speed - (self.current_download_speed * 0.4) if self.is_premium else 0.0
            },
            "egging_allocation": {
                "percent": self.egging_allocation_percent,
                "speed": self.allocated_egging_speed,
            },
            "premium_status": {
                "is_premium": self.is_premium,
                "boost_percent": self.premium_egging_boost if self.is_premium else 0,
                "boost_multiplier": self.boost_multiplier
            },
            "active_downloads": len(self.active_downloads),
            "total_contributed": self.total_egging_contribution
        }
    
    def get_statistics(self) -> Dict:
        """Get comprehensive speed management statistics"""
        return {
            "allocation_settings": {
                "egging_percent": self.egging_allocation_percent,
                "user_percent": self.user_allocation_percent,
                "premium_boost": self.premium_egging_boost if self.is_premium else 0
            },
            "lifetime_stats": {
                "total_egging_contribution_mb": self.total_egging_contribution,
                "total_boost_gained_mb": self.total_boost_gained,  # already MB
                "downloads_tracked": len(self.active_downloads),
                "premium_active": self.is_premium
            },
            "current_session": {
                "current_speed": self.current_download_speed,
                "user_speed": self.allocated_user_speed,
                "egging_speed": self.allocated_egging_speed,
                "boost_multiplier": self.boost_multiplier,
                "active_downloads": list(self.active_downloads.keys())
            }
        }


# Integration helper functions
def integrate_with_torrent_worker(torrent_worker, speed_manager):
    """Integrate speed manager with torrent worker"""
    original_run = torrent_worker.run
    
    def enhanced_run():
        download_id = f"torrent_{id(torrent_worker)}"
        
        # Start speed tracking
        speed_manager.start_download(
            download_id, 
            getattr(torrent_worker, 'magnet', 'Unknown')[:50], 
            100.0  # Estimate, will be updated
        )
        
        # Run original torrent logic with speed monitoring
        try:
            original_run()
        finally:
            # Finish speed tracking
            speed_manager.finish_download(download_id)
    
    torrent_worker.run = enhanced_run
    return torrent_worker


# Example usage and testing
if __name__ == "__main__":
    print("🚀 Testing Download Speed Management System")
    print("=" * 50)
    
    # Create speed manager
    manager = DownloadSpeedManager()
    
    # Test free version
    print("\n📦 Testing Free Version:")
    manager.set_premium_status(False)
    
    user_speed, egging_speed, boost = manager.calculate_speed_allocation(10.0)  # 10 Mbps
    print(f"Total speed: 10.0 Mbps")
    print(f"User gets: {user_speed:.1f} Mbps ({(user_speed/10)*100:.0f}%)")
    print(f"Egging gets: {egging_speed:.1f} Mbps ({(egging_speed/10)*100:.0f}%)")
    print(f"Boost: {boost:.1f} Mbps")
    
    # Test premium version
    print("\n🎖️ Testing Premium Version:")
    manager.set_premium_status(True)
    
    user_speed, egging_speed, boost = manager.calculate_speed_allocation(10.0)  # 10 Mbps
    print(f"Total speed: 10.0 Mbps")
    print(f"User gets: {user_speed:.1f} Mbps ({(user_speed/10)*100:.0f}%)")
    print(f"Egging gets: {egging_speed:.1f} Mbps ({(egging_speed/10)*100:.0f}%)")
    print(f"Premium boost: {boost:.1f} Mbps ({(boost/10)*100:.0f}%)")
    
    # Test download tracking
    print("\n📥 Testing Download Tracking:")
    download_info = manager.start_download("test_download", "Test File.mp4", 500.0)
    
    # Simulate progress updates
    for i in range(5):
        progress = manager.update_download_progress("test_download", 8.0, 100.0 * (i+1))
        print(f"Progress {(i+1)*20}%: User={progress['user_speed']:.1f}Mbps, Egging={progress['egging_speed']:.1f}Mbps")
    
    # Finish download
    final_stats = manager.finish_download("test_download")
    
    print(f"\n📊 Final Statistics:")
    stats = manager.get_statistics()
    print(json.dumps(stats, indent=2))