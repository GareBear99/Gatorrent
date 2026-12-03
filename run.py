#!/usr/bin/env python3
"""
Gatorrent Launcher (run.sh is the supported launch path; this file is the
Python entry point for `python3 run.py`).

Phase 6: the old version did `import Main`, which never runs the app —
Main.py's startup lives under `if __name__ == "__main__":`. This runs
Main.py as __main__ instead (same as `python3 Main.py`).
"""

import os
import runpy
import sys


def main():
    """Main launcher function"""
    # Change to the directory containing the script
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    # Add the current directory to Python path
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)

    main_path = os.path.join(script_dir, "Main.py")
    # Preserve argv as if Main.py had been launched directly.
    sys.argv = [main_path] + sys.argv[1:]
    try:
        runpy.run_path(main_path, run_name="__main__")
    except ImportError as e:
        print(f"❌ Error importing Main application: {e}")
        print("Please ensure all required files are in the same directory.")
        sys.exit(1)
    except SystemExit:
        raise  # Main.py exits with its own code; preserve it
    except Exception as e:
        print(f"❌ Error starting Gatorrent: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
