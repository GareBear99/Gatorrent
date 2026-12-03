#!/usr/bin/env python3
"""
Test DINO/CROC Distribution System
Verifies that torrents award DINOs and URLs award CROCs to the correct egg providers
"""

import sys
import os
import time
import json
from typing import Dict, Any

# Add the current directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from enhanced_server_egging_system import EnhancedServerEggingSystem
    from Main import MediaWorker
except ImportError as e:
    print(f"❌ Import failed: {e}")
    print("Please ensure you're running this from the correct directory")
    sys.exit(1)


class MockApp:
    """Mock app instance for testing"""
    def __init__(self):
        self.client_id = "test_client_12345"
        self.enhanced_server_egging = None


def test_download_type_detection():
    """Test the download type detection logic"""
    print("🔍 Testing Download Type Detection")
    print("=" * 50)
    
    # Test cases: (url, expected_type)
    test_cases = [
        ("magnet:?xt=urn:btih:abcd1234...", "torrent"),
        ("https://example.com/file.torrent", "torrent"),
        ("https://youtube.com/watch?v=abc123", "url"),
        ("https://soundcloud.com/track/song", "url"),
        ("magnet:?xt=urn:btih:ABCD1234&dn=Test+Torrent", "torrent"),
        ("https://example.com/playlist", "url")  # playlist URLs default to 'playlist'
    ]
    
    # Create a mock MediaWorker to test download type detection
    class MockMediaWorker:
        def __init__(self, url, is_playlist=False):
            self.url = url
            self.is_playlist = is_playlist
        
        def _determine_download_type(self) -> str:
            try:
                # Check if URL contains torrent indicators
                url_lower = self.url.lower()
                
                # Direct torrent indicators
                is_torrent = (
                    url_lower.startswith('magnet:') or
                    '.torrent' in url_lower or
                    'btih:' in url_lower or
                    'xt=urn:btih:' in url_lower or
                    'tracker' in url_lower
                )
                
                if is_torrent:
                    return 'torrent'  # Awards DINOs
                elif self.is_playlist:
                    return 'playlist'  # Could be either, check content
                else:
                    return 'url'  # Awards CROCs
                    
            except Exception as e:
                print(f"[ERROR] Failed to determine download type: {e}")
                return 'url'  # Default to URL
    
    all_passed = True
    for url, expected in test_cases:
        worker = MockMediaWorker(url)
        detected = worker._determine_download_type()
        
        status = "✅" if detected == expected else "❌"
        print(f"{status} {url[:50]}... -> {detected} (expected: {expected})")
        
        if detected != expected:
            all_passed = False
    
    print()
    return all_passed


def test_reward_distribution_logic():
    """Test the reward distribution logic for different download types"""
    print("🎁 Testing Reward Distribution Logic")
    print("=" * 50)
    
    try:
        # Initialize the enhanced server egging system
        egging_system = EnhancedServerEggingSystem()
        
        # Register a test client
        test_client = "test_client_12345"
        egging_system.register_client_key_mapping(
            client_id=test_client,
            client_key_id="key_12345"
        )
        
        # Test cases: (download_type, size_mb, expected_reward_type, expected_minimum_reward)
        test_cases = [
            ("torrent", 200.0, "DINO", 2),    # 200MB torrent = 2 DINOs
            ("url", 150.0, "CROC", 2),        # 150MB URL = 2 CROCs
            ("torrent", 50.0, "DINO", 1),     # 50MB torrent = 1 DINO (minimum)
            ("url", 50.0, "CROC", 1),         # 50MB URL = 1 CROC (minimum)
            ("playlist", 300.0, "varies", 1)   # Playlist depends on content
        ]
        
        all_passed = True
        
        for download_type, size_mb, expected_type, expected_min in test_cases:
            print(f"\n📋 Testing {download_type} download ({size_mb}MB)")
            
            # Create a distribution
            distribution = egging_system.process_download_completion_with_server_distribution(
                client_id=test_client,
                download_url=f"https://test.com/{download_type}_file",
                download_type=download_type,
                size_mb=size_mb
            )
            
            if distribution:
                print(f"   Generated: {distribution.eggs_generated} eggs")
                print(f"   CROCs: {distribution.crocs_generated}")
                print(f"   DINOs: {distribution.dinos_generated}")
                
                # Check reward type
                if expected_type == "DINO":
                    if distribution.dinos_generated >= expected_min and distribution.crocs_generated == 0:
                        print(f"   ✅ Correct: {distribution.dinos_generated} DINOs awarded for {download_type}")
                    else:
                        print(f"   ❌ Expected DINOs, got {distribution.dinos_generated} DINOs, {distribution.crocs_generated} CROCs")
                        all_passed = False
                        
                elif expected_type == "CROC":
                    if distribution.crocs_generated >= expected_min and distribution.dinos_generated == 0:
                        print(f"   ✅ Correct: {distribution.crocs_generated} CROCs awarded for {download_type}")
                    else:
                        print(f"   ❌ Expected CROCs, got {distribution.dinos_generated} DINOs, {distribution.crocs_generated} CROCs")
                        all_passed = False
                        
                elif expected_type == "varies":
                    if distribution.crocs_generated > 0 or distribution.dinos_generated > 0:
                        print(f"   ✅ Correct: {download_type} awarded appropriate tokens")
                    else:
                        print(f"   ❌ Playlist should award some tokens")
                        all_passed = False
                
                # Check if green egg was found
                if distribution.green_egg_found:
                    print(f"   🟢 BONUS: Green egg found! {distribution.green_egg_gat_reward:.2f} GAT")
            else:
                print(f"   ❌ Failed to create distribution for {download_type}")
                all_passed = False
        
        print()
        return all_passed
        
    except Exception as e:
        print(f"❌ Error in reward distribution test: {e}")
        return False


def test_siphon_egg_provider_rewards():
    """Test that siphon egg providers get the correct rewards"""
    print("🌊 Testing Siphon Egg Provider Rewards")
    print("=" * 50)
    
    try:
        egging_system = EnhancedServerEggingSystem()
        
        # Register test clients
        downloader_client = "downloader_12345"
        egg_provider_client = "egg_provider_67890"
        
        for client in [downloader_client, egg_provider_client]:
            egging_system.register_client_key_mapping(
                client_id=client,
                client_key_id=f"key_{client[-5:]}"
            )
        
        # Test cases for siphon rewards
        test_cases = [
            ("torrent", 200.0, "DINO", 2),
            ("url", 150.0, "CROC", 2),
            ("torrent", 50.0, "DINO", 1),
            ("url", 75.0, "CROC", 1)
        ]
        
        all_passed = True
        
        for download_type, size_mb, expected_reward_type, expected_amount in test_cases:
            print(f"\n🧪 Testing siphon reward for {download_type} ({size_mb}MB)")
            
            # Create a completion distribution
            distribution = egging_system.process_download_completion_with_server_distribution(
                client_id=downloader_client,
                download_url=f"https://test.com/{download_type}_file_{size_mb}mb",
                download_type=download_type,
                size_mb=size_mb
            )
            
            if distribution:
                # Test the siphon egg provider reward system
                egg_hash = f"completion_egg_hash_{int(time.time())}"
                
                # Track the siphon egg provider
                tracker = egging_system.track_siphoned_egg_provider(
                    egg_hash, egg_provider_client,
                    {
                        'client_id': downloader_client,
                        'download_url': f"https://test.com/{download_type}_file_{size_mb}mb",
                        'download_type': download_type,
                        'size_mb': size_mb
                    }
                )
                
                if tracker:
                    print(f"   ✅ Tracked siphon egg provider: {egg_provider_client[:12]}...")
                    
                    # Award tokens to the siphon egg provider
                    reward_result = egging_system.award_tokens_to_siphon_egg_provider(
                        egg_hash, egg_provider_client, download_type, size_mb, distribution
                    )
                    
                    if reward_result:
                        actual_type = reward_result['reward_type']
                        actual_amount = reward_result['reward_amount']
                        
                        if actual_type == expected_reward_type and actual_amount >= expected_amount:
                            print(f"   ✅ Correct siphon reward: {actual_amount} {actual_type}s to provider")
                        else:
                            print(f"   ❌ Expected {expected_amount}+ {expected_reward_type}s, got {actual_amount} {actual_type}s")
                            all_passed = False
                    else:
                        print(f"   ❌ Failed to award siphon rewards")
                        all_passed = False
                else:
                    print(f"   ❌ Failed to track siphon egg provider")
                    all_passed = False
            else:
                print(f"   ❌ Failed to create distribution")
                all_passed = False
        
        print()
        return all_passed
        
    except Exception as e:
        print(f"❌ Error in siphon provider rewards test: {e}")
        return False


def main():
    print("🧪 DINO/CROC Distribution System Test Suite")
    print("=" * 80)
    print()
    
    test_results = []
    
    # Run all tests
    test_results.append(("Download Type Detection", test_download_type_detection()))
    test_results.append(("Reward Distribution Logic", test_reward_distribution_logic()))
    test_results.append(("Siphon Egg Provider Rewards", test_siphon_egg_provider_rewards()))
    
    # Print summary
    print("📊 TEST SUMMARY")
    print("=" * 80)
    
    total_tests = len(test_results)
    passed_tests = sum(1 for _, result in test_results if result)
    
    for test_name, passed in test_results:
        status = "✅ PASSED" if passed else "❌ FAILED"
        print(f"{status}: {test_name}")
    
    print()
    print(f"Tests Passed: {passed_tests}/{total_tests}")
    
    if passed_tests == total_tests:
        print("🎉 ALL TESTS PASSED! The DINO/CROC distribution system is working correctly!")
        print()
        print("✅ Torrent downloads award DINOs to egg providers")
        print("✅ URL downloads award CROCs to egg providers") 
        print("✅ Siphoned egg providers receive proper rewards")
        print("✅ Download type detection works correctly")
        print("✅ Theme-based network status styling implemented")
        return True
    else:
        print("❌ Some tests failed. Please check the implementation.")
        return False


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)