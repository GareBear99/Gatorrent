#!/usr/bin/env python3
"""Static regression checks for waste/destructive fixes in Main.py."""
import pathlib, sys
s = pathlib.Path(__file__).with_name("Main.py").read_text()
checks = [
 ("terminal media guard", 'download.get("terminal_state") in ("completed", "failed")' in s),
 ("terminal set on finish", 'self.download["terminal_state"]' in s),
 ("queued torrent paused", "lt.torrent_flags.paused" in s and "auto_managed" in s),
 ("torrent resume on run", "slot granted: unpause queued torrent" in s),
 ("playlist retain 5", "newest 5 retained" in s),
 ("wav no overwrite", "Refusing to overwrite existing WAV" in s),
 ("wav validated output", "os.path.getsize(wav_file) > 44" in s),
 ("redownload defaults No", "QMessageBox.Yes | QMessageBox.No,\n            QMessageBox.No" in s),
 ("rename traversal blocked", "single folder name, without path separators" in s),
 ("clear logs capped", "262144" in s),
 ("restore contained", 'log_filename in ("session_1.log"' in s),
 ("no console prompt", 'input("Press Enter' not in s),
 ("egging drain adaptive idle", "_egging_command_timer.start(1000)" in s and "100 if not cmd_queue.empty() else 1000" in s),
 ("one shared libtorrent session", s.count("lt.session()") == 1 and "_shared_torrent_session.acquire()" in s),
 ("shared session never paused wholesale", "self.session.pause()" not in s and "remove_torrent(handle)" in s),
 ("duplicate torrent worker refused", "Duplicate worker refused" in s),
 ("media finished emitted once", s.count("self.finished_signal.emit(self)") == 2),  # torrent error+complete only
 ("completion pipeline once", "_completion_processed" in s),
 ("finish handlers idempotent", "_media_finished_for" in s and "_torrent_finished_for" in s),
 ("player singleton", "_player_window" in s and "Singleton: one player" in s),
 ("player reuses app subsystems", "getattr(_parent, 'premium_system', None)" in s and "_owns_bandwidth_system" in s),
 ("single-instance lock before startup", "SingleInstanceLock()" in s and "--allow-multiple-instance" in s),
 ("background modals deferred", "def defer_modal" in s and "ApplicationActive" in s),
 ("media child group control", "start_new_session" in s and "SIGSTOP" in s and "SIGKILL" in s and "killpg" in s),
 ("network timer hidden skip", "network_timer.start(2000)" in s),
 ("bounded walks", "def bounded_dir_size" in s),
 ("histories bounded in Main", "bounded_append(self.app.cfg" in s),
]
failed = [n for n, ok in checks if not ok]
for n, ok in checks: print(("PASS " if ok else "FAIL ") + n)
print(f"{len(checks)-len(failed)}/{len(checks)}")
sys.exit(1 if failed else 0)
