#!/usr/bin/env python3
"""
POBW Consensus Integration - Main App Settings Connection
- Integrates Enhanced Clean POBW System consensus data with main app settings
- DINO/CROC balances reflect from the local POBW system (no distributed consensus check exists — Phase 7)
- Real-time client ID/key authentication with 0.00178% pull validation
- 6-month client retention policy with automatic cleanup
- Clean 250MB partition management
"""

import os
import time
import json
import sqlite3
import threading
from typing import Dict, Optional, Tuple
from enhanced_pobw_clean_system import EnhancedCleanPOBWSystem, BoardWideConsensusData
from gatorrent_common import TripleBuffer, save_secret_json
import logging

# Client-init retry bounds: a failed initialize (e.g. no measured speed
# yet) is retried with backoff, not every integration-loop tick, and
# each distinct failure is logged once per client id.
CLIENT_INIT_RETRY_INITIAL = 30.0    # seconds before first retry
CLIENT_INIT_RETRY_MAX = 1800.0      # backoff cap
MAX_EGGING_CONTRIBUTION_STEPS = 10000

class POBWConsensusIntegration:
    """Integration layer between POBW consensus system and main application"""

    def __init__(self, main_app_instance=None, storage_dir: str = "clean_pobw_storage", server_port: int = 5000):
        self.main_app = main_app_instance
        self.pobw_system = None
        self.client_id = None
        self.client_key = None
        self.is_connected = False
        self.last_balance_update = 0
        self.update_interval = 10  # Update every 10 seconds
        # Always False: speeds are real ring measurements or (0, 0) no-data.
        # (The old random-simulated branch is deleted; see _get_network_speeds.)
        self.network_speeds_simulated = False

        # S4: triple buffer holding the latest immutable balances snapshot
        # {dinos, crocs, eggs_flowing, egg_flow_rate, ...}. The integration
        # thread is the single writer; the GUI thread polls `latest` on its
        # own timer and applies the label updates there (no Qt calls here).
        self.balances_buffer = TripleBuffer()
        # Client-init retry state: which id was last attempted, when it
        # may be retried, current backoff, and what was already logged.
        self._client_init_attempted_id = None
        self._client_init_next_retry_at = 0.0
        self._client_init_backoff = CLIENT_INIT_RETRY_INITIAL
        self._client_init_logged = set()
        # Fingerprint of the last web_stats.json write (stats gen, balances gen).
        self._last_web_stats_fingerprint = None

        # Initialize POBW system
        self.pobw_system = EnhancedCleanPOBWSystem(storage_dir, server_port)

        # Threading
        self.running = False
        self.integration_thread = None

        print("🔗 POBW Consensus Integration initialized")

    def start_integration(self):
        """Start the POBW consensus integration"""
        if self.running:
            return

        self.running = True

        # Start the enhanced clean POBW system
        self.pobw_system.start_clean_pobw_system()

        # Start integration thread for updating main app
        self.integration_thread = threading.Thread(target=self._integration_loop, daemon=True)
        self.integration_thread.start()

        print("🚀 POBW Consensus Integration started")

    def _log_client_init_once(self, client_id, reason, message):
        """Log a client-init failure once per (client id, reason)."""
        key = (client_id, reason)
        if key not in self._client_init_logged:
            if len(self._client_init_logged) >= 1000:
                self._client_init_logged.clear()
            self._client_init_logged.add(key)
            print(message)

    def _client_init_failed(self, attempted_id):
        """Remember the attempted id and schedule the next retry."""
        if attempted_id != self._client_init_attempted_id:
            self._client_init_backoff = CLIENT_INIT_RETRY_INITIAL
        self._client_init_attempted_id = attempted_id
        self._client_init_next_retry_at = time.time() + self._client_init_backoff
        self._client_init_backoff = min(
            self._client_init_backoff * 2, CLIENT_INIT_RETRY_MAX)
        return False

    def initialize_client_from_app(self, force: bool = False) -> bool:
        """Initialize client connection using main app's client ID and settings.

        A failed attempt is remembered (attempted id + next-retry time
        with doubling backoff to CLIENT_INIT_RETRY_MAX) so the
        integration loop does not retry -- and re-log -- every tick.
        ``force=True`` bypasses the backoff wait for a manual retry.
        """
        app_client_id = getattr(self.main_app, 'client_id', None) \
            if self.main_app else None
        if self.is_connected and app_client_id \
                and app_client_id == self.client_id:
            return True
        if (not force and app_client_id is not None
                and app_client_id == self._client_init_attempted_id
                and time.time() < self._client_init_next_retry_at):
            return False
        try:
            if not self.main_app:
                self._log_client_init_once(
                    None, "no_main_app",
                    "⚠️  No main app instance available")
                return self._client_init_failed(None)

            # Get client ID from main app
            if not app_client_id:
                self._log_client_init_once(
                    None, "no_client_id",
                    "⚠️  No client ID found in main app")
                return self._client_init_failed(None)

            # Generate or retrieve client key
            client_key = self._get_or_generate_client_key(app_client_id)

            # Get network speeds (real measured speeds only -- never invented)
            download_speed_kbps, upload_speed_kbps = self._get_network_speeds()

            if download_speed_kbps <= 0 and upload_speed_kbps <= 0:
                # No measured speed exists: do NOT connect with invented
                # speeds (the old code connected on random 20-100 Mbps and
                # recorded a "contribution" from it). Report no data.
                self._log_client_init_once(
                    app_client_id, "no_measured_speed",
                    "⚠️  PoBW: no measured speed from the speed ring -- "
                    "not connecting (no invented speeds)")
                return self._client_init_failed(app_client_id)

            # Connect to POBW system
            success = self.pobw_system.connect_clean_client(
                app_client_id,
                client_key,
                "127.0.0.1",  # Local connection
                download_speed_kbps,
                upload_speed_kbps
            )

            if success:
                self.client_id = app_client_id
                self.client_key = client_key
                self.is_connected = True
                # Success clears the retry state for the next client id.
                self._client_init_attempted_id = None
                self._client_init_next_retry_at = 0.0
                self._client_init_backoff = CLIENT_INIT_RETRY_INITIAL
                self._client_init_logged = {
                    k for k in self._client_init_logged
                    if k[0] != app_client_id}

                print(f"✅ Client initialized: {app_client_id}")
                print(f"   Download: {download_speed_kbps:.1f} kbps (measured)")
                print(f"   Upload: {upload_speed_kbps:.1f} kbps (measured)")
                print(f"   0.00178% pull: {(download_speed_kbps + upload_speed_kbps) * 0.0000178:.3f} kbps")

                return True
            else:
                self._log_client_init_once(
                    app_client_id, "connect_failed",
                    f"❌ Failed to connect client: {app_client_id}")
                return self._client_init_failed(app_client_id)

        except Exception as e:
            self._log_client_init_once(
                app_client_id, "exception:%s" % type(e).__name__,
                f"❌ Error initializing client: {e}")
            return self._client_init_failed(app_client_id)

    def _get_or_generate_client_key(self, client_id: str) -> str:
        """Get or generate secure client key for authentication"""
        try:
            # Try to load existing key from settings
            from gatorrent_common import STATE_HOME as _SH
            settings_file = str(_SH / "pobw_client_keys.json")
            _legacy = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pobw_client_keys.json")
            if not os.path.exists(settings_file) and os.path.exists(_legacy):
                try:
                    os.replace(_legacy, settings_file)
                except OSError:
                    pass

            keys_data = {}
            if os.path.exists(settings_file):
                with open(settings_file, 'r') as f:
                    keys_data = json.load(f)

            if client_id in keys_data:
                return keys_data[client_id]
            else:
                # Generate new secure key
                import hashlib
                import secrets

                random_data = f"{client_id}_{time.time()}_{secrets.token_hex(16)}"
                client_key = hashlib.sha256(random_data.encode()).hexdigest()

                # Save key (Phase 7: client keys are secrets — 0600).
                keys_data[client_id] = client_key
                save_secret_json(settings_file, keys_data)

                print(f"🔑 Generated new client key for: {client_id}")
                return client_key

        except Exception as e:
            print(f"❌ Error managing client key: {e}")
            # Fallback key generation
            return f"fallback_key_{client_id}_{int(time.time())}"

    def _get_network_speeds(self) -> Tuple[float, float]:
        """Get network speeds from the speed ring (real measurements only).

        Returns ``(download_kbps, upload_kbps)`` from the app speed
        manager's ring. ``self.network_speeds_simulated`` is always False
        now: when no speed has been measured this returns (0.0, 0.0) and
        the caller must report "no data" -- the old random 20-100 Mbps
        branch (taken always, because get_current_speeds did not exist on
        the speed manager) is deleted, as is the 25/5 Mbps fallback.
        """
        # No simulated speeds exist any more; the flag stays for callers
        # that label simulated speeds, and is always False.
        self.network_speeds_simulated = False
        try:
            if (hasattr(self.main_app, 'speed_manager') and
                    self.main_app.speed_manager):
                speeds = self.main_app.speed_manager.get_current_speeds()
                if speeds.get('has_data'):
                    download_mbps = speeds.get('download', 0.0)
                    upload_mbps = speeds.get('upload', 0.0)
                    return download_mbps * 1000.0, upload_mbps * 1000.0
            # No measured speed available -- report no data, not a fake number.
            return 0.0, 0.0

        except Exception as e:
            print(f"⚠️  Error getting network speeds: {e}")
            # No measured speed available -- report no data, not a fake number.
            return 0.0, 0.0

    def get_consensus_balances(self) -> Dict[str, int]:
        """Get DINO/CROC balances from consensus board with eggflow integration"""
        try:
            if not self.is_connected or not self.client_id:
                return {'dinos': 0, 'crocs': 0, 'eggs_flowing': 0, 'egg_flow_rate': 0.0}

            # Get client data from online clients
            if self.client_id in self.pobw_system.online_clients:
                client = self.pobw_system.online_clients[self.client_id]

                # Calculate eggflow metrics
                session_time = time.time() - client.session_start
                egg_flow_rate = client.total_session_contribution_kb / max(session_time / 3600, 0.1)  # eggs per hour

                return {
                    'dinos': client.dino_balance,
                    'crocs': client.croc_balance,
                    'mining_luck': client.mining_luck_percentage,
                    'allocation_priority': client.allocation_priority,
                    'session_contribution_kb': client.total_session_contribution_kb,
                    'online_duration': session_time,
                    'eggs_flowing': int(client.total_session_contribution_kb / 1024),  # Convert KB to "eggs"
                    'egg_flow_rate': round(egg_flow_rate, 2),
                    'bandwidth_pull_kb': client.total_session_contribution_kb * 0.0000178,  # 0.00178% pull
                    'consensus_reputation': getattr(client, 'consensus_reputation', 1.0)
                }

            # Fallback to board-wide consensus data
            if self.client_id in self.pobw_system.board_wide_consensus:
                consensus_data = self.pobw_system.board_wide_consensus[self.client_id]
                lifetime_hours = max((time.time() - consensus_data.first_seen) / 3600, 0.1)
                lifetime_egg_flow = consensus_data.total_contributions_kb / lifetime_hours

                return {
                    'dinos': 0,  # Online balances not available
                    'crocs': 0,
                    'total_contributions_kb': consensus_data.total_contributions_kb,
                    'eggs_hatched': consensus_data.total_eggs_hatched,
                    'reputation': consensus_data.consensus_reputation,
                    'first_seen': consensus_data.first_seen,
                    'retention_expires': consensus_data.retention_expires,
                    'eggs_flowing': consensus_data.total_eggs_hatched,
                    'lifetime_egg_flow_rate': round(lifetime_egg_flow, 2),
                    'consensus_status': 'board_validated'
                }

            return {'dinos': 0, 'crocs': 0, 'eggs_flowing': 0, 'egg_flow_rate': 0.0}

        except Exception as e:
            print(f"❌ Error getting consensus balances: {e}")
            return {'dinos': 0, 'crocs': 0, 'eggs_flowing': 0, 'egg_flow_rate': 0.0}

    def update_main_app_balances(self):
        """Publish the latest DINO/CROC balances snapshot (S4).

        The integration thread only publishes an immutable dict to the
        triple buffer. All Qt label updates happen on the GUI thread in
        GatorrentApp.poll_pobw_balances/apply_pobw_balances (Main.py) --
        this method must never touch a widget.
        """
        try:
            if not self.main_app:
                return

            balances = self.get_consensus_balances()
            # Freeze the snapshot: callers must not mutate it after publish.
            self.balances_buffer.publish(dict(balances))

        except Exception as e:
            print(f"❌ Error publishing main app balances: {e}")

    # NOTE (refactor 2026-12-02, S4): _update_pobw_status_display lived here.
    # It wrote Qt widgets (statusBar) from the integration thread, so its
    # logic moved to GatorrentApp.apply_pobw_balances (Main.py), which runs
    # on the GUI thread. The method was deleted, not kept as dead code.

    def trigger_download_egging(self, file_name: str, file_size_mb: float, download_type: str) -> Optional[str]:
        """Trigger egging when download completes"""
        try:
            if not self.is_connected or not self.client_id:
                print("⚠️  POBW client not connected for egging")
                return None

            # Generate unique file ID
            file_id = f"main_app_{int(time.time())}_{hash(file_name) % 10000}"

            # Start download tracking
            success = self.pobw_system.start_clean_download(
                self.client_id, file_id, file_name, file_size_mb, download_type
            )

            if not success:
                print(f"❌ Failed to start POBW download tracking: {file_name}")
                return None

            # Simulate bandwidth contribution during download
            if self.client_id in self.pobw_system.online_clients:
                client = self.pobw_system.online_clients[self.client_id]

                # Simulate realistic bandwidth usage.  The step count
                # is capped: a huge file / tiny speed must not turn
                # this into an unbounded loop.
                if client.total_download_speed_kbps > 0:
                    estimated_download_time = max(
                        1.0, file_size_mb
                        / (client.total_download_speed_kbps / 1024))
                else:
                    estimated_download_time = 1.0
                steps = min(int(estimated_download_time),
                            MAX_EGGING_CONTRIBUTION_STEPS)
                bandwidth_per_second = client.total_download_speed_kbps * 0.7  # 70% utilization

                for _ in range(steps):
                    self.pobw_system.record_clean_bandwidth_contribution(
                        self.client_id, file_id, bandwidth_per_second
                    )

            # Complete download and trigger egging
            egg_id = self.pobw_system.complete_clean_download_and_trigger_egging(
                self.client_id, file_id
            )

            if egg_id:
                print(f"🥚 POBW egging triggered: {file_name} → {egg_id}")

                # Update main app balances after egging
                threading.Timer(2.0, self.update_main_app_balances).start()

                return egg_id
            else:
                print(f"❌ POBW egging failed: {file_name}")
                return None

        except Exception as e:
            print(f"❌ Error triggering POBW egging: {e}")
            return None

    def get_pobw_network_stats(self) -> Dict:
        """Get POBW network statistics for browser display"""
        try:
            if not self.pobw_system:
                return {'error': 'POBW system not available'}

            # Get basic stats from POBW system
            base_stats = self.pobw_system.get_current_clean_stats()

            # Add consensus balances and eggflow data
            balances = self.get_consensus_balances()

            # Create comprehensive browser stats
            browser_stats = {
                'pobw_status': 'online' if self.is_connected else 'offline',
                'client_id': self.client_id,
                'consensus_balances': {
                    'dinos': balances.get('dinos', 0),
                    'crocs': balances.get('crocs', 0),
                    'eggs_flowing': balances.get('eggs_flowing', 0),
                    'egg_flow_rate': balances.get('egg_flow_rate', 0.0),
                    'mining_luck': balances.get('mining_luck', 100.0)
                },
                'network_stats': base_stats,
                'session_stats': {
                    'contribution_kb': balances.get('session_contribution_kb', 0),
                    'bandwidth_pull_kb': balances.get('bandwidth_pull_kb', 0),
                    'online_duration': balances.get('online_duration', 0),
                    'consensus_reputation': balances.get('consensus_reputation', 1.0)
                },
                'eggflow_metrics': {
                    'current_rate': balances.get('egg_flow_rate', 0.0),
                    'total_flowing': balances.get('eggs_flowing', 0),
                    'bandwidth_efficiency': self._calculate_bandwidth_efficiency(balances),
                    'consensus_participation': self.is_connected
                },
                'last_updated': time.time()
            }

            return browser_stats

        except Exception as e:
            print(f"❌ Error getting POBW network stats: {e}")
            return {'error': str(e)}

    def _calculate_bandwidth_efficiency(self, balances: Dict) -> float:
        """Calculate bandwidth efficiency for eggflow"""
        try:
            contribution_kb = balances.get('session_contribution_kb', 0)
            eggs_flowing = balances.get('eggs_flowing', 0)

            if contribution_kb > 0 and eggs_flowing > 0:
                # Efficiency = eggs per MB of bandwidth
                efficiency = eggs_flowing / (contribution_kb / 1024)
                return round(efficiency, 3)
            return 0.0

        except Exception:
            return 0.0

    def update_browser_stats(self):
        """Update browser stats for web dashboard (S4).

        The old code rewrote web_stats.json every 3 s whether or not
        anything changed. Now it writes only when the underlying snapshot
        generation changed (stats buffer gen or balances buffer gen).
        """
        try:
            if not self.pobw_system or not hasattr(self.pobw_system, 'server'):
                return

            # Get current stats
            stats = self.get_pobw_network_stats()

            # Update the web server's stats data
            if hasattr(self.pobw_system.server, 'update_consensus_stats'):
                self.pobw_system.server.update_consensus_stats(stats)

            # Write stats to file for web interface -- only when something changed.
            fingerprint = (
                self.pobw_system.stats_buffer.gen,
                self.balances_buffer.gen,
            )
            if fingerprint == self._last_web_stats_fingerprint:
                return
            self._last_web_stats_fingerprint = fingerprint
            stats_file = os.path.join(self.pobw_system.storage_dir, "web_stats.json")
            with open(stats_file, 'w') as f:
                json.dump(stats, f, indent=2)

        except Exception as e:
            print(f"❌ Error updating browser stats: {e}")

    def _integration_loop(self):
        """Main integration loop for updating main app with consensus data and browser stats"""
        last_browser_update = 0
        browser_update_interval = 30
        error_backoff = 10.0

        while self.running:
            delay = 10.0
            try:
                current_time = time.time()

                # Update balances periodically
                if current_time - self.last_balance_update >= self.update_interval:
                    if self.is_connected:
                        self.update_main_app_balances()
                    self.last_balance_update = current_time

                # Update browser stats more frequently for real-time eggflow
                if current_time - last_browser_update >= browser_update_interval:
                    self.update_browser_stats()
                    last_browser_update = current_time

                # Initialize client if not connected but main app has
                # client ID.  The attempted id is remembered and a
                # failed init is only retried after its backoff, with
                # the attempt logged once per id (not every 10 s).
                if not self.is_connected and self.main_app:
                    app_client_id = getattr(self.main_app, 'client_id', None)
                    if app_client_id and app_client_id != self.client_id:
                        due = (app_client_id
                               != self._client_init_attempted_id
                               or current_time
                               >= self._client_init_next_retry_at)
                        if due:
                            self._log_client_init_once(
                                app_client_id, "attempt",
                                f"🔄 Attempting to initialize POBW "
                                f"client: {app_client_id}")
                            self.initialize_client_from_app()

                error_backoff = 10.0
            except Exception as e:
                print(f"❌ Integration loop error: {e}")
                delay = error_backoff
                error_backoff = min(error_backoff * 2, 300.0)
            finally:
                if self.running:
                    time.sleep(delay)

    def stop_integration(self):
        """Stop the POBW consensus integration"""
        self.running = False

        if self.pobw_system:
            self.pobw_system.stop_clean_pobw_system()

        print("🛑 POBW Consensus Integration stopped")

# Global integration instance
_pobw_integration = None

def initialize_pobw_integration(main_app_instance=None, storage_dir: str = "clean_pobw_storage", server_port: int = 5000):
    """Initialize global POBW consensus integration"""
    global _pobw_integration

    if _pobw_integration is None:
        _pobw_integration = POBWConsensusIntegration(main_app_instance, storage_dir, server_port)
        _pobw_integration.start_integration()

        # Auto-initialize client if main app has client ID
        if main_app_instance:
            threading.Timer(2.0, _pobw_integration.initialize_client_from_app).start()

    return _pobw_integration

# NOTE (refactor 2026-12-02, S4): a shadowed first definition of `get_pobw_integration` lived here (lines 453-456). Python kept only the later definition (now at ~486), so this one never ran; it was removed.

# NOTE (refactor 2026-12-02, S4): a shadowed first definition of `trigger_pobw_download_egging` lived here (lines 458-466). Python kept only the later definition (now at ~490), so this one never ran; it was removed.

# NOTE (refactor 2026-12-02, S4): a shadowed first definition of `get_pobw_consensus_balances` lived here (lines 468-475). Python kept only the later definition (now at ~497), so this one never ran; it was removed.

def get_pobw_browser_stats() -> Dict:
    """Get POBW stats for browser dashboard"""
    global _pobw_integration

    if _pobw_integration:
        return _pobw_integration.get_pobw_network_stats()
    else:
        return {'error': 'POBW integration not initialized'}

def get_pobw_integration() -> Optional[POBWConsensusIntegration]:
    """Get the global POBW consensus integration instance"""
    return _pobw_integration

def trigger_pobw_download_egging(file_name: str, file_size_mb: float, download_type: str = 'url') -> Optional[str]:
    """Convenience function to trigger POBW egging from anywhere in the app"""
    integration = get_pobw_integration()
    if integration:
        return integration.trigger_download_egging(file_name, file_size_mb, download_type)
    return None

def get_pobw_consensus_balances() -> Dict[str, int]:
    """Convenience function to get POBW balances from anywhere in the app"""
    integration = get_pobw_integration()
    if integration:
        return integration.get_consensus_balances()
    return {'dinos': 0, 'crocs': 0}

def update_pobw_main_app_display():
    """Convenience function to update main app display from anywhere"""
    integration = get_pobw_integration()
    if integration:
        integration.update_main_app_balances()

# Example usage and testing
if __name__ == "__main__":
    # Test the integration
    print("🧪 Testing POBW Consensus Integration...")

    # Create mock main app
    class MockMainApp:
        def __init__(self):
            self.client_id = "TEST-CLIENT-001"

    mock_app = MockMainApp()

    # Initialize integration
    integration = initialize_pobw_integration(mock_app, storage_dir="test_pobw_storage", server_port=5001)

    # Wait for initialization
    time.sleep(3)

    # Test getting balances
    balances = get_pobw_consensus_balances()
    print(f"📊 Current balances: {balances}")

    # Test triggering egging
    egg_id = trigger_pobw_download_egging("test_video.mp4", 100.0, "url")
    print(f"🥚 Triggered egging: {egg_id}")

    # Test network stats
    stats = integration.get_pobw_network_stats()
    print(f"🌐 Network stats: {stats}")

    # Keep running for demo
    try:
        print("🎯 Integration running... Check http://localhost:5001 for POBW dashboard")
        print("   Press Ctrl+C to stop")
        while True:
            time.sleep(10)
            balances = get_pobw_consensus_balances()
            print(f"📊 Current balances: 🦕{balances.get('dinos', 0)} 🐊{balances.get('crocs', 0)}")
    except KeyboardInterrupt:
        print("\n🛑 Stopping integration...")
        integration.stop_integration()