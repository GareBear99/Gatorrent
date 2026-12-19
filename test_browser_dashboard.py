"""Tests: browser homepage/dashboard on the server-detected side."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from browser_dashboard import (PUBLIC_FEED_URL, PUBLIC_PAGE_URL,
                               pool_dashboard_stats,
                               render_browser_home_html)
from pool_client import PoolClient

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {name}")
    else:
        failed += 1
        print(f"FAIL {name}")


# No client: honest zeros, never invented connected server.
zero = pool_dashboard_stats(None)
check("no client = not connected, active 0",
      not zero["client_connected"] and zero["active_clients"] == 0)
html_zero = render_browser_home_html(zero, logs_text="<script>x</script>")
check("zero page says No, logs escaped",
      "No — this client is not detected" in html_zero
      and "<script>x</script>" not in html_zero
      and "&lt;script&gt;" in html_zero)

with tempfile.TemporaryDirectory() as td:
    client = PoolClient({}, data_dir=os.path.join(td, "a")).start()
    try:
        stats = pool_dashboard_stats(client)
        check("one user direct-detected connected, active 1 cap 5",
              stats["client_connected"] and stats["self_ping_verified"]
              and stats["active_clients"] == 1
              and stats["aggregate_cap_mbps"] == 5.0)
        check("siphon 2% and egging credit fields present",
              stats["siphon_percent"] == 2.0
              and "eggs" in stats and "dino" in stats and "croc" in stats)
        page = render_browser_home_html(stats, logs_text="hello")
        check("page shows direct + public detected sides",
              "Linked Pool — Direct Detection (no central server)" in page
              and "0.111111" in page
              and "Contributional status" in page
              and "no separate seeding" in page
              and "pool server" not in page.lower()
              and "Public Page Detection" in page
              and "publicConnected" in page)
        check("no heartbeat feed poll, honest No/0 public side",
              PUBLIC_FEED_URL == "" and "garebear-gatorrent-pool" not in page
              and "no feed" in page and "No owner heartbeat feed exists" in page)
        check("dashboard button opens live GitHub page",
              PUBLIC_PAGE_URL in page
              and "https://garebear99.github.io/Gatorrent/" in page)
        check("no VPS/burnage/gatorrent.com fiction on homepage",
              "gatorrent.com" not in page and "burnage" not in page.lower()
              and "TH/s" not in page and "11.33" not in page)
        check("cap labelled cap not take, fixed 2% siphon, presence egging",
              "cap, not take, never per connection" in page
              and "Siphon is a fixed" in page
              and "presence itself feeds egging/siphon" in page)
        check("amount actually stream taken shown per client + pool + measured",
              stats["client_live_siphon_taken_mbps"] == 0.002222
              and stats["pool_live_siphon_taken_mbps"] == 0.002222
              and stats["transfer_siphon_taken_mbps"] == 0.0
              and "Stream taken per linked client (2% of 0.111111 live flow)" in page
              and "Pool stream taken total (live, all linked clients)" in page
              and "Transfer stream taken now (measured, 2% of verified rate)" in page
              and page.count("0.002222") >= 3)
        check("egg queue runoff slots rendered in GUI surface",
              "Egg queue (departures" in page
              and "Extra pooled runoff" in page
              and "Slots allocated against runoff (not sold)" in page
              and stats["extra_runoff_mbps"] > 0
              and stats["slots_allocated_mbps"] == 0)
        check("no peer id/address leaks",
              str(client.address[1]) not in page
              and client.peer.identity.id not in page)
    finally:
        client.stop()
    down = pool_dashboard_stats(client)
    check("stopped client dashboard reads not connected / 0",
          not down["client_connected"] and down["active_clients"] == 0)

# Main wiring: homepage + dashboard button use detected side.
main_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "Main.py")).read()
check("Main homepage uses browser_dashboard direct stats",
      "pool_dashboard_stats(getattr(self, 'pool_client', None))" in main_src
      and "render_browser_home_html" in main_src)
check("Main dashboard opens live page, no gatorrent.com/dashboard",
      "dashboard_url = DASHBOARD_URL" in main_src
      and "gatorrent.com/dashboard" not in main_src)
check("dead VPS stats panel function removed",
      "get_vps_server_stats" not in main_src)

# Blank browser pane (Gary 2026-12-18 Mac screenshot: uniform pane,
# empty URL bar): Chromium flags must be set before Qt imports and
# must never disable both rasterizers; home must never fail silently.
_flag_code = "\n".join(
    line for line in main_src.splitlines()
    if not line.strip().startswith("#")
    and ("QTWEBENGINE_CHROMIUM_FLAGS" in line
         or "--disable" in line or "--enable" in line))
check("no contradictory Chromium rasterizer flags in code",
      "--disable-software-rasterizer" not in _flag_code
      and "--disable-gpu" not in _flag_code
      and "VizDisplayCompositor" not in _flag_code)
check("Chromium flags set before Qt/WebEngine imports",
      main_src.index("QTWEBENGINE_CHROMIUM_FLAGS")
      < main_src.index("from PyQt5 import"))
check("browser home failure is visible, retry bounded once",
      "_browser_home_pending" in main_src
      and "_browser_home_retried" in main_src
      and "Pool dashboard failed to render; press Home to retry." in main_src
      and "setBackgroundColor" in main_src)

# Dark edge-to-edge home (Gary 2026-12-12 white/grey screenshot):
# logo layer must not replace the gradient; no white page margins.
logo_page = render_browser_home_html(zero, logo_base64="data:image/png;base64,AAAA")
check("logo layered over dark gradient, never bare background-image",
      "background-image: url('data:image/png;base64,AAAA'), " in logo_page
      and "linear-gradient(135deg, #14081f" in logo_page
      and "background-color: #14081f" in logo_page)
check("content fills pane edge to edge, responsive cards",
      "margin: 0; max-width: none; width: 100%; min-height: 100vh" in logo_page
      and "minmax(min(150px, 100%), 1fr)" in logo_page
      and "padding: 50px 20px" not in logo_page)
tut_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "gatorrent_tutorial.py")).read()
check("coach mark below Add row, not over browser heading",
      "y = rect.bottom() + 12" in tut_src
      and "rect.width() > avail.width() * 0.4" in tut_src)

# Two linked clients: pool taken doubles, per-client stays; measured
# transfer taken comes from real stats fields, never invented.
two = dict(zero, client_connected=True, trust_configured=True,
           active_clients=2, pool_live_flow_mbps=0.222222,
           pool_siphon_flow_mbps=0.004444, verified_mbps_current=1.0,
           siphon_mbps_current=0.02)
page_two = render_browser_home_html(two)
check("two clients pool taken 0.004444, per-client 0.002222, transfer 0.020000",
      "0.004444 Mbps" in page_two and "0.002222 Mbps" in page_two
      and "0.020000 Mbps" in page_two)
check("zero clients stream taken reads 0.000000, not invented",
      "0.000000 Mbps" in html_zero and "0.002222 Mbps" in html_zero)
check("browser feed conditional + backoff + size cap",
      "If-None-Match" in html_zero and "r.status === 304" in html_zero
      and "feedBackoffMs" in html_zero and "65536" in html_zero
      and "AbortController" in html_zero
      and "setInterval(refreshPublicDetection" not in html_zero)

print(f"\n{passed} passed, {failed} failed")
raise SystemExit(1 if failed else 0)
