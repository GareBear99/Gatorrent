#!/usr/bin/env python3
"""Proof tests for the loader lock-up fix (2026-12-03).

The bug: every loaded movie kept a live TorrentWorker + DownloadItem
doing a full UI update EVERY SECOND forever (even while seeding), each
emission running handle.torrent_file() + an O(n) scan of
app.cfg['downloads'] per widget, plus setText calls that invalidate the
scroll-area layout. refresh_logs re-read the unbounded session log every
2 s. The siphon manager's _cleanup_expired_siphons could never fire
(last_update was refreshed every 5 s by the monitoring loop). After ~a
week with a few dozen movies the UI thread starved and the app locked;
clearing the loader to empty fixed it instantly.

These tests prove the fix, without Qt widgets, libtorrent handles or a
network (stdlib + the real Main.py module under QT_QPA_PLATFORM=offscreen):

  1. Seeding progress is throttled (10 s cadence), downloading keeps the
     1 s cadence, a state change always emits, a material move emits.
  2. update_egging_status reads contributions O(1) (no cfg scan) and no
     longer logs [SIPHON_INDIVIDUAL] once a second per widget.
  3. refresh_logs reads only the tail of the log (correct lines, and far
     faster than a full read at 1M lines).
  4. log_event rotates the session log by size inside the session.
  5. Siphon dedupe: re-adding a download/seeding siphon keeps exactly one
     entry. Siphon expiry: an idle siphon past its timeout IS removed by
     cleanup (the case the investigation proved was dead). A moving
     siphon survives. remove_siphons_for_download removes a download's
     siphons (the deletion hook).
  6. SoundCloud sets regression: is_playlist_url still routes /sets/ to
     the playlist path (the fix did not touch those paths).

Run:  python3 test_loader_lockup_fix.py
Exit 0 when every probe passes.
"""

import inspect
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Keep test state out of the real ~/.eerie_torrenter home. This MUST be a
# plain assignment (not setdefault -- HOME is already set in the shell)
# and MUST happen before any gatorrent module is imported, because
# gatorrent_common computes STATE_HOME at import time.
_TEST_HOME = tempfile.mkdtemp(prefix="gatorrent-lockup-test-")
os.environ["HOME"] = _TEST_HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import Main  # noqa: E402
from egging_siphon_system import EggingSiphonManager  # noqa: E402


class _FakeClock:
    """Controllable clock for the throttle test (patch time.time)."""

    def __init__(self, start=1_000_000.0):
        self.now = start

    def time(self):
        return self.now


def _bare_worker():
    """A TorrentWorker without __init__ (no Qt/QThread start): the
    throttle method only touches _last_ui_publish_time,
    _last_ui_published and _publish_progress, so a bare instance with
    those set is enough to exercise the REAL method code."""
    w = Main.TorrentWorker.__new__(Main.TorrentWorker)
    w._last_ui_publish_time = 0.0
    w._last_ui_published = None
    emitted = []
    w._publish_progress = lambda pct, state, down, up, peers: emitted.append(
        (pct, state, down, up, peers))
    return w, emitted


class TestSeedingThrottle(unittest.TestCase):
    def test_seeding_emits_at_most_every_10s(self):
        w, emitted = _bare_worker()
        clock = _FakeClock()
        with mock.patch("time.time", clock.time):
            # 60 s of seeding at 1 Hz, pct pegged at 100, no movement.
            for second in range(60):
                clock.now = 1_000_000.0 + second
                Main.TorrentWorker._publish_progress_throttled(
                    w, 100.0, "seeding", 0.0, 320.0, 12)
        # Old code: 60 emissions (one per second, forever).
        # New code: first emission + one every 10 s = 6.
        self.assertEqual(len(emitted), 6,
                         f"seeding 60 s should emit 6x, got {len(emitted)}")

    def test_downloading_keeps_1s_cadence(self):
        w, emitted = _bare_worker()
        clock = _FakeClock()
        with mock.patch("time.time", clock.time):
            for second in range(10):
                clock.now = 1_000_000.0 + second
                Main.TorrentWorker._publish_progress_throttled(
                    w, 50.0 + second * 0.1, "downloading", 500.0, 0.0, 8)
        # Downloading keeps the 1 s cadence (pct moves >= 0.5 only every
        # 5 s here, so the 1 s interval is what drives it): 10 emissions.
        self.assertEqual(len(emitted), 10)

    def test_state_change_always_emits_immediately(self):
        w, emitted = _bare_worker()
        clock = _FakeClock()
        with mock.patch("time.time", clock.time):
            Main.TorrentWorker._publish_progress_throttled(
                w, 100.0, "seeding", 0.0, 320.0, 12)
            clock.now += 0.5  # well inside the 10 s seeding interval
            Main.TorrentWorker._publish_progress_throttled(
                w, 100.0, "finished", 0.0, 0.0, 0)
        self.assertEqual(len(emitted), 2)
        self.assertEqual(emitted[1][1], "finished")

    def test_material_move_emits_inside_interval(self):
        w, emitted = _bare_worker()
        clock = _FakeClock()
        with mock.patch("time.time", clock.time):
            Main.TorrentWorker._publish_progress_throttled(
                w, 50.0, "downloading", 500.0, 0.0, 8)
            clock.now += 0.5
            # pct jumps 0.6 (>= 0.5) -- a material move, emits at once.
            Main.TorrentWorker._publish_progress_throttled(
                w, 50.6, "downloading", 500.0, 0.0, 8)
        self.assertEqual(len(emitted), 2)

    def test_speed_ring_is_not_throttled(self):
        # The throttle only gates _publish_progress (the UI signal). The
        # speed ring is fed by a separate publish_torrent_speed call in
        # the run loop, which the throttle does not touch -- verify the
        # run loop still calls it every iteration (static check).
        src = inspect.getsource(Main.TorrentWorker.run)
        self.assertIn("publish_torrent_speed", src)
        self.assertIn("_publish_progress_throttled", src)


class TestEggingStatusO1(unittest.TestCase):
    def test_contributions_lookup_is_o1(self):
        src = inspect.getsource(Main.DownloadItem.update_egging_status)
        # O(1): direct read off the widget's own download dict.
        self.assertIn("self.download.get('contributions'", src)
        # The O(n) scan is gone from this method.
        self.assertNotIn("cfg.get('downloads'", src)
        self.assertNotIn("for download in downloads", src)

    def test_no_per_second_siphon_individual_log(self):
        src = inspect.getsource(Main.DownloadItem.update_egging_status)
        self.assertNotIn("SIPHON_INDIVIDUAL", src)

    def test_egging_status_settext_is_change_guarded(self):
        src = inspect.getsource(Main.DownloadItem.update_egging_status)
        self.assertIn("egging_status_lbl.text() != status_text", src)


class TestOnProgressGuards(unittest.TestCase):
    def test_on_progress_skips_offscreen_and_guards_settext(self):
        src = inspect.getsource(Main.DownloadItem.on_progress)
        self.assertIn("visibleRegion().isEmpty()", src)
        self.assertIn("progress.format() != new_format", src)
        self.assertIn("stats_lbl.text() != new_stats", src)

    def test_torrent_file_info_is_cached(self):
        src = inspect.getsource(Main.DownloadItem.get_torrent_file_info)
        self.assertIn("_torrent_file_info_cache", src)
        self.assertIn("_torrent_file_info_from_handle", src)


class TestRefreshLogsTail(unittest.TestCase):
    def test_tail_is_correct_and_fast(self):
        # Build a 1,000,000-line log (~57 MB) -- the size the
        # investigation benchmarked at 0.35 s / 18% of the UI thread for
        # a full read, and 1.93 s / 97% at 3M lines.
        tmp = tempfile.mkdtemp(prefix="gat-log-tail-")
        path = os.path.join(tmp, "session_1.log")
        n_lines = 1_000_000
        with open(path, "w") as f:
            for i in range(n_lines):
                f.write(f"[2026-12-03 05:00:00] [SPEED] line {i} "
                        f"padding-padding-padding-padding\n")
        size_mb = os.path.getsize(path) / (1024 * 1024)

        t0 = time.perf_counter()
        with open(path, "r") as f:
            full = f.readlines()
        full_s = time.perf_counter() - t0

        t0 = time.perf_counter()
        tail = Main._read_log_tail(path)
        tail_s = time.perf_counter() - t0

        # Correctness: the tail is the file's last lines (complete lines
        # only -- a partial first line from the seek is discarded).
        self.assertTrue(len(tail) > 0)
        self.assertEqual(tail[-1].strip(), full[-1].strip())
        self.assertEqual(tail[-2].strip(), full[-2].strip())
        # The tail is a small fraction of the file (last ~200 KB).
        self.assertLess(len(tail), len(full) // 10)
        # Speed: the tail read is a small fraction of the full read.
        print(f"\n  log {size_mb:.1f} MB / {n_lines:,} lines: "
              f"full read {full_s:.3f} s, tail read {tail_s:.3f} s "
              f"({full_s / max(tail_s, 1e-9):.0f}x faster, "
              f"{len(tail):,} lines returned)")
        self.assertLess(tail_s, full_s / 5)

    def test_tail_handles_short_file(self):
        tmp = tempfile.mkdtemp(prefix="gat-log-tail-short-")
        path = os.path.join(tmp, "session_1.log")
        with open(path, "w") as f:
            f.write("line one\nline two\n")
        self.assertEqual(Main._read_log_tail(path), ["line one", "line two"])
        self.assertEqual(Main._read_log_tail(os.path.join(tmp, "missing.log")), [])


class TestLogRotation(unittest.TestCase):
    def test_log_event_rotates_by_size(self):
        tmp = tempfile.mkdtemp(prefix="gat-log-rotate-")
        s1 = os.path.join(tmp, "session_1.log")
        s2 = os.path.join(tmp, "session_2.log")
        with open(s1, "w") as f:
            f.write("X" * 5000 + "\n")

        old_logs_dir = Main.LOGS_DIR
        old_log_file = Main.LOG_FILE
        old_cap = Main.LOG_ROTATE_MAX_BYTES
        old_check = Main._log_rotate_last_check
        try:
            Main.LOGS_DIR = tmp
            Main.LOG_FILE = s1
            Main.LOG_ROTATE_MAX_BYTES = 1024
            Main._log_rotate_last_check = 0.0
            Main.log_event("[TEST] rotation probe")
            # session_1.log was rotated away: the old content is now in
            # session_2.log and session_1.log is just the fresh header.
            self.assertTrue(os.path.exists(s2),
                            "rotated content should be in session_2.log")
            self.assertLess(os.path.getsize(s1), 1024)
            with open(s1) as f:
                self.assertIn("New session started", f.read())
            with open(s2) as f:
                self.assertIn("X" * 100, f.read())
        finally:
            Main.LOGS_DIR = old_logs_dir
            Main.LOG_FILE = old_log_file
            Main.LOG_ROTATE_MAX_BYTES = old_cap
            Main._log_rotate_last_check = old_check


class TestSiphonLeak(unittest.TestCase):
    def setUp(self):
        self.mgr = EggingSiphonManager("test_user")

    def tearDown(self):
        self.mgr.stop_monitoring()

    def test_add_is_deduped(self):
        self.mgr.add_download_siphon("dl1", "Movie One", 500.0, 16.0)
        self.mgr.add_download_siphon("dl1", "Movie One", 500.0, 16.0)
        self.assertEqual(len(self.mgr.active_siphons), 1)
        self.assertEqual(len(self.mgr.active_downloads), 1)
        self.mgr.add_seeding_siphon("t1", "Seed One", 4.0)
        self.mgr.add_seeding_siphon("t1", "Seed One", 4.0)
        self.assertEqual(len(self.mgr.active_siphons), 2)
        self.assertEqual(len(self.mgr.seeding_torrents), 1)

    def test_expired_idle_siphon_is_removed(self):
        # The exact case the investigation proved dead: a siphon aged 1 h
        # past its 5-minute download timeout. The monitoring cycle used
        # to refresh last_update (resetting staleness to 0.0 s) so
        # cleanup could never fire. Expiry now keys off last_activity,
        # which only real bandwidth movement refreshes.
        self.mgr.add_download_siphon("dl1", "Movie One", 500.0, 16.0)
        info = next(iter(self.mgr.active_siphons.values()))
        info["last_activity"] = time.time() - 3600
        info["last_update"] = time.time() - 3600
        info["siphon_speed"] = 0.0  # idle: no bandwidth moves
        self.mgr._process_siphon_cycle(info, time.time())
        self.mgr._cleanup_expired_siphons(time.time())
        self.assertEqual(len(self.mgr.active_siphons), 0)

    def test_active_siphon_survives_cleanup(self):
        self.mgr.add_download_siphon("dl1", "Movie One", 500.0, 16.0)
        info = next(iter(self.mgr.active_siphons.values()))
        info["last_activity"] = time.time() - 3600
        # Real movement refreshes last_activity.
        self.mgr.update_siphon_progress(info["siphon_id"], 5.0)
        self.mgr._cleanup_expired_siphons(time.time())
        self.assertEqual(len(self.mgr.active_siphons), 1)

    def test_remove_siphons_for_download(self):
        # The deletion hook (stop_and_cleanup): one download can hold a
        # download siphon and a seeding siphon under the same id.
        self.mgr.add_download_siphon("dl9", "Movie Nine", 100.0, 8.0)
        self.mgr.add_seeding_siphon("dl9", "Movie Nine", 2.0)
        self.assertEqual(self.mgr.remove_siphons_for_download("dl9"), 2)
        self.assertEqual(len(self.mgr.active_siphons), 0)
        self.assertEqual(len(self.mgr.active_downloads), 0)
        self.assertEqual(len(self.mgr.seeding_torrents), 0)


class TestSoundCloudSetsRegression(unittest.TestCase):
    def test_is_playlist_url_routes_sets(self):
        # The fix did not touch these paths; prove they still work.
        app = Main.GatorrentApp.__new__(Main.GatorrentApp)
        is_playlist = Main.GatorrentApp.is_playlist_url
        self.assertTrue(is_playlist(
            app, "https://soundcloud.com/someuser/sets/some-set"))
        self.assertTrue(is_playlist(
            app, "https://soundcloud.com/someuser/sets/some-set?si=abc"))
        self.assertFalse(is_playlist(
            app, "https://soundcloud.com/someuser/some-track"))
        self.assertTrue(is_playlist(
            app, "https://www.youtube.com/playlist?list=PLabc123"))
        self.assertFalse(is_playlist(
            app, "https://www.youtube.com/watch?v=abc123"))


class TestServerCheckOffUIThread(unittest.TestCase):
    def test_update_server_status_never_blocks_on_ui_thread(self):
        # Structural check with ast: the only requests.get call in the
        # method must be a descendant of the nested _check() (the
        # background thread), never in the outer body that runs on the
        # UI thread.
        import ast
        import textwrap
        tree = ast.parse(textwrap.dedent(
            inspect.getsource(Main.GatorrentApp.update_server_status)))
        func = tree.body[0]
        assert isinstance(func, ast.FunctionDef)

        def _is_requests_get(node):
            return (isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "get"
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "requests")

        outer_gets = []
        inner_gets = []
        for stmt in func.body:
            if isinstance(stmt, ast.FunctionDef) and stmt.name == "_check":
                inner_gets = [n for n in ast.walk(stmt) if _is_requests_get(n)]
            else:
                outer_gets += [n for n in ast.walk(stmt) if _is_requests_get(n)]
        self.assertEqual(outer_gets, [],
                         "requests.get must not run in the UI-thread body")
        self.assertEqual(len(inner_gets), 1,
                         "the background _check must do exactly one GET")
        src = inspect.getsource(Main.GatorrentApp.update_server_status)
        self.assertIn("threading.Thread", src)
        self.assertIn("server_status_ready.emit", src)
        # The slot guards setText with a change check.
        apply_src = inspect.getsource(Main.GatorrentApp._apply_server_status)
        self.assertIn("_last_server_status", apply_src)

    def test_health_timer_exists(self):
        src = inspect.getsource(Main.GatorrentApp._log_health)
        for token in ("widgets=", "workers=", "siphons=", "log_lines=",
                      "refresh_logs_ms=", "on_progress_ms_60s="):
            self.assertIn(token, src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
