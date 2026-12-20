#!/usr/bin/env python3
"""No central server: live pool first, static bootstrap bundle only
seeds first holders. Owner never runs/announces/connects; presence
and transfer feed egging. Throwaway keys only, loopback/local dirs."""
import json, os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from admin_publish import BundlePublisher, init_admin, load_seed
from bootstrap_bundle import BootstrapBundle, BootstrapError
from pool_client import POOL_FEEDING_DISCLOSURE, PoolClient
from pooled_server import Identity, RendezvousServer

checks = []
def check(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    admin_dir = os.path.join(tmp, "admin")
    cfg = init_admin(admin_dir)
    owner = load_seed(os.path.join(admin_dir, "owner-seed.txt"))
    from pooled_server import OwnerCertificate
    cert = OwnerCertificate.from_dict(cfg["certificate"])
    bundle_dir = os.path.join(tmp, "bundle")
    data = os.urandom(200_000)
    manifest = BundlePublisher(bundle_dir).publish(
        owner, cert, "seed.bin", data)
    check("bundle layout: chunks + cert + manifest last",
          os.path.exists(os.path.join(
              bundle_dir, "manifests", manifest.job_id + ".json"))
          and os.path.exists(os.path.join(bundle_dir, "owner-cert.json"))
          and len(os.listdir(os.path.join(
              bundle_dir, "chunks", manifest.job_id))) == 4)
    got, acct = BootstrapBundle(bundle_dir).fetch(manifest, cert.owner)
    check("bundle import byte-exact, zero byte credit",
          got == data and acct["credit_bytes"] == 0
          and acct["source"] == "bootstrap-bundle")
    check("bundle has no upload/owner mode",
          not hasattr(BootstrapBundle, "upload")
          and not hasattr(BootstrapBundle, "publish"))
    # tampered chunk refused
    chunk0 = os.path.join(bundle_dir, "chunks", manifest.job_id, "0.bin")
    raw = bytearray(open(chunk0, "rb").read()); raw[0] ^= 1
    open(chunk0, "wb").write(raw)
    try:
        BootstrapBundle(bundle_dir).fetch(manifest, cert.owner)
        check("tampered bundle chunk refused", False)
    except BootstrapError:
        check("tampered bundle chunk refused", True)
    raw[0] ^= 1; open(chunk0, "wb").write(raw)
    # stranger cannot publish as owner
    try:
        BundlePublisher(bundle_dir).publish(Identity(), cert, "x", b"x")
        check("stranger seed cannot admin-publish", False)
    except Exception:
        check("stranger seed cannot admin-publish", True)
    # hostile bootstrap URLs refused
    for bad in ("http://example.com/bundle", "https://user:pw@example.com/",
                "https://127.0.0.1/bundle"):
        try:
            BootstrapBundle(bad); check(f"hostile URL refused {bad}", False)
        except ValueError:
            check(f"hostile URL refused {bad}", True)

    # Pool-first: first holder imports bundle, second fetches from
    # the live pool with the bundle removed from its config.
    seed = RendezvousServer(cfg["root_public"]).start()
    cfg2 = dict(cfg); cfg2["rendezvous_seeds"] = [list(seed.address)]
    cfg2["bootstrap_urls"] = []
    trust = os.path.join(tmp, "pool_trust.json")
    json.dump(cfg2, open(trust, "w"))
    clients = []
    for i in range(2):
        c = PoolClient({"allow_private_rendezvous_seeds": True,
                        "bootstrap_urls": [bundle_dir] if i == 0 else []},
                       data_dir=os.path.join(tmp, f"c{i}"),
                       trust_path=trust, host="127.0.0.1",
                       discovery_interval=0.5,
                       allow_loopback_credit_for_drill=True)
        c.start(); clients.append(c)
    time.sleep(1.2)
    check("owner signing key absent from rendezvous",
          cert.owner not in seed.announcements)
    check("first holder imports bundle byte-exact",
          clients[0].fetch_manifest(manifest.to_dict()) == data)
    check("bundle import mints no fetched-byte credit",
          clients[0].credit()["verified_bytes_fetched"] == 0)
    check("first holder retained bytes for pool",
          (manifest.job_id, 0) in clients[0].peer.store)
    time.sleep(0.6)
    check("second user fetches from live pool, no bundle configured",
          clients[1].fetch_manifest(manifest.to_dict()) == data)
    check("pool fetch earns fetched-side credit",
          clients[1].credit()["verified_bytes_fetched"] > 0)
    check("contributional status contributing after transfer",
          clients[1].stats()["contributional_status"] == "contributing")
    for c in clients:
        c.stop()
    check("nobody online, nobody detected",
          all(c.stats()["active_clients"] == 0
              and c.stats()["detected_clients"] == 0 for c in clients))
    seed.stop()

    # Disclosure substance
    for phrase in ("no central server", "5 Mbps", "2% siphon",
                   "presence itself feeds", "public IP address",
                   "listening port", "minimal bootstrap",
                   "no separate seeding opt-in", "Settings"):
        check(f"disclosure states: {phrase}",
              phrase in POOL_FEEDING_DISCLOSURE)
    # Client modules never import the admin tool; no pickup module
    here = os.path.dirname(os.path.abspath(__file__))
    for mod in ("Main.py", "pool_client.py", "pooled_server.py",
                "bootstrap_bundle.py"):
        src = open(os.path.join(here, mod)).read()
        check(f"{mod}: no admin import, no central pickup",
              "import admin_publish" not in src
              and "server_pickup" not in src
              and "PickupClient" not in src)
    check("central pickup module/worker removed",
          not os.path.exists(os.path.join(here, "server_pickup.py"))
          and not os.path.exists(os.path.join(here, "pickup-worker")))
    print(f"\n{sum(checks)}/{len(checks)} PASS")
    sys.exit(0 if all(checks) else 1)
