#!/usr/bin/env python3
"""Media command regressions: bundled yt-dlp + audio-bearing MP4."""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import Main

checks = []
def check(name, cond):
    checks.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name)

check("yt-dlp command resolves", bool(Main.ytdlp_command()))
check("MP4 selector requires audio and video",
      "acodec!=none" in Main.YTDLP_MP4_FORMAT
      and "vcodec!=none" in Main.YTDLP_MP4_FORMAT
      and "bestvideo[ext=mp4]+bestaudio[ext=m4a]" in Main.YTDLP_MP4_FORMAT)
worker = Main.MediaWorker.__new__(Main.MediaWorker)
worker.format = "mp4"
worker.convert_to_wav = False
cmd = worker._build_download_command(
    "https://www.youtube.com/watch?v=jNQXAC9IVRw", "/tmp", 1, 1)
check("download command merges to MP4",
      "--merge-output-format" in cmd and "mp4" in cmd)
check("download command resumes partials", "--continue" in cmd)
check("download command has no cookie/age bypass",
      not any("cookie" in part or "age-limit" in part for part in cmd))
proc = subprocess.run(
    [sys.executable, "Main.py", "--gatorrent-ytdlp", "--version"],
    capture_output=True, text=True, timeout=60,
    cwd=os.path.dirname(os.path.abspath(__file__)))
check("bundled yt-dlp child dispatch works",
      proc.returncode == 0 and bool(proc.stdout.strip()))
print(f"\n{sum(checks)}/{len(checks)} PASS")
raise SystemExit(0 if all(checks) else 1)
