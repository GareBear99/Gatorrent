#!/usr/bin/env python3
"""Both-way static pool detector: client <-> static public page.

A static page (GitHub Pages) cannot detect pool clients by itself, and
a client cannot prove to the page that it is up without publishing
something fresh. This module is the easy both-way bridge:

  Direction 1 — client detects the pool (in-app truth):
      probe_client() ping-verifies the client's own PeerNode and every
      known peer (parallel, bounded timeout). ``client_connected`` is
      true only when the peer is started AND answers its own ping;
      ``active_clients`` = self (if ping-verified) + ping-verified
      known peers. Known-but-dead peers never count.

  Direction 2 — static page detects the client (public truth):
      publish_heartbeat() writes the sanitized pool-stats.json feed
      (pool_stats_feed.public_stats) with ``client_connected`` and a
      ``detector`` block, atomically, with a fresh timestamp.
      check_feed() is the exact rule the page applies: feed fresh
      (age <= stale_after_seconds) + client_connected + active >= 1
      means "client connected on the pool"; anything stale/missing/
      malformed reads disconnected / 0, never invented.

A user client (never Gary as owner; he does not run Gatorrent)
runs publish on a timer shorter
than stale_after_seconds (default heartbeat 30 s, stale 120 s); the
page polls pool-stats.json every 15 s. No peer ids, addresses, seeds
or credit maps are published. One connected user is enough: a single
ping-verified client heartbeating shows active_clients=1 on the page,
which is the one-user linked pool Gary specified: no central
server, the owner does not run Gatorrent, contributional status
is stopped/offline/linked/contributing, tiny live-connection
flow is about 0.111111 Mbps per linked client, download/seeding
transfer stacks only to 5 Mbps total per client, siphon is a
fixed 2%, presence feeds egging/siphon within bounded daily
tiers, and nobody online means nobody detected.

CLI (testing / user machine):
    python3 pool_detector.py --once --out pool-stats.json
    python3 pool_detector.py --watch 30 --out pool-stats.json
    python3 pool_detector.py --check pool-stats.json   # page-side rule
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

from earning_ledger import live_connection_flow_mbps
from pool_stats_feed import public_stats, write_feed, STALE_AFTER_SECONDS
from pooled_server import _rpc

HEARTBEAT_SECONDS = 30


def _ping(addr, timeout: float = 2.0, expect_peer=None) -> bool:
    # A client binds 0.0.0.0 (all interfaces); that wildcard is not a
    # connectable address, so ping loopback for self/local peers.
    host, port = tuple(addr)
    if host in ("0.0.0.0", "::", ""):
        host = "127.0.0.1"
    try:
        resp = _rpc((host, port), {"op": "ping"}, timeout=timeout)
        if not resp.get("ok"):
            return False
        # The responder must be the announced peer, not any service.
        return expect_peer is None or resp.get("peer") == expect_peer
    except Exception:
        return False


def probe_client(client) -> dict:
    """Direction 1: ping-verify self + known peers; honest counts."""
    stats = client.stats()
    peer = getattr(client, "peer", None)
    started = bool(stats.get("pool_connected")) and peer is not None
    self_ok = bool(started and client.address and _ping(client.address))
    known = []
    if peer is not None:
        now = __import__("time").time()
        seen_addr = set()
        for a in peer.known_peers.values():
            if a.expires_at <= now or a.address in seen_addr:
                continue  # expired, or Sybil duplicate at one address
            seen_addr.add(a.address)
            known.append(a)
    known = known[:32]  # probe cap: bounded GUI-thread work
    known_addrs = [a.address for a in known]
    if len(known) > 1:
        with ThreadPoolExecutor(max_workers=min(16, len(known))) as ex:
            peers_ok = sum(ex.map(
                lambda a: _ping(a.address, expect_peer=a.peer), known))
    else:
        peers_ok = sum(_ping(a.address, expect_peer=a.peer) for a in known)
    active = (1 if self_ok else 0) + peers_ok
    cap = float(stats.get("cap_mbps", 5.0))
    current = float(stats.get("verified_mbps_current", 0.0))
    return {
        "client_connected": self_ok,
        "self_ping_verified": self_ok,
        "peers_ping_verified": peers_ok,
        "peers_known": len(known_addrs),
        "active_clients": active,
        "pool_peers_known": len(known_addrs),
        "verified_mbps_current": current,
        "verified_mbps_avg": float(stats.get("verified_mbps_avg", 0.0)),
        "peer_rates_mbps": stats.get("peer_rates_mbps") or [],
        "cap_mbps_per_client": cap,
        "aggregate_cap_mbps": round(active * cap, 4),
        "siphon_percent": float(stats.get("siphon_percent", 2.0)),
        "siphon_mbps_current": round(current * 0.02, 4),
        "verified_bytes_served": int(stats.get("verified_bytes_served", 0)),
        "contributional_status": stats.get(
            "contributional_status",
            "linked" if active else "offline"),
        "detected_clients": active,
        "runoff_capacity_mbps": round(active * live_connection_flow_mbps(cap), 6),
        "client_flow_mbps": round(live_connection_flow_mbps(cap),6) if active else 0.0,
        "pool_flow_mbps": round(active * live_connection_flow_mbps(cap), 6),
        "client_live_flow_mbps": round(live_connection_flow_mbps(cap),6) if active else 0.0,
        "pool_live_flow_mbps": round(active * live_connection_flow_mbps(cap), 6),
        "pool_siphon_flow_mbps": round(active * live_connection_flow_mbps(cap) * 0.02, 6),
        "transfer_cap_mbps_per_client": cap,
        "pool_transfer_cap_mbps": round(active * cap, 4),
        "aggregate_transfer_cap_mbps": round(active * cap, 4),
        "presence_siphon_mbps_current": float(
            stats.get("presence_siphon_mbps_current", 0.0)),
        "trust_configured": bool(stats.get("trust_configured", False)),
        "owner_epoch": stats.get("owner_epoch"),
    }


def detector_feed(client, *, source: str = "client heartbeat "
                    "(ping-verified, signed receipts)", now=None) -> dict:
    """Sanitized public feed carrying the both-way detector verdict."""
    probe = probe_client(client)
    feed = public_stats(probe, source=source, now=now)
    feed["client_connected"] = bool(probe["client_connected"])
    feed["detector"] = {
        "self_ping_verified": bool(probe["self_ping_verified"]),
        "peers_ping_verified": int(probe["peers_ping_verified"]),
        "peers_known": int(probe["peers_known"]),
        "owner_epoch": probe["owner_epoch"],
        "heartbeat_seconds": HEARTBEAT_SECONDS,
    }
    return feed


def publish_heartbeat(client, out_path: str) -> dict:
    feed = detector_feed(client)
    write_feed(feed, out_path)
    return feed


def check_feed(feed: dict | None, *, now: float | None = None) -> dict:
    """Direction 2: the exact rule the static page applies."""
    feed = feed or {}
    try:
        generated = calendar.timegm(time.strptime(
            feed["generated_at"], "%Y-%m-%dT%H:%M:%SZ"))
    except Exception:
        generated = 0
    age = (now if now is not None else time.time()) - generated
    # The feed may shorten its own freshness window, never lengthen
    # it: otherwise a replayed old heartbeat could claim to be live
    # forever by carrying a huge stale_after_seconds.
    try:
        stale_after = float(feed.get("stale_after_seconds",
                                     STALE_AFTER_SECONDS))
    except (TypeError, ValueError):
        stale_after = STALE_AFTER_SECONDS
    stale_after = min(max(stale_after, 0.0), float(STALE_AFTER_SECONDS))
    fresh = 0 <= age <= stale_after
    active = int(feed.get("active_clients") or 0) if fresh else 0
    connected = bool(fresh and feed.get("client_connected") and active >= 1)
    return {"client_connected": connected, "active_clients": active,
            "fresh": fresh, "age_seconds": round(age, 1),
            "stale_after_seconds": stale_after}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pool_detector")
    ap.add_argument("--out", default="pool-stats.json")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--watch", type=float, metavar="SECONDS")
    ap.add_argument("--check", metavar="FEED_JSON")
    args = ap.parse_args(argv)
    if args.check:
        with open(args.check) as fh:
            verdict = check_feed(json.load(fh))
        print(json.dumps(verdict, indent=2))
        return 0 if verdict["client_connected"] else 1
    from pool_client import start_pool_client
    client = start_pool_client({})
    try:
        while True:
            feed = publish_heartbeat(client, args.out)
            print(json.dumps({**check_feed(feed),
                              "feed_active_clients": feed["active_clients"],
                              "generated_at": feed["generated_at"]}))
            if not args.watch:
                break
            time.sleep(max(1.0, args.watch))
    finally:
        client.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
