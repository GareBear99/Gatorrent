#!/usr/bin/env python3
"""Gatorrent client <-> pooled-server integration.

This is the wiring that makes the client's Live Network Status the
server-pool connection: the client runs a pooled_server.PeerNode
(opt-in, capped), announces/discovers through rendezvous seeds +
gossip, obeys forced-reset owner certificates, and reports pool
stats built from verified transfers only.

Trust model (unchanged from pooled_server.py):
  * pool_trust.json (pinned root + epoch-1 owner certificate + seeds)
    ships with the client once the owner has run init-root offline.
  * Without it the peer still runs and discovers, but trusts no owner,
    so it stores/serves nothing: connected, zero power, stated plainly
    in stats as trust_configured=False. No fake owner is invented.
  * The peer identity seed is generated once and stored 0600 in the
    app data dir, never in the repo.

Siphon -> crypto credit: verified bytes served by this peer earn DINO
credit and verified bytes fetched earn CROC credit, at the configured
siphon percentage, computed from receipts/served counters only. This
is local credit accounting for the economy; on-chain minting/claiming
is the token contracts' job and needs Gary's supply/treasury decision.
Nothing here mints anything.
"""
from __future__ import annotations

import json
import os
import threading
import time

from pooled_server import Identity, PeerNode, load_trust_config, peer_from_trust_config

DEFAULT_CAP_MBPS = 5.0          # Gary: 5 Mbps is the CAP, not the take
DEFAULT_SIPHON_PERCENT = 2.0


def _app_data_dir() -> str:
    base = os.environ.get("GATORRENT_DATA_DIR") or os.path.expanduser("~/.gatorrent")
    os.makedirs(base, exist_ok=True)
    return base


def load_or_create_identity(data_dir: str | None = None) -> Identity:
    """Persistent peer identity; seed file 0600, created once."""
    d = data_dir or _app_data_dir(); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "pool-identity.seed")
    if os.path.exists(path):
        with open(path, "rb") as f:
            seed = bytes.fromhex(f.read().decode().strip())
        return Identity(seed)
    ident = Identity()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(ident.seed.hex())
    return ident


class PoolClient:
    """One client's pool connection. Start/stop/stats; thread-safe."""

    def __init__(self, cfg: dict | None = None, data_dir: str | None = None,
                 trust_path: str | None = None, host: str = "0.0.0.0",
                 port: int = 0, discovery_interval: float = 60.0):
        cfg = cfg or {}
        self.opted_in = bool(cfg.get("pool_opt_in", True))
        self.cap_mbps = float(cfg.get("pool_cap_mbps", DEFAULT_CAP_MBPS))
        self.siphon_percent = float(cfg.get("siphon_percentage",
                                            DEFAULT_SIPHON_PERCENT))
        self.data_dir = data_dir or _app_data_dir()
        self.discovery_interval = discovery_interval
        self.trust_configured = False
        self.seeds: list = []
        self.peer: PeerNode | None = None
        self._started_at: float | None = None
        self._lock = threading.Lock()
        self._fetched_verified_bytes = 0
        self._prestarted = False

        if not self.opted_in:
            return
        identity = load_or_create_identity(self.data_dir)
        rate_bps = self.cap_mbps * 1_000_000 / 8.0
        trust_path = trust_path or cfg.get("pool_trust_path") or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "pool_trust.json")
        state_path = os.path.join(self.data_dir, "pool-trust-state.json")
        if os.path.exists(trust_path):
            config = load_trust_config(trust_path)
            self.seeds = [tuple(s) for s in config.get("rendezvous_seeds", [])]
            self.peer = peer_from_trust_config(
                identity, config, rate_bps=rate_bps, host=host, port=port,
                state_path=state_path, auto_discover=False)
            self._prestarted = True  # peer_from_trust_config starts it
            self.trust_configured = True
        else:
            # No pinned root shipped yet: discover-only, trusts no owner,
            # serves nothing. Honest zero power until init-root is done.
            self.peer = PeerNode(identity, trusted_owner=None,
                                 rate_bps=rate_bps, host=host, port=port,
                                 state_path=state_path)

    # -- lifecycle ------------------------------------------------------
    def start(self) -> "PoolClient":
        if self.peer is not None and self._started_at is None:
            if not self._prestarted:
                self.peer.start()
            self.peer.start_auto_discovery(self.seeds,
                                           interval=self.discovery_interval)
            self._started_at = time.time()
        return self

    def stop(self) -> None:
        if self.peer is not None and self._started_at is not None:
            try:
                self.peer.stop()
            finally:
                self._started_at = None

    @property
    def address(self):
        return self.peer.address if self.peer else None

    # -- siphon credit ----------------------------------------------------
    def note_fetched_verified(self, nbytes: int) -> None:
        """Record bytes this client fetched and hash-verified (CROC side)."""
        with self._lock:
            self._fetched_verified_bytes += int(nbytes)

    def credit(self) -> dict:
        """Local DINO/CROC credit from verified bytes only.

        DINO: siphon % of verified bytes this peer served (seeding side).
        CROC: siphon % of verified bytes this client fetched (download
        side). 1 credit unit = 1 MB of siphoned verified bandwidth.
        """
        served = self.peer.stats["bytes_served"] if self.peer else 0
        with self._lock:
            fetched = self._fetched_verified_bytes
        frac = self.siphon_percent / 100.0
        return {
            "dino_credit": round(served * frac / 1_000_000, 6),
            "croc_credit": round(fetched * frac / 1_000_000, 6),
            "verified_bytes_served": served,
            "verified_bytes_fetched": fetched,
            "siphon_percent": self.siphon_percent,
        }

    # -- stats for Live Network Status / website keys ---------------------
    def stats(self) -> dict:
        if self.peer is None:
            return {"pool_connected": False, "pool_opted_in": False,
                    "pool_peers_online": 0, "pool_peers_known": 0,
                    "total_clients": 0, "total_bandwidth_mbps": 0.0,
                    "trust_configured": False, "cap_mbps": self.cap_mbps}
        known = len(self.peer.known_peers)
        # Online = known peers + self (self is in the pool by running).
        online = known + 1
        served = self.peer.stats["bytes_served"]
        elapsed = max(1.0, time.time() - (self._started_at or time.time()))
        verified_mbps = round(served * 8 / 1_000_000 / elapsed, 4)
        return {
            "pool_connected": self._started_at is not None,
            "pool_opted_in": True,
            "trust_configured": self.trust_configured,
            "owner_epoch": self.peer.owner_epoch,
            "pool_peers_online": online,
            "pool_peers_known": known,
            "cap_mbps": self.cap_mbps,
            "verified_bytes_served": served,
            "verified_mbps_avg": verified_mbps,
            "rejected": self.peer.stats["rejected"],
            # keys the existing UI / website block already read:
            "total_clients": online,
            "total_bandwidth_mbps": verified_mbps,
            "network_capacity_gbh": round(served / elapsed * 3600 / 1e9, 4),
            "credit": self.credit(),
            "last_updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }


def start_pool_client(cfg: dict | None = None, **kw) -> PoolClient:
    """Main.py entry point: never raises into the GUI."""
    try:
        return PoolClient(cfg, **kw).start()
    except Exception:
        # A pool failure must not take the downloader down; stats()
        # on the returned object reports disconnected honestly.
        client = PoolClient.__new__(PoolClient)
        client.opted_in = False
        client.cap_mbps = DEFAULT_CAP_MBPS
        client.siphon_percent = DEFAULT_SIPHON_PERCENT
        client.trust_configured = False
        client.seeds = []
        client.peer = None
        client._started_at = None
        client._lock = threading.Lock()
        client._fetched_verified_bytes = 0
        client._prestarted = False
        return client
