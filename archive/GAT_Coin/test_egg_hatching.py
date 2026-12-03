#!/usr/bin/env python3
"""
Test script to simulate egg hatching and wallet integration
Demonstrates automatic key saving to wallet config
"""

import sys
import os

# Add parent directory to path to import egging system
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

try:
    from gat_egging_system import GATEgg
    print("✅ Successfully imported GATEgg system")
except ImportError as e:
    print(f"❌ Failed to import GATEgg system: {e}")
    sys.exit(1)

def test_croc_hatching():
    """Test croc evolution and key saving"""
    print("\n🐊 Testing Croc Evolution...")
    
    # Create a download egg
    egg = GATEgg("test_user_123", contribution_mbps=5.0, target_ratio=2.0)
    egg.egg_type = "download"
    egg.final_contribution_flag = True  # Simulate final contribution
    
    print(f"Created egg: {egg.egg_id}")
    print(f"Hash proof: {egg.hash_proof[:16]}...")
    
    # Complete the egg
    egg.is_completed = True
    
    # Evolve to croc
    success = egg.evolve_to_croc()
    if success:
        print(f"✅ Successfully evolved to croc!")
        print(f"🔑 Hatch Hash: {egg.hatch_hash[:16]}...")
        print(f"🔐 Validation Key: {egg.validation_key[:16]}...")
        print(f"💰 Reward: {egg.gat_reward} GAT")
    else:
        print("❌ Failed to evolve to croc")
    
    return egg

def test_dino_hatching():
    """Test dino evolution and key saving"""
    print("\n🦕 Testing Dino Evolution...")
    
    # Create a seeding egg
    egg = GATEgg("test_user_456", contribution_mbps=8.0, target_ratio=3.0)
    egg.egg_type = "seeding"
    egg.final_contribution_flag = True  # Simulate final contribution
    
    print(f"Created seeding egg: {egg.egg_id}")
    print(f"Hash proof: {egg.hash_proof[:16]}...")
    
    # Complete the egg
    egg.is_completed = True
    
    # Evolve to dino
    success = egg.evolve_to_dino()
    if success:
        print(f"✅ Successfully evolved to dino!")
        print(f"🔑 Hatch Hash: {egg.hatch_hash[:16]}...")
        print(f"🔐 Validation Key: {egg.validation_key[:16]}...")
        print(f"🦴 Reward: {egg.dino_reward} DINO")
    else:
        print("❌ Failed to evolve to dino")
    
    return egg

def check_wallet_config():
    """Check if keys were saved to wallet config"""
    print("\n📁 Checking Wallet Config...")
    
    wallet_config_path = os.path.join(os.path.dirname(__file__), "wallet_config.json")
    
    if os.path.exists(wallet_config_path):
        import json
        try:
            with open(wallet_config_path, 'r') as f:
                config = json.load(f)
            
            pending_count = len(config.get("pending_hatchings", {}))
            print(f"✅ Wallet config found with {pending_count} pending hatchings")
            
            if pending_count > 0:
                print("\n📋 Pending Hatchings:")
                for hatch_hash, data in config["pending_hatchings"].items():
                    print(f"  🔑 {hatch_hash[:16]}... ({data['creature_type']}) - {data['amount']} tokens")
            
            return True
        except Exception as e:
            print(f"❌ Error reading wallet config: {e}")
            return False
    else:
        print("⚠️ Wallet config not found - keys may not have been saved")
        return False

def main():
    """Main test function"""
    print("🧪 GAT Egg Hatching Test")
    print("=" * 50)
    
    # Test croc evolution
    croc_egg = test_croc_hatching()
    
    # Test dino evolution
    dino_egg = test_dino_hatching()
    
    # Check wallet config
    config_exists = check_wallet_config()
    
    print("\n" + "=" * 50)
    print("📊 Test Summary:")
    print(f"🐊 Croc Evolution: {'✅ Success' if croc_egg and croc_egg.is_hatched else '❌ Failed'}")
    print(f"🦕 Dino Evolution: {'✅ Success' if dino_egg and dino_egg.is_hatched else '❌ Failed'}")
    print(f"🔑 Wallet Config: {'✅ Found' if config_exists else '❌ Not Found'}")
    
    print("\n🎯 Next Steps:")
    print("1. Run the GAT Wallet: python launch_wallet.py")
    print("2. Check the 'Pending Hatchings' section")
    print("3. Try manual or automatic redemption")
    print("4. Verify tokens appear in your wallet balance")

if __name__ == "__main__":
    main()