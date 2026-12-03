# Gatorrent dead-code archive — MANIFEST

Quarantined 2026-12-02 (refactor Phase 2). Nothing was deleted: every file
was moved here from the shipped tree. Nothing in the shipped tree imports
anything in this archive (verified by import-graph BFS over all 146 `.py`
files + an AST dead-import check over the 30 live files, 2026-12-02).

To revive a file: move it back to its original path, then follow its
revival note below, then compile + headless-launch to verify.

## Kept in the shipped tree for a later phase (NOT quarantined)

- `run.py` — Phase 6 decides: fix to actually launch, or delete.
- `start_with_server.py` — Phase 6 decides: fix or delete (its health check can never pass).
- `gatorrent_common.py` — Phase 0 addition (constants + bounded-queue + triple-buffer primitives).

## Known graceful degradations from this quarantine

- Main.py `launch_gat_wallet` / `test_egg_hatching` buttons subprocess-launch
  `GAT_Coin/launch_wallet.py` / `GAT_Coin/test_egg_hatching.py` after an
  `os.path.exists` check: with those files archived the buttons now show the
  existing 'not found' warning instead of launching. The live wallet is the
  in-app `GAT_Coin/integrated_wallet_app.py` (unchanged); the archived
  `gat_wallet_app.py` was a duplicate standalone wallet UI.
- `test_competitive_egging_complete.py` (the 1 real test) is archived with the
  dead `competitive_egging_system.py` it tests; the smoke script (Phase 8) is
  the test suite for the shipped tree.
- Phase 3's playlist-JSON coalescing item is moot: `fixed_youtube_playlist_downloader.py`
  (the only playlist JSON writer) is archived; no live playlist JSON writer remains.
- `vps_website_server.py` is the D1(a) revival candidate: the only server
  implementing the client's :8080 heartbeat/stats endpoints. D1 default is (b)
  (silence the heartbeat), so it stays archived unless Gary picks (a).

## pobw (20 files)

Dead POBW system -- only enhanced_pobw_clean_system.py is live (via pobw_consensus_integration.py).

Revive: restore + wire into pobw_consensus_integration.py (or Main.py) and re-verify against the live clean system; do not run two POBW systems at once (port :5000 single owner).

- `complete_pobw_egging_system.py`
- `distributed_consensus_storage.py`
- `enhanced_homepage_consensus_integration.py`
- `homepage_contribution_integration.py`
- `integrated_pobw_egging_system.py`
- `main_distributed_storage_integration.py`
- `pobw_bandwidth_dampener.py`
- `pobw_bandwidth_mining.py`
- `pobw_complete_integration.py`
- `pobw_distributed_consensus.py`
- `pobw_egg_distribution_test.py`
- `pobw_real_playlist_test.py`
- `pobw_server_integrated.py`
- `pobw_splash_screen.py`
- `pobw_wallet_economics.py`
- `server_backed_contribution_system.py`
- `server_bandwidth_demo.py`
- `server_bandwidth_tracker.py`
- `server_client_detection.py`
- `server_data_sync.py`

## egging (14 files)

Dead egging system -- not imported by Main.py or any live module.

Revive: restore + import from Main.py GatorrentApp.__init__ (guarded try/except like the other egging systems) and verify its call sites exist.

- `competitive_egging_system.py`
- `complete_siphon_egging_system.py`
- `egg_based_download_limiter.py`
- `egging_client.py`
- `egging_server.py`
- `enhanced_egg_efficiency_tracker.py`
- `enhanced_egging_distribution.py`
- `enhanced_siphon_tracking.py`
- `enhanced_youtube_egging_system.py`
- `integrated_egging_economics.py`
- `integrated_egging_server.py`
- `integrated_egging_vps_server.py`
- `self_sustaining_egging_system.py`
- `vps_website_server.py`

## server (12 files)

Dead server -- nothing starts it; Main.py starts only the POBW Flask server on :5000.

Revive: restore + add an explicit launch step (see PORTS.md / D1); check its port is owned by exactly one server.

- `GAT_Coin/launch_wallet.py`
- `capped_dual_channel_egg_server.py`
- `cdn_server.py`
- `launch_complete_system.py`
- `launch_complete_vps_system.py`
- `launch_egging_system.py`
- `launch_gat_complete_system.py`
- `launch_vps_website.py`
- `launch_youtube_egging_integration.py`
- `node_server.py`
- `siphon_powered_download_server.py`
- `vps_hosting_server.py`

## wallet (7 files)

Dead wallet/economy file -- not imported by Main.py or any live module.

Revive: restore + import from Main.py; verify its backend claims first (Phase 7: most economy numbers are fiction).

- `GAT_Coin/economics_audit.py`
- `GAT_Coin/gat_wallet_app.py`
- `GAT_Coin/integrated_economics_bridge.py`
- `GAT_Coin/test_egg_hatching.py`
- `dual_egg_vps_system.py`
- `gat_external_wallet.py`
- `real_wallet.py`

## torrent (6 files)

Dead torrent-core file -- no import path from Main.py.

Revive: restore + import from Main.py or the live torrent path; verify it against torrent_state_manager.py / TorrentWorker.

- `fixed_youtube_playlist_downloader.py`
- `generate_icon.py`
- `generate_sounds.py`
- `playlist_media_egging_rewards.py`
- `playlist_video_tracker.py`
- `startup_auto_resume.py`

## ui (5 files)

Dead UI/launch file -- orphaned; Main.py has its own equivalent or never references it.

Revive: restore + wire into Main.py; check for duplicate UI (two splashes / two browsers) first.

- `browser_window.py`
- `setup.py`
- `setup_gat_vps.py`
- `splash.py`
- `user_id_system.py`

## test (47 files)

Dead test/demo/debug file -- tests dead code, a local re-implementation, or nothing; no runner or CI.

Revive: restore alongside the code it tests; point it at the live module, not a re-implementation.

- `bandwidth_calc_demo.py`
- `bandwidth_measurement_test.py`
- `check_downloads.py`
- `corrected_pobw_flow_test.py`
- `debug_playlist.py`
- `debug_startup.py`
- `demo_main_integration.py`
- `demo_playlist_media_rewards.py`
- `demo_recovery_system.py`
- `resume_playlist_from_txt.py`
- `test_all_fixes.py`
- `test_browser_buttons.py`
- `test_competitive_egging_complete.py`
- `test_dashboard_button_move.py`
- `test_dependency_prompting.py`
- `test_dino_croc_distribution.py`
- `test_dino_siphoning.py`
- `test_download_fixes.py`
- `test_egg_discovery.py`
- `test_egging_dialog_integration.py`
- `test_egging_siphon_integration.py`
- `test_enhanced_browser_homepage.py`
- `test_enhanced_youtube_integration.py`
- `test_format_priority.py`
- `test_fuzzy_match.py`
- `test_gat_system.py`
- `test_green_eggs_validators.py`
- `test_improvements.py`
- `test_kbps_siphoning.py`
- `test_node_server.py`
- `test_persistent_node.py`
- `test_player_folder_detection.py`
- `test_playlist.py`
- `test_playlist_fixes.py`
- `test_playlist_individual_downloads.py`
- `test_run.py`
- `test_server_linked_validation.py`
- `test_simple_announcements.py`
- `test_simple_downloader.py`
- `test_siphoned_egg_downloads.py`
- `test_splash_demo.py`
- `test_video_playback.py`
- `test_vps_egg_integration.py`
- `test_vps_siphoning_integration.py`
- `test_vps_website.py`
- `test_wallet.py`
- `webengine_test.py`

- `gatorrent_cli.py` — CLI; edits `~/.gatorrent/gatorrent_config.json` while the app uses `~/.eerie_torrenter/data/config.json`, so it controls nothing. Revive: restore + point its config path at the app's config home, then verify a CLI change is visible in the app.

## misc (2 files)

Dead file -- zero importers from Main.py (import-graph BFS over all 146 .py files, 2026-12-02).

Revive: restore + verify an import path from Main.py exists before relying on it.

- `installer.py`
- `server_egg_distribution_pobw.py`

## Phase 6 (2026-12-02)

- `start_with_server.py` — quarantined (Phase 6 decision, per the manifest's
  open item). It starts `node_server.py` (already archived) and health-checks
  `/api/stats`, which `node_server.py` never served, so the check could never
  pass. Revival: restore `node_server.py` first, give it a real `/api/stats`
  route, then restore this file.
