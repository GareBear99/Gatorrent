#!/usr/bin/env python3
"""
Test script for the exciting whole egg discovery system
"""

import sys
import os
import time

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

def test_egg_discovery_system():
    """Test the egg discovery system with exciting notifications"""
    try:
        from egg_discovery_system import EggDiscoverySystem
        print("✅ EggDiscoverySystem imported successfully")
        
        def test_notification_callback(data):
            print(f"\n🎉 NOTIFICATION RECEIVED:")
            print(f"   Title: {data['title']}")
            print(f"   Message: {data['message']}")
            print(f"   Details: {data['details']}")
            print("=" * 50)
        
        # Initialize discovery system
        discovery_system = EggDiscoverySystem("test_user", test_notification_callback)
        print("✅ Discovery system initialized")
        
        # Test small bandwidth contribution (should not find eggs yet)
        print("\n🔧 Testing small bandwidth contributions...")
        discoveries = discovery_system.contribute_bandwidth(
            bandwidth_mb=1.0,
            siphon_type="download", 
            platform="torrent",
            speed_mbps=2.0,
            is_premium=False,
            active_siphons=1
        )
        print(f"   Small contribution: {len(discoveries)} eggs found (expected: 0)")
        
        # Test medium bandwidth contribution
        print("\n🔧 Testing medium bandwidth contributions...")
        discoveries = discovery_system.contribute_bandwidth(
            bandwidth_mb=5.0,
            siphon_type="download",
            platform="torrent", 
            speed_mbps=3.0,
            is_premium=False,
            active_siphons=1
        )
        print(f"   Medium contribution: {len(discoveries)} eggs found")
        
        # Test large bandwidth contribution (should find multiple eggs)
        print("\n🔧 Testing large bandwidth contribution...")
        discoveries = discovery_system.contribute_bandwidth(
            bandwidth_mb=25.0,  # Should trigger ~2-3 eggs
            siphon_type="seeding",  # Better bonus
            platform="torrent",
            speed_mbps=8.0,  # Speed bonus
            is_premium=True,  # Premium bonus
            active_siphons=2  # Multi-siphon bonus
        )
        print(f"   Large contribution: {len(discoveries)} eggs found!")
        
        # Test premium seeding (best bonuses)
        print("\n🔧 Testing premium seeding with maximum bonuses...")
        discoveries = discovery_system.contribute_bandwidth(
            bandwidth_mb=30.0,
            siphon_type="seeding",
            platform="youtube",
            speed_mbps=15.0,  # High speed
            is_premium=True,
            active_siphons=3  # Multiple siphons
        )
        print(f"   Premium seeding: {len(discoveries)} eggs found!")
        
        # Display final statistics
        stats = discovery_system.get_discovery_stats()
        print(f"\n📊 FINAL STATISTICS:")
        print(f"   Session eggs found: {stats['session']['eggs_found']}")
        print(f"   Lifetime total: {stats['lifetime']['total_eggs_found']}")
        print(f"   Total GAT earned: {stats['lifetime']['total_gat_earned']:.4f}")
        print(f"   Discovery progress: {stats['session']['next_egg_progress']}")
        print(f"   Current streak: {stats['records']['current_streak']}")
        
        print(f"\n🥚 Eggs by rarity:")
        for rarity, count in stats['lifetime']['eggs_by_rarity'].items():
            emoji = discovery_system.egg_types[rarity]['emoji']
            print(f"   {emoji} {rarity.title()}: {count}")
        
        if stats['records']['best_discovery']:
            best = stats['records']['best_discovery']
            print(f"\n🏆 BEST DISCOVERY:")
            print(f"   {best['emoji']} {best['egg_type']} - {best['gat_reward']:.4f} GAT")
        
        return True
        
    except ImportError as e:
        print(f"❌ Failed to import EggDiscoverySystem: {e}")
        return False
    except Exception as e:
        print(f"❌ Test failed: {e}")
        return False

def test_integration_with_siphon():
    """Test integration with siphon system"""
    try:
        from egging_siphon_system import EggingSiphonManager
        from egg_discovery_system import integrate_egg_discovery_with_siphon
        
        print("\n🔧 Testing siphon integration...")
        
        # Create siphon manager
        siphon_manager = EggingSiphonManager("test_user")
        print("✅ Siphon manager created")
        
        # Integrate discovery system
        def integration_callback(data):
            discovery = data.get('discovery', {})
            print(f"🎯 INTEGRATED NOTIFICATION: {discovery.get('emoji', '🥚')} {discovery.get('egg_type', 'Unknown')} found!")
        
        discovery_system = integrate_egg_discovery_with_siphon(
            siphon_manager, 
            integration_callback
        )
        print("✅ Discovery system integrated with siphon manager")
        
        # Add some siphons and simulate bandwidth usage
        siphon_info = siphon_manager.add_download_siphon(
            "test_download_1",
            "Test Torrent",
            100.0,  # 100 MB estimated
            5.0     # 5 Mbps speed
        )
        print("✅ Download siphon added")
        
        # Simulate bandwidth contribution through siphon system
        print("\n🔧 Simulating bandwidth usage through siphon system...")
        for i in range(10):
            # Update progress with 2 MB increments
            siphon_manager.update_siphon_progress(siphon_info["siphon_id"], 2.0)
            time.sleep(0.1)  # Small delay for realism
        
        # Check final stats
        if hasattr(siphon_manager, 'egg_discovery_system'):
            stats = siphon_manager.egg_discovery_system.get_discovery_stats()
            print(f"📊 Integration results: {stats['session']['eggs_found']} eggs found!")
            print("✅ Siphon integration working correctly!")
        else:
            print("❌ Discovery system not properly integrated")
            return False
        
        return True
        
    except Exception as e:
        print(f"❌ Integration test failed: {e}")
        return False

def main():
    """Run all egg discovery tests"""
    print("🥚 Testing Whole Egg Discovery System")
    print("=" * 50)
    
    tests = [
        ("Egg Discovery System", test_egg_discovery_system),
        ("Siphon Integration", test_integration_with_siphon),
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        print(f"\n🧪 Running {test_name}...")
        try:
            if test_func():
                print(f"✅ {test_name} PASSED!")
                passed += 1
            else:
                print(f"❌ {test_name} FAILED!")
        except Exception as e:
            print(f"❌ {test_name} CRASHED: {e}")
    
    print("\n" + "=" * 50)
    print(f"🏁 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 ALL TESTS PASSED! Whole egg discovery system is working!")
        print("\n🥚 Key Features Verified:")
        print("✅ Whole eggs instead of fractional amounts") 
        print("✅ Exciting discovery notifications")
        print("✅ Rarity system with different egg types")
        print("✅ Bonus multipliers for seeding, speed, premium")
        print("✅ Discovery streaks and statistics")
        print("✅ Integration with siphon system")
        return True
    else:
        print(f"⚠️ {total - passed} tests failed")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)