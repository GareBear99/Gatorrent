"""Single ad-window portal tests: app window + popup footer anchor +
cycling of all clients, one config. Run: python3 test_ad_portal.py"""
import copy
import json
import os
import tempfile

from ad_portal import (DEFAULT_CONFIG, MAX_REMOTE_BYTES, SingleAdWindow,
                       fetch_remote_config, load_cached_config,
                       load_config, load_effective_config,
                       refresh_remote_config, sanitize_for_desktop,
                       save_config, validate_config)

PASS = 0


def ok(name, cond):
    global PASS
    assert cond, name
    PASS += 1
    print(f"ok {PASS}: {name}")


def rejects(name, mutate):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    mutate(cfg)
    try:
        validate_config(cfg)
    except ValueError:
        ok(name, True)
    else:
        ok(name, False)


def main():
    cfg = validate_config(copy.deepcopy(DEFAULT_CONFIG))
    ok("default config validates (house ads)", cfg["creatives"][0]["id"] == "house-pool")

    local = copy.deepcopy(DEFAULT_CONFIG)
    local["client_cycling"] = {"mode": "local"}
    w = SingleAdWindow(local)
    seq = [w.next_creative()["id"] for _ in range(5)]
    ok("local rotation deterministic inside single window",
       seq == [c["id"] for c in cfg["creatives"][:5]])
    ok("rotation/reopen ms from config", w.rotation_ms == 30000 and w.reopen_ms == 120000)

    # Synchronized: all clients same creative, flip together on boundary.
    sync = SingleAdWindow(cfg)  # default mode
    ok("default cycling is synchronized, footer anchor on",
       sync.cycling_mode == "synchronized" and sync.footer_enabled)
    t0 = 30 * 1000 * len(cfg["creatives"])  # exact boundary, rotation 30s
    ok("synchronized: every client same creative in a window",
       sync.creative_at(t0 + 1, client_id="alice")["id"]
       == sync.creative_at(t0 + 29, client_id="bob")["id"] == "house-pool")
    ok("synchronized: all flip together next window",
       sync.creative_at(t0 + 30, client_id="alice")["id"] == "house-eggs"
       and sync.next_creative(now=t0 + 31, client_id="carol")["id"] == "house-eggs")
    ok("ms until shared flip aligns timers",
       sync.ms_until_next_rotation(t0 + 10) == 20000
       and sync.ms_until_next_rotation(t0) == 30000)

    # Staggered: spread by client id, each still cycles through all.
    stag_cfg = copy.deepcopy(DEFAULT_CONFIG)
    stag_cfg["client_cycling"] = {"mode": "staggered"}
    stag = SingleAdWindow(stag_cfg)
    seen = {stag.creative_at(t0 + 30 * i, client_id="alice")["id"]
            for i in range(len(cfg["creatives"]))}
    ok("staggered client cycles through all creatives",
       seen == {c["id"] for c in cfg["creatives"]})
    offsets = {stag.creative_at(t0, client_id=f"client-{i}")["id"]
               for i in range(40)}
    ok("staggered clients spread across creatives", len(offsets) > 1)

    # Old config without the new sections still loads, defaults filled.
    old = copy.deepcopy(DEFAULT_CONFIG)
    del old["footer_anchor"], old["client_cycling"]
    filled = validate_config(old)
    ok("pre-footer config loads with defaults filled",
       filled["footer_anchor"] == {"enabled": True, "show_after_seconds": 10,
                                   "height_px": 80}
       and filled["client_cycling"] == {"mode": "synchronized"})

    off = copy.deepcopy(DEFAULT_CONFIG); off["enabled"] = False
    ok("disabled window yields no creative", SingleAdWindow(off).next_creative() is None)

    rejects("http click_url rejected",
            lambda c: c["creatives"][0].update(click_url="http://example.com"))
    rejects("javascript click_url rejected",
            lambda c: c["creatives"][0].update(click_url="javascript:alert(1)"))
    rejects("markup text rejected",
            lambda c: c["creatives"][0].update(text="<b>hi</b>"))
    rejects("overlong text rejected",
            lambda c: c["creatives"][0].update(text="x" * 141))
    rejects("duplicate id rejected",
            lambda c: c["creatives"][1].update(id="house-pool"))
    rejects("secret-like key rejected", lambda c: c.update(api_key="x"))
    rejects("second-slot/unknown key rejected", lambda c: c.update(second_slot={}))
    rejects("rotation below floor rejected", lambda c: c.update(rotation_seconds=5))
    rejects("empty creatives rejected", lambda c: c.update(creatives=[]))
    rejects("wrong version rejected", lambda c: c.update(version=2))
    rejects("footer height out of range rejected",
            lambda c: c["footer_anchor"].update(height_px=500))
    rejects("footer show-after out of range rejected",
            lambda c: c["footer_anchor"].update(show_after_seconds=-1))
    rejects("footer unknown key rejected",
            lambda c: c["footer_anchor"].update(second_slot=True))
    rejects("bad cycling mode rejected",
            lambda c: c["client_cycling"].update(mode="random"))
    rejects("cycling secret key rejected",
            lambda c: c["client_cycling"].update(api_key="x"))

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "ad_config.json")
        save_config(DEFAULT_CONFIG, path)
        ok("save/load round-trip", load_config(path) == cfg)
        with open(path, "w") as f:
            f.write("{not json")
        ok("corrupt config falls back to house ads, never raises",
           load_config(path)["creatives"][0]["id"] == "house-pool")
        ok("missing config falls back to house ads",
           load_config(os.path.join(d, "nope.json"))["enabled"] is True)

    here = os.path.dirname(os.path.abspath(__file__))
    shipped = load_config(os.path.join(here, "ad_config.json"))
    ok("shipped ad_config.json validates", shipped == cfg)
    portal = open(os.path.join(here, "ad_portal.html"), encoding="utf-8").read()
    ok("portal page is standalone (no external scripts)",
       "<script src" not in portal and "http-equiv" not in portal)
    ok("portal previews the single 80px window", "height:80px" in portal)
    ok("portal manages footer anchor + client cycling",
       "footerPreview" in portal and "cyclingMode" in portal
       and "footerShowAfter" in portal and "synchronized" in portal)
    anchor = open(os.path.join(here, "public-page-footer-anchor.html"),
                  encoding="utf-8").read()
    ok("footer anchor: fixed bottom popup, same config, no external scripts",
       "position:fixed" in anchor and "bottom:0" in anchor
       and 'fetch("ad_config.json' in anchor and "<script src" not in anchor)
    ok("footer anchor: plain text only, synchronized flip, closable/reopen",
       "textContent" in anchor and "innerHTML" not in anchor
       and "msUntilFlip" in anchor and "reopen_after_close_seconds" in anchor
       and "show_after_seconds" in anchor)
    main = open(os.path.join(here, "Main.py"), encoding="utf-8").read()
    ok("player wired to portal, fake demo ads gone",
       "SingleAdWindow" in main and "demo_ads" not in main
       and "Spotify Premium - 30 days free" not in main)
    ok("player flip timer aligns to shared client boundary",
       "ms_until_next_rotation" in main)

    # --- House fallback: house shows unless a provider ad is playing ---
    ok("provider off by default, house fallback is the source",
       cfg["provider"] == {"enabled": False, "load_timeout_seconds": 5}
       and cfg["provider_creatives"] == []
       and SingleAdWindow(cfg).active_source() == "house_fallback"
       and SingleAdWindow(cfg).next_creative(now=t0)["source"]
       == "house_fallback")
    pcfg = copy.deepcopy(DEFAULT_CONFIG)
    pcfg["provider"] = {"enabled": True, "load_timeout_seconds": 5}
    pcfg["provider_creatives"] = [
        {"id": "prov-1", "text": "Provider ad",
         "click_url": "https://example.com/"}]
    pw = SingleAdWindow(pcfg)
    ok("provider idle (nothing loaded): house fallback shows",
       pw.next_creative(now=t0)["source"] == "house_fallback")
    pw.begin_provider_load(now=t0)
    ok("provider still loading: house fallback shows, never blank",
       pw.next_creative(now=t0 + 2)["source"] == "house_fallback")
    ok("provider load timeout: house fallback, state timeout",
       pw.next_creative(now=t0 + 6)["source"] == "house_fallback"
       and pw.provider_state == "timeout")
    pw.begin_provider_load(now=t0 + 10)
    ok("provider ad playing takes the window",
       pw.provider_ad_playing("prov-1", now=t0 + 11)
       and pw.next_creative(now=t0 + 11)["id"] == "prov-1"
       and pw.active_source(now=t0 + 11) == "provider")
    pw.provider_no_fill("blocked")
    ok("provider blocked/no-fill: house fallback resumes",
       pw.next_creative(now=t0 + 12)["source"] == "house_fallback"
       and pw.provider_state == "blocked")
    pw.provider_ad_playing("prov-1", now=t0 + 13, duration_seconds=10)
    ok("provider ad expiry returns to house fallback",
       pw.next_creative(now=t0 + 24)["source"] == "house_fallback")
    pw.provider_ad_playing("prov-1", now=t0 + 30)
    pw.provider_ad_ended()
    ok("provider ad ended: house fallback resumes",
       pw.next_creative(now=t0 + 31)["source"] == "house_fallback")
    ok("unknown provider creative refused, house stays",
       pw.provider_ad_playing("nope", now=t0 + 32) is False
       and pw.next_creative(now=t0 + 32)["source"] == "house_fallback")
    rejects("provider timeout out of range rejected",
            lambda c: c.update(provider={"enabled": True,
                                         "load_timeout_seconds": 0}))
    rejects("provider markup creative rejected",
            lambda c: c.update(provider_creatives=[
                {"id": "p1", "text": "<b>x</b>", "click_url": ""}]))
    rejects("provider/house duplicate id rejected",
            lambda c: c.update(provider_creatives=[
                {"id": "house-pool", "text": "x", "click_url": ""}]))
    rejects("provider secret key rejected",
            lambda c: c.update(provider={"enabled": True,
                                         "load_timeout_seconds": 5,
                                         "api_key": "<redacted>"}))
    ok("portal manages provider + house fallback",
       "providerEnabled" in portal and "providerTimeout" in portal
       and "House fallback" in portal and "addProviderBtn" in portal)
    ok("footer anchor: provider API, house fallback on no-fill/timeout",
       "GatorrentAdProvider" in anchor and "house fallback" in anchor
       and "noFill" in anchor and "timeout" in anchor
       and "provider_creatives" in anchor)
    ok("player reports provider playing/no-fill, logs source",
       "provider_ad_playing" in main and "provider_no_fill" in main
       and "house_fallback" in main)
    # Media-player ad pass 2026-12-10 (live offscreen run findings)
    ok("player: ad timers stopped on close, reopen tracked",
       "ad_reopen_timer" in main and "ad_rotation_timer" in main
       and main.count("banner_animation.finished.connect") == 1)
    ok("player: banner hides with fullscreen controls, wraps text",
       "banner_ad_widget.hide()" in main
       and "banner_ad_widget.show()" in main
       and "ad_display.setWordWrap(True)" in main)
    ok("player: settings text truthful (2% siphon, house fallback)",
       "fixed 2% siphon" in main
       and "0.001% of your bandwidth" not in main)
    ok("player: provider load/ended passthroughs exist",
       "def begin_provider_load" in main
       and "def provider_ad_ended" in main)
    # Mac local test 2026-12-10: house text rendered white-on-white
    # under the app theme; ID selector must pin a dark colour.
    ok("player: ad text colour pinned dark (not white-on-white)",
       'setObjectName("adDisplay")' in main
       and "QLabel#adDisplay" in main and "color: #444444" in main)

    # --- Post-release remote config: updates without an app release --
    class FakeResp:
        def __init__(self, body, status=200):
            self._body, self.status = body, status
        def read(self, n=-1):
            return self._body[:n] if n and n > 0 else self._body
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def opener_for(payload, status=200):
        body = payload if isinstance(payload, bytes) \
            else json.dumps(payload).encode()
        return lambda req, timeout=None: FakeResp(body, status)

    remote = copy.deepcopy(DEFAULT_CONFIG)
    remote["provider"] = {"enabled": True, "load_timeout_seconds": 15}
    remote["provider_creatives"] = [
        {"id": "google-footer", "text": "Advertisement", "click_url": ""},
        {"id": "direct-1", "text": "Direct provider ad",
         "click_url": "https://example.com/"}]
    remote["creatives"] = [
        {"id": "house-new", "text": "New house creative from portal.",
         "click_url": "https://garebear99.github.io/Gatorrent/"}]
    fetched = fetch_remote_config(opener=opener_for(remote))
    ok("remote config fetched and validated",
       fetched["creatives"][0]["id"] == "house-new")
    ok("web-only AdSense placeholder stripped on desktop",
       [c["id"] for c in fetched["provider_creatives"]] == ["direct-1"]
       and fetched["provider"]["enabled"] is True)
    google_only = copy.deepcopy(remote)
    google_only["provider_creatives"] = [remote["provider_creatives"][0]]
    stripped = sanitize_for_desktop(google_only)
    ok("google-only remote config: provider off, house shows",
       stripped["provider"]["enabled"] is False
       and stripped["provider_creatives"] == []
       and SingleAdWindow(stripped).next_creative(now=t0)["source"]
       == "house_fallback")
    ok("remote non-200 rejected",
       fetch_remote_config(opener=opener_for(remote, status=503)) is None)
    ok("remote invalid JSON rejected",
       fetch_remote_config(opener=opener_for(b"{nope")) is None)
    ok("remote oversized body rejected",
       fetch_remote_config(
           opener=opener_for(b"x" * (MAX_REMOTE_BYTES + 1))) is None)
    evil = copy.deepcopy(remote)
    evil["creatives"][0]["text"] = "<script>alert(1)</script>"
    ok("remote markup creative rejected (no code execution path)",
       fetch_remote_config(opener=opener_for(evil)) is None)
    evil2 = copy.deepcopy(remote)
    evil2["creatives"][0]["click_url"] = "javascript:alert(1)"
    ok("remote javascript: click_url rejected",
       fetch_remote_config(opener=opener_for(evil2)) is None)
    def boom(req, timeout=None):
        raise OSError("offline")
    ok("remote offline fetch returns None, never raises",
       fetch_remote_config(opener=boom) is None)

    with tempfile.TemporaryDirectory() as d:
        cache = os.path.join(d, "data", "ad_config_cache.json")
        ok("no cache: bundled house config is effective",
           load_effective_config(cache_path=cache)["creatives"][0]["id"]
           == "house-pool")
        got = refresh_remote_config(cache_path=cache,
                                    opener=opener_for(remote))
        ok("refresh caches last-good remote config",
           got["creatives"][0]["id"] == "house-new"
           and load_cached_config(cache)["creatives"][0]["id"]
           == "house-new")
        ok("offline refresh keeps last-good cache untouched",
           refresh_remote_config(cache_path=cache, opener=boom) is None
           and load_effective_config(cache_path=cache)["creatives"][0]["id"]
           == "house-new")
        with open(cache, "w") as f:
            f.write("{corrupt")
        ok("corrupt cache falls back to bundled house ads",
           load_effective_config(cache_path=cache)["creatives"][0]["id"]
           == "house-pool")

    # Applying a remote config mid-session resets provider to house.
    aw = SingleAdWindow(pcfg)
    aw.begin_provider_load(now=t0)
    aw.provider_ad_playing("prov-1", now=t0 + 1)
    changed = aw.apply_config(fetched)
    ok("apply_config swaps creatives, house fallback resumes",
       changed and aw.active_source(now=t0 + 2) == "house_fallback"
       and aw.next_creative(now=t0 + 2)["id"] == "house-new")
    ok("apply_config synchronized cycling preserved",
       aw.cycling_mode == "synchronized" and aw.rotation_ms == 30000)
    ok("player refreshes remote config off GUI thread",
       "_refresh_ad_config" in main and "refresh_remote_config" in main
       and "ad_config_ready" in main and "ad_refresh_timer" in main)
    ok("footer anchor waits for config, close state honoured",
       "GatorrentAdConfigReady" in anchor and "isClosed" in anchor
       and "AbortController" in anchor)


    print(f"ALL PASS ({PASS})")


if __name__ == "__main__":
    main()
