#!/usr/bin/env python3
"""Owner-side pool use proof: offline signed material + slot grant
enter through static bundle, linked clients carry/detect on extra
runoff, eggs queue -> hatch -> crack -> final receipt who fed
what. Gary/owner never runs Gatorrent, no owner leak, no slot
sold, bounds/Sybil limits honest. Throwaway keys, loopback only."""
import json, os, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pool_client import PoolClient
from pool_economy import EggQueue, extra_runoff_mbps, valid_slot_grant
from pooled_server import Identity, RendezvousServer

checks = []
def check(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

def run(script, *args):
    return subprocess.run([sys.executable, script, *args],
        cwd=os.path.dirname(os.path.abspath(__file__)),
        capture_output=True, text=True, timeout=60)

if __name__ == "__main__":
    tmp = tempfile.mkdtemp()
    admin_dir = os.path.join(tmp, "admin")
    check("offline init-admin", run(
        "admin_publish.py", "init-admin", "--out-dir", admin_dir
    ).returncode == 0)
    trust = os.path.join(admin_dir, "pool_trust.json")
    cfg = json.load(open(trust))
    owner_id = cfg["certificate"]["owner"]
    data = os.urandom(400_000)
    src = os.path.join(tmp, "owner-material.bin")
    open(src, "wb").write(data)
    bundle = os.path.join(tmp, "bundle")
    man_path = os.path.join(tmp, "manifest.json")
    check("owner exports signed material offline, no contact", run(
        "admin_publish.py", "publish", "--trust", trust,
        "--owner-seed", os.path.join(admin_dir, "owner-seed.txt"),
        "--file", src, "--manifest-out", man_path,
        "--bundle-dir", bundle).returncode == 0)
    manifest = json.load(open(man_path))
    grant_path = os.path.join(tmp, "slot-grant.json")
    check("owner signs slot grant offline", run(
        "admin_publish.py", "sign-slot", "--trust", trust,
        "--owner-seed", os.path.join(admin_dir, "owner-seed.txt"),
        "--job-id", manifest["job_id"], "--capacity-mbps", "2.0",
        "--duration-seconds", "3600", "--max-bytes", "400000",
        "--grant-out", grant_path).returncode == 0)
    grant = json.load(open(grant_path))
    check("slot grant valid against trusted owner",
          valid_slot_grant(grant, owner_id))
    check("forged slot grant refused",
          not valid_slot_grant({**grant, "capacity_mbps": 5.0},
                               owner_id))
    check("stranger-signed grant refused",
          not valid_slot_grant(grant, Identity().id))

    # Runoff math: nobody online = zero; two clients extra runoff
    check("nobody online, zero runoff, nothing allocates",
          extra_runoff_mbps(0)["extra_runoff_mbps"] == 0)
    r2 = extra_runoff_mbps(2, current_transfer_mbps=1.0)
    check("two clients: live runoff tiny, extra = spare cap",
          r2["pool_live_flow_mbps"] == 0.222222
          and r2["extra_runoff_mbps"] == 9.0)

    seed = RendezvousServer(cfg["root_public"]).start()
    cfg2 = dict(cfg); cfg2["rendezvous_seeds"] = [list(seed.address)]
    trust2 = os.path.join(tmp, "pool_trust.json")
    json.dump(cfg2, open(trust2, "w"))

    def client(i):
        return PoolClient(
            {"allow_private_rendezvous_seeds": True,
             "bootstrap_urls": [bundle]},
            data_dir=os.path.join(tmp, f"c{i}"), trust_path=trust2,
            host="127.0.0.1", discovery_interval=0.5,
            allow_loopback_credit_for_drill=True)

    c0, c1 = client(0), client(1)
    c0.start(); c1.start(); time.sleep(1.5)
    st0 = c0.stats()
    check("clients detect each other, owner absent from pool",
          st0["detected_clients"] == 2
          and owner_id not in seed.announcements
          and len(seed.announcements) == 2)
    check("extra runoff live from pooled clients",
          st0["extra_runoff_mbps"] > 9.0)

    alloc = c0.allocate_slot(grant)
    check("slot allocated against extra runoff, not sold",
          alloc["capacity_mbps"] == 2.0 and alloc["paid"] is False
          and c0.slot_allocator.allocated_mbps() == 2.0)
    try:
        c0.allocate_slot(grant); replay = False
    except ValueError:
        replay = True
    check("slot grant replay refused", replay)
    big = dict(grant)
    from pool_economy import make_slot_grant
    from admin_publish import load_seed
    signer = load_seed(os.path.join(admin_dir, "owner-seed.txt"))
    oversized = make_slot_grant(signer, manifest["job_id"], 5.0,
                                3600, 400000)
    # drain runoff with a second valid allocation, then refuse
    c0.allocate_slot(oversized)
    third = make_slot_grant(signer, manifest["job_id"], 5.0,
                            3600, 400000)
    try:
        c0.allocate_slot(third); refused = False
    except ValueError:
        refused = True
    check("allocation beyond extra runoff refused", refused)

    # Signed material enters via first holder, pool carries it
    check("first holder imports owner material byte-exact",
          c0.fetch_manifest(manifest) == data)
    check("second client fetches from pool byte-exact",
          c1.fetch_manifest(manifest) == data)
    check("carrier contributing, fetcher credited",
          c0.stats()["contributional_status"] == "contributing"
          and c1.credit()["croc_in_platform"] > 0)

    # Egg queue: departures -> hatch -> crack -> final receipt
    q = EggQueue()
    check("less than one egg queues honestly, no hatch",
          q.feed("alice", "presence", 4.0, nonce="n1")["eggs"] == 0.4
          and q.hatch_and_crack() is None
          and q.snapshot()["queued_eggs"] == 0.4)
    q.feed("bob", "served", 4.0, nonce="n2",
           slot_id=grant["slot_id"], job_id=manifest["job_id"])
    q.feed("carol", "fetched", 5.0, nonce="n3")
    receipt = q.hatch_and_crack()
    who = {y["contributor"]: y for y in receipt["who_fed_what"]}
    check("whole egg hatches and cracks to final receipt",
          receipt["eggs_hatched"] == 1
          and receipt["eggs_cracked"] == 1
          and receipt["siphon_mb"] == 10.0)
    check("final receipt tracks who fed what exactly",
          who["alice"]["siphon_mb"] == 4.0
          and who["bob"]["siphon_mb"] == 4.0
          and who["carol"]["siphon_mb"] == 2.0
          and abs(sum(y["share"] for y in who.values()) - 1) < 1e-9)
    check("yield pro-rata: DINO presence/served, CROC fetched",
          who["alice"]["dino_in_platform"] == 0.004
          and who["bob"]["dino_in_platform"] == 0.004
          and who["carol"]["croc_in_platform"] == 0.02)
    check("slot/job carriage named on final receipt",
          receipt["slot_ids"] == [grant["slot_id"]]
          and receipt["job_ids"] == [manifest["job_id"]])
    check("remainder departure stays queued for next egg",
          q.snapshot()["queued_siphon_mb"] == 3.0)
    check("final receipt chain verifies", q.verify_chain())
    try:
        q.feed("alice", "presence", 1.0, nonce="n1"); rep = False
    except ValueError:
        rep = True
    check("egg departure replay refused", rep)
    for bad in (("x", "bogus", 1.0), ("x", "presence", 0),
                ("x", "presence", 1001.0)):
        try:
            q.feed(*bad); ok = False
        except ValueError:
            ok = True
        check(f"bounded refusal {bad[1]} {bad[2]}", ok)

    # Live client egg queue fed from real credit departures
    time.sleep(1.0)
    c0.credit(force=True); c1.credit(force=True)
    snap = c1.stats()["egg_queue"]
    check("live credit feeds egg queue departures",
          snap["queued_departures"] >= 1
          and snap["queued_siphon_mb"] > 0)

    # Admin tool still has no network/client surface
    src_admin = open(os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "admin_publish.py")).read()
    for token in ("PoolClient", "PeerNode", "import socket",
                  "urllib", "announce_to", "serve_forever"):
        check(f"admin tool contains no {token}",
              token not in src_admin)
    c0.stop(); c1.stop(); seed.stop()
    check("all offline: zero runoff again",
          c0.stats()["pool_flow_mbps"] == 0)
    print(f"\n{sum(checks)}/{len(checks)} PASS")
    sys.exit(0 if all(checks) else 1)
