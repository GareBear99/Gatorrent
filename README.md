> 🐊 Part of the [TizWildin Entertainment Hub](https://garebear99.github.io/TizWildinEntertainmentHUB/) — creator tools, plugins, and release surfaces by GareBearProductionz.
>
> 🌐 **[Landing page](https://garebear99.github.io/Gatorrent/)** · 🎧 [SoundCloud](https://soundcloud.com/tizwildin) · ▶️ [YouTube](https://www.youtube.com/@gfgfvmhj)

> **Release status:** not released yet. The current build is awaiting Gary's approval of the exact release artefact. Pool serving is verified-receipt based; DINO/CROC amounts are in-platform until deployment is separately approved.

<div align="center">

# Gatorrent

### Torrent, YouTube & SoundCloud downloads in one app — with a creature economy

<img src="Art/GaTorrent.png" alt="Gatorrent" width="720">

<br>

<img src="https://img.shields.io/badge/Platform-macOS%20%7C%20Linux-94a3b8?style=flat" alt="Platform: macOS and Linux" />
<img src="https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat&logo=python&logoColor=white" alt="Python 3.11+" />
<img src="https://img.shields.io/badge/Version-1.0.0%20Alpha-f59e0b?style=flat" alt="Version 1.0.0 Alpha" />
<img src="https://img.shields.io/badge/Status-Active%20development-22c55e?style=flat" alt="Status: active development" />
<a href="https://github.com/GareBear99/gatorrent"><img src="https://img.shields.io/github/stars/GareBear99/gatorrent?style=flat&label=Stars&color=eab308" alt="GitHub stars" /></a>

</div>

Gatorrent is a desktop download client. Give it a torrent, a YouTube video, or a
SoundCloud track and it downloads it — with a built-in browser to find things
and a built-in player to play them, so you never have to leave the app.

Wrapped around the downloader is a creature economy: bandwidth you contribute
earns eggs, eggs hatch into crocs and dinos, and the creatures are the currency
layer — **DINO is the coin, CROC is the token, GAT is governance.** The economy
runs locally in the app today; the on-chain deployment is in progress (see
[The economy](#the-economy--in-progress-not-live-on-chain-yet)).

## Contents

- [How easy is it?](#how-easy-is-it)
- [Screenshots](#screenshots)
- [What it does](#what-it-does)
- [The economy](#the-economy--in-progress-not-live-on-chain-yet)
- [Status](#status--honest)
- [Quick start](#quick-start)
- [Documentation](#documentation)
- [Development](#development)
- [Contributing & security](#contributing--security)
- [License](#license)

## How easy is it?

You give it something to download — a torrent, a YouTube video, a SoundCloud
track — and it downloads it. No account needed to download, nothing to set up
first, and no leaving the app to find things.

1. **Open it.** Run `./run.sh`. Your downloads are on the left, a browser on
   the right. Nothing to configure first.
2. **Add something.** Click **Add Torrent/Media To Download** and pick how: a
   magnet link, a `.torrent` file, a web link, or a folder. Or search YouTube
   or SoundCloud right in the app and add from the results.
3. **It downloads.** Progress, speed, and peer count update live on the
   download itself. When it finishes it keeps seeding — sharing the file back
   — unless you stop it. Pause and resume are one click, nothing lost.

Settings are a few checkboxes (run at startup, notifications, seeding on by
default). Set them once and forget them.

## Screenshots

*Gatorrent V1.0.0 Alpha running on a Mac.*

<table>
  <tr>
    <td width="50%"><img src="screenshots/01-downloading.jpg" alt="Main window — a torrent downloading"><br><sub><b>Downloads, live.</b> Progress, speed, and peers on the row itself.</sub></td>
    <td width="50%"><img src="screenshots/02-download-complete.jpg" alt="Download complete — 100% and seeding"><br><sub><b>Done — and seeding.</b> Finished downloads keep sharing back automatically.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="screenshots/03-add-torrent.jpg" alt="Adding a torrent"><br><sub><b>Adding takes one click.</b> Magnet, .torrent file, web link, or folder.</sub></td>
    <td width="50%"><img src="screenshots/04-youtube-search.jpg" alt="YouTube search inside the app"><br><sub><b>YouTube search in-app.</b> Real results, added straight to the queue.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="screenshots/05-fresh-launch.png" alt="First launch — empty queue"><br><sub><b>First launch.</b> Empty queue, welcome screen, egg sections ready.</sub></td>
    <td width="50%"><img src="screenshots/06-wallet.jpg" alt="Wallet menu"><br><sub><b>The wallet.</b> GAT balance, DINO and CROC, portfolio — one menu.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="screenshots/07-seeding.jpg" alt="Seeding, live"><br><sub><b>Seeding, live.</b> Sharing back while still downloading.</sub></td>
    <td width="50%"><img src="screenshots/08-browser.jpg" alt="Built-in browser"><br><sub><b>Built-in browser.</b> Browse and download in the same window.</sub></td>
  </tr>
</table>

<img src="screenshots/09-settings.jpg" alt="Settings" width="520">

*Settings are just checkboxes.*

## What it does

| | |
|---|---|
| 🌊 **Torrents** | Magnet links and `.torrent` files, with seeding. Proven live on macOS: a full Ubuntu ISO (5.82 GB) downloaded end-to-end, then seeding with real peers. |
| ▶️ **YouTube** | Single videos and whole playlists, downloaded in order and tracked in a manifest. |
| 🎧 **SoundCloud** | Single tracks and `/sets/` playlists, downloaded as a playlist. |
| 🎬 **Built-in player** | VLC-based video/audio player plus an integrated browser — play what you downloaded without leaving Gatorrent. |
| 📈 **Honest speed** | One canonical speed measurement through a triple buffer and a single-producer queue (SPSC ring). The number on screen is the real number. |
| 🛡️ **Stays up** | Loader lock-up fixed; seeding progress throttled; session log rotates; a 60-second `[HEALTH]` line reports widgets, workers, and timings. |
| 🥚 **Creature economy** | Bandwidth → siphon → egg → hatch → croc or dino → redeem, stake, or crack for speed. Local today, on-chain in progress. |

## The economy — in progress, not live on-chain yet

Bandwidth earns creatures. The loop, as designed: **bandwidth → siphon → egg →
hatch → croc or dino → redeem, stake, or crack for speed.**

- **DINO — the coin.** Earned by seeding and uploading; the main one, treated
  as the coin. Token-first on a low-cost chain; DINO gets its own chain and
  becomes a real coin later, if it takes off.
- **CROC — the token.** Earned by downloading. Dinos and crocs are fungible —
  coin and token — not NFTs. They have no art, just emojis 🦖🐊.
- **GAT — governance.** Spent, not just held: crack eggs for speed, hatch and
  evolve, pay minting fees. Staking locks tokens; it does not remove supply.

The pool is peer-to-peer — there is no central server. Each participant's
connection helps keep the network up, and participants verify each other from
the pool, so the numbers are real, not self-reported.

> **Crypto status:** DINO, CROC, and GAT are being deployed as our own tokens
> on a low-cost chain (target date to be set by Gary). **They are not live
> on-chain yet** — the economy in the app today is local, and you cannot earn
> real crypto with it today. There is no market price yet; the in-game
> conversion rates (1 DINO = 1 GAT, 1 CROC = 2.5 GAT) are not market prices.

## Status — honest

| Area | State |
|---|---|
| Torrent downloads | ✅ Proven live on macOS (full ISO, end-to-end, then seeding) |
| YouTube downloads | ✅ Single download proven live on the current build (4K, end-to-end) |
| SoundCloud sets | 🟡 Playlist handling implemented; current-build end-to-end proof is in the release verification packet |
| Speed / siphon / loader fixes | ✅ Tested (speed ring 20/20, SoundCloud sets 27/27, loader fix 20/20 + smoke 10/10) |
| Spotify | ⏳ Coming via spotdl (YouTube audio matched to Spotify metadata — not Spotify's own audio). Not implemented yet |
| DINO / CROC / GAT on-chain | ⏳ In progress, deployment separately approved by Gary. Local economy only today |
| Windows | ⚠️ Source launcher present (`setup.py` + `run.bat`); no tested Windows binary yet |

## Quick start

### Requirements

- **Python 3.11+** (3.13 on the Mac build)
- **VLC** media player (the built-in player needs it)
- **yt-dlp** on your `PATH` (media downloads are hard-gated on it)
- **ffmpeg** (audio conversion)

### Run it

```bash
git clone https://github.com/GareBear99/gatorrent.git
cd gatorrent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
./run.sh
```

`./run.sh` is the one supported launch path. It finds `./venv`, `../venv`, or
falls back to system `python3`.

### Platform notes

- **macOS** — install VLC from [videolan.org](https://www.videolan.org/vlc/)
  (or `brew install --cask vlc`); the app looks for `/Applications/VLC.app`.
  yt-dlp via `pip install yt-dlp` in the venv, or `brew install yt-dlp`.
- **Linux** — install VLC and dev headers via your package manager, e.g.
  Ubuntu/Debian: `sudo apt-get install vlc python3-dev python3-pip`.
  yt-dlp must be on your `PATH`.
- **Windows** — `setup.py` and `run.bat` are the source setup/launcher
  path, but there is no tested Windows binary yet. Do not assume a
  packaged Windows build works until one is built and verified on
  Windows.

## Documentation

Design and implementation notes live alongside the code. Start with the
[documentation index](docs/README.md), which groups them by area — downloads,
the economy, the player/browser, and operations. The
[changelog](CHANGELOG.md) records what changed, and
[ARCHITECTURE.md](ARCHITECTURE.md) describes how the pieces fit together.

## Project layout

```
Main.py                    # the application
speed_ring.py              # SPSC ring + triple buffer for honest speed
download_speed_manager.py  # owns the speed ring; boost + rate limits
egging_siphon_system.py    # the siphon (bandwidth -> egg progress)
dino_croc_economics.py     # DINO/CROC/GAT economy (local for now)
GAT_Coin/                  # wallet / GAT system
screenshots/               # app screenshots (see above)
docs/                      # documentation index
run.sh                     # the launch script
requirements.txt           # Python dependencies
Art/                       # logo, icons, sounds
```

## Development

```bash
python3 -m py_compile Main.py
python3 test_speed_ring_fix.py      # 20 tests
python3 test_loader_lockup_fix.py   # 20 tests
python3 smoke_test.py               # live headless launch, 10 checks
```

## Contributing & security

Bug reports and feature ideas are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
Found a security issue? Please follow [SECURITY.md](SECURITY.md) instead of
opening a public issue.

## Support

- **Landing page:** https://garebear99.github.io/Gatorrent/
- **Issues:** [github.com/GareBear99/gatorrent/issues](https://github.com/GareBear99/gatorrent/issues)
- **Hub:** [TizWildin Entertainment Hub](https://garebear99.github.io/TizWildinEntertainmentHUB/)

## License

This project is licensed under the GNU General Public License v3.0 - see the [LICENSE](LICENSE) file for details.
