#!/usr/bin/env python3
"""UPnP mapping, pool partial resume, and resume-path safety."""
import glob
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from admin_publish import make_manifest
from nat_port_mapping import UPnPPortMapper, _local_url_allowed
from pooled_server import CHUNK, Identity, PeerNode, PeerPool
from torrent_state_manager import TorrentStateManager


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    assert cond, name


# --- UPnP against a fake LAN gateway -------------------------------
calls = []


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body, status=200):
        raw = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/xml")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._send(
            '<?xml version="1.0"?><root><device><serviceList><service>'
            '<serviceType>urn:schemas-upnp-org:service:WANIPConnection:1'
            '</serviceType><controlURL>/control</controlURL>'
            '</service></serviceList></device></root>')

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        calls.append(body)
        if "AddPortMapping" in body and "<NewExternalPort>40000</NewExternalPort>" in body:
            self._send(
                '<?xml version="1.0"?><s:Envelope '
                'xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
                '<s:Body><s:Fault><detail><UPnPError>'
                '<errorCode>718</errorCode>'
                '<errorDescription>ConflictInMappingEntry</errorDescription>'
                '</UPnPError></detail></s:Fault></s:Body></s:Envelope>', 500)
        elif "GetExternalIPAddress" in body:
            self._send(
                '<?xml version="1.0"?><s:Envelope '
                'xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
                '<s:Body><u:GetExternalIPAddressResponse '
                'xmlns:u="urn:schemas-upnp-org:service:WANIPConnection:1">'
                '<NewExternalIPAddress>8.8.8.8</NewExternalIPAddress>'
                '</u:GetExternalIPAddressResponse></s:Body></s:Envelope>')
        else:
            self._send(
                '<?xml version="1.0"?><s:Envelope '
                'xmlns:s="http://schemas.xmlsoap.org/soap/envelope/">'
                '<s:Body><u:OKResponse '
                'xmlns:u="urn:schemas-upnp-org:service:WANIPConnection:1">'
                '</u:OKResponse></s:Body></s:Envelope>')


server = ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
threading.Thread(target=server.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{server.server_address[1]}"
mapper = UPnPPortMapper(timeout=2.0, lease_seconds=3600)
services = mapper._services_from_description(base + "/description.xml")
check("UPnP service discovered from description", len(services) == 1)
mapping = mapper.map_tcp(
    43123, internal_client="192.168.1.50",
    preferred_external_port=40000, services=services)
check("UPnP conflict retries another external port",
      mapping.external_port != 40000)
check("UPnP external IP read", mapping.external_ip == "8.8.8.8")
check("UPnP delete succeeds", mapper.delete(mapping))
check("UPnP public description URL refused",
      not _local_url_allowed("http://8.8.8.8/description.xml"))
server.shutdown()

# --- Pool partial resume -------------------------------------------
owner = Identity()
payload = bytes(range(256)) * 2000  # 512,000 bytes, 8 chunks
manifest, _ = make_manifest(owner, "resume.bin", payload)
resume_dir = tempfile.mkdtemp()

partial = PeerNode(
    Identity(), trusted_owner=owner.id,
    allow_loopback_earning=True).start()
# Seed only the first two chunks: fetch must fail after persisting them.
for idx in (0, 1):
    partial.store[(manifest.job_id, idx)] = payload[idx * CHUNK:(idx + 1) * CHUNK]
partial._manifests[manifest.job_id] = (manifest.to_dict(), manifest)
pool = PeerPool(receiver=Identity(), allow_loopback_credit=True,
                resume_dir=resume_dir)
pool.add_peer(partial.address)
try:
    pool.fetch(manifest, window=1)
    check("partial pool fetch fails honestly", False)
except RuntimeError:
    check("partial pool fetch fails honestly", True)
partial.stop()
check("partial resume files persisted",
      len(glob.glob(os.path.join(resume_dir, "*.part"))) == 1
      and len(glob.glob(os.path.join(resume_dir, "*.json"))) == 1)

# Corrupt one resumed chunk: bitmap alone must not be trusted.
part = glob.glob(os.path.join(resume_dir, "*.part"))[0]
with open(part, "r+b") as f:
    f.seek(10)
    f.write(b"X")

full = PeerNode(
    Identity(), trusted_owner=owner.id,
    allow_loopback_earning=True).start()
full.store_verified(manifest, payload)
pool2 = PeerPool(receiver=Identity(), allow_loopback_credit=True,
                 resume_dir=resume_dir)
pool2.add_peer(full.address)
check("resumed pool fetch byte-exact",
      pool2.fetch(manifest, window=1) == payload)
check("only hash-valid chunk resumed",
      pool2.last_fetch_resumed_bytes == CHUNK)
check("resumed bytes mint no new receipt",
      pool2.last_fetch_receipted_bytes == len(payload) - CHUNK)
check("resume files cleared after success",
      not glob.glob(os.path.join(resume_dir, "*")))
full.stop()

# --- Torrent resume path safety ------------------------------------
with tempfile.TemporaryDirectory() as td:
    manager = TorrentStateManager(state_dir=td)
    check("torrent resume save/load",
          manager.save_resume_data("abc123", b"resume")
          and manager.load_resume_data("abc123") == b"resume")
    check("torrent resume traversal refused",
          not manager.save_resume_data("../escape", b"x")
          and manager.load_resume_data("../escape") is None)
    manager.shutdown()

print("ALL PASS")
