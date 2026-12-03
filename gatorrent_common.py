"""Gatorrent shared constants and concurrency primitives.

Single home for the literals previously copied across >=6 files each, and
for the two primitives the refactor uses everywhere:

* :class:`BoundedQueue` -- bounded ``queue.Queue`` wrapper with
  refused-and-counted backpressure (never silently drops, never grows).
* :class:`TripleBuffer` -- latest-snapshot holder: three preallocated slots
  holding references to immutable snapshots; publish is a single store of
  ``latest`` (atomic under the GIL), read takes the reference and uses it
  directly. No copy is needed because payloads are immutable after publish.

This module is infrastructure, not a feature. It introduces no behaviour
of its own; modules adopt it phase by phase.
"""

import json
import os
import queue
import threading
from pathlib import Path

# ---------------------------------------------------------------------------
# State home (C8: one state home, not CWD-relative forks)
# ---------------------------------------------------------------------------
STATE_HOME = Path.home() / ".eerie_torrenter"
STATE_HOME.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Economy constants (were literals copied across >=6 files each)
# ---------------------------------------------------------------------------
# Reward split: 78% / 11.33% / 10.67% (see docs; the 11.33% vs 0.00178%
# figures disagree between docs and code -- see ARCHITECTURE.md; these
# values are the ones live in Main.py / the POBW clean system).
REWARD_SPLIT = (0.78, 0.1133, 0.1067)
CONTRIBUTION_RATE = 0.00178 / 100.0  # 0.00178% base contribution rate
SIPHON_MAX_PERCENT = 2.0             # max 2% siphon per client (server-enforced)
EGGS_PER_MBPS = 2.0                  # 2 eggs per MB/s contributed
VALIDATOR_REWARD_MULTIPLIER = 1.5    # 1.5x validator reward multiplier
GREEN_EGG_VALIDATION_CHANCE = 0.38   # 38% green-egg validation chance
GREEN_EGG_STAKING_APY = 0.38         # 38% green-egg staking APY

# ---------------------------------------------------------------------------
# Ports (see PORTS.md for the ownership map)
# ---------------------------------------------------------------------------
PORT_POBW_FLASK = 5000       # the one live server: enhanced POBW clean system
PORT_VPS_WEBSITE = 8080      # VPS/website server (vps_website_server.py) -- not started by Main.py
PORT_LIBTORRENT = 6881        # libtorrent listen port

# ---------------------------------------------------------------------------
# Secret JSON files (Phase 7: 0600, atomic write)
# ---------------------------------------------------------------------------

SECRET_FILE_MODE = 0o600


def save_secret_json(path, data):
    """Atomically write ``data`` as JSON to ``path`` with mode 0600.

    Secrets (recovery phrases, client keys, wallet configs) must never be
    left world/group-readable. Writes tmp+rename so a crash cannot tear
    the only copy, then chmods 0600 (also covers pre-existing files).
    Returns True on success, False on failure.
    """
    path = str(path)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.chmod(tmp, SECRET_FILE_MODE)
        os.replace(tmp, path)
        try:
            os.chmod(path, SECRET_FILE_MODE)
        except OSError:
            pass
        return True
    except OSError:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def ensure_secret_perms(path):
    """chmod an existing secret file to 0600. No-op if it does not exist."""
    try:
        if os.path.exists(path):
            os.chmod(path, SECRET_FILE_MODE)
            return True
    except OSError:
        pass
    return False


# ---------------------------------------------------------------------------
# Bounded queue with refused-and-counted backpressure (SPSC ring port, §3.1)
# ---------------------------------------------------------------------------


class BoundedQueue:
    """Bounded FIFO queue; a full queue refuses and counts, never blocks
    the producer and never grows.

    ``put_nowait`` returns True on accept, False on refuse (and bumps
    ``refused_total``). ``get`` blocks like ``queue.Queue.get``; the
    consumer is the single owning thread.
    """

    def __init__(self, maxsize, name="queue"):
        if maxsize <= 0:
            raise ValueError("maxsize must be positive")
        self.name = name
        self._queue = queue.Queue(maxsize=maxsize)
        self._lock = threading.Lock()
        self.refused_total = 0
        self.accepted_total = 0

    def put_nowait(self, item):
        """Enqueue ``item``; refuse (and count) when full. Never blocks."""
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            with self._lock:
                self.refused_total += 1
            return False
        with self._lock:
            self.accepted_total += 1
        return True

    def get(self, block=True, timeout=None):
        return self._queue.get(block=block, timeout=timeout)

    def get_nowait(self):
        return self._queue.get_nowait()

    def qsize(self):
        return self._queue.qsize()

    def empty(self):
        return self._queue.empty()

    def stats(self):
        with self._lock:
            return {
                "name": self.name,
                "qsize": self._queue.qsize(),
                "accepted_total": self.accepted_total,
                "refused_total": self.refused_total,
            }


# ---------------------------------------------------------------------------
# Triple-buffer latest-snapshot holder (pattern (b), §3.1)
# ---------------------------------------------------------------------------


class TripleBuffer:
    """Latest-snapshot holder over three slots.

    The producer owns the write: it builds an *immutable* snapshot (frozen
    dataclass / tuple / freshly built dict never mutated after publish),
    stores it in a slot that is not ``latest``, then publishes with one
    store. The consumer loads ``latest`` and uses the snapshot directly --
    no copy, no torn read, because the payload is immutable.

    ``gen`` is a global monotonic generation assigned at publish (per-slot
    sequence numbers are never the generation).
    """

    __slots__ = ("_slots", "_latest", "_gen", "_lock")

    def __init__(self, initial=None):
        self._slots = [initial, initial, initial]
        self._latest = 0
        self._gen = 0
        self._lock = threading.Lock()

    def publish(self, snapshot):
        """Publish a new immutable snapshot. Returns its generation."""
        with self._lock:
            # Write a slot that is not the current latest, then flip latest.
            slot = (self._latest + 1) % 3
            self._slots[slot] = snapshot
            self._latest = slot
            self._gen += 1
            return self._gen

    def latest(self):
        """Return ``(snapshot, gen)`` -- the newest published snapshot."""
        with self._lock:
            return self._slots[self._latest], self._gen

    def snapshot(self):
        """Return just the newest snapshot (``None`` before first publish)."""
        snap, _ = self.latest()
        return snap

    @property
    def gen(self):
        with self._lock:
            return self._gen
