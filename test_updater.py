"""Regression tests: boot update check, prompt panel, authorizations.

Headless.  Network is faked at the fetcher/opener seam -- the real
feed URL, URL allow-list, version compare, panel, settings recording
and download verification are the shipped code.  Run:
    QT_QPA_PLATFORM=offscreen python3 test_updater.py
"""
import hashlib
import io
import json
import os
import sys
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import updater

PASS = []


def check(name, cond, detail=""):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name


ASSET_BYTES = b"fake-gatorrent-release-bytes" * 100
ASSET_SHA = hashlib.sha256(ASSET_BYTES).hexdigest()


def payload(tag="v1.1.0", asset_url=None, digest=True):
    return {
        "tag_name": tag,
        "name": "Gatorrent " + tag,
        "body": "Release notes here.",
        "published_at": "2026-12-11T00:00:00Z",
        "prerelease": False,
        "html_url": "https://github.com/GareBear99/Gatorrent/releases/tag/" + tag,
        "assets": [
            {"name": "Gatorrent-mac.zip", "size": len(ASSET_BYTES),
             "browser_download_url": asset_url or
             "https://github.com/GareBear99/Gatorrent/releases/download/"
             + tag + "/Gatorrent-mac.zip",
             "digest": ("sha256:" + ASSET_SHA) if digest else ""},
            {"name": "Gatorrent-win.exe", "size": 10,
             "browser_download_url":
             "https://github.com/GareBear99/Gatorrent/releases/download/"
             + tag + "/Gatorrent-win.exe"},
        ],
    }


def fetcher_for(tag="v1.1.0"):
    return lambda **kw: (updater.parse_release(payload(tag), system="Darwin"), "ok")


# --- version compare ---
check("alpha < release", updater.is_newer("1.0.0", "1.0.0-alpha"))
check("1.1.0 > 1.0.0-alpha", updater.is_newer("v1.1.0", "1.0.0-alpha"))
check("same not newer", not updater.is_newer("1.0.0", "1.0.0"))
check("older not newer", not updater.is_newer("0.9.9", "1.0.0-alpha"))
check("beta < rc < release",
      updater.parse_version("1.0.0-beta") < updater.parse_version("1.0.0-rc1")
      < updater.parse_version("1.0.0"))
check("garbage version rejected", updater.parse_version("banana") is None)
check("current version parses", updater.parse_version(updater.current_version()))

# --- feed parsing / trust boundary ---
rel = updater.parse_release(payload(), system="Darwin")
check("mac asset picked", rel["asset_name"] == "Gatorrent-mac.zip")
check("digest parsed", rel["asset_sha256"] == ASSET_SHA)
rel_win = updater.parse_release(payload(), system="Windows")
check("win asset picked", rel_win["asset_name"] == "Gatorrent-win.exe")
evil = updater.parse_release(
    payload(asset_url="https://evil.example/Gatorrent-mac.zip"),
    system="Darwin")
check("untrusted asset URL dropped, no wrong-OS fallback",
      evil["asset_name"] == "")
check("bad payload rejected", updater.parse_release({"tag_name": "x"}) is None)
check("non-dict payload rejected", updater.parse_release([1]) is None)


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def fake_opener(data):
    def _open(req, timeout=None):
        return FakeResp(data)
    return _open


rel2, status = updater.fetch_latest_release(
    opener=fake_opener(json.dumps(payload()).encode()))
check("fetch ok", status == "ok" and rel2["version"] == "1.1.0")

import urllib.error


def opener_404(req, timeout=None):
    raise urllib.error.HTTPError(req.full_url, 404, "not found", None, None)


rel3, status3 = updater.fetch_latest_release(opener=opener_404)
check("404 = no_release, no crash", rel3 is None and status3 == "no_release")


def opener_down(req, timeout=None):
    raise OSError("network unreachable")


rel4, status4 = updater.fetch_latest_release(opener=opener_down)
check("offline = error status, no crash",
      rel4 is None and status4.startswith("error:"))

# --- check + prompt policy ---
cfg = {}
res = updater.check_for_update(cfg, current="1.0.0-alpha",
                               fetcher=fetcher_for())
check("newer release prompts by default",
      res["status"] == "update_available" and res["action"] == "prompt")
check("check bookkeeping recorded",
      cfg["updater"]["last_seen_version"] == "1.1.0"
      and cfg["updater"]["last_check_at"])

cfg = {}
res = updater.check_for_update(cfg, current="1.1.0", fetcher=fetcher_for())
check("up to date", res["status"] == "up_to_date" and res["action"] == "none")

cfg = {"updater": {"check_on_startup": False}}
res = updater.check_for_update(cfg, fetcher=fetcher_for())
check("boot check off honoured", res["status"] == "disabled")
res = updater.check_for_update(cfg, manual=True, current="1.0.0-alpha",
                               fetcher=fetcher_for())
check("manual check bypasses boot-off and prompts",
      res["action"] == "prompt")

# --- panel choices record authorizations ---
cfg = {}
act = updater.record_panel_choice(cfg, "later", False, "1.1.0")
check("later unticked: ask again next boot",
      act == "later" and cfg["updater"]["prompt_mode"] == "ask"
      and cfg["authorizations"]["updater.prompt"]["decision"] == "ask"
      and cfg["authorizations"]["updater.prompt"]["source"] == "update_panel")

cfg = {}
act = updater.record_panel_choice(cfg, "later", True, "1.1.0")
check("later + do not ask again: never_ask recorded",
      act == "later" and cfg["updater"]["prompt_mode"] == "never_ask"
      and cfg["authorizations"]["updater.prompt"]["decision"]
      == "do_not_ask_again"
      and cfg["authorizations"]["updater.download"]["decision"] == "deny")
res = updater.check_for_update(cfg, current="1.0.0-alpha",
                               fetcher=fetcher_for("v1.2.0"))
check("never_ask: newer release stays silent", res["action"] == "silent")
res = updater.check_for_update(cfg, manual=True, current="1.0.0-alpha",
                               fetcher=fetcher_for("v1.2.0"))
check("never_ask: manual check still prompts", res["action"] == "prompt")

cfg = {}
act = updater.record_panel_choice(cfg, "skip", False, "1.1.0")
check("skip records skipped version", act == "skip"
      and cfg["updater"]["skipped_version"] == "1.1.0")
res = updater.check_for_update(cfg, current="1.0.0-alpha",
                               fetcher=fetcher_for("v1.1.0"))
check("skipped version silent", res["action"] == "silent")
res = updater.check_for_update(cfg, current="1.0.0-alpha",
                               fetcher=fetcher_for("v1.2.0"))
check("next version prompts again", res["action"] == "prompt")

cfg = {}
act = updater.record_panel_choice(cfg, "download", False, "1.1.0")
check("download unticked: allow_once",
      act == "download"
      and cfg["authorizations"]["updater.download"]["decision"] == "allow_once"
      and cfg["updater"]["prompt_mode"] == "ask")

cfg = {}
act = updater.record_panel_choice(cfg, "download", True, "1.1.0")
check("download + do not ask again: allow_always/auto",
      act == "download" and cfg["updater"]["prompt_mode"] == "auto_download"
      and cfg["authorizations"]["updater.download"]["decision"]
      == "allow_always")
res = updater.check_for_update(cfg, current="1.0.0-alpha",
                               fetcher=fetcher_for("v1.2.0"))
check("auto_download action", res["action"] == "auto_download")

# --- settings setters ---
cfg = {}
updater.set_check_on_startup(cfg, False)
check("settings: check off recorded",
      cfg["updater"]["check_on_startup"] is False
      and cfg["authorizations"]["updater.check_on_startup"]["decision"]
      == "deny")
updater.set_prompt_mode(cfg, "ask", source="settings_reset")
check("settings: reset to ask recorded",
      cfg["updater"]["prompt_mode"] == "ask"
      and cfg["authorizations"]["updater.prompt"]["decision"] == "ask")
try:
    updater.set_prompt_mode(cfg, "yolo")
    check("bad mode rejected", False)
except ValueError:
    check("bad mode rejected", True)

# --- download: verified save, never partial, trust boundary ---
with tempfile.TemporaryDirectory() as td:
    path, sha = updater.download_release(
        rel, td, opener=fake_opener(ASSET_BYTES))
    check("download saved + sha verified",
          open(path, "rb").read() == ASSET_BYTES and sha == ASSET_SHA
          and not os.path.exists(path + ".part"))

with tempfile.TemporaryDirectory() as td:
    try:
        updater.download_release(rel, td, opener=fake_opener(b"tampered"))
        check("tampered download rejected", False)
    except ValueError:
        check("tampered download rejected",
              os.listdir(td) == [])

evil_rel = dict(rel, asset_url="https://evil.example/x.zip")
try:
    updater.download_release(evil_rel, tempfile.mkdtemp(),
                             opener=fake_opener(ASSET_BYTES))
    check("untrusted download URL refused", False)
except ValueError:
    check("untrusted download URL refused", True)

# --- Qt panel + Main wiring ---
from PyQt5 import QtCore, QtWidgets
app = QtWidgets.QApplication(sys.argv)


def pump(ms=300):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


dlg, get_choice = updater.build_update_panel(None, rel, "1.0.0-alpha")
dlg.show()
pump(100)
buttons = {b.text(): b for b in dlg.findChildren(QtWidgets.QPushButton)}
check("panel has download/later/skip",
      any("Download" in t for t in buttons)
      and "Later" in buttons and "Skip this version" in buttons)
boxes = dlg.findChildren(QtWidgets.QCheckBox)
check("panel has do-not-ask-again", len(boxes) == 1
      and "Do not ask again" in boxes[0].text())
boxes[0].setChecked(True)
buttons["Later"].click()
pump(100)
check("panel choice getter", get_choice() == ("later", True))

import Main
saved = []
Main.save_config = lambda cfg: saved.append(json.loads(json.dumps(cfg)))
Main.log_event = lambda line: None
updater.fetch_latest_release = fetcher_for("v1.1.0")

w = Main.GatorrentApp.__new__(Main.GatorrentApp)
QtWidgets.QWidget.__init__(w)
w.cfg = {"download_path": tempfile.mkdtemp()}
w._update_check_running = False
w._update_panel_open = False
w.update_check_ready.connect(w._on_update_check)
w.update_download_ready.connect(w._on_update_downloaded)
w.apply_theme = lambda theme: None
# Headless: panel defers unless foreground (never steal focus);
# stub foreground so the boot panel actually shows in the test.
w._app_is_foreground = lambda: True

# Boot check -> panel pops -> click Skip with do-not-ask ticked.
def click_skip():
    modal = QtWidgets.QApplication.activeModalWidget()
    if modal is None:
        QtCore.QTimer.singleShot(100, click_skip)
        return
    for b in modal.findChildren(QtWidgets.QPushButton):
        if b.text() == "Skip this version":
            for cb in modal.findChildren(QtWidgets.QCheckBox):
                cb.setChecked(True)
            b.click()
            return
    QtCore.QTimer.singleShot(100, click_skip)


QtCore.QTimer.singleShot(200, click_skip)
w.check_for_updates(manual=False)
pump(1500)
check("boot panel choice recorded in cfg",
      w.cfg["updater"]["skipped_version"] == "1.1.0"
      and w.cfg["updater"]["prompt_mode"] == "never_ask"
      and w.cfg["authorizations"]["updater.prompt"]["decision"]
      == "do_not_ask_again")
check("cfg persisted via save_config", len(saved) >= 1
      and saved[-1]["updater"]["prompt_mode"] == "never_ask")

# Settings dialog shows + saves updater authorizations.
w.cfg = {"theme": "dark", "download_path": tempfile.mkdtemp(),
         "updater": {"check_on_startup": True, "prompt_mode": "never_ask",
                     "skipped_version": "1.1.0"},
         "authorizations": {}}
dlg2 = Main.SettingsDialog(w)
check("settings shows recorded mode",
      dlg2.update_mode_combo.currentData() == "never_ask"
      and dlg2.update_check_chk.isChecked())
dlg2.update_mode_combo.setCurrentIndex(
    dlg2.update_mode_combo.findData("ask"))
dlg2.update_check_chk.setChecked(False)
dlg2.save()
check("settings save records authorizations",
      w.cfg["updater"]["prompt_mode"] == "ask"
      and w.cfg["updater"]["check_on_startup"] is False
      and w.cfg["authorizations"]["updater.check_on_startup"]["decision"]
      == "deny"
      and w.cfg["authorizations"]["updater.prompt"]["source"] == "settings")

dlg3 = Main.SettingsDialog(w)
dlg3.reset_update_authorizations()
check("settings reset clears skip + asks again",
      w.cfg["updater"]["skipped_version"] == ""
      and w.cfg["updater"]["prompt_mode"] == "ask"
      and w.cfg["updater"]["check_on_startup"] is True)

print("\n%d/%d PASS" % (sum(PASS), len(PASS)))
assert all(PASS)
