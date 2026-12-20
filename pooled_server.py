#!/usr/bin/env python3
"""
Gatorrent pooled service primitives: users' live pooled
connections themselves form and stay up the service. There is no
central pickup server.

Gary never runs Gatorrent as the owner. The owner is an offline
signing/admin identity only: publishing is done by the standalone
admin_publish.py tool on Gary's machine (sign locally, export a
static seed bundle, manifest last), and no code in this client
module loads owner/root seed material, starts an owner runtime,
opens an owner port, announces an owner, or connects an owner to
a user. The first holders import the static bundle
(bootstrap_bundle.py, minimal bootstrap only), retain the verified
bytes, and from then on the live pool serves content
peer-to-peer, hash-verified byte-exact. Pool feeding is inherent
while a user is using/downloading: no separate pre-opt-in seed
gate. The first-use disclosure states plainly that presence and
transfer feed egging/siphon within the disclosed caps (5 Mbps
serving cap by default, 2% siphon), that the user's public IP
address and listening port are visible to peers it feeds, that
the minimal bootstrap (discovery phone book / static bundle host)
sees the client's IP address on first contact, and that Settings
can lower the cap or stop pool feeding.

Trust: clients ship with a pinned root public key and a root-signed
owner certificate (public keys only). A manifest is served only if
signed by the owner key the certificate names. A reset is a
root-signed certificate at a higher epoch naming a new owner
signing key, exported by the admin tool into the static bundle and
adopted by clients from there, from discovery, or from user
gossip; the admin tool never contacts users or peers directly.
Announcements claiming the owner signing key are refused/dropped
at every layer as hostile input, because that key has no peer
runtime, address, or port to announce.

Credit: bounded presence egging/siphon from live connection
presence itself (earning_ledger.py tiers and daily cap), plus
verified peer transfer receipts (receiver verifies sha256(chunk),
then signs a receipt; replays, tampered chunks, and self-dealing
are rejected). Bootstrap-bundle bytes mint no byte credit.
Capacity is honestly bounded by live peers' caps while they are
online; symmetric-NAT peers may be unreachable directly, and if
no user is online and the static bundle is unavailable, content
is unavailable. That is stated, not faked behind a central server.

Identities are Ed25519 (RFC 8032), native ``cryptography`` when
present with the pure-Python math below as the no-dependency
fallback, so signatures verify either way.
"""
from __future__ import annotations

import hashlib
import os
import ipaddress
import re
import json
import secrets
import socket
import socketserver
import threading
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import ClassVar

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


try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import (
        Ed25519PrivateKey as _NativePriv,
        Ed25519PublicKey as _NativePub,
    )
    from cryptography.hazmat.primitives import serialization as _ser
    _NATIVE_ED25519 = True
except Exception:  # pragma: no cover - fallback path
    _NATIVE_ED25519 = False

_native_pub_cache: dict = {}
_native_pub_lock = threading.Lock()


def _native_pub(public: bytes):
    with _native_pub_lock:
        key = _native_pub_cache.get(public)
        if key is None:
            if len(_native_pub_cache) > 512:
                _native_pub_cache.clear()
            key = _NativePub.from_public_bytes(public)
            _native_pub_cache[public] = key
        return key


class Identity:
    """An Ed25519 identity. `seed` is the secret; never send it anywhere."""

    def __init__(self, seed: bytes | None = None):
        self.seed = seed or secrets.token_bytes(32)
        assert len(self.seed) == 32
        self._native = None
        if _NATIVE_ED25519:
            try:
                self._native = _NativePriv.from_private_bytes(self.seed)
                self.public = self._native.public_key().public_bytes(
                    _ser.Encoding.Raw, _ser.PublicFormat.Raw)
            except Exception:
                self._native = None
        if self._native is None:
            self.public = _publickey(self.seed)

    @property
    def id(self) -> str:
        return self.public.hex()

    def sign(self, payload: dict) -> str:
        msg = canonical(payload)
        if self._native is not None:
            return self._native.sign(msg).hex()
        return _signature(msg, self.seed, self.public).hex()

    @staticmethod
    def verify(public_hex: str, payload: dict, sig_hex: str) -> bool:
        try:
            sig = bytes.fromhex(sig_hex)
            public = bytes.fromhex(public_hex)
            if len(sig) != 64 or len(public) != 32:
                return False
            if _NATIVE_ED25519:
                _native_pub(public).verify(sig, canonical(payload))
                return True
            return _checkvalid(sig, canonical(payload), public)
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
    owner: str            # offline owner signing public key hex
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
        # Structural checks first: a manifest is a serving obligation,
        # so its shape must be sane before the signature is even read.
        # (Signed or not, no peer owes unbounded bytes/storage.)
        try:
            if self.owner != trusted_owner:
                return False
            if not (isinstance(self.job_id, str)
                    and re.fullmatch(r"[0-9a-f]{32}", self.job_id)):
                return False
            if not (isinstance(self.name, str) and self.name
                    and len(self.name) <= 255
                    and "/" not in self.name and "\\" not in self.name
                    and all(ord(c) >= 32 for c in self.name)):
                return False
            if not (isinstance(self.size, int)
                    and not isinstance(self.size, bool)
                    and 0 <= self.size <= 16 * 1024 ** 3):
                return False
            want_chunks = max(1, -(-self.size // CHUNK))
            if not (isinstance(self.chunk_sha256, list)
                    and len(self.chunk_sha256) == want_chunks
                    and all(isinstance(h, str)
                            and re.fullmatch(r"[0-9a-f]{64}", h)
                            for h in self.chunk_sha256)):
                return False
            if not (isinstance(self.file_sha256, str)
                    and re.fullmatch(r"[0-9a-f]{64}", self.file_sha256)):
                return False
            if not (isinstance(self.max_bytes, int)
                    and not isinstance(self.max_bytes, bool)
                    and self.size <= self.max_bytes
                    <= self.size * 16 + CHUNK):
                return False
            if not (isinstance(self.expires_at, (int, float))
                    and not isinstance(self.expires_at, bool)
                    and now < self.expires_at <= now + 366 * 86400):
                return False
        except Exception:
            return False
        return Identity.verify(self.owner, self.body(), self.signature)




# ---------------------------------------------------------------- ledger

class ReceiptLedger:
    """Hash-chained receipts. Only verified, non-replayed receipts land."""

    def __init__(self):
        self.receipts: list[dict] = []
        self._nonces: set[str] = set()
        self._lock = threading.Lock()
        self.rejected = 0
        # Running totals: stats() used to rescan every receipt ever
        # accepted (twice) on every call -- O(receipts) forever.
        self._verified_total = 0
        self._verified_by_receiver: dict[str, int] = {}
        self._credit_by_sender: dict[str, int] = {}
        self._traffic_by_sender: dict[str, int] = {}
        # Anti-farm: one credit per (job, chunk, sender, receiver),
        # per-job total capped by the manifest's own max_bytes, and
        # per-receiver-per-job capped by the file size. Colluding
        # peers re-signing the same chunk mint nothing extra here.
        self._credited: set[tuple] = set()
        self._job_total: dict[str, int] = {}
        self._receiver_job_total: dict[tuple, int] = {}

    def accept(self, receipt: dict, manifest: Manifest) -> bool:
        try:
            body = {k: receipt[k] for k in
                    ("job_id", "chunk_index", "sender", "receiver",
                     "bytes", "nonce", "at")}
        except Exception:
            self.rejected += 1
            return False
        # Signature verify OUTSIDE the lock: it is the expensive part
        # and holding the lock through it serialised every fetch
        # worker behind one verify at a time. The lock now covers
        # only the nonce check + chain append, which must be atomic.
        idx = receipt["chunk_index"]
        # Exact chunk length: the last chunk is short, every other is
        # CHUNK. A receipt claiming any other byte count is forged
        # accounting, however good its signature is.
        want = None
        if isinstance(idx, int) and not isinstance(idx, bool) \
                and 0 <= idx < len(manifest.chunk_sha256):
            want = min(CHUNK, manifest.size - idx * CHUNK) \
                if manifest.size else 0
        now = time.time()
        ok = (
            receipt["job_id"] == manifest.job_id
            and isinstance(receipt["sender"], str)
            and isinstance(receipt["receiver"], str)
            and re.fullmatch(r"[0-9a-f]{64}", receipt["sender"] or "")
            and re.fullmatch(r"[0-9a-f]{64}", receipt["receiver"] or "")
            and receipt["sender"] != receipt["receiver"]
            and want is not None
            and isinstance(receipt["bytes"], int)
            and not isinstance(receipt["bytes"], bool)
            and receipt["bytes"] == want
            and isinstance(receipt["nonce"], str)
            and 16 <= len(receipt["nonce"]) <= 128
            and isinstance(receipt["at"], (int, float))
            and not isinstance(receipt["at"], bool)
            and now - 7 * 86400 <= receipt["at"] <= now + 300
            and Identity.verify(receipt["receiver"], body,
                                receipt.get("signature", ""))
        )
        credit_key = (receipt["job_id"], idx, receipt["sender"],
                      receipt["receiver"])
        receiver_job = (receipt["job_id"], receipt["receiver"])
        with self._lock:
            if not ok or receipt["nonce"] in self._nonces:
                self.rejected += 1
                return False
            self._nonces.add(receipt["nonce"])
            # Traffic counts every valid receipt (a re-fetch really
            # moved bytes again); credit is stricter -- first
            # delivery of a chunk to a receiver only, capped per
            # job and per receiver, so re-signing cannot farm it.
            creditable = (
                credit_key not in self._credited
                and self._job_total.get(receipt["job_id"], 0)
                + receipt["bytes"] <= manifest.max_bytes
                and self._receiver_job_total.get(receiver_job, 0)
                + receipt["bytes"] <= manifest.size)
            if creditable:
                self._credited.add(credit_key)
                self._job_total[receipt["job_id"]] = (
                    self._job_total.get(receipt["job_id"], 0)
                    + receipt["bytes"])
                self._receiver_job_total[receiver_job] = (
                    self._receiver_job_total.get(receiver_job, 0)
                    + receipt["bytes"])
            prev = self.receipts[-1]["chain"] if self.receipts else "0" * 64
            entry = {**receipt, "prev": prev}
            entry["chain"] = sha256_hex(canonical(
                {k: entry[k] for k in sorted(entry)}))
            self.receipts.append(entry)
            self._verified_total += receipt["bytes"]
            self._verified_by_receiver[receipt["receiver"]] = (
                self._verified_by_receiver.get(receipt["receiver"], 0)
                + receipt["bytes"])
            self._traffic_by_sender[receipt["sender"]] = (
                self._traffic_by_sender.get(receipt["sender"], 0)
                + receipt["bytes"])
            if creditable:
                self._credit_by_sender[receipt["sender"]] = (
                    self._credit_by_sender.get(receipt["sender"], 0)
                    + receipt["bytes"])
            return True

    def verified_bytes(self, receiver: str | None = None) -> int:
        if receiver is None:
            return self._verified_total
        return self._verified_by_receiver.get(receiver, 0)

    def credit_by_sender(self) -> dict:
        return dict(self._credit_by_sender)

    def traffic_by_sender(self) -> dict:
        return dict(self._traffic_by_sender)


# ------------------------------------------------- root anchor / forced reset
#
# Two keys, two jobs:
#   root  — pinned in every shipped client, kept OFFLINE by Gary.
#           Signs owner certificates. Never signs manifests.
#   owner — offline operational signing key. Signs manifests via
#           admin_publish.py only; it has no client runtime. Losable.
# A reset is just a root-signed certificate at a higher epoch naming a
# new owner. Peers adopt the highest epoch they have ever seen and can
# never go back, so the reset is forced on every client that receives
# it by any channel, with no user action.

import os


@dataclass
class OwnerCertificate:
    pool_id: str
    owner: str                 # offline owner signing public key hex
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
        return (self.pool_id == pool_id
                and isinstance(self.epoch, int)
                and not isinstance(self.epoch, bool)
                and 1 <= self.epoch <= 2 ** 31
                and self.kind in ("initial", "rotate", "reset")
                and isinstance(self.owner, str)
                and re.fullmatch(r"[0-9a-f]{64}", self.owner or "")
                and isinstance(self.issued_at, (int, float))
                and not isinstance(self.issued_at, bool)
                and 0 < self.issued_at <= time.time() + 86400
                and isinstance(self.expires_at, (int, float))
                and not isinstance(self.expires_at, bool)
                and self.expires_at > self.issued_at
                and Identity.verify(root_public, self.body(), self.signature))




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
        # Corrupt persisted state fails CLOSED: a client that once
        # pinned a higher epoch must never silently roll back to the
        # bundled epoch-1 owner because its state file was damaged.
        self.state_corrupt = False
        if state_path and os.path.exists(state_path):
            try:
                with open(state_path) as fh:
                    saved = OwnerCertificate.from_dict(json.load(fh))
                if saved.valid(root_public, pool_id):
                    self.certificate = saved
                else:
                    self.state_corrupt = True
            except Exception:
                self.state_corrupt = True
        if certificate is not None and not self.state_corrupt:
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
            if getattr(self, 'state_corrupt', False):
                return False              # fail closed, see __init__
            if not cert.valid(self.root_public, self.pool_id):
                return False
            if self.certificate and cert.epoch <= self.certificate.epoch:
                return False              # replay / downgrade: refused
            self.certificate = cert
            if self.state_path:
                parent = os.path.dirname(os.path.abspath(self.state_path))
                os.makedirs(parent, exist_ok=True)
                tmp = self.state_path + ".tmp"
                with open(tmp, "w") as fh:
                    json.dump(cert.to_dict(), fh)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, self.state_path)
            return True


# ---------------------------------------------------------------- discovery

def _ip_or_none(host):
    try:
        return ipaddress.ip_address(str(host))
    except Exception:
        return None


def _host_is_local(host) -> bool:
    ip = _ip_or_none(host)
    return bool(ip and (ip.is_loopback or ip.is_private
                        or ip.is_link_local))


def _announcement_host_allowed(ann_host, source_host) -> bool:
    """Anti-SSRF: a public seed/gossip source may not point clients
    at loopback/private/link-local addresses. A local (LAN/test)
    source may, because that pool is local by construction.
    Announcement hosts must be IP literals -- hostnames would let
    DNS rebinding choose the target after validation."""
    ip = _ip_or_none(ann_host)
    if ip is None or ip.is_unspecified or ip.is_multicast \
            or ip.is_reserved:
        return False
    if ip.is_loopback or ip.is_private or ip.is_link_local:
        return _host_is_local(source_host)
    return True


class _DiscoveryNoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):  # never follow: no SSRF hop
        return None


_discovery_ssl_context = None
_discovery_ssl_context_tried = False


def _discovery_opener():
    """HTTPS opener with a CA bundle that exists in the frozen app.

    Proven live 2026-12-19: the shipped Mac build's urllib default
    CA path did not verify, so every discovery sync raised inside
    sync_https, was caught as a transient error, retried, and the
    client silently never announced (worker saw zero syncs from
    Gary's client while system Python on the same Mac synced fine;
    relaunching the old build with SSL_CERT_FILE pointed at its own
    bundled certifi cacert.pem stored immediately). urllib does not
    use certifi automatically, so wire it explicitly when present;
    verification stays on either way."""
    global _discovery_ssl_context, _discovery_ssl_context_tried
    if not _discovery_ssl_context_tried:
        _discovery_ssl_context_tried = True
        try:
            import certifi
            import ssl
            cafile = certifi.where()
            if cafile and os.path.exists(cafile):
                _discovery_ssl_context = ssl.create_default_context(
                    cafile=cafile)
        except Exception:
            _discovery_ssl_context = None
    if _discovery_ssl_context is not None:
        return urllib.request.build_opener(
            _DiscoveryNoRedirect,
            urllib.request.HTTPSHandler(context=_discovery_ssl_context))
    return urllib.request.build_opener(_DiscoveryNoRedirect)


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
        try:
            return (self.pool_id == pool_id
                    and isinstance(self.peer, str)
                    and re.fullmatch(r"[0-9a-f]{64}", self.peer or "")
                    and _ip_or_none(self.host) is not None
                    and not _ip_or_none(self.host).is_unspecified
                    and isinstance(self.port, int)
                    and not isinstance(self.port, bool)
                    and 0 < self.port < 65536
                    and isinstance(self.owner_epoch, int)
                    and not isinstance(self.owner_epoch, bool)
                    and 0 <= self.owner_epoch <= 2 ** 31
                    and isinstance(self.expires_at, (int, float))
                    and now < self.expires_at <= now + 7 * 86400
                    and Identity.verify(self.peer, self.body(),
                                        self.signature))
        except Exception:
            return False


def make_announcement(identity: Identity, host: str, port: int,
                      pool_id: str, owner_epoch: int,
                      ttl_seconds: float = 900) -> PeerAnnouncement:
    ann = PeerAnnouncement(peer=identity.id, host=host, port=int(port),
                           pool_id=pool_id, owner_epoch=int(owner_epoch),
                           expires_at=time.time() + ttl_seconds,
                           nonce=uuid.uuid4().hex)
    ann.signature = identity.sign(ann.body())
    return ann


class _ReusableTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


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
        self._conn_cap = threading.BoundedSemaphore(64)
        node = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                if not node._conn_cap.acquire(blocking=False):
                    return
                try:
                    self.request.settimeout(10.0)
                    req = _recv(self.request)
                    _send(self.request,
                          node._handle(req, self.client_address))
                except Exception:
                    pass
                finally:
                    node._conn_cap.release()

        self._handler_cls = Handler
        self._stopped = False
        self._server = _ReusableTCPServer((host, port), Handler)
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
            if getattr(self, '_stopped', False):
                # stop() closed the socket; rebuild the server object
                # on the same address instead of serving a dead socket.
                self._server = _ReusableTCPServer(
                    (self.host, self.port), self._handler_cls)
                self.host, self.port = self._server.server_address
                self._stopped = False
            self._thread = threading.Thread(
                target=self._server.serve_forever, daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._server.shutdown()
        self._server.server_close()
        self._stopped = True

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
            if self.certificate is not None \
                    and ann.peer == self.certificate.owner:
                # Hostile/forged input: the offline owner signing
                # key has no peer runtime, address, or port, so an
                # announcement claiming it is never stored.
                return {"ok": False,
                        "error": "signing key may not announce"}
            stale = (self.certificate is not None
                     and ann.owner_epoch < self.certificate.epoch)
            if not _announcement_host_allowed(ann.host,
                                              client_address[0]):
                return {"ok": False,
                        "error": "announcement host not allowed"}
            if ann.host != client_address[0]:
                # Address binding: nobody may announce somebody
                # else's address (reflection / port-probing). A
                # local placeholder host is not stored; the caller
                # learns its observed address and re-registers bound.
                if _host_is_local(ann.host) and not _host_is_local(client_address[0]):
                    return {"ok": True, "stored": False,
                            "observed": list(client_address),
                            "owner_cert": (self.certificate.to_dict()
                                           if self.certificate else None)}
                return {"ok": False,
                        "error": "announcement host does not match source"}
            if not stale:
                with self._lock:
                    now = time.time()
                    self.announcements = {
                        k: a for k, a in self.announcements.items()
                        if a.expires_at > now}
                    if (ann.peer not in self.announcements
                            and len(self.announcements) >= 10000):
                        return {"ok": False,
                                "error": "rendezvous full"}
                    self.announcements[ann.peer] = ann
            # Even a stale peer gets the current cert back, so registering
            # is itself enough to force it onto the reset owner.
            return {"ok": True, "stored": not stale,
                    "observed": list(client_address),
                    "owner_cert": (self.certificate.to_dict()
                                   if self.certificate else None)}
        if op == "list":
            # Announcements were signature-verified at register time;
            # list only needs the cheap expiry check. Snapshot under
            # the lock, filter outside it -- re-verifying every
            # announcement under the lock held it ~10 ms x N peers.
            now = time.time()
            with self._lock:
                snapshot = list(self.announcements.values())
            live_all = [a.to_dict() for a in snapshot
                        if a.expires_at > now and a.pool_id == self.pool_id]
            if len(live_all) > 1000:
                # Rotate the window so peers beyond the first
                # thousand are discoverable on later rounds.
                start = int(now // 60) % len(live_all)
                live_all = (live_all[start:] + live_all[:start])[:1000]
            live = live_all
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
    """Per-peer contribution cap: the slice is bounded and revocable
    in Settings (lower the cap or stop pool feeding)."""

    def __init__(self, rate_bps: float, burst: float | None = None):
        self.rate = rate_bps
        # Burst must hold at least one whole chunk, or a cap below
        # CHUNK*8 bits/s could never serve any chunk at all.
        self.capacity = max(burst if burst is not None else rate_bps, CHUNK)
        self.tokens = self.capacity
        self.updated = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self):
        now = time.monotonic()
        self.tokens = min(self.capacity,
                          self.tokens + (now - self.updated) * self.rate)
        self.updated = now

    def take(self, n: int) -> bool:
        with self._lock:
            self._refill()
            if self.tokens >= n:
                self.tokens -= n
                return True
            return False

    def refund(self, n: int):
        with self._lock:
            self._refill()
            self.tokens = min(self.capacity, self.tokens + n)

    def wait_take(self, n: int, timeout: float = 300.0) -> bool:
        """Wait for aggregate transfer tokens (download+seed share
        this one bucket, so stacked connections cannot exceed the
        rate). Bounded wait; False on timeout."""
        deadline = time.monotonic() + max(0.0, timeout)
        while True:
            if self.take(n):
                return True
            wait = self.retry_after(n)
            if wait <= 0 or time.monotonic() + wait > deadline:
                return False
            time.sleep(min(wait + 0.001, 0.25))

    def retry_after(self, n: int) -> float:
        """Seconds until take(n) can succeed (0 if it already can)."""
        with self._lock:
            self._refill()
            if self.tokens >= n or self.rate <= 0:
                return 0.0
            return (n - self.tokens) / self.rate


def _send(sock: socket.socket, obj: dict):
    """Length-prefixed JSON header + optional raw binary payloads.

    Bytes values under keys ending in ``_bin`` travel raw after the
    header instead of base64 inside it: base64 inflated every chunk
    by 33% on the serving user's wire, so a 5 Mbps payload cap cost
    ~6.7 Mbps of their actual upload. Header names each payload's
    length under ``_bin``; payloads follow in sorted key order."""
    obj = dict(obj)
    bins = {k: obj.pop(k) for k in list(obj) if k.endswith("_bin")}
    if bins:
        obj["_bin"] = {k: len(v) for k, v in bins.items()}
    raw = json.dumps(obj).encode()
    sock.sendall(len(raw).to_bytes(4, "big") + raw
                 + b"".join(bins[k] for k in sorted(bins)))


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray(n)
    view = memoryview(buf)
    got = 0
    while got < n:
        part = sock.recv_into(view[got:], n - got)
        if not part:
            raise ConnectionError("closed")
        got += part
    return bytes(buf)


def _recv(sock: socket.socket) -> dict:
    n = int.from_bytes(_recv_exact(sock, 4), "big")
    if n > 4 * 1024 * 1024:
        raise ConnectionError("oversized frame")
    obj = json.loads(_recv_exact(sock, n))
    if not isinstance(obj, dict):
        raise ConnectionError("frame is not an object")
    bins = obj.pop("_bin", None) or {}
    if not isinstance(bins, dict) or len(bins) > 4:
        raise ConnectionError("bad binary payload table")
    for key, length in sorted(bins.items()):
        if not (isinstance(key, str) and key.endswith("_bin")
                and isinstance(length, int)
                and not isinstance(length, bool)
                and 0 <= length <= 1024 * 1024):
            raise ConnectionError("oversized binary payload")
        obj[key] = _recv_exact(sock, length)
    return obj


def _rotated(items, cap):
    if len(items) <= cap:
        return items
    start = int(time.time() // 60) % len(items)
    return (items[start:] + items[:start])[:cap]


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
                 public_host: str | None = None,
                 public_port: int | None = None,
                 allow_loopback_earning: bool = False):
        # No owner mode exists in the client: the offline owner
        # signing identity must never be loaded as a peer identity.
        # Refuse construction rather than running a special owner
        # runtime that suppresses announce/discover/serve paths.
        _signer = trusted_owner or (certificate.owner
                                    if certificate else None)
        if _signer and identity.id == _signer:
            raise ValueError(
                "owner signing identity has no client/peer runtime; "
                "publishing is admin_publish.py only")
        self.identity = identity
        self._trusted_owner = trusted_owner
        self.pool_id = pool_id
        self.public_host = public_host
        # External port when UPnP maps a different WAN port to the
        # local listener. Announcements must name the reachable port,
        # while address/self checks keep using the local listener.
        self.public_port = int(public_port) if public_port else None
        # Drill/test harnesses simulating distinct remote peers on
        # loopback may opt in explicitly; the real client never does,
        # so same-machine Sybil loops earn zero in production.
        self.allow_loopback_earning = allow_loopback_earning
        # With a pinned root, the trusted owner is whatever the highest
        # root-signed certificate says — resettable without the user.
        self.trust = (TrustState(root_public, pool_id, state_path, certificate)
                      if root_public else None)
        self.known_peers: dict[str, PeerAnnouncement] = {}
        # Verified-announcement cache keyed by signature: gossip used
        # to re-verify every announcement from every peer every 60 s
        # (O(N^2) verifies, ~94 s of CPU/min at N=100 in pure Python).
        self._ann_verified: dict[str, float] = {}
        self._own_announcement = None
        self._discovery_stop = threading.Event()
        self.bucket = TokenBucket(min(float(rate_bps), 5_000_000 / 8))  # aggregate transfer ceiling
        # Ingest is separately rate-limited so unauthenticated-rate
        # chunk pushing cannot burn unbounded hashing CPU/RAM churn.
        self._ingest_bucket = TokenBucket(50_000_000 / 8,
                                          burst=16 * 1024 * 1024)
        self.store: dict[tuple[str, int], bytes] = {}
        # Manifests verified once (signature checked on first sight)
        # and then referenced by job_id. Resending + re-verifying the
        # full manifest on every 64 KiB chunk made export overhead
        # quadratic in file size: a 100 MB file's manifest is ~109 KB,
        # sent 1,600 times = ~175 MB of manifest traffic alone.
        self._manifests: dict[str, tuple[dict, Manifest]] = {}
        self._serve_lock = threading.Lock()
        # (job_id, chunk_index) -> first rate-cap refusal time, so a
        # refused fetcher can be told its place in the queue instead
        # of every waiter polling at the same refill instant.
        self._cap_waiters: dict[tuple[str, int], float] = {}
        self.served_bytes_by_job: dict[str, int] = {}
        self.stats = {"put": 0, "get": 0, "rejected": 0, "bytes_served": 0,
                      "bytes_served_non_earning": 0,
                      "self_serve_credit_rejected": 0}
        self._conn_cap = threading.BoundedSemaphore(64)
        # Storage bound: an opted-in client contributes a capped
        # slice, not unbounded RAM. Expired jobs are evicted first.
        self.max_store_bytes = 512 * 1024 * 1024
        self._store_bytes = 0
        node = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                if not node._conn_cap.acquire(blocking=False):
                    node.stats["rejected"] += 1
                    return
                try:
                    self.request.settimeout(15.0)
                    req = _recv(self.request)
                    resp = node._handle(req, self.client_address)
                    charge = resp.pop("_pending_charge", None)
                    try:
                        _send(self.request, resp)
                    except Exception:
                        if charge:
                            job, nbytes = charge[0], charge[1]
                            with node._serve_lock:
                                node.served_bytes_by_job[job] = max(
                                    0, node.served_bytes_by_job.get(job, 0)
                                    - nbytes)
                            node.bucket.refund(nbytes)
                        raise
                    if charge:
                        with node._serve_lock:
                            node.stats["get"] += 1
                            # bytes_served is EARNING served bytes only:
                            # authenticated distinct receiver, not a
                            # self/loopback loop. Non-earning delivery
                            # is counted separately and mints nothing.
                            key = ("bytes_served" if charge[2]
                                   else "bytes_served_non_earning")
                            node.stats[key] += charge[1]
                except Exception:
                    node.stats["rejected"] += 1
                finally:
                    node._conn_cap.release()

        self._handler_cls = Handler
        self._stopped = False
        self._server = _ReusableTCPServer((host, port), Handler)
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
            if getattr(self, '_stopped', False):
                # stop() closed the socket; rebuild the server object
                # on the same address instead of serving a dead socket.
                self._server = _ReusableTCPServer(
                    (self.host, self.port), self._handler_cls)
                self.host, self.port = self._server.server_address
                self._stopped = False
            self._thread = threading.Thread(
                target=self._server.serve_forever, daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._discovery_stop.set()
        self._server.shutdown()
        self._server.server_close()
        self._stopped = True

    def is_live(self) -> bool:
        """Verified live connection presence: the peer server thread
        is running and the socket has not been stopped. Presence
        egging accrues only while this is true; it needs no extra
        heartbeat traffic beyond the existing discovery keepalive."""
        return bool(getattr(self, "_thread", None)
                    and self._thread.is_alive()
                    and not getattr(self, "_stopped", False))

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
            self._store_bytes = 0
            self._manifests.clear()
            self.served_bytes_by_job.clear()
            self.known_peers = {k: a for k, a in self.known_peers.items()
                                if a.owner_epoch >= cert.epoch}
            return True
        return False

    def store_verified(self, manifest: Manifest, data: bytes) -> int:
        """Retain server-fetched, hash-verified bytes for pool
        serving. This is how chunks enter the peer pool without any
        owner connection: a user fetched them from static bootstrap bundle,
        verified every hash, and feeds the pool inherently
        while using/downloading within the disclosed caps.
        Returns chunks stored; raises ValueError on any mismatch or
        when the bounded peer storage cap would be exceeded."""
        if not manifest.valid(self.trusted_owner):
            raise ValueError("manifest not owner-signed/expired")
        if len(data) != manifest.size \
                or sha256_hex(data) != manifest.file_sha256:
            raise ValueError("data does not match signed manifest")
        chunks = [data[i:i + CHUNK]
                  for i in range(0, len(data), CHUNK)] or [b""]
        if [sha256_hex(c) for c in chunks] != list(manifest.chunk_sha256):
            raise ValueError("chunk hashes do not match signed manifest")
        with self._serve_lock:
            fresh = sum(len(c) for idx, c in enumerate(chunks)
                        if (manifest.job_id, idx) not in self.store)
            if self._store_bytes + fresh > self.max_store_bytes:
                raise ValueError("peer storage cap reached")
            for idx, chunk in enumerate(chunks):
                key = (manifest.job_id, idx)
                if key not in self.store:
                    self._store_bytes += len(chunk)
                self.store[key] = chunk
            self._manifests[manifest.job_id] = (manifest.to_dict(),
                                                manifest)
        return len(chunks)

    def announcement(self, ttl_seconds: float = 900) -> PeerAnnouncement:
        # Cache own signed announcement until near expiry / epoch
        # change: re-signing per seed per gossip round was pure waste
        # and made the signature unstable for peers' verify caches.
        cached = self._own_announcement
        if (cached is not None
                and cached.owner_epoch == self.owner_epoch
                and cached.expires_at > time.time() + (21600 if ttl_seconds > 3600 else 120)):
            return cached
        host = self.public_host or self.host
        if host in ("0.0.0.0", "::", ""):
            host = "127.0.0.1"  # placeholder until a seed reports us
        self._own_announcement = make_announcement(
            self.identity, host, self.public_port or self.port,
            self.pool_id, self.owner_epoch, ttl_seconds=ttl_seconds)
        return self._own_announcement

    def _merge_announcements(self, ann_dicts, source_host=None,
                             bind_source=False) -> list:
        out = []
        now = time.time()
        # Prune expired peers so counts/caps never inflate forever.
        self.known_peers = {k: a for k, a in self.known_peers.items()
                            if a.expires_at > now}
        for d in list(ann_dicts or [])[:256]:
            # Hard client bounds: known peers and verify cache can
            # never grow past 4096 entries however gossip arrives.
            if (isinstance(d, dict) and len(self.known_peers) >= 4096
                    and d.get("peer") not in self.known_peers):
                continue
            try:
                ann = PeerAnnouncement.from_dict(d)
            except Exception:
                continue
            if ann.peer == self.identity.id or ann.owner_epoch < self.owner_epoch:
                continue
            if self.trusted_owner and ann.peer == self.trusted_owner:
                continue  # forged signing-key record never merges
            if ann.expires_at <= now or ann.pool_id != self.pool_id:
                continue
            if not _announcement_host_allowed(ann.host, source_host):
                continue
            if bind_source and ann.host != source_host:
                # Gossip may only introduce the sender itself; relayed
                # third-party addresses are how a pool gets pointed
                # at a victim. Seed lists are exempt because the
                # seed stored only source-bound registrations.
                continue
            # Verify once per signature; expiry/epoch rechecked above
            # on every merge, so a cached verify cannot resurrect a
            # stale announcement.
            if self._ann_verified.get(ann.signature, 0) <= now:
                if not ann.valid(self.pool_id, now):
                    continue
                if len(self._ann_verified) >= 4096:
                    self._ann_verified = {
                        k: v for k, v in self._ann_verified.items()
                        if v > now}
                    while len(self._ann_verified) >= 4096:
                        oldest = min(self._ann_verified,
                                     key=self._ann_verified.get)
                        del self._ann_verified[oldest]
                self._ann_verified[ann.signature] = ann.expires_at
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
                found += self._merge_announcements(
                    resp.get("announcements"), source_host=seed[0])
        # Gossip with a rotating subset, not every known peer every
        # round: all-to-all serial RPCs are O(N) connections and
        # O(N^2) announcement verifies per interval.
        known = list(self.known_peers.values())
        if len(known) > 16:
            start = int(time.time() // 60) % len(known)
            known = (known[start:] + known[:start])[:16]
        for ann in known:
            try:
                resp = _rpc(ann.address,
                            {"op": "gossip", "owner_cert": cert,
                             "announcements": [self.announcement().to_dict()]})
            except Exception:
                continue
            if resp.get("ok"):
                self.apply_certificate(resp.get("owner_cert"))
                found += self._merge_announcements(
                    resp.get("announcements"), source_host=ann.host,
                    bind_source=True)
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
                # A client bound to 0.0.0.0 announces an unreachable
                # host. The seed reports our reflexive address; adopt
                # it as public_host and re-register once with a
                # correctly signed, reachable announcement.
                obs = resp.get("observed") if resp.get("ok") else None
                if obs and self.public_host != obs[0] \
                        and _ip_or_none(obs[0]) is not None \
                        and not _ip_or_none(obs[0]).is_unspecified \
                        and (_host_is_local(seed[0])
                             or _ip_or_none(obs[0]).is_global):
                    self.public_host = obs[0]
                    self._own_announcement = None
                    resp = _rpc(tuple(seed),
                                {"op": "register", "owner_cert": cert,
                                 "announcement":
                                     self.announcement().to_dict()})
            except Exception:
                continue
            if resp.get("ok"):
                self.apply_certificate(resp.get("owner_cert"))
                if resp.get("observed"):
                    observed.append(tuple(resp["observed"]))
        return observed

    def sync_https(self, urls=(), timeout: float = 10.0) -> list:
        """One combined announce+list request per HTTPS discovery seed.

        Combining both directions is the quota design: one request per
        sync, not separate announce and list requests. The Worker is an untrusted phone
        book; owner certificates and announcements are verified here
        exactly as on the TCP rendezvous path. Response size, peer
        count, certificate epoch, expiry, and announcement hosts are
        all bounded before anything is merged."""
        found = []
        opener = _discovery_opener()
        for base in urls or ():
            url = str(base).rstrip("/") + "/v1/sync"
            for _attempt in range(4):
                cert = (self.trust.certificate.to_dict()
                        if self.trust and self.trust.certificate else None)
                ann = self.announcement(ttl_seconds=172800)
                payload = json.dumps({
                    "announcement_body": canonical(ann.body()).decode(),
                    "announcement_signature": ann.signature,
                    "cert_body": (canonical(
                        OwnerCertificate.from_dict(cert).body()).decode()
                        if cert else None),
                    "cert_signature": cert.get("signature") if cert else None,
                }).encode()
                if len(payload) > 8192:
                    break
                req = urllib.request.Request(
                    url, data=payload, method="POST",
                    headers={"Content-Type": "application/json",
                             "User-Agent": "Gatorrent-discovery/1"})
                try:
                    with opener.open(req, timeout=timeout) as resp:
                        raw = resp.read(262145)
                    if len(raw) > 262144:
                        break
                    data = json.loads(raw.decode())
                except urllib.error.HTTPError as e:
                    self._last_discovery_sync = {
                        "at": time.time(), "ok": False,
                        "stored": False, "http_status": e.code}
                    # A definitive HTTP answer (400/401/403/404/413/
                    # 429/503...) will not change on immediate retry;
                    # retrying it only burns the rate budget. Only
                    # transient edge 502/504 get the bounded retry.
                    if e.code in (502, 504) and _attempt < 3:
                        time.sleep(0.25 * (_attempt + 1))
                        continue
                    break
                except Exception as e:
                    # Record the failure class: a TLS CA failure in
                    # the frozen build once made every sync raise
                    # here and vanish silently (2026-12-19).
                    self._last_discovery_sync = {
                        "at": time.time(), "ok": False,
                        "stored": False,
                        "error": type(e).__name__,
                        "error_detail": str(e)[:200]}
                    # Bounded retry for transient edge disconnects; no
                    # heartbeat or retry storm (max 4 attempts/sync).
                    if _attempt < 3:
                        time.sleep(0.25 * (_attempt + 1))
                        continue
                    break
                if not isinstance(data, dict) or not data.get("ok"):
                    break
                self.apply_certificate(data.get("owner_cert"))
                announcements = data.get("announcements")
                if isinstance(announcements, list):
                    # Public HTTPS source: private/loopback announcement
                    # hosts are refused by _merge_announcements unless
                    # this is a local drill URL on a local host.
                    host = urllib.parse.urlparse(url).hostname or ""
                    found += self._merge_announcements(
                        announcements[:256], source_host=host)
                observed = data.get("observed")
                # Record the outcome so a linked-but-not-stored client
                # is diagnosable instead of silently reading as zero
                # in public pool stats.
                self._last_discovery_sync = {
                    "at": time.time(), "ok": True,
                    "stored": bool(data.get("stored")),
                    "stored_reason": data.get("stored_reason"),
                    "observed": observed,
                    "peers_known": data.get("peers_known")}
                if (not data.get("stored")
                        and isinstance(observed, list)
                        and len(observed) == 2
                        and _ip_or_none(observed[0]) is not None
                        and _ip_or_none(observed[0]).is_global
                        and self.public_host != observed[0]):
                    # Re-announce bound to the observed host. Egress
                    # can rotate per request (IPv6 /64 pools, VPN,
                    # dual-stack), so this is allowed on every one of
                    # the bounded attempts, not once: a single retry
                    # whose own egress differs was dropped silently
                    # and the client never landed in pool stats.
                    self.public_host = str(observed[0])
                    self._own_announcement = None
                    continue
                break
        self._discovery_cache_at = time.time()
        return sorted(set(found))

    def start_auto_discovery(self, seeds=(), interval: float = 60.0,
                             discovery_urls=(),
                             https_refresh_seconds: float = 600.0):
        """TCP/gossip loop plus bounded HTTPS presence refresh.

        The website counts a client active only if it announced in
        the last 30 minutes, so announcing once at start made every
        long-running client age out and the site read "no one
        detected" while the app was open. A running pool client
        therefore re-announces every 10 minutes (6 requests/hour,
        Durable Object only, no KV). This is ordinary peer presence
        for a user client; the owner never runs a client and has no
        heartbeat. Closing the app stops it and the client honestly
        ages out of the active window."""
        def loop():
            while not self._discovery_stop.is_set():
                try:
                    self.announce_to(seeds)
                    self.discover(seeds)
                except Exception:
                    pass
                self._discovery_stop.wait(interval)
        threading.Thread(target=loop, daemon=True).start()
        if discovery_urls:
            # Bootstrap sync at start, then presence refresh while
            # running, in background so startup/UI never wait.
            def https_loop():
                while not self._discovery_stop.is_set():
                    try:
                        self.sync_https(tuple(discovery_urls))
                    except Exception:
                        pass
                    self._discovery_stop.wait(
                        max(1.0, float(https_refresh_seconds)))
            threading.Thread(target=https_loop, daemon=True).start()
        return self

    def notify_address_changed(self, public_host: str | None = None,
                               discovery_urls=(),
                               public_port: int | None = None) -> list:
        """Event hook for address/reachability change: re-announce once.

        ``public_port=None`` leaves the mapped external port unchanged;
        zero clears it back to the local listening port.
        """
        if public_host:
            self.public_host = public_host
        if public_port is not None:
            self.public_port = int(public_port) or None
        self._own_announcement = None
        self._discovery_cache_at = 0.0
        return self.sync_https(discovery_urls) if discovery_urls else []

    def discover_on_demand(self, discovery_urls=(), force: bool = False,
                           cache_seconds: float = 1800.0) -> list:
        """Fetch peers only when real work needs them, with cache.

        A fresh cache returns known peers with zero Worker requests.
        Near own-record expiry, this same work-triggered sync refreshes
        the long-lived signed record; no background refresh exists."""
        now = time.time()
        cached_at = getattr(self, "_discovery_cache_at", 0.0)
        own = self._own_announcement
        near_expiry = own is None or own.expires_at <= now + 6 * 3600
        if (not force and not near_expiry
                and now - cached_at < cache_seconds
                and self.known_peers):
            return sorted({a.address for a in self.known_peers.values()
                           if a.expires_at > now})
        found = self.sync_https(discovery_urls) if discovery_urls else []
        self._discovery_cache_at = time.time()
        return found

    def _resolve_manifest(self, req: dict):
        """(manifest, None) or (None, error).

        A full manifest is signature-verified once and cached by
        job_id; an exact repeat of the cached dict skips the costly
        pure-Python Ed25519 verify, and later requests may reference
        it by ``manifest_ref`` alone. A tampered manifest (same
        job_id, different body) never matches the cached dict, so it
        is verified — and refused — in full."""
        if req.get("manifest") is not None:
            raw = req["manifest"]
            cached = self._manifests.get(raw.get("job_id"))
            if cached is not None and cached[0] == raw:
                return cached[1], None
            try:
                manifest = Manifest.from_dict(raw)
            except Exception:
                return None, "manifest not owner-signed/expired"
            if not manifest.valid(self.trusted_owner):
                return None, "manifest not owner-signed/expired"
            if len(self._manifests) >= 256 \
                    and manifest.job_id not in self._manifests:
                now = time.time()
                for job in [j for j, (_r, m)
                            in list(self._manifests.items())
                            if m.expires_at <= now]:
                    self._manifests.pop(job, None)
                if len(self._manifests) >= 256:
                    return None, "manifest cache full"
            self._manifests[manifest.job_id] = (raw, manifest)
            return manifest, None
        cached = self._manifests.get(req.get("manifest_ref"))
        if cached is None:
            return None, "manifest unknown"
        return cached[1], None

    def _handle(self, req: dict, client_address=None) -> dict:
        op = req.get("op")
        if op == "ping":
            return {"ok": True, "peer": self.identity.id,
                    "owner": self.trusted_owner, "epoch": self.owner_epoch}
        if op in ("gossip", "owner_cert"):
            switched = self.apply_certificate(req.get("owner_cert"))
            self._merge_announcements(
                req.get("announcements"),
                source_host=client_address[0] if client_address else None,
                bind_source=True)
            return {"ok": True, "peer": self.identity.id, "switched": switched,
                    "owner": self.trusted_owner, "epoch": self.owner_epoch,
                    "owner_cert": (self.trust.certificate.to_dict()
                                   if self.trust and self.trust.certificate
                                   else None),
                    "announcements":
                    [self.announcement().to_dict()]
                    + [a.to_dict() for a in
                       _rotated([a for a in self.known_peers.values()
                                 if a.peer != self.trusted_owner], 255)]}
        if op == "announce":
            return {"ok": True, "announcement": self.announcement().to_dict()}
        manifest, error = self._resolve_manifest(req)
        if manifest is None:
            if error != "manifest unknown":
                self.stats["rejected"] += 1
            # "manifest unknown" is distinct: the fetcher resends the
            # full manifest once and retries, it is not a rejection.
            return {"ok": False, "error": error}
        if not (manifest.owner == self.trusted_owner
                and time.time() < manifest.expires_at
                and manifest.max_bytes >= manifest.size):
            # Signature was verified when the manifest was cached;
            # recheck the cheap parts — owner still trusted, not
            # expired — on every single request.
            self.stats["rejected"] += 1
            return {"ok": False, "error": "manifest not owner-signed/expired"}
        idx = int(req["chunk_index"])
        if not (0 <= idx < len(manifest.chunk_sha256)):
            self.stats["rejected"] += 1
            return {"ok": False, "error": "chunk out of range"}
        if op == "put":
            # Authenticated ingest only: the putter must prove it is
            # a known announced user peer, signing this
            # exact placement. The offline owner signing key never
            # connects to put chunks. A manifest alone is not secret
            # and must not let strangers fill this peer's storage.
            putter = req.get("putter") or ""
            proof = {"op": "put", "job_id": manifest.job_id,
                     "chunk_index": idx, "peer": self.identity.id}
            if putter not in self.known_peers \
                    or not Identity.verify(putter, proof,
                                           req.get("putter_sig") or ""):
                self.stats["rejected"] += 1
                return {"ok": False, "error": "put not authenticated"}
            data = req.get("data_bin")
            if data is None:  # legacy base64 senders still accepted
                import base64
                data = base64.b64decode(req["data_b64"])
            if not self._ingest_bucket.take(len(data)):
                self.stats["rejected"] += 1
                return {"ok": False, "error": "ingest rate cap",
                        "retry_after_s":
                            self._ingest_bucket.retry_after(len(data))}
            if sha256_hex(data) != manifest.chunk_sha256[idx]:
                self.stats["rejected"] += 1
                return {"ok": False, "error": "chunk hash mismatch"}
            with self._serve_lock:
                key = (manifest.job_id, idx)
                old = self.store.get(key)
                delta = len(data) - (len(old) if old else 0)
                if self._store_bytes + delta > self.max_store_bytes:
                    # Evict expired jobs, then re-check once.
                    now = time.time()
                    expired = [j for j, (_raw, m)
                               in list(self._manifests.items())
                               if m.expires_at <= now]
                    for job in expired:
                        for k in [k for k in self.store if k[0] == job]:
                            self._store_bytes -= len(self.store.pop(k))
                        self._manifests.pop(job, None)
                    if self._store_bytes + delta > self.max_store_bytes:
                        self.stats["rejected"] += 1
                        return {"ok": False,
                                "error": "peer storage cap reached"}
                self.store[key] = data
                self._store_bytes += delta
            self.stats["put"] += 1
            return {"ok": True, "peer": self.identity.id}
        if op == "get":
            # Causal anti-self-serving: the receiver must prove it is
            # the distinct party named in the request by signing it.
            # An unauthenticated receiver field let a client serve
            # itself while claiming somebody else received the bytes
            # and farm serve-side DINO. Delivery to yourself still
            # works (one-user case) but earns exactly zero.
            receiver = req.get("receiver") or ""
            nonce = req.get("nonce") or ""
            proof = {"op": "get-request", "job_id": manifest.job_id,
                     "chunk_index": idx, "sender": self.identity.id,
                     "receiver": receiver, "nonce": nonce}
            if not (isinstance(receiver, str)
                    and re.fullmatch(r"[0-9a-f]{64}", receiver)
                    and 16 <= len(nonce) <= 128
                    and Identity.verify(receiver, proof,
                                        req.get("receiver_sig") or "")):
                self.stats["rejected"] += 1
                return {"ok": False, "error": "get not authenticated"}
            source_host = client_address[0] if client_address else ""
            source_ip = _ip_or_none(source_host)
            earning = (receiver != self.identity.id
                       and (self.allow_loopback_earning
                            or not (source_ip is not None
                                    and source_ip.is_loopback)))
            if not earning:
                with self._serve_lock:
                    self.stats["self_serve_credit_rejected"] += 1
            data = self.store.get((manifest.job_id, idx))
            if data is None:
                return {"ok": False, "error": "chunk not held"}
            # Pipelined fetchers hit this concurrently: cap check,
            # bucket take and accounting must be one atomic step or
            # parallel streams could overshoot the per-job byte cap.
            with self._serve_lock:
                served = self.served_bytes_by_job.get(manifest.job_id, 0)
                if served + len(data) > manifest.max_bytes:
                    self.stats["rejected"] += 1
                    return {"ok": False, "error": "job byte cap reached"}
                if not self.bucket.take(len(data)):
                    self.stats["rejected"] += 1
                    # The cap throttles; it must not fail the job. Tell
                    # the fetcher when to retry (matters most with one
                    # peer, where there is nobody else to fail over
                    # to) — queue-aware: retry_after alone is the time
                    # until ONE chunk refills, identical for every
                    # pipelined waiter, so they would all wake, one
                    # win, and the rest churn refused RPCs on this
                    # user's connection. Add one refill interval per
                    # waiter ahead in line.
                    now = time.monotonic()
                    self._cap_waiters = {
                        k: v for k, v in self._cap_waiters.items()
                        if now - v < 0.2}
                    self._cap_waiters.setdefault(
                        (manifest.job_id, idx), now)
                    ahead = sum(
                        1 for v in self._cap_waiters.values()
                        if v < self._cap_waiters[(manifest.job_id, idx)])
                    interval = (len(data) / self.bucket.rate
                                if self.bucket.rate > 0 else 0.0)
                    return {"ok": False, "error": "contribution rate cap",
                            "retry_after_s":
                                self.bucket.retry_after(len(data))
                                + ahead * interval}
                self._cap_waiters.pop((manifest.job_id, idx), None)
                # Reserve against the job cap now; stats are charged
                # by the handler only after the send succeeds, and
                # the reservation is refunded if it fails.
                self.served_bytes_by_job[manifest.job_id] = \
                    served + len(data)
            sender_proof = {"op": "get", "job_id": manifest.job_id,
                            "chunk_index": idx,
                            "sender": self.identity.id,
                            "receiver": req.get("receiver") or "",
                            "nonce": req.get("nonce") or "",
                            "bytes": len(data)}
            return {"ok": True, "peer": self.identity.id,
                    "sender_sig": self.identity.sign(sender_proof),
                    "_pending_charge": (manifest.job_id, len(data), earning),
                    "data_bin": data}
        self.stats["rejected"] += 1
        return {"ok": False, "error": "unknown op"}


def _rpc(address, req: dict, timeout: float = 5.0) -> dict:
    with socket.create_connection(address, timeout=timeout) as sock:
        sock.settimeout(timeout)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        _send(sock, req)
        return _recv(sock)


# ------------------------------------------------------ user peer pool

def publish_receipts_https(urls, receipts, timeout: float = 10.0) -> int:
    """Batch-publish receiver-signed segment receipts to the discovery
    Worker's public pool-stats aggregator. One request per batch of
    up to 100 receipts, never per segment and never on a timer
    heartbeat: the caller flushes at 50 receipts or 30 s of real
    transfer work. Best effort; returns stored count."""
    items = []
    for receipt in receipts or ():
        body = {k: receipt[k] for k in
                ("job_id", "chunk_index", "sender", "receiver",
                 "bytes", "nonce", "at")}
        items.append({"receipt_body": canonical(body).decode(),
                      "receipt_signature": receipt.get("signature", "")})
    stored = 0
    for base in urls or ():
        for i in range(0, len(items), 100):
            payload = json.dumps({"receipts": items[i:i + 100]}).encode()
            req = urllib.request.Request(
                str(base).rstrip("/") + "/v1/receipts", data=payload,
                headers={"Content-Type": "application/json"}, method="POST")
            try:
                opener = _discovery_opener()
                with opener.open(req, timeout=timeout) as resp:
                    data = json.loads(resp.read(65536) or b"{}")
                stored += int(data.get("stored_count") or 0)
            except Exception:
                pass
    return stored


@dataclass
class PeerPool:
    """A user's view of the peer pool: discover other
    users, fetch striped from them, verify, and account
    receipts. There is no publish path here and no owner identity:
    content enters through static bootstrap bundle (admin_publish.py uploads,
    users fetch), and a user then serves bytes they
    verified (PeerNode.store_verified)."""
    receiver: Identity
    peers: list = field(default_factory=list)      # list[(host, port)]
    ledger: ReceiptLedger = field(default_factory=ReceiptLedger)
    health: dict = field(default_factory=dict)     # address -> score 0..1
    started_at: float = field(default_factory=time.time)
    root_public: str | None = None
    pool_id: str = "gatorrent"
    certificate: OwnerCertificate | None = None
    # Bytes from the last fetch that were receipted (served by someone
    # other than the receiver). Self-served bytes are verified and
    # delivered but mint no credit — see fetch().
    last_fetch_receipted_bytes: int = 0
    # Aggregate transfer limiter shared with this client's serving
    # bucket: download + seeding connections stack against ONE
    # 5 Mbps total, never 5 Mbps each. Live-connection flow is
    # separate tiny presence accounting, not charged here.
    transfer_bucket: TokenBucket | None = None
    self_address: tuple | None = None
    allow_loopback_credit: bool = False  # drill harnesses only
    _stats_snapshot: tuple | None = field(default=None, repr=False)
    _peer_ids: dict = field(default_factory=dict, repr=False)
    discovery_urls: tuple = ()
    # Optional durable partial-fetch resume. Verified chunks are
    # persisted under this directory and re-verified against the
    # signed manifest on the next fetch; resumed bytes mint no new
    # receipt/credit. None keeps the old in-memory-only behaviour.
    resume_dir: str | None = None
    last_fetch_resumed_bytes: int = 0
    _receipt_queue: list = field(default_factory=list, repr=False)
    _receipt_queue_since: float = field(default=0.0, repr=False)
    _receipt_lock: object = field(default_factory=threading.Lock, repr=False)


    _resume_locks_guard = threading.Lock()
    _resume_locks: ClassVar[dict] = {}

    def _resume_paths(self, manifest: Manifest):
        if not self.resume_dir or manifest.size > 512 * 1024 * 1024:
            return None
        fingerprint = sha256_hex(canonical(manifest.to_dict()))
        stem = sha256_hex(
            f"{manifest.job_id}:{manifest.file_sha256}".encode())
        base = os.path.join(self.resume_dir, stem)
        return fingerprint, base + ".part", base + ".json"

    def _resume_lock(self, path: str):
        with PeerPool._resume_locks_guard:
            return PeerPool._resume_locks.setdefault(
                os.path.abspath(path), threading.Lock())

    def _load_resume(self, manifest: Manifest, out: bytearray,
                     done: list) -> int:
        paths = self._resume_paths(manifest)
        if not paths:
            return 0
        fingerprint, part_path, meta_path = paths
        resumed = 0
        with self._resume_lock(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                if (meta.get("version") != 1
                        or meta.get("fingerprint") != fingerprint
                        or meta.get("size") != manifest.size
                        or meta.get("chunk_sha256")
                        != list(manifest.chunk_sha256)
                        or not isinstance(meta.get("done"), list)
                        or len(meta["done"]) != len(done)
                        or os.path.getsize(part_path) != manifest.size):
                    return 0
                with open(part_path, "rb") as f:
                    for idx, was_done in enumerate(meta["done"]):
                        if was_done is not True:
                            continue
                        start = idx * CHUNK
                        length = min(CHUNK, manifest.size - start)
                        f.seek(start)
                        data = f.read(length)
                        # Never trust the bitmap alone: a torn or
                        # tampered partial file must not become data.
                        if (len(data) == length
                                and sha256_hex(data)
                                == manifest.chunk_sha256[idx]):
                            out[start:start + length] = data
                            done[idx] = True
                            resumed += length
            except Exception:
                return 0
        return resumed

    def _persist_resume_chunk(self, manifest: Manifest, idx: int,
                              data: bytes, done: list) -> None:
        paths = self._resume_paths(manifest)
        if not paths:
            return
        fingerprint, part_path, meta_path = paths
        with self._resume_lock(meta_path):
            try:
                os.makedirs(self.resume_dir, mode=0o700, exist_ok=True)
                try:
                    os.chmod(self.resume_dir, 0o700)
                except OSError:
                    pass
                flags = os.O_RDWR | os.O_CREAT
                fd = os.open(part_path, flags, 0o600)
                try:
                    if os.fstat(fd).st_size != manifest.size:
                        os.ftruncate(fd, manifest.size)
                    os.pwrite(fd, data, idx * CHUNK)
                    os.fsync(fd)
                finally:
                    os.close(fd)
                meta = {
                    "version": 1,
                    "fingerprint": fingerprint,
                    "job_id": manifest.job_id,
                    "size": manifest.size,
                    "chunk_sha256": list(manifest.chunk_sha256),
                    "done": [bool(x) for x in done],
                    "updated_at": time.time(),
                }
                tmp = meta_path + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                             0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(meta, f, separators=(",", ":"))
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, meta_path)
            except Exception:
                # Resume is an optimisation; a full disk or read-only
                # state dir must not turn a verified fetch into a
                # failure. The in-memory fetch continues honestly.
                pass

    def _clear_resume(self, manifest: Manifest) -> None:
        paths = self._resume_paths(manifest)
        if not paths:
            return
        _fingerprint, part_path, meta_path = paths
        with self._resume_lock(meta_path):
            for path in (part_path, meta_path, meta_path + ".tmp"):
                try:
                    os.unlink(path)
                except OSError:
                    pass

    def _queue_receipt_publish(self, receipt):
        if not self.discovery_urls:
            return
        with self._receipt_lock:
            if not self._receipt_queue:
                self._receipt_queue_since = time.time()
            self._receipt_queue.append(receipt)
            flush = (len(self._receipt_queue) >= 50 or
                     time.time() - self._receipt_queue_since >= 30)
            batch = self._receipt_queue if flush else []
            if flush:
                self._receipt_queue = []
        if batch:
            threading.Thread(target=publish_receipts_https,
                             args=(tuple(self.discovery_urls), batch),
                             daemon=True).start()

    def _peer_id(self, addr) -> str:
        if addr not in self._peer_ids:
            resp = _rpc(addr, {"op": "ping"})
            self._peer_ids[addr] = resp.get("peer") or ""
        return self._peer_ids[addr]

    def add_peer(self, address):
        if address not in self.peers and len(self.peers) < 4096:
            self.peers.append(address)
            self.health.setdefault(address, 1.0)

    def discover(self, seeds=()) -> list:
        """Find peers via rendezvous seeds + gossip with known peers.
        Announcements are signature-verified; stale-epoch peers (still
        on a pre-reset owner) are not added."""
        found = []
        cert = self.certificate.to_dict() if self.certificate else None
        epoch = self.certificate.epoch if self.certificate else 0
        def merge(ann_dicts, source_host=None, bind_source=False):
            owner_id = self.certificate.owner if self.certificate else None
            for d in list(ann_dicts or [])[:256]:
                try:
                    ann = PeerAnnouncement.from_dict(d)
                except Exception:
                    continue
                if (ann.peer != owner_id and ann.peer != self.receiver.id
                        and ann.valid(self.pool_id) and ann.owner_epoch >= epoch
                        and _announcement_host_allowed(ann.host,
                                                       source_host)
                        and not (bind_source and ann.host != source_host)):
                    self.add_peer(ann.address)
                    found.append(ann.address)
        for seed in seeds:
            try:
                resp = _rpc(tuple(seed), {"op": "list", "owner_cert": cert})
            except Exception:
                continue
            if resp.get("ok"):
                merge(resp.get("announcements"), source_host=seed[0])
        for addr in list(self.peers):
            try:
                resp = _rpc(addr, {"op": "gossip", "owner_cert": cert,
                                   "announcements": []})
            except Exception:
                continue
            if resp.get("ok"):
                merge(resp.get("announcements"), source_host=addr[0], bind_source=True)
        return sorted(set(found))

    _health_lock: threading.Lock = field(
        default_factory=threading.Lock, repr=False)

    def _ordered_peers(self):
        with self._health_lock:
            return sorted(self.peers,
                          key=lambda a: -self.health.get(a, 0.5))

    def _mark(self, address, ok: bool):
        with self._health_lock:
            score = self.health.get(address, 0.5)
            self.health[address] = (min(1.0, score + 0.1) if ok
                                    else max(0.0, score - 0.34))

    def _rpc_manifest(self, addr, req: dict, manifest: Manifest,
                      full_sent: set, lock: threading.Lock) -> dict:
        """RPC referencing the manifest by job_id once the peer is
        known to hold it; full manifest on first contact with a peer
        or if it answers "manifest unknown" (restarted, cache cold).
        This keeps export overhead O(file), not O(file^2)."""
        # Reference first: a peer holding the chunk already verified
        # and cached the manifest when it was published to them.
        resp = _rpc(addr, {**req, "manifest_ref": manifest.job_id})
        if resp.get("ok"):
            with lock:
                full_sent.add(addr)
            return resp
        if resp.get("error") != "manifest unknown":
            return resp
        resp = _rpc(addr, {**req, "manifest": manifest.to_dict()})
        if resp.get("ok"):
            with lock:
                full_sent.add(addr)
        return resp

    def fetch(self, manifest: Manifest, receiver: Identity | None = None,
              window: int = 8) -> bytes:
        """Fetch striped from the pool; every chunk hash-verified, every
        transfer receipted by the receiver. Dead/tampering peers are
        skipped and their health drops.

        Up to ``window`` chunks are in flight at once. A single
        sequential stream cannot fill even one user's 5 Mbps cap
        once real latency enters: one 64 KiB chunk per round trip
        (new TCP connection + request + response) at 100 ms RTT
        ceilings at ~4 Mbps before the cap is even reached, and
        less on worse links. Pipelining hides the round trip behind
        the rate bucket — the peer's cap still bounds the aggregate,
        so the user never contributes more than their slice; the
        window only stops latency wasting it."""
        receiver = receiver or self.receiver
        self.last_fetch_receipted_bytes = 0
        self.last_fetch_resumed_bytes = 0
        full_sent: set = set()
        lock = threading.Lock()
        # At most 3 get RPCs in flight per peer: enough to hide
        # ~150 ms of round-trip latency behind the 5 Mbps bucket
        # (3 x 64 KiB / 0.15 s > cap), without every window worker
        # polling the same peer's bucket and churning refusals.
        peer_gates: dict = {}
        # Preallocated output: workers write at their chunk offset.
        # The old list + b"".join + slice held 3 whole-file copies.
        out = bytearray(manifest.size)
        done = [False] * len(manifest.chunk_sha256)
        self.last_fetch_resumed_bytes = self._load_resume(
            manifest, out, done)

        def gate_for(addr):
            with lock:
                return peer_gates.setdefault(addr, threading.Semaphore(3))

        def fetch_chunk(idx: int, want: str) -> bytes:
            # A rate-capped peer is throttling, not failing: wait for
            # its bucket to refill and retry. With exactly one peer in
            # the pool there is no failover, so refusing here would
            # make a one-peer fetch fail on any file bigger
            # than one burst. Bounded so a dead cap cannot hang fetch.
            deadline = time.monotonic() + 300.0
            while True:
                retry_after = None
                # Rotate the starting peer by chunk index: every worker
                # used to herd onto peer #1's gate and block there
                # instead of spreading across the pool.
                ordered = self._ordered_peers()
                if ordered:
                    start = idx % len(ordered)
                    ordered = ordered[start:] + ordered[:start]
                expected = min(CHUNK, manifest.size - idx * CHUNK)
                for addr in ordered:
                    reserved = False
                    if (self.transfer_bucket is not None
                            and addr != self.self_address):
                        if not self.transfer_bucket.wait_take(
                                expected, timeout=max(
                                    0.0, deadline - time.monotonic())):
                            raise RuntimeError(
                                "aggregate transfer cap wait exceeded")
                        reserved = True
                    try:
                        sender_id = self._peer_id(addr)
                        with gate_for(addr):
                            nonce = uuid.uuid4().hex
                            req_proof = {"op": "get-request",
                                         "job_id": manifest.job_id,
                                         "chunk_index": idx,
                                         "sender": sender_id,
                                         "receiver": receiver.id,
                                         "nonce": nonce}
                            resp = self._rpc_manifest(
                                addr, {"op": "get", "chunk_index": idx,
                                       "receiver": receiver.id,
                                       "nonce": nonce,
                                       "receiver_sig":
                                           receiver.sign(req_proof)},
                                manifest, full_sent, lock)
                    except Exception:
                        if reserved:
                            self.transfer_bucket.refund(expected)
                        self._mark(addr, False)
                        continue
                    if not resp.get("ok"):
                        if reserved:
                            self.transfer_bucket.refund(expected)
                        if resp.get("error") == "contribution rate cap":
                            wait = float(resp.get("retry_after_s") or 0.1)
                            retry_after = (wait if retry_after is None
                                           else min(retry_after, wait))
                        else:
                            self._mark(addr, False)
                        continue
                    data = resp.get("data_bin")
                    if data is None:  # legacy base64 peer
                        import base64
                        data = base64.b64decode(resp["data_b64"])
                    if sha256_hex(data) != want:
                        self._mark(addr, False)  # tampered: no receipt
                        continue
                    sender_proof = {"op": "get",
                                    "job_id": manifest.job_id,
                                    "chunk_index": idx,
                                    "sender": resp.get("peer") or "",
                                    "receiver": receiver.id,
                                    "nonce": nonce,
                                    "bytes": len(data)}
                    if not Identity.verify(resp.get("peer") or "",
                                           sender_proof,
                                           resp.get("sender_sig") or ""):
                        self._mark(addr, False)  # unauthenticated sender
                        continue
                    _src_ip = _ip_or_none(addr[0]) if addr else None
                    if resp["peer"] == receiver.id or (
                            not self.allow_loopback_credit
                            and _src_ip is not None
                            and _src_ip.is_loopback):
                        # Self-serve / same-machine Sybil loop: the
                        # holder is the receiver itself, or another
                        # identity on this same machine (loopback).
                        # Deliver the verified bytes, but mint no
                        # receipt/credit: you cannot causally serve
                        # your own work to yourself and earn.
                        self._mark(addr, True)
                        return data
                    body = {"job_id": manifest.job_id, "chunk_index": idx,
                            "sender": resp["peer"], "receiver": receiver.id,
                            "bytes": len(data), "nonce": uuid.uuid4().hex,
                            "at": time.time()}
                    receipt = {**body, "signature": receiver.sign(body)}
                    # Duplicate/capped receipts earn nothing extra
                    # (anti-farm), but the hash-verified bytes are
                    # still delivered: credit rules must not break
                    # a legitimate re-fetch.
                    if self.ledger.accept(receipt, manifest):
                        with lock:
                            self.last_fetch_receipted_bytes += len(data)
                        self._queue_receipt_publish(receipt)
                    self._mark(addr, True)
                    return data
                if retry_after is None or time.monotonic() >= deadline:
                    raise RuntimeError(f"chunk {idx} unavailable from pool")
                # Peer retry_after is queue-aware (place in line
                # included); +1ms guard only, a larger pad would
                # throttle a single peer under its cap.
                time.sleep(min(retry_after + 0.001, 2.0))

        def store(idx, data):
            start = idx * CHUNK
            out[start:start + len(data)] = data
            done[idx] = True
            self._persist_resume_chunk(manifest, idx, data, done)

        missing = [(idx, want) for idx, want
                   in enumerate(manifest.chunk_sha256) if not done[idx]]
        workers = max(1, min(window, len(missing))) if missing else 1
        if workers == 1:
            for idx, want in missing:
                store(idx, fetch_chunk(idx, want))
        else:
            # Bounded submission window: a future per chunk up front
            # is 16,384 futures for 1 GiB before any work starts.
            from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
            with ThreadPoolExecutor(max_workers=workers) as pool:
                pending = {}
                idx_iter = iter(missing)
                for _ in range(workers * 2):
                    try:
                        idx, want = next(idx_iter)
                    except StopIteration:
                        break
                    pending[pool.submit(fetch_chunk, idx, want)] = idx
                try:
                    while pending:
                        finished, _ = wait(pending, return_when=FIRST_COMPLETED)
                        for future in finished:
                            idx = pending.pop(future)
                            store(idx, future.result())
                            try:
                                nidx, want = next(idx_iter)
                            except StopIteration:
                                continue
                            pending[pool.submit(fetch_chunk, nidx, want)] = nidx
                except BaseException:
                    for future in pending:
                        future.cancel()
                    raise
        assert all(done)
        data = bytes(out)
        if sha256_hex(data) != manifest.file_sha256:
            raise RuntimeError("reconstructed file hash mismatch")
        self._clear_resume(manifest)
        return data

    def stats(self) -> dict:
        """Website/economy stats — from receipts only, never self-report.
        Shape matches the economy-section block on the Gatorrent page."""
        now = time.time()
        elapsed = max(1.0, now - self.started_at)
        verified = self.ledger.verified_bytes()
        credit = self.ledger.credit_by_sender()
        traffic = self.ledger.traffic_by_sender()
        # Actual detected rate: verified receipt bytes since the last
        # stats snapshot, not the lifetime average and not a cap.
        if self._stats_snapshot is None:
            current_mbps = 0.0
            peer_rates = []
        else:
            prev_at, prev_verified, prev_traffic = self._stats_snapshot
            window = max(0.001, now - prev_at)
            current_mbps = round(max(0, verified - prev_verified) * 8
                                 / 1_000_000 / window, 4)
            # Rates measure traffic; credit_bytes_by_peer below is
            # the anti-farm-capped earning side. They differ on a
            # legitimate re-fetch, by design.
            peer_rates = sorted(
                (round(max(0, traffic.get(peer, 0)
                           - prev_traffic.get(peer, 0)) * 8
                       / 1_000_000 / window, 4)
                 for peer in set(traffic) | set(prev_traffic)),
                reverse=True)
        self._stats_snapshot = (now, verified, dict(traffic))
        # Parallel ping: serial was N x RTT, +2 s per dead peer,
        # blocking whoever called stats().
        def _ping(addr):
            try:
                return bool(_rpc(addr, {"op": "ping"}, timeout=2.0).get("ok"))
            except Exception:
                return False
        if len(self.peers) > 1:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=min(16, len(self.peers))) as pool:
                online = sum(pool.map(_ping, self.peers))
        else:
            online = sum(_ping(a) for a in self.peers)
        return {
            "pool_peers_online": online,
            "pool_peers_known": len(self.peers),
            "verified_bytes_served": verified,
            "verified_mbps_avg": round(verified * 8 / 1_000_000 / elapsed, 4),
            "receipts": len(self.ledger.receipts),
            "receipts_rejected": self.ledger.rejected,
            "credit_bytes_by_peer": credit,
            # Public-page detected rates (active clients + pool):
            "active_clients": online,
            "verified_mbps_current": current_mbps,
            "peer_rates_mbps": peer_rates,
            "cap_mbps_per_client": 5.0,
            "aggregate_cap_mbps": round(online * 5.0, 4),
            "siphon_percent": 2.0,
            "siphon_mbps_current": round(current_mbps * 0.02, 4),
            # keys the existing app UI already reads:
            "total_bandwidth_mbps": round(verified * 8 / 1_000_000 / elapsed, 4),
            "total_clients": online,
            "network_capacity_gbh": round(verified / elapsed * 3600 / 1e9, 4),
            "last_updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }


def demo() -> dict:
    """User pool drill: three user peers retain verified
    bytes (as if fetched from static bootstrap bundle), one dies, and another
    user still fetches byte-exact. No owner runtime is involved;
    the manifest signer here is a throwaway offline identity used
    only to sign, exactly as admin_publish.py signs locally."""
    signer = Identity()
    peers = [PeerNode(Identity(), trusted_owner=signer.id,
                      allow_loopback_earning=True).start()
             for _ in range(3)]
    try:
        payload = (b"Gatorrent pooled service: live pool first, "
                   b"users feed the pool. " * 6000)
        # Local signing only (admin_publish.make_manifest in real
        # publishing); constructed inline so the client module
        # carries no manifest-signing entry point.
        chunks = [payload[i:i + CHUNK]
                  for i in range(0, len(payload), CHUNK)]
        manifest = Manifest(
            job_id=uuid.uuid4().hex, name="demo.bin", size=len(payload),
            file_sha256=sha256_hex(payload),
            chunk_sha256=[sha256_hex(c) for c in chunks],
            owner=signer.id, expires_at=time.time() + 3600,
            max_bytes=len(payload) * 4)
        manifest.signature = signer.sign(manifest.body())
        for peer in peers:
            peer.store_verified(manifest, payload)
        peers[0].stop()                  # a user goes offline mid-flight
        pool = PeerPool(receiver=Identity(), allow_loopback_credit=True)
        for peer in peers[1:]:
            pool.add_peer(peer.address)
        fetched = pool.fetch(manifest)
        assert fetched == payload
        return {"bytes": len(payload),
                "chunks": len(manifest.chunk_sha256),
                "stats": pool.stats()}
    finally:
        for peer in peers:
            try:
                peer.stop()
            except Exception:
                pass



def discovery_request_budget(sessions_per_day: float = 1,
                             address_changes_per_day: float = 0,
                             on_demand_syncs_per_day: float = 0,
                             observed_reannounces_per_session: float = 1) -> dict:
    """Event-driven Worker request budget; no heartbeat term exists.

    Per session: one bootstrap sync, plus at most one observed-address
    re-announce. Address changes and explicit on-demand syncs are the
    only other Worker requests. Gossip after bootstrap is peer-to-peer
    and uses zero Worker requests."""
    per_session = 1 + observed_reannounces_per_session
    per_day = (sessions_per_day * per_session
               + address_changes_per_day + on_demand_syncs_per_day)
    return {"requests_per_session": per_session,
            "requests_per_user_day": per_day,
            "supported_users_at_100k_day": int(100000 // per_day) if per_day else None}

DISCOVERY_BOOTSTRAP_URL = (
    "https://garebear99.github.io/Gatorrent/discovery_bootstrap.json")
DISCOVERY_CACHE_SECONDS = 1800
DISCOVERY_RECORD_TTL_SECONDS = 172800

def validate_discovery_bootstrap(data) -> dict:
    """Validate the static GitHub Pages bootstrap document.

    Pages carries only public, non-secret routing/config: whether
    discovery is enabled, the Worker base URL, and cadence bounds.
    A hostile bootstrap can at worst point clients at a phone book
    that withholds peers; it cannot forge announcements or owner
    certificates, which clients verify against signed material."""
    if not isinstance(data, dict):
        raise ValueError("bootstrap must be a JSON object")
    if set(data) - {"schema", "enabled", "discovery_url", "bootstrap_url",
                    "cache_seconds", "announcement_ttl_seconds", "mode"}:
        raise ValueError("unknown bootstrap keys")
    if data.get("schema") != "gatorrent-discovery-bootstrap/1":
        raise ValueError("bad bootstrap schema")
    if data.get("mode", "event-driven") != "event-driven":
        raise ValueError("discovery mode must be event-driven")
    cache = data.get("cache_seconds", DISCOVERY_CACHE_SECONDS)
    ttl = data.get("announcement_ttl_seconds", DISCOVERY_RECORD_TTL_SECONDS)
    if not isinstance(cache, int) or not 300 <= cache <= 86400:
        raise ValueError("cache_seconds out of bounds")
    if not isinstance(ttl, int) or not 86400 <= ttl <= 7 * 86400:
        raise ValueError("announcement_ttl_seconds out of bounds")
    enabled = bool(data.get("enabled", False))
    url = data.get("discovery_url") or ""
    bootstrap_url = data.get("bootstrap_url") or ""
    if bootstrap_url:
        parsed = urllib.parse.urlparse(bootstrap_url)
        if (parsed.scheme != "https" or not parsed.hostname
                or _host_is_local(parsed.hostname)
                or parsed.username or parsed.password
                or parsed.query or parsed.fragment):
            raise ValueError("bootstrap_url must be a public HTTPS URL")
    if enabled:
        parsed = urllib.parse.urlparse(url)
        if (parsed.scheme != "https" or not parsed.hostname
                or _host_is_local(parsed.hostname)
                or parsed.username or parsed.password
                or parsed.query or parsed.fragment):
            raise ValueError("enabled bootstrap needs a public HTTPS URL")
    elif url:
        raise ValueError("disabled bootstrap must not carry a discovery URL")
    return {"schema": data["schema"], "enabled": enabled,
            "discovery_url": url.rstrip("/") if url else "",
            "bootstrap_url": bootstrap_url.rstrip("/") if bootstrap_url else "",
            "mode": "event-driven", "cache_seconds": cache,
            "announcement_ttl_seconds": ttl}

def fetch_discovery_bootstrap(url: str = DISCOVERY_BOOTSTRAP_URL,
                              timeout: float = 10.0) -> dict:
    req = urllib.request.Request(
        url, headers={"User-Agent": "Gatorrent-discovery/1"})
    with _discovery_opener().open(req, timeout=timeout) as resp:
        raw = resp.read(16385)
    if len(raw) > 16384:
        raise ValueError("bootstrap too large")
    return validate_discovery_bootstrap(json.loads(raw.decode()))


# ------------------------------------------------------------- trust config

_SECRET_KEYS = ("seed", "private", "secret", "password", "mnemonic")

def validate_trust_config(config: dict, allow_private_seeds: bool = False) -> dict:
    """Validate a shipped pool_trust.json before any client trusts it.

    Rejects secret material outright (a trust file must contain public
    keys only), a malformed root, a certificate not signed by that
    root, pool mismatch, and malformed rendezvous seeds. Returns a
    normalized copy with seeds as (host, port) tuples."""
    if not isinstance(config, dict):
        raise ValueError("pool_trust.json must be a JSON object")
    def scan(obj, where=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if str(k).lower() != "rendezvous_seeds" and any(
                        tok in str(k).lower() for tok in _SECRET_KEYS):
                    raise ValueError(f"secret-like key {where}{k} in trust config; "
                                     "never ship seed/private material")
                scan(v, where + str(k) + ".")
        elif isinstance(obj, list):
            for v in obj: scan(v, where)
    scan(config)
    unknown = set(config) - {"pool_id", "root_public", "certificate",
                             "rendezvous_seeds", "discovery_urls",
                             "bootstrap_urls"}
    if unknown:
        raise ValueError(f"unknown trust config keys: {sorted(unknown)}")
    root_public = config.get("root_public", "")
    pool_id = config.get("pool_id", "gatorrent")
    if not (isinstance(root_public, str) and len(root_public) == 64
            and all(c in "0123456789abcdef" for c in root_public.lower())):
        raise ValueError("root_public must be 64 hex chars")
    try:
        cert = OwnerCertificate.from_dict(config["certificate"])
    except Exception as e:
        raise ValueError(f"missing/malformed owner certificate: {e}")
    if not cert.valid(root_public, pool_id):
        raise ValueError("owner certificate is not signed by the pinned root "
                         "for this pool; refusing to trust it")
    seeds = []
    for entry in config.get("rendezvous_seeds", []):
        try:
            host, port = entry
            port = int(port)
        except Exception:
            raise ValueError(f"malformed rendezvous seed: {entry!r}")
        if not host or not (1 <= port <= 65535):
            raise ValueError(f"malformed rendezvous seed: {entry!r}")
        seed_ip = _ip_or_none(host)
        if seed_ip is not None and not seed_ip.is_global and not allow_private_seeds:
            raise ValueError("rendezvous seed must not be a private/"
                             "loopback address in a shipped trust file")
        seeds.append((str(host), port))
    discovery_urls = []
    raw_urls = config.get("discovery_urls", [])
    if not isinstance(raw_urls, list) or len(raw_urls) > 8:
        raise ValueError("discovery_urls must be a list of at most 8 URLs")
    for raw in raw_urls:
        if not isinstance(raw, str) or len(raw) > 300:
            raise ValueError(f"malformed discovery URL: {raw!r}")
        parsed = urllib.parse.urlparse(raw)
        host = parsed.hostname or ""
        local = host in ("localhost",) or _host_is_local(host)
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError(f"malformed discovery URL: {raw!r}")
        if parsed.scheme == "https" and host and not local:
            pass
        elif parsed.scheme == "http" and local and allow_private_seeds:
            pass  # local drill only; shipped clients require HTTPS
        else:
            raise ValueError("discovery URL must be public HTTPS "
                             "(HTTP only for an explicit local drill)")
        discovery_urls.append(raw.rstrip("/"))
    bootstrap_urls = []
    raw_bootstrap = config.get("bootstrap_urls", [])
    if not isinstance(raw_bootstrap, list) or len(raw_bootstrap) > 8:
        raise ValueError("bootstrap_urls must be a list of at most 8 URLs")
    for raw in raw_bootstrap:
        if not isinstance(raw, str) or len(raw) > 300:
            raise ValueError(f"malformed bootstrap URL: {raw!r}")
        parsed = urllib.parse.urlparse(raw)
        host = parsed.hostname or ""
        local = host in ("localhost",) or _host_is_local(host)
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError(f"malformed bootstrap URL: {raw!r}")
        if parsed.scheme == "https" and host and not local:
            pass
        elif parsed.scheme == "http" and local and allow_private_seeds:
            pass  # local drill only
        else:
            raise ValueError("bootstrap URL must be public HTTPS "
                             "(HTTP only for an explicit local drill)")
        bootstrap_urls.append(raw.rstrip("/"))
    return {"pool_id": pool_id, "root_public": root_public,
            "certificate": cert.to_dict(), "rendezvous_seeds": seeds,
            "discovery_urls": discovery_urls,
            "bootstrap_urls": bootstrap_urls}


def load_trust_config(path: str, allow_private_seeds: bool = False) -> dict:
    # allow_private_seeds is for local tests only; shipped clients use
    # the default, which rejects private/loopback rendezvous seeds.
    with open(path) as fh:
        return validate_trust_config(json.load(fh),
                                     allow_private_seeds=allow_private_seeds)




def peer_from_trust_config(identity: Identity, config: dict,
                           state_path: str | None = None,
                           auto_discover: bool = True,
                           interval: float = 60.0, **kw) -> PeerNode:
    """Start a client peer exactly as the shipped app should: pinned
    root, persisted epoch, announce + auto-discovery on. A reset
    certificate reaching it by server, seed, or user gossip forces
    it onto the new owner signing key with no user action."""
    peer = PeerNode(identity, root_public=config["root_public"],
                    pool_id=config.get("pool_id", "gatorrent"),
                    certificate=OwnerCertificate.from_dict(config["certificate"]),
                    state_path=state_path, **kw).start()
    seeds = [tuple(s) for s in config.get("rendezvous_seeds", [])]
    urls = list(config.get("discovery_urls", []))
    if seeds:
        peer.announce_to(seeds)
        peer.discover(seeds)
    if auto_discover and (seeds or urls):
        peer.start_auto_discovery(seeds, interval=interval,
                                  discovery_urls=urls)
    return peer



def cli(argv=None) -> int:
    """User commands only. There is deliberately no owner or
    admin command here: Gary never runs Gatorrent as the owner, and
    publishing/signing/reset live in the standalone admin_publish.py
    tool, which is not part of the client runtime."""
    import argparse
    ap = argparse.ArgumentParser(prog="pooled_server")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("demo", help="user pool drill (loopback)")
    p = sub.add_parser("verify-trust",
                       help="validate pool_trust.json (public keys only)")
    p.add_argument("--trust", required=True)
    p.add_argument("--allow-private-seeds", action="store_true",
                   help="local drill only: allow private/loopback seeds")
    p = sub.add_parser("bootstrap-fetch",
                       help="import a manifest from the static "
                            "bootstrap seed bundle, hash-verified "
                            "byte-exact (first-holder seed only; "
                            "the live pool is the service)")
    p.add_argument("--trust", required=True)
    p.add_argument("--allow-private-seeds", action="store_true",
                   help="local drill only: allow loopback bootstrap URL")
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--bootstrap-url", default="")
    p = sub.add_parser("rendezvous",
                       help="run an untrusted discovery seed (bootstrap phone book, "
                            "control plane only)")
    p.add_argument("--trust", required=True, help="pool_trust.json")
    p.add_argument("--allow-private-seeds", action="store_true",
                   help="local drill only: allow private/loopback seeds")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=0)
    args = ap.parse_args(argv)
    if args.cmd in (None, "demo"):
        print(json.dumps(demo(), indent=2))
        return 0
    if args.cmd == "verify-trust":
        config = load_trust_config(
            args.trust,
            allow_private_seeds=args.allow_private_seeds)
        cert = OwnerCertificate.from_dict(config["certificate"])
        print(json.dumps(
            {"ok": True, "pool_id": config["pool_id"],
             "root_public": config["root_public"],
             "owner_epoch": cert.epoch,
             "rendezvous_seeds": [list(x)
                                  for x in config["rendezvous_seeds"]]},
            indent=2))
        return 0
    if args.cmd == "bootstrap-fetch":
        from bootstrap_bundle import BootstrapBundle
        config = load_trust_config(
            args.trust,
            allow_private_seeds=args.allow_private_seeds)
        cert = OwnerCertificate.from_dict(config["certificate"])
        bootstrap_url = args.bootstrap_url or (
            config["bootstrap_urls"][0] if config["bootstrap_urls"] else "")
        if not bootstrap_url:
            print("refusing: no bootstrap URL (set bootstrap_urls in trust "
                  "or pass --bootstrap-url)")
            return 1
        client = BootstrapBundle(
            bootstrap_url,
            allow_loopback_http=args.allow_private_seeds)
        with open(args.manifest) as fh:
            manifest = Manifest.from_dict(json.load(fh))
        data, accounting = client.fetch(manifest, cert.owner)
        with open(args.out, "wb") as fh:
            fh.write(data)
        print(json.dumps({"fetched": manifest.name, "bytes": len(data),
                          "sha256": sha256_hex(data),
                          **accounting}, indent=2))
        return 0
    if args.cmd == "rendezvous":
        config = load_trust_config(
            args.trust,
            allow_private_seeds=args.allow_private_seeds)
        server = RendezvousServer(root_public=config["root_public"],
                                  pool_id=config.get("pool_id",
                                                     "gatorrent"),
                                  host=args.host, port=args.port).start()
        server._accept_cert(config["certificate"])
        print(f"rendezvous listening on {server.host}:{server.port} "
              "(control plane only, no file bytes)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            server.stop()
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(cli())
