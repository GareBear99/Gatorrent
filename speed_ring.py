#!/usr/bin/env python3
"""Canonical speed path for Gatorrent: triple atomic buffer swapping + SPSC ring.

This module is the ONE place in the tree where speed units are converted.

The defect it fixes (see gatorrent-p2p-speed-2026-12-03.md §2.4): every
hand-off from a real measurement into the economy mislabelled the unit --
bytes/sec divided by 1024 once too many or once too few, then called
"Mbps". The siphon was fed 8x too little, the speed manager 125x too much,
the Live Network Status labels 8x too little, SPEED_DETECT 8x too little,
and the per-item egging stats 8x too little on top of a second divide-by-8.
No two parts of the economy agreed on what "Mbps" meant.

The rule from here on:

* The canonical speed type is **bytes/sec**, exactly as libtorrent reports
  it (``handle.status().download_rate`` / ``upload_rate``).
* The canonical conversion is **bytes/sec -> Mbps: bytes * 8 / 1,000,000**
  (8 bits per byte; 1 Mbps = 1,000,000 bits/sec). It happens in EXACTLY
  ONE place: :class:`SpeedSnapshot.__post_init__`, when the producer
  publishes a snapshot. No other module converts units itself; every
  reader takes ``snapshot.download_mbps`` / ``snapshot.upload_mbps``.
  (2,000,000 bytes/sec = 16,000,000 bits/sec = 16 Mbps -- the x8 is the
  bytes-to-bits step the old code kept dropping or doubling.)
* Megabytes are decimal too: 1 MB/s = 1 Mbps / 8, and
  MB = Mbps * seconds / 8 (see :func:`megabytes_from_mbps_seconds`).
  File *sizes* elsewhere in the app still use MiB (bytes / 1024 / 1024);
  that is a size, not a speed, and is out of scope for this module.

The pattern (Gary's direction: triple atomic buffer swapping + SPSC):

* **SPSC ring** (:class:`SpeedRing`): one producer -- the libtorrent
  poller in ``TorrentWorker.run``, which reads real bytes/sec from real
  peers once a second -- and one consumer -- the economy/siphon, which
  reads snapshots. The producer owns the write index, the consumer owns
  the read index; neither blocks the other and there is no shared mutable
  timer. When the ring is full the producer overwrites the oldest snapshot
  and counts it as dropped (never blocks the 1-second poll loop).
* **Triple atomic buffer**: the ring also publishes every snapshot into a
  :class:`gatorrent_common.TripleBuffer`, so a reader that only needs the
  latest speed (UI labels, SPEED_DETECT, PoBW, the siphon refresh) always
  sees a complete, consistent snapshot -- bytes/sec + upload/download
  split + timestamp + peer count -- never a torn or half-updated value.
  The producer writes to a slot that is not ``latest`` and then flips
  ``latest`` with a single store; the consumer loads ``latest`` and uses
  the immutable snapshot directly.

No other part of the code may read libtorrent stats directly for economy
purposes or convert units itself: producers call
``SpeedRing.publish_bytes(...)`` (or ``DownloadSpeedManager.
publish_torrent_speed(...)``), consumers call ``SpeedRing.latest()`` /
``latest_mbps()`` / ``drain()`` or ``DownloadSpeedManager.
get_current_speeds()``.
"""

import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from gatorrent_common import TripleBuffer

# ---------------------------------------------------------------------------
# Canonical units. ONE definition of Mbps for the whole tree.
# ---------------------------------------------------------------------------

#: Bits per second in one megabit per second (decimal Mbps).
BITS_PER_MEGABIT = 1_000_000
#: Bytes per second in one megabyte per second (decimal MB/s).
BYTES_PER_MEGABYTE = 1_000_000


def bytes_per_sec_to_mbps(bytes_per_sec: float) -> float:
    """Convert bytes/sec to Mbps. THE canonical conversion (x8 / 1e6)."""
    return float(bytes_per_sec) * 8.0 / BITS_PER_MEGABIT


def bits_per_sec_to_mbps(bits_per_sec: float) -> float:
    """Convert bits/sec (e.g. speedtest-cli) to Mbps (divide by 1e6)."""
    return float(bits_per_sec) / BITS_PER_MEGABIT


def kbps_to_mbps(kbps: float) -> float:
    """Convert decimal kilobits/sec to Mbps (divide by 1000)."""
    return float(kbps) / 1000.0


def kib_per_sec_to_mbps(kib_per_sec: float) -> float:
    """Convert KiB/sec (bytes/1024, as the per-torrent UI reports) to Mbps.

    1 KiB/s = 1024 bytes/s = 1024 * 8 bits/s, so Mbps = KiB/s * 8192 / 1e6.
    """
    return float(kib_per_sec) * 8192.0 / BITS_PER_MEGABIT


def mbps_to_bytes_per_sec(mbps: float) -> float:
    """Convert Mbps back to bytes/sec (x1e6 / 8)."""
    return float(mbps) * BITS_PER_MEGABIT / 8.0


def mbps_to_megabytes_per_sec(mbps: float) -> float:
    """Convert Mbps to decimal MB/s (divide by 8)."""
    return float(mbps) / 8.0


def megabytes_from_mbps_seconds(mbps: float, seconds: float) -> float:
    """Megabytes moved at ``mbps`` for ``seconds`` (Mbps * s / 8).

    ``seconds`` here means seconds -- never hours. The old siphon code
    divided by (seconds / 3600), inflating every luck "Mbps" by 3600x.
    """
    return float(mbps) * float(seconds) / 8.0


# ---------------------------------------------------------------------------
# Snapshot: one immutable, fully-converted speed reading.
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SpeedSnapshot:
    """One immutable speed snapshot. Conversion happens once, here.

    ``download_mbps`` / ``upload_mbps`` are derived in ``__post_init__``
    from the raw bytes/sec, so every reader of the same snapshot sees the
    same correctly-converted number. Frozen so a published snapshot can
    never be mutated by a reader (the triple buffer relies on this).
    """

    download_bytes_per_sec: float
    upload_bytes_per_sec: float
    peers: int = 0
    source: str = "libtorrent"
    download_id: str = ""
    timestamp: float = field(default_factory=time.time)
    monotonic: float = field(default_factory=time.monotonic)

    # Derived once, at publish time -- the ONLY unit conversion in the tree.
    download_mbps: float = field(init=False)
    upload_mbps: float = field(init=False)
    download_megabytes_per_sec: float = field(init=False)
    upload_megabytes_per_sec: float = field(init=False)

    def __post_init__(self):
        object.__setattr__(
            self, "download_mbps",
            bytes_per_sec_to_mbps(self.download_bytes_per_sec))
        object.__setattr__(
            self, "upload_mbps",
            bytes_per_sec_to_mbps(self.upload_bytes_per_sec))
        object.__setattr__(
            self, "download_megabytes_per_sec",
            mbps_to_megabytes_per_sec(self.download_mbps))
        object.__setattr__(
            self, "upload_megabytes_per_sec",
            mbps_to_megabytes_per_sec(self.upload_mbps))

    def age_seconds(self, now: Optional[float] = None) -> float:
        """Seconds since this snapshot was published (monotonic clock)."""
        return time.monotonic() - self.monotonic if now is None else now - self.monotonic

    def as_dict(self) -> Dict:
        """Plain-dict view for readers that need keys, not attributes."""
        return {
            "download": self.download_mbps,
            "upload": self.upload_mbps,
            "download_mbps": self.download_mbps,
            "upload_mbps": self.upload_mbps,
            "download_bytes_per_sec": self.download_bytes_per_sec,
            "upload_bytes_per_sec": self.upload_bytes_per_sec,
            "download_kbps": self.download_mbps * 1000.0,
            "upload_kbps": self.upload_mbps * 1000.0,
            "peers": self.peers,
            "source": self.source,
            "download_id": self.download_id,
            "timestamp": self.timestamp,
            "has_data": True,
        }


# ---------------------------------------------------------------------------
# SPSC ring + triple buffer.
# ---------------------------------------------------------------------------

#: Ring depth. At 1 snapshot/sec this holds ~64 s of history; the latest
#: snapshot is what most readers want (via the triple buffer).
DEFAULT_RING_CAPACITY = 64


class SpeedRing:
    """Single-producer / single-consumer ring of speed snapshots.

    Producer: the libtorrent poller (``TorrentWorker.run``), one snapshot
    per second. Consumer: the economy/siphon (and any UI reader that wants
    history). The producer owns ``_write``, the consumer owns ``_read``;
    neither ever blocks the other and no lock is taken on the hot path
    (CPython int loads/stores are atomic under the GIL; the triple buffer
    below owns the cross-thread ``latest`` hand-off with its own lock).

    Every publish also goes into the triple buffer, so ``latest()`` always
    returns a complete, consistent snapshot even while the producer is
    writing the next one.
    """

    def __init__(self, capacity: int = DEFAULT_RING_CAPACITY):
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._slots: List[Optional[SpeedSnapshot]] = [None] * capacity
        self._write = 0  # producer-owned
        self._read = 0   # consumer-owned
        self._published_total = 0
        self._dropped_total = 0
        self._latest = TripleBuffer()
        self._lock = threading.Lock()  # guards the counters only, not the slots

    def publish(self, snapshot: SpeedSnapshot) -> int:
        """Publish a snapshot. Returns its generation (triple-buffer gen).

        Never blocks: when the ring is full the oldest unread snapshot is
        overwritten and counted as dropped.
        """
        self._slots[self._write % self.capacity] = snapshot
        self._write += 1
        with self._lock:
            self._published_total += 1
            if self._write - self._read > self.capacity:
                # Ring full: drop the oldest unread snapshot.
                self._read = self._write - self.capacity
                self._dropped_total += 1
        # Triple atomic buffer: the latest snapshot is always complete.
        return self._latest.publish(snapshot)

    def publish_bytes(self, download_bytes_per_sec: float,
                      upload_bytes_per_sec: float, peers: int = 0,
                      source: str = "libtorrent",
                      download_id: str = "") -> SpeedSnapshot:
        """Build a snapshot from raw libtorrent bytes/sec and publish it.

        This is the producer entry point. Unit conversion happens inside
        the snapshot constructor -- callers pass bytes/sec, never Mbps.
        """
        snapshot = SpeedSnapshot(
            download_bytes_per_sec=float(download_bytes_per_sec),
            upload_bytes_per_sec=float(upload_bytes_per_sec),
            peers=int(peers),
            source=source,
            download_id=download_id,
        )
        self.publish(snapshot)
        return snapshot

    def latest(self) -> Optional[SpeedSnapshot]:
        """Newest published snapshot, or None before the first publish."""
        return self._latest.snapshot()

    def latest_mbps(self) -> Tuple[float, float, bool]:
        """``(download_mbps, upload_mbps, has_data)`` from the latest snapshot.

        ``has_data`` is False when nothing has ever been published -- callers
        must report "no data" in that case, never an invented speed.
        """
        snapshot = self.latest()
        if snapshot is None:
            return 0.0, 0.0, False
        return snapshot.download_mbps, snapshot.upload_mbps, True

    def drain(self) -> List[SpeedSnapshot]:
        """Take all unread snapshots in publish order (single consumer)."""
        out: List[SpeedSnapshot] = []
        while self._read < self._write:
            snapshot = self._slots[self._read % self.capacity]
            self._read += 1
            if snapshot is not None:
                out.append(snapshot)
        return out

    def depth(self) -> int:
        """Unread snapshots currently in the ring."""
        return self._write - self._read

    def stats(self) -> Dict:
        """Ring counters (published / dropped / depth / generation)."""
        with self._lock:
            published = self._published_total
            dropped = self._dropped_total
        return {
            "capacity": self.capacity,
            "published_total": published,
            "dropped_total": dropped,
            "depth": self.depth(),
            "gen": self._latest.gen,
            "has_data": self.latest() is not None,
        }


if __name__ == "__main__":
    # Quick self-check: 2,000,000 bytes/sec must read as exactly 16 Mbps
    # everywhere -- ring, triple buffer, snapshot dict.
    ring = SpeedRing()
    assert ring.latest() is None
    assert ring.latest_mbps() == (0.0, 0.0, False)
    snap = ring.publish_bytes(2_000_000, 500_000, peers=4, download_id="probe")
    assert snap.download_mbps == 16.0, snap.download_mbps
    assert snap.upload_mbps == 4.0, snap.upload_mbps
    assert ring.latest() is snap
    assert ring.latest_mbps() == (16.0, 4.0, True)
    assert ring.drain() == [snap]
    assert megabytes_from_mbps_seconds(16.0, 5.0) == 10.0
    assert kib_per_sec_to_mbps(1953.125) == 16.0  # 2,000,000 bytes/sec in KiB/s
    print("speed_ring self-check OK: 2,000,000 bytes/sec == 16 Mbps")
