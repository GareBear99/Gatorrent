#!/usr/bin/env python3
"""Event-driven HTTPS discovery: no heartbeat, cache, one-user flow."""
import json, os, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pool_client import PoolClient
from admin_publish import init_admin, load_seed, make_manifest
from pooled_server import (Identity, PeerAnnouncement, canonical,
    discovery_request_budget, validate_discovery_bootstrap,
    validate_trust_config)

checks=[]
def check(name, cond):
    checks.append((name,bool(cond))); print(("PASS " if cond else "FAIL ")+name)

class Stub:
    def __init__(self):
        self.peers={}; self.cert=None; self.requests=0; self.lock=threading.Lock()
        stub=self
        class H(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_POST(self):
                raw=self.rfile.read(int(self.headers.get('content-length',0)))
                with stub.lock: stub.requests+=1
                body=json.loads(raw)
                ann_body=json.loads(body['announcement_body'])
                ann=PeerAnnouncement(**ann_body, signature=body['announcement_signature'])
                ok=ann.valid('gatorrent') and Identity.verify(
                    ann.peer, ann_body, body['announcement_signature'])
                if body['cert_body']:
                    cert=json.loads(body['cert_body'])
                    if not stub.cert or cert['epoch']>stub.cert['epoch']:
                        stub.cert={**cert,'signature':body['cert_signature']}
                if ok: stub.peers[ann.peer]=ann.to_dict()
                live=[a for k,a in stub.peers.items() if k!=ann.peer and a['expires_at']>time.time()]
                out=json.dumps({'ok':ok,'stored':ok,'observed':[ann.host,ann.port],
                    'owner_cert':stub.cert,'announcements':live,
                    'mode':'event-driven'}).encode()
                self.send_response(200);self.send_header('content-type','application/json')
                self.send_header('content-length',str(len(out)));self.end_headers();self.wfile.write(out)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),H)
        self.url=f'http://127.0.0.1:{self.server.server_address[1]}'
        threading.Thread(target=self.server.serve_forever,daemon=True).start()

if __name__=='__main__':
    tmp=tempfile.mkdtemp(); cfg=init_admin(os.path.join(tmp,'admin'))
    owner=load_seed(os.path.join(tmp,'admin','owner-seed.txt'))
    stub=Stub()
    cfg2=dict(cfg); cfg2['discovery_urls']=[stub.url]
    try:
        validate_trust_config(cfg2); check('http discovery refused shipped',False)
    except ValueError: check('http discovery refused shipped',True)
    norm=validate_trust_config(cfg2,allow_private_seeds=True)
    check('local drill discovery url accepted',norm['discovery_urls']==[stub.url])
    boot=validate_discovery_bootstrap({'schema':'gatorrent-discovery-bootstrap/1',
        'enabled':False,'discovery_url':'','mode':'event-driven',
        'cache_seconds':1800,'announcement_ttl_seconds':172800})
    check('disabled Pages bootstrap valid',not boot['enabled'])
    try:
        validate_discovery_bootstrap({**boot,'mode':'heartbeat'}); check('heartbeat bootstrap refused',False)
    except ValueError: check('heartbeat bootstrap refused',True)
    trust=os.path.join(tmp,'trust.json');json.dump(cfg2,open(trust,'w'))
    clients=[]
    for i in range(2):
        c=PoolClient({'allow_private_rendezvous_seeds':True},  # feeding inherent, no opt-in
            data_dir=os.path.join(tmp,f'c{i}'),trust_path=trust,host='127.0.0.1',
            discovery_interval=3600)
        clients.append(c)
    clients[0].start(); time.sleep(.3)
    first=stub.requests
    check('announce once on start',first==1)
    time.sleep(1.2)
    check('no heartbeat loop requests',stub.requests==first)
    clients[1].start(); time.sleep(.3)
    check('second client discovers first via Worker stub',
          len(clients[1].peer.known_peers)>=1)
    before=stub.requests
    clients[1].discover_on_demand(); clients[1].discover_on_demand()
    check('cached on-demand fetch uses zero Worker requests',stub.requests==before)
    clients[1].notify_address_changed('127.0.0.1')
    check('address change re-announces once',stub.requests==before+1)
    # One serving user discovered over HTTPS; that user retains
    # server-verified bytes (manifest signed offline by admin),
    # second client fetches byte-exact through the known peer.
    data=os.urandom(200000)
    manifest,_=make_manifest(owner,'https-one-user.bin',data)
    clients[0].peer.store_verified(manifest,data)
    got=clients[1].fetch_manifest(manifest)
    check('one-user HTTPS-discovered fetch byte exact',got==data)
    # Definitive HTTP answers are not retried (429 would only burn
    # the rate budget); redirects are never followed (no SSRF hop).
    hits={'n':0}
    class H429(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_POST(self):
            self.rfile.read(int(self.headers.get('content-length',0)))
            hits['n']+=1
            self.send_response(429);self.send_header('Retry-After','60')
            self.send_header('content-length','2');self.end_headers()
            self.wfile.write(b'{}')
    srv429=ThreadingHTTPServer(('127.0.0.1',0),H429)
    threading.Thread(target=srv429.serve_forever,daemon=True).start()
    clients[0].peer.sync_https(
        [f'http://127.0.0.1:{srv429.server_address[1]}'])
    check('429 answer not retried',hits['n']==1)
    srv429.shutdown()
    target_hits={'n':0}
    class HTarget(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_GET(self):
            target_hits['n']+=1;self.send_response(200)
            self.send_header('content-length','2');self.end_headers()
            self.wfile.write(b'{}')
        do_POST=do_GET
    srv_t=ThreadingHTTPServer(('127.0.0.1',0),HTarget)
    threading.Thread(target=srv_t.serve_forever,daemon=True).start()
    class HRedir(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_POST(self):
            self.rfile.read(int(self.headers.get('content-length',0)))
            self.send_response(302)
            self.send_header('Location',
                f'http://127.0.0.1:{srv_t.server_address[1]}/v1/sync')
            self.send_header('content-length','0');self.end_headers()
    srv_r=ThreadingHTTPServer(('127.0.0.1',0),HRedir)
    threading.Thread(target=srv_r.serve_forever,daemon=True).start()
    clients[0].peer.sync_https(
        [f'http://127.0.0.1:{srv_r.server_address[1]}'])
    check('discovery redirect never followed',target_hits['n']==0)
    srv_r.shutdown();srv_t.shutdown()
    budget=discovery_request_budget(sessions_per_day=1)
    check('budget two requests per session worst case',
          budget['requests_per_session']==2 and budget['supported_users_at_100k_day']==50000)
    budget4=discovery_request_budget(sessions_per_day=4)
    check('budget four sessions supports 12500 users/day',
          budget4['supported_users_at_100k_day']==12500)
    for c in clients:c.stop()
    stub.server.shutdown()
    passed=sum(ok for _,ok in checks);print(f'\n{passed}/{len(checks)} PASS')
    sys.exit(0 if passed==len(checks) else 1)
