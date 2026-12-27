#!/usr/bin/env python3
"""Regression: macOS PyInstaller packaging collects WebEngine.

Gary's Mac test bundle showed "WebEngine Not Available".
Verified on the Mac 2026-12-18: PyQtWebEngine WAS collected
(QtWebEngineProcess + 143MB QtWebEngineCore in the .app, venv
import OK); the session log showed the real cause --
"WebEngine initialization failed: name 'platform' is not
defined" in setup_integrated_browser, whose platform.system()
call had no import in scope.  Main.py now imports platform at
module level (checked below).  Gatorrent.spec +
scripts/build_macos_app.sh additionally
make that a build failure instead of a shipped bundle, and sign
with the stable local identity (never ad-hoc, which resets the
macOS Downloads TCC grant every rebuild).

Pure stdlib on purpose: this must run anywhere, including a
Linux VM with no PyQt5/PyInstaller and no Mac.  It checks the
spec/scripts as source; the real proof is build_macos_app.sh
verifying QtWebEngineProcess inside the finished .app on the Mac.

    python3 test_macos_packaging.py
"""
import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
sys.path.insert(0, HERE)

PASS = []


def check(name, cond, detail=""):
    PASS.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name +
          (f"  [{detail}]" if detail else ""))
    assert cond, name


def read(path):
    with open(os.path.join(HERE, path)) as fh:
        return fh.read()


def code_lines(text, comment="#"):
    return "\n".join(
        line for line in text.splitlines()
        if not line.strip().startswith(comment))


spec = read("Gatorrent.spec")
build = read("scripts/build_macos_app.sh")
sign = read("scripts/build_macos_local.sh")

# Both files must at least parse / be syntactically sane source.
ast.parse(spec)
check("Gatorrent.spec parses as Python", True)
check("build script is a bash script with set -euo pipefail",
      build.startswith("#!/bin/bash") and "set -euo pipefail" in build)

# --- WebEngine collection in the spec ---
for needle in ("PyQt5.QtWebEngineWidgets", "PyQt5.QtWebEngineCore",
               "QtWebEngineProcess", "qtwebengine_resources.pak",
               "icudtl.dat", "qtwebengine_locales"):
    check(f"spec collects {needle}", needle in spec)
check("spec aborts build when WebEngine missing (no silent bundle)",
      "_require(\"PyQt5.QtWebEngineWidgets\"" in spec
      and "_require(\"PyQt5.QtWebEngineCore\"" in spec
      and "raise SystemExit" in spec)
check("spec aborts if QtWebEngineProcess helper not found",
      "QtWebEngineProcess helper not found" in spec)
check("WebEngine modules are hidden imports",
      '"PyQt5.QtWebEngineWidgets"' in spec
      and '"PyQt5.QtWebEngineCore"' in spec)
check("spec is onedir (exclude_binaries + COLLECT) for the helper app",
      "exclude_binaries=True" in spec and "COLLECT(" in spec
      and "BUNDLE(" in spec)
check("spec targets Intel x86_64, no UPX",
      'target_arch="x86_64"' in spec and "upx=False" in spec)

# --- Bundle identity / Info.plist ---
import security_settings as sec  # noqa: E402

# Evaluate the spec's literal constants exactly (the usage string
# is split across source lines, so substring checks would lie).
_spec_consts = {}
for _node in ast.parse(spec).body:
    if isinstance(_node, ast.Assign) and len(_node.targets) == 1 \
            and isinstance(_node.targets[0], ast.Name) \
            and _node.targets[0].id in (
                "BUNDLE_ID", "DOWNLOADS_USAGE_DESCRIPTION"):
        _spec_consts[_node.targets[0].id] = ast.literal_eval(_node.value)
check("bundle id matches security_settings",
      _spec_consts.get("BUNDLE_ID") == sec.BUNDLE_ID
      and sec.BUNDLE_ID in sign)
check("spec stamps NSDownloadsFolderUsageDescription",
      "NSDownloadsFolderUsageDescription" in spec
      and _spec_consts.get("DOWNLOADS_USAGE_DESCRIPTION")
      == sec.DOWNLOADS_USAGE_DESCRIPTION)
check("signing script stamps the same usage description",
      "NSDownloadsFolderUsageDescription" in sign
      and sec.DOWNLOADS_USAGE_DESCRIPTION.split(".")[0] in sign)
check("spec uses the macOS .icns icon",
      "gatorrent.icns" in spec
      and os.path.exists(os.path.join(HERE, "Art", "gatorrent.icns")))

# --- Existing deps: libtorrent optional, others collected if present ---
check("libtorrent required: spec aborts build when missing",
      '_optional("libtorrent")' in spec
      and 'collect_all("libtorrent")' in spec
      and 'refusing to' in spec
      and 'WARNING libtorrent' not in spec)
for dep in ("vlc", "yt_dlp", "flask", "aiohttp", "psutil",
            "speedtest", "qrcode", "cryptography"):
    check(f"spec collects existing dep {dep}", dep in spec)
check("owner tool admin_publish excluded from client bundle",
      'excludes=["admin_publish"' in spec)

# --- Data allowlist: no secrets/state ever bundled ---
spec_code = code_lines(spec)
for forbidden in ("real_wallet_data", "pobw_client_keys",
                  "client_recovery_phrases", "test_wallet_data",
                  "*seed*", "credentials"):
    check(f"spec never bundles {forbidden}",
          forbidden not in spec_code)
check("spec datas are an allowlist, not a *.json glob",
      '"*.json"' not in spec_code and "'*.json'" not in spec_code
      and '"ad_config.json"' in spec and '"pool_trust.json"' in spec)

# --- Build script: preflight, verify, then stable-sign ---
check("build preflights WebEngine import before PyInstaller",
      build.index("import PyQt5.QtWebEngineCore")
      < build.index("-m PyInstaller"))
check("build refuses non-Intel python",
      'ARCH' in build and '"x86_64"' in build)
check("build runs PyInstaller with Gatorrent.spec",
      "-m PyInstaller --noconfirm --clean Gatorrent.spec" in build)
check("build verifies QtWebEngineProcess + resources in the .app",
      "find \"$APP\" -name QtWebEngineProcess" in build
      and "qtwebengine_resources.pak" in build)
check("build signs via build_macos_local.sh after PyInstaller",
      build.index("-m PyInstaller")
      < build.index("scripts/build_macos_local.sh \"$APP\""))
check("build verifies final signature is not ad-hoc",
      "Signature=adhoc" in build
      and "codesign --verify --deep --strict" in build)

# --- Never ad-hoc sign (spec or either script) ---
for name, text in (("spec", spec), ("build_macos_app.sh", build),
                   ("build_macos_local.sh", sign)):
    code = code_lines(text)
    check(f"{name} never ad-hoc signs",
          not re.search(r"--sign[= ]-(\s|$|\"|')", code)
          and 'codesign_identity="-"' not in code
          and "codesign_identity='-'" not in code)
check("spec leaves signing to the stable-identity script",
      "codesign_identity=None" in spec)
check("signing script uses stable identity + bundle id",
      'codesign --force --deep --sign "${SIGN_ID:-$IDENTITY}"' in sign
      and '--identifier "$BUNDLE_ID"' in sign
      and sec.LOCAL_SIGNING_IDENTITY in sign)

# --- The actual 2026-12-18 root cause: platform NameError ---
_main_tree = ast.parse(read("Main.py"))
check("Main.py imports platform at module level "
      "(setup_integrated_browser platform.system() NameError)",
      any(isinstance(_n, ast.Import)
          and any(_a.name == "platform" for _a in _n.names)
          for _n in _main_tree.body))

print(f"\n{sum(PASS)}/{len(PASS)} PASS")
