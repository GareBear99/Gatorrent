"""Regression test: the whole download area must stay responsive.

Gary (2026-12-18): download area "entirely not working" /
"completely unresponsive not just right side". Screenshot showed a
single Ubuntu ISO torrent, still downloading metadata, reading
"97,960 files | 67.59 GB".

Root cause: DownloadItem.get_torrent_file_info() fell back to
recursively walking download['path'] -- for most torrents the shared
base download directory (~/Downloads), not a per-torrent folder --
stat'ing up to 100,000 files on the GUI thread, re-scanning every
30 s per torrent from on_progress, and update_selection_stats()
walked it again (uncached) on every row click, once per selected
item for Select All. The GUI thread spent its life inside
whole-Downloads walks: scroll, Pause/Resume/Stop/Verify/Play/
folder/star/Seeding, Select All, Download, Delete and Add all
queued behind them and looked dead. No overlay, modal, disabled
widget or event-filter swallow was involved (asserted below).

Fix: torrent file info comes from libtorrent handle metadata only
(cached, O(1)); before metadata arrives it is None and the stats
line omits files/size instead of inventing the whole Downloads
folder. Selection stats use the same cheap source.

Headless, real GatorrentApp.add_item_widget / eventFilter /
select_all_torrents / on_torrent_selection_changed and real
DownloadItem rows (stopped, fake handle, no workers). Run:
    QT_QPA_PLATFORM=offscreen python3 test_download_area_responsive.py
Requires PyQt5.
"""
import inspect
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PyQt5 import QtWidgets, QtCore  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402

app = QtWidgets.QApplication(sys.argv)
import Main  # noqa: E402

PASS = []


def check(name, cond, detail=""):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name


def pump(ms=100):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


# A fake ~/Downloads with plenty of unrelated files in it.
base = tempfile.mkdtemp(prefix="gat-fake-downloads-")
for d in range(20):
    sub = os.path.join(base, f"build-{d}")
    os.makedirs(sub)
    for f in range(100):
        with open(os.path.join(sub, f"f{f}.bin"), "wb") as fh:
            fh.write(b"x" * 64)

# Any GUI-path call into the recursive walker is the bug returning.
walk_calls = []
_real_count = Main.GatorrentApp.count_files_in_path


def _counting_count(self, path):
    walk_calls.append(path)
    return _real_count(self, path)


Main.GatorrentApp.count_files_in_path = _counting_count
Main.save_config = lambda cfg: None  # no config writes from toggles

# Real GatorrentApp object, heavy __init__ bypassed (same harness as
# test_downloads_scroll.py); the download-area widgets and wiring
# under test are the shipped code.
w = Main.GatorrentApp.__new__(Main.GatorrentApp)
QtWidgets.QWidget.__init__(w)
w.cfg = {"theme": "dark", "seeding_default": True,
         "download_path": base, "favorites": [], "downloads": []}
w.egging_siphon_manager = None
w.donation_panel = None
w.selected_item = None
w.torrent_state_manager = None
w.status_label = QtWidgets.QLabel()
w.queue_label = QtWidgets.QLabel()
w.selection_stats_label = QtWidgets.QLabel()
w.selection_stats_label.setVisible(False)

outer = QtWidgets.QVBoxLayout(w)
# Row 2 + Add, wired exactly as GatorrentApp.__init__ wires them.
row2 = QtWidgets.QHBoxLayout()
w.download_btn = QtWidgets.QPushButton("Download")
w.download_btn.clicked.connect(w.download_selected_or_first)
row2.addWidget(w.download_btn, 1)
w.delete_btn = QtWidgets.QPushButton("Delete")
w.delete_btn.clicked.connect(w.delete_torrents)
row2.addWidget(w.delete_btn, 1)
w.select_all_btn = QtWidgets.QPushButton("Select All")
w.select_all_btn.clicked.connect(w.select_all_torrents)
row2.addWidget(w.select_all_btn, 0)
outer.addLayout(row2)
w.add_btn = QtWidgets.QPushButton("➕ Add Torrent/Media To Download")
w.add_menu = QtWidgets.QMenu(w)
w.add_menu.addAction("Add Magnet Link", lambda: None)
w.add_btn.setMenu(w.add_menu)
outer.addWidget(w.add_btn)
outer.addWidget(w.queue_label)
outer.addWidget(w.selection_stats_label)

w.scroll_area = QtWidgets.QScrollArea()
w.scroll_area.setObjectName("DownloadListScrollArea")
w.scroll_area.setWidgetResizable(True)
w.scroll_widget = QtWidgets.QWidget()
w.list_area = QtWidgets.QVBoxLayout(w.scroll_widget)
w.scroll_area.setWidget(w.scroll_widget)
w.scroll_widget.installEventFilter(w)
app.installEventFilter(w)  # as in GatorrentApp.__init__
outer.addWidget(w.scroll_area, 1)
outer.addWidget(w.status_label)

# Torrent still downloading metadata; stored path is the base
# download directory, exactly as in Gary's screenshot ("[Downloads]").
dl = {"name": "ubuntu-24.04.5.1-desktop-amd64.iso",
      "magnet": "magnet:?xt=urn:btih:abc", "stopped": True,
      "seeding": True, "path": base}
w.cfg["downloads"] = [dl]
it = w.add_item_widget(dl)


class NoMetadataHandle:
    def torrent_file(self):
        return None


class FakeWorker:
    handle = NoMetadataHandle()
    running = False

    def isRunning(self):
        return False


it.worker = FakeWorker()
w.resize(900, 520)
w.show()
pump()

# --- No overlay / modal / disabled / scroll-lock dead zone ---------
check("no active modal widget",
      QtWidgets.QApplication.activeModalWidget() is None)
check("downloads scrollbar enabled (no tour scroll-lock left on)",
      w.scroll_area.verticalScrollBar().isEnabled())
check("no donation panel overlay", w.donation_panel is None)

buttons = {
    "Pause": it.pause_btn, "Resume": it.resume_btn,
    "Stop": it.stop_btn, "Verify": it.verify_btn,
    "Play": it.play_btn, "folder": it.folder_btn,
    "star": it.star_btn, "Seeding checkbox": it.seed_chk,
    "selection checkbox": it.selection_chk,
    "Download": w.download_btn, "Delete": w.delete_btn,
    "Select All": w.select_all_btn, "Add": w.add_btn,
}
for name, btn in buttons.items():
    centre = btn.mapTo(w, btn.rect().center())
    top = w.childAt(centre)
    check(f"{name} enabled, visible, topmost at its centre",
          btn.isEnabled() and btn.isVisible()
          and (top is btn or (top is not None and btn.isAncestorOf(top))),
          f"enabled={btn.isEnabled()} top={type(top).__name__ if top else None}")
    if name == "Add":
        # Add opens its menu (setMenu), it has no clicked receiver.
        check("Add has a menu with actions",
              btn.menu() is not None and len(btn.menu().actions()) >= 1)
    else:
        check(f"{name} has a clicked/stateChanged receiver",
              btn.receivers(btn.clicked) >= 1
              if isinstance(btn, QtWidgets.QPushButton)
              else btn.receivers(btn.stateChanged) >= 1)

# --- The bug: no whole-Downloads walk on any GUI path --------------
t0 = time.perf_counter()
info = it.get_torrent_file_info()
check("pre-metadata file info is None, not the whole Downloads tree",
      info is None, f"info={info!r}")
it.update_initial_stats()
it.on_progress(0.0, "downloading metadata", 0, 0, 1)
check("on_progress stats omit invented file count/size",
      "files" not in it.stats_lbl.text(), it.stats_lbl.text())
it.toggle_selection()          # row click path
check("selection stats omit invented file count/size",
      "files" not in w.selection_stats_label.text(),
      w.selection_stats_label.text())
w.select_all_torrents()        # deselect
w.select_all_torrents()        # select all again
elapsed = time.perf_counter() - t0
check("no recursive count_files_in_path walk on GUI paths",
      walk_calls == [], f"walk_calls={walk_calls!r}")
check("progress + click + Select All stay fast with a big Downloads",
      elapsed < 1.0, f"{elapsed * 1000:.0f} ms")

# --- Real metadata: reported once, cached, shown honestly ----------
class Info:
    def num_files(self):
        return 1

    def total_size(self):
        return 6_000_000_000


class MetadataHandle:
    calls = 0

    def torrent_file(self):
        MetadataHandle.calls += 1
        return Info()


it.worker.handle = MetadataHandle()
check("metadata file info reported",
      it.get_torrent_file_info() == (1, 6_000_000_000))
check("metadata file info cached (handle queried once)",
      it.get_torrent_file_info() == (1, 6_000_000_000)
      and MetadataHandle.calls == 1,
      f"calls={MetadataHandle.calls}")
it.on_progress(1.0, "downloading", 10, 0, 3)
check("on_progress shows the torrent's own 1 file",
      "1 files" in it.stats_lbl.text(), it.stats_lbl.text())
w.on_torrent_selection_changed()
check("selection stats show the torrent's own 1 file",
      "1 files" in w.selection_stats_label.text(),
      w.selection_stats_label.text())
check("still no directory walk with metadata present",
      walk_calls == [], f"walk_calls={walk_calls!r}")

# --- Real mouse clicks are delivered (event filter passes mouse) ---
clicked = []
for name in ("pause_btn", "star_btn"):
    btn = getattr(it, name)
    btn.clicked.connect(lambda _c=False, n=name: clicked.append(n))
    QTest.mouseClick(btn, QtCore.Qt.LeftButton)
    pump(50)
check("mouse clicks reach Pause and star through the app filter",
      clicked == ["pause_btn", "star_btn"], f"clicked={clicked!r}")

seed_before = it.seed_chk.isChecked()
QTest.mouseClick(it.seed_chk, QtCore.Qt.LeftButton)
pump(50)
check("mouse click toggles Seeding checkbox",
      it.seed_chk.isChecked() != seed_before)

QTest.mouseClick(w.select_all_btn, QtCore.Qt.LeftButton)
pump(50)
check("mouse click reaches Select All",
      w.select_all_btn.text() in ("Select All", "Deselect All")
      and walk_calls == [], w.select_all_btn.text())

# --- Source guards: the walk cannot creep back onto these paths ----
for fn in (Main.DownloadItem.get_torrent_file_info,
           Main.GatorrentApp.update_selection_stats):
    src = inspect.getsource(fn)
    check(f"{fn.__qualname__} has no directory walk",
          "os.walk" not in src and "count_files_in_path(" not in src)
src = inspect.getsource(Main.GatorrentApp.eventFilter)
check("eventFilter never swallows mouse events",
      "MouseButton" not in src and "QEvent.Wheel" in src)

app.removeEventFilter(w)
print(f"\n{sum(PASS)}/{len(PASS)} PASS")
