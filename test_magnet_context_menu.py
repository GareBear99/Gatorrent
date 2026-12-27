#!/usr/bin/env python3
"""Regression: right-click Add Magnet Link (Gary, 2026-12-26).

Screenshot failure: right-click -> Add Magnet Link -> item stuck at
"Error: Failed to initialize / 'NoneType' object has no attribute
'session'". Two root causes:
1. Browser context menu called main_app.add_torrent_from_magnet(),
   a method that did not exist.
2. A build whose libtorrent import failed (lt=None) still accepted
   magnets and died in lt.session().

Checks (pure stdlib, runs anywhere):
- add_torrent_from_magnet / add_torrent_from_url exist and validate
- every torrent add path guards the engine before appending
- session factory raises a clear error when lt is None
- context menu offers magnet + .torrent link adds
- build spec/scripts refuse a bundle without libtorrent and verify
  it inside the finished .app / DMG app
- owner/no-heartbeat invariants untouched by this change
"""
import ast
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
main = open("Main.py").read()
spec = open("Gatorrent.spec").read()
app_sh = open("scripts/build_macos_app.sh").read()
dmg_sh = open("scripts/build_macos_dmg.sh").read()
tree = ast.parse(main)
funcs = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}

checks = []
def check(name, cond):
    checks.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)

check("add_torrent_from_magnet exists (context-menu target)",
      "add_torrent_from_magnet" in funcs)
check("add_torrent_from_url exists (.torrent right-click)",
      "add_torrent_from_url" in funcs)
check("context menu wires magnet add",
      "self.main_app.add_torrent_from_magnet" in main)
check("context menu wires .torrent add",
      "Add Torrent Link" in main and "_add_torrent_link" in funcs)
check("libtorrent import error captured, not swallowed",
      "LIBTORRENT_IMPORT_ERROR" in main and "TORRENT_ENGINE_AVAILABLE" in main)
check("session factory guards lt None with clear message",
      "raise RuntimeError(TORRENT_ENGINE_UNAVAILABLE_MSG)" in main)
check("engine guard exists", "_torrent_engine_guard" in funcs)
# Guard precedes append in each add path
for fn in ("add_torrent_from_magnet", "add_torrent_from_url",
           "add_torrent_file"):
    seg = main[main.index(f"def {fn}"):]
    seg = seg[:seg.index("\n    def ", 10)]
    check(f"{fn}: guard before append",
          "_torrent_engine_guard" in seg and
          ("append" not in seg or
           seg.index("_torrent_engine_guard") < seg.index("append")))
check("magnet validation kept (xt=urn:btih:)",
      'xt=urn:btih:' in main)
check("duplicate/cap guard kept on magnet path",
      "_download_add_blocked(magnet)" in main)
check("worker-init engine failure keeps entry resumable",
      "Torrent engine unavailable" in main)
check("spec refuses build without libtorrent",
      "refusing to" in spec and "WARNING libtorrent" not in spec)
check("app build script aborts without libtorrent + verifies bundle",
      "Refusing to build: libtorrent" in app_sh
      and "libtorrent verified in bundle" in app_sh)
check("dmg script verifies libtorrent inside app",
      "libtorrent" in dmg_sh.split("Structural checks")[1])
check("no owner heartbeat introduced",
      "owner_heartbeat" not in main and "heartbeat" not in
      main[main.index("def add_torrent_from_magnet"):
           main.index("def add_magnet_link")])

failed = [n for n, ok in checks if not ok]
print(f"\n{len(checks)-len(failed)}/{len(checks)} PASS")
sys.exit(1 if failed else 0)
