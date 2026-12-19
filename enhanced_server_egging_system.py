#!/usr/bin/env python3
"""
Enhanced Server-Backed Egging System
Comprehensive server integration for egg distribution, luck calculations,
client ID to key mapping, and hash-based egg tracking
"""

import asyncio
import json
import time
import hashlib
import hmac
import random
import logging
import requests
import sqlite3
import threading
from datetime import datetime, timedelta
from gatorrent_common import STATE_HOME
from typing import Dict, List, Optional, Any, Tuple
from gatorrent_common import TripleBuffer
from dataclasses import dataclass, asdict
import uuid
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bounds (2026-12-12 waste audit). The :8080 server is normally absent
# (not started by Main.py), so every caller must share one reachability
# verdict instead of each paying its own timeout under the main lock,
# and pending distributions must drain or drop, never accumulate.
MAX_PENDING_DISTRIBUTIONS = 256
PENDING_DISTRIBUTION_TTL = 7 * 86400.0
MAX_LOADED_TRACKERS = 10000
MAX_LOADED_MAPPINGS = 10000
MAX_HASH_CHAIN = 16
MAX_RECIPIENTS = 1000
BREAKER_FAILURE_THRESHOLD = 3
BREAKER_OPEN_SECONDS = 300.0


@dataclass
class ClientKeyMapping:
    """Maps client IDs to their backing keys for anonymity"""
    client_id: str
    client_key_id: str
    public_hash: str
    validation_hash: str
    created_at: float
    last_updated: float
    server_validated: bool = False
    server_validation_timestamp: Optional[float] = None
    reputation_score: float = 1.0
    wallet_address: Optional[str] = None


@dataclass
class ServerEggDistribution:
    """Server-side egg distribution tracking"""
    distribution_id: str
    download_type: str  # 'torrent', 'url', 'playlist'
    download_url: str
    download_size_mb: float
    client_id: str
    client_key_id: str
    eggs_generated: int
    crocs_generated: int
    dinos_generated: int
    completion_timestamp: float
    luck_factor_applied: float
    recipients: List[Dict[str, Any]]  # List of {client_id, client_key_id, reward_type, amount}
    distribution_hash: str
    server_processed: bool = False
    green_egg_found: bool = False
    green_egg_gat_reward: float = 0.0
    green_egg_luck_used: float = 0.0


@dataclass
class HashEggTracker:
    """Hash-based egg tracking with validation chain"""
    egg_id: str
    egg_hash: str
    sender_client_id: str
    sender_key_id: str
    receiver_client_id: Optional[str]
    receiver_key_id: Optional[str]
    egg_type: str  # 'CROC', 'DINO', 'GREEN'
    gat_value: float
    creation_timestamp: float
    consumption_timestamp: Optional[float]
    download_source_url: str
    hash_chain: List[str]
    server_validated: bool = False
    last_sender_validated: bool = False
    is_green_egg: bool = False
    is_last_completion_egg: bool = False
    green_egg_luck_factor: float = 0.0


class EnhancedServerEggingSystem:
    """Main class for server-backed egging system"""

    def __init__(self, server_host: str = "localhost", server_port: int = 8080,
                 storage_path: str = None):
        self.server_host = server_host
        self.server_port = server_port
        self.server_url = f"http://{server_host}:{server_port}"

        # Storage setup
        # Single state home (was Path.cwd() -- forked state by launch dir).
        self.storage_path = (Path(storage_path) if storage_path
                             else STATE_HOME / "enhanced_egging_data")
        self.storage_path.mkdir(exist_ok=True)

        # Database setup
        self.db_path = self.storage_path / "enhanced_egging.db"
        self.init_database()

        # In-memory caches
        self.client_key_mappings: Dict[str, ClientKeyMapping] = {}
        self.hash_egg_trackers: Dict[str, HashEggTracker] = {}
        self.pending_distributions: Dict[str, ServerEggDistribution] = {}

        # Threading
        self.lock = threading.RLock()
        self.server_sync_thread = None
        self.sync_running = False

        # S5: triple buffer holding the latest immutable sparkles/luck
        # snapshot {client_id, sparkles, luck_percentage, ...}. A single
        # background fetch thread is the only writer (and the only place
        # that does sync HTTP for this data); readers take `latest`.
        # get_server_backed_sparkles_and_luck() never blocks on the network.
        self.sparkles_buffer = TripleBuffer()
        self._fetch_client_id = None
        self._fetch_thread = None
        self._fetch_stop = threading.Event()
        # D1(b), same rule as the heartbeat: the :8080 sparkles fetch fails
        # every 30 s while no server is present. Log the first failure once.
        self._sparkles_unreachable_logged = False
        # Shared localhost:8080 circuit breaker: all HTTP callers
        # (sparkles, luck, distribution send, mapping sync, siphon
        # allocation) consult/record the same reachability state.
        self._breaker_lock = threading.Lock()
        self._breaker_failures = 0
        self._breaker_open_until = 0.0
        self._pending_dropped = 0
        self.announcement_log = []

        # Load existing data
        self.load_data()

        logger.info(f"Enhanced Server Egging System initialized")
        logger.info(f"  Server: {self.server_url}")
        logger.info(f"  Client mappings: {len(self.client_key_mappings)}")
        logger.info(f"  Tracked eggs: {len(self.hash_egg_trackers)}")


    def init_database(self):
        """Initialize SQLite database for persistent storage"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # Client key mappings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS client_key_mappings (
                client_id TEXT PRIMARY KEY,
                client_key_id TEXT NOT NULL,
                public_hash TEXT NOT NULL,
                validation_hash TEXT NOT NULL,
                created_at REAL NOT NULL,
                last_updated REAL NOT NULL,
                server_validated INTEGER DEFAULT 0,
                server_validation_timestamp REAL,
                reputation_score REAL DEFAULT 1.0,
                wallet_address TEXT
            )
        """)

        # Hash egg trackers table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS hash_egg_trackers (
                egg_id TEXT PRIMARY KEY,
                egg_hash TEXT NOT NULL,
                sender_client_id TEXT NOT NULL,
                sender_key_id TEXT NOT NULL,
                receiver_client_id TEXT,
                receiver_key_id TEXT,
                egg_type TEXT NOT NULL,
                gat_value REAL NOT NULL,
                creation_timestamp REAL NOT NULL,
                consumption_timestamp REAL,
                download_source_url TEXT NOT NULL,
                hash_chain TEXT NOT NULL,
                server_validated INTEGER DEFAULT 0,
                last_sender_validated INTEGER DEFAULT 0,
                is_green_egg INTEGER DEFAULT 0,
                is_last_completion_egg INTEGER DEFAULT 0,
                green_egg_luck_factor REAL DEFAULT 0.0,
                FOREIGN KEY (sender_client_id) REFERENCES client_key_mappings (client_id),
                FOREIGN KEY (receiver_client_id) REFERENCES client_key_mappings (client_id)
            )
        """)

        # Server egg distributions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS server_egg_distributions (
                distribution_id TEXT PRIMARY KEY,
                download_type TEXT NOT NULL,
                download_url TEXT NOT NULL,
                download_size_mb REAL NOT NULL,
                client_id TEXT NOT NULL,
                client_key_id TEXT NOT NULL,
                eggs_generated INTEGER NOT NULL,
                crocs_generated INTEGER NOT NULL,
                dinos_generated INTEGER NOT NULL,
                completion_timestamp REAL NOT NULL,
                luck_factor_applied REAL NOT NULL,
                recipients TEXT NOT NULL,
                distribution_hash TEXT NOT NULL,
                server_processed INTEGER DEFAULT 0,
                green_egg_found INTEGER DEFAULT 0,
                green_egg_gat_reward REAL DEFAULT 0.0,
                green_egg_luck_used REAL DEFAULT 0.0,
                FOREIGN KEY (client_id) REFERENCES client_key_mappings (client_id)
            )
        """)

        # Add missing columns for existing databases
        try:
            cursor.execute("ALTER TABLE server_egg_distributions ADD COLUMN green_egg_found INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE server_egg_distributions ADD COLUMN green_egg_gat_reward REAL DEFAULT 0.0")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE server_egg_distributions ADD COLUMN green_egg_luck_used REAL DEFAULT 0.0")
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Add missing columns for hash_egg_trackers table
        try:
            cursor.execute("ALTER TABLE hash_egg_trackers ADD COLUMN is_green_egg INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE hash_egg_trackers ADD COLUMN is_last_completion_egg INTEGER DEFAULT 0")
        except sqlite3.OperationalError:
            pass  # Column already exists

        try:
            cursor.execute("ALTER TABLE hash_egg_trackers ADD COLUMN green_egg_luck_factor REAL DEFAULT 0.0")
        except sqlite3.OperationalError:
            pass  # Column already exists

        # Server sparkles and luck table (server-backed)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS server_sparkles_luck (
                client_id TEXT PRIMARY KEY,
                sparkles_balance REAL DEFAULT 0.0,
                luck_percentage REAL DEFAULT 0.0,
                total_contribution_weight REAL DEFAULT 0.0,
                eggs_won INTEGER DEFAULT 0,
                crocs_balance INTEGER DEFAULT 0,
                dinos_balance INTEGER DEFAULT 0,
                gat_balance REAL DEFAULT 0.0,
                last_server_sync REAL,
                server_validation_hash TEXT,
                FOREIGN KEY (client_id) REFERENCES client_key_mappings (client_id)
            )
        """)

        for ddl in (
            "CREATE INDEX IF NOT EXISTS idx_trackers_created "
            "ON hash_egg_trackers(creation_timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_trackers_sender_created "
            "ON hash_egg_trackers(sender_client_id, creation_timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_dist_pending "
            "ON server_egg_distributions(server_processed, "
            "completion_timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_dist_client "
            "ON server_egg_distributions(client_id, completion_timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_mappings_updated "
            "ON client_key_mappings(last_updated DESC)",
        ):
            cursor.execute(ddl)
        conn.commit()
        conn.close()
        logger.info("Enhanced egging database initialized")

    def load_data(self):
        """Load data from database into memory caches"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        # Load client key mappings
        cursor.execute("SELECT * FROM client_key_mappings "
                       "ORDER BY last_updated DESC LIMIT ?",
                       (MAX_LOADED_MAPPINGS,))
        for row in cursor.fetchall():
            mapping = ClientKeyMapping(
                client_id=row['client_id'],
                client_key_id=row['client_key_id'],
                public_hash=row['public_hash'],
                validation_hash=row['validation_hash'],
                created_at=row['created_at'],
                last_updated=row['last_updated'],
                server_validated=bool(row['server_validated']),
                server_validation_timestamp=row['server_validation_timestamp'],
                reputation_score=row['reputation_score'],
                wallet_address=row['wallet_address']
            )
            self.client_key_mappings[row['client_id']] = mapping

        # Load hash egg trackers
        cursor.execute("SELECT * FROM hash_egg_trackers "
                       "ORDER BY creation_timestamp DESC LIMIT ?",
                       (MAX_LOADED_TRACKERS,))
        for row in cursor.fetchall():
            tracker = HashEggTracker(
                egg_id=row['egg_id'],
                egg_hash=row['egg_hash'],
                sender_client_id=row['sender_client_id'],
                sender_key_id=row['sender_key_id'],
                receiver_client_id=row['receiver_client_id'],
                receiver_key_id=row['receiver_key_id'],
                egg_type=row['egg_type'],
                gat_value=row['gat_value'],
                creation_timestamp=row['creation_timestamp'],
                consumption_timestamp=row['consumption_timestamp'],
                download_source_url=row['download_source_url'],
                hash_chain=list(json.loads(row['hash_chain']) or [])[-MAX_HASH_CHAIN:],
                server_validated=bool(row['server_validated']),
                last_sender_validated=bool(row['last_sender_validated']),
                is_green_egg=bool(row['is_green_egg']),
                is_last_completion_egg=bool(row['is_last_completion_egg']),
                green_egg_luck_factor=row['green_egg_luck_factor']
            )
            self.hash_egg_trackers[row['egg_id']] = tracker

        # Reload unprocessed distributions, bounded: pending used to
        # be memory-only and never drained, so it only ever grew.
        cursor.execute(
            "SELECT * FROM server_egg_distributions "
            "WHERE server_processed = 0 "
            "ORDER BY completion_timestamp DESC LIMIT ?",
            (MAX_PENDING_DISTRIBUTIONS,))
        for row in cursor.fetchall():
            try:
                recipients = json.loads(row['recipients']) or []
            except Exception:
                recipients = []
            dist = ServerEggDistribution(
                distribution_id=row['distribution_id'],
                download_type=row['download_type'],
                download_url=row['download_url'],
                download_size_mb=row['download_size_mb'],
                client_id=row['client_id'],
                client_key_id=row['client_key_id'],
                eggs_generated=row['eggs_generated'],
                crocs_generated=row['crocs_generated'],
                dinos_generated=row['dinos_generated'],
                completion_timestamp=row['completion_timestamp'],
                luck_factor_applied=row['luck_factor_applied'],
                recipients=list(recipients)[:MAX_RECIPIENTS],
                distribution_hash=row['distribution_hash'],
                server_processed=bool(row['server_processed']),
                green_egg_found=bool(row['green_egg_found']),
                green_egg_gat_reward=row['green_egg_gat_reward'],
                green_egg_luck_used=row['green_egg_luck_used'],
            )
            self.pending_distributions[dist.distribution_id] = dist
        self._prune_pending_locked()

        conn.close()
        logger.info(f"Loaded {len(self.client_key_mappings)} client mappings and {len(self.hash_egg_trackers)} egg trackers")

    # -- shared :8080 reachability (circuit breaker) --------------------
    def _http(self, method, url, **kwargs):
        """One gated HTTP call. Returns the response, or None when the
        breaker is open (server known-unreachable; no timeout paid).
        Connection errors re-raise so callers keep their logging, and
        count toward opening the breaker. Any HTTP response proves
        reachability and closes it."""
        with self._breaker_lock:
            if time.time() < self._breaker_open_until:
                return None
        try:
            response = getattr(requests, method)(url, **kwargs)
        except Exception:
            with self._breaker_lock:
                self._breaker_failures += 1
                if (self._breaker_failures >= BREAKER_FAILURE_THRESHOLD
                        and time.time() >= self._breaker_open_until):
                    self._breaker_open_until = (
                        time.time() + BREAKER_OPEN_SECONDS)
                    logger.warning(
                        f"Server {self.server_url} unreachable; circuit "
                        f"open {BREAKER_OPEN_SECONDS:.0f}s, HTTP calls "
                        f"skipped until then")
            raise
        with self._breaker_lock:
            self._breaker_failures = 0
            self._breaker_open_until = 0.0
        return response

    def server_reachable(self) -> bool:
        with self._breaker_lock:
            return time.time() >= self._breaker_open_until

    # -- bounded pending distributions ----------------------------------
    def _prune_pending_locked(self):
        """Drop expired, then oldest beyond cap. Caller holds lock
        (or is in __init__/load). DB rows stay; only the in-memory
        retry queue is bounded."""
        now = time.time()
        expired = [k for k, d in self.pending_distributions.items()
                   if now - d.completion_timestamp
                   > PENDING_DISTRIBUTION_TTL]
        for k in expired:
            del self.pending_distributions[k]
        excess = len(self.pending_distributions) - MAX_PENDING_DISTRIBUTIONS
        if excess > 0:
            oldest = sorted(self.pending_distributions.values(),
                            key=lambda d: d.completion_timestamp)[:excess]
            for d in oldest:
                del self.pending_distributions[d.distribution_id]
            expired.extend(d.distribution_id for d in oldest)
        if expired:
            self._pending_dropped += len(expired)
            # Log first drop, then every 100th: a full queue with a
            # dead server must not log per completion.
            if self._pending_dropped > len(expired) and \
                    self._pending_dropped % 100 >= len(expired):
                return
            logger.warning(
                f"Dropped {len(expired)} pending distributions "
                f"(expired/over cap; total dropped "
                f"{self._pending_dropped}, DB rows retained)")

    def _remember_pending_locked(self, distribution):
        self.pending_distributions[distribution.distribution_id] = distribution
        self._prune_pending_locked()

    def _remember_tracker_locked(self, tracker):
        self.hash_egg_trackers[tracker.egg_id] = tracker
        while len(self.hash_egg_trackers) > MAX_LOADED_TRACKERS:
            oldest = min(self.hash_egg_trackers.values(),
                         key=lambda t: t.creation_timestamp)
            del self.hash_egg_trackers[oldest.egg_id]

    def drain_pending_distributions(self, limit: int = 16) -> int:
        """Send up to `limit` pending distributions, HTTP outside the
        main lock. Stops at the first failure (server down / breaker
        open) so a dead server costs at most one gated call. Sent
        entries are removed; the rest stay bounded by cap/TTL."""
        with self.lock:
            self._prune_pending_locked()
            batch = list(self.pending_distributions.values())[:max(0, limit)]
        sent = 0
        for distribution in batch:
            if not self._send_distribution_to_server(distribution):
                break
            with self.lock:
                self.pending_distributions.pop(
                    distribution.distribution_id, None)
            sent += 1
        return sent

    def register_client_key_mapping(self, client_id: str, client_key_id: str) -> ClientKeyMapping:
        """Register or update client ID to key mapping"""
        with self.lock:
            timestamp = time.time()

            # Generate validation hashes
            public_data = f"{client_id}:{client_key_id}:{timestamp}"
            public_hash = hashlib.sha256(public_data.encode()).hexdigest()

            validation_data = f"{public_data}:{random.randint(1000000, 9999999)}"
            validation_hash = hashlib.sha512(validation_data.encode()).hexdigest()

            mapping = ClientKeyMapping(
                client_id=client_id,
                client_key_id=client_key_id,
                public_hash=public_hash,
                validation_hash=validation_hash,
                created_at=timestamp,
                last_updated=timestamp
            )

            self.client_key_mappings[client_id] = mapping
            self._save_client_mapping(mapping)

        # Notify server of new mapping: HTTP outside the main lock.
        if self._sync_client_mapping_to_server(mapping):
            with self.lock:
                if self.client_key_mappings.get(client_id) is mapping:
                    mapping.server_validated = True
                    mapping.server_validation_timestamp = time.time()
                    self._save_client_mapping(mapping)

        logger.info(f"Registered client key mapping: {client_id} -> {client_key_id}")
        return mapping

    def update_client_id(self, old_client_id: str, new_client_id: str) -> bool:
        """Update client ID while maintaining key backing"""
        with self.lock:
            if old_client_id not in self.client_key_mappings:
                logger.error(f"Cannot update client ID: {old_client_id} not found")
                return False

            old_mapping = self.client_key_mappings[old_client_id]

            # Create new mapping with same key but new client ID
            new_mapping = ClientKeyMapping(
                client_id=new_client_id,
                client_key_id=old_mapping.client_key_id,
                public_hash=old_mapping.public_hash,
                validation_hash=old_mapping.validation_hash,
                created_at=old_mapping.created_at,
                last_updated=time.time(),
                server_validated=False,  # Needs re-validation
                wallet_address=old_mapping.wallet_address,
                reputation_score=old_mapping.reputation_score
            )

            # Update mappings
            del self.client_key_mappings[old_client_id]
            self.client_key_mappings[new_client_id] = new_mapping

            # Update database
            self._delete_client_mapping(old_client_id)
            self._save_client_mapping(new_mapping)

        # Notify server of ID change: HTTP outside the main lock.
        self._sync_client_id_change_to_server(old_client_id, new_client_id, new_mapping)

        logger.info(f"Updated client ID: {old_client_id} -> {new_client_id} (key: {new_mapping.client_key_id})")
        return True

    def create_hash_egg_for_download(self, client_id: str, download_url: str,
                                   download_type: str, size_mb: float) -> Optional[HashEggTracker]:
        """Create hash-tracked egg for download completion"""
        with self.lock:
            if client_id not in self.client_key_mappings:
                logger.error(f"Cannot create egg: client {client_id} not mapped to key")
                return None

            mapping = self.client_key_mappings[client_id]
            egg_id = str(uuid.uuid4())
            timestamp = time.time()

            # Determine egg type and GAT value based on download
            if download_type == 'url' and size_mb < 100:
                egg_type = 'CROC'
                gat_value = 2.0
            elif download_type == 'playlist':
                egg_type = 'DINO'
                gat_value = 5.0
            else:
                egg_type = 'CROC'
                gat_value = 3.0

            # Create egg hash
            egg_data = f"{egg_id}:{client_id}:{mapping.client_key_id}:{egg_type}:{gat_value}:{timestamp}"
            egg_hash = hashlib.sha256(egg_data.encode()).hexdigest()

            tracker = HashEggTracker(
                egg_id=egg_id,
                egg_hash=egg_hash,
                sender_client_id=client_id,
                sender_key_id=mapping.client_key_id,
                egg_type=egg_type,
                gat_value=gat_value,
                creation_timestamp=timestamp,
                download_source_url=download_url,
                hash_chain=[egg_hash]
            )

            self._remember_tracker_locked(tracker)
            self._save_hash_egg_tracker(tracker)

            logger.info(f"Created {egg_type} egg {egg_id} for download: {download_url}")
            return tracker

    def create_green_egg_tracker(self, client_id: str, download_url: str,
                               download_type: str, gat_reward: float,
                               luck_factor: float, timestamp: float) -> HashEggTracker:
        """Create a special green egg tracker for last completion egg with GAT reward"""
        with self.lock:
            if client_id not in self.client_key_mappings:
                logger.error(f"Cannot create green egg: client {client_id} not mapped to key")
                return None

            mapping = self.client_key_mappings[client_id]
            egg_id = str(uuid.uuid4())

            # Create green egg hash with special green egg data
            egg_data = f"GREEN:{egg_id}:{client_id}:{mapping.client_key_id}:{gat_reward}:{luck_factor}:{timestamp}"
            egg_hash = hashlib.sha256(egg_data.encode()).hexdigest()

            # Create special green egg tracker
            tracker = HashEggTracker(
                egg_id=egg_id,
                egg_hash=egg_hash,
                sender_client_id=client_id,
                sender_key_id=mapping.client_key_id,
                receiver_client_id=None,
                receiver_key_id=None,
                egg_type='GREEN',
                gat_value=gat_reward,
                creation_timestamp=timestamp,
                consumption_timestamp=None,
                download_source_url=download_url,
                hash_chain=[egg_hash],
                is_green_egg=True,
                is_last_completion_egg=True,
                green_egg_luck_factor=luck_factor
            )

            self._remember_tracker_locked(tracker)
            self._save_hash_egg_tracker(tracker)

            logger.info(f"🟢 Created GREEN egg {egg_id} with {gat_reward:.2f} GAT reward for: {download_url}")

            # Announce green egg creation to all clients
            self._announce_green_egg_creation(client_id, gat_reward, download_url)

            return tracker

    def process_download_completion_with_server_distribution(self, client_id: str,
                                                           download_url: str, download_type: str,
                                                           size_mb: float) -> Optional[ServerEggDistribution]:
        """Process download completion with server-based egg distribution"""
        with self.lock:
            if client_id not in self.client_key_mappings:
                logger.error(f"Cannot process completion: client {client_id} not mapped")
                return None
        # Luck factor HTTP outside the main lock (breaker-gated).
        luck_factor = self._get_client_luck_factor_from_server(client_id)
        with self.lock:
            if client_id not in self.client_key_mappings:
                logger.error(f"Cannot process completion: client {client_id} not mapped")
                return None

            mapping = self.client_key_mappings[client_id]
            distribution_id = str(uuid.uuid4())
            timestamp = time.time()

            # Calculate eggs based on size, type, and luck
            base_eggs = max(1, int(size_mb / 50.0))  # 1 egg per 50MB

            # PROPER REWARD DISTRIBUTION:
            # - Torrent downloads award DINOs to egg sender
            # - URL downloads award CROCs to egg sender
            # - Playlist downloads can be either torrents or URLs, check source
            base_crocs = 0
            base_dinos = 0

            if download_type == 'torrent':
                base_dinos = max(1, int(size_mb / 100.0))  # 1 DINO per 100MB for torrents
            elif download_type == 'url':
                base_crocs = max(1, int(size_mb / 75.0))   # 1 CROC per 75MB for URLs
            elif download_type == 'playlist':
                # For playlists, award both types based on content
                # Check if download_url contains torrent indicators
                is_torrent_playlist = ('magnet:' in download_url.lower() or
                                     '.torrent' in download_url.lower() or
                                     'btih:' in download_url.lower())
                if is_torrent_playlist:
                    base_dinos = max(1, int(size_mb / 100.0))  # Torrent playlist
                else:
                    base_crocs = max(1, int(size_mb / 75.0))   # URL playlist

            # Apply luck factor
            eggs_generated = int(base_eggs * luck_factor)
            crocs_generated = int(base_crocs * luck_factor)
            dinos_generated = int(base_dinos * luck_factor)

            # GREEN EGG PROCESSING - Only the last egg can be green and grant GAT
            green_egg_found = False
            green_egg_gat_reward = 0.0
            green_egg_luck_used = 0.0

            # Check for green egg based on 38% luck factor
            if eggs_generated > 0:  # Only if we have eggs
                # Use 38% of accumulated luck for green egg chance
                green_egg_chance = luck_factor * 0.38  # 38% of luck factor
                green_egg_luck_used = green_egg_chance

                # Random roll for green egg (use hash-backed randomness)
                roll_data = f"{client_id}:{timestamp}:{distribution_id}:green_roll"
                roll_hash = hashlib.sha256(roll_data.encode()).hexdigest()
                roll_value = int(roll_hash[:8], 16) / 0xFFFFFFFF  # Convert to 0-1

                if roll_value <= green_egg_chance:
                    green_egg_found = True
                    # Calculate GAT reward based on download size and luck
                    base_gat = max(1.0, size_mb / 25.0)  # 1 GAT per 25MB, minimum 1 GAT
                    green_egg_gat_reward = base_gat * (1.0 + luck_factor)  # Luck bonus on GAT

                    logger.info(f"🟢 GREEN EGG FOUND! Client {client_id} rolled {roll_value:.4f} vs {green_egg_chance:.4f} chance")
                    logger.info(f"🟢 GAT Reward: {green_egg_gat_reward:.2f} GAT tokens")

                    # Create special green egg tracker for the last completion egg
                    green_egg_tracker = self.create_green_egg_tracker(
                        client_id, download_url, download_type, green_egg_gat_reward,
                        green_egg_luck_used, timestamp
                    )

            # Create distribution hash
            dist_data = f"{distribution_id}:{client_id}:{download_url}:{timestamp}:{eggs_generated}:{crocs_generated}:{dinos_generated}:{green_egg_found}:{green_egg_gat_reward}"
            distribution_hash = hashlib.sha256(dist_data.encode()).hexdigest()

            distribution = ServerEggDistribution(
                distribution_id=distribution_id,
                download_type=download_type,
                download_url=download_url,
                download_size_mb=size_mb,
                client_id=client_id,
                client_key_id=mapping.client_key_id,
                eggs_generated=eggs_generated,
                crocs_generated=crocs_generated,
                dinos_generated=dinos_generated,
                completion_timestamp=timestamp,
                luck_factor_applied=luck_factor,
                recipients=[],  # Will be populated by server
                distribution_hash=distribution_hash,
                green_egg_found=green_egg_found,
                green_egg_gat_reward=green_egg_gat_reward,
                green_egg_luck_used=green_egg_luck_used
            )

            self._remember_pending_locked(distribution)
            self._save_server_distribution(distribution)

            # Announce the reward distribution
            self.announce_reward_distribution(client_id, distribution)

            logger.info(f"Created server egg distribution {distribution_id}: {eggs_generated} eggs, {crocs_generated} CROCs, {dinos_generated} DINOs")
            if green_egg_found:
                logger.info(f"🟢 GREEN EGG bonus: {green_egg_gat_reward:.2f} GAT tokens")

        # Drain pending (including this one) outside the lock; a dead
        # server costs one breaker-gated call, then silence.
        try:
            self.drain_pending_distributions(limit=4)
        except Exception as e:
            logger.warning(f"Pending distribution drain failed: {e}")
        return distribution

    def start_sparkles_fetch(self, client_id: str, interval: float = 300.0):
        """Start (or retarget) the background sparkles/luck fetch thread (S5).

        The fetch thread owns all sync HTTP for this data. Call once the
        app client ID is known; safe to call again to switch clients.
        """
        self._fetch_client_id = client_id
        self._fetch_interval = interval
        if self._fetch_thread is not None and self._fetch_thread.is_alive():
            return
        self._fetch_stop.clear()
        self._fetch_thread = threading.Thread(
            target=self._sparkles_fetch_loop, name="server-egging-fetch", daemon=True
        )
        self._fetch_thread.start()

    def stop_sparkles_fetch(self):
        """Stop the background sparkles/luck fetch thread."""
        self._fetch_stop.set()
        if self._fetch_thread is not None:
            self._fetch_thread.join(timeout=5)
            self._fetch_thread = None

    def _sparkles_fetch_loop(self):
        """Fetch once, then refresh rarely; failures back off.

        No heartbeat: success waits at least five minutes, failure
        doubles from one minute to a thirty-minute cap. Local snapshot
        remains available between fetches.
        """
        backoff = 60.0
        while not self._fetch_stop.is_set():
            client_id = self._fetch_client_id
            wait = max(300.0, getattr(self, '_fetch_interval', 300.0))
            if client_id:
                snapshot = self._fetch_sparkles_from_server(client_id)
                if snapshot is None:
                    snapshot = self._get_local_sparkles_luck(client_id)
                    wait = backoff
                    backoff = min(1800.0, backoff * 2)
                else:
                    backoff = 60.0
                snapshot = dict(snapshot)
                snapshot['client_id'] = client_id
                self.sparkles_buffer.publish(snapshot)
            self._fetch_stop.wait(wait)

    def _fetch_sparkles_from_server(self, client_id: str) -> Optional[Dict[str, Any]]:
        """One sync fetch from the server (fetch thread only -- never the UI thread)."""
        try:
            response = self._http(
                "get",
                f"{self.server_url}/api/client/{client_id}/sparkles-luck",
                timeout=5
            )
            if response is not None and response.status_code == 200:
                server_data = response.json()
                if self._sparkles_unreachable_logged:
                    logger.info("Server sparkles/luck fetch recovered")
                    self._sparkles_unreachable_logged = False
                self._update_local_sparkles_luck(client_id, server_data)
                return {
                    'available': True,
                    'sparkles': server_data.get('sparkles_balance', 0.0),
                    'luck_percentage': server_data.get('luck_percentage', 0.0),
                    'eggs_won': server_data.get('eggs_won', 0),
                    'crocs_balance': server_data.get('crocs_balance', 0),
                    'dinos_balance': server_data.get('dinos_balance', 0),
                    'gat_balance': server_data.get('gat_balance', 0.0),
                    'server_synced': True,
                    'last_sync': server_data.get('last_server_sync'),
                    'total_contribution_weight': server_data.get('total_contribution_weight', 0.0)
                }
        except Exception as e:
            if not self._sparkles_unreachable_logged:
                logger.warning(f"Failed to get server sparkles/luck data: {e} (further failures will be silent)")
                self._sparkles_unreachable_logged = True
        return None

    def get_server_backed_sparkles_and_luck(self, client_id: str) -> Dict[str, Any]:
        """Get server-validated sparkles and luck information (S5).

        Returns the latest snapshot from the background fetch thread when
        one exists for this client; otherwise the local fallback. This
        method never blocks on the network.
        """
        snapshot = self.sparkles_buffer.snapshot()
        if snapshot is not None and snapshot.get('client_id') == client_id:
            return snapshot
        return self._get_local_sparkles_luck(client_id)

    def update_progress_with_egging_status(self, client_id: str, progress: float,
                                         base_status: str) -> str:
        """Update progress status with egging information"""
        try:
            # Get current egging status
            sparkles_info = self.get_server_backed_sparkles_and_luck(client_id)

            if sparkles_info.get('available'):
                sparkles = sparkles_info.get('sparkles', 0.0)
                crocs = sparkles_info.get('crocs_balance', 0)
                dinos = sparkles_info.get('dinos_balance', 0)
                luck = sparkles_info.get('luck_percentage', 0.0)

                egging_status = f"✨ {int(sparkles)} sparkles | 🐊 {crocs} CROCs | 🦕 {dinos} DINOs | 🍀 {luck:.2f}% luck"

                # Combine with base status
                if base_status and base_status != "downloading":
                    return f"{base_status} | {egging_status}"
                else:
                    return egging_status

        except Exception as e:
            logger.error(f"Failed to update progress with egging status: {e}")

        return base_status

    def _get_client_luck_factor_from_server(self, client_id: str) -> float:
        """Get luck factor from server for calculations"""
        try:
            response = self._http(
                "get",
                f"{self.server_url}/api/client/{client_id}/luck-factor",
                timeout=3
            )

            if response is not None and response.status_code == 200:
                data = response.json()
                return data.get('luck_factor', 1.0)

        except Exception as e:
            logger.warning(f"Failed to get luck factor from server: {e}")

        return 1.0  # Default no luck bonus

    def _send_distribution_to_server(self, distribution: ServerEggDistribution) -> bool:
        """Send distribution to server; True only if server processed it."""
        try:
            payload = {
                'distribution_id': distribution.distribution_id,
                'client_id': distribution.client_id,
                'client_key_id': distribution.client_key_id,
                'download_type': distribution.download_type,
                'download_url': distribution.download_url,
                'download_size_mb': distribution.download_size_mb,
                'eggs_generated': distribution.eggs_generated,
                'crocs_generated': distribution.crocs_generated,
                'dinos_generated': distribution.dinos_generated,
                'completion_timestamp': distribution.completion_timestamp,
                'distribution_hash': distribution.distribution_hash
            }

            response = self._http(
                "post",
                f"{self.server_url}/api/egging/distribute",
                json=payload,
                timeout=10
            )

            if response is None:
                return False  # breaker open; stays pending, bounded
            if response.status_code == 200:
                result = response.json()
                distribution.recipients = list(
                    result.get('recipients', []) or [])[:MAX_RECIPIENTS]
                distribution.server_processed = True
                self._save_server_distribution(distribution)
                logger.info(f"Distribution {distribution.distribution_id} processed by server")
                return True
            logger.error(f"Server distribution failed: {response.status_code}")
            return False

        except Exception as e:
            logger.error(f"Failed to send distribution to server: {e}")
            return False

    def _sync_client_mapping_to_server(self, mapping: ClientKeyMapping):
        """Sync client key mapping to server"""
        try:
            payload = {
                'client_id': mapping.client_id,
                'client_key_id': mapping.client_key_id,
                'public_hash': mapping.public_hash,
                'validation_hash': mapping.validation_hash,
                'wallet_address': mapping.wallet_address
            }

            response = self._http(
                "post",
                f"{self.server_url}/api/client/register-mapping",
                json=payload,
                timeout=5
            )

            if response is not None and response.status_code == 200:
                logger.info(f"Client mapping synced to server: {mapping.client_id}")
                return True

        except Exception as e:
            logger.warning(f"Failed to sync client mapping to server: {e}")
        return False

    def _sync_client_id_change_to_server(self, old_client_id: str, new_client_id: str,
                                       mapping: ClientKeyMapping):
        """Notify server of client ID change"""
        try:
            payload = {
                'old_client_id': old_client_id,
                'new_client_id': new_client_id,
                'client_key_id': mapping.client_key_id,
                'validation_hash': mapping.validation_hash
            }

            response = self._http(
                "post",
                f"{self.server_url}/api/client/update-id",
                json=payload,
                timeout=5
            )

            if response is not None and response.status_code == 200:
                logger.info(f"Client ID change synced to server: {old_client_id} -> {new_client_id}")
                return True

        except Exception as e:
            logger.warning(f"Failed to sync client ID change to server: {e}")
        return False

    def _save_client_mapping(self, mapping: ClientKeyMapping):
        """Save client mapping to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO client_key_mappings
            (client_id, client_key_id, public_hash, validation_hash, created_at,
             last_updated, server_validated, server_validation_timestamp,
             reputation_score, wallet_address)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            mapping.client_id, mapping.client_key_id, mapping.public_hash,
            mapping.validation_hash, mapping.created_at, mapping.last_updated,
            int(mapping.server_validated), mapping.server_validation_timestamp,
            mapping.reputation_score, mapping.wallet_address
        ))

        conn.commit()
        conn.close()

    def _delete_client_mapping(self, client_id: str):
        """Delete client mapping from database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM client_key_mappings WHERE client_id = ?", (client_id,))
        conn.commit()
        conn.close()

    def _save_hash_egg_tracker(self, tracker: HashEggTracker):
        """Save hash egg tracker to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO hash_egg_trackers
            (egg_id, egg_hash, sender_client_id, sender_key_id, receiver_client_id,
             receiver_key_id, egg_type, gat_value, creation_timestamp, consumption_timestamp,
             download_source_url, hash_chain, server_validated, last_sender_validated,
             is_green_egg, is_last_completion_egg, green_egg_luck_factor)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            tracker.egg_id, tracker.egg_hash, tracker.sender_client_id, tracker.sender_key_id,
            tracker.receiver_client_id, tracker.receiver_key_id, tracker.egg_type,
            tracker.gat_value, tracker.creation_timestamp, tracker.consumption_timestamp,
            tracker.download_source_url, json.dumps(tracker.hash_chain),
            int(tracker.server_validated), int(tracker.last_sender_validated),
            int(tracker.is_green_egg), int(tracker.is_last_completion_egg), tracker.green_egg_luck_factor
        ))

        conn.commit()
        conn.close()

    def _save_server_distribution(self, distribution: ServerEggDistribution):
        """Save server distribution to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO server_egg_distributions
            (distribution_id, download_type, download_url, download_size_mb,
             client_id, client_key_id, eggs_generated, crocs_generated, dinos_generated,
             completion_timestamp, luck_factor_applied, recipients, distribution_hash,
             server_processed, green_egg_found, green_egg_gat_reward, green_egg_luck_used)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            distribution.distribution_id, distribution.download_type, distribution.download_url,
            distribution.download_size_mb, distribution.client_id, distribution.client_key_id,
            distribution.eggs_generated, distribution.crocs_generated, distribution.dinos_generated,
            distribution.completion_timestamp, distribution.luck_factor_applied,
            json.dumps(distribution.recipients), distribution.distribution_hash,
            int(distribution.server_processed), int(distribution.green_egg_found),
            distribution.green_egg_gat_reward, distribution.green_egg_luck_used
        ))

        conn.commit()
        conn.close()

    def _get_local_sparkles_luck(self, client_id: str) -> Dict[str, Any]:
        """Get local sparkles and luck data as fallback"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM server_sparkles_luck WHERE client_id = ?", (client_id,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return {
                'available': True,
                'sparkles': row['sparkles_balance'],
                'luck_percentage': row['luck_percentage'],
                'eggs_won': row['eggs_won'],
                'crocs_balance': row['crocs_balance'],
                'dinos_balance': row['dinos_balance'],
                'gat_balance': row['gat_balance'],
                'server_synced': False,
                'last_sync': row['last_server_sync'],
                'total_contribution_weight': row['total_contribution_weight']
            }

        return {
            'available': False,
            'sparkles': 0.0,
            'luck_percentage': 0.0,
            'eggs_won': 0,
            'server_synced': False
        }

    def _update_local_sparkles_luck(self, client_id: str, server_data: Dict[str, Any]):
        """Update local cache with server data"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO server_sparkles_luck
            (client_id, sparkles_balance, luck_percentage, total_contribution_weight,
             eggs_won, crocs_balance, dinos_balance, gat_balance, last_server_sync,
             server_validation_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            client_id,
            server_data.get('sparkles_balance', 0.0),
            server_data.get('luck_percentage', 0.0),
            server_data.get('total_contribution_weight', 0.0),
            server_data.get('eggs_won', 0),
            server_data.get('crocs_balance', 0),
            server_data.get('dinos_balance', 0),
            server_data.get('gat_balance', 0.0),
            time.time(),
            server_data.get('validation_hash', '')
        ))

        conn.commit()
        conn.close()

    def _announce_green_egg_creation(self, client_id: str, gat_reward: float, download_url: str):
        """Announce green egg creation to the network"""
        try:
            announcement = {
                'type': 'green_egg_created',
                'timestamp': time.time(),
                'client_id': client_id[:8] + '...' + client_id[-8:] if len(client_id) > 20 else client_id,
                'gat_reward': gat_reward,
                'download_url': download_url[:50] + '...' if len(download_url) > 50 else download_url,
                'message': f"🟢 GREEN EGG HATCHED! Client {client_id[:12]}... earned {gat_reward:.2f} GAT tokens!"
            }

            self.announcement_log.append(announcement)
            del self.announcement_log[:-500]  # bounded history: newest 500 kept
            logger.info(f"[GREEN_EGG_ANNOUNCEMENT] {announcement['message']}")

            # Keep only last 50 announcements
            if len(self.announcement_log) > 50:
                self.announcement_log = self.announcement_log[-50:]

        except Exception as e:
            logger.error(f"Error announcing green egg creation: {e}")

    def request_siphoned_egg_allocation(self, client_id: str, download_url: str,
                                       download_type: str, size_mb: float) -> Optional[Dict[str, Any]]:
        """Request siphoned eggs from server for download completion"""
        try:
            # Request server to allocate siphoned eggs for this completion
            response = self._http(
                "post",
                f"{self.server_url}/api/egg/request_siphoned_allocation",
                json={
                    'client_id': client_id,
                    'download_url': download_url,
                    'download_type': download_type,
                    'download_size_mb': size_mb,
                    'timestamp': time.time()
                },
                timeout=10
            )

            if response is not None and response.status_code == 200:
                allocation = response.json()
                logger.info(f"[SIPHONED_EGGS] Server allocated {allocation.get('siphoned_eggs_used', 0)} eggs for {download_type} completion")
                return allocation
            elif response is not None:
                logger.warning(f"[SIPHONED_EGGS] Server rejected allocation request: {response.status_code}")

        except Exception as e:
            logger.error(f"[SIPHONED_EGGS] Failed to request siphoned egg allocation: {e}")

        return None

    def track_siphoned_egg_provider(self, egg_hash: str, provider_client_id: str,
                                   download_completion_data: Dict[str, Any]):
        """Track which client provided the siphoned egg that completed a download"""
        with self.lock:
            try:
                # Get sender and receiver key IDs
                sender_key_id = 'unknown'
                if provider_client_id in self.client_key_mappings:
                    sender_key_id = self.client_key_mappings[provider_client_id].client_key_id

                receiver_key_id = 'unknown'
                if download_completion_data['client_id'] in self.client_key_mappings:
                    receiver_key_id = self.client_key_mappings[download_completion_data['client_id']].client_key_id

                # Create or update hash egg tracker for siphoned completion
                tracker = HashEggTracker(
                    egg_id=str(uuid.uuid4()),
                    egg_hash=egg_hash,
                    sender_client_id=provider_client_id,  # The client who provided the siphoned egg
                    sender_key_id=sender_key_id,
                    receiver_client_id=download_completion_data['client_id'],  # The client completing the download
                    receiver_key_id=receiver_key_id,
                    egg_type='SIPHONED_COMPLETION',
                    gat_value=0.0,  # Siphoned eggs don't have GAT value directly
                    creation_timestamp=time.time(),
                    consumption_timestamp=time.time(),
                    download_source_url=download_completion_data['download_url'],
                    hash_chain=[egg_hash],
                    is_last_completion_egg=True,
                    server_validated=True
                )

                self._remember_tracker_locked(tracker)
                self._save_hash_egg_tracker(tracker)

                logger.info(f"[SIPHONED_TRACKING] Tracked completion egg {egg_hash[:16]}... from provider {provider_client_id[:12]}...")

                return tracker

            except Exception as e:
                logger.error(f"[SIPHONED_TRACKING] Failed to track siphoned egg provider: {e}")

        return None

    def award_tokens_to_siphon_egg_provider(self, egg_hash: str, provider_client_id: str,
                                          download_type: str, size_mb: float,
                                          completion_distribution: ServerEggDistribution):
        """Award DINO/CROC tokens to the client whose siphoned egg completed the download"""
        with self.lock:
            try:
                # Determine reward type based on download type
                if download_type == 'torrent':
                    reward_type = 'DINO'
                    reward_amount = max(1, int(size_mb / 100.0))  # 1 DINO per 100MB
                elif download_type == 'url':
                    reward_type = 'CROC'
                    reward_amount = max(1, int(size_mb / 75.0))   # 1 CROC per 75MB
                elif download_type == 'playlist':
                    # For playlists, use the original distribution logic
                    if completion_distribution.dinos_generated > 0:
                        reward_type = 'DINO'
                        reward_amount = completion_distribution.dinos_generated
                    else:
                        reward_type = 'CROC'
                        reward_amount = completion_distribution.crocs_generated
                else:
                    reward_type = 'CROC'  # Default
                    reward_amount = 1

                # Record the siphon-based reward for the egg provider
                logger.info(f"[SIPHON_REWARD] Awarding {reward_amount} {reward_type}s to siphon egg provider {provider_client_id[:12]}...")
                logger.info(f"[SIPHON_REWARD] Completed {download_type} download: {size_mb:.1f}MB")
                logger.info(f"[SIPHON_REWARD] Completion egg hash: {egg_hash[:16]}...")

                # Update the provider's balance (this would typically be done server-side)
                self._record_siphon_reward_transaction(provider_client_id, reward_type, reward_amount, egg_hash)

                # Announce the siphon-based reward
                self._announce_siphon_reward_distribution(provider_client_id, reward_type, reward_amount, download_type, size_mb)

                return {
                    'provider_client_id': provider_client_id,
                    'reward_type': reward_type,
                    'reward_amount': reward_amount,
                    'egg_hash': egg_hash,
                    'download_type': download_type,
                    'download_size_mb': size_mb
                }

            except Exception as e:
                logger.error(f"[SIPHON_REWARD] Failed to award tokens to siphon egg provider: {e}")

        return None

    def _record_siphon_reward_transaction(self, client_id: str, token_type: str, amount: int, egg_hash: str):
        """Record siphon reward transaction in database"""
        try:
            # This would typically involve updating token balances
            # For now, just log the transaction
            logger.info(f"[SIPHON_TRANSACTION] {client_id}: +{amount} {token_type} (egg: {egg_hash[:16]}...)")

        except Exception as e:
            logger.error(f"[SIPHON_TRANSACTION] Failed to record transaction: {e}")

    def _announce_siphon_reward_distribution(self, provider_client_id: str, reward_type: str,
                                           reward_amount: int, download_type: str, size_mb: float):
        """Announce siphon-based reward distribution"""
        try:
            client_display = provider_client_id[:8] + '...' + provider_client_id[-8:] if len(provider_client_id) > 20 else provider_client_id

            announcement = {
                'type': 'siphon_reward_distribution',
                'timestamp': time.time(),
                'provider_client_id': client_display,
                'full_provider_client_id': provider_client_id,
                'reward_type': reward_type,
                'reward_amount': reward_amount,
                'download_type': download_type,
                'download_size_mb': size_mb,
                'message': f"🌊 SIPHON REWARD! Client {client_display} earned {reward_amount} {reward_type}s for completing {download_type} via their siphoned egg!"
            }

            self.announcement_log.append(announcement)
            del self.announcement_log[:-500]  # bounded history: newest 500 kept

            # Log prominently
            emoji = '🦕' if reward_type == 'DINO' else '🐊'
            logger.info("")
            logger.info("="*80)
            logger.info("🌊 SIPHON EGG REWARD ANNOUNCEMENT")
            logger.info(f"   Provider Client ID: {provider_client_id}")
            logger.info(f"   {emoji} {reward_type}s Awarded: {reward_amount}")
            logger.info(f"   Download Type: {download_type.upper()}")
            logger.info(f"   Download Size: {size_mb:.2f} MB")
            logger.info(f"   Reason: Siphoned egg completed download")
            logger.info("="*80)
            logger.info("")

            # Keep only last 50 announcements
            if len(self.announcement_log) > 50:
                self.announcement_log = self.announcement_log[-50:]

        except Exception as e:
            logger.error(f"Error announcing siphon reward distribution: {e}")

    def announce_reward_distribution(self, client_id: str, distribution: ServerEggDistribution):
        """Announce reward distribution to the network"""
        try:
            client_display = client_id[:8] + '...' + client_id[-8:] if len(client_id) > 20 else client_id

            rewards = []
            if distribution.crocs_generated > 0:
                rewards.append(f"{distribution.crocs_generated} CROCs")
            if distribution.dinos_generated > 0:
                rewards.append(f"{distribution.dinos_generated} DINOs")
            if distribution.eggs_generated > 0:
                rewards.append(f"{distribution.eggs_generated} eggs")
            if distribution.green_egg_found:
                rewards.append(f"GREEN EGG ({distribution.green_egg_gat_reward:.1f} GAT)")

            rewards_text = ", ".join(rewards) if rewards else "No rewards"

            announcement = {
                'type': 'reward_distribution',
                'timestamp': time.time(),
                'client_id': client_display,
                'full_client_id': client_id,
                'distribution_id': distribution.distribution_id,
                'download_type': distribution.download_type,
                'download_url': distribution.download_url[:50] + '...' if len(distribution.download_url) > 50 else distribution.download_url,
                'rewards': {
                    'crocs': distribution.crocs_generated,
                    'dinos': distribution.dinos_generated,
                    'eggs': distribution.eggs_generated,
                    'green_egg_gat': distribution.green_egg_gat_reward if distribution.green_egg_found else 0.0
                },
                'message': f"🎉 REWARDS DISTRIBUTED! Client {client_display} received: {rewards_text}"
            }

            self.announcement_log.append(announcement)
            del self.announcement_log[:-500]  # bounded history: newest 500 kept

            # Log prominently
            logger.info("")
            logger.info("="*80)
            logger.info("📢 SERVER REWARD ANNOUNCEMENT")
            logger.info(f"   Client ID: {client_id}")
            logger.info(f"   Download: {distribution.download_type.upper()} - {distribution.download_url}")
            logger.info(f"   Size: {distribution.download_size_mb:.2f} MB")
            if distribution.crocs_generated > 0:
                logger.info(f"   🐊 CROCs: {distribution.crocs_generated}")
            if distribution.dinos_generated > 0:
                logger.info(f"   🦕 DINOs: {distribution.dinos_generated}")
            if distribution.eggs_generated > 0:
                logger.info(f"   🥚 Eggs: {distribution.eggs_generated}")
            if distribution.green_egg_found:
                logger.info(f"   🟢 GREEN EGG: {distribution.green_egg_gat_reward:.2f} GAT tokens")
            logger.info(f"   Server Distribution ID: {distribution.distribution_id}")
            logger.info(f"   Luck Factor Applied: {distribution.luck_factor_applied:.4f}")
            logger.info("="*80)
            logger.info("")

            # Keep only last 100 announcements
            if len(self.announcement_log) > 100:
                self.announcement_log = self.announcement_log[-100:]

            return announcement

        except Exception as e:
            logger.error(f"Error announcing reward distribution: {e}")
            return None

    def get_recent_announcements(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent reward announcements"""
        try:
            return self.announcement_log[-limit:] if self.announcement_log else []
        except Exception as e:
            logger.error(f"Error getting recent announcements: {e}")
            return []

    def get_client_announcements(self, client_id: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Get recent announcements for a specific client"""
        try:
            client_announcements = []
            for announcement in reversed(self.announcement_log):
                if announcement.get('full_client_id') == client_id or announcement.get('client_id') == client_id:
                    client_announcements.append(announcement)
                    if len(client_announcements) >= limit:
                        break
            return client_announcements
        except Exception as e:
            logger.error(f"Error getting client announcements: {e}")
            return []


# Global instance for integration
_enhanced_server_egging_system = None

def get_enhanced_server_egging_system() -> Optional[EnhancedServerEggingSystem]:
    """Get global enhanced server egging system instance"""
    return _enhanced_server_egging_system

def initialize_enhanced_server_egging_system(server_host: str = "localhost",
                                           server_port: int = 8080) -> EnhancedServerEggingSystem:
    """Initialize global enhanced server egging system"""
    global _enhanced_server_egging_system

    if _enhanced_server_egging_system is None:
        _enhanced_server_egging_system = EnhancedServerEggingSystem(server_host, server_port)

    return _enhanced_server_egging_system