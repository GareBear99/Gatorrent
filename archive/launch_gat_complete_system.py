#!/usr/bin/env python3
"""
GAT Complete System Launcher
Final launcher for the complete GAT VPS system including website, economics, and blockchain
"""

import asyncio
import subprocess
import sys
import os
import time
import json
import logging
import signal
import threading
import webbrowser
from datetime import datetime
from typing import Dict, List, Optional
import psutil

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('gat_complete_system.log')
    ]
)
logger = logging.getLogger(__name__)


class GATCompleteSystemLauncher:
    """Launch and manage the complete GAT system with website"""
    
    def __init__(self, config_file: str = "gat_complete_config.json"):
        self.config_file = config_file
        self.config = self.load_or_create_config()
        self.processes = {}
        self.running = False
        self.monitor_thread = None
        
        # System URLs
        self.website_url = f"http://{self.config['website']['host']}:{self.config['website']['port']}"
        
        logger.info("GAT Complete System Launcher initialized")
    
    def load_or_create_config(self) -> Dict:
        """Load or create system configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load config: {e}, using defaults")
        
        # Default complete system configuration
        default_config = {
            "system": {
                "name": "GAT Complete VPS System",
                "version": "1.0.0",
                "environment": "production",
                "auto_start_website": True,
                "auto_start_client_demo": True
            },
            "website": {
                "enabled": True,
                "host": "0.0.0.0",
                "port": 8080,
                "auto_open_browser": True
            },
            "vps_system": {
                "enabled": True,
                "use_existing_launcher": True,
                "config_file": "vps_system_config.json"
            },
            "economics": {
                "enabled": True,
                "bridge_integration": True,
                "auto_distribution": True,
                "blockchain_integration": True
            },
            "client_demo": {
                "enabled": True,
                "count": 3,
                "simulate_bandwidth": True,
                "simulate_siphon": True,
                "siphon_ranges": [0.5, 1.2, 1.8]  # Different siphon percentages
            },
            "monitoring": {
                "enabled": True,
                "check_interval_seconds": 30,
                "restart_failed": True,
                "resource_alerts": True
            }
        }
        
        self.save_config(default_config)
        return default_config
    
    def save_config(self, config: Dict):
        """Save configuration to file"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(config, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save config: {e}")
    
    def check_prerequisites(self) -> bool:
        """Check system prerequisites"""
        logger.info("🔍 Checking system prerequisites...")
        
        # Check Python version
        if sys.version_info < (3, 7):
            logger.error("Python 3.7+ required")
            return False
        
        # Check required files
        required_files = [
            'vps_website_server.py',
            'launch_complete_vps_system.py',
            'client_vps_integration.py'
        ]
        
        missing_files = [f for f in required_files if not os.path.exists(f)]
        if missing_files:
            logger.error(f"Missing required files: {missing_files}")
            return False
        
        # Check system resources
        cpu_count = psutil.cpu_count()
        memory = psutil.virtual_memory()
        memory_gb = memory.total / (1024**3)
        
        if cpu_count < 2:
            logger.warning(f"Low CPU cores: {cpu_count} (recommended: 2+)")
        
        if memory_gb < 2:
            logger.warning(f"Low RAM: {memory_gb:.1f}GB (recommended: 2+GB)")
        
        logger.info("✅ Prerequisites check completed")
        return True
    
    def start_vps_website(self):
        """Start the VPS website server"""
        if not self.config['website']['enabled']:
            logger.info("Website disabled, skipping")
            return None
        
        logger.info("🌐 Starting VPS website server...")
        
        try:
            cmd = [
                sys.executable, 'vps_website_server.py',
                '--host', self.config['website']['host'],
                '--port', str(self.config['website']['port'])
            ]
            
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.getcwd()
            )
            
            self.processes['website'] = {
                'process': process,
                'start_time': time.time(),
                'restart_count': 0,
                'type': 'website'
            }
            
            logger.info(f"✅ Website server started (PID: {process.pid})")
            return process
        
        except Exception as e:
            logger.error(f"❌ Failed to start website server: {e}")
            return None
    
    def start_vps_system(self):
        """Start the VPS backend system"""
        if not self.config['vps_system']['enabled']:
            logger.info("VPS system disabled, skipping")
            return None
        
        logger.info("🏗️ Starting VPS backend system...")
        
        try:
            if self.config['vps_system']['use_existing_launcher']:
                cmd = [
                    sys.executable, 'launch_complete_vps_system.py',
                    '--daemon'
                ]
            else:
                # Alternative direct launch
                cmd = [sys.executable, 'node_server.py']
            
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.getcwd()
            )
            
            self.processes['vps_system'] = {
                'process': process,
                'start_time': time.time(),
                'restart_count': 0,
                'type': 'vps_system'
            }
            
            logger.info(f"✅ VPS system started (PID: {process.pid})")
            return process
        
        except Exception as e:
            logger.error(f"❌ Failed to start VPS system: {e}")
            return None
    
    def start_client_demos(self):
        """Start demo clients for testing"""
        if not self.config['client_demo']['enabled']:
            logger.info("Client demos disabled, skipping")
            return
        
        client_count = self.config['client_demo']['count']
        logger.info(f"🎮 Starting {client_count} demo clients...")
        
        for i in range(client_count):
            try:
                # Get siphon percentage for this client
                siphon_ranges = self.config['client_demo'].get('siphon_ranges', [0.0])
                siphon_percent = siphon_ranges[i % len(siphon_ranges)]
                
                cmd = [
                    sys.executable, 'client_vps_integration.py',
                    '--host', self.config['website']['host'],
                    '--port', str(self.config['website']['port']),
                    '--cli'
                ]
                
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=os.getcwd(),
                    env={**os.environ, 'DEMO_CLIENT': 'true', 'DEMO_SIPHON': str(siphon_percent)}
                )
                
                self.processes[f'client_demo_{i}'] = {
                    'process': process,
                    'start_time': time.time(),
                    'restart_count': 0,
                    'type': 'client_demo',
                    'siphon_percent': siphon_percent
                }
                
                logger.info(f"✅ Demo client {i+1} started (PID: {process.pid}, siphon: {siphon_percent}%)")
                time.sleep(1)  # Brief delay between client starts
            
            except Exception as e:
                logger.error(f"❌ Failed to start demo client {i+1}: {e}")
    
    def open_website_browser(self):
        """Open website in default browser"""
        if not self.config['website'].get('auto_open_browser', True):
            return
        
        logger.info("🌐 Opening website in browser...")
        
        # Wait for website to start
        time.sleep(3)
        
        try:
            webbrowser.open(self.website_url)
            logger.info(f"✅ Opened {self.website_url} in browser")
        except Exception as e:
            logger.error(f"❌ Failed to open browser: {e}")
    
    def monitor_system(self):
        """Monitor system components"""
        if not self.config['monitoring']['enabled']:
            return
        
        check_interval = self.config['monitoring']['check_interval_seconds']
        logger.info(f"👁️ Starting system monitoring (interval: {check_interval}s)")
        
        while self.running:
            try:
                current_time = time.time()
                failed_components = []
                
                # Check each process
                for component_name, process_info in list(self.processes.items()):
                    process = process_info['process']
                    
                    if process.poll() is not None:
                        # Process has died
                        exit_code = process.returncode
                        logger.warning(f"💀 {component_name} died (exit code: {exit_code})")
                        failed_components.append(component_name)
                        
                        # Log any error output
                        try:
                            stdout, stderr = process.communicate(timeout=1)
                            if stderr:
                                logger.error(f"{component_name} stderr: {stderr.decode()}")
                        except:
                            pass
                        
                        # Remove from active processes
                        del self.processes[component_name]
                        
                        # Restart if configured
                        if self.config['monitoring'].get('restart_failed', True):
                            restart_count = process_info.get('restart_count', 0)
                            if restart_count < 3:  # Max 3 restarts
                                logger.info(f"🔄 Restarting {component_name} (attempt {restart_count + 1})")
                                self.restart_component(component_name, process_info['type'], restart_count + 1)
                            else:
                                logger.error(f"❌ Max restart attempts reached for {component_name}")
                
                # Check system resources
                if self.config['monitoring'].get('resource_alerts', True):
                    self.check_system_resources()
                
                time.sleep(check_interval)
            
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                time.sleep(60)
    
    def restart_component(self, component_name: str, component_type: str, restart_count: int):
        """Restart a failed component"""
        try:
            if component_type == 'website':
                process = self.start_vps_website()
            elif component_type == 'vps_system':
                process = self.start_vps_system()
            elif component_type == 'client_demo':
                # For client demos, we don't restart individual ones
                return
            else:
                logger.warning(f"Unknown component type for restart: {component_type}")
                return
            
            if process and component_name in self.processes:
                self.processes[component_name]['restart_count'] = restart_count
        
        except Exception as e:
            logger.error(f"Failed to restart {component_name}: {e}")
    
    def check_system_resources(self):
        """Check system resource usage and alert if high"""
        try:
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=1)
            if cpu_percent > 90:
                logger.warning(f"⚠️ High CPU usage: {cpu_percent:.1f}%")
            
            # Memory usage
            memory = psutil.virtual_memory()
            if memory.percent > 85:
                logger.warning(f"⚠️ High memory usage: {memory.percent:.1f}%")
            
            # Disk usage
            disk = psutil.disk_usage('/')
            if disk.percent > 90:
                logger.warning(f"⚠️ High disk usage: {disk.percent:.1f}%")
        
        except Exception as e:
            logger.error(f"Resource check error: {e}")
    
    def start_complete_system(self):
        """Start the complete GAT system"""
        logger.info("🌟 Starting GAT Complete VPS System...")
        logger.info(f"Environment: {self.config['system']['environment']}")
        
        # Check prerequisites
        if not self.check_prerequisites():
            logger.error("❌ Prerequisites check failed, aborting")
            return False
        
        self.running = True
        
        # Start components in order
        logger.info("🚀 Starting system components...")
        
        # 1. Start VPS backend system first
        self.start_vps_system()
        time.sleep(5)  # Wait for VPS system to initialize
        
        # 2. Start website server
        self.start_vps_website()
        time.sleep(3)  # Wait for website to start
        
        # 3. Start demo clients
        if self.config['system'].get('auto_start_client_demo', True):
            self.start_client_demos()
        
        # 4. Open website in browser
        if self.config['system'].get('auto_start_website', True):
            self.open_website_browser()
        
        # 5. Start monitoring
        if self.config['monitoring']['enabled']:
            self.monitor_thread = threading.Thread(target=self.monitor_system, daemon=True)
            self.monitor_thread.start()
        
        # Print status
        self.print_system_status()
        
        logger.info("🎉 GAT Complete System is running!")
        return True
    
    def shutdown_system(self):
        """Shutdown the complete system"""
        logger.info("🔥 Shutting down GAT Complete System...")
        
        self.running = False
        
        # Stop monitoring
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=5)
        
        # Stop all processes
        for component_name, process_info in list(self.processes.items()):
            process = process_info['process']
            
            logger.info(f"⏹️ Stopping {component_name}...")
            
            try:
                process.terminate()
                try:
                    process.wait(timeout=10)
                    logger.info(f"✅ {component_name} stopped gracefully")
                except subprocess.TimeoutExpired:
                    logger.warning(f"Force killing {component_name}...")
                    process.kill()
                    process.wait()
                    logger.info(f"💀 {component_name} force killed")
            
            except Exception as e:
                logger.error(f"❌ Error stopping {component_name}: {e}")
        
        self.processes.clear()
        logger.info("✅ System shutdown complete")
    
    def print_system_status(self):
        """Print current system status"""
        print("\n" + "="*60)
        print("🐊 GAT COMPLETE SYSTEM STATUS")
        print("="*60)
        
        # System info
        print(f"System: {self.config['system']['name']} v{self.config['system']['version']}")
        print(f"Environment: {self.config['system']['environment']}")
        print(f"Website URL: {self.website_url}")
        
        # Active components
        print(f"\nActive Components ({len(self.processes)}):")
        for component_name, process_info in self.processes.items():
            pid = process_info['process'].pid
            uptime = time.time() - process_info['start_time']
            restart_count = process_info.get('restart_count', 0)
            component_type = process_info.get('type', 'unknown')
            
            status_icon = "✅"
            extra_info = ""
            
            if component_type == 'client_demo':
                siphon = process_info.get('siphon_percent', 0)
                extra_info = f", siphon: {siphon}%"
            
            print(f"  {status_icon} {component_name} ({component_type}): PID {pid}, uptime {uptime:.0f}s, restarts: {restart_count}{extra_info}")
        
        # System resources
        cpu_percent = psutil.cpu_percent()
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        print(f"\nSystem Resources:")
        print(f"  CPU: {cpu_percent:.1f}%")
        print(f"  Memory: {memory.percent:.1f}% ({memory.used // (1024**3):.1f}GB / {memory.total // (1024**3):.1f}GB)")
        print(f"  Disk: {disk.percent:.1f}% ({disk.used // (1024**3):.1f}GB / {disk.total // (1024**3):.1f}GB)")
        
        print(f"\n🌐 Access the GAT Network at: {self.website_url}")
        print("="*60)


def signal_handler(signum, frame, launcher):
    """Handle system signals for graceful shutdown"""
    logger.info(f"Received signal {signum}, initiating shutdown...")
    launcher.shutdown_system()
    sys.exit(0)


def main():
    """Main launcher function"""
    import argparse
    
    parser = argparse.ArgumentParser(description="GAT Complete VPS System Launcher")
    parser.add_argument("--config", default="gat_complete_config.json", help="Configuration file path")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--no-browser", action="store_true", help="Don't auto-open browser")
    parser.add_argument("--no-clients", action="store_true", help="Don't start demo clients")
    parser.add_argument("--status", action="store_true", help="Show system status")
    
    args = parser.parse_args()
    
    # Create launcher
    launcher = GATCompleteSystemLauncher(args.config)
    
    # Apply command line overrides
    if args.no_browser:
        launcher.config['website']['auto_open_browser'] = False
        launcher.config['system']['auto_start_website'] = False
    
    if args.no_clients:
        launcher.config['client_demo']['enabled'] = False
        launcher.config['system']['auto_start_client_demo'] = False
    
    # Set up signal handlers
    signal.signal(signal.SIGINT, lambda s, f: signal_handler(s, f, launcher))
    signal.signal(signal.SIGTERM, lambda s, f: signal_handler(s, f, launcher))
    
    try:
        if args.status:
            # Show status only
            launcher.print_system_status()
            return
        
        # Start the complete system
        success = launcher.start_complete_system()
        if not success:
            logger.error("Failed to start complete system")
            sys.exit(1)
        
        if args.daemon:
            # Run as daemon
            logger.info("Running in daemon mode...")
            try:
                while launcher.running:
                    time.sleep(60)
                    # Periodic status update
                    if launcher.running:
                        logger.info(f"System running: {len(launcher.processes)} components active")
            except KeyboardInterrupt:
                pass
        else:
            # Interactive mode
            print(f"\n🎮 GAT Complete System is running! Commands:")
            print(f"  'status' - Show system status")
            print(f"  'open' - Open website in browser")
            print(f"  'restart [component]' - Restart component")
            print(f"  'quit' - Shutdown system")
            
            while launcher.running:
                try:
                    command = input("\n> ").strip().lower()
                    
                    if command == 'quit':
                        break
                    elif command == 'status':
                        launcher.print_system_status()
                    elif command == 'open':
                        launcher.open_website_browser()
                    elif command.startswith('restart'):
                        parts = command.split()
                        if len(parts) > 1:
                            component = parts[1]
                            if component in launcher.processes:
                                launcher.restart_component(component, launcher.processes[component]['type'], 0)
                            else:
                                print(f"Component '{component}' not found")
                        else:
                            print("Usage: restart <component_name>")
                    elif command == 'help':
                        print("Available commands: status, open, restart <component>, quit, help")
                    elif command:
                        print(f"Unknown command: {command}")
                
                except KeyboardInterrupt:
                    print("\nUse 'quit' to shutdown gracefully")
                except EOFError:
                    break
        
        # Shutdown
        launcher.shutdown_system()
    
    except Exception as e:
        logger.error(f"Launcher error: {e}")
        if 'launcher' in locals():
            launcher.shutdown_system()
        sys.exit(1)


if __name__ == "__main__":
    main()