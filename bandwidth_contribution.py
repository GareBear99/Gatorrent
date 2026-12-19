#!/usr/bin/env python3
"""
Bandwidth Contribution System
Allows users to contribute a small portion of their bandwidth to support
the distributed content delivery network for updates and website functionality.
"""

import time
import threading
import socket
import json
import requests
# NOTE: `speedtest` is imported lazily inside run_speed_test() only.
# A speed test saturates the user's link, so it must never happen as a
# side effect of import, startup, or monitoring -- explicit call only.
import psutil
from PyQt5 import QtCore, QtWidgets
from datetime import datetime, timedelta
from gat_egging_system import GATEggingSystem, GATCoinSystem
from gatorrent_common import TripleBuffer
from speed_ring import bits_per_sec_to_mbps


class BandwidthContributionSystem(QtCore.QObject):
    """System to measure and contribute user bandwidth to distributed CDN"""
    
    bandwidth_measured = QtCore.pyqtSignal(float, float)  # upload, download speeds
    contribution_status = QtCore.pyqtSignal(str)  # status message

    # Waste audit: a speed test is an explicit, user-initiated action.
    # A successful result is cached for 30 minutes (the old automatic
    # re-test interval) and a failure for 60 s, so repeated explicit
    # calls inside the window reuse the cache instead of re-saturating
    # the link. run_speed_test(force=True) bypasses the cache, never
    # the single-flight guard.
    SPEED_TEST_CACHE_SECONDS = 30 * 60.0
    SPEED_TEST_FAILURE_CACHE_SECONDS = 60.0
    
    def __init__(self, config_manager=None):
        super().__init__()
        self.config_manager = config_manager
        
        # Default settings
        self.contribution_enabled = True
        self.base_contribution_percentage = 0.001  # Always contribute 0.001% while running
        self.bonus_contribution_percentage = 0.0  # Additional contribution for speed boost (0-2%)
        self.max_contribution_mbps = 5.0  # Never exceed 5 Mbps contribution (cap for ratio system)
        self.min_user_speed_mbps = 10.0  # Only contribute if user has >10 Mbps upload
        
        # Download speed boost settings
        self.download_boost_enabled = False
        self.download_boost_multiplier = 1.0  # Speed boost multiplier based on contribution
        self.network_average_speed = 0.0  # Average network speed from server
        
        # Torrent bandwidth siphoning
        self.torrent_download_siphon_rate = 0.10  # 10% of torrent download speed
        self.torrent_seeding_siphon_rate = 0.10  # 10% of torrent seeding speed per directory
        self.current_torrent_downloads = {}  # active download sessions
        self.current_torrent_seeding = {}  # active seeding per directory
        self.total_torrent_siphoned_mbps = 0.0  # Total siphoned from torrents
        self.total_torrent_siphoned_kbps = 0.0  # Total siphoned from torrents in kbps
        
        # Bandwidth tracking
        self.upload_speed_mbps = 0
        self.download_speed_mbps = 0
        self.base_contribution_speed_mbps = 0  # Always-on contribution
        self.bonus_contribution_speed_mbps = 0  # Extra contribution for speed boost
        self.total_contribution_speed_mbps = 0  # Total contribution
        self.last_speed_test = None

        # S7: triple buffer holding the latest immutable speed measurement
        # (upload_mbps, download_mbps, status). The speed-test thread is the
        # single writer; the GUI-thread slot applies it to the attributes
        # below. No attribute is written from the worker thread anymore.
        self.measurement_buffer = TripleBuffer()
        
        # Server statistics
        self.server_stats = {
            'total_bandwidth_mbps': 0,
            'total_clients': 0,
            'network_capacity_gbh': 0,
            'last_updated': None
        }
        
        # Network state
        # No contribution server is configured. The old placeholder
        # ("your-cdn-server.com", a domain Gary does not own) used to make
        # this client open a raw TCP socket to it after every speed test
        # and obey serve_file / relay_data requests from whoever answered.
        # That is gated off: _contribution_worker returns without opening
        # any socket unless a real server host is configured here.
        self.is_contributing = False
        self.contribution_server_host = ""  # No server configured; set to a real host to enable contribution
        self.contribution_server_port = 8080
        self.client_id = self.generate_client_id()

        # Gatorrent Egging System (must come after self.client_id is assigned)
        self.egging_system = GATEggingSystem(self.client_id)
        self.gat_coin_system = GATCoinSystem()
        self.bandwidth_redistributed_mbps = 0.0  # Bandwidth being redistributed from server
        self.redistribution_rate = 0.0  # Rate of redistribution from server pool
        
        # Timers and threads. Created ONCE here and only started/stopped
        # by start/stop_bandwidth_monitoring -- the old code built a new
        # pair of timers on every start call (settings save included),
        # stacking duplicate 10 s/15 s wakeups that were never stopped.
        # There is deliberately NO speed-test timer: no automatic or
        # periodic speed tests, ever (see run_speed_test).
        self.speed_test_timer = None  # compat attr; never created/started
        self.server_stats_timer = QtCore.QTimer(self)
        self.server_stats_timer.timeout.connect(self.request_server_stats)
        self.torrent_cleanup_timer = QtCore.QTimer(self)
        self.torrent_cleanup_timer.timeout.connect(
            self.cleanup_stale_torrent_data)
        self._monitoring_active = False
        self.contribution_thread = None

        # Speed-test single-flight + cache state (lock-guarded; the
        # worker thread is the only writer of the cached result).
        self._speed_test_lock = threading.Lock()
        self._speed_test_in_flight = False
        self._speed_test_thread = None
        self._cached_upload_mbps = None
        self._cached_download_mbps = None
        self._last_speed_test_success = None  # time.monotonic()
        self._last_speed_test_failure = None  # time.monotonic()
        
        # Load settings
        self.load_settings()
        
        self.log_event("[BANDWIDTH] Contribution system initialized")
    
    def generate_client_id(self):
        """Generate unique client ID for this user"""
        import uuid
        import hashlib
        
        # Create a unique but anonymous ID
        machine_id = str(uuid.getnode())  # MAC address
        user_hash = hashlib.sha256(machine_id.encode()).hexdigest()[:16]
        return f"client_{user_hash}"
    
    def load_settings(self):
        """Load bandwidth contribution settings from config"""
        if self.config_manager:
            config = self.config_manager.get("bandwidth_contribution", {})
            self.contribution_enabled = config.get("enabled", True)
            self.bonus_contribution_percentage = config.get("bonus_percentage", 0.0)
            self.max_contribution_mbps = config.get("max_mbps", 5.0)
            self.download_boost_enabled = config.get("download_boost_enabled", False)
            
            # Load user consent (always True for base contribution)
            self.user_consent = True  # Base contribution always enabled
    
    def save_settings(self):
        """Save bandwidth contribution settings to config"""
        if self.config_manager:
            config = {
                "enabled": self.contribution_enabled,
                "bonus_percentage": self.bonus_contribution_percentage,
                "max_mbps": self.max_contribution_mbps,
                "download_boost_enabled": self.download_boost_enabled,
                "user_consent": True  # Always True for base contribution
            }
            self.config_manager.set("bandwidth_contribution", config)
    
    def start_bandwidth_monitoring(self):
        """Start monitoring timers (idempotent).

        Waste audit: this must NOT run a speed test. The old version ran
        one immediately and then every 30 minutes, saturating the user's
        link at startup and forever after, and built a fresh pair of
        timers on every call so repeated calls (e.g. each settings save)
        stacked duplicate timers. Speed tests now happen only via an
        explicit run_speed_test() call. The two monitoring timers are
        created once in __init__; starting an already-running timer is a
        no-op here instead of a restart/stack.
        """
        # Base contribution is always enabled while app is running
        self.user_consent = True

        if self._monitoring_active:
            return
        self._monitoring_active = True

        # Server stats: request_server_stats() is a no-op unless
        # contributing, so 10 s was pure wakeup waste; 60 s is plenty.
        if not self.server_stats_timer.isActive():
            self.server_stats_timer.start(60000)
        # Torrent data cleanup (stale threshold is 30 s).
        if not self.torrent_cleanup_timer.isActive():
            self.torrent_cleanup_timer.start(15000)

        self.log_event("[BANDWIDTH] Bandwidth monitoring started "
                       "(no automatic speed test)")

    def stop_bandwidth_monitoring(self):
        """Stop the monitoring timers (idempotent)."""
        self._monitoring_active = False
        self.server_stats_timer.stop()
        self.torrent_cleanup_timer.stop()

    def run_speed_test(self, force: bool = False) -> bool:
        """Explicitly run a speed test in a background thread.

        This is the ONLY entry point that runs a speed test -- nothing
        calls it automatically. Single-flight: a call while a test is
        already running is refused. Cached: a call within
        SPEED_TEST_CACHE_SECONDS of the last success (or
        SPEED_TEST_FAILURE_CACHE_SECONDS of the last failure) reuses the
        cached result instead of re-saturating the link, unless
        force=True. Returns True if a test was started.
        """
        now = time.monotonic()
        with self._speed_test_lock:
            if self._speed_test_in_flight:
                self.log_event("[BANDWIDTH] Speed test already running; "
                               "ignoring duplicate request")
                return False
            if not force:
                if (self._last_speed_test_success is not None
                        and now - self._last_speed_test_success
                        < self.SPEED_TEST_CACHE_SECONDS):
                    cached = (self._cached_upload_mbps,
                              self._cached_download_mbps)
                    self.contribution_status.emit(
                        f"Speed test cached: {cached[0]:.2f} Mbps up, "
                        f"{cached[1]:.2f} Mbps down")
                    self.log_event("[BANDWIDTH] Speed test served from "
                                   "cache; link not re-tested")
                    return False
                if (self._last_speed_test_failure is not None
                        and now - self._last_speed_test_failure
                        < self.SPEED_TEST_FAILURE_CACHE_SECONDS):
                    self.contribution_status.emit(
                        "Speed test failed recently; not retrying yet")
                    return False
            self._speed_test_in_flight = True

        def speed_test_worker():
            try:
                self.contribution_status.emit("Measuring internet speed...")

                # Lazy import: only an explicit test pays for / needs it.
                import speedtest
                st = speedtest.Speedtest()
                st.get_best_server()

                # Measure download and upload speeds (bits/sec from speedtest)
                download_bps = st.download()
                upload_bps = st.upload()

                # Convert bits/sec to Mbps (divide by 1,000,000 -- the old
                # /(1024*1024) gave mebibits/sec, ~4.9% under true Mbps).
                download_mbps = bits_per_sec_to_mbps(download_bps)
                upload_mbps = bits_per_sec_to_mbps(upload_bps)

                with self._speed_test_lock:
                    self._cached_upload_mbps = upload_mbps
                    self._cached_download_mbps = download_mbps
                    self._last_speed_test_success = time.monotonic()
                    self._last_speed_test_failure = None

                # S7: publish the immutable measurement; the GUI-thread
                # slot (on_bandwidth_measured) applies it to the attributes
                # and runs the contribution decision. The worker thread
                # writes nothing shared (cache above is lock-guarded).
                self.measurement_buffer.publish((upload_mbps, download_mbps, "ok"))

                # Emit signal as a wake-up only (args kept for compat)
                self.bandwidth_measured.emit(upload_mbps, download_mbps)

                self.log_event(f"[BANDWIDTH] Speed test: {upload_mbps:.2f} Mbps up, "
                             f"{download_mbps:.2f} Mbps down")

            except Exception as e:
                with self._speed_test_lock:
                    self._last_speed_test_failure = time.monotonic()
                self.log_event(f"[ERROR] Speed test failed: {e}")
                self.measurement_buffer.publish((0.0, 0.0, "failed"))
                self.contribution_status.emit("Speed test failed")
            finally:
                with self._speed_test_lock:
                    self._speed_test_in_flight = False

        # Run in thread to avoid blocking UI
        thread = threading.Thread(target=speed_test_worker, daemon=True,
                                  name="explicit-speed-test")
        self._speed_test_thread = thread
        thread.start()
        return True
    
    def calculate_contribution_speed(self):
        """Calculate base and bonus bandwidth contribution"""
        if self.upload_speed_mbps <= 0:
            self.base_contribution_speed_mbps = 0
            self.bonus_contribution_speed_mbps = 0
            self.total_contribution_speed_mbps = 0
            return
        
        # Always contribute base amount (0.001%) if user has decent speed
        if self.upload_speed_mbps >= self.min_user_speed_mbps:
            self.base_contribution_speed_mbps = self.upload_speed_mbps * self.base_contribution_percentage
        else:
            self.base_contribution_speed_mbps = 0
        
        # Calculate bonus contribution for download speed boost
        if self.download_boost_enabled and self.bonus_contribution_percentage > 0:
            self.bonus_contribution_speed_mbps = self.upload_speed_mbps * self.bonus_contribution_percentage
        else:
            self.bonus_contribution_speed_mbps = 0
        
        # Calculate torrent siphoned bandwidth
        self.calculate_torrent_siphon()
        
        # Total contribution with 5 Mbps cap (including torrent siphoning)
        total_calculated = self.base_contribution_speed_mbps + self.bonus_contribution_speed_mbps + self.total_torrent_siphoned_mbps
        self.total_contribution_speed_mbps = min(total_calculated, self.max_contribution_mbps)
        
        # Calculate download boost multiplier based on contribution ratio
        # More you give = more speed boost you get from the network
        if self.bonus_contribution_speed_mbps > 0 and self.network_average_speed > 0:
            # Contribution ratio: 0% to 2% = 1x to 3x download speed boost
            contribution_ratio = min(self.bonus_contribution_percentage / 0.02, 1.0)  # Cap at 100% of 2%
            self.download_boost_multiplier = 1.0 + (contribution_ratio * 2.0)  # 1x to 3x boost
        else:
            self.download_boost_multiplier = 1.0
    
    def calculate_torrent_siphon(self):
        """Calculate bandwidth siphoned from active torrents in both Mbps and kbps"""
        total_siphoned_mbps = 0.0
        
        try:
            # Calculate siphoned bandwidth from downloads (10% of download speed)
            for torrent_id, download_info in self.current_torrent_downloads.items():
                download_speed_mbps = download_info.get('speed_mbps', 0)
                siphoned = download_speed_mbps * self.torrent_download_siphon_rate
                total_siphoned_mbps += siphoned
            
            # Calculate siphoned bandwidth from seeding (10% per directory)
            for directory, seeding_info in self.current_torrent_seeding.items():
                seed_speed_mbps = seeding_info.get('speed_mbps', 0)
                siphoned = seed_speed_mbps * self.torrent_seeding_siphon_rate
                total_siphoned_mbps += siphoned
            
            self.total_torrent_siphoned_mbps = total_siphoned_mbps
            # Convert Mbps to kbps for detailed tracking
            self.total_torrent_siphoned_kbps = total_siphoned_mbps * 1000.0
            
        except Exception as e:
            self.log_event(f"[ERROR] Error calculating torrent siphon: {e}")
            self.total_torrent_siphoned_mbps = 0.0
            self.total_torrent_siphoned_kbps = 0.0
    
    def update_torrent_download_speed(self, torrent_id, speed_mbps, directory=None):
        """Update current torrent download speed for siphoning calculation"""
        self.current_torrent_downloads[torrent_id] = {
            'speed_mbps': speed_mbps,
            'directory': directory,
            'last_updated': time.time()
        }
        # Recalculate contribution immediately
        self.calculate_contribution_speed()
    
    def update_torrent_seeding_speed(self, directory, total_seed_speed_mbps):
        """Update current torrent seeding speed per directory for siphoning"""
        self.current_torrent_seeding[directory] = {
            'speed_mbps': total_seed_speed_mbps,
            'last_updated': time.time()
        }
        # Recalculate contribution immediately
        self.calculate_contribution_speed()
    
    def remove_torrent_download(self, torrent_id):
        """Remove torrent download from tracking"""
        if torrent_id in self.current_torrent_downloads:
            del self.current_torrent_downloads[torrent_id]
            self.calculate_contribution_speed()
    
    def remove_torrent_seeding(self, directory):
        """Remove torrent seeding from tracking"""
        if directory in self.current_torrent_seeding:
            del self.current_torrent_seeding[directory]
            self.calculate_contribution_speed()
    
    def get_total_siphon_rate_kbps(self) -> float:
        """Get current total siphon rate in kbps"""
        # Convert total contribution from Mbps to kbps
        total_contribution_kbps = self.total_contribution_speed_mbps * 1000.0
        return total_contribution_kbps
    
    def cleanup_stale_torrent_data(self):
        """Clean up torrent data that hasn't been updated recently"""
        current_time = time.time()
        stale_threshold = 30  # 30 seconds
        
        # Remove stale downloads
        stale_downloads = []
        for torrent_id, info in self.current_torrent_downloads.items():
            if current_time - info['last_updated'] > stale_threshold:
                stale_downloads.append(torrent_id)
        
        for torrent_id in stale_downloads:
            del self.current_torrent_downloads[torrent_id]
        
        # Remove stale seeding
        stale_seeding = []
        for directory, info in self.current_torrent_seeding.items():
            if current_time - info['last_updated'] > stale_threshold:
                stale_seeding.append(directory)
        
        for directory in stale_seeding:
            del self.current_torrent_seeding[directory]
        
        if stale_downloads or stale_seeding:
            self.calculate_contribution_speed()
    
    def should_contribute(self):
        """Check if we should contribute bandwidth (always True for base contribution)"""
        return (
            self.contribution_enabled and
            getattr(self, 'user_consent', False) and
            self.total_contribution_speed_mbps > 0 and
            self.upload_speed_mbps >= self.min_user_speed_mbps and
            not self.is_user_actively_using_bandwidth()
        )
    
    def request_server_stats(self):
        """Request current server statistics"""
        if not self.is_contributing:
            return
            
        try:
            # This would be handled in the contribution worker
            # For now, simulate stats request
            pass
        except Exception as e:
            self.log_event(f"[ERROR] Error requesting server stats: {e}")
    
    def is_user_actively_using_bandwidth(self):
        """Check if user is actively using their bandwidth heavily"""
        try:
            # Check current network usage
            net_io = psutil.net_io_counters()
            current_usage = net_io.bytes_sent + net_io.bytes_recv
            
            # Simple heuristic: if user is using >50% of their bandwidth, don't contribute
            # This is a simplified check - you could make it more sophisticated
            return False  # For now, always allow contribution
            
        except Exception:
            return True  # If we can't measure, err on the side of caution
    
    def start_contribution(self):
        """Start contributing bandwidth to the distributed CDN"""
        if self.is_contributing or self.total_contribution_speed_mbps <= 0:
            return
        
        self.is_contributing = True
        
        # Show detailed contribution status
        base_msg = f"Base: {self.base_contribution_speed_mbps:.3f} Mbps"
        if self.bonus_contribution_speed_mbps > 0:
            bonus_msg = f", Bonus: {self.bonus_contribution_speed_mbps:.3f} Mbps"
            boost_msg = f" (Speed Boost: {self.download_boost_multiplier:.1f}x)"
        else:
            bonus_msg = ""
            boost_msg = ""
        
        self.contribution_status.emit(f"Contributing {self.total_contribution_speed_mbps:.3f} Mbps - {base_msg}{bonus_msg}{boost_msg}")
        
        # Start contribution thread
        self.contribution_thread = threading.Thread(
            target=self._contribution_worker, 
            daemon=True
        )
        self.contribution_thread.start()
        
        self.log_event(f"[BANDWIDTH] Started contributing {self.total_contribution_speed_mbps:.3f} Mbps (Base: {self.base_contribution_speed_mbps:.3f}, Bonus: {self.bonus_contribution_speed_mbps:.3f})")
    
    def stop_contribution(self):
        """Stop contributing bandwidth"""
        if not self.is_contributing:
            return
        
        self.is_contributing = False
        self.contribution_status.emit("Not contributing")
        
        # The contribution thread will stop on its own
        self.log_event("[BANDWIDTH] Stopped bandwidth contribution")
    
    def _contribution_worker(self):
        """Worker thread that handles the actual bandwidth contribution"""
        # EGRESS GATE: never open a socket to a placeholder / unconfigured
        # server. "your-cdn-server.com" is a domain Gary does not own; if
        # anyone registered it, this client would have obeyed serve_file /
        # relay_data requests from them. No configured host => no socket.
        _placeholder_hosts = ("", "your-cdn-server.com", "localhost")
        if (self.contribution_server_host or "").strip().lower() in _placeholder_hosts:
            self.log_event("[BANDWIDTH] Contribution disabled: no contribution server configured (no socket opened)")
            self.is_contributing = False
            return
        try:
            # Connect to contribution server
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10.0)
            
            try:
                sock.connect((self.contribution_server_host, self.contribution_server_port))
            except (socket.error, socket.timeout):
                self.log_event("[BANDWIDTH] Could not connect to contribution server")
                self.is_contributing = False
                return
            
            # Send client info
            client_info = {
                "client_id": self.client_id,
                "total_contribution_mbps": self.total_contribution_speed_mbps,
                "base_contribution_mbps": self.base_contribution_speed_mbps,
                "bonus_contribution_mbps": self.bonus_contribution_speed_mbps,
                "torrent_siphoned_mbps": self.total_torrent_siphoned_mbps,
                "upload_speed_mbps": self.upload_speed_mbps,
                "download_speed_mbps": self.download_speed_mbps,
                "download_boost_multiplier": self.download_boost_multiplier,
                "active_torrent_downloads": len(self.current_torrent_downloads),
                "active_torrent_seeding_dirs": len(self.current_torrent_seeding),
                "timestamp": datetime.now().isoformat()
            }
            
            sock.send(json.dumps(client_info).encode() + b'\n')
            
            # Keep connection alive and ready to serve content
            while self.is_contributing:
                try:
                    # Wait for requests from server
                    sock.settimeout(1.0)
                    data = sock.recv(4096)
                    
                    if not data:
                        break
                    
                    # Handle server requests (serve content, relay data, etc.)
                    self._handle_server_request(sock, data)
                    
                except socket.timeout:
                    # Send keepalive
                    try:
                        sock.send(b'KEEPALIVE\n')
                    except:
                        break
                except Exception as e:
                    self.log_event(f"[BANDWIDTH] Contribution error: {e}")
                    break
            
            sock.close()
            
        except Exception as e:
            self.log_event(f"[ERROR] Contribution worker error: {e}")
        finally:
            self.is_contributing = False
    
    def _handle_server_request(self, sock, data):
        """Handle requests from the contribution server"""
        try:
            request = json.loads(data.decode().strip())
            
            if request.get("type") == "serve_file":
                # Serve a file chunk to another user
                self._serve_file_chunk(sock, request)
            elif request.get("type") == "relay_data":
                # Relay data to another peer
                self._relay_data(sock, request)
            elif request.get("type") == "stats_request":
                # Send current stats
                self._send_stats(sock)
                
        except Exception as e:
            self.log_event(f"[ERROR] Error handling server request: {e}")
    
    def _serve_file_chunk(self, sock, request):
        """Serve a file chunk as part of the distributed CDN"""
        # This would serve content like app updates, website assets, etc.
        # Implementation would depend on your specific CDN architecture
        pass
    
    def _relay_data(self, sock, request):
        """Relay data between peers"""
        # This would help route data between users
        pass
    
    def _send_stats(self, sock):
        """Send current contribution stats to server"""
        stats = {
            "client_id": self.client_id,
            "upload_speed": self.upload_speed_mbps,
            # Was self.contribution_speed_mbps -- an attribute that is never
            # assigned (the real one is total_contribution_speed_mbps); this
            # raised AttributeError if the stats path was ever reached.
            "contribution_speed": self.total_contribution_speed_mbps,
            "uptime": time.time() - getattr(self, 'start_time', time.time()),
            "bytes_contributed": getattr(self, 'bytes_contributed', 0)
        }
        
        sock.send(json.dumps(stats).encode() + b'\n')
    
    def show_contribution_settings(self, parent=None):
        """Show bandwidth contribution settings dialog"""
        dialog = QtWidgets.QDialog(parent)
        dialog.setWindowTitle("Bandwidth Contribution Settings")
        dialog.setModal(True)
        dialog.resize(500, 400)
        
        layout = QtWidgets.QVBoxLayout(dialog)
        
        # Info section
        info_text = QtWidgets.QLabel(
            "💡 Bandwidth Contribution System:\n\n"
            "• Base Contribution: 0.001% of your bandwidth (always active while app runs)\n"
            "• Speed Boost: Give more bandwidth to get faster downloads from our network\n"
            "• Fair Trade: The more you contribute, the faster your downloads\n"
            "• 5 Mbps Cap: Your contribution is capped at 5 Mbps maximum\n\n"
            "This helps distribute updates, content, and support all users!"
        )
        info_text.setWordWrap(True)
        layout.addWidget(info_text)
        
        # Current stats
        if self.last_speed_test:
            stats_group = QtWidgets.QGroupBox("📊 Your Connection")
            stats_layout = QtWidgets.QVBoxLayout(stats_group)
            
            stats_layout.addWidget(QtWidgets.QLabel(f"Upload Speed: {self.upload_speed_mbps:.1f} Mbps"))
            stats_layout.addWidget(QtWidgets.QLabel(f"Download Speed: {self.download_speed_mbps:.1f} Mbps"))
            stats_layout.addWidget(QtWidgets.QLabel(f"Base Contribution: {self.base_contribution_speed_mbps:.3f} Mbps (always on)"))
            stats_layout.addWidget(QtWidgets.QLabel(f"Bonus Contribution: {self.bonus_contribution_speed_mbps:.3f} Mbps"))
            stats_layout.addWidget(QtWidgets.QLabel(f"Torrent Siphoned: {self.total_torrent_siphoned_mbps:.3f} Mbps (auto)"))
            stats_layout.addWidget(QtWidgets.QLabel(f"Total Contribution: {self.total_contribution_speed_mbps:.3f} Mbps"))
            
            # Torrent activity details
            if self.current_torrent_downloads or self.current_torrent_seeding:
                torrent_details = []
                if self.current_torrent_downloads:
                    torrent_details.append(f"{len(self.current_torrent_downloads)} downloading")
                if self.current_torrent_seeding:
                    torrent_details.append(f"{len(self.current_torrent_seeding)} seeding dirs")
                stats_layout.addWidget(QtWidgets.QLabel(f"🌊 Active Torrents: {', '.join(torrent_details)}"))
            if self.download_boost_multiplier > 1.0:
                stats_layout.addWidget(QtWidgets.QLabel(f"🚀 Your Download Boost: {self.download_boost_multiplier:.1f}x faster"))
            
            layout.addWidget(stats_group)
            
        # Server stats
        server_stats_group = QtWidgets.QGroupBox("🌐 Network Statistics")
        server_stats_layout = QtWidgets.QVBoxLayout(server_stats_group)
        
        server_stats_layout.addWidget(QtWidgets.QLabel(f"Total Network Bandwidth: {self.server_stats['total_bandwidth_mbps']:.1f} Mbps"))
        server_stats_layout.addWidget(QtWidgets.QLabel(f"Connected Users: {self.server_stats['total_clients']}"))
        server_stats_layout.addWidget(QtWidgets.QLabel(f"Network Capacity: ~{self.server_stats['network_capacity_gbh']:.1f} GB/hour"))
        if self.server_stats['last_updated']:
            server_stats_layout.addWidget(QtWidgets.QLabel(f"Last Updated: {self.server_stats['last_updated']}"))
        else:
            server_stats_layout.addWidget(QtWidgets.QLabel("Last Updated: Connecting..."))
            
        layout.addWidget(server_stats_group)
        
        # Gatorrent Egging System
        egging_group = QtWidgets.QGroupBox("🥚 Gatorrent Egging System")
        egging_layout = QtWidgets.QVBoxLayout(egging_group)
        
        # Token balances and market caps
        gat_stats = self.egging_system.get_egg_statistics()
        coin_stats = self.gat_coin_system.get_coin_stats()
        
        # GAT Token balance
        gat_balance_layout = QtWidgets.QHBoxLayout()
        gat_balance_layout.addWidget(QtWidgets.QLabel(f"💰 GAT Tokens: {self.egging_system.gat_balance:.4f}"))
        gat_usd_value = self.egging_system.gat_balance * coin_stats['gat_exchange_rate_usd']
        gat_balance_layout.addWidget(QtWidgets.QLabel(f"(in-platform; not deployed, no market price)"))
        gat_balance_layout.addStretch()
        egging_layout.addLayout(gat_balance_layout)
        
        # DINO Token balance
        dino_balance_layout = QtWidgets.QHBoxLayout()
        dino_balance_layout.addWidget(QtWidgets.QLabel(f"🦕 DINO Tokens: {self.egging_system.dino_balance:.6f}"))
        dino_usd_value = self.egging_system.dino_balance * coin_stats['dino_exchange_rate_usd']
        dino_balance_layout.addWidget(QtWidgets.QLabel(f"(in-platform; not deployed, no market price)"))
        dino_balance_layout.addStretch()
        egging_layout.addLayout(dino_balance_layout)
        
        # Market cap information
        market_cap_layout = QtWidgets.QHBoxLayout()
        market_cap_layout.addWidget(QtWidgets.QLabel(f"💹 GAT: not deployed, no market price"))
        market_cap_layout.addWidget(QtWidgets.QLabel(f"🦕 DINO: not deployed, no market price"))
        egging_layout.addLayout(market_cap_layout)
        
        # User rank
        user_rank = self.egging_system.calculate_user_rank()
        egging_layout.addWidget(QtWidgets.QLabel(f"🏆 Rank: {user_rank}"))
        
        # Egg and evolution statistics
        egging_layout.addWidget(QtWidgets.QLabel(f"🥚 Active Eggs: {gat_stats['active_eggs']} (Value: {gat_stats['active_gat_value']:.2f} GAT)"))
        egging_layout.addWidget(QtWidgets.QLabel(f"✅ Completed Eggs: {gat_stats['completed_eggs']} (Ready: {gat_stats['completed_gat_value']:.2f} GAT)"))
        egging_layout.addWidget(QtWidgets.QLabel(f"🔨 Eggs Cracked: {gat_stats['eggs_cracked']}"))
        
        # Evolution collection
        croc_dino_layout = QtWidgets.QHBoxLayout()
        croc_dino_layout.addWidget(QtWidgets.QLabel(f"🐊 Hatched Crocs: {gat_stats['hatched_crocs']}"))
        croc_dino_layout.addWidget(QtWidgets.QLabel(f"🦕 Hatched Dinos: {gat_stats['hatched_dinos']}"))
        egging_layout.addLayout(croc_dino_layout)
        
        # Staking section
        staking_group = QtWidgets.QGroupBox("💹 Governance (staking not available)")
        staking_layout = QtWidgets.QVBoxLayout(staking_group)
        
        # Governance token balance
        gov_balance_layout = QtWidgets.QHBoxLayout()
        gov_balance_layout.addWidget(QtWidgets.QLabel(f"🏦 GAT Governance Tokens: {gat_stats['governance_balance']:.4f}"))
        gov_usd_value = gat_stats['governance_balance'] * coin_stats.get('governance_exchange_rate_usd', 0.0)
        gov_balance_layout.addWidget(QtWidgets.QLabel(f"(in-platform; not deployed, no market price)"))
        staking_layout.addLayout(gov_balance_layout)
        
        # Staked assets
        staked_layout = QtWidgets.QHBoxLayout()
        staked_layout.addWidget(QtWidgets.QLabel(f"💰 Staked Crocs: {gat_stats['staked_crocs']}"))
        staked_layout.addWidget(QtWidgets.QLabel(f"🦕 Staked Dinos: {gat_stats['staked_dinos']}"))
        staking_layout.addLayout(staked_layout)
        
        # Pending rewards
        if gat_stats['pending_staking_rewards'] > 0:
            rewards_label = QtWidgets.QLabel(f"✨ Pending Rewards: {gat_stats['pending_staking_rewards']:.4f} GAT")
            rewards_label.setStyleSheet("color: #28a745; font-weight: bold;")
            staking_layout.addWidget(rewards_label)
        
        # Governance market cap
        gov_market_cap = coin_stats.get('governance_market_cap_usd', 0)
        staking_layout.addWidget(QtWidgets.QLabel(f"💹 Governance: not deployed, no market price"))
        
        egging_layout.addWidget(staking_group)
        
        # Bandwidth redistribution
        redistribution_layout = QtWidgets.QHBoxLayout()
        redistribution_layout.addWidget(QtWidgets.QLabel(f"🔄 Bandwidth Redistributed: {self.bandwidth_redistributed_mbps:.2f} Mbps"))
        redistribution_layout.addWidget(QtWidgets.QLabel(f"(Rate: {self.redistribution_rate:.1f}%)"))
        egging_layout.addLayout(redistribution_layout)
        
        # Network egging stats
        network_stats = self.egging_system.get_network_stats()
        egging_layout.addWidget(QtWidgets.QLabel(f"🌍 Network Egg Pool: {network_stats['network_egg_pool']} eggs"))
        egging_layout.addWidget(QtWidgets.QLabel(f"🎆 Total GAT Distributed: {network_stats['network_gat_distributed']:.0f} GAT"))
        
        # Progress towards next egg
        if gat_stats['active_eggs'] > 0:
            completion_rate = gat_stats['avg_egg_completion_rate'] * 100
            progress_bar = QtWidgets.QProgressBar()
            progress_bar.setMinimum(0)
            progress_bar.setMaximum(100)
            progress_bar.setValue(int(completion_rate))
            progress_bar.setFormat(f"Egg Progress: {completion_rate:.1f}%")
            egging_layout.addWidget(progress_bar)
        
        layout.addWidget(egging_group)
        
        # Settings
        settings_group = QtWidgets.QGroupBox("⚙️ Speed Boost Settings")
        settings_layout = QtWidgets.QVBoxLayout(settings_group)
        
        # Info about base contribution
        base_info = QtWidgets.QLabel("Base contribution (0.001%) is always active while app runs.")
        base_info.setStyleSheet("color: #666; font-style: italic;")
        settings_layout.addWidget(base_info)
        
        # Enable speed boost
        boost_enable_chk = QtWidgets.QCheckBox("Enable Speed Boost (contribute more for faster downloads)")
        boost_enable_chk.setChecked(self.download_boost_enabled)
        settings_layout.addWidget(boost_enable_chk)
        
        # Speed boost slider (0% to 2% additional contribution)
        boost_layout = QtWidgets.QVBoxLayout()
        boost_layout.addWidget(QtWidgets.QLabel("Additional Contribution for Speed Boost:"))
        
        slider_layout = QtWidgets.QHBoxLayout()
        slider_layout.addWidget(QtWidgets.QLabel("0%"))
        
        boost_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        boost_slider.setMinimum(0)  # 0%
        boost_slider.setMaximum(200)  # 2%
        boost_slider.setValue(int(self.bonus_contribution_percentage * 10000))  # Convert to slider value
        boost_slider.setEnabled(boost_enable_chk.isChecked())
        
        slider_layout.addWidget(boost_slider)
        slider_layout.addWidget(QtWidgets.QLabel("2%"))
        
        boost_percentage_label = QtWidgets.QLabel(f"{self.bonus_contribution_percentage:.3f}%")
        boost_percentage_label.setStyleSheet("font-weight: bold; color: #0078d4;")
        
        # Speed boost preview
        if self.bonus_contribution_percentage > 0:
            preview_multiplier = 1.0 + (self.bonus_contribution_percentage / 0.02) * 2.0
            boost_preview_label = QtWidgets.QLabel(f"🚀 Download Speed Boost: {preview_multiplier:.1f}x faster")
            boost_preview_label.setStyleSheet("color: #28a745; font-weight: bold;")
        else:
            boost_preview_label = QtWidgets.QLabel("🚀 Download Speed Boost: 1.0x (no boost)")
            boost_preview_label.setStyleSheet("color: #666;")
        
        def update_boost_percentage(value):
            new_percentage = value / 10000  # Convert back to percentage
            boost_percentage_label.setText(f"{new_percentage:.3f}%")
            
            # Update preview
            if new_percentage > 0:
                preview_multiplier = 1.0 + (new_percentage / 0.02) * 2.0
                boost_preview_label.setText(f"🚀 Download Speed Boost: {preview_multiplier:.1f}x faster")
                boost_preview_label.setStyleSheet("color: #28a745; font-weight: bold;")
            else:
                boost_preview_label.setText("🚀 Download Speed Boost: 1.0x (no boost)")
                boost_preview_label.setStyleSheet("color: #666;")
            
        def on_boost_enable_changed(enabled):
            boost_slider.setEnabled(enabled)
            if not enabled:
                boost_slider.setValue(0)
                update_boost_percentage(0)
                
        boost_enable_chk.toggled.connect(on_boost_enable_changed)
        boost_slider.valueChanged.connect(update_boost_percentage)
        
        boost_layout.addLayout(slider_layout)
        boost_layout.addWidget(boost_percentage_label)
        boost_layout.addWidget(boost_preview_label)
        
        settings_layout.addLayout(boost_layout)
        layout.addWidget(settings_group)
        
        # Privacy notice
        privacy_text = QtWidgets.QLabel(
            "🔒 Privacy: Only anonymous bandwidth is shared. No personal data is collected."
        )
        privacy_text.setStyleSheet("color: #666; font-size: 10px;")
        layout.addWidget(privacy_text)
        
        # Buttons
        buttons_layout = QtWidgets.QHBoxLayout()
        
        test_speed_btn = QtWidgets.QPushButton("Test Speed")
        test_speed_btn.clicked.connect(self.run_speed_test)
        buttons_layout.addWidget(test_speed_btn)
        
        buttons_layout.addStretch()
        
        cancel_btn = QtWidgets.QPushButton("Cancel")
        cancel_btn.clicked.connect(dialog.reject)
        buttons_layout.addWidget(cancel_btn)
        
        save_btn = QtWidgets.QPushButton("Save")
        # Slider is 0-200 (0%-2%); /10000 converts back to the
        # bonus_contribution_percentage fraction. There is no max-Mbps
        # control in this dialog, so the current cap is preserved.
        save_btn.clicked.connect(lambda: self._save_contribution_settings(
            boost_enable_chk.isChecked(),
            boost_slider.value() / 10000,
            self.max_contribution_mbps,
            dialog
        ))
        buttons_layout.addWidget(save_btn)
        
        layout.addLayout(buttons_layout)
        
        dialog.exec_()
    
    def _save_contribution_settings(self, enabled, percentage, max_mbps, dialog):
        """Save contribution settings from dialog"""
        self.contribution_enabled = enabled
        self.user_consent = enabled  # Consent given by enabling
        # These are the attributes the rest of the system actually reads
        # (save_settings persists bonus_percentage / download_boost_enabled).
        self.bonus_contribution_percentage = percentage
        self.download_boost_enabled = enabled
        self.max_contribution_mbps = max_mbps
        
        self.save_settings()
        
        if enabled:
            # Idempotent; does not run a speed test.
            self.start_bandwidth_monitoring()
        else:
            self.stop_contribution()
            self.stop_bandwidth_monitoring()
        
        dialog.accept()
    
    def log_event(self, message):
        """Log bandwidth contribution events"""
        print(f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {message}")


# Example usage in main app
if __name__ == "__main__":
    import sys
    
    app = QtWidgets.QApplication(sys.argv)
    
    # Create bandwidth contribution system
    bandwidth_system = BandwidthContributionSystem()
    
    # Show settings dialog
    bandwidth_system.show_contribution_settings()
    
    sys.exit(app.exec_())