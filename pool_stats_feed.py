"""Public-page pool stats feed — actual detected rates only.

The public Gatorrent page is static (GitHub Pages). It cannot detect
pool clients by itself, and it must never invent a total. This module
turns a real PeerPool.stats() / PoolClient.stats() snapshot — built from
signed receipts and ping-verified peers — into the sanitized
``pool-stats.json`` the page polls:

  * active_clients        peers that answered a ping (+ self for a client)
  * verified_mbps_current verified receipt bytes since the last snapshot
  * verified_mbps_avg     verified receipt bytes since pool start
  * peer_rates_mbps       per-client detected rates, values only (no ids)
  * aggregate_cap_mbps    active x transfer cap (5 Mbps max transfer)
  * pool_flow_mbps        active x tiny 0.111111 Mbps live flow
  * siphon_mbps_current   fixed 2% of the detected pool rate

No peer ids, addresses, seeds, or credit-by-peer maps leave this
module. Until Gary's root + a public rendezvous seed exist, the honest
feed is zero active clients / zero detected Mbps with a timestamp;
the page marks the feed stale after ``stale_after_seconds`` instead of
presenting old numbers as live.

Usage (server/seed machine, on a timer; never Gary as owner):
    python3 pool_stats_feed.py --from-json stats.json --out pool-stats.json
    python3 pool_stats_feed.py --zero --out pool-stats.json
"""
from __future__ import annotations

import argparse
import json
import os
import time

from earning_ledger import live_connection_flow_mbps

CAP_MBPS_PER_CLIENT = 5.0   # Gary: 5 Mbps is the CAP, not the take
SIPHON_PERCENT = 2.0        # fixed siphon: presence tiers + verified transfer
STALE_AFTER_SECONDS = 120


def _num(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def public_stats(stats: dict | None, *, source: str,
                 now: float | None = None) -> dict:
    """Sanitize a PeerPool/PoolClient stats dict for the public page."""
    stats = stats or {}
    active = max(0, min(100000, int(_num(stats.get(
        "active_clients",
        stats.get("pool_peers_online", stats.get("total_clients", 0)))))))
    current = round(min(100000.0,
                        max(0.0, _num(stats.get("verified_mbps_current")))), 4)
    # Cap and siphon are Gary's fixed constants, never feed-supplied:
    # a doctored stats dict must not restate the economics.
    cap = CAP_MBPS_PER_CLIENT
    siphon_percent = SIPHON_PERCENT
    peer_rates = sorted(
        (round(min(1000.0, max(0.0, _num(r))), 4)
         for r in (stats.get("peer_rates_mbps") or [])[:1000]),
        reverse=True)
    generated = time.gmtime(now if now is not None else time.time())
    return {
        "schema": "gatorrent-pool-stats/1",
        "source": source,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", generated),
        "stale_after_seconds": STALE_AFTER_SECONDS,
        "active_clients": active,
        "pool_peers_known": max(0, min(100000, int(_num(stats.get("pool_peers_known"))))),
        "verified_mbps_current": current,
        "verified_mbps_avg": round(
            max(0.0, _num(stats.get("verified_mbps_avg",
                                    stats.get("total_bandwidth_mbps")))), 4),
        "peer_rates_mbps": peer_rates,
        "cap_mbps_per_client": cap,
        "aggregate_cap_mbps": round(active * cap, 4),
        "siphon_percent": siphon_percent,
        "siphon_mbps_current": round(current * siphon_percent / 100.0, 4),
        "verified_bytes_served": max(0, int(_num(stats.get("verified_bytes_served")))),
        # Detection only from live pooled clients: active==0 means
        # nobody online was detected, never a central-server count.
        "detected_clients": active,
        "contributional_status": (
            stats.get("contributional_status")
            if stats.get("contributional_status") in (
                "offline", "stopped", "linked", "contributing")
            else ("linked" if active else "offline")),
        "runoff_capacity_mbps": round(active * live_connection_flow_mbps(cap, siphon_percent), 6),
        "client_flow_mbps": round(live_connection_flow_mbps(cap, siphon_percent),6) if active else 0.0,
        "pool_flow_mbps": round(active * live_connection_flow_mbps(cap, siphon_percent), 6),
        "client_live_flow_mbps": round(live_connection_flow_mbps(cap, siphon_percent),6) if active else 0.0,
        "pool_live_flow_mbps": round(active * live_connection_flow_mbps(cap, siphon_percent), 6),
        "pool_siphon_flow_mbps": round(
            active * live_connection_flow_mbps(cap, siphon_percent) * siphon_percent / 100.0, 6),
        "transfer_cap_mbps_per_client": cap,
        "pool_transfer_cap_mbps": round(active * cap, 4),
        "aggregate_transfer_cap_mbps": round(active * cap, 4),
        "presence_siphon_mbps_current": round(min(
            1000.0, max(0.0, _num(
                stats.get("presence_siphon_mbps_current")))), 6),
        "receipts": max(0, int(_num(stats.get("receipts")))),
        "trust_configured": bool(stats.get("trust_configured", False)),
    }


def zero_stats(source: str = "no public seed/root yet; "
                             "no clients detected") -> dict:
    """Honest actual feed before root+seed: detected = 0, not invented."""
    return public_stats({}, source=source)


def write_feed(feed: dict, out_path: str) -> str:
    tmp = out_path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(feed, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, out_path)
    return out_path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pool_stats_feed")
    ap.add_argument("--from-json", help="Pool/PoolClient stats JSON file")
    ap.add_argument("--zero", action="store_true",
                    help="write the honest zero feed (no seed/root yet)")
    ap.add_argument("--source", default="pool receipts (ping-verified peers)")
    ap.add_argument("--out", default="pool-stats.json")
    args = ap.parse_args(argv)
    if args.zero:
        feed = zero_stats()
    elif args.from_json:
        with open(args.from_json) as fh:
            feed = public_stats(json.load(fh), source=args.source)
    else:
        ap.error("one of --from-json or --zero is required")
    write_feed(feed, args.out)
    print(json.dumps(feed, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
