# Gatorrent Launcher

## Desktop Shortcut

A desktop shortcut named "Gatorrent" has been created on your Desktop. Simply double-click it to launch Gatorrent.

## Files Created

1. **Gatorrent.app** - The main application bundle (located in this directory)
2. **launch_gatorrent.sh** - Shell script that activates the conda environment and runs Gatorrent
3. **Gatorrent_Launcher.scpt** - AppleScript that launches without showing terminal
4. **Desktop/Gatorrent** - Alias/shortcut on your desktop

## How It Works

- Double-clicking the Gatorrent app or desktop shortcut will:
  1. Activate the `gatorrent` conda environment
  2. Launch the Gatorrent GUI
  3. Close the terminal window (no terminal prompt)
  4. Run silently in the background

## Troubleshooting

If the app doesn't launch:

1. Make sure the conda environment exists:
   ```bash
   conda env list | grep gatorrent
   ```

2. Make sure the launch script is executable:
   ```bash
   chmod +x launch_gatorrent.sh
   ```

3. Test the launcher manually:
   ```bash
   ./launch_gatorrent.sh
   ```

4. Check system logs for errors:
   ```bash
   log show --predicate 'processImagePath contains "Gatorrent"' --last 5m
   ```

## Manual Launch

You can still launch Gatorrent from the terminal if needed:

```bash
source /Users/TheRustySpoon/miniconda3/bin/activate gatorrent
cd /Users/TheRustySpoon/Desktop/Projects/gatorrent/gatorrent_full_ui_with_qr
python Main.py
```

## Changes Made

- Removed terminal prompt for optional dependencies
- Optional dependencies are now handled by the splash screen
- App launches silently without blocking terminal
