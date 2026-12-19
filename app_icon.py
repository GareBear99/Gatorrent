"""Gatorrent application icon: one loader for window, taskbar and Dock.

The art is Gary's purple gator (headphones + magnet) in Art/:
icon_512.png + gatorrent.iconset/ (16..512), gatorrent.icns (macOS),
gatorrent_icon.ico (Windows). Qt's ICO plugin is not present on every
platform (notably macOS), so the window icon is built from the PNG
sizes, which load everywhere; the .ico is only a last fallback.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ART = os.path.join(_HERE, "Art")
_SIZES = (16, 32, 64, 128, 256, 512)


def icon_png_paths():
    """Existing PNG icon files, smallest first."""
    paths = []
    for size in _SIZES:
        p = os.path.join(_ART, "gatorrent.iconset", f"icon_{size}x{size}.png")
        if os.path.exists(p):
            paths.append(p)
    if not paths:
        p = os.path.join(_ART, "icon_512.png")
        if os.path.exists(p):
            paths.append(p)
    return paths


def icon_file():
    """Best single icon file for this platform (for packaging/dock)."""
    if sys.platform == "darwin":
        p = os.path.join(_ART, "gatorrent.icns")
        if os.path.exists(p):
            return p
    if sys.platform.startswith("win"):
        p = os.path.join(_ART, "gatorrent_icon.ico")
        if os.path.exists(p):
            return p
    paths = icon_png_paths()
    return paths[-1] if paths else None


def load_qicon():
    """Multi-size QIcon from the PNG set; ICO only if no PNG exists."""
    from PyQt5 import QtGui

    icon = QtGui.QIcon()
    for path in icon_png_paths():
        icon.addFile(path)
    if icon.isNull():
        ico = os.path.join(_ART, "gatorrent_icon.ico")
        if os.path.exists(ico):
            icon = QtGui.QIcon(ico)
    return icon


def apply_app_icon(app=None, window=None):
    """Set window/taskbar icon and, on macOS, the Dock icon. Never raises."""
    try:
        # QIcon/QPixmap before a QGuiApplication exists aborts the
        # process on some Qt builds; it is not a catchable exception.
        # With nothing to apply to and no Qt app, there is no work.
        if app is None and window is None:
            from PyQt5 import QtGui
            if QtGui.QGuiApplication.instance() is None:
                return
        icon = load_qicon()
        if not icon.isNull():
            if app is not None:
                app.setWindowIcon(icon)
            if window is not None:
                window.setWindowIcon(icon)
    except Exception:
        pass
    if sys.platform == "darwin":
        # Running unbundled (python Main.py) the Dock shows the Python
        # icon unless we set the application icon image explicitly.
        try:
            from AppKit import NSApplication, NSImage

            png = os.path.join(_ART, "icon_512.png")
            if os.path.exists(png):
                image = NSImage.alloc().initWithContentsOfFile_(png)
                if image is not None:
                    NSApplication.sharedApplication().setApplicationIconImage_(image)
        except Exception:
            pass
