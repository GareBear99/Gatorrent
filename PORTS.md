# Gatorrent — Ports

> Status (2026-12-02 refactor, phase 6): the ownership map. One owner per
> port; nothing else binds.

## Live ports

| Port | Owner | Started by | Serves |
|---|---|---|---|
| **5000** | `enhanced_pobw_clean_system.py` (POBW Flask server) | `Main.py` via `pobw_consensus_integration` | GET-only dashboards: `/`, `/api/network_stats`, `/api/eggs_status`, `/api/online_clients`, `/api/consensus_board`. Cannot receive anything — no connect/contribute/vote endpoint exists. |
| **6881** | libtorrent session (`TorrentWorker`) | `Main.py` | BitTorrent listen port. |
| **8080** | **nobody** | — | Nothing serves `:8080` in the normal launch. The VPS client heartbeats it every 30 s and the server-egging system fetches sparkles/luck from it; with no server present both fail. Per Gary decision D1(b) the heartbeat is **silenced** (one log line at startup, no heartbeat thread) and the sparkles fetch logs its first failure once, then stays silent. The only server that ever implemented the client's `:8080` endpoints (`vps_website_server.py`) is quarantined in `archive/` — reviving it is decision D1(a), not taken. |

## Ports referenced but not bound

| Port | Referenced by | Note |
|---|---|---|
| 8080 | `client_vps_integration.py`, `enhanced_server_egging_system.py`, `Main.py` (`/api/consensus_board_update`, `/api/power_contribution`, `/api/stats`), `node_connect_system.py`, `bandwidth_contribution.py` | Client-side references to a server that is not started. All fail silently (log-once) or on demand only. |
| 5000 | `pobw_consensus_integration.py` (passes `server_port` through), `Main.py` | Not a second owner — the integration constructs the one clean POBW system. |
| 8545 | `GAT_Coin/blockchain_integration.py` | Blockchain RPC, mock only. No live chain. |
| 9876 / 9877 | archived consensus code | Dead (in `archive/`). |
| 8081–8086, 5001, 8881–8884 | archived servers/launchers | Dead (in `archive/`). |

## Rules

- Exactly one owner per port. A new server must claim an unused port and
  be listed here.
- Never heartbeat a port without first probing reachability (see
  `VPSClientIntegration._probe_vps_server`, D1b).
- The app must start and run with no server on `:8080` — that is the
  shipped configuration.
