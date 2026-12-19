#!/usr/bin/env python3
"""Create ./venv and install Gatorrent's declared requirements.

This is the setup path README.md promises. It installs only the
packages listed in requirements.txt, into a virtual environment beside
this file, and prints the exact launch command for the platform. It
does not download VLC, libtorrent system libraries, or anything else;
those remain documented system prerequisites.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def venv_python():
    if os.name == "nt":
        return os.path.join(HERE, "venv", "Scripts", "python.exe")
    return os.path.join(HERE, "venv", "bin", "python")


def main():
    py = venv_python()
    if not os.path.exists(py):
        print("Creating virtual environment in ./venv ...")
        subprocess.check_call([sys.executable, "-m", "venv", os.path.join(HERE, "venv")])
    print("Installing requirements.txt into ./venv ...")
    subprocess.check_call([py, "-m", "pip", "install", "--upgrade", "pip"])
    subprocess.check_call([py, "-m", "pip", "install", "-r", os.path.join(HERE, "requirements.txt")])
    if os.name == "nt":
        print("Done. Launch with: run.bat")
    else:
        print("Done. Launch with: ./run.sh")
    print("Note: VLC (system install) is still required for video playback;")
    print("torrent support needs libtorrent available to the venv python.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
