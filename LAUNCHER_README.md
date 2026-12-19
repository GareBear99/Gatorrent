# Gatorrent Launcher

The supported source launch paths are:

- macOS/Linux: `python3 setup.py` once, then `./run.sh`
  (`launch_gatorrent.sh` and `launch_with_webengine.sh` are shims
  over `run.sh`).
- Windows: `python setup.py` once, then `run.bat`. The Windows path
  is a source/build kit; no Windows binary has been tested yet.

There is no bundled desktop shortcut or conda environment in this
tree. Packaged builds (macOS Intel DMG, Linux tarball) are produced
separately and only on Gary's explicit approval; see README.md.
VLC must be installed separately for video playback.
