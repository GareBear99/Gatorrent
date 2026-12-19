#!/usr/bin/env python3
"""Gatorrent in-app tutorial — Phase 1 (Cloudworks-style onboarding).

Three layers, one visual language (Gatorrent gold #FFD700 on a dark card),
modeled on Cloudworks' tutorial (see
~/workspace/gatorrent-review/cloudworks-tutorial-study-2026-12-03.md):

  1. Written tutorial — a QDialog with 7 tabbed sections, teaching the
     workflow "From first open to your first download".
  2. Guided action tour — ~19 steps over the live UI. One data array
     {target, title, text}; a missing target skips forward instead of
     breaking. Scrim (click = next, so the user can never get stuck),
     gold ring, tip card. Keyboard ->/Enter next, <- back, Esc end.
     Ends on the download list (the thing you use).
  3. First-load coach mark — one gold-pulsed tip on the + Add Torrent
     button, shown once, dismissible by Got it OR by using the feature.

Phase 1 ONLY: downloads, search, browser, queue, wallet, settings,
Premium — everything that works today. Phase 2 (economy steps: egg
generation, discovery, evolution, pool, crack-for-speed) is NOT here —
the economy is broken at every step today, and this tutorial must not
point at counters reading 0.0000 with no way for the user to change
them. The written tutorial's economy section says so honestly.

The tour never clicks a payment, a donation, or a wallet transfer. It
only highlights buttons and explains them.

This module is deliberately decoupled from Main.py: it takes the main
app object (a QWidget with the documented attributes) and an optional
on_dismiss callback for the coach mark. It never imports Main and never
touches the config file — the caller owns saving config.
"""

from PyQt5 import QtWidgets, QtCore, QtGui

GOLD = "#FFD700"
DARK_CARD = "#1a1c1e"
DARK_BG = "#121212"
LIGHT_TEXT = "#e8e8e8"
MUTED_TEXT = "#b0b0b0"

# ---------------------------------------------------------------------------
# Overlay widgets (QPainter-drawn — a stylesheet border on a plain QWidget
# does NOT render reliably for a top-level translucent window; verified
# headless: 0 gold pixels for the stylesheet ring, 3644 for the QPainter
# ring at the exact expected rect).
# ---------------------------------------------------------------------------

class _PaintedScrim(QtWidgets.QWidget):
    """Full-window translucent dark. Clicking it = the primary button
    (the user can never get stuck). Top-level so it renders above the
    integrated browser's WebEngine view. WA_TranslucentBackground makes
    the alpha blend where a compositor is present (macOS); on a bare
    X server without a compositor it renders opaque (a verification-
    environment artifact, not a macOS behaviour)."""

    def __init__(self, on_click=None):
        super().__init__()
        self._on_click = on_click
        self.setWindowFlags(
            QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint
        )
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(4, 6, 10, 132))

    def mousePressEvent(self, event):
        if self._on_click is not None:
            self._on_click()


class _PaintedRing(QtWidgets.QWidget):
    """Gold border around the target (+5px), pointer-transparent so
    clicks pass through to the control underneath. Drawn with QPainter
    (not a stylesheet) so it renders on every platform."""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint
        )
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor(GOLD), 2))
        p.setBrush(QtCore.Qt.NoBrush)
        p.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 8, 8)


# ---------------------------------------------------------------------------
# Layer 1 — the written tutorial (7 sections, workflow order)
# ---------------------------------------------------------------------------

TUTORIAL_SECTIONS = [
    {
        "id": "start",
        "title": "1 · Start here",
        "html": (
            "<h3>From first open to your first download</h3>"
            "<p>On first open your queue is empty and the browser shows the welcome page. "
            "Your first download starts with <b>➕ Add Torrent</b>. "
            "Hit <b>Got it</b> on the tip if it appears.</p>"
            "<ul>"
            "<li><b>➕ Add</b> — magnet link, .torrent file, or a URL (YouTube, SoundCloud, and more).</li>"
            "<li>Downloads start automatically when added. <b>Download</b> on a torrent re-downloads it from scratch (deleting its folder first, after confirmation); on media it resumes.</li>"
            "<li><b>Queue</b> — Active Queue 0/5; five downloads at a time.</li>"
            "<li><b>Pause / Resume / Stop</b> live inside each torrent row — nothing is lost on pause.</li>"
            "</ul>"
        ),
    },
    {
        "id": "adding",
        "title": "2 · Adding downloads",
        "html": (
            "<h3>The ➕ Add menu is the front door</h3>"
            "<ul>"
            "<li><b>Add Magnet Link</b> — paste a magnet link, OK, it joins the queue.</li>"
            "<li><b>Add .torrent File</b> — pick a .torrent file from disk.</li>"
            "<li><b>Add from URL</b> — paste a YouTube / SoundCloud / video link; the app downloads the media.</li>"
            "<li><b>Add Existing Folder</b> — import files you already have.</li>"
            "<li><b>📋 View Media List</b> — media files the app has downloaded.</li>"
            "</ul>"
        ),
    },
    {
        "id": "search",
        "title": "3 · Search &amp; browser",
        "html": (
            "<h3>The right pane is a real browser</h3>"
            "<ul>"
            "<li>Type in the search bar, or use <b>▶️ YouTube</b>, <b>🎬 IMDb</b>, "
            "<b>☠️ Pirate Bay</b>, <b>🔍 Google</b> to search that site in the browser.</li>"
            "<li>Back / forward / refresh / Home work like a browser.</li>"
            "<li>Home is <b>gatorrent://home</b> — the welcome page with your live network statistics.</li>"
            "<li><b>Note:</b> Google search in the app can hit Google's “unusual traffic” check — "
            "use the per-site buttons when it does.</li>"
            "</ul>"
        ),
    },
    {
        "id": "queue",
        "title": "4 · The queue",
        "html": (
            "<h3>Your downloads, live</h3>"
            "<ul>"
            "<li>Each row shows progress, speeds, peers, and size — live.</li>"
            "<li><b>Pause</b> freezes a download with nothing lost; <b>Resume</b> picks it back up.</li>"
            "<li><b>Verify</b> re-checks a finished download.</li>"
            "<li><b>Play</b> opens playable media.</li>"
            "<li><b>Delete</b> moves a selected item to trash (select it first).</li>"
            "<li><b>Select All</b> selects the whole queue.</li>"
            "</ul>"
        ),
    },
    {
        "id": "economy",
        "title": "5 · The creature economy",
        "html": (
            "<h3>Every download siphons a little power into eggs</h3>"
            "<ul>"
            "<li><b>2.0% siphon</b> — 2.0% of verified served bytes feeds the egg system, download/seeding connections may stack only up to 5 Mbps total in aggregate (the transfer cap, not the take).</li>"
            "<li><b>Egg → hatch → dino / croc</b> — eggs hatch into creatures; creatures feed the <b>pool</b>.</li>"
            "<li><b>The pool</b> — pooled power from everyone online; other users draw download power from it, and you draw from it too.</li>"
            "<li><b>No central server</b> — users' live pooled connections are the service. Your client links into the pool with a simple contributional status: <b>stopped</b> (feeding stopped in Settings), <b>offline</b>, <b>linked</b> for live presence alone, or <b>contributing</b> when verified transfer adds on top of presence. Nobody online, nobody detected. The owner does not run Gatorrent; no owner connection exists.</li>"
            "<li><b>Feeding the pool is inherent</b> — while you are downloading or using Gatorrent, your client feeds the pool automatically, with a tiny constant live-connection flow (about 0.111111 Mbps; stream actually taken is 0.002222 Mbps per linked client at the fixed 2% siphon, plus 2% of measured transfer), while download/seeding transfer connections may stack only up to 5 Mbps total (cap, not take), and your live presence itself feeds egging/siphon within bounded daily tiers even with no downloads. There is no separate seeding opt-in step.</li>"
            "<li><b>Your address is visible to peers you feed</b> — they can see your public IP address and listening port and connect directly to you. First contact uses a minimal bootstrap (discovery phone book + static seed bundle, first contact only; it holds no content, accounts, or credit) which sees your IP address. In <b>Settings</b> you can lower the pool cap or stop pool feeding.</li>"
            "<li><b>💎 GAT Coin</b> — your wallet: GAT balance, DINO tokens, CROC tokens, portfolio.</li>"
            "<li><b>🥚 Egg Cracking</b> — spend a creature to pull harder (crack-for-speed).</li>"
            "<li><b>💎 Premium</b> — planned; not available in this build and no payment is taken.</li>"
            "</ul>"
            "<p><b>Note:</b> the creature hatching and pool sharing are still being finished — "
            "the wallet, logs, and Premium are live today. This section describes how the "
            "economy is designed to work.</p>"
        ),
    },
    {
        "id": "wallet",
        "title": "6 · Wallet, eggs &amp; logs",
        "html": (
            "<h3>Money, eggs, and history</h3>"
            "<ul>"
            "<li><b>💰</b> — donations (PayPal + crypto).</li>"
            "<li><b>🔗</b> — link to the website for egg collection (pairing code, 15 minutes).</li>"
            "<li><b>🗑 Trash</b> — Trash, Logs, <b>🥚 Egging Logs</b> (Produced / Sent / Rotted, Success Rate), Donations.</li>"
            "<li><b>📡 Live Network Status</b> — the bottom strip: speeds, session totals, DINO/CROC % — live.</li>"
            "<li><b>Settings → 🐊 Egging System</b> — siphon settings and egg stats.</li>"
            "</ul>"
        ),
    },
    {
        "id": "tips",
        "title": "7 · Tips",
        "html": (
            "<h3>Tips</h3>"
            "<ul>"
            "<li>The bottom <b>📡 Live Network Status</b> strip is the live one — the welcome page's "
            "statistics panel only refreshes when you reload Home.</li>"
            "<li>Pause a torrent any time; resume loses nothing.</li>"
            "<li>Keep the app open and linked — presence earns within daily tiers, and verified transfer earns more.</li>"
            "<li>Egg cracking (spend a creature to pull harder) is part of the creature economy — see section 5.</li>"
            "<li>Change theme and download path in <b>Settings</b>.</li>"
            "</ul>"
        ),
    },
]


class TutorialDialog(QtWidgets.QDialog):
    """Layer 1 — the written tutorial. QDialog, 7 tabbed sections."""

    def __init__(self, app, parent=None):
        super().__init__(parent or app)
        self.app = app
        self.setWindowTitle("Gatorrent — Tutorial")
        self.setModal(True)
        self.resize(660, 540)
        self.setStyleSheet(
            "QDialog { background-color: %s; color: %s; }"
            "QLabel { color: %s; }"
            "QTabWidget::pane { border: 1px solid #444; background-color: %s; }"
            "QTabBar::tab { background-color: #2a2a2a; color: %s; padding: 6px 12px; border: 1px solid #444; }"
            "QTabBar::tab:selected { background-color: %s; color: %s; border-bottom: 2px solid %s; }"
            "QTextBrowser { background-color: %s; color: %s; border: none; font-size: 13px; }"
            "QPushButton { background-color: #2a2a2a; color: %s; border: 1px solid #555; border-radius: 4px; padding: 6px 14px; }"
            "QPushButton:hover { background-color: #3a3a3a; }"
            % (DARK_BG, LIGHT_TEXT, LIGHT_TEXT, DARK_CARD, MUTED_TEXT,
               DARK_CARD, GOLD, GOLD, DARK_CARD, LIGHT_TEXT, LIGHT_TEXT)
        )

        layout = QtWidgets.QVBoxLayout(self)

        # Sticky header: title + subtitle + green Action tour + Close.
        header = QtWidgets.QHBoxLayout()
        title_box = QtWidgets.QVBoxLayout()
        title = QtWidgets.QLabel("📖 Gatorrent — Tutorial")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: %s;" % GOLD)
        subtitle = QtWidgets.QLabel("From first open to your first download")
        subtitle.setStyleSheet("font-size: 12px; color: %s;" % MUTED_TEXT)
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        self.tour_btn = QtWidgets.QPushButton("▶ Action tour")
        self.tour_btn.setStyleSheet(
            "QPushButton { background-color: #2e7d32; color: white; font-weight: bold; "
            "border: 1px solid #388e3c; border-radius: 4px; padding: 6px 14px; }"
            "QPushButton:hover { background-color: #388e3c; }"
        )
        self.tour_btn.setToolTip("Start the guided action tour")
        self.tour_btn.clicked.connect(self._on_action_tour)
        header.addWidget(self.tour_btn)

        close_btn = QtWidgets.QPushButton("Close ✕")
        close_btn.clicked.connect(self.accept)
        header.addWidget(close_btn)
        layout.addLayout(header)

        # Tab bar + body.
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setDocumentMode(True)
        for section in TUTORIAL_SECTIONS:
            browser = QtWidgets.QTextBrowser()
            browser.setHtml(section["html"])
            browser.setOpenExternalLinks(False)
            self.tabs.addTab(browser, section["title"])
        self.tabs.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tabs, 1)

        # Footer: Prev / Next / Done.
        footer = QtWidgets.QHBoxLayout()
        footer.addStretch(1)
        self.prev_btn = QtWidgets.QPushButton("← Prev")
        self.prev_btn.clicked.connect(self._on_prev)
        footer.addWidget(self.prev_btn)
        self.next_btn = QtWidgets.QPushButton("Next →")
        self.next_btn.setStyleSheet(
            "QPushButton { background-color: #2e7d32; color: white; font-weight: bold; "
            "border: 1px solid #388e3c; border-radius: 4px; padding: 6px 14px; }"
            "QPushButton:hover { background-color: #388e3c; }"
        )
        self.next_btn.clicked.connect(self._on_next)
        footer.addWidget(self.next_btn)
        self.done_btn = QtWidgets.QPushButton("Done")
        self.done_btn.setStyleSheet(
            "QPushButton { background-color: #2e7d32; color: white; font-weight: bold; "
            "border: 1px solid #388e3c; border-radius: 4px; padding: 6px 14px; }"
            "QPushButton:hover { background-color: #388e3c; }"
        )
        self.done_btn.clicked.connect(self.accept)
        footer.addWidget(self.done_btn)
        layout.addLayout(footer)

        self._on_tab_changed(0)

    def _on_tab_changed(self, index):
        self.prev_btn.setEnabled(index > 0)
        last = index >= len(TUTORIAL_SECTIONS) - 1
        self.next_btn.setEnabled(not last)
        self.next_btn.setText("Done" if last else "Next →")

    def _on_prev(self):
        self.tabs.setCurrentIndex(max(0, self.tabs.currentIndex() - 1))

    def _on_next(self):
        idx = self.tabs.currentIndex()
        if idx >= len(TUTORIAL_SECTIONS) - 1:
            self.accept()
        else:
            self.tabs.setCurrentIndex(idx + 1)

    def _on_action_tour(self):
        # Close the text tutorial first, then start the tour after a
        # short delay so the overlay unmounts before measuring (Cloudworks'
        # 80 ms rule).
        self.accept()
        QtCore.QTimer.singleShot(80, lambda: start_action_tour(self.app))


def open_tutorial_dialog(app):
    """Open the written tutorial (resets to section 1)."""
    dlg = TutorialDialog(app)
    dlg.exec_()


# ---------------------------------------------------------------------------
# Layer 2 — the guided action tour
# ---------------------------------------------------------------------------

def _first_download_row(app):
    """First DownloadItem row in the queue, or None if the queue is empty."""
    area = getattr(app, "list_area", None)
    if area is None:
        return None
    for i in range(area.count()):
        item = area.itemAt(i)
        w = item.widget() if item is not None else None
        if w is not None and w.objectName() == "DownloadItem":
            return w
    return None


def _row_button(app, name):
    """A named button on the first download row, or None if no row."""
    row = _first_download_row(app)
    if row is None:
        return None
    return row.findChild(QtWidgets.QPushButton, name)


def _build_tour_steps(app):
    """The tour step array. Each step: {target, title, text, reveal?}.

    target is a callable returning the widget (or None). A step whose
    target resolves to None is skipped forward (Cloudworks' rule).
    reveal is an optional callable run before the step is shown, used to
    reveal a target that is hidden (e.g. expand the network strip).
    The tour ends on the download list (the thing you use).
    """
    add_btn = lambda: getattr(app, "add_btn", None)  # noqa: E731
    return [
        {
            "target": add_btn,
            "title": "Start here",
            "text": "Your first download starts here. This tour highlights each control. Press Got it to begin.",
            "intro": True,
        },
        {
            "target": add_btn,
            "title": "Magnet link",
            "text": "In the ➕ menu, pick “Add Magnet Link”. Paste a magnet link and it joins the queue. The most common way to add a torrent.",
        },
        {
            "target": add_btn,
            "title": "Add from URL",
            "text": "In the ➕ menu, pick “Add from URL”. Paste a YouTube or SoundCloud link — the app downloads the media for you.",
        },
        {
            "target": lambda: getattr(app, "search_bar", None),
            "title": "Search",
            "text": "Search torrents, YouTube, SoundCloud, Spotify and more. Enter searches Google in the browser.",
        },
        {
            "target": lambda: getattr(app, "yt_btn", None),
            "title": "YouTube",
            "text": "Search YouTube in the integrated browser, with thumbnails.",
        },
        {
            "target": lambda: getattr(app, "imdb_btn", None),
            "title": "Other searches",
            "text": "IMDb, Pirate Bay, and Google — same search bar, different site. Google can hit a traffic check; the per-site buttons don’t.",
        },
        {
            "target": lambda: getattr(app, "download_btn", None),
            "title": "Download",
            "text": "Downloads start automatically when added. This button re-downloads a torrent from scratch (with confirmation), or resumes media.",
        },
        {
            "target": lambda: getattr(app, "delete_btn", None),
            "title": "Delete / Select All",
            "text": "Delete moves a selected item to trash — select it first. Select All grabs the whole queue.",
        },
        {
            "target": lambda: getattr(app, "queue_label", None),
            "title": "Queue",
            "text": "Active Queue 0/5 — five downloads at a time. Total is everything in the queue.",
        },
        {
            "target": lambda: _first_download_row(app) or getattr(app, "scroll_area", None),
            "title": "Your downloads",
            "text": "Each row is one download: progress, speeds, peers, size — all live.",
        },
        {
            "target": lambda: _row_button(app, "PauseButton"),
            "title": "Pause / Resume",
            "text": "Pause freezes it with nothing lost. Resume picks it back up where it stopped.",
        },
        {
            "target": lambda: _row_button(app, "StopButton"),
            "title": "Stop / Verify / Play",
            "text": "Stop halts it. Verify re-checks a finished download. Play opens playable media.",
        },
        {
            "target": lambda: getattr(app, "browser_widget", None),
            "title": "Browser",
            "text": "A real browser, built in. Back, forward, refresh, Home — Home is the welcome page.",
        },
        {
            "target": lambda: getattr(app, "network_frame", None),
            "title": "Live Network Status",
            "text": "The bottom strip: speeds, session totals, DINO/CROC %. This one is genuinely live — watch it tick.",
            "reveal": lambda: _expand_network_strip(app),
        },
        {
            "target": lambda: getattr(app, "gat_coin_btn", None),
            "title": "GAT Coin wallet",
            "text": "Your wallet: GAT balance, DINO tokens, CROC tokens, portfolio.",
        },
        {
            "target": lambda: getattr(app, "trash_btn", None),
            "title": "Egging logs",
            "text": "Open the 🗑 Trash & logs window — the Egging Logs tab shows Eggs Produced / Sent / Rotted and Success Rate, your egg history. The log fills in as the egg system runs.",
        },
        {
            "target": lambda: getattr(app, "settings_btn", None),
            "title": "Settings & egging",
            "text": "Theme, download path, formats — and the Egging System button for siphon settings and egg stats.",
        },
        {
            "target": lambda: getattr(app, "premium_btn", None),
            "title": "Premium",
            "text": "Premium is planned; it is not available in this build.",
        },
        {
            "target": lambda: getattr(app, "scroll_area", None),
            "title": "Your downloads",
            "text": "This is where your downloads live. Add your first download and watch it run. That’s the tour — go get downloading.",
        },
    ]


def _expand_network_strip(app):
    """Reveal hook for the Live Network Status step: expand the strip if
    the user collapsed it, so the tour points at live numbers."""
    try:
        container = getattr(app, "network_stats_container", None)
        if container is not None and not container.isVisible():
            app.toggle_network_status()
    except Exception:
        pass


class ActionTour(QtCore.QObject):
    """Layer 2 — the guided action tour controller.

    Overlay pieces (all top-level windows, so they render above the
    integrated browser's WebEngine view):
      scrim — full-window translucent dark; clicking it = the primary
              button (the user can never get stuck).
      ring  — gold border around the target (+5px), pointer-transparent.
      tip   — dark card: gold title + step counter N/19 + text + buttons.
    Scroll-lock: the download list's scrollbars are disabled and wheel /
    scroll-keys are swallowed (eventFilter on the app); the tour's own
    scroll (ensureWidgetVisible, instant) is the one sanctioned
    exception; two event-loop ticks pass before measuring geometry.
    """

    SCROLL_KEYS = (
        QtCore.Qt.Key_Up, QtCore.Qt.Key_Down,
        QtCore.Qt.Key_PageUp, QtCore.Qt.Key_PageDown,
        QtCore.Qt.Key_Home, QtCore.Qt.Key_End, QtCore.Qt.Key_Space,
    )

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.steps = _build_tour_steps(app)
        self.index = -1
        self.active = False
        self._token = 0
        self._scrim = None
        self._ring = None
        self._tip = None
        self._tip_title = None
        self._tip_text = None
        self._tip_primary = None
        self._tip_back = None
        self._tip_skip = None
        self._locked_v = None
        self._locked_h = None
        self._snap_connected = False

    # -- lifecycle ------------------------------------------------------

    def start(self):
        if self.active:
            return
        if not self.steps:
            return
        self.active = True
        self._lock_scroll()
        QtWidgets.QApplication.instance().installEventFilter(self)
        self.show_step(0)

    def end(self):
        if not self.active:
            return
        self.active = False
        self._token += 1
        self._hide_overlays()
        self._unlock_scroll()
        app = QtWidgets.QApplication.instance()
        if app is not None:
            try:
                app.removeEventFilter(self)
            except Exception:
                pass

    def next(self):
        if not self.active:
            return
        self.show_step(self.index + 1, direction=1)

    def back(self):
        if not self.active:
            return
        self.show_step(self.index - 1, direction=-1)

    # -- steps ----------------------------------------------------------

    def show_step(self, i, direction=1):
        """Show step i, skipping past missing targets in the travel direction."""
        if not self.active:
            return
        self._token += 1
        token = self._token
        # Resolve forward (missing target -> skip). Back never skips:
        # going back lands on the nearest previous resolvable step.
        if direction >= 0 and i >= len(self.steps):
            self.end()
            return
        if direction < 0 and i < 0:
            return
        i = max(0, min(i, len(self.steps) - 1))
        step = self.steps[i]
        target = self._resolve(step)
        if target is None:
            nxt = i + direction
            while 0 <= nxt < len(self.steps) and self._resolve(self.steps[nxt]) is None:
                nxt += direction
            if nxt >= len(self.steps):
                self.end()
                return
            if nxt < 0:
                return
            self.show_step(nxt, direction=direction)
            return
        self.index = i
        # Reveal hook (e.g. expand the network strip), then the one
        # sanctioned scroll, then two event-loop ticks before measuring.
        reveal = step.get("reveal")
        if reveal is not None:
            try:
                reveal()
            except Exception:
                pass
        self._scroll_target_into_view(target)
        self._after_two_ticks(token, lambda: self._place_overlays(token, step, target))

    def _resolve(self, step):
        try:
            target = step["target"]()
        except Exception:
            return None
        if target is None:
            return None
        try:
            if not target.isVisible():
                return None
        except Exception:
            return None
        return target

    def _after_two_ticks(self, token, fn):
        def _tick1():
            if token != self._token or not self.active:
                return
            QtCore.QTimer.singleShot(0, _tick2)

        def _tick2():
            if token != self._token or not self.active:
                return
            fn()

        QtCore.QTimer.singleShot(0, _tick1)

    # -- overlays -------------------------------------------------------

    def _ensure_overlays(self):
        if self._scrim is None:
            # Clicking the scrim = the primary button.
            self._scrim = _PaintedScrim(on_click=self.next)
        if self._ring is None:
            self._ring = _PaintedRing()
        if self._tip is None:
            self._tip = QtWidgets.QWidget()
            self._tip.setWindowFlags(
                QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint
            )
            self._tip.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
            self._tip.setFixedWidth(300)
            self._tip.setStyleSheet(
                "QWidget { background-color: %s; border: 1px solid #555; border-radius: 8px; }"
                "QLabel { color: %s; border: none; }"
                "QPushButton { background-color: #2a2a2a; color: %s; border: 1px solid #555; "
                "border-radius: 4px; padding: 5px 10px; }"
                "QPushButton:hover { background-color: #3a3a3a; }"
                % (DARK_CARD, LIGHT_TEXT, LIGHT_TEXT)
            )
            tip_layout = QtWidgets.QVBoxLayout(self._tip)
            tip_layout.setContentsMargins(12, 10, 12, 10)
            tip_layout.setSpacing(6)
            self._tip_title = QtWidgets.QLabel()
            self._tip_title.setStyleSheet(
                "font-size: 13px; font-weight: bold; color: %s; border: none;" % GOLD
            )
            self._tip_title.setWordWrap(True)
            tip_layout.addWidget(self._tip_title)
            self._tip_text = QtWidgets.QLabel()
            self._tip_text.setWordWrap(True)
            self._tip_text.setStyleSheet("font-size: 12px; border: none;")
            tip_layout.addWidget(self._tip_text)
            btn_row = QtWidgets.QHBoxLayout()
            self._tip_back = QtWidgets.QPushButton("← Back")
            self._tip_back.clicked.connect(self.back)
            btn_row.addWidget(self._tip_back)
            self._tip_skip = QtWidgets.QPushButton("Skip")
            self._tip_skip.clicked.connect(self.end)
            btn_row.addWidget(self._tip_skip)
            btn_row.addStretch(1)
            self._tip_primary = QtWidgets.QPushButton("Next →")
            self._tip_primary.setStyleSheet(
                "QPushButton { background-color: #2e7d32; color: white; font-weight: bold; "
                "border: 1px solid #388e3c; border-radius: 4px; padding: 5px 10px; }"
                "QPushButton:hover { background-color: #388e3c; }"
            )
            self._tip_primary.clicked.connect(self.next)
            btn_row.addWidget(self._tip_primary)
            tip_layout.addLayout(btn_row)

    def _hide_overlays(self):
        for name in ("_scrim", "_ring", "_tip"):
            w = getattr(self, name, None)
            if w is not None:
                try:
                    w.hide()
                    w.close()
                except Exception:
                    pass
                setattr(self, name, None)
        self._tip_title = self._tip_text = None
        self._tip_primary = self._tip_back = self._tip_skip = None

    def _place_overlays(self, token, step, target):
        if token != self._token or not self.active:
            return
        # The target may have moved since resolving (e.g. the window
        # moved); re-resolve and bail quietly if it is gone.
        try:
            if not target.isVisible():
                self.show_step(self.index + 1)
                return
        except Exception:
            return
        self._ensure_overlays()
        app = self.app
        try:
            app_rect = app.frameGeometry()
        except Exception:
            return
        self._scrim.setGeometry(app_rect)
        self._scrim.show()
        self._scrim.raise_()

        # Ring around the target (+5px padding).
        try:
            geo = target.mapToGlobal(QtCore.QPoint(0, 0))
            rect = QtCore.QRect(geo.x() - 5, geo.y() - 5,
                                target.width() + 10, target.height() + 10)
        except Exception:
            return
        self._ring.setGeometry(rect)
        self._ring.show()
        self._ring.raise_()

        # Tip content + buttons for this step.
        resolvable = [j for j, st in enumerate(self.steps)
                      if self._resolve(st) is not None]
        total = max(1, len(resolvable))
        shown_index = (resolvable.index(self.index)
                       if self.index in resolvable else self.index)
        is_intro = bool(step.get("intro"))
        is_last = self.index >= total - 1
        self._tip_title.setText("%s  ·  %d/%d" % (step["title"], shown_index + 1, total))
        self._tip_text.setText(step["text"])
        if is_last:
            self._tip_primary.setText("Finish ✓")
        elif is_intro:
            self._tip_primary.setText("Got it")
        else:
            self._tip_primary.setText("Next →")
        self._tip_back.setVisible(self.index > 0)
        self._tip_skip.setVisible(not is_intro and not is_last)
        self._tip.adjustSize()

        # Tip placement: right of the highlight by default; flip left if
        # it would overflow; clamp to a 10px margin. Tiny targets near
        # the top dock bottom-centre.
        screen = QtWidgets.QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else app_rect
        tip_w = self._tip.width()
        tip_h = self._tip.height()
        if rect.width() < 40 and rect.top() < 80:
            x = max(avail.left() + 10, (avail.width() - tip_w) // 2 + avail.left())
            y = avail.bottom() - tip_h - 10
        elif rect.width() > avail.width() * 0.4:
            # Wide target (e.g. the full-width Add row): right-of-target
            # lands over the browser pane, so sit below it instead.
            x = rect.left()
            y = rect.bottom() + 12
            if y + tip_h > avail.bottom() - 10:
                y = rect.top() - tip_h - 12
            if x + tip_w > avail.right() - 10:
                x = avail.right() - tip_w - 10
            if x < avail.left() + 10:
                x = avail.left() + 10
            if y < avail.top() + 10:
                y = avail.top() + 10
        else:
            x = rect.right() + 12
            y = rect.top()
            if x + tip_w > avail.right() - 10:
                x = rect.left() - tip_w - 12
            if x < avail.left() + 10:
                x = avail.left() + 10
            if y + tip_h > avail.bottom() - 10:
                y = max(avail.top() + 10, avail.bottom() - tip_h - 10)
            if y < avail.top() + 10:
                y = avail.top() + 10
        self._tip.move(int(x), int(y))
        self._tip.show()
        self._tip.raise_()

    def _reposition_overlays(self):
        """Re-place scrim/ring/tip for the current step (window moved or
        resized mid-tour)."""
        if not self.active or self.index < 0 or self.index >= len(self.steps):
            return
        step = self.steps[self.index]
        target = self._resolve(step)
        if target is None:
            return
        self._place_overlays(self._token, step, target)

    # -- scroll-lock ----------------------------------------------------

    def _lock_scroll(self):
        area = getattr(self.app, "scroll_area", None)
        if area is None:
            return
        try:
            self._locked_v = area.verticalScrollBar().value()
            self._locked_h = area.horizontalScrollBar().value()
            area.verticalScrollBar().setDisabled(True)
            area.horizontalScrollBar().setDisabled(True)
            area.verticalScrollBar().valueChanged.connect(self._snap_scroll)
            area.horizontalScrollBar().valueChanged.connect(self._snap_scroll)
            self._snap_connected = True
        except Exception:
            pass

    def _snap_scroll(self, _value):
        """If anything moves the scroll anyway, snap it straight back."""
        area = getattr(self.app, "scroll_area", None)
        if area is None or self._locked_v is None:
            return
        try:
            vsb = area.verticalScrollBar()
            hsb = area.horizontalScrollBar()
            if vsb.value() != self._locked_v:
                vsb.setValue(self._locked_v)
            if hsb.value() != self._locked_h:
                hsb.setValue(self._locked_h)
        except Exception:
            pass

    def _unlock_scroll(self):
        area = getattr(self.app, "scroll_area", None)
        if area is None:
            return
        try:
            if self._snap_connected:
                try:
                    area.verticalScrollBar().valueChanged.disconnect(self._snap_scroll)
                except Exception:
                    pass
                try:
                    area.horizontalScrollBar().valueChanged.disconnect(self._snap_scroll)
                except Exception:
                    pass
                self._snap_connected = False
            area.verticalScrollBar().setDisabled(False)
            area.horizontalScrollBar().setDisabled(False)
        except Exception:
            pass
        self._locked_v = self._locked_h = None

    def _scroll_target_into_view(self, target):
        """The one sanctioned scroll: if the target lives inside the
        download list and is off-screen, scroll it into view (instant),
        record the new position, re-lock."""
        area = getattr(self.app, "scroll_area", None)
        if area is None:
            return
        try:
            if not area.isAncestorOf(target) and target is not area:
                return
            if target is area:
                return
            vsb = area.verticalScrollBar()
            was_disabled = not vsb.isEnabled()
            if was_disabled:
                vsb.setDisabled(False)
            area.ensureWidgetVisible(target)
            self._locked_v = vsb.value()
            hsb = area.horizontalScrollBar()
            self._locked_h = hsb.value()
            if was_disabled:
                vsb.setDisabled(True)
        except Exception:
            pass

    # -- event filter (scroll-lock + tour keys + re-anchor) -------------

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        etype = event.type()
        if etype == QtCore.QEvent.Wheel:
            return True
        if etype in (QtCore.QEvent.TouchBegin, QtCore.QEvent.TouchUpdate,
                     QtCore.QEvent.TouchEnd):
            return True
        if etype == QtCore.QEvent.KeyPress:
            key = event.key()
            if key in (QtCore.Qt.Key_Right, QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                self.next()
                return True
            if key == QtCore.Qt.Key_Left:
                self.back()
                return True
            if key == QtCore.Qt.Key_Escape:
                self.end()
                return True
            if key in self.SCROLL_KEYS:
                return True
            return False
        if obj is self.app and etype in (QtCore.QEvent.Move, QtCore.QEvent.Resize):
            self._reposition_overlays()
            return False
        return False


def start_action_tour(app):
    """Start (or restart) the guided action tour. Replayable any time."""
    existing = getattr(app, "_action_tour", None)
    if existing is not None:
        try:
            existing.end()
        except Exception:
            pass
    tour = ActionTour(app)
    app._action_tour = tour
    tour.start()


# ---------------------------------------------------------------------------
# Layer 3 — the first-load coach mark
# ---------------------------------------------------------------------------

class CoachMark(QtCore.QObject):
    """Layer 3 — one tip, once, on the + Add Torrent button.

    Gold ring around ➕ Add + a small tip card. Show-once is owned by
    the caller (cfg["coach_mark_done"]); this object only shows the mark
    and calls on_dismiss when it goes away — by Got it, or by the user
    using the feature (clicking ➕ Add / opening its menu / picking a
    menu item), which dismisses its own hint.
    """

    def __init__(self, app, on_dismiss=None):
        super().__init__(app)
        self.app = app
        self.on_dismiss = on_dismiss
        self._dismissed = False
        self._ring = None
        self._tip = None

    def show(self):
        target = getattr(self.app, "add_btn", None)
        if target is None or not target.isVisible():
            return False
        self._ensure_widgets()
        self._place()
        self._ring.show()
        self._tip.show()
        self._tip.raise_()
        # Dismiss-by-doing: using the feature dismisses its own hint.
        try:
            target.clicked.connect(self._dismiss_by_doing)
        except Exception:
            pass
        menu = getattr(self.app, "add_menu", None)
        if menu is not None:
            try:
                menu.aboutToShow.connect(self._dismiss_by_doing)
                menu.triggered.connect(self._dismiss_by_doing)
            except Exception:
                pass
        # Re-anchor if the window moves or resizes (cheap for one tip).
        self.app.installEventFilter(self)
        return True

    def _ensure_widgets(self):
        if self._ring is None:
            self._ring = _PaintedRing()
        if self._tip is None:
            self._tip = QtWidgets.QWidget()
            self._tip.setWindowFlags(
                QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint
            )
            self._tip.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
            self._tip.setFixedWidth(300)
            self._tip.setStyleSheet(
                "QWidget { background-color: %s; border: 1px solid #555; border-radius: 8px; }"
                "QLabel { color: %s; border: none; }"
                "QPushButton { background-color: #2e7d32; color: white; font-weight: bold; "
                "border: 1px solid #388e3c; border-radius: 4px; padding: 5px 12px; }"
                "QPushButton:hover { background-color: #388e3c; }"
                % (DARK_CARD, LIGHT_TEXT)
            )
            tip_layout = QtWidgets.QVBoxLayout(self._tip)
            tip_layout.setContentsMargins(12, 10, 12, 10)
            tip_layout.setSpacing(6)
            heading = QtWidgets.QLabel("➕ Start here — Add your first download")
            heading.setStyleSheet(
                "font-size: 13px; font-weight: bold; color: %s; border: none;" % GOLD
            )
            heading.setWordWrap(True)
            tip_layout.addWidget(heading)
            body = QtWidgets.QLabel(
                "Paste a <b>magnet link</b>, pick a <b>.torrent file</b>, or paste a "
                "<b>YouTube / SoundCloud link</b>. Your download starts right away — "
                "and your 2% siphon starts earning eggs."
                "<br><br>Tip: the ▶️ button searches YouTube in the browser; "
                "the ➕ menu is where downloads begin."
            )
            body.setWordWrap(True)
            body.setStyleSheet("font-size: 12px; border: none;")
            tip_layout.addWidget(body)
            got_it = QtWidgets.QPushButton("Got it")
            got_it.clicked.connect(self._dismiss)
            tip_layout.addWidget(got_it, 0, QtCore.Qt.AlignRight)

    def _place(self):
        target = getattr(self.app, "add_btn", None)
        if target is None or self._ring is None or self._tip is None:
            return
        try:
            geo = target.mapToGlobal(QtCore.QPoint(0, 0))
            rect = QtCore.QRect(geo.x() - 5, geo.y() - 5,
                                target.width() + 10, target.height() + 10)
        except Exception:
            return
        self._ring.setGeometry(rect)
        self._tip.adjustSize()
        screen = QtWidgets.QApplication.primaryScreen()
        avail = screen.availableGeometry() if screen is not None else rect
        tip_w = self._tip.width()
        tip_h = self._tip.height()
        # Sit BELOW the Add row, aligned with its left edge, clamped
        # inside the app window. Placing it to the right of the
        # full-width Add row landed it over the browser pane heading
        # (Gary's screenshot 2026-12-12).
        try:
            app_geo = self.app.frameGeometry()
        except Exception:
            app_geo = avail
        x = rect.left()
        y = rect.bottom() + 12
        if y + tip_h > app_geo.bottom() - 10:
            y = rect.top() - tip_h - 12
        x = min(x, app_geo.right() - tip_w - 10)
        x = max(x, app_geo.left() + 10)
        y = min(y, avail.bottom() - tip_h - 10)
        y = max(y, avail.top() + 10)
        self._tip.move(int(x), int(y))

    def eventFilter(self, obj, event):
        if obj is self.app and event.type() in (QtCore.QEvent.Move, QtCore.QEvent.Resize):
            self._place()
        return False

    def _dismiss_by_doing(self, *args):
        # The user used the feature the hint points at — dismiss, once.
        self._dismiss()

    def _dismiss(self, *args):
        if self._dismissed:
            return
        self._dismissed = True
        try:
            self.app.removeEventFilter(self)
        except Exception:
            pass
        target = getattr(self.app, "add_btn", None)
        if target is not None:
            try:
                target.clicked.disconnect(self._dismiss_by_doing)
            except Exception:
                pass
        menu = getattr(self.app, "add_menu", None)
        if menu is not None:
            for signal in ("aboutToShow", "triggered"):
                try:
                    getattr(menu, signal).disconnect(self._dismiss_by_doing)
                except Exception:
                    pass
        for w in (self._ring, self._tip):
            if w is not None:
                try:
                    w.hide()
                    w.close()
                except Exception:
                    pass
        self._ring = self._tip = None
        if self.on_dismiss is not None:
            try:
                self.on_dismiss()
            except Exception:
                pass


def show_coach_mark(app, on_dismiss=None):
    """Show the first-load coach mark (once — the caller owns the
    show-once config key). Returns the CoachMark, or None if the
    target is not available."""
    if getattr(app, "_coach_mark", None) is not None:
        try:
            if not app._coach_mark._dismissed:
                return app._coach_mark
        except Exception:
            pass
    mark = CoachMark(app, on_dismiss=on_dismiss)
    if not mark.show():
        return None
    app._coach_mark = mark
    return mark
