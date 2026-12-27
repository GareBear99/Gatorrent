# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec: Gatorrent.app for macOS Intel (x86_64).

Why this file exists
--------------------
A Mac test bundle showed "WebEngine Not Available": it had been
built ad-hoc (``pyinstaller Main.py``) in an environment / with
options that never collected PyQtWebEngine.  Main.py imports
``PyQt5.QtWebEngineWidgets`` inside a try/except, so a bundle
without WebEngine still launches and only fails when the browser
pane opens.  This spec makes that failure impossible to ship
quietly:

* the build ABORTS if ``PyQt5.QtWebEngineWidgets`` /
  ``PyQt5.QtWebEngineCore`` are not importable in the build
  environment (install ``PyQtWebEngine`` from requirements.txt);
* WebEngine is a hidden import, which triggers PyInstaller's
  QtWebEngine hooks (QtWebEngineCore framework, plugins);
* the ``QtWebEngineProcess`` helper app, Chromium resource packs
  (``qtwebengine_resources*.pak``, ``icudtl.dat``,
  ``v8_context_snapshot.bin``) and ``qtwebengine_locales`` are
  collected explicitly, preserving their path relative to
  site-packages, so they land where Qt looks for them even if the
  installed hooks-contrib version misses them;
* ``scripts/build_macos_app.sh`` re-checks the finished .app for
  QtWebEngineProcess + resources and fails the build if absent.

Signing: this spec deliberately sets no signing identity.
PyInstaller's own build-time signature on collected binaries is
replaced wholesale afterwards by ``scripts/build_macos_local.sh``
(stable "Gatorrent Local Signing" certificate, bundle id
com.garebear.gatorrent, NSDownloadsFolderUsageDescription) --
never an ad-hoc final signature, which is what made macOS TCC
re-ask for Downloads on every rebuild.  Release builds would swap
that certificate for Developer ID + notarization (and hardened
runtime entitlements for Chromium); that is Gary's call, not this
spec's.

Build (on Gary's Intel Mac, from the repo root):
    scripts/build_macos_app.sh
which runs PyInstaller with this spec, verifies WebEngine made
it into the bundle, then signs via build_macos_local.sh.
"""
import importlib.util
import os
import shutil
import sys

ROOT = os.path.abspath(SPECPATH)  # noqa: F821 -- injected by PyInstaller
BUNDLE_ID = "com.garebear.gatorrent"
DOWNLOADS_USAGE_DESCRIPTION = (
    "Gatorrent saves the torrents and media you download into your "
    "Downloads folder, and reads them back to seed, verify, and play "
    "them. It does not read anything else in Downloads."
)

try:
    sys.path.insert(0, ROOT)
    from version import VERSION as _VERSION
except Exception:
    _VERSION = "1.0.1"


def _require(module, pip_name):
    """Fail the build loudly instead of shipping a crippled bundle."""
    if importlib.util.find_spec(module) is None:
        raise SystemExit(
            "Gatorrent.spec: %s is not importable in this build "
            "environment, so the bundle would ship without it. "
            "Install it first (pip install %s, see requirements.txt) "
            "and rebuild. Refusing to produce a broken .app."
            % (module, pip_name))
    return True


def _optional(module):
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


# --- WebEngine: required, collected explicitly ---------------------------
_require("PyQt5", "PyQt5")
_require("PyQt5.QtWebEngineCore", "PyQtWebEngine")
_require("PyQt5.QtWebEngineWidgets", "PyQtWebEngine")

from PyInstaller.utils.hooks import collect_all, collect_submodules  # noqa: E402

_WEBENGINE_RESOURCE_FILES = {
    "qtwebengine_resources.pak",
    "qtwebengine_resources_100p.pak",
    "qtwebengine_resources_200p.pak",
    "qtwebengine_devtools_resources.pak",
    "icudtl.dat",
    "v8_context_snapshot.bin",
}


def _collect_webengine():
    """QtWebEngineProcess helper + Chromium resources/locales.

    Paths are preserved relative to site-packages (e.g.
    PyQt5/Qt5/libexec/QtWebEngineProcess.app/...,
    PyQt5/Qt5/resources/qtwebengine_resources.pak,
    PyQt5/Qt5/translations/qtwebengine_locales/en-US.pak) because
    QtWebEngine locates its helper and resource packs relative to
    the Qt library location inside the bundle.
    """
    pyqt5_spec = importlib.util.find_spec("PyQt5")
    pyqt5_dir = list(pyqt5_spec.submodule_search_locations)[0]
    site_packages = os.path.dirname(pyqt5_dir)
    datas, binaries = [], []
    seen = set()

    def add(bucket, src):
        dest = os.path.relpath(os.path.dirname(src), site_packages)
        key = (src, dest)
        if key not in seen:
            seen.add(key)
            bucket.append((src, dest))

    for dirpath, _dirnames, filenames in os.walk(pyqt5_dir):
        for name in filenames:
            src = os.path.join(dirpath, name)
            if name == "QtWebEngineProcess":
                # The Chromium renderer helper executable (inside
                # QtWebEngineProcess.app on macOS).  As a binary,
                # PyInstaller fixes its library paths and it gets
                # covered by the final deep signature.
                add(binaries, src)
            elif name in _WEBENGINE_RESOURCE_FILES:
                add(datas, src)
            elif os.path.basename(dirpath) == "qtwebengine_locales" \
                    and name.endswith(".pak"):
                add(datas, src)
            elif name == "Info.plist" \
                    and "QtWebEngineProcess.app" in dirpath:
                add(datas, src)

    if not any(os.path.basename(s) == "QtWebEngineProcess"
               for s, _d in binaries):
        raise SystemExit(
            "Gatorrent.spec: QtWebEngineProcess helper not found "
            "under %s -- this PyQtWebEngine install is incomplete; "
            "reinstall PyQtWebEngine and rebuild." % pyqt5_dir)
    if not any(os.path.basename(s) == "qtwebengine_resources.pak"
               for s, _d in datas):
        raise SystemExit(
            "Gatorrent.spec: qtwebengine_resources.pak not found "
            "under %s -- this PyQtWebEngine install is incomplete; "
            "reinstall PyQtWebEngine and rebuild." % pyqt5_dir)
    return datas, binaries


datas, binaries = _collect_webengine()

# --- App data: explicit allowlist only -----------------------------------
# Never glob *.json here: the working tree also holds wallet, key,
# recovery and runtime-state files that must not ship in a bundle.
# pool_trust.json is public keys only (see pooled_server
# validate_trust_config) and pool_client.py looks for it beside the
# app modules, which is where a '.' data dest lands in the bundle.
for _name in ("ad_config.json", "ad_portal.html",
              "discovery_bootstrap.json", "pool_trust.json",
              "logo_base64.txt"):
    _path = os.path.join(ROOT, _name)
    if os.path.exists(_path):
        datas.append((_path, "."))
_art = os.path.join(ROOT, "Art")
if os.path.isdir(_art):
    datas.append((_art, "Art"))

# --- Hidden imports -------------------------------------------------------
# Main.py reaches most local modules through try/except imports and
# a few function-level imports (test_logger), so name them all.
# admin_publish is the owner's offline tool and is excluded below:
# it must never ship in a client bundle.
hiddenimports = [
    "PyQt5.QtWebEngine",
    "PyQt5.QtWebEngineCore",
    "PyQt5.QtWebEngineWidgets",
    "PyQt5.sip",
    "sip",
    # local modules (Main.py import graph)
    "ad_portal", "app_icon", "bandwidth_contribution",
    "bootstrap_bundle", "browser_dashboard",
    "client_key_egg_tracking", "client_vps_integration",
    "dino_croc_economics", "download_speed_manager",
    "dual_purpose_vps_siphoning", "earning_ledger",
    "egg_discovery_system", "egging_siphon_system",
    "enhanced_pobw_clean_system", "enhanced_server_egging_system",
    "format_utils", "gat_egging_system", "gatorrent_common",
    "gatorrent_tutorial", "integrated_egging_node_system", "nat_port_mapping",
    "luck_sparkles_system", "node_connect_dialog",
    "node_connect_system", "pobw_consensus_integration",
    "pool_client", "pool_detector", "pool_economy",
    "pool_stats_feed", "pooled_server", "premium_dialog",
    "premium_system", "security_settings", "smart_dependency_installer",
    "speed_ring", "startup_splash", "terms_dialog", "test_logger",
    "torrent_state_manager", "updater", "version",
    "website_client_linking",
]

# Third-party deps from requirements.txt.  Optional at runtime
# (Main.py degrades without them), so warn instead of aborting --
# but if present in the build env, collect them properly.
for _module in ("vlc", "requests", "aiohttp", "psutil", "speedtest",
                "qrcode", "PIL", "flask", "cryptography", "plyer"):
    if _optional(_module):
        hiddenimports.append(_module)
    else:
        print("Gatorrent.spec: WARNING optional dependency %s not "
              "in build env; bundle will run without it" % _module)
if _optional("plyer"):
    hiddenimports += collect_submodules("plyer.platforms")
if _optional("yt_dlp"):
    # Extractors are loaded lazily by name; collect them all.
    hiddenimports += collect_submodules("yt_dlp")
else:
    print("Gatorrent.spec: WARNING yt_dlp not in build env; "
          "YouTube/SoundCloud downloads will be unavailable")

# libtorrent: REQUIRED. A bundle without it accepts magnets then
# dies with "'NoneType' object has no attribute 'session'"
# (Gary, 2026-12-26). Refuse to build a crippled torrent client.
if not _optional("libtorrent"):
    raise SystemExit(
        "Gatorrent.spec: libtorrent not in build env; refusing to "
        "build a bundle with torrent functionality disabled")
_lt_datas, _lt_binaries, _lt_hidden = collect_all("libtorrent")
datas += _lt_datas
binaries += _lt_binaries
hiddenimports += ["libtorrent"] + _lt_hidden

# ffmpeg: yt-dlp needs it to merge separate video/audio streams and
# extract MP3/WAV. Collect the build machine's ffmpeg binary into the
# bundle root, where Main.ffmpeg_command() looks first. The DMG build
# script refuses to build without it; a plain local build warns.
_ffmpeg = os.environ.get("FFMPEG_BINARY") or shutil.which("ffmpeg")
if _ffmpeg and os.path.isfile(_ffmpeg):
    binaries.append((_ffmpeg, "."))
    print("Gatorrent.spec: collecting ffmpeg from %s" % _ffmpeg)
else:
    print("Gatorrent.spec: WARNING ffmpeg not found; bundled media "
          "merge/audio extraction will need a system ffmpeg")

# Dedupe while keeping order (hooks may add the same files again;
# PyInstaller also dedupes its TOC by destination).
datas = list(dict.fromkeys(datas))
binaries = list(dict.fromkeys(binaries))
hiddenimports = list(dict.fromkeys(hiddenimports))

_icon = os.path.join(ROOT, "Art", "gatorrent.icns")
_icon = _icon if os.path.exists(_icon) else None

a = Analysis(  # noqa: F821
    [os.path.join(ROOT, "Main.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    # Owner tooling and rival Qt bindings never ship in the client.
    excludes=["admin_publish", "PyQt6", "PySide2", "PySide6"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,  # onedir: required for QtWebEngineProcess
    name="Gatorrent",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX corrupts Qt/Chromium binaries and breaks code signing.
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    # Gary's Mac mini is Intel; never emit an arm64/universal slice
    # that cannot launch there.
    target_arch="x86_64",
    # No identity here: final signing is build_macos_local.sh with
    # the stable local certificate (see module docstring).
    codesign_identity=None,
    entitlements_file=None,
    icon=_icon,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Gatorrent",
)

app = BUNDLE(  # noqa: F821
    coll,
    name="Gatorrent.app",
    icon=_icon,
    bundle_identifier=BUNDLE_ID,
    version=_VERSION,
    info_plist={
        "CFBundleName": "Gatorrent",
        "CFBundleDisplayName": "Gatorrent",
        "CFBundleShortVersionString": _VERSION,
        "CFBundleVersion": _VERSION,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "10.13",
        # Same string build_macos_local.sh stamps and
        # security_settings.py documents; keep all three in sync.
        "NSDownloadsFolderUsageDescription":
            DOWNLOADS_USAGE_DESCRIPTION,
    },
)
