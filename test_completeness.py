#!/usr/bin/env python3
"""Completeness-pass regressions (2026-12-12): no fictional state.

Every check guards a surface that previously presented invented
balances, sizes, nodes, bonuses, prices, or purchases as real.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

passed = failed = 0


def check(name, cond):
    global passed, failed
    if cond:
        passed += 1
        print(f"PASS {name}")
    else:
        failed += 1
        print(f"FAIL {name}")


def src(name):
    with open(os.path.join(HERE, name), encoding="utf-8", errors="ignore") as f:
        return f.read()


main = src("Main.py")
check("no mock DINO balance", "dino_balance = 50.0" not in main)
check("no dummy download sizes", "200 * 1024 * 1024" not in main
      and "500 * 1024 * 1024  # 500MB default" not in main
      and "100 * 1024 * 1024  # 100MB default" not in main)
check("no payout TODO placeholder", "TODO: Implement actual blockchain payout" not in main)
check("no placeholder donation defaults", "YOUR_PAYPAL_LINK_HERE" not in main
      and "YOUR_{coin}_WALLET_ADDRESS_HERE" not in main)
check("premium/wallet not promised soon", "Premium upgrade coming soon" not in main
      and "Coming soon in the next update" not in main)

tutorial = src("gatorrent_tutorial.py")
check("tutorial advertises no premium price", "$1 / $2" not in tutorial)

from integrated_egging_node_system import IntegratedEggingNodeSystem
check("node list is truthfully empty",
      IntegratedEggingNodeSystem.__new__(IntegratedEggingNodeSystem).get_available_nodes() == [])

from node_connect_system import NodeConnectSystem
import tempfile
with tempfile.TemporaryDirectory() as td:
    ncs = NodeConnectSystem.__new__(NodeConnectSystem)
    ncs.config_file = os.path.join(td, "node.json")
    ncs.config = {}
    ncs.active_connections = {}
    ncs.base_luck_bonus = 0.0
    result = ncs.connect_to_node("node.example.com", 8080)
    check("simulated node connection grants nothing",
          result["success"] is False and result["luck_bonus"] == 0.0
          and ncs.active_connections == {}
          and not os.path.exists(ncs.config_file))

from gat_egging_system import GATCoinSystem
coin = GATCoinSystem()
check("canonical supplies", coin.total_supply == 10_500_000
      and coin.dino_total_supply == 2_100_000)
check("no invented market price", coin.exchange_rate_usd == 0.0
      and coin.dino_exchange_rate_usd == 0.0
      and coin.target_market_cap == 0.0
      and coin.governance_staking_apr == 0.0)

from premium_system import PremiumSystem
with tempfile.TemporaryDirectory() as td:
    ps = PremiumSystem(config_file=os.path.join(td, "premium.json"))
    result = ps.subscribe_monthly("premium", "demo")
    check("demo premium purchase cannot succeed",
          result["success"] is False and ps.active_tier == "free")

for name in ("setup.py", "run.bat", "run.sh", ".gitignore", "CHANGELOG.md"):
    check(f"{name} exists", os.path.exists(os.path.join(HERE, name)))

req = src("requirements.txt")
check("PyQtWebEngine required", "PyQtWebEngine" in req)
check("unused heavy deps removed", all(
    pkg not in req for pkg in ("selenium", "paramiko", "matplotlib")))

readme = src("README.md")
check("README setup path exists", "setup.py" in readme and "run.bat" in readme)
check("README windows honesty", "no tested" in readme and "Windows binary" in readme)

import version
check("build date current", version.BUILD_DATE == "2026-12-12")

# --- second wave: downloads/browser/tutorial/settings guards ---
check("media folder branch before torrent clear",
      "is_folder" in main and "target.resume()" in main)
check("clear containment", "Refusing cleanup outside download path" in main)
check("duplicate and cap guard", "_download_add_blocked" in main
      and "MAX_TOTAL" in main)
check("magnet hash validation", "xt=urn:btih:" in main)
check("wav only this run files", "_run_started_at" in main)
check("wav per-download preserved", "setdefault(\"convert_to_wav\"" in main)
check("no dead run-at-startup checkbox", "QCheckBox(\"Run at startup\")" not in main)
check("pool settings wired", "pool_feeding_enabled" in main and "pool_cap_spin" in main)
check("search terms encoded", main.count("quote_plus(search_term)") >= 4)
check("address bar home/search", "gatorrent://home" in main
      and "quote_plus(url)" in main)
check("browser load state", "_on_browser_load_finished" in main)
check("no fabricated network health", "<100ms" not in main
      and "Node-Alpha" not in main)
check("native player shown", "use_native_player', False" in main)
check("updater cfg copy off GUI thread", "_updater_bookkeeping" in main)
check("coach not consumed unseen", "mark is None" in main)
tut = src("gatorrent_tutorial.py")
check("tutorial direction-aware", "direction=-1" in tut)
check("tutorial siphon truth", "2.0% of verified served bytes" in tut)
check("coach invisible returns None", "return False" in tut)
dash = src("browser_dashboard.py")
check("dashboard quick start truth", "search buttons above" not in dash)


print(f"test_completeness: {passed}/{passed + failed} PASS")
raise SystemExit(1 if failed else 0)
