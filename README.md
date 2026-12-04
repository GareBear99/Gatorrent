# Gatorrent

![Gatorrent front image](Art/GaTorrent.png)

A torrent client with YouTube and SoundCloud downloads, an integrated video player, and a creature economy. **DINO is the coin, CROC is the token, GAT is governance.**

Landing page: https://garebear99.github.io/Gatorrent

## How easy is it?

Gatorrent does one simple thing: you give it something to download — a torrent, a YouTube video, a SoundCloud track — and it downloads it. You don't need an account, you don't set anything up, and you don't leave the app to find things. Open it, add a link, watch it download. That's the whole idea.

1. **Open it.** Run `./run.sh`. The app opens with your downloads on the left and a browser on the right. Nothing to configure first.
2. **Add something.** Click **Add Torrent/Media To Download** and pick how: a magnet link (a link that points to a torrent), a `.torrent` file, a web link, or a folder. Or type what you want in the search bar — YouTube, SoundCloud, and more are right there — and add it from the results.
3. **It downloads.** Progress, speed, and the number of peers (other people sharing the same file) show live on the download itself. When it finishes, it keeps seeding — sharing the file back to others — unless you stop it. Pause and resume work the same way: one click, nothing lost.

That's it. The browser is built in, so you can search YouTube or browse a site and download from there without switching apps. The player is built in too, so you can play what you downloaded without leaving Gatorrent. Settings are a few checkboxes (run at startup, notifications, seeding on by default) — nothing you have to learn.

## Screenshots

Screenshots are from Gatorrent V1.0.0 Alpha running on a Mac.

![Main window — a torrent downloading](screenshots/01-downloading.jpg)
*Your downloads, live. This is the main window: a torrent downloading at 35.8% with 199 peers, speed and progress updating on the row itself. You just watch it go.*

![Download complete — 100% and seeding](screenshots/02-download-complete.jpg)
*Done — 100%, and now seeding. When a download finishes, Gatorrent keeps sharing it back automatically. You don't have to do anything.*

![Adding a torrent — one click](screenshots/03-add-torrent.jpg)
*Adding takes one click. Magnet link, .torrent file, web link, or an existing folder — pick one from the menu and it starts.*

![YouTube search inside the app](screenshots/04-youtube-search.jpg)
*Search YouTube without leaving the app. Type it in, get real results with thumbnails, and add the video to download from there.*

![First launch — empty queue, welcome screen](screenshots/05-fresh-launch.png)
*First launch. An empty queue, the welcome screen, and the egg sections (DINO and CROC) ready. Nothing to set up before you start.*

![Wallet menu](screenshots/06-wallet.jpg)
*The wallet, one menu away. Check your GAT balance, look at your DINO and CROC tokens, or open your portfolio — all from the same menu.*

![Seeding, live](screenshots/07-seeding.jpg)
*Seeding, live. The download is at 81.5% and already sharing back, with speeds and session totals ticking in the bar at the bottom.*

![Built-in browser](screenshots/08-browser.jpg)
*The browser is built in. Any page renders inside Gatorrent, so you can browse and download in the same window.*

![Settings](screenshots/09-settings.jpg)
*Settings are just checkboxes. Run at startup, notifications, seeding on by default, dark theme, download folder, YouTube format. Set them once and forget them.*

## What it does

- **Torrents** — magnet links and `.torrent` files, with seeding. Proven live: a full Ubuntu ISO (5.82 GB) downloaded end-to-end on a Mac, 24% to 100%, then seeding, with real peers.
- **YouTube** — single videos and whole playlists, downloaded in order and tracked in a manifest text file. A one-track playlist no longer aborts the whole download.
- **SoundCloud** — single tracks and `/sets/` playlists. Sets used to fail end-to-end; they are fixed and download as a playlist.
- **Built-in video player** — VLC-based, plus an integrated browser.
- **Honest speed** — one canonical speed measurement through a triple buffer and a single-producer queue (SPSC ring). The number on screen is the real number; the old mixed-units / shared-timer corruption is fixed.
- **Stays up** — the loader lock-up is fixed. Seeding progress is throttled, the session log rotates, siphons expire, and a 60-second `[HEALTH]` line reports widgets, workers, siphons and timings.

## The economy (being built — not live on-chain yet)

Bandwidth earns creatures. The loop, as designed: bandwidth → siphon → egg → hatch → croc or dino → redeem, stake, or crack for speed.

- **DINO — the coin.** Earned by seeding and uploading. DINO is the main one, treated as the coin. Token-first on Base; DINO gets its own chain and becomes a real coin later, if it takes off.
- **CROC — the token.** Earned by downloading. Dinos and crocs are fungible — coin and token — not NFTs. They have no art, just emojis.
- **GAT — governance.** Spent, not just held: crack eggs for speed, hatch and evolve, pay minting fees. Staking locks tokens; it does not remove supply, so it is not a sink.

The pool is peer-to-peer — there is no central server. Each person's connection is enough to run the egging network, and participants verify each other from the pool, so the numbers are real, not self-reported. Even one user detected is a server pool to use from.

**Crypto status:** DINO, CROC and GAT deploy as our own tokens on Base (under $1 to deploy) by Dec 10, 2026. Not live yet — the economy in the app today is local. No price yet; in-game conversion rates are 1 DINO = 1 GAT and 1 CROC = 2.5 GAT, not market prices.

## Status — honest

- Torrent downloads: proven live on macOS.
- Speed, siphon and loader fixes: tested (speed ring 20/20, SoundCloud sets 27/27, loader fix 20/20 + smoke 10/10).
- Media downloads (YouTube / SoundCloud): a YouTube single download is proven live on the new build (a 4K video, completed end-to-end). SoundCloud set end-to-end proof is still to come.
- Spotify: coming via spotdl (a YouTube audio match to Spotify metadata — not Spotify's own audio, never lossless). Not implemented yet.
- Windows: untested. macOS and Linux are the tested platforms.

## Run it

### Requirements

- Python 3.11+ (3.13 on the Mac build)
- VLC media player (the video player needs it)
- yt-dlp on your PATH (media downloads are hard-gated on it)
- ffmpeg (for audio conversion)

### Quick start

```bash
git clone https://github.com/GareBear99/gatorrent.git
cd gatorrent
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
./run.sh
```

`./run.sh` is the one supported launch path. It finds `./venv`, `../venv`, or falls back to system `python3`.

### macOS notes

- Install VLC from https://www.videolan.org/vlc/ (or `brew install --cask vlc`). The app looks for `/Applications/VLC.app`.
- yt-dlp must be on your PATH (`pip install yt-dlp` in the venv, or `brew install yt-dlp`).

### Linux notes

- Install VLC and dev headers via your package manager, e.g. Ubuntu/Debian: `sudo apt-get install vlc python3-dev python3-pip`.
- yt-dlp must be on your PATH.

### Windows

Untested. No Windows launcher is shipped yet, and Windows has not been verified. Do not assume it works there.

## File layout

```
Main.py                    # the application
speed_ring.py              # SPSC ring + triple buffer for honest speed
download_speed_manager.py  # owns the speed ring; boost + rate limits
egging_siphon_system.py    # the siphon (bandwidth -> egg progress)
dino_croc_economics.py     # DINO/CROC/GAT economy (local for now)
GAT_Coin/                  # wallet / GAT system
screenshots/               # app screenshots (see Screenshots above)
run.sh                     # the launch script
requirements.txt           # Python dependencies
Art/                       # logo, icons, sounds
```

## Development / verification

```bash
python3 -m py_compile Main.py
python3 test_speed_ring_fix.py      # 20 tests
python3 test_loader_lockup_fix.py   # 20 tests
python3 smoke_test.py               # live headless launch, 10 checks
```

## License

Provided as-is for personal use.
