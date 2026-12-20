"""Regression: Security & Permissions tab + stable identity.

Gary (2026-12-18): "why is gatorrent reasking every time when
already allowed ... gotta setup settings like lucid in gatorrent
and security tab etc".  Root cause: ad-hoc signed local builds --
TCC identity is the binary hash, so every rebuild re-asks.  Fix:
stable local signing identity in scripts/build_macos_local.sh and
a Security tab that explains permissions and shows the recorded
authorization ledger, without probing Downloads to paint status.
    QT_QPA_PLATFORM=offscreen python3 test_security_settings.py
"""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.chdir(os.path.dirname(os.path.abspath(__file__)))

import security_settings as sec

PASS = []
def check(name, cond, detail=""):
    PASS.append(cond)
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name

# --- pure logic ---
cfg = {}
e = sec.record_authorization(cfg, "downloads_folder", "allowed",
                             "security_tab_check")
check("ledger entry shape matches updater ledger",
      e["decision"] == "allowed" and e["source"] == "security_tab_check"
      and isinstance(e["at"], int))
check("ledger lines render decision+source",
      any("downloads_folder: allowed" in l
          for l in sec.authorization_lines(cfg)))
check("empty ledger explains itself",
      "No recorded authorizations" in sec.authorization_lines({})[0])
with tempfile.TemporaryDirectory() as d:
    ok, msg = sec.check_downloads_access(d)
    check("readable folder check ok", ok and d in msg)
ok, msg = sec.check_downloads_access("/nonexistent-gatorrent-xyz")
check("missing folder reported, not raised", not ok and "exist" in msg)
check("identity explanation names ad-hoc cause + stable fix",
      "ad-hoc" in sec.identity_explanation()
      and sec.LOCAL_SIGNING_IDENTITY in sec.identity_explanation()
      and sec.BUNDLE_ID in sec.identity_explanation())
check("privacy deep link targets Files and Folders pane",
      "Privacy_FilesAndFolders" in sec.MACOS_PRIVACY_FILES_URL)
check("permission rows cover downloads/pool/notifications/updates",
      [r["key"] for r in sec.PERMISSION_ROWS] ==
      ["downloads_folder", "network_pool", "notifications", "updates"])

# --- build script: stable identity, never ad-hoc ---
script = open("scripts/build_macos_local.sh").read()
check("build script signs with stable identity + bundle id",
      'codesign --force --deep --sign "${SIGN_ID:-$IDENTITY}"' in script
      and '--identifier "$BUNDLE_ID"' in script
      and sec.LOCAL_SIGNING_IDENTITY in script
      and sec.BUNDLE_ID in script)
code = "\n".join(l for l in script.splitlines()
                 if not l.strip().startswith("#"))
check("build script never ad-hoc signs",
      "--sign -" not in code and "--sign=-" not in code)
check("build script stamps Downloads usage description",
      "NSDownloadsFolderUsageDescription" in script
      and sec.DOWNLOADS_USAGE_DESCRIPTION.split(".")[0] in script)
check("build script reuses cert, creates only if absent",
      "find-identity" in script and "never delete" in script)

# --- Settings dialog: General + Security tabs, no probe on open ---
from PyQt5 import QtWidgets
app = QtWidgets.QApplication(sys.argv)
import Main

check("Main imports security_settings", Main.SECURITY_SETTINGS_AVAILABLE)

class FakeApp(QtWidgets.QWidget):
    pass

fake = FakeApp()
fake.cfg = {"notifications_default": True, "sound_notifications": True,
            "system_notifications": True, "trash_all_copies": False,
            "seeding_default": True, "theme": "dark",
            "download_path": "/nonexistent-gatorrent-xyz",
            "pool_feeding_enabled": True, "pool_cap_mbps": 5.0,
            "youtube_format": "mp4", "convert_to_wav": False,
            "authorizations": {}}
fake.apply_theme = lambda theme: None
# SettingsDialog calls get_unclaimed_counts on itself; stub the
# egging counts path by monkeypatching the method it uses.
Main.SettingsDialog.get_unclaimed_counts = lambda self: {
    "dinos": 0, "crocs": 0}
dlg = Main.SettingsDialog(fake)
tabs = dlg.settings_tabs
check("settings has General + Security tabs",
      tabs.count() == 2
      and tabs.tabText(0) == "General"
      and "Security" in tabs.tabText(1),
      str([tabs.tabText(i) for i in range(tabs.count())]))
check("security tab does not probe downloads on open",
      "Not checked yet" in dlg.security_status_lbl.text())
check("ledger label shows empty-ledger explanation",
      "No recorded authorizations" in dlg.security_ledger_lbl.text())

# Clicking check on a missing folder records the outcome.
Main.save_config = lambda cfg: None  # do not touch real config
dlg.check_downloads_access_clicked()
check("check click records authorization outcome",
      fake.cfg["authorizations"]["downloads_folder"]["decision"]
      == "denied_or_unavailable")
check("ledger refreshes after check",
      "downloads_folder" in dlg.security_ledger_lbl.text())

# Folder pick records on Save (pending path path).
dlg._pending_download_path = "/tmp"
dlg.save()
check("folder pick recorded on save",
      fake.cfg["authorizations"]["download_folder_pick"]["decision"]
      == "/tmp"
      and fake.cfg["download_path"] == "/tmp")

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
