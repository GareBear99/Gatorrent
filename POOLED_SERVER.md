# Gatorrent pooled server — owner free bandwidth, verified, forced reset, discovery

Implemented in `pooled_server.py`, tested by `test_pooled_server.py`
(33 checks, all passing 2026-12-09). Stdlib only, no new dependency.

## The idea, plainly

The server is the pool. Every online Gatorrent user who opts in
contributes a capped slice of their connection (default cap 5 Mbps,
per-job byte cap on top). Pooled together, those slices are a stable
server the owner does not pay egress for: the owner publishes a file
once, peers store and serve it, and the owner's machine is not the
one handing out copies. If a peer goes offline, fetching fails over
to the next replica — the pool degrades, it does not die. That is
the "stable connection overhaul": many small real connections,
striped chunks, health-scored failover, instead of one server.

## Where the entry point is

The entry point is **not** the bandwidth and not a server door.
It is a **signed job manifest**:

1. Owner splits a file into 64 KiB chunks and signs a manifest:
   file hash, every chunk hash, expiry, max bytes the pool may serve.
2. A peer only stores/serves chunks named in a manifest signed by
   the owner key it trusts. A stranger's manifest is refused
   (tested). An expired manifest is refused (tested).
3. So nobody else can point the pool at their traffic: without the
   owner's signature, the pool does nothing for you. That is how the
   owner safely "grabs" the pooled bandwidth and nobody else can
   steal it — the right to use the pool is a signature, not access
   to a server.

## Forced reset — lose the owner key, everyone is forced back

Two keys, two jobs:

- **Root key** — pinned inside every shipped client
  (`pool_trust.json`), kept **offline** by the owner. It signs owner
  certificates only, never manifests.
- **Owner key** — day-to-day operational key that signs manifests.
  This is the one that can be lost.

A reset is a root-signed **owner certificate at a higher epoch**
naming a brand-new owner key. The lost key is not needed. Every
peer adopts the highest epoch it has ever seen and can never go
back:

- Broadcast the reset certificate to rendezvous seeds and any
  reachable peers (`Pool.broadcast_certificate`); gossip carries it
  peer-to-peer from there, and the auto-discovery loop picks it up
  with zero user action.
- On adopting it, a peer switches its trusted owner, **drops all
  old-owner jobs**, and refuses old-owner manifests from then on.
- A peer that was offline during the reset is forced onto the new
  owner the moment it returns: re-registering with a rendezvous
  seed hands it the current certificate, and gossip does the same.
- The epoch is persisted to disk, so restarting a client cannot
  downgrade it; replaying an old certificate is refused.
- A forged reset (signed by anyone but the pinned root) is refused,
  at any epoch. That is what stops a hijacker forcing the pool
  onto themselves.

All of the above is tested: direct broadcast, gossip-only reach,
offline-return, downgrade replay, forged root, restart persistence,
auto-discovery with no user action, and the new owner publishing
and fetching on the forced pool.

**The one honest bound:** if the *root* key itself is lost, no
cryptographic reset is possible — by design, because anything that
could reset without the root could also be used by a stranger to
steal the pool. The fallback then is a signed app update carrying
a new pinned root. So: back the root seed up offline, in more than
one place, and never ship it.

## Discovery — how peers find each other and the current owner

- **Signed peer announcements** {peer key, address, pool, owner
  epoch, expiry}, verified by every receiver. Tampered
  announcements are refused (tested); stale-epoch announcements are
  not stored or used after a reset.
- **Rendezvous seeds** (`RendezvousServer`) are untrusted bootstrap
  points, control plane only — they carry announcements and the
  current owner certificate, never file bytes. Clients verify every
  signature themselves, so a seed can withhold but cannot forge a
  peer or an owner. Use several seeds; gossip covers seed outages.
  A seed also reports each peer's observed (reflexive) address.
- **Gossip / peer exchange:** peers swap announcements and their
  highest owner certificate, so discovery and resets propagate
  through the pool itself.
- **Auto-discovery loop** (`start_auto_discovery`): announce +
  discover on a timer. This is what makes reset propagation and
  peer joining automatic from the user's end.

## How bandwidth is verified (real-time connective packets)

Bandwidth is never self-reported. A transfer counts only when a real
packet lands and checks out:

- Receiver verifies `sha256(chunk)` against the signed manifest.
  Tampered chunk = skipped, no credit, peer health drops (tested).
- Receiver then signs a receipt {job, chunk, sender, receiver,
  bytes, nonce, time}. Receipts are hash-chained in a ledger.
- Replayed receipt (same nonce) = rejected (tested).
- Self-dealing (sender == receiver) = rejected (tested).
- Forged receipt (signed by anyone but the receiver) = rejected
  (tested).
- Two fake peers passing junk between themselves earn nothing on
  the owner ledger, because the receipt that counts for an owner job
  is signed by the owner-side receiver who actually got verified
  bytes. Credit (`credit_bytes_by_peer`) comes only from receipts.

Website/economy stats (`Pool.stats()`) are built from receipts only:
peers online, verified bytes served, verified Mbps average, receipt
count/rejections, per-peer credit — plus the `total_bandwidth_mbps` /
`total_clients` / `network_capacity_gbh` keys the app UI already
reads. No live total is invented when no pool is connected.

## Honest bounds

- Capacity is the sum of opted-in peers' caps **while they are
  online**. One user online = one small slice, not a datacentre.
  It grows with users; that is the model, stated plainly.
- Tested on localhost TCP (publish/fetch, peer death, reset and
  discovery paths above).
- Rendezvous-reported reflexive addresses help NAT cases, but a
  peer behind symmetric NAT may still not be directly reachable;
  such peers can download and gossip but may not serve until a
  relay path exists. Stated, not faked.
- Contribution is opt-in and capped (rate bucket + per-job byte
  cap), so a user's own connection is never silently drained.
- Clients that never come back online cannot be forced anywhere —
  forcing happens on contact (seed, gossip, or auto-discovery),
  which for any returning client is automatic.

## Run it

```
python3 pooled_server.py demo                 # 3-peer demo, one dies
python3 test_pooled_server.py                 # full test suite
python3 pooled_server.py init-root --out-dir ~/gatorrent-owner \
    --seed <rendezvous-host:port>             # one-time: root+owner
                                              # keys, pool_trust.json
python3 pooled_server.py rendezvous --trust pool_trust.json --port 8791
python3 pooled_server.py reset --root-seed ~/gatorrent-owner/root-seed.txt \
    --current-epoch 1 --out-dir ~/gatorrent-owner
                                              # lost owner key: root-signs
                                              # epoch-2 reset certificate
```

Ship `pool_trust.json` inside the client (pinned root + epoch-1
certificate + rendezvous seeds). Start client peers with
`peer_from_trust_config(...)`. Never ship `root-seed.txt` or any
owner seed.
