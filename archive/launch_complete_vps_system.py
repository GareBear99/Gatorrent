#!/usr/bin/env python3
"""
Complete VPS System Launcher
Launch script for the complete GAT torrent system with economics, blockchain, and VPS integration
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
from datetime import datetime
from typing import Dict, List, Optional
import psutil

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(name)s] %(levelname)s: %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('vps_system.log')
    ]
)
logger = logging.getLogger(__name__)


class VPSSystemLauncher:
    """Launch and manage the complete VPS system"""
    
    def __init__(self, config_file: str = "vps_system_config.json"):
        self.config_file = config_file
        self.config = self.load_or_create_config()
        self.processes = {}
        self.running = False
        self.monitor_thread = None
        
        # Component paths
        self.component_paths = {
            'node_server': 'node_server.py',
            'egging_server': 'integrated_egging_server.py',
            'economics_bridge': 'GAT_Coin/integrated_economics_bridge.py',
            'wallet_app': 'GAT_Coin/gat_wallet_app.py',
            'blockchain_integration': 'GAT_Coin/blockchain_integration.py'
        }
        
        logger.info("VPS System Launcher initialized")
    
    def load_or_create_config(self) -> Dict:
        """Load configuration or create default"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to load config: {e}, using defaults")
        
        # Default configuration
        default_config = {
            "system": {
                "environment": "production",
                "vps_configuration": {
                    "server_specs": {
                        "cpu_cores": 4,
                        "ram_gb": 8,
                        "bandwidth_mbps": 1000,
                        "storage_gb": 500
                    },
                    "vps_burnage": {
                        "percentage": 11.33,
                        "max_client_siphon_percentage": 2.0,
                        "max_client_siphon_absolute_mbps": 5.0
                    }
                }
            },
            "components": {
                "node_server": {
                    "enabled": True,
                    "port": 8080,
                    "max_clients": 1000,
                    "heartbeat_interval": 30,
                    "economics_integration": True
                },
                "egging_server": {
                    "enabled": True,
                    "port": 8081,
                    "max_queue_size": 10000,
                    "worker_threads": 4,
                    "retry_attempts": 3
                },
                "economics_bridge": {
                    "enabled": True,
                    "auto_distribution": True,
                    "distribution_interval_minutes": 5,
                    "min_distribution_thresholds": {
                        "DINO": 5.0,
                        "CROC": 2.0,
                        "GREEN_EGG": 10.0
                    }
                },
                "wallet_app": {
                    "enabled": False,  # Disable GUI on VPS by default
                    "auto_startup": False
                },
                "blockchain_integration": {
                    "enabled": True,
                    "network": {
                        "rpc_url": "http://localhost:8545",
                        "chain_id": 1337
                    }
                }
            },
            "monitoring": {
                "enabled": True,
                "check_interval_seconds": 60,
                "restart_failed_components": True,
                "resource_monitoring": {
                    "cpu_threshold_percent": 90,
                    "memory_threshold_percent": 85,
                    "disk_threshold_percent": 90
                }
            },
            "logging": {
                "level": "INFO",
                "file_rotation": True,
                "max_log_size_mb": 100,
                "backup_count": 5
            }
        }
        
        # Save default config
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
        missing_files = []
        for component, path in self.component_paths.items():
            if not os.path.exists(path):
                missing_files.append(path)
        
        if missing_files:
            logger.error(f"Missing required files: {missing_files}")
            return False
        
        # Check system resources
        vps_specs = self.config['system']['vps_configuration']['server_specs']
        
        # CPU check
        cpu_count = psutil.cpu_count()
        if cpu_count < vps_specs['cpu_cores']:
            logger.warning(f"CPU cores: {cpu_count} (recommended: {vps_specs['cpu_cores']})")
        
        # Memory check
        memory = psutil.virtual_memory()
        memory_gb = memory.total / (1024**3)
        if memory_gb < vps_specs['ram_gb']:
            logger.warning(f"RAM: {memory_gb:.1f}GB (recommended: {vps_specs['ram_gb']}GB)")
        
        # Disk check
        disk = psutil.disk_usage('/')
        disk_gb = disk.total / (1024**3)
        if disk_gb < vps_specs['storage_gb']:
            logger.warning(f"Storage: {disk_gb:.1f}GB (recommended: {vps_specs['storage_gb']}GB)")
        
        logger.info("✅ Prerequisites check completed")
        return True
    
    def start_component(self, component_name: str) -> Optional[subprocess.Popen]:
        """Start a system component"""
        if component_name not in self.component_paths:
            logger.error(f"Unknown component: {component_name}")
            return None
        
        component_config = self.config['components'][component_name]
        if not component_config.get('enabled', True):
            logger.info(f"Component {component_name} is disabled, skipping")
            return None
        
        script_path = self.component_paths[component_name]
        
        # Build command with environment variables
        env = os.environ.copy()
        env.update({
            'VPS_MODE': 'true',
            'VPS_CONFIG': json.dumps(self.config['system']['vps_configuration']),
            'COMPONENT_CONFIG': json.dumps(component_config)
        })
        
        try:
            logger.info(f"🚀 Starting {component_name}...")
            
            # Special handling for different components
            cmd = [sys.executable, script_path]
            
            if component_name == 'node_server':
                cmd.extend(['--vps-mode', '--port', str(component_config['port'])])
            elif component_name == 'egging_server':
                cmd.extend(['--port', str(component_config['port'])])
            elif component_name == 'wallet_app' and component_config.get('enabled'):
                # Only start wallet app if specifically enabled and display available
                if not os.environ.get('DISPLAY'):
                    logger.warning("No display available for wallet app, skipping")
                    return None
            
            process = subprocess.Popen(
                cmd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.getcwd()
            )
            
            self.processes[component_name] = {
                'process': process,
                'start_time': time.time(),
                'restart_count': 0
            }
            
            logger.info(f"✅ {component_name} started (PID: {process.pid})")
            return process
        
        except Exception as e:
            logger.error(f"❌ Failed to start {component_name}: {e}")
            return None
    
    def stop_component(self, component_name: str):
        """Stop a system component"""
        if component_name not in self.processes:
            return
        
        process_info = self.processes[component_name]
        process = process_info['process']
        
        try:
            logger.info(f"⏹️  Stopping {component_name}...")
            
            # Try graceful shutdown first
            process.terminate()
            
            # Wait for graceful shutdown
            try:
                process.wait(timeout=10)
                logger.info(f"✅ {component_name} stopped gracefully")
            except subprocess.TimeoutExpired:
                # Force kill if needed
                logger.warning(f"Force killing {component_name}...")
                process.kill()
                process.wait()
                logger.info(f"💀 {component_name} force killed")
        
        except Exception as e:
            logger.error(f"❌ Error stopping {component_name}: {e}")
        
        finally:
            del self.processes[component_name]
    
    def start_all_components(self):
        """Start all enabled components"""
        logger.info("🚀 Starting all system components...")
        
        # Start components in dependency order
        component_order = [
            'egging_server',
            'economics_bridge', 
            'blockchain_integration',
            'node_server',
            'wallet_app'
        ]
        
        for component in component_order:
            if self.config['components'][component].get('enabled', True):
                self.start_component(component)
                time.sleep(2)  # Brief delay between starts
        
        logger.info("✅ All components started")
    
    def stop_all_components(self):
        """Stop all running components"""
        logger.info("⏹️  Stopping all system components...")
        
        # Stop in reverse order
        for component_name in list(self.processes.keys())[::-1]:
            self.stop_component(component_name)
            time.sleep(1)
        
        logger.info("✅ All components stopped")
    
    def monitor_components(self):
        """Monitor component health and restart if needed"""
        monitoring_config = self.config['monitoring']
        check_interval = monitoring_config.get('check_interval_seconds', 60)
        
        logger.info(f"👁️  Starting component monitoring (interval: {check_interval}s)")
        
        while self.running:
            try:
                current_time = time.time()
                
                # Check each running component
                for component_name, process_info in list(self.processes.items()):
                    process = process_info['process']
                    
                    # Check if process is still running
                    if process.poll() is not None:
                        logger.warning(f"💀 {component_name} has died (exit code: {process.returncode})")
                        
                        # Log output for debugging
                        stdout, stderr = process.communicate()
                        if stderr:
                            logger.error(f"{component_name} stderr: {stderr.decode()}")
                        
                        # Remove from processes list
                        del self.processes[component_name]
                        
                        # Restart if configured
                        if monitoring_config.get('restart_failed_components', True):
                            restart_count = process_info.get('restart_count', 0)
                            if restart_count < 3:  # Max 3 restart attempts
                                logger.info(f"🔄 Restarting {component_name} (attempt {restart_count + 1})")
                                new_process = self.start_component(component_name)
                                if new_process:
                                    self.processes[component_name]['restart_count'] = restart_count + 1
                            else:
                                logger.error(f"❌ Max restart attempts reached for {component_name}")
                
                # Check system resources
                self.check_system_resources()
                
                time.sleep(check_interval)
            
            except Exception as e:
                logger.error(f"Error in monitoring loop: {e}")
                time.sleep(60)  # Wait before retrying
    
    def check_system_resources(self):
        """Check system resource usage"""
        thresholds = self.config['monitoring']['resource_monitoring']
        
        # CPU usage
        cpu_percent = psutil.cpu_percent(interval=1)
        if cpu_percent > thresholds['cpu_threshold_percent']:
            logger.warning(f"High CPU usage: {cpu_percent:.1f}%")
        
        # Memory usage
        memory = psutil.virtual_memory()
        if memory.percent > thresholds['memory_threshold_percent']:
            logger.warning(f"High memory usage: {memory.percent:.1f}%")
        
        # Disk usage
        disk = psutil.disk_usage('/')
        if disk.percent > thresholds['disk_threshold_percent']:
            logger.warning(f"High disk usage: {disk.percent:.1f}%")
    
    def run_economics_audit(self) -> bool:
        """Run economics audit to verify calculations"""
        logger.info("🔍 Running economics audit...")
        
        try:
            audit_script = os.path.join('GAT_Coin', 'economics_audit.py')
            result = subprocess.run(
                [sys.executable, audit_script],
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )
            
            if result.returncode == 0:
                logger.info("✅ Economics audit passed")
                return True
            else:
                logger.error(f"❌ Economics audit failed: {result.stderr}")
                return False
        
        except Exception as e:
            logger.error(f"❌ Economics audit error: {e}")
            return False
    
    def start_system(self):
        """Start the complete VPS system"""
        logger.info("🌟 Starting GAT Complete VPS System...")
        logger.info(f"Config: {self.config_file}")
        logger.info(f"Environment: {self.config['system']['environment']}")
        
        # Check prerequisites
        if not self.check_prerequisites():
            logger.error("❌ Prerequisites check failed, aborting")
            return False
        
        # Run economics audit
        if not self.run_economics_audit():
            logger.error("❌ Economics audit failed, aborting")
            return False
        
        # Start components
        self.running = True
        self.start_all_components()
        
        # Start monitoring if enabled
        if self.config['monitoring']['enabled']:
            self.monitor_thread = threading.Thread(target=self.monitor_components, daemon=True)
            self.monitor_thread.start()
        
        logger.info("🎉 GAT Complete VPS System is running!")
        logger.info(f"Active components: {list(self.processes.keys())}")
        
        return True
    
    def shutdown_system(self):
        """Shutdown the complete system"""
        logger.info("🔥 Shutting down GAT Complete VPS System...")
        
        self.running = False
        
        # Stop monitoring
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=5)
        
        # Stop all components
        self.stop_all_components()
        
        logger.info("✅ System shutdown complete")
    
    def print_system_status(self):
        """Print current system status"""
        print("\n" + "="*60)
        print("🌟 GAT VPS SYSTEM STATUS")
        print("="*60)
        
        # System info
        system_config = self.config['system']['vps_configuration']
        print(f"VPS Environment: {self.config['system']['environment']}")
        print(f"VPS Burnage: {system_config['vps_burnage']['percentage']}%")
        print(f"Client Siphon Cap: {system_config['vps_burnage']['max_client_siphon_percentage']}% / {system_config['vps_burnage']['max_client_siphon_absolute_mbps']} Mbps")
        
        # Component status
        print(f"\nActive Components ({len(self.processes)}):")
        for component_name, process_info in self.processes.items():
            pid = process_info['process'].pid
            uptime = time.time() - process_info['start_time']
            restart_count = process_info.get('restart_count', 0)
            print(f"  ✅ {component_name}: PID {pid}, uptime {uptime:.0f}s, restarts: {restart_count}")
        
        # System resources
        cpu_percent = psutil.cpu_percent()
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        print(f"\nSystem Resources:")
        print(f"  CPU: {cpu_percent:.1f}%")
        print(f"  Memory: {memory.percent:.1f}% ({memory.used // (1024**3):.1f}GB / {memory.total // (1024**3):.1f}GB)")
        print(f"  Disk: {disk.percent:.1f}% ({disk.used // (1024**3):.1f}GB / {disk.total // (1024**3):.1f}GB)")
        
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
    parser.add_argument("--config", default="vps_system_config.json", help="Configuration file path")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--status", action="store_true", help="Show system status")
    parser.add_argument("--audit-only", action="store_true", help="Run economics audit only")
    
    args = parser.parse_args()
    
    # Create launcher
    launcher = VPSSystemLauncher(args.config)
    
    # Set up signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, lambda s, f: signal_handler(s, f, launcher))
    signal.signal(signal.SIGTERM, lambda s, f: signal_handler(s, f, launcher))
    
    try:
        if args.audit_only:
            # Run audit only
            success = launcher.run_economics_audit()
            sys.exit(0 if success else 1)
        
        elif args.status:
            # Show status only
            launcher.print_system_status()
            return
        
        else:
            # Start the complete system
            success = launcher.start_system()
            if not success:
                logger.error("Failed to start system")
                sys.exit(1)
            
            # Show status
            launcher.print_system_status()
            
            if args.daemon:
                # Run as daemon
                logger.info("Running in daemon mode...")
                try:
                    while launcher.running:
                        time.sleep(60)
                        launcher.print_system_status()
                except KeyboardInterrupt:
                    pass
            else:
                # Interactive mode
                print("\n🎮 System is running! Commands:")
                print("  'status' - Show system status")
                print("  'audit' - Run economics audit")
                print("  'quit' - Shutdown system")
                
                while launcher.running:
                    try:
                        command = input("\n> ").strip().lower()
                        
                        if command == 'quit':
                            break
                        elif command == 'status':
                            launcher.print_system_status()
                        elif command == 'audit':
                            launcher.run_economics_audit()
                        elif command == 'help':
                            print("Available commands: status, audit, quit, help")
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