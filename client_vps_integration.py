#!/usr/bin/env python3
"""
Client VPS Integration
Connects GAT clients to VPS system for bandwidth stats and siphon distribution
"""

import asyncio
import aiohttp
import json
import time
import logging
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
import psutil
import requests
from typing import Dict, Optional
from gatorrent_common import BoundedQueue
from speed_ring import bytes_per_sec_to_mbps
import uuid
import sys
import os

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VPSClientIntegration:
    """Integrates GAT client with VPS system for bandwidth and economics"""

    def __init__(self, vps_host: str = 'localhost', vps_port: int = 8080,
                 client_id: str = None):
        self.vps_host = vps_host
        self.vps_port = vps_port
        # Main.py passes its persistent client ID; standalone use generates one.
        self.client_id = client_id or str(uuid.uuid4())
        self.vps_siphon_percentage = 0.0  # 0-2%
        self.egging_power_multiplier = 1.0

        # Bandwidth tracking
        self.bandwidth_stats = {
            'upload_rate': 0.0,
            'download_rate': 0.0,
            'total_uploaded': 0.0,
            'total_downloaded': 0.0,
            'session_start': time.time(),
            'last_update': time.time()
        }

        # Token earnings tracking
        self.token_earnings = {
            'dino_earned': 0.0,
            'croc_earned': 0.0,
            'gat_earned': 0.0,
            'last_earnings_update': time.time()
        }

        # Egg discovery system integration
        self.egg_discovery_system = None
        # R2: bounded SPSC queue of discoveries awaiting the heartbeat.
        # on_egg_discovered() (any thread) produces; the heartbeat thread
        # drains one batch per cycle. A full queue refuses and counts.
        self._discovery_queue = BoundedQueue(1024, "vps_discoveries")
        self.last_egg_stats = {
            'total_eggs_found': 0,
            'total_gat_earned': 0.0,
            'current_streak': 0
        }

        # GUI components
        self.gui_window = None
        # R6: bounded queue of GUI updates. Background threads (bandwidth
        # monitor, heartbeat) enqueue; the Tk thread drains it via after().
        # Tk widgets are never touched from a background thread.
        self._gui_queue = BoundedQueue(1024, "vps_gui_updates")
        self.is_running = False
        # D1(b): no VPS server is started with the app, so the :8080
        # heartbeat would fail forever. One log line at startup, then
        # silence — never an error every 30 s. The flag also rate-limits
        # the per-attempt failure log if a server dies mid-run.
        self._heartbeat_unreachable_logged = False

        # Background threads
        self.stats_thread = None
        self.heartbeat_thread = None

        logger.info(f"VPS Client Integration initialized (ID: {self.client_id[:8]}...)")

    def connect_egg_discovery_system(self, egg_discovery_system):
        """Connect to the egg discovery system for real-time discovery tracking"""
        self.egg_discovery_system = egg_discovery_system

        # Add callback to track new discoveries
        if hasattr(egg_discovery_system, 'add_discovery_callback'):
            egg_discovery_system.add_discovery_callback(self.on_egg_discovered)

        logger.info("Egg discovery system connected to VPS integration")

    def connect_siphon_manager(self, siphon_manager):
        """Connect to the siphon manager for token earnings tracking"""
        self.siphon_manager = siphon_manager
        logger.info("Siphon manager connected to VPS integration")

    def on_egg_discovered(self, discovery_data: dict):
        """Callback for when eggs are discovered - queue for VPS transmission"""
        try:
            # Format discovery data for VPS transmission
            vps_discovery = {
                'rarity': discovery_data.get('rarity', 'common'),
                'gat_reward': discovery_data.get('gat_reward', 0.0),
                'title': discovery_data.get('title', 'Egg Discovery'),
                'source': discovery_data.get('source', 'Unknown'),
                'timestamp': time.time(),
                'discovery_number': discovery_data.get('discovery_number', 0)
            }

            # Add to pending discoveries for next heartbeat (R2 queue)
            if not self._discovery_queue.put_nowait(vps_discovery):
                logger.warning("VPS discovery queue full; discovery refused "
                               f"(refused_total={self._discovery_queue.stats()['refused_total']})")

            logger.info(f"🥚 Egg discovery queued for VPS: {vps_discovery['rarity']} (+{vps_discovery['gat_reward']:.4f} GAT)")

        except Exception as e:
            logger.error(f"Failed to process egg discovery for VPS: {e}")

    def _drain_discoveries(self) -> list:
        """Drain all queued discoveries (R2; heartbeat thread only)."""
        discoveries = []
        while True:
            try:
                discoveries.append(self._discovery_queue.get_nowait())
            except queue.Empty:
                break
        return discoveries

    def get_egg_discovery_data(self) -> Optional[Dict]:
        """Get egg discovery data to send to VPS"""
        try:
            if not self.egg_discovery_system:
                return None

            # Get current stats from egg discovery system
            current_stats = {
                'total_eggs_found': getattr(self.egg_discovery_system, 'total_eggs_found', 0),
                'total_gat_earned': getattr(self.egg_discovery_system, 'total_gat_earned', 0.0),
                'current_streak': getattr(self.egg_discovery_system, 'current_streak', 0)
            }

            # Prepare data to send
            egg_data = {
                'total_eggs_found': current_stats['total_eggs_found'],
                'total_gat_earned': current_stats['total_gat_earned'],
                'current_streak': current_stats['current_streak'],
                # R2: drain the discovery queue (single consumer: heartbeat).
                'new_discoveries': self._drain_discoveries()
            }

            # Only send if there's meaningful data
            if (egg_data['new_discoveries'] or
                current_stats['total_eggs_found'] != self.last_egg_stats['total_eggs_found'] or
                current_stats['total_gat_earned'] != self.last_egg_stats['total_gat_earned'] or
                current_stats['current_streak'] != self.last_egg_stats['current_streak']):

                # Update last known stats
                self.last_egg_stats = current_stats.copy()
                return egg_data

            return None

        except Exception as e:
            logger.error(f"Failed to get egg discovery data: {e}")
            return None

    def get_token_earnings_data(self) -> Optional[Dict]:
        """Get token earnings data from siphon manager to send to VPS"""
        try:
            if not hasattr(self, 'siphon_manager') or not self.siphon_manager:
                return None

            # Get current DINO earnings from siphon manager
            current_dino = getattr(self.siphon_manager, 'total_dino_earned', 0.0)
            last_dino = self.token_earnings.get('dino_earned', 0.0)

            # Only send if there are new earnings
            if current_dino != last_dino:
                token_data = {
                    'total_dino_earned': current_dino,
                    'session_dino_earned': current_dino - self.token_earnings.get('session_dino_start', 0.0),
                    'new_dino_earned': current_dino - last_dino,
                    'earning_source': 'seeding_siphon',
                    'timestamp': time.time()
                }

                # Update tracked earnings
                self.token_earnings['dino_earned'] = current_dino
                self.token_earnings['last_earnings_update'] = time.time()

                if 'session_dino_start' not in self.token_earnings:
                    self.token_earnings['session_dino_start'] = 0.0

                return token_data

            return None

        except Exception as e:
            logger.error(f"Failed to get token earnings data: {e}")
            return None

    def start(self):
        """Start VPS integration (alias for start_integration; Main.py calls start())."""
        self.start_integration()

    def _probe_vps_server(self) -> bool:
        """One-shot reachability probe (D1b). Returns True if anything is
        listening on the VPS port — any HTTP response counts, even a 404,
        since only the client's own endpoints are known. Connection-refused
        / DNS errors mean no server is present."""
        try:
            requests.get(f"http://{self.vps_host}:{self.vps_port}/api/stats",
                         timeout=3)
            return True
        except requests.exceptions.ConnectionError:
            return False
        except requests.exceptions.Timeout:
            return True  # something is listening, just slow
        except Exception:
            return True  # ambiguous: do not silence on an unknown error

    def start_integration(self):
        """Start VPS integration with background monitoring"""
        if self.is_running:
            return  # already running; starting twice would spawn duplicate threads
        self.is_running = True

        # Start background threads
        self.stats_thread = threading.Thread(target=self._bandwidth_monitoring_loop, daemon=True)
        self.stats_thread.start()

        # D1(b): silence the heartbeat when no server is present — one log
        # line at startup, no heartbeat thread, no error every 30 s.
        if not self._probe_vps_server():
            logger.info(
                f"No VPS server at {self.vps_host}:{self.vps_port} — heartbeat "
                "silenced (no server present; D1b). Restart the app to retry.")
            self._heartbeat_unreachable_logged = True
        else:
            self.heartbeat_thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
            self.heartbeat_thread.start()

        logger.info("VPS integration started")

    def stop_integration(self):
        """Stop VPS integration"""
        self.is_running = False

        # Wait for threads to finish
        if self.stats_thread and self.stats_thread.is_alive():
            self.stats_thread.join(timeout=5)

        if self.heartbeat_thread and self.heartbeat_thread.is_alive():
            self.heartbeat_thread.join(timeout=5)

        logger.info("VPS integration stopped")

    def set_vps_siphon(self, percentage: float):
        """Set VPS bandwidth siphon percentage (0-2% max per server validation)"""
        # Clamp to valid range - server validates max 2% per client
        self.vps_siphon_percentage = max(0.0, min(percentage, 2.0))

        # Calculate egging power multiplier (linear from 1x to 3x)
        # This ensures single client validation on server side
        self.egging_power_multiplier = 1.0 + (2.0 * (self.vps_siphon_percentage / 2.0))

        logger.info(f"VPS siphon set to {self.vps_siphon_percentage:.2f}% (multiplier: {self.egging_power_multiplier:.2f}x)")
        logger.info(f"VPS client validation: 1 client @ {self.vps_siphon_percentage:.2f}% (server limit enforced)")

    def get_bandwidth_usage(self) -> Dict:
        """Get current bandwidth usage.

        Returns rates in **Mbps** (bytes/sec * 8 / 1,000,000, via the
        canonical speed_ring conversion) -- the old code returned MB/s
        while the "5 Mbps absolute cap" comment claimed Mbps, so the cap
        was really 5 MB/s = 40 Mbps, 8x more generous than labelled.
        ``vps_siphon_rate`` is now truly capped at 5 Mbps.
        """
        try:
            # Get network I/O statistics
            net_io = psutil.net_io_counters()
            current_time = time.time()

            if hasattr(self, '_last_net_io'):
                # Calculate rates based on difference
                time_delta = current_time - self.bandwidth_stats['last_update']
                if time_delta > 0:
                    bytes_sent_diff = net_io.bytes_sent - self._last_net_io.bytes_sent
                    bytes_recv_diff = net_io.bytes_recv - self._last_net_io.bytes_recv

                    # Convert bytes/sec to Mbps (canonical: * 8 / 1e6).
                    upload_rate = bytes_per_sec_to_mbps(bytes_sent_diff / time_delta)
                    download_rate = bytes_per_sec_to_mbps(bytes_recv_diff / time_delta)

                    self.bandwidth_stats['upload_rate'] = upload_rate
                    self.bandwidth_stats['download_rate'] = download_rate

            self._last_net_io = net_io
            self.bandwidth_stats['last_update'] = current_time

            # Calculate VPS siphon rate (Mbps in, 5 Mbps absolute cap out)
            total_bandwidth = self.bandwidth_stats['upload_rate'] + self.bandwidth_stats['download_rate']
            vps_siphon_rate = min(
                total_bandwidth * (self.vps_siphon_percentage / 100.0),
                5.0  # 5 Mbps absolute cap
            )

            return {
                'upload_rate': self.bandwidth_stats['upload_rate'],
                'download_rate': self.bandwidth_stats['download_rate'],
                'vps_siphon_rate': vps_siphon_rate,
                'egging_multiplier': self.egging_power_multiplier,
                'session_duration': current_time - self.bandwidth_stats['session_start']
            }

        except Exception as e:
            logger.error(f"Failed to get bandwidth usage: {e}")
            return {
                'upload_rate': 0.0,
                'download_rate': 0.0,
                'vps_siphon_rate': 0.0,
                'egging_multiplier': 1.0,
                'session_duration': 0.0
            }

    def send_heartbeat_to_vps(self) -> Dict:
        """Send heartbeat with bandwidth stats to VPS"""
        try:
            stats = self.get_bandwidth_usage()

            payload = {
                'client_id': self.client_id,
                'upload_rate': stats['upload_rate'],
                'download_rate': stats['download_rate'],
                'vps_siphon_rate': stats['vps_siphon_rate'],
                'egging_multiplier': stats['egging_multiplier'],
                'timestamp': time.time()
            }

            # Add egg discovery data if available
            egg_data = self.get_egg_discovery_data()
            if egg_data:
                payload['egg_discovery'] = egg_data

            # Add token earnings data from siphon manager
            token_data = self.get_token_earnings_data()
            if token_data:
                payload['token_earnings'] = token_data

            response = requests.post(
                f'http://{self.vps_host}:{self.vps_port}/api/client/heartbeat',
                json=payload,
                timeout=10
            )

            if response.status_code == 200:
                result = response.json()
                if self._heartbeat_unreachable_logged:
                    logger.info("VPS heartbeat recovered — server is reachable again")
                    self._heartbeat_unreachable_logged = False
                logger.debug(f"Heartbeat sent successfully: {stats}")
                return result
            else:
                if not self._heartbeat_unreachable_logged:
                    logger.warning(f"Heartbeat failed with status {response.status_code} (further failures will be silent)")
                    self._heartbeat_unreachable_logged = True
                return {'error': f'HTTP {response.status_code}'}

        except Exception as e:
            # D1(b): log the first failure once, then stay silent.
            if not self._heartbeat_unreachable_logged:
                logger.warning(f"Failed to send heartbeat: {e} (further failures will be silent)")
                self._heartbeat_unreachable_logged = True
            return {'error': str(e)}

    def get_server_stats(self) -> Optional[Dict]:
        """Get server-wide statistics from VPS"""
        try:
            response = requests.get(
                f'http://{self.vps_host}:{self.vps_port}/api/stats',
                timeout=10
            )

            if response.status_code == 200:
                return response.json()
            else:
                logger.warning(f"Failed to get server stats: HTTP {response.status_code}")
                return None

        except Exception as e:
            logger.error(f"Failed to get server stats: {e}")
            return None

    def _bandwidth_monitoring_loop(self):
        """Background loop for bandwidth monitoring"""
        while self.is_running:
            try:
                stats = self.get_bandwidth_usage()

                # Update GUI if available
                if self.gui_window:
                    self._update_gui_stats(stats)

                time.sleep(1)  # Update every second

            except Exception as e:
                logger.error(f"Bandwidth monitoring error: {e}")
                time.sleep(5)

    def _heartbeat_loop(self):
        """Background loop for VPS heartbeat"""
        while self.is_running:
            try:
                result = self.send_heartbeat_to_vps()

                # Update GUI with server response
                if self.gui_window and 'server_stats' in result:
                    self._update_gui_server_stats(result['server_stats'])

                time.sleep(30)  # Heartbeat every 30 seconds

            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
                time.sleep(60)  # Wait longer on error

    def create_gui(self):
        """Create GUI for VPS client integration"""
        self.gui_window = tk.Tk()
        self.gui_window.title("🐊 GAT VPS Client Integration")
        self.gui_window.geometry("600x500")
        self.gui_window.configure(bg='#1a1a1a')

        # Configure styles
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TLabel', background='#1a1a1a', foreground='#e0e0e0')
        style.configure('TFrame', background='#1a1a1a')
        style.configure('Title.TLabel', font=('Arial', 14, 'bold'), foreground='#f39c12')
        style.configure('Stat.TLabel', font=('Arial', 10), foreground='#3498db')

        # Main frame
        main_frame = ttk.Frame(self.gui_window, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Title
        title_label = ttk.Label(main_frame, text="🐊 GAT VPS Integration", style='Title.TLabel')
        title_label.pack(pady=(0, 20))

        # Client info
        info_frame = ttk.LabelFrame(main_frame, text="Client Information", padding="10")
        info_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(info_frame, text=f"Client ID: {self.client_id}").pack(anchor=tk.W)
        ttk.Label(info_frame, text=f"VPS Server: {self.vps_host}:{self.vps_port}").pack(anchor=tk.W)

        # VPS Siphon Control
        siphon_frame = ttk.LabelFrame(main_frame, text="VPS Bandwidth Siphon", padding="10")
        siphon_frame.pack(fill=tk.X, pady=(0, 10))

        siphon_info_label = ttk.Label(siphon_frame, text="Dedicate bandwidth for egging power boost (max 2% or 5 Mbps)")
        siphon_info_label.pack(anchor=tk.W)

        siphon_control_frame = ttk.Frame(siphon_frame)
        siphon_control_frame.pack(fill=tk.X, pady=5)

        self.siphon_var = tk.DoubleVar(value=0.0)
        self.siphon_scale = ttk.Scale(
            siphon_control_frame,
            from_=0.0,
            to=2.0,
            variable=self.siphon_var,
            command=self._on_siphon_changed
        )
        self.siphon_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.siphon_label = ttk.Label(siphon_control_frame, text="0.0%")
        self.siphon_label.pack(side=tk.RIGHT, padx=(10, 0))

        self.multiplier_label = ttk.Label(siphon_frame, text="Egging Power: 1.00x", style='Stat.TLabel')
        self.multiplier_label.pack(anchor=tk.W)

        # Client Stats
        client_stats_frame = ttk.LabelFrame(main_frame, text="Client Statistics", padding="10")
        client_stats_frame.pack(fill=tk.X, pady=(0, 10))

        stats_grid = ttk.Frame(client_stats_frame)
        stats_grid.pack(fill=tk.X)

        # Row 1
        ttk.Label(stats_grid, text="Upload Rate:").grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        self.upload_stat = ttk.Label(stats_grid, text="0.0 MB/s", style='Stat.TLabel')
        self.upload_stat.grid(row=0, column=1, sticky=tk.W)

        ttk.Label(stats_grid, text="Download Rate:").grid(row=0, column=2, sticky=tk.W, padx=(20, 10))
        self.download_stat = ttk.Label(stats_grid, text="0.0 MB/s", style='Stat.TLabel')
        self.download_stat.grid(row=0, column=3, sticky=tk.W)

        # Row 2
        ttk.Label(stats_grid, text="VPS Siphon:").grid(row=1, column=0, sticky=tk.W, padx=(0, 10))
        self.siphon_stat = ttk.Label(stats_grid, text="0.0 Mbps", style='Stat.TLabel')
        self.siphon_stat.grid(row=1, column=1, sticky=tk.W)

        ttk.Label(stats_grid, text="Session Time:").grid(row=1, column=2, sticky=tk.W, padx=(20, 10))
        self.session_stat = ttk.Label(stats_grid, text="0s", style='Stat.TLabel')
        self.session_stat.grid(row=1, column=3, sticky=tk.W)

        # Server Stats
        server_stats_frame = ttk.LabelFrame(main_frame, text="Server-Wide Statistics", padding="10")
        server_stats_frame.pack(fill=tk.X, pady=(0, 10))

        server_grid = ttk.Frame(server_stats_frame)
        server_grid.pack(fill=tk.X)

        # Row 1
        ttk.Label(server_grid, text="Total Upload:").grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        self.server_upload_stat = ttk.Label(server_grid, text="0.0 MB/s", style='Stat.TLabel')
        self.server_upload_stat.grid(row=0, column=1, sticky=tk.W)

        ttk.Label(server_grid, text="Total Download:").grid(row=0, column=2, sticky=tk.W, padx=(20, 10))
        self.server_download_stat = ttk.Label(server_grid, text="0.0 MB/s", style='Stat.TLabel')
        self.server_download_stat.grid(row=0, column=3, sticky=tk.W)

        # Row 2
        ttk.Label(server_grid, text="Active Clients:").grid(row=1, column=0, sticky=tk.W, padx=(0, 10))
        self.server_clients_stat = ttk.Label(server_grid, text="0", style='Stat.TLabel')
        self.server_clients_stat.grid(row=1, column=1, sticky=tk.W)

        ttk.Label(server_grid, text="Network Siphon:").grid(row=1, column=2, sticky=tk.W, padx=(20, 10))
        self.server_siphon_stat = ttk.Label(server_grid, text="0.0 Mbps", style='Stat.TLabel')
        self.server_siphon_stat.grid(row=1, column=3, sticky=tk.W)

        # Control buttons
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=(10, 0))

        self.status_label = ttk.Label(control_frame, text="● Connected", foreground='#27ae60')
        self.status_label.pack(side=tk.LEFT)

        refresh_btn = ttk.Button(control_frame, text="🔄 Refresh Stats", command=self._manual_refresh)
        refresh_btn.pack(side=tk.RIGHT, padx=(10, 0))

        website_btn = ttk.Button(control_frame, text="🌐 Open Website", command=self._open_website)
        website_btn.pack(side=tk.RIGHT)

        logger.info("GUI created successfully")

        # R6: start the Tk-thread drain of the GUI update queue.
        self.gui_window.after(250, self._drain_gui_queue)

    def _drain_gui_queue(self):
        """Drain queued GUI updates on the Tk thread (R6, via after())."""
        if not self.gui_window:
            return
        while True:
            try:
                kind, payload = self._gui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                if kind == "stats":
                    self._apply_gui_stats(payload)
                elif kind == "server_stats":
                    self._apply_gui_server_stats(payload)
            except Exception as e:
                logger.error(f"GUI update drain error: {e}")
        # Re-schedule while the window lives.
        if self.gui_window:
            try:
                self.gui_window.after(250, self._drain_gui_queue)
            except Exception:
                pass

    def _on_siphon_changed(self, value):
        """Handle siphon slider change"""
        percentage = float(value)
        self.set_vps_siphon(percentage)

        self.siphon_label.config(text=f"{percentage:.1f}%")
        self.multiplier_label.config(text=f"Egging Power: {self.egging_power_multiplier:.2f}x")

    def _update_gui_stats(self, stats: Dict):
        """Queue a client-stats GUI update (R6; callable from any thread)."""
        if not self.gui_window:
            return
        if not self._gui_queue.put_nowait(("stats", stats)):
            logger.warning("VPS GUI update queue full; update refused "
                           f"(refused_total={self._gui_queue.stats()['refused_total']})")

    def _apply_gui_stats(self, stats: Dict):
        """Apply a client-stats update to Tk widgets (Tk thread only)."""
        try:
            self.upload_stat.config(text=f"{stats['upload_rate']:.1f} Mbps")
            self.download_stat.config(text=f"{stats['download_rate']:.1f} Mbps")
            self.siphon_stat.config(text=f"{stats['vps_siphon_rate']:.1f} Mbps")

            # Format session time
            duration = int(stats['session_duration'])
            hours = duration // 3600
            minutes = (duration % 3600) // 60
            seconds = duration % 60

            if hours > 0:
                time_str = f"{hours}h {minutes}m {seconds}s"
            elif minutes > 0:
                time_str = f"{minutes}m {seconds}s"
            else:
                time_str = f"{seconds}s"

            self.session_stat.config(text=time_str)

        except Exception as e:
            logger.error(f"GUI stats update error: {e}")

    def _update_gui_server_stats(self, server_stats: Dict):
        """Queue a server-stats GUI update (R6; callable from any thread)."""
        if not self.gui_window:
            return
        if not self._gui_queue.put_nowait(("server_stats", server_stats)):
            logger.warning("VPS GUI update queue full; update refused "
                           f"(refused_total={self._gui_queue.stats()['refused_total']})")

    def _apply_gui_server_stats(self, server_stats: Dict):
        """Apply a server-stats update to Tk widgets (Tk thread only)."""
        try:
            self.server_upload_stat.config(text=f"{server_stats['total_upload']:.1f} MB/s")
            self.server_download_stat.config(text=f"{server_stats['total_download']:.1f} MB/s")
            self.server_clients_stat.config(text=str(server_stats['active_clients']))
            self.server_siphon_stat.config(text=f"{server_stats['vps_siphon_rate']:.1f} Mbps")

            # Update connection status
            self.status_label.config(text="● Connected", foreground='#27ae60')

        except Exception as e:
            logger.error(f"GUI server stats update error: {e}")
            self.status_label.config(text="● Connection Error", foreground='#e74c3c')

    def _manual_refresh(self):
        """Manually refresh stats"""
        try:
            result = self.send_heartbeat_to_vps()
            if 'error' not in result:
                messagebox.showinfo("Refresh", "Stats refreshed successfully!")
            else:
                messagebox.showerror("Refresh Error", f"Failed to refresh: {result['error']}")
        except Exception as e:
            messagebox.showerror("Refresh Error", f"Failed to refresh: {e}")

    def _open_website(self):
        """Open VPS website in browser"""
        import webbrowser
        webbrowser.open(f"http://{self.vps_host}:{self.vps_port}")

    def run_gui(self):
        """Run the GUI main loop"""
        if not self.gui_window:
            self.create_gui()

        # Start integration
        self.start_integration()

        try:
            self.gui_window.protocol("WM_DELETE_WINDOW", self._on_closing)
            self.gui_window.mainloop()
        except KeyboardInterrupt:
            pass
        finally:
            self.stop_integration()

    def _on_closing(self):
        """Handle window closing"""
        self.stop_integration()
        self.gui_window.destroy()


class CommandLineInterface:
    """Command line interface for VPS client integration"""

    def __init__(self, integration: VPSClientIntegration):
        self.integration = integration

    def run(self):
        """Run command line interface"""
        print("🐊 GAT VPS Client Integration")
        print("=" * 40)

        self.integration.start_integration()

        try:
            while True:
                print(f"\nCommands: [s]tats, [c]onfigure siphon, [r]efresh, [q]uit")
                choice = input("> ").strip().lower()

                if choice in ['q', 'quit', 'exit']:
                    break
                elif choice in ['s', 'stats']:
                    self.show_stats()
                elif choice in ['c', 'configure', 'siphon']:
                    self.configure_siphon()
                elif choice in ['r', 'refresh']:
                    self.refresh_stats()
                else:
                    print("Invalid command")

        except KeyboardInterrupt:
            print("\nShutting down...")

        finally:
            self.integration.stop_integration()

    def show_stats(self):
        """Show current stats"""
        client_stats = self.integration.get_bandwidth_usage()
        server_stats = self.integration.get_server_stats()

        print("\n📊 Client Statistics:")
        print(f"  Upload Rate: {client_stats['upload_rate']:.1f} Mbps")
        print(f"  Download Rate: {client_stats['download_rate']:.1f} Mbps")
        print(f"  VPS Siphon: {client_stats['vps_siphon_rate']:.1f} Mbps ({self.integration.vps_siphon_percentage:.1f}%)")
        print(f"  Egging Power: {client_stats['egging_multiplier']:.2f}x")

        if server_stats:
            print(f"\n🌐 Server Statistics:")
            server_wide = server_stats['server_wide']
            print(f"  Total Upload: {server_wide['total_upload']:.1f} MB/s")
            print(f"  Total Download: {server_wide['total_download']:.1f} MB/s")
            print(f"  Active Clients: {server_wide['active_clients']}")
            print(f"  Network Siphon: {server_wide['vps_siphon_rate']:.1f} Mbps")
        else:
            print("\n⚠️  Failed to get server statistics")

    def configure_siphon(self):
        """Configure VPS siphon percentage"""
        try:
            current = self.integration.vps_siphon_percentage
            print(f"\nCurrent VPS siphon: {current:.1f}%")
            print("Enter new percentage (0-2%, max 5 Mbps absolute):")

            new_percentage = float(input("> "))
            self.integration.set_vps_siphon(new_percentage)

            print(f"✅ VPS siphon set to {self.integration.vps_siphon_percentage:.2f}%")
            print(f"✅ Egging power multiplier: {self.integration.egging_power_multiplier:.2f}x")

        except ValueError:
            print("❌ Invalid percentage")
        except Exception as e:
            print(f"❌ Error: {e}")

    def refresh_stats(self):
        """Refresh stats from server"""
        print("🔄 Refreshing stats...")
        result = self.integration.send_heartbeat_to_vps()

        if 'error' not in result:
            print("✅ Stats refreshed successfully")
            self.show_stats()
        else:
            print(f"❌ Refresh failed: {result['error']}")


def main():
    """Main function"""
    import argparse

    parser = argparse.ArgumentParser(description="GAT VPS Client Integration")
    parser.add_argument("--host", default="localhost", help="VPS server host")
    parser.add_argument("--port", type=int, default=8080, help="VPS server port")
    parser.add_argument("--gui", action="store_true", help="Run with GUI")
    parser.add_argument("--cli", action="store_true", help="Run with CLI")

    args = parser.parse_args()

    # Create integration
    integration = VPSClientIntegration(args.host, args.port)

    if args.gui or (not args.cli):
        # Default to GUI if neither specified
        integration.run_gui()
    else:
        # Run CLI
        cli = CommandLineInterface(integration)
        cli.run()


if __name__ == "__main__":
    main()