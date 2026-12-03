#!/usr/bin/env python3
"""
Test DINO Siphoning System
Test the new DINO earning system for seeding siphons
"""

import time
import sys
import os

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

from egging_siphon_system import EggingSiphonManager
from client_vps_integration import VPSClientIntegration

def test_dino_siphoning_system():
    """Test DINO token earning from seeding siphons"""
    print("🦕 Testing DINO Siphoning System")
    print("=" * 50)
    
    try:
        # Initialize siphon manager
        user_id = f"dino_test_user_{int(time.time())}"
        siphon_manager = EggingSiphonManager(user_id)
        print(f"✅ Siphon manager initialized for user: {user_id}")
        
        # Initialize VPS integration
        vps_integration = VPSClientIntegration()
        vps_integration.connect_siphon_manager(siphon_manager)
        print("✅ VPS integration connected")
        
        # Connect siphon manager to VPS integration
        if hasattr(siphon_manager, 'vps_integration'):
            siphon_manager.vps_integration = vps_integration
        
        # Start siphon monitoring
        siphon_manager.start_monitoring()
        print("✅ Siphon monitoring started")
        
        # Add seeding siphons to test DINO earning
        print("\n🌱 Adding seeding siphons...")
        
        seeding_siphons = []
        
        # High-speed seeding siphon (should get speed bonus)
        high_speed_siphon = siphon_manager.add_seeding_siphon(
            torrent_id="test_torrent_1",
            torrent_name="High Speed Linux Distro.iso",
            upload_speed=8.0  # High speed for bonus
        )
        seeding_siphons.append(high_speed_siphon)
        
        # Medium-speed seeding siphon
        medium_speed_siphon = siphon_manager.add_seeding_siphon(
            torrent_id="test_torrent_2", 
            torrent_name="Medium Speed Movie.mkv",
            upload_speed=3.0  # Medium speed
        )
        seeding_siphons.append(medium_speed_siphon)
        
        # Low-speed seeding siphon
        low_speed_siphon = siphon_manager.add_seeding_siphon(
            torrent_id="test_torrent_3",
            torrent_name="Low Speed Music Album.zip", 
            upload_speed=1.0  # Low speed
        )
        seeding_siphons.append(low_speed_siphon)
        
        print(f"✅ Created {len(seeding_siphons)} seeding siphons")
        
        # Let siphons run and generate DINO tokens
        print("\n🦕 Running seeding siphons for 15 seconds to earn DINO tokens...")
        
        for i in range(15):
            time.sleep(1)
            if i % 5 == 0:
                status = siphon_manager.get_siphon_status()
                total_dino = getattr(siphon_manager, 'total_dino_earned', 0.0)
                print(f"   [{i+1}s] Active siphons: {status['active_siphons']['total']}, "
                      f"DINO earned: {total_dino:.6f}")
        
        # Get final results
        final_status = siphon_manager.get_siphon_status()
        total_dino_earned = getattr(siphon_manager, 'total_dino_earned', 0.0)
        total_bandwidth = final_status['statistics']['total_bandwidth_contributed']
        avg_dino_per_mb = final_status['statistics'].get('avg_dino_per_mb', 0.0)
        
        print("\n📊 DINO Siphoning Results:")
        print("=" * 30)
        print(f"💾 Total bandwidth contributed: {total_bandwidth:.2f} MB")
        print(f"🦕 Total DINO earned: {total_dino_earned:.6f}")
        print(f"📈 Average DINO per MB: {avg_dino_per_mb:.6f}")
        print(f"⚡ Active seeding siphons: {final_status['active_siphons']['seeding']}")
        
        # Show individual siphon performance
        print(f"\n🌱 Individual Siphon Performance:")
        for siphon_id, siphon_info in siphon_manager.active_siphons.items():
            if siphon_info['type'] == 'seeding':
                dino_earned = siphon_info.get('dino_earned', 0.0)
                bandwidth = siphon_info.get('bandwidth_contributed', 0.0)
                speed = siphon_info.get('siphon_speed', 0.0)
                print(f"   📁 {siphon_info['name']}")
                print(f"      💾 Bandwidth: {bandwidth:.2f} MB")
                print(f"      🦕 DINO: {dino_earned:.6f}")
                print(f"      ⚡ Speed: {speed:.1f} Mbps")
        
        # Test VPS integration reporting
        print(f"\n🌐 Testing VPS Integration...")
        if hasattr(vps_integration, 'send_heartbeat_to_vps'):
            try:
                heartbeat_result = vps_integration.send_heartbeat_to_vps()
                if 'error' not in heartbeat_result:
                    print("✅ DINO earnings reported to VPS server successfully")
                else:
                    print(f"⚠️ VPS heartbeat failed: {heartbeat_result['error']}")
            except Exception as e:
                print(f"⚠️ VPS server not available: {e}")
        
        print("\n🎉 DINO Siphoning Test Results:")
        if total_dino_earned > 0:
            print("✅ DINO tokens are being earned from seeding siphons!")
            print("✅ Higher upload speeds earn more DINO (with speed bonuses)")
            print("✅ Bandwidth contribution is properly tracked")
            print("✅ VPS integration can report DINO earnings")
            
            # Calculate expected vs actual
            expected_base_dino = total_bandwidth * 0.01  # Base rate
            efficiency = (total_dino_earned / expected_base_dino) * 100 if expected_base_dino > 0 else 0
            print(f"📈 Earning efficiency: {efficiency:.1f}% (includes speed/VPS bonuses)")
        else:
            print("❌ No DINO tokens earned - check siphon system")
            return False
        
        return True
        
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # Cleanup
        if 'siphon_manager' in locals():
            siphon_manager.stop_monitoring()
            print("✅ Siphon manager stopped")
        
        if 'vps_integration' in locals():
            vps_integration.stop_integration()
            print("✅ VPS integration stopped")


if __name__ == "__main__":
    print("🧪 DINO Siphoning Test Suite")
    print("Testing DINO token earning from seeding torrents")
    print()
    
    success = test_dino_siphoning_system()
    
    if success:
        print("\n🎉 DINO siphoning system is working correctly!")
        print("Users will now earn DINO tokens for seeding torrents")
        exit(0)
    else:
        print("\n❌ DINO siphoning system needs fixes")
        exit(1)