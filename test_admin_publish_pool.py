#!/usr/bin/env python3
"""Admin publish -> static seed bundle -> live pool. Gary never runs
Gatorrent as owner; admin tool makes no network connection, opens
no listener, announces nothing. Throwaway keys, local dirs only."""
import json, os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pool_client import PoolClient
from pooled_server import RendezvousServer

checks = []
def check(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

def run(script, *args):
    return subprocess.run(
        [sys.executable, script, *args],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        capture_output=True, text=True, timeout=60)

if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    admin_dir = os.path.join(tmp, "admin")
    r = run("admin_publish.py", "init-admin", "--out-dir", admin_dir)
    check("offline init-admin", r.returncode == 0)
    trust = os.path.join(admin_dir, "pool_trust.json")
    cfg = json.load(open(trust))
    check("trust has bootstrap_urls, no pickup_urls",
          "bootstrap_urls" in cfg and "pickup_urls" not in cfg)
    data = os.urandom(150_000)
    src = os.path.join(tmp, "release.bin"); open(src, "wb").write(data)
    bundle_dir = os.path.join(tmp, "bundle")
    man = os.path.join(tmp, "manifest.json")
    r = run("admin_publish.py", "publish", "--trust", trust,
            "--owner-seed", os.path.join(admin_dir, "owner-seed.txt"),
            "--file", src, "--manifest-out", man,
            "--bundle-dir", bundle_dir)
    check("admin publish exports bundle, no server contacted",
          r.returncode == 0 and os.path.exists(man))
    manifest = json.load(open(man))
    check("manifest signed by cert owner, covers payload",
          manifest["owner"] == cfg["certificate"]["owner"]
          and manifest["size"] == len(data))
    # stranger seed refused
    from admin_publish import init_admin
    other = os.path.join(tmp, "other"); init_admin(other)
    r = run("admin_publish.py", "publish", "--trust", trust,
            "--owner-seed", os.path.join(other, "owner-seed.txt"),
            "--file", src, "--manifest-out", man,
            "--bundle-dir", bundle_dir)
    check("stranger seed cannot publish", r.returncode != 0)
    # client CLI has no owner/publish commands
    for cmd in ("publish", "init-root", "reset", "pickup-fetch"):
        check(f"client CLI has no {cmd} command",
              run("pooled_server.py", cmd).returncode != 0)
    # one user: inherent feeding, bundle import, owner absent
    seed = RendezvousServer(cfg["root_public"]).start()
    cfg2 = dict(cfg); cfg2["rendezvous_seeds"] = [list(seed.address)]
    trust2 = os.path.join(tmp, "pool_trust.json")
    json.dump(cfg2, open(trust2, "w"))
    c = PoolClient({"allow_private_rendezvous_seeds": True,
                    "bootstrap_urls": [bundle_dir]},
                   data_dir=os.path.join(tmp, "c1"), trust_path=trust2,
                   host="127.0.0.1", discovery_interval=0.5)
    c.start(); time.sleep(1.0)
    check("one user linked inherently, no opt-in config",
          c.stats()["contributional_status"] == "linked")
    check("rendezvous holds only the user, never owner key",
          cfg["certificate"]["owner"] not in seed.announcements
          and len(seed.announcements) == 1)
    check("user imports bundle byte-exact, retains for pool",
          c.fetch_manifest(manifest) == data
          and (manifest["job_id"], 0) in c.peer.store)
    c.stop(); seed.stop()
    # admin tool source: no client/peer/listener/network startup
    src_admin = open(os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "admin_publish.py")).read()
    for token in ("PoolClient", "PeerNode", "import socket",
                  "urllib", "announce_to", "serve_forever"):
        check(f"admin tool contains no {token}", token not in src_admin)
    print(f"\n{sum(checks)}/{len(checks)} PASS")
    sys.exit(0 if all(checks) else 1)
