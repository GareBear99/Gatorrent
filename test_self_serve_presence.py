#!/usr/bin/env python3
"""Anti-self-serving + presence refresh + CROC/DINO retention.

Gary 2026-12-20: website always showed no one detected (client
announced once at start, active window is 30 min), CROC/DINO serving
flow must earn and retain, and you cannot causally serve your own
work to farm.
"""
import os, tempfile, time, uuid
from admin_publish import make_manifest
from earning_ledger import EarningLedger
from pooled_server import Identity, PeerNode, PeerPool

def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name); assert cond, name

owner, server_id, receiver_id = Identity(), Identity(), Identity()
payload = bytes(range(256)) * 2000  # 512,000 bytes, 8 chunks
manifest, _ = make_manifest(owner, "file.bin", payload)

def signed_get(node, receiver, signer=None, chunk=0):
    nonce = uuid.uuid4().hex
    proof = {"op": "get-request", "job_id": manifest.job_id,
             "chunk_index": chunk, "sender": node.identity.id,
             "receiver": receiver.id, "nonce": nonce}
    return {"op": "get", "manifest": manifest.to_dict(),
            "chunk_index": chunk, "receiver": receiver.id,
            "nonce": nonce,
            "receiver_sig": (signer or receiver).sign(proof)}

# --- legitimate distinct-party serve earns (remote source) ---
node = PeerNode(server_id, trusted_owner=owner.id).start()
node.store_verified(manifest, payload)
resp = node._handle(signed_get(node, receiver_id), ("203.0.113.9", 5000))
check("legit distinct serve ok", resp["ok"])
check("legit serve is earning", resp["_pending_charge"][2] is True)

# --- self-serve: delivered, zero earning, logged ---
resp = node._handle(signed_get(node, server_id), ("203.0.113.9", 5000))
check("self-serve delivered", resp["ok"])
check("self-serve earns zero", resp["_pending_charge"][2] is False)
check("self-serve credit rejection logged",
      node.stats["self_serve_credit_rejected"] >= 1)

# --- spoofed receiver (claim other, sign as self) rejected ---
resp = node._handle(signed_get(node, receiver_id, signer=server_id),
                    ("203.0.113.9", 5000))
check("spoofed receiver rejected", not resp["ok"])

# --- same-machine Sybil loopback distinct identity: zero earning ---
resp = node._handle(signed_get(node, receiver_id), ("127.0.0.1", 5000))
check("loopback Sybil earns zero", resp["_pending_charge"][2] is False)
node.stop()

# --- fetch side: loopback Sybil fetch mints no receipt/CROC ---
node = PeerNode(Identity(), trusted_owner=owner.id).start()
node.store_verified(manifest, payload)
pool = PeerPool(receiver=Identity())  # production: no loopback credit
pool.add_peer(node.address)
check("loopback fetch delivers byte-exact", pool.fetch(manifest) == payload)
check("loopback fetch receipted bytes zero",
      pool.last_fetch_receipted_bytes == 0)
check("serve side earning bytes zero", node.stats["bytes_served"] == 0)
check("serve side non-earning counted",
      node.stats["bytes_served_non_earning"] == len(payload))
node.stop()

# --- legitimate flow (drill distinct peers) earns + retains ---
node = PeerNode(Identity(), trusted_owner=owner.id,
                allow_loopback_earning=True).start()
node.store_verified(manifest, payload)
pool = PeerPool(receiver=Identity(), allow_loopback_credit=True)
pool.add_peer(node.address)
check("legit fetch byte-exact", pool.fetch(manifest) == payload)
check("legit fetch receipted = payload",
      pool.last_fetch_receipted_bytes == len(payload))
check("legit serve earning = payload",
      node.stats["bytes_served"] == len(payload))
node.stop()

# --- ledger: CROC/DINO earn, persist across restart, self rejected ---
path = os.path.join(tempfile.mkdtemp(), "ledger.jsonl")
led = EarningLedger(path)
rec = led.record("serverpeer", served=len(payload), nonce="s1",
                 elapsed_s=3600, counterparty="receiverpeer")
check("DINO earned on served", rec["dino"] > 0)
rec2 = led.record("receiverpeer", fetched=len(payload), nonce="f1",
                  counterparty="serverpeer")
check("CROC earned on fetched", rec2["croc"] > 0)
try:
    led.record("serverpeer", served=1000, nonce="self1",
               counterparty="serverpeer"); check("ledger self-serve rejected", False)
except ValueError:
    check("ledger self-serve rejected", True)
led2 = EarningLedger(path)  # restart: balances retained exactly
check("DINO retained after restart",
      led2.balances["serverpeer"]["dino"] == rec["dino"])
check("CROC retained after restart",
      led2.balances["receiverpeer"]["croc"] == rec2["croc"])
print("amounts: served/fetched", len(payload),
      "DINO", rec["dino"], "CROC", rec2["croc"])

# --- presence refresh: running client re-announces ---
node = PeerNode(Identity(), trusted_owner=owner.id).start()
calls = []
node.sync_https = lambda urls=(): calls.append(time.time()) or []
node.start_auto_discovery(seeds=(), discovery_urls=("https://example.invalid",),
                          https_refresh_seconds=1.0)
time.sleep(2.3)
node.stop()
check("presence refresh re-announces (>=2 in 2.3s at 1s test interval)",
      len(calls) >= 2)
print("presence sync calls:", len(calls))
print("ALL PASS")
