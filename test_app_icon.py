"""App icon: PNG set present, platform file resolves, loader never raises."""
import os
import struct

import app_icon


def _png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", path
    return struct.unpack(">II", head[16:24])


def main():
    paths = app_icon.icon_png_paths()
    assert len(paths) == 6, paths
    for path, size in zip(paths, (16, 32, 64, 128, 256, 512)):
        assert _png_size(path) == (size, size), (path, _png_size(path))
    assert os.path.exists(app_icon.icon_file())
    for name in ("icon_512.png", "gatorrent.icns", "gatorrent_icon.ico"):
        assert os.path.getsize(os.path.join(app_icon._ART, name)) > 0, name
    # apply with no Qt objects must not raise (headless/no-display safe)
    app_icon.apply_app_icon()
    print("test_app_icon: PASS (6 PNG sizes, icns+ico present, apply safe)")


if __name__ == "__main__":
    main()
