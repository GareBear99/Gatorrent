#!/usr/bin/env python3
"""Tests for pooled_server. Run: python3 test_pooled_server.py"""
import time
import uuid

from pooled_server import (Identity, PeerNode, Pool, ReceiptLedger, _rpc,
                           demo, make_manifest)


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    assert cond, name


def main():
    # identity sign/verify, wrong key and tamper rejected
    a, b = Identity(), Identity()
    sig = a.sign({"x": 1})
    check("sign/verify roundtrip", Identity.verify(a.id, {"x": 1}, sig))
    check("wrong key rejected", not Identity.verify(b.id, {"x": 1}, sig))
    check("tampered payload rejected",
          not Identity.verify(a.id, {"x": 2}, sig))

    owner = Identity()
    peers = [PeerNode(Identity(), trusted_owner=owner.id).start()
             for _ in range(3)]
    pool = Pool(owner=owner)
    for p in peers:
        pool.add_peer(p.address)
    payload = bytes(range(256)) * 2000          # 512,000 bytes, 8 chunks
    manifest = pool.publish("owner-file.bin", payload, replicas=2)

    # stranger manifest (not owner-signed) gets no service: entry point
    stranger = Identity()
    bad_manifest, bad_chunks = make_manifest(stranger, "evil.bin", b"x" * 100)
    import base64
    resp = _rpc(peers[0].address,
                {"op": "put", "manifest": bad_manifest.to_dict(),
                 "chunk_index": 0,
                 "data_b64": base64.b64encode(bad_chunks[0]).decode()})
    check("non-owner manifest refused by peer", not resp["ok"])

    # expired owner manifest refused
    old, _ = make_manifest(owner, "old.bin", b"y" * 10, ttl_seconds=-1)
    resp = _rpc(peers[0].address,
                {"op": "get", "manifest": old.to_dict(), "chunk_index": 0})
    check("expired manifest refused", not resp["ok"])

    # peer dies, fetch still completes striped from the rest
    peers[0].stop()
    fetched = pool.fetch(manifest)
    check("fetch after peer death reconstructs file", fetched == payload)
    stats = pool.stats()
    check("stats peers online = 2", stats["pool_peers_online"] == 2)
    check("verified bytes = payload size",
          stats["verified_bytes_served"] == len(payload))
    check("credit only to serving peers",
          sum(stats["credit_bytes_by_peer"].values()) == len(payload))

    # replayed receipt rejected (same nonce twice)
    ledger = ReceiptLedger()
    body = {"job_id": manifest.job_id, "chunk_index": 0,
            "sender": peers[1].identity.id, "receiver": owner.id,
            "bytes": 100, "nonce": uuid.uuid4().hex, "at": time.time()}
    receipt = {**body, "signature": owner.sign(body)}
    check("first receipt accepted", ledger.accept(receipt, manifest))
    check("replayed receipt rejected", not ledger.accept(receipt, manifest))

    # self-dealing receipt (sender == receiver) rejected
    body2 = {**body, "sender": owner.id, "nonce": uuid.uuid4().hex}
    receipt2 = {**body2, "signature": owner.sign(body2)}
    check("self-dealing receipt rejected",
          not ledger.accept(receipt2, manifest))

    # forged receipt (signed by someone other than receiver) rejected
    body3 = {**body, "nonce": uuid.uuid4().hex}
    receipt3 = {**body3, "signature": stranger.sign(body3)}
    check("forged receipt rejected", not ledger.accept(receipt3, manifest))

    # tampered chunk in a peer store is skipped, good replica used
    victim = peers[1]
    # tamper a chunk whose other replica is on a still-live peer
    key = next(k for k in victim.store if k in peers[2].store)
    victim.store[key] = b"\x00" * len(victim.store[key])
    pool2 = Pool(owner=owner)
    for p in peers[1:]:
        pool2.add_peer(p.address)
    check("tampered chunk skipped, file still exact",
          pool2.fetch(manifest) == payload)

    for p in peers[1:]:
        p.stop()

    # ---- forced reset + discovery ------------------------------------
    import os, tempfile
    from pooled_server import (RendezvousServer, make_announcement,
                               make_owner_certificate, reset_owner)
    root = Identity()                       # pinned in clients, offline
    owner1 = Identity()                     # day-to-day, about to be "lost"
    cert1 = make_owner_certificate(root, owner1, epoch=1)
    rdv = RendezvousServer(root_public=root.id).start()
    state_file = os.path.join(tempfile.mkdtemp(), "trust.json")
    rpeers = [PeerNode(Identity(), root_public=root.id, certificate=cert1,
                       state_path=state_file if i == 0 else None).start()
              for i in range(3)]
    for p in rpeers:
        p.announce_to([rdv.address])
    pool1 = Pool(owner=owner1, root_public=root.id, certificate=cert1)
    found = pool1.discover([rdv.address])
    check("discovery finds all announced peers", len(found) == 3)
    payload2 = b"reset-pool payload " * 4000
    man1 = pool1.publish("before-reset.bin", payload2, replicas=2)
    check("pre-reset publish/fetch works", pool1.fetch(man1) == payload2)

    # forged announcement (tampered port) refused by rendezvous
    forged = make_announcement(rpeers[0].identity, "127.0.0.1", 1,
                               "gatorrent", 1).to_dict()
    forged["port"] = 2
    resp = _rpc(rdv.address, {"op": "register", "announcement": forged})
    check("forged announcement refused", not resp["ok"])

    # owner1 key lost. Root forces reset to owner2 at epoch 2, reaching
    # only the rendezvous + one peer directly.
    owner2 = Identity()
    cert2 = reset_owner(root, owner2, current_epoch=1)
    pool2 = Pool(owner=owner2, root_public=root.id, certificate=cert2)
    pool2.add_peer(rpeers[0].address)
    reached = pool2.broadcast_certificate(cert2, seeds=[rdv.address])
    check("reset broadcast switched reached peer", reached["switched"] == 1)
    check("reached peer now trusts new owner",
          rpeers[0].trusted_owner == owner2.id and rpeers[0].owner_epoch == 2)
    check("old-owner jobs dropped on switch", len(rpeers[0].store) == 0)
    resp = _rpc(rpeers[0].address,
                {"op": "get", "manifest": man1.to_dict(), "chunk_index": 0})
    check("old owner manifest refused after reset", not resp["ok"])

    # peer 1 was not reached directly: gossip from peer 0 forces it
    rpeers[1].known_peers[rpeers[0].identity.id] = rpeers[0].announcement()
    rpeers[1].discover()
    check("gossip forces untouched peer onto reset owner",
          rpeers[1].trusted_owner == owner2.id and rpeers[1].owner_epoch == 2)

    # peer 2 was offline for all of it: re-registering forces it
    check("offline peer still on old owner before return",
          rpeers[2].trusted_owner == owner1.id)
    rpeers[2].announce_to([rdv.address])
    check("returning peer forced onto reset owner by rendezvous",
          rpeers[2].trusted_owner == owner2.id and rpeers[2].owner_epoch == 2)

    # downgrade replay + forged root reset both refused
    check("epoch-1 replay refused (no downgrade)",
          not rpeers[0].apply_certificate(cert1.to_dict())
          and rpeers[0].owner_epoch == 2)
    evil_root, evil_owner = Identity(), Identity()
    evil = reset_owner(evil_root, evil_owner, current_epoch=98)
    check("forged-root reset refused",
          not rpeers[0].apply_certificate(evil.to_dict())
          and rpeers[0].trusted_owner == owner2.id)

    # epoch persists across restart: reborn peer cannot be downgraded
    reborn = PeerNode(Identity(), root_public=root.id, certificate=cert1,
                      state_path=state_file)
    check("persisted epoch survives restart, no downgrade",
          reborn.owner_epoch == 2 and reborn.trusted_owner == owner2.id)

    # new owner can actually use the forced pool; discovery is clean
    for p in rpeers:
        p.announce_to([rdv.address])
    pool3 = Pool(owner=owner2, root_public=root.id, certificate=cert2)
    check("post-reset discovery finds forced peers",
          len(pool3.discover([rdv.address])) == 3)
    man2 = pool3.publish("after-reset.bin", payload2, replicas=2)
    check("new owner publish/fetch on forced pool",
          pool3.fetch(man2) == payload2)

    # auto-discovery loop: no user action, reset arrives on its own
    late = PeerNode(Identity(), root_public=root.id, certificate=cert1).start()
    late.start_auto_discovery([rdv.address], interval=0.2)
    deadline = time.time() + 10
    while time.time() < deadline and late.owner_epoch != 2:
        time.sleep(0.1)
    check("auto-discovery forces late peer with no user action",
          late.owner_epoch == 2 and late.trusted_owner == owner2.id)
    late.stop()
    # trust-config path exactly as shipped client would use it
    from pooled_server import init_root, load_trust_config, peer_from_trust_config
    cfg_dir = tempfile.mkdtemp()
    cfg = init_root(cfg_dir)
    check("init-root writes pinned-root trust config",
          len(cfg["root_public"]) == 64 and cfg["certificate"]["epoch"] == 1)
    shipped = peer_from_trust_config(Identity(), load_trust_config(
        os.path.join(cfg_dir, "pool_trust.json")), auto_discover=False)
    check("peer from trust config starts on epoch-1 owner",
          shipped.owner_epoch == 1)
    shipped.stop()

    for p in rpeers:
        p.stop()
    rdv.stop()

    result = demo()
    check("demo end-to-end", result["bytes"] > 0
          and result["stats"]["verified_bytes_served"] == result["bytes"])
    print("ALL PASS")


if __name__ == "__main__":
    main()
