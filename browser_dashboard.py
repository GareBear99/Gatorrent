#!/usr/bin/env python3
"""Integrated-browser homepage/dashboard on the pool-detected side.

The browser home page used to show a VPS/burnage panel (hash power,
siphon "MW", 11.33% hosting contribution, a gatorrent.com/dashboard
button) for a server that does not exist. There is no central
server and the owner does not run Gatorrent: linked clients'
pooled live connections are the service.
This module renders the homepage from the same direct detection the
live GitHub page uses:

  * Direct (in-app) side: pool_detector.probe_client() ping-verifies
    this client and every known peer. ``client_connected`` is true
    only when this peer is started AND answers its own ping; active
    clients count ping-verified peers only. Rates/credit come from
    signed-receipt verified bytes only. Tiny live-connection
    flow is about 0.111111 Mbps per linked client, of which the
    stream actually taken is the fixed 2% siphon: 0.002222 Mbps
    per linked client (pool total = active clients x 0.002222),
    plus 2% of measured verified transfer rate when transferring.
    Presence feeds egging/siphon within bounded daily tiers even with no
    downloads; download/seeding transfer connections may stack
    only up to 5 Mbps total in aggregate per client (the cap,
    not the take, never per connection); siphon is a fixed 2%.
    Contributional status: stopped / offline / linked (live
    presence alone) / contributing (verified transfer on top).
    Nobody online means nobody detected.
  * Public (detected) side: the page polls the signed heartbeat
    feed the live GitHub page polls and applies the exact page rule
    (fresh <= stale_after_seconds + client_connected + active >= 1
    => Yes; stale/missing/malformed => No / 0, never invented).

No peer ids, addresses or seeds are rendered. The dashboard button
opens the real public page, not gatorrent.com.
"""
from __future__ import annotations

import html as _html
import time

PUBLIC_PAGE_URL = "https://garebear99.github.io/Gatorrent/"
# Heartbeat pool worker retired 2026-12-18 (Gary: never agreed to owner
# heartbeat / KV drain). No public feed: public side reads honest No / 0
# and nothing polls. Direct detection above is the real pool state.
PUBLIC_FEED_URL = ""


def _zero_stats() -> dict:
    return {
        "client_connected": False,
        "self_ping_verified": False,
        "peers_ping_verified": 0,
        "peers_known": 0,
        "active_clients": 0,
        "aggregate_cap_mbps": 0.0,
        "cap_mbps_per_client": 5.0,
        "verified_mbps_current": 0.0,
        "verified_mbps_avg": 0.0,
        "siphon_percent": 2.0,
        "siphon_mbps_current": 0.0,
        "verified_bytes_served": 0,
        "trust_configured": False,
        "owner_epoch": None,
        "eggs": 0.0,
        "dino": 0.0,
        "croc": 0.0,
        "siphon_mb_total": 0.0,
        "contributional_status": "offline",
        "detected_clients": 0,
        "client_live_flow_mbps": 0.0,
        "pool_live_flow_mbps": 0.0,
        "pool_siphon_flow_mbps": 0.0,
        "client_live_siphon_taken_mbps": 0.0,
        "pool_live_siphon_taken_mbps": 0.0,
        "transfer_siphon_taken_mbps": 0.0,
        "egg_queue_queued_eggs": 0.0,
        "egg_queue_departures": 0,
        "egg_queue_receipts": 0,
        "extra_runoff_mbps": 0.0,
        "slots_allocated_mbps": 0.0,
        "last_updated": time.strftime("%H:%M:%S"),
    }


def pool_dashboard_stats(client) -> dict:
    """Direct pool-detected stats for the browser dashboard.

    Honest zeros when there is no pool client or probing fails: a
    dashboard must never invent a connected pool.
    """
    stats = _zero_stats()
    if client is None:
        return stats
    try:
        from pool_detector import probe_client
        probe = probe_client(client)
    except Exception:
        return stats
    for key in stats:
        if key in probe and probe[key] is not None:
            stats[key] = probe[key]
    stats["owner_epoch"] = probe.get("owner_epoch") or None
    try:
        credit = client.credit() or {}
    except Exception:
        credit = {}
    stats["eggs"] = float(credit.get("eggs", 0.0) or 0.0)
    stats["dino"] = float(credit.get("dino_in_platform", credit.get("dino", 0.0)) or 0.0)
    stats["croc"] = float(credit.get("croc_in_platform", credit.get("croc", 0.0)) or 0.0)
    stats["siphon_mb_total"] = float(credit.get("siphon_mb_total", 0.0) or 0.0)
    if credit.get("siphon_percent") is not None:
        stats["siphon_percent"] = float(credit["siphon_percent"])
    try:
        full = client.stats() or {}
    except Exception:
        full = {}
    queue = full.get("egg_queue") or {}
    if isinstance(queue, dict):
        stats["egg_queue_queued_eggs"] = float(queue.get("queued_eggs", 0.0) or 0.0)
        stats["egg_queue_departures"] = int(queue.get("queued_departures", 0) or 0)
        stats["egg_queue_receipts"] = int(queue.get("final_receipts", 0) or 0)
    # Amount actually stream taken, from real pool stats: live
    # siphon per linked client, pool live total, and measured
    # transfer siphon (2% of current verified transfer rate).
    stats["client_live_siphon_taken_mbps"] = float(
        full.get("siphon_flow_mbps", 0.0) or 0.0)
    stats["pool_live_siphon_taken_mbps"] = float(
        full.get("pool_siphon_flow_mbps",
                 stats.get("pool_siphon_flow_mbps", 0.0)) or 0.0)
    stats["transfer_siphon_taken_mbps"] = float(
        full.get("transfer_siphon_flow_mbps",
                 full.get("siphon_mbps_current", 0.0)) or 0.0)
    if not stats["client_live_siphon_taken_mbps"] and stats["active_clients"]:
        stats["client_live_siphon_taken_mbps"] = round(
            stats["pool_live_siphon_taken_mbps"]
            / int(stats["active_clients"]), 6)
    stats["extra_runoff_mbps"] = float(full.get("extra_runoff_mbps", 0.0) or 0.0)
    stats["slots_allocated_mbps"] = float(full.get("slots_allocated_mbps", 0.0) or 0.0)
    stats["last_updated"] = time.strftime("%H:%M:%S")
    return stats


def _card(value, label):
    return (f'<div class="stat-card"><div class="stat-value">{value}</div>'
            f'<div class="stat-label">{label}</div></div>')


def render_browser_home_html(stats: dict, logo_base64: str = "",
                             logs_text: str = "",
                             public_page_url: str = PUBLIC_PAGE_URL,
                             public_feed_url: str = PUBLIC_FEED_URL) -> str:
    """Render gatorrent://home from direct pool detection stats."""
    s = {**_zero_stats(), **(stats or {})}
    connected = bool(s["client_connected"])
    trust = bool(s["trust_configured"])
    if connected and trust:
        direct_verdict = "Yes — this client is linked into the pool (no central server)"
        direct_note = ("Ping-verified just now. One user up runs the pool "
                       "active for itself and eggs from presence; every added "
                       "user pools more tiny live flow (about 0.111111 Mbps "
                       "per linked client, stream actually taken 0.002222 Mbps "
                       "per linked client at the fixed 2% siphon) and transfer "
                       "capacity. The owner "
                       "does not run Gatorrent; no owner connection exists.")
    elif connected:
        direct_verdict = "Detected — connected, no trust config yet"
        direct_note = ("This client answers its own ping, but without the "
                       "shipped trust config it serves nothing yet.")
    else:
        direct_verdict = "No — this client is not detected on the pool"
        direct_note = ("Pool off or not answering its own ping. Nobody "
                       "online means nobody detected; nothing is invented "
                       "to fill this in.")
    epoch = s["owner_epoch"] if s["owner_epoch"] is not None else "—"
    logo_bg = ""
    if logo_base64:
        # Layer the logo OVER the dark gradient. A bare background-image
        # here replaces the gradient layer entirely, leaving a white page
        # with the translucent content card washed grey (Gary's screenshot
        # 2026-12-12) -- the gradient must be repeated as the last layer.
        logo_bg = (f"background-image: url('{logo_base64}'), "
                       "linear-gradient(135deg, #14081f 0%, #1a0b2e 55%, #0d1526 100%);"
                       "background-repeat: no-repeat, no-repeat;"
                       "background-position: center center, center center;"
                       "background-size: 200px auto, cover;"
                       "background-attachment: fixed, fixed;")
    logs_html = _html.escape(logs_text or "")
    # Amount actually stream taken (Gary 2026-12-12: stating the
    # per-linked-client flow alone does not state the take).
    _active = int(s.get("active_clients", 0) or 0)
    _pool_taken = float(s.get("pool_live_siphon_taken_mbps", 0.0) or 0.0)
    if not _pool_taken:
        _pool_taken = float(s.get("pool_siphon_flow_mbps", 0.0) or 0.0)
    if not _pool_taken and _active:
        _pool_taken = round(float(s.get("pool_live_flow_mbps", 0.0) or 0.0)
                            * float(s["siphon_percent"]) / 100.0, 6)
    _client_taken = float(s.get("client_live_siphon_taken_mbps", 0.0) or 0.0)
    if not _client_taken and _active:
        _client_taken = round(_pool_taken / _active, 6)
    _transfer_taken = float(s.get("transfer_siphon_taken_mbps", 0.0) or 0.0)
    if not _transfer_taken:
        _transfer_taken = float(s.get("siphon_mbps_current", 0.0) or 0.0)
    cards = "".join([
        _card("Yes" if connected else "No", "🔌 Client connected (direct)"),
        _card(int(s["active_clients"]), "👥 Active clients (ping-verified)"),
        _card(str(s.get("contributional_status") or "offline"),
              "🔗 Contributional status"),
        _card(f"{float(s.get('pool_live_flow_mbps', 0.0)):.6f} Mbps",
              "🌐 Pooled tiny live flow (0.111111/client)"),
        _card(f"{_client_taken:.6f} Mbps",
              "💧 Stream taken per linked client (2% of 0.111111 live flow)"),
        _card(f"{_pool_taken:.6f} Mbps",
              "💧 Pool stream taken total (live, all linked clients)"),
        _card(f"{float(s['aggregate_cap_mbps']):.1f} Mbps",
              "🧢 Pool transfer cap total (clients × 5 aggregate)"),
        _card(f"{float(s['verified_mbps_current']):.2f} Mbps",
              "✅ Verified rate now"),
        _card(f"{float(s['verified_mbps_avg']):.2f} Mbps",
              "📈 Verified rate avg"),
        _card(f"{float(s['siphon_percent']):.1f}%",
              "🌊 Siphon of verified"),
        _card(f"{_transfer_taken:.6f} Mbps",
              "💧 Transfer stream taken now (measured, 2% of verified rate)"),
        _card(f"{int(s['verified_bytes_served']):,} B",
              "📦 Verified bytes served"),
        _card("Yes" if trust else "No", f"🔐 Trust configured (epoch {epoch})"),
        _card(f"{float(s['eggs']):.4f}", "🥚 Eggs (in-platform)"),
        _card(f"{float(s['dino']):.6f}", "🦕 DINO credit (in-platform)"),
        _card(f"{float(s['croc']):.6f}", "🐊 CROC credit (in-platform)"),
        _card(f"{float(s.get('egg_queue_queued_eggs', 0.0)):.4f} eggs / {int(s.get('egg_queue_departures', 0))} departures / {int(s.get('egg_queue_receipts', 0))} receipts",
              "🥚 Egg queue (departures → hatch → final receipt)"),
        _card(f"{float(s.get('extra_runoff_mbps', 0.0)):.4f} Mbps",
              "🌊 Extra pooled runoff (spare aggregate capacity)"),
        _card(f"{float(s.get('slots_allocated_mbps', 0.0)):.4f} Mbps",
              "🎟️ Slots allocated against runoff (not sold)"),
    ])
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Gatorrent Browser - Home</title>
<style>
  html, body {{ margin: 0; padding: 0; background-color: #14081f; }}
  body {{ font-family: Arial, sans-serif; text-align: center;
    min-height: 100vh; color: #f2ecff; box-sizing: border-box;
    background-color: #14081f;
    background-image: linear-gradient(135deg, #14081f 0%, #1a0b2e 55%, #0d1526 100%);
    {logo_bg} }}
  .content {{ position: relative; z-index: 1; background: rgba(10,4,20,0.72);
    border-radius: 0; padding: 28px clamp(14px, 4vw, 40px) 36px;
    margin: 0; max-width: none; width: 100%; min-height: 100vh;
    box-sizing: border-box; border: none; box-shadow: none; }}
  h1 {{ color: #c084fc; font-size: clamp(1.6em, 5vw, 2.5em);
    margin: 0 0 14px; text-shadow: 2px 2px 4px rgba(0,0,0,0.6);
    overflow-wrap: break-word; }}
  h3 {{ overflow-wrap: break-word; }}
  p {{ color: #ddd3f5; font-size: 1.05em; line-height: 1.6; margin: 10px 0;
    overflow-wrap: break-word; }}
  .welcome {{ color: #ffaa00; font-weight: bold; }}
  .panel {{ background: rgba(88,28,135,0.22);
    border: 1px solid rgba(168,85,247,0.45); border-radius: 15px;
    padding: 20px clamp(12px, 3vw, 20px); margin: 20px auto;
    max-width: 980px; box-sizing: border-box; }}
  .stats-grid {{ display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr));
    gap: 12px; margin: 20px 0; width: 100%; box-sizing: border-box; }}
  .stat-card {{ background: rgba(88,28,135,0.30);
    border: 1px solid rgba(168,85,247,0.5); border-radius: 10px;
    padding: 14px 10px; text-align: center; width: 100%;
    box-sizing: border-box; min-width: 0; }}
  .stat-value {{ font-size: clamp(1.05em, 3.4vw, 1.5em); font-weight: bold;
    color: #ff8a50; margin-bottom: 5px; overflow-wrap: anywhere; }}
  .stat-label {{ font-size: 0.88em; color: #e6def8; overflow-wrap: break-word; }}
  .quick-links {{ margin: 30px auto 20px; display: flex;
    justify-content: center; flex-wrap: wrap; gap: 12px; max-width: 560px; }}
  .quick-link {{ background: rgba(88,28,135,0.35); border: 1px solid #a855f7;
    border-radius: 10px; padding: 12px 18px; text-decoration: none;
    color: #ffffff; font-weight: 500; }}
  .instructions {{ margin: 30px auto 0; max-width: 980px; padding-top: 20px;
    border-top: 1px solid rgba(168,85,247,0.4); font-size: 0.9em; }}
  @media (max-width: 520px) {{
    .content {{ padding-top: 20px; }}
    .panel {{ padding: 16px 10px; }}
    .stats-grid {{ grid-template-columns: repeat(auto-fit, minmax(min(128px, 100%), 1fr)); gap: 9px; }}
  }}
</style>
</head>
<body>
<div class="content">
  <h1>🐊 Welcome to Gatorrent</h1>
  <p class="welcome">Your integrated browser is ready!</p>

  <div class="panel">
    <h3 style="color:#c084fc; margin-bottom:10px;">📡 Linked Pool — Direct Detection (no central server)</h3>
    <p style="color:#ffaa00; font-weight:bold;">{direct_verdict}</p>
    <p style="font-size:0.9em;">{direct_note}</p>
    <p style="font-size:0.9em;">Pool statistics at page load • Checked: {s['last_updated']}
      • Peers ping-verified: {int(s['peers_ping_verified'])}/{int(s['peers_known'])} known
      • Per-client aggregate transfer cap: {float(s['cap_mbps_per_client']):.0f} Mbps total across stacked download/seeding connections (cap, not take, never per connection)</p>
    <div class="stats-grid">{cards}</div>
    <p style="font-size:0.85em; opacity:0.85;">Siphon is a fixed {float(s['siphon_percent']):.1f}%:
      the stream actually taken from live presence is 0.002222 Mbps per linked
      client (2% of the 0.111111 Mbps live flow), {_pool_taken:.6f} Mbps pool
      total right now, plus 2% of measured verified transfer
      ({_transfer_taken:.6f} Mbps right now). Live presence itself feeds egging/siphon within bounded daily tiers even
      with no downloads, and verified download/seeding bytes add more. Feeding
      the pool is inherent while using Gatorrent — there is no separate seeding
      opt-in; Settings can lower the cap or stop feeding and unlink. First
      contact uses a minimal bootstrap (discovery phone book + static seed
      bundle) that sees your address, holds no content, accounts, or credit,
      and is not the service. Credit above is in-platform until earned amounts
      validate.</p>
  </div>

  <div class="panel">
    <h3 style="color:#c084fc; margin-bottom:10px;">🌐 Public Page Detection</h3>
    <p style="font-size:0.95em;">Client connected on the pool (public feed):
      <strong id="publicConnected">checking…</strong></p>
    <p style="font-size:0.9em;">Active clients: <span id="publicActive">—</span>
      • Pool transfer cap total: <span id="publicCap">—</span>
      • Feed age: <span id="publicAge">—</span></p>
    <p style="font-size:0.85em; opacity:0.85;">No owner heartbeat feed exists. Public detection reads No / 0 until
      pool clients themselves supply public stats; direct detection above is real.</p>
  </div>

  <div style="margin:30px auto; text-align:center; max-width:450px;">
    <button onclick="window.location.href='{public_page_url}'" style="
      background: linear-gradient(135deg, #6a0dad 0%, #8a2be2 50%, #9932cc 100%);
      border: 2px solid #4b0082; border-radius: 12px; color: white;
      font-size: 18px; font-weight: bold; padding: 15px 30px; cursor: pointer;
      width: 100%;">📈 GATORRENT DASHBOARD</button>
  </div>

  <div class="quick-links">
    <a href="https://www.google.com" class="quick-link">🔍 Google</a>
    <a href="https://www.youtube.com" class="quick-link">📺 YouTube</a>
    <a href="https://www.imdb.com" class="quick-link">🎬 IMDb</a>
    <a href="https://www2.thepiratebay3.to" class="quick-link">☠️ Pirate Bay</a>
  </div>

  <div style="margin:20px 0;">
    <button onclick="toggleLogs()" style="
      background: linear-gradient(135deg, #ff6b35 0%, #f7931e 50%, #ffaa00 100%);
      border: 2px solid #ff4500; border-radius: 8px; color: white;
      font-size: 14px; font-weight: bold; padding: 10px 20px; cursor: pointer;">
      📄 VIEW LOGS</button>
  </div>

  <div class="instructions">
    <p><strong>Quick Start:</strong></p>
    <p>• Use the search buttons on the left panel for instant access</p>
    <p>• Enter any URL in the address bar</p>
    <p>• Click the home button to return here and re-check pool detection</p>
    <p>• Downloads start automatically when you add them</p>
  </div>
</div>

<div id="logsOverlay" style="display:none; position:fixed; right:12px; bottom:12px;
  width:min(520px, calc(100vw - 24px)); height:min(340px, calc(100vh - 24px)); background:rgba(0,0,0,0.85);
  border:1px solid rgba(255,165,0,0.5); border-radius:10px; z-index:9999;
  overflow:hidden; text-align:left;">
  <div style="display:flex; align-items:center; justify-content:space-between;
    padding:10px 12px; background:rgba(255,165,0,0.15);">
    <div style="color:#ffaa00; font-weight:bold;">📄 Session Logs (last 200 lines)</div>
    <button onclick="toggleLogs()" style="background:transparent;
      border:1px solid rgba(255,255,255,0.2); color:#fff; border-radius:4px;
      padding:4px 8px; cursor:pointer;">✖</button>
  </div>
  <pre style="margin:0; padding:12px; color:#eaeaea; font-size:12px;
    height:calc(100% - 44px); overflow:auto; white-space:pre-wrap;">{logs_html}</pre>
</div>

<script>
function toggleLogs() {{
  var el = document.getElementById('logsOverlay');
  if (!el) return;
  el.style.display = (window.getComputedStyle(el).display === 'none')
    ? 'block' : 'none';
}}
// Public detected side: exact live-page rule. Fresh signed heartbeat +
// client_connected + active >= 1 => Yes; anything else => No / 0.
// Bounds: conditional request (ETag/304 = no body), 64 KB response
// cap, 10 s abort, success poll 60 s, failure backoff 60 s doubling
// to a 15 min cap, hidden tab never fetches, one fetch in flight.
var feedEtag = null, feedFailures = 0, feedTimer = null, feedInFlight = false;
function scheduleFeedPoll(ms) {{
  if (feedTimer) clearTimeout(feedTimer);
  feedTimer = setTimeout(refreshPublicDetection, ms);
}}
function feedBackoffMs() {{
  return Math.min(900000, 60000 * Math.pow(2, Math.min(feedFailures, 4)));
}}
function renderFeed(feed) {{
  var generated = Date.parse(feed.generated_at || '');
  var age = isNaN(generated) ? Infinity : (Date.now() - generated) / 1000;
  var staleAfter = Math.min(Number(feed.stale_after_seconds) || 120, 120);
  var fresh = age >= 0 && age <= staleAfter;
  var active = fresh ? (Number(feed.active_clients) || 0) : 0;
  var connected = !!(fresh && feed.client_connected && active >= 1);
  document.getElementById('publicConnected').textContent =
    connected ? 'Yes' : 'No';
  document.getElementById('publicActive').textContent = active;
  document.getElementById('publicCap').textContent = fresh
    ? ((Number(feed.aggregate_cap_mbps) || 0).toFixed(1) + ' Mbps pool transfer cap total (5/client aggregate)')
    : '0.0 Mbps';
  document.getElementById('publicAge').textContent = isFinite(age)
    ? Math.round(age) + 's' : 'no feed';
}}
function refreshPublicDetection() {{
  if (!'{public_feed_url}') {{ document.getElementById('publicConnected').textContent='No'; document.getElementById('publicActive').textContent='0'; document.getElementById('publicCap').textContent='0.0 Mbps'; document.getElementById('publicAge').textContent='no feed'; return; }}
  if (document.hidden || feedInFlight) {{ scheduleFeedPoll(60000); return; }}
  feedInFlight = true;
  var headers = {{}};
  if (feedEtag) headers['If-None-Match'] = feedEtag;
  var controller = (typeof AbortController !== 'undefined')
    ? new AbortController() : null;
  var abortTimer = controller
    ? setTimeout(function() {{ controller.abort(); }}, 10000) : null;
  fetch('{public_feed_url}', {{cache: 'no-store', headers: headers,
      signal: controller ? controller.signal : undefined}})
    .then(function(r) {{
      if (r.status === 304) return null;  // unchanged: keep last render
      if (!r.ok) throw new Error(r.status);
      var etag = r.headers.get('ETag');
      if (etag && etag.length <= 256) feedEtag = etag;
      return r.text().then(function(text) {{
        if (text.length > 65536) throw new Error('feed too large');
        return JSON.parse(text);
      }});
    }})
    .then(function(feed) {{
      feedFailures = 0;
      if (feed) renderFeed(feed);
      scheduleFeedPoll(60000);
    }})
    .catch(function() {{
      feedFailures = Math.min(feedFailures + 1, 32);
      document.getElementById('publicConnected').textContent = 'No';
      document.getElementById('publicActive').textContent = '0';
      document.getElementById('publicCap').textContent = '0.0 Mbps';
      document.getElementById('publicAge').textContent = 'no feed';
      scheduleFeedPoll(feedBackoffMs());
    }})
    .then(function() {{
      feedInFlight = false;
      if (abortTimer) clearTimeout(abortTimer);
    }});
}}
refreshPublicDetection();
document.addEventListener('visibilitychange', function() {{ if (!document.hidden) refreshPublicDetection(); }});
</script>
</body>
</html>"""
