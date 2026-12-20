#!/usr/bin/env python3
"""Gatorrent client: live pooled service, inherent pool feeding.

There is no central pickup server. Users' live pooled connections
themselves form and stay up the service: presence and verified
transfer feed egging/siphon, and pooled runoff from whoever is
online keeps the service up. Gary never runs Gatorrent as the
owner, and this client contains no owner mode: publishing is the
standalone offline admin tool (admin_publish.py, never imported
here) exporting a static seed bundle. The first holders import
that bundle (bootstrap_bundle.py, minimal bootstrap only), retain
the verified bytes, and from then on the live pool serves content
peer-to-peer. Fetch is pool-first; the static bundle is touched
only when no live peer can serve the content.

Pool feeding is inherent while using/downloading in Gatorrent.
There is no separate pre-opt-in seed gate and no seed checkbox to
tick before the pool works. The first-use disclosure (terms +
tutorial + Settings wording, POOL_FEEDING_DISCLOSURE below) states
plainly that while downloading/using, the client feeds the pool up
to the disclosed rates (tiny 0.111111 Mbps live-connection flow;
download/seeding transfer connections may stack only up to
5 Mbps total in aggregate; fixed 2% siphon),
that live presence itself feeds egging/siphon within bounded
anti-farm tiers, that the user's public IP address and listening
port are visible to peers it feeds, that the minimal bootstrap
(discovery phone book / static bundle host) sees the client's IP
address on first contact, and that Settings can lower the cap or
stop pool feeding (``pool_feeding_enabled=False``). Legacy
``pool_opt_in`` / ``pool_peer_serving_consent`` config keys are
ignored: they neither gate nor enable feeding.

Presence egging/siphon: even one user online with no downloads
feeds from live connection presence itself. Accrual is local,
monotonic-clock, single-stream per identity, checkpoint-capped,
and bounded by earning_ledger.presence_siphon_mb (1.0 siphon-MB
per hour = 2% of 0.111111 Mbps live flow, diminishing tiers, zero
after 8 credited hours/day, scaled by cap and siphon). It needs
no heartbeat traffic beyond the existing discovery keepalive
(TCP announce/discover cadence; HTTPS discovery event-driven).
Verified download/seed bytes add more on top. Rates are proposed
in-platform validation rates; no token value is stated or
implied, and local presence accrual alone is not proof for any
future token claim.

Trust model: pool_trust.json (pinned root + owner certificate +
bootstrap routing, public keys only) ships with the client once
Gary has run the offline admin init and exported a bundle.
Without it the client still runs and presence still accrues, but
it trusts no owner signing key, so it stores/serves no pool
content and bundle import refuses: stated plainly in stats as
trust_configured=False. No fake owner is invented. The user peer
identity seed is generated once and stored 0600 in the app data
dir, never in the repo.
"""
from __future__ import annotations

import json
import os
import threading
import time

from pooled_server import (Identity, Manifest, PeerNode, PeerPool,
                           fetch_discovery_bootstrap, load_trust_config,
                           peer_from_trust_config)
from nat_port_mapping import UPnPPortMapper
from pool_economy import EggQueue, SlotAllocator, extra_runoff_mbps
from earning_ledger import (EarningLedger, live_connection_flow_mbps,
                            presence_rate_mb_per_hour,
                            presence_siphon_mb)

# First-use disclosure wording. Terms, tutorial, and Settings all
# carry this substance; there is no separate seed opt-in step.
POOL_FEEDING_DISCLOSURE = (
    "There is no central server: Gatorrent users' live pooled "
    "connections are the service; the owner does not run "
    "Gatorrent and no owner connection exists. Your "
    "contributional status is stopped, offline, linked "
    "(live presence alone), or contributing (verified "
    "transfer on top of presence); nobody online means "
    "nobody detected. While you are downloading or "
    "using Gatorrent, your client feeds the pool automatically, "
    "with a tiny constant live-connection flow (about "
    "0.111111 Mbps; stream actually taken is 0.002222 Mbps "
    "per linked client at the fixed 2% siphon, plus 2% of "
    "measured transfer), while download/seeding transfer "
    "connections may stack only up to 5 Mbps total in "
    "aggregate, with a fixed 2% siphon, and "
    "your live presence itself feeds egging/siphon within "
    "bounded daily tiers even when you are not downloading. "
    "Peers your client feeds can see your public IP address and "
    "listening port and connect directly to you. First contact "
    "uses a minimal bootstrap (a discovery phone book and a "
    "static seed bundle) which sees your IP address; ordinary "
    "pool use does not contact it. There is no separate seeding "
    "opt-in: feeding the pool is part of using Gatorrent. To make "
    "your listening port reachable behind a home router, Gatorrent "
    "may ask the router for a temporary UPnP port mapping; you can "
    "turn that off in Settings. In Settings you can also lower the "
    "pool cap or stop pool feeding.")
DEFAULT_CAP_MBPS = 5.0          # Gary: 5 Mbps is the CAP, not the take
DEFAULT_SIPHON_PERCENT = 2.0
LEDGER_BATCH_SECONDS = 30.0  # min seconds between earning-ledger records
LEDGER_BATCH_BYTES = 10_000_000  # ...or this much verified delta
PRESENCE_CHECKPOINT_MAX_SECONDS = 3600.0  # per-accrual bound


def _app_data_dir() -> str:
    # One state home: pool identity/ledger/trust live beside the main
    # app data (~/.eerie_torrenter), not a second hidden directory.
    # Legacy ~/.gatorrent files are moved once, never copied, so the
    # identity seed exists in exactly one place afterwards.
    env = os.environ.get("GATORRENT_DATA_DIR")
    base = env or os.path.join(os.path.expanduser("~/.eerie_torrenter"),
                               "pool")
    os.makedirs(base, exist_ok=True)
    if not env:
        legacy = os.path.expanduser("~/.gatorrent")
        for name in ("pool-identity.seed", "earning-ledger.jsonl",
                     "pool-trust-state.json"):
            src, dst = os.path.join(legacy, name), os.path.join(base, name)
            if os.path.exists(src) and not os.path.exists(dst):
                try:
                    os.replace(src, dst)
                except OSError:
                    pass
    return base


def load_or_create_identity(data_dir: str | None = None) -> Identity:
    """Persistent peer identity; seed file 0600, created once."""
    d = data_dir or _app_data_dir(); os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "pool-identity.seed")
    if os.path.exists(path):
        try:
            os.chmod(path, 0o600)
            with open(path, "rb") as f:
                seed = bytes.fromhex(f.read().decode().strip())
            if len(seed) != 32:
                raise ValueError("bad seed length")
            return Identity(seed)
        except Exception:
            # Quarantine corrupt identity instead of dying silently;
            # a fresh identity is created and the damage is visible.
            try:
                os.replace(path, path + ".corrupt-" + str(int(time.time())))
            except OSError:
                pass
    ident = Identity()
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return load_or_create_identity(d)  # create race: re-read winner
    with os.fdopen(fd, "w") as f:
        f.write(ident.seed.hex())
        f.flush()
        os.fsync(f.fileno())
    return ident


class PoolClient:
    """One client's pool connection. Start/stop/stats; thread-safe."""

    def __init__(self, cfg: dict | None = None, data_dir: str | None = None,
                 trust_path: str | None = None, host: str = "0.0.0.0",
                 port: int = 0, discovery_interval: float = 600.0,
                 allow_loopback_credit_for_drill: bool = False):
        cfg = cfg or {}
        # Inherent pool feeding (Gary, 2026-12-12): on by default
        # while using/downloading, disclosed at first use, bounded
        # by the cap below. Settings stops it explicitly with
        # pool_feeding_enabled=False; legacy opt-in/consent keys are
        # ignored and never gate feeding.
        self.feeding_enabled = cfg.get("pool_feeding_enabled", True) \
            is not False
        self.bootstrap_urls = list(cfg.get("bootstrap_urls") or [])
        self._allow_loopback_bootstrap = bool(
            cfg.get("allow_private_rendezvous_seeds", False))
        # Test harnesses simulating distinct remote peers on loopback
        # opt in through this constructor argument only. It is not a
        # config key, so a shipped client cannot enable same-machine
        # Sybil earning from settings/config.
        self._allow_loopback_credit_for_drill = bool(
            allow_loopback_credit_for_drill)
        self.cap_mbps = float(cfg.get("pool_cap_mbps", DEFAULT_CAP_MBPS))
        self.siphon_percent = float(cfg.get("siphon_percentage",
                                            DEFAULT_SIPHON_PERCENT))
        # Gary: download+seeding stack never beyond 5 Mbps total;
        # Settings/config can only lower the aggregate ceiling.
        self.cap_mbps = min(self.cap_mbps, DEFAULT_CAP_MBPS)
        if not (0 < self.cap_mbps <= DEFAULT_CAP_MBPS):
            raise ValueError("pool_cap_mbps must be in (0, 5]")
        if not (0 <= self.siphon_percent <= 100):
            raise ValueError("siphon_percentage must be in [0, 100]")
        self.data_dir = data_dir or _app_data_dir()
        self.discovery_interval = discovery_interval
        self.trust_configured = False
        self.seeds: list = []
        self.discovery_urls: list = []
        self.discovery_cache_seconds = float(cfg.get('discovery_cache_seconds', 1800.0))
        self._bootstrap_enabled = bool(cfg.get('discovery_bootstrap_enabled', False))
        self._bootstrap_url = cfg.get('discovery_bootstrap_url')
        self.upnp_enabled = cfg.get("pool_upnp_enabled", True) is not False
        self._upnp_mapper = None
        self._upnp_mapping = None
        self._upnp_status = "disabled" if not self.upnp_enabled else "pending"
        self._upnp_stop = threading.Event()
        self._upnp_thread = None
        self.peer: PeerNode | None = None
        self._started_at: float | None = None
        self._lock = threading.Lock()
        self._fetched_verified_bytes = 0
        self._trusted_owner = None
        self._root_public = None
        self._pool_id = "gatorrent"
        self._owner_epoch = 0
        self._prestarted = False
        # Pi model: in-platform earning ledger, hash-chained,
        # raw verified amounts recorded; crypto deployment deferred until
        # earned amounts validate. Balances are NOT crypto, no promised value.
        os.makedirs(self.data_dir, exist_ok=True)
        self.ledger = EarningLedger(os.path.join(self.data_dir, "earning-ledger.jsonl"), cap_mbps=self.cap_mbps, siphon_percent=self.siphon_percent)
        self._ledger_served = 0
        self._ledger_fetched = 0
        self._ledger_seq = 0
        self._ledger_at = time.time()
        self._stats_snapshot = None
        self.egg_queue = EggQueue()
        self.slot_allocator = SlotAllocator()
        # Presence accrual state: one stream per identity, monotonic.
        self._presence_last_mono = None
        self._presence_day = time.strftime("%Y-%m-%d", time.gmtime())
        bal0 = self.ledger.balances.get(self._ledger_peer_id(), {})
        if bal0.get("presence_day") == self._presence_day:
            self._presence_day_seconds = float(
                bal0.get("presence_day_seconds", 0.0))
        else:
            self._presence_day_seconds = 0.0
        self._presence_pending_seconds = 0.0
        self._presence_pending_mb = 0.0
        self._presence_session_seconds = 0.0

        if not self.feeding_enabled:
            # Settings stop: still load trust (public material) so
            # bootstrap import works with pool feeding stopped.
            # No peer socket, no announcement, no listening port.
            trust_path0 = trust_path or cfg.get("pool_trust_path") or os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "pool_trust.json")
            if os.path.exists(trust_path0):
                config = load_trust_config(
                    trust_path0,
                    allow_private_seeds=bool(
                        cfg.get("allow_private_rendezvous_seeds", False)))
                self.trust_configured = True
                self._trusted_owner = config["certificate"]["owner"]
                self._root_public = config["root_public"]
                self._pool_id = config.get("pool_id", "gatorrent")
                self._owner_epoch = config["certificate"]["epoch"]
                if not self.bootstrap_urls:
                    self.bootstrap_urls = list(config.get('bootstrap_urls', []))
            return
        identity = load_or_create_identity(self.data_dir)
        rate_bps = self.cap_mbps * 1_000_000 / 8.0
        trust_path = trust_path or cfg.get("pool_trust_path") or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "pool_trust.json")
        state_path = os.path.join(self.data_dir, "pool-trust-state.json")
        if os.path.exists(trust_path):
            config = load_trust_config(trust_path, allow_private_seeds=bool(cfg.get("allow_private_rendezvous_seeds", False)))
            self.seeds = [tuple(s) for s in config.get("rendezvous_seeds", [])]
            self.discovery_urls = list(cfg.get('discovery_urls') or config.get('discovery_urls', []))
            if not self.bootstrap_urls:
                self.bootstrap_urls = list(config.get('bootstrap_urls', []))
            self.peer = peer_from_trust_config(
                identity, config, rate_bps=rate_bps, host=host, port=port,
                state_path=state_path, auto_discover=False,
                allow_loopback_earning=(
                    self._allow_loopback_credit_for_drill))
            self._prestarted = True  # peer_from_trust_config starts it
            self.trust_configured = True
            self._root_public = config["root_public"]
            self._pool_id = config.get("pool_id", "gatorrent")
            self._owner_epoch = self.peer.owner_epoch
        else:
            # No pinned root shipped yet: trusts no owner signing
            # key, serves no pool content. Honest zero pool power
            # until Gary runs the offline admin init and ships trust.
            self.peer = PeerNode(
                identity, trusted_owner=None, rate_bps=rate_bps,
                host=host, port=port, state_path=state_path,
                allow_loopback_earning=(
                    self._allow_loopback_credit_for_drill))

    def _restore_presence_day(self) -> None:
        bal = self.ledger.balances.get(self._ledger_peer_id(), {})
        if bal.get("presence_day") == self._presence_day:
            self._presence_day_seconds = float(
                bal.get("presence_day_seconds", 0.0))

    def _ledger_peer_id(self) -> str:
        return (self.peer.identity.public.hex()[:16]
                if getattr(self, "peer", None) else "local")

    def _presence_live(self) -> bool:
        return bool(self.feeding_enabled and self.peer is not None
                    and self._started_at is not None
                    and self.peer.is_live())

    def _accrue_presence(self, now_mono=None, now_wall=None) -> float:
        """Accrue bounded presence siphon for live time since the
        last checkpoint. Returns siphon-MB accrued. No network
        traffic: verified live presence is the running peer socket
        plus the existing discovery keepalive, measured honestly
        on a monotonic clock (suspend does not accrue on Linux
        CLOCK_MONOTONIC), capped per checkpoint and per day."""
        now_mono = time.monotonic() if now_mono is None else now_mono
        now_wall = time.time() if now_wall is None else now_wall
        with self._lock:
            day = time.strftime("%Y-%m-%d", time.gmtime(now_wall))
            if day != self._presence_day:
                self._presence_day = day
                self._presence_day_seconds = 0.0
            if self._presence_last_mono is None:
                self._presence_last_mono = now_mono
                return 0.0
            elapsed = now_mono - self._presence_last_mono
            self._presence_last_mono = now_mono
            if elapsed <= 0 or not self._presence_live():
                return 0.0
            elapsed = min(elapsed, PRESENCE_CHECKPOINT_MAX_SECONDS)
            mb, credited = presence_siphon_mb(
                elapsed, self._presence_day_seconds,
                self.cap_mbps, self.siphon_percent)
            if credited <= 0:
                return 0.0
            self._presence_day_seconds += credited
            self._presence_session_seconds += credited
            self._presence_pending_seconds += credited
            self._presence_pending_mb += mb
            return mb

    def presence_stats(self) -> dict:
        bal = {}
        if getattr(self, "ledger", None) is not None:
            bal = self.ledger.balances.get(self._ledger_peer_id(), {})
        rate = (presence_rate_mb_per_hour(
            self._presence_day_seconds, self.cap_mbps,
            self.siphon_percent) if self._presence_live() else 0.0)
        return {
            "presence_live": self._presence_live(),
            "presence_rate_siphon_mb_per_hour": round(rate, 6),
            "presence_siphon_mbps_current": round(
                rate * 8 / 3600.0, 6),
            "presence_day_seconds": round(
                self._presence_day_seconds, 3),
            "presence_day_cap_seconds": 8 * 3600.0,
            "presence_capped": self._presence_day_seconds
                >= 8 * 3600.0,
            "presence_session_seconds": round(
                self._presence_session_seconds, 3),
            "presence_seconds_total": round(
                float(bal.get("presence_seconds", 0.0))
                + self._presence_pending_seconds, 3),
            "presence_siphon_mb_total": round(
                float(bal.get("presence_siphon_mb", 0.0))
                + self._presence_pending_mb, 9),
        }

    # -- lifecycle ------------------------------------------------------
    def start(self) -> "PoolClient":
        if self.peer is not None and self._started_at is None:
            if not self._prestarted:
                self.peer.start()
            self._start_upnp()
            self.peer.start_auto_discovery(
                self.seeds, interval=self.discovery_interval,
                discovery_urls=self.discovery_urls)
            self._started_at = time.time()
            self._restore_presence_day()
            self._presence_last_mono = time.monotonic()
            if self._bootstrap_enabled and not self.discovery_urls:
                threading.Thread(target=self._bootstrap_discovery,
                                 daemon=True).start()
        return self


    def _start_upnp(self) -> None:
        """Ask the LAN router for a temporary TCP mapping, off-thread.

        Loopback/test listeners never touch the router. Failure is
        recorded in stats and leaves direct-only behaviour unchanged;
        success sets the announcement's external port and re-announces.
        The mapping is renewed at half its lease and deleted on stop.
        """
        if not self.upnp_enabled or self.peer is None:
            self._upnp_status = "disabled"
            return
        if self.peer.host in ("127.0.0.1", "::1", "localhost"):
            self._upnp_status = "loopback"
            return
        self._upnp_stop.clear()
        self._upnp_status = "pending"

        def run():
            mapper = UPnPPortMapper(timeout=2.0, lease_seconds=3600)
            self._upnp_mapper = mapper
            try:
                mapping = mapper.map_tcp(self.peer.port)
            except Exception:
                self._upnp_status = "unavailable"
                return
            if self._upnp_stop.is_set():
                mapper.delete(mapping)
                return
            self._upnp_mapping = mapping
            self._upnp_status = "mapped"
            try:
                self.peer.notify_address_changed(
                    mapping.external_ip, self.discovery_urls,
                    public_port=mapping.external_port)
            except Exception:
                pass
            while not self._upnp_stop.is_set():
                lease = mapping.lease_seconds or 3600
                if self._upnp_stop.wait(max(30.0, lease / 2.0)):
                    break
                try:
                    mapping = mapper.renew(mapping)
                    self._upnp_mapping = mapping
                    self._upnp_status = "mapped"
                    self.peer.notify_address_changed(
                        mapping.external_ip, self.discovery_urls,
                        public_port=mapping.external_port)
                except Exception:
                    self._upnp_status = "renewal_failed"
                    break

        self._upnp_thread = threading.Thread(
            target=run, daemon=True, name="gatorrent-upnp")
        self._upnp_thread.start()

    def _stop_upnp(self) -> None:
        self._upnp_stop.set()
        mapping, self._upnp_mapping = self._upnp_mapping, None
        if mapping is not None and self._upnp_mapper is not None:
            try:
                self._upnp_mapper.delete(mapping)
            except Exception:
                pass
        if self.peer is not None:
            self.peer.public_port = None
            self.peer._own_announcement = None
        if self._upnp_status == "mapped":
            self._upnp_status = "stopped"

    def notify_address_changed(self, public_host=None):
        if self.peer is not None:
            return self.peer.notify_address_changed(
                public_host, self.discovery_urls)
        return []

    def discover_on_demand(self, force=False):
        if self.peer is not None:
            return self.peer.discover_on_demand(
                self.discovery_urls, force=force,
                cache_seconds=self.discovery_cache_seconds)
        return []

    def _bootstrap_discovery(self):
        """Fetch static Pages bootstrap in background; never block UI.

        Disabled bootstrap (the pre-deploy state) changes nothing.
        Enabled bootstrap supplies the Worker URL for one event-driven
        bootstrap sync; no periodic heartbeat follows."""
        try:
            kwargs = {"timeout": 10.0}
            if self._bootstrap_url:
                kwargs["url"] = self._bootstrap_url
            boot = fetch_discovery_bootstrap(**kwargs)
        except Exception:
            return
        if not boot.get("enabled") or self.peer is None:
            return
        self.discovery_urls = [boot["discovery_url"]]
        self.discovery_cache_seconds = float(boot["cache_seconds"])
        try:
            self.peer.sync_https(self.discovery_urls)
        except Exception:
            pass

    @property
    def trusted_owner(self):
        if self.peer is not None:
            return self.peer.trusted_owner
        return self._trusted_owner

    def sync_bootstrap_certificate(self) -> bool:
        """Adopt a higher-epoch root-signed owner certificate from
        the static bootstrap bundle, if one is exported there. This
        is how an admin reset reaches users without a central
        server: admin tool -> static bundle / discovery / gossip ->
        client, with no owner-to-user connection. Failures are
        non-fatal (the pinned certificate keeps working); returns
        True only when the trusted signer actually switched."""
        if not self.trust_configured or not self.bootstrap_urls \
                or not self._root_public:
            return False
        from bootstrap_bundle import BootstrapBundle
        for url in self.bootstrap_urls[:8]:
            try:
                cert = BootstrapBundle(
                    url,
                    allow_loopback_http=self._allow_loopback_bootstrap,
                    timeout=3.0, retries=1).fetch_certificate()
            except Exception:
                continue
            if cert is None or not cert.valid(self._root_public,
                                              self._pool_id):
                continue
            if self.peer is not None:
                switched = self.peer.apply_certificate(cert.to_dict())
                self._owner_epoch = self.peer.owner_epoch
                return switched
            if cert.epoch > self._owner_epoch:
                self._trusted_owner = cert.owner
                self._owner_epoch = cert.epoch
                return True
            return False
        return False

    def fetch_manifest(self, manifest) -> bytes:
        """Fetch an owner-signed manifest, live pool first.

        The pooled connections are the service: known live peers
        (and this client's own retained copy) are tried first, and
        verified peer bytes earn fetched-side credit. Only when no
        live peer can serve the content does the client import the
        static bootstrap seed bundle; those bytes are hash-verified
        byte-exact, mint no byte credit, and are retained so this
        client becomes a holder feeding the pool. With pool feeding
        stopped in Settings there is no peer socket and no presence
        accrual, but bootstrap import still works."""
        if not self.trust_configured or not self.trusted_owner:
            raise RuntimeError("pool trust not configured; cannot fetch")
        self.sync_bootstrap_certificate()
        if isinstance(manifest, dict):
            manifest = Manifest.from_dict(manifest)
        if not manifest.valid(self.trusted_owner):
            raise ValueError("manifest not signed by trusted owner / expired")
        pool_error = None
        if self.peer is not None:
            peers = [a.address for a in self.peer.known_peers.values()]
            if not peers and self.discovery_urls:
                # Real work needs peers: one cached/on-demand
                # discovery sync, never a background heartbeat.
                self.peer.discover_on_demand(
                    self.discovery_urls,
                    cache_seconds=self.discovery_cache_seconds)
                peers = [a.address
                         for a in self.peer.known_peers.values()]
            if self.peer.store:
                peers.append(self.address)
            if peers:
                try:
                    pool = PeerPool(receiver=self.peer.identity,
                                    peers=peers,
                                    pool_id=self.peer.pool_id,
                                    transfer_bucket=self.peer.bucket,
                                    self_address=self.address,
                                    discovery_urls=tuple(self.discovery_urls),
                                    resume_dir=os.path.join(
                                        self.data_dir,
                                        "pool-fetch-resume"),
                                    allow_loopback_credit=(
                                        self._allow_loopback_credit_for_drill))
                    data = pool.fetch(manifest,
                                      receiver=self.peer.identity)
                    # Only bytes served by someone else earn
                    # fetched-side credit; moving bytes to yourself
                    # mints nothing.
                    self.note_fetched_verified(
                        pool.last_fetch_receipted_bytes)
                    self.credit(force=True)
                    return data
                except Exception as e:
                    pool_error = e
        if self.bootstrap_urls:
            from bootstrap_bundle import BootstrapBundle
            last = None
            for url in self.bootstrap_urls[:8]:
                try:
                    bundle = BootstrapBundle(
                        url,
                        allow_loopback_http=(
                            self._allow_loopback_bootstrap))
                    data, _accounting = bundle.fetch(
                        manifest, self.trusted_owner)
                    if self.peer is not None:
                        try:
                            self.peer.store_verified(manifest, data)
                        except Exception:
                            pass  # storage cap: download still succeeds
                    return data  # bootstrap seed: zero byte credit
                except Exception as e:
                    last = e
            raise RuntimeError(
                f"no live peer could serve it ({pool_error}) and "
                f"bootstrap bundle import failed: {last}")
        raise RuntimeError(
            "no live peer could serve it and no bootstrap bundle "
            f"is configured ({pool_error}); with no user online "
            "holding it, the content is unavailable")

    def stop(self) -> None:
        try:
            self._accrue_presence()
            self.credit(force=True)  # flush presence + verified deltas
        except Exception:
            pass
        self._stop_upnp()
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

    def credit(self, force: bool = False) -> dict:
        """Local egging/siphon credit: presence plus verified bytes.

        Presence: bounded siphon-MB from live connection presence
        itself (earning_ledger tiers), earning eggs + DINO.
        DINO also: siphon % of verified bytes served (seed side).
        CROC: siphon % of verified bytes fetched from peers only.
        Bootstrap-bundle bytes mint no byte credit. In-platform
        accounting only; no token value is stated or implied.
        """
        self._accrue_presence()
        served = self.peer.stats["bytes_served"] if self.peer else 0
        with self._lock:
            fetched = self._fetched_verified_bytes
        frac = self.siphon_percent / 100.0
        # Persist new verified deltas into the earning ledger (eggs +
        # in-platform DINO/CROC at validated rates, never 1 credit = 1 coin).
        with self._lock:
            d_served = served - self._ledger_served
            d_fetched = fetched - self._ledger_fetched
            # Batch ledger persistence: stats() polls credit() as
            # often as every second, and each record is an
            # open/write/fsync/close (~316 B) -- at 1 Hz that is an
            # fsync a second on the caller's (GUI) thread and
            # ~27 MB/day of ledger. Record at most every 30 s (or
            # 10 MB of delta, first record immediate); stop()/fetch force
            # unrecorded deltas stay in the markers, never lost.
            _now0 = time.time()
            _due = (force or self._ledger_seq == 0
                    or _now0 - self._ledger_at >= LEDGER_BATCH_SECONDS
                    or d_served + d_fetched >= LEDGER_BATCH_BYTES)
            p_seconds = self._presence_pending_seconds
            p_mb = self._presence_pending_mb
            if _due and (d_served > 0 or d_fetched > 0
                         or p_seconds > 0):
                self._ledger_seq += 1
                peer_id = self.peer.identity.public.hex()[:16] if self.peer else "local"
                now = time.time()
                recorded = True
                if self.ledger is not None:
                    try:
                        self.ledger.record(
                            peer_id, served=max(d_served, 0),
                            fetched=max(d_fetched, 0),
                            nonce=f"{peer_id}-{int(now*1000)}-{self._ledger_seq}",
                            elapsed_s=max(now - self._ledger_at, 0.001),
                            presence_seconds=p_seconds,
                            presence_siphon_mb=p_mb,
                            presence_day=self._presence_day)
                    except ValueError:
                        # A legitimate burst (bucket holds 1s of cap)
                        # can exceed the ledger's cap rate over a short
                        # accounting window. Defer the delta — markers
                        # stay put, so the next credit() retries once
                        # the window is long enough — instead of
                        # raising into stats()/the GUI and losing it.
                        recorded = False
                if recorded:
                    # Egg departures queue for hatching from the
                    # same verified siphon the ledger recorded:
                    # presence + served feed DINO-side, fetched
                    # feeds CROC-side, who-fed-what preserved.
                    _frac = self.siphon_percent / 100.0
                    for _src, _mb in (
                            ("presence", p_mb),
                            ("served", max(d_served, 0) * _frac / 1e6),
                            ("fetched", max(d_fetched, 0) * _frac / 1e6)):
                        if _mb > 0:
                            try:
                                self.egg_queue.feed(
                                    peer_id, _src, _mb)
                            except ValueError:
                                pass  # queue bound: ledger stands
                    self._ledger_at = now
                    self._ledger_served = served
                    self._ledger_fetched = fetched
                    self._presence_pending_seconds = 0.0
                    self._presence_pending_mb = 0.0
            bal = dict((self.ledger.balances if self.ledger else {}).get(
                self.peer.identity.public.hex()[:16] if self.peer else "local",
                {"eggs": 0.0, "dino": 0.0, "croc": 0.0, "siphon_mb": 0.0}))
        return {
            "dino_credit": round(served * frac / 1_000_000, 6),
            "croc_credit": round(fetched * frac / 1_000_000, 6),
            "verified_bytes_served": served,
            "verified_bytes_fetched": fetched,
            "siphon_percent": self.siphon_percent,
            # In-platform balances (not crypto):
            "eggs": bal.get("eggs", 0.0),
            "dino_in_platform": bal.get("dino", 0.0),
            "croc_in_platform": bal.get("croc", 0.0),
            "siphon_mb_total": bal.get("siphon_mb", 0.0),
            **self.presence_stats(),
        }

    def runoff(self) -> dict:
        """Extra pooled runoff owner/slot use may allocate."""
        st = self.stats()
        return extra_runoff_mbps(
            st["detected_clients"], self.cap_mbps,
            st["verified_mbps_current"], self.siphon_percent)

    def allocate_slot(self, grant: dict) -> dict:
        """Allocate an owner-signed slot grant against extra
        runoff. Owner contacts nobody; refusal when runoff is
        short, grant forged/expired, or replayed. No slot sold."""
        if not self.trusted_owner:
            raise RuntimeError("pool trust not configured")
        return self.slot_allocator.allocate(
            grant, self.trusted_owner, self.runoff())

    def hatch_and_crack(self):
        """Hatch one queued whole egg and crack it to a final
        receipt, or None while departures still queue."""
        return self.egg_queue.hatch_and_crack()

    def contributional_status(self, detected_clients: int = 0,
                              current_mbps: float = 0.0) -> dict:
        """Simple contributional status (Gary, 2026-12-12).

        Each client links into the pool of connectivity and its
        status reflects presence/contribution/runoff/egging:
          stopped      Settings stopped pool feeding; not linked,
                       no presence, detects nobody.
          offline      not live; detects nobody. Nobody online,
                       nobody detected: detection comes only from
                       live pooled clients, never a central server.
          linked       live in the pool; presence itself feeds
                       egging/siphon even with no downloads and
                       no other user online.
          contributing live and verified transfer (served and/or
                       peer-fetched bytes) adds on top of presence.
        Flow model (Gary correction 2026-12-12): constant
        presence flow is ONLY the tiny live-connection amount,
        0.111111 Mbps per linked client at defaults, pooled
        across detected live clients as the server. It is NOT
        the 5 Mbps cap. Transfer flow is separate: verified
        download/seed serving may use up to cap_mbps (5 Mbps
        default), enforced by the peer token bucket, and its
        current measured rate is reported separately. Siphon is
        fixed 2%: live siphon flow is 0.002222 Mbps/client at
        full presence rate (1.0 siphon-MB/hour before tiers);
        transfer siphon is 2% of measured transfer rate.
        Status: stopped/offline flow 0; linked = live flow with
        presence only; contributing = live flow plus verified
        transfer. O(1), never blocks on network.
        """
        served = self.peer.stats["bytes_served"] if self.peer else 0
        with self._lock:
            fetched = self._fetched_verified_bytes
        live = self._presence_live()
        if not self.feeding_enabled:
            status = "stopped"
        elif not live:
            status = "offline"
        elif served > 0 or fetched > 0 or current_mbps > 0:
            status = "contributing"
        else:
            status = "linked"
        detected = detected_clients if live else 0
        presence = self.presence_stats()
        live_flow = (live_connection_flow_mbps(
            self.cap_mbps, self.siphon_percent) if live else 0.0)
        pool_live_flow = detected * live_flow
        transfer_flow = (min(max(current_mbps, 0.0), self.cap_mbps)
                         if live else 0.0)
        return {
            "contributional_status": status,
            "linked": live,
            "detected_clients": detected,
            # Back-compatible flow keys now mean LIVE flow only.
            "client_flow_mbps": round(live_flow, 6),
            "pool_flow_mbps": round(pool_live_flow, 6),
            "client_live_flow_mbps": round(live_flow, 6),
            "pool_live_flow_mbps": round(pool_live_flow, 6),
            "siphon_flow_mbps": round(
                live_flow * self.siphon_percent / 100.0, 6),
            "pool_siphon_flow_mbps": round(
                pool_live_flow * self.siphon_percent / 100.0, 6),
            "runoff_capacity_mbps": round(pool_live_flow, 6),
            "transfer_cap_mbps_per_client": self.cap_mbps,
            "pool_transfer_cap_mbps": round(
                detected * self.cap_mbps, 4),
            "client_transfer_flow_mbps": round(transfer_flow, 4),
            "transfer_siphon_flow_mbps": round(
                transfer_flow * self.siphon_percent / 100.0, 6),
            "runoff_siphon_mbps_current": round(
                presence["presence_siphon_mbps_current"]
                + current_mbps * self.siphon_percent / 100.0, 6),
            "contribution_verified_bytes": served + fetched,
        }

    # -- stats for Live Network Status / website keys ---------------------
    def stats(self) -> dict:
        if self.peer is None:
            return {"pool_connected": False,
                    "pool_feeding_enabled": self.feeding_enabled,
                    "pool_upnp_enabled": getattr(
                        self, "upnp_enabled", True),
                    "pool_upnp_status": getattr(
                        self, "_upnp_status", "disabled"),
                    "pool_upnp_external_port": None,
                    "pool_feeding": False,
                    "bootstrap_bundles": len(self.bootstrap_urls),
                    "pool_peers_online": 0, "pool_peers_known": 0,
                    "total_clients": 0, "active_clients": 0,
                    "total_bandwidth_mbps": 0.0,
                    "verified_mbps_current": 0.0, "peer_rates_mbps": [],
                    "aggregate_cap_mbps": 0.0,
                    "siphon_percent": self.siphon_percent,
                    "siphon_mbps_current": 0.0,
                    **self.presence_stats(),
                    **self.contributional_status(0),
                    "trust_configured": self.trust_configured,
                    "owner_epoch": self._owner_epoch,
                    "cap_mbps": self.cap_mbps}
        now0 = time.time()
        self.peer.known_peers = {
            k: a for k, a in self.peer.known_peers.items()
            if a.expires_at > now0}
        known = len(self.peer.known_peers)
        # Detection only from live pooled clients: a live client
        # detects itself plus unexpired announced peers; an offline
        # or stopped client detects nobody. Nobody online, nobody
        # detected -- no central server invents a count.
        online = known + 1 if self._presence_live() else 0
        served = self.peer.stats["bytes_served"]
        now = time.time()
        elapsed = max(1.0, now - (self._started_at or now))
        verified_mbps = round(served * 8 / 1_000_000 / elapsed, 4)
        # Actual detected rate since the last stats snapshot.
        snap = getattr(self, "_stats_snapshot", None)
        if snap is None:
            current_mbps = 0.0
        else:
            prev_at, prev_served = snap
            current_mbps = round(max(0, served - prev_served) * 8
                                 / 1_000_000 / max(0.001, now - prev_at), 4)
        self._stats_snapshot = (now, served)
        return {
            "pool_connected": self._presence_live(),
            "pool_feeding_enabled": self.feeding_enabled,
            "pool_upnp_enabled": getattr(self, "upnp_enabled", True),
            "pool_upnp_status": getattr(
                self, "_upnp_status", "disabled"),
            "pool_upnp_external_port": (
                self._upnp_mapping.external_port
                if getattr(self, "_upnp_mapping", None) else None),
            "pool_feeding": self._presence_live(),
            "trust_configured": self.trust_configured,
            "discovery_https_seeds": len(self.discovery_urls),
            "discovery_tcp_seeds": len(self.seeds),
            "owner_epoch": self.peer.owner_epoch,
            "pool_peers_online": online,
            "pool_peers_known": known,
            "cap_mbps": self.cap_mbps,
            "verified_bytes_served": served,
            "verified_mbps_avg": verified_mbps,
            "active_clients": online,
            "verified_mbps_current": current_mbps,
            "peer_rates_mbps": [current_mbps] if current_mbps else [],
            "aggregate_cap_mbps": round(online * self.cap_mbps, 4),
            "aggregate_transfer_cap_mbps": round(online * self.cap_mbps, 4),
            "siphon_percent": self.siphon_percent,
            "siphon_mbps_current": round(
                current_mbps * self.siphon_percent / 100.0, 4),
            **self.presence_stats(),
            **self.contributional_status(online, current_mbps),
            "egg_queue": self.egg_queue.snapshot(),
            "slots_allocated_mbps":
                self.slot_allocator.allocated_mbps(),
            "extra_runoff_mbps": extra_runoff_mbps(
                online, self.cap_mbps, current_mbps,
                self.siphon_percent)["extra_runoff_mbps"],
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
        client.feeding_enabled = True
        client.cap_mbps = DEFAULT_CAP_MBPS
        client.siphon_percent = DEFAULT_SIPHON_PERCENT
        client.trust_configured = False
        client.seeds = []
        client.discovery_urls = []
        client.bootstrap_urls = []
        client._trusted_owner = None
        client._root_public = None
        client._pool_id = "gatorrent"
        client._owner_epoch = 0
        client._allow_loopback_bootstrap = False
        client.upnp_enabled = True
        client._upnp_mapper = None
        client._upnp_mapping = None
        client._upnp_status = "unavailable"
        client._upnp_stop = threading.Event()
        client._upnp_thread = None
        client.peer = None
        client._started_at = None
        client._lock = threading.Lock()
        client._fetched_verified_bytes = 0
        client._prestarted = False
        client.data_dir = _app_data_dir()
        client.ledger = None       # never raise into the GUI, even here
        client._ledger_served = 0
        client._ledger_fetched = 0
        client._ledger_seq = 0
        client._ledger_at = time.time()
        client._presence_last_mono = None
        client._presence_day = time.strftime("%Y-%m-%d", time.gmtime())
        client._presence_day_seconds = 0.0
        client._presence_pending_seconds = 0.0
        client._presence_pending_mb = 0.0
        client._presence_session_seconds = 0.0
        client._stats_snapshot = None
        client.egg_queue = EggQueue()
        client.slot_allocator = SlotAllocator()
        return client
