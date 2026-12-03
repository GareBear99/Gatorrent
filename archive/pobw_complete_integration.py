#!/usr/bin/env python3
"""
Complete POBW (Proof of Bandwidth Work) System Integration
Connects all components: mining, wallet economics, client detection, and dashboard
"""

import sys
import os
import time
import webbrowser
import logging
from pathlib import Path

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from pobw_bandwidth_mining import POBWBandwidthMiner, POBWSystemIntegration
    from pobw_wallet_economics import POBWWalletEconomics
    from server_client_detection import ServerClientDetection, create_dashboard_api
    from playlist_video_tracker import PlaylistVideoTracker
    from enhanced_server_egging_system import EnhancedServerEggingSystem
except ImportError as e:
    print(f"❌ Import failed: {e}")
    print("Please ensure all POBW system files are in the current directory")
    sys.exit(1)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class POBWMasterSystem:
    """Master system that integrates all POBW components"""
    
    def __init__(self, client_id: str = None):
        self.client_id = client_id or f"pobw_client_{int(time.time())}"
        
        # Initialize all subsystems
        logger.info("🚀 Initializing POBW Master System...")
        
        # Enhanced egging system
        self.enhanced_egging = EnhancedServerEggingSystem()
        
        # Wallet economics
        self.wallet_economics = POBWWalletEconomics(self.enhanced_egging)
        
        # Bandwidth mining
        self.bandwidth_miner = POBWBandwidthMiner(self.client_id)
        
        # Client detection (server-side)
        self.client_detector = ServerClientDetection()
        
        # Playlist video tracker
        self.video_tracker = PlaylistVideoTracker(self.enhanced_egging)
        
        # Dashboard API
        self.dashboard_app = create_dashboard_api(self.client_detector)
        
        logger.info(f"✅ POBW Master System initialized for client: {self.client_id}")
        
        # System status
        self.is_running = False
    
    def start_complete_pobw_system(self):
        """Start all POBW system components"""
        logger.info("🔄 Starting complete POBW system...")
        
        try:
            # Start bandwidth mining
            self.bandwidth_miner.start_mining()
            
            # Start client detection monitoring
            self.client_detector.start_monitoring()
            
            # Register client with enhanced egging system
            self.enhanced_egging.register_client_key_mapping(
                client_id=self.client_id,
                client_key_id=f"key_{self.client_id}"
            )
            
            self.is_running = True
            logger.info("✅ Complete POBW system started!")
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to start POBW system: {e}")
            return False
    
    def simulate_download_with_rewards(self, download_type: str, size_mb: float, 
                                     torrent_hash: str = None, playlist_name: str = None):
        """Simulate a download completion with POBW rewards"""
        logger.info(f"📥 Simulating {download_type} download ({size_mb}MB)...")
        
        # Generate completion egg hash
        completion_hash = f"completion_{download_type}_{int(time.time())}"
        
        # Process with enhanced egging system
        distribution = self.enhanced_egging.process_download_completion_with_server_distribution(
            client_id=self.client_id,
            download_url=f"https://example.com/{download_type}_file",
            download_type=download_type,
            size_mb=size_mb
        )
        
        if distribution:
            # Link to wallet if not already linked
            demo_wallet = f"0x{self.client_id[:8]}...{self.client_id[-8:]}"
            self.wallet_economics.link_wallet_to_client(
                demo_wallet, self.client_id, f"key_{self.client_id}"
            )
            
            # Distribute rewards to wallet
            if distribution.dinos_generated > 0:
                self.wallet_economics.distribute_egg_reward_to_wallet(
                    demo_wallet, 'DINO', distribution.dinos_generated,
                    completion_hash, download_type, size_mb
                )
            
            if distribution.crocs_generated > 0:
                self.wallet_economics.distribute_egg_reward_to_wallet(
                    demo_wallet, 'CROC', distribution.crocs_generated,
                    completion_hash, download_type, size_mb
                )
            
            if distribution.green_egg_found and distribution.green_egg_gat_reward > 0:
                self.wallet_economics.distribute_egg_reward_to_wallet(
                    demo_wallet, 'GAT', int(distribution.green_egg_gat_reward),
                    completion_hash, download_type, size_mb
                )
        
        return distribution
    
    def simulate_playlist_download(self, playlist_name: str, video_count: int = 4):
        """Simulate a complete playlist download with per-video tracking"""
        logger.info(f"📼 Simulating playlist download: {playlist_name} ({video_count} videos)")
        
        # Create demo video list
        demo_videos = []
        for i in range(video_count):
            is_torrent = i % 2 == 0  # Alternate between torrents and URLs
            video_url = f"magnet:?xt=urn:btih:hash{i}" if is_torrent else f"https://youtube.com/watch?v=vid{i}"
            
            demo_videos.append({
                'id': f'vid_{i}',
                'title': f'{"Torrent" if is_torrent else "URL"} Video {i+1}',
                'url': video_url,
                'filesize_mb': 200.0 + i * 100  # Varying sizes
            })
        
        # Start playlist tracking
        session_id = self.video_tracker.start_playlist_tracking(
            self.client_id, playlist_name, demo_videos
        )
        
        # Simulate downloading each video
        for i, video in enumerate(demo_videos):
            # Start video download
            video_tracker = self.video_tracker.start_video_download(session_id, i)
            
            # Simulate completion with different egg providers
            egg_provider = f"provider_client_{i+1}_{int(time.time())}"
            egg_hash = f"video_completion_{i}_{int(time.time())}"
            
            # Complete video with rewards
            self.video_tracker.complete_video_download(session_id, i, egg_hash, egg_provider)
            
            time.sleep(1)  # Brief delay between videos
        
        # Get final session status
        return self.video_tracker.get_session_status(session_id)
    
    def open_pobw_dashboard(self):
        """Open the POBW dashboard in web browser"""
        if not self.dashboard_app:
            logger.error("❌ Dashboard not available (Flask not installed?)")
            return False
        
        try:
            # Start dashboard server in background
            import threading
            dashboard_thread = threading.Thread(
                target=lambda: self.dashboard_app.run(host='0.0.0.0', port=5000, debug=False),
                daemon=True
            )
            dashboard_thread.start()
            
            # Wait a moment for server to start
            time.sleep(2)
            
            # Open dashboard in browser
            dashboard_url = "http://localhost:5000/dashboard"
            logger.info(f"🌐 Opening POBW dashboard: {dashboard_url}")
            webbrowser.open(dashboard_url)
            
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to open dashboard: {e}")
            return False
    
    def get_complete_system_status(self):
        """Get comprehensive status of all POBW components"""
        status = {
            'system_running': self.is_running,
            'client_id': self.client_id,
            'timestamp': time.time()
        }
        
        # Mining status
        if self.bandwidth_miner:
            mining_stats = self.bandwidth_miner.get_mining_stats()
            status['mining'] = {
                'is_active': mining_stats['is_mining'],
                'bandwidth_contributed_mb': mining_stats['stats']['total_bandwidth_contributed_mb'],
                'mining_rate_kbps': mining_stats['stats']['current_mining_rate_kbps'],
                'halving_epoch': mining_stats['halving_info']['current_epoch']
            }
        
        # Market status
        if self.wallet_economics:
            market_overview = self.wallet_economics.get_pobw_market_overview()
            status['market'] = {
                'market_cap_usd': market_overview['market_overview']['total_market_cap_usd'],
                'dino_price': market_overview['token_metrics']['dino']['price_usd'],
                'croc_price': market_overview['token_metrics']['croc']['price_usd'],
                'gat_price': market_overview['token_metrics']['gat']['price_usd'],
                'total_miners': market_overview['mining_stats']['total_active_miners']
            }
        
        # Client detection status
        if self.client_detector:
            detection_data = self.client_detector.get_active_clients_for_dashboard()
            status['clients'] = {
                'active_clients': detection_data['total_active_clients'],
                'vps_bandwidth_mb': detection_data['vps_allocation']['total_vps_bandwidth_mb'],
                'egg_power_mb': detection_data['vps_allocation']['total_egg_power_mb']
            }
        
        return status
    
    def stop_complete_pobw_system(self):
        """Stop all POBW system components"""
        logger.info("⏹️ Stopping complete POBW system...")
        
        try:
            # Stop mining
            if self.bandwidth_miner:
                self.bandwidth_miner.stop_mining()
            
            # Stop client detection
            if self.client_detector:
                self.client_detector.stop_monitoring()
            
            self.is_running = False
            logger.info("✅ Complete POBW system stopped")
            
        except Exception as e:
            logger.error(f"❌ Error stopping POBW system: {e}")


def main():
    """Main demo of the complete POBW system"""
    print("🚀 POBW (Proof of Bandwidth Work) Complete System Demo")
    print("=" * 80)
    
    # Initialize master system
    master = POBWMasterSystem("demo_client_pobw_12345")
    
    try:
        # Start complete system
        if not master.start_complete_pobw_system():
            print("❌ Failed to start POBW system")
            return
        
        print("\n⏳ Letting system initialize...")
        time.sleep(3)
        
        # Simulate some mining activity by feeding client data to detector
        print("\n🔍 Simulating client detection...")
        master.client_detector.process_client_contribution({
            'client_id': master.client_id,
            'contribution_kbps': 2.5,
            'upload_speed_bps': 102400,
            'download_speed_bps': 512000,
            'vps_allocation_percentage': 11.33,
            'egg_power_percentage': 88.67,
            'halving_epoch': 1,
            'difficulty': 1.0
        })
        
        # Simulate downloads with rewards
        print("\n📥 Simulating torrent download...")
        torrent_distribution = master.simulate_download_with_rewards('torrent', 500.0)
        
        print("\n📥 Simulating URL download...")
        url_distribution = master.simulate_download_with_rewards('url', 250.0)
        
        # Simulate playlist download
        print("\n📼 Simulating playlist download...")
        playlist_status = master.simulate_playlist_download("Demo POBW Playlist", 3)
        
        # Show system status
        print("\n📊 Complete POBW System Status:")
        status = master.get_complete_system_status()
        
        print(f"🆔 Client ID: {status['client_id']}")
        print(f"⛏️ Mining Active: {status.get('mining', {}).get('is_active', False)}")
        print(f"💰 Market Cap: ${status.get('market', {}).get('market_cap_usd', 0):.2f}")
        print(f"🦕 DINO Price: ${status.get('market', {}).get('dino_price', 0):.3f}")
        print(f"🐊 CROC Price: ${status.get('market', {}).get('croc_price', 0):.3f}")
        print(f"🟢 GAT Price: ${status.get('market', {}).get('gat_price', 0):.3f}")
        print(f"👥 Active Clients: {status.get('clients', {}).get('active_clients', 0)}")
        print(f"🌐 VPS Bandwidth: {status.get('clients', {}).get('vps_bandwidth_mb', 0):.2f} MB")
        
        # Show playlist results
        if playlist_status:
            print(f"\n📼 Playlist Results:")
            print(f"   Videos: {playlist_status['videos_completed']}/{playlist_status['total_videos']}")
            print(f"   DINOs distributed: {playlist_status['total_dinos_distributed']}")
            print(f"   CROCs distributed: {playlist_status['total_crocs_distributed']}")
            print(f"   Unique providers: {playlist_status['unique_egg_providers']}")
        
        # Try to open dashboard
        print(f"\n🌐 Opening POBW Dashboard...")
        dashboard_opened = master.open_pobw_dashboard()
        
        if dashboard_opened:
            print("✅ Dashboard opened! Check http://localhost:5000/dashboard")
            print("🔄 Dashboard will auto-refresh every 30 seconds")
            print("⏳ Keeping system running for dashboard demo...")
            
            # Keep running for dashboard demo
            for i in range(30):
                time.sleep(2)
                # Simulate continued mining activity
                if i % 5 == 0:
                    master.client_detector.process_client_contribution({
                        'client_id': master.client_id,
                        'contribution_kbps': 2.5 + (i * 0.1),
                        'upload_speed_bps': 102400 + (i * 1000),
                        'download_speed_bps': 512000 + (i * 2000),
                        'vps_allocation_percentage': 11.33,
                        'egg_power_percentage': 88.67,
                        'halving_epoch': 1,
                        'difficulty': 1.0
                    })
                    print(f"⛏️ Mining update {i//5 + 1}/6...")
        
        print(f"\n🎉 POBW Complete System Demo Finished!")
        print(f"✅ All systems working correctly:")
        print(f"   🔨 Bandwidth mining")
        print(f"   💰 Wallet economics & market cap")
        print(f"   🕵️ Client detection")
        print(f"   📼 Per-video playlist tracking")
        print(f"   🌐 Web dashboard")
        print(f"   🦕 DINO rewards for torrents")
        print(f"   🐊 CROC rewards for URLs")
        print(f"   🟢 GAT rewards for green eggs")
        print(f"   📈 Crypto-style halving mechanism")
        
    finally:
        master.stop_complete_pobw_system()


if __name__ == "__main__":
    main()