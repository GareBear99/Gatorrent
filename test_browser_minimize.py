"""Regression tests: browser-half minimize corrects the WINDOW sizing.

Minimizing the web half must shrink the window by the browser pane's
width so the app half keeps its exact width — it must not stretch to
fill the old window. Restoring grows the window back. Headless, real
GatorrentApp.toggle_browser_pane / ensure_browser_pane_visible code,
pane contents are stand-ins (full app look is the Mac test). Run:
    QT_QPA_PLATFORM=offscreen python3 test_browser_minimize.py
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
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name

def pump(ms=250):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents(); time.sleep(0.01)

# Real GatorrentApp object, heavy __init__ bypassed; toggle methods are
# the actual shipped code.
w = Main.GatorrentApp.__new__(Main.GatorrentApp)
QtWidgets.QWidget.__init__(w)
w.donation_panel = None  # resizeEvent guard (full __init__ bypassed)
w.setWindowTitle("Gatorrent")

splitter = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
splitter.setChildrenCollapsible(True)
w.main_splitter = splitter
w._browser_pane_sizes = None
w._browser_minimized_shrink = 0
w._browser_was_maximized = False
w.setLayout(QtWidgets.QHBoxLayout())
w.layout().addWidget(splitter)

left = QtWidgets.QWidget()
lo = QtWidgets.QVBoxLayout(left)
lo.addWidget(QtWidgets.QLabel("app half"))
w.browser_toggle_btn = QtWidgets.QPushButton("🌐»")
w.browser_toggle_btn.clicked.connect(w.toggle_browser_pane)
lo.addWidget(w.browser_toggle_btn)
splitter.addWidget(left)

pane = QtWidgets.QWidget()
po = QtWidgets.QVBoxLayout(pane)
po.addWidget(QtWidgets.QLabel("browser half"))
w.browser_widget = pane
splitter.addWidget(pane)
splitter.setSizes([800, 800])

w.resize(1600, 700); w.show(); pump()
win0, h0 = w.width(), w.height()
left0, browser0 = splitter.sizes()
check("setup 50/50", left0 > 600 and browser0 > 600,
      f"window={win0} sizes={splitter.sizes()}")

# 1. Minimize: window shrinks, app half keeps its width (no stretch).
w.toggle_browser_pane(); pump()
check("minimize hides pane", not pane.isVisible())
check("minimize shrinks window by browser width",
      abs(w.width() - (win0 - browser0)) <= 12,
      f"window {win0} -> {w.width()}, browser was {browser0}")
check("app half does not stretch", abs(left.width() - left0) <= 4,
      f"left {left0} -> {left.width()}")
check("height unchanged", w.height() == h0, f"{h0} -> {w.height()}")

# 2. Restore: window grows back, both halves back to original widths.
w.toggle_browser_pane(); pump()
check("restore shows pane", pane.isVisible())
check("restore grows window back", abs(w.width() - win0) <= 4,
      f"window -> {w.width()} (was {win0})")
sizes = splitter.sizes()
check("restore sizes back", abs(sizes[0] - left0) <= 4 and
      abs(sizes[1] - browser0) <= 8, f"sizes={sizes}")

# 3. User resizes while minimized: restore keeps the new app width and
#    grows the window by the browser width on top of it.
w.toggle_browser_pane(); pump()
w.resize(w.width() + 150, w.height()); pump()
left_resized = left.width()
win_resized = w.width()
w.toggle_browser_pane(); pump()
check("restore after manual resize keeps app width",
      abs(left.width() - left_resized) <= 4,
      f"left {left_resized} -> {left.width()}")
check("restore after manual resize grows window by browser width",
      abs(w.width() - (win_resized + browser0)) <= 12,
      f"window {win_resized} -> {w.width()}")

# 4. Search auto-restore path also corrects window sizing.
w.toggle_browser_pane(); pump()
win_min = w.width()
w.ensure_browser_pane_visible(); pump()
check("ensure_browser_pane_visible restores pane + window",
      pane.isVisible() and w.width() > win_min + 400,
      f"window {win_min} -> {w.width()}")

# 5. Divider dragged shut (window never shrank): restore re-splits the
#    current window instead of growing it.
pane.hide(); splitter.setSizes([splitter.width(), 0]); pump()
w._browser_minimized_shrink = 0
win_drag = w.width()
w.toggle_browser_pane(); pump()
check("drag-collapsed restore does not grow window",
      pane.isVisible() and abs(w.width() - win_drag) <= 4,
      f"window {win_drag} -> {w.width()}, sizes={splitter.sizes()}")

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
w.close(); pump(100)
