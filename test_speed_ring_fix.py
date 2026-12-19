#!/usr/bin/env python3
"""Verification probes for the triple-buffer + SPSC speed/economy fix.

Covers the five defects in gatorrent-p2p-speed-2026-12-03.md:

  1. Unit errors -- one canonical conversion (bytes/sec -> Mbps, x8/1e6).
  2. The ~1.3M Mbps corruption -- seconds (not hours) + per-siphon timers.
  3. The crack-for-speed crash -- apply_temporary_boost exists; GAT is
     only deducted after the boost applies.
  4. The economy never fed -- the ring feeds update_bandwidth_metrics /
     record_torrent_activity from the real path, and the siphon's DINO/CROC
     accrual helpers are actually called.
  5. Fake/simulated speed -- PoBW and URL siphons read the ring or report
     no data; nothing random or hardcoded feeds the economy.

Run:  python3 test_speed_ring_fix.py   (stdlib only; no Qt, no libtorrent,
no network, no downloads). Exit 0 when every probe passes.
"""

import os
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Keep test state out of the real ~/.eerie_torrenter home. This MUST be a
# plain assignment (not setdefault -- HOME is already set in the shell)
# and MUST happen before any gatorrent module is imported, because
# gatorrent_common computes STATE_HOME at import time.
_TEST_HOME = tempfile.mkdtemp(prefix="gatorrent-speed-test-")
os.environ["HOME"] = _TEST_HOME

from speed_ring import (  # noqa: E402
    SpeedRing,
    SpeedSnapshot,
    bytes_per_sec_to_mbps,
    kib_per_sec_to_mbps,
    megabytes_from_mbps_seconds,
)


class TestCanonicalUnits(unittest.TestCase):
    def test_probe_2m_bytes_per_sec_is_16_mbps(self):
        # The task's probe: 2,000,000 bytes/sec == 16 Mbps, everywhere.
        self.assertEqual(bytes_per_sec_to_mbps(2_000_000), 16.0)
        self.assertEqual(bytes_per_sec_to_mbps(500_000), 4.0)
        self.assertEqual(bytes_per_sec_to_mbps(0), 0.0)

    def test_kib_per_sec_matches(self):
        # 2,000,000 bytes/sec expressed as KiB/s is 1953.125 KiB/s.
        self.assertAlmostEqual(kib_per_sec_to_mbps(1953.125), 16.0)

    def test_megabytes_from_mbps_seconds(self):
        # 16 Mbps for 5 s = 10 MB (not 3600x that).
        self.assertEqual(megabytes_from_mbps_seconds(16.0, 5.0), 10.0)
        # 0.32 Mbps (the 2% siphon of 16 Mbps) for 5 s = 0.2 MB.
        self.assertAlmostEqual(megabytes_from_mbps_seconds(0.32, 5.0), 0.2)


class TestRingAndTripleBuffer(unittest.TestCase):
    def test_latest_is_complete_snapshot(self):
        ring = SpeedRing()
        self.assertIsNone(ring.latest())
        down, up, has_data = ring.latest_mbps()
        self.assertEqual((down, up, has_data), (0.0, 0.0, False))
        snap = ring.publish_bytes(2_000_000, 500_000, peers=4, download_id="t1")
        self.assertEqual(snap.download_mbps, 16.0)
        self.assertEqual(snap.upload_mbps, 4.0)
        self.assertEqual(snap.peers, 4)
        # Triple buffer: latest() returns the exact published snapshot.
        self.assertIs(ring.latest(), snap)
        self.assertEqual(ring.latest_mbps(), (16.0, 4.0, True))
        self.assertEqual(ring.drain(), [snap])
        self.assertEqual(ring.depth(), 0)

    def test_snapshot_is_immutable(self):
        snap = SpeedSnapshot(download_bytes_per_sec=2_000_000,
                             upload_bytes_per_sec=0)
        with self.assertRaises(Exception):
            snap.download_mbps = 999.0

    def test_ring_drops_oldest_never_blocks(self):
        ring = SpeedRing(capacity=4)
        for i in range(10):
            ring.publish_bytes((i + 1) * 125_000, 0)
        stats = ring.stats()
        self.assertEqual(stats["published_total"], 10)
        self.assertEqual(stats["dropped_total"], 6)
        # Latest is still complete and correct: 10 * 125,000 B/s = 10 Mbps.
        self.assertEqual(ring.latest_mbps(), (10.0, 0.0, True))


class TestSpeedManager(unittest.TestCase):
    def setUp(self):
        from download_speed_manager import DownloadSpeedManager
        self.mgr = DownloadSpeedManager(
            config_file=os.path.join(tempfile.mkdtemp(), "speed_config.json"))

    def test_publish_feeds_every_reader_with_16_mbps(self):
        snap = self.mgr.publish_torrent_speed("t1", 2_000_000, 500_000, peers=4)
        self.assertEqual(snap.download_mbps, 16.0)
        speeds = self.mgr.get_current_speeds()
        self.assertTrue(speeds["has_data"])
        self.assertEqual(speeds["download"], 16.0)
        self.assertEqual(speeds["upload"], 4.0)
        self.assertEqual(speeds["download_kbps"], 16000.0)
        self.assertEqual(speeds["download_bytes_per_sec"], 2_000_000.0)
        self.assertEqual(speeds["peers"], 4)
        # Not 2 (bytes/1e6), not 128, not 2000.
        self.assertNotEqual(speeds["download"], 2.0)

    def test_get_current_speeds_no_data(self):
        speeds = self.mgr.get_current_speeds()
        self.assertFalse(speeds["has_data"])
        self.assertEqual(speeds["download"], 0.0)
        self.assertEqual(speeds["upload"], 0.0)

    def test_apply_temporary_boost_exists_and_validates(self):
        self.assertTrue(hasattr(self.mgr, "apply_temporary_boost"))
        info = self.mgr.apply_temporary_boost(5.0, 300)
        self.assertTrue(info["success"])
        self.assertEqual(self.mgr.get_active_boost_mbps(), 5.0)
        with self.assertRaises(ValueError):
            self.mgr.apply_temporary_boost(0, 300)
        with self.assertRaises(ValueError):
            self.mgr.apply_temporary_boost(5.0, 0)
        with self.assertRaises(ValueError):
            self.mgr.apply_temporary_boost(-1.0, 60)

    def test_effective_rate_limit_is_measured_plus_boost(self):
        self.mgr.apply_temporary_boost(5.0, 300)
        # 2,000,000 B/s measured + 5 Mbps (625,000 B/s) = 2,625,000 B/s.
        self.assertEqual(
            self.mgr.effective_download_rate_limit_bps(2_000_000), 2_625_000)
        # No measurement yet: unlimited (a limit of just the boost would
        # CAP a fresh download to the boost size).
        self.assertEqual(self.mgr.effective_download_rate_limit_bps(0), 0)
        # No boost: unlimited.
        mgr2 = self.mgr
        mgr2.active_boosts = []
        self.assertEqual(mgr2.effective_download_rate_limit_bps(2_000_000), 0)

    def test_economy_is_fed_from_the_real_path(self):
        from dino_croc_economics import DinoEconomicsEngine
        engine = DinoEconomicsEngine({})
        client_id = "probe_client"
        self.mgr.attach_economics_engine(engine, client_id)
        # Three publishes 1 second apart. The first publish only establishes
        # the baseline; the engine's first update_bandwidth_metrics call
        # registers the client (last_update=now), so only the third publish
        # accrues over a real ~1 s interval -- that is a pre-existing engine
        # quirk (the first second of a download earns ~0; negligible live,
        # where publishes continue every second for the whole download).
        self.mgr.publish_torrent_speed("t1", 2_000_000, 500_000)
        time.sleep(1.05)
        self.mgr.publish_torrent_speed("t1", 2_000_000, 500_000)
        time.sleep(1.05)
        self.mgr.publish_torrent_speed("t1", 2_000_000, 500_000)
        self.mgr.flush_economy()  # samples batch up to 30 s live
        summary = engine.get_client_economics_summary(client_id)
        # Summary shape: token_balances: {dino, croc, ...}.
        dino = summary.get("token_balances", {}).get("dino", 0.0)
        # 16 Mbps down (~2 MB/s) + 4 Mbps up (~0.5 MB/s) for ~1 s earns
        # roughly (2*0.001 + 0.5*0.002) * 0.8867 ~= 0.0027 DINO.
        self.assertGreater(dino, 0.001, f"economy not fed: {summary}")
        # Completion path (CROC milestone): 100 MB download earns 10 CROC.
        result = self.mgr.record_torrent_completion(
            "a" * 40, "Probe Torrent", "download", 100 * 1024 * 1024, 600, 3)
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result.get("croc_earned", 0.0), 10.0)


class TestSiphonTimeFix(unittest.TestCase):
    def test_two_siphons_same_tick_get_real_durations(self):
        from egging_siphon_system import EggingSiphonManager
        from luck_sparkles_system import LuckSparklesSystem
        tmp = tempfile.mkdtemp()
        luck = LuckSparklesSystem(data_file=os.path.join(tmp, "luck.json"))
        mgr = EggingSiphonManager("probe_user")
        mgr.connect_luck_system(luck, "probe_client")
        try:
            # 16 Mbps download at the 2% siphon rate = 0.32 Mbps siphon.
            s1 = mgr.add_download_siphon("dl1", "T1", 100.0, 16.0)
            s2 = mgr.add_download_siphon("dl2", "T2", 100.0, 16.0)
            self.assertAlmostEqual(s1["siphon_speed"], 0.32)
            self.assertAlmostEqual(s2["siphon_speed"], 0.32)
            # Simulate a 5-second cycle for BOTH siphons in one tick.
            now = time.time()
            for info in (s1, s2):
                info["last_update"] = now - 5.0
            cycle_mb = megabytes_from_mbps_seconds(0.32, 5.0)  # 0.2 MB
            mgr.update_siphon_progress(s1["siphon_id"], cycle_mb)
            mgr.update_siphon_progress(s2["siphon_id"], cycle_mb)
            history = luck.contribution_history["probe_client"]
            self.assertEqual(len(history), 2)
            for record in history:
                # ~0.32 Mbps, NOT ~1.3M Mbps; duration ~5 s, not ~0.0005 s.
                self.assertLess(record.bandwidth_contributed_mbps, 1.0)
                self.assertGreater(record.duration_seconds, 4.0)
            # Total MB recorded is ~0.4 MB, not ~1024x that.
            stats = luck.get_client_luck_info("probe_client")
            self.assertAlmostEqual(stats["total_bandwidth_mb"], 0.4, places=1)
        finally:
            mgr.stop_monitoring()
            luck.shutdown()

    def test_siphon_accrues_dino_croc_from_real_bandwidth(self):
        from egging_siphon_system import EggingSiphonManager
        mgr = EggingSiphonManager("probe_user")
        try:
            seed = mgr.add_seeding_siphon("tor1", "Seed", 4.0)
            dl = mgr.add_download_siphon("dl1", "DL", 100.0, 16.0)
            mgr.update_siphon_progress(seed["siphon_id"], 10.0)
            mgr.update_siphon_progress(dl["siphon_id"], 10.0)
            self.assertGreater(getattr(mgr, "total_dino_earned", 0.0), 0.0)
            self.assertGreater(getattr(mgr, "total_croc_earned", 0.0), 0.0)
        finally:
            mgr.stop_monitoring()

    def test_monitoring_loop_consumes_ring(self):
        # End-to-end consumer path: the siphon monitoring thread (the SPSC
        # consumer) reads the ring every 5 s and accrues real DINO/CROC.
        from egging_siphon_system import EggingSiphonManager
        mgr = EggingSiphonManager("probe_user")
        try:
            ring = SpeedRing()
            mgr.attach_speed_ring(ring)
            mgr.add_download_siphon("dl1", "DL", 100.0, 16.0)
            mgr.add_seeding_siphon("tor1", "Seed", 4.0)
            mgr.start_monitoring()
            # Publish 16 Mbps down / 4 Mbps up once a second, like the
            # libtorrent poller does, for just over one 5 s tick.
            for _ in range(7):
                ring.publish_bytes(2_000_000, 500_000, peers=4)
                time.sleep(1.0)
            self.assertGreater(mgr.total_bandwidth_contributed, 0.0)
            self.assertGreater(getattr(mgr, "total_croc_earned", 0.0), 0.0)
            self.assertGreater(getattr(mgr, "total_dino_earned", 0.0), 0.0)
        finally:
            mgr.stop_monitoring()

    def test_url_siphon_reports_no_data_without_measurement(self):
        from egging_siphon_system import EggingSiphonManager
        mgr = EggingSiphonManager("probe_user")
        try:
            # No ring attached, no measurement: idle at 0, never a
            # hardcoded per-platform "estimate" (YouTube 2.0 etc.).
            s = mgr.add_url_download_siphon(
                "https://www.youtube.com/watch?v=x", "youtube", 50.0)
            self.assertEqual(s["siphon_speed"], 0.0)
            self.assertEqual(s["status"], "waiting_for_speed")
            # With a ring carrying 16 Mbps, the same call uses real speed.
            ring = SpeedRing()
            ring.publish_bytes(2_000_000, 0)
            mgr.attach_speed_ring(ring)
            s2 = mgr.add_url_download_siphon(
                "https://www.youtube.com/watch?v=y", "youtube", 50.0)
            self.assertAlmostEqual(s2["siphon_speed"], 0.32)
            self.assertEqual(s2["status"], "active")
        finally:
            mgr.stop_monitoring()


class TestCrackForSpeed(unittest.TestCase):
    def test_gat_not_deducted_when_boost_cannot_apply(self):
        from integrated_egging_node_system import CompleteEggingSystem
        system = CompleteEggingSystem("probe_user")
        # Give the egging system a known GAT balance.
        system.egging_system.gat_balance = 10.0
        # No speed manager at all: crack must fail WITHOUT deducting.
        system.speed_manager = None
        result = system.crack_eggs_for_speed_boost(2.0)
        self.assertFalse(result["success"])
        self.assertEqual(system.egging_system.gat_balance, 10.0)

    def test_gat_deducted_only_after_boost_applies(self):
        from integrated_egging_node_system import CompleteEggingSystem
        from download_speed_manager import DownloadSpeedManager
        system = CompleteEggingSystem("probe_user")
        system.egging_system.gat_balance = 10.0
        system.speed_manager = DownloadSpeedManager(
            config_file=os.path.join(tempfile.mkdtemp(), "speed_config.json"))
        before = system.egging_system.gat_balance
        result = system.crack_eggs_for_speed_boost(2.0)
        self.assertTrue(result["success"], result)
        self.assertEqual(system.egging_system.gat_balance, before - 2.0)
        # And the boost really is recorded on the manager (no AttributeError).
        self.assertGreater(system.speed_manager.get_active_boost_mbps(), 0.0)

    def test_boost_failure_does_not_deduct(self):
        from integrated_egging_node_system import CompleteEggingSystem

        class BrokenManager:
            def apply_temporary_boost(self, *a, **k):
                raise RuntimeError("boom")

        system = CompleteEggingSystem("probe_user")
        system.egging_system.gat_balance = 10.0
        system.speed_manager = BrokenManager()
        result = system.crack_eggs_for_speed_boost(2.0)
        self.assertFalse(result["success"])
        self.assertEqual(system.egging_system.gat_balance, 10.0)


class TestPoBWNoFakeSpeed(unittest.TestCase):
    def test_no_data_returns_zero_not_random(self):
        from pobw_consensus_integration import POBWConsensusIntegration

        class FakeApp:
            speed_manager = None

        integ = POBWConsensusIntegration(main_app_instance=FakeApp())
        try:
            down, up = integ._get_network_speeds()
            self.assertEqual((down, up), (0.0, 0.0))
            self.assertFalse(integ.network_speeds_simulated)
        finally:
            try:
                integ.pobw_system.stop_clean_pobw_system()
            except Exception:
                pass

    def test_real_ring_speed_flows_to_pobw(self):
        from pobw_consensus_integration import POBWConsensusIntegration
        from download_speed_manager import DownloadSpeedManager

        class FakeApp:
            def __init__(self):
                self.speed_manager = DownloadSpeedManager(
                    config_file=os.path.join(tempfile.mkdtemp(), "s.json"))
                self.speed_manager.publish_torrent_speed(
                    "t1", 2_000_000, 500_000, peers=4)

        integ = POBWConsensusIntegration(main_app_instance=FakeApp())
        try:
            down, up = integ._get_network_speeds()
            # 16 Mbps down / 4 Mbps up, in kbps.
            self.assertEqual(down, 16000.0)
            self.assertEqual(up, 4000.0)
        finally:
            try:
                integ.pobw_system.stop_clean_pobw_system()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
