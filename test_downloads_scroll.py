"""Regression test: downloads-list scroll works over the WHOLE row.

Gary (2026-12-10): "the scroll only works on left side in downloads".
Wheel events landing on child widgets covering a download row
(title label, progress bar, buttons, seeding checkbox) must scroll
the downloads list exactly like wheel over the bare list does.
Headless, real GatorrentApp.add_item_widget / eventFilter code with
real DownloadItem rows (stopped, so no workers start). Run:
    QT_QPA_PLATFORM=offscreen python3 test_downloads_scroll.py
Requires PyQt5.
"""
import os, sys, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PyQt5 import QtWidgets, QtCore, QtGui
app = QtWidgets.QApplication(sys.argv)
import Main

PASS = []
def check(name, cond, detail=""):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name

def pump(ms=200):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents(); time.sleep(0.01)

# Real GatorrentApp object, heavy __init__ bypassed; add_item_widget
# and eventFilter are the actual shipped code.
w = Main.GatorrentApp.__new__(Main.GatorrentApp)
QtWidgets.QWidget.__init__(w)
w.cfg = {"theme": "dark", "seeding_default": True,
         "download_path": "/tmp", "favorites": []}
w.egging_siphon_manager = None
w.donation_panel = None
w.selected_item = None

outer = QtWidgets.QVBoxLayout(w)
w.scroll_area = QtWidgets.QScrollArea()
w.scroll_area.setObjectName("DownloadListScrollArea")
w.scroll_area.setWidgetResizable(True)
w.scroll_widget = QtWidgets.QWidget()
w.list_area = QtWidgets.QVBoxLayout(w.scroll_widget)
w.scroll_area.setWidget(w.scroll_widget)
w.scroll_widget.installEventFilter(w)  # as in GatorrentApp.__init__
outer.addWidget(w.scroll_area, 1)

items = []
for i in range(12):
    items.append(w.add_item_widget({
        "name": f"Item {i} " + "x" * 60,
        "magnet": "magnet:?xt=urn:btih:abc",
        "stopped": True, "seeding": True}))
w.list_area.addStretch()

w.resize(800, 400); w.show(); pump()
bar = w.scroll_area.verticalScrollBar()
check("list actually scrollable", bar.maximum() > 0,
      f"max={bar.maximum()} item={items[0].size()}")

def wheel(widget, pos=None):
    """One wheel notch down delivered to `widget` (as Qt delivers it
    to the topmost widget under the pointer). Returns bar movement."""
    bar.setValue(0); pump(50)
    pos = pos or QtCore.QPoint(max(1, widget.width() // 2),
                               max(1, widget.height() // 2))
    ev = QtGui.QWheelEvent(
        QtCore.QPointF(pos), QtCore.QPointF(widget.mapToGlobal(pos)),
        QtCore.QPoint(0, 0), QtCore.QPoint(0, -240), 0,
        QtCore.Qt.Vertical, QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)
    pump(50)
    return bar.value()

it = items[0]
# Every horizontal slice of the row, at header / progress / buttons
# heights: wheel must scroll, left, centre and right alike.
for frac in (0.02, 0.25, 0.5, 0.75, 0.98):
    for yfrac, label in ((0.15, "header"), (0.45, "progress"),
                         (0.85, "buttons")):
        p = QtCore.QPoint(int(it.width() * frac), int(it.height() * yfrac))
        child = it.childAt(p) or it
        local = child.mapFrom(it, p) if child is not it else p
        moved = wheel(child, local)
        check(f"wheel x={frac} {label} ({type(child).__name__}) scrolls",
              moved > 0, f"bar={moved}")

# Named right-side children explicitly.
for name, child in (("title label", it.title_lbl),
                    ("progress bar", it.progress),
                    ("stats label", it.stats_lbl),
                    ("play button", it.play_btn),
                    ("star button", it.star_btn),
                    ("seeding checkbox", it.seed_chk),
                    ("item frame", it),
                    ("empty list area", w.scroll_widget)):
    moved = wheel(child)
    check(f"wheel over {name} scrolls", moved > 0, f"bar={moved}")

# Scroll-lock respected: a disabled scrollbar (guided tour) must not
# be driven by forwarded wheel events.
bar.setEnabled(False)
moved = wheel(it.title_lbl)
check("tour scroll-lock not fought", moved == 0, f"bar={moved}")
bar.setEnabled(True)

# Wheel outside the downloads list is untouched.
outside = QtWidgets.QLabel("outside", w)
outside.show(); pump(50)
moved = wheel(outside)
check("wheel outside downloads untouched", moved == 0, f"bar={moved}")

# --- Mac trackpad reality (Gary 2026-12-11: "only scrolls on the
# very left and is even worse now"). Qt's scroll area ignores
# pixelDelta-only events, so the filter must move the bar itself.
def wheel_event(widget, pixel=(0, 0), angle=(0, 0),
                phase=QtCore.Qt.NoScrollPhase,
                modifiers=QtCore.Qt.NoModifier):
    pos = QtCore.QPoint(max(1, widget.width() // 2),
                        max(1, widget.height() // 2))
    ev = QtGui.QWheelEvent(
        QtCore.QPointF(pos), QtCore.QPointF(widget.mapToGlobal(pos)),
        QtCore.QPoint(*pixel), QtCore.QPoint(*angle), 0,
        QtCore.Qt.Vertical, QtCore.Qt.NoButton, modifiers, phase)
    QtWidgets.QApplication.sendEvent(widget, ev)
    pump(20)
    return ev

bar.setValue(0); pump(20)
wheel_event(it.progress, pixel=(0, -40))
check("trackpad pixelDelta-only over progress scrolls 1:1",
      bar.value() == 40, f"bar={bar.value()}")

bar.setValue(100); pump(20)
wheel_event(it.title_lbl, pixel=(0, 30),
            phase=QtCore.Qt.ScrollUpdate)
check("trackpad pixelDelta up over title scrolls back",
      bar.value() == 70, f"bar={bar.value()}")

# Small fractional angle deltas accumulate instead of rounding away.
bar.setValue(0); pump(20)
for _ in range(10):
    wheel_event(it.stats_lbl, angle=(0, -1),
                phase=QtCore.Qt.ScrollUpdate)
check("tiny angle deltas accumulate", bar.value() > 0,
      f"bar={bar.value()}")

# Phase-only events (ScrollBegin/End, zero delta) move nothing and
# do not error.
before = bar.value()
wheel_event(it.play_btn, phase=QtCore.Qt.ScrollBegin)
wheel_event(it.play_btn, phase=QtCore.Qt.ScrollEnd)
check("phase-only events move nothing", bar.value() == before,
      f"bar={bar.value()}")

# A child created AFTER add_item_widget (no per-widget filter on it)
# still scrolls via the application-level filter, as installed in
# GatorrentApp.__init__.
app.installEventFilter(w)
late = QtWidgets.QPushButton("late child", it)
late.setGeometry(it.width() - 120, 2, 110, 24)
late.show(); pump(20)
bar.setValue(0); pump(20)
wheel_event(late, pixel=(0, -55))
check("late-created right-side child scrolls (app-level filter)",
      bar.value() == 55, f"bar={bar.value()}")
app.removeEventFilter(w)
late.hide(); late.deleteLater(); pump(20)

# Ctrl+wheel is zoom, never a list scroll.
bar.setValue(0); pump(20)
wheel_event(it.progress, angle=(0, -240),
            modifiers=QtCore.Qt.ControlModifier)
check("ctrl+wheel does not scroll list", bar.value() == 0,
      f"bar={bar.value()}")

# --- Gary 2026-12-18: whole right half cannot scroll. The extreme
# right edge is the scrollbar itself, whose NATIVE wheel handling
# ignores pixelDelta-only trackpad events (probed: moved 0), and
# just right of it sits the splitter handle/gutter, which is not a
# downloads descendant at all. Both must scroll via the filter.
app.installEventFilter(w)
bar.setValue(0); pump(20)
wheel_event(bar, pixel=(0, -40), phase=QtCore.Qt.ScrollUpdate)
check("trackpad pixelDelta over scrollbar itself scrolls 1:1",
      bar.value() == 40, f"bar={bar.value()}")

bar.setValue(0); pump(20)
wheel_event(bar, angle=(0, -240))
check("mouse angleDelta over scrollbar itself scrolls",
      bar.value() > 0, f"bar={bar.value()}")

# Splitter-strip widget: not a downloads descendant, pointer in the
# narrow strip immediately right of the scroll area.
strip_widget = QtWidgets.QWidget(w)
sa_right = w.scroll_area.mapTo(w, QtCore.QPoint(
    w.scroll_area.width(), 0)).x()
strip_widget.setGeometry(sa_right + 1, 100, 6, 60)
strip_widget.show(); pump(20)
bar.setValue(0); pump(20)
wheel_event(strip_widget, pixel=(0, -45),
            phase=QtCore.Qt.ScrollUpdate)
check("trackpad over splitter strip right of downloads scrolls",
      bar.value() == 45, f"bar={bar.value()}")

# Overlay widget sitting over the right half of the list (not a
# downloads descendant) must not create a dead zone either.
overlay = QtWidgets.QWidget(w)
overlay.setGeometry(w.scroll_area.width() // 2, 80,
                    w.scroll_area.width() // 2, 120)
overlay.show(); overlay.raise_(); pump(20)
bar.setValue(0); pump(20)
wheel_event(overlay, pixel=(0, -50), phase=QtCore.Qt.ScrollUpdate)
check("trackpad over overlay on right half scrolls",
      bar.value() == 50, f"bar={bar.value()}")
overlay.hide(); strip_widget.hide(); pump(20)

# Mouse notch carrying a small pixelDelta alongside full
# angleDelta (no scroll phase) scrolls a full notch, not 2px.
bar.setValue(0); pump(20)
wheel_event(it.progress, pixel=(0, -2), angle=(0, -120))
check("mouse notch with small pixelDelta scrolls full notch",
      bar.value() >= 20, f"bar={bar.value()}")
app.removeEventFilter(w)

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
