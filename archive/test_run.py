#!/usr/bin/env python3
"""
Gatorrent Test Runner
Quick launch options for testing and development
"""

import sys
import os

def show_help():
    """Show available launch options"""
    print("🐊 Gatorrent Test Runner")
    print("=" * 40)
    print("Available launch options:")
    print()
    print("  python3 test_run.py normal     - Full startup with splash screen")
    print("  python3 test_run.py test       - Skip splash, direct to main app")
    print("  python3 test_run.py full-test  - Full test mode with logger")
    print("  python3 test_run.py splash     - Test splash screen only")
    print("  python3 test_run.py no-deps    - Skip all dependency checking")
    print()
    print("Or use Main.py directly:")
    print("  python3 Main.py                - Normal startup")
    print("  python3 Main.py --test         - Skip splash screen")
    print("  python3 Main.py --full-test    - Full test mode with logger")
    print("  python3 Main.py --no-splash    - Skip splash screen")
    print("  python3 Main.py --skip-splash  - Skip splash screen")
    print()

def main():
    if len(sys.argv) < 2:
        show_help()
        return
    
    mode = sys.argv[1].lower()
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)
    
    if mode == "help" or mode == "-h" or mode == "--help":
        show_help()
        
    elif mode == "normal":
        print("🐊 Launching Gatorrent with full startup...")
        os.system("python3 Main.py")
        
    elif mode == "test" or mode == "quick":
        print("🐊 Launching Gatorrent directly (no splash)...")
        os.system("python3 Main.py --test")
        
    elif mode == "full-test":
        print("🐊 Launching Gatorrent in FULL TEST MODE with logger...")
        os.system("python3 Main.py --full-test")
        
    elif mode == "splash":
        print("🐊 Testing splash screen only...")
        os.system("python3 startup_splash.py")
        
    elif mode == "no-deps":
        print("🐊 Launching without dependency checking...")
        os.system("python3 Main.py --no-splash")
        
    else:
        print(f"❌ Unknown mode: {mode}")
        print()
        show_help()

if __name__ == "__main__":
    main()