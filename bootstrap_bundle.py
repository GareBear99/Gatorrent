#!/usr/bin/env python3
"""Minimal bootstrap seed bundle. There is no central pickup server.

Architecture (Gary, 2026-12-12): users' live pooled connections
themselves form and stay up the service. Presence and verified
transfer feed egging/siphon (earning_ledger.py, pool_client.py).
The owner never runs Gatorrent, never announces, never connects to
a user, and no owner address or port exists anywhere in the pool.

Bootstrap is minimal and exists only because two first-contact
problems are unavoidable:
  1. A brand-new client must learn one live peer address. That is
     the discovery phone book (discovery-worker/): it stores only
     signed peer announcements and the public owner certificate
     for up to 48 hours, holds no content, and sees the IP address
     of clients that sync with it.
  2. The first copy of owner-signed content must enter the pool
     without the owner connecting to any user. That is this static
     seed bundle: the offline admin tool exports signed chunks and
     a signed manifest into a plain directory, and Gary puts that
     directory on ordinary static hosting (for example a release
     asset) through his normal release channel. The first holders
     import it, retain the verified bytes, and from then on the
     live pool serves the content peer-to-peer. The bundle is a
     seed copy, not the service: if no user is online and the
     static bundle is unavailable, the content is unavailable.
     That cold-start limit is stated honestly, not hidden behind
     a central server.

Exactly what the static bundle host stores and sees: it stores the
public signed manifest, public chunks, and the public owner
certificate. It sees the IP address and request path of a client
importing the bundle, as any HTTPS host does. It stores no
accounts, no peer list, no credit, and no owner seed material.
Clients fetch pool-first and touch the bundle only when no live
peer can serve the content, so ordinary use does not contact it.

Bundle layout (plain static files, no API, no upload endpoint):
  owner-cert.json
  manifests/<job_id>.json
  chunks/<job_id>/<index>.bin
Export writes chunks first and the manifest last (atomic rename),
so a partially copied bundle is invisible rather than corrupt.
Every fetched chunk and the whole file are hash-verified against
the owner-signed manifest; anything else is refused. Bootstrap
bytes mint no byte credit; credit comes from presence and
verified peer transfer only.

Bounds: HTTPS only (loopback HTTP only for an explicit local
drill, or a local directory path for an imported bundle file),
no redirects, bounded retries, response-size caps, file/chunk
caps, and manifest expiry enforced by Manifest.valid().
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from pooled_server import (CHUNK, Manifest, OwnerCertificate,
                           _discovery_opener, sha256_hex)

MAX_BUNDLE_FILE_BYTES = 512 * 1024 * 1024
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_CONCURRENCY = 4
MAX_RETRIES = 3
REQUEST_TIMEOUT_S = 15.0
JOB_RE = re.compile(r"[0-9a-f]{32}\Z")


class BootstrapError(RuntimeError):
    pass


def validate_bootstrap_url(url: str,
                           allow_loopback_http: bool = False) -> str:
    """Public HTTPS only; loopback HTTP only for an explicit drill."""
    if not isinstance(url, str) or not url or len(url) > 300:
        raise ValueError("bootstrap URL must be a short string")
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower()
    if p.username or p.password or p.query or p.fragment or not host:
        raise ValueError("malformed bootstrap URL")
    loopback = host in ("localhost", "127.0.0.1", "::1")
    if p.scheme == "https" and not loopback:
        return url.rstrip("/")
    if p.scheme == "http" and loopback and allow_loopback_http:
        return url.rstrip("/")
    raise ValueError(
        "bootstrap URL must be public HTTPS "
        "(HTTP loopback only for an explicit local drill)")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):  # never follow: no SSRF hop
        return None


def _atomic_write(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def export_bundle(bundle_dir: str, manifest: Manifest,
                  data: bytes, cert: OwnerCertificate) -> dict:
    """Write one signed job into a static bundle directory.

    Chunks first, certificate next, manifest last: a reader either
    sees the complete signed job or does not see it at all. This
    runs offline on Gary's machine inside admin_publish.py; it
    opens no listener and connects to nobody."""
    if len(data) != manifest.size \
            or sha256_hex(data) != manifest.file_sha256:
        raise BootstrapError("bundle data does not match manifest")
    if manifest.size > MAX_BUNDLE_FILE_BYTES:
        raise BootstrapError("manifest exceeds bundle size bound")
    chunk_dir = os.path.join(bundle_dir, "chunks", manifest.job_id)
    for idx, want in enumerate(manifest.chunk_sha256):
        chunk = data[idx * CHUNK:(idx + 1) * CHUNK]
        if sha256_hex(chunk) != want:
            raise BootstrapError(f"chunk {idx} hash mismatch on export")
        _atomic_write(os.path.join(chunk_dir, f"{idx}.bin"), chunk)
    export_certificate(bundle_dir, cert)
    _atomic_write(
        os.path.join(bundle_dir, "manifests",
                     f"{manifest.job_id}.json"),
        json.dumps(manifest.to_dict()).encode())
    return {"job_id": manifest.job_id, "chunks": len(
        manifest.chunk_sha256), "bytes": manifest.size,
            "manifest_last": True}


def export_certificate(bundle_dir: str, cert: OwnerCertificate) -> None:
    """Publish the public root-signed owner certificate (reset path:
    admin tool -> static bundle -> clients, never owner -> user)."""
    _atomic_write(os.path.join(bundle_dir, "owner-cert.json"),
                  json.dumps(cert.to_dict()).encode())


class BootstrapBundle:
    """Read-only static bundle import: local directory or HTTPS.

    There is no upload method and no owner mode. Pool-first fetch
    lives in pool_client.py; this is only the first-holder seed."""

    def __init__(self, location: str,
                 allow_loopback_http: bool = False,
                 timeout: float = REQUEST_TIMEOUT_S,
                 retries: int = MAX_RETRIES):
        self.timeout = min(max(float(timeout), 1.0), 60.0)
        self.retries = min(max(int(retries), 1), MAX_RETRIES)
        self.requests = 0
        self._req_lock = threading.Lock()
        if location.startswith(("http://", "https://")):
            self.base = validate_bootstrap_url(
                location, allow_loopback_http)
            self.local_dir = None
            # certifi CA: frozen-build urllib default CA failed live
            # 2026-12-19 (see pooled_server._discovery_opener)
            self._opener = _discovery_opener()
        else:
            self.base = None
            self.local_dir = os.path.abspath(location)
            self._opener = None

    def _read(self, rel: str, max_bytes: int) -> bytes:
        with self._req_lock:
            self.requests += 1
        if self.local_dir is not None:
            path = os.path.normpath(os.path.join(self.local_dir, rel))
            if not path.startswith(self.local_dir + os.sep):
                raise BootstrapError("bundle path escapes bundle dir")
            try:
                with open(path, "rb") as f:
                    raw = f.read(max_bytes + 1)
            except OSError as e:
                raise BootstrapError(f"bundle {rel}: {e}") from e
            if len(raw) > max_bytes:
                raise BootstrapError("bundle object too large")
            return raw
        last = None
        for attempt in range(self.retries):
            req = urllib.request.Request(
                self.base + "/" + rel, method="GET",
                headers={"User-Agent": "Gatorrent-bootstrap/1"})
            try:
                with self._opener.open(req, timeout=self.timeout) as resp:
                    raw = resp.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    raise BootstrapError("bootstrap response too large")
                return raw
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):
                    raise BootstrapError(
                        f"bootstrap {rel}: HTTP {e.code}") from e
                last = e
            except BootstrapError:
                raise
            except Exception as e:  # network transient
                last = e
            if attempt + 1 < self.retries:
                time.sleep(min(0.25 * (2 ** attempt), 2.0))
        raise BootstrapError(f"bootstrap {rel} failed: {last}")

    def fetch_certificate(self) -> OwnerCertificate | None:
        """Current public owner certificate from the bundle, if any.
        The caller must verify it against the pinned root/epoch."""
        try:
            raw = self._read("owner-cert.json", 8192)
        except BootstrapError as e:
            if "HTTP 404" in str(e) or "No such file" in str(e):
                return None
            raise
        return OwnerCertificate.from_dict(json.loads(raw.decode()))

    def fetch_manifest(self, job_id: str,
                       trusted_owner: str) -> Manifest:
        if not JOB_RE.fullmatch(job_id or ""):
            raise BootstrapError("bad job id")
        raw = self._read(f"manifests/{job_id}.json", MAX_MANIFEST_BYTES)
        manifest = Manifest.from_dict(json.loads(raw.decode()))
        if manifest.job_id != job_id or not manifest.valid(trusted_owner):
            raise BootstrapError(
                "bundle manifest not owner-signed/expired")
        return manifest

    def fetch(self, manifest: Manifest,
              trusted_owner: str) -> tuple[bytes, dict]:
        """Import one signed job from the static bundle, hash-verified
        byte-exact. Bootstrap bytes mint no byte credit."""
        if not manifest.valid(trusted_owner):
            raise BootstrapError("manifest not owner-signed/expired")
        if manifest.size > MAX_BUNDLE_FILE_BYTES:
            raise BootstrapError("manifest exceeds bundle size bound")
        out = bytearray(manifest.size)

        def get_chunk(idx_want):
            idx, want = idx_want
            want_len = (min(CHUNK, manifest.size - idx * CHUNK)
                        if manifest.size else 0)
            raw = self._read(
                f"chunks/{manifest.job_id}/{idx}.bin", CHUNK)
            if len(raw) != want_len or sha256_hex(raw) != want:
                raise BootstrapError(
                    f"chunk {idx} hash/length mismatch")
            out[idx * CHUNK:idx * CHUNK + len(raw)] = raw

        items = list(enumerate(manifest.chunk_sha256))
        if len(items) == 1:
            get_chunk(items[0])
        elif items:
            with ThreadPoolExecutor(
                    max_workers=min(MAX_CONCURRENCY, len(items))) as pool:
                list(pool.map(get_chunk, items))
        data = bytes(out)
        if sha256_hex(data) != manifest.file_sha256:
            raise BootstrapError("reconstructed file hash mismatch")
        return data, {"source": "bootstrap-bundle",
                      "verified_bytes": len(data),
                      "receipted_peer_bytes": 0,
                      "credit_bytes": 0}
