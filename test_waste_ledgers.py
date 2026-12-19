#!/usr/bin/env python3
"""Bounds regression tests for the four ledger modules (2026-12-12).

client_key_egg_tracking: list caps + atomic saves.
dino_croc_economics: one transaction per flush, retention/downsample
caps, indexes.
enhanced_server_egging_system: pending drain/drop bounded, tracker
load limit, shared :8080 circuit breaker, HTTP outside the main lock.
pool_client: earning-ledger records batched >= 30 s; pool feeding
inherent by default, Settings stop honoured.
No network: requests is mocked. All state in temp dirs.
"""
import json
import os
import sqlite3
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

checks = []


def check(name, cond):
    checks.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


# ---------------------------------------------------------------- client key
import client_key_egg_tracking as ck

with tempfile.TemporaryDirectory() as td:
    t = ck.ClientKeyEggTracker(storage_path=os.path.join(td, "egg"))
    k1 = t.generate_client_key("client_1")
    k2 = t.generate_client_key("client_2")
    egg = t.create_egg_tracker(k1.key_id, "CROC", 1.5,
                               "https://example.com/v", "media")
    check("client-key consume works", t.consume_egg(egg.egg_id, k2.key_id))
    comp = t.complete_download_with_distribution(
        "dl1", "https://example.com/v", "media", 150.0, [egg.egg_id])
    check("client-key completion recorded",
          len(t.download_completions) == 1 and comp.crocs_distributed > 0)
    check("client-key no tmp leftovers after atomic saves",
          not [f for f in os.listdir(t.storage_path) if f.endswith(".tmp")])
    check("client_keys.json is 0600",
          oct(os.stat(t.client_keys_file).st_mode)[-3:] == "600")

    # Caps: shrink limits, overflow every list, save, reload.
    old = (ck.MAX_DOWNLOAD_COMPLETIONS, ck.MAX_VPS_CONTRIBUTIONS,
           ck.MAX_EGG_TRACKERS, ck.MAX_HASH_CHAIN)
    ck.MAX_DOWNLOAD_COMPLETIONS = ck.MAX_VPS_CONTRIBUTIONS = 5
    ck.MAX_EGG_TRACKERS = 4
    ck.MAX_HASH_CHAIN = 3
    try:
        for i in range(9):
            t.download_completions.append(ck.DownloadCompletion(
                f"d{i}", "h", "u", "media", 1.0, time.time() + i,
                ["e"] * 50, 1, 1, ["r"] * 50, 0.1))
            t.vps_contributions.append({"amount": i, "timestamp": i})
        for i in range(8):
            e = ck.EggTracker(f"egg{i}", "h", k1.key_id, "CROC", 1.0,
                              time.time() + i, "u", "media",
                              "distributed" if i < 6 else "created",
                              hash_chain=["x"] * 20)
            t.egg_trackers[e.egg_id] = e
        t._save_download_completions()
        t._save_vps_contributions()
        t._save_egg_trackers()
        check("completions capped", len(t.download_completions) == 5)
        check("vps contributions capped", len(t.vps_contributions) == 5)
        check("egg trackers capped, created kept",
              len(t.egg_trackers) == 4
              and any(e.status == "created"
                      for e in t.egg_trackers.values()))
        on_disk = json.load(open(t.download_completions_file))
        check("capped completions persisted atomically", len(on_disk) == 5)
        t2 = ck.ClientKeyEggTracker(storage_path=t.storage_path)
        check("reload bounded + hash_chain capped",
              len(t2.download_completions) <= 5
              and len(t2.egg_trackers) <= 4
              and all(len(e.hash_chain) <= 3
                      for e in t2.egg_trackers.values()))
        check("reload keeps identity keys", len(t2.client_keys) == 2)
    finally:
        (ck.MAX_DOWNLOAD_COMPLETIONS, ck.MAX_VPS_CONTRIBUTIONS,
         ck.MAX_EGG_TRACKERS, ck.MAX_HASH_CHAIN) = old

# ---------------------------------------------------------------- economics
import dino_croc_economics as econ

with tempfile.TemporaryDirectory() as td:
    db = econ.DinoEconomicsDatabase(os.path.join(td, "econ.db"))
    conn = sqlite3.connect(db.db_path)
    idx = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='index'")}
    check("economics indexes exist",
          {"idx_bw_client_ts", "idx_txn_client_ts",
           "idx_activity_client_ts", "idx_valid_client_ts",
           "idx_vps_metrics_ts", "idx_siphon_client_ts",
           "idx_redemption_expiry"} <= idx)

    # Single transaction per bandwidth flush: count connections/commits.
    real_connect = econ.sqlite3.connect
    stats = {"connects": 0, "commits": 0}

    class CountingConn:
        def __init__(self, inner):
            self._inner = inner

        def commit(self):
            stats["commits"] += 1
            return self._inner.commit()

        def __getattr__(self, name):
            return getattr(self._inner, name)

    def counting_connect(*a, **kw):
        stats["connects"] += 1
        return CountingConn(real_connect(*a, **kw))

    metrics = econ.BandwidthMetrics("c1", 1.0, 2.0, 10.0, 20.0, 60.0,
                                    time.time())
    econ.sqlite3.connect = counting_connect
    try:
        db.apply_bandwidth_flush("c1", metrics, 0.5, 0.01, 3.0, {})
    finally:
        econ.sqlite3.connect = real_connect
    check("bandwidth flush = 1 connection / 1 commit",
          stats == {"connects": 1, "commits": 1})
    bal = db.get_token_balance("c1")
    rows = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("bandwidth_metrics", "vps_server_metrics",
                      "token_transactions")}
    check("bandwidth flush wrote balance+metrics+txn+burnage",
          bal.dino_balance == 0.5 and rows == {
              "bandwidth_metrics": 1, "vps_server_metrics": 1,
              "token_transactions": 1})

    # Torrent activity flush: duplicate guard inside the transaction.
    act = econ.TorrentActivity("a1", "c1", "hash1", "T", "download",
                               100 * 1024 * 1024, 60, 3, 1.0, 0.1, 10.0,
                               time.time())
    check("torrent flush applied",
          db.apply_torrent_activity_flush(
              act, 0.1, 10.0, (100.0, True, {"success": True}, 0.5)))
    act2 = econ.TorrentActivity("a2", "c1", "hash1", "T", "download",
                                100 * 1024 * 1024, 60, 3, 1.0, 0.1, 10.0,
                                time.time())
    check("duplicate download flush refused, nothing written",
          not db.apply_torrent_activity_flush(act2, 0.1, 10.0)
          and db.get_token_balance("c1").croc_balance == 10.0)

    # Retention: old samples downsampled to 1/hour, hard-expired,
    # ledger/activity untouched.
    now = int(time.time())
    old_ts = (now - 8 * 86400) // 3600 * 3600  # hour-aligned: 1 bucket
    ancient = now - 100 * 86400       # >90d: delete
    for i in range(10):               # 10 rows inside one old hour
        conn.execute("INSERT INTO bandwidth_metrics (client_id, "
                     "timestamp) VALUES ('c1', ?)", (old_ts + i * 60,))
    conn.execute("INSERT INTO bandwidth_metrics (client_id, timestamp) "
                 "VALUES ('c1', ?)", (ancient,))
    conn.execute("INSERT INTO token_transactions VALUES "
                 "('old-txn','c1','DINO',1,'earn','x','y',?,NULL)",
                 (ancient,))
    conn.commit()
    counts = db.prune_retention(force=True)
    left_old = conn.execute(
        "SELECT COUNT(*) FROM bandwidth_metrics WHERE timestamp < ?",
        (now - 7 * 86400,)).fetchone()[0]
    check("retention downsamples old samples to 1/hour + expires",
          left_old == 1 and counts["bandwidth_metrics_expired"] >= 1)
    check("retention never prunes token ledger",
          conn.execute("SELECT COUNT(*) FROM token_transactions "
                       "WHERE transaction_id='old-txn'").fetchone()[0] == 1)
    check("retention throttled (second call no-op)",
          db.prune_retention() == {})
    conn.close()

# ---------------------------------------------------------------- enhanced
import enhanced_server_egging_system as enh


class FakeResp:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload


with tempfile.TemporaryDirectory() as td:
    calls = {"get": 0, "post": 0}

    def dead_get(*a, **kw):
        calls["get"] += 1
        raise enh.requests.ConnectionError("refused")

    def dead_post(*a, **kw):
        calls["post"] += 1
        raise enh.requests.ConnectionError("refused")

    real_get, real_post = enh.requests.get, enh.requests.post
    enh.requests.get, enh.requests.post = dead_get, dead_post
    try:
        sysm = enh.EnhancedServerEggingSystem(
            storage_path=os.path.join(td, "enh"))
        sysm.register_client_key_mapping("client_1", "key_1")
        dist = sysm.process_download_completion_with_server_distribution(
            "client_1", "https://example.com/v", "url", 150.0)
        check("completion works with dead :8080", dist is not None)
        # register(1 post) + luck(1 get) + drain(1 post) = 3 failures
        check("breaker opens after threshold failures",
              not sysm.server_reachable() and calls == {"get": 1, "post": 2})
        before = dict(calls)
        sysm.process_download_completion_with_server_distribution(
            "client_1", "https://example.com/v2", "url", 150.0)
        sysm.register_client_key_mapping("client_2", "key_2")
        check("breaker open: no further HTTP paid",
              calls == before and len(sysm.pending_distributions) == 2)

        # Pending cap/TTL drop.
        with sysm.lock:
            for i in range(300):
                d = enh.ServerEggDistribution(
                    f"p{i}", "url", "u", 1.0, "client_1", "key_1",
                    1, 1, 0, time.time() + i, 1.0, [], "h")
                sysm._remember_pending_locked(d)
            stale = enh.ServerEggDistribution(
                "stale", "url", "u", 1.0, "client_1", "key_1", 1, 1, 0,
                time.time() - enh.PENDING_DISTRIBUTION_TTL - 1, 1.0,
                [], "h")
            sysm._remember_pending_locked(stale)
        check("pending capped + expired dropped + counted",
              len(sysm.pending_distributions)
              == enh.MAX_PENDING_DISTRIBUTIONS
              and "stale" not in sysm.pending_distributions
              and sysm._pending_dropped > 0)

        # Drain succeeds once server answers; breaker closes.
        enh.requests.post = lambda *a, **kw: FakeResp(
            200, {"recipients": [{"client_id": "x"}] * 5000})
        sysm._breaker_open_until = 0.0  # half-open trial
        sent = sysm.drain_pending_distributions(limit=3)
        check("drain sends bounded batch, removes sent, caps recipients",
              sent == 3
              and len(sysm.pending_distributions)
              == enh.MAX_PENDING_DISTRIBUTIONS - 3
              and sysm.server_reachable())
    finally:
        enh.requests.get, enh.requests.post = real_get, real_post

    # Tracker/pending load limits on restart.
    conn = sqlite3.connect(os.path.join(td, "enh", "enhanced_egging.db"))
    for i in range(8):
        conn.execute(
            "INSERT OR REPLACE INTO hash_egg_trackers (egg_id, egg_hash,"
            " sender_client_id, sender_key_id, egg_type, gat_value,"
            " creation_timestamp, download_source_url, hash_chain)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (f"t{i}", "h", "client_1", "key_1", "CROC", 1.0,
             time.time() + i, "u", json.dumps(["x"] * 40)))
    conn.commit()
    conn.close()
    old_limits = (enh.MAX_LOADED_TRACKERS, enh.MAX_PENDING_DISTRIBUTIONS)
    enh.MAX_LOADED_TRACKERS = 5
    enh.MAX_PENDING_DISTRIBUTIONS = 4
    try:
        sysm2 = enh.EnhancedServerEggingSystem(
            storage_path=os.path.join(td, "enh"))
        check("tracker load limited, hash_chain capped",
              len(sysm2.hash_egg_trackers) == 5
              and all(len(t.hash_chain) <= enh.MAX_HASH_CHAIN
                      for t in sysm2.hash_egg_trackers.values()))
        check("pending reload limited",
              len(sysm2.pending_distributions) <= 4)
    finally:
        enh.MAX_LOADED_TRACKERS, enh.MAX_PENDING_DISTRIBUTIONS = old_limits

# ---------------------------------------------------------------- pool client
import pool_client as pc

check("ledger batch interval >= 30s", pc.LEDGER_BATCH_SECONDS >= 30.0)
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "pool_client.py")).read()
check("pool feeding inherent by default, no opt-in gate",
      'cfg.get("pool_feeding_enabled", True)' in src
      and "pool_opt_in" not in src.split("Legacy")[0])

with tempfile.TemporaryDirectory() as td:
    client = pc.PoolClient({"pool_feeding_enabled": False}, data_dir=td)
    check("settings stop honoured", not client.feeding_enabled
          and client.peer is None)
    ledger_path = os.path.join(td, "earning-ledger.jsonl")

    def ledger_lines():
        if not os.path.exists(ledger_path):
            return 0
        return len(open(ledger_path).read().strip().splitlines())

    client.note_fetched_verified(100_000)
    client.credit()                       # first record immediate
    check("first earning record immediate", ledger_lines() == 1)
    client.note_fetched_verified(100_000)
    client.credit()
    client.credit()
    check("no earning record inside 30s batch window",
          ledger_lines() == 1)
    client._ledger_at = time.time() - 31  # window elapsed
    client.credit()
    check("earning record after 30s window", ledger_lines() == 2)
    client.note_fetched_verified(100_000)
    client.credit(force=True)             # stop()/fetch flush
    check("forced credit flushes immediately", ledger_lines() == 3)

# ------------------------------------------------ earning-ledger compaction
import earning_ledger as _el
with tempfile.TemporaryDirectory() as td:
    _p = os.path.join(td, "ledger.jsonl")
    _old = _el.COMPACT_AFTER_RECORDS
    _el.COMPACT_AFTER_RECORDS = 5
    try:
        _L = _el.EarningLedger(_p)
        for _i in range(23):
            _L.record("peerA", served=1000, nonce="nonce-%d" % _i)
        _lines = open(_p).read().splitlines()
        check("ledger compacts to snapshot + tail", len(_lines) <= 5)
        _L2 = _el.EarningLedger(_p)
        check("compaction preserves balances exactly",
              _L2.balances == _L.balances)
        _replay = False
        try:
            _L2.record("peerA", served=1, nonce="nonce-0")
        except ValueError:
            _replay = True
        check("pre-compaction nonce still replay-refused", _replay)
        # Tamper with the snapshot balance: chain must refuse.
        import json as _json
        _e = _json.loads(_lines[0])
        if _e["rec"].get("snapshot"):
            _e["rec"]["balances"]["peerA"]["dino"] = 999.0
            open(_p, "w").write(_json.dumps(_e) + "\n"
                                 + "\n".join(_lines[1:]) + "\n")
            _tamper = False
            try:
                _el.EarningLedger(_p)
            except ValueError:
                _tamper = True
            check("tampered snapshot refused", _tamper)
    finally:
        _el.COMPACT_AFTER_RECORDS = _old

# ------------------------------------------------ common bounds helpers
from gatorrent_common import (bounded_append, bounded_extend,
                              next_backoff_seconds, SharedResource,
                              SingleInstanceLock)
_h = list(range(5)); bounded_append(_h, 5, 3)
check("bounded_append keeps newest", _h == [3, 4, 5])
bounded_extend(_h, range(20), 4)
check("bounded_extend keeps newest", _h == [16, 17, 18, 19])
check("backoff doubles and caps",
      [next_backoff_seconds(n, 60, 1800) for n in (1, 2, 3, 999)]
      == [60, 120, 240, 1800])
_made = []
_sr = SharedResource(lambda: (_made.append(1), object())[1])
_a, _b = _sr.acquire(), _sr.acquire()
check("shared resource created once", _a is _b and len(_made) == 1)
_sr.release(); _still = _sr.active; _sr.release()
check("shared resource dropped at zero refs",
      _still and not _sr.active and not _sr.release())
with tempfile.TemporaryDirectory() as td:
    _lock_path = os.path.join(td, "gatorrent.lock")
    _l1, _l2 = SingleInstanceLock(_lock_path), SingleInstanceLock(_lock_path)
    check("single-instance lock excludes second holder",
          _l1.acquire() and not _l2.acquire())
    _l1.release()
    check("lock reacquirable after release", _l2.acquire())
    _l2.release()
    _link = os.path.join(td, "link.lock")
    os.symlink(_lock_path, _link)
    _refused = False
    try:
        SingleInstanceLock(_link).acquire()
    except OSError:
        _refused = True
    check("symlinked lock path refused", _refused)


failed = [n for n, ok in checks if not ok]
print(f"\n{len(checks) - len(failed)}/{len(checks)} passed")
raise SystemExit(1 if failed else 0)
