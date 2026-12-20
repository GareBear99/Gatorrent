#!/usr/bin/env python3
"""In-platform earning ledger: presence + verified bytes -> siphon.

Exact model (Gary, 2026-12-12): egging/siphon feeds from live
connection presence itself, even with one user online and no
downloads, because pooled runoff from whoever is online keeps the
server up. Download/seed verified bytes add more on top.

Presence credit is bounded, time-based, and anti-farm:
  * Full rate is PRESENCE_SIPHON_MB_PER_HOUR (1.0 siphon-MB/hour)
    at the default 5 Mbps cap and 2% siphon, scaled linearly by
    the user's actual cap and siphon percentage, so lowering the
    Settings cap lowers presence credit and stopping pool feeding
    stops it entirely.
  * Diminishing daily tiers per identity: first credited hour of
    a UTC day at 100%, hours 1-4 at 50%, hours 4-8 at 25%, and
    zero after 8 credited hours in a day. Idle presence beyond
    the cap earns nothing. Maximum presence siphon is therefore
    3.5 siphon-MB/day at default settings.
  * One identity, one accrual stream: the client accrues from a
    monotonic clock under a lock, caps each checkpoint interval,
    and this ledger rejects presence claims above the rate bound
    or the daily cap, and replayed nonces.
  * Presence siphon-MB earns eggs and DINO at the same proposed
    validation rates as served-byte siphon-MB. CROC remains
    fetched-verified-bytes only. These are in-platform accounting
    rates only; no token value is stated or implied, and local
    presence accrual alone is not proof for any future token
    claim, which would require server-verified presence
    (fresh signed announcement, observed address, challenge).

Verified-byte credit is unchanged: 2% siphon of verified served /
peer-fetched bytes, eggs/DINO/CROC at the rates below.
Bootstrap-bundle bytes mint no byte credit.

Standalone (stdlib only), hash-chained JSONL. Records raw amounts
so rates can be decided after the validation period without
re-measuring. No crypto, no minting.

Compaction (2026-12-12 bounds pass): once the file passes
COMPACT_AFTER_RECORDS records or COMPACT_AFTER_BYTES bytes it is
rewritten as one hash-chained snapshot record carrying the exact
balances and the SHA-256 of every spent nonce (replay protection is
preserved; raw nonces are not retained), followed by new records.
The snapshot commits to the pre-compaction chain head, so tampering
with balances or the nonce set breaks the chain exactly as before.
Disk therefore grows with distinct peers + spent nonces at ~67
bytes/nonce instead of a full record per credit event, and load
streams line by line instead of holding the whole file in RAM.
"""
import hashlib, json, os, threading, time

SIPHON_PERCENT = 2.0
CAP_MBPS = 5.0
# Proposed validation-period rates (Gary decides final after data):
DINO_PER_SIPHONED_MB = 0.001
CROC_PER_SIPHONED_MB = 0.01   # CROC supply is 10x DINO
EGG_PER_SIPHONED_MB = 0.1     # 1 egg per 10 MB siphoned
# Presence runoff (proposed validation rate, Gary decides final):
PRESENCE_SIPHON_MB_PER_HOUR = 1.0   # full-rate presence credit
# Gary correction 2026-12-12: constant presence flow is ONLY the
# tiny live-connection amount, never the 5 Mbps transfer cap.
# 0.111111 Mbps x 2% siphon x 3600 s / 8 = 1.0 siphon-MB/hour,
# so egging amounts are unchanged; 5 Mbps caps transfer only.
LIVE_CONNECTION_FLOW_MBPS = (
    PRESENCE_SIPHON_MB_PER_HOUR * 8.0
    / (3600.0 * SIPHON_PERCENT / 100.0))  # 0.111111 Mbps/client
PRESENCE_TIERS = ((3600.0, 1.0), (4 * 3600.0, 0.5), (8 * 3600.0, 0.25))
PRESENCE_DAY_CAP_SECONDS = 8 * 3600.0
PRESENCE_DAY_CAP_SIPHON_MB = 3.5    # at default cap/siphon
MAX_PRESENCE_RECORD_SECONDS = 3600.0


def live_connection_flow_mbps(cap_mbps=CAP_MBPS,
                              siphon_percent=SIPHON_PERCENT):
    """Tiny constant live-connection flow per linked client.

    Distinct from transfer flow: download/seed serving may use up
    to cap_mbps (5 Mbps default), but presence/pool flow is only
    this live-connection amount (0.111111 Mbps at defaults).
    Settings cap/siphon scale it with presence credit."""
    try:
        cap=float(cap_mbps); siphon=float(siphon_percent)
    except (TypeError,ValueError):
        return 0.0
    if cap<=0 or siphon<=0:
        return 0.0
    return min(cap, LIVE_CONNECTION_FLOW_MBPS
               * (cap/CAP_MBPS) * (siphon/SIPHON_PERCENT))


def presence_siphon_mb(seconds, day_seconds_before=0.0,
                       cap_mbps=CAP_MBPS,
                       siphon_percent=SIPHON_PERCENT):
    """Bounded presence siphon-MB for ``seconds`` of verified live
    presence, given seconds already credited today (UTC). Pure and
    deterministic: diminishing tiers, hard daily cap, scaled by
    cap and siphon percentage. Returns (siphon_mb, credited_seconds)
    where credited_seconds never exceeds the daily cap remainder."""
    try:
        seconds = float(seconds); before = float(day_seconds_before)
        cap = float(cap_mbps); siphon = float(siphon_percent)
    except (TypeError, ValueError):
        return 0.0, 0.0
    if seconds <= 0 or cap <= 0 or siphon <= 0:
        return 0.0, 0.0
    before = min(max(before, 0.0), PRESENCE_DAY_CAP_SECONDS)
    remaining = min(seconds, PRESENCE_DAY_CAP_SECONDS - before)
    if remaining <= 0:
        return 0.0, 0.0
    rate = (PRESENCE_SIPHON_MB_PER_HOUR / 3600.0) \
        * (cap / CAP_MBPS) * (siphon / SIPHON_PERCENT)
    total = 0.0; cursor = before; left = remaining
    tier_start = 0.0
    for tier_end, mult in PRESENCE_TIERS:
        if left <= 0:
            break
        if cursor < tier_end:
            take = min(left, tier_end - cursor)
            total += take * rate * mult
            cursor += take; left -= take
        tier_start = tier_end
    return total, remaining


def presence_rate_mb_per_hour(day_seconds_before=0.0,
                              cap_mbps=CAP_MBPS,
                              siphon_percent=SIPHON_PERCENT):
    """Current marginal presence rate, for honest display."""
    mb, credited = presence_siphon_mb(
        60.0, day_seconds_before, cap_mbps, siphon_percent)
    return mb * 60.0 if credited else 0.0
MAX_PEERS = 10000             # distinct peers tracked; refuse beyond
COMPACT_AFTER_RECORDS = 10000
COMPACT_AFTER_BYTES = 8 * 1024 * 1024
MAX_LINE_BYTES = 64 * 1024 * 1024  # snapshot lines hold the nonce set

def _hash(prev, rec):
    return hashlib.sha256((prev + json.dumps(rec, sort_keys=True)).encode()).hexdigest()

def _nonce_hash(nonce):
    return hashlib.sha256(("nonce:" + nonce).encode()).hexdigest()

class EarningLedger:
    def __init__(self, path, cap_mbps=CAP_MBPS,
                 siphon_percent=SIPHON_PERCENT):
        self.cap_mbps = float(cap_mbps)
        self.siphon_percent = float(siphon_percent)
        self.path = path
        self.prev = "GENESIS"
        self.nonces = set()
        self.balances = {}
        self._lock = threading.Lock()
        self._records = 0
        self._nonce_hashes = set()
        if os.path.exists(path):
            # Streamed load: one line in RAM at a time, however large
            # the ledger. A torn final append (crash mid-write) is
            # truncated; corruption anywhere earlier is tampering and
            # must stop, never silently reset. To tell "final" from
            # "earlier" without holding every line, a bad line is
            # only forgiven if EOF follows it immediately.
            good_bytes = 0
            offset = 0
            with open(path, "rb") as fh:
                while True:
                    raw = fh.readline(MAX_LINE_BYTES + 2)
                    if not raw:
                        break
                    if len(raw) > MAX_LINE_BYTES + 1:
                        raise ValueError("earning ledger line too large")
                    offset += len(raw)
                    line = raw.rstrip(b"\n")
                    try:
                        e = json.loads(line)
                        if self._records == 0 and e["rec"].get("snapshot"):
                            # Snapshot is the new chain anchor: its
                            # prev is the pre-compaction head it
                            # commits to (covered by its own hash).
                            self.prev = e["prev"]
                        if e["prev"] != self.prev or \
                                e["hash"] != _hash(e["prev"], e["rec"]):
                            raise ValueError("chain broken/tampered")
                        self._apply_record(e["rec"])
                    except Exception:
                        if fh.read(1):
                            raise ValueError(
                                "earning ledger chain broken/tampered")
                        with open(path, "r+b") as f:
                            f.truncate(good_bytes)
                        break
                    good_bytes = offset
                    self.prev = e["hash"]
                    self._records += 1

    def _apply_record(self, rec):
        if rec.get("snapshot"):
            # Compaction snapshot: balances replace (not add to) the
            # replayed state, and the spent-nonce hash set is exact.
            balances = rec["balances"]
            if not isinstance(balances, dict) or len(balances) > MAX_PEERS:
                raise ValueError("bad snapshot balances")
            nonce_hashes = rec["nonce_hashes"]
            if not isinstance(nonce_hashes, list):
                raise ValueError("bad snapshot nonces")
            self.balances = {}
            for peer, b in balances.items():
                self.balances[peer] = {
                    "served": b.get("served", 0),
                    "fetched": b.get("fetched", 0),
                    "siphon_mb": b.get("siphon_mb", 0.0),
                    "eggs": b.get("eggs", 0.0),
                    "dino": b.get("dino", 0.0),
                    "croc": b.get("croc", 0.0),
                    "presence_seconds": b.get("presence_seconds", 0.0),
                    "presence_siphon_mb": b.get("presence_siphon_mb", 0.0),
                    "presence_day": b.get("presence_day", ""),
                    "presence_day_seconds": b.get(
                        "presence_day_seconds", 0.0)}
            self._nonce_hashes = set(nonce_hashes)
            self.nonces = set()
            return
        nonce = rec["nonce"]
        if nonce in self.nonces or _nonce_hash(nonce) in self._nonce_hashes:
            raise ValueError("replayed nonce in ledger")
        self.nonces.add(nonce)
        self._apply(rec)

    def compact(self):
        """Rewrite the ledger as one snapshot + chain head.

        Atomic (tmp + fsync + rename, 0600): a crash leaves either
        the old ledger or the snapshot, never a torn mix. Balances
        and replay protection are preserved exactly.
        """
        with self._lock:
            return self._compact_locked()

    def _compact_locked(self):
        nonce_hashes = sorted(
            self._nonce_hashes |
            {_nonce_hash(n) for n in self.nonces})
        rec = {"snapshot": True, "balances": self.balances,
               "nonce_hashes": nonce_hashes, "at": int(time.time()),
               "compacted_from": self.prev}
        h = _hash(self.prev, rec)
        line = json.dumps({"prev": self.prev, "hash": h, "rec": rec}) + "\n"
        if len(line.encode()) > MAX_LINE_BYTES:
            raise ValueError("snapshot too large to compact safely")
        directory = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(directory, exist_ok=True)
        tmp = self.path + ".compact.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w") as f:
                f.write(line)
                f.flush(); os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self.prev = h
        self._nonce_hashes = set(nonce_hashes)
        self.nonces = set()
        self._records = 1
        return h

    def _maybe_compact_locked(self):
        try:
            size = os.path.getsize(self.path)
        except OSError:
            size = 0
        if (self._records >= COMPACT_AFTER_RECORDS
                or size >= COMPACT_AFTER_BYTES):
            self._compact_locked()

    def _apply(self, r):
        b = self.balances.setdefault(r["peer"], {
            "served": 0, "fetched": 0, "siphon_mb": 0.0, "eggs": 0.0,
            "dino": 0.0, "croc": 0.0, "presence_seconds": 0.0,
            "presence_siphon_mb": 0.0, "presence_day": "",
            "presence_day_seconds": 0.0})
        for k in ("presence_seconds", "presence_siphon_mb",
                  "presence_day_seconds"):
            b.setdefault(k, 0.0)
        b.setdefault("presence_day", "")
        b["served"] += r["served"]; b["fetched"] += r["fetched"]
        b["siphon_mb"] += r["siphon_mb"]; b["eggs"] += r["eggs"]
        b["dino"] += r["dino"]; b["croc"] += r["croc"]
        psec = float(r.get("presence_seconds", 0.0))
        if psec > 0:
            b["presence_seconds"] += psec
            b["presence_siphon_mb"] += float(
                r.get("presence_siphon_mb", 0.0))
            day = r.get("presence_day", "")
            if b["presence_day"] != day:
                b["presence_day"] = day
                b["presence_day_seconds"] = 0.0
            b["presence_day_seconds"] += psec

    def record(self, peer, served=0, fetched=0, nonce=None,
               elapsed_s=None, presence_seconds=0.0,
               presence_siphon_mb=0.0, presence_day=None,
               counterparty=None):
        # Anti-self-serving at the ledger boundary too: byte credit
        # requires a distinct counterparty when one is named.
        if (served or fetched) and counterparty is not None \
                and counterparty == peer:
            raise ValueError("self-serving earns nothing")
        with self._lock:
            return self._record(peer, served, fetched, nonce, elapsed_s,
                                presence_seconds, presence_siphon_mb,
                                presence_day)

    def _record(self, peer, served=0, fetched=0, nonce=None,
                elapsed_s=None, presence_seconds=0.0,
                presence_mb=0.0, presence_day=None):
        if not isinstance(nonce, str) or not 1 <= len(nonce) <= 256 \
                or nonce in self.nonces \
                or _nonce_hash(nonce) in self._nonce_hashes:
            raise ValueError("replay/missing nonce")
        if not isinstance(peer, str) or not peer or len(peer) > 128:
            raise ValueError("bad peer")
        if peer not in self.balances and len(self.balances) >= MAX_PEERS:
            raise ValueError("earning ledger peer cap reached")
        for amount in (served, fetched):
            if not isinstance(amount, int) or isinstance(amount, bool):
                raise ValueError("amounts must be whole verified bytes")
        if served < 0 or fetched < 0:
            raise ValueError("bad amounts")
        for amount in (presence_seconds, presence_mb):
            if not isinstance(amount, (int, float)) \
                    or isinstance(amount, bool) or amount < 0:
                raise ValueError("bad presence amounts")
        presence_seconds = float(presence_seconds)
        presence_mb = float(presence_mb)
        if presence_seconds > MAX_PRESENCE_RECORD_SECONDS:
            raise ValueError("presence record exceeds checkpoint bound")
        if (presence_seconds == 0) != (presence_mb == 0):
            raise ValueError("presence seconds/siphon mismatch")
        if served == 0 and fetched == 0 and presence_seconds == 0:
            raise ValueError("bad amounts")
        if presence_seconds > 0:
            day = presence_day or time.strftime(
                "%Y-%m-%d", time.gmtime())
            bal = self.balances.get(peer, {})
            before = (float(bal.get("presence_day_seconds", 0.0))
                      if bal.get("presence_day") == day else 0.0)
            allowed, credited = presence_siphon_mb(
                presence_seconds, before, self.cap_mbps,
                self.siphon_percent)
            if credited < presence_seconds - 1e-9 \
                    or presence_mb > allowed + 1e-9:
                raise ValueError(
                    "presence claim exceeds rate/daily cap")
        else:
            day = presence_day or ""
        if elapsed_s is not None:
            if not isinstance(elapsed_s, (int, float)) \
                    or isinstance(elapsed_s, bool) or elapsed_s <= 0:
                raise ValueError("bad elapsed window")
            # cap enforcement: served rate cannot exceed cap
            if served * 8 / 1e6 / elapsed_s > self.cap_mbps + 1e-9:
                raise ValueError("exceeds configured cap")
        frac = self.siphon_percent / 100.0
        byte_siphon_mb = (served + fetched) * frac / 1e6
        siphon_mb = byte_siphon_mb + presence_mb
        rec = {"peer": peer, "served": int(served), "fetched": int(fetched),
               "presence_seconds": round(presence_seconds, 6),
               "presence_siphon_mb": round(presence_mb, 9),
               "presence_day": day,
               "siphon_mb": round(siphon_mb, 9),
               "eggs": round(siphon_mb * EGG_PER_SIPHONED_MB, 9),
               "dino": round((served * frac / 1e6
                              + presence_mb)
                             * DINO_PER_SIPHONED_MB, 9),
               "croc": round(fetched * frac / 1e6 * CROC_PER_SIPHONED_MB, 9),
               "nonce": nonce, "at": int(time.time())}
        h = _hash(self.prev, rec)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(json.dumps({"prev": self.prev, "hash": h, "rec": rec}) + "\n")
            f.flush(); os.fsync(f.fileno())
        self.prev = h; self.nonces.add(nonce); self._apply(rec)
        self._records += 1
        self._maybe_compact_locked()
        return rec

if __name__ == "__main__":
    import tempfile
    p = os.path.join(tempfile.mkdtemp(), "ledger.jsonl")
    L = EarningLedger(p)
    # realistic user: 900 MB served + 900 MB fetched in a day
    r = L.record("peerA", served=900_000_000, fetched=900_000_000, nonce="n1", elapsed_s=86400)
    assert abs(r["siphon_mb"] - 36.0) < 1e-9, r
    assert abs(r["dino"] - 0.018) < 1e-9, r
    try:
        L.record("peerA", served=1, nonce="n1"); assert False
    except ValueError: pass
    try:  # over cap: 10 MB in 1s = 80 Mbps served
        L.record("peerB", served=10_000_000, nonce="n2", elapsed_s=1); assert False
    except ValueError: pass
    L2 = EarningLedger(p)  # reload + chain verify
    assert L2.balances["peerA"]["dino"] == 0.018
    print("earning_ledger: ALL PASS", L2.balances)
