"""Single ad-window portal for Gatorrent.

One slot, three surfaces, one config -- Gary's direction (2026-12-10):
the portal manages the single ad window in the platform, the popup
footer anchor we make on the Gatorrent page, and the cycling of all
the clients. Same creatives, same rotation, everywhere:

- in-app: the expandable banner window (Main.py create_banner_ad_area)
- web: public-page-footer-anchor.html, a fixed bottom popup anchor on
  the Gatorrent page reading this same ad_config.json same-origin
- cycling: "synchronized" (default) puts every client -- desktop and
  web -- on the same creative at the same time, flipping together on
  epoch rotation boundaries; "staggered" offsets each client by a
  hash of its client id so clients spread across creatives while each
  still cycles through all of them; "local" is plain sequential.

House fallback (Gary, 2026-12-10): the house messages in "creatives"
show as the fallback whenever no ad from a provider is loaded and
playing -- provider off, still loading, no-fill, blocked, failed,
timed out, or ended. A provider creative replaces the house message
only once it is confirmed playing (provider_ad_playing); the window
is never left blank waiting on a provider. No third-party ad code and
no fake demo creatives: provider creatives exist only if Gary puts
them in the config himself, and no provider is wired into the desktop
client (AdSense lives on the public web page only, never in the app).

Post-release config updates (Gary, 2026-12-12): released clients fetch
the same public ad_config.json the web page uses
(REMOTE_CONFIG_URL, https, fixed host, size-capped, strict validation,
no code execution -- plain text + https links only) in the background
when the player opens and every few hours after. A valid fetch becomes
the last-good cache on disk; offline / blocked / invalid / oversized
responses keep the last-good cache, and with no cache the bundled
house config shows. The web-only AdSense placeholder creative
("google-footer") is stripped on desktop, so Google code or its
placeholder can never enter the app; house creatives and any direct
provider creatives Gary publishes still update without an app release.

Config shape (ad_config.json):
{
  "version": 1,
  "enabled": true,
  "rotation_seconds": 30,
  "reopen_after_close_seconds": 120,
  "footer_anchor": {"enabled": true, "show_after_seconds": 10,
                    "height_px": 80},
  "client_cycling": {"mode": "synchronized"},
  "provider": {"enabled": false, "load_timeout_seconds": 5},
  "provider_creatives": [],
  "creatives": [  // house fallback, shown if no provider ad is playing
    {"id": "house-1", "text": "...", "click_url": "https://..."}
  ]
}

Old configs without footer_anchor/client_cycling/provider still load;
the missing sections are filled with the defaults above (provider off,
no provider creatives, house fallback showing).

Rules enforced here (portal page and footer anchor mirror them):
- exactly one slot; creatives rotate inside it, nothing else exists
- text 1..140 chars, no markup (rendered as plain text everywhere)
- click_url empty or https:// only (no http, no javascript:, no file:)
- rotation 15..300s, reopen 0 (=stay closed)..86400s
- footer show_after 0..3600s, height 40..160px
- cycling mode synchronized|staggered|local only
- provider load_timeout 1..60s; provider_creatives 0..20, same plain-
  text/https rules, ids unique across provider + house lists
- unknown/secret-like keys rejected at every level, so a config can
  never smuggle credentials or a second slot definition into a client
"""
import copy
import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request

CONFIG_NAME = "ad_config.json"
# The one public config: same file the web footer anchor reads, so a
# portal export published beside the page reaches released clients too.
REMOTE_CONFIG_URL = "https://garebear99.github.io/Gatorrent/ad_config.json"
REMOTE_CONFIG_HOST = "garebear99.github.io"
MAX_REMOTE_BYTES = 65536
REMOTE_TIMEOUT_SECONDS = 5
# Provider creative ids that belong to the web page only. The AdSense
# placeholder must never reach the desktop client.
WEB_ONLY_PROVIDER_IDS = frozenset({"google-footer"})
MAX_CREATIVES = 20
CYCLING_MODES = ("synchronized", "staggered", "local")
_SECRET_KEY = re.compile(r"(key|token|secret|password|seed|credential)", re.I)
_ALLOWED_TOP = {"version", "enabled", "rotation_seconds",
                "reopen_after_close_seconds", "footer_anchor",
                "client_cycling", "provider", "provider_creatives",
                "creatives"}
_ALLOWED_CREATIVE = {"id", "text", "click_url"}
_ALLOWED_FOOTER = {"enabled", "show_after_seconds", "height_px"}
_ALLOWED_CYCLING = {"mode"}
_ALLOWED_PROVIDER = {"enabled", "load_timeout_seconds"}

DEFAULT_FOOTER = {"enabled": True, "show_after_seconds": 10, "height_px": 80}
DEFAULT_CYCLING = {"mode": "synchronized"}
DEFAULT_PROVIDER = {"enabled": False, "load_timeout_seconds": 5}

DEFAULT_CONFIG = {
    "version": 1,
    "enabled": True,
    "rotation_seconds": 30,
    "reopen_after_close_seconds": 120,
    "footer_anchor": dict(DEFAULT_FOOTER),
    "client_cycling": dict(DEFAULT_CYCLING),
    "provider": dict(DEFAULT_PROVIDER),
    "provider_creatives": [],
    "creatives": [{'id': 'house-pool',
      'text': 'Gatorrent pool: share 2% of verified bandwidth, earn eggs in-platform.',
      'click_url': 'https://garebear99.github.io/Gatorrent/'},
     {'id': 'house-eggs',
      'text': 'Egging is live in-platform. Crypto comes after earned amounts validate.',
      'click_url': 'https://garebear99.github.io/Gatorrent/'},
     {'id': 'winter-sale',
      'text': 'itch Winter Sale: 18 packs, all for $6.50 — ends Jan 5.',
      'click_url': 'https://itch.io/s/233015/winter-sale-2026'},
     {'id': 'geometric-relic-ciphers',
      'text': 'Geometric Relic Ciphers — $1 on itch.io.',
      'click_url': 'https://garebearproductionz.itch.io/geometric-relic-ciphers'},
     {'id': 'void-relic-gate',
      'text': 'Void Relic Gate — $2.50 on itch.io.',
      'click_url': 'https://garebearproductionz.itch.io/void-relic-gate'},
     {'id': 'stone-throne',
      'text': 'Stone Throne — free on itch.io.',
      'click_url': 'https://garebearproductionz.itch.io/stone-throne'},
     {'id': 'hub-plugins',
      'text': 'FreeEQ8 and more plugins at TizWildin Entertainment HUB.',
      'click_url': 'https://garebear99.github.io/TizWildinEntertainmentHUB/'},
     {'id': 'lucid',
      'text': 'Lucid Terminal — LuciferAI built in.',
      'click_url': 'https://garebear99.github.io/lucid-terminal/'},
     {'id': 'admension',
      'text': 'ADMENSION — the link shortener that pays you automatically.',
      'click_url': 'https://garebear99.github.io/ADMENSION/'}],
}


def _check_url(url):
    if url == "":
        return ""
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("click_url must be empty or https://")
    if any(c in url for c in " \t\r\n<>\"'"):
        raise ValueError("click_url contains illegal characters")
    host = url[len("https://"):].split("/")[0]
    if "@" in host or ":" in host:
        raise ValueError("click_url must not contain userinfo or a port")
    if "." not in host or host.startswith(".") or host.endswith("."):
        raise ValueError("click_url host is not a domain")
    return url


def validate_config(raw):
    """Return a clean config dict or raise ValueError. Fail closed."""
    if not isinstance(raw, dict):
        raise ValueError("config must be an object")
    for k in raw:
        if _SECRET_KEY.search(k):
            raise ValueError(f"secret-like key not allowed in ad config: {k}")
        if k not in _ALLOWED_TOP:
            raise ValueError(f"unknown key in ad config: {k}")
    if raw.get("version") != 1:
        raise ValueError("ad config version must be 1")
    enabled = raw.get("enabled")
    if not isinstance(enabled, bool):
        raise ValueError("enabled must be true/false")
    rotation = raw.get("rotation_seconds")
    if not isinstance(rotation, int) or isinstance(rotation, bool) \
            or not 15 <= rotation <= 300:
        raise ValueError("rotation_seconds must be an integer 15..300")
    reopen = raw.get("reopen_after_close_seconds")
    if not isinstance(reopen, int) or isinstance(reopen, bool) \
            or not 0 <= reopen <= 86400:
        raise ValueError("reopen_after_close_seconds must be an integer 0..86400")
    footer = _validate_footer(raw.get("footer_anchor", DEFAULT_FOOTER))
    cycling = _validate_cycling(raw.get("client_cycling", DEFAULT_CYCLING))
    provider = _validate_provider(raw.get("provider", DEFAULT_PROVIDER))
    seen = set()
    clean = _validate_creatives(raw.get("creatives"), "creatives",
                                1, seen)
    provider_clean = _validate_creatives(
        raw.get("provider_creatives", []), "provider_creatives", 0, seen)
    return {"version": 1, "enabled": enabled, "rotation_seconds": rotation,
            "reopen_after_close_seconds": reopen, "footer_anchor": footer,
            "client_cycling": cycling, "provider": provider,
            "provider_creatives": provider_clean, "creatives": clean}


def _validate_creatives(creatives, name, minimum, seen):
    if not isinstance(creatives, list) \
            or not minimum <= len(creatives) <= MAX_CREATIVES:
        raise ValueError(
            f"{name} must be a list of {minimum}..{MAX_CREATIVES}")
    clean = []
    for c in creatives:
        if not isinstance(c, dict):
            raise ValueError("each creative must be an object")
        for k in c:
            if _SECRET_KEY.search(k) or k not in _ALLOWED_CREATIVE:
                raise ValueError(f"unknown/secret key in creative: {k}")
        cid, text = c.get("id"), c.get("text")
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", cid):
            raise ValueError("creative id must be 1..40 chars of A-Za-z0-9_-")
        if cid in seen:
            raise ValueError(f"duplicate creative id: {cid}")
        seen.add(cid)
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 140:
            raise ValueError("creative text must be 1..140 chars")
        if "<" in text or ">" in text:
            raise ValueError("creative text is plain text, no markup")
        clean.append({"id": cid, "text": text.strip(),
                      "click_url": _check_url(c.get("click_url", ""))})
    return clean


def _check_section(raw, allowed, name):
    if not isinstance(raw, dict):
        raise ValueError(f"{name} must be an object")
    for k in raw:
        if _SECRET_KEY.search(k) or k not in allowed:
            raise ValueError(f"unknown/secret key in {name}: {k}")
    return raw


def _validate_footer(raw):
    raw = _check_section(raw, _ALLOWED_FOOTER, "footer_anchor")
    enabled = raw.get("enabled", DEFAULT_FOOTER["enabled"])
    if not isinstance(enabled, bool):
        raise ValueError("footer_anchor.enabled must be true/false")
    show_after = raw.get("show_after_seconds",
                         DEFAULT_FOOTER["show_after_seconds"])
    if not isinstance(show_after, int) or isinstance(show_after, bool) \
            or not 0 <= show_after <= 3600:
        raise ValueError("footer_anchor.show_after_seconds must be 0..3600")
    height = raw.get("height_px", DEFAULT_FOOTER["height_px"])
    if not isinstance(height, int) or isinstance(height, bool) \
            or not 40 <= height <= 160:
        raise ValueError("footer_anchor.height_px must be 40..160")
    return {"enabled": enabled, "show_after_seconds": show_after,
            "height_px": height}


def _validate_provider(raw):
    raw = _check_section(raw, _ALLOWED_PROVIDER, "provider")
    enabled = raw.get("enabled", DEFAULT_PROVIDER["enabled"])
    if not isinstance(enabled, bool):
        raise ValueError("provider.enabled must be true/false")
    timeout = raw.get("load_timeout_seconds",
                      DEFAULT_PROVIDER["load_timeout_seconds"])
    if not isinstance(timeout, int) or isinstance(timeout, bool) \
            or not 1 <= timeout <= 60:
        raise ValueError("provider.load_timeout_seconds must be 1..60")
    return {"enabled": enabled, "load_timeout_seconds": timeout}


def _validate_cycling(raw):
    raw = _check_section(raw, _ALLOWED_CYCLING, "client_cycling")
    mode = raw.get("mode", DEFAULT_CYCLING["mode"])
    if mode not in CYCLING_MODES:
        raise ValueError(f"client_cycling.mode must be one of {CYCLING_MODES}")
    return {"mode": mode}


def load_config(path=None):
    """Load+validate; missing file -> defaults, invalid -> defaults.

    Never raises into the GUI: a bad config means house ads, not a crash
    and never an unvalidated creative.
    """
    path = path or os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                CONFIG_NAME)
    try:
        with open(path, encoding="utf-8") as f:
            return validate_config(json.load(f))
    except Exception:
        return validate_config(json.loads(json.dumps(DEFAULT_CONFIG)))


def save_config(config, path):
    clean = validate_config(config)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    return clean


def sanitize_for_desktop(config):
    """Desktop view of a (possibly remote) config.

    Web-only provider creatives (the AdSense placeholder) are dropped;
    if none remain the provider side is off and house fallback shows.
    House creatives, rotation, reopen and cycling pass through, so
    synchronized cycling with the web footer is preserved.
    """
    clean = validate_config(copy.deepcopy(config))
    clean["provider_creatives"] = [
        c for c in clean["provider_creatives"]
        if c["id"] not in WEB_ONLY_PROVIDER_IDS]
    if not clean["provider_creatives"]:
        clean["provider"] = {"enabled": False,
                             "load_timeout_seconds":
                                 clean["provider"]["load_timeout_seconds"]}
    return clean


def default_cache_path():
    """Last-good remote config cache, beside the app's own data."""
    return os.path.join(os.path.expanduser("~"), ".eerie_torrenter",
                        "data", "ad_config_cache.json")


def load_cached_config(cache_path=None):
    """Validated last-good remote config, or None. Never raises."""
    try:
        with open(cache_path or default_cache_path(),
                  encoding="utf-8") as f:
            return sanitize_for_desktop(json.load(f))
    except Exception:
        return None


def save_cached_config(config, cache_path=None):
    """Atomically store a validated config as last-good. Best effort."""
    path = cache_path or default_cache_path()
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        save_config(sanitize_for_desktop(config), path)
        return True
    except Exception:
        return False


def load_effective_config(bundled_path=None, cache_path=None):
    """What a released client starts with: last-good remote config if
    one was ever fetched, otherwise the bundled house config."""
    cached = load_cached_config(cache_path)
    if cached is not None:
        return cached
    return sanitize_for_desktop(load_config(bundled_path))


class _SameHostRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Redirects may only stay https on the one public config host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parts = urllib.parse.urlsplit(newurl)
        if parts.scheme != "https" or parts.hostname != REMOTE_CONFIG_HOST:
            raise ValueError("ad config redirect left the allowed host")
        return super().redirect_request(req, fp, code, msg, headers,
                                        newurl)


def fetch_remote_config(opener=None, timeout=REMOTE_TIMEOUT_SECONDS):
    """Fetch + validate the public ad config. Returns the desktop-
    sanitized config, or None on any failure (offline, blocked,
    non-200, oversized, invalid JSON, failed validation). Never
    raises, never executes anything from the response: the payload
    can only ever become plain-text creatives with https links."""
    try:
        req = urllib.request.Request(
            REMOTE_CONFIG_URL,
            headers={"User-Agent": "Gatorrent-AdPortal",
                     "Cache-Control": "no-cache"})
        if opener is not None:
            resp = opener(req, timeout=timeout)
        else:
            built = urllib.request.build_opener(_SameHostRedirectHandler())
            resp = built.open(req, timeout=timeout)
        with resp:
            status = getattr(resp, "status", None)
            if status is None and hasattr(resp, "getcode"):
                status = resp.getcode()
            if status not in (None, 200):
                return None
            body = resp.read(MAX_REMOTE_BYTES + 1)
        if not body or len(body) > MAX_REMOTE_BYTES:
            return None
        return sanitize_for_desktop(json.loads(body.decode("utf-8")))
    except Exception:
        return None


def refresh_remote_config(cache_path=None, opener=None,
                          timeout=REMOTE_TIMEOUT_SECONDS):
    """Fetch the public config; on success cache it as last-good and
    return it. On any failure return None and leave the cache (and
    therefore the house fallback) exactly as it was."""
    config = fetch_remote_config(opener=opener, timeout=timeout)
    if config is None:
        return None
    save_cached_config(config, cache_path)
    return config


class SingleAdWindow:
    """Rotation state for the one slot, on every surface.

    Deterministic, no randomness. Cycling modes (portal-managed):
    - synchronized: index = floor(now / rotation) % n. Every client
      (desktop + footer anchor) shows the same creative at the same
      time and flips together on the epoch boundary.
    - staggered: same clock, plus a per-client hash offset, so clients
      spread across the creatives while each cycles through all of them.
    - local: plain sequential next_creative(), the original behaviour.
    """

    def __init__(self, config=None, client_id="", cache_path=None):
        # No explicit config: last-good remote cache if present, else
        # the bundled house config. Either way the window has a valid
        # creative before any network fetch is even attempted.
        self.config = (sanitize_for_desktop(config) if config
                       else load_effective_config(cache_path=cache_path))
        self.client_id = client_id or ""
        self._index = -1
        # Provider state: house fallback shows in every state except a
        # confirmed "playing". No provider wired yet = state "off".
        self._provider_state = "off" if not self.provider_enabled else "idle"
        self._provider_deadline = None
        self._provider_playing_until = None
        self._provider_creative_id = None

    @property
    def enabled(self):
        return self.config["enabled"]

    @property
    def footer_enabled(self):
        return self.enabled and self.config["footer_anchor"]["enabled"]

    @property
    def provider_enabled(self):
        return bool(self.config["provider"]["enabled"]
                    and self.config["provider_creatives"])

    @property
    def provider_state(self):
        self._provider_active()
        return self._provider_state

    def apply_config(self, config):
        """Swap in a freshly fetched remote config mid-session.

        Provider state resets to house fallback (a provider creative
        from the old config must never keep the window), and the
        synchronized epoch cycling continues from the new rotation.
        Returns True if the config actually changed.
        """
        clean = sanitize_for_desktop(config)
        changed = clean != self.config
        self.config = clean
        self._provider_state = "off" if not self.provider_enabled else "idle"
        self._provider_deadline = None
        self._provider_playing_until = None
        self._provider_creative_id = None
        return changed

    def begin_provider_load(self, now=None):
        """Provider load started. House fallback keeps showing until
        provider_ad_playing() confirms an ad is actually playing."""
        if not self.provider_enabled:
            self._provider_state = "off"
            return False
        now = time.time() if now is None else now
        self._provider_state = "loading"
        self._provider_deadline = (
            now + self.config["provider"]["load_timeout_seconds"])
        self._provider_playing_until = None
        return True

    def provider_ad_playing(self, creative_id=None, now=None,
                            duration_seconds=None):
        """A provider ad loaded AND is playing: it takes the window.
        Unknown/disabled provider = refused, house fallback stays."""
        if not self.provider_enabled:
            self._provider_state = "off"
            return False
        ids = [c["id"] for c in self.config["provider_creatives"]]
        if creative_id is not None and creative_id not in ids:
            return False
        now = time.time() if now is None else now
        self._provider_state = "playing"
        self._provider_creative_id = creative_id
        self._provider_deadline = None
        self._provider_playing_until = (
            now + duration_seconds if duration_seconds else None)
        return True

    def provider_no_fill(self, reason="no_fill"):
        """No provider ad loaded/playing (no-fill/blocked/failed):
        house fallback shows. This is the normal no-ads path."""
        self._provider_state = (reason if reason in
                                ("no_fill", "blocked", "failed")
                                else "no_fill")
        self._provider_deadline = None
        self._provider_playing_until = None
        self._provider_creative_id = None
        return self._provider_state

    def provider_ad_ended(self):
        """Provider ad finished/stopped: house fallback resumes."""
        return self.provider_no_fill("no_fill")

    def _provider_active(self, now=None):
        if self._provider_state == "loading":
            now = time.time() if now is None else now
            if self._provider_deadline is not None \
                    and now >= self._provider_deadline:
                self._provider_state = "timeout"  # house fallback
                self._provider_deadline = None
            return False  # loading is not playing: house shows
        if self._provider_state != "playing":
            return False
        if self._provider_playing_until is not None:
            now = time.time() if now is None else now
            if now >= self._provider_playing_until:
                self.provider_ad_ended()
                return False
        return True

    def active_source(self, now=None):
        """'provider' only while a provider ad is playing, else the
        house fallback."""
        return "provider" if self._provider_active(now) else "house_fallback"

    def _active_creatives(self, now=None):
        if self._provider_active(now):
            return self.config["provider_creatives"], "provider"
        return self.config["creatives"], "house_fallback"

    @property
    def cycling_mode(self):
        return self.config["client_cycling"]["mode"]

    @property
    def rotation_ms(self):
        return self.config["rotation_seconds"] * 1000

    @property
    def reopen_ms(self):
        return self.config["reopen_after_close_seconds"] * 1000

    def _offset(self, count):
        if self.cycling_mode != "staggered" or not self.client_id:
            return 0
        digest = hashlib.sha256(self.client_id.encode("utf-8")).digest()
        return int.from_bytes(digest[:8], "big") % count

    def creative_at(self, now=None, client_id=None):
        """Creative every client in this mode shows at time `now`."""
        if not self.enabled:
            return None
        creatives, source = self._active_creatives(now)
        if source == "provider" and self._provider_creative_id:
            for c in creatives:
                if c["id"] == self._provider_creative_id:
                    return dict(c, source=source)
        if self.cycling_mode == "local":
            return dict(creatives[max(self._index, 0) % len(creatives)],
                        source=source)
        now = time.time() if now is None else now
        window = int(now // self.config["rotation_seconds"])
        if client_id is not None:
            saved, self.client_id = self.client_id, client_id
            try:
                offset = self._offset(len(creatives))
            finally:
                self.client_id = saved
        else:
            offset = self._offset(len(creatives))
        self._index = (window + offset) % len(creatives)
        return dict(creatives[self._index], source=source)

    def ms_until_next_rotation(self, now=None):
        """Ms until the next shared flip, so timers align across clients."""
        rotation = self.config["rotation_seconds"]
        if self.cycling_mode == "local":
            return rotation * 1000
        now = time.time() if now is None else now
        return max(1, int(round((rotation - (now % rotation)) * 1000)))

    def next_creative(self, now=None, client_id=None):
        if not self.enabled:
            return None
        if self.cycling_mode != "local":
            return self.creative_at(now=now, client_id=client_id)
        creatives, source = self._active_creatives(now)
        if source == "provider" and self._provider_creative_id:
            for c in creatives:
                if c["id"] == self._provider_creative_id:
                    return dict(c, source=source)
        self._index = (self._index + 1) % len(creatives)
        return dict(creatives[self._index], source=source)
