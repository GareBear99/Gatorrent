#!/usr/bin/env python3
"""Proof tests for the age-restriction SKIP fix (2026-12-03).

Gary: "it has to skip anything like age restrictions or it crashes."

The bug, in three parts (all reproduced first in
repro_skip_restricted_prefixed.py, pre-fix):
  1. _analyze_download_error classified an age-gate / sign-in error as
     RETRYABLE, so a restricted item burned all 3 attempts — and on
     attempts 2-3 _build_download_command added --cookies-from-browser
     chrome (the macOS keychain prompt Gary saw) plus --age-limit 99,
     neither of which can ever pass a YouTube sign-in gate.
  2. The classifier was fragile: the same private video comes back as
     'Private video' on one run and as plain 'Please sign in' on the
     next, and only the first contains the word 'private' — so the
     private video could take the retry path depending on the run.
  3. extract_playlist_info called yt-dlp --dump-json --flat-playlist
     with NO --ignore-errors and returned None on ANY nonzero exit —
     so one bad entry aborted the WHOLE playlist before any download.
     And a skipped/failed item was never recorded anywhere Gary can
     see it (failed_items is in-memory only; the manifest is written
     before downloads and never updated).

Fix (Main.py):
  * _analyze_download_error: every restriction/unavailability type
    (private/deleted/unavailable, age-restricted, login-required,
    region-blocked) returns should_retry False + skip True, with a
    dedicated region branch (checked first: 'Video unavailable. This
    video is not available in your country' also contains
    'unavailable') and a dedicated login branch. Only transient
    errors (network, rate limit, unknown) retry.
  * download_single_item_with_retry: a skip error breaks out on the
    first attempt and returns (False, 'skipped', reason), recorded in
    self.skipped_items — never in failed_items.
  * _build_download_command: --cookies-from-browser and --age-limit
    removed entirely.
  * extract_playlist_info: flat extraction passes --ignore-errors, and
    a nonzero exit no longer aborts the playlist — the valid JSON lines
    it did print are used (None only if zero entries parsed).
  * _append_skipped_to_playlist_file: after the download loop,
    download_media_content appends a 'Skipped items' section to the
    playlist manifest (after the footer, formatted so the URL
    re-reader cannot mistake it for items).

These tests prove the fix, without Qt widgets or a network (stdlib +
the real Main.py module under QT_QPA_PLATFORM=offscreen). The
per-item download is simulated by mocking subprocess.run — no real
media is downloaded.

Run:  python3 test_skip_restricted_fix.py
Exit 0 when every probe passes.
"""

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

_TEST_HOME = tempfile.mkdtemp(prefix="gatorrent-skip-test-")
os.environ["HOME"] = _TEST_HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import Main  # noqa: E402


def _bare_worker():
    """A MediaWorker without __init__ (no Qt/QThread start). The
    methods under test only touch platform/url/format/convert_to_wav,
    max_retries/retry_delay_base, the item lists, and the helpers
    bound here, so a bare instance is enough to exercise the REAL
    code."""
    w = Main.MediaWorker.__new__(Main.MediaWorker)
    w.platform = "youtube"
    w.url = "https://www.youtube.com/playlist?list=PLaYwqg3nCf6V2_4pYeMp5_OFQN_ek1aEI"
    w.format = "mp4"
    w.convert_to_wav = False
    w.max_retries = 3
    w.retry_delay_base = 2
    w.running = True
    w.paused = False
    w._sleep_interruptible = lambda *a, **k: None
    w.is_playlist = True
    w.failed_items = []
    w.successful_items = []
    w.skipped_items = []
    # Bind the real helper methods to the bare instance.
    for name in ("_cleanup_old_playlist_files", "format_duration",
                 "_build_download_command", "_analyze_download_error",
                 "_append_skipped_to_playlist_file"):
        setattr(w, name, getattr(Main.MediaWorker, name).__get__(w, Main.MediaWorker))
    # Progress publishing touches Qt signals: stub it out.
    w._publish_progress = lambda *a, **k: None
    return w


def _flat_line(idx, video_id, title=None, duration=None, view_count=None,
               upload_date=None):
    return json.dumps({
        "id": video_id, "title": title, "duration": duration,
        "view_count": view_count, "upload_date": upload_date,
        "uploader": "Gary Doman",
    })


class TestSkipClassification(unittest.TestCase):
    def test_age_gate_is_skip_not_retry(self):
        w = _bare_worker()
        a = w._analyze_download_error(
            "ERROR: [youtube] abc: Sign in to confirm your age. This video "
            "may be inappropriate for some users.", "")
        self.assertEqual(a["error_type"], "age_restricted")
        self.assertFalse(a["should_retry"])
        self.assertTrue(a["skip"])

    def test_private_video_both_error_variants_skip(self):
        w = _bare_worker()
        # Variant 1: the word 'private' is present.
        a = w._analyze_download_error(
            "ERROR: [youtube] mG6iA5O1HGQ: Private video. If the owner of "
            "this video has granted you access, please sign in.", "")
        self.assertFalse(a["should_retry"])
        self.assertTrue(a["skip"])
        # Variant 2 (the real Flump Thump item 020 on a second probe):
        # plain 'Please sign in', no 'private' anywhere — pre-fix this
        # fell through to the age branch and was RETRIED.
        b = w._analyze_download_error(
            "ERROR: [youtube] mG6iA5O1HGQ: Please sign in. Use "
            "--cookies-from-browser or --cookies for the authentication.", "")
        self.assertEqual(b["error_type"], "login_required")
        self.assertFalse(b["should_retry"])
        self.assertTrue(b["skip"])

    def test_deleted_and_terminated_skip(self):
        w = _bare_worker()
        a = w._analyze_download_error(
            "ERROR: [youtube] BLK_5LJW6kc: Video unavailable. This video is "
            "no longer available because the YouTube account associated "
            "with this video has been terminated.", "")
        self.assertFalse(a["should_retry"])
        self.assertTrue(a["skip"])

    def test_region_blocked_skips(self):
        w = _bare_worker()
        a = w._analyze_download_error(
            "ERROR: [youtube] xyz: Video unavailable. This video is not "
            "available in your country.", "")
        self.assertEqual(a["error_type"], "region_blocked")
        self.assertFalse(a["should_retry"])
        self.assertTrue(a["skip"])

    def test_transient_errors_still_retry(self):
        w = _bare_worker()
        for stderr in ("ERROR: Connection timed out",
                       "ERROR: HTTP Error 429: Too Many Requests",
                       "ERROR: something completely new"):
            a = w._analyze_download_error(stderr, "")
            self.assertTrue(a["should_retry"], stderr)
            self.assertFalse(a["skip"], stderr)


class TestRetryCommandHasNoBypass(unittest.TestCase):
    def test_no_cookies_or_age_limit_on_any_attempt(self):
        w = _bare_worker()
        for attempt in (1, 2, 3):
            cmd = w._build_download_command(
                "https://www.youtube.com/watch?v=abc", "/tmp", 1, attempt)
            self.assertNotIn("--cookies-from-browser", cmd,
                             f"attempt {attempt} still passes cookies flag")
            self.assertNotIn("--age-limit", cmd,
                             f"attempt {attempt} still passes age-limit flag")
            self.assertIn("--ignore-errors", cmd)


class TestFlatExtractionSurvivesBadEntry(unittest.TestCase):
    def test_nonzero_exit_with_valid_lines_uses_the_lines(self):
        w = _bare_worker()
        # 20 flat-playlist lines like the real Flump Thump extraction:
        # items 001-019 normal, item 020 the Gary Doman upload whose
        # JSON has null title/duration/views (restricted).
        lines = [_flat_line(i, f"ok{i}", f"Track {i:03d}", 120, 5, "20240101")
                 for i in range(1, 20)]
        lines.append(_flat_line(20, "mG6iA5O1HGQ"))  # null title/duration/views
        fake = mock.Mock()
        fake.returncode = 1  # yt-dlp failed on one entry...
        fake.stdout = "\n".join(lines) + "\n"  # ...but printed all lines
        fake.stderr = "ERROR: [youtube] mG6iA5O1HGQ: Private video"
        with mock.patch.object(Main, "_run_ytdlp_dump_json",
                               return_value=fake) as run:
            media = w.extract_playlist_info(tempfile.mkdtemp())
        # ...and the call passed --ignore-errors to yt-dlp.
        self.assertIn("--ignore-errors",
                      run.call_args[0][1])
        self.assertIsNotNone(media, "whole playlist aborted on one bad entry")
        self.assertEqual(len(media), 20)
        self.assertEqual(media[19]["title"], "Video 20")  # null title fallback
        self.assertEqual(media[19]["view_count"], 0)

    def test_zero_usable_entries_still_returns_none(self):
        w = _bare_worker()
        fake = mock.Mock()
        fake.returncode = 1
        fake.stdout = "not json at all\n"
        fake.stderr = "ERROR: boom"
        with mock.patch.object(Main, "_run_ytdlp_dump_json",
                               return_value=fake):
            media = w.extract_playlist_info(tempfile.mkdtemp())
        self.assertIsNone(media)


class TestPerItemSkipAndContinue(unittest.TestCase):
    def _run_result(self, returncode, stderr="", stdout=""):
        r = mock.Mock()
        r.returncode = returncode
        r.stderr = stderr
        r.stdout = stdout
        return r

    def _fake_spawn(self, results):
        """download_single_item_with_retry spawns via _spawn_child
        (Popen + poll), stderr to a temp file. Fake that seam:
        each call writes the next result's stderr and exits with
        its returncode. Returns the call counter dict."""
        calls = {"n": 0}
        queue = list(results)

        def spawn(cmd, stdout=None, stderr=None, cwd=None):
            calls["n"] += 1
            r = queue.pop(0)
            if stderr is not None and r.stderr:
                stderr.write(r.stderr.encode())
                stderr.flush()
            proc = mock.Mock()
            proc.returncode = r.returncode
            proc.wait = lambda timeout=None: r.returncode
            return proc

        return spawn, calls

    def test_age_restricted_item_skips_after_one_attempt(self):
        w = _bare_worker()
        age_err = self._run_result(
            1, "ERROR: [youtube] abc: Sign in to confirm your age.")
        spawn, calls = self._fake_spawn([age_err])
        w._spawn_child = spawn
        ok, status, reason = w.download_single_item_with_retry(
            {"title": "Age Gated", "url": "https://www.youtube.com/watch?v=abc"},
            tempfile.mkdtemp(), 1, 3)
        self.assertFalse(ok)
        self.assertEqual(status, "skipped")
        self.assertEqual(calls["n"], 1,
                         "restricted item must not be retried")
        self.assertEqual(len(w.skipped_items), 1)
        self.assertEqual(w.skipped_items[0]["index"], 1)
        self.assertEqual(w.skipped_items[0]["title"], "Age Gated")
        self.assertEqual(len(w.failed_items), 0,
                         "a skip is not a failure")

    def test_loop_continues_past_a_skipped_item(self):
        w = _bare_worker()
        age_err = self._run_result(
            1, "ERROR: [youtube] abc: Sign in to confirm your age.")
        good = self._run_result(0, "", "")
        w._verify_download_success = lambda *a, **k: True
        w._get_expected_filename = lambda *a, **k: "002 - Good Track.mp4"
        spawn, calls = self._fake_spawn([age_err, good])
        w._spawn_child = spawn
        ok1, status1, _ = w.download_single_item_with_retry(
            {"title": "Age Gated", "url": "https://www.youtube.com/watch?v=abc"},
            tempfile.mkdtemp(), 1, 3)
        ok2, status2, _ = w.download_single_item_with_retry(
            {"title": "Good Track", "url": "https://www.youtube.com/watch?v=ok1"},
            tempfile.mkdtemp(), 2, 3)
        self.assertEqual((ok1, status1), (False, "skipped"))
        self.assertEqual((ok2, status2), (True, "success"))
        self.assertEqual(len(w.skipped_items), 1)
        self.assertEqual(len(w.successful_items), 1)
        self.assertEqual(len(w.failed_items), 0)


class TestSkippedItemsInManifest(unittest.TestCase):
    def test_manifest_records_skips_and_stays_re_readable(self):
        w = _bare_worker()
        w._cleanup_old_playlist_files = Main.MediaWorker._cleanup_old_playlist_files.__get__(w, Main.MediaWorker)
        w.format_duration = Main.MediaWorker.format_duration.__get__(w, Main.MediaWorker)
        media_list = [
            {"number": 1, "title": "Good Track", "id": "ok1", "duration": 120,
             "uploader": "Gary Doman", "url": "https://www.youtube.com/watch?v=ok1",
             "file_size": "Unknown", "download_format": "MP4",
             "view_count": 5, "upload_date": "20240101"},
            {"number": 20, "title": "Video 20", "id": "mG6iA5O1HGQ",
             "duration": None, "uploader": "Gary Doman",
             "url": "https://www.youtube.com/watch?v=mG6iA5O1HGQ",
             "file_size": "Unknown", "download_format": "MP4",
             "view_count": None, "upload_date": None},
        ]
        w.skipped_items = [{
            "index": 20, "title": "Video 20",
            "url": "https://www.youtube.com/watch?v=mG6iA5O1HGQ",
            "error_reason": "Video is private, deleted, or unavailable",
            "attempts": 1,
        }]
        with tempfile.TemporaryDirectory() as d:
            path = w.create_numbered_playlist_file(d, media_list, None)
            self.assertIsNotNone(path)
            # The manifest writer itself must complete with the
            # null-field (restricted) entry in it.
            with open(path, encoding="utf-8") as f:
                before = f.read()
            self.assertIn("020. Video 20", before)
            self.assertIn("End of playlist", before)
            # Now record the skip.
            w._append_skipped_to_playlist_file(path)
            with open(path, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("Skipped items (1)", text)
            self.assertIn("#020 Video 20", text)
            self.assertIn("private, deleted, or unavailable", text)
            # Successful items are untouched by the append.
            self.assertIn("001. Good Track", text)
            self.assertIn("End of playlist", text)
            # The appended section must NOT be re-read as playlist
            # items (no 'NNN. Title' lines, no 'URL: ' lines in it).
            w._extract_urls_from_playlist_file = Main.MediaWorker._extract_urls_from_playlist_file.__get__(w, Main.MediaWorker)
            urls = w._extract_urls_from_playlist_file(path)
            self.assertEqual(len(urls), 2)
            self.assertEqual([u["number"] for u in urls], [1, 20])

    def test_no_skipped_items_means_no_section(self):
        w = _bare_worker()
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "youtube_playlist_20261203_000000.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("YouTube Download List\nEnd of playlist\n")
            w.skipped_items = []
            w._append_skipped_to_playlist_file(path)
            with open(path, encoding="utf-8") as f:
                self.assertNotIn("Skipped items", f.read())


if __name__ == "__main__":
    unittest.main(verbosity=2)
