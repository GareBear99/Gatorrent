#!/usr/bin/env python3
"""Finish checks: trust validation, key-material protection, ledger
crash recovery, client fetch credit, admin publish/reset.
Local only; throwaway keys in tmp; no release, no network beyond loopback."""
import json, os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from earning_ledger import EarningLedger
from pool_client import PoolClient
from admin_publish import init_admin, load_seed, make_manifest
from pooled_server import (Identity, RendezvousServer,
                           load_trust_config, validate_trust_config)

checks = []
def check(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

def cli(*args):
    return subprocess.run([sys.executable, "pooled_server.py", *args],
                          cwd=os.path.dirname(os.path.abspath(__file__)),
                          capture_output=True, text=True, timeout=60)

def admin_cli(*args):
    return subprocess.run([sys.executable, "admin_publish.py", *args],
                          cwd=os.path.dirname(os.path.abspath(__file__)),
                          capture_output=True, text=True, timeout=60)

if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    owner_dir = os.path.join(tmp, "admin")
    cfg = init_admin(owner_dir)
    trust = os.path.join(owner_dir, "pool_trust.json")

    # trust validation: good passes, secret/bad-cert rejected
    check("valid trust config accepted", load_trust_config(trust)["pool_id"] == "gatorrent")
    bad = json.loads(json.dumps(cfg)); bad["root_seed"] = "ab" * 32
    try:
        validate_trust_config(bad); check("secret in trust rejected", False)
    except ValueError:
        check("secret in trust rejected", True)
    bad2 = json.loads(json.dumps(cfg)); bad2["root_public"] = Identity().id
    try:
        validate_trust_config(bad2); check("cert not signed by root rejected", False)
    except ValueError:
        check("cert not signed by root rejected", True)
    check("admin init refuses overwrite of root material",
          admin_cli("init-admin", "--out-dir", owner_dir).returncode != 0)
    check("client CLI has no init/publish owner commands",
          cli("init-root", "--out-dir", owner_dir).returncode != 0
          and cli("publish").returncode != 0)
    r = cli("verify-trust", "--trust", trust)
    check("CLI verify-trust", r.returncode == 0 and '"ok": true' in r.stdout)

    # ledger torn-tail recovery; mid-chain tamper still stops
    lp = os.path.join(tmp, "ledger.jsonl")
    led = EarningLedger(lp)
    led.record("p1", served=1_000_000, nonce="a", elapsed_s=10)
    with open(lp, "a") as f:
        f.write('{"prev": "x", "hash": "y", "rec": {"peer": "p1", "ser')  # torn
    led2 = EarningLedger(lp)
    check("torn ledger tail recovered, balance kept",
          led2.balances["p1"]["served"] == 1_000_000)
    led2.record("p1", served=1_000_000, nonce="b", elapsed_s=10)
    check("ledger writable after recovery",
          EarningLedger(lp).balances["p1"]["served"] == 2_000_000)
    lines = open(lp).read().splitlines()
    lines[0] = lines[0].replace("1000000", "9000000")
    open(lp, "w").write("\n".join(lines) + "\n")
    try:
        EarningLedger(lp); check("mid-chain tamper rejected", False)
    except ValueError:
        check("mid-chain tamper rejected", True)

    # client fetch_manifest: verified bytes -> CROC/egg credit persisted
    seed = RendezvousServer(cfg["root_public"]).start()
    cfg2 = dict(cfg); cfg2["rendezvous_seeds"] = [list(seed.address)]
    trust2 = os.path.join(tmp, "pool_trust.json")
    json.dump(cfg2, open(trust2, "w"))
    clients = []
    for i in range(2):
        c = PoolClient({"allow_private_rendezvous_seeds": True},
                       data_dir=os.path.join(tmp, f"c{i}"), trust_path=trust2,
                       host="127.0.0.1", discovery_interval=0.5,
                       allow_loopback_credit_for_drill=True)
        c.start(); clients.append(c)
    time.sleep(1.2)
    owner = load_seed(os.path.join(owner_dir, "owner-seed.txt"))
    data = os.urandom(200_000)
    manifest, _ = make_manifest(owner, "finish.bin", data)
    for c in clients:
        c.peer.store_verified(manifest, data)
    got = clients[0].fetch_manifest(manifest.to_dict())
    cred = clients[0].credit()
    check("client fetch_manifest exact", got == data)
    check("fetch credit persisted (croc+eggs > 0)",
          cred["croc_in_platform"] > 0 and cred["eggs"] > 0)
    check("credit idempotent on re-read",
          clients[0].credit()["croc_in_platform"] == cred["croc_in_platform"])

    # Publishing is the standalone admin tool only, exporting a
    # static seed bundle; there is no central pickup server and
    # the client CLI has no publish command at all.
    src = os.path.join(tmp, "cli.bin"); open(src, "wb").write(data)
    man = os.path.join(tmp, "manifest.json")
    bundle_dir = os.path.join(tmp, "bundle")
    for c in clients:
        c.bootstrap_urls = [bundle_dir]
    r = admin_cli("publish", "--trust", trust2,
                  "--owner-seed", os.path.join(owner_dir, "owner-seed.txt"),
                  "--file", src, "--manifest-out", man,
                  "--bundle-dir", bundle_dir,
                  "--allow-private-seeds")
    check("admin publish exports static seed bundle",
          r.returncode == 0 and os.path.exists(man))
    out = os.path.join(tmp, "cli-out.bin")
    r = cli("bootstrap-fetch", "--trust", trust2,
            "--allow-private-seeds", "--manifest", man,
            "--out", out, "--bootstrap-url", bundle_dir)
    check("CLI bootstrap-fetch exact",
          r.returncode == 0 and open(out, "rb").read() == data)
    # Reset: offline admin signs epoch 2 and exports the cert into
    # the static bundle; clients adopt it from the bundle. The
    # admin tool contacts no user or peer and no server.
    r = admin_cli("reset", "--root-seed",
                  os.path.join(owner_dir, "root-seed.txt"),
                  "--current-epoch", "1", "--out-dir", owner_dir)
    check("admin reset signs epoch 2", r.returncode == 0)
    r = admin_cli("export-cert", "--trust", trust2, "--certificate",
                  os.path.join(owner_dir, "reset-certificate.json"),
                  "--bundle-dir", bundle_dir,
                  "--allow-private-seeds")
    check("admin export-cert into seed bundle", r.returncode == 0)
    switched = [c.sync_bootstrap_certificate() for c in clients]
    check("clients forced to epoch 2 via bundle cert",
          all(switched)
          and all(c.stats()["owner_epoch"] == 2 for c in clients))
    for c in clients:
        c.stop()
    seed.stop()
    print(f"\n{sum(checks)}/{len(checks)} PASS")
    sys.exit(0 if all(checks) else 1)
