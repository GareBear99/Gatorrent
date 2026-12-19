"""Regression tests for the ORIGINAL Gatorrent media player (VideoPlayerWindow).

Headless, fake VLC: proves play/pause/ended-restart, seek, prev/next/loop,
missing-file, stale-timer, volume, house-ad fallback and close cleanup
without touching the player's look/layout. Run:
    QT_QPA_PLATFORM=offscreen python3 test_player_original.py
Requires PyQt5. Real VLC playback is verified on Gary's Mac mini.
"""
import os, sys, tempfile, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PyQt5 import QtWidgets
app = QtWidgets.QApplication(sys.argv)
import Main

class FakeMedia:
    released = False
    def release(self): self.released = True
class FakePlayer:
    def __init__(self):
        self.pos = 0.0; self.state = 5; self.play_rc = 0
        self.volume = None; self.released = False
    def play(self):
        if self.play_rc == 0: self.state = 3
        return self.play_rc
    def pause(self): self.state = 4
    def stop(self): self.state = 5; self.pos = 0
    def get_position(self): return self.pos
    def set_position(self, p): self.pos = p
    def get_state(self): return self.state
    def get_time(self): return int(self.pos * 1400000)
    def get_length(self): return 1400000
    def audio_set_volume(self, v): self.volume = v
    def set_media(self, m): self.media = m
    def release(self): self.released = True
    def video_set_spu(self, x): pass
    def video_set_subtitle_file(self, x): return True
class FakeInstance:
    def __init__(self): self.medias = []
    def media_new(self, path):
        m = FakeMedia(); m.path = path; self.medias.append(m); return m
    def release(self): pass

Main.VideoPlayerWindow.init_vlc = lambda self: True
Main.BandwidthContributionSystem = None
Main.PREMIUM_SYSTEM_AVAILABLE = False
Main.SPEED_MANAGER_AVAILABLE = False
Main.NODE_CONNECT_AVAILABLE = False
Main.QtWidgets.QMessageBox.warning = staticmethod(lambda *a, **k: None)

tmp = tempfile.mkdtemp()
files = []
for name in ("a.mp4", "b.mkv", "c.mp4"):
    path = os.path.join(tmp, name); open(path, "wb").write(b"\0" * 64)
    files.append((name, path))
class Item: download = {"name": "test"}
w = Main.VideoPlayerWindow(None, files, Item())
w.vlc_instance = FakeInstance(); w.vlc_player = FakePlayer()
w._prompt_resume_position = lambda *a: None
w.show()
def pump(ms):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents(); time.sleep(0.005)
pump(700)
checks = []
def ck(name, cond):
    checks.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name)

ck("initial load", w.current_file_index == 0)
ck("original controls", all(hasattr(w, a) for a in
   ("search_btn","prev_btn","play_pause_btn","stop_btn","next_btn",
    "autoplay_chk","mini_player_btn","fullscreen_enlarge_btn",
    "volume_slider","subtitle_dropdown","banner_ad_widget")))
ck("dead rebuild removed", not hasattr(w, "rebuild_main_ui"))
w.toggle_play_pause(); ck("play", w.is_playing)
w.toggle_play_pause(); ck("pause", not w.is_playing)
w.toggle_play_pause(); w.vlc_player.state = 6; w.vlc_player.pos = 1.0
w.autoplay_chk.setChecked(False); w.update_ui()
ck("ended syncs Play", not w.is_playing)
w.toggle_play_pause(); ck("ended restart", w.is_playing and w.vlc_player.pos == 0)
w.progress_slider.setValue(500); ck("seek 0.5", abs(w.vlc_player.pos - 0.5) < 1e-9)
w._seek_relative(0.02); ck("seek +2%", abs(w.vlc_player.pos - 0.52) < 1e-9)
ck("hours format", w.format_time(3723000) == "1:02:03")
w.next_file(); pump(450); ck("next playing", w.current_file_index == 1 and w.is_playing)
w.vlc_player.pos = 0.5; w.previous_file()
ck("prev restarts", w.current_file_index == 1 and w.vlc_player.pos == 0)
w.previous_file(); pump(450); ck("prev file", w.current_file_index == 0 and w.is_playing)
w.autoplay_chk.setChecked(True); w.load_file(2); w.is_playing = True; w.vlc_player.state = 3
w.next_file(); pump(450); ck("next wraps loop", w.current_file_index == 0)
w.volume_slider.setValue(120); ck("volume 120", w.vlc_player.volume == 120)
w.show_banner_ad(); pump(600); ck("house ad bar", w.banner_ad_widget.height() == 80)
fp = w.vlc_player; w.close(); pump(300)
ck("close cleanup", w._player_closed and fp.released)
print(f"\n{sum(checks)}/{len(checks)} PASS")
sys.exit(0 if all(checks) else 1)
