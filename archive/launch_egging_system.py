#!/usr/bin/env python3
"""
Launch Self-Sustaining Egging System
Complete launcher for the integrated egging VPS server with client simulation
"""

import os
import sys
import time
import signal
import asyncio
import logging
import threading
import subprocess
from typing import List, Dict, Optional
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class EggingSystemLauncher:
    """Complete launcher for the self-sustaining egging system"""
    
    def __init__(self):
        self.project_dir = Path(__file__).parent
        self.processes = []
        self.running = False
        
        logger.info("🚀 Egging System Launcher initialized")
        logger.info(f"   📂 Project directory: {self.project_dir}")
    
    def check_dependencies(self) -> bool:
        """Check if all required files and dependencies exist"""
        required_files = [
            "self_sustaining_egging_system.py",
            "integrated_egging_vps_server.py",
            "egging_client.py"
        ]
        
        missing_files = []
        for file_name in required_files:
            file_path = self.project_dir / file_name
            if not file_path.exists():
                missing_files.append(file_name)
        
        if missing_files:
            logger.error(f"❌ Missing required files: {missing_files}")
            return False
        
        # Check Python packages
        required_packages = ["flask", "requests", "asyncio"]
        missing_packages = []
        
        for package in required_packages:
            try:
                __import__(package)
            except ImportError:
                missing_packages.append(package)
        
        if missing_packages:
            logger.warning(f"⚠️ Missing optional packages (may cause issues): {missing_packages}")
            logger.info("   Run: pip install flask requests")
        
        logger.info("✅ Dependencies check completed")
        return True
    
    def start_integrated_server(self) -> subprocess.Popen:
        """Start the integrated egging VPS server"""
        logger.info("🌐 Starting integrated egging VPS server...")
        
        server_script = self.project_dir / "integrated_egging_vps_server.py"
        process = subprocess.Popen(
            [sys.executable, str(server_script)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        self.processes.append(('server', process))
        logger.info(f"   ✅ Server started (PID: {process.pid})")
        logger.info(f"   🌐 Web interface: http://localhost:8084")
        
        return process
    
    def start_client_simulation(self, num_clients: int = 3, duration: int = 300) -> List[subprocess.Popen]:
        """Start multiple client simulations"""
        logger.info(f"👥 Starting {num_clients} client simulations...")
        
        client_processes = []
        client_script = self.project_dir / "egging_client.py"
        
        for i in range(num_clients):
            logger.info(f"   🥚 Starting client {i+1}/{num_clients}")
            
            process = subprocess.Popen(
                [sys.executable, str(client_script), 'simulate', str(duration)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            client_processes.append(process)
            self.processes.append((f'client_{i+1}', process))
            
            # Small delay between starting clients
            time.sleep(2)
        
        logger.info(f"   ✅ All {num_clients} clients started")
        return client_processes
    
    def monitor_processes(self):
        """Monitor running processes and log output"""
        logger.info("📊 Starting process monitoring...")
        
        while self.running:
            for name, process in self.processes:
                if process.poll() is None:  # Process still running
                    try:
                        # Non-blocking read of output
                        output = process.stdout.readline()
                        if output:
                            logger.info(f"[{name}] {output.strip()}")
                    except Exception as e:
                        logger.warning(f"⚠️ Error reading output from {name}: {e}")
                else:
                    # Process terminated
                    if name == 'server':
                        logger.error(f"❌ Server process terminated unexpectedly!")
                        self.running = False
                        break
                    else:
                        logger.info(f"✅ {name} completed")
            
            time.sleep(0.5)
    
    def setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        def signal_handler(signum, frame):
            logger.info(f"🛑 Received signal {signum}, shutting down...")
            self.shutdown()
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    def shutdown(self):
        """Graceful shutdown of all processes"""
        logger.info("🛑 Shutting down egging system...")
        self.running = False
        
        for name, process in self.processes:
            if process.poll() is None:  # Still running
                logger.info(f"   Terminating {name} (PID: {process.pid})")
                try:
                    process.terminate()
                    # Wait up to 5 seconds for graceful termination
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    logger.warning(f"   Force killing {name}")
                    process.kill()
                except Exception as e:
                    logger.error(f"   Error terminating {name}: {e}")
        
        logger.info("✅ All processes terminated")
    
    def run_system(self, num_clients: int = 3, duration: int = 300, monitor_only: bool = False):
        """Run the complete egging system"""
        logger.info("🔄 Launching Self-Sustaining Egging System")
        logger.info("=" * 60)
        logger.info(f"   👥 Clients: {num_clients}")
        logger.info(f"   ⏱️ Duration: {duration} seconds ({duration/60:.1f} minutes)")
        logger.info(f"   📊 Monitoring: {'Yes' if monitor_only else 'Full system'}")
        logger.info("=" * 60)
        
        if not self.check_dependencies():
            logger.error("❌ Dependency check failed")
            return False
        
        self.setup_signal_handlers()
        self.running = True
        
        try:
            # Start integrated server
            server_process = self.start_integrated_server()
            
            # Wait for server to start up
            logger.info("⏳ Waiting for server to start...")
            time.sleep(5)
            
            if not monitor_only:
                # Start client simulations
                client_processes = self.start_client_simulation(num_clients, duration)
                
                # Start monitoring in a separate thread
                monitor_thread = threading.Thread(target=self.monitor_processes)
                monitor_thread.daemon = True
                monitor_thread.start()
                
                logger.info("🎮 System running! Press Ctrl+C to stop")
                logger.info(f"📡 View web interface at: http://localhost:8084")
                
                # Wait for clients to complete or user interruption
                try:
                    for process in client_processes:
                        process.wait()
                    
                    logger.info("🏁 All client simulations completed")
                    
                except KeyboardInterrupt:
                    logger.info("⚠️ User requested shutdown")
                
            else:
                # Just monitor the server
                logger.info("📊 Monitoring server only. Press Ctrl+C to stop")
                logger.info(f"📡 View web interface at: http://localhost:8084")
                
                try:
                    # Keep monitoring until interrupted
                    monitor_thread = threading.Thread(target=self.monitor_processes)
                    monitor_thread.daemon = True
                    monitor_thread.start()
                    
                    while self.running:
                        time.sleep(1)
                        
                except KeyboardInterrupt:
                    logger.info("⚠️ User requested shutdown")
            
        except Exception as e:
            logger.error(f"❌ System error: {e}")
            
        finally:
            self.shutdown()
        
        logger.info("🎉 Self-Sustaining Egging System shutdown complete")
        return True

def print_banner():
    """Print system banner"""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║  🥚 SELF-SUSTAINING EGGING POWER SYSTEM 🥚                 ║
║                                                              ║
║  ♻️  78% Power Recycling    💰 11.33% VPS Allocation       ║
║  🔗 Hash-Backed Downloads   📊 Real-Time Monitoring        ║
║  🎯 Proof-of-Bandwidth-Work 🌐 Web Interface              ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)

def main():
    """Main launcher function"""
    print_banner()
    
    # Parse command line arguments
    import argparse
    parser = argparse.ArgumentParser(description='Launch Self-Sustaining Egging System')
    parser.add_argument('--clients', '-c', type=int, default=3, 
                       help='Number of client simulations to run (default: 3)')
    parser.add_argument('--duration', '-d', type=int, default=300,
                       help='Duration of simulation in seconds (default: 300)')
    parser.add_argument('--server-only', '-s', action='store_true',
                       help='Run server only, no client simulations')
    parser.add_argument('--test', '-t', action='store_true',
                       help='Run quick system test')
    
    args = parser.parse_args()
    
    launcher = EggingSystemLauncher()
    
    if args.test:
        # Run quick test
        logger.info("🧪 Running quick system test...")
        success = launcher.run_system(num_clients=1, duration=30, monitor_only=False)
        if success:
            logger.info("✅ Quick test completed successfully")
        else:
            logger.error("❌ Quick test failed")
    elif args.server_only:
        # Run server only
        logger.info("🌐 Running server only...")
        launcher.run_system(num_clients=0, duration=0, monitor_only=True)
    else:
        # Run full system
        launcher.run_system(
            num_clients=args.clients, 
            duration=args.duration, 
            monitor_only=False
        )

if __name__ == "__main__":
    main()