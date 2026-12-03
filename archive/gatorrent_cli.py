#!/usr/bin/env python3
"""
Gatorrent CLI - Command-line tool to manage downloads when GUI is frozen
"""
import json
import os
import sys

CONFIG_PATH = os.path.expanduser("~/.gatorrent/gatorrent_config.json")

def load_config():
    """Load Gatorrent config"""
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, 'r') as f:
            return json.load(f)
    return {}

def save_config(cfg):
    """Save Gatorrent config"""
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, 'w') as f:
        json.dump(cfg, f, indent=2)

def list_downloads():
    """List all downloads"""
    cfg = load_config()
    downloads = cfg.get('downloads', [])
    
    if not downloads:
        print("No downloads found")
        return
    
    print(f"\n{'#':<4} {'Name':<40} {'Status':<15} {'Type':<15}")
    print("-" * 80)
    
    for i, dl in enumerate(downloads):
        name = dl.get('name', 'Unnamed')[:40]
        stopped = dl.get('stopped', False)
        dl_type = dl.get('type', 'torrent')
        status = "STOPPED" if stopped else "ACTIVE"
        
        print(f"{i:<4} {name:<40} {status:<15} {dl_type:<15}")
    
    print()

def stop_download(index):
    """Stop a download by index"""
    cfg = load_config()
    downloads = cfg.get('downloads', [])
    
    if 0 <= index < len(downloads):
        downloads[index]['stopped'] = True
        save_config(cfg)
        print(f"✓ Stopped download #{index}: {downloads[index].get('name', 'Unnamed')}")
    else:
        print(f"✗ Invalid index: {index}")

def resume_download(index):
    """Resume a download by index"""
    cfg = load_config()
    downloads = cfg.get('downloads', [])
    
    if 0 <= index < len(downloads):
        downloads[index]['stopped'] = False
        save_config(cfg)
        print(f"✓ Resumed download #{index}: {downloads[index].get('name', 'Unnamed')}")
    else:
        print(f"✗ Invalid index: {index}")

def remove_download(index):
    """Remove a download by index"""
    cfg = load_config()
    downloads = cfg.get('downloads', [])
    
    if 0 <= index < len(downloads):
        removed = downloads.pop(index)
        save_config(cfg)
        print(f"✓ Removed download #{index}: {removed.get('name', 'Unnamed')}")
    else:
        print(f"✗ Invalid index: {index}")

def stop_all():
    """Stop all downloads"""
    cfg = load_config()
    downloads = cfg.get('downloads', [])
    
    for dl in downloads:
        dl['stopped'] = True
    
    save_config(cfg)
    print(f"✓ Stopped all {len(downloads)} downloads")

def resume_all():
    """Resume all non-finished downloads"""
    cfg = load_config()
    downloads = cfg.get('downloads', [])
    
    resumed_count = 0
    for dl in downloads:
        # Only resume if not finished/completed
        # Check for completion indicators
        is_finished = (
            dl.get('progress', 0) >= 100 or
            dl.get('completed', False) or
            dl.get('status') == 'completed'
        )
        
        if not is_finished and dl.get('stopped', False):
            dl['stopped'] = False
            resumed_count += 1
    
    save_config(cfg)
    print(f"✓ Resumed {resumed_count} non-finished downloads (out of {len(downloads)} total)")

def clear_all():
    """Remove all downloads"""
    cfg = load_config()
    count = len(cfg.get('downloads', []))
    cfg['downloads'] = []
    save_config(cfg)
    print(f"✓ Cleared all {count} downloads")

def show_help():
    """Show help message"""
    print("""
Gatorrent CLI - Manage downloads from command line

Usage: python gatorrent_cli.py <command> [args]

Commands:
  list                  List all downloads
  stop <index>          Stop download at index
  resume <index>        Resume download at index
  remove <index>        Remove download at index
  stop-all              Stop all downloads
  resume-all            Resume all downloads
  clear                 Remove all downloads (WARNING: irreversible)
  help                  Show this help

Examples:
  python gatorrent_cli.py list
  python gatorrent_cli.py stop 0
  python gatorrent_cli.py resume 2
  python gatorrent_cli.py stop-all
""")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        show_help()
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    if command == "list":
        list_downloads()
    elif command == "stop":
        if len(sys.argv) < 3:
            print("✗ Usage: stop <index>")
            sys.exit(1)
        stop_download(int(sys.argv[2]))
    elif command == "resume":
        if len(sys.argv) < 3:
            print("✗ Usage: resume <index>")
            sys.exit(1)
        resume_download(int(sys.argv[2]))
    elif command == "remove":
        if len(sys.argv) < 3:
            print("✗ Usage: remove <index>")
            sys.exit(1)
        remove_download(int(sys.argv[2]))
    elif command == "stop-all":
        stop_all()
    elif command == "resume-all":
        resume_all()
    elif command == "clear":
        response = input("⚠️  This will remove ALL downloads. Are you sure? (yes/no): ")
        if response.lower() == "yes":
            clear_all()
        else:
            print("Cancelled")
    elif command == "help":
        show_help()
    else:
        print(f"✗ Unknown command: {command}")
        show_help()
        sys.exit(1)
