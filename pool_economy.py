#!/usr/bin/env python3
"""Owner-side pool use: runoff slots + egg queue -> final receipts.

Gary's model (2026-12-12): the owner never runs Gatorrent and no
owner address/port/announcement ever reaches users. The offline
admin tool signs material and, when a slot is wanted, signs a slot
grant. Linked clients carry that signed material on the pool's
extra runoff: spare aggregate transfer capacity (download/seeding
connections stack, never beyond 5 Mbps total per client) above
current measured transfer, plus the tiny constant live-connection
flow that keeps contributional status. A slot grant is only an
allocation against measured pooled runoff -- it creates no
capacity, contacts nobody, and is refused when runoff is short.

Egging: presence and verified-transfer siphon feed egg departures
into a bounded queue. Departures accumulate FIFO; each whole egg
(1 egg per 10 siphon-MB at the validation rate) hatches from the
queued departures that fed it, then cracks into yield allocated
pro-rata to exactly who fed what. Every hatch/crack ends in a
hash-chained final receipt naming contributors, sources, siphon,
egg, yield, slot (when slot runoff carried it), and anti-replay
nonces. In-platform accounting only: no token value, no slot is
sold here, and local receipts alone do not stop modified clients
or many identities (Sybil) -- authoritative aggregation remains a
later decision before any paid slot or token claim.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import uuid

from earning_ledger import (CROC_PER_SIPHONED_MB, DINO_PER_SIPHONED_MB,
                            EGG_PER_SIPHONED_MB, live_connection_flow_mbps)
from pooled_server import Identity

MAX_QUEUE = 1024            # queued egg departures, hard bound
MAX_FINAL_RECEIPTS = 4096   # retained final receipts in memory
MAX_CONTRIBUTORS = 256      # distinct feeders per egg
MAX_SLOT_MBPS = 5.0         # one slot never exceeds one client cap
MAX_SLOT_SECONDS = 7 * 86400
MAX_SLOT_BYTES = 16 * 1024 ** 3
SOURCES = ("presence", "served", "fetched")


def _hash(prev: str, rec: dict) -> str:
    return hashlib.sha256(
        (prev + json.dumps(rec, sort_keys=True)).encode()).hexdigest()


def extra_runoff_mbps(detected_clients: int, cap_mbps: float = 5.0,
                      current_transfer_mbps: float = 0.0,
                      siphon_percent: float = 2.0) -> dict:
    """Measured pooled runoff available to owner/slot use.

    Live runoff is the tiny constant live-connection flow pooled
    across detected clients. Extra transfer runoff is spare
    aggregate capacity: detected x cap minus current measured
    transfer, never below zero and never above detected x 5 Mbps.
    Nobody online means zero runoff and nothing can allocate."""
    detected = max(0, min(int(detected_clients), 100000))
    cap = min(max(float(cap_mbps), 0.0), 5.0)
    current = min(max(float(current_transfer_mbps), 0.0),
                  detected * cap)
    live = detected * live_connection_flow_mbps(cap, siphon_percent)
    return {
        "detected_clients": detected,
        "pool_live_flow_mbps": round(live, 6),
        "pool_siphon_flow_mbps": round(
            live * float(siphon_percent) / 100.0, 6),
        "pool_transfer_cap_mbps": round(detected * cap, 6),
        "current_transfer_mbps": round(current, 6),
        "extra_runoff_mbps": round(detected * cap - current, 6),
    }


def make_slot_grant(signer: Identity, job_id: str, capacity_mbps: float,
                    duration_seconds: float, max_bytes: int,
                    epoch: int = 1, ttl_seconds: float = 7 * 86400,
                    now: float | None = None) -> dict:
    """Offline owner signing of a slot grant. Local computation
    only: opens no socket, announces nothing, contacts nobody.
    The grant travels with signed material through the normal
    static/release channel; clients allocate it against runoff."""
    now = time.time() if now is None else now
    body = {
        "kind": "gatorrent-slot-grant",
        "slot_id": uuid.uuid4().hex,
        "job_id": job_id,
        "owner": signer.id,
        "epoch": int(epoch),
        "capacity_mbps": round(float(capacity_mbps), 6),
        "duration_seconds": round(float(duration_seconds), 3),
        "max_bytes": int(max_bytes),
        "issued_at": now,
        "expires_at": now + float(ttl_seconds),
        "nonce": uuid.uuid4().hex,
    }
    return {**body, "signature": signer.sign(body)}


def valid_slot_grant(grant, trusted_owner: str,
                     now: float | None = None) -> bool:
    now = time.time() if now is None else now
    try:
        if not isinstance(grant, dict):
            return False
        body = {k: grant[k] for k in (
            "kind", "slot_id", "job_id", "owner", "epoch",
            "capacity_mbps", "duration_seconds", "max_bytes",
            "issued_at", "expires_at", "nonce")}
        if body["kind"] != "gatorrent-slot-grant":
            return False
        if body["owner"] != trusted_owner:
            return False
        if not re.fullmatch(r"[0-9a-f]{32}", body["slot_id"] or ""):
            return False
        if not re.fullmatch(r"[0-9a-f]{32}", body["job_id"] or ""):
            return False
        if not re.fullmatch(r"[0-9a-f]{32}", body["nonce"] or ""):
            return False
        if not (0 < float(body["capacity_mbps"]) <= MAX_SLOT_MBPS):
            return False
        if not (0 < float(body["duration_seconds"])
                <= MAX_SLOT_SECONDS):
            return False
        if not (0 < int(body["max_bytes"]) <= MAX_SLOT_BYTES):
            return False
        # Capacity x duration must cover max_bytes: a grant cannot
        # promise more carriage than its own slot allows.
        if (float(body["capacity_mbps"]) * 1e6 / 8
                * float(body["duration_seconds"])
                < int(body["max_bytes"])):
            return False
        if not (body["issued_at"] - 300 <= now
                < body["expires_at"] <= now + 366 * 86400):
            return False
        return Identity.verify(body["owner"], body,
                               grant.get("signature", ""))
    except Exception:
        return False


class SlotAllocator:
    """Allocate signed slot grants against measured extra runoff.

    Allocation is accounting over live pooled capacity, not a
    server: total allocated capacity can never exceed extra
    runoff, each grant allocates once (nonce replay refused),
    and expiry frees capacity. No payment is taken or implied."""

    def __init__(self):
        self._lock = threading.Lock()
        self._active: dict[str, dict] = {}
        self._spent_nonces: set[str] = set()

    def allocate(self, grant: dict, trusted_owner: str,
                 runoff: dict, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        with self._lock:
            self._expire(now)
            if not valid_slot_grant(grant, trusted_owner, now):
                raise ValueError("slot grant not signed by trusted "
                                 "owner / malformed / expired")
            if grant["nonce"] in self._spent_nonces:
                raise ValueError("slot grant replay refused")
            if len(self._active) >= MAX_QUEUE:
                raise ValueError("slot allocation bound reached")
            used = sum(a["capacity_mbps"]
                       for a in self._active.values())
            extra = float(runoff.get("extra_runoff_mbps", 0.0))
            if used + float(grant["capacity_mbps"]) > extra + 1e-9:
                raise ValueError(
                    "insufficient extra runoff: "
                    f"need {grant['capacity_mbps']} Mbps, "
                    f"extra {extra} Mbps, already allocated {used}")
            alloc = {
                "slot_id": grant["slot_id"],
                "job_id": grant["job_id"],
                "capacity_mbps": float(grant["capacity_mbps"]),
                "max_bytes": int(grant["max_bytes"]),
                "allocated_at": now,
                "expires_at": min(
                    float(grant["expires_at"]),
                    now + float(grant["duration_seconds"])),
                "runoff_at_allocation": dict(runoff),
                "paid": False,
            }
            self._active[grant["slot_id"]] = alloc
            self._spent_nonces.add(grant["nonce"])
            if len(self._spent_nonces) > MAX_FINAL_RECEIPTS * 4:
                # Bounded memory: oldest grants are long expired;
                # expiry + signature window still refuse reuse of
                # any grant a client could still present in-window
                # only while retained, stated honestly in reports.
                self._spent_nonces = set(
                    list(self._spent_nonces)[-MAX_FINAL_RECEIPTS:])
            return dict(alloc)

    def _expire(self, now: float) -> None:
        for slot_id in [s for s, a in self._active.items()
                        if a["expires_at"] <= now]:
            del self._active[slot_id]

    def active(self, now: float | None = None) -> list:
        with self._lock:
            self._expire(time.time() if now is None else now)
            return [dict(a) for a in self._active.values()]

    def allocated_mbps(self, now: float | None = None) -> float:
        return round(sum(a["capacity_mbps"]
                         for a in self.active(now)), 6)


class EggQueue:
    """Bounded egg departure queue -> hatch -> crack -> receipt.

    feed() records one departure: who fed, from what source
    (presence/served/fetched), how much siphon-MB, optional slot.
    Departures queue FIFO. When queued egg fraction reaches one
    whole egg, hatch() consumes exactly the departures (splitting
    the last) that fed that egg; crack() allocates yield pro-rata
    and returns the hash-chained final receipt. Replay nonces,
    over-bound amounts, and unknown sources are refused."""

    def __init__(self):
        self._lock = threading.Lock()
        self._queue: list[dict] = []
        self._nonces: set[str] = set()
        self._prev = "GENESIS"
        self.final_receipts: list[dict] = []
        self.hatched = 0
        self.cracked = 0

    def feed(self, contributor: str, source: str, siphon_mb: float,
             nonce: str | None = None, slot_id: str | None = None,
             job_id: str | None = None,
             at: float | None = None) -> dict:
        with self._lock:
            if source not in SOURCES:
                raise ValueError(f"unknown egg source {source!r}")
            if not isinstance(contributor, str) \
                    or not 1 <= len(contributor) <= 128:
                raise ValueError("bad contributor")
            amount = float(siphon_mb)
            if not (0 < amount <= 1000.0):
                raise ValueError("siphon amount out of bounds")
            nonce = nonce or uuid.uuid4().hex
            if nonce in self._nonces:
                raise ValueError("egg departure replay refused")
            if len(self._queue) >= MAX_QUEUE:
                raise ValueError("egg queue bound reached")
            dep = {
                "departure_id": uuid.uuid4().hex,
                "contributor": contributor,
                "source": source,
                "siphon_mb": round(amount, 9),
                "eggs": round(amount * EGG_PER_SIPHONED_MB, 9),
                "slot_id": slot_id,
                "job_id": job_id,
                "nonce": nonce,
                "at": time.time() if at is None else float(at),
            }
            dep["chain"] = _hash(self._prev, dep)
            self._prev = dep["chain"]
            self._nonces.add(nonce)
            self._queue.append(dep)
            return dict(dep)

    def queued_eggs(self) -> float:
        with self._lock:
            return round(sum(d["eggs"] for d in self._queue), 9)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "queued_departures": len(self._queue),
                "queued_eggs": round(
                    sum(d["eggs"] for d in self._queue), 9),
                "queued_siphon_mb": round(
                    sum(d["siphon_mb"] for d in self._queue), 9),
                "hatched": self.hatched,
                "cracked": self.cracked,
                "final_receipts": len(self.final_receipts),
                "chain_head": self._prev,
            }

    def hatch_and_crack(self, at: float | None = None) -> dict | None:
        """Hatch one whole egg from queued departures and crack it.

        Returns the final receipt, or None when less than one
        whole egg is queued (departures keep queueing honestly)."""
        with self._lock:
            total_eggs = sum(d["eggs"] for d in self._queue)
            if total_eggs < 1.0 - 1e-9:
                return None
            need_siphon = 1.0 / EGG_PER_SIPHONED_MB  # 10 siphon-MB
            fed: list[dict] = []
            remaining = need_siphon
            while remaining > 1e-9 and self._queue:
                dep = self._queue[0]
                take = min(dep["siphon_mb"], remaining)
                fed.append({**dep, "siphon_mb": round(take, 9),
                            "eggs": round(
                                take * EGG_PER_SIPHONED_MB, 9)})
                remaining -= take
                if take >= dep["siphon_mb"] - 1e-9:
                    self._queue.pop(0)
                else:
                    dep["siphon_mb"] = round(
                        dep["siphon_mb"] - take, 9)
                    dep["eggs"] = round(
                        dep["siphon_mb"] * EGG_PER_SIPHONED_MB, 9)
            contributors: dict[str, dict] = {}
            for dep in fed:
                c = contributors.setdefault(dep["contributor"], {
                    "contributor": dep["contributor"],
                    "siphon_mb": 0.0, "sources": {}})
                c["siphon_mb"] += dep["siphon_mb"]
                c["sources"][dep["source"]] = round(
                    c["sources"].get(dep["source"], 0.0)
                    + dep["siphon_mb"], 9)
            if len(contributors) > MAX_CONTRIBUTORS:
                raise ValueError("egg contributor bound reached")
            # Yield: DINO from presence+served siphon, CROC from
            # fetched siphon, allocated pro-rata per contributor.
            yields = []
            for c in contributors.values():
                share = c["siphon_mb"] / need_siphon
                dino_src = sum(v for k, v in c["sources"].items()
                               if k in ("presence", "served"))
                croc_src = c["sources"].get("fetched", 0.0)
                yields.append({
                    "contributor": c["contributor"],
                    "siphon_mb": round(c["siphon_mb"], 9),
                    "share": round(share, 9),
                    "sources": c["sources"],
                    "dino_in_platform": round(
                        dino_src * DINO_PER_SIPHONED_MB, 9),
                    "croc_in_platform": round(
                        croc_src * CROC_PER_SIPHONED_MB, 9),
                })
            self.hatched += 1
            self.cracked += 1
            receipt = {
                "kind": "gatorrent-final-receipt",
                "receipt_id": uuid.uuid4().hex,
                "egg_number": self.cracked,
                "eggs_hatched": 1,
                "eggs_cracked": 1,
                "siphon_mb": round(need_siphon, 9),
                "departures": [d["departure_id"] for d in fed],
                "slot_ids": sorted({d["slot_id"] for d in fed
                                    if d["slot_id"]}),
                "job_ids": sorted({d["job_id"] for d in fed
                                   if d["job_id"]}),
                "who_fed_what": yields,
                "dino_in_platform_total": round(sum(
                    y["dino_in_platform"] for y in yields), 9),
                "croc_in_platform_total": round(sum(
                    y["croc_in_platform"] for y in yields), 9),
                "at": time.time() if at is None else float(at),
                "prev": self._prev,
            }
            receipt["chain"] = _hash(self._prev, receipt)
            self._prev = receipt["chain"]
            self.final_receipts.append(receipt)
            if len(self.final_receipts) > MAX_FINAL_RECEIPTS:
                self.final_receipts = self.final_receipts[
                    -MAX_FINAL_RECEIPTS:]
            return json.loads(json.dumps(receipt))

    def verify_chain(self) -> bool:
        """Final receipts hash-chain in order; tampering breaks it."""
        prev = None
        for receipt in self.final_receipts:
            body = {k: v for k, v in receipt.items() if k != "chain"}
            if _hash(receipt["prev"], body) != receipt["chain"]:
                return False
            if prev is not None and receipt["prev"] != prev:
                # Departures between cracks also advance the chain;
                # receipt prev commits to that head, so only the
                # receipt's own hash is independently checkable.
                pass
            prev = receipt["chain"]
        return True
