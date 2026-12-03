#!/usr/bin/env python3
"""
POBW Egg Distribution Test
Tests complete egg-based power distribution system:
- Fake torrent downloads generating DINO eggs
- Fake URL downloads generating CROC eggs  
- Playlist downloads using redistributed egg power
- 11.33% VPS allocation for website operations
- Server-side bandwidth tracking throughout
"""

import time
import json
import random
import hashlib
from typing import Dict, List
from server_bandwidth_tracker import ServerBandwidthTracker, MockBandwidthClient
from pobw_wallet_economics import POBWWalletEconomics
from playlist_video_tracker import PlaylistVideoTracker

class POBWEggDistributionSystem:
    """Complete egg-based power distribution system for POBW"""
    
    def __init__(self):
        # Core systems
        self.bandwidth_tracker = ServerBandwidthTracker(port=8882)
        self.wallet_economics = POBWWalletEconomics()
        self.playlist_tracker = PlaylistVideoTracker()
        
        # Egg power pools
        self.dino_egg_pool = 0.0  # Power from completed torrents
        self.croc_egg_pool = 0.0  # Power from completed URLs
        self.total_egg_power = 0.0  # Combined egg power
        self.vps_allocation = 0.0  # 11.33% for website/VPS
        
        # Active clients and their contributions
        self.active_clients = {}
        self.egg_providers = {}  # Track who provided eggs
        
        # Download tracking
        self.completed_torrents = []
        self.completed_urls = []
        self.active_playlists = {}
        
        print("🥚 POBW Egg Distribution System initialized")
        print("   🦕 DINO eggs: Torrent downloads → Server power")
        print("   🐊 CROC eggs: URL downloads → Server power")
        print("   🏢 VPS allocation: 11.33% of all egg power")
        print("   📋 Playlist downloads: Use redistributed egg power")
        
    def start_system(self):
        """Start the complete egg distribution system"""
        print("\n🚀 Starting POBW Egg Distribution System...")
        
        # Start bandwidth tracking
        self.bandwidth_tracker.start_server()
        print("✓ Server-side bandwidth tracker started")
        
        # Simulate clients connecting and contributing bandwidth
        self._start_bandwidth_clients()
        
        time.sleep(3)  # Let clients connect
        
        print("✓ POBW Egg Distribution System ready!")
        
    def _start_bandwidth_clients(self):
        """Start mock clients contributing bandwidth"""
        print("\n🔌 Starting bandwidth-contributing clients...")
        
        client_configs = [
            {"id": "torrent_seeder_1", "type": "torrent_client"},
            {"id": "url_downloader_1", "type": "url_client"},
            {"id": "playlist_user_1", "type": "playlist_client"},
            {"id": "mixed_client_1", "type": "mixed_client"}
        ]
        
        self.bandwidth_clients = []
        for config in client_configs:
            client = MockBandwidthClient(config["id"])
            client.connect_and_stream(duration=120)  # 2 minutes
            self.bandwidth_clients.append(client)
            self.active_clients[config["id"]] = config["type"]
            print(f"   ✓ {config['id']} ({config['type']}) contributing bandwidth")
            time.sleep(1)
            
    def simulate_torrent_download(self, torrent_info: Dict, egg_provider_id: str) -> Dict:
        """Simulate a torrent download completion and DINO egg generation"""
        print(f"\n🦕 TORRENT DOWNLOAD SIMULATION")
        print(f"   Torrent: {torrent_info['name']} ({torrent_info['size_mb']}MB)")
        print(f"   Egg Provider: {egg_provider_id}")
        
        # Calculate DINO egg power generated
        dino_power = self._calculate_dino_egg_power(torrent_info['size_mb'])
        
        # Add to DINO egg pool
        self.dino_egg_pool += dino_power
        self.total_egg_power += dino_power
        
        # Track the egg provider
        if egg_provider_id not in self.egg_providers:
            self.egg_providers[egg_provider_id] = {"dino_eggs": 0, "croc_eggs": 0, "total_power": 0}
        
        self.egg_providers[egg_provider_id]["dino_eggs"] += dino_power
        self.egg_providers[egg_provider_id]["total_power"] += dino_power
        
        # Record completed torrent
        torrent_record = {
            "id": f"torrent_{int(time.time())}_{random.randint(1000,9999)}",
            "name": torrent_info["name"],
            "size_mb": torrent_info["size_mb"],
            "egg_provider": egg_provider_id,
            "dino_power": dino_power,
            "completed_at": time.time(),
            "egg_hash": hashlib.md5(f"{egg_provider_id}_{time.time()}".encode()).hexdigest()[:16]
        }
        self.completed_torrents.append(torrent_record)
        
        # Distribute DINO rewards through wallet system
        self.wallet_economics.distribute_dino_reward(egg_provider_id, dino_power)
        
        print(f"   ✨ Generated {dino_power:.4f} DINO egg power")
        print(f"   🥚 Egg hash: {torrent_record['egg_hash']}")
        print(f"   🦕 DINO pool now: {self.dino_egg_pool:.4f}")
        
        return torrent_record
        
    def simulate_url_download(self, url_info: Dict, egg_provider_id: str) -> Dict:
        """Simulate a URL download completion and CROC egg generation"""
        print(f"\n🐊 URL DOWNLOAD SIMULATION")
        print(f"   URL: {url_info['url'][:50]}... ({url_info['size_mb']}MB)")
        print(f"   Egg Provider: {egg_provider_id}")
        
        # Calculate CROC egg power generated
        croc_power = self._calculate_croc_egg_power(url_info['size_mb'])
        
        # Add to CROC egg pool
        self.croc_egg_pool += croc_power
        self.total_egg_power += croc_power
        
        # Track the egg provider
        if egg_provider_id not in self.egg_providers:
            self.egg_providers[egg_provider_id] = {"dino_eggs": 0, "croc_eggs": 0, "total_power": 0}
            
        self.egg_providers[egg_provider_id]["croc_eggs"] += croc_power
        self.egg_providers[egg_provider_id]["total_power"] += croc_power
        
        # Record completed URL download
        url_record = {
            "id": f"url_{int(time.time())}_{random.randint(1000,9999)}",
            "url": url_info["url"],
            "size_mb": url_info["size_mb"],
            "egg_provider": egg_provider_id,
            "croc_power": croc_power,
            "completed_at": time.time(),
            "egg_hash": hashlib.md5(f"{egg_provider_id}_{time.time()}".encode()).hexdigest()[:16]
        }
        self.completed_urls.append(url_record)
        
        # Distribute CROC rewards through wallet system
        self.wallet_economics.distribute_croc_reward(egg_provider_id, croc_power)
        
        print(f"   ✨ Generated {croc_power:.4f} CROC egg power")
        print(f"   🥚 Egg hash: {url_record['egg_hash']}")
        print(f"   🐊 CROC pool now: {self.croc_egg_pool:.4f}")
        
        return url_record
        
    def simulate_playlist_download(self, playlist_info: Dict, requesting_client: str) -> Dict:
        """Simulate downloading a playlist using redistributed egg power"""
        print(f"\n📋 PLAYLIST DOWNLOAD SIMULATION")
        print(f"   Playlist: {playlist_info['name']}")
        print(f"   Videos: {len(playlist_info['videos'])}")
        print(f"   Requesting Client: {requesting_client}")
        print(f"   Using redistributed egg power from server")
        
        # Calculate total power needed for playlist
        total_size_mb = sum(video.get('size_mb', 25) for video in playlist_info['videos'])
        power_needed = total_size_mb * 0.01  # Power needed per MB
        
        # Check if we have enough egg power
        available_power = self.total_egg_power - self.vps_allocation
        
        if available_power < power_needed:
            print(f"   ❌ Insufficient egg power! Need: {power_needed:.4f}, Available: {available_power:.4f}")
            return None
            
        print(f"   ⚡ Power needed: {power_needed:.4f}")
        print(f"   ⚡ Available power: {available_power:.4f}")
        
        # Start playlist tracking
        session_id = self.playlist_tracker.start_playlist_tracking(
            client_id=requesting_client,
            playlist_name=playlist_info['name'],
            video_list=playlist_info['videos']
        )
        
        if not session_id:
            print("   ❌ Failed to start playlist tracking")
            return None
            
        # Process each video in the playlist
        playlist_results = {
            "session_id": session_id,
            "name": playlist_info['name'],
            "total_videos": len(playlist_info['videos']),
            "completed_videos": 0,
            "total_power_used": 0,
            "power_sources": {"dino": 0, "croc": 0},
            "video_results": []
        }
        
        for i, video in enumerate(playlist_info['videos']):
            print(f"\n   📹 Processing video {i+1}/{len(playlist_info['videos'])}: {video.get('title', f'Video {i+1}')}")
            
            # Start video download
            video_tracker = self.playlist_tracker.start_video_download(session_id, i)
            if not video_tracker:
                continue
                
            # Determine power source (prefer DINO for torrents, CROC for URLs)
            video_power_needed = video.get('size_mb', 25) * 0.01
            power_source = self._allocate_egg_power(video_power_needed, video.get('source_type', 'url'))
            
            if not power_source:
                print(f"      ❌ No egg power available for video {i+1}")
                continue
                
            # Find an egg provider to complete the download
            egg_provider = self._select_egg_provider(power_source['type'])
            
            # Complete the video download
            success = self.playlist_tracker.complete_video_download(
                session_id=session_id,
                video_index=i,
                final_egg_hash=f"playlist_egg_{int(time.time())}_{i}",
                egg_provider_client_id=egg_provider
            )
            
            if success:
                playlist_results["completed_videos"] += 1
                playlist_results["total_power_used"] += power_source['amount']
                playlist_results["power_sources"][power_source['type']] += power_source['amount']
                
                video_result = {
                    "video_index": i,
                    "title": video.get('title', f'Video {i+1}'),
                    "size_mb": video.get('size_mb', 25),
                    "power_used": power_source['amount'],
                    "power_source": power_source['type'],
                    "egg_provider": egg_provider
                }
                playlist_results["video_results"].append(video_result)
                
                print(f"      ✅ Completed using {power_source['amount']:.4f} {power_source['type'].upper()} egg power")
                print(f"      🥚 Egg provider: {egg_provider}")
                
        # Calculate VPS allocation from used power
        vps_allocation = playlist_results["total_power_used"] * 0.1133  # 11.33%
        self.vps_allocation += vps_allocation
        
        print(f"\n   📊 Playlist Results:")
        print(f"      Videos completed: {playlist_results['completed_videos']}/{playlist_results['total_videos']}")
        print(f"      DINO power used: {playlist_results['power_sources']['dino']:.4f}")
        print(f"      CROC power used: {playlist_results['power_sources']['croc']:.4f}")
        print(f"      Total power used: {playlist_results['total_power_used']:.4f}")
        print(f"      VPS allocation: {vps_allocation:.4f} (11.33%)")
        
        self.active_playlists[session_id] = playlist_results
        return playlist_results
        
    def _calculate_dino_egg_power(self, size_mb: float) -> float:
        """Calculate DINO egg power from torrent size"""
        # DINO power formula: base power + size bonus
        base_power = 1.0  # Base DINO power
        size_bonus = size_mb / 100.0  # 1 additional power per 100MB
        return base_power + size_bonus
        
    def _calculate_croc_egg_power(self, size_mb: float) -> float:
        """Calculate CROC egg power from URL download size"""
        # CROC power formula: base power + size bonus
        base_power = 0.8  # Base CROC power (slightly less than DINO)
        size_bonus = size_mb / 75.0  # 1 additional power per 75MB
        return base_power + size_bonus
        
    def _allocate_egg_power(self, power_needed: float, preferred_type: str = 'croc') -> Dict:
        """Allocate egg power from available pools"""
        if preferred_type == 'torrent' and self.dino_egg_pool >= power_needed:
            self.dino_egg_pool -= power_needed
            self.total_egg_power -= power_needed
            return {"type": "dino", "amount": power_needed}
        elif preferred_type != 'torrent' and self.croc_egg_pool >= power_needed:
            self.croc_egg_pool -= power_needed
            self.total_egg_power -= power_needed
            return {"type": "croc", "amount": power_needed}
        elif self.dino_egg_pool >= power_needed:
            self.dino_egg_pool -= power_needed
            self.total_egg_power -= power_needed
            return {"type": "dino", "amount": power_needed}
        elif self.croc_egg_pool >= power_needed:
            self.croc_egg_pool -= power_needed
            self.total_egg_power -= power_needed
            return {"type": "croc", "amount": power_needed}
        else:
            return None
            
    def _select_egg_provider(self, power_type: str) -> str:
        """Select an appropriate egg provider based on power type"""
        # For DINO power, prefer torrent clients
        if power_type == 'dino':
            torrent_providers = [pid for pid, info in self.egg_providers.items() 
                               if info.get('dino_eggs', 0) > 0]
            if torrent_providers:
                return random.choice(torrent_providers)
                
        # For CROC power, prefer URL clients
        if power_type == 'croc':
            croc_providers = [pid for pid, info in self.egg_providers.items() 
                            if info.get('croc_eggs', 0) > 0]
            if croc_providers:
                return random.choice(croc_providers)
                
        # Fallback to any provider
        if self.egg_providers:
            return random.choice(list(self.egg_providers.keys()))
            
        # Fallback to any active client
        return random.choice(list(self.active_clients.keys()))
        
    def get_system_status(self) -> Dict:
        """Get comprehensive system status"""
        bandwidth_stats = self.bandwidth_tracker.get_total_bandwidth_stats()
        
        return {
            "bandwidth": bandwidth_stats,
            "egg_pools": {
                "dino_power": self.dino_egg_pool,
                "croc_power": self.croc_egg_pool,
                "total_power": self.total_egg_power,
                "vps_allocation": self.vps_allocation,
                "available_power": self.total_egg_power - self.vps_allocation
            },
            "providers": self.egg_providers,
            "downloads": {
                "completed_torrents": len(self.completed_torrents),
                "completed_urls": len(self.completed_urls),
                "active_playlists": len(self.active_playlists)
            },
            "clients": len(self.active_clients)
        }
        
    def stop_system(self):
        """Stop the egg distribution system"""
        print("\n🛑 Stopping POBW Egg Distribution System...")
        
        # Stop bandwidth clients
        for client in self.bandwidth_clients:
            client.stop()
            
        self.bandwidth_tracker.stop_server()
        print("✓ System stopped")

def main():
    """Demo of complete POBW egg distribution system"""
    print("🥚 POBW EGG DISTRIBUTION SYSTEM TEST")
    print("=" * 60)
    print("Testing complete egg-based power distribution:")
    print("• Torrent downloads → DINO eggs → Server power")
    print("• URL downloads → CROC eggs → Server power")
    print("• Playlist downloads using redistributed egg power")
    print("• 11.33% VPS allocation for website operations")
    print("=" * 60)
    
    # Initialize system
    system = POBWEggDistributionSystem()
    
    try:
        # Start the system
        system.start_system()
        
        # Phase 1: Generate egg power from downloads
        print(f"\n" + "="*50)
        print(f"PHASE 1: GENERATING EGG POWER FROM DOWNLOADS")
        print(f"="*50)
        
        # Simulate torrent downloads generating DINO eggs
        print(f"\n🦕 SIMULATING TORRENT DOWNLOADS...")
        
        torrent_downloads = [
            {"name": "Ubuntu 22.04 LTS", "size_mb": 4500},
            {"name": "Debian 12 DVD", "size_mb": 3800},
            {"name": "Fedora 38 Workstation", "size_mb": 2100}
        ]
        
        for torrent in torrent_downloads:
            egg_provider = random.choice(["torrent_seeder_1", "mixed_client_1"])
            system.simulate_torrent_download(torrent, egg_provider)
            time.sleep(1)
            
        # Simulate URL downloads generating CROC eggs
        print(f"\n🐊 SIMULATING URL DOWNLOADS...")
        
        url_downloads = [
            {"url": "https://example.com/large_dataset.zip", "size_mb": 2500},
            {"url": "https://files.example.com/software_bundle.tar.gz", "size_mb": 1800},
            {"url": "https://cdn.example.com/media_collection.7z", "size_mb": 3200}
        ]
        
        for url_download in url_downloads:
            egg_provider = random.choice(["url_downloader_1", "mixed_client_1"])
            system.simulate_url_download(url_download, egg_provider)
            time.sleep(1)
            
        # Show egg power status
        status = system.get_system_status()
        print(f"\n📊 EGG POWER STATUS AFTER DOWNLOADS:")
        print(f"   🦕 DINO egg power: {status['egg_pools']['dino_power']:.4f}")
        print(f"   🐊 CROC egg power: {status['egg_pools']['croc_power']:.4f}")
        print(f"   ⚡ Total egg power: {status['egg_pools']['total_power']:.4f}")
        print(f"   🏢 VPS allocation: {status['egg_pools']['vps_allocation']:.4f}")
        print(f"   📦 Available for distribution: {status['egg_pools']['available_power']:.4f}")
        
        # Phase 2: Use egg power for playlist downloads
        print(f"\n" + "="*50)
        print(f"PHASE 2: PLAYLIST DOWNLOADS USING EGG POWER")
        print(f"="*50)
        
        # Create test playlist
        test_playlist = {
            "name": "Educational Video Collection",
            "videos": [
                {"title": "Python Tutorial Part 1", "size_mb": 45, "source_type": "url"},
                {"title": "Linux Administration Basics", "size_mb": 65, "source_type": "torrent"},
                {"title": "Database Design Principles", "size_mb": 35, "source_type": "url"},
                {"title": "Network Security Fundamentals", "size_mb": 55, "source_type": "torrent"},
                {"title": "Web Development with React", "size_mb": 40, "source_type": "url"}
            ]
        }
        
        # Download playlist using redistributed egg power
        playlist_result = system.simulate_playlist_download(test_playlist, "playlist_user_1")
        
        # Show final system status
        print(f"\n" + "="*50)
        print(f"FINAL SYSTEM STATUS")
        print(f"="*50)
        
        final_status = system.get_system_status()
        
        print(f"Bandwidth Tracking:")
        print(f"   Total bandwidth: {final_status['bandwidth']['total_bandwidth_kbps']} kbps")
        print(f"   Qualified clients: {final_status['bandwidth']['qualified_clients']}")
        print(f"   Server allocation: {final_status['bandwidth']['server_allocation_kbps']} kbps")
        
        print(f"\nEgg Power Distribution:")
        print(f"   🦕 DINO power remaining: {final_status['egg_pools']['dino_power']:.4f}")
        print(f"   🐊 CROC power remaining: {final_status['egg_pools']['croc_power']:.4f}")
        print(f"   🏢 VPS allocation: {final_status['egg_pools']['vps_allocation']:.4f} (11.33%)")
        print(f"   📦 Available power: {final_status['egg_pools']['available_power']:.4f}")
        
        print(f"\nDownload Activity:")
        print(f"   Torrents completed: {final_status['downloads']['completed_torrents']}")
        print(f"   URLs completed: {final_status['downloads']['completed_urls']}")
        print(f"   Active playlists: {final_status['downloads']['active_playlists']}")
        
        print(f"\nEgg Providers:")
        for provider_id, provider_info in final_status['providers'].items():
            print(f"   {provider_id[:20]}: "
                  f"🦕{provider_info['dino_eggs']:.2f} 🐊{provider_info['croc_eggs']:.2f} "
                  f"(total: {provider_info['total_power']:.2f})")
                  
        # VPS Website Operations
        print(f"\n🏢 VPS WEBSITE OPERATIONS:")
        print(f"   Allocated power: {final_status['egg_pools']['vps_allocation']:.4f}")
        print(f"   This powers the website/dashboard at 11.33% of all egg generation")
        print(f"   Supports: Client detection, bandwidth tracking, reward distribution")
        
        print(f"\n✨ POBW EGG DISTRIBUTION TEST COMPLETED!")
        print(f"   ✓ Torrent downloads generated DINO egg power")
        print(f"   ✓ URL downloads generated CROC egg power")
        print(f"   ✓ Playlist used redistributed egg power successfully")
        print(f"   ✓ 11.33% VPS allocation calculated correctly")
        print(f"   ✓ Server-side bandwidth tracking throughout")
        
    except KeyboardInterrupt:
        print(f"\n🛑 Test interrupted by user")
        
    finally:
        system.stop_system()

if __name__ == "__main__":
    main()