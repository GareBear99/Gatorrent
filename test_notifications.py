"""Regression test: notifications are not obstructed / obstructing.

Gary (2026-12-10): "notifications in gatorrent seem obstructed and
need to be heavily gone through".

Covered, with the real GatorrentApp notification methods headless:
- one visual surface per event (in-app popup when active, system
  overlay when not) instead of both in the same corner at once;
- long text wraps and fits inside the window, close button present,
  no keyboard-focus theft, click-to-dismiss, queue advances;
- identical repeats coalesced, queue capped (no minute-long storm);
- system overlays stack instead of overlapping, cap at three,
  never accept focus, dismissible;
- master switch (bell / Settings) actually gates popup, overlay
  and sound, persists as notifications_default, applies live and
  dismisses anything on screen; sound is its own sub-switch;
- sound mapping covers the *_ADDED / *_COMPLETE events callers send;
- folder-change indicator counts unread only and clears on open;
  the notifications window is non-modal and single-instance.

Run: QT_QPA_PLATFORM=offscreen python3 test_notifications.py
Requires PyQt5.
"""
import os, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PyQt5 import QtWidgets, QtCore
app = QtWidgets.QApplication(sys.argv)
import Main

PASS = []
def check(name, cond, detail=""):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name

def pump(ms=120):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents(); time.sleep(0.01)

# Never write Gary's real config / logs from a test.
saved = []
Main.save_config = lambda cfg: saved.append(dict(cfg))
Main.log_event = lambda *a, **k: None

w = Main.GatorrentApp.__new__(Main.GatorrentApp)
QtWidgets.QWidget.__init__(w)
w.cfg = {"theme": "dark", "notifications_default": True,
         "sound_notifications": True, "system_notifications": True}
w.current_theme = "dark"
w.notifications_enabled = True
w.system_notifications_enabled = True
w.notification_queue = []
w.active_notification = None
w._notification_timer = None
w._system_overlays = []
w.folder_changes_log = []
w._folder_changes_seen = 0
w._notifications_dialog = None
w.donation_panel = None
w.status_label = QtWidgets.QLabel("Ready", w)
w.notify_btn = QtWidgets.QPushButton("🔔", w)
w.notify_btn.setCheckable(True)
w.notify_btn.setChecked(True)
w.notifications_indicator_btn = QtWidgets.QPushButton("📢", w)
w.resize(900, 600)
w.show(); pump()

# --- long text wraps, fits, dismissible, no focus theft ---
long_msg = ("🎉 Download Complete: " + "a-very-long-torrent-name-" * 12
            + ".iso")
w.show_notification(long_msg, "success", 60000); pump()
pop = w.active_notification
check("popup shown", pop is not None and pop.isVisible())
check("popup fits inside window width",
      pop.x() >= 0 and pop.x() + pop.width() <= w.width(),
      f"x={pop.x()} w={pop.width()} win={w.width()}")
check("popup wrapped to multiple lines", pop.height() > 60,
      f"h={pop.height()}")
check("popup clear of top toolbar", pop.y() > w.height() // 2,
      f"y={pop.y()}")
label = pop.findChild(QtWidgets.QLabel)
check("label word-wraps", label is not None and label.wordWrap())
close_btn = pop.findChild(QtWidgets.QPushButton, "NotificationClose")
check("close button present, no focus theft",
      close_btn is not None
      and close_btn.focusPolicy() == QtCore.Qt.NoFocus)

# --- coalesce repeats + queue cap + advance on dismiss ---
w.show_notification(long_msg, "success", 60000)
check("identical repeat coalesced", len(w.notification_queue) == 0)
for i in range(10):
    w.show_notification(f"event {i}", "info", 60000)
check("queue capped at 5", len(w.notification_queue) == 5,
      f"q={len(w.notification_queue)}")
close_btn.click(); pump()
check("dismiss advances queue",
      w.active_notification is not None
      and w.active_notification._message.startswith("event"))
w.dismiss_all_notifications(); pump()
check("dismiss all clears popup+queue",
      w.active_notification is None and w.notification_queue == [])

# --- one surface per event ---
sounds = []
w.play_notification_sound = lambda event: sounds.append(event)
w.isActiveWindow = lambda: True
w.notify_system_event("DOWNLOAD_COMPLETE", "🎉 Done", "file.iso",
                      play_sound=True); pump()
check("active window: in-app popup only",
      w.active_notification is not None and len(w._system_overlays) == 0)
check("sound played when sub-switch on", sounds == ["DOWNLOAD_COMPLETE"])
w.dismiss_all_notifications(); pump()
w.isActiveWindow = lambda: False
w.notify_system_event("DOWNLOAD_COMPLETE", "🎉 Done", "file.iso",
                      play_sound=True); pump()
check("inactive window: overlay only, no popup",
      w.active_notification is None and len(w._system_overlays) == 1)
w.dismiss_all_notifications(); pump()

# --- overlays stack, cap, no focus ---
for i in range(5):
    w.show_system_notification(f"Title {i}", "message " + "x" * 80, 60000)
pump()
check("overlay stack capped at 3", len(w._system_overlays) == 3,
      f"n={len(w._system_overlays)}")
ys = [o.y() for o in w._system_overlays]
check("overlays stack, never overlap", ys == sorted(ys)
      and len(set(ys)) == 3, f"ys={ys}")
ov = w._system_overlays[0]
check("overlay does not accept focus",
      bool(ov.windowFlags() & QtCore.Qt.WindowDoesNotAcceptFocus)
      and ov.focusPolicy() == QtCore.Qt.NoFocus)
check("overlay title wraps",
      ov.findChild(QtWidgets.QLabel).wordWrap())
# Gary (2026-12-11): "gatorrent forces to front of all apps".
# raise_() on a top-level window activates the whole app on macOS
# despite WA_ShowWithoutActivating; the overlay must never call it
# (or activateWindow). StaysOnTopHint alone orders it on top.
check("overlay shows without activating",
      ov.testAttribute(QtCore.Qt.WA_ShowWithoutActivating))
if hasattr(QtCore.Qt, "WA_MacAlwaysShowToolWindow"):
    check("overlay can show while app inactive (macOS)",
          ov.testAttribute(QtCore.Qt.WA_MacAlwaysShowToolWindow))
import inspect as _inspect
_src = _inspect.getsource(Main.GatorrentApp.show_system_notification)
check("overlay never raises/activates the app",
      ".raise_()" not in _src and ".activateWindow()" not in _src)
w.dismiss_all_notifications(); pump()
check("dismiss all clears overlays", len(w._system_overlays) == 0)

# --- master switch gates everything; sound sub-switch ---
w.notifications_enabled = False
w.isActiveWindow = lambda: True
sounds.clear()
w.show_notification("nope")
w.show_system_notification("nope", "nope")
w.notify_system_event("DOWNLOAD_COMPLETE", "🎉 Done", "f",
                      play_sound=True); pump()
check("master off: no popup, overlay or sound",
      w.active_notification is None and len(w._system_overlays) == 0
      and sounds == [])
w.notifications_enabled = True
w.cfg["sound_notifications"] = False
w.notify_system_event("DOWNLOAD_COMPLETE", "🎉 Done", "f",
                      play_sound=True); pump()
check("sound sub-switch off: popup shows, no sound",
      w.active_notification is not None and sounds == [])
w.dismiss_all_notifications(); pump()
w.cfg["sound_notifications"] = True

# --- bell persists as master switch and dismisses on off ---
w.show_notification("on screen", "info", 60000); pump()
w.notify_btn.setChecked(False)
w.toggle_notifications(); pump()
check("bell off dismisses popup and persists master switch",
      w.active_notification is None
      and w.cfg["notifications_default"] is False
      and w.cfg["sound_notifications"] is True
      and saved and saved[-1]["notifications_default"] is False)
w.notify_btn.setChecked(True)
w.toggle_notifications(); pump()
check("bell on persists master switch",
      w.cfg["notifications_default"] is True)

# --- Settings apply live (apply_notification_settings) ---
w.show_notification("on screen again", "info", 60000); pump()
w.cfg["notifications_default"] = False
w.apply_notification_settings(); pump()
check("settings off applies live: popup gone, bell synced",
      w.active_notification is None and w.notifications_enabled is False
      and w.notify_btn.isChecked() is False)
w.cfg["notifications_default"] = True
w.apply_notification_settings(); pump()
check("settings on applies live, bell synced",
      w.notifications_enabled is True and w.notify_btn.isChecked() is True)

# --- sound mapping covers caller event types (real method) ---
del w.play_notification_sound  # restore class method
calls = []
real_popen = Main.subprocess.Popen
Main.subprocess.Popen = lambda argv, **k: calls.append(argv)
try:
    w.play_notification_sound("YOUTUBE_ADDED")
    w.play_notification_sound("DOWNLOAD_COMPLETE")
    w.cfg["sound_notifications"] = False
    w.play_notification_sound("DOWNLOAD_COMPLETE")
finally:
    Main.subprocess.Popen = real_popen
    w.cfg["sound_notifications"] = True
check("added/complete events map to a sound, sub-switch gates it",
      len(calls) == 2, f"calls={calls}")

# --- folder changes: single surface + unread indicator ---
w.isActiveWindow = lambda: True
w.notify_folder_changes("Downloads", ["✓ Added: a.txt", "✓ Added: b.txt"])
pump()
check("folder change: one surface only",
      w.active_notification is not None and len(w._system_overlays) == 0)
check("indicator counts unread", "(1)" in w.notifications_indicator_btn.text(),
      w.notifications_indicator_btn.text())
w.dismiss_all_notifications(); pump()
w.show_notifications_window(); pump()
dlg = w._notifications_dialog
check("notifications window non-modal, indicator cleared",
      dlg is not None and dlg.isVisible() and not dlg.isModal()
      and w.notifications_indicator_btn.text() == "📢")
w.show_notifications_window(); pump()
check("notifications window single-instance",
      w._notifications_dialog is dlg)
dlg.close(); pump()
QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
pump()
check("dialog reference cleared on close",
      w._notifications_dialog is None)

# --- resize keeps popup inside, bottom-right ---
w.show_notification("resize me", "info", 60000); pump()
w.resize(520, 420); pump()
pop = w.active_notification
check("popup stays inside after resize",
      pop is not None and pop.x() + pop.width() <= w.width() + 1
      and pop.y() + pop.height() <= w.height() + 1,
      f"pop={pop.geometry()} win={w.size()}")
w.dismiss_all_notifications(); pump()

# --- real Settings dialog: overlay checkbox + live save ---
w.cfg.update({"run_at_startup": True, "trash_all_copies": False,
              "seeding_default": True, "youtube_format": "mp4",
              "convert_to_wav": False, "download_path": "/tmp",
              "favorites": [], "updater": {}, "authorizations": {}})
w.egging_siphon_manager = None
w.apply_theme = lambda theme: None
dlg = Main.SettingsDialog(w); pump()
check("settings has system-overlay checkbox, checked from cfg",
      hasattr(dlg, "sys_notify_chk") and dlg.sys_notify_chk.isChecked())
dlg.notif_chk.setChecked(False)
dlg.sys_notify_chk.setChecked(False)
dlg.save(); pump()
check("settings save applies live and syncs bell",
      w.cfg["notifications_default"] is False
      and w.cfg["system_notifications"] is False
      and w.notifications_enabled is False
      and w.notify_btn.isChecked() is False)
w.cfg["notifications_default"] = True
w.cfg["system_notifications"] = True
w.apply_notification_settings(); pump()

print(f"\ntest_notifications: {sum(PASS)}/{len(PASS)} PASS")
assert all(PASS)
