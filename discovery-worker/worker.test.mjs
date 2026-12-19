import test from "node:test";
import assert from "node:assert/strict";
import worker, {DiscoveryRoom, canonical, parseIpv6, isPrivateOrLoopback} from "./worker.js";

async function identity() {
  const pair = await crypto.subtle.generateKey({name: "Ed25519"}, true, ["sign", "verify"]);
  const pub = Buffer.from(await crypto.subtle.exportKey("raw", pair.publicKey)).toString("hex");
  return {pair, pub, async sign(body) {
    const exact = canonical(body);
    const sig = Buffer.from(await crypto.subtle.sign({name: "Ed25519"}, pair.privateKey,
      new TextEncoder().encode(exact))).toString("hex");
    return {exact, sig};
  }};
}
async function fixture(envExtra = {}) {
  const root = await identity(), owner = await identity(), peer = await identity();
  const now = Date.now() / 1000;
  const certBody = {pool_id: "gatorrent", owner: owner.pub, epoch: 1, kind: "initial",
    issued_at: now, expires_at: now + 100000};
  const cert = await root.sign(certBody);
  const room = new DiscoveryRoom({}, {ROOT_PUBLIC_HEX: root.pub, ...envExtra});
  async function sync({host = "8.8.8.8", observed = "8.8.8.8", epoch = 1,
      expires = now + 172800, signer = peer, certExact = cert.exact, certSig = cert.sig} = {}) {
    const body = {peer: signer.pub, host, port: 43123, pool_id: "gatorrent",
      owner_epoch: epoch, expires_at: expires, nonce: "0123456789abcdef"};
    const signed = await signer.sign(body);
    return room.fetch(new Request("https://discovery.example/v1/sync", {
      method: "POST", headers: {"content-type": "application/json", "cf-connecting-ip": observed},
      body: JSON.stringify({announcement_body: signed.exact,
        announcement_signature: signed.sig, cert_body: certExact, cert_signature: certSig})}));
  }
  return {root, owner, peer, room, sync, now};
}

test("announce stores and returns peers plus cert", async () => {
  const f = await fixture();
  let r = await f.sync(); assert.equal(r.status, 200);
  let data = await r.json(); assert.equal(data.stored, true); assert.equal(data.owner_cert.epoch, 1);
  const other = await identity();
  r = await f.sync({host: "8.8.4.4", observed: "8.8.4.4", signer: other});
  data = await r.json(); assert.equal(data.announcements.length, 1);
  assert.equal(data.announcements[0].host, "8.8.8.8");
});
test("expiry removes peers", async () => {
  const f = await fixture();
  await f.sync({expires: f.now + 2});
  f.room.peers.get(f.peer.pub).expires_at = Date.now() / 1000 - 1;
  const other = await identity();
  const data = await (await f.sync({host: "8.8.4.4", observed: "8.8.4.4", signer: other})).json();
  assert.equal(data.announcements.length, 0);
});
test("private placeholder returns observed and stores nothing", async () => {
  const f = await fixture();
  const data = await (await f.sync({host: "127.0.0.1"})).json();
  assert.equal(data.stored, false); assert.deepEqual(data.observed, ["8.8.8.8", 43123]);
  assert.equal(f.room.peers.size, 0);
});
test("hostile host mismatch, forged cert, oversized and bad shape refused", async () => {
  const f = await fixture();
  // Mismatch is never stored; client is taught its observed address
  // and still receives the peer list (rotating egress / NAT rebind).
  const mismatch = await (await f.sync({host: "1.1.1.1"})).json();
  assert.equal(mismatch.stored, false);
  assert.deepEqual(mismatch.observed, ["8.8.8.8", 43123]);
  assert.equal(f.room.peers.size, 0);
  assert.equal((await f.sync({certSig: "00".repeat(64)})).status, 401);
  const big = await f.room.fetch(new Request("https://x/v1/sync", {method: "POST",
    headers: {"cf-connecting-ip": "8.8.8.8"}, body: "x".repeat(9000)}));
  assert.equal(big.status, 413);
  const bad = await f.room.fetch(new Request("https://x/v1/sync", {method: "POST",
    headers: {"cf-connecting-ip": "8.8.8.8"}, body: "{}"}));
  assert.equal(bad.status, 400);
});
test("rate limit returns 429 with retry", async () => {
  const f = await fixture();
  let status = 200;
  for (let i = 0; i < 35; i++) status = (await f.sync()).status;
  assert.equal(status, 429);
});
test("health reports event-driven design, no heartbeat", async () => {
  const f = await fixture();
  const data = await (await f.room.fetch(new Request("https://x/health"))).json();
  assert.equal(data.mode, "event-driven");
  assert.equal(data.heartbeat_seconds, undefined);
  assert.equal(data.announcement_ttl_seconds, 172800);
});
test("flood cannot grow rate memory or peer table unbounded", async () => {
  const f = await fixture();
  for (let i = 0; i < 500; i++) await f.sync();
  for (const v of f.room.rate.values()) assert.ok(v.length <= 31);
  assert.ok(f.room.rate.size <= 20000);
  assert.ok(f.room.peers.size <= 10000);
});
test("return window bounded above 256 peers", async () => {
  const f = await fixture();
  const now = Date.now() / 1000;
  for (let i = 0; i < 300; i++)
    f.room.peers.set(String(i).padStart(64, "0"), {peer: String(i).padStart(64, "0"),
      host: `8.8.${i}.8`, port: 1, pool_id: "gatorrent", owner_epoch: 1,
      expires_at: now + 1000, nonce: "0123456789abcdef", signature: "00".repeat(64)});
  const data = await (await f.sync()).json();
  assert.equal(data.announcements.length, 256);
});

test("ipv6 same /64 source binding accepted, other prefix refused", async () => {
  const f = await fixture();
  const ok = await f.sync({host: "2606:54c1:1:9ba::62:fc", observed: "2606:54c1:1:9ba::99:1"});
  assert.equal(ok.status, 200);
  const bad = await (await f.sync({host: "2606:54c1:2:9ba::62:fc", observed: "2606:54c1:1:9ba::99:1"})).json();
  assert.equal(bad.stored, false);
});

test("strict IPv6 parse and non-global ranges refused as private", () => {
  for (const bad of ["::::", "1:2:3", "2606:54c1:1:9ba::99999",
      "1::2::3", "gggg::1", "::ffff:127.0.0.1", "fe80::1",
      "fd00::1", "ff02::1", "2001:db8::1", "::", "0:0:0:0:0:0:0:1"])
    assert.equal(isPrivateOrLoopback(bad), true, bad);
  assert.equal(parseIpv6("2606:54c1:1:9ba::62:fc").length, 8);
  assert.equal(isPrivateOrLoopback("2606:54c1:1:9ba::62:fc"), false);
  assert.equal(isPrivateOrLoopback("198.18.0.1"), true);
  assert.equal(isPrivateOrLoopback("8.8.8.8"), false);
});
test("per-network peer cap bounds Sybil fill from one source", async () => {
  const f = await fixture();
  const now = Date.now() / 1000;
  for (let i = 0; i < 128; i++)
    f.room.peers.set(String(i).padStart(64, "0"), {peer: String(i).padStart(64, "0"),
      host: "8.8.8.8", port: 1, pool_id: "gatorrent", owner_epoch: 1,
      expires_at: now + 1000, nonce: "0123456789abcdef", signature: "00".repeat(64)});
  assert.equal((await f.sync()).status, 503);
});
test("edge health needs no Durable Object, wrong method refused", async () => {
  const ok = await worker.fetch(new Request("https://x/health"), {});
  assert.equal(ok.status, 200);
  assert.equal((await worker.fetch(new Request("https://x/health",
    {method: "POST", body: "{}"}), {})).status, 404);
  assert.equal((await worker.fetch(new Request("https://x/nope"), {})).status, 404);
});

test("pool stats: active from announce, verified rate from signed receipts", async () => {
  const f = await fixture();
  await f.sync();
  let stats = await (await f.room.fetch(new Request("https://x/v1/pool-stats.json"))).json();
  assert.equal(stats.active_clients, 1);
  assert.equal(stats.aggregate_cap_mbps, 5);
  assert.equal(stats.verified_mbps_current, 0);
  const sender = await identity();
  const body = {job_id: "ab".repeat(16), chunk_index: 0, sender: sender.pub,
    receiver: f.peer.pub, bytes: 65536, nonce: "cd".repeat(16), at: Date.now() / 1000};
  const signed = await f.peer.sign(body);
  const post = () => f.room.fetch(new Request("https://x/v1/receipts", {method: "POST",
    headers: {"cf-connecting-ip": "8.8.8.8"},
    body: JSON.stringify({receipts: [{receipt_body: signed.exact, receipt_signature: signed.sig}]})}));
  assert.equal((await (await post()).json()).stored_count, 1);
  assert.equal((await (await post()).json()).stored_count, 0); // replay deduped
  stats = await (await f.room.fetch(new Request("https://x/v1/pool-stats.json"))).json();
  assert.equal(stats.receipts, 1);
  assert.ok(stats.verified_mbps_current > 0);
  assert.equal(stats.siphon_mbps_current, +(stats.verified_mbps_current * 0.02).toFixed(6));
});
test("forged receipt refused, honest zero stats", async () => {
  const f = await fixture();
  const stats = await (await f.room.fetch(new Request("https://x/v1/pool-stats.json"))).json();
  assert.equal(stats.active_clients, 0); assert.equal(stats.verified_mbps_current, 0);
  const body = {job_id: "ab".repeat(16), chunk_index: 0, sender: "11".repeat(32),
    receiver: f.peer.pub, bytes: 65536, nonce: "cd".repeat(16), at: Date.now() / 1000};
  const r = await f.room.fetch(new Request("https://x/v1/receipts", {method: "POST",
    headers: {"cf-connecting-ip": "8.8.8.8"},
    body: JSON.stringify({receipt_body: canonical(body), receipt_signature: "00".repeat(64)})}));
  assert.equal((await r.json()).stored_count, 0);
});
test("rotating egress: bound re-announce lands via recent observed", async () => {
  const f = await fixture();
  // Placeholder from egress A teaches A; bound re-announce naming A
  // arrives from egress B (different /64): must store, not drop.
  let data = await (await f.sync({host: "127.0.0.1",
    observed: "2606:54c1:1:14ed::1"})).json();
  assert.equal(data.stored, false);
  assert.deepEqual(data.observed, ["2606:54c1:1:14ed::1", 43123]);
  data = await (await f.sync({host: "2606:54c1:1:14ed::1",
    observed: "2606:54c1:1:cd8::2"})).json();
  assert.equal(data.stored, true);
  const stats = await (await f.room.fetch(
    new Request("https://x/v1/pool-stats.json"))).json();
  assert.equal(stats.active_clients, 1);
  // A host this key never egressed from is still refused.
  const other = await identity();
  data = await (await f.sync({host: "1.1.1.1", observed: "8.8.8.8",
    signer: other})).json();
  assert.equal(data.stored, false);
});
