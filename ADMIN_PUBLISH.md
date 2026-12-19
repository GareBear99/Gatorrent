# Admin publishing — offline, no central server

Gary never runs Gatorrent as the owner. There is no central
pickup server, no R2/KV store, and no pickup Worker in this
design. Users' live pooled connections are the service. This
tool is the entire owner side: it runs only on Gary's machine,
makes no network connection, opens no listener, announces
nothing, and connects to no user or peer. It must be excluded
from client packages, and root/owner seed material never leaves
Gary's machine and never ships.

Publishing seeds the first copy of signed content into a static
bundle. The first holders import it, retain the verified bytes,
and from then on the live pool serves the content peer-to-peer.

## One-time setup (offline)

```sh
python3 admin_publish.py init-admin --out-dir ~/gatorrent-admin
```

This creates `root-seed.txt` and `owner-seed.txt` (0600, Gary's
machine only) and `pool_trust.json` (public keys only). Back up
`root-seed.txt` offline in more than one place. Ship only
`pool_trust.json` inside the client, with `bootstrap_urls`
pointing at the static bundle location and `discovery_urls`
pointing at the discovery phone book. Never ship either seed.

## Publish a file

```sh
python3 admin_publish.py publish \
  --trust ~/gatorrent-admin/pool_trust.json \
  --owner-seed ~/gatorrent-admin/owner-seed.txt \
  --file ./release.bin \
  --manifest-out ./manifest.json \
  --bundle-dir ./bundle
```

Step by step, the tool:

1. Loads the trust file and checks the local owner seed matches
   the owner public key in the root-signed certificate. A
   stranger seed is refused.
2. Splits the file into 64 KiB chunks and signs the manifest
   locally (file hash, every chunk hash, expiry, served cap).
3. Exports chunks first, then the public owner certificate, then
   the signed manifest last into `./bundle` (complete-or-
   invisible: a partially copied bundle does not expose a job).
4. Prints the job ID and manifest path. Gary's machine does not
   need to stay online after this.

Then Gary puts `./bundle` on ordinary static hosting (for
example a release asset) through his normal release channel.
That host stores only public signed files (manifest, chunks,
public certificate) and sees the IP address of clients importing
the bundle and of Gary's upload, as any release host does. It
holds no accounts, peer list, or credit, and it is not the
service: clients fetch pool-first and touch the bundle only when
no live peer can serve the content. Users never see an owner
address or port.

Bounds: 512 MiB per file, manifest size cap, expiry enforced by
clients. `--allow-private-seeds` is a local-drill flag only, for
trust files carrying loopback rendezvous seeds.

## Reset a lost/compromised owner key

```sh
python3 admin_publish.py reset \
  --root-seed ~/gatorrent-admin/root-seed.txt \
  --current-epoch 1 --out-dir ~/gatorrent-admin

python3 admin_publish.py export-cert \
  --trust ~/gatorrent-admin/pool_trust.json \
  --certificate ~/gatorrent-admin/reset-certificate.json \
  --bundle-dir ./bundle
```

The offline root signs a higher-epoch certificate naming a new
owner key; the new seed stays on Gary's machine. Exporting the
certificate into the bundle, plus discovery/gossip propagation,
is how clients adopt it and drop old-signer jobs. No owner
client, user connection, or central server is involved. Update
`pool_trust.json` to the new epoch for future client releases.
