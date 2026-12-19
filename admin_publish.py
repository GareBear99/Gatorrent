#!/usr/bin/env python3
"""Standalone offline admin publishing: signed static seed bundle.

Gary never runs Gatorrent as the owner. This tool is the entire
owner side, and it is not part of the client: ``Main.py`` and
``pool_client.py`` never import it, it
starts no Gatorrent client, peer node, listener, announcement, or
connection to any user, and it must be excluded from client
packages. It runs only on Gary's own machine, only when he chooses
to publish, and the root/owner seed material it reads never leaves
that machine.

There is no central pickup server. Users' live pooled connections
themselves form and stay up the service. Publishing only seeds the
first copy without the owner connecting to any user:

  1. Load the public trust file and check that the local owner seed
     matches the owner public key in the root-signed certificate.
  2. Split the file into 64 KiB chunks and sign the manifest
     locally (file hash, every chunk hash, expiry, served-byte cap).
  3. Export chunks, then the public owner certificate, then the
     signed manifest LAST into a plain static bundle directory
     (bootstrap_bundle.py layout), so a partially copied bundle is
     invisible rather than corrupt.
  4. Gary puts that directory on ordinary static hosting (for
     example a release asset) through his normal release channel.
     That host stores only public signed files and sees the IP
     address of clients importing the bundle; it is a seed copy,
     not the service, and holds no accounts, peer list, or credit.

The first holders import the bundle, retain the verified bytes,
and from then on the live pool serves the content peer-to-peer.
Gary's machine is not involved after export and does not need to
stay online. If no user is online and the static bundle is
unavailable, content is unavailable: that cold-start limit is
honest, and no central server hides it.

This tool makes no network connection at all. Bounds: the same
file/chunk/manifest size caps the bundle importer enforces.
See ADMIN_PUBLISH.md for the step-by-step procedure.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import uuid
from bootstrap_bundle import (MAX_BUNDLE_FILE_BYTES,
                              MAX_MANIFEST_BYTES, export_bundle,
                              export_certificate)
from pool_economy import make_slot_grant
from pooled_server import (CHUNK, Identity, Manifest, OwnerCertificate,
                           load_trust_config, sha256_hex)

# ------------------------------------------------------------ local material
# Seed files live only on Gary's machine. Nothing in this section is
# imported by, or shipped in, the client runtime.


def _save_seed(identity: Identity, path: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(identity.seed.hex() + "\n")


def load_seed(path: str) -> Identity:
    """Load a local seed file. The value is never logged or returned
    in any message; only the derived public identity is used."""
    with open(path) as fh:
        return Identity(bytes.fromhex(fh.read().strip()))



def make_owner_certificate(root: Identity, owner: Identity, epoch: int,
                           pool_id: str = "gatorrent",
                           kind: str = "initial",
                           ttl_seconds: float = 10 * 365 * 24 * 3600
                           ) -> OwnerCertificate:
    now = time.time()
    cert = OwnerCertificate(pool_id=pool_id, owner=owner.id,
                            epoch=int(epoch), kind=kind, issued_at=now,
                            expires_at=now + ttl_seconds)
    cert.signature = root.sign(cert.body())
    return cert


def reset_owner(root: Identity, new_owner: Identity, current_epoch: int,
                pool_id: str = "gatorrent") -> OwnerCertificate:
    """Owner key lost/compromised: the offline root signs a reset
    certificate at the next epoch naming a brand-new owner key. The
    lost key is not needed. Exporting the certificate into the
    static bundle (``export-cert``) plus discovery/gossip is how it
    reaches clients; no client, peer, or user is contacted."""
    return make_owner_certificate(root, new_owner, current_epoch + 1,
                                  pool_id=pool_id, kind="reset")


def init_admin(out_dir: str, pool_id: str = "gatorrent",
               rendezvous_seeds=()) -> dict:
    """One-time offline admin setup. Creates the root key, the first
    operational owner (signing) key, and pool_trust.json — the public
    file that ships inside clients with the root public key pinned.
    Both seed files stay on Gary's machine and are never shipped."""
    os.makedirs(out_dir, exist_ok=True)
    for name in ("root-seed.txt", "owner-seed.txt", "pool_trust.json"):
        if os.path.exists(os.path.join(out_dir, name)):
            raise FileExistsError(
                f"{name} already exists in {out_dir}; refusing to "
                "overwrite root/owner material. Use a fresh directory.")
    root, owner = Identity(), Identity()
    cert = make_owner_certificate(root, owner, epoch=1, pool_id=pool_id)
    _save_seed(root, os.path.join(out_dir, "root-seed.txt"))
    _save_seed(owner, os.path.join(out_dir, "owner-seed.txt"))
    config = {"pool_id": pool_id, "root_public": root.id,
              "certificate": cert.to_dict(),
              "rendezvous_seeds": [list(s) for s in rendezvous_seeds],
              "discovery_urls": [], "bootstrap_urls": []}
    with open(os.path.join(out_dir, "pool_trust.json"), "w") as fh:
        json.dump(config, fh, indent=2)
    return config



def make_manifest(signer: Identity, name: str, data: bytes,
                  ttl_seconds: float = 3600,
                  max_bytes: int | None = None):
    """Sign a job manifest locally. ``signer`` is the offline owner
    identity; signing is a local computation and opens no socket."""
    chunks = [data[i:i + CHUNK]
              for i in range(0, len(data), CHUNK)] or [b""]
    manifest = Manifest(
        job_id=uuid.uuid4().hex, name=name, size=len(data),
        file_sha256=sha256_hex(data),
        chunk_sha256=[sha256_hex(c) for c in chunks],
        owner=signer.id, expires_at=time.time() + ttl_seconds,
        max_bytes=max_bytes if max_bytes is not None else len(data) * 4)
    manifest.signature = signer.sign(manifest.body())
    return manifest, chunks


# ------------------------------------------------------- bundle export

class AdminPublishError(RuntimeError):
    pass


class BundlePublisher:
    """Offline export into one static seed-bundle directory.

    Opens no listener, announces nothing, and connects to nobody:
    publishing is local file writes only."""

    def __init__(self, bundle_dir: str):
        self.bundle_dir = os.path.abspath(bundle_dir)

    def publish_certificate(self, cert: OwnerCertificate) -> str:
        export_certificate(self.bundle_dir, cert)
        return os.path.join(self.bundle_dir, "owner-cert.json")

    def publish(self, signer: Identity, cert: OwnerCertificate,
                name: str, data: bytes,
                ttl_seconds: float = 7 * 86400,
                max_bytes: int | None = None) -> Manifest:
        """Sign locally; export chunks first, manifest last."""
        if signer.id != cert.owner:
            raise AdminPublishError(
                "owner seed does not match trust certificate owner")
        if len(data) > MAX_BUNDLE_FILE_BYTES:
            raise AdminPublishError("file exceeds bundle size bound")
        manifest, _chunks = make_manifest(
            signer, name, data, ttl_seconds=ttl_seconds,
            max_bytes=max_bytes if max_bytes is not None
            else max(len(data) * 16, len(data) + CHUNK))
        if len(json.dumps(manifest.to_dict()).encode()) \
                > MAX_MANIFEST_BYTES:
            raise AdminPublishError("manifest exceeds bundle size bound")
        export_bundle(self.bundle_dir, manifest, data, cert)
        return manifest


# ------------------------------------------------------------------- CLI

def cli(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="admin_publish",
        description="Offline admin publishing into a static "
                    "Gatorrent seed bundle. No central server; "
                    "starts no client, peer, listener, or user "
                    "connection, and makes no network connection.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init-admin",
                       help="one-time: create root+owner signing keys "
                            "and public pool_trust.json (offline)")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--pool-id", default="gatorrent")

    p = sub.add_parser("publish",
                       help="sign a file locally and export it into "
                            "a static seed bundle (chunks first, "
                            "manifest last)")
    p.add_argument("--trust", required=True)
    p.add_argument("--owner-seed", required=True,
                   help="local owner seed file; never leaves this machine")
    p.add_argument("--file", required=True)
    p.add_argument("--manifest-out", required=True)
    p.add_argument("--bundle-dir", required=True,
                   help="static seed-bundle directory to export into")
    p.add_argument("--ttl-seconds", type=float, default=7 * 86400)
    p.add_argument("--allow-private-seeds", action="store_true",
                   help="local drill only: trust file may carry "
                        "private/loopback rendezvous seeds")

    p = sub.add_parser("export-cert",
                       help="export a root-signed owner certificate "
                            "(public keys only) into the seed bundle")
    p.add_argument("--trust", required=True)
    p.add_argument("--certificate", required=True)
    p.add_argument("--bundle-dir", required=True)
    p.add_argument("--allow-private-seeds", action="store_true",
                   help="local drill only: trust file may carry "
                        "private/loopback rendezvous seeds")

    p = sub.add_parser("reset",
                       help="root-sign a forced reset to a NEW owner "
                            "signing key (offline; export the "
                            "certificate afterwards)")
    p.add_argument("--root-seed", required=True)
    p.add_argument("--current-epoch", type=int, required=True)
    p.add_argument("--pool-id", default="gatorrent")
    p.add_argument("--out-dir", required=True)

    p = sub.add_parser("sign-slot",
                       help="sign a runoff slot grant offline; "
                            "clients allocate it against pooled "
                            "extra runoff, owner contacts nobody")
    p.add_argument("--trust", required=True)
    p.add_argument("--owner-seed", required=True)
    p.add_argument("--job-id", required=True)
    p.add_argument("--capacity-mbps", type=float, required=True)
    p.add_argument("--duration-seconds", type=float, required=True)
    p.add_argument("--max-bytes", type=int, required=True)
    p.add_argument("--grant-out", required=True)
    p.add_argument("--allow-private-seeds", action="store_true")

    args = ap.parse_args(argv)
    try:
        if args.cmd == "init-admin":
            config = init_admin(args.out_dir, args.pool_id)
            print(json.dumps(config, indent=2))
            print("BACK UP root-seed.txt OFFLINE in more than one "
                  "place. Ship only pool_trust.json in the client. "
                  "Never ship either seed file, and never run the "
                  "client as the owner.")
            return 0
        if args.cmd == "reset":
            root = load_seed(args.root_seed)
            new_owner = Identity()
            cert = reset_owner(root, new_owner, args.current_epoch,
                               args.pool_id)
            os.makedirs(args.out_dir, exist_ok=True)
            seed_name = f"owner-seed-epoch{cert.epoch}.txt"
            for name in (seed_name, "reset-certificate.json"):
                if os.path.exists(os.path.join(args.out_dir, name)):
                    print(f"refusing to overwrite {name}; "
                          "move it aside first")
                    return 1
            _save_seed(new_owner, os.path.join(args.out_dir, seed_name))
            with open(os.path.join(args.out_dir,
                                   "reset-certificate.json"), "w") as fh:
                json.dump(cert.to_dict(), fh, indent=2)
            print(json.dumps(cert.to_dict(), indent=2))
            print(f"Next: export reset-certificate.json with "
                  f"admin_publish.py export-cert into the seed "
                  f"bundle, update pool_trust.json to epoch "
                  f"{cert.epoch}, and use {seed_name} for future "
                  "publishes. Clients adopt the higher epoch from "
                  "the bundle/discovery/gossip; no owner client or "
                  "user connection is involved.")
            return 0
        config = load_trust_config(
            args.trust,
            allow_private_seeds=bool(
                getattr(args, "allow_private_seeds", False)))
        publisher = BundlePublisher(getattr(args, "bundle_dir", ".") or ".")
        if args.cmd == "export-cert":
            with open(args.certificate) as fh:
                new_cert = OwnerCertificate.from_dict(json.load(fh))
            if not new_cert.valid(config["root_public"],
                                  config["pool_id"]):
                print("refusing: certificate not signed by pinned root")
                return 1
            path = publisher.publish_certificate(new_cert)
            print(json.dumps({"certificate_epoch": new_cert.epoch,
                              "exported": path}, indent=2))
            return 0
        cert = OwnerCertificate.from_dict(config["certificate"])
        signer = load_seed(args.owner_seed)
        if args.cmd == "sign-slot":
            if signer.id != cert.owner:
                print("refusing: owner seed does not match trust "
                      "certificate owner")
                return 1
            grant = make_slot_grant(
                signer, args.job_id, args.capacity_mbps,
                args.duration_seconds, args.max_bytes,
                epoch=cert.epoch)
            with open(args.grant_out, "w") as fh:
                json.dump(grant, fh, indent=2)
            print(json.dumps(
                {"slot_id": grant["slot_id"],
                 "job_id": grant["job_id"],
                 "capacity_mbps": grant["capacity_mbps"],
                 "next": "ship the grant with signed material "
                         "through the normal static channel; "
                         "linked clients allocate it against "
                         "extra pooled runoff"}, indent=2))
            return 0
        if signer.id != cert.owner:
            print("refusing: owner seed does not match trust "
                  "certificate owner")
            return 1
        if os.path.getsize(args.file) > MAX_BUNDLE_FILE_BYTES:
            print("refusing: file exceeds bundle size bound")
            return 1
        with open(args.file, "rb") as fh:
            data = fh.read()
        manifest = publisher.publish(
            signer, cert, os.path.basename(args.file), data,
            ttl_seconds=args.ttl_seconds)
        with open(args.manifest_out, "w") as fh:
            json.dump(manifest.to_dict(), fh, indent=2)
        print(json.dumps({"published": manifest.name,
                          "bytes": manifest.size,
                          "chunks": len(manifest.chunk_sha256),
                          "job_id": manifest.job_id,
                          "bundle_dir": publisher.bundle_dir,
                          "next": "put the bundle directory on "
                                  "static hosting via the normal "
                                  "release channel; the pool "
                                  "serves it from first holders"},
                         indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False,
                          "error": f"{type(exc).__name__}: {exc}"},
                         sort_keys=True), file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
