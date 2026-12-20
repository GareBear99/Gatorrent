#!/usr/bin/env python3
"""Integration: client pool wiring, siphon credit, cap, trust gating."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pool_client import PoolClient, start_pool_client, load_or_create_identity
from admin_publish import init_admin, load_seed, make_manifest
from pooled_server import Identity, PeerPool, RendezvousServer

checks = []
def check(name, cond):
    checks.append((name, bool(cond))); print(("PASS " if cond else "FAIL ")+name)

if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    # offline admin setup in tmp (throwaway keys only)
    cfg = init_admin(os.path.join(tmp, "admin"))
    trust = os.path.join(tmp, "admin", "pool_trust.json")
    owner = load_seed(os.path.join(tmp, "admin", "owner-seed.txt"))

    # rendezvous + two clients wired exactly as Main.py wires them
    root_pub = cfg["root_public"]
    seed = RendezvousServer(root_pub).start()
    clients = []
    for i in range(2):
        c = PoolClient({"pool_cap_mbps": 5.0,  # feeding inherent
                        "siphon_percentage": 2.0},
                       data_dir=os.path.join(tmp, f"client{i}"),
                       trust_path=trust, host="127.0.0.1",
                       discovery_interval=0.5)
        c.seeds = [seed.address]
        c.start(); clients.append(c)
    time.sleep(1.2)
    st = clients[0].stats()
    check("client pool connected", st["pool_connected"] and st["trust_configured"])
    check("cap is 5 Mbps ceiling", st["cap_mbps"] == 5.0)
    check("peers discovered via rendezvous/gossip", st["pool_peers_known"] >= 1)
    check("epoch from pinned root cert", st["owner_epoch"] == 1)

    # Manifest signed offline by admin; users retain server-verified
    # bytes and serve them; a user fetches verified; credit moves.
    pool = PeerPool(receiver=Identity(), allow_loopback_credit=True)  # drill
    for c in clients: pool.add_peer(c.address)
    data = os.urandom(300_000)
    manifest, _ = make_manifest(owner, "test.bin", data)
    for c in clients:
        c.peer.allow_loopback_earning = True  # drill: distinct peers on loopback
        c.peer.store_verified(manifest, data)
    got = pool.fetch(manifest)
    check("user fetch through client peers exact", got == data)
    served = sum(c.stats()["verified_bytes_served"] for c in clients)
    check("verified bytes served by clients > 0", served > 0)
    clients[0].note_fetched_verified(len(data))
    cred = clients[0].credit()
    check("CROC credit from verified fetched bytes", cred["croc_credit"] > 0)
    check("credit is siphon % only", abs(cred["croc_credit"] - len(data)*0.02/1e6) < 1e-9)
    pst = pool.stats()
    check("pool stats receipts only", pst["verified_bytes_served"] >= len(data) and pst["receipts"] > 0)

    # stranger manifest refused by client peer (no steal)
    stranger = Identity()
    bad, chunks = make_manifest(stranger, "evil", b"x"*1000)
    import base64
    from pooled_server import _rpc
    resp = _rpc(clients[0].address, {"op": "put", "manifest": bad.to_dict(),
                "chunk_index": 0, "data_b64": base64.b64encode(chunks[0]).decode()})
    check("stranger manifest refused by client", not resp.get("ok"))

    # no trust config: connected, zero power, honest
    c3 = PoolClient({}, data_dir=os.path.join(tmp, "client3"),
                    trust_path=os.path.join(tmp, "nope.json"), host="127.0.0.1")
    c3.start()
    check("no-trust client honest zero power",
          c3.stats()["pool_connected"] and not c3.stats()["trust_configured"]
          and c3.stats()["verified_bytes_served"] == 0)
    c3.stop()

    # identity persistence + 0600
    d = os.path.join(tmp, "ident"); os.makedirs(d)
    a = load_or_create_identity(d); b = load_or_create_identity(d)
    mode = oct(os.stat(os.path.join(d, "pool-identity.seed")).st_mode)[-3:]
    check("identity persists, seed 0600", a.id == b.id and mode == "600")

    # Settings stop + inherent default + start never raises.
    off = start_pool_client({"pool_feeding_enabled": False},
                            data_dir=os.path.join(tmp, "off"),
                            trust_path=trust, host="127.0.0.1")
    check("settings stop: no peer socket, bootstrap trust kept",
          off.peer is None and not off.stats()["pool_connected"]
          and off.stats()["pool_feeding_enabled"] is False
          and off.trust_configured)
    legacy = start_pool_client(
        {"pool_opt_in": False, "pool_peer_serving_consent": ""},
        data_dir=os.path.join(tmp, "legacy"), trust_path=trust,
        host="127.0.0.1")
    check("legacy opt-in keys ignored: feeding inherent",
          legacy.peer is not None and legacy.stats()["pool_connected"])
    legacy.stop()
    default_on = start_pool_client(
        {}, data_dir=os.path.join(tmp, "default-on"),
        trust_path=trust, host="127.0.0.1")
    check("pool feeding inherent by default (no opt-in step)",
          default_on.peer is not None
          and default_on.stats()["pool_connected"]
          and default_on.stats()["pool_feeding_enabled"] is True)
    default_on.stop()

    for c in clients: c.stop()
    seed.stop()
    passed = sum(1 for _, ok in checks if ok)
    print(f"\n{passed}/{len(checks)} PASS")
    sys.exit(0 if passed == len(checks) else 1)
