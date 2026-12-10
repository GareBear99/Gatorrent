#!/usr/bin/env python3
"""
Gatorrent pooled server — owner free bandwidth, verified by real packets.

How it works (the part that was missing before this file):

  * There is no central bandwidth server to pay for or steal from.
    Every online Gatorrent client that opts in runs a PeerNode and
    contributes a *capped* slice of its connection (rate + bytes/job).
  * The entry point is not the bandwidth. The entry point is a signed
    job manifest. The owner signs {file hash, chunk hashes, expiry,
    byte cap}. A peer will only store/serve chunks named in a manifest
    signed by the owner key it was configured to trust. No manifest,
    no service — a stranger cannot point the pool at their traffic.
  * Bandwidth is only counted when a real packet lands: the receiver
    verifies sha256(chunk) against the manifest, then signs a receipt
    {job, chunk, sender, receiver, bytes, nonce, time}. Credit and the
    website stats are built from receipts, never from self-reported
    speeds. Replays die on the nonce set; tampered chunks die on the
    hash; self-dealing dies because sender != receiver and, for owner
    jobs, the receipt that counts is signed by the owner-side receiver
    who actually got the bytes. Two fake peers passing junk between
    themselves mint nothing the owner ledger accepts.
  * Stability comes from striping + failover: a file is split into
    chunks, chunks live on several peers, fetching tries peers by
    health score and retries the next peer on timeout/bad hash. One
    peer going offline does not take the "server" down — the pool is
    the server, and it degrades instead of dying.
  * Forced reset: clients ship with a pinned *root* public key (the
    trust anchor, kept offline by the owner, separate from the
    day-to-day owner key). The root signs owner certificates carrying
    a monotonic epoch. Lose the owner key -> root signs a reset
    certificate at epoch+1 naming a new owner key -> every peer that
    sees it (rendezvous, gossip from any peer, or the website) is
    forced onto the new owner automatically: it switches its trusted
    owner, drops old-owner jobs, refuses old-owner manifests, and
    persists the epoch so a restart cannot downgrade it. No user
    action, no re-configuration. A stranger cannot forge this: they
    do not have the root key. If the root key itself is lost, no
    cryptographic reset is possible by design (that is what stops a
    hijacker doing the same thing); the fallback then is a signed
    app update carrying a new root anchor.
  * Discovery: signed peer announcements + untrusted rendezvous
    seeds (control plane only, no file bytes; clients verify every
    signature themselves, so a rendezvous can withhold but not
    forge) + gossip/peer-exchange between peers. Peers announce and
    re-discover on a timer, so a reset propagates through the pool
    on its own and late/offline peers are pulled onto the current
    epoch when they return.
  * Honest bounds: capacity = sum of opted-in peers' caps while they
    are online. Tested on localhost TCP. Rendezvous reports each
    peer's observed (reflexive) address, which helps NAT cases, but
    symmetric-NAT peers may still be unreachable directly; that is
    stated, not faked.

Stdlib only. Identities are Ed25519 (RFC 8032 math, pure Python below
so there is no new dependency).
"""
from __future__ import annotations

import hashlib
import json
import socket
import socketserver
import threading
import time
import uuid
from dataclasses import dataclass, field

# ---------------------------------------------------------------- Ed25519
# RFC 8032 reference math, compact form. Keys are 32-byte seeds.

_Q = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _Q - 2, _Q)) % _Q
_I = pow(2, (_Q - 1) // 4, _Q)


def _xrecover(y):
    xx = (y * y - 1) * pow(_D * y * y + 1, _Q - 2, _Q)
    x = pow(xx, (_Q + 3) // 8, _Q)
    if (x * x - xx) % _Q != 0:
        x = (x * _I) % _Q
    if x % 2 != 0:
        x = _Q - x
    return x


_BY = (4 * pow(5, _Q - 2, _Q)) % _Q
_BX = _xrecover(_BY)
_B = (_BX % _Q, _BY % _Q)


def _edwards(P, Q):
    x1, y1 = P
    x2, y2 = Q
    denom = pow(1 + _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    x3 = (x1 * y2 + x2 * y1) * denom % _Q
    denom2 = pow(1 - _D * x1 * x2 * y1 * y2, _Q - 2, _Q)
    y3 = (y1 * y2 + x1 * x2) * denom2 % _Q
    return x3, y3


def _to_ext(P):
    x, y = P
    return (x, y, 1, x * y % _Q)


def _from_ext(P):
    x, y, z, _t = P
    zi = pow(z, _Q - 2, _Q)
    return (x * zi % _Q, y * zi % _Q)


def _ext_add(P, Q):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % _Q
    b = (y1 + x1) * (y2 + x2) % _Q
    c = 2 * _D * t1 * t2 % _Q
    d = 2 * z1 * z2 % _Q
    e, f, g, h = b - a, d - c, d + c, b + a
    return (e * f % _Q, g * h % _Q, f * g % _Q, e * h % _Q)


def _ext_double(P):
    x, y, z, _t = P
    a = x * x % _Q
    b = y * y % _Q
    c = 2 * z * z % _Q
    d = -a % _Q
    e = ((x + y) ** 2 - a - b) % _Q
    g = d + b
    f = g - c
    h = d - b
    return (e * f % _Q, g * h % _Q, f * g % _Q, e * h % _Q)


def _scalarmult(P, e):
    # Extended coordinates: one inversion at the end instead of per-add.
    result = (0, 1, 1, 0)
    addend = _to_ext(P)
    while e:
        if e & 1:
            result = _ext_add(result, addend)
        addend = _ext_double(addend)
        e >>= 1
    return _from_ext(result)


def _encodeint(y):
    return y.to_bytes(32, "little")


def _encodepoint(P):
    x, y = P
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(sum(bits[i * 8 + j] << j for j in range(8)) for i in range(32))


def _bit(h, i):
    return (h[i // 8] >> (i % 8)) & 1


def _publickey(seed: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    a = 2 ** 254 + sum(2 ** i * _bit(h, i) for i in range(3, 254))
    return _encodepoint(_scalarmult(_B, a))


def _Hint(m: bytes) -> int:
    h = hashlib.sha512(m).digest()
    return sum(2 ** i * _bit(h, i) for i in range(512))


def _signature(m: bytes, seed: bytes, pk: bytes) -> bytes:
    h = hashlib.sha512(seed).digest()
    a = 2 ** 254 + sum(2 ** i * _bit(h, i) for i in range(3, 254))
    r = _Hint(h[32:64] + m)
    R = _scalarmult(_B, r)
    S = (r + _Hint(_encodepoint(R) + pk + m) * a) % _L
    return _encodepoint(R) + _encodeint(S)


def _decodeint(s: bytes) -> int:
    return int.from_bytes(s, "little")


def _decodepoint(s: bytes):
    y = sum(2 ** i * _bit(s, i) for i in range(255))
    x = _xrecover(y)
    if x & 1 != _bit(s, 255):
        x = _Q - x
    return (x, y)


def _checkvalid(sig: bytes, m: bytes, pk: bytes) -> bool:
    if len(sig) != 64 or len(pk) != 32:
        return False
    try:
        R = _decodepoint(sig[:32])
        A = _decodepoint(pk)
        S = _decodeint(sig[32:])
    except Exception:
        return False
    if S >= _L:
        return False
    h = _Hint(sig[:32] + pk + m)
    return _scalarmult(_B, S) == _edwards(R, _scalarmult(A, h))


class Identity:
    """An Ed25519 identity. `seed` is the secret; never send it anywhere."""

    def __init__(self, seed: bytes | None = None):
        self.seed = seed or uuid.uuid4().bytes + uuid.uuid4().bytes
        assert len(self.seed) == 32
        self.public = _publickey(self.seed)

    @property
    def id(self) -> str:
        return self.public.hex()

    def sign(self, payload: dict) -> str:
        return _signature(canonical(payload), self.seed, self.public).hex()

    @staticmethod
    def verify(public_hex: str, payload: dict, sig_hex: str) -> bool:
        try:
            return _checkvalid(bytes.fromhex(sig_hex), canonical(payload),
                               bytes.fromhex(public_hex))
        except Exception:
            return False


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- manifests

CHUNK = 64 * 1024


@dataclass
class Manifest:
    job_id: str
    name: str
    size: int
    file_sha256: str
    chunk_sha256: list
    owner: str            # owner public key hex — the only trusted signer
    expires_at: float
    max_bytes: int        # hard cap the pool may serve for this job
    signature: str = ""

    def body(self) -> dict:
        return {k: getattr(self, k) for k in
                ("job_id", "name", "size", "file_sha256", "chunk_sha256",
                 "owner", "expires_at", "max_bytes")}

    def to_dict(self) -> dict:
        return {**self.body(), "signature": self.signature}

    @classmethod
    def from_dict(cls, d: dict) -> "Manifest":
        return cls(**{k: d[k] for k in
                      ("job_id", "name", "size", "file_sha256", "chunk_sha256",
                       "owner", "expires_at", "max_bytes", "signature")})

    def valid(self, trusted_owner: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return (self.owner == trusted_owner
                and now < self.expires_at
                and self.max_bytes >= self.size
                and Identity.verify(self.owner, self.body(), self.signature))


def make_manifest(owner: Identity, name: str, data: bytes,
                  ttl_seconds: float = 3600, max_bytes: int | None = None):
    chunks = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)] or [b""]
    m = Manifest(job_id=uuid.uuid4().hex, name=name, size=len(data),
                 file_sha256=sha256_hex(data),
                 chunk_sha256=[sha256_hex(c) for c in chunks],
                 owner=owner.id, expires_at=time.time() + ttl_seconds,
                 max_bytes=max_bytes if max_bytes is not None else len(data) * 4)
    m.signature = owner.sign(m.body())
    return m, chunks


# ---------------------------------------------------------------- ledger

class ReceiptLedger:
    """Hash-chained receipts. Only verified, non-replayed receipts land."""

    def __init__(self):
        self.receipts: list[dict] = []
        self._nonces: set[str] = set()
        self._lock = threading.Lock()
        self.rejected = 0

    def accept(self, receipt: dict, manifest: Manifest) -> bool:
        body = {k: receipt[k] for k in
                ("job_id", "chunk_index", "sender", "receiver",
                 "bytes", "nonce", "at")}
        with self._lock:
            ok = (
                receipt["job_id"] == manifest.job_id
                and receipt["sender"] != receipt["receiver"]
                and receipt["nonce"] not in self._nonces
                and 0 <= receipt["chunk_index"] < len(manifest.chunk_sha256)
                and receipt["bytes"] <= CHUNK
                and Identity.verify(receipt["receiver"], body, receipt["signature"])
            )
            if not ok:
                self.rejected += 1
                return False
            self._nonces.add(receipt["nonce"])
            prev = self.receipts[-1]["chain"] if self.receipts else "0" * 64
            entry = {**receipt, "prev": prev}
            entry["chain"] = sha256_hex(canonical(
                {k: entry[k] for k in sorted(entry)}))
            self.receipts.append(entry)
            return True

    def verified_bytes(self, receiver: str | None = None) -> int:
        return sum(r["bytes"] for r in self.receipts
                   if receiver is None or r["receiver"] == receiver)

    def credit_by_sender(self) -> dict:
        out: dict[str, int] = {}
        for r in self.receipts:
            out[r["sender"]] = out.get(r["sender"], 0) + r["bytes"]
        return out


# ------------------------------------------------- root anchor / forced reset
#
# Two keys, two jobs:
#   root  — pinned in every shipped client, kept OFFLINE by the owner.
#           Signs owner certificates. Never signs manifests.
#   owner — day-to-day operational key. Signs manifests. Losable.
# A reset is just a root-signed certificate at a higher epoch naming a
# new owner. Peers adopt the highest epoch they have ever seen and can
# never go back, so the reset is forced on every client that receives
# it by any channel, with no user action.

import os


@dataclass
class OwnerCertificate:
    pool_id: str
    owner: str                 # operational owner public key hex
    epoch: int                 # monotonic; higher always wins
    kind: str                  # "initial" | "rotate" | "reset"
    issued_at: float
    expires_at: float
    signature: str = ""        # root signature over body()

    def body(self) -> dict:
        return {k: getattr(self, k) for k in
                ("pool_id", "owner", "epoch", "kind",
                 "issued_at", "expires_at")}

    def to_dict(self) -> dict:
        return {**self.body(), "signature": self.signature}

    @classmethod
    def from_dict(cls, d: dict) -> "OwnerCertificate":
        return cls(**{k: d[k] for k in
                      ("pool_id", "owner", "epoch", "kind",
                       "issued_at", "expires_at", "signature")})

    def valid(self, root_public: str, pool_id: str) -> bool:
        # Expiry is advisory for certificates: monotonic epoch is the
        # anti-replay mechanism, and a peer returning after a long
        # absence must still be pullable onto the current owner.
        return (self.pool_id == pool_id and self.epoch >= 1
                and len(self.owner) == 64
                and Identity.verify(root_public, self.body(), self.signature))


def make_owner_certificate(root: Identity, owner: Identity, epoch: int,
                           pool_id: str = "gatorrent",
                           kind: str = "initial",
                           ttl_seconds: float = 10 * 365 * 24 * 3600
                           ) -> OwnerCertificate:
    now = time.time()
    cert = OwnerCertificate(pool_id=pool_id, owner=owner.id, epoch=int(epoch),
                            kind=kind, issued_at=now,
                            expires_at=now + ttl_seconds)
    cert.signature = root.sign(cert.body())
    return cert


def reset_owner(root: Identity, new_owner: Identity, current_epoch: int,
                pool_id: str = "gatorrent") -> OwnerCertificate:
    """Owner key lost/compromised: root forces the pool to a new owner.
    The old key is not needed — that is the point."""
    return make_owner_certificate(root, new_owner, current_epoch + 1,
                                  pool_id=pool_id, kind="reset")


class TrustState:
    """A peer's pinned root + current owner certificate, persisted so
    the epoch survives restarts and can never be downgraded."""

    def __init__(self, root_public: str, pool_id: str = "gatorrent",
                 state_path: str | None = None,
                 certificate: OwnerCertificate | None = None):
        self.root_public = root_public
        self.pool_id = pool_id
        self.state_path = state_path
        self.certificate: OwnerCertificate | None = None
        self._lock = threading.Lock()
        if state_path and os.path.exists(state_path):
            try:
                with open(state_path) as fh:
                    saved = OwnerCertificate.from_dict(json.load(fh))
                if saved.valid(root_public, pool_id):
                    self.certificate = saved
            except Exception:
                pass                      # corrupt state: start unpinned
        if certificate is not None:
            self.accept(certificate)

    @property
    def owner(self) -> str | None:
        return self.certificate.owner if self.certificate else None

    @property
    def epoch(self) -> int:
        return self.certificate.epoch if self.certificate else 0

    def accept(self, cert: OwnerCertificate) -> bool:
        """Adopt iff root-signed for this pool and epoch is higher.
        Returns True when this forced a switch to a new owner."""
        with self._lock:
            if not cert.valid(self.root_public, self.pool_id):
                return False
            if self.certificate and cert.epoch <= self.certificate.epoch:
                return False              # replay / downgrade: refused
            self.certificate = cert
            if self.state_path:
                tmp = self.state_path + ".tmp"
                with open(tmp, "w") as fh:
                    json.dump(cert.to_dict(), fh)
                os.replace(tmp, self.state_path)
            return True


# ---------------------------------------------------------------- discovery

@dataclass
class PeerAnnouncement:
    peer: str                    # peer public key hex
    host: str
    port: int
    pool_id: str
    owner_epoch: int
    expires_at: float
    nonce: str
    signature: str = ""

    def body(self) -> dict:
        return {k: getattr(self, k) for k in
                ("peer", "host", "port", "pool_id", "owner_epoch",
                 "expires_at", "nonce")}

    def to_dict(self) -> dict:
        return {**self.body(), "signature": self.signature}

    @classmethod
    def from_dict(cls, d: dict) -> "PeerAnnouncement":
        return cls(**{k: d[k] for k in
                      ("peer", "host", "port", "pool_id", "owner_epoch",
                       "expires_at", "nonce", "signature")})

    @property
    def address(self):
        return (self.host, int(self.port))

    def valid(self, pool_id: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        return (self.pool_id == pool_id and now < self.expires_at
                and 0 < int(self.port) < 65536
                and Identity.verify(self.peer, self.body(), self.signature))


def make_announcement(identity: Identity, host: str, port: int,
                      pool_id: str, owner_epoch: int,
                      ttl_seconds: float = 900) -> PeerAnnouncement:
    ann = PeerAnnouncement(peer=identity.id, host=host, port=int(port),
                           pool_id=pool_id, owner_epoch=int(owner_epoch),
                           expires_at=time.time() + ttl_seconds,
                           nonce=uuid.uuid4().hex)
    ann.signature = identity.sign(ann.body())
    return ann


class RendezvousServer:
    """Untrusted bootstrap seed. Control plane only: it stores signed
    announcements and the highest owner certificate it has seen, and
    tells each peer its observed (reflexive) address. It cannot forge
    a peer or an owner — clients verify every signature — it can only
    withhold, which is why clients use several seeds plus gossip."""

    def __init__(self, root_public: str, pool_id: str = "gatorrent",
                 host: str = "127.0.0.1", port: int = 0):
        self.root_public = root_public
        self.pool_id = pool_id
        self.announcements: dict[str, PeerAnnouncement] = {}
        self.certificate: OwnerCertificate | None = None
        self._lock = threading.Lock()
        node = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                try:
                    req = _recv(self.request)
                    _send(self.request,
                          node._handle(req, self.client_address))
                except Exception:
                    pass

        self._server = socketserver.ThreadingTCPServer((host, port), Handler)
        self._server.daemon_threads = True
        self.host, self.port = self._server.server_address
        self._thread = threading.Thread(target=self._server.serve_forever,
                                        daemon=True)

    @property
    def address(self):
        return (self.host, self.port)

    def start(self):
        if not self._thread.is_alive():
            if hasattr(self, '_discovery_stop'):
                self._discovery_stop.clear()
            # allow restart after stop() (socketserver latches shutdown)
            self._server._BaseServer__shutdown_request = False
            self._server._BaseServer__is_shut_down.clear()
            self._thread = threading.Thread(
                target=self._server.serve_forever, daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()

    def _accept_cert(self, cert_dict) -> bool:
        if not cert_dict:
            return False
        try:
            cert = OwnerCertificate.from_dict(cert_dict)
        except Exception:
            return False
        with self._lock:
            if (cert.valid(self.root_public, self.pool_id)
                    and (self.certificate is None
                         or cert.epoch > self.certificate.epoch)):
                self.certificate = cert
                # Announcements from the old epoch are stale now.
                self.announcements = {
                    k: a for k, a in self.announcements.items()
                    if a.owner_epoch >= cert.epoch}
                return True
        return False

    def _handle(self, req: dict, client_address) -> dict:
        op = req.get("op")
        if op in ("register", "owner_cert", "list"):
            self._accept_cert(req.get("owner_cert"))
        if op == "register":
            try:
                ann = PeerAnnouncement.from_dict(req["announcement"])
            except Exception:
                return {"ok": False, "error": "bad announcement"}
            if not ann.valid(self.pool_id):
                return {"ok": False, "error": "announcement invalid/expired"}
            stale = (self.certificate is not None
                     and ann.owner_epoch < self.certificate.epoch)
            if not stale:
                with self._lock:
                    self.announcements[ann.peer] = ann
            # Even a stale peer gets the current cert back, so registering
            # is itself enough to force it onto the reset owner.
            return {"ok": True, "stored": not stale,
                    "observed": list(client_address),
                    "owner_cert": (self.certificate.to_dict()
                                   if self.certificate else None)}
        if op == "list":
            now = time.time()
            with self._lock:
                live = [a.to_dict() for a in self.announcements.values()
                        if a.valid(self.pool_id, now)]
            return {"ok": True, "announcements": live,
                    "owner_cert": (self.certificate.to_dict()
                                   if self.certificate else None)}
        if op == "owner_cert":
            return {"ok": True,
                    "owner_cert": (self.certificate.to_dict()
                                   if self.certificate else None)}
        return {"ok": False, "error": "unknown op"}


# ---------------------------------------------------------------- peer node

class TokenBucket:
    """Per-peer contribution cap: the slice is bounded, opt-in, revocable."""

    def __init__(self, rate_bps: float, burst: float | None = None):
        self.rate = rate_bps
        self.capacity = burst if burst is not None else rate_bps
        self.tokens = self.capacity
        self.updated = time.monotonic()
        self._lock = threading.Lock()

    def take(self, n: int) -> bool:
        with self._lock:
            now = time.monotonic()
            self.tokens = min(self.capacity,
                              self.tokens + (now - self.updated) * self.rate)
            self.updated = now
            if self.tokens >= n:
                self.tokens -= n
                return True
            return False


def _send(sock: socket.socket, obj: dict):
    raw = json.dumps(obj).encode()
    sock.sendall(len(raw).to_bytes(4, "big") + raw)


def _recv(sock: socket.socket) -> dict:
    head = b""
    while len(head) < 4:
        part = sock.recv(4 - len(head))
        if not part:
            raise ConnectionError("closed")
        head += part
    n = int.from_bytes(head, "big")
    if n > 4 * 1024 * 1024:
        raise ConnectionError("oversized frame")
    raw = b""
    while len(raw) < n:
        part = sock.recv(n - len(raw))
        if not part:
            raise ConnectionError("closed")
        raw += part
    return json.loads(raw)


class PeerNode:
    """One opted-in client contributing a capped slice of its connection.

    Serves/stores only chunks named in an owner-signed, unexpired
    manifest, within rate + per-job byte caps.
    """

    def __init__(self, identity: Identity, trusted_owner: str | None = None,
                 rate_bps: float = 5_000_000 / 8, host: str = "127.0.0.1",
                 port: int = 0, root_public: str | None = None,
                 pool_id: str = "gatorrent",
                 certificate: OwnerCertificate | None = None,
                 state_path: str | None = None,
                 public_host: str | None = None):
        self.identity = identity
        self._trusted_owner = trusted_owner
        self.pool_id = pool_id
        self.public_host = public_host
        # With a pinned root, the trusted owner is whatever the highest
        # root-signed certificate says — resettable without the user.
        self.trust = (TrustState(root_public, pool_id, state_path, certificate)
                      if root_public else None)
        self.known_peers: dict[str, PeerAnnouncement] = {}
        self._discovery_stop = threading.Event()
        self.bucket = TokenBucket(rate_bps)
        self.store: dict[tuple[str, int], bytes] = {}
        self.served_bytes_by_job: dict[str, int] = {}
        self.stats = {"put": 0, "get": 0, "rejected": 0, "bytes_served": 0}
        node = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                try:
                    req = _recv(self.request)
                    _send(self.request, node._handle(req))
                except Exception:
                    node.stats["rejected"] += 1

        self._server = socketserver.ThreadingTCPServer((host, port), Handler)
        self._server.daemon_threads = True
        self.host, self.port = self._server.server_address
        self._thread = threading.Thread(target=self._server.serve_forever,
                                        daemon=True)

    @property
    def address(self):
        return (self.host, self.port)

    @property
    def trusted_owner(self) -> str | None:
        if self.trust is not None:
            return self.trust.owner
        return self._trusted_owner

    @trusted_owner.setter
    def trusted_owner(self, value):
        self._trusted_owner = value

    @property
    def owner_epoch(self) -> int:
        return self.trust.epoch if self.trust else 0

    def start(self):
        if not self._thread.is_alive():
            if hasattr(self, '_discovery_stop'):
                self._discovery_stop.clear()
            # allow restart after stop() (socketserver latches shutdown)
            self._server._BaseServer__shutdown_request = False
            self._server._BaseServer__is_shut_down.clear()
            self._thread = threading.Thread(
                target=self._server.serve_forever, daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._discovery_stop.set()
        self._server.shutdown()
        self._server.server_close()

    # -- forced reset + discovery -------------------------------------
    def apply_certificate(self, cert_dict) -> bool:
        """Adopt a higher-epoch root-signed owner certificate. On a
        switch, old-owner jobs are dropped: the peer is forced back
        onto the (new) owner's pool and off the old one."""
        if self.trust is None or not cert_dict:
            return False
        try:
            cert = OwnerCertificate.from_dict(cert_dict)
        except Exception:
            return False
        if self.trust.accept(cert):
            self.store.clear()
            self.served_bytes_by_job.clear()
            self.known_peers = {k: a for k, a in self.known_peers.items()
                                if a.owner_epoch >= cert.epoch}
            return True
        return False

    def announcement(self) -> PeerAnnouncement:
        return make_announcement(self.identity,
                                 self.public_host or self.host, self.port,
                                 self.pool_id, self.owner_epoch)

    def _merge_announcements(self, ann_dicts) -> list:
        out = []
        for d in ann_dicts or []:
            try:
                ann = PeerAnnouncement.from_dict(d)
            except Exception:
                continue
            if (ann.valid(self.pool_id) and ann.peer != self.identity.id
                    and ann.owner_epoch >= self.owner_epoch):
                self.known_peers[ann.peer] = ann
                out.append(ann.address)
        return out

    def discover(self, seeds=()) -> list:
        """Pull current owner cert + peers from rendezvous seeds and by
        gossiping with known peers. Applying a newer cert here is what
        forces a returning peer onto the reset owner automatically."""
        found = []
        cert = (self.trust.certificate.to_dict()
                if self.trust and self.trust.certificate else None)
        for seed in seeds:
            try:
                resp = _rpc(tuple(seed), {"op": "list", "owner_cert": cert})
            except Exception:
                continue
            if resp.get("ok"):
                self.apply_certificate(resp.get("owner_cert"))
                found += self._merge_announcements(resp.get("announcements"))
        for ann in list(self.known_peers.values()):
            try:
                resp = _rpc(ann.address,
                            {"op": "gossip", "owner_cert": cert,
                             "announcements": [self.announcement().to_dict()]})
            except Exception:
                continue
            if resp.get("ok"):
                self.apply_certificate(resp.get("owner_cert"))
                found += self._merge_announcements(resp.get("announcements"))
        return sorted(set(found))

    def announce_to(self, seeds=()) -> list:
        """Register with rendezvous seeds; learn (and obey) any newer
        owner certificate they hold. Returns observed addresses."""
        cert = (self.trust.certificate.to_dict()
                if self.trust and self.trust.certificate else None)
        observed = []
        for seed in seeds:
            try:
                resp = _rpc(tuple(seed),
                            {"op": "register", "owner_cert": cert,
                             "announcement": self.announcement().to_dict()})
            except Exception:
                continue
            if resp.get("ok"):
                self.apply_certificate(resp.get("owner_cert"))
                if resp.get("observed"):
                    observed.append(tuple(resp["observed"]))
        return observed

    def start_auto_discovery(self, seeds=(), interval: float = 60.0):
        """Background loop: announce + discover forever, so resets and
        new peers propagate with zero user action."""
        def loop():
            while not self._discovery_stop.is_set():
                try:
                    self.announce_to(seeds)
                    self.discover(seeds)
                except Exception:
                    pass
                self._discovery_stop.wait(interval)
        threading.Thread(target=loop, daemon=True).start()
        return self


    def _handle(self, req: dict) -> dict:
        op = req.get("op")
        if op == "ping":
            return {"ok": True, "peer": self.identity.id,
                    "owner": self.trusted_owner, "epoch": self.owner_epoch}
        if op in ("gossip", "owner_cert"):
            switched = self.apply_certificate(req.get("owner_cert"))
            self._merge_announcements(req.get("announcements"))
            return {"ok": True, "peer": self.identity.id, "switched": switched,
                    "owner": self.trusted_owner, "epoch": self.owner_epoch,
                    "owner_cert": (self.trust.certificate.to_dict()
                                   if self.trust and self.trust.certificate
                                   else None),
                    "announcements": [self.announcement().to_dict()]
                    + [a.to_dict() for a in self.known_peers.values()]}
        if op == "announce":
            return {"ok": True, "announcement": self.announcement().to_dict()}
        manifest = Manifest.from_dict(req["manifest"])
        if not manifest.valid(self.trusted_owner):
            self.stats["rejected"] += 1
            return {"ok": False, "error": "manifest not owner-signed/expired"}
        idx = int(req["chunk_index"])
        if not (0 <= idx < len(manifest.chunk_sha256)):
            self.stats["rejected"] += 1
            return {"ok": False, "error": "chunk out of range"}
        if op == "put":
            import base64
            data = base64.b64decode(req["data_b64"])
            if sha256_hex(data) != manifest.chunk_sha256[idx]:
                self.stats["rejected"] += 1
                return {"ok": False, "error": "chunk hash mismatch"}
            self.store[(manifest.job_id, idx)] = data
            self.stats["put"] += 1
            return {"ok": True, "peer": self.identity.id}
        if op == "get":
            data = self.store.get((manifest.job_id, idx))
            if data is None:
                return {"ok": False, "error": "chunk not held"}
            served = self.served_bytes_by_job.get(manifest.job_id, 0)
            if served + len(data) > manifest.max_bytes:
                self.stats["rejected"] += 1
                return {"ok": False, "error": "job byte cap reached"}
            if not self.bucket.take(len(data)):
                self.stats["rejected"] += 1
                return {"ok": False, "error": "contribution rate cap"}
            self.served_bytes_by_job[manifest.job_id] = served + len(data)
            self.stats["get"] += 1
            self.stats["bytes_served"] += len(data)
            import base64
            return {"ok": True, "peer": self.identity.id,
                    "data_b64": base64.b64encode(data).decode()}
        self.stats["rejected"] += 1
        return {"ok": False, "error": "unknown op"}


def _rpc(address, req: dict, timeout: float = 5.0) -> dict:
    with socket.create_connection(address, timeout=timeout) as sock:
        sock.settimeout(timeout)
        _send(sock, req)
        return _recv(sock)


# ---------------------------------------------------------------- owner side

@dataclass
class Pool:
    """Owner-side view of the pool: publish, fetch striped, verify, stats."""
    owner: Identity
    peers: list = field(default_factory=list)      # list[(host, port)]
    ledger: ReceiptLedger = field(default_factory=ReceiptLedger)
    health: dict = field(default_factory=dict)     # address -> score 0..1
    started_at: float = field(default_factory=time.time)
    root_public: str | None = None
    pool_id: str = "gatorrent"
    certificate: OwnerCertificate | None = None

    def add_peer(self, address):
        if address not in self.peers:
            self.peers.append(address)
            self.health.setdefault(address, 1.0)

    def discover(self, seeds=()) -> list:
        """Find peers via rendezvous seeds + gossip with known peers.
        Announcements are signature-verified; stale-epoch peers (still
        on a pre-reset owner) are not added."""
        found = []
        cert = self.certificate.to_dict() if self.certificate else None
        epoch = self.certificate.epoch if self.certificate else 0
        def merge(ann_dicts):
            for d in ann_dicts or []:
                try:
                    ann = PeerAnnouncement.from_dict(d)
                except Exception:
                    continue
                if ann.valid(self.pool_id) and ann.owner_epoch >= epoch:
                    self.add_peer(ann.address)
                    found.append(ann.address)
        for seed in seeds:
            try:
                resp = _rpc(tuple(seed), {"op": "list", "owner_cert": cert})
            except Exception:
                continue
            if resp.get("ok"):
                merge(resp.get("announcements"))
        for addr in list(self.peers):
            try:
                resp = _rpc(addr, {"op": "gossip", "owner_cert": cert,
                                   "announcements": []})
            except Exception:
                continue
            if resp.get("ok"):
                merge(resp.get("announcements"))
        return sorted(set(found))

    def broadcast_certificate(self, cert: OwnerCertificate, seeds=()) -> dict:
        """Push a (reset) certificate to every seed and known peer.
        Peers adopt it automatically — this is the forcing step — and
        gossip carries it to peers this owner cannot reach directly."""
        self.certificate = cert
        reached = {"seeds": 0, "peers": 0, "switched": 0}
        for seed in seeds:
            try:
                if _rpc(tuple(seed), {"op": "owner_cert",
                                      "owner_cert": cert.to_dict()}).get("ok"):
                    reached["seeds"] += 1
            except Exception:
                pass
        for addr in list(self.peers):
            try:
                resp = _rpc(addr, {"op": "owner_cert",
                                   "owner_cert": cert.to_dict()})
            except Exception:
                continue
            if resp.get("ok"):
                reached["peers"] += 1
                reached["switched"] += 1 if resp.get("switched") else 0
        return reached

    def _ordered_peers(self):
        return sorted(self.peers, key=lambda a: -self.health.get(a, 0.5))

    def _mark(self, address, ok: bool):
        score = self.health.get(address, 0.5)
        self.health[address] = min(1.0, score + 0.1) if ok else max(0.0, score - 0.34)

    def publish(self, name: str, data: bytes, replicas: int = 2,
                ttl_seconds: float = 3600) -> Manifest:
        """Owner signs the job; chunks are striped across opted-in peers.
        The owner's own machine does not serve the file afterwards."""
        import base64
        manifest, chunks = make_manifest(self.owner, name, data,
                                         ttl_seconds=ttl_seconds)
        peers = self._ordered_peers()
        if not peers:
            raise RuntimeError("no peers in pool — nobody online to serve")
        for idx, chunk in enumerate(chunks):
            placed = 0
            for k in range(len(peers)):
                if placed >= min(replicas, len(peers)):
                    break
                addr = peers[(idx + k) % len(peers)]
                try:
                    resp = _rpc(addr, {"op": "put", "manifest": manifest.to_dict(),
                                       "chunk_index": idx,
                                       "data_b64": base64.b64encode(chunk).decode()})
                except Exception:
                    self._mark(addr, False)
                    continue
                if resp.get("ok"):
                    placed += 1
                    self._mark(addr, True)
                else:
                    self._mark(addr, False)
            if placed == 0:
                raise RuntimeError(f"chunk {idx} could not be placed on any peer")
        return manifest

    def fetch(self, manifest: Manifest, receiver: Identity | None = None) -> bytes:
        """Fetch striped from the pool; every chunk hash-verified, every
        transfer receipted by the receiver. Dead/tampering peers are
        skipped and their health drops."""
        import base64
        receiver = receiver or self.owner
        out = []
        for idx, want in enumerate(manifest.chunk_sha256):
            got = None
            for addr in self._ordered_peers():
                try:
                    resp = _rpc(addr, {"op": "get",
                                       "manifest": manifest.to_dict(),
                                       "chunk_index": idx})
                except Exception:
                    self._mark(addr, False)
                    continue
                if not resp.get("ok"):
                    self._mark(addr, False)
                    continue
                data = base64.b64decode(resp["data_b64"])
                if sha256_hex(data) != want:
                    self._mark(addr, False)   # tampered/wrong chunk: no receipt
                    continue
                body = {"job_id": manifest.job_id, "chunk_index": idx,
                        "sender": resp["peer"], "receiver": receiver.id,
                        "bytes": len(data), "nonce": uuid.uuid4().hex,
                        "at": time.time()}
                receipt = {**body, "signature": receiver.sign(body)}
                if not self.ledger.accept(receipt, manifest):
                    raise RuntimeError("own receipt rejected — ledger inconsistent")
                self._mark(addr, True)
                got = data
                break
            if got is None:
                raise RuntimeError(f"chunk {idx} unavailable from pool")
            out.append(got)
        data = b"".join(out)[:manifest.size]
        if sha256_hex(data) != manifest.file_sha256:
            raise RuntimeError("reconstructed file hash mismatch")
        return data

    def stats(self) -> dict:
        """Website/economy stats — from receipts only, never self-report.
        Shape matches the economy-section block on the Gatorrent page."""
        elapsed = max(1.0, time.time() - self.started_at)
        verified = self.ledger.verified_bytes()
        online = 0
        for addr in self.peers:
            try:
                if _rpc(addr, {"op": "ping"}, timeout=2.0).get("ok"):
                    online += 1
            except Exception:
                pass
        return {
            "pool_peers_online": online,
            "pool_peers_known": len(self.peers),
            "verified_bytes_served": verified,
            "verified_mbps_avg": round(verified * 8 / 1_000_000 / elapsed, 4),
            "receipts": len(self.ledger.receipts),
            "receipts_rejected": self.ledger.rejected,
            "credit_bytes_by_peer": self.ledger.credit_by_sender(),
            # keys the existing app UI already reads:
            "total_bandwidth_mbps": round(verified * 8 / 1_000_000 / elapsed, 4),
            "total_clients": online,
            "network_capacity_gbh": round(verified / elapsed * 3600 / 1e9, 4),
            "last_updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }


def demo() -> dict:
    """3 opted-in peers, owner publishes, one peer dies, fetch still works."""
    owner = Identity()
    peers = [PeerNode(Identity(), trusted_owner=owner.id).start()
             for _ in range(3)]
    pool = Pool(owner=owner)
    for p in peers:
        pool.add_peer(p.address)
    payload = (b"Gatorrent pooled server: owner bytes, peer served. " * 6000)
    manifest = pool.publish("owner-file.bin", payload, replicas=2)
    peers[0].stop()                      # a user goes offline mid-flight
    fetched = pool.fetch(manifest)
    assert fetched == payload
    result = {"bytes": len(payload), "chunks": len(manifest.chunk_sha256),
              "stats": pool.stats()}
    for p in peers[1:]:
        p.stop()
    return result



# ------------------------------------------------------------- trust config / CLI

def _save_seed(identity: Identity, path: str):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(identity.seed.hex() + "\n")


def _load_seed(path: str) -> Identity:
    with open(path) as fh:
        return Identity(bytes.fromhex(fh.read().strip()))


def init_root(out_dir: str, pool_id: str = "gatorrent",
              rendezvous_seeds=()) -> dict:
    """One-time owner setup. Creates the offline root key, the first
    operational owner key, and pool_trust.json — the file that ships
    inside every client with the root public key pinned in it.
    The root seed must be backed up offline and never shipped."""
    os.makedirs(out_dir, exist_ok=True)
    root, owner = Identity(), Identity()
    cert = make_owner_certificate(root, owner, epoch=1, pool_id=pool_id)
    _save_seed(root, os.path.join(out_dir, "root-seed.txt"))
    _save_seed(owner, os.path.join(out_dir, "owner-seed.txt"))
    config = {"pool_id": pool_id, "root_public": root.id,
              "certificate": cert.to_dict(),
              "rendezvous_seeds": [list(s) for s in rendezvous_seeds]}
    with open(os.path.join(out_dir, "pool_trust.json"), "w") as fh:
        json.dump(config, fh, indent=2)
    return config


def load_trust_config(path: str) -> dict:
    with open(path) as fh:
        return json.load(fh)


def peer_from_trust_config(identity: Identity, config: dict,
                           state_path: str | None = None,
                           auto_discover: bool = True,
                           interval: float = 60.0, **kw) -> PeerNode:
    """Start a client peer exactly as the shipped app should: pinned
    root, persisted epoch, announce + auto-discovery on. A reset
    certificate reaching it by seed or gossip forces it onto the new
    owner with no user action."""
    peer = PeerNode(identity, root_public=config["root_public"],
                    pool_id=config.get("pool_id", "gatorrent"),
                    certificate=OwnerCertificate.from_dict(config["certificate"]),
                    state_path=state_path, **kw).start()
    seeds = [tuple(s) for s in config.get("rendezvous_seeds", [])]
    if seeds:
        peer.announce_to(seeds)
        peer.discover(seeds)
        if auto_discover:
            peer.start_auto_discovery(seeds, interval=interval)
    return peer


def cli(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="pooled_server")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("demo")
    p = sub.add_parser("init-root", help="create root+owner keys and pool_trust.json")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--pool-id", default="gatorrent")
    p.add_argument("--seed", action="append", default=[],
                   help="rendezvous host:port (repeatable)")
    p = sub.add_parser("reset", help="root-sign a forced reset to a NEW owner key")
    p.add_argument("--root-seed", required=True)
    p.add_argument("--current-epoch", type=int, required=True)
    p.add_argument("--pool-id", default="gatorrent")
    p.add_argument("--out-dir", required=True)
    p = sub.add_parser("rendezvous", help="run an untrusted discovery seed")
    p.add_argument("--trust", required=True, help="pool_trust.json")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=0)
    args = ap.parse_args(argv)
    if args.cmd in (None, "demo"):
        print(json.dumps(demo(), indent=2))
        return 0
    if args.cmd == "init-root":
        seeds = []
        for s in args.seed:
            host, port = s.rsplit(":", 1)
            seeds.append((host, int(port)))
        config = init_root(args.out_dir, args.pool_id, seeds)
        print(json.dumps(config, indent=2))
        print("BACK UP root-seed.txt OFFLINE. Ship pool_trust.json in the "
              "client. Never ship either seed file.")
        return 0
    if args.cmd == "reset":
        root = _load_seed(args.root_seed)
        new_owner = Identity()
        cert = reset_owner(root, new_owner, args.current_epoch, args.pool_id)
        os.makedirs(args.out_dir, exist_ok=True)
        _save_seed(new_owner, os.path.join(
            args.out_dir, f"owner-seed-epoch{cert.epoch}.txt"))
        with open(os.path.join(args.out_dir, "reset-certificate.json"), "w") as fh:
            json.dump(cert.to_dict(), fh, indent=2)
        print(json.dumps(cert.to_dict(), indent=2))
        print(f"Broadcast reset-certificate.json to rendezvous seeds and "
              f"peers (Pool.broadcast_certificate). Every client with the "
              f"pinned root is forced to epoch {cert.epoch}; the lost "
              f"owner key is refused from then on.")
        return 0
    if args.cmd == "rendezvous":
        config = load_trust_config(args.trust)
        server = RendezvousServer(root_public=config["root_public"],
                                  pool_id=config.get("pool_id", "gatorrent"),
                                  host=args.host, port=args.port).start()
        server._accept_cert(config["certificate"])
        print(f"rendezvous listening on {server.host}:{server.port} "
              f"(control plane only, no file bytes)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            server.stop()
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(cli())
