"""Waste/bounds regressions: POBW, POBW integration, test logger, updater.

Headless: Flask/PyQt5/Main are stubbed (not installed on the VM), the
logic under test is the real code.  Run: python3 test_waste_pobw_updater.py
"""
import contextlib
import hashlib
import io
import os
import sqlite3
import sys
import tempfile
import threading
import time
import types

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

checks = []


def check(name, cond):
    checks.append((name, bool(cond)))
    print(("PASS" if cond else "FAIL"), name)


# ----------------------------------------------------------------------
# Stubs (installed before importing the modules under test)
# ----------------------------------------------------------------------
flask_stub = types.ModuleType("flask")


class _Flask:
    def __init__(self, name):
        self.name = name

    def route(self, *a, **k):
        return lambda fn: fn

    def run(self, *a, **k):
        pass


flask_stub.Flask = _Flask
flask_stub.jsonify = lambda obj=None, **k: obj if obj is not None else k
flask_stub.render_template_string = lambda *a, **k: ""
flask_stub.request = types.SimpleNamespace(args={}, json=None)
sys.modules["flask"] = flask_stub

luck_stub = types.ModuleType("luck_sparkles_system")
luck_stub.LuckSparklesSystem = type(
    "LuckSparklesSystem", (),
    {"__init__": lambda self: None,
     "get_client_luck_info": lambda self, cid: {}})
sys.modules["luck_sparkles_system"] = luck_stub

main_stub = types.ModuleType("Main")
main_stub.log_listeners = []
sys.modules["Main"] = main_stub


class _Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class _SignalDescriptor:
    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        key = "_signal_%x" % id(self)
        if key not in obj.__dict__:
            obj.__dict__[key] = _Signal()
        return obj.__dict__[key]


class _FakeMeta(type):
    def __getattr__(cls, name):  # Qt enum values
        return 0


class _FakeDocument:
    def __init__(self):
        self.maximum_block_count = None

    def setMaximumBlockCount(self, n):
        self.maximum_block_count = n


class _FakeWidget(metaclass=_FakeMeta):
    def __init__(self, *a, **k):
        self.clicked = _Signal()
        self.timeout = _Signal()
        self.currentTextChanged = _Signal()
        self._doc = _FakeDocument()
        self._rows = 0
        self._text = ""
        self.appended = []

    def __getattr__(self, name):
        return lambda *a, **k: _FakeWidget()

    def document(self):
        return self._doc

    def append(self, text):
        self.appended.append(text)

    def clear(self):
        self.appended = []

    def setText(self, text):
        self._text = text

    def text(self):
        return self._text

    def currentText(self):
        return "ALL"

    def isChecked(self):
        return True

    def rowCount(self):
        return self._rows

    def insertRow(self, row):
        self._rows += 1

    def removeRow(self, row):
        self._rows = max(0, self._rows - 1)

    def setRowCount(self, n):
        self._rows = n

    def verticalScrollBar(self):
        return types.SimpleNamespace(setValue=lambda v: None,
                                     maximum=lambda: 0)

    def horizontalHeader(self):
        return _FakeWidget()

    def closeEvent(self, event):
        pass

    def showEvent(self, event):
        pass

    def close(self):
        self.closeEvent(None)


class _FakeTimer(_FakeWidget):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._active = False

    def start(self, ms=None):
        self._active = True

    def stop(self):
        self._active = False

    def isActive(self):
        return self._active


def _qt_module(names, extra=None):
    mod = types.ModuleType("qt")
    for name in names:
        setattr(mod, name, type(name, (_FakeWidget,), {}))
    for name, value in (extra or {}).items():
        setattr(mod, name, value)
    return mod


pyqt5 = types.ModuleType("PyQt5")
pyqt5.QtWidgets = _qt_module([
    "QMainWindow", "QWidget", "QVBoxLayout", "QHBoxLayout", "QGridLayout",
    "QFrame", "QLabel", "QTabWidget", "QCheckBox", "QComboBox",
    "QPushButton", "QTextEdit", "QTableWidget", "QTableWidgetItem",
    "QHeaderView",
    "QMessageBox", "QFileDialog", "QApplication"])
pyqt5.QtCore = _qt_module(
    [], {"pyqtSignal": lambda *a: _SignalDescriptor(),
         "pyqtSlot": lambda *a: (lambda fn: fn),
         "QTimer": _FakeTimer})
pyqt5.QtGui = _qt_module(["QIcon", "QFont"])
sys.modules["PyQt5"] = pyqt5
sys.modules["PyQt5.QtWidgets"] = pyqt5.QtWidgets
sys.modules["PyQt5.QtCore"] = pyqt5.QtCore
sys.modules["PyQt5.QtGui"] = pyqt5.QtGui

import enhanced_pobw_clean_system as pobw  # noqa: E402
import pobw_consensus_integration as integration_mod  # noqa: E402
import test_logger as logger_mod  # noqa: E402
import updater  # noqa: E402

KEY = "secure_key_abc123def456ghi789"


def make_system(td):
    with contextlib.redirect_stdout(io.StringIO()):
        return pobw.EnhancedCleanPOBWSystem(
            storage_dir=os.path.join(td, "storage"), server_port=0)


def connect(system, client_id):
    with contextlib.redirect_stdout(io.StringIO()):
        return system.connect_clean_client(
            client_id, KEY, "127.0.0.1", 8000.0, 3000.0)


# ----------------------------------------------------------------------
# POBW: partition paths are sanitized/hashed and containment-checked
# ----------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    system = make_system(td)
    storage = os.path.realpath(system.storage_dir)

    check("normal client connects", connect(system, "CLEAN-USER-001"))
    part = system.online_clients["CLEAN-USER-001"].partition_path
    check("partition inside storage, hashed name",
          os.path.dirname(os.path.realpath(part)) == storage
          and os.path.basename(part).startswith("clean_partition_CLEAN-USER-001-")
          and os.path.isdir(part))

    check("traversal client id connects into contained partition",
          connect(system, "../../evil"))
    evil_part = system.online_clients["../../evil"].partition_path
    check("traversal partition contained, nothing written outside",
          os.path.dirname(os.path.realpath(evil_part)) == storage
          and ".." not in os.path.basename(evil_part)
          and not os.path.exists(os.path.join(td, "evil")))

    check("over-long / empty client ids refused",
          not connect(system, "x" * (pobw.MAX_CLIENT_ID_LEN + 1))
          and not connect(system, ""))

    # Symlinked partition dir must be refused, target untouched.
    outside = os.path.join(td, "outside")
    os.makedirs(outside)
    victim_path = system._partition_path_for("victim")
    os.symlink(outside, victim_path)
    check("symlinked partition refused",
          not connect(system, "victim")
          and os.listdir(outside) == []
          and "victim" not in system.online_clients)

    # Legacy raw-name partition is still used when it already exists.
    legacy = os.path.join(storage, "clean_partition_LEGACY-1")
    os.makedirs(legacy)
    check("legacy partition reused",
          connect(system, "LEGACY-1")
          and system.online_clients["LEGACY-1"].partition_path == legacy)

    # rmtree only ever removes a contained partition.
    keep = os.path.join(td, "keepme")
    os.makedirs(keep)
    with open(os.path.join(keep, "f.txt"), "w") as fh:
        fh.write("keep")
    with contextlib.redirect_stdout(io.StringIO()):
        system._remove_expired_client("../keepme")
    check("expired-removal cannot rmtree outside storage",
          os.path.isfile(os.path.join(keep, "f.txt")))
    gone = system.online_clients["CLEAN-USER-001"].partition_path
    with contextlib.redirect_stdout(io.StringIO()):
        system._remove_expired_client("CLEAN-USER-001")
    check("expired-removal removes contained partition + entries",
          not os.path.exists(gone)
          and "CLEAN-USER-001" not in system.online_clients
          and "CLEAN-USER-001" not in system.board_wide_consensus)

    # Renaming to a hostile id renames inside storage, data preserved.
    old_part = system.online_clients["LEGACY-1"].partition_path
    with contextlib.redirect_stdout(io.StringIO()):
        result = system.change_client_id_with_recovery(
            "LEGACY-1", "../../renamed")
    new_part = system.online_clients["../../renamed"].partition_path
    check("rename to traversal id stays contained, partition moved",
          result.get("success") is True
          and os.path.dirname(os.path.realpath(new_part)) == storage
          and os.path.isdir(new_part) and not os.path.exists(old_part))
    with contextlib.redirect_stdout(io.StringIO()):
        collision = system.change_client_id_with_recovery(
            "../../renamed", "../../evil")
    check("rename onto existing id refused", "error" in collision)

# ----------------------------------------------------------------------
# POBW: collection caps
# ----------------------------------------------------------------------
with tempfile.TemporaryDirectory() as td:
    system = make_system(td)
    check("cap setup connect", connect(system, "cap-user-1"))

    system.max_online_clients = 1
    check("online cap refuses newcomer, allows reconnect",
          not connect(system, "cap-user-2") and connect(system, "cap-user-1"))
    system.max_online_clients = pobw.MAX_ONLINE_CLIENTS

    system.max_board_clients = len(system.board_wide_consensus)
    board_before = len(system.board_wide_consensus)
    check("board cap refuses newcomer without creating partition",
          not connect(system, "cap-user-3")
          and len(system.board_wide_consensus) == board_before
          and not os.path.lexists(system._partition_path_for("cap-user-3")))
    system.max_board_clients = pobw.MAX_BOARD_CLIENTS

    # Active eggs cap: completion refused, download stays active.
    system.max_active_eggs = 2
    system.active_eggs = {"egg-a": object(), "egg-b": object()}
    with contextlib.redirect_stdout(io.StringIO()):
        started = system.start_clean_download(
            "cap-user-1", "file-1", "f.bin", 10.0, "url")
        egg = system.complete_clean_download_and_trigger_egging(
            "cap-user-1", "file-1")
    check("active-eggs cap defers egging, download retained",
          started and egg is None
          and "file-1" in system.online_clients["cap-user-1"].active_downloads
          and len(system.active_eggs) == 2)
    system.active_eggs = {}
    system.max_active_eggs = pobw.MAX_ACTIVE_EGGS

    # Banned cap: newest ban enforced, size bounded.
    system.max_banned_clients = 2
    with contextlib.redirect_stdout(io.StringIO()):
        for cid in ("ban-1", "ban-2", "ban-3"):
            system._handle_abuse(cid, "EXCESSIVE_REQUESTS", "test")
    check("banned cap bounded, newest ban kept",
          len(system.banned_clients) == 2
          and "ban-3" in system.banned_clients
          and system._is_client_banned("ban-3"))

    # Allocations cap checked before eggs are consumed.
    client = system.online_clients["cap-user-1"]
    client.dino_balance = 50
    client.croc_balance = 0
    system.max_speed_allocations = 0
    with contextlib.redirect_stdout(io.StringIO()):
        allocated = system._allocate_egg_based_speed("cap-user-1", 10)
    check("allocation cap refuses before consuming eggs",
          not allocated and client.dino_balance == 50
          and "cap-user-1" not in system.egg_speed_allocations)
    system.max_speed_allocations = pobw.MAX_SPEED_ALLOCATIONS

    # Per-IP keys cap + per-IP timestamp list cap.
    system.max_request_ip_keys = 2
    with contextlib.redirect_stdout(io.StringIO()):
        r1 = system._detect_abuse("ip-user", "10.0.0.1")
        r2 = system._detect_abuse("ip-user", "10.0.0.2")
        r3 = system._detect_abuse("ip-user", "10.0.0.3")
    check("per-IP key cap refuses new IP without adding a key",
          r1 is False and r2 is False and r3 is True
          and len(system.client_request_counts) == 2
          and "10.0.0.3" not in system.client_request_counts)
    system.max_request_ip_keys = pobw.MAX_REQUEST_IP_KEYS
    with contextlib.redirect_stdout(io.StringIO()):
        for i in range(300):
            system._detect_abuse("flood-%d" % i, "10.9.9.9")
    check("per-IP timestamp list capped at DDoS threshold + 1",
          len(system.client_request_counts["10.9.9.9"])
          <= system.ddos_threshold_per_minute + 1)

    # Board load from DB is capped, newest first.
    with sqlite3.connect(system.consensus_db) as conn:
        conn.execute("DELETE FROM consensus_board")
        for i in range(5):
            conn.execute(
                "INSERT INTO consensus_board VALUES (?,?,?,?,?,?,?,?,?)",
                ("load-%d" % i, "h", 0, float(i), 0, 0, 0.5, 1, 9e18))
        conn.commit()
    system.board_wide_consensus = {}
    system.max_board_clients = 2
    with contextlib.redirect_stdout(io.StringIO()):
        system._load_board_wide_consensus()
    check("board DB load capped to newest entries",
          set(system.board_wide_consensus) == {"load-4", "load-3"})

# ----------------------------------------------------------------------
# POBW: manager loops sleep with backoff in finally on exception
# ----------------------------------------------------------------------
def loop_sleeps(system, method_name, setup):
    sleeps = []
    real_sleep = time.sleep
    system.running = True
    setup(system)

    def fake_sleep(delay):
        sleeps.append(delay)
        if len(sleeps) >= 2:
            system.running = False

    time.sleep = fake_sleep
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            getattr(system, method_name)()
    finally:
        time.sleep = real_sleep
        system.running = False
    return sleeps


with tempfile.TemporaryDirectory() as td:
    system = make_system(td)

    def boom(*a, **k):
        raise RuntimeError("boom")

    system._perform_cleanup = boom
    system.last_cleanup_time = 0
    system.cleanup_interval = 0
    check("cleanup loop exception backoff 60->120 in finally",
          loop_sleeps(system, "_cleanup_manager", lambda s: None)
          == [60.0, 120.0])

    system._update_clean_network_stats = boom
    check("stats loop exception backoff 30->60 in finally",
          loop_sleeps(system, "_stats_manager", lambda s: None)
          == [30.0, 60.0])

    class _BoomLock:
        def __enter__(self):
            raise RuntimeError("boom")

        def __exit__(self, *a):
            return False

    real_lock = system.lock
    system.lock = _BoomLock()
    check("consensus loop exception backoff 30->60 in finally",
          loop_sleeps(system, "_consensus_manager", lambda s: None)
          == [30.0, 60.0])
    check("ping loop exception backoff 10->20 in finally",
          loop_sleeps(system, "_ping_manager", lambda s: None)
          == [10.0, 20.0])
    system.lock = real_lock

    # Partition writer refuses paths outside storage.
    outside_file = os.path.join(td, "outside.dat")
    jobs = [(outside_file, 1024)]

    class _Queue:
        def get(self, timeout=None):
            if jobs:
                return jobs.pop(0)
            system._partition_writer_stop.set()
            raise RuntimeError("empty")

    system._partition_write_queue = _Queue()
    system._partition_writer_stop = threading.Event()
    with contextlib.redirect_stdout(io.StringIO()):
        system._partition_writer_loop()
    check("partition writer refuses outside-storage path",
          not os.path.exists(outside_file))

# ----------------------------------------------------------------------
# POBW integration: client-init retry backoff / log once / attempted id
# ----------------------------------------------------------------------
integ = integration_mod.POBWConsensusIntegration.__new__(
    integration_mod.POBWConsensusIntegration)
integ.main_app = types.SimpleNamespace(client_id="client-A")
integ.pobw_system = types.SimpleNamespace(
    connect_clean_client=lambda *a: True)
integ.client_id = None
integ.client_key = None
integ.is_connected = False
integ._client_init_attempted_id = None
integ._client_init_next_retry_at = 0.0
integ._client_init_backoff = integration_mod.CLIENT_INIT_RETRY_INITIAL
integ._client_init_logged = set()
integ._get_or_generate_client_key = lambda cid: "k" * 32
speed_calls = []
integ._get_network_speeds = lambda: (speed_calls.append(1), (0.0, 0.0))[1]

out = io.StringIO()
with contextlib.redirect_stdout(out):
    first = integ.initialize_client_from_app()
    second = integ.initialize_client_from_app()       # inside backoff
    third = integ.initialize_client_from_app(force=True)
log_text = out.getvalue()
check("client-init failure remembered with backoff, not retried early",
      first is False and second is False and third is False
      and integ._client_init_attempted_id == "client-A"
      and integ._client_init_next_retry_at > time.time()
      and len(speed_calls) == 2)  # first + forced, not the early retry
check("client-init failure logged once per id/reason",
      log_text.count("no measured speed") == 1)

integ._client_init_next_retry_at = 0.0
integ._get_network_speeds = lambda: (8000.0, 3000.0)
with contextlib.redirect_stdout(io.StringIO()):
    ok = integ.initialize_client_from_app()
    again = integ.initialize_client_from_app()
check("client-init success after backoff resets retry state",
      ok is True and again is True and integ.is_connected
      and integ._client_init_attempted_id is None
      and integ._client_init_backoff
      == integration_mod.CLIENT_INIT_RETRY_INITIAL)

# Integration loop does not retry a remembered id before it is due.
integ.is_connected = False
integ.client_id = None
integ._client_init_attempted_id = "client-A"
integ._client_init_next_retry_at = time.time() + 3600
integ.running = True
integ.last_balance_update = time.time()
integ.update_interval = 3600
init_calls = []
integ.initialize_client_from_app = lambda: init_calls.append(1)
real_sleep = time.sleep
time.sleep = lambda delay: setattr(integ, "running", False)
try:
    with contextlib.redirect_stdout(io.StringIO()):
        integ._integration_loop()
finally:
    time.sleep = real_sleep
check("integration loop skips client-init until retry due",
      init_calls == [])

# Egging contribution loop is capped.
integ2 = integration_mod.POBWConsensusIntegration.__new__(
    integration_mod.POBWConsensusIntegration)
integ2.is_connected = True
integ2.client_id = "client-A"
integ2.update_main_app_balances = lambda: None
recorded = []
integ2.pobw_system = types.SimpleNamespace(
    start_clean_download=lambda *a: True,
    online_clients={"client-A": types.SimpleNamespace(
        total_download_speed_kbps=1.0)},
    record_clean_bandwidth_contribution=lambda *a: recorded.append(1),
    complete_clean_download_and_trigger_egging=lambda *a: "egg-1")
with contextlib.redirect_stdout(io.StringIO()):
    egg_id = integ2.trigger_download_egging("huge.bin", 1e12, "url")
check("egging contribution steps capped",
      egg_id == "egg-1"
      and len(recorded) == integration_mod.MAX_EGGING_CONTRIBUTION_STEPS)

# ----------------------------------------------------------------------
# Test logger: close removes listener + stops timer; entries/blocks capped
# ----------------------------------------------------------------------
main_stub.log_listeners = []
logger = logger_mod.TestLogger(parent=object())
check("logger registers one global listener + timer running",
      len(main_stub.log_listeners) == 1
      and logger.update_timer.isActive())
logger.capture_log_event("[ERROR] something broke")
check("logger captures via listener signal",
      len(logger.log_entries) == 1
      and logger.log_entries[0]["level"] == "ERROR")
logger.close()
check("logger close removes listener and stops timer",
      main_stub.log_listeners == []
      and not logger.update_timer.isActive())
logger.capture_log_event("[ERROR] after close")
check("logger capture is a no-op after close",
      len(logger.log_entries) == 1)
logger.showEvent(None)
check("logger re-show re-registers listener + timer",
      len(main_stub.log_listeners) == 1
      and logger.update_timer.isActive())
logger.close()
logger.close()  # idempotent
check("logger close is idempotent", main_stub.log_listeners == [])

for i in range(logger_mod.MAX_LOG_ENTRIES + 50):
    logger.add_log_entry_safe("ERROR", "TEST", "x" * 5000)
check("log entries capped, message truncated",
      len(logger.log_entries) == logger_mod.MAX_LOG_ENTRIES
      and len(logger.log_entries[-1]["message"])
      == logger_mod.MAX_LOG_MESSAGE_CHARS)
check("log/error document block counts capped",
      logger.log_display.document().maximum_block_count
      == logger_mod.MAX_LOG_BLOCKS
      and logger.error_display.document().maximum_block_count
      == logger_mod.MAX_LOG_BLOCKS)
check("events table rows capped",
      logger.events_table.rowCount() <= logger_mod.MAX_LOG_ENTRIES)

# ----------------------------------------------------------------------
# Updater: last_download file/path, no silent overwrite
# ----------------------------------------------------------------------
release = {
    "version": "1.2.0", "tag": "v1.2.0", "name": "v1.2.0", "notes": "",
    "published_at": "", "html_url": updater.RELEASES_PAGE,
    "prerelease": False, "asset_name": "Gatorrent-1.2.0.zip",
    "asset_url": "https://github.com/GareBear99/Gatorrent/releases/"
                 "download/v1.2.0/Gatorrent-1.2.0.zip",
    "asset_size": 0, "asset_sha256": "",
}
fetcher = lambda: (dict(release), "ok")  # noqa: E731

with tempfile.TemporaryDirectory() as td:
    downloaded = os.path.join(td, "Gatorrent-1.2.0.zip")
    with open(downloaded, "wb") as fh:
        fh.write(b"already here")
    for key in ("file", "path"):
        cfg = {"updater": {"prompt_mode": "auto_download",
                           "last_download": {"version": "1.2.0",
                                             key: downloaded,
                                             "sha256": "", "at": ""}}}
        result = updater.check_for_update(
            cfg, current="1.0.0", fetcher=fetcher)
        check("auto-download dedupe reads last_download[%r]" % key,
              result["action"] == "silent"
              and cfg["updater"]["last_download"]["file"] == downloaded)
    cfg = {"updater": {"prompt_mode": "auto_download",
                       "last_download": {"version": "1.2.0",
                                         "file": downloaded + ".gone"}}}
    result = updater.check_for_update(cfg, current="1.0.0", fetcher=fetcher)
    check("auto-download proceeds when recorded file is gone",
          result["action"] == "auto_download")


class _Resp:
    def __init__(self, data):
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self, n=-1):
        data, self._data = self._data, b""
        return data


def opener_for(data):
    return lambda req, timeout=None: _Resp(data)


asset = b"new-release-bytes"
rel = dict(release, asset_size=len(asset),
           asset_sha256=hashlib.sha256(asset).hexdigest())
with tempfile.TemporaryDirectory() as td:
    final = os.path.join(td, "Gatorrent-1.2.0.zip")
    with open(final, "wb") as fh:
        fh.write(b"user file - do not overwrite")
    path, sha = updater.download_release(rel, td, opener=opener_for(asset))
    check("existing destination versioned, never overwritten",
          path == os.path.join(td, "Gatorrent-1.2.0 (1).zip")
          and open(final, "rb").read() == b"user file - do not overwrite"
          and open(path, "rb").read() == asset)
    path2, _ = updater.download_release(rel, td, opener=opener_for(asset))
    check("second collision versions again",
          path2 == os.path.join(td, "Gatorrent-1.2.0 (2).zip"))

with tempfile.TemporaryDirectory() as td:
    sentinel = os.path.join(td, "sentinel.bin")
    with open(sentinel, "wb") as fh:
        fh.write(b"sentinel")
    os.symlink(sentinel, os.path.join(td, "Gatorrent-1.2.0.zip"))
    path, _ = updater.download_release(rel, td, opener=opener_for(asset))
    check("symlink destination not followed/overwritten",
          path.endswith("Gatorrent-1.2.0 (1).zip")
          and open(sentinel, "rb").read() == b"sentinel")

with tempfile.TemporaryDirectory() as td:
    for name in ("Gatorrent-1.2.0.zip", "Gatorrent-1.2.0 (1).zip"):
        with open(os.path.join(td, name), "wb") as fh:
            fh.write(b"keep " + name.encode())
    real_cap = updater.MAX_DESTINATION_VERSIONS
    updater.MAX_DESTINATION_VERSIONS = 1
    try:
        updater.download_release(rel, td, opener=opener_for(asset))
        refused = False
    except FileExistsError:
        refused = True
    finally:
        updater.MAX_DESTINATION_VERSIONS = real_cap
    check("download refused when versioned names exhausted, no .part left",
          refused
          and sorted(os.listdir(td)) == ["Gatorrent-1.2.0 (1).zip",
                                         "Gatorrent-1.2.0.zip"]
          and open(os.path.join(td, "Gatorrent-1.2.0.zip"), "rb").read()
          == b"keep Gatorrent-1.2.0.zip")

# ------------------------------------------------ updater throttle + ETag
_calls = []
def _fake_fetch(etag="", meta=None):
    _calls.append(etag)
    if meta is not None:
        meta["etag"] = '"feed-v1"'
    return updater.parse_release(
        {"tag_name": "v9.9.9",
         "html_url": "https://github.com/GareBear99/Gatorrent/releases/tag/v9.9.9",
         "assets": [{"name": "Gatorrent-mac.zip", "size": 10,
                     "browser_download_url": "https://github.com/GareBear99/Gatorrent/releases/download/v9.9.9/Gatorrent-mac.zip",
                     "digest": ""}]}, system="Darwin"), "ok"
_real_fetch = updater.fetch_latest_release
updater.fetch_latest_release = _fake_fetch
try:
    _cfg = {}
    _r1 = updater.check_for_update(_cfg, current="1.0.0")
    _r2 = updater.check_for_update(_cfg, current="1.0.0")
    check("boot check throttled: one fetch, cached prompt replayed",
          len(_calls) == 1 and _r2.get("throttled")
          and _r2["action"] == "prompt"
          and _r2["release"]["asset_name"] == "Gatorrent-mac.zip")
    check("feed etag recorded", _cfg["updater"]["feed_etag"] == '"feed-v1"')
    updater.check_for_update(_cfg, current="1.0.0", manual=True)
    check("manual check bypasses throttle", len(_calls) == 2)
    updater.fetch_latest_release = lambda etag="", meta=None: (None, "error: down")
    _cfg2 = {}
    updater.check_for_update(_cfg2, current="1.0.0")
    _r = updater.check_for_update(_cfg2, current="1.0.0")
    check("failed check backs off instead of refetching",
          _r["status"] == "throttled"
          and _cfg2["updater"]["check_failures"] == 1)
finally:
    updater.fetch_latest_release = _real_fetch
import urllib.error as _ue
def _opener304(req, timeout=None):
    assert req.headers.get("If-none-match") == '"feed-v1"'
    raise _ue.HTTPError(req.full_url, 304, "not modified", None, None)
_rel, _st = updater.fetch_latest_release(opener=_opener304, etag='"feed-v1"')
check("conditional request 304 = not_modified", _st == "not_modified")


failed = [n for n, ok in checks if not ok]
print("\n%d/%d passed" % (len(checks) - len(failed), len(checks)))
raise SystemExit(1 if failed else 0)
