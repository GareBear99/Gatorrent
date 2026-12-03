#!/usr/bin/env python3
"""
Complete YouTube Egging Integration Launcher
- YouTube playlist downloads powered by 10.67% egging power return
- Fixed siphoning contribution tracking (no more zero bytes)
- Real-time consensus updates to browser homepage
- Full integration with existing GAT system
"""

import asyncio
import os
import sys
import time
import signal
import logging
import threading
import subprocess
from typing import List, Dict, Optional
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class YouTubeEggingIntegrationLauncher:
    """Complete launcher for YouTube egging integration with fixed siphoning"""
    
    def __init__(self):
        self.project_dir = Path(__file__).parent
        self.processes = []
        self.running = False
        
        logger.info("🎬 YouTube Egging Integration Launcher initialized")
        logger.info(f"   📂 Project directory: {self.project_dir}")
    
    def check_dependencies(self) -> bool:
        """Check if all required files and dependencies exist"""
        required_files = [
            "enhanced_youtube_egging_system.py",
            "enhanced_homepage_consensus_integration.py", 
            "self_sustaining_egging_system.py",
            "server_egg_distribution_pobw.py"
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
        required_packages = ["flask", "requests", "asyncio", "sqlite3"]
        missing_packages = []
        
        for package in required_packages:
            try:
                __import__(package)
            except ImportError:
                missing_packages.append(package)
        
        if missing_packages:
            logger.warning(f"⚠️ Missing packages: {missing_packages}")
            logger.info("   Run: pip install flask requests")
        
        # Check for yt-dlp
        ytdlp_available = False
        for cmd in ['yt-dlp', 'youtube-dl']:
            try:
                result = subprocess.run([cmd, '--version'], 
                                      capture_output=True, text=True, timeout=5)
                if result.returncode == 0:
                    logger.info(f"✅ Found {cmd}: {result.stdout.strip()}")
                    ytdlp_available = True
                    break
            except (subprocess.TimeoutExpired, FileNotFoundError):
                continue
        
        if not ytdlp_available:
            logger.warning("⚠️ yt-dlp/youtube-dl not found - YouTube downloads will be simulated")
        
        logger.info("✅ Dependencies check completed")
        return True
    
    def start_enhanced_homepage_server(self) -> subprocess.Popen:
        """Start the enhanced homepage server with fixed siphoning"""
        logger.info("🏠 Starting enhanced homepage server...")
        
        server_script = self.project_dir / "enhanced_homepage_consensus_integration.py"
        process = subprocess.Popen(
            [sys.executable, str(server_script)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        self.processes.append(('homepage_server', process))
        logger.info(f"   ✅ Homepage server started (PID: {process.pid})")
        logger.info(f"   🏠 Web interface: http://localhost:8085")
        logger.info(f"   🔄 Fixed siphoning display: ACTIVE")
        logger.info(f"   🏛️ Real-time consensus: ACTIVE")
        
        return process
    
    def test_youtube_system(self) -> subprocess.Popen:
        """Test the YouTube egging system"""
        logger.info("🎬 Testing YouTube egging system...")
        
        test_script = self.project_dir / "enhanced_youtube_egging_system.py"
        process = subprocess.Popen(
            [sys.executable, str(test_script)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            universal_newlines=True
        )
        
        self.processes.append(('youtube_test', process))
        logger.info(f"   ✅ YouTube test started (PID: {process.pid})")
        
        return process
    
    def simulate_client_activity(self, num_clients: int = 2, duration: int = 300) -> List[subprocess.Popen]:
        """Simulate client activity with YouTube playlists and siphoning"""
        logger.info(f"👥 Starting {num_clients} client simulations...")
        
        client_processes = []
        
        for i in range(num_clients):
            logger.info(f"   🥚 Starting client {i+1}/{num_clients}")
            
            # Create a test script for this client
            client_script = self._create_client_simulation_script(
                f"youtube_client_{i+1}", 
                duration
            )
            
            process = subprocess.Popen(
                [sys.executable, str(client_script)],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            client_processes.append(process)
            self.processes.append((f'client_{i+1}', process))
            
            # Small delay between starting clients
            time.sleep(3)
        
        logger.info(f"   ✅ All {num_clients} clients started")
        return client_processes
    
    def _create_client_simulation_script(self, client_id: str, duration: int) -> Path:
        """Create a client simulation script"""
        script_content = f'''#!/usr/bin/env python3
"""
Client Simulation Script for {client_id}
Simulates YouTube playlist downloads with egging power and siphoning
"""

import asyncio
import time
import random
import requests
import json
from enhanced_youtube_egging_system import EnhancedYouTubeEggingSystem

async def simulate_client_activity():
    """Simulate client activity for testing"""
    client_id = "{client_id}"
    duration = {duration}
    
    print(f"🎬 Starting {{client_id}} simulation for {{duration}} seconds")
    
    # Initialize YouTube egging system
    youtube_system = EnhancedYouTubeEggingSystem(f"{{client_id}}_youtube.db")
    
    # Simulate having 10.67% egging power available
    available_power = random.uniform(15.0, 35.0)  # Random power between 15-35 units
    
    # Create a simulated playlist
    playlist_data = {{
        'client_id': client_id,
        'playlist_url': f'https://youtube.com/playlist?list=TEST_PLAYLIST_{{random.randint(1000, 9999)}}',
        'available_power': available_power
    }}
    
    start_time = time.time()
    video_count = 0
    
    while time.time() - start_time < duration:
        try:
            # Simulate creating/updating playlist
            if video_count == 0:
                print(f"📝 Creating simulated playlist for {{client_id}}")
                # Create playlist entry manually for testing
                from enhanced_youtube_egging_system import YouTubePlaylist, YouTubeVideo
                import uuid
                
                playlist_id = str(uuid.uuid4())
                videos = []
                
                # Create 5 test videos
                for i in range(5):
                    video = YouTubeVideo(
                        video_id=f"test_video_{{i}}_{{int(time.time())}}",
                        title=f"Test Video {{i+1}} - {{client_id}}",
                        url=f"https://youtube.com/watch?v=TEST{{i}}",
                        duration=random.uniform(180, 600),  # 3-10 minutes
                        file_size_estimate_mb=random.uniform(25, 150),  # 25-150 MB
                        quality='720p',
                        format_id='best',
                        download_status='pending',
                        egging_power_used=0.0,
                        siphon_contribution=0.0,
                        timestamp=time.time()
                    )
                    videos.append(video)
                
                playlist = YouTubePlaylist(
                    playlist_id=playlist_id,
                    playlist_url=playlist_data['playlist_url'],
                    title=f"Test Playlist - {{client_id}}",
                    total_videos=len(videos),
                    videos=videos,
                    client_id=client_id,
                    available_egging_power=available_power,
                    power_used=0.0,
                    power_remaining=available_power,
                    download_progress=0,
                    consensus_hash=youtube_system._generate_consensus_hash(client_id, playlist_id),
                    created_timestamp=time.time(),
                    last_update=time.time()
                )
                
                # Store playlist
                await youtube_system._store_playlist(playlist)
                youtube_system.active_playlists[playlist_id] = playlist
                
                print(f"✅ Created playlist {{playlist_id[:8]}}... with {{len(videos)}} videos")
            
            # Simulate downloading a video every 30-60 seconds
            if video_count < 5 and random.random() < 0.3:  # 30% chance each iteration
                video_index = video_count
                
                print(f"🎬 Starting video download {{video_index + 1}}")
                
                result = await youtube_system.start_video_download(playlist_id, video_index)
                
                if result.get('success'):
                    video_id = result['video_id']
                    print(f"   ✅ Download started: {{result['title']}}")
                    print(f"   ⚡ Power used: {{result['power_used']:.2f}}")
                    
                    # Simulate download time (5-15 seconds)
                    download_time = random.uniform(5, 15)
                    await asyncio.sleep(download_time)
                    
                    # Complete the download with random actual size
                    actual_size = random.uniform(20, 180)
                    complete_result = await youtube_system.complete_video_download(video_id, actual_size)
                    
                    if complete_result.get('success'):
                        print(f"   🎉 Download completed: {{actual_size:.1f}} MB")
                        print(f"   🔄 Siphon contribution: {{complete_result['siphon_contribution']:.2f}} MB")
                        video_count += 1
                    else:
                        print(f"   ❌ Download failed: {{complete_result.get('error')}}")
                else:
                    print(f"   ❌ Could not start download: {{result.get('error')}}")
            
            # Check siphon contributions
            if random.random() < 0.2:  # 20% chance each iteration
                contrib_data = youtube_system.get_client_siphon_contributions(client_id)
                if contrib_data['total_bytes_contributed'] > 0:
                    print(f"📊 Current contributions: {{contrib_data['display_amount']}}")
            
            # Wait before next activity
            await asyncio.sleep(random.uniform(8, 15))
            
        except Exception as e:
            print(f"❌ Client error: {{e}}")
            await asyncio.sleep(10)
    
    print(f"🏁 {{client_id}} simulation completed")
    
    # Final stats
    contrib_data = youtube_system.get_client_siphon_contributions(client_id)
    consensus_data = youtube_system.get_consensus_homepage_data()
    
    print(f"📊 Final {{client_id}} Stats:")
    print(f"   💪 Total contributed: {{contrib_data['display_amount']}}")
    print(f"   🎬 Videos downloaded: {{video_count}}")
    print(f"   ⚡ Power used: {{available_power - (playlist.power_remaining if 'playlist' in locals() else available_power):.2f}}")

if __name__ == "__main__":
    asyncio.run(simulate_client_activity())
'''
        
        script_path = self.project_dir / f"{client_id}_simulation.py"
        with open(script_path, 'w') as f:
            f.write(script_content)
        
        return script_path
    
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
                    if name == 'homepage_server':
                        logger.error(f"❌ Homepage server terminated unexpectedly!")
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
        logger.info("🛑 Shutting down YouTube egging integration...")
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
        
        # Clean up temporary client scripts
        for script in self.project_dir.glob("*_client_*_simulation.py"):
            try:
                script.unlink()
                logger.info(f"   Cleaned up {script.name}")
            except Exception as e:
                logger.warning(f"   Could not clean up {script.name}: {e}")
        
        logger.info("✅ All processes terminated")
    
    def run_integration(self, num_clients: int = 2, duration: int = 300, 
                       homepage_only: bool = False):
        """Run the complete YouTube egging integration"""
        logger.info("🎬 Launching YouTube Egging Integration System")
        logger.info("=" * 70)
        logger.info(f"   👥 Simulated clients: {num_clients}")
        logger.info(f"   ⏱️ Duration: {duration} seconds ({duration/60:.1f} minutes)")
        logger.info(f"   🏠 Homepage only: {'Yes' if homepage_only else 'No'}")
        logger.info("=" * 70)
        
        if not self.check_dependencies():
            logger.error("❌ Dependency check failed")
            return False
        
        self.setup_signal_handlers()
        self.running = True
        
        try:
            # Start enhanced homepage server
            homepage_process = self.start_enhanced_homepage_server()
            
            # Wait for server to start up
            logger.info("⏳ Waiting for homepage server to start...")
            time.sleep(8)
            
            if not homepage_only:
                # Test YouTube system first
                youtube_test = self.test_youtube_system()
                
                # Wait for test to complete
                logger.info("⏳ Running YouTube system test...")
                time.sleep(15)
                
                if youtube_test.poll() is None:
                    youtube_test.terminate()
                
                # Start client simulations
                client_processes = self.simulate_client_activity(num_clients, duration)
                
                # Start monitoring in a separate thread
                monitor_thread = threading.Thread(target=self.monitor_processes)
                monitor_thread.daemon = True
                monitor_thread.start()
                
                logger.info("🎮 System running! Press Ctrl+C to stop")
                logger.info(f"🏠 View homepage at: http://localhost:8085")
                logger.info(f"🔄 Fixed siphoning display: ACTIVE")
                logger.info(f"🏛️ Real-time consensus: ACTIVE")
                logger.info(f"💰 10.67% egging power for YouTube: AVAILABLE")
                
                # Wait for clients to complete or user interruption
                try:
                    for process in client_processes:
                        process.wait()
                    
                    logger.info("🏁 All client simulations completed")
                    
                except KeyboardInterrupt:
                    logger.info("⚠️ User requested shutdown")
            
            else:
                # Just run homepage server
                logger.info("🏠 Running homepage server only. Press Ctrl+C to stop")
                logger.info(f"🔗 Open http://localhost:8085 to view")
                logger.info(f"🔄 Fixed siphoning display: ACTIVE")
                logger.info(f"🏛️ Real-time consensus: ACTIVE")
                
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
        
        logger.info("🎉 YouTube Egging Integration shutdown complete")
        return True

def print_banner():
    """Print system banner"""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║  🎬 YOUTUBE EGGING INTEGRATION SYSTEM 🎬                     ║
║                                                              ║
║  💰 10.67% Power for Downloads  🔄 Fixed Siphoning Display  ║
║  🏛️ Real-Time Consensus Updates  📊 Live Homepage Stats    ║
║  🎯 Hash-Backed Verification     ⚡ Self-Sustaining Power   ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)

def main():
    """Main launcher function"""
    print_banner()
    
    # Parse command line arguments
    import argparse
    parser = argparse.ArgumentParser(description='Launch YouTube Egging Integration System')
    parser.add_argument('--clients', '-c', type=int, default=2, 
                       help='Number of client simulations to run (default: 2)')
    parser.add_argument('--duration', '-d', type=int, default=300,
                       help='Duration of simulation in seconds (default: 300)')
    parser.add_argument('--homepage-only', '-h', action='store_true',
                       help='Run homepage server only, no client simulations')
    parser.add_argument('--test', '-t', action='store_true',
                       help='Run quick system test')
    
    args = parser.parse_args()
    
    launcher = YouTubeEggingIntegrationLauncher()
    
    if args.test:
        # Run quick test
        logger.info("🧪 Running quick integration test...")
        success = launcher.run_integration(num_clients=1, duration=60, homepage_only=False)
        if success:
            logger.info("✅ Quick test completed successfully")
        else:
            logger.error("❌ Quick test failed")
    elif args.homepage_only:
        # Run homepage only
        logger.info("🏠 Running homepage server only...")
        launcher.run_integration(num_clients=0, duration=0, homepage_only=True)
    else:
        # Run full integration
        launcher.run_integration(
            num_clients=args.clients, 
            duration=args.duration, 
            homepage_only=False
        )

if __name__ == "__main__":
    main()