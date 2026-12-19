"""Waste-audit regressions: bandwidth speedtest, luck saves, siphon cycles.

Covers (2026-12-12 audit, high findings):
1. start_bandwidth_monitoring() never runs a speed test and never
   stacks timers; run_speed_test() is explicit-only, single-flight,
   and cached.
2. Luck: zero-bandwidth contributions record nothing, saves batch over
   >= 60 s (coalesced), clients/history are capped.
3. Egging siphon: per-cycle luck add_contribution only when the cycle
   actually moved bandwidth (> 0).

Qt/speedtest/psutil are stubbed so this runs headless anywhere:
    python3 test_waste_bandwidth_luck.py
"""
import inspect
import json
import math
import os
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest

ROOT = pathlib.Path(__file__).parent
sys.path.insert(0, str(ROOT))


# --------------------------------------------------------------------------
# Stubs (installed before importing the modules under test)
# --------------------------------------------------------------------------
class FakeSignal:
    def __init__(self):
        self.emitted = []
        self.connected = []

    def emit(self, *args):
        self.emitted.append(args)

    def connect(self, slot):
        self.connected.append(slot)


class FakePyqtSignal:
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        key = f"_fake_signal_{id(self)}"
        if key not in obj.__dict__:
            obj.__dict__[key] = FakeSignal()
        return obj.__dict__[key]


class FakeQTimer:
    instances = []

    def __init__(self, parent=None):
        self.timeout = FakeSignal()
        self.starts = []
        self._active = False
        FakeQTimer.instances.append(self)

    def start(self, interval=None):
        self.starts.append(interval)
        self._active = True

    def stop(self):
        self._active = False

    def isActive(self):
        return self._active


class FakeQObject:
    def __init__(self, parent=None):
        pass


def _install_stubs():
    qtcore = types.SimpleNamespace(
        QObject=FakeQObject, QTimer=FakeQTimer,
        pyqtSignal=lambda *a, **k: FakePyqtSignal(), Qt=object)
    pyqt5 = types.ModuleType("PyQt5")
    pyqt5.QtCore = qtcore
    pyqt5.QtWidgets = types.SimpleNamespace()
    sys.modules.setdefault("PyQt5", pyqt5)
    sys.modules.setdefault("requests", types.ModuleType("requests"))
    sys.modules.setdefault("psutil", types.ModuleType("psutil"))

    gat = types.ModuleType("gat_egging_system")
    gat.GATEggingSystem = lambda client_id: types.SimpleNamespace()
    gat.GATCoinSystem = lambda: types.SimpleNamespace()
    sys.modules.setdefault("gat_egging_system", gat)

    integrated = types.ModuleType("integrated_egging_node_system")
    integrated.CompleteEggingSystem = lambda user_id: types.SimpleNamespace()
    sys.modules.setdefault("integrated_egging_node_system", integrated)

    vps = types.ModuleType("client_vps_integration")
    vps.VPSClientIntegration = lambda: types.SimpleNamespace()
    sys.modules.setdefault("client_vps_integration", vps)


class FakeSpeedtest:
    """Controllable stand-in for the speedtest package."""
    instances = 0
    block_event = None   # if set, download() waits on it
    fail = False
    download_bps = 100_000_000
    upload_bps = 50_000_000

    def __init__(self):
        FakeSpeedtest.instances += 1

    def get_best_server(self):
        pass

    def download(self):
        if FakeSpeedtest.block_event is not None:
            FakeSpeedtest.block_event.wait(timeout=5)
        if FakeSpeedtest.fail:
            raise RuntimeError("fake speedtest failure")
        return FakeSpeedtest.download_bps

    def upload(self):
        return FakeSpeedtest.upload_bps

    @classmethod
    def reset(cls):
        cls.instances = 0
        cls.block_event = None
        cls.fail = False


_install_stubs()
_speedtest_mod = types.ModuleType("speedtest")
_speedtest_mod.Speedtest = FakeSpeedtest
sys.modules["speedtest"] = _speedtest_mod

import bandwidth_contribution  # noqa: E402
import egging_siphon_system  # noqa: E402
import luck_sparkles_system  # noqa: E402
from bandwidth_contribution import BandwidthContributionSystem  # noqa: E402
from egging_siphon_system import EggingSiphonManager  # noqa: E402
from luck_sparkles_system import LuckSparklesSystem  # noqa: E402


# --------------------------------------------------------------------------
# 1. Bandwidth: no automatic speedtest, no timer stacking, cache
# --------------------------------------------------------------------------
class BandwidthMonitoringTest(unittest.TestCase):
    def setUp(self):
        FakeSpeedtest.reset()
        FakeQTimer.instances = []
        self.system = BandwidthContributionSystem()

    def test_start_monitoring_never_runs_speedtest_or_stacks_timers(self):
        for _ in range(3):
            self.system.start_bandwidth_monitoring()
        self.assertEqual(FakeSpeedtest.instances, 0)
        self.assertIsNone(self.system.speed_test_timer)
        # Exactly the two monitoring timers, each started once.
        self.assertEqual(len(FakeQTimer.instances), 2)
        self.assertEqual(self.system.server_stats_timer.starts, [60000])
        self.assertEqual(self.system.torrent_cleanup_timer.starts, [15000])
        # Stop/start reuses the same timer objects (no stacking).
        self.system.stop_bandwidth_monitoring()
        self.system.start_bandwidth_monitoring()
        self.assertEqual(len(FakeQTimer.instances), 2)
        self.assertEqual(FakeSpeedtest.instances, 0)

    def test_no_periodic_speedtest_in_source(self):
        start_src = inspect.getsource(
            BandwidthContributionSystem.start_bandwidth_monitoring)
        self.assertNotIn("self.run_speed_test", start_src)
        self.assertNotIn("speedtest.Speedtest", start_src)
        module_src = (ROOT / "bandwidth_contribution.py").read_text()
        self.assertNotIn("speed_test_timer.start", module_src)
        self.assertNotIn("30 * 60 * 1000", module_src)

    def test_explicit_speedtest_is_cached(self):
        self.assertTrue(self.system.run_speed_test())
        self.system._speed_test_thread.join(timeout=5)
        self.assertEqual(FakeSpeedtest.instances, 1)
        self.assertEqual(self.system.bandwidth_measured.emitted,
                         [(50.0, 100.0)])
        # Within the cache window: no new test, cached result reported.
        self.assertFalse(self.system.run_speed_test())
        self.assertEqual(FakeSpeedtest.instances, 1)
        # force=True bypasses the cache (still explicit).
        self.assertTrue(self.system.run_speed_test(force=True))
        self.system._speed_test_thread.join(timeout=5)
        self.assertEqual(FakeSpeedtest.instances, 2)

    def test_speedtest_single_flight(self):
        FakeSpeedtest.block_event = threading.Event()
        self.assertTrue(self.system.run_speed_test())
        # Wait until the worker is inside the fake test.
        deadline = time.time() + 5
        while FakeSpeedtest.instances == 0 and time.time() < deadline:
            time.sleep(0.01)
        self.assertFalse(self.system.run_speed_test())
        self.assertFalse(self.system.run_speed_test(force=True))
        FakeSpeedtest.block_event.set()
        self.system._speed_test_thread.join(timeout=5)
        self.assertEqual(FakeSpeedtest.instances, 1)

    def test_speedtest_failure_is_cached_briefly(self):
        FakeSpeedtest.fail = True
        self.assertTrue(self.system.run_speed_test())
        self.system._speed_test_thread.join(timeout=5)
        self.assertEqual(FakeSpeedtest.instances, 1)
        self.assertFalse(self.system.run_speed_test())
        self.assertEqual(FakeSpeedtest.instances, 1)
        self.assertTrue(self.system.run_speed_test(force=True))
        self.system._speed_test_thread.join(timeout=5)
        self.assertEqual(FakeSpeedtest.instances, 2)


# --------------------------------------------------------------------------
# 2. Luck: zero-skip, batched saves, caps
# --------------------------------------------------------------------------
class LuckWasteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data_file = os.path.join(self.tmp.name, "luck.json")
        self.luck = LuckSparklesSystem(data_file=self.data_file)
        self.addCleanup(self.luck.shutdown)
        self.writes = 0
        real_write = self.luck._write_data

        def counting_write():
            self.writes += 1
            real_write()

        self.luck._write_data = counting_write

    def test_zero_bandwidth_contribution_records_nothing(self):
        for bw, dur in [(0.0, 5.0), (-1.0, 5.0), (math.nan, 5.0),
                        (math.inf, 5.0), (10.0, 0.0), (10.0, -5.0)]:
            self.assertEqual(
                self.luck.add_contribution("idle", bw, dur, 2.0), 0.0)
        self.assertNotIn("idle", self.luck.clients)
        self.assertNotIn("idle", self.luck.contribution_history)
        self.assertFalse(self.luck._save_pending)
        self.assertEqual(self.luck._save_queue.qsize(), 0)
        self.assertFalse(os.path.exists(self.data_file))

        # Zero cycles for a real client change nothing either.
        self.luck.add_contribution("real", 10.0, 3600.0, 2.0)
        weight = self.luck.clients["real"].total_contribution_weight
        self.luck.add_contribution("real", 0.0, 5.0, 2.0)
        self.assertEqual(len(self.luck.contribution_history["real"]), 1)
        self.assertEqual(
            self.luck.clients["real"].total_contribution_weight, weight)

    def test_saves_batch_over_at_least_60s_and_coalesce(self):
        self.assertGreaterEqual(
            LuckSparklesSystem.SAVE_MIN_INTERVAL_SECONDS, 60.0)
        self.assertGreaterEqual(self.luck.save_min_interval_seconds, 60.0)
        # Shorten only this instance's window to observe the batching.
        self.luck.save_min_interval_seconds = 0.5
        for _ in range(20):
            self.luck.add_contribution("busy", 10.0, 5.0, 2.0)
        # Coalesced: at most one queued save, and no write yet.
        self.assertLessEqual(self.luck._save_queue.qsize(), 1)
        self.assertEqual(self.writes, 0)
        time.sleep(0.9)
        self.assertEqual(self.writes, 1)  # one write for the whole burst
        # flush() forces the next batch out immediately.
        self.luck.add_contribution("busy", 10.0, 5.0, 2.0)
        self.assertTrue(self.luck.flush(timeout=5))
        self.assertEqual(self.writes, 2)
        with open(self.data_file) as f:
            data = json.load(f)
        self.assertEqual(len(data["contribution_history"]["busy"]), 21)

    def test_clients_and_history_capped(self):
        self.luck.MAX_CLIENTS = 5
        self.luck.MAX_HISTORY_PER_CLIENT = 10
        for i in range(8):
            self.luck.register_client(f"client-{i}")
        self.assertEqual(len(self.luck.clients), 5)
        self.assertIn("client-7", self.luck.clients)
        self.assertNotIn("client-0", self.luck.clients)

        for _ in range(25):
            self.luck.add_contribution("client-7", 10.0, 3600.0, 2.0)
        self.assertEqual(len(self.luck.contribution_history["client-7"]), 10)
        # Totals still cover every contribution, capped history or not.
        self.assertAlmostEqual(
            self.luck.clients["client-7"].total_contribution_weight,
            25 * 10.0 * 2.0)

    def test_eviction_keeps_pool_weight_exact(self):
        self.luck.MAX_CLIENTS = 3
        for name in ("a", "b", "c"):
            self.luck.add_contribution(name, 10.0, 3600.0, 2.0)
        # Make "a" the least recently updated, then force an eviction.
        self.luck.clients["a"].last_updated -= 1000
        self.luck.register_client("d")
        self.assertNotIn("a", self.luck.clients)
        self.assertAlmostEqual(
            self.luck.total_pool_weight,
            sum(s.total_contribution_weight
                for s in self.luck.clients.values()))

    def test_load_enforces_caps_and_drops_zero_records(self):
        now = time.time()
        clients = {
            f"c{i}": {"total_contribution_weight": 1.0,
                      "last_updated": now + i}
            for i in range(LuckSparklesSystem.MAX_CLIENTS + 10)
        }
        newest = f"c{LuckSparklesSystem.MAX_CLIENTS + 9}"
        history = ([{"timestamp": now, "bandwidth_contributed_mbps": 0.0,
                     "duration_seconds": 5.0, "siphon_percentage": 2.0,
                     "contribution_weight": 0.0}] * 20
                   + [{"timestamp": now, "bandwidth_contributed_mbps": 5.0,
                       "duration_seconds": 5.0, "siphon_percentage": 2.0,
                       "contribution_weight": 0.1}] * 150)
        with open(self.data_file, "w") as f:
            json.dump({"clients": clients,
                       "contribution_history": {newest: history,
                                                "ghost": history},
                       "total_pool_weight": 999999.0}, f)
        loaded = LuckSparklesSystem(data_file=self.data_file)
        self.addCleanup(loaded.shutdown)
        self.assertEqual(len(loaded.clients),
                         LuckSparklesSystem.MAX_CLIENTS)
        self.assertIn(newest, loaded.clients)
        self.assertNotIn("ghost", loaded.contribution_history)
        records = loaded.contribution_history[newest]
        self.assertEqual(len(records),
                         LuckSparklesSystem.MAX_HISTORY_PER_CLIENT)
        self.assertTrue(all(r.bandwidth_contributed_mbps > 0
                            for r in records))
        self.assertAlmostEqual(loaded.total_pool_weight,
                               float(LuckSparklesSystem.MAX_CLIENTS))


# --------------------------------------------------------------------------
# 3. Egging siphon: add_contribution only when bandwidth > 0
# --------------------------------------------------------------------------
class RecordingLuck:
    def __init__(self):
        self.calls = []

    def add_contribution(self, client_id, bandwidth_mbps,
                         duration_seconds, siphon_percentage):
        self.calls.append((client_id, bandwidth_mbps,
                           duration_seconds, siphon_percentage))
        return 0.0


class EggingSiphonWasteTest(unittest.TestCase):
    def setUp(self):
        self.manager = object.__new__(EggingSiphonManager)
        m = self.manager
        m.user_id = "user"
        m.client_id = "client-1"
        m.siphon_percentage = 2.0
        m.speed_ring = None
        m.egging_system = None
        m.vps_integration = None
        m.luck_system = RecordingLuck()
        m.total_bandwidth_contributed = 0.0
        m.current_download_siphon = 0.0
        m.current_seeding_siphon = 0.0
        m.max_download_speed = 5.0
        m.max_seeding_speed = 5.0
        now = time.time()
        m.active_siphons = {
            "s1": {"siphon_id": "s1", "type": "download",
                   "siphon_speed": 0.0, "bandwidth_contributed": 0.0,
                   "last_update": now - 5.0, "last_activity": now - 100.0,
                   "created_at": now - 100.0},
        }

    def test_idle_cycles_record_no_contribution(self):
        info = self.manager.active_siphons["s1"]
        for bw in (0.0, -1.0, math.nan, math.inf):
            before_update = info["last_update"]
            self.manager.update_siphon_progress("s1", bw)
            # Cycle clock advances; nothing else does.
            self.assertGreaterEqual(info["last_update"], before_update)
            self.assertEqual(info["bandwidth_contributed"], 0.0)
        self.assertEqual(self.manager.luck_system.calls, [])
        self.assertEqual(self.manager.total_bandwidth_contributed, 0.0)
        # Expiry clock untouched by idle cycles.
        self.assertLess(info["last_activity"], time.time() - 90)

    def test_positive_cycle_records_one_contribution(self):
        self.manager.update_siphon_progress("s1", 2.5)  # MB over ~5 s
        calls = self.manager.luck_system.calls
        self.assertEqual(len(calls), 1)
        client_id, mbps, duration, pct = calls[0]
        self.assertEqual(client_id, "client-1")
        self.assertGreaterEqual(duration, 5.0)
        self.assertAlmostEqual(mbps, 2.5 * 8 / duration)
        self.assertEqual(pct, 2.0)
        self.assertEqual(self.manager.total_bandwidth_contributed, 2.5)

    def test_process_cycle_zero_speed_no_contribution(self):
        info = self.manager.active_siphons["s1"]
        self.manager._process_siphon_cycle(info, time.time())
        self.assertEqual(self.manager.luck_system.calls, [])
        self.assertEqual(self.manager.total_bandwidth_contributed, 0.0)

        # Same cycle with real speed: exactly one contribution.
        info["siphon_speed"] = 8.0  # Mbps
        info["last_update"] = time.time() - 5.0
        self.manager._process_siphon_cycle(info, time.time())
        self.assertEqual(len(self.manager.luck_system.calls), 1)
        self.assertGreater(self.manager.total_bandwidth_contributed, 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
