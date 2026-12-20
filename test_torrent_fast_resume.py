#!/usr/bin/env python3
"""Real loopback torrent download + fast-resume through TorrentWorker."""
import hashlib
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_TEST_HOME = tempfile.mkdtemp(prefix="gatorrent-fast-resume-home-")
os.environ["HOME"] = _TEST_HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import libtorrent as lt  # noqa: E402
from PyQt5 import QtWidgets  # noqa: E402

import Main  # noqa: E402
from torrent_state_manager import TorrentStateManager  # noqa: E402


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    assert cond, name


app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
root = tempfile.mkdtemp(prefix="gatorrent-fast-resume-")
seed_dir = os.path.join(root, "seed")
download_dir = os.path.join(root, "download")
state_dir = os.path.join(root, "state")
os.makedirs(seed_dir)
os.makedirs(download_dir)
payload = (hashlib.sha256(b"gatorrent-fast-resume").digest() * 65536)
payload = payload[:2 * 1024 * 1024]
source = os.path.join(seed_dir, "payload.bin")
with open(source, "wb") as f:
    f.write(payload)

fs = lt.file_storage()
lt.add_files(fs, source)
creator = lt.create_torrent(fs, 64 * 1024, lt.create_torrent.v1_only)
lt.set_piece_hashes(creator, seed_dir)
torrent_path = os.path.join(root, "payload.torrent")
with open(torrent_path, "wb") as f:
    f.write(lt.bencode(creator.generate()))

seed_session = lt.session({
    "listen_interfaces": "127.0.0.1:0",
    "enable_dht": False,
    "enable_lsd": False,
    "enable_upnp": False,
    "enable_natpmp": False,
    "allow_multiple_connections_per_ip": True,
})
seed_atp = lt.add_torrent_params()
seed_atp.ti = lt.torrent_info(torrent_path)
seed_atp.save_path = seed_dir
seed_atp.flags |= lt.torrent_flags.seed_mode
seed_handle = seed_session.add_torrent(seed_atp)
deadline = time.time() + 20
while time.time() < deadline and not seed_handle.status().is_seeding:
    time.sleep(0.1)
check("loopback seed is seeding", seed_handle.status().is_seeding)

manager = TorrentStateManager(state_dir=state_dir)
worker = Main.TorrentWorker(
    torrent_path, download_dir, seeding=False, state_manager=manager)
check("first add has no fast-resume blob", not worker.fast_resume_loaded)
worker.handle.connect_peer(("127.0.0.1", seed_session.listen_port()))
worker.start()
deadline = time.time() + 60
downloaded = os.path.join(download_dir, "payload.bin")
while time.time() < deadline:
    app.processEvents()
    if (os.path.exists(downloaded)
            and os.path.getsize(downloaded) == len(payload)
            and not worker.isRunning()):
        break
    time.sleep(0.1)
check("loopback torrent worker finished", not worker.isRunning())
with open(downloaded, "rb") as f:
    check("loopback torrent byte-exact", f.read() == payload)
resume_id = Main._torrent_resume_id(torrent_path, download_dir)
check("fast-resume blob saved", bool(manager.load_resume_data(resume_id)))

worker2 = Main.TorrentWorker(
    torrent_path, download_dir, seeding=False, state_manager=manager)
check("second add loads fast-resume", worker2.fast_resume_loaded)
worker2.start()
max_progress = 0.0
deadline = time.time() + 20
while time.time() < deadline:
    app.processEvents()
    handle = worker2.handle
    if handle is not None:
        max_progress = max(max_progress, handle.status().progress)
    if max_progress >= 0.999 or not worker2.isRunning():
        break
    time.sleep(0.1)
check("fast-resume restores complete progress", max_progress >= 0.999)
if worker2.isRunning():
    worker2.stop()
manager.shutdown()
seed_session.remove_torrent(seed_handle)
print("ALL PASS")
