# Single Ad Window Portal — app + footer anchor + client cycling

Gary's direction (2026-12-10): set up the portal on the single ad
window already in the platform, to manage it — simple that way. Then:
that portal should also manage the popup footer anchor we make on
Gatorrent, and the cycling of all the clients. Then: the house ad
messages show as the fallback if no ads load playing from providers.
Done locally. Nothing pushed, published, or released; no third-party
ad account wired.

## House fallback if no provider ad is playing

- `creatives` in the config are the **house fallback** messages
  (pool/egging). They show whenever no provider ad is loaded and
  playing: provider off (the shipped default), still loading,
  no-fill, blocked, failed, load timeout
  (`provider.load_timeout_seconds`, default 5s), or provider ad ended.
  The window is never left blank waiting on a provider.
- `provider` + `provider_creatives` (portal-managed, plain-text/https
  rules as house, ids unique across both lists) are the provider side.
  A provider creative takes the window **only** on confirmed playing:
  `SingleAdWindow.provider_ad_playing(id)` in the app,
  `window.GatorrentAdProvider.playing(id)` on the page footer anchor.
  `begin_provider_load()`/`beginLoad()` starts the timeout with house
  still showing; `provider_no_fill(reason)`/`noFill(reason)`
  (no_fill|blocked|failed) and `provider_ad_ended()`/`ended()` return
  to house immediately. Runtime creatives carry `source`:
  `"provider"` or `"house_fallback"`, and the player logs it.
- No provider is wired yet, so today the house fallback is what shows
  everywhere — exactly the no-ads-loaded case.

## One slot, three surfaces, one config

- **In-app window.** The expandable 80px banner window in the player
  (`Main.py: create_banner_ad_area`), portal-managed as before.
- **Popup footer anchor.** `public-page-footer-anchor.html` — drop-in
  fragment for the Gatorrent page (before `</body>`), fixed to the
  bottom of the screen, pops up after `footer_anchor.show_after_seconds`
  (default 10s), height `footer_anchor.height_px` (default 80), close
  collapses and reopens after `reopen_after_close_seconds`
  (0 = stay closed). It fetches the same `ad_config.json` same-origin;
  missing/invalid config falls back to embedded house ads. Plain text
  via `textContent` only, https click URLs only, no external scripts.
- **Cycling of all the clients.** `client_cycling.mode`, portal-managed:
  - `synchronized` (default): index = floor(now / rotation) % n. Every
    desktop client and the footer anchor show the same creative at the
    same time and flip together on the epoch rotation boundary. The
    player's flip timer aligns via `ms_until_next_rotation()`.
  - `staggered`: same clock plus a per-client-id hash offset, so
    clients spread across creatives while each cycles through all of
    them. Web visitors (no client id) follow the synchronized slot.
  - `local`: plain sequential rotation per client (original behaviour).

- **`ad_portal.html`** — standalone management page (no external
  scripts). Previews the app window at its real 80px height and the
  footer anchor fixed to the bottom of a mock Gatorrent page;
  enable/disable, rotation, reopen, footer on/off + pop-up delay +
  height, cycling mode, add/remove creatives, import/export of
  `ad_config.json`. Old configs without the new sections import fine
  (defaults filled).
- **`ad_config.json`** — the one managed config. Put the exported file
  beside the app *and* beside the Gatorrent page. Defaults are house
  ads only (pool/egging, linking to the Gatorrent page).
- **`ad_portal.py`** — validator + cycling the player reads. Plain
  text only (1–140 chars, no markup), click URL empty or `https://`
  only, rotation 15–300s, reopen 0–86400s, footer show-after 0–3600s,
  footer height 40–160px, cycling mode enum, max 20 creatives,
  unknown/secret-like keys rejected at every level. Missing/corrupt/
  invalid config falls back to house ads and never raises into the GUI.
  The footer fragment mirrors the same validation in JS and fails
  closed to house ads.

## How Gary manages it

1. Open `ad_portal.html`, edit, download `ad_config.json`.
2. Publish it beside the public page (push approval still Gary's).
3. Released clients fetch that same public config in the background
   when the player opens and every 6 hours after, cache it as
   last-good, and apply it without an app release or restart. The web
   footer reads it on page load. Replacing the file beside a local
   app copy still works as the bundled fallback.

## Post-release updates (2026-12-12)

- Remote URL is fixed: `https://garebear99.github.io/Gatorrent/ad_config.json`
  (https only, redirects must stay on that host, 64 KiB cap, 5s
  timeout, strict portal validation, plain text + https links only --
  a fetched config can never execute code in a client).
- Offline / blocked / invalid / oversized: last-good cache keeps
  showing; with no cache, the bundled house config shows. The ad
  window is never blank waiting on the network.
- The web-only AdSense placeholder creative (`google-footer`) is
  stripped on desktop and the provider side turns off if nothing
  else remains: AdSense stays on the public web page, never in the
  app. House creatives and direct provider creatives Gary publishes
  update everywhere, synchronized cycling preserved.
- A provider creative still takes the desktop window only on
  confirmed playing; every other state is house fallback.

## To go public (not done, Gary's approval first)

Insert `public-page-footer-anchor.html` into the live `index.html`,
publish `ad_config.json` at the repo root beside it, push via Gary's
Mac `gh` route, verify Pages desktop + mobile. The in-app window and
client cycling ship with the app under the existing push/release
gates. Nothing here changes those gates.

## Honest bounds

- This manages **our** single window on all three surfaces. It does
  not by itself earn money: no Google/Adsterra/other network is
  wired, no ad tag, account, or revenue exists yet, so the house
  fallback is currently the only thing that can show. A provider
  later enters only as config entries Gary approves plus the
  playing/no-fill reporting above, or as a separately reviewed
  integration — and Google eligibility still depends on content
  rights, per the video-player ads study kept with the project records.
- Synchronized cycling trusts client clocks for the flip boundary;
  a skewed clock flips early/late but still shows a valid creative.
  There is no server pushing creatives to clients — the config is
  the distribution, exactly as managed here.
- The Cineby-style streaming site remains separate and later, as ordered.
- Not tested on Gary's Mac yet; portal/anchor JS syntax-checked,
  proof panel eye-checked. Tests: `test_ad_portal.py` (house-fallback suite included),
  `Main.py`/`ad_portal.py` compile clean.
- Push/release gates unchanged: Gary's explicit approval separately
  for push and for release.
