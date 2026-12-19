"""Security & Permissions settings (Lucid-style), 2026-12-18.

Why macOS kept re-asking for Downloads access on every local build
-------------------------------------------------------------------
macOS TCC (the privacy-permission system) does not remember a grant
for "Gatorrent the name"; it remembers it for a *code identity*: the
app's bundle identifier plus its designated requirement, which for a
signed app is anchored to the signing certificate.  Our local test
builds were ad-hoc signed (``codesign --sign -``).  An ad-hoc
signature has no certificate, so its identity is just the hash of
that exact binary (cdhash).  Every rebuild changes the hash, macOS
sees a brand-new, never-approved app, and asks again -- even though
Gary already clicked Allow for the previous build.  Clicking Allow
was never broken; the identity it was granted to kept changing.

The fix has two halves, and neither is a settings toggle inside the
app, because TCC grants live in macOS, not in Gatorrent:

1. Stable signing identity (build side, see
   ``scripts/build_macos_local.sh``): every local build is signed
   with the same self-signed "Gatorrent Local Signing" certificate
   in the login keychain and the same bundle identifier
   (``com.garebear.gatorrent``), with an
   ``NSDownloadsFolderUsageDescription`` in Info.plist.  The
   designated requirement is then identical across rebuilds, so one
   Allow persists.  A Developer ID certificate + notarization is the
   release-grade version of the same thing; it is not required for
   the permission to stick locally.
2. This Security tab (app side): shows, in plain language, what
   Gatorrent can access, what macOS controls, the recorded
   authorization ledger (cfg["authorizations"], same ledger the
   updater uses), and buttons that open the exact macOS Privacy
   pane or let the user pick the download folder themselves
   (a folder the user picks in the system dialog is access the user
   granted explicitly).  The app never probes the Downloads folder
   just to display status, because probing is what triggers the
   prompt; a check only runs when the user clicks it.

Nothing here grants, bypasses, or resets a macOS permission.  Only
the user, in the system prompt or System Settings, can do that.
"""
import os
import platform
import time

BUNDLE_ID = "com.garebear.gatorrent"
LOCAL_SIGNING_IDENTITY = "Gatorrent Local Signing"
DOWNLOADS_USAGE_DESCRIPTION = (
    "Gatorrent saves the torrents and media you download into your "
    "Downloads folder, and reads them back to seed, verify, and play "
    "them. It does not read anything else in Downloads."
)
# Deep link to System Settings > Privacy & Security > Files and Folders.
MACOS_PRIVACY_FILES_URL = (
    "x-apple.systempreferences:com.apple.preference.security"
    "?Privacy_FilesAndFolders"
)

PERMISSION_ROWS = [
    {
        "key": "downloads_folder",
        "title": "Downloads folder",
        "why": "Save downloads there; read them back to seed, verify, "
               "and play. Nothing else in the folder is read.",
        "controlled_by": "macOS prompt / System Settings > Privacy "
                         "& Security > Files and Folders",
    },
    {
        "key": "network_pool",
        "title": "Network / pool connections",
        "why": "Torrent peers and the contributional pool. Peers you "
               "feed can see your public IP and listening port. "
               "Limit or stop it in Settings > General.",
        "controlled_by": "Gatorrent Settings (pool feeding + cap); "
                         "macOS firewall if enabled",
    },
    {
        "key": "notifications",
        "title": "Notifications",
        "why": "Download finished / failed alerts.",
        "controlled_by": "Gatorrent Settings > General",
    },
    {
        "key": "updates",
        "title": "Update checks",
        "why": "Ask GitHub whether a newer release exists. Every "
               "ask/download/skip choice is recorded below.",
        "controlled_by": "Gatorrent Settings > General > Updates",
    },
]


def is_macos():
    return platform.system() == "Darwin"


def record_authorization(cfg, key, decision, source):
    """Record one user decision in the shared authorization ledger.

    Same shape the updater writes: cfg["authorizations"][key] =
    {"decision": ..., "source": ..., "at": epoch}.  Returns the entry.
    """
    if not isinstance(cfg.get("authorizations"), dict):
        cfg["authorizations"] = {}
    entry = {"decision": decision, "source": source,
             "at": int(time.time())}
    cfg["authorizations"][key] = entry
    return entry


def authorization_lines(cfg):
    """Human-readable ledger lines for the Security tab."""
    auth = cfg.get("authorizations") or {}
    if not auth:
        return ["No recorded authorizations yet. Choices you make "
                "(update prompts, folder picks) are recorded here."]
    lines = []
    for key in sorted(auth):
        e = auth[key] or {}
        when = ""
        if e.get("at"):
            when = time.strftime("%Y-%m-%d %H:%M",
                                 time.localtime(e["at"]))
        lines.append("%s: %s (via %s%s)" % (
            key, e.get("decision", "?"), e.get("source", "?"),
            (", " + when) if when else ""))
    return lines


def check_downloads_access(path):
    """Explicit, user-clicked check.  On macOS this is the call that
    may show the system prompt -- which is why it only ever runs from
    the Security tab button, never at startup or to paint status.
    Returns (ok, message)."""
    if not path:
        return False, "No download folder is set."
    try:
        os.listdir(path)
    except PermissionError:
        return False, ("macOS denied access to %s. Allow Gatorrent in "
                       "System Settings > Privacy & Security > Files "
                       "and Folders, or pick a different folder." % path)
    except FileNotFoundError:
        return False, "Folder does not exist: %s" % path
    except OSError as e:
        return False, "Could not read %s: %s" % (path, e)
    return True, "Downloads folder is readable: %s" % path


def identity_explanation():
    return (
        "Why macOS asked again on every test build: macOS remembers "
        "a permission for an app's code identity (bundle ID + "
        "signing certificate), not its name. The old local builds "
        "were ad-hoc signed, so each rebuild had a new identity and "
        "macOS treated it as a new app. Local builds are now signed "
        "with one stable identity (%s, %s), so one Allow in the "
        "system prompt persists across rebuilds. Gatorrent cannot "
        "grant or reset this permission itself; only you can, in "
        "the prompt or in System Settings > Privacy & Security > "
        "Files and Folders." % (LOCAL_SIGNING_IDENTITY, BUNDLE_ID))
