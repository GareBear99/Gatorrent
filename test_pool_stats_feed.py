"""Tests: public pool-stats feed + detected-rate stats fields."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pool_stats_feed import public_stats, zero_stats
from admin_publish import make_manifest
from pooled_server import Identity, PeerNode, PeerPool

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {name}")
    else:
        failed += 1
        print(f"FAIL {name}")


# Sanitization: no ids/addresses/credit maps leak to the public page.
feed = public_stats({
    "active_clients": 3, "pool_peers_known": 4,
    "verified_mbps_current": 1.25, "verified_mbps_avg": 0.5,
    "peer_rates_mbps": [0.25, 0.75, 0.25],
    "verified_bytes_served": 123456, "receipts": 9,
    "credit_bytes_by_peer": {"secret-peer-id": 999},
    "peers": [["203.0.113.7", 9999]],
}, source="test")
blob = json.dumps(feed)
check("active clients carried", feed["active_clients"] == 3)
check("aggregate cap = active x 5 Mbps cap",
      feed["aggregate_cap_mbps"] == 15.0)
check("siphon = fixed 2% of detected rate",
      feed["siphon_mbps_current"] == 0.025)
check("peer rates sorted values only",
      feed["peer_rates_mbps"] == [0.75, 0.25, 0.25])
check("no peer id/address leaks",
      "secret-peer-id" not in blob and "203.0.113.7" not in blob)

zero = zero_stats()
check("zero feed honest zeros",
      zero["active_clients"] == 0
      and zero["verified_mbps_current"] == 0.0
      and zero["aggregate_cap_mbps"] == 0.0
      and "no clients detected" in zero["source"])

# Actual detected rate from a real local pool: user fetch, then
# two snapshots; second snapshot rate reflects only new verified bytes.
owner = Identity()
peers = [PeerNode(Identity(), trusted_owner=owner.id, allow_loopback_earning=True).start()  # drill
         for _ in range(3)]
try:
    pool = PeerPool(receiver=Identity(), allow_loopback_credit=True)  # drill
    for p in peers:
        pool.add_peer(p.address)
    payload = b"Gatorrent detected-rate proof. " * 4000
    manifest, _ = make_manifest(owner, "proof.bin", payload)
    for p in peers:
        p.store_verified(manifest, payload)
    assert pool.fetch(manifest) == payload
    first = pool.stats()
    check("active clients ping-detected", first["active_clients"] == 3)
    check("first snapshot current rate 0 (no window yet)",
          first["verified_mbps_current"] == 0.0)
    check("verified bytes from receipts",
          first["verified_bytes_served"] >= len(payload))
    time.sleep(0.05)
    assert pool.fetch(manifest) == payload
    second = pool.stats()
    check("detected current rate > 0 after new verified bytes",
          second["verified_mbps_current"] > 0)
    check("per-peer detected rates present",
          len(second["peer_rates_mbps"]) >= 1
          and max(second["peer_rates_mbps"]) > 0)
    check("siphon current = 2% of detected",
          abs(second["siphon_mbps_current"]
              - round(second["verified_mbps_current"] * 0.02, 4)) < 1e-9)
    live = public_stats(second, source="local pool proof")
    check("live feed active + rate",
          live["active_clients"] == 3
          and live["verified_mbps_current"] > 0)
finally:
    for p in peers:
        p.stop()

print(f"\n{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
