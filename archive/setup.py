#!/usr/bin/env python3
"""
Gatorrent Setup Script
Automatically installs all dependencies in a virtual environment
"""

import os
import sys
import subprocess
import platform
import venv
from pathlib import Path

def get_python_executable():
    """Get the appropriate Python executable for this system"""
    if platform.system() == "Windows":
        return "python"
    else:
        # Try python3 first, fallback to python
        try:
            subprocess.run([sys.executable, "--version"], check=True, capture_output=True)
            return sys.executable
        except:
            return "python3"

def create_virtual_environment():
    """Create a virtual environment in the local directory"""
    venv_path = Path("venv")
    
    if venv_path.exists():
        print("Virtual environment already exists. Removing old one...")
        import shutil
        shutil.rmtree(venv_path)
    
    print("Creating virtual environment...")
    venv.create(venv_path, with_pip=True)
    
    return venv_path

def get_venv_python(venv_path):
    """Get the Python executable path inside the virtual environment"""
    if platform.system() == "Windows":
        return venv_path / "Scripts" / "python.exe"
    else:
        return venv_path / "bin" / "python"

def get_venv_pip(venv_path):
    """Get the pip executable path inside the virtual environment"""
    if platform.system() == "Windows":
        return venv_path / "Scripts" / "pip.exe"
    else:
        return venv_path / "bin" / "pip"

def install_system_dependencies():
    """Install system-level dependencies based on the platform"""
    system = platform.system()
    
    if system == "Darwin":  # macOS
        print("Checking for Homebrew and VLC...")
        try:
            # Check if VLC is installed
            subprocess.run(["which", "vlc"], check=True, capture_output=True)
            print("✓ VLC found")
        except subprocess.CalledProcessError:
            print("VLC not found. Please install VLC from https://www.videolan.org/vlc/")
            print("Or use Homebrew: brew install --cask vlc")
    
    elif system == "Linux":
        print("Please ensure you have the following packages installed:")
        print("Ubuntu/Debian: sudo apt-get install python3-dev python3-pip vlc libtorrent-dev")
        print("Fedora/RHEL: sudo dnf install python3-devel python3-pip vlc libtorrent-devel")
        print("Arch: sudo pacman -S python python-pip vlc libtorrent")
    
    elif system == "Windows":
        print("Please ensure you have VLC installed from https://www.videolan.org/vlc/")
        print("Python dependencies will be installed automatically.")

def install_python_dependencies(venv_path):
    """Install Python dependencies in the virtual environment"""
    pip_path = get_venv_pip(venv_path)
    
    print("Upgrading pip...")
    subprocess.run([str(pip_path), "install", "--upgrade", "pip"], check=True)
    
    print("Installing Python dependencies...")
    subprocess.run([str(pip_path), "install", "-r", "requirements.txt"], check=True)
    
    print("✓ All Python dependencies installed successfully!")

def create_run_scripts(venv_path):
    """Create platform-specific run scripts"""
    python_path = get_venv_python(venv_path)
    
    # Create run script for Unix-like systems (macOS, Linux)
    unix_script = """#!/bin/bash
# Gatorrent Run Script for Unix-like systems
cd "$(dirname "$0")"
export PYTHONPATH="$(pwd):$PYTHONPATH"
./venv/bin/python Main.py "$@"
"""
    
    with open("run.sh", "w") as f:
        f.write(unix_script)
    
    # Make it executable
    if platform.system() != "Windows":
        os.chmod("run.sh", 0o755)
    
    # Create Windows batch script
    windows_script = """@echo off
REM Gatorrent Run Script for Windows
cd /d "%~dp0"
set PYTHONPATH=%cd%;%PYTHONPATH%
venv\\Scripts\\python.exe Main.py %*
"""
    
    with open("run.bat", "w") as f:
        f.write(windows_script)
    
    print("✓ Run scripts created: run.sh (Unix) and run.bat (Windows)")

def main():
    """Main setup function"""
    print("=" * 50)
    print("Gatorrent Setup")
    print("=" * 50)
    
    # Check Python version
    if sys.version_info < (3, 8):
        print("Error: Python 3.8 or higher is required!")
        sys.exit(1)
    
    print(f"Python version: {sys.version}")
    print(f"Platform: {platform.system()} {platform.release()}")
    
    try:
        # Install system dependencies
        install_system_dependencies()
        
        # Create virtual environment
        venv_path = create_virtual_environment()
        
        # Install Python dependencies
        install_python_dependencies(venv_path)
        
        # Create run scripts
        create_run_scripts(venv_path)
        
        print("\n" + "=" * 50)
        print("Setup completed successfully!")
        print("=" * 50)
        print("\nTo run the application:")
        
        if platform.system() == "Windows":
            print("Windows: run.bat")
        else:
            print("macOS/Linux: ./run.sh")
        
        print("\nOr manually:")
        python_path = get_venv_python(venv_path)
        print(f"{python_path} Main.py")
        
    except subprocess.CalledProcessError as e:
        print(f"Error during setup: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()