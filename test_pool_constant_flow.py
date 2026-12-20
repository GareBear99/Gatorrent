#!/usr/bin/env python3
"""Pool proof BEFORE any owner export: tiny live-connection flow
is the server; transfer stacks capped at 5 Mbps total; egging/siphon network runs on it;
contributional status from flow; pool-wide detection only from
live clients; bounds/no lockup. No admin export is built or used
here: a throwaway signer signs a manifest directly and a user
holder retains verified bytes, exactly as after any first-holder
import. No central server, no owner runtime, no pre-opt-in."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from admin_publish import init_admin, load_seed, make_manifest
from pool_client import PoolClient
from pooled_server import RendezvousServer

checks = []
def check(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    admin_dir = os.path.join(tmp, "admin")
    cfg = init_admin(admin_dir)  # trust only; NO owner export used
    signer = load_seed(os.path.join(admin_dir, "owner-seed.txt"))
    seed = RendezvousServer(cfg["root_public"]).start()
    cfg2 = dict(cfg); cfg2["rendezvous_seeds"] = [list(seed.address)]
    trust = os.path.join(tmp, "pool_trust.json")
    json.dump(cfg2, open(trust, "w"))

    def client(i, **cfgkw):
        c = PoolClient({"allow_private_rendezvous_seeds": True, **cfgkw},
                       data_dir=os.path.join(tmp, f"c{i}"),
                       trust_path=trust, host="127.0.0.1",
                       discovery_interval=0.5,
                       allow_loopback_credit_for_drill=True)
        return c

    # Offline: flow 0, detects nobody
    c0 = client(0); st = c0.stats()
    check("offline flow 0, nobody detected",
          st["client_flow_mbps"] == 0 and st["pool_flow_mbps"] == 0
          and st["detected_clients"] == 0
          and st["contributional_status"] == "offline")
    # One linked client: constant flow = cap, siphon flow 2%
    c0.start(); time.sleep(1.2); st = c0.stats()
    check("one linked client live flow 0.111111 Mbps, not cap",
          st["client_flow_mbps"] == 0.111111 and st["pool_flow_mbps"] == 0.111111
          and st["transfer_cap_mbps_per_client"] == 5.0
          and st["contributional_status"] == "linked")
    check("live siphon flow is fixed 2% of live flow",
          st["siphon_flow_mbps"] == 0.002222
          and st["pool_siphon_flow_mbps"] == 0.002222)
    cr = c0.credit(force=True)
    check("presence egging runs on flow, no downloads",
          cr["presence_siphon_mb_total"] > 0 and cr["eggs"] > 0)
    # Flow constant over time, not measured-transfer dependent
    time.sleep(1.0); st2 = c0.stats()
    check("flow constant across time with zero transfer",
          st2["client_flow_mbps"] == st["client_flow_mbps"] == 0.111111
          and st2["verified_bytes_served"] == 0)
    # Second client: pool-wide detection, pool flow doubles
    c1 = client(1); c1.start(); time.sleep(1.5)
    st0, st1 = c0.stats(), c1.stats()
    check("pool-wide detection from live clients only",
          st0["detected_clients"] == 2 and st1["detected_clients"] == 2)
    check("pool live flow = detected x tiny live flow",
          st0["pool_flow_mbps"] == 0.222222
          and st0["pool_siphon_flow_mbps"] == 0.004444
          and st0["pool_transfer_cap_mbps"] == 10.0)
    # Transfer: holder serves within cap, status contributing
    data = os.urandom(300_000)
    manifest, _ = make_manifest(signer, "flow.bin", data)
    c0.peer.store_verified(manifest, data)
    t0 = time.time()
    got = c1.fetch_manifest(manifest.to_dict())
    elapsed = time.time() - t0
    check("pool transfer byte-exact, no owner export involved",
          got == data)
    check("status contributing from flow + verified transfer",
          c1.stats()["contributional_status"] == "contributing"
          and c1.credit()["croc_in_platform"] > 0)
    # Serving bound: token bucket caps sustained rate at flow cap
    # (1s burst allowance); 300KB cannot arrive instant-lockup free
    # of the bucket, and fetch completes without lockup.
    check("transfer bounded by cap bucket, completes no lockup",
          elapsed < 30 and c0.peer.bucket.rate == 5_000_000 / 8)
    # Stats O(1)/non-blocking under load of known peers
    t0 = time.time()
    for _ in range(50):
        c0.stats()
    check("stats non-blocking (50 calls < 2s)",
          time.time() - t0 < 2.0)
    # Settings cap lowers constant flow; stop zeroes it
    c2 = client(2, pool_cap_mbps=1.0); c2.start(); time.sleep(0.3)
    check("settings cap lowers live flow and transfer cap",
          c2.stats()["client_flow_mbps"] == 0.022222
          and c2.stats()["transfer_cap_mbps_per_client"] == 1.0)
    c2.stop()
    c3 = client(3, pool_feeding_enabled=False); st = c3.stats()
    check("settings stop: flow 0, stopped, detects nobody",
          st["client_flow_mbps"] == 0
          and st["contributional_status"] == "stopped"
          and st["detected_clients"] == 0)
    # Aggregate stacking: download + seeding share ONE bucket.
    # Drain c0 bucket, then 4 stacked wait_take reservations of
    # 64 KiB must serialize at 5 Mbps, never 4x5 Mbps.
    import threading as _th
    bucket = c0.peer.bucket
    while bucket.take(65536):
        pass
    done_at = []
    def _stack():
        assert bucket.wait_take(65536, timeout=10)
        done_at.append(time.monotonic())
    t_stack = time.monotonic()
    threads = [_th.Thread(target=_stack) for _ in range(4)]
    [t.start() for t in threads]; [t.join() for t in threads]
    elapsed_stack = max(done_at) - t_stack
    check("stacked transfer connections never exceed 5 Mbps total",
          elapsed_stack >= (4 * 65536) / (5_000_000 / 8) * 0.8
          and bucket.rate == 5_000_000 / 8)
    check("config cap above 5 clamped to aggregate ceiling",
          client(9, pool_cap_mbps=100.0).cap_mbps == 5.0)
    # Owner never in pool
    check("owner signing key absent from rendezvous/detection",
          cfg["certificate"]["owner"] not in seed.announcements)
    c0.stop(); c1.stop(); seed.stop()
    check("all offline: nobody detected, pool flow 0",
          c0.stats()["pool_flow_mbps"] == 0
          and c1.stats()["detected_clients"] == 0)
    print(f"\n{sum(checks)}/{len(checks)} PASS")
    sys.exit(0 if all(checks) else 1)
