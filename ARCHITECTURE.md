# Gatorrent — Architecture

> Status (2026-12-02 refactor, phases 0–8): this is the map of the **shipped**
> tree (`gatorrent-clean/`, 33 `.py` files). Dead code lives in `archive/`
> (see `archive/MANIFEST.md`). Older docs in this tree are historical
> implementation notes — where they disagree with this file, this file wins.
> The full study is `gatorrent-study-and-refactor-plan-2026-12-02.md` and the
> handover is `gatorrent-refactor-report-2026-12-02.md` (both in
> `~/workspace/gatorrent-review/`).

## What runs

```
./run.sh [--no-terms]            # the single supported launch path
  → venv/bin/python Main.py [--no-terms]
    → GatorrentApp()             # Main.py, ~21k lines, 9 classes
    → POBW Flask server :5000    # enhanced_pobw_clean_system.py
    → app.exec_()
```

`Main.py` classes: `CustomBrowserView`, `VideoPlayerWindow`, `MediaWorker`
(QThread, yt-dlp subprocesses), `TorrentWorker` (QThread, libtorrent, 1 s
poll), `URLDialog`, `SettingsDialog`, `TrashDialog`, `GatorrentApp`,
`DownloadItem`. Workers report progress via queued `pyqtSignal`s and the
per-torrent triple buffers (`gatorrent_common.TripleBuffer`); worker →
subsystem calls go through the serialised egging command queue
(`consume_gat` / `enqueue_egging_command` in `Main.py`, R4) or the bounded
queues in `gatorrent_common.BoundedQueue`. Workers stop cooperatively
(flag + `wait()`); `QThread.terminate()`/`kill()` are gone.

## Live modules (what Main.py actually imports)

Torrent: `format_utils`, `download_speed_manager`, `torrent_state_manager`,
`version`. Egging/siphon/POBW: `integrated_egging_node_system`,
`egging_siphon_system`, `luck_sparkles_system`,
`enhanced_server_egging_system`, `egg_discovery_system`,
`gat_egging_system` (dialog use), `pobw_consensus_integration` (+ the live
POBW pair `enhanced_pobw_clean_system`), `client_key_egg_tracking`,
`dual_purpose_vps_siphoning`, `website_client_linking`,
`client_vps_integration`, `node_connect_system`, `node_connect_dialog`,
`premium_system`, `premium_dialog`, `bandwidth_contribution`,
`dino_croc_economics`. Wallet: `GAT_Coin/integrated_wallet_app`,
`GAT_Coin/blockchain_integration`. UI: `startup_splash`, `terms_dialog`,
`test_logger`. Shared: `gatorrent_common` (constants + bounded queue +
triple buffer).

## Data flow

- **Torrent:** add magnet/file/URL → `cfg["downloads"]` → `DownloadItem`
  → `TorrentWorker` (max 5 active) → 1 s libtorrent poll → progress
  signal + triple buffer → row UI. State: `torrent_state_manager` →
  `torrent_states/torrents.json` via a single-writer coalescing queue,
  atomic tmp+rename.
- **Media (yt-dlp):** same shape via `MediaWorker` + yt-dlp CLI
  subprocesses; per-stdout-line progress parsing → signal → row UI.
- **Egging/siphon/POBW:** constructed in `GatorrentApp.__init__`; the
  POBW integration loop (2 s) publishes balance snapshots; the server
  egging system fetches sparkles/luck on a background thread (S5) and
  publishes snapshots — no sync HTTP on the UI thread.
- **Servers:** the only server the app starts is the POBW Flask server
  on `:5000` (GET-only dashboards). Nothing serves `:8080`; the VPS
  client heartbeat is silenced to one startup log line (D1b) — see
  `PORTS.md`.

## State on disk

One home: `~/.eerie_torrenter/` (config, logs, data, POBW partitions).
Per-client POBW partitions live under
`~/.eerie_torrenter/pobw_consensus_storage/clean_partition_<id>/`
(`clean_storage.dat`, 250 MB pre-allocated by a background writer, +
`clean_client_data.db` with `token_balances`). Secret JSON
(recovery phrases, client keys, wallet configs) is written atomically
with mode `0600` (`gatorrent_common.save_secret_json`).

## Economy figures (reconciled)

Two different quantities that docs used to conflate:

- **11.33%** — the VPS slice of the reward split `78% / 11.33% / 10.67%`
  (`gatorrent_common.REWARD_SPLIT`).
- **0.00178%** — the base per-client contribution pull rate
  (`gatorrent_common.CONTRIBUTION_RATE`).

Other live constants: 2% max siphon per client, 2 eggs per MB/s,
1.5× validator multiplier, 38% green-egg chance / staking APY. All live
in `gatorrent_common.py`; the docs' other figures (15/8 vs 10/5 vs
50/25/5 reward scales, staking APY 5% vs 38%) are unresolved historical
disagreements — see the refactor report.

## Honesty notes (what is simulated)

- **No distributed consensus check exists.** `consensus_verified` is
  always `false`; the dashboard shows "local stats only". The hash in
  the stats is a content hash of local stats, not a verification.
- **No real blockchain/wallet backend exists.** Tx hashes, gas figures
  and "confirmed" statuses are local fiction; premium payments are
  demo-only (labelled in the UI); node "connections" are an MD5-hash
  lottery (labelled simulated); egg "distribution" only moves a local
  reputation score (labelled in the logs); network speeds fall back to
  simulated placeholders when no speed manager is present (labelled
  in the log).
- See `gatorrent-refactor-report-2026-12-02.md` for the full list and
  the open Gary decisions (D1–D6).

## Tests

`smoke_test.py` — compile + import + headless launch + Flask probes.
Run: `../venv/bin/python smoke_test.py`. The one real unit test
(`test_competitive_egging_complete.py`) is archived with the dead
competitive-egging system it tests.
