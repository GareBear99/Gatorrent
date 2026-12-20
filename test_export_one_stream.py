"""User fetch over exactly one serving user's stream: utilization + safety.

One connected user is the whole server. These checks pin that the
single stream fills its cap despite latency (pipelined window),
never overshoots the cap or per-job byte cap under parallelism,
does not resend/re-verify the full manifest per chunk, and does
not inflate chunks with base64 on the serving user's wire.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from admin_publish import make_manifest
from pooled_server import Identity, PeerNode, PeerPool, _rpc

PASS = FAIL = 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS {name} {extra}")
    else:
        FAIL += 1
        print(f"FAIL {name} {extra}")


def one_peer(rate_bps=5_000_000 / 8, delay_ms=0):
    owner, pid = Identity(), Identity()
    node = PeerNode(pid, trusted_owner=owner.id, rate_bps=rate_bps, allow_loopback_earning=True).start()  # drill
    if delay_ms:
        orig = node._handle

        def slow(req, client_address=None):
            time.sleep(delay_ms / 1000)
            return orig(req, client_address)
        node._handle = slow
    pool = PeerPool(Identity(), allow_loopback_credit=True)  # drill
    pool.add_peer(node.address)
    return owner, node, pool


# 1. Sustained single stream fills the cap (bucket drained first).
owner, node, pool = one_peer()
data = os.urandom(2 * 1024 * 1024)
m, _ = make_manifest(owner, "a.bin", data)
node.store_verified(m, data)
node.bucket.tokens = 0
node.bucket.updated = time.monotonic()
t0 = time.monotonic()
got = pool.fetch(m)
dt = time.monotonic() - t0
mbps = len(data) * 8 / 1e6 / dt
check("one stream sustained near cap", got == data and mbps > 4.5,
      f"({mbps:.2f} Mbps of 5 cap)")
check("cap not overshot", node.stats["bytes_served"] == len(data))
node.stop()

# 2. Latency: 100 ms per RPC used to drop a sequential stream to
#    ~4.1 Mbps; the pipelined window must hold near cap.
owner, node, pool = one_peer(delay_ms=100)
m, _ = make_manifest(owner, "b.bin", data)
node.store_verified(m, data)
node.bucket.tokens = 0
node.bucket.updated = time.monotonic()
t0 = time.monotonic()
got = pool.fetch(m)
dt = time.monotonic() - t0
mbps = len(data) * 8 / 1e6 / dt
check("one stream holds cap at 100ms latency", got == data and mbps > 4.5,
      f"({mbps:.2f} Mbps)")
node.stop()

# 3. Manifest referenced, not resent: after storing verified
#    server bytes the peer has it
#    cached; a ref-only get works, an unknown ref is distinct, and a
#    tampered manifest reusing the job_id is still refused.
owner, node, pool = one_peer(rate_bps=10 ** 12)
m, _ = make_manifest(owner, "c.bin", data)
node.store_verified(m, data)
import uuid as _uuid
_recv = Identity(); _nonce = _uuid.uuid4().hex
_proof = {"op": "get-request", "job_id": m.job_id, "chunk_index": 0,
          "sender": node.identity.id, "receiver": _recv.id, "nonce": _nonce}
resp = _rpc(node.address, {"op": "get", "manifest_ref": m.job_id,
                           "chunk_index": 0, "receiver": _recv.id,
                           "nonce": _nonce,
                           "receiver_sig": _recv.sign(_proof)})
check("manifest_ref get ok, binary payload",
      resp.get("ok") and isinstance(resp.get("data_bin"), bytes)
      and "data_b64" not in resp)
resp = _rpc(node.address, {"op": "get", "manifest_ref": "nope",
                           "chunk_index": 0})
check("unknown manifest_ref distinct", resp.get("error") == "manifest unknown")
tampered = m.to_dict()
tampered["name"] = "tampered.bin"
resp = _rpc(node.address, {"op": "get", "manifest": tampered,
                           "chunk_index": 0})
check("tampered manifest same job_id refused", not resp.get("ok"))
node.stop()

# 4. Cold-cache fetch: peer holds chunks but its manifest cache is
#    cleared (restart); fetch must fall back to full manifest once.
owner, node, pool = one_peer(rate_bps=10 ** 12)
m, _ = make_manifest(owner, "d.bin", data)
node.store_verified(m, data)
node._manifests.clear()
check("cold-cache fetch byte-exact", pool.fetch(m) == data)
node.stop()

# 5. Per-job byte cap holds under parallel window.
owner, node, pool = one_peer(rate_bps=10 ** 12)
manifest, chunks = make_manifest(owner, "e.bin", data,
                                 max_bytes=len(data))
pool2 = PeerPool(Identity())
pool2.add_peer(node.address)
# User-to-user put only: a known announced user peer places chunks.
# The offline owner signing key never connects to put.
seeder = PeerNode(Identity(), trusted_owner=owner.id, allow_loopback_earning=True).start()  # drill
node.known_peers[seeder.identity.id] = seeder.announcement()
for idx, chunk in enumerate(chunks):
    resp = _rpc(node.address, {"op": "put", "manifest": manifest.to_dict(),
                               "chunk_index": idx, "data_bin": chunk,
                               "putter": seeder.identity.id,
                               "putter_sig": seeder.identity.sign(
                                   {"op": "put", "job_id": manifest.job_id,
                                    "chunk_index": idx,
                                    "peer": node.identity.id})})
    assert resp.get("ok"), resp
check("first fetch within job cap", pool2.fetch(manifest) == data)
try:
    pool2.fetch(manifest)
    check("second fetch exceeds job cap refused", False)
except RuntimeError:
    check("second fetch exceeds job cap refused", True)
check("job cap accounting exact",
      node.served_bytes_by_job[manifest.job_id] == len(data))
seeder.stop(); node.stop()

print(f"\n{PASS}/{PASS + FAIL} PASS")
sys.exit(1 if FAIL else 0)
