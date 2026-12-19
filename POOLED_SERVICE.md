# Gatorrent pooled service — architecture

There is no central server. Users' live pooled connections
themselves form and stay up the service. Pooled runoff from
whoever is online keeps it up; nobody online means nobody is
detected and pool content is unavailable. No R2, no KV, no pickup
Worker is part of this design, and nothing new is deployed by it.

## The simple model

Each client links into the pool of connectivity and has a simple
contributional status (`PoolClient.contributional_status()`):

- `stopped` — Settings stopped pool feeding. Not linked, no peer
  socket, no announcement, no presence credit, detects nobody.
- `offline` — not live. Detects nobody.
- `linked` — live in the pool. Presence itself feeds
  egging/siphon, even with one user online and no downloads.
- `contributing` — live, and verified transfer (served and/or
  peer-fetched bytes) adds on top of presence.

Detection comes only from live pooled clients: a live client
detects itself plus unexpired announced peers (ping-verified in
`pool_detector.py`); an offline or stopped client detects zero.
No central server invents a count.

Constant flow: every linked client contributes a constant flow
rate equal to its cap (5 Mbps by default, lower if Settings
lowered it), enforced on actual serving by the peer token
bucket. That constant per-client flow, pooled across detected
live clients (`pool_flow_mbps = detected × client_flow_mbps`),
is what we use as the server, and it runs the egging/siphon
network: siphon flow is the fixed 2% of flow
(`pool_siphon_flow_mbps`). Contributional status is derived
from flow: flow 0 is stopped/offline, constant flow with
presence only is linked, constant flow plus verified transfer
is contributing. Flow is capacity/runoff, reported separately
from measured verified transfer rate; credited presence
siphon-MB remains bounded by the anti-farm daily tiers below so
idle presence cannot farm unbounded credit. Flow figures are
O(1) arithmetic and stats never blocks on the network, so flow
accounting cannot lock up the client.

Sequence: the pool constant-flow + egging/siphon network is
proven first (`test_pool_constant_flow.py`, no owner export
built or used in the proof) before any owner export is used to
seed first holders.

## Exact user flow

1. The user installs/opens Gatorrent. First-use terms and the
   tutorial disclose: no central server; live pooled connections
   are the service; contributional status linked/contributing;
   while downloading/using, the client feeds the pool
   automatically up to a 5 Mbps serving cap by default with a
   2% siphon; live presence itself feeds egging/siphon within
   bounded daily tiers; peers it feeds can see its public IP
   address and listening port; first contact uses a minimal
   bootstrap which sees its IP address; there is no separate
   seeding opt-in; Settings can lower the cap or stop feeding.
2. The user accepts the terms to use the app. There is no seed
   opt-in checkbox and no pre-opt-in seeding step.
3. The client links into the pool, announces as a user peer, and
   accrues presence egging while live.
4. Fetch is pool-first: live peers serve owner-signed content
   hash-verified byte-exact. Only when no live peer can serve it
   does the client import the static bootstrap seed bundle,
   retain the verified bytes, and become a holder feeding the
   pool.
5. In Settings the user may lower the pool cap (presence rate
   scales down with it) or stop pool feeding entirely, which
   unlinks the client: no socket, no announcement, no presence.
6. Gary is not part of this runtime flow at all. He never runs
   Gatorrent as owner, never announces, and never connects to a
   user. No owner address or port exists in the pool.

## Egging/siphon rates, stated honestly

Presence (proposed validation rate, Gary decides final):
1.0 siphon-MB per hour at the default 5 Mbps cap and 2% siphon,
scaled linearly by the user's actual cap and siphon percentage.
Diminishing daily tiers per identity (UTC day): first credited
hour at 100%, hours 1–4 at 50%, hours 4–8 at 25%, zero after
8 credited hours. Maximum presence siphon is 3.5 siphon-MB/day
at default settings. Presence siphon-MB earns eggs (0.1 per
siphon-MB) and DINO (0.001 per siphon-MB), the same proposed
rates as served-byte siphon.

Transfer adds more: 2% siphon of verified served bytes earns
eggs + DINO; 2% siphon of verified peer-fetched bytes earns
eggs + CROC (0.01 per siphon-MB). Bootstrap-bundle bytes mint no
byte credit, and moving bytes to yourself mints nothing.

These are in-platform accounting rates only. No token value is
stated or implied, nothing is minted, and local presence accrual
alone is not proof for any future token claim.

## Anti-farm bounds

- One identity, one presence accrual stream, monotonic clock,
  per-checkpoint cap of one hour, daily tier cap enforced both
  in the client and in the hash-chained earning ledger, which
  rejects over-rate presence claims and replayed nonces.
- Presence requires a verified live peer socket with feeding
  enabled. Stopped or offline earns nothing.
- Transfer credit requires receiver-signed receipts over
  hash-verified chunks; replays, tampered chunks, self-dealing,
  and announcements claiming the owner signing key are refused.
- Honest limit: a determined user can run modified clients or
  many identities. Local accounting cannot prove one human, one
  device. Any future token claim would require server-verified
  presence (fresh signed announcement, observed address,
  challenge) and Sybil resistance decided then, not faked now.

## Keepalive, measured honestly

Presence accrual adds no network traffic. It is measured locally
from live time. The only keepalive is the existing discovery
cadence: TCP announce/discover every 600 s (announcements expire
at 900 s), and HTTPS discovery is event-driven (announce at
start, on address change, or on-demand near the 48-hour record
expiry) with no periodic heartbeat loop.

## Minimal bootstrap, exactly what it stores and sees

Bootstrap exists only for two unavoidable first-contact problems:

1. Discovery phone book (`discovery-worker/`): a new client must
   learn one live peer address. It stores only signed peer
   announcements (public key, host, port, expiry) and the public
   owner certificate, for up to 48 hours. It holds no content,
   no accounts, and no credit. It sees the IP address of clients
   that sync with it. It cannot forge announcements or
   certificates; clients verify all signed material.
2. Static seed bundle (`bootstrap_bundle.py`): the first copy of
   owner-signed content must enter the pool without the owner
   connecting to any user. The offline admin tool exports signed
   chunks and a signed manifest into a plain directory; Gary
   puts it on ordinary static hosting through his normal release
   channel. The host stores only public signed files and sees
   the IP address of a client importing the bundle. It is a seed
   copy, not the service: clients fetch pool-first and touch it
   only when no live peer can serve the content.

Cold-start limit, stated plainly: if no user is online holding
content and the static bundle is unavailable, that content is
unavailable. That is the honest cost of having no central
server, and it is not hidden.

## Owner/admin separation

Publishing is `admin_publish.py` only, on Gary's machine, making
no network connection: sign locally, export chunks first and the
manifest last into the bundle, then Gary uploads the bundle
through his normal release channel. The host sees Gary's upload
account/IP as any release host does; users never see an owner
address or port. Reset is a root-signed higher-epoch certificate
exported into the bundle and propagated by discovery/gossip.
Client modules never import the admin tool, the client CLI has
no owner/publish command, and seed material never ships. See
`ADMIN_PUBLISH.md`.
