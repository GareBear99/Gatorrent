"""Tests: both-way static pool detector (client <-> static page)."""
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pool_client import PoolClient
from pool_detector import (check_feed, detector_feed, probe_client,
                           publish_heartbeat)

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {name}")
    else:
        failed += 1
        print(f"FAIL {name}")


with tempfile.TemporaryDirectory() as td:
    # One user up, feeding inherent (no opt-in). Self ping-verified.
    client = PoolClient({}, data_dir=os.path.join(td, "a")).start()
    try:
        probe = probe_client(client)
        check("one client connected (self ping-verified)",
              probe["client_connected"] and probe["self_ping_verified"])
        check("one user = active_clients 1, cap 5 (cap not take)",
              probe["active_clients"] == 1
              and probe["aggregate_cap_mbps"] == 5.0)
        out = os.path.join(td, "pool-stats.json")
        feed = publish_heartbeat(client, out)
        blob = json.dumps(feed)
        check("heartbeat feed carries client_connected + detector",
              feed["client_connected"] is True
              and feed["detector"]["self_ping_verified"] is True
              and feed["active_clients"] == 1)
        check("no address/id leaks in heartbeat",
              str(client.address[1]) not in blob
              and client.peer.identity.id not in blob)
        with open(out) as fh:
            on_disk = json.load(fh)
        verdict = check_feed(on_disk)
        check("static page rule: fresh heartbeat = client connected",
              verdict["client_connected"] and verdict["active_clients"] == 1
              and verdict["fresh"])
        stale = check_feed(on_disk, now=time.time() + 1000)
        check("stale heartbeat reads disconnected / 0, never invented",
              not stale["client_connected"] and stale["active_clients"] == 0
              and not stale["fresh"])
        check("missing/malformed feed reads disconnected",
              not check_feed(None)["client_connected"]
              and not check_feed({"generated_at": "junk"})["client_connected"])
        # Second client known to first via announcement merge: both-way
        # count rises only for ping-verified peers.
        other = PoolClient({}, data_dir=os.path.join(td, "b")).start()
        try:
            client.peer._merge_announcements(
                [other.peer.announcement().to_dict()],
                source_host="127.0.0.1")  # as via a local seed
            probe2 = probe_client(client)
            check("second ping-verified client detected, active=2 cap=10",
                  probe2["peers_ping_verified"] == 1
                  and probe2["active_clients"] == 2
                  and probe2["aggregate_cap_mbps"] == 10.0)
        finally:
            other.stop()
        probe3 = probe_client(client)
        check("dead known peer no longer counts (ping-verified only)",
              probe3["peers_known"] == 1
              and probe3["peers_ping_verified"] == 0
              and probe3["active_clients"] == 1)
    finally:
        client.stop()
    probe_down = probe_client(client)
    check("stopped client reports not connected, active 0",
          not probe_down["client_connected"]
          and probe_down["active_clients"] == 0)
    feed_down = detector_feed(client)
    check("down heartbeat cannot fake page-side connected",
          feed_down["client_connected"] is False
          and not check_feed(feed_down)["client_connected"])

print(f"\n{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
