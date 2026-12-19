// Gatorrent discovery phone book (Cloudflare Worker + one Durable Object).
// Control plane only: signed peer announcements and the highest verified
// owner certificate. No file bytes, downloads, media, or ledger data.
// Announcements, receipts, the owner certificate, and recent-observed
// egress memory persist in the Durable Object's own storage (SQLite-
// backed, migration v1 new_sqlite_classes). In-memory-only state was
// proven live 2026-12-19 to vanish on DO eviction within ~90 s idle:
// stored:true + active_clients:1, then active:0/known:0 well inside
// the 30-min active window and 48-h announcement TTL, so pool stats
// read honest zero for linked clients. No KV namespace, no heartbeat:
// writes happen only on signed sync/receipt events, expiry cleanup is
// lazy on access plus a DO alarm at the next expiry. Rate-limit state
// stays in memory (ephemeral anti-abuse only).
export const POOL_ID = "gatorrent";
export const ANNOUNCEMENT_TTL_SECONDS = 172800; // 48-hour signed record
export const DISCOVERY_MODE = "event-driven";
const MAX_BODY_BYTES = 8192;
const MAX_RECEIPT_BODY_BYTES = 131072;
const MAX_PEERS = 10000;
const MAX_RETURNED = 256;
const RATE_WINDOW_MS = 60000;
const RATE_MAX_PER_IP = 30;
const RATE_MAX_PER_PEER = 30;
const MAX_RATE_KEYS = 20000;
const MAX_PEERS_PER_NETWORK = 128; // Sybil bound per source host / IPv6 /64
const RETURN_ROTATION_SECONDS = 1800;
export const ACTIVE_WINDOW_SECONDS = 1800; // announced within 30 min = active
export const RECEIPT_WINDOW_SECONDS = 600;
const MAX_RECEIPT_BYTES = 64 * 1024; // one segment (CHUNK) max
const MAX_RECEIPTS = 20000;
const CAP_MBPS_PER_CLIENT = 5;
const SIPHON_PERCENT = 2;
const LIVE_FLOW_MBPS = 0.111111;
const OBSERVED_MEMORY_SECONDS = 600; // signed placeholder proves egress
const MAX_OBSERVED_PEERS = 10000;
const MAX_OBSERVED_HOSTS_PER_PEER = 8;

function json(body, status = 200, extra = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {"Content-Type": "application/json", "Cache-Control": "no-store", ...extra},
  });
}
function hexBytes(hex) {
  if (typeof hex !== "string" || hex.length % 2 || !/^[0-9a-f]*$/.test(hex)) return null;
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
}
export function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map(k => `${JSON.stringify(k)}:${canonical(value[k])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}
async function verify(publicHex, signatureHex, exactBody) {
  const pub = hexBytes(publicHex), sig = hexBytes(signatureHex);
  if (!pub || pub.length !== 32 || !sig || sig.length !== 64) return false;
  try {
    const key = await crypto.subtle.importKey("raw", pub, {name: "Ed25519"}, false, ["verify"]);
    return await crypto.subtle.verify({name: "Ed25519"}, key, sig,
      new TextEncoder().encode(exactBody));
  } catch { return false; }
}
export function parseIpv6(host) {
  if (typeof host !== "string" || host.length > 45 || !host.includes(":")) return null;
  const h = host.toLowerCase();
  if ((h.match(/::/g) || []).length > 1) return null;
  const [left, right] = h.split("::");
  const l = left ? left.split(":") : [], r = right ? right.split(":") : [];
  if (h.includes("::") ? l.length + r.length > 7 : l.length !== 8) return null;
  const groups = [...l, ...Array(8 - l.length - r.length).fill("0"), ...r];
  if (groups.length !== 8 || groups.some(g => !/^[0-9a-f]{1,4}$/.test(g))) return null;
  return groups.map(g => parseInt(g, 16));
}
function isIp(host) {
  if (typeof host !== "string" || host.length > 45) return false;
  if (/^\d+\.\d+\.\d+\.\d+$/.test(host)) return host.split(".").every(x => Number(x) <= 255 && String(Number(x)) === x);
  return parseIpv6(host) !== null;
}
export function isPrivateOrLoopback(host) {
  if (!isIp(host)) return true;
  const g = parseIpv6(host);
  if (g) {
    // Non-global IPv6: unspecified/loopback, IPv4-mapped, NAT64,
    // documentation, unique-local, link-local, multicast.
    if (g.every(x => x === 0)) return true;
    if (g.slice(0, 7).every(x => x === 0) && g[7] === 1) return true;
    if (g.slice(0, 5).every(x => x === 0) && g[5] === 0xffff) return true;
    if (g[0] === 0x0064 && g[1] === 0xff9b) return true;
    if (g[0] === 0x2001 && g[1] === 0x0db8) return true;
    if ((g[0] & 0xfe00) === 0xfc00) return true; // fc00::/7
    if ((g[0] & 0xffc0) === 0xfe80) return true; // fe80::/10
    if ((g[0] & 0xff00) === 0xff00) return true; // multicast
    return false;
  }
  const p = host.split(".").map(Number);
  return p[0] === 10 || p[0] === 127 || p[0] === 0 ||
    (p[0] === 172 && p[1] >= 16 && p[1] <= 31) ||
    (p[0] === 192 && p[1] === 168) ||
    (p[0] === 169 && p[1] === 254) ||
    (p[0] === 100 && p[1] >= 64 && p[1] <= 127) ||
    (p[0] === 192 && p[1] === 0 && p[2] === 2) ||
    (p[0] === 198 && p[1] === 51 && p[2] === 100) ||
    (p[0] === 203 && p[1] === 0 && p[2] === 113) ||
    (p[0] === 198 && (p[1] === 18 || p[1] === 19)) ||
    p[0] >= 224;
}
function networkKey(host) {
  const g = parseIpv6(host);
  return g ? `v6:${g.slice(0, 4).join(":")}` : `v4:${host}`;
}
function expandIpv6(host) {
  const g = parseIpv6(host);
  return g ? g.map(x => x.toString(16).padStart(4, "0")) : null;
}
function sameSourceNetwork(host, observed) {
  if (host === observed) return true;
  // IPv6 egress addresses rotate within the subscriber /64; exact
  // binding would make discovery unusable there. Same-/64 binding
  // still prevents announcing arbitrary third-party addresses.
  const a = expandIpv6(host), b = expandIpv6(observed);
  return !!(a && b && a.slice(0, 4).join(":") === b.slice(0, 4).join(":"));
}
function hostClass(host) {
  // Diagnostic class only: never expose an address or peer key in
  // pool stats. Family + global/private is enough to prove why a
  // signed announce was or was not stored.
  if (!isIp(host)) return "invalid";
  const family = parseIpv6(host) ? "v6" : "v4";
  return `${family}_${isPrivateOrLoopback(host) ? "private" : "global"}`;
}
function exactKeys(obj, keys) {
  return obj && typeof obj === "object" && !Array.isArray(obj) &&
    Object.keys(obj).length === keys.length && keys.every(k => Object.hasOwn(obj, k));
}
async function validCertificate(cert, signature, exactBody, env) {
  if (!exactKeys(cert, ["pool_id", "owner", "epoch", "kind", "issued_at", "expires_at"])) return false;
  return cert.pool_id === POOL_ID && /^[0-9a-f]{64}$/.test(cert.owner) &&
    Number.isInteger(cert.epoch) && cert.epoch >= 1 && cert.epoch <= 2 ** 31 &&
    ["initial", "rotate", "reset"].includes(cert.kind) &&
    Number.isFinite(cert.issued_at) && cert.issued_at > 0 &&
    cert.issued_at <= Date.now() / 1000 + 86400 &&
    Number.isFinite(cert.expires_at) && cert.expires_at > cert.issued_at &&
    /^[0-9a-f]{128}$/.test(signature) &&
    await verify(env.ROOT_PUBLIC_HEX || "", signature, exactBody);
}
async function validAnnouncement(ann, signature, exactBody, now) {
  if (!exactKeys(ann, ["peer", "host", "port", "pool_id", "owner_epoch", "expires_at", "nonce"])) return false;
  return /^[0-9a-f]{64}$/.test(ann.peer) && isIp(ann.host) &&
    Number.isInteger(ann.port) && ann.port > 0 && ann.port < 65536 &&
    ann.pool_id === POOL_ID && Number.isInteger(ann.owner_epoch) &&
    ann.owner_epoch >= 0 && ann.owner_epoch <= 2 ** 31 &&
    Number.isFinite(ann.expires_at) && ann.expires_at > now &&
    ann.expires_at <= now + ANNOUNCEMENT_TTL_SECONDS + 300 &&
    typeof ann.nonce === "string" && /^[0-9a-f]{16,64}$/.test(ann.nonce) &&
    /^[0-9a-f]{128}$/.test(signature) &&
    await verify(ann.peer, signature, exactBody);
}

export class DiscoveryRoom {
  constructor(state, env) {
    this.state = state; this.env = env;
    this.peers = new Map(); this.certificate = null;
    this.rate = new Map();
    this.receipts = new Map(); this.receiptBytesTotal = 0;
    this.firstReceiptAt = null;
    // peer -> Map(observed host -> seen epoch seconds). Egress can
    // rotate per request (IPv6 /64 pools, VPN/proxy egress, dual-stack
    // flips): the placeholder sync is signed by the peer key and its
    // cf-connecting-ip is server-observed, so a bound re-announce
    // naming that host is proven to be the peer's own address even
    // when this request egresses from a different network. Without
    // this, stored=false forever and pool stats stay at honest zero
    // for a client that is actually linked.
    this.observedByPeer = new Map();
    // Last sync outcome + fixed-key reason counts, persisted in meta.
    // A linked client reading stored:false was previously
    // indistinguishable from one that never reached the worker.
    this.lastSyncDiag = null;
    this.syncReasonCounts = {};
    this.storage = state?.storage ?? null;
    if (this.storage && state.blockConcurrencyWhile)
      state.blockConcurrencyWhile(async () => {
        await this.load();
        await this.prune(Date.now() / 1000);
        await this.scheduleAlarm();
      });
  }
  async load() {
    if (!this.storage) return;
    const [peers, receipts, observed, meta] = await Promise.all([
      this.storage.list({prefix: "peer:"}),
      this.storage.list({prefix: "receipt:"}),
      this.storage.list({prefix: "observed:"}),
      this.storage.get("meta"),
    ]);
    for (const [key, value] of peers)
      if (value && value.peer === key.slice(5)) this.peers.set(value.peer, value);
    for (const [key, value] of receipts)
      if (value && Number.isFinite(value.received_at))
        this.receipts.set(key.slice(8), value);
    for (const [key, value] of observed)
      if (Array.isArray(value))
        this.observedByPeer.set(key.slice(9),
          new Map(value.filter(e => Array.isArray(e) && e.length === 2)));
    if (meta && typeof meta === "object") {
      this.certificate = meta.certificate ?? null;
      this.receiptBytesTotal = meta.receiptBytesTotal || 0;
      this.firstReceiptAt = meta.firstReceiptAt ?? null;
      this.lastSyncDiag = meta.lastSyncDiag ?? null;
      this.syncReasonCounts = meta.syncReasonCounts || {};
    }
  }
  async persistMeta() {
    if (this.storage) await this.storage.put("meta", {
      certificate: this.certificate,
      receiptBytesTotal: this.receiptBytesTotal,
      firstReceiptAt: this.firstReceiptAt,
      lastSyncDiag: this.lastSyncDiag,
      syncReasonCounts: this.syncReasonCounts});
  }
  async recordSyncDiag(reason, ann, observed, now) {
    this.lastSyncDiag = {
      at: new Date(now * 1000).toISOString().replace(/\.\d+Z$/, "Z"),
      reason,
      ann_epoch: Number.isInteger(ann?.owner_epoch) ? ann.owner_epoch : null,
      cert_epoch: this.certificate?.epoch ?? null,
      ann_host_class: hostClass(ann?.host),
      observed_class: hostClass(observed),
      ann_port: Number.isInteger(ann?.port) ? ann.port : null,
    };
    this.syncReasonCounts[reason] =
      Math.min((this.syncReasonCounts[reason] || 0) + 1, 1e9);
    await this.persistMeta();
  }
  async prune(now) {
    const dead = [];
    for (const [peer, old] of this.peers)
      if (old.expires_at <= now) { this.peers.delete(peer); dead.push(`peer:${peer}`); }
    for (const [k, r] of this.receipts)
      if (now - r.received_at > RECEIPT_WINDOW_SECONDS) {
        this.receipts.delete(k); dead.push(`receipt:${k}`); }
    for (const [peer, hosts] of this.observedByPeer) {
      let changed = false;
      for (const [host, at] of hosts)
        if (now - at > OBSERVED_MEMORY_SECONDS) { hosts.delete(host); changed = true; }
      if (!hosts.size) { this.observedByPeer.delete(peer); dead.push(`observed:${peer}`); }
      else if (changed && this.storage)
        await this.storage.put(`observed:${peer}`, [...hosts]);
    }
    if (dead.length && this.storage) await this.storage.delete(dead);
    return dead.length;
  }
  async scheduleAlarm() {
    if (!this.storage?.setAlarm) return;
    let next = Infinity;
    for (const a of this.peers.values()) next = Math.min(next, a.expires_at);
    for (const r of this.receipts.values())
      next = Math.min(next, r.received_at + RECEIPT_WINDOW_SECONDS + 1);
    for (const hosts of this.observedByPeer.values())
      for (const at of hosts.values())
        next = Math.min(next, at + OBSERVED_MEMORY_SECONDS + 1);
    if (Number.isFinite(next))
      await this.storage.setAlarm(Math.max(next * 1000, Date.now() + 1000));
    else if (this.storage.deleteAlarm) await this.storage.deleteAlarm();
  }
  async alarm() {
    await this.prune(Date.now() / 1000);
    await this.scheduleAlarm();
  }
  async rememberObserved(peer, observed, now) {
    if (isPrivateOrLoopback(observed)) return;
    let hosts = this.observedByPeer.get(peer);
    if (!hosts) {
      if (this.observedByPeer.size >= MAX_OBSERVED_PEERS) {
        await this.prune(now);
        if (this.observedByPeer.size >= MAX_OBSERVED_PEERS) return;
      }
      hosts = new Map(); this.observedByPeer.set(peer, hosts);
    }
    for (const [host, at] of hosts)
      if (now - at > OBSERVED_MEMORY_SECONDS) hosts.delete(host);
    hosts.set(observed, now);
    while (hosts.size > MAX_OBSERVED_HOSTS_PER_PEER)
      hosts.delete(hosts.keys().next().value);
    if (this.storage) await this.storage.put(`observed:${peer}`, [...hosts]);
  }
  recentlyObserved(peer, host, now) {
    const hosts = this.observedByPeer.get(peer);
    if (!hosts) return false;
    for (const [seen, at] of hosts)
      if (now - at <= OBSERVED_MEMORY_SECONDS &&
          sameSourceNetwork(host, seen)) return true;
    return false;
  }
  limited(key, max, nowMs) {
    // Hard bounds: at most MAX_RATE_KEYS keys, each holding at most
    // max+1 timestamps. A flood cannot grow either dimension; when
    // the key table is full of live entries, new keys are limited
    // without being stored.
    let old = (this.rate.get(key) || []).filter(t => nowMs - t < RATE_WINDOW_MS);
    if (old.length > max) { this.rate.set(key, old.slice(-(max + 1))); return true; }
    if (!this.rate.has(key) && this.rate.size >= MAX_RATE_KEYS) {
      for (const [k, v] of this.rate)
        if (!v.some(t => nowMs - t < RATE_WINDOW_MS)) this.rate.delete(k);
      if (this.rate.size >= MAX_RATE_KEYS) return true;
    }
    old.push(nowMs); this.rate.set(key, old);
    return old.length > max;
  }
  async poolStats(now = Date.now() / 1000) {
    if (await this.prune(now)) await this.scheduleAlarm();
    const active = [...this.peers.values()]
      .filter(a => now - (a.seen_at || 0) <= ACTIVE_WINDOW_SECONDS).length;
    let windowBytes = 0; const perPeer = new Map();
    for (const r of this.receipts.values()) {
      windowBytes += r.bytes;
      perPeer.set(r.sender, (perPeer.get(r.sender) || 0) + r.bytes);
    }
    const current = windowBytes * 8 / RECEIPT_WINDOW_SECONDS / 1e6;
    const avg = this.firstReceiptAt && now > this.firstReceiptAt
      ? this.receiptBytesTotal * 8 / (now - this.firstReceiptAt) / 1e6 : 0;
    const flow = active * LIVE_FLOW_MBPS;
    return {
      schema: "gatorrent-pool-stats/1",
      source: "cloudflare-discovery signed announcements + receiver-signed segment receipts",
      generated_at: new Date(now * 1000).toISOString().replace(/\.\d+Z$/, "Z"),
      stale_after_seconds: 120,
      active_clients: active, detected_clients: active,
      pool_peers_known: this.peers.size,
      active_window_seconds: ACTIVE_WINDOW_SECONDS,
      verified_mbps_current: +current.toFixed(6),
      verified_mbps_avg: +avg.toFixed(6),
      peer_rates_mbps: [...perPeer.values()]
        .map(b => +(b * 8 / RECEIPT_WINDOW_SECONDS / 1e6).toFixed(6))
        .sort((a, b) => b - a),
      cap_mbps_per_client: CAP_MBPS_PER_CLIENT,
      aggregate_cap_mbps: active * CAP_MBPS_PER_CLIENT,
      siphon_percent: SIPHON_PERCENT,
      siphon_mbps_current: +(current * SIPHON_PERCENT / 100).toFixed(6),
      verified_bytes_served: this.receiptBytesTotal,
      receipts: this.receipts.size,
      contributional_status: active ? "linked" : "offline",
      pool_flow_mbps: +flow.toFixed(6),
      pool_live_flow_mbps: +flow.toFixed(6),
      client_live_flow_mbps: active ? LIVE_FLOW_MBPS : 0,
      pool_siphon_flow_mbps: +(flow * SIPHON_PERCENT / 100).toFixed(6),
      trust_configured: !!this.env.ROOT_PUBLIC_HEX,
      last_sync_diag: this.lastSyncDiag,
      sync_reason_counts: this.syncReasonCounts,
    };
  }
  async acceptReceipt(request) {
    const length = Number(request.headers.get("content-length") || 0);
    if (length > MAX_RECEIPT_BODY_BYTES) return json({ok: false, error: "body too large"}, 413);
    let body;
    try { body = await request.json(); } catch { return json({ok: false, error: "bad json"}, 400); }
    const items = Array.isArray(body?.receipts) ? body.receipts
      : (body && typeof body === "object" ? [body] : null);
    if (!items || items.length < 1 || items.length > 100 ||
        items.some(i => !exactKeys(i, ["receipt_body", "receipt_signature"]) ||
          typeof i.receipt_body !== "string" || i.receipt_body.length > 2048 ||
          typeof i.receipt_signature !== "string"))
      return json({ok: false, error: "bad request shape"}, 400);
    let storedCount = 0;
    for (const item of items) {
    let r;
    try { r = JSON.parse(item.receipt_body); } catch { continue; }
    const now = Date.now() / 1000, nowMs = Date.now();
    const observed = request.headers.get("cf-connecting-ip") || "";
    if (isIp(observed) && this.limited(`ip:${networkKey(observed)}`, RATE_MAX_PER_IP, nowMs))
      return json({ok: false, error: "rate limited", retry_after_seconds: 60}, 429, {"Retry-After": "60"});
    const ok = exactKeys(r, ["job_id", "chunk_index", "sender", "receiver", "bytes", "nonce", "at"]) &&
      typeof r.job_id === "string" && /^[0-9a-f]{16,128}$/.test(r.job_id) &&
      Number.isInteger(r.chunk_index) && r.chunk_index >= 0 && r.chunk_index < 1e9 &&
      /^[0-9a-f]{64}$/.test(r.sender) && /^[0-9a-f]{64}$/.test(r.receiver) &&
      r.sender !== r.receiver &&
      Number.isInteger(r.bytes) && r.bytes > 0 && r.bytes <= MAX_RECEIPT_BYTES &&
      typeof r.nonce === "string" && /^[0-9a-f]{16,128}$/.test(r.nonce) &&
      Number.isFinite(r.at) && r.at >= now - 3600 && r.at <= now + 300 &&
      /^[0-9a-f]{128}$/.test(item.receipt_signature) &&
      !(this.certificate && (r.sender === this.certificate.owner || r.receiver === this.certificate.owner)) &&
      await verify(r.receiver, item.receipt_signature, item.receipt_body);
    if (!ok) continue;
    const key = `${r.job_id}:${r.chunk_index}:${r.sender}:${r.receiver}`;
    if (this.receipts.has(key)) continue;
    if (this.receipts.size >= MAX_RECEIPTS) break;
    const record = {...r, received_at: now};
    this.receipts.set(key, record);
    if (this.storage) await this.storage.put(`receipt:${key}`, record);
    this.receiptBytesTotal += r.bytes;
    if (!this.firstReceiptAt) this.firstReceiptAt = now;
    storedCount++;
    }
    if (storedCount) { await this.persistMeta(); await this.scheduleAlarm(); }
    return json({ok: true, stored: storedCount > 0, stored_count: storedCount});
  }
  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/health") return json({ok: true, service: "gatorrent-discovery",
      mode: DISCOVERY_MODE, announcement_ttl_seconds: ANNOUNCEMENT_TTL_SECONDS});
    if (url.pathname === "/v1/pool-stats.json" && request.method === "GET")
      return json(await this.poolStats(), 200, {"Access-Control-Allow-Origin": "*",
        "Cache-Control": "public, max-age=15"});
    if (url.pathname === "/v1/receipts" && request.method === "POST")
      return this.acceptReceipt(request);
    if (url.pathname !== "/v1/sync" || request.method !== "POST")
      return json({ok: false, error: "not found"}, 404);
    const length = Number(request.headers.get("content-length") || 0);
    if (length > MAX_BODY_BYTES) return json({ok: false, error: "body too large"}, 413);
    // Stream with a hard cap: never buffer an unbounded body first.
    let text = "";
    if (request.body) {
      const reader = request.body.getReader();
      const decoder = new TextDecoder();
      let total = 0;
      for (;;) {
        const {done, value} = await reader.read();
        if (done) break;
        total += value.byteLength;
        if (total > MAX_BODY_BYTES) {
          await reader.cancel().catch(() => {});
          return json({ok: false, error: "body too large"}, 413);
        }
        text += decoder.decode(value, {stream: true});
      }
      text += decoder.decode();
    }
    let body;
    try { body = JSON.parse(text); } catch { return json({ok: false, error: "bad json"}, 400); }
    if (!exactKeys(body, ["announcement_body", "announcement_signature", "cert_body", "cert_signature"]) ||
        typeof body.announcement_body !== "string" || body.announcement_body.length > 2048 ||
        typeof body.announcement_signature !== "string" || body.announcement_signature.length > 256 ||
        !(body.cert_body === null || (typeof body.cert_body === "string" && body.cert_body.length <= 2048)) ||
        !(body.cert_signature === null || (typeof body.cert_signature === "string" && body.cert_signature.length <= 256)))
      return json({ok: false, error: "bad request shape"}, 400);
    let announcement, ownerCert;
    try {
      announcement = JSON.parse(body.announcement_body);
      ownerCert = body.cert_body === null ? null : JSON.parse(body.cert_body);
    } catch { return json({ok: false, error: "bad signed body"}, 400); }
    body.announcement = announcement; body.owner_cert = ownerCert;
    const observed = request.headers.get("cf-connecting-ip") || "";
    const nowMs = Date.now(), now = nowMs / 1000;
    if (!isIp(observed)) return json({ok: false, error: "observed address unavailable"}, 400);
    const ann = body.announcement;
    if (this.limited(`ip:${networkKey(observed)}`, RATE_MAX_PER_IP, nowMs)) {
      await this.recordSyncDiag("rate_limited_ip", ann, observed, now);
      return json({ok: false, error: "rate limited", retry_after_seconds: 60}, 429, {"Retry-After": "60"});
    }
    if (ann && typeof ann.peer === "string" && /^[0-9a-f]{64}$/.test(ann.peer) &&
        this.limited(`peer:${ann.peer}`, RATE_MAX_PER_PEER, nowMs)) {
      await this.recordSyncDiag("rate_limited_peer", ann, observed, now);
      return json({ok: false, error: "rate limited", retry_after_seconds: 60}, 429, {"Retry-After": "60"});
    }
    if (body.owner_cert !== null) {
      if (!this.env.ROOT_PUBLIC_HEX)
        return json({ok: false, error: "root not configured"}, 503);
      if (!await validCertificate(body.owner_cert, body.cert_signature, body.cert_body, this.env)) {
        await this.recordSyncDiag("bad_owner_certificate", ann, observed, now);
        return json({ok: false, error: "bad owner certificate"}, 401);
      }
      if (!this.certificate || body.owner_cert.epoch > this.certificate.epoch) {
        this.certificate = {...body.owner_cert, signature: body.cert_signature};
        const dead = [];
        for (const [peer, old] of this.peers)
          if (old.owner_epoch < this.certificate.epoch) {
            this.peers.delete(peer); dead.push(`peer:${peer}`); }
        if (dead.length && this.storage) await this.storage.delete(dead);
        await this.persistMeta();
      }
    }
    if (!await validAnnouncement(ann, body.announcement_signature, body.announcement_body, now)) {
      await this.recordSyncDiag("bad_announcement", ann, observed, now);
      return json({ok: false, error: "bad announcement"}, 401);
    }
    if (this.certificate && ann.peer === this.certificate.owner) {
      // Hostile/forged input: Gary never runs Gatorrent as owner,
      // so the offline signing key has no peer runtime, address, or
      // port to announce. Content moves peer-to-peer in the live pool;
      await this.recordSyncDiag("owner_may_not_announce", ann, observed, now);
      return json({ok: false, error: "signing key may not announce"}, 403);
    }
    const allowPrivate = this.env.ALLOW_PRIVATE_PEERS === "1";
    let stored = false;
    let storedReason = "stale_epoch";
    const stale = this.certificate && ann.owner_epoch < this.certificate.epoch;
    // Record this request's server-observed egress under the signed
    // peer key before judging the bound host (see constructor note).
    await this.rememberObserved(ann.peer, observed, now);
    if (!allowPrivate && isPrivateOrLoopback(ann.host)) {
      // Placeholder/local announcement: teach the client its observed
      // public address, store nothing, and let it re-announce bound.
      if (!isPrivateOrLoopback(observed)) {
        stored = false; storedReason = "placeholder_private_host";
      } else {
        await this.recordSyncDiag("private_observed_refused", ann, observed, now);
        return json({ok: false, error: "private announcement refused"}, 400);
      }
    } else if (!allowPrivate && !sameSourceNetwork(ann.host, observed) &&
               !this.recentlyObserved(ann.peer, ann.host, now)) {
      stored = false; storedReason = "host_mismatch";
      // teach observed below; never store third-party host
    } else if (!stale) {
      await this.prune(now);
      if (!this.peers.has(ann.peer) && this.peers.size >= MAX_PEERS)
        return json({ok: false, error: "discovery full", retry_after_seconds: 600}, 503, {"Retry-After": "600"});
      if (!this.peers.has(ann.peer)) {
        const net = networkKey(ann.host);
        let sameNet = 0;
        for (const old of this.peers.values()) if (networkKey(old.host) === net) sameNet++;
        if (sameNet >= MAX_PEERS_PER_NETWORK)
          return json({ok: false, error: "discovery network full", retry_after_seconds: 600}, 503, {"Retry-After": "600"});
      }
      const record = {...ann, signature: body.announcement_signature, seen_at: now};
      this.peers.set(ann.peer, record);
      // Persist before answering stored:true, so eviction right after
      // this response cannot resurrect the honest-zero pool stats.
      if (this.storage) await this.storage.put(`peer:${ann.peer}`, record);
      stored = true; storedReason = "stored";
    }
    await this.recordSyncDiag(storedReason, ann, observed, now);
    await this.prune(now);
    await this.scheduleAlarm();
    let live = [...this.peers.values()].filter(a => a.peer !== ann.peer &&
      !(this.certificate && a.peer === this.certificate.owner));
    if (live.length > MAX_RETURNED) {
      const start = Math.floor(now / RETURN_ROTATION_SECONDS) % live.length;
      live = [...live.slice(start), ...live.slice(0, start)].slice(0, MAX_RETURNED);
    }
    return json({ok: true, stored, stored_reason: storedReason,
      observed: [observed, ann.port],
      owner_cert: this.certificate, announcements: live,
      mode: DISCOVERY_MODE,
      announcement_ttl_seconds: ANNOUNCEMENT_TTL_SECONDS,
      peers_known: this.peers.size});
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health") {
      if (request.method !== "GET" && request.method !== "HEAD")
        return json({ok: false, error: "not found"}, 404);
      return json({ok: true, service: "gatorrent-discovery",
        mode: DISCOVERY_MODE, announcement_ttl_seconds: ANNOUNCEMENT_TTL_SECONDS});
    }
    if (!((url.pathname === "/v1/sync" && request.method === "POST") ||
          (url.pathname === "/v1/receipts" && request.method === "POST") ||
          (url.pathname === "/v1/pool-stats.json" && request.method === "GET")))
      return json({ok: false, error: "not found"}, 404);
    if (!env.DISCOVERY) return json({ok: false, error: "discovery binding missing"}, 503);
    const id = env.DISCOVERY.idFromName("gatorrent-discovery-v1");
    return env.DISCOVERY.get(id).fetch(request);
  }
};
