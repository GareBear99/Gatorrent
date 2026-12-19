@echo off
rem Gatorrent Windows launcher. Uses .\venv when present (created by
rem setup.py), otherwise falls back to the system python with a clear
rem message. VLC must be installed separately for video playback.
setlocal
cd /d "%~dp0"
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" Main.py %*
) else (
    echo No virtual environment found. Run: python setup.py
    echo Falling back to system python...
    python Main.py %*
)
endlocal
