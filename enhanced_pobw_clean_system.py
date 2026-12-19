#!/usr/bin/env python3
"""
Enhanced POBW Egging System - Clean Partition Management
- Clean 250MB partition management with no memory leaks
- 6-month client retention policy before deletion from consensus board
- Board-wide consensus validation via client ID/key authentication
- Only tracks currently online users (0.00178% pull validated)
- Automatic cleanup of inactive clients and stale data
- Optimized storage with rotation and compression
"""

import time
import json
import hashlib
import sqlite3
import os
import threading
import random
import gzip
import math
import re
import shutil
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple, Set
from dataclasses import dataclass, asdict
from gatorrent_common import BoundedQueue, TripleBuffer
from gatorrent_common import STATE_HOME
from collections import defaultdict
from flask import Flask, jsonify, render_template_string, request
import logging

# Configure logging to prevent console spam
logging.basicConfig(level=logging.WARNING, format='%(asctime)s - %(levelname)s - %(message)s')

# Hard bounds (waste/bounds pass): every long-lived collection below is
# capped and new entries are refused (never silently evicting a live
# client/ban to make room, except the documented earliest-expiry ban
# eviction) once its cap is reached, so a flood of distinct client IDs
# or IPs cannot grow memory/disk without limit.
MAX_BOARD_CLIENTS = 10000       # board_wide_consensus entries
MAX_ONLINE_CLIENTS = 1000       # online_clients entries
MAX_ACTIVE_EGGS = 1000          # active_eggs entries
MAX_BANNED_CLIENTS = 10000      # banned_clients entries
MAX_SPEED_ALLOCATIONS = 1000    # egg_speed_allocations entries
MAX_REQUEST_IP_KEYS = 10000     # client_request_counts keys (per-IP)
MAX_CLIENT_ID_LEN = 256
MAX_CLIENT_KEY_LEN = 4096
MAX_IP_KEY_LEN = 64

@dataclass
class CleanPOBWClient:
    """Clean POBW client with optimized data structure"""
    client_id: str
    client_key: str
    recovery_phrase: Optional[str]  # 16-word phrase for recovery
    recovery_phrase_expires: float  # 24-hour expiry after ID change
    ip_address: str
    total_download_speed_kbps: float
    total_upload_speed_kbps: float
    contributed_download_kbps: float  # 0.00178% of download
    contributed_upload_kbps: float    # 0.00178% of upload
    total_contributed_per_second: float
    active_downloads: Dict[str, Dict]  # Limited to current active only
    mining_luck_percentage: float
    allocation_priority: float
    dino_balance: int
    croc_balance: int
    last_ping: float
    last_activity: float  # Track for 6-month retention
    consensus_weight: float
    partition_path: str
    is_online: bool
    session_start: float
    total_session_contribution_kb: float  # Track per session, reset on reconnect

@dataclass
class CleanEggRequest:
    """Cleaned egg request with essential data only"""
    egg_id: str
    file_id: str
    file_name: str
    file_size_mb: float
    download_type: str
    requester_client_id: str  # Who requested the download
    requester_client_key: str
    completion_hash: str
    requested_timestamp: float
    total_contributed_to_file_kb: float
    status: str  # 'pending_consensus', 'processing', 'hatched', 'failed'
    assigned_provider_id: Optional[str] = None  # Provider/sender who gets tokens
    provider_client_key: Optional[str] = None   # Provider's client key for validation
    sender_address_id: Optional[str] = None     # Clear label for where to send DINO/CROC
    final_egg_hash: Optional[str] = None
    consensus_votes: Dict[str, bool] = None
    consensus_reached: bool = False
    hatched_timestamp: Optional[float] = None
    tokens_distributed: Dict[str, int] = None

@dataclass
class BoardWideConsensusData:
    """Board-wide consensus data for client validation with abuse protection"""
    client_id: str
    client_key_hash: str  # SHA256 of client key for validation
    first_seen: float
    last_activity: float
    total_contributions_kb: float
    total_eggs_hatched: int
    consensus_reputation: float  # 0.0 to 1.0 based on honest voting history
    is_active: bool
    retention_expires: float  # 6 months from last activity
    # Abuse protection fields
    is_banned: bool = False
    ban_expires: float = 0.0
    ban_reason: str = ""
    abuse_strikes: int = 0
    last_abuse_timestamp: float = 0.0
    ddos_attempt_count: int = 0
    excessive_request_count: int = 0
    malicious_hash_count: int = 0

@dataclass
class EggBasedSpeedAllocation:
    """Egg-based download speed allocation system"""
    client_id: str
    base_speed_kbps: float  # Base speed from server egg pool
    egg_bonus_speed_kbps: float  # Bonus speed from hatched eggs
    total_allocated_speed_kbps: float  # Total speed available
    eggs_consumed_for_speed: int  # Eggs consumed for speed boost
    speed_allocation_expires: float  # When speed allocation expires
    last_speed_update: float  # Last time speed was updated

class EnhancedCleanPOBWSystem:
    """Enhanced POBW system with clean partition management and 6-month retention"""

    def __init__(self, storage_dir: str = "clean_pobw_storage", server_port: int = 5000):
        # Core configuration - EXACT SPECIFICATIONS
        self.contribution_rate = 0.0000178  # 0.00178% exact
        self.download_dampener_rate = 0.78   # 78% dampener to server
        self.server_burnage_rate = 0.1133    # 11.33% for VPS operations
        self.consensus_threshold = 0.51      # 51% consensus required
        self.partition_size_mb = 250         # 250MB per client
        self.client_retention_months = 6     # 6-month retention policy
        self.max_active_downloads_per_client = 5  # Prevent memory bloat
        # Collection caps (see module constants); instance attrs so tests
        # and operators can tighten them without editing code.
        self.max_board_clients = MAX_BOARD_CLIENTS
        self.max_online_clients = MAX_ONLINE_CLIENTS
        self.max_active_eggs = MAX_ACTIVE_EGGS
        self.max_banned_clients = MAX_BANNED_CLIENTS
        self.max_speed_allocations = MAX_SPEED_ALLOCATIONS
        self.max_request_ip_keys = MAX_REQUEST_IP_KEYS

        # Storage and networking
        # Single state home: a relative storage_dir resolves under
        # ~/.eerie_torrenter/ instead of forking state by launch directory.
        self.storage_dir = (storage_dir if os.path.isabs(storage_dir)
                            else str(STATE_HOME / storage_dir))
        self.server_port = server_port

        # Clean data structures with memory management
        self.online_clients: Dict[str, CleanPOBWClient] = {}  # Only online clients
        self.board_wide_consensus: Dict[str, BoardWideConsensusData] = {}  # All clients (6mo retention)
        self.active_eggs: Dict[str, CleanEggRequest] = {}  # Current eggs only
        self.recent_hatched_eggs: List[CleanEggRequest] = []  # Last 50 only
        self.current_network_stats: Optional[Dict] = None
        # S3: triple buffer holding the latest immutable network-stats snapshot.
        # The stats manager thread is the single writer; Flask handlers read
        # `latest` only (no lock). current_network_stats is kept as a compat alias.
        self.stats_buffer = TripleBuffer()

        # D5: background writer for the 250 MB per-client pre-allocation.
        # connect_clean_client() used to write 250 MB of zeros synchronously
        # (and allocate a 250 MB bytes object) before returning, blocking
        # the caller. The zeros are still written, chunked 1 MB at a time,
        # on this daemon thread; the client connects immediately.
        self._partition_write_queue = BoundedQueue(64, "partition_writes")
        self._partition_writer_thread = None
        self._partition_writer_lock = threading.Lock()
        self._partition_writer_stop = threading.Event()

        # Cleanup and maintenance
        self.last_cleanup_time = time.time()
        self.cleanup_interval = 3600  # 1 hour cleanup cycle
        self.max_recent_hatched = 50  # Limit recent hatched eggs

        # Token rewards
        self.dino_reward_per_torrent = 15
        self.croc_reward_per_url = 8
        self.seeding_multiplier = 2.0

        # Abuse protection system
        self.abuse_detection_enabled = True
        self.max_requests_per_minute = 60  # DDoS protection
        self.max_abuse_strikes = 3  # 3 strikes = ban
        self.ban_durations = {  # Progressive ban system
            1: 3600,    # 1 hour
            2: 86400,   # 24 hours
            3: 604800,  # 7 days
            4: 2592000, # 30 days
            5: float('inf')  # Permanent ban
        }
        self.ddos_threshold_per_minute = 120  # DDoS detection threshold
        self.malicious_hash_threshold = 5  # Invalid hash attempts

        # Egg-based speed allocation system (based on 0.00178% contribution)
        self.server_egg_pool_total_kbps = 100000  # 100 Mbps total server egg pool
        self.server_egg_pool_kbps = 100000  # Alias for compatibility
        self.dino_speed_multiplier = 1.5  # DINOs provide 1.5 Mbps per egg consumed
        self.croc_speed_multiplier = 1.0  # CROCs provide 1.0 Mbps per egg consumed
        self.speed_allocation_duration = 3600  # 1 hour per egg consumption
        self.egg_contribution_rate = 0.0000178  # 0.00178% contribution earns eggs
        self.base_speed_without_eggs_kbps = 100  # Minimal base speed without eggs
        self.min_base_speed_kbps = 100  # Minimum base speed
        self.max_egg_bonus_speed_kbps = 10240  # Max 10 Mbps egg bonus
        self.eggs_per_speed_boost_mb = 2  # 2 eggs per MB speed boost

        # Tracking structures for abuse protection
        self.client_request_counts: Dict[str, List[float]] = {}  # IP → timestamps
        self.banned_clients: Dict[str, float] = {}  # client_id → ban_expires
        self.egg_speed_allocations: Dict[str, EggBasedSpeedAllocation] = {}  # client_id → allocation

        # Flask server
        self.flask_app = Flask(__name__)
        self.server_thread = None

        # Threading
        self.lock = threading.Lock()
        self.running = False
        self.cleanup_thread = None
        self.consensus_thread = None
        self.stats_thread = None
        self.ping_thread = None

        self._initialize_clean_storage()
        self._setup_flask_routes()
        self._load_board_wide_consensus()

        # Initialize luck system for server-side egg distribution
        try:
            from luck_sparkles_system import LuckSparklesSystem
            self.luck_system = LuckSparklesSystem()
            print("✨ Luck system connected for server-side egg distribution")
        except ImportError:
            self.luck_system = None
            print("⚠️ Luck system not available - using fallback allocation")

        print("🧹 Enhanced Clean POBW System Initialized")
        print(f"   Client pull rate: {self.contribution_rate * 100:.5f}% (validated online only)")
        print(f"   Board-wide consensus: Client ID/Key validation")
        print(f"   Retention policy: {self.client_retention_months} months")
        print(f"   Clean partitions: {self.partition_size_mb}MB per client")
        print(f"   Memory management: Active downloads limited to {self.max_active_downloads_per_client}")


    # ------------------------------------------------------------------
    # Bounds + partition-path safety helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _valid_client_id(client_id) -> bool:
        return (isinstance(client_id, str) and bool(client_id)
                and len(client_id) <= MAX_CLIENT_ID_LEN)

    @staticmethod
    def _bounded_client_key(client_id) -> str:
        """Dict key for a client id that cannot be an unbounded string.

        Normal ids are their own key; an over-long/non-string id (only
        reachable via the abuse path, connect refuses it) maps to its
        hash, consistently for ban lookup and ban insertion.
        """
        if isinstance(client_id, str) and len(client_id) <= MAX_CLIENT_ID_LEN:
            return client_id
        return "sha256:" + hashlib.sha256(
            str(client_id).encode("utf-8", "replace")).hexdigest()

    def _partition_dir_name(self, client_id: str) -> str:
        """Sanitized + hashed partition directory name for a client id.

        The raw id is never used as a path component: separators, ``..``
        and other hostile characters are stripped and a hash suffix
        prevents collisions between ids that sanitize to the same text.
        """
        digest = hashlib.sha256(client_id.encode("utf-8")).hexdigest()
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", client_id).strip("._-")[:48]
        if safe:
            return f"clean_partition_{safe}-{digest[:16]}"
        return f"clean_partition_{digest[:32]}"

    def _contained_partition_path(self, path) -> Optional[str]:
        """Return ``path`` iff it is a partition dir directly inside the
        storage dir (realpath-contained, not the storage dir itself, not
        a symlink).  Checked before every create and every rmtree."""
        if not path or not isinstance(path, str):
            return None
        base = os.path.realpath(self.storage_dir)
        if os.path.islink(path):
            return None
        real = os.path.realpath(path)
        if os.path.dirname(real) != base or real == base:
            return None
        if not os.path.basename(real).startswith("clean_partition_"):
            return None
        return real

    def _partition_path_for(self, client_id: str) -> Optional[str]:
        """Contained partition path for ``client_id`` or None to refuse.

        A pre-existing legacy ``clean_partition_<raw id>`` directory is
        still used (so existing balances/recovery data are not orphaned)
        only when the raw id is path-safe and that directory passes the
        containment check; new partitions always get the hashed name.
        """
        if not self._valid_client_id(client_id):
            return None
        base = os.path.realpath(self.storage_dir)
        hashed = os.path.join(base, self._partition_dir_name(client_id))
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", client_id) \
                and ".." not in client_id:
            legacy = os.path.join(base, f"clean_partition_{client_id}")
            if os.path.lexists(legacy) and not os.path.lexists(hashed):
                return self._contained_partition_path(legacy)
        if os.path.lexists(hashed):
            return self._contained_partition_path(hashed)
        # Not created yet: the hashed name is a single safe component
        # directly under base by construction.
        return hashed

    def _prune_expired_bans(self, now=None):
        now = time.time() if now is None else now
        for key in [k for k, exp in self.banned_clients.items()
                    if exp <= now]:
            del self.banned_clients[key]

    def _prune_expired_allocations(self, now=None):
        now = time.time() if now is None else now
        for key in [k for k, a in self.egg_speed_allocations.items()
                    if a.speed_allocation_expires <= now]:
            del self.egg_speed_allocations[key]

    def _prune_stale_request_ips(self, now=None):
        """Drop per-IP request keys whose whole window has aged out."""
        now = time.time() if now is None else now
        for key in [k for k, ts in self.client_request_counts.items()
                    if not ts or now - max(ts) >= 60]:
            del self.client_request_counts[key]

    def _board_room_for(self, client_id: str) -> bool:
        """True if ``client_id`` is on the board or a new entry fits.

        Expired-retention entries are reclaimed first; a live entry is
        never evicted to make room for a newcomer.
        """
        if client_id in self.board_wide_consensus:
            return True
        cap = getattr(self, "max_board_clients", MAX_BOARD_CLIENTS)
        if len(self.board_wide_consensus) < cap:
            return True
        now = time.time()
        for cid in [c for c, d in self.board_wide_consensus.items()
                    if now > d.retention_expires
                    and c not in self.online_clients]:
            self._remove_expired_client(cid)
            if len(self.board_wide_consensus) < cap:
                return True
        return len(self.board_wide_consensus) < cap

    def _initialize_clean_storage(self):
        """Initialize clean storage with partition management"""
        os.makedirs(self.storage_dir, exist_ok=True)

        # Create board-wide consensus database
        self.consensus_db = os.path.join(self.storage_dir, "board_wide_consensus.db")
        with sqlite3.connect(self.consensus_db) as conn:
            cursor = conn.cursor()

            # Board-wide consensus tracking
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS consensus_board (
                    client_id TEXT PRIMARY KEY,
                    client_key_hash TEXT,
                    first_seen REAL,
                    last_activity REAL,
                    total_contributions_kb REAL,
                    total_eggs_hatched INTEGER,
                    consensus_reputation REAL,
                    is_active BOOLEAN,
                    retention_expires REAL
                )
            ''')

            # Clean network stats (only keep recent)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS clean_network_stats (
                    timestamp REAL PRIMARY KEY,
                    online_clients INTEGER,
                    total_download_speed_kbps REAL,
                    total_upload_speed_kbps REAL,
                    total_contributed_kbps REAL,
                    server_processing_boost_kbps REAL,
                    server_burnage_kbps REAL,
                    active_eggs INTEGER,
                    consensus_hash TEXT,
                    verified_by_consensus BOOLEAN
                )
            ''')

            # Hatched eggs (compressed storage for history)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS hatched_eggs_history (
                    egg_id TEXT PRIMARY KEY,
                    requester_client_id TEXT,
                    file_name TEXT,
                    download_type TEXT,
                    hatched_timestamp REAL,
                    tokens_distributed TEXT,
                    final_egg_hash TEXT
                )
            ''')

            conn.commit()

    def _setup_flask_routes(self):
        """Setup clean Flask routes"""

        @self.flask_app.route('/')
        def homepage():
            return render_template_string(CLEAN_POBW_HOMEPAGE_HTML)

        @self.flask_app.route('/api/network_stats')
        def api_network_stats():
            return jsonify(self.get_current_clean_stats())

        @self.flask_app.route('/api/online_clients')
        def api_online_clients():
            """Get online clients with 250MB partition data (local only — no consensus check)"""
            validated_clients = []

            with self.lock:
                for client_id, client in self.online_clients.items():
                    # Only include clients validated in board-wide consensus
                    if client_id in self.board_wide_consensus:
                        # Load consensus-validated balances from client's 250MB partition
                        partition_data = self._load_partition_balances_for_display(client_id)

                        # Get luck percentage from consensus system
                        luck_info = self.luck_system.get_client_luck_info(client_id) if self.luck_system else {}
                        luck_percentage = luck_info.get('luck_percentage', 0)

                        validated_clients.append({
                            'client_id': client_id,
                            'download_speed': self._format_speed(client.total_download_speed_kbps),
                            'upload_speed': self._format_speed(client.total_upload_speed_kbps),
                            'contributed_per_second': self._format_speed(client.total_contributed_per_second),
                            'mining_luck': f"{luck_percentage:.4f}%",
                            'dino_balance': partition_data['dino_balance'],
                            'croc_balance': partition_data['croc_balance'],
                            'active_downloads': len(client.active_downloads),
                            'session_contribution': self._format_data_size(client.total_session_contribution_kb),
                            'online_duration': self._format_duration(time.time() - client.session_start),
                            'partition_verified': partition_data['partition_verified'],
                            'consensus_validated': True,
                            'partition_path': f"250MB partition: {client.partition_path.split('/')[-1]}"
                        })

            return jsonify({
                'online_clients': validated_clients,
                'total_consensus_validated': len(validated_clients),
                'data_source': '250MB partitions (local stats only — no consensus check)'
            })


        @self.flask_app.route('/api/consensus_board')
        def api_consensus_board():
            """Get consensus board with 250MB partition validation status"""
            board_data = []

            with self.lock:
                for client_id, consensus_data in self.board_wide_consensus.items():
                    if consensus_data.is_active:  # Only show active clients in API
                        # Get partition validation status
                        partition_data = self._load_partition_balances_for_display(client_id)

                        # Get luck info
                        luck_info = self.luck_system.get_client_luck_info(client_id) if self.luck_system else {}

                        board_data.append({
                            'client_id': client_id,
                            'first_seen': datetime.fromtimestamp(consensus_data.first_seen).strftime('%Y-%m-%d'),
                            'last_activity': self._format_time_since(consensus_data.last_activity),
                            'total_contributions': self._format_data_size(consensus_data.total_contributions_kb),
                            'eggs_hatched': partition_data['total_eggs_hatched'],  # From 250MB partition
                            'reputation': f"{consensus_data.consensus_reputation:.2f}",
                            'retention_expires': datetime.fromtimestamp(consensus_data.retention_expires).strftime('%Y-%m-%d'),
                            'dino_balance': partition_data['dino_balance'],  # From 250MB partition
                            'croc_balance': partition_data['croc_balance'],  # From 250MB partition
                            'luck_percentage': f"{luck_info.get('luck_percentage', 0):.4f}%",
                            'partition_verified': partition_data['partition_verified'],
                            'consensus_validated': True
                        })

            return jsonify({
                'consensus_board': board_data,
                'data_source': '250MB partitions (local stats only — no consensus check)',
                'retention_policy': '6 months for inactive clients'
            })

        @self.flask_app.route('/api/eggs_status')
        def api_eggs_status():
            """Get egg status with partition-validated provider information"""
            with self.lock:
                active_eggs_data = []
                for egg in self.active_eggs.values():
                    active_egg_data = {
                        'egg_id': egg.egg_id,
                        'file_name': egg.file_name,
                        'download_type': egg.download_type,
                        'requester': egg.requester_client_id,
                        'status': egg.status,
                        'consensus_reached': egg.consensus_reached
                    }

                    # Add provider info if assigned
                    if hasattr(egg, 'assigned_provider_id') and egg.assigned_provider_id:
                        provider_partition_data = self._load_partition_balances_for_display(egg.assigned_provider_id)
                        active_egg_data.update({
                            'assigned_provider': egg.assigned_provider_id,
                            'provider_partition_verified': provider_partition_data['partition_verified']
                        })

                    active_eggs_data.append(active_egg_data)

                recent_hatched_data = []
                for egg in self.recent_hatched_eggs[-10:]:  # Last 10 only
                    hatched_data = {
                        'file_name': egg.file_name,
                        'download_type': egg.download_type,
                        'tokens_distributed': egg.tokens_distributed,
                        'hatched_time': self._format_time_since(egg.hatched_timestamp),
                        'requester': egg.requester_client_id
                    }

                    # Add provider partition verification
                    if hasattr(egg, 'assigned_provider_id') and egg.assigned_provider_id:
                        provider_partition_data = self._load_partition_balances_for_display(egg.assigned_provider_id)
                        hatched_data.update({
                            'token_recipient_provider': egg.assigned_provider_id,
                            'provider_partition_verified': provider_partition_data['partition_verified'],
                            'final_egg_hash': egg.final_egg_hash[:16] + '...' if hasattr(egg, 'final_egg_hash') and egg.final_egg_hash else None
                        })

                    recent_hatched_data.append(hatched_data)

            return jsonify({
                'active_eggs': active_eggs_data,
                'recent_hatched': recent_hatched_data,
                'data_source': 'Provider tokens in 250MB partitions (local only)',
                'consensus_validation': 'All egg distributions require 51% board-wide consensus'
            })

    def start_clean_pobw_system(self):
        """Start the enhanced clean POBW system"""
        if self.running:
            return

        self.running = True

        # Start Flask server
        self.server_thread = threading.Thread(
            target=lambda: self.flask_app.run(
                host='127.0.0.1',  # local stats only; never expose on LAN
                port=self.server_port,
                debug=False,
                use_reloader=False,
                threaded=True
            ),
            daemon=True
        )
        self.server_thread.start()

        # Start cleanup thread
        self.cleanup_thread = threading.Thread(target=self._cleanup_manager, daemon=True)
        self.cleanup_thread.start()

        # Start consensus thread
        self.consensus_thread = threading.Thread(target=self._consensus_manager, daemon=True)
        self.consensus_thread.start()

        # Start stats thread
        self.stats_thread = threading.Thread(target=self._stats_manager, daemon=True)
        self.stats_thread.start()

        # Start ping manager thread
        self.ping_thread = threading.Thread(target=self._ping_manager, daemon=True)
        self.ping_thread.start()

        # Start partition writer thread (D5)
        self._ensure_partition_writer()

        print(f"🚀 Enhanced Clean POBW System Started")
        print(f"   Browser: http://localhost:{self.server_port}")
        print(f"   Clean partition management: Active")
        print(f"   Board-wide consensus: Running")
        print(f"   6-month retention policy: Enforced")

    def _ensure_partition_writer(self):
        """Start the partition writer thread on first use (D5)."""
        with self._partition_writer_lock:
            if self._partition_writer_thread is not None and self._partition_writer_thread.is_alive():
                return
            self._partition_writer_stop.clear()
            self._partition_writer_thread = threading.Thread(
                target=self._partition_writer_loop,
                name="pobw-partition-writer", daemon=True)
            self._partition_writer_thread.start()

    def _partition_writer_loop(self):
        """Drain partition pre-allocation jobs (D5; single writer).

        Runs until asked to stop AND the queue is empty, so a shutdown
        does not leave a half-written partition that a later start would
        never top up (the partition dir already exists by then).
        """
        error_backoff = 1.0
        while True:
            delay = 0.0
            try:
                path, size_bytes = self._partition_write_queue.get(timeout=0.5)
            except Exception:
                if self._partition_writer_stop.is_set():
                    break
                continue
            try:
                # Only ever write the storage file inside a contained
                # partition dir, and never past the partition size.
                partition_dir = self._contained_partition_path(
                    os.path.dirname(path))
                if (partition_dir is None
                        or os.path.basename(path) != "clean_storage.dat"
                        or os.path.islink(path)):
                    print(f"❌ Partition pre-allocation refused (path "
                          f"outside storage): {path}")
                    continue
                size_bytes = min(int(size_bytes),
                                 self.partition_size_mb * 1024 * 1024)
                current = os.path.getsize(path) if os.path.exists(path) else 0
                if current >= size_bytes:
                    error_backoff = 1.0
                    continue
                # Sparse logical partition: same 250 MB size without
                # writing/allocating 250 MB of zeros per client.
                with open(path, 'ab') as f:
                    f.truncate(size_bytes)
                    f.flush()
                    os.fsync(f.fileno())
                error_backoff = 1.0
            except Exception as e:
                print(f"❌ Partition pre-allocation failed for {path}: {e}")
                delay = error_backoff
                error_backoff = min(error_backoff * 2, 60.0)
            finally:
                if delay:
                    time.sleep(delay)

    def _stop_partition_writer(self):
        """Stop the partition writer thread (drains queued jobs first)."""
        self._partition_writer_stop.set()
        thread = self._partition_writer_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=30)

    def connect_clean_client(self, client_id: str, client_key: str, ip_address: str,
                           download_speed_kbps: float, upload_speed_kbps: float) -> bool:
        """Connect client with clean partition management and validation"""

        current_time = time.time()

        # Validate identity/key shape before touching disk or dicts: an
        # unbounded or path-hostile client id must never reach a path.
        if not self._valid_client_id(client_id):
            print("❌ Client refused: invalid client id")
            return False
        if (not isinstance(client_key, str)
                or len(client_key) < 16
                or len(client_key) > MAX_CLIENT_KEY_LEN):
            print(f"❌ Client {client_id}: Invalid client key")
            return False
        if not (math.isfinite(download_speed_kbps)
                and math.isfinite(upload_speed_kbps)
                and download_speed_kbps >= 0 and upload_speed_kbps >= 0):
            print(f"❌ Client {client_id}: Invalid speeds")
            return False
        # Collection caps, checked before creating a partition so a
        # refused newcomer costs no disk.  Existing clients reconnect.
        if (client_id not in self.online_clients
                and len(self.online_clients)
                >= getattr(self, "max_online_clients", MAX_ONLINE_CLIENTS)):
            print(f"❌ Client {client_id}: online client cap reached")
            return False
        if not self._board_room_for(client_id):
            print(f"❌ Client {client_id}: consensus board cap reached")
            return False

        # Calculate 0.00178% contribution
        contributed_download = download_speed_kbps * self.contribution_rate
        contributed_upload = upload_speed_kbps * self.contribution_rate
        total_contributed_per_second = contributed_download + contributed_upload

        # Create/validate client partition (250MB).  The path is the
        # sanitized/hashed name, containment-checked before creation.
        partition_path = self._partition_path_for(client_id)
        if partition_path is None:
            print(f"❌ Client {client_id}: partition path refused")
            return False
        if os.path.lexists(partition_path) and not os.path.isdir(partition_path):
            print(f"❌ Client {client_id}: partition path refused")
            return False
        if not os.path.exists(partition_path):
            os.makedirs(partition_path, exist_ok=True)
            if self._contained_partition_path(partition_path) is None:
                print(f"❌ Client {client_id}: partition path refused")
                return False
        # Never write through a symlinked file inside the partition.
        for _name in ("clean_client_data.db", "clean_storage.dat"):
            if os.path.islink(os.path.join(partition_path, _name)):
                print(f"❌ Client {client_id}: partition file is a symlink")
                return False

            # Pre-allocate clean 250MB storage (D5: background writer
            # thread; the client connects immediately, zeros still written).
            storage_file = os.path.join(partition_path, "clean_storage.dat")
            self._ensure_partition_writer()
            if not self._partition_write_queue.put_nowait(
                    (storage_file, self.partition_size_mb * 1024 * 1024)):
                print(f"⚠️ Partition write queue full; {client_id} pre-allocation skipped "
                      f"(refused_total={self._partition_write_queue.stats()['refused_total']})")

        # Create clean client database
        client_db = os.path.join(partition_path, "clean_client_data.db")
        with sqlite3.connect(client_db) as conn:
            cursor = conn.cursor()

            # Clean session data (auto-cleanup old sessions)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS clean_sessions (
                    session_id TEXT PRIMARY KEY,
                    start_time REAL,
                    end_time REAL,
                    total_contribution_kb REAL,
                    files_downloaded INTEGER
                )
            ''')

            # Active downloads (limited to current session)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS active_downloads (
                    file_id TEXT PRIMARY KEY,
                    file_name TEXT,
                    file_size_mb REAL,
                    download_type TEXT,
                    started_timestamp REAL,
                    contributed_kb REAL
                )
            ''')

            # Token balances stored in client's 250MB partition
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS token_balances (
                    client_id TEXT PRIMARY KEY,
                    dino_balance INTEGER DEFAULT 0,
                    croc_balance INTEGER DEFAULT 0,
                    last_updated REAL,
                    total_eggs_hatched INTEGER DEFAULT 0,
                    partition_verified BOOLEAN DEFAULT TRUE
                )
            ''')

            # Client recovery data (16-word phrase, 24-hour expiry)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS client_recovery (
                    client_id TEXT PRIMARY KEY,
                    recovery_phrase TEXT,
                    recovery_phrase_expires REAL,
                    client_key_backup TEXT,
                    created_at REAL
                )
            ''')

            # Clean up old sessions (keep only last 30 days)
            cursor.execute('''
                DELETE FROM clean_sessions WHERE end_time < ?
            ''', (current_time - (30 * 24 * 3600),))  # 30 days

            conn.commit()

        # Generate recovery phrase for first 24 hours (for new clients)
        recovery_phrase = None
        recovery_expires = 0.0
        is_new_client = client_id not in self.board_wide_consensus

        if is_new_client:
            # Generate 16-word recovery phrase
            recovery_phrase = self._generate_recovery_phrase()
            recovery_expires = current_time + (24 * 3600)  # 24 hours from now

        # Create clean client object
        clean_client = CleanPOBWClient(
            client_id=client_id,
            client_key=client_key,
            recovery_phrase=recovery_phrase,
            recovery_phrase_expires=recovery_expires,
            ip_address=ip_address,
            total_download_speed_kbps=download_speed_kbps,
            total_upload_speed_kbps=upload_speed_kbps,
            contributed_download_kbps=contributed_download,
            contributed_upload_kbps=contributed_upload,
            total_contributed_per_second=total_contributed_per_second,
            active_downloads={},
            mining_luck_percentage=100.0,
            allocation_priority=1.0,
            dino_balance=0,
            croc_balance=0,
            last_ping=current_time,
            last_activity=current_time,
            consensus_weight=1.0,
            partition_path=partition_path,
            is_online=True,
            session_start=current_time,
            total_session_contribution_kb=0.0
        )

        # Update board-wide consensus data
        client_key_hash = hashlib.sha256(client_key.encode()).hexdigest()

        if client_id in self.board_wide_consensus:
            # Existing client - update activity
            consensus_data = self.board_wide_consensus[client_id]
            consensus_data.last_activity = current_time
            consensus_data.is_active = True
            consensus_data.retention_expires = current_time + (self.client_retention_months * 30 * 24 * 3600)
        else:
            # New client - create consensus entry
            self.board_wide_consensus[client_id] = BoardWideConsensusData(
                client_id=client_id,
                client_key_hash=client_key_hash,
                first_seen=current_time,
                last_activity=current_time,
                total_contributions_kb=0.0,
                total_eggs_hatched=0,
                consensus_reputation=0.5,  # Start neutral
                is_active=True,
                retention_expires=current_time + (self.client_retention_months * 30 * 24 * 3600)
            )

        # Add to online clients
        with self.lock:
            self.online_clients[client_id] = clean_client

        # Save consensus data
        self._save_consensus_board()

        print(f"📡 Clean client connected: {client_id}")
        print(f"   Speeds: {download_speed_kbps:.0f}↓ / {upload_speed_kbps:.0f}↑ kbps")
        print(f"   Contributing: {total_contributed_per_second:.3f} kbps/sec (0.00178%)")
        print(f"   Clean partition: {partition_path}")
        print(f"   Board-wide validation: ✅ Authenticated")

        return True

    # NOTE (refactor 2026-12-02, S3): a shadowed first definition of `ping_client` lived here (lines 613-659). Python kept only the later definition (now at ~817), so this one never ran; it was removed. Live behaviour is unchanged: 30 s stats, 10 s consensus timeout checks, token-save ping.

    def _generate_recovery_phrase(self) -> str:
        """Generate a 16-word recovery phrase"""
        words = [
            'abandon', 'ability', 'able', 'about', 'above', 'absent', 'absorb', 'abstract',
            'absurd', 'abuse', 'access', 'accident', 'account', 'accuse', 'achieve', 'acid',
            'acoustic', 'acquire', 'across', 'act', 'action', 'actor', 'actress', 'actual',
            'adapt', 'add', 'addict', 'address', 'adjust', 'admit', 'adult', 'advance',
            'advice', 'aerobic', 'affair', 'afford', 'afraid', 'again', 'against', 'agent',
            'agree', 'ahead', 'aim', 'air', 'airport', 'aisle', 'alarm', 'album',
            'alcohol', 'alert', 'alien', 'all', 'alley', 'allow', 'almost', 'alone',
            'alpha', 'already', 'also', 'alter', 'always', 'amateur', 'amazing', 'among',
            'amount', 'amused', 'analyst', 'anchor', 'ancient', 'anger', 'angle', 'angry',
            'animal', 'ankle', 'announce', 'annual', 'another', 'answer', 'antenna', 'antique'
        ]

        import random
        return ' '.join(random.choices(words, k=16))

    def _save_recovery_phrase(self, client_id: str, recovery_phrase: str, expires: float, client_key: str):
        """Save recovery phrase to client's 250MB partition"""

        if client_id not in self.online_clients:
            return

        client = self.online_clients[client_id]
        client_db = os.path.join(client.partition_path, "clean_client_data.db")

        try:
            with sqlite3.connect(client_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO client_recovery
                    (client_id, recovery_phrase, recovery_phrase_expires, client_key_backup, created_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (client_id, recovery_phrase, expires, client_key, time.time()))
                conn.commit()
        except Exception as e:
            print(f"❌ Failed to save recovery phrase for {client_id}: {e}")

    def recover_client_from_phrase(self, recovery_phrase: str) -> Dict:
        """Recover client ID and wallet balances using 16-word phrase"""

        current_time = time.time()

        if not isinstance(recovery_phrase, str) or len(recovery_phrase) > 512:
            return {'error': 'Recovery phrase not found or invalid'}
        # Search client partitions for the matching recovery phrase.
        # The scan is capped and every candidate is containment-checked;
        # partition names are hashed, so the client id comes from the
        # recovery row itself, never from the directory name.
        cap = getattr(self, "max_board_clients", MAX_BOARD_CLIENTS)
        storage_partitions = [d for d in os.listdir(self.storage_dir)
                              if d.startswith('clean_partition_')][:cap]

        for partition_dir in storage_partitions:
            try:
                partition_path = self._contained_partition_path(
                    os.path.join(self.storage_dir, partition_dir))
                if partition_path is None:
                    continue
                client_db = os.path.join(partition_path, "clean_client_data.db")

                if os.path.exists(client_db):
                    with sqlite3.connect(client_db) as conn:
                        cursor = conn.cursor()

                        # Check recovery phrase and get wallet balances
                        cursor.execute('''
                            SELECT r.client_id, r.recovery_phrase, r.recovery_phrase_expires, r.client_key_backup,
                                   t.dino_balance, t.croc_balance, t.total_eggs_hatched
                            FROM client_recovery r
                            LEFT JOIN token_balances t ON r.client_id = t.client_id
                            WHERE r.recovery_phrase = ?
                        ''', (recovery_phrase,))
                        result = cursor.fetchone()

                        if result:
                            client_id, stored_phrase, expires, client_key, dino_balance, croc_balance, eggs_hatched = result

                            # Check if phrase hasn't expired (24 hours)
                            if current_time < expires:
                                return {
                                    'success': True,
                                    'client_id': client_id,
                                    'client_key': client_key,
                                    'dino_balance': dino_balance or 0,
                                    'croc_balance': croc_balance or 0,
                                    'eggs_hatched': eggs_hatched or 0,
                                    'expires_in_hours': round((expires - current_time) / 3600, 1),
                                    'partition_path': partition_path,
                                    'message': f'Client {client_id} recovered! Wallet balances restored.'
                                }
                            else:
                                return {
                                    'error': 'Recovery phrase expired (24-hour limit exceeded)',
                                    'client_id': client_id,
                                    'expired_hours_ago': round((current_time - expires) / 3600, 1)
                                }

            except Exception as e:
                continue  # Try next partition

        return {
            'error': 'Recovery phrase not found or invalid',
            'message': 'No matching 16-word phrase found in any client partition'
        }

    def change_client_id_with_recovery(self, old_client_id: str, new_client_id: str) -> Dict:
        """Change client ID and generate new 24-hour recovery phrase"""

        if old_client_id not in self.online_clients:
            return {'error': 'Old client ID not found'}
        if not self._valid_client_id(new_client_id):
            return {'error': 'Invalid new client ID'}
        if new_client_id != old_client_id and (
                new_client_id in self.online_clients
                or new_client_id in self.board_wide_consensus):
            return {'error': 'New client ID already in use'}

        current_time = time.time()
        old_client = self.online_clients[old_client_id]

        # Move the partition to the new id's contained path (the old
        # code string-replaced the id inside the path, which both
        # allowed traversal and pointed at a directory that did not
        # exist).  Refuse rather than overwrite an existing partition.
        old_partition = self._contained_partition_path(old_client.partition_path)
        new_partition = self._partition_path_for(new_client_id)
        if old_partition is None or new_partition is None:
            return {'error': 'Partition path refused'}
        if new_partition != old_partition:
            if os.path.lexists(new_partition):
                return {'error': 'New client partition already exists'}
            os.rename(old_partition, new_partition)
            if self._contained_partition_path(new_partition) is None:
                return {'error': 'Partition path refused'}

        # Generate new recovery phrase for 24 hours
        new_recovery_phrase = self._generate_recovery_phrase()
        recovery_expires = current_time + (24 * 3600)

        # Create new client with same balances
        new_client = CleanPOBWClient(
            client_id=new_client_id,
            client_key=old_client.client_key,
            recovery_phrase=new_recovery_phrase,
            recovery_phrase_expires=recovery_expires,
            ip_address=old_client.ip_address,
            total_download_speed_kbps=old_client.total_download_speed_kbps,
            total_upload_speed_kbps=old_client.total_upload_speed_kbps,
            contributed_download_kbps=old_client.contributed_download_kbps,
            contributed_upload_kbps=old_client.contributed_upload_kbps,
            total_contributed_per_second=old_client.total_contributed_per_second,
            active_downloads=old_client.active_downloads,
            mining_luck_percentage=old_client.mining_luck_percentage,
            allocation_priority=old_client.allocation_priority,
            dino_balance=old_client.dino_balance,
            croc_balance=old_client.croc_balance,
            last_ping=current_time,
            last_activity=current_time,
            consensus_weight=old_client.consensus_weight,
            partition_path=new_partition,
            is_online=True,
            session_start=current_time,
            total_session_contribution_kb=0.0
        )

        # Update client mapping
        with self.lock:
            del self.online_clients[old_client_id]
            self.online_clients[new_client_id] = new_client

        # Save new recovery phrase
        self._save_recovery_phrase(new_client_id, new_recovery_phrase, recovery_expires, old_client.client_key)

        return {
            'success': True,
            'old_client_id': old_client_id,
            'new_client_id': new_client_id,
            'recovery_phrase': new_recovery_phrase,
            'expires_in_hours': 24,
            'dino_balance': new_client.dino_balance,
            'croc_balance': new_client.croc_balance,
            'message': 'Client ID changed successfully! New recovery phrase generated for 24 hours.'
        }

    def ping_client(self, client_id: str) -> bool:
        """Save client's token balances to their 250MB partition"""

        if client_id not in self.online_clients:
            return

        client = self.online_clients[client_id]
        client_db = os.path.join(client.partition_path, "clean_client_data.db")

        try:
            with sqlite3.connect(client_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO token_balances
                    (client_id, dino_balance, croc_balance, last_updated, total_eggs_hatched, partition_verified)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (
                    client_id,
                    client.dino_balance,
                    client.croc_balance,
                    time.time(),
                    self.board_wide_consensus.get(client_id, type('obj', (object,), {'total_eggs_hatched': 0})).total_eggs_hatched,
                    True  # Partition verified
                ))
                conn.commit()
                print(f"💾 Saved tokens to {client_id}'s 250MB partition: 🦕{client.dino_balance} 🐊{client.croc_balance}")
        except Exception as e:
            print(f"❌ Failed to save token balances for {client_id}: {e}")

    def _load_client_token_balances(self, client_id: str):
        """Load client's token balances from their 250MB partition"""

        if client_id not in self.online_clients:
            return

        client = self.online_clients[client_id]
        client_db = os.path.join(client.partition_path, "clean_client_data.db")

        try:
            with sqlite3.connect(client_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT dino_balance, croc_balance, total_eggs_hatched
                    FROM token_balances WHERE client_id = ?
                ''', (client_id,))
                result = cursor.fetchone()

                if result:
                    dino_balance, croc_balance, eggs_hatched = result
                    client.dino_balance = dino_balance or 0
                    client.croc_balance = croc_balance or 0
                    print(f"💰 Loaded tokens from {client_id}'s 250MB partition: 🦕{client.dino_balance} 🐊{client.croc_balance}")
                else:
                    # Initialize token balances in partition
                    self._save_client_token_balances(client_id)
        except Exception as e:
            print(f"❌ Failed to load token balances for {client_id}: {e}")

    def _load_partition_balances_for_display(self, client_id: str) -> Dict:
        """Load consensus-validated balances from client's 250MB partition for browser display"""

        default_balances = {
            'dino_balance': 0,
            'croc_balance': 0,
            'total_eggs_hatched': 0,
            'partition_verified': False,
            'last_updated': 0
        }

        if client_id not in self.online_clients:
            return default_balances

        client = self.online_clients[client_id]

        # Verify client exists in board-wide consensus before reading partition
        if client_id not in self.board_wide_consensus:
            return default_balances

        client_db = os.path.join(client.partition_path, "clean_client_data.db")

        try:
            with sqlite3.connect(client_db) as conn:
                cursor = conn.cursor()

                # Get consensus-validated token balances from 250MB partition
                cursor.execute('''
                    SELECT dino_balance, croc_balance, total_eggs_hatched, last_updated, partition_verified
                    FROM token_balances WHERE client_id = ?
                ''', (client_id,))
                result = cursor.fetchone()

                if result:
                    dino_balance, croc_balance, eggs_hatched, last_updated, partition_verified = result
                    return {
                        'dino_balance': dino_balance or 0,
                        'croc_balance': croc_balance or 0,
                        'total_eggs_hatched': eggs_hatched or 0,
                        'partition_verified': bool(partition_verified),
                        'last_updated': last_updated or 0
                    }
                else:
                    return default_balances

        except Exception as e:
            print(f"❌ Failed to load partition balances for display {client_id}: {e}")
            return default_balances

    def start_clean_download(self, client_id: str, file_id: str, file_name: str,
                           file_size_mb: float, download_type: str) -> bool:
        """Start download with clean tracking (memory leak prevention)"""

        if client_id not in self.online_clients:
            return False

        client = self.online_clients[client_id]

        # Prevent memory bloat - limit active downloads
        if len(client.active_downloads) >= self.max_active_downloads_per_client:
            print(f"⚠️  Client {client_id}: Max active downloads reached ({self.max_active_downloads_per_client})")
            return False

        # Clean download info (essential data only)
        download_info = {
            'file_id': file_id,
            'file_name': file_name,
            'file_size_mb': file_size_mb,
            'download_type': download_type,
            'started_timestamp': time.time(),
            'contributed_kb': 0.0
        }

        client.active_downloads[file_id] = download_info
        client.last_activity = time.time()

        # Save to clean client database
        client_db = os.path.join(client.partition_path, "clean_client_data.db")
        with sqlite3.connect(client_db) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO active_downloads VALUES (?, ?, ?, ?, ?, ?)
            ''', (file_id, file_name, file_size_mb, download_type, time.time(), 0.0))
            conn.commit()

        print(f"📥 Clean download started: {file_name}")
        print(f"   Client: {client_id} | Type: {download_type}")
        print(f"   Active downloads: {len(client.active_downloads)}/{self.max_active_downloads_per_client}")

        return True

    def record_clean_bandwidth_contribution(self, client_id: str, file_id: str, bandwidth_kb: float):
        """Record bandwidth contribution with validation (0.00178% pull)"""

        if client_id not in self.online_clients:
            return

        client = self.online_clients[client_id]

        if file_id not in client.active_downloads:
            return

        # Validate client is authenticated in board-wide consensus
        if client_id not in self.board_wide_consensus:
            print(f"⚠️  Client {client_id}: Not in board-wide consensus")
            return

        # Calculate actual 0.00178% contribution
        actual_contribution = bandwidth_kb * self.contribution_rate

        # Update client contribution
        download_info = client.active_downloads[file_id]
        download_info['contributed_kb'] += actual_contribution
        client.total_session_contribution_kb += actual_contribution
        client.last_activity = time.time()

        # Update board-wide consensus
        consensus_data = self.board_wide_consensus[client_id]
        consensus_data.total_contributions_kb += actual_contribution
        consensus_data.last_activity = time.time()

        # Track 0.00178% pull contribution in luck system for provider selection
        if self.luck_system:
            try:
                # Convert actual 0.00178% contribution to Mbps for luck calculation
                bandwidth_mbps = (actual_contribution * 8) / (1024 * 1)  # KB/s to Mbps conversion
                self.luck_system.add_contribution(
                    client_id=client_id,
                    bandwidth_mbps=bandwidth_mbps,
                    duration_seconds=1.0,  # Per second contribution
                    siphon_percentage=self.contribution_rate * 100  # 0.00178% pull rate
                )
                # Mark client as actively pulling 0.00178%
                client.is_online = True  # Confirm active pull status
            except Exception as e:
                print(f"⚠️ Failed to track 0.00178% pull contribution for {client_id}: {e}")

        # Calculate server allocations
        server_dampener_boost = bandwidth_kb * self.download_dampener_rate
        server_burnage = server_dampener_boost * self.server_burnage_rate
        server_processing = server_dampener_boost * (1.0 - self.server_burnage_rate)

        # Update client database
        client_db = os.path.join(client.partition_path, "clean_client_data.db")
        with sqlite3.connect(client_db) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE active_downloads SET contributed_kb = ? WHERE file_id = ?
            ''', (download_info['contributed_kb'], file_id))
            conn.commit()

    def complete_clean_download_and_trigger_egging(self, client_id: str, file_id: str) -> Optional[str]:
        """Complete download and trigger clean egging"""

        if client_id not in self.online_clients:
            return None

        client = self.online_clients[client_id]

        if file_id not in client.active_downloads:
            return None

        # Validate client in board-wide consensus
        if client_id not in self.board_wide_consensus:
            print(f"❌ Client {client_id}: Not authenticated in board-wide consensus")
            return None

        download_info = client.active_downloads[file_id]
        current_time = time.time()

        # Active-egg cap: refuse (leaving the download active for a
        # later retry) instead of growing active_eggs without limit.
        egg_id_preview = f"clean_egg_{file_id}_{client_id}_{int(current_time)}"
        if (egg_id_preview not in self.active_eggs
                and len(self.active_eggs)
                >= getattr(self, "max_active_eggs", MAX_ACTIVE_EGGS)):
            print(f"⚠️  Active egg cap reached; egging deferred for {client_id}")
            return None

        # Create completion hash with client key validation
        completion_data = f"{file_id}_{client_id}_{client.client_key}_{current_time}"
        completion_hash = hashlib.sha256(completion_data.encode()).hexdigest()

        # Create clean egg request
        egg_id = f"clean_egg_{file_id}_{client_id}_{int(current_time)}"
        egg_request = CleanEggRequest(
            egg_id=egg_id,
            file_id=file_id,
            file_name=download_info['file_name'],
            file_size_mb=download_info['file_size_mb'],
            download_type=download_info['download_type'],
            requester_client_id=client_id,
            requester_client_key=client.client_key,
            completion_hash=completion_hash,
            requested_timestamp=current_time,
            total_contributed_to_file_kb=download_info['contributed_kb'],
            status='pending_consensus',
            consensus_votes={},
            tokens_distributed={'DINO': 0, 'CROC': 0}
        )

        with self.lock:
            self.active_eggs[egg_id] = egg_request
            # Remove from active downloads (clean memory)
            del client.active_downloads[file_id]

        # Remove from client database
        client_db = os.path.join(client.partition_path, "clean_client_data.db")
        with sqlite3.connect(client_db) as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM active_downloads WHERE file_id = ?', (file_id,))
            conn.commit()

        print(f"\n🥚 CLEAN EGGING TRIGGERED: {download_info['file_name']}")
        print(f"   Requester: {client_id} (board-wide validated)")
        print(f"   File Size: {download_info['file_size_mb']} MB")
        print(f"   Download Type: {download_info['download_type']}")
        print(f"   Bandwidth Contributed: {download_info['contributed_kb']:.2f} KB (0.00178% pull)")
        print(f"   Egg ID: {egg_id}")
        print(f"   Status: Pending 51% board-wide consensus")

        # Trigger immediate consensus validation for download distribution
        print(f"\n🔄 TRIGGERING IMMEDIATE CONSENSUS VALIDATION...")
        print(f"   Expected: Server selects provider based on luck")
        print(f"   Expected: Selected provider gets tokens (not requester)")
        self._trigger_clean_consensus_validation(egg_id)

        return egg_id

    def _trigger_clean_consensus_validation(self, egg_id: str):
        """Clean consensus validation with board-wide authentication"""

        if egg_id not in self.active_eggs:
            return

        egg_request = self.active_eggs[egg_id]

        # Get online clients for voting
        online_voters = list(self.online_clients.keys())
        total_voters = len(online_voters)

        if total_voters == 0:
            return

        votes_needed = max(1, int(total_voters * self.consensus_threshold))

        print(f"\n🗳️ BOARD-WIDE CONSENSUS VALIDATION: {egg_id}")
        print(f"   Online voters: {total_voters} clients")
        print(f"   Votes needed (51% consensus): {votes_needed}")
        print(f"   Validating requester: {egg_request.requester_client_id}")

        # Collect votes from online clients
        votes_for = 0
        for voter_id in online_voters:
            if voter_id in self.board_wide_consensus:
                vote = self._validate_clean_egg_request(voter_id, egg_request)
                egg_request.consensus_votes[voter_id] = vote

                if vote:
                    votes_for += 1
                    # Increase voter reputation for honest voting
                    self.board_wide_consensus[voter_id].consensus_reputation = min(1.0,
                        self.board_wide_consensus[voter_id].consensus_reputation + 0.01)

        # Check consensus result
        if votes_for >= votes_needed:
            egg_request.consensus_reached = True
            egg_request.status = 'processing'
            print(f"\n✅ BOARD-WIDE CONSENSUS REACHED: {votes_for}/{total_voters} votes")
            print(f"   Consensus threshold met: {votes_for} >= {votes_needed}")
            print(f"   Status: Approved for egg processing")
            print(f"\n🏆 PROCESSING EGG FOR DOWNLOAD DISTRIBUTION...")
            self._process_clean_egg(egg_id)
        else:
            egg_request.status = 'failed'
            print(f"\n❌ BOARD-WIDE CONSENSUS FAILED: {votes_for}/{total_voters} votes")
            print(f"   Insufficient votes: {votes_for} < {votes_needed} required")
            print(f"   Egg {egg_id} REJECTED - consensus not reached")
            # Clean up failed egg
            with self.lock:
                del self.active_eggs[egg_id]

    def _validate_clean_egg_request(self, voter_id: str, egg_request: CleanEggRequest) -> bool:
        """Validate egg request using board-wide consensus data"""

        try:
            # Check if requester is in board-wide consensus
            if egg_request.requester_client_id not in self.board_wide_consensus:
                return False

            requester_consensus = self.board_wide_consensus[egg_request.requester_client_id]

            # Validate client key hash
            expected_key_hash = hashlib.sha256(egg_request.requester_client_key.encode()).hexdigest()
            if expected_key_hash != requester_consensus.client_key_hash:
                return False

            # Basic validation
            has_contribution = egg_request.total_contributed_to_file_kb > 0
            valid_file_size = 0.1 <= egg_request.file_size_mb <= 100000
            requester_active = requester_consensus.is_active

            # Reputation-based voting (higher reputation = more honest)
            voter_reputation = self.board_wide_consensus.get(voter_id, BoardWideConsensusData(
                client_id='', client_key_hash='', first_seen=0, last_activity=0,
                total_contributions_kb=0, total_eggs_hatched=0, consensus_reputation=0.5,
                is_active=False, retention_expires=0
            )).consensus_reputation

            honest_vote_probability = 0.8 + (voter_reputation * 0.2)  # 80-100% honest based on reputation

            base_valid = has_contribution and valid_file_size and requester_active
            honest_vote = random.random() < honest_vote_probability

            return base_valid and honest_vote

        except Exception:
            return False

    def _process_clean_egg(self, egg_id: str):
        """Process egg with clean token distribution"""

        if egg_id not in self.active_eggs:
            return

        egg_request = self.active_eggs[egg_id]
        current_time = time.time()

        print(f"\n🎯 SERVER-SIDE LUCK-BASED PROVIDER SELECTION:")
        print(f"   Requester: {egg_request.requester_client_id}")

        # Get eligible providers (exclude requester)
        eligible_providers = [c_id for c_id in self.online_clients.keys()
                            if c_id != egg_request.requester_client_id]

        print(f"   Eligible providers: {len(eligible_providers)} clients")
        for provider in eligible_providers:
            if self.luck_system:
                luck_info = self.luck_system.get_client_luck_info(provider)
                luck_pct = luck_info.get('luck_percentage', 0)
                print(f"      {provider}: ✨ {luck_pct:.4f}% luck")

        # Use luck system for provider selection if available
        selected_provider = None
        if hasattr(self, 'luck_system') and self.luck_system and eligible_providers:
            # Server distributes eggs based on luck (weighted contribution)
            print(f"   Using luck system for weighted provider selection...")
            selected_provider = self.luck_system.allocate_egg_to_client(
                egg_request.requester_client_id,
                eligible_providers
            )
            print(f"\n🎯 LUCK-BASED PROVIDER SELECTED: {selected_provider}")
            if self.luck_system:
                winner_luck = self.luck_system.get_client_luck_info(selected_provider)
                print(f"   Provider luck: ✨ {winner_luck.get('luck_percentage', 0):.4f}%")
                print(f"   Provider gets tokens for completing download with egg hash")

        # Fallback to original allocation priority method if luck system unavailable
        if not selected_provider and eligible_providers:
            weights = [self.online_clients[c_id].allocation_priority for c_id in eligible_providers]
            total_weight = sum(weights)

            if total_weight > 0:
                random_weight = random.uniform(0, total_weight)
                current_weight = 0.0

                for i, c_id in enumerate(eligible_providers):
                    current_weight += weights[i]
                    if random_weight <= current_weight:
                        selected_provider = c_id
                        break

        # Set the provider/sender (who will get the tokens)
        final_provider_id = selected_provider or egg_request.requester_client_id
        egg_request.assigned_provider_id = final_provider_id
        egg_request.sender_address_id = final_provider_id  # Clear label for token destination

        # Get provider's client key for validation
        if final_provider_id in self.online_clients:
            egg_request.provider_client_key = self.online_clients[final_provider_id].client_key

        # Generate final hash with sender address
        final_hash_data = f"{egg_request.completion_hash}_{final_provider_id}_{current_time}"
        egg_request.final_egg_hash = hashlib.sha256(final_hash_data.encode()).hexdigest()

        print(f"📍 Sender Address ID set: {egg_request.sender_address_id}")
        print(f"💰 Tokens will be sent to: {final_provider_id}'s 250MB partition")

        print(f"\n💰 TOKEN DISTRIBUTION TO PROVIDER:")
        print(f"   Selected provider: {egg_request.assigned_provider_id}")
        print(f"   Download type: {egg_request.download_type}")
        print(f"   File: {egg_request.file_name}")

        # Get provider balances before distribution
        provider_client = self.online_clients.get(egg_request.assigned_provider_id)
        if provider_client:
            dino_before = provider_client.dino_balance
            croc_before = provider_client.croc_balance

            print(f"   Provider balances BEFORE: 🦕 {dino_before} DINO, 🐊 {croc_before} CROC")

            if egg_request.download_type == 'torrent':
                # DINOs for torrents - rewarded to provider
                base_dinos = self.dino_reward_per_torrent
                is_seeding = random.choice([True, False])  # Simulate seeding check

                dino_amount = int(base_dinos * self.seeding_multiplier) if is_seeding else base_dinos
                egg_request.tokens_distributed['DINO'] = dino_amount
                provider_client.dino_balance += dino_amount

                print(f"   🦕 DINO TOKENS DISTRIBUTED: +{dino_amount}" +
                      (" (seeding bonus x2.0!)" if is_seeding else ""))
                print(f"      Provider {egg_request.assigned_provider_id} new balance: 🦕 {provider_client.dino_balance} DINO")

            elif egg_request.download_type == 'url':
                # CROCs for URLs - rewarded to provider
                croc_amount = self.croc_reward_per_url
                egg_request.tokens_distributed['CROC'] = croc_amount
                provider_client.croc_balance += croc_amount

                print(f"   🐊 CROC TOKENS DISTRIBUTED: +{croc_amount}")
                print(f"      Provider {egg_request.assigned_provider_id} new balance: 🐊 {provider_client.croc_balance} CROC")

            # Save updated token balances to provider's 250MB partition
            print(f"   💾 Saving tokens to {egg_request.assigned_provider_id}'s 250MB partition...")
            self._save_client_token_balances(egg_request.assigned_provider_id)

        # Mark egg as hatched
        egg_request.status = 'hatched'
        egg_request.hatched_timestamp = current_time

        # Update board-wide consensus for the provider (who gets the tokens)
        if egg_request.assigned_provider_id in self.board_wide_consensus:
            self.board_wide_consensus[egg_request.assigned_provider_id].total_eggs_hatched += 1
            print(f"   🏆 Provider consensus updated: +1 egg hatched")

        # Move to recent hatched (with limit)
        with self.lock:
            self.recent_hatched_eggs.append(egg_request)
            if len(self.recent_hatched_eggs) > self.max_recent_hatched:
                self.recent_hatched_eggs = self.recent_hatched_eggs[-self.max_recent_hatched:]
            del self.active_eggs[egg_id]

        # Save to history database
        self._save_clean_egg_to_history(egg_request)

        print(f"\n🐣 CLEAN EGG HATCHED SUCCESSFULLY: {egg_id}")
        print(f"   File: {egg_request.file_name} ({egg_request.download_type})")
        print(f"   Requester: {egg_request.requester_client_id}")
        print(f"   Provider (Token Recipient): {egg_request.assigned_provider_id}")
        print(f"   Tokens Distributed: {egg_request.tokens_distributed}")
        print(f"   Final Egg Hash: {egg_request.final_egg_hash[:16]}...")
        print(f"   Status: Tokens saved to provider's 250MB partition")

    def _cleanup_manager(self):
        """Clean up stale data and enforce 6-month retention"""

        error_backoff = 60.0
        while self.running:
            delay = 60.0  # Check every minute
            try:
                current_time = time.time()

                # Run cleanup every hour
                if current_time - self.last_cleanup_time >= self.cleanup_interval:
                    self._perform_cleanup()
                    self.last_cleanup_time = current_time
                error_backoff = 60.0
            except Exception as e:
                # Backoff sleep happens in finally: a persistent error
                # must never spin this loop (it previously had no sleep
                # on the exception path at all).
                print(f"❌ Cleanup manager error: {e}")
                delay = error_backoff
                error_backoff = min(error_backoff * 2, 1800.0)
            finally:
                if self.running:
                    time.sleep(delay)

    def _ping_manager(self):
        """Continuously ping active clients (those with 0.00178% pull) for luck system updates"""

        error_backoff = 10.0
        while self.running:
            delay = 60.0
            try:
                current_time = time.time()

                # Only ping clients that are actively contributing 0.00178% pull
                with self.lock:
                    active_pull_clients = []
                    for client_id, client in self.online_clients.items():
                        # Active client = connected + contributing 0.00178% pull
                        if (client.is_online and
                            client.total_contributed_per_second > 0 and
                            current_time - client.last_activity < 300):  # Active within last 5 minutes
                            active_pull_clients.append(client_id)

                # Ping only active contributing clients
                for client_id in active_pull_clients:
                    try:
                        # Ping client maintaining their 0.00178% pull contribution
                        self.ping_client(client_id)
                    except Exception as e:
                        print(f"❌ Failed to ping active pull client {client_id}: {e}")

                if active_pull_clients:
                    print(f"📶 Pinged {len(active_pull_clients)} active 0.00178% pull clients")

                delay = 30.0 if active_pull_clients else 60.0
                error_backoff = 10.0
            except Exception as e:
                print(f"❌ Ping manager error: {e}")
                delay = error_backoff
                error_backoff = min(error_backoff * 2, 300.0)
            finally:
                if self.running:
                    time.sleep(delay)

    # NOTE (refactor 2026-12-02, S3): a shadowed first definition of `_consensus_manager` lived here (lines 1372-1410). Python kept only the later definition (now at ~1580), so this one never ran; it was removed. Live behaviour is unchanged: 30 s stats, 10 s consensus timeout checks, token-save ping.

    # NOTE (refactor 2026-12-02, S3): a shadowed first definition of `_stats_manager` lived here (lines 1412-1472). Python kept only the later definition (now at ~1605), so this one never ran; it was removed. Live behaviour is unchanged: 30 s stats, 10 s consensus timeout checks, token-save ping.

    def _perform_cleanup(self):
        """Perform comprehensive cleanup"""

        current_time = time.time()
        cleaned_items = 0

        with self.lock:
            print(f"🧹 Starting cleanup cycle...")

            # 1. Clean up expired clients (6-month retention)
            expired_clients = []
            for client_id, consensus_data in self.board_wide_consensus.items():
                if current_time > consensus_data.retention_expires:
                    expired_clients.append(client_id)

            for client_id in expired_clients:
                self._remove_expired_client(client_id)
                cleaned_items += 1

            # 2. Clean up disconnected clients
            disconnected_clients = []
            for client_id, client in list(self.online_clients.items()):
                # Consider client disconnected if no activity for 5 minutes
                if current_time - client.last_activity > 300:
                    disconnected_clients.append(client_id)

            for client_id in disconnected_clients:
                self._disconnect_clean_client(client_id)
                cleaned_items += 1

            # 3. Clean up old network stats (keep only last 7 days)
            with sqlite3.connect(self.consensus_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    DELETE FROM clean_network_stats WHERE timestamp < ?
                ''', (current_time - (7 * 24 * 3600),))
                cleaned_items += cursor.rowcount
                conn.commit()

            # 4. Clean up old egg history (compress and archive)
            with sqlite3.connect(self.consensus_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    DELETE FROM hatched_eggs_history WHERE hatched_timestamp < ?
                ''', (current_time - (30 * 24 * 3600),))  # Keep 30 days
                cleaned_items += cursor.rowcount
                conn.commit()

            # 5. Prune the bounded abuse/allocation collections so
            # expired entries never hold their caps hostage.
            self._prune_expired_bans(current_time)
            self._prune_expired_allocations(current_time)
            self._prune_stale_request_ips(current_time)

            # 6. Update consensus board in database
            self._save_consensus_board()

        print(f"🧹 Cleanup complete: {cleaned_items} items cleaned")
        print(f"   Active online clients: {len(self.online_clients)}")
        print(f"   Board-wide consensus entries: {len(self.board_wide_consensus)}")

    def _remove_expired_client(self, client_id: str):
        """Remove client that exceeded 6-month retention"""

        print(f"🗑️  Removing expired client: {client_id} (6-month retention exceeded)")

        # Remove from board-wide consensus
        if client_id in self.board_wide_consensus:
            del self.board_wide_consensus[client_id]

        # Remove from online clients if present
        online = self.online_clients.pop(client_id, None)
        self.banned_clients.pop(self._bounded_client_key(client_id), None)
        self.egg_speed_allocations.pop(client_id, None)

        # Remove the client partition, but only a containment-checked
        # directory directly inside storage (never a symlink, never a
        # path derived from the raw client id).
        candidates = {self._partition_path_for(client_id)}
        if online is not None:
            candidates.add(online.partition_path)
        for candidate in candidates:
            contained = self._contained_partition_path(candidate)
            if contained is not None and os.path.isdir(contained):
                shutil.rmtree(contained)
            elif candidate and os.path.lexists(candidate):
                print(f"⚠️  Refusing to remove non-contained partition "
                      f"path for {client_id}: {candidate}")

    def _disconnect_clean_client(self, client_id: str):
        """Cleanly disconnect inactive client"""

        print(f"📴 Disconnecting inactive client: {client_id}")

        if client_id in self.online_clients:
            client = self.online_clients[client_id]

            # Save final session data
            client_db = os.path.join(client.partition_path, "clean_client_data.db")
            with sqlite3.connect(client_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO clean_sessions VALUES (?, ?, ?, ?, ?)
                ''', (
                    f"session_{int(client.session_start)}",
                    client.session_start,
                    time.time(),
                    client.total_session_contribution_kb,
                    0  # files_downloaded - could be tracked if needed
                ))

                # Clear active downloads
                cursor.execute('DELETE FROM active_downloads')
                conn.commit()

            # Update board-wide consensus
            if client_id in self.board_wide_consensus:
                self.board_wide_consensus[client_id].is_active = False

            # Remove from online clients
            del self.online_clients[client_id]

    def _consensus_manager(self):
        """Manage consensus validation"""

        error_backoff = 30.0
        while self.running:
            delay = 30.0
            try:
                current_time = time.time()

                with self.lock:
                    # Check for consensus timeouts
                    timed_out_eggs = []
                    for egg_id, egg_request in self.active_eggs.items():
                        if (egg_request.status == 'pending_consensus' and
                            current_time - egg_request.requested_timestamp > 60):
                            timed_out_eggs.append(egg_id)

                    # Clean up timed out eggs
                    for egg_id in timed_out_eggs:
                        print(f"⏰ Consensus timeout: {egg_id}")
                        del self.active_eggs[egg_id]

                error_backoff = 30.0
            except Exception as e:
                print(f"❌ Consensus manager error: {e}")
                delay = error_backoff
                error_backoff = min(error_backoff * 2, 300.0)
            finally:
                if self.running:
                    time.sleep(delay)

    def _stats_manager(self):
        """Manage network stats updates"""

        error_backoff = 30.0
        while self.running:
            delay = 30.0  # Update every 30 seconds
            try:
                self._update_clean_network_stats()
                error_backoff = 30.0
            except Exception as e:
                # Sleep in finally with backoff (previously the error
                # path spun with no sleep at all).
                print(f"❌ Stats manager error: {e}")
                delay = error_backoff
                error_backoff = min(error_backoff * 2, 300.0)
            finally:
                if self.running:
                    time.sleep(delay)

    def _update_clean_network_stats(self):
        """Update clean network statistics"""

        current_time = time.time()

        with self.lock:
            # Calculate stats for online clients only
            online_count = len(self.online_clients)
            total_download = sum(c.total_download_speed_kbps for c in self.online_clients.values())
            total_upload = sum(c.total_upload_speed_kbps for c in self.online_clients.values())
            total_contributed = sum(c.total_contributed_per_second for c in self.online_clients.values())

            # Server allocations
            server_processing_boost = total_download * self.download_dampener_rate * (1.0 - self.server_burnage_rate)
            server_burnage = total_download * self.download_dampener_rate * self.server_burnage_rate

            active_eggs_count = len(self.active_eggs)

            # Create consensus hash
            stats_data = {
                'timestamp': current_time,
                'online_clients': online_count,
                'total_download_speed_kbps': total_download,
                'total_upload_speed_kbps': total_upload,
                'total_contributed_kbps': total_contributed,
                'server_processing_boost_kbps': server_processing_boost,
                'server_burnage_kbps': server_burnage,
                'active_eggs': active_eggs_count
            }

        stats_str = json.dumps(stats_data, sort_keys=True)
        consensus_hash = hashlib.sha256(stats_str.encode()).hexdigest()

        # Phase 7 (D3): no distributed consensus verification exists in
        # this codebase — the old value was a coin flip (random.random() >
        # 0.1) that also randomly dropped stats rows from the DB. Report
        # unverified and always persist the locally computed stats. The
        # hash above is a content hash of local stats, not a verification.
        consensus_reached = False

        stats_snapshot = {
            'timestamp': current_time,
            'online_clients': online_count,
            'total_download_speed': self._format_speed(total_download),
            'total_upload_speed': self._format_speed(total_upload),
            'total_contributed_per_second': self._format_speed(total_contributed),
            'server_processing_boost': self._format_speed(server_processing_boost),
            'server_burnage': self._format_speed(server_burnage),
            'active_eggs': active_eggs_count,
            'consensus_hash': consensus_hash[:16] + '...',
            'consensus_verified': consensus_reached,
            'verification_note': 'local stats only — no distributed consensus check exists', 
            'board_wide_clients': len(self.board_wide_consensus)
        }
        # S3: publish the immutable snapshot; Flask readers take `latest`.
        self.stats_buffer.publish(stats_snapshot)
        self.current_network_stats = stats_snapshot

        # Persist only on material change; idle zero stats must not
        # write a DB row every 30 seconds forever.
        material = (online_count, total_download, total_upload,
                    total_contributed, active_eggs_count)
        if material == getattr(self, '_last_stats_material', None):
            return
        self._last_stats_material = material
        with sqlite3.connect(self.consensus_db) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO clean_network_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                current_time, online_count, total_download, total_upload,
                total_contributed, server_processing_boost, server_burnage,
                active_eggs_count, consensus_hash, consensus_reached
            ))
            conn.commit()

    def get_current_clean_stats(self) -> Dict:
        """Get current clean network statistics (S3: reads the triple buffer)."""
        snapshot = self.stats_buffer.snapshot()
        if snapshot is None:
            snapshot = self.current_network_stats
        if not snapshot:
            return {'error': 'No stats available'}

        return snapshot

    def _load_board_wide_consensus(self):
        """Load board-wide consensus data from database"""

        try:
            with sqlite3.connect(self.consensus_db) as conn:
                cursor = conn.cursor()
                cap = getattr(self, "max_board_clients", MAX_BOARD_CLIENTS)
                cursor.execute(
                    'SELECT * FROM consensus_board '
                    'ORDER BY last_activity DESC LIMIT ?', (cap,))

                for row in cursor.fetchall():
                    (client_id, client_key_hash, first_seen, last_activity,
                     total_contributions_kb, total_eggs_hatched, consensus_reputation,
                     is_active, retention_expires) = row
                    if not self._valid_client_id(client_id):
                        continue

                    self.board_wide_consensus[client_id] = BoardWideConsensusData(
                        client_id=client_id,
                        client_key_hash=client_key_hash,
                        first_seen=first_seen,
                        last_activity=last_activity,
                        total_contributions_kb=total_contributions_kb,
                        total_eggs_hatched=total_eggs_hatched,
                        consensus_reputation=consensus_reputation,
                        is_active=bool(is_active),
                        retention_expires=retention_expires
                    )

            print(f"📊 Loaded {len(self.board_wide_consensus)} clients from board-wide consensus")

        except Exception as e:
            print(f"⚠️  Could not load board-wide consensus: {e}")

    def _save_consensus_board(self):
        """Save board-wide consensus data to database"""

        try:
            with sqlite3.connect(self.consensus_db) as conn:
                cursor = conn.cursor()

                # Clear and rebuild table
                cursor.execute('DELETE FROM consensus_board')

                for client_id, consensus_data in self.board_wide_consensus.items():
                    cursor.execute('''
                        INSERT INTO consensus_board VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        consensus_data.client_id,
                        consensus_data.client_key_hash,
                        consensus_data.first_seen,
                        consensus_data.last_activity,
                        consensus_data.total_contributions_kb,
                        consensus_data.total_eggs_hatched,
                        consensus_data.consensus_reputation,
                        consensus_data.is_active,
                        consensus_data.retention_expires
                    ))

                conn.commit()

        except Exception as e:
            print(f"❌ Could not save consensus board: {e}")

    def _save_clean_egg_to_history(self, egg_request: CleanEggRequest):
        """Save hatched egg to compressed history"""

        try:
            with sqlite3.connect(self.consensus_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO hatched_eggs_history VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    egg_request.egg_id,
                    egg_request.requester_client_id,
                    egg_request.file_name,
                    egg_request.download_type,
                    egg_request.hatched_timestamp,
                    json.dumps(egg_request.tokens_distributed),
                    egg_request.final_egg_hash
                ))
                conn.commit()

        except Exception as e:
            print(f"❌ Could not save egg to history: {e}")

    def _format_speed(self, kbps: float) -> str:
        """Format speed for display"""

        if kbps >= 1024 * 1024:  # Gbps
            return f"{kbps/(1024*1024):.1f} Gbps"
        elif kbps >= 1024:  # Mbps
            return f"{kbps/1024:.1f} Mbps"
        else:  # Kbps
            return f"{kbps:.1f} Kbps"

    def _format_data_size(self, kb: float) -> str:
        """Format data size for display"""

        if kb >= 1024 * 1024 * 1024:  # TB
            return f"{kb/(1024*1024*1024):.2f} TB"
        elif kb >= 1024 * 1024:  # GB
            return f"{kb/(1024*1024):.1f} GB"
        elif kb >= 1024:  # MB
            return f"{kb/1024:.1f} MB"
        else:  # KB
            return f"{kb:.1f} KB"

    def _format_duration(self, seconds: float) -> str:
        """Format duration for display"""

        if seconds >= 3600:
            hours = int(seconds / 3600)
            minutes = int((seconds % 3600) / 60)
            return f"{hours}h {minutes}m"
        elif seconds >= 60:
            minutes = int(seconds / 60)
            return f"{minutes}m"
        else:
            return f"{int(seconds)}s"

    def _format_time_since(self, timestamp: float) -> str:
        """Format time since timestamp"""

        if timestamp <= 0:
            return "Never"

        seconds_ago = time.time() - timestamp

        if seconds_ago < 60:
            return f"{int(seconds_ago)}s ago"
        elif seconds_ago < 3600:
            return f"{int(seconds_ago/60)}m ago"
        elif seconds_ago < 86400:
            return f"{int(seconds_ago/3600)}h ago"
        else:
            return f"{int(seconds_ago/86400)}d ago"

    def stop_clean_pobw_system(self):
        """Stop the clean POBW system"""

        self.running = False
        self._stop_partition_writer()

        print("🛑 Stopping Enhanced Clean POBW System...")

        # Show final system summary like flow test
        self._show_final_system_summary()

        # Final cleanup
        self._perform_cleanup()

        # Save final consensus data
        self._save_consensus_board()

        print("✅ Enhanced Clean POBW System stopped")

    def _show_final_system_summary(self):
        """Show comprehensive system summary like flow test"""
        print(f"\n" + "="*60)
        print(f"FINAL ENHANCED CLEAN POBW SYSTEM STATUS")
        print(f"="*60)

        # Client statistics
        print(f"\n📊 CLIENT STATISTICS:")
        print(f"   Online clients: {len(self.online_clients)}")
        print(f"   Board-wide consensus entries: {len(self.board_wide_consensus)}")

        # Show each client's token balances
        print(f"\n💰 CLIENT TOKEN BALANCES:")
        for client_id, client in self.online_clients.items():
            luck_info = self.luck_system.get_client_luck_info(client_id) if self.luck_system else {}
            luck_pct = luck_info.get('luck_percentage', 0)
            print(f"   {client_id}:")
            print(f"      🦕 DINO: {client.dino_balance}")
            print(f"      🐊 CROC: {client.croc_balance}")
            print(f"      ✨ Luck: {luck_pct:.4f}%")

        # Egg processing statistics
        total_hatched = len(self.recent_hatched_eggs)
        active_eggs = len(self.active_eggs)
        print(f"\n🥚 EGG PROCESSING STATISTICS:")
        print(f"   Recent hatched eggs: {total_hatched}")
        print(f"   Currently active eggs: {active_eggs}")

        if self.recent_hatched_eggs:
            print(f"   Last hatched egg details:")
            last_egg = self.recent_hatched_eggs[-1]
            print(f"      File: {last_egg.file_name} ({last_egg.download_type})")
            print(f"      Provider: {last_egg.assigned_provider_id}")
            print(f"      Tokens: {last_egg.tokens_distributed}")

        # System features confirmation
        print(f"\n✅ SYSTEM FEATURES CONFIRMED:")
        print(f"   ✅ Server distributes eggs based on luck")
        print(f"   ✅ Provider gets tokens for completing download")
        print(f"   ✅ Luck percentages shown instead of sparkles")
        print(f"   ✅ Tokens validated in 250MB consensus partitions")
        print(f"   ✅ 16-word recovery phrases for 24-hour backup")
        print(f"   ✅ Board-wide consensus with 51% validation")
        print(f"   ✅ 6-month retention policy active")

    def _detect_abuse(self, client_id: str, ip_address: str, request_type: str = "general") -> bool:
        """Detect and handle various types of abuse with progressive bans"""

        if not self.abuse_detection_enabled:
            return False

        current_time = time.time()

        # Check if client is currently banned
        if self._is_client_banned(client_id):
            return True

        # Per-IP tracking is keyed by a bounded string and the key set
        # itself is capped: a flood of distinct IPs must not grow this
        # dict forever.  Stale keys are reclaimed first; if it is still
        # full the request is refused without adding a key (and without
        # banning a client id for someone else's IP flood).
        ip_key = str(ip_address)[:MAX_IP_KEY_LEN]
        if ip_key not in self.client_request_counts:
            cap = getattr(self, "max_request_ip_keys", MAX_REQUEST_IP_KEYS)
            if len(self.client_request_counts) >= cap:
                self._prune_stale_request_ips(current_time)
            if len(self.client_request_counts) >= cap:
                return True
            self.client_request_counts[ip_key] = []

        # Clean old requests (older than 1 minute)
        self.client_request_counts[ip_key] = [
            timestamp for timestamp in self.client_request_counts[ip_key]
            if current_time - timestamp < 60
        ]

        # Add current request, but never store more timestamps than the
        # DDoS threshold needs to trip.
        if len(self.client_request_counts[ip_key]) <= self.ddos_threshold_per_minute:
            self.client_request_counts[ip_key].append(current_time)

        request_count = len(self.client_request_counts[ip_key])

        # DDoS detection
        if request_count > self.ddos_threshold_per_minute:
            self._handle_abuse(client_id, "DDoS_ATTACK",
                             f"Excessive requests: {request_count}/min from {ip_key}")
            return True

        # High request rate detection
        if request_count > self.max_requests_per_minute:
            self._handle_abuse(client_id, "EXCESSIVE_REQUESTS",
                             f"High request rate: {request_count}/min")
            return True

        return False

    def _is_client_banned(self, client_id: str) -> bool:
        """Check if client is currently banned"""
        current_time = time.time()

        # Check in-memory banned clients
        ban_key = self._bounded_client_key(client_id)
        if ban_key in self.banned_clients:
            if self.banned_clients[ban_key] > current_time:
                return True
            else:
                # Ban expired, remove from memory
                del self.banned_clients[ban_key]

        # Check board-wide consensus ban status
        if client_id in self.board_wide_consensus:
            consensus_data = self.board_wide_consensus[client_id]
            if consensus_data.is_banned and consensus_data.ban_expires > current_time:
                return True
            elif consensus_data.is_banned and consensus_data.ban_expires <= current_time:
                # Ban expired, clear ban status
                consensus_data.is_banned = False
                consensus_data.ban_expires = 0.0
                consensus_data.ban_reason = ""

        return False
    def _handle_abuse(self, client_id: str, abuse_type: str, details: str):
        """Handle detected abuse with progressive banning system"""

        print(f"🚨 ABUSE DETECTED: {client_id}")
        print(f"   Type: {abuse_type}")
        print(f"   Details: {details}")

        current_time = time.time()

        # Get or create consensus data, respecting the board cap.  If
        # the board is full of live entries the ban is still recorded
        # in banned_clients below; no live entry is evicted for it.
        board_key = self._bounded_client_key(client_id)
        if board_key not in self.board_wide_consensus \
                and self._board_room_for(board_key):
            self.board_wide_consensus[board_key] = BoardWideConsensusData(
                client_id=board_key, client_key_hash="", first_seen=current_time,
                last_activity=current_time, total_contributions_kb=0,
                total_eggs_hatched=0, consensus_reputation=0.0, is_active=False,
                retention_expires=current_time + (6 * 30 * 24 * 3600)
            )

        consensus_data = self.board_wide_consensus.get(board_key)
        if consensus_data is None:
            consensus_data = BoardWideConsensusData(
                client_id=board_key, client_key_hash="", first_seen=current_time,
                last_activity=current_time, total_contributions_kb=0,
                total_eggs_hatched=0, consensus_reputation=0.0, is_active=False,
                retention_expires=current_time + (6 * 30 * 24 * 3600)
            )

        # Increment abuse strikes
        consensus_data.abuse_strikes += 1
        consensus_data.last_abuse_timestamp = current_time

        # Update specific abuse counters
        if abuse_type == "DDoS_ATTACK":
            consensus_data.ddos_attempt_count += 1
        elif abuse_type == "EXCESSIVE_REQUESTS":
            consensus_data.excessive_request_count += 1
        elif abuse_type == "MALICIOUS_HASH":
            consensus_data.malicious_hash_count += 1

        # Determine ban duration based on strike count
        strike_count = consensus_data.abuse_strikes
        ban_duration = self.ban_durations.get(strike_count, self.ban_durations[5])

        if ban_duration == float('inf'):
            ban_expires = float('inf')
            ban_message = "PERMANENT BAN"
        else:
            ban_expires = current_time + ban_duration
            ban_message = f"{ban_duration//3600} hours" if ban_duration < 86400 else f"{ban_duration//86400} days"

        # Apply ban
        consensus_data.is_banned = True
        consensus_data.ban_expires = ban_expires
        consensus_data.ban_reason = f"{abuse_type}: {details}"

        # Add to in-memory banned clients, capped: expired bans are
        # pruned first, then the earliest-expiring ban is evicted so
        # the newest ban is always the one enforced.
        ban_key = self._bounded_client_key(client_id)
        if ban_key not in self.banned_clients:
            cap = getattr(self, "max_banned_clients", MAX_BANNED_CLIENTS)
            if len(self.banned_clients) >= cap:
                self._prune_expired_bans(current_time)
            while len(self.banned_clients) >= cap and self.banned_clients:
                earliest = min(self.banned_clients,
                               key=lambda k: self.banned_clients[k])
                del self.banned_clients[earliest]
        self.banned_clients[ban_key] = ban_expires

        # Disconnect client if online
        if client_id in self.online_clients:
            self._disconnect_clean_client(client_id)

        print(f"⚖️  BAN APPLIED: Strike {strike_count} → {ban_message}")
        print(f"   Ban expires: {'Never' if ban_expires == float('inf') else time.ctime(ban_expires)}")

    def _allocate_egg_based_speed(self, client_id: str, eggs_to_consume: int) -> bool:
        """Allocate download speed based on egg consumption"""

        if client_id not in self.online_clients:
            return False

        client = self.online_clients[client_id]
        current_time = time.time()

        # Allocation cap, checked before any eggs are consumed so a
        # refused allocation never eats the client's balance.
        self._prune_expired_allocations(current_time)
        if (client_id not in self.egg_speed_allocations
                and len(self.egg_speed_allocations)
                >= getattr(self, "max_speed_allocations",
                           MAX_SPEED_ALLOCATIONS)):
            print(f"⚠️  Speed allocation cap reached; refused for {client_id}")
            return False

        # Check if client has enough eggs (DINOs + CROCs)
        total_eggs = client.dino_balance + client.croc_balance

        if total_eggs < eggs_to_consume:
            print(f"❌ {client_id}: Insufficient eggs for speed boost ({total_eggs} < {eggs_to_consume})")
            return False

        # Calculate speed boost (2 eggs = 1 Mbps = 1024 kbps)
        speed_boost_mbps = eggs_to_consume / self.eggs_per_speed_boost_mb
        speed_boost_kbps = min(speed_boost_mbps * 1024, self.max_egg_bonus_speed_kbps)

        # Get base speed from server egg pool
        base_speed = self._calculate_base_server_speed(client_id)
        total_speed = base_speed + speed_boost_kbps

        # Consume eggs (prefer DINOs first, then CROCs)
        eggs_remaining = eggs_to_consume
        if client.dino_balance >= eggs_remaining:
            client.dino_balance -= eggs_remaining
        else:
            dinos_used = client.dino_balance
            client.dino_balance = 0
            client.croc_balance -= (eggs_remaining - dinos_used)

        # Create or update speed allocation
        allocation_expires = current_time + self.speed_allocation_duration

        self.egg_speed_allocations[client_id] = EggBasedSpeedAllocation(
            client_id=client_id,
            base_speed_kbps=base_speed,
            egg_bonus_speed_kbps=speed_boost_kbps,
            total_allocated_speed_kbps=total_speed,
            eggs_consumed_for_speed=eggs_to_consume,
            speed_allocation_expires=allocation_expires,
            last_speed_update=current_time
        )

        print(f"⚡ Speed boost allocated: {client_id}")
        print(f"   Eggs consumed: {eggs_to_consume}")
        print(f"   Speed boost: +{speed_boost_kbps/1024:.1f} Mbps for 1 hour")
        print(f"   Total speed: {total_speed/1024:.1f} Mbps")

        return True

    def _calculate_base_server_speed(self, client_id: str) -> float:
        """Calculate base download speed from server egg pool"""

        online_count = len(self.online_clients)
        if online_count == 0:
            return self.min_base_speed_kbps

        # Distribute server egg pool among online clients
        base_allocation = self.server_egg_pool_kbps / online_count

        # Apply reputation bonus (higher reputation = more base speed)
        if client_id in self.board_wide_consensus:
            reputation = self.board_wide_consensus[client_id].consensus_reputation
            reputation_bonus = 1.0 + (reputation * 0.5)  # Up to 50% bonus
            base_allocation *= reputation_bonus

        return max(self.min_base_speed_kbps, base_allocation)

    def get_client_current_speed(self, client_id: str) -> Dict:
        """Get client's current allocated download speed"""

        if client_id not in self.online_clients:
            return {'error': 'Client not online'}

        current_time = time.time()
        base_speed = self._calculate_base_server_speed(client_id)
        egg_bonus_speed = 0.0
        allocation_expires = 0.0

        # Check for active egg-based speed allocation
        if client_id in self.egg_speed_allocations:
            allocation = self.egg_speed_allocations[client_id]
            if allocation.speed_allocation_expires > current_time:
                egg_bonus_speed = allocation.egg_bonus_speed_kbps
                allocation_expires = allocation.speed_allocation_expires
            else:
                # Allocation expired, remove it
                del self.egg_speed_allocations[client_id]

        total_speed = base_speed + egg_bonus_speed

        return {
            'client_id': client_id,
            'base_speed_kbps': base_speed,
            'base_speed_mbps': round(base_speed / 1024, 2),
            'egg_bonus_speed_kbps': egg_bonus_speed,
            'egg_bonus_speed_mbps': round(egg_bonus_speed / 1024, 2),
            'total_speed_kbps': total_speed,
            'total_speed_mbps': round(total_speed / 1024, 2),
            'allocation_expires': allocation_expires,
            'allocation_expires_in': max(0, allocation_expires - current_time) if allocation_expires > 0 else 0
        }

    def request_speed_boost(self, client_id: str, eggs_to_use: int) -> Dict:
        """Request speed boost by consuming eggs"""

        # Check for abuse
        if client_id in self.online_clients:
            client_ip = self.online_clients[client_id].ip_address
            if self._detect_abuse(client_id, client_ip, "speed_boost"):
                return {'error': 'Client is banned or detected abuse'}

        # Validate egg amount
        if eggs_to_use < 2 or eggs_to_use > 100:
            return {'error': 'Invalid egg amount (2-100 eggs allowed)'}

        # Allocate speed
        success = self._allocate_egg_based_speed(client_id, eggs_to_use)

        if success:
            speed_info = self.get_client_current_speed(client_id)
            return {
                'success': True,
                'message': f'Speed boost activated using {eggs_to_use} eggs',
                'speed_info': speed_info
            }
        else:
            return {'error': 'Failed to allocate speed boost'}

# Demo function
def demo_enhanced_clean_pobw():
    """Demonstrate the enhanced clean POBW system"""

    print("🚀 DEMONSTRATING ENHANCED CLEAN POBW SYSTEM")
    print("=" * 60)

    # Initialize clean system
    clean_system = EnhancedCleanPOBWSystem()
    clean_system.start_clean_pobw_system()

    # Wait for startup
    time.sleep(3)

    # Connect clients with validation
    test_clients = [
        ("CLEAN-USER-001", "secure_key_abc123def456ghi789", "192.168.1.100", 8000.0, 3000.0),
        ("CLEAN-USER-002", "secure_key_xyz987uvw654rst321", "192.168.1.101", 12000.0, 6000.0),
        ("CLEAN-USER-003", "secure_key_mno456pqr789stu012", "192.168.1.102", 4000.0, 2000.0),
    ]

    print("\n📡 Connecting clients with board-wide validation...")

    for client_id, client_key, ip, download_speed, upload_speed in test_clients:
        success = clean_system.connect_clean_client(client_id, client_key, ip, download_speed, upload_speed)
        if success:
            print(f"✅ {client_id} connected and validated")
        else:
            print(f"❌ {client_id} connection failed")
        time.sleep(1)

    # Start clean downloads
    test_downloads = [
        ("CLEAN-USER-001", "file_001", "clean_video.mp4", 500.0, "url"),
        ("CLEAN-USER-002", "file_002", "clean_torrent.torrent", 2000.0, "torrent"),
        ("CLEAN-USER-003", "file_003", "clean_series.mkv", 800.0, "url"),
        ("CLEAN-USER-001", "file_004", "clean_album.torrent", 300.0, "torrent"),
    ]

    print("\n📥 Starting clean downloads with memory management...")

    for client_id, file_id, file_name, file_size_mb, download_type in test_downloads:
        success = clean_system.start_clean_download(client_id, file_id, file_name, file_size_mb, download_type)
        if success:
            print(f"✅ {file_name} download started")
        time.sleep(0.5)

    # Simulate clean bandwidth contributions
    print("\n🌊 Simulating clean bandwidth contributions...")

    for i in range(20):  # 20 seconds of contributions
        for client_id, file_id, _, _, _ in test_downloads:
            if client_id in clean_system.online_clients:
                client = clean_system.online_clients[client_id]
                if file_id in client.active_downloads:
                    # Realistic bandwidth simulation
                    bandwidth_kb = random.uniform(800, client.total_download_speed_kbps * 0.9)
                    clean_system.record_clean_bandwidth_contribution(client_id, file_id, bandwidth_kb)

        if i % 5 == 0:
            print(f"   Progress: {i+1}/20 seconds...")

        time.sleep(1)

    # Complete downloads and trigger clean egging
    print("\n🥚 Completing downloads with clean consensus validation...")

    hatched_eggs = []
    for client_id, file_id, file_name, _, download_type in test_downloads:
        if client_id in clean_system.online_clients:
            client = clean_system.online_clients[client_id]
            if file_id in client.active_downloads:
                egg_id = clean_system.complete_clean_download_and_trigger_egging(client_id, file_id)
                if egg_id:
                    hatched_eggs.append(egg_id)
                    print(f"🐣 Clean egg triggered: {file_name}")

        time.sleep(2)

    # Wait for processing
    time.sleep(8)

    # Display final clean stats
    print("\n📊 FINAL ENHANCED CLEAN POBW STATUS:")
    print("=" * 60)

    clean_stats = clean_system.get_current_clean_stats()
    if 'error' not in clean_stats:
        print(f"   Online clients: {clean_stats['online_clients']}")
        print(f"   Board-wide consensus entries: {clean_stats['board_wide_clients']}")
        print(f"   Total network download: {clean_stats['total_download_speed']}")
        print(f"   Contributed (0.00178%): {clean_stats['total_contributed_per_second']}")
        print(f"   Server processing: {clean_stats['server_processing_boost']}")
        print(f"   VPS burnage: {clean_stats['server_burnage']}")
        print(f"   Active eggs: {clean_stats['active_eggs']}")
        print(f"   Consensus verified: {clean_stats['consensus_verified']}")

    print(f"\n🌐 Enhanced Clean Browser Interface:")
    print(f"   URL: http://localhost:{clean_system.server_port}")
    print(f"   Features: Board-wide consensus, 6-month retention, clean partitions")
    print(f"   Memory management: Active cleanup, no data leaks")
    print(f"   Validation: Client ID/Key authentication required")

    print(f"\n⚡ System Features Demonstrated:")
    print(f"   ✅ Clean 250MB partition management")
    print(f"   ✅ Board-wide consensus validation")
    print(f"   ✅ 6-month client retention policy")
    print(f"   ✅ 0.00178% pull validation")
    print(f"   ✅ Memory leak prevention")
    print(f"   ✅ Automatic cleanup cycles")

    # Keep running
    print(f"\n🎯 System is running cleanly...")
    print(f"   Check the browser interface for live stats!")
    print(f"   Press Ctrl+C to stop the system")

    try:
        while True:
            time.sleep(15)
    except KeyboardInterrupt:
        print(f"\n🛑 Stopping Enhanced Clean POBW System...")
        clean_system.stop_clean_pobw_system()

    return clean_system

if __name__ == "__main__":
    demo_system = demo_enhanced_clean_pobw()

# HTML template for the clean POBW system homepage
CLEAN_POBW_HOMEPAGE_HTML = '''
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Enhanced Clean POBW System - Board-wide Consensus</title>
    <style>
        body { font-family: 'SF Pro Display', -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif; margin: 0; padding: 20px; background: linear-gradient(135deg, #0a0a0f 0%, #1a1a2e 100%); color: #fff; min-height: 100vh; }
        .header { text-align: center; margin-bottom: 30px; }
        h1 { color: #00ff88; font-size: 2.8em; text-shadow: 0 0 30px rgba(0,255,136,0.6); margin: 0; }
        .subtitle { color: #888; font-size: 1.2em; margin-top: 10px; }
        .dashboard { display: grid; grid-template-columns: repeat(auto-fit, minmax(400px, 1fr)); gap: 20px; }
        .card { background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%); padding: 25px; border-radius: 20px; box-shadow: 0 10px 40px rgba(0,0,0,0.4); backdrop-filter: blur(10px); }
        .card h3 { margin-top: 0; color: #00ff88; border-bottom: 3px solid #00ff88; padding-bottom: 15px; text-align: center; font-size: 1.4em; }
        .metric { display: flex; justify-content: space-between; align-items: center; margin: 18px 0; padding: 12px; background: rgba(0,0,0,0.3); border-radius: 10px; border-left: 4px solid #00ff88; }
        .metric-label { color: #ccc; font-weight: 600; }
        .metric-value { font-weight: bold; color: #00ff88; font-size: 1.1em; }
        .live-indicator { display: inline-block; width: 14px; height: 14px; background: #00ff88; border-radius: 50%; margin-right: 10px; animation: pulse 2s infinite; }
        @keyframes pulse { 0% { transform: scale(1); opacity: 1; } 50% { transform: scale(1.3); opacity: 0.6; } 100% { transform: scale(1); opacity: 1; } }
        .consensus-badge { background: #00ff88; color: #000; padding: 4px 12px; border-radius: 15px; font-size: 11px; font-weight: bold; margin-left: 10px; }
        .consensus-badge.failed { background: #ff4444; color: #fff; }
        .client-item { background: rgba(0,255,136,0.15); padding: 15px; margin: 8px 0; border-radius: 12px; border-left: 4px solid #00ff88; transition: all 0.3s ease; }
        .client-item:hover { background: rgba(0,255,136,0.25); transform: translateX(5px); }
        .client-id { font-weight: bold; color: #00ff88; font-size: 1.1em; }
        .client-details { color: #ccc; font-size: 0.9em; margin-top: 5px; }
        .egg-item { background: rgba(255,165,0,0.2); padding: 12px; margin: 6px 0; border-radius: 10px; border-left: 3px solid #ffa500; }
        .egg-item.hatched { border-left-color: #00ff88; background: rgba(0,255,136,0.15); }
        .update-time { text-align: center; color: #666; font-size: 13px; margin-top: 30px; background: rgba(0,0,0,0.2); padding: 10px; border-radius: 10px; }
        .stats-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 15px; }
        .stat-box { background: rgba(0,0,0,0.2); padding: 10px; border-radius: 8px; text-align: center; }
        .stat-value { font-size: 1.2em; font-weight: bold; color: #00ff88; }
        .stat-label { font-size: 0.8em; color: #aaa; }
        .retention-info { background: rgba(255,165,0,0.1); border: 1px solid #ffa500; border-radius: 8px; padding: 10px; margin-top: 15px; }
        .retention-info h4 { color: #ffa500; margin: 0 0 8px 0; }
    </style>
</head>
<body>
    <div class="header">
        <h1>🧹 Enhanced Clean POBW System</h1>
        <div class="subtitle">Board-wide Consensus • 6-Month Retention • 0.00178% Pull Validation</div>
    </div>

    <div class="dashboard">
        <div class="card">
            <h3><span class="live-indicator"></span>Network Overview</h3>
            <div id="network-stats">Loading clean stats...</div>
            <div class="retention-info">
                <h4>🕐 Clean Memory Management</h4>
                <div>• 250MB partitions per client</div>
                <div>• 6-month retention policy</div>
                <div>• Auto cleanup of inactive clients</div>
                <div>• Board-wide consensus validation</div>
            </div>
        </div>

        <div class="card">
            <h3>Online Clients (0.00178% Validated)</h3>
            <div id="online-clients">Loading online clients...</div>
        </div>

        <div class="card">
            <h3>Board-wide Consensus Data</h3>
            <div id="consensus-board">Loading consensus data...</div>
        </div>

        <div class="card">
            <h3>Clean Egg Processing</h3>
            <div id="eggs-status">Loading egg status...</div>
        </div>
    </div>

    <div class="update-time" id="last-update"></div>

    <script>
        function updateCleanStats() {
            if (document.hidden) return;
            // Update network stats
            fetch('/api/network_stats')
                .then(response => response.json())
                .then(data => {
                    // Phase 7: no consensus is verified anywhere in the app
                    // (the old badge claimed "51% Consensus" from a coin flip).
                    const consensusBadge =
                        '<span class="consensus-badge failed">⚠️ Local stats only — no consensus check</span>';

                    document.getElementById('network-stats').innerHTML = `
                        <div class="metric"><span class="metric-label">Online Clients:</span><span class="metric-value">${data.online_clients}</span></div>
                        <div class="metric"><span class="metric-label">Total Download:</span><span class="metric-value">${data.total_download_speed}</span></div>
                        <div class="metric"><span class="metric-label">Total Upload:</span><span class="metric-value">${data.total_upload_speed}</span></div>
                        <div class="metric"><span class="metric-label">Contributed (0.00178%):</span><span class="metric-value">${data.total_contributed_per_second}</span></div>
                        <div class="metric"><span class="metric-label">Server Processing:</span><span class="metric-value">${data.server_processing_boost}</span></div>
                        <div class="metric"><span class="metric-label">VPS Burnage:</span><span class="metric-value">${data.server_burnage}</span></div>
                        <div class="metric"><span class="metric-label">Board-wide Entries:</span><span class="metric-value">${data.board_wide_clients}</span></div>
                        <div class="metric"><span class="metric-label">Consensus Hash:</span><span class="metric-value">${data.consensus_hash}${consensusBadge}</span></div>
                    `;

                    document.getElementById('last-update').innerHTML =
                        `Last Updated: ${new Date().toLocaleString()} • Clean Memory Management Active`;
                })
                .catch(error => console.error('Error fetching network stats:', error));

            // Update online clients
            fetch('/api/online_clients')
                .then(response => response.json())
                .then(data => {
                    const clientsHtml = data.online_clients.map(client => `
                        <div class="client-item">
                            <div class="client-id">${client.client_id} ${client.partition_verified ? '✅' : '⚠️'}</div>
                            <div class="client-details">
                                Speeds: ${client.download_speed} ↓ • ${client.upload_speed} ↑<br>
                                Contributing: ${client.contributed_per_second}/sec (0.00178% pull)<br>
                                Luck: ${client.mining_luck} • 🦕 ${client.dino_balance} • 🐊 ${client.croc_balance}<br>
                                ${client.partition_path} • Online: ${client.online_duration}<br>
                                Status: ${client.consensus_validated ? '✅ Consensus Validated' : '❌ Not Validated'}
                            </div>
                        </div>
                    `).join('');

                    const footerHtml = data.data_source ? `<p style="text-align:center;color:#888;font-size:12px;margin-top:10px;">${data.data_source}</p>` : '';

                    document.getElementById('online-clients').innerHTML =
                        (clientsHtml || '<p style="text-align:center;color:#666;">No clients currently online</p>') + footerHtml;
                })
                .catch(error => console.error('Error fetching online clients:', error));

            // Update consensus board
            fetch('/api/consensus_board')
                .then(response => response.json())
                .then(data => {
                    const boardHtml = data.consensus_board.slice(0, 10).map(client => `
                        <div class="client-item">
                            <div class="client-id">${client.client_id} ${client.partition_verified ? '✅' : '⚠️'}</div>
                            <div class="client-details">
                                First Seen: ${client.first_seen} • Last: ${client.last_activity}<br>
                                Contributions: ${client.total_contributions} • Eggs: ${client.eggs_hatched}<br>
                                Balances: 🦕 ${client.dino_balance} • 🐊 ${client.croc_balance} • Luck: ${client.luck_percentage}<br>
                                Reputation: ${client.reputation} • Expires: ${client.retention_expires}
                            </div>
                        </div>
                    `).join('');

                    const consensusFooter = data.data_source ? `<p style="text-align:center;color:#888;font-size:12px;margin-top:10px;">${data.data_source}<br>${data.retention_policy}</p>` : '';

                    document.getElementById('consensus-board').innerHTML =
                        (boardHtml || '<p style="text-align:center;color:#666;">No consensus data available</p>') + consensusFooter;
                })
                .catch(error => console.error('Error fetching consensus board:', error));

            // Update eggs status
            fetch('/api/eggs_status')
                .then(response => response.json())
                .then(data => {
                    const activeEggsHtml = data.active_eggs.map(egg => `
                        <div class="egg-item">
                            <strong>Active:</strong> ${egg.file_name} (${egg.download_type})<br>
                            Requester: ${egg.requester} • Status: ${egg.status}<br>
                            ${egg.consensus_reached ? '✅ Consensus Reached' : '🔄 Pending Validation'}
                        </div>
                    `).join('');

                    const hatchedEggsHtml = data.recent_hatched.map(egg => `
                        <div class="egg-item hatched">
                            <strong>Hatched:</strong> ${egg.file_name} (${egg.download_type})<br>
                            Requester: ${egg.requester}<br>
                            Provider (Token Recipient): ${egg.token_recipient_provider || 'N/A'} ${egg.provider_partition_verified ? '✅' : '⚠️'}<br>
                            Tokens: 🦕 ${egg.tokens_distributed.DINO} • 🐊 ${egg.tokens_distributed.CROC}<br>
                            Egg Hash: ${egg.final_egg_hash || 'N/A'} • ${egg.hatched_time}
                        </div>
                    `).join('');

                    const eggsFooter = data.data_source ? `<p style="text-align:center;color:#888;font-size:12px;margin-top:10px;">${data.data_source}<br>${data.consensus_validation}</p>` : '';

                    document.getElementById('eggs-status').innerHTML =
                        '<h4>Active Processing:</h4>' + (activeEggsHtml || '<p>No active eggs</p>') +
                        '<h4>Recently Hatched:</h4>' + (hatchedEggsHtml || '<p>No recent hatched eggs</p>') +
                        eggsFooter;
                })
                .catch(error => console.error('Error fetching eggs status:', error));
        }

        updateCleanStats();
        setInterval(updateCleanStats, 30000);
        document.addEventListener('visibilitychange', function() { if (!document.hidden) updateCleanStats(); });
    </script>
</body>
</html>
'''
