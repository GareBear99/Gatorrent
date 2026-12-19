#!/usr/bin/env python3
"""
DINO/CROC Token Economics System
Complete integration with bandwidth tracking, egging, and key distribution
"""

import asyncio
import json
import os
import time
import hashlib
import hmac
import random
import logging
import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from gatorrent_common import STATE_HOME
from dataclasses import dataclass, asdict
from enum import Enum
import secrets
import base64
from node_connect_system import GreenEggsGovernance

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bounds (2026-12-12 waste audit). High-frequency sample tables are
# downsampled/capped; token_transactions and torrent_activity are the
# ledger / duplicate-reward guard and are never age-pruned (deleting
# them would rewrite balances history or allow re-earning a download).
RETENTION_RAW_SECONDS = 7 * 86400      # full resolution, then 1/hour
RETENTION_HARD_SECONDS = 90 * 86400    # sample tables only
RETENTION_MAX_SAMPLE_ROWS = 50000      # per sample table
RETENTION_PRUNE_INTERVAL = 3600.0      # prune at most hourly
REDEMPTION_KEY_RETENTION = 180 * 86400  # past expiry
MAX_ACTIVE_CLIENTS = 10000


class TokenType(Enum):
    """Token types"""
    DINO = "DINO"
    CROC = "CROC"
    GREEN_EGG = "GREEN_EGG"


class RedemptionKeyType(Enum):
    """Redemption key types"""
    CROC_REDEEM = "croc_redeem"
    DINO_REDEEM = "dino_redeem"
    BONUS_MULTIPLIER = "bonus_multiplier"
    PREMIUM_ACCESS = "premium_access"


@dataclass
class BandwidthMetrics:
    """Bandwidth tracking metrics"""
    client_id: str
    upload_rate: float  # MB/s
    download_rate: float  # MB/s
    total_uploaded: float  # MB
    total_downloaded: float  # MB
    session_duration: float  # seconds
    last_update: float
    continuous_rate: float = 0.001  # 0.001% continuous rate


@dataclass
class TokenBalance:
    """Token balance tracking"""
    client_id: str
    dino_balance: float
    croc_balance: float
    green_egg_balance: float
    total_earned: float
    last_updated: float
    premium_multiplier: float = 1.0


@dataclass
class RedemptionKey:
    """Redemption key for DINO/CROC"""
    key_id: str
    key_code: str
    key_type: RedemptionKeyType
    token_amount: float
    token_type: TokenType
    created_at: float
    expires_at: float
    is_redeemed: bool
    redeemed_by: Optional[str]
    redeemed_at: Optional[float]
    metadata: Dict


@dataclass
class TorrentActivity:
    """Torrent activity tracking"""
    activity_id: str
    client_id: str
    torrent_hash: str
    torrent_name: str
    activity_type: str  # 'download', 'seed', 'upload'
    bytes_transferred: float
    duration: float
    peers_connected: int
    ratio_contribution: float
    dino_earned: float
    croc_earned: float
    timestamp: float


class DinoEconomicsDatabase:
    """Database for DINO/CROC economics"""
    
    def __init__(self, db_path: str = "dino_economics.db"):
        # Single state home (was CWD-relative).
        self.db_path = (db_path if os.path.isabs(db_path)
                        else str(STATE_HOME / db_path))
        self._last_prune = 0.0
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Token balances table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS token_balances (
                client_id TEXT PRIMARY KEY,
                dino_balance REAL DEFAULT 0.0000,
                croc_balance REAL DEFAULT 0.0000,
                green_egg_balance REAL DEFAULT 0.0,
                total_earned REAL DEFAULT 0.0,
                last_updated INTEGER,
                premium_multiplier REAL DEFAULT 1.0
            )
        """)
        
        # Bandwidth metrics table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bandwidth_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                upload_rate REAL,
                download_rate REAL,
                total_uploaded REAL,
                total_downloaded REAL,
                session_duration REAL,
                timestamp INTEGER,
                continuous_earnings REAL DEFAULT 0.0
            )
        """)
        
        # Torrent activity table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS torrent_activity (
                activity_id TEXT PRIMARY KEY,
                client_id TEXT,
                torrent_hash TEXT,
                torrent_name TEXT,
                activity_type TEXT,
                bytes_transferred REAL,
                duration REAL,
                peers_connected INTEGER,
                ratio_contribution REAL,
                dino_earned REAL DEFAULT 0.0000,
                croc_earned REAL DEFAULT 0.0000,
                timestamp INTEGER
            )
        """)
        
        # Redemption keys table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS redemption_keys (
                key_id TEXT PRIMARY KEY,
                key_code TEXT UNIQUE,
                key_type TEXT,
                token_amount REAL,
                token_type TEXT,
                created_at INTEGER,
                expires_at INTEGER,
                is_redeemed BOOLEAN DEFAULT 0,
                redeemed_by TEXT,
                redeemed_at INTEGER,
                metadata TEXT
            )
        """)
        
        # Token transactions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS token_transactions (
                transaction_id TEXT PRIMARY KEY,
                client_id TEXT,
                token_type TEXT,
                amount REAL,
                transaction_type TEXT,
                source_type TEXT,
                source_id TEXT,
                timestamp INTEGER,
                metadata TEXT
            )
        """)
        
        # VPS server tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vps_server_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp INTEGER,
                total_clients INTEGER,
                total_upload_rate REAL,
                total_download_rate REAL,
                server_load REAL,
                bandwidth_cost REAL,
                revenue_generated REAL
            )
        """)
        
        # Green Eggs validation tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS green_eggs_validations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                timestamp INTEGER,
                download_value_mb REAL,
                validation_triggered BOOLEAN,
                validation_successful BOOLEAN,
                base_reward REAL,
                validator_reward REAL,
                staking_bonus REAL,
                total_reward REAL,
                staked_eggs_at_validation REAL,
                dino_balance_at_validation REAL
            )
        """)
        
        try:
            cursor.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS torrent_activity_once "
                "ON torrent_activity(client_id, torrent_hash, activity_type) "
                "WHERE activity_type = 'download'")
        except Exception:
            pass  # legacy duplicates: application check still guards
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vps_siphon_contributions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                timestamp INTEGER,
                siphon_rate_kbps REAL,
                bonus_eggs_earned REAL,
                egging_power_multiplier REAL,
                vps_bandwidth_contributed_kbps REAL
            )
        """)
        try:  # legacy Mbps -> kbps migration, once at init
            cursor.execute("ALTER TABLE vps_siphon_contributions ADD COLUMN siphon_rate_kbps REAL DEFAULT 0.0")
            cursor.execute("ALTER TABLE vps_siphon_contributions ADD COLUMN vps_bandwidth_contributed_kbps REAL DEFAULT 0.0")
            cursor.execute("""
                UPDATE vps_siphon_contributions
                SET siphon_rate_kbps = siphon_rate_mbps * 1000.0,
                    vps_bandwidth_contributed_kbps = vps_bandwidth_contributed * 1000.0
                WHERE siphon_rate_kbps = 0.0 OR siphon_rate_kbps IS NULL
            """)
        except sqlite3.OperationalError:
            pass
        for ddl in (
            "CREATE INDEX IF NOT EXISTS idx_bw_client_ts "
            "ON bandwidth_metrics(client_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_txn_client_ts "
            "ON token_transactions(client_id, timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_activity_client_ts "
            "ON torrent_activity(client_id, timestamp DESC)",
            "CREATE INDEX IF NOT EXISTS idx_valid_client_ts "
            "ON green_eggs_validations(client_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_vps_metrics_ts "
            "ON vps_server_metrics(timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_siphon_client_ts "
            "ON vps_siphon_contributions(client_id, timestamp)",
            "CREATE INDEX IF NOT EXISTS idx_redemption_expiry "
            "ON redemption_keys(expires_at, is_redeemed)",
        ):
            cursor.execute(ddl)
        conn.commit()
        conn.close()
        logger.info("DINO economics database initialized successfully")

    def prune_retention(self, conn=None, now=None, force=False):
        """Downsample/cap sample tables; throttled to hourly.

        bandwidth_metrics/vps_server_metrics: full resolution 7 days,
        then one row/hour, hard delete at 90 days, 50k-row cap.
        green_eggs_validations/vps_siphon_contributions: 50k cap.
        Expired redemption keys deleted 180 days past expiry.
        Ledger (token_transactions) and torrent_activity untouched.
        Runs inside the caller's transaction when conn is given.
        """
        now = time.time() if now is None else now
        if not force and now - self._last_prune < RETENTION_PRUNE_INTERVAL:
            return {}
        own = conn is None
        if own:
            conn = sqlite3.connect(self.db_path, timeout=30)
        counts = {}
        try:
            raw_cutoff = int(now - RETENTION_RAW_SECONDS)
            hard_cutoff = int(now - RETENTION_HARD_SECONDS)
            for table, group in (("bandwidth_metrics",
                                  "client_id, timestamp / 3600"),
                                 ("vps_server_metrics", "timestamp / 3600")):
                cur = conn.execute(
                    f"DELETE FROM {table} WHERE timestamp < ? AND id NOT IN "
                    f"(SELECT MIN(id) FROM {table} WHERE timestamp < ? "
                    f"GROUP BY {group})", (raw_cutoff, raw_cutoff))
                counts[table + "_downsampled"] = cur.rowcount
                cur = conn.execute(
                    f"DELETE FROM {table} WHERE timestamp < ?",
                    (hard_cutoff,))
                counts[table + "_expired"] = cur.rowcount
            for table in ("bandwidth_metrics", "vps_server_metrics",
                          "green_eggs_validations",
                          "vps_siphon_contributions"):
                (n,) = conn.execute(
                    f"SELECT COUNT(*) FROM {table}").fetchone()
                excess = n - RETENTION_MAX_SAMPLE_ROWS
                if excess > 0:
                    cur = conn.execute(
                        f"DELETE FROM {table} WHERE id IN "
                        f"(SELECT id FROM {table} "
                        f"ORDER BY timestamp ASC, id ASC LIMIT ?)",
                        (excess,))
                    counts[table + "_capped"] = cur.rowcount
            cur = conn.execute(
                "DELETE FROM redemption_keys WHERE expires_at < ?",
                (int(now - REDEMPTION_KEY_RETENTION),))
            counts["redemption_keys_expired"] = cur.rowcount
            if own:
                conn.commit()
            self._last_prune = now
            return counts
        finally:
            if own:
                conn.close()

    @staticmethod
    def _add_balance_conn(conn, client_id, dino, croc, green):
        conn.execute(
            "INSERT INTO token_balances (client_id, dino_balance, "
            "croc_balance, green_egg_balance, total_earned, "
            "last_updated, premium_multiplier) VALUES (?,?,?,?,?,?,1.0) "
            "ON CONFLICT(client_id) DO UPDATE SET "
            "dino_balance = dino_balance + excluded.dino_balance, "
            "croc_balance = croc_balance + excluded.croc_balance, "
            "green_egg_balance = green_egg_balance + excluded.green_egg_balance, "
            "total_earned = total_earned + excluded.total_earned, "
            "last_updated = excluded.last_updated",
            (client_id, dino, croc, green, dino + croc + green,
             int(time.time())))

    @staticmethod
    def _record_txn_conn(conn, client_id, token_type, amount,
                         transaction_type, source_type, source_id,
                         metadata=None):
        conn.execute(
            "INSERT INTO token_transactions "
            "(transaction_id, client_id, token_type, amount, "
            "transaction_type, source_type, source_id, timestamp, metadata) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), client_id, token_type, amount,
             transaction_type, source_type, source_id,
             int(time.time()), json.dumps(metadata or {})))

    def apply_bandwidth_flush(self, client_id, metrics, total_dino,
                              burnage_power, bandwidth_rate, txn_metadata,
                              save_metrics=True):
        """One connection, one transaction for a bandwidth flush.

        Was: burnage insert + balance upsert + transaction insert +
        metrics insert = 4 connections / 4 fsync commits per flush.
        """
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO vps_server_metrics "
                "(timestamp, total_clients, total_upload_rate, "
                "total_download_rate, server_load, bandwidth_cost, "
                "revenue_generated) VALUES (?, 1, ?, 0, ?, ?, ?)",
                (int(time.time()), bandwidth_rate, burnage_power,
                 burnage_power * 0.1, burnage_power * 0.8))
            self._add_balance_conn(conn, client_id, total_dino, 0.0, 0.0)
            if total_dino > 0:
                self._record_txn_conn(
                    conn, client_id, 'DINO', total_dino, 'earn',
                    'bandwidth', 'continuous_upload_download', txn_metadata)
            if not save_metrics:
                self.prune_retention(conn=conn)
                conn.commit()
                return
            continuous_earnings = ((metrics.upload_rate
                                    + metrics.download_rate)
                                   * metrics.continuous_rate)
            conn.execute(
                "INSERT INTO bandwidth_metrics "
                "(client_id, upload_rate, download_rate, total_uploaded, "
                "total_downloaded, session_duration, timestamp, "
                "continuous_earnings) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (metrics.client_id, metrics.upload_rate,
                 metrics.download_rate, metrics.total_uploaded,
                 metrics.total_downloaded, metrics.session_duration,
                 int(metrics.last_update), continuous_earnings))
            self.prune_retention(conn=conn)
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def apply_torrent_activity_flush(self, activity, dino_earned,
                                     croc_earned, validation=None):
        """One transaction: duplicate guard + validation + balance +
        activity + transactions. Returns False if duplicate download
        (nothing written). validation = (download_value_mb, triggered,
        result_dict_or_None, dino_balance_at_validation) or None."""
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            conn.execute("BEGIN IMMEDIATE")
            if activity.activity_type == 'download' and activity.torrent_hash:
                row = conn.execute(
                    "SELECT 1 FROM torrent_activity WHERE client_id=? "
                    "AND torrent_hash=? AND activity_type='download' "
                    "LIMIT 1",
                    (activity.client_id, activity.torrent_hash)).fetchone()
                if row is not None:
                    conn.rollback()
                    return False
            if validation is not None:
                value_mb, triggered, result, dino_bal = validation
                result = result or {}
                conn.execute(
                    "INSERT INTO green_eggs_validations "
                    "(client_id, timestamp, download_value_mb, "
                    "validation_triggered, validation_successful, "
                    "base_reward, validator_reward, staking_bonus, "
                    "total_reward, staked_eggs_at_validation, "
                    "dino_balance_at_validation) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (activity.client_id, int(time.time()), value_mb,
                     triggered, result.get('success', False),
                     result.get('base_reward', 0.0),
                     result.get('validator_reward', 0.0),
                     result.get('staking_bonus', 0.0),
                     result.get('total_reward', 0.0),
                     result.get('staked_amount', 0.0), dino_bal))
            self._add_balance_conn(conn, activity.client_id,
                                   dino_earned, croc_earned, 0.0)
            conn.execute(
                "INSERT INTO torrent_activity "
                "(activity_id, client_id, torrent_hash, torrent_name, "
                "activity_type, bytes_transferred, duration, "
                "peers_connected, ratio_contribution, dino_earned, "
                "croc_earned, timestamp) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (activity.activity_id, activity.client_id,
                 activity.torrent_hash, activity.torrent_name,
                 activity.activity_type, activity.bytes_transferred,
                 activity.duration, activity.peers_connected,
                 activity.ratio_contribution, activity.dino_earned,
                 activity.croc_earned, int(activity.timestamp)))
            if dino_earned > 0:
                self._record_txn_conn(conn, activity.client_id, 'DINO',
                                      dino_earned, 'earn', 'torrent',
                                      activity.activity_id)
            if croc_earned > 0:
                self._record_txn_conn(conn, activity.client_id, 'CROC',
                                      croc_earned, 'earn', 'torrent',
                                      activity.activity_id)
            self.prune_retention(conn=conn)
            conn.commit()
            return True
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def add_balance(self, client_id, dino=0.0, croc=0.0, green=0.0):
        """Atomic increment; concurrent earners cannot lose updates."""
        conn = sqlite3.connect(self.db_path, timeout=30)
        try:
            self._add_balance_conn(conn, client_id, dino, croc, green)
            conn.commit()
        finally:
            conn.close()

    def has_download_activity(self, client_id, torrent_hash) -> bool:
        conn = sqlite3.connect(self.db_path)
        try:
            row = conn.execute(
                "SELECT 1 FROM torrent_activity WHERE client_id=? "
                "AND torrent_hash=? AND activity_type='download' LIMIT 1",
                (client_id, torrent_hash)).fetchone()
            return row is not None
        finally:
            conn.close()
    
    def save_token_balance(self, balance: TokenBalance):
        """Save token balance"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO token_balances 
            (client_id, dino_balance, croc_balance, green_egg_balance, 
             total_earned, last_updated, premium_multiplier)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            balance.client_id, balance.dino_balance, balance.croc_balance,
            balance.green_egg_balance, balance.total_earned,
            int(balance.last_updated), balance.premium_multiplier
        ))
        
        conn.commit()
        conn.close()
    
    def get_token_balance(self, client_id: str) -> Optional[TokenBalance]:
        """Get token balance"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM token_balances WHERE client_id = ?", (client_id,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return TokenBalance(
                client_id=result['client_id'],
                dino_balance=result['dino_balance'],
                croc_balance=result['croc_balance'],
                green_egg_balance=result['green_egg_balance'],
                total_earned=result['total_earned'],
                last_updated=result['last_updated'],
                premium_multiplier=result['premium_multiplier']
            )
        return None
    
    def save_bandwidth_metrics(self, metrics: BandwidthMetrics):
        """Save bandwidth metrics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Calculate continuous earnings
        continuous_earnings = (metrics.upload_rate + metrics.download_rate) * metrics.continuous_rate
        
        cursor.execute("""
            INSERT INTO bandwidth_metrics 
            (client_id, upload_rate, download_rate, total_uploaded, 
             total_downloaded, session_duration, timestamp, continuous_earnings)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            metrics.client_id, metrics.upload_rate, metrics.download_rate,
            metrics.total_uploaded, metrics.total_downloaded,
            metrics.session_duration, int(metrics.last_update),
            continuous_earnings
        ))
        
        conn.commit()
        conn.close()
    
    def save_torrent_activity(self, activity: TorrentActivity):
        """Save torrent activity"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO torrent_activity 
            (activity_id, client_id, torrent_hash, torrent_name, 
             activity_type, bytes_transferred, duration, peers_connected,
             ratio_contribution, dino_earned, croc_earned, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            activity.activity_id, activity.client_id, activity.torrent_hash,
            activity.torrent_name, activity.activity_type, activity.bytes_transferred,
            activity.duration, activity.peers_connected, activity.ratio_contribution,
            activity.dino_earned, activity.croc_earned, int(activity.timestamp)
        ))
        
        conn.commit()
        conn.close()
    
    def save_redemption_key(self, key: RedemptionKey):
        """Save redemption key"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO redemption_keys 
            (key_id, key_code, key_type, token_amount, token_type, 
             created_at, expires_at, is_redeemed, redeemed_by, 
             redeemed_at, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            key.key_id, hashlib.sha256(key.key_code.encode()).hexdigest(), key.key_type.value, key.token_amount,
            key.token_type.value, int(key.created_at), int(key.expires_at),
            key.is_redeemed, key.redeemed_by,
            int(key.redeemed_at) if key.redeemed_at else None,
            json.dumps(key.metadata)
        ))
        
        conn.commit()
        conn.close()
    
    def record_token_transaction(self, client_id: str, token_type: str, 
                                amount: float, transaction_type: str,
                                source_type: str, source_id: str, metadata: Dict = None):
        """Record token transaction"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        transaction_id = str(uuid.uuid4())
        
        cursor.execute("""
            INSERT INTO token_transactions 
            (transaction_id, client_id, token_type, amount, 
             transaction_type, source_type, source_id, timestamp, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            transaction_id, client_id, token_type, amount,
            transaction_type, source_type, source_id,
            int(time.time()), json.dumps(metadata or {})
        ))
        
        conn.commit()
        conn.close()
        return transaction_id
    
    def record_validation_attempt(self, client_id: str, download_value_mb: float, 
                                validation_triggered: bool, validation_result: Dict = None):
        """Record Green Eggs validation attempt"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        validation_successful = validation_result.get('success', False) if validation_result else False
        base_reward = validation_result.get('base_reward', 0.0) if validation_result else 0.0
        validator_reward = validation_result.get('validator_reward', 0.0) if validation_result else 0.0
        staking_bonus = validation_result.get('staking_bonus', 0.0) if validation_result else 0.0
        total_reward = validation_result.get('total_reward', 0.0) if validation_result else 0.0
        staked_eggs = validation_result.get('staked_amount', 0.0) if validation_result else 0.0
        
        # Get current dino balance
        balance = self.get_token_balance(client_id)
        dino_balance = balance.dino_balance if balance else 0.0
        
        cursor.execute("""
            INSERT INTO green_eggs_validations 
            (client_id, timestamp, download_value_mb, validation_triggered, 
             validation_successful, base_reward, validator_reward, staking_bonus, 
             total_reward, staked_eggs_at_validation, dino_balance_at_validation)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            client_id, int(time.time()), download_value_mb, validation_triggered,
            validation_successful, base_reward, validator_reward, staking_bonus,
            total_reward, staked_eggs, dino_balance
        ))
        
        conn.commit()
        conn.close()


class DinoEconomicsEngine:
    """Main DINO/CROC economics engine"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.db = DinoEconomicsDatabase()
        
        # Economics parameters. NOTE: these are legacy in-platform
        # simulation parameters only. The authoritative validation-
        # period credit rates live in earning_ledger.py (0.001 DINO
        # and 0.01 CROC per siphoned verified MB, 1 egg per 10 MB);
        # nothing here is a token entitlement or a market price.
        self.dino_rates = {
            'download_per_mb': 0.001,      # DINO per MB downloaded
            'upload_per_mb': 0.002,        # DINO per MB uploaded
            'seed_per_hour': 0.5,          # DINO per hour seeding
            'continuous_base': 0.00001,    # Base continuous rate
        }
        
        self.croc_rates = {
            'torrent_complete': 10.0,      # CROC per completed torrent
            'high_ratio_bonus': 5.0,       # CROC for maintaining >2.0 ratio
            'long_seed_bonus': 2.0,        # CROC per 24h continuous seed
            'peer_help_bonus': 1.0,        # CROC per peer helped
        }
        
        self.green_egg_rates = {
            'node_connection': 0.1,        # Green eggs per hour on node
            'premium_bonus': 0.05,         # Additional for premium users
            'staking_rewards': 0.02,       # Per hour staking DINO
        }
        
        # VPS server tracking with burnage power system
        self.vps_metrics = {
            'continuous_rate_per_client': 0.00001,  # 0.001% converted to decimal
            'bandwidth_cost_per_gb': 0.0,           # unknown; no cost is claimed
            'server_maintenance_cost': 0.0,         # unknown; no cost is claimed
            'burnage_power_percentage': 0.1133,     # 11.33% burnage power from clients
            'vps_share_upload_download': 0.1133,    # 11.33% of all upload/download
            'egging_power_share': 0.1133,           # 11.33% of continuous egging power
        }
        
        # VPS Siphon system parameters
        self.vps_siphon_config = {
            'max_bandwidth_percentage': 0.02,       # 2% max dedication
            'max_bandwidth_absolute_kbps': 5000.0,  # 5000 kbps (5 Mbps) absolute cap
            'egging_power_multiplier_base': 1.0,    # Base multiplier
            'egging_power_multiplier_max': 3.0,     # Max multiplier at full siphon
        }
        
        # Active client tracking
        self.active_clients = {}
        self.bandwidth_trackers = {}
        
        # Green Eggs validator system
        self.green_eggs_validator = GreenEggsGovernance()
        
        logger.info("DINO economics engine initialized")
    
    def register_client(self, client_id: str, premium_tier: str = 'free'):
        """Register client for economics tracking"""
        if (client_id not in self.active_clients
                and len(self.active_clients) >= MAX_ACTIVE_CLIENTS):
            oldest = min(self.active_clients,
                         key=lambda c: self.active_clients[c]['last_activity'])
            del self.active_clients[oldest]
            self.bandwidth_trackers.pop(oldest, None)
        # Initialize token balance if not exists
        balance = self.db.get_token_balance(client_id)
        if not balance:
            balance = TokenBalance(
                client_id=client_id,
                dino_balance=0.0000,
                croc_balance=0.0000,
                green_egg_balance=0.0,
                total_earned=0.0,
                last_updated=time.time(),
                premium_multiplier=1.2 if premium_tier == 'premium_2' else 1.0
            )
            self.db.save_token_balance(balance)
        
        # Initialize bandwidth tracker
        self.bandwidth_trackers[client_id] = BandwidthMetrics(
            client_id=client_id,
            upload_rate=0.0,
            download_rate=0.0,
            total_uploaded=0.0,
            total_downloaded=0.0,
            session_duration=0.0,
            last_update=time.time()
        )
        
        self.active_clients[client_id] = {
            'premium_tier': premium_tier,
            'session_start': time.time(),
            'last_activity': time.time()
        }
        
        logger.info(f"Client registered for economics: {client_id} ({premium_tier})")
    
    def update_bandwidth_metrics(self, client_id: str, upload_rate: float,
                                download_rate: float, bytes_uploaded: float = 0.0,
                                bytes_downloaded: float = 0.0,
                                elapsed_s: float = None):
        """Update bandwidth metrics for client.

        elapsed_s is the measured interval the rates/bytes cover
        (batched callers accumulate up to 30 s before calling).
        Without it the first batched call earned ~0 because the
        engine timed from registration, not from the interval the
        bytes actually moved over.
        """
        import math
        for value in (upload_rate, download_rate,
                      bytes_uploaded, bytes_downloaded):
            if (not isinstance(value, (int, float))
                    or isinstance(value, bool)
                    or not math.isfinite(value) or value < 0):
                raise ValueError("bandwidth metrics must be finite, >= 0")
        if elapsed_s is not None and (
                not isinstance(elapsed_s, (int, float))
                or isinstance(elapsed_s, bool)
                or not math.isfinite(elapsed_s)
                or elapsed_s < 0 or elapsed_s > 3600):
            raise ValueError("elapsed_s must be within 0..3600")
        if client_id not in self.bandwidth_trackers:
            self.register_client(client_id)
        
        tracker = self.bandwidth_trackers[client_id]
        current_time = time.time()
        
        # Update metrics
        tracker.upload_rate = upload_rate
        tracker.download_rate = download_rate
        tracker.total_uploaded += bytes_uploaded
        tracker.total_downloaded += bytes_downloaded
        tracker.session_duration = current_time - self.active_clients[client_id]['session_start']
        
        # Calculate/award earnings + save metrics in ONE transaction
        # (apply_bandwidth_flush); was 4 connections / 4 commits.
        self.calculate_continuous_earnings(
            client_id, tracker, elapsed_s, save_metrics=True)
        tracker.last_update = current_time
        
        self.active_clients[client_id]['last_activity'] = current_time
    
    def calculate_continuous_earnings(self, client_id: str, metrics: BandwidthMetrics, elapsed_s: float = None, save_metrics: bool = False):
        """Calculate continuous earnings from bandwidth"""
        # Get current balance
        balance = self.db.get_token_balance(client_id)
        if not balance:
            if save_metrics:
                self.db.save_bandwidth_metrics(metrics)
            return
        
        # Calculate earnings based on bandwidth usage
        time_delta = (elapsed_s if elapsed_s is not None
                      else time.time() - metrics.last_update)
        time_delta = min(max(time_delta, 0.0), 3600.0)
        
        # DINO earnings from bandwidth
        upload_dino = (metrics.upload_rate * time_delta) * self.dino_rates['upload_per_mb']
        download_dino = (metrics.download_rate * time_delta) * self.dino_rates['download_per_mb']
        continuous_dino = (metrics.upload_rate + metrics.download_rate) * metrics.continuous_rate * time_delta
        
        # Calculate VPS burnage power (11.33% goes to VPS infrastructure)
        gross_dino = upload_dino + download_dino + continuous_dino
        burnage_power = gross_dino * self.vps_metrics['burnage_power_percentage']
        net_dino = gross_dino - burnage_power
        
        # Premium is not available; no multiplier is applied.
        total_dino = net_dino
        
        if burnage_power > 0:
            logger.info(f"VPS burnage power: {burnage_power:.6f} DINO from {client_id}")
        # Burnage row + balance + transaction + metrics: one transaction.
        self.db.apply_bandwidth_flush(
            client_id, metrics, total_dino, burnage_power,
            metrics.upload_rate + metrics.download_rate,
            {
                'upload_rate': metrics.upload_rate,
                'download_rate': metrics.download_rate,
                'time_delta': time_delta,
                'premium_multiplier': 1.0,
                'gross_dino': gross_dino,
                'burnage_power': burnage_power,
                'net_dino': net_dino,
                'vps_share_percentage': self.vps_metrics['burnage_power_percentage']
            }, save_metrics=save_metrics)
    
    def track_vps_burnage(self, client_id: str, burnage_power: float, bandwidth_rate: float):
        """Track VPS burnage power for infrastructure sustainability"""
        # Save VPS burnage metrics
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        # Record burnage power contribution
        cursor.execute("""
            INSERT INTO vps_server_metrics 
            (timestamp, total_clients, total_upload_rate, total_download_rate,
             server_load, bandwidth_cost, revenue_generated)
            VALUES (?, 1, ?, 0, ?, ?, ?)
        """, (
            int(time.time()),
            bandwidth_rate,
            burnage_power,
            burnage_power * 0.1,  # Estimated cost coverage
            burnage_power * 0.8   # Estimated revenue from burnage
        ))
        
        conn.commit()
        conn.close()
        
        # Log burnage power generation
        if burnage_power > 0:
            logger.info(f"VPS burnage power: {burnage_power:.6f} DINO from {client_id}")
    
    def record_torrent_activity(self, client_id: str, torrent_hash: str, 
                               torrent_name: str, activity_type: str,
                               bytes_transferred: float, duration: float,
                               peers_connected: int = 1):
        """Record torrent activity and award tokens"""
        if activity_type == 'download' and torrent_hash and \
                self.db.has_download_activity(client_id, torrent_hash):
            bal = self.db.get_token_balance(client_id)
            return {'activity_id': None, 'dino_earned': 0.0,
                    'croc_earned': 0.0, 'duplicate': True,
                    'total_balance': {
                        'dino': bal.dino_balance if bal else 0.0,
                        'croc': bal.croc_balance if bal else 0.0}}
        activity_id = str(uuid.uuid4())
        validation = None
        
        # Calculate token rewards
        dino_earned = 0.0
        croc_earned = 0.0
        
        balance = self.db.get_token_balance(client_id)
        if not balance:
            self.register_client(client_id)
            balance = self.db.get_token_balance(client_id)
        
        # DINO calculations
        if activity_type == 'download':
            dino_earned = (bytes_transferred / (1024*1024)) * self.dino_rates['download_per_mb']
        elif activity_type == 'upload' or activity_type == 'seed':
            dino_earned = (bytes_transferred / (1024*1024)) * self.dino_rates['upload_per_mb']
            # Bonus for seeding
            seed_hours = duration / 3600
            dino_earned += seed_hours * self.dino_rates['seed_per_hour']
        
        # CROC calculations
        if activity_type == 'download' and bytes_transferred > 50 * 1024 * 1024:  # 50MB+ complete
            croc_earned += self.croc_rates['torrent_complete']
            
            # Green Eggs validation trigger (38% chance on download finish)
            download_value = bytes_transferred / (1024 * 1024)  # MB downloaded
            is_premium = False  # premium not available
            
            validation_triggered = self.green_eggs_validator.check_validation_chance(is_premium)
            validation_result = None
            
            if validation_triggered:
                validation_result = self.green_eggs_validator.process_validation_reward(
                    download_value, balance.dino_balance
                )
                
                if validation_result.get('success'):
                    logger.info(f"🥚 Green Egg validation triggered for {client_id}: +{validation_result['total_reward']:.4f} rewards pending (38% chance)")
                else:
                    logger.info(f"🥚 Green Egg validation failed for {client_id}: {validation_result.get('error', 'Unknown error')}") 
            
            # Recorded inside the single activity flush below.
            validation = (download_value, validation_triggered,
                          validation_result, balance.dino_balance)
        
        if activity_type == 'seed':
            # Real ratio from measured totals; unknown ratio earns
            # no bonus (the old formula always produced exactly 2.0).
            tracker = self.bandwidth_trackers.get(client_id)
            if tracker and tracker.total_downloaded > 0:
                ratio_contribution = min(
                    tracker.total_uploaded / tracker.total_downloaded, 5.0)
            else:
                ratio_contribution = 0.0
            
            if ratio_contribution >= 2.0:
                croc_earned += self.croc_rates['high_ratio_bonus']
            
            if duration >= 24 * 3600:  # 24 hours
                croc_earned += self.croc_rates['long_seed_bonus']
            
            if peers_connected > 1:
                croc_earned += (peers_connected - 1) * self.croc_rates['peer_help_bonus']
        else:
            ratio_contribution = 1.0
        
        # Premium is not available; no multiplier.
        activity = TorrentActivity(
            activity_id=activity_id,
            client_id=client_id,
            torrent_hash=torrent_hash,
            torrent_name=torrent_name,
            activity_type=activity_type,
            bytes_transferred=bytes_transferred,
            duration=duration,
            peers_connected=peers_connected,
            ratio_contribution=ratio_contribution,
            dino_earned=dino_earned,
            croc_earned=croc_earned,
            timestamp=time.time()
        )
        
        # Duplicate guard + validation + balance + activity +
        # transactions in ONE transaction (was up to 5 commits, and a
        # crash between them could award without recording activity,
        # letting the same download earn again).
        if not self.db.apply_torrent_activity_flush(
                activity, dino_earned, croc_earned, validation):
            bal = self.db.get_token_balance(client_id)
            return {'activity_id': None, 'dino_earned': 0.0,
                    'croc_earned': 0.0, 'duplicate': True,
                    'total_balance': {
                        'dino': bal.dino_balance if bal else 0.0,
                        'croc': bal.croc_balance if bal else 0.0}}
        balance = self.db.get_token_balance(client_id)
        
        logger.info(f"Torrent activity recorded: {client_id} earned {dino_earned:.4f} DINO, {croc_earned:.4f} CROC")
        
        return {
            'activity_id': activity_id,
            'dino_earned': dino_earned,
            'croc_earned': croc_earned,
            'total_balance': {
                'dino': balance.dino_balance,
                'croc': balance.croc_balance
            }
        }
    
    def set_client_vps_siphon(self, client_id: str, siphon_percentage: float) -> Dict:
        """Set client's VPS bandwidth siphon percentage (0-2% max)"""
        # Validate siphon percentage
        max_percentage = self.vps_siphon_config['max_bandwidth_percentage'] * 100  # Convert to percentage
        siphon_percentage = max(0.0, min(siphon_percentage, max_percentage))
        
        # Store siphon setting for client
        if client_id not in self.active_clients:
            self.register_client(client_id)
        
        self.active_clients[client_id]['vps_siphon_percentage'] = siphon_percentage
        
        # Calculate egging power multiplier based on siphon
        # Linear scale: 0% siphon = 1x multiplier, 2% siphon = 3x multiplier
        multiplier_range = self.vps_siphon_config['egging_power_multiplier_max'] - self.vps_siphon_config['egging_power_multiplier_base']
        siphon_ratio = siphon_percentage / max_percentage
        egging_multiplier = self.vps_siphon_config['egging_power_multiplier_base'] + (multiplier_range * siphon_ratio)
        
        self.active_clients[client_id]['egging_power_multiplier'] = egging_multiplier
        
        siphon_rate_kbps = self.calculate_client_siphon_rate(client_id)
        logger.info(f"Client {client_id} VPS siphon set to {siphon_percentage:.2f}% (egging multiplier: {egging_multiplier:.2f}x, estimated rate: {siphon_rate_kbps:.1f} kbps)")
        
        return {
            'success': True,
            'siphon_percentage': siphon_percentage,
            'max_allowed': max_percentage,
            'egging_power_multiplier': egging_multiplier,
            'estimated_siphon_rate_kbps': self.calculate_client_siphon_rate(client_id)
        }
    
    def calculate_client_siphon_rate(self, client_id: str) -> float:
        """Calculate actual bandwidth siphon rate in kbps based on client settings"""
        if client_id not in self.active_clients or client_id not in self.bandwidth_trackers:
            return 0.0
        
        siphon_percentage = self.active_clients[client_id].get('vps_siphon_percentage', 0.0) / 100.0
        tracker = self.bandwidth_trackers[client_id]
        
        # Calculate siphon based on current bandwidth usage (convert Mbps to kbps)
        total_bandwidth_mbps = tracker.upload_rate + tracker.download_rate
        total_bandwidth_kbps = total_bandwidth_mbps * 1000.0  # Convert Mbps to kbps
        percentage_siphon_kbps = total_bandwidth_kbps * siphon_percentage
        
        # Apply absolute cap in kbps
        max_absolute_kbps = self.vps_siphon_config['max_bandwidth_absolute_kbps']
        actual_siphon_kbps = min(percentage_siphon_kbps, max_absolute_kbps)
        
        return actual_siphon_kbps
    
    def apply_vps_siphon_to_egging(self, client_id: str, base_green_eggs: float) -> float:
        """Apply VPS siphon multiplier to green egg egging power"""
        if client_id not in self.active_clients:
            return base_green_eggs
        
        multiplier = self.active_clients[client_id].get('egging_power_multiplier', 1.0)
        boosted_eggs = base_green_eggs * multiplier
        
        # Track VPS siphon contribution
        siphon_rate = self.calculate_client_siphon_rate(client_id)
        if siphon_rate > 0:
            self.track_vps_siphon_contribution(client_id, siphon_rate, boosted_eggs - base_green_eggs)
        
        return boosted_eggs
    
    def track_vps_siphon_contribution(self, client_id: str, siphon_rate_kbps: float, bonus_eggs: float):
        """Track client's VPS siphon contribution for metrics.

        Table creation/migration moved to init_database (was a CREATE
        plus two failing ALTERs on every call).
        """
        conn = sqlite3.connect(self.db.db_path)
        try:
            multiplier = self.active_clients[client_id].get('egging_power_multiplier', 1.0)
            conn.execute("""
                INSERT INTO vps_siphon_contributions
                (client_id, timestamp, siphon_rate_kbps, bonus_eggs_earned,
                 egging_power_multiplier, vps_bandwidth_contributed_kbps)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                client_id, int(time.time()), siphon_rate_kbps, bonus_eggs,
                multiplier, siphon_rate_kbps * 60  # kbps * 60 seconds = kilobits per minute
            ))
            conn.commit()
        finally:
            conn.close()

    def award_green_eggs(self, client_id: str, source: str, amount: float = None):
        """Award green eggs to client with VPS siphon multiplier"""
        balance = self.db.get_token_balance(client_id)
        if not balance:
            self.register_client(client_id)
            balance = self.db.get_token_balance(client_id)
        
        if amount is None:
            if source == 'node_connection':
                amount = self.green_egg_rates['node_connection']
                if balance.premium_multiplier > 1.0:
                    amount += self.green_egg_rates['premium_bonus']
            elif source == 'staking':
                amount = self.green_egg_rates['staking_rewards']
            else:
                amount = 0.1  # Default amount
        
        # Apply VPS siphon multiplier to boost egging power
        base_amount = amount
        amount = self.apply_vps_siphon_to_egging(client_id, amount)
        
        # Apply premium multiplier
        amount *= balance.premium_multiplier
        
        # Update balance
        balance.green_egg_balance += amount
        balance.total_earned += amount
        balance.last_updated = time.time()
        
        self.db.save_token_balance(balance)
        
        # Record transaction with metadata about multipliers
        siphon_multiplier = self.active_clients.get(client_id, {}).get('egging_power_multiplier', 1.0)
        self.db.record_token_transaction(
            client_id, 'GREEN_EGG', amount, 'earn', source, str(uuid.uuid4()),
            {
                'base_amount': base_amount,
                'vps_siphon_multiplier': siphon_multiplier,
                'premium_multiplier': 1.0,
                'final_amount': amount,
                'siphon_rate_kbps': self.calculate_client_siphon_rate(client_id)
            }
        )
        
        siphon_rate_kbps = self.calculate_client_siphon_rate(client_id)
        logger.info(f"Awarded {amount:.4f} Green Eggs to {client_id} from {source} (base: {base_amount:.4f}, siphon: {siphon_multiplier:.2f}x at {siphon_rate_kbps:.1f} kbps, premium: {balance.premium_multiplier:.2f}x)")
        return amount
    
    def stake_green_eggs_for_validation(self, client_id: str, amount: float) -> Dict:
        """Stake green eggs to become a validator"""
        # Get current balance
        balance = self.db.get_token_balance(client_id)
        if not balance or balance.green_egg_balance < amount:
            return {'success': False, 'error': 'Insufficient Green Eggs balance'}
        
        # Stake the green eggs
        result = self.green_eggs_validator.stake_green_eggs(amount, funded_externally=True)
        
        if result.get('success'):
            # Deduct from user's green egg balance
            balance.green_egg_balance -= amount
            balance.last_updated = time.time()
            self.db.save_token_balance(balance)
            
            # Record transaction
            self.db.record_token_transaction(
                client_id, 'GREEN_EGG', -amount, 'stake', 'validator', str(uuid.uuid4()),
                {'staking_for': 'validation', 'total_staked': result.get('total_staked', 0)}
            )
            
            logger.info(f"Client {client_id} staked {amount:.4f} Green Eggs for validation (total staked: {result.get('total_staked', 0):.4f})")
        
        return result
    
    def claim_validation_rewards(self, client_id: str) -> Dict:
        """Claim pending validation rewards from Green Eggs staking"""
        result = self.green_eggs_validator.claim_staking_rewards(funded_externally=True)
        
        if result.get('success'):
            reward_amount = result.get('amount', 0.0)
            
            # Add rewards to user's green egg balance
            balance = self.db.get_token_balance(client_id)
            if balance:
                balance.green_egg_balance += reward_amount
                balance.total_earned += reward_amount
                balance.last_updated = time.time()
                self.db.save_token_balance(balance)
                
                # Record transaction
                self.db.record_token_transaction(
                    client_id, 'GREEN_EGG', reward_amount, 'reward', 'validation', str(uuid.uuid4()),
                    {'reward_type': 'validation_reward', 'claimed_amount': reward_amount}
                )
                
                logger.info(f"Client {client_id} claimed {reward_amount:.4f} Green Eggs validation rewards")
        
        return result
    
    def get_green_eggs_validator_status(self, client_id: str) -> Dict:
        """Get comprehensive Green Eggs validator status for client"""
        balance = self.db.get_token_balance(client_id)
        
        validator_config = self.green_eggs_validator.config
        
        return {
            'client_id': client_id,
            'green_eggs_balance': balance.green_egg_balance if balance else 0.0,
            'staked_green_eggs': validator_config.get('staked_green_eggs', 0.0),
            'pending_rewards': validator_config.get('pending_rewards', 0.0),
            'total_staking_rewards': validator_config.get('total_staking_rewards', 0.0),
            'can_validate': self.green_eggs_validator.can_validate(),
            'min_stake_required': self.green_eggs_validator.min_stake_for_validation,
            'validation_chance': self.green_eggs_validator.validation_chance * 100,  # Convert to percentage
            'validator_reward_multiplier': self.green_eggs_validator.validator_reward_multiplier,
            'staking_history': validator_config.get('staking_history', [])[-10:]  # Last 10 events
        }
    
    def generate_redemption_key(self, key_type: RedemptionKeyType, 
                              token_type: TokenType, token_amount: float,
                              expiry_hours: int = 24) -> RedemptionKey:
        """Generate redemption key for tokens"""
        key_id = str(uuid.uuid4())
        key_code = self.generate_key_code()
        
        key = RedemptionKey(
            key_id=key_id,
            key_code=key_code,
            key_type=key_type,
            token_amount=token_amount,
            token_type=token_type,
            created_at=time.time(),
            expires_at=time.time() + (expiry_hours * 3600),
            is_redeemed=False,
            redeemed_by=None,
            redeemed_at=None,
            metadata={
                'generator': 'dino_economics_engine',
                'expiry_hours': expiry_hours
            }
        )
        
        self.db.save_redemption_key(key)
        logger.info(f"Generated redemption key for {token_amount} {token_type.value} (code not logged)")
        
        return key
    
    def generate_key_code(self) -> str:
        """Generate unique key code"""
        # Generate format: DINO-XXXX-XXXX-XXXX
        prefix = secrets.choice(['DINO', 'CROC', 'GEGA'])  # GEGA = Green Egg
        parts = []
        
        for _ in range(3):
            part = ''.join(secrets.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') for _ in range(4))
            parts.append(part)
        
        return f"{prefix}-{'-'.join(parts)}"
    
    def redeem_key(self, client_id: str, key_code: str) -> Dict:
        """Redeem a key for tokens"""
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Find key
        cursor.execute("""
            SELECT * FROM redemption_keys
            WHERE key_code = ? AND is_redeemed = 0 AND expires_at > ?
        """, (hashlib.sha256(key_code.encode()).hexdigest(),
              int(time.time())))
        
        key_data = cursor.fetchone()
        
        if not key_data:
            conn.close()
            return {'error': 'Invalid or expired key'}

        # Atomic claim: only one concurrent redemption can win.
        cursor.execute("""
            UPDATE redemption_keys
            SET is_redeemed = 1, redeemed_by = ?, redeemed_at = ?
            WHERE key_id = ? AND is_redeemed = 0
        """, (client_id, int(time.time()), key_data['key_id']))
        if cursor.rowcount != 1:
            conn.rollback()
            conn.close()
            return {'error': 'Invalid or expired key'}
        conn.commit()
        conn.close()
        
        # Award tokens
        balance = self.db.get_token_balance(client_id)
        if not balance:
            self.register_client(client_id)
            balance = self.db.get_token_balance(client_id)
        
        token_type = key_data['token_type']
        amount = key_data['token_amount']
        
        self.db.add_balance(
            client_id,
            dino=amount if token_type == 'DINO' else 0.0,
            croc=amount if token_type == 'CROC' else 0.0,
            green=amount if token_type == 'GREEN_EGG' else 0.0)
        balance = self.db.get_token_balance(client_id)
        
        # Record transaction
        self.db.record_token_transaction(
            client_id, token_type, amount, 'redeem', 'key', key_data['key_id']
        )
        
        logger.info(f"Key redeemed: {client_id} received {amount} {token_type}")
        
        return {
            'success': True,
            'token_type': token_type,
            'amount': amount,
            'new_balance': {
                'dino': balance.dino_balance,
                'croc': balance.croc_balance,
                'green_eggs': balance.green_egg_balance
            }
        }
    
    def get_client_economics_summary(self, client_id: str) -> Dict:
        """Get comprehensive economics summary for client"""
        balance = self.db.get_token_balance(client_id)
        if not balance:
            return {'error': 'Client not found'}
        
        # Get bandwidth tracker if active
        bandwidth_info = {}
        if client_id in self.bandwidth_trackers:
            tracker = self.bandwidth_trackers[client_id]
            bandwidth_info = {
                'current_upload_rate': tracker.upload_rate,
                'current_download_rate': tracker.download_rate,
                'session_uploaded': tracker.total_uploaded,
                'session_downloaded': tracker.total_downloaded,
                'session_duration': tracker.session_duration
            }
        
        # Get recent activity
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Recent transactions
        cursor.execute("""
            SELECT * FROM token_transactions 
            WHERE client_id = ? 
            ORDER BY timestamp DESC 
            LIMIT 10
        """, (client_id,))
        recent_transactions = [dict(row) for row in cursor.fetchall()]
        
        # Recent torrent activity
        cursor.execute("""
            SELECT * FROM torrent_activity 
            WHERE client_id = ? 
            ORDER BY timestamp DESC 
            LIMIT 5
        """, (client_id,))
        recent_activity = [dict(row) for row in cursor.fetchall()]
        
        conn.close()
        
        return {
            'client_id': client_id,
            'token_balances': {
                'dino': balance.dino_balance,
                'croc': balance.croc_balance,
                'green_eggs': balance.green_egg_balance,
                'total_earned': balance.total_earned
            },
            'premium_multiplier': 1.0,
            'bandwidth_info': bandwidth_info,
            'recent_transactions': recent_transactions,
            'recent_activity': recent_activity,
            'economics_rates': {
                'dino_rates': self.dino_rates,
                'croc_rates': self.croc_rates,
                'green_egg_rates': self.green_egg_rates
            }
        }
    
    def get_vps_server_metrics(self) -> Dict:
        """Get VPS server economics metrics with burnage power"""
        total_clients = len(self.active_clients)
        
        # Calculate total bandwidth
        total_upload_rate = sum(t.upload_rate for t in self.bandwidth_trackers.values())
        total_download_rate = sum(t.download_rate for t in self.bandwidth_trackers.values())
        total_bandwidth = total_upload_rate + total_download_rate
        
        # Calculate VPS burnage power (11.33% of client bandwidth/earnings)
        vps_bandwidth_share = total_bandwidth * self.vps_metrics['vps_share_upload_download']
        
        # Calculate burnage power from all client activities
        total_gross_earnings = 0
        total_burnage_power = 0
        
        for client_id in self.active_clients:
            balance = self.db.get_token_balance(client_id)
            if balance and client_id in self.bandwidth_trackers:
                tracker = self.bandwidth_trackers[client_id]
                # Estimate gross earnings for burnage calculation
                client_bandwidth = tracker.upload_rate + tracker.download_rate
                estimated_gross = client_bandwidth * 0.001  # Simplified calculation
                client_burnage = estimated_gross * self.vps_metrics['burnage_power_percentage']
                
                total_gross_earnings += estimated_gross
                total_burnage_power += client_burnage
        
        # Calculate costs and revenue
        bandwidth_cost_per_hour = total_bandwidth * self.vps_metrics['bandwidth_cost_per_gb']
        total_cost_per_hour = bandwidth_cost_per_hour + self.vps_metrics['server_maintenance_cost']
        
        # Revenue from burnage power
        burnage_revenue_per_hour = total_burnage_power * 3600  # Convert per second to per hour
        
        # Traditional continuous earnings
        continuous_earnings = total_clients * self.vps_metrics['continuous_rate_per_client']
        
        # Total revenue including burnage power
        total_revenue_per_hour = burnage_revenue_per_hour + (total_clients * 0.5)
        
        return {
            'total_active_clients': total_clients,
            'bandwidth_metrics': {
                'total_upload_rate_mbps': total_upload_rate,
                'total_download_rate_mbps': total_download_rate,
                'total_bandwidth_mbps': total_bandwidth,
                'vps_bandwidth_share_mbps': vps_bandwidth_share,
                'vps_share_percentage': self.vps_metrics['vps_share_upload_download'] * 100
            },
            'burnage_power_metrics': {
                'total_burnage_power_per_hour': total_burnage_power * 3600,
                'burnage_power_percentage': self.vps_metrics['burnage_power_percentage'] * 100,
                'burnage_revenue_per_hour': burnage_revenue_per_hour,
                'client_gross_earnings': total_gross_earnings,
                'vps_sustainability_ratio': burnage_revenue_per_hour / max(total_cost_per_hour, 1)
            },
            'cost_metrics': {
                'bandwidth_cost_per_hour': bandwidth_cost_per_hour,
                'server_maintenance_cost': self.vps_metrics['server_maintenance_cost'],
                'total_cost_per_hour': total_cost_per_hour
            },
            'revenue_metrics': {
                'burnage_power_revenue': burnage_revenue_per_hour,
                'traditional_revenue': continuous_earnings,
                'total_revenue_per_hour': total_revenue_per_hour,
                'profit_margin': total_revenue_per_hour - total_cost_per_hour,
                'burnage_coverage_ratio': burnage_revenue_per_hour / max(total_cost_per_hour, 1)
            },
            'efficiency_metrics': {
                'cost_per_client': total_cost_per_hour / max(total_clients, 1),
                'revenue_per_client': total_revenue_per_hour / max(total_clients, 1),
                'bandwidth_efficiency': total_bandwidth / max(total_clients, 1),
                'burnage_efficiency': total_burnage_power / max(total_clients, 1)
            },
            'sustainability_metrics': {
                'burnage_power_sustains_vps': burnage_revenue_per_hour >= total_cost_per_hour,
                'cost_coverage_percentage': (burnage_revenue_per_hour / max(total_cost_per_hour, 1)) * 100,
                'excess_revenue': max(0, total_revenue_per_hour - total_cost_per_hour)
            }
        }


# Example usage and integration functions
def create_sample_redemption_keys(engine: DinoEconomicsEngine) -> List[str]:
    """Create sample redemption keys for testing"""
    keys = []
    
    # DINO keys
    for amount in [100, 50, 25, 10]:
        key = engine.generate_redemption_key(
            RedemptionKeyType.DINO_REDEEM,
            TokenType.DINO,
            amount,
            expiry_hours=48
        )
        keys.append(key.key_code)
    
    # CROC keys
    for amount in [50, 25, 10, 5]:
        key = engine.generate_redemption_key(
            RedemptionKeyType.CROC_REDEEM,
            TokenType.CROC,
            amount,
            expiry_hours=72
        )
        keys.append(key.key_code)
    
    return keys


if __name__ == "__main__":
    # Test the economics system
    config = {}
    engine = DinoEconomicsEngine(config)
    
    # Register test clients
    engine.register_client("test_client_1", "premium_2")
    engine.register_client("test_client_2", "free")
    
    # Simulate bandwidth activity
    engine.update_bandwidth_metrics("test_client_1", 5.0, 10.0, 50.0, 100.0)
    engine.update_bandwidth_metrics("test_client_2", 2.0, 5.0, 25.0, 50.0)
    
    # Simulate torrent activity
    engine.record_torrent_activity(
        "test_client_1", "hash123", "Test Torrent",
        "download", 100 * 1024 * 1024, 3600, 5
    )
    
    # Award green eggs
    engine.award_green_eggs("test_client_1", "node_connection")
    
    # Generate redemption keys
    sample_keys = create_sample_redemption_keys(engine)
    print(f"Generated {len(sample_keys)} sample redemption keys")
    
    # Test key redemption
    if sample_keys:
        result = engine.redeem_key("test_client_2", sample_keys[0])
        print(f"Key redemption result: {result}")
    
    # Get client summary
    summary = engine.get_client_economics_summary("test_client_1")
    print(f"Client 1 summary: {json.dumps(summary, indent=2, default=str)}")
    
    # Get server metrics
    server_metrics = engine.get_vps_server_metrics()
    print(f"Server metrics: {json.dumps(server_metrics, indent=2, default=str)}")
    
    print("DINO/CROC economics system test completed!")