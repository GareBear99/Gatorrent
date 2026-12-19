#!/usr/bin/env python3
"""Gatorrent smoke test (Phase 8, the second must-have addition).

Checks the refactor's own invariants end to end, the same checks the
refactor plan §6 runs after every phase:

  1. Compile — every ``.py`` in the shipped tree compiles (N/N, 0 errors).
  2. Import — every live module imports, including ``Main`` itself.
  3. Launch — headless launch under Xvfb via ``run.sh`` (the single launch
     path): window renders (screenshot), Flask probes ``/``,
     ``/api/network_stats`` and ``/api/eggs_status`` all return 200,
     ``consensus_verified`` is ``false`` (Phase 7), the :8080 heartbeat
     is silenced to its one startup line (Phase 6, D1b), and the launch
     log has no tracebacks.

Usage (from this directory)::

    ../venv/bin/python smoke_test.py

Exit code 0 when every check passes, 1 otherwise. Log + screenshot go to
``/tmp/gatorrent-smoke-test/`` so the tree stays clean. Needs the Xvfb
display ``:98`` (started automatically if it is not already running) and
the ``/tmp/xcb-libs`` workaround on machines that lack the apt xcb libs.
"""

import compileall
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = "/tmp/gatorrent-smoke-test"
LOG = os.path.join(OUTDIR, "smoke_test.log")
SHOT = os.path.join(OUTDIR, "smoke_test.png")
DISPLAY = ":98"
LAUNCH_WAIT_S = 40

# Live modules: every shipped .py except the launcher entry points and
# this script itself. (Main.py is included — importing it must not launch
# the GUI; the launch check below covers the real startup.)
SKIP_IMPORT = {"run.py", "smoke_test.py"}

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return bool(ok)


def compile_check():
    import pathlib
    py_files = sorted(
        p for p in pathlib.Path(HERE).rglob("*.py")
        if "archive" not in p.parts and "__pycache__" not in p.parts
    )
    ok, failed = True, []
    for p in py_files:
        if not compileall.compile_file(str(p), quiet=1):
            ok = False
            failed.append(p.name)
    return check("compile", ok,
                 f"{len(py_files) - len(failed)}/{len(py_files)} files compile"
                 + (f"; failures: {failed}" if failed else ""))


def import_check():
    import pathlib
    names = []
    for p in sorted(pathlib.Path(HERE).glob("*.py")):
        if p.name in SKIP_IMPORT or p.name == "Main.py" or \
                p.name.startswith("test_"):
            continue
        names.append(p.stem)
    for p in sorted(pathlib.Path(HERE, "GAT_Coin").glob("*.py")):
        names.append("GAT_Coin." + p.stem)
    # Import in a subprocess with the venv interpreter so a failure cannot
    # take this process down and the module list is exactly the shipped set.
    # Contract (same as Main.py's feature-flag imports): a module may fail
    # to import ONLY when the missing piece is a documented optional
    # dependency — today that is just `speedtest` (bandwidth_contribution).
    # Anything else failing is a real failure.
    code = (
        "import sys, traceback; sys.path.insert(0, '.'); sys.path.insert(0, 'GAT_Coin'); "
        "mods = " + repr(names) + "; "
        "fails = []\n"
        "for m in mods:\n"
        "    try:\n"
        "        __import__(m); print('OK ' + m)\n"
        "    except ModuleNotFoundError as e:\n"
        "        if e.name == 'speedtest':\n"
        "            print('SKIP ' + m + ' (optional dep speedtest not installed)')\n"
        "        else:\n"
        "            print('FAIL ' + m + ': ' + str(e)); fails.append(m)\n"
        "    except Exception as e:\n"
        "        print('FAIL ' + m + ': ' + str(e)); fails.append(m)\n"
        "import Main; print('OK Main')\n"
        "print('IMPORT-FAILS: ' + ','.join(fails))\n"
    )
    env = dict(os.environ, DISPLAY=DISPLAY,
               QTWEBENGINE_DISABLE_SANDBOX="1")
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=HERE, env=env,
        capture_output=True, text=True, timeout=120,
    )
    out = proc.stdout
    fails_line = [l for l in out.splitlines() if l.startswith("IMPORT-FAILS:")]
    fails = fails_line[0][len("IMPORT-FAILS:"):].strip() if fails_line else "?"
    skipped = [l for l in out.splitlines() if l.startswith("SKIP ")]
    ok_count = len([l for l in out.splitlines() if l.startswith("OK ")])
    detail = f"{ok_count} modules + Main import"
    if skipped:
        detail += "; skipped (optional dep missing): " + "; ".join(skipped)
    if proc.returncode != 0:
        detail += "; subprocess exit " + str(proc.returncode) + ": " + (
            proc.stderr.strip().splitlines() or [""])[-1]
    return check("import", proc.returncode == 0 and not fails,
                 detail)


def ensure_xvfb():
    proc = subprocess.run(["pgrep", "-f", "Xvfb :98"],
                          capture_output=True)
    if proc.returncode == 0:
        return True
    subprocess.Popen(["Xvfb", ":98", "-screen", "0", "2000x900x24"],
                     stdout=open("/tmp/xvfb98-smoke.log", "w"),
                     stderr=subprocess.STDOUT)
    time.sleep(2)
    return subprocess.run(["pgrep", "-f", "Xvfb :98"],
                          capture_output=True).returncode == 0


def launch_check():
    os.makedirs(OUTDIR, exist_ok=True)
    if not ensure_xvfb():
        return check("launch", False, "Xvfb :98 could not be started")
    env = dict(os.environ)
    env.update({
        "DISPLAY": DISPLAY,
        "QTWEBENGINE_DISABLE_SANDBOX": "1",
        "QTWEBENGINE_CHROMIUM_FLAGS":
            "--no-sandbox --disable-gpu --disable-dev-shm-usage",
        "QT_QPA_PLATFORM": "xcb",
    })
    xcb = "/tmp/xcb-libs/usr/lib/x86_64-linux-gnu"
    if os.path.isdir(xcb):
        env["LD_LIBRARY_PATH"] = xcb + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")

    log_f = open(LOG, "w")
    log_f.write(f"=== smoke test launch {time.strftime('%FT%TZ', time.gmtime())} ===\n")
    log_f.flush()

    # Preflight: refuse to launch while another instance is alive. A stale
    # instance would serve the Flask probes and pop the single-instance
    # dialog, so the checks would measure the wrong process. Scan /proc for
    # a process whose argv[1] is exactly "Main.py" — a plain `pgrep -f`
    # would false-positive on the invoking shell's own command line.
    stale = []
    for pid in [p for p in os.listdir("/proc") if p.isdigit()]:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = f.read().split(b"\0")
            if len(args) > 1 and args[1] == b"Main.py":
                stale.append(pid)
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            pass
    if stale:
        return check("launch", False,
                     f"Main.py already running (PIDs {', '.join(stale)}) — "
                     "kill it first; refusing to probe a stale instance")

    app = subprocess.Popen(
        ["./run.sh", "--no-terms"], cwd=HERE, env=env,
        stdout=log_f, stderr=subprocess.STDOUT,
        start_new_session=True)
    try:
        time.sleep(LAUNCH_WAIT_S)
        if app.poll() is not None:
            return check("launch", False,
                         f"app exited early with code {app.returncode} (see {LOG})")

        # Screenshot via a throwaway Qt grab (same as the phase launches).
        shot_code = (
            "import sys; from PyQt5 import QtWidgets; "
            "app = QtWidgets.QApplication(sys.argv); "
            "pix = app.primaryScreen().grabWindow(0); "
            f"pix.save({SHOT!r}); print('screenshot', pix.width(), 'x', pix.height())"
        )
        shot = subprocess.run([sys.executable, "-c", shot_code],
                              cwd=HERE, env=env, capture_output=True,
                              text=True, timeout=60)
        shot_ok = os.path.exists(SHOT) and os.path.getsize(SHOT) > 10000
        check("screenshot", shot_ok,
              shot.stdout.strip() or (shot.stderr.strip() or "no screenshot file"))

        # Flask probes.
        probes_ok = True
        consensus = None
        for path in ["/", "/api/network_stats", "/api/eggs_status"]:
            try:
                with urllib.request.urlopen(
                        "http://127.0.0.1:5000" + path, timeout=5) as r:
                    body = r.read()
                    code = r.status
                    if path == "/api/network_stats":
                        consensus = json.loads(body).get("consensus_verified")
            except Exception as e:  # noqa: BLE001 — report as failed probe
                code, body = None, b""
                probes_ok = False
                print(f"  probe {path} failed: {e}")
            if code != 200:
                probes_ok = False
            check(f"probe {path}", code == 200, f"HTTP {code}")
        check("consensus_verified false", consensus is False,
              f"api/network_stats consensus_verified={consensus!r}")
    finally:
        # Terminate the whole process group (run.sh execs python, but the
        # group kill is belt-and-braces against a wrapper ever returning).
        if app.poll() is None:
            try:
                os.killpg(os.getpgid(app.pid), signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                app.terminate()
            try:
                app.wait(timeout=10)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(app.pid), signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    app.kill()
                app.wait(timeout=10)
        log_f.close()

    with open(LOG, errors="replace") as f:
        log_text = f.read()
    check("no tracebacks", "Traceback" not in log_text,
          f"{log_text.count('Traceback')} traceback(s) in {LOG}")
    check("heartbeat silenced (D1b)",
          log_text.count("heartbeat silenced") == 1
          and "Failed to send heartbeat" not in log_text,
          f"silenced lines: {log_text.count('heartbeat silenced')}, "
          f"failed-heartbeat lines: {log_text.count('Failed to send heartbeat')}")
    check("sparkles log-once",
          log_text.count("Failed to get server sparkles") <= 1,
          f"sparkles-failure lines: {log_text.count('Failed to get server sparkles')}")
    return True


def main():
    print("Gatorrent smoke test — compile + import + launch")
    compile_check()
    import_check()
    launch_check()
    failed = [n for n, ok, _ in RESULTS if not ok]
    print()
    print(f"SMOKE {'PASS' if not failed else 'FAIL'}: "
          f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f" — failures: {failed}" if failed else ""))
    print(f"Log: {LOG}  Screenshot: {SHOT}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
