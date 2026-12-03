#!/usr/bin/env python3
"""
Gatorrent with Server Startup
Launches the VPS server first, then starts the client for proper egg-based downloads
"""

import sys
import os
import time
import subprocess
import threading
import requests
import signal

def check_server_running(host="localhost", port=8080, timeout=5):
    """Check if the VPS server is running and responding"""
    try:
        response = requests.get(f"http://{host}:{port}/api/stats", timeout=timeout)
        return response.status_code == 200
    except:
        return False

def start_vps_server():
    """Start the VPS server in the background"""
    try:
        print("🚀 Starting VPS server...")
        
        # Check if server is already running
        if check_server_running():
            print("✅ VPS server already running on localhost:8080")
            return True
        
        # Try to start the node server
        if os.path.exists("node_server.py"):
            server_process = subprocess.Popen(
                [sys.executable, "node_server.py"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            # Wait for server to start
            print("⏳ Waiting for VPS server to start...")
            for i in range(15):  # Wait up to 15 seconds
                time.sleep(1)
                if check_server_running():
                    print("✅ VPS server started successfully on localhost:8080")
                    return True
                print(f"   Checking server... {i+1}/15")
            
            print("❌ VPS server failed to start within 15 seconds")
            server_process.terminate()
            return False
        else:
            print("❌ node_server.py not found - cannot start VPS server")
            return False
            
    except Exception as e:
        print(f"❌ Failed to start VPS server: {e}")
        return False

def start_client():
    """Start the main Gatorrent client"""
    try:
        print("🐊 Starting Gatorrent client...")
        
        # Import and run the main application
        import Main
        
        print("✅ Gatorrent client started with server integration")
        
    except Exception as e:
        print(f"❌ Failed to start client: {e}")
        sys.exit(1)

def main():
    """Main startup function"""
    print("🐊 Gatorrent Full System Startup")
    print("=" * 50)
    
    # Change to script directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)
    
    # Add current directory to Python path
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    
    # Check for required files
    required_files = ["Main.py", "client_vps_integration.py", "egging_siphon_system.py"]
    missing_files = [f for f in required_files if not os.path.exists(f)]
    
    if missing_files:
        print(f"❌ Missing required files: {', '.join(missing_files)}")
        input("Press Enter to exit...")
        sys.exit(1)
    
    # Start VPS server first
    server_started = start_vps_server()
    
    if not server_started:
        print("\n⚠️  Warning: VPS server not available")
        print("   Client will start but downloads will use native mode instead of eggs")
        print("   This is not recommended - eggs from server are required for proper operation")
        
        response = input("\nContinue anyway? (y/N): ").strip().lower()
        if response not in ['y', 'yes']:
            print("Exiting...")
            sys.exit(0)
    
    print("\n" + "=" * 50)
    
    # Start the client
    start_client()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n🛑 Shutdown requested...")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Startup error: {e}")
        input("Press Enter to exit...")
        sys.exit(1)