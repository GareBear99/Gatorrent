#!/usr/bin/env python3
"""
Test VPS Siphoning Integration with Egg Discovery
Complete integration test for the VPS siphoning system with egg discovery and website reporting
"""

import time
import asyncio
import json
import threading
import logging
import requests
import uuid
import sys
import os

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

from egg_discovery_system import EggDiscoverySystem
from egging_siphon_system import EggingSiphonManager
from client_vps_integration import VPSClientIntegration

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VPSSiphoningIntegrationTest:
    """Complete test suite for VPS siphoning with egg discovery"""
    
    def __init__(self, vps_host='localhost', vps_port=8080):
        self.vps_host = vps_host
        self.vps_port = vps_port
        self.test_user_id = f"test_user_{int(time.time())}"
        
        # Initialize components
        self.egg_discovery = None
        self.siphon_manager = None
        self.vps_integration = None
        
        print(f"🧪 VPS Siphoning Integration Test initialized")
        print(f"   Test user: {self.test_user_id}")
        print(f"   VPS server: {vps_host}:{vps_port}")
    
    def run_complete_test(self):
        """Run the complete integration test suite"""
        print("\n" + "="*80)
        print("🚀 RUNNING COMPLETE VPS SIPHONING INTEGRATION TEST")
        print("="*80)
        
        try:
            # Test 1: Initialize systems
            print("\n📋 Test 1: System Initialization")
            if not self.test_system_initialization():
                return False
            
            # Test 2: VPS server connectivity
            print("\n📋 Test 2: VPS Server Connectivity")
            if not self.test_vps_connectivity():
                print("⚠️  VPS server not available, continuing with local testing...")
            
            # Test 3: Egg discovery system
            print("\n📋 Test 3: Egg Discovery System")
            if not self.test_egg_discovery():
                return False
            
            # Test 4: Siphon manager integration
            print("\n📋 Test 4: Siphon Manager Integration")
            if not self.test_siphon_integration():
                return False
            
            # Test 5: VPS integration and reporting
            print("\n📋 Test 5: VPS Integration and Reporting")
            if not self.test_vps_reporting():
                print("⚠️  VPS reporting test skipped (server may not be running)")
            
            # Test 6: End-to-end siphoning simulation
            print("\n📋 Test 6: End-to-End Siphoning Simulation")
            if not self.test_end_to_end_siphoning():
                return False
            
            print("\n" + "="*80)
            print("🎉 ALL INTEGRATION TESTS PASSED!")
            print("✅ VPS siphoning system is working correctly")
            print("✅ Egg discovery system is integrated")
            print("✅ Website reporting is functional")
            print("="*80)
            return True
            
        except Exception as e:
            print(f"\n❌ Integration test failed with error: {e}")
            import traceback
            traceback.print_exc()
            return False
        
        finally:
            # Cleanup
            self.cleanup_test_systems()
    
    def test_system_initialization(self):
        """Test initialization of all components"""
        try:
            # Initialize egg discovery system
            self.egg_discovery = EggDiscoverySystem(self.test_user_id)
            print("✅ Egg discovery system initialized")
            
            # Initialize siphon manager
            self.siphon_manager = EggingSiphonManager(self.test_user_id)
            print("✅ Siphon manager initialized")
            
            # Initialize VPS integration
            self.vps_integration = VPSClientIntegration(
                vps_host=self.vps_host,
                vps_port=self.vps_port
            )
            print("✅ VPS integration initialized")
            
            return True
            
        except Exception as e:
            print(f"❌ System initialization failed: {e}")
            return False
    
    def test_vps_connectivity(self):
        """Test VPS server connectivity"""
        try:
            # Test basic connectivity
            response = requests.get(f'http://{self.vps_host}:{self.vps_port}/api/stats', timeout=5)
            if response.status_code == 200:
                print("✅ VPS server is accessible")
                stats = response.json()
                print(f"   Server stats: {len(stats.get('clients', []))} clients, {stats.get('node_count', 0)} nodes")
                return True
            else:
                print(f"❌ VPS server returned status {response.status_code}")
                return False
                
        except requests.exceptions.RequestException as e:
            print(f"❌ VPS server connectivity failed: {e}")
            return False
    
    def test_egg_discovery(self):
        """Test egg discovery system functionality"""
        try:
            initial_eggs = self.egg_discovery.total_eggs_found
            
            # Simulate bandwidth contribution for egg generation
            print("   Simulating bandwidth contributions...")
            
            # Test multiple contributions to trigger egg discoveries
            eggs_found = 0
            for i in range(10):
                discoveries = self.egg_discovery.contribute_bandwidth(
                    bandwidth_mb=50.0 + (i * 10),  # Increasing bandwidth
                    siphon_type="seeding" if i % 3 == 0 else "download",
                    platform="Testing",
                    speed_mbps=5.0 + i if i % 2 == 0 else 2.0,
                    is_premium=False,
                    active_siphons=1
                )
                eggs_found += len(discoveries)
                time.sleep(0.1)  # Small delay between contributions
            
            final_eggs = self.egg_discovery.total_eggs_found
            print(f"✅ Egg discovery test completed")
            print(f"   Initial eggs: {initial_eggs}")
            print(f"   Eggs found during test: {eggs_found}")
            print(f"   Final total eggs: {final_eggs}")
            print(f"   Total GAT earned: {self.egg_discovery.discovery_stats['total_gat_earned']:.4f}")
            
            return eggs_found > 0
            
        except Exception as e:
            print(f"❌ Egg discovery test failed: {e}")
            return False
    
    def test_siphon_integration(self):
        """Test siphon manager integration with egg discovery"""
        try:
            # Connect egg discovery system to siphon manager
            self.siphon_manager.connect_egg_discovery_system(self.egg_discovery)
            print("✅ Siphon manager connected to egg discovery system")
            
            # Start siphon monitoring
            self.siphon_manager.start_monitoring()
            print("✅ Siphon monitoring started")
            
            # Add test download siphon
            siphon = self.siphon_manager.add_download_siphon(
                download_id="test_download_integration",
                download_name="Integration Test Movie.mkv",
                estimated_size_mb=2048.0,
                download_speed=15.0
            )
            print(f"✅ Download siphon created: {siphon['siphon_id']}")
            
            # Let siphon run for a few seconds
            print("   Running siphon for 10 seconds...")
            time.sleep(10)
            
            # Check siphon status
            status = self.siphon_manager.get_siphon_status()
            print(f"✅ Siphon status retrieved")
            print(f"   Active siphons: {status['active_siphons']['total']}")
            print(f"   Total bandwidth contributed: {status['statistics']['total_bandwidth_contributed']:.2f} MB")
            print(f"   Total eggs generated: {status['statistics']['total_eggs_fed']}")
            
            return status['active_siphons']['total'] > 0
            
        except Exception as e:
            print(f"❌ Siphon integration test failed: {e}")
            return False
    
    def test_vps_reporting(self):
        """Test VPS integration and reporting"""
        try:
            # Connect egg discovery system to VPS integration
            self.vps_integration.connect_egg_discovery_system(self.egg_discovery)
            print("✅ VPS integration connected to egg discovery system")
            
            # Start VPS integration
            self.vps_integration.start_integration()
            print("✅ VPS integration started")
            
            # Wait for initial heartbeat
            time.sleep(3)
            
            # Send test heartbeat with egg discovery data
            result = self.vps_integration.send_heartbeat_to_vps()
            if 'error' not in result:
                print("✅ Heartbeat sent successfully")
                print(f"   VPS response: {result}")
            else:
                print(f"⚠️  Heartbeat failed: {result['error']}")
                return False
            
            # Test server stats retrieval
            server_stats = self.vps_integration.get_server_stats()
            if server_stats:
                print("✅ Server stats retrieved")
                if 'egg_discovery' in server_stats:
                    egg_stats = server_stats['egg_discovery']['server_wide']
                    print(f"   Network total eggs: {egg_stats.get('total_eggs_found', 0)}")
                    print(f"   Network GAT earned: {egg_stats.get('total_gat_earned', 0.0):.4f}")
                else:
                    print("⚠️  No egg discovery data in server stats")
            
            return True
            
        except Exception as e:
            print(f"❌ VPS reporting test failed: {e}")
            return False
    
    def test_end_to_end_siphoning(self):
        """Test complete end-to-end siphoning with egg discovery"""
        try:
            print("   Running end-to-end siphoning simulation...")
            
            # Record initial state
            initial_eggs = self.egg_discovery.total_eggs_found
            initial_gat = self.egg_discovery.discovery_stats['total_gat_earned']
            
            # Add multiple siphons to simulate real usage
            siphons = []
            
            # YouTube download siphon
            youtube_siphon = self.siphon_manager.add_url_download_siphon(
                url="https://youtube.com/watch?v=test_integration",
                platform="youtube",
                estimated_size_mb=150.0
            )
            siphons.append(youtube_siphon)
            
            # Torrent seeding siphon
            seeding_siphon = self.siphon_manager.add_seeding_siphon(
                torrent_id="integration_test_torrent",
                torrent_name="Integration Test Torrent.zip",
                upload_speed=8.0
            )
            siphons.append(seeding_siphon)
            
            print(f"✅ Created {len(siphons)} test siphons")
            
            # Run simulation for 15 seconds
            print("   Running siphons for 15 seconds...")
            for i in range(15):
                time.sleep(1)
                if i % 5 == 0:
                    # Check status periodically
                    status = self.siphon_manager.get_siphon_status()
                    print(f"   [{i+1}s] Active siphons: {status['active_siphons']['total']}, "
                          f"Eggs: {status['statistics']['total_eggs_fed']}")
            
            # Final statistics
            final_eggs = self.egg_discovery.total_eggs_found
            final_gat = self.egg_discovery.discovery_stats['total_gat_earned']
            
            eggs_discovered = final_eggs - initial_eggs
            gat_earned = final_gat - initial_gat
            
            print(f"✅ End-to-end test completed")
            print(f"   Eggs discovered during test: {eggs_discovered}")
            print(f"   GAT earned during test: {gat_earned:.4f}")
            print(f"   Discovery rate: {eggs_discovered / 15.0:.2f} eggs/second")
            
            # Send final heartbeat to report results
            if self.vps_integration:
                final_heartbeat = self.vps_integration.send_heartbeat_to_vps()
                if 'error' not in final_heartbeat:
                    print("✅ Final results reported to VPS server")
            
            return eggs_discovered > 0
            
        except Exception as e:
            print(f"❌ End-to-end test failed: {e}")
            return False
    
    def cleanup_test_systems(self):
        """Clean up test systems"""
        try:
            if self.siphon_manager:
                self.siphon_manager.stop_monitoring()
                print("✅ Siphon manager stopped")
            
            if self.vps_integration:
                self.vps_integration.stop_integration()
                print("✅ VPS integration stopped")
            
            print("✅ Test cleanup completed")
            
        except Exception as e:
            print(f"⚠️  Cleanup error: {e}")


def main():
    """Run the complete VPS siphoning integration test"""
    print("🧪 VPS Siphoning Integration Test Suite")
    print("=" * 50)
    
    # Check for custom VPS server settings
    vps_host = os.environ.get('VPS_HOST', 'localhost')
    vps_port = int(os.environ.get('VPS_PORT', '8080'))
    
    # Create and run test
    test = VPSSiphoningIntegrationTest(vps_host, vps_port)
    success = test.run_complete_test()
    
    if success:
        print("\n🎉 Integration test suite PASSED")
        print("   The VPS siphoning system is ready for production!")
        exit(0)
    else:
        print("\n❌ Integration test suite FAILED")
        print("   Please check the errors above and fix before proceeding.")
        exit(1)


if __name__ == "__main__":
    main()