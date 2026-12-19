# Gatorrent discovery Worker (local build, not deployed)

Event-driven minimal bootstrap only. There is no periodic
heartbeat and no central server: users' live pooled connections
are the service, and detection comes only from live pooled
clients. This phone book exists solely because a new client must
learn one live peer address. Exactly what it stores: signed peer
announcements (public key, host, port, expiry) and the public
owner certificate, up to 48 hours. Exactly what it sees: the IP
address of clients that sync with it. It stores no content, no
accounts, and no credit, and ordinary pool use does not contact
it. Content itself moves peer-to-peer; the first copy enters via
the static seed bundle (bootstrap_bundle.py), not through here.

## Flow

1. GitHub Pages serves `discovery_bootstrap.json` with the Worker base
   URL when enabled. The pre-deploy staging copy is disabled and carries
   no live URL.
2. A client announces once on start with one combined
   `POST /v1/sync` request. If its signed announcement used a local
   placeholder host, the Worker returns the observed public address,
   stores nothing, and the client re-announces once bound to that
   address. That is the worst case of two Worker requests per session.
3. The signed peer record lasts 48 hours. The client fetches peers on
   demand only when real work needs them, caches the result for 30
   minutes, and refreshes its own record only during that real work
   when expiry is within six hours.
4. Address or reachability change triggers one re-announce through
   `notify_address_changed`.
5. After bootstrap, peers gossip and exchange known peer lists
   peer-to-peer. Gossip uses zero Worker requests.

The Worker is an untrusted phone book. It verifies announcement and
owner-certificate signatures, exact request shape, body size, expiry,
pool, source-address binding, private/loopback refusal, peer cap, and
per-IP/per-peer rate limits. Clients still verify every announcement
and owner certificate themselves, including root signature and
monotonic epoch, so the Worker can withhold peers but cannot forge a
peer or certificate. Announcements claiming the offline owner
signing key are refused: Gary never runs Gatorrent as owner, so
that key has no peer runtime, address, or port. State is ephemeral in one Durable Object; eviction only
means clients re-announce at next start, address change, or on-demand
work. No file bytes, downloads, media, or ledger data pass through it.

## Request budget

- Typical session: 1 Worker request.
- Worst-case session with observed-address re-announce: 2 requests.
- Address change: 1 request each.
- Cached on-demand fetch: 0 requests.
- Uncached on-demand sync: 1 request.
- Gossip: 0 Worker requests.

At the free-tier 100,000 requests/day, worst-case two-request sessions
support 50,000 sessions/day. That is 50,000 users/day at one session
each, 25,000 at two sessions each, or 12,500 at four sessions each,
before address changes and uncached on-demand syncs. This is request
arithmetic, not a claim about NAT reachability or Durable Object CPU
under a live hostile load.

## Deploy gate

Not deployed. Deploy requires Gary's explicit approval, setting the
public `ROOT_PUBLIC_HEX` from `pool_trust.json`, deploying the Worker
and Durable Object migration, enabling the Pages bootstrap with the
real Worker URL, signing/pinning that URL in the shipped trust or
bootstrap route, then public discovery and one-user retests before any
package rebuild or release.

## Public pool stats (2026-12-18)

`GET /v1/pool-stats.json` serves the website Active pool cards from
the same Durable Object: active clients are signed announcements seen
in the last 30 minutes; verified rate comes only from receiver-signed
segment receipts batch-published to `POST /v1/receipts` (up to 100
per request, client flushes at 50 receipts or 30 s of real transfer).
No owner machine, no heartbeat, no KV. Honest zero when nobody has
announced. Request math at 100 daily users: ~2 syncs + receipt
batches (full-rate 5 Mbps = ~10 segments/s = one batch per 5 s while
transferring; a heavy hour ≈ 720 requests/user) + website reads
(cached 15 s at edge) — orders of magnitude under the 100,000/day
free tier.
