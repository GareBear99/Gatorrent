#!/usr/bin/env python3
"""Proof tests for the Flump Thump manifest crash (2026-12-03).

The bug: the Flump Thump playlist (478 items) FAILED with
"Youtube Download Failed". The session log showed:
    [ERROR] Failed to create playlist file: '>' not supported between
    instances of 'NoneType' and 'int'
The manifest on disk was truncated at item 020 (mid-item, no footer):
item 020 is a Gary Doman upload whose yt-dlp flat-playlist JSON has
"view_count": null (and duration/upload_date null). dict.get(k, default)
only covers a MISSING key, so the None was stored in media_list, and
create_numbered_playlist_file crashed on `if view_count > 0:`.

Fix (Main.py):
  * extract_playlist_info / get_single_video_info /
    extract_single_item_info: coerce None -> default with `or`
    (e.g. flat_entry.get('view_count') or 0).
  * create_numbered_playlist_file: coerce on read too (defense in
    depth), so a None already in a media_list cannot crash the writer.

These tests prove the fix, without Qt widgets or a network (stdlib +
the real Main.py module under QT_QPA_PLATFORM=offscreen):

  1. A 478-item media_list with item 020 carrying view_count=None,
     duration=None, upload_date=None writes a COMPLETE manifest:
     all 478 items, item 020 with its URL, and the "End of playlist"
     footer. (Before the fix this raised TypeError and left a
     20-item truncated manifest with no footer.)
  2. extract_playlist_info normalises a flat-playlist JSON line whose
     view_count/duration/upload_date are null to 0/0/'Unknown'
     (mocked yt-dlp, no subprocess).

Run:  python3 test_manifest_none_fix.py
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

_TEST_HOME = tempfile.mkdtemp(prefix="gatorrent-manifest-test-")
os.environ["HOME"] = _TEST_HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import Main  # noqa: E402


def _bare_media_worker():
    """A MediaWorker without __init__ (no Qt/QThread start): the
    manifest writer only touches platform/url/format/convert_to_wav,
    _cleanup_old_playlist_files and format_duration, so a bare
    instance with those set is enough to exercise the REAL method."""
    w = Main.MediaWorker.__new__(Main.MediaWorker)
    w.platform = "youtube"
    w.url = "https://www.youtube.com/playlist?list=PLaYwqg3nCf6V2_4pYeMp5_OFQN_ek1aEI"
    w.format = "mp4"
    w.convert_to_wav = False
    # Bind the real helper methods to the bare instance.
    w._cleanup_old_playlist_files = Main.MediaWorker._cleanup_old_playlist_files.__get__(w, Main.MediaWorker)
    w.format_duration = Main.MediaWorker.format_duration.__get__(w, Main.MediaWorker)
    return w


def _flumpthump_media_list(n=478):
    """478 items like the real Flump Thump extraction. Item 020 is
    the Gary Doman upload whose JSON has null view_count/duration/
    upload_date (the one that crashed the writer)."""
    items = []
    for idx in range(1, n + 1):
        if idx == 20:
            items.append({
                "number": idx, "title": "Video 20", "id": "mG61A5O1HGQ",
                "duration": None, "uploader": "Gary Doman",
                "url": "https://www.youtube.com/watch?v=mG61A5O1HGQ",
                "file_size": "Unknown", "download_format": "MP4",
                "view_count": None, "upload_date": None,
            })
        else:
            items.append({
                "number": idx, "title": f"Track {idx:03d}", "id": f"id{idx:03d}",
                "duration": 187, "uploader": "Gary Doman",
                "url": f"https://www.youtube.com/watch?v=id{idx:03d}",
                "file_size": "Unknown", "download_format": "MP4",
                "view_count": 1000 + idx, "upload_date": "20240101",
            })
    return items


class TestManifestNoneFix(unittest.TestCase):
    def test_478_item_manifest_with_null_fields_completes(self):
        w = _bare_media_worker()
        media_list = _flumpthump_media_list(478)
        resume_info = {
            "completed_items": [], "completed_count": 0,
            "next_item": 1, "missing_items": [], "total_items": 478,
        }
        with tempfile.TemporaryDirectory() as d:
            path = w.create_numbered_playlist_file(d, media_list, resume_info)
            self.assertIsNotNone(path, "manifest writer returned None (it crashed)")
            with open(path, encoding="utf-8") as f:
                text = f.read()
            # All 478 items present, including the null-field item 020.
            self.assertIn("020. Video 20", text)
            self.assertIn("https://www.youtube.com/watch?v=mG61A5O1HGQ", text)
            self.assertIn("478. Track 478", text)
            self.assertIn("https://www.youtube.com/watch?v=id478", text)
            # Footer present: the write ran to completion (the pre-fix
            # file stopped mid-item-020 with no footer).
            self.assertIn("End of playlist", text)
            self.assertIn("Total Items: 478", text)
            # Item 020 has no Views line (None -> 0 -> skipped), but
            # its URL is still written.
            block020 = text.split("020. Video 20")[1].split("021. Track 021")[0]
            self.assertNotIn("Views:", block020)
            self.assertIn("URL: https://www.youtube.com/watch?v=mG61A5O1HGQ", block020)

    def test_extract_playlist_info_normalises_nulls(self):
        w = _bare_media_worker()
        w.is_playlist = True
        w.running = True
        # One flat-playlist JSON line with null view_count/duration/
        # upload_date, exactly as yt-dlp emits for the Gary Doman item.
        line = json.dumps({
            "id": "mG61A5O1HGQ", "title": None,
            "duration": None, "view_count": None,
            "upload_date": None, "uploader": "Gary Doman",
        })
        fake_result = mock.Mock()
        fake_result.returncode = 0
        fake_result.stdout = line + "\n"
        with mock.patch.object(Main, "_run_ytdlp_dump_json",
                               return_value=fake_result):
            media_list = w.extract_playlist_info(tempfile.mkdtemp())
        self.assertIsNotNone(media_list)
        self.assertEqual(len(media_list), 1)
        item = media_list[0]
        self.assertEqual(item["view_count"], 0)
        self.assertEqual(item["duration"], 0)
        self.assertEqual(item["upload_date"], "Unknown")
        # The writer must also accept this normalised list.
        with tempfile.TemporaryDirectory() as d:
            path = w.create_numbered_playlist_file(d, media_list, None)
            self.assertIsNotNone(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
