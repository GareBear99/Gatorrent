#!/usr/bin/env python3
"""Gatorrent release updater: boot check, prompt panel, authorizations.

How it works
------------
On boot (after the main window is shown, off the GUI thread) Gatorrent
asks GitHub for the latest published release of GareBear99/Gatorrent:

    GET https://api.github.com/repos/GareBear99/Gatorrent/releases/latest

If that release is newer than the running version, a panel pops up
asking whether to download it.  Nothing is downloaded, installed, or
executed without the user's say-so, and a downloaded file is only
saved to the download folder (never auto-run).

Authorizations (Lucid-style, recorded in settings)
--------------------------------------------------
Every choice the user makes is recorded in the app config
(config.json) in two places, so it is visible and revocable in
Settings at any time:

* ``cfg["updater"]`` -- the working settings:
    check_on_startup   bool   check for a new release on every boot
    prompt_mode        "ask" | "auto_download" | "never_ask"
    skipped_version    str    a release the user chose to skip
    last_check_at      iso    when the last check ran
    last_check_status  str    ok / up_to_date / no_release / error: ...
    last_seen_version  str    newest release the check has seen
    last_download      dict   version, file, sha256, at (when downloaded)

* ``cfg["authorizations"]`` -- the authorization ledger, one entry per
  permission, each with the decision, when it was recorded, and where
  it came from (panel / settings), e.g.::

      "updater.download": {
          "decision": "allow_always",      # or allow_once / deny / ask
          "recorded_at": "2026-12-10T20:16:00",
          "source": "update_panel",
          "version": "1.1.0"
      }
      "updater.prompt": {
          "decision": "do_not_ask_again",  # or ask
          "recorded_at": ..., "source": "update_panel"
      }
      "updater.check_on_startup": {
          "decision": "allow" | "deny", "recorded_at": ..., "source": ...
      }

Panel semantics: "Do not ask again" ticked with Download records
allow_always (future releases download automatically to the download
folder, still never auto-installed); ticked with Later/Skip/close it
records do_not_ask_again (no more update prompts; the boot check
still runs silently unless turned off in Settings, and Settings ->
Check now always works).  Unticked Later = remind next boot;
unticked Skip = skip that one version only.

Safety: the feed URL is a fixed constant, release/asset URLs are
accepted only under github.com/GareBear99/Gatorrent/releases/, the
asset size and (when GitHub provides it) sha256 digest are verified,
and a failed/offline check never blocks or nags at boot.
"""
import hashlib
import json
import os
import platform
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta

REPO = "GareBear99/Gatorrent"
FEED_URL = "https://api.github.com/repos/%s/releases/latest" % REPO
RELEASES_PAGE = "https://github.com/%s/releases" % REPO
_ALLOWED_PREFIX = "https://github.com/%s/releases/" % REPO
USER_AGENT = "Gatorrent-Updater"
MAX_FEED_BYTES = 1024 * 1024
MAX_ASSET_BYTES = 2 * 1024 ** 3
MAX_DESTINATION_VERSIONS = 100
# Boot-check throttle: a successful check is not repeated over the
# network for 6 h (the cached verdict is replayed instead, so a known
# update still prompts); failures back off 1 h doubling to 24 h.
# Manual checks always fetch. Conditional requests (ETag) make the
# fetch that does happen a 304 with no body when nothing changed.
CHECK_THROTTLE_SECONDS = 6 * 60 * 60
CHECK_ERROR_BASE_SECONDS = 60 * 60
CHECK_ERROR_CAP_SECONDS = 24 * 60 * 60

PROMPT_ASK = "ask"
PROMPT_AUTO = "auto_download"
PROMPT_NEVER = "never_ask"
PROMPT_MODES = (PROMPT_ASK, PROMPT_AUTO, PROMPT_NEVER)


# ----------------------------------------------------------------------
# Version handling
# ----------------------------------------------------------------------
def parse_version(text):
    """'v1.2.3' / '1.2.3-beta' / 'V1.0.0 Alpha' -> comparable tuple.

    Returns ((major, minor, patch), stage_rank, stage_num) where a
    pre-release stage (alpha/beta/rc) sorts before the plain release.
    Unparseable input returns None.
    """
    if not text:
        return None
    s = str(text).strip().lower()
    s = re.sub(r"^[v\s]+", "", s)
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:[-.\s]*([a-z]+)?\.?(\d+)?)?", s)
    if not m:
        m = re.match(r"^(\d+)\.(\d+)(?:[-.\s]*([a-z]+)?\.?(\d+)?)?", s)
        if not m:
            return None
        major, minor, stage, num = m.groups()
        patch = 0
    else:
        major, minor, patch, stage, num = m.groups()
    rank = {"alpha": 0, "beta": 1, "rc": 2}.get(stage or "", 3)
    return ((int(major), int(minor), int(patch)), rank, int(num or 0))


def is_newer(latest, current):
    a, b = parse_version(latest), parse_version(current)
    if a is None or b is None:
        return False
    return a > b


def current_version():
    try:
        from version import VERSION, VERSION_STAGE
        stage = (VERSION_STAGE or "").strip()
        return "%s-%s" % (VERSION, stage.lower()) if stage else VERSION
    except Exception:
        return "0.0.0"


# ----------------------------------------------------------------------
# Settings / authorizations (operate on the app cfg dict)
# ----------------------------------------------------------------------
def _now():
    return datetime.now().isoformat(timespec="seconds")


def updater_settings(cfg):
    """Return cfg['updater'], creating/normalising it in place."""
    up = cfg.get("updater")
    if not isinstance(up, dict):
        up = {}
        cfg["updater"] = up
    up.setdefault("check_on_startup", True)
    if up.get("prompt_mode") not in PROMPT_MODES:
        up["prompt_mode"] = PROMPT_ASK
    up.setdefault("skipped_version", "")
    up.setdefault("last_check_at", "")
    up.setdefault("last_check_status", "")
    up.setdefault("last_seen_version", "")
    up.setdefault("feed_etag", "")
    if not isinstance(up.get("last_release"), dict):
        up["last_release"] = {}
    if not isinstance(up.get("check_failures"), int):
        up["check_failures"] = 0
    # Normalise last_download: Main records the downloaded file under
    # "file" (see the module docstring); older/other writers used
    # "path".  Canonicalise to "file" so readers have one key.
    last = up.get("last_download")
    if isinstance(last, dict) and not last.get("file") and last.get("path"):
        last["file"] = last["path"]
    return up


def record_authorization(cfg, key, decision, source, version=""):
    """Write one authorization-ledger entry (Lucid-style)."""
    auth = cfg.get("authorizations")
    if not isinstance(auth, dict):
        auth = {}
        cfg["authorizations"] = auth
    entry = {"decision": decision, "recorded_at": _now(), "source": source}
    if version:
        entry["version"] = version
    auth[key] = entry
    return entry


def set_check_on_startup(cfg, enabled, source="settings"):
    updater_settings(cfg)["check_on_startup"] = bool(enabled)
    record_authorization(cfg, "updater.check_on_startup",
                         "allow" if enabled else "deny", source)


def set_prompt_mode(cfg, mode, source="settings", version=""):
    if mode not in PROMPT_MODES:
        raise ValueError("unknown prompt mode: %r" % (mode,))
    updater_settings(cfg)["prompt_mode"] = mode
    if mode == PROMPT_AUTO:
        record_authorization(cfg, "updater.download", "allow_always",
                             source, version)
        record_authorization(cfg, "updater.prompt", "do_not_ask_again",
                             source, version)
    elif mode == PROMPT_NEVER:
        record_authorization(cfg, "updater.download", "deny", source, version)
        record_authorization(cfg, "updater.prompt", "do_not_ask_again",
                             source, version)
    else:
        record_authorization(cfg, "updater.download", "ask", source, version)
        record_authorization(cfg, "updater.prompt", "ask", source, version)


def record_panel_choice(cfg, choice, do_not_ask_again, version):
    """Apply a panel outcome to settings + ledger. Returns the action
    the caller should take: 'download', 'later', or 'skip'."""
    up = updater_settings(cfg)
    if choice == "download":
        if do_not_ask_again:
            set_prompt_mode(cfg, PROMPT_AUTO, source="update_panel",
                            version=version)
        else:
            record_authorization(cfg, "updater.download", "allow_once",
                                 "update_panel", version)
        return "download"
    if choice == "skip":
        up["skipped_version"] = version
        record_authorization(cfg, "updater.skip_version", "skip",
                             "update_panel", version)
        if do_not_ask_again:
            set_prompt_mode(cfg, PROMPT_NEVER, source="update_panel",
                            version=version)
        return "skip"
    # later / closed
    record_authorization(cfg, "updater.prompt",
                         "do_not_ask_again" if do_not_ask_again else "ask",
                         "update_panel", version)
    if do_not_ask_again:
        set_prompt_mode(cfg, PROMPT_NEVER, source="update_panel",
                        version=version)
    return "later"


def should_prompt(cfg, latest_version, manual=False):
    """Decide what a found-newer-release means under current settings.
    Returns 'prompt', 'auto_download', or 'silent'."""
    if manual:
        return "prompt"
    up = updater_settings(cfg)
    if up["prompt_mode"] == PROMPT_AUTO:
        return "auto_download"
    if up["prompt_mode"] == PROMPT_NEVER:
        return "silent"
    if up.get("skipped_version") and \
            parse_version(up["skipped_version"]) == parse_version(latest_version):
        return "silent"
    return "prompt"


# ----------------------------------------------------------------------
# Release feed
# ----------------------------------------------------------------------
def _allowed_url(url):
    return isinstance(url, str) and url.startswith(_ALLOWED_PREFIX)


def pick_asset(assets, system=None, machine=None):
    """Choose the download for this OS/arch from a release's assets.

    Never returns an arbitrary first file: a wrong-architecture or
    non-installer asset presented as "the update" is worse than
    falling back to the release page.
    """
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    arm = machine in ("arm64", "aarch64")
    intel = machine in ("x86_64", "amd64", "x64", "i386", "i686")
    usable = [a for a in assets if _allowed_url(a.get("browser_download_url"))]
    if not usable:
        return None
    if system == "darwin":
        prefs = (("mac", ".dmg"), ("darwin", ".dmg"), ("mac", ".zip"),
                 ("darwin", ".zip"), ("", ".dmg"))
    elif system == "windows":
        prefs = (("win", ".exe"), ("win", ".msi"), ("win", ".zip"),
                 ("", ".exe"), ("", ".msi"))
    else:
        prefs = (("linux", ".appimage"), ("linux", ".tar.gz"),
                 ("linux", ".zip"), ("", ".appimage"))
    def arch_ok(name):
        if arm and any(t in name for t in ("x86_64", "x64", "intel", "amd64")):
            return False
        if intel and any(t in name for t in ("arm64", "aarch64", "apple-silicon", "apple_silicon")):
            return False
        return True
    for needle, ext in prefs:
        for a in usable:
            name = (a.get("name") or "").lower()
            if name.endswith(ext) and (not needle or needle in name) \
                    and arch_ok(name):
                return a
    return None


def parse_release(payload, system=None):
    """Validate a GitHub latest-release payload -> release dict/None."""
    if not isinstance(payload, dict):
        return None
    tag = payload.get("tag_name") or ""
    if parse_version(tag) is None:
        return None
    html_url = payload.get("html_url") or ""
    if not _allowed_url(html_url):
        html_url = RELEASES_PAGE
    assets = payload.get("assets") or []
    asset = pick_asset(assets, system=system) if isinstance(assets, list) else None
    digest = ""
    if asset:
        raw = asset.get("digest") or ""
        if isinstance(raw, str) and raw.startswith("sha256:"):
            cand = raw.split(":", 1)[1].strip().lower()
            if len(cand) == 64 and all(c in "0123456789abcdef"
                                        for c in cand):
                digest = cand
    try:
        asset_size = int((asset or {}).get("size") or 0)
    except (TypeError, ValueError):
        asset_size = 0
    if asset_size < 0 or asset_size > MAX_ASSET_BYTES:
        asset_size = 0
    return {
        "version": tag.lstrip("vV"),
        "tag": tag,
        "name": payload.get("name") or tag,
        "notes": (payload.get("body") or "").strip(),
        "published_at": payload.get("published_at") or "",
        "html_url": html_url,
        "prerelease": bool(payload.get("prerelease")),
        "asset_name": (asset or {}).get("name") or "",
        "asset_url": (asset or {}).get("browser_download_url") or "",
        "asset_size": asset_size,
        "asset_sha256": digest,
    }


def fetch_latest_release(timeout=6, opener=None, etag="", meta=None):
    """GET the latest release. Returns (release_or_None, status).

    status: 'ok', 'not_modified' (304 to a conditional request),
    'no_release' (404 -- nothing published yet), or 'error: ...'.
    Never raises. When ``meta`` is a dict, the response ETag (bounded,
    printable only) is stored in ``meta["etag"]`` for the next
    conditional request.
    """
    headers = {"User-Agent": USER_AGENT,
               "Accept": "application/vnd.github+json"}
    if etag and isinstance(etag, str) and len(etag) <= 256 \
            and all(32 <= ord(c) < 127 for c in etag):
        headers["If-None-Match"] = etag
    req = urllib.request.Request(FEED_URL, headers=headers)
    try:
        open_fn = opener or urllib.request.urlopen
        with open_fn(req, timeout=timeout) as resp:
            if meta is not None:
                try:
                    new_etag = resp.headers.get("ETag", "") or ""
                except Exception:
                    new_etag = ""
                if isinstance(new_etag, str) and len(new_etag) <= 256 \
                        and all(32 <= ord(c) < 127 for c in new_etag):
                    meta["etag"] = new_etag
            body = resp.read(MAX_FEED_BYTES + 1)
            if len(body) > MAX_FEED_BYTES:
                return None, "error: release feed too large"
            payload = json.loads(body.decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, "not_modified"
        if e.code == 404:
            return None, "no_release"
        return None, "error: HTTP %s" % e.code
    except Exception as e:  # offline, DNS, timeout, bad JSON...
        return None, "error: %s" % e
    try:
        release = parse_release(payload)
    except Exception:
        release = None
    if release is None:
        return None, "error: unrecognised release payload"
    return release, "ok"


def _parse_iso(text):
    try:
        return datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return None


def _check_throttle_seconds(up):
    """Seconds a boot check must wait after the last one, or 0."""
    last = _parse_iso(up.get("last_check_at"))
    if last is None:
        return 0
    age = (datetime.now() - last).total_seconds()
    if age < 0:
        return CHECK_THROTTLE_SECONDS  # clock skew: do not hammer
    status = up.get("last_check_status") or ""
    if status.startswith("error"):
        failures = max(1, min(int(up.get("check_failures") or 1), 32))
        wait = min(CHECK_ERROR_CAP_SECONDS,
                   CHECK_ERROR_BASE_SECONDS * (2 ** (failures - 1)))
    else:
        wait = CHECK_THROTTLE_SECONDS
    return max(0, int(wait - age))


def _cached_release(up):
    """Replayable release stub from cfg, re-validated on every use:
    a tampered config must not turn the cached verdict into a
    download from an untrusted URL."""
    rel = up.get("last_release") or {}
    version = rel.get("version") or up.get("last_seen_version") or ""
    if parse_version(version) is None:
        return None
    asset_url = rel.get("asset_url") or ""
    if asset_url and not _allowed_url(asset_url):
        asset_url = ""
    html_url = rel.get("html_url") or ""
    if html_url and not _allowed_url(html_url):
        html_url = RELEASES_PAGE
    try:
        asset_size = int(rel.get("asset_size") or 0)
    except (TypeError, ValueError):
        asset_size = 0
    if asset_size < 0 or asset_size > MAX_ASSET_BYTES:
        asset_size = 0
    sha = rel.get("asset_sha256") or ""
    if not (isinstance(sha, str) and len(sha) == 64
            and all(c in "0123456789abcdef" for c in sha)):
        sha = ""
    return {"version": version, "tag": rel.get("tag") or version,
            "name": str(rel.get("name") or version)[:200],
            "notes": str(rel.get("notes") or "")[:4000],
            "published_at": str(rel.get("published_at") or "")[:64],
            "html_url": html_url or RELEASES_PAGE,
            "prerelease": bool(rel.get("prerelease")),
            "asset_name": os.path.basename(str(rel.get("asset_name") or "")),
            "asset_url": asset_url, "asset_size": asset_size,
            "asset_sha256": sha}


def check_for_update(cfg, current=None, manual=False, fetcher=None):
    """One check. Updates cfg bookkeeping (caller persists cfg).

    Returns a result dict: {status, release, action} where action is
    'prompt' / 'auto_download' / 'silent' / 'none'.

    Boot checks are throttled: within CHECK_THROTTLE_SECONDS of a
    successful check (or the error backoff after a failed one) no
    network fetch happens. A cached newer version still replays its
    prompt/auto-download verdict, so throttling never hides a known
    update; it only stops re-asking GitHub on every launch.
    """
    up = updater_settings(cfg)
    current = current or current_version()
    if not manual and not up["check_on_startup"]:
        return {"status": "disabled", "release": None, "action": "none",
                "current": current}
    if not manual and fetcher is None and _check_throttle_seconds(up) > 0:
        seen = up.get("last_seen_version") or ""
        if seen and is_newer(seen, current):
            release = _cached_release(up)
            action = should_prompt(cfg, seen, manual=False)
            if action == "auto_download" and not release["asset_url"]:
                action = "silent"  # nothing trustworthy to download
            return {"status": "update_available", "release": release,
                    "action": action, "current": current,
                    "throttled": True}
        return {"status": "throttled", "release": None,
                "action": "none", "current": current, "throttled": True}
    meta = {}
    if fetcher is not None:
        release, status = fetcher()
    else:
        release, status = fetch_latest_release(
            etag=up.get("feed_etag") or "", meta=meta)
    if meta.get("etag"):
        up["feed_etag"] = meta["etag"]
    up["last_check_at"] = _now()
    if status == "not_modified":
        up["check_failures"] = 0
        seen = up.get("last_seen_version") or ""
        if seen and is_newer(seen, current):
            up["last_check_status"] = "update_available"
            release = _cached_release(up)
            action = should_prompt(cfg, seen)
            if action == "auto_download" and not release["asset_url"]:
                action = "silent"
            return {"status": "update_available", "release": release,
                    "action": action, "current": current}
        up["last_check_status"] = "up_to_date"
        return {"status": "up_to_date", "release": None,
                "action": "none", "current": current}
    if release is None:
        up["last_check_status"] = status
        if status.startswith("error"):
            up["check_failures"] = min(
                int(up.get("check_failures") or 0) + 1, 32)
        else:
            up["check_failures"] = 0
        return {"status": status, "release": None, "action": "none",
                "current": current}
    up["check_failures"] = 0
    up["last_seen_version"] = release["version"]
    up["last_release"] = {
        k: (str(release.get(k) or "")[:4000] if k == "notes"
            else release.get(k))
        for k in ("version", "tag", "name", "notes", "published_at",
                  "html_url", "prerelease", "asset_name", "asset_url",
                  "asset_size", "asset_sha256")}
    if not is_newer(release["version"], current):
        up["last_check_status"] = "up_to_date"
        return {"status": "up_to_date", "release": release,
                "action": "none", "current": current}
    up["last_check_status"] = "update_available"
    action = should_prompt(cfg, release["version"], manual=manual)
    if action == "auto_download":
        last = up.get("last_download")
        if not isinstance(last, dict):
            last = {}
        # "file" is the recorded key (Main._on_update_downloaded);
        # "path" is accepted for records written by other versions.
        # (Reading only "path" here meant the already-downloaded check
        # never matched and auto-download re-downloaded every boot.)
        path = last.get("file") or last.get("path") or ""
        if (parse_version(last.get("version") or "")
                == parse_version(release["version"])
                and isinstance(path, str) and path
                and os.path.isfile(path)):
            action = "silent"  # already downloaded; do not re-download
    return {"status": "update_available", "release": release,
            "action": action, "current": current}


# ----------------------------------------------------------------------
# Download (save only -- never install or execute)
# ----------------------------------------------------------------------
def _versioned_destination(final):
    """Yield ``final``, then ``name (1).ext`` ... bounded variants."""
    yield final
    directory, name = os.path.split(final)
    stem, ext = name, ""
    for double in (".tar.gz", ".tar.bz2", ".tar.xz"):
        if name.lower().endswith(double):
            stem, ext = name[:-len(double)], name[-len(double):]
            break
    else:
        stem, ext = os.path.splitext(name)
    for n in range(1, MAX_DESTINATION_VERSIONS + 1):
        yield os.path.join(directory, "%s (%d)%s" % (stem, n, ext))


def _place_without_overwrite(part, final):
    """Move ``part`` to ``final`` or a versioned sibling; never replace.

    os.link is atomic and fails if the destination exists (including
    a symlink), so a pre-existing file -- the user's own file, or a
    previous download -- is never silently overwritten, even if two
    downloads race for the same name.  Returns the placed path.
    """
    for candidate in _versioned_destination(final):
        try:
            os.link(part, candidate)
        except FileExistsError:
            continue
        except OSError:
            # Filesystem without hard links: fall back to rename only
            # when the destination provably does not exist.
            if os.path.lexists(candidate):
                continue
            os.replace(part, candidate)
            return candidate
        try:
            os.remove(part)
        except OSError:
            pass
        return candidate
    raise FileExistsError(
        "refusing to overwrite: %s and %d versioned names all exist"
        % (final, MAX_DESTINATION_VERSIONS))


def download_release(release, dest_dir, timeout=120, opener=None,
                     progress=None):
    """Download the release asset into dest_dir, verifying size/sha256.

    Returns (path, sha256). Raises ValueError/OSError on any mismatch;
    a partial file is never left under the final name.  An existing
    destination is never silently overwritten: the download is saved
    under a versioned name (``name (1).ext``, ``name (2).ext``, ...)
    and that path is returned, or the download is refused after
    MAX_DESTINATION_VERSIONS collisions.
    """
    url = release.get("asset_url") or ""
    if not _allowed_url(url):
        raise ValueError("refusing download from untrusted URL: %r" % url)
    name = os.path.basename(release.get("asset_name") or "Gatorrent-update")
    if not name or name in (".", ".."):
        raise ValueError("bad asset name")
    os.makedirs(dest_dir, exist_ok=True)
    final = os.path.join(dest_dir, name)
    import secrets as _secrets
    part = final + "." + _secrets.token_hex(6) + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    open_fn = opener or urllib.request.urlopen
    digest = hashlib.sha256()
    total = 0
    try:
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with open_fn(req, timeout=timeout) as resp, os.fdopen(fd, "wb") as fh:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                # Disk-fill guard: never write past the declared
                # size, and never past the absolute asset cap even
                # if the feed declared no size at all.
                limit = release.get("asset_size") or MAX_ASSET_BYTES
                if total > min(limit, MAX_ASSET_BYTES):
                    raise ValueError("download exceeds declared size")
                fh.write(chunk)
                digest.update(chunk)
                if progress:
                    progress(total, release.get("asset_size") or 0)
        expected_size = release.get("asset_size") or 0
        if expected_size and total != expected_size:
            raise ValueError("size mismatch: got %d, expected %d"
                             % (total, expected_size))
        sha = digest.hexdigest()
        expected_sha = (release.get("asset_sha256") or "").lower()
        if expected_sha and sha != expected_sha:
            raise ValueError("sha256 mismatch: got %s, expected %s"
                             % (sha, expected_sha))
        with open(part, "rb") as fh:
            os.fsync(fh.fileno())
        placed = _place_without_overwrite(part, final)
        return placed, sha
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise


# ----------------------------------------------------------------------
# Qt panel (imported lazily so the logic above stays testable headless)
# ----------------------------------------------------------------------
def build_update_panel(parent, release, current):
    """The pop-up panel. Returns (dialog, choice_getter).

    choice_getter() -> (choice, do_not_ask_again) with choice in
    'download' / 'later' / 'skip'.  Closing the panel counts as later.
    """
    import html as _html
    from PyQt5 import QtCore, QtWidgets

    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("Gatorrent Update Available")
    dlg.setModal(True)
    dlg.setMinimumWidth(460)
    layout = QtWidgets.QVBoxLayout(dlg)

    title = QtWidgets.QLabel(
        "🐊 A new Gatorrent release is available")
    title.setStyleSheet("font-size: 15px; font-weight: bold;")
    layout.addWidget(title)

    size_txt = ""
    if release.get("asset_size"):
        size_txt = "  •  %s (%.1f MB)" % (
            _html.escape(str(release["asset_name"])),
            release["asset_size"] / 1_000_000.0)
    info = QtWidgets.QLabel(
        "You have <b>%s</b>. &nbsp;Latest release: <b>%s</b>%s<br>"
        "Download the latest release now?" % (
            _html.escape(str(current)),
            _html.escape(str(release["version"])), size_txt))
    info.setWordWrap(True)
    layout.addWidget(info)

    notes = (release.get("notes") or "").strip()
    if notes:
        box = QtWidgets.QPlainTextEdit(notes[:4000])
        box.setReadOnly(True)
        box.setMaximumHeight(140)
        layout.addWidget(box)

    dont_ask = QtWidgets.QCheckBox("Do not ask again")
    dont_ask.setToolTip(
        "With Download: future releases download automatically to your "
        "download folder (never auto-installed).\n"
        "With Later or Skip: no more update prompts.\n"
        "Either way you can change it anytime in Settings.")
    layout.addWidget(dont_ask)

    state = {"choice": "later"}
    row = QtWidgets.QHBoxLayout()
    download_btn = QtWidgets.QPushButton("⬇ Download latest release")
    download_btn.setDefault(True)
    later_btn = QtWidgets.QPushButton("Later")
    skip_btn = QtWidgets.QPushButton("Skip this version")
    for btn, choice in ((download_btn, "download"),
                        (later_btn, "later"),
                        (skip_btn, "skip")):
        btn.clicked.connect(
            lambda _=False, c=choice: (state.__setitem__("choice", c),
                                       dlg.accept()))
        row.addWidget(btn)
    layout.addLayout(row)

    def choice_getter():
        return state["choice"], dont_ask.isChecked()

    return dlg, choice_getter


if __name__ == "__main__":  # manual probe: python3 updater.py
    cfg = {}
    result = check_for_update(cfg, manual=True)
    print(json.dumps({"current": result["current"],
                      "status": result["status"],
                      "action": result["action"],
                      "release": result["release"]}, indent=2))
    sys.exit(0)
