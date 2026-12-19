#!/usr/bin/env python3
"""Presence egging/siphon + contributional status, exact model:
live presence itself feeds (even one user, no downloads), bounded
diminishing daily tiers, transfer adds more, nobody online nobody
detected, no central server, no pre-opt-in. Throwaway local state."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from earning_ledger import (EarningLedger, presence_rate_mb_per_hour,
                            presence_siphon_mb)
from pool_client import PoolClient

checks = []
def check(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

if __name__ == "__main__":
    # Exact rates: 1.0 siphon-MB/hour full, tiers 100/50/25, cap 8h
    check("presence full rate 1.0 MB/hour",
          abs(presence_siphon_mb(3600)[0] - 1.0) < 1e-9)
    check("presence tier2 50%",
          abs(presence_siphon_mb(3600, 3600)[0] - 0.5) < 1e-9)
    check("presence tier3 25%",
          abs(presence_siphon_mb(4 * 3600, 4 * 3600)[0] - 1.0) < 1e-9)
    check("presence daily max 3.5 siphon-MB",
          abs(presence_siphon_mb(24 * 3600)[0] - 3.5) < 1e-9
          and presence_siphon_mb(24 * 3600)[1] == 8 * 3600)
    check("idle beyond daily cap earns zero",
          presence_siphon_mb(3600, 8 * 3600) == (0.0, 0.0))
    check("presence scales with Settings cap",
          abs(presence_siphon_mb(3600, 0, cap_mbps=0.5)[0] - 0.1) < 1e-9)
    check("presence marginal rate display honest",
          presence_rate_mb_per_hour(0) == 1.0
          and presence_rate_mb_per_hour(8 * 3600) == 0.0)
    # Ledger anti-farm: over-rate and over-cap presence rejected
    tmp = tempfile.mkdtemp()
    led = EarningLedger(os.path.join(tmp, "l.jsonl"))
    r = led.record("p", nonce="n1", presence_seconds=3600,
                   presence_siphon_mb=1.0, presence_day="2026-12-12")
    check("presence-only record earns eggs+DINO, no CROC",
          r["eggs"] > 0 and r["dino"] > 0 and r["croc"] == 0)
    try:
        led.record("p", nonce="n2", presence_seconds=60,
                   presence_siphon_mb=99.0, presence_day="2026-12-12")
        check("over-rate presence claim rejected", False)
    except ValueError:
        check("over-rate presence claim rejected", True)
    try:
        led.record("p", nonce="n1", presence_seconds=60,
                   presence_siphon_mb=0.01, presence_day="2026-12-12")
        check("presence nonce replay rejected", False)
    except ValueError:
        check("presence nonce replay rejected", True)
    check("ledger reload keeps presence balances",
          EarningLedger(os.path.join(tmp, "l.jsonl"))
          .balances["p"]["presence_seconds"] == 3600)

    # One user, no downloads: linked, presence feeds, detected=1
    # Isolated from pinned live discovery: this is the local
    # one-user proof; live-pool detection is proven separately.
    # (With live bootstrap the client correctly detects other
    # real clients and detected_clients > 1.)
    no_trust = os.path.join(tmp, "no-pool-trust.json")
    c = PoolClient({}, data_dir=os.path.join(tmp, "c1"),
                   host="127.0.0.1", trust_path=no_trust)
    st = c.stats()
    check("offline: nobody detected",
          st["contributional_status"] == "offline"
          and st["active_clients"] == 0 and st["detected_clients"] == 0)
    c.start(); time.sleep(1.2)
    cr = c.credit(force=True); st = c.stats()
    check("one user linked, presence egging accrues, no downloads",
          st["contributional_status"] == "linked"
          and st["detected_clients"] == 1
          and cr["presence_siphon_mb_total"] > 0 and cr["eggs"] > 0
          and cr["verified_bytes_served"] == 0
          and cr["verified_bytes_fetched"] == 0)
    check("runoff reflects detected live pool",
          st["runoff_capacity_mbps"] == 0.111111
          and st["runoff_siphon_mbps_current"] > 0)
    c.stop(); st = c.stats()
    check("stopped client detects nobody",
          st["active_clients"] == 0
          and st["contributional_status"] == "offline")
    # Settings stop: stopped status, no presence, no socket
    c2 = PoolClient({"pool_feeding_enabled": False},
                    data_dir=os.path.join(tmp, "c2"), host="127.0.0.1")
    st = c2.stats()
    check("settings stop: stopped, no presence, detects nobody",
          st["contributional_status"] == "stopped"
          and not st["presence_live"] and st["active_clients"] == 0)
    # Legacy opt-in keys do not gate presence/feeding
    c3 = PoolClient({"pool_opt_in": False,
                     "pool_peer_serving_consent": False},
                    data_dir=os.path.join(tmp, "c3"), host="127.0.0.1",
                    trust_path=no_trust)
    c3.start()
    check("no pre-opt-in: legacy keys ignored, client linked",
          c3.stats()["contributional_status"] == "linked")
    c3.stop()
    print(f"\n{sum(checks)}/{len(checks)} PASS")
    sys.exit(0 if all(checks) else 1)
