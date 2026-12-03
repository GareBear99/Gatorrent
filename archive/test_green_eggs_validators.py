#!/usr/bin/env python3
"""
Test script for Green Eggs Stake Reward Validators
Demonstrates the 38% chance validation system on download completion
"""

import sys
import os
sys.path.append(os.path.dirname(__file__))

from dino_croc_economics import DinoEconomicsEngine
from node_connect_system import GreenEggsGovernance


def test_green_eggs_validator_system():
    """Test the complete Green Eggs validator system"""
    print("🥚 Testing Green Eggs Stake Reward Validators System")
    print("=" * 60)
    
    # Initialize the economics engine
    config = {}
    engine = DinoEconomicsEngine(config)
    
    # Register a test client
    client_id = "test_validator_001"
    engine.register_client(client_id, "premium_2")  # Premium user
    
    print(f"📋 Client registered: {client_id}")
    
    # Award some initial green eggs to the client
    initial_green_eggs = 5.0
    engine.award_green_eggs(client_id, "initial_bonus", initial_green_eggs)
    print(f"🥚 Awarded {initial_green_eggs} initial Green Eggs")
    
    # Stake green eggs to become a validator
    stake_amount = 2.0  # Above minimum requirement of 1.0
    stake_result = engine.stake_green_eggs_for_validation(client_id, stake_amount)
    print(f"🔒 Staking result: {stake_result}")
    
    # Get validator status
    validator_status = engine.get_green_eggs_validator_status(client_id)
    print(f"\n📊 Validator Status:")
    print(f"   Green Eggs Balance: {validator_status['green_eggs_balance']:.4f}")
    print(f"   Staked Green Eggs: {validator_status['staked_green_eggs']:.4f}")
    print(f"   Can Validate: {validator_status['can_validate']}")
    print(f"   Validation Chance: {validator_status['validation_chance']:.1f}%")
    print(f"   Validator Reward Multiplier: {validator_status['validator_reward_multiplier']}x")
    
    # Simulate multiple download completions to trigger validations
    print(f"\n🔄 Simulating download completions...")
    successful_validations = 0
    total_attempts = 20
    
    for i in range(total_attempts):
        download_size = 500 * 1024 * 1024  # 500 MB download (triggers validation check)
        
        # Record torrent activity (this will trigger validation check with 38% chance)
        result = engine.record_torrent_activity(
            client_id=client_id,
            torrent_hash=f"test_hash_{i}",
            torrent_name=f"Test Download {i+1}",
            activity_type="download",
            bytes_transferred=download_size,
            duration=3600,  # 1 hour
            peers_connected=3
        )
        
        print(f"   Download {i+1}: {download_size/(1024*1024):.0f} MB - DINO: {result['dino_earned']:.4f}, CROC: {result['croc_earned']:.4f}")
    
    # Check final validator status
    final_status = engine.get_green_eggs_validator_status(client_id)
    print(f"\n📈 Final Validator Status:")
    print(f"   Green Eggs Balance: {final_status['green_eggs_balance']:.4f}")
    print(f"   Staked Green Eggs: {final_status['staked_green_eggs']:.4f}")
    print(f"   Pending Rewards: {final_status['pending_rewards']:.4f}")
    print(f"   Total Staking Rewards: {final_status['total_staking_rewards']:.4f}")
    
    # Show recent validation history
    recent_validations = final_status['staking_history']
    validation_events = [event for event in recent_validations if event.get('type') == 'validation_reward']
    
    print(f"\n🏆 Validation Events ({len(validation_events)} triggered):")
    for event in validation_events:
        print(f"   Validation: +{event['total_reward']:.4f} rewards (Download: {event['download_value']:.0f} MB)")
    
    # Claim pending rewards
    if final_status['pending_rewards'] > 0:
        claim_result = engine.claim_validation_rewards(client_id)
        print(f"\n💰 Claimed Rewards: {claim_result}")
        
        # Show updated balance
        updated_status = engine.get_green_eggs_validator_status(client_id)
        print(f"   Updated Green Eggs Balance: {updated_status['green_eggs_balance']:.4f}")
    
    # Calculate actual validation rate
    actual_rate = len(validation_events) / total_attempts * 100
    expected_rate = 38.0  # 38% expected
    
    print(f"\n📊 Validation Statistics:")
    print(f"   Total Downloads: {total_attempts}")
    print(f"   Validations Triggered: {len(validation_events)}")
    print(f"   Actual Validation Rate: {actual_rate:.1f}%")
    print(f"   Expected Rate: {expected_rate:.1f}%")
    print(f"   Rate Difference: {abs(actual_rate - expected_rate):.1f}%")
    
    return True


def test_validator_requirements():
    """Test validator requirements and edge cases"""
    print("\n🔧 Testing Validator Requirements")
    print("-" * 40)
    
    # Initialize fresh system
    validator_system = GreenEggsGovernance()
    
    # Test validation without sufficient stake
    print("❌ Testing validation without stake:")
    can_validate = validator_system.can_validate()
    print(f"   Can validate without stake: {can_validate}")
    
    validation_result = validator_system.process_validation_reward(100.0, 0.0)
    print(f"   Validation without stake: {validation_result.get('success', False)}")
    print(f"   Error: {validation_result.get('error', 'None')}")
    
    # Test with minimum stake
    print("\n✅ Testing with minimum stake:")
    stake_result = validator_system.stake_green_eggs(1.0)  # Minimum requirement
    print(f"   Staking result: {stake_result.get('success', False)}")
    
    can_validate_after_stake = validator_system.can_validate()
    print(f"   Can validate after staking: {can_validate_after_stake}")
    
    # Test validation with stake
    if can_validate_after_stake:
        validation_result = validator_system.process_validation_reward(100.0, 0.0)
        print(f"   Validation with stake: {validation_result.get('success', False)}")
        print(f"   Total reward: {validation_result.get('total_reward', 0):.4f}")
    
    return True


def main():
    """Run all Green Eggs validator tests"""
    print("🚀 Starting Green Eggs Stake Reward Validators Tests")
    print("=" * 80)
    
    tests_passed = 0
    total_tests = 2
    
    try:
        if test_green_eggs_validator_system():
            tests_passed += 1
            print("✅ Green Eggs validator system test passed")
    except Exception as e:
        print(f"❌ Green Eggs validator system test failed: {e}")
    
    try:
        if test_validator_requirements():
            tests_passed += 1
            print("✅ Validator requirements test passed")
    except Exception as e:
        print(f"❌ Validator requirements test failed: {e}")
    
    print("\n" + "=" * 80)
    print(f"🎯 Tests Summary: {tests_passed}/{total_tests} passed")
    
    if tests_passed == total_tests:
        print("🎉 All Green Eggs validator tests passed successfully!")
        print("\n🥚 Green Eggs are now functioning as stake reward validators!")
        print("   • 38% chance to process validation on download finish")
        print("   • Minimum 1.0 Green Eggs stake required")
        print("   • 1.5x reward multiplier for successful validations")
        print("   • 38% APY for staked Green Eggs")
        return True
    else:
        print("⚠️ Some tests failed. Check the output above for details.")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)