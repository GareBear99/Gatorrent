#!/usr/bin/env python3
"""Runtime bottleneck regressions (2026-12-10): native Ed25519
equivalence, receipt running totals, announcement verify cache,
parallel user fetch byte-exact, ledger credit batching."""
import os, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import admin_publish as admin
import pooled_server as ps

passed = failed = 0
def check(name, cond):
    global passed, failed
    print(("PASS " if cond else "FAIL ") + name)
    passed += bool(cond); failed += not cond

# Native (when present) is byte-identical to pure-Python RFC8032.
seed = b"\x07" * 32
ident = ps.Identity(seed)
payload = {"job_id": "x", "bytes": 65536}
sig = ident.sign(payload)
check("public key matches pure python", ident.public == ps._publickey(seed))
check("signature matches pure python",
      sig == ps._signature(ps.canonical(payload), seed, ident.public).hex())
check("verify ok", ps.Identity.verify(ident.id, payload, sig))
check("verify tamper refused",
      not ps.Identity.verify(ident.id, {"job_id": "y"}, sig))
check("verify bad length refused",
      not ps.Identity.verify(ident.id, payload, "00"))

# Receipt ledger running totals + replay.
owner, sender, receiver = ps.Identity(), ps.Identity(), ps.Identity()
manifest, chunks = admin.make_manifest(owner, "f.bin", b"A" * 200_000)
ledger = ps.ReceiptLedger()
for i in range(3):
    body = {"job_id": manifest.job_id, "chunk_index": i,
            "sender": sender.id, "receiver": receiver.id,
            "bytes": len(chunks[i]), "nonce": f"nonce-{i:028d}", "at": time.time()}
    r = {**body, "signature": receiver.sign(body)}
    assert ledger.accept(r, manifest)
    assert not ledger.accept(r, manifest)  # replay
check("verified total running", ledger.verified_bytes() == sum(map(len, chunks[:3])))
check("verified by receiver", ledger.verified_bytes(receiver.id) == ledger.verified_bytes())
check("credit by sender", ledger.credit_by_sender() == {sender.id: ledger.verified_bytes()})
check("replays rejected counted", ledger.rejected == 3)

# Parallel user fetch across 3 peers, byte-exact, receipts counted.
peers = []
try:
    for _ in range(3):
        peers.append(ps.PeerNode(ps.Identity(), trusted_owner=owner.id,
                                 rate_bps=50_000_000,
                                 allow_loopback_earning=True).start())
    pool = ps.PeerPool(receiver=ps.Identity(), peers=[p.address for p in peers],
                       allow_loopback_credit=True)
    data = os.urandom(2_000_000)
    m, _ = admin.make_manifest(owner, "big.bin", data)
    for p in peers:
        p.store_verified(m, data)
    got = pool.fetch(m, receiver=ps.Identity())
    check("parallel user fetch byte-exact", got == data)
    check("receipts cover payload", pool.ledger.verified_bytes() == len(data))
    st = pool.stats()
    check("stats online parallel ping", st["pool_peers_online"] == 3)
    check("stats verified from totals", st["verified_bytes_served"] == len(data))

    # Announcement cache: second merge does not re-verify (signature
    # already cached) but still merges; expired never merges.
    node = peers[0]
    ann = peers[1].announcement()
    node._merge_announcements([ann.to_dict()], source_host="127.0.0.1")
    cached = ann.signature in node._ann_verified
    node._merge_announcements([ann.to_dict()], source_host="127.0.0.1")
    check("announcement verify cached", cached)
    check("own announcement cached stable",
          node.announcement() is node.announcement())
finally:
    for p in peers:
        try: p.stop()
        except Exception: pass

# Credit batching: first record immediate, rapid polls batched,
# force flushes, nothing lost.
from pool_client import PoolClient
with tempfile.TemporaryDirectory() as td:
    client = PoolClient({"pool_feeding_enabled": False}, data_dir=td)
    client._fetched_verified_bytes = 5_000_000
    c1 = client.credit()
    n1 = len(open(os.path.join(td, "earning-ledger.jsonl")).readlines())
    client._fetched_verified_bytes += 5_000_000
    client.credit(); client.credit()
    n2 = len(open(os.path.join(td, "earning-ledger.jsonl")).readlines())
    c3 = client.credit(force=True)
    n3 = len(open(os.path.join(td, "earning-ledger.jsonl")).readlines())
    check("first credit records", n1 == 1 and c1["eggs"] > 0)
    check("rapid polls batched (no fsync per poll)", n2 == 1)
    check("force flush records remainder", n3 == 2 and c3["eggs"] > c1["eggs"])

print(f"\n{passed}/{passed + failed} PASS")
sys.exit(1 if failed else 0)
