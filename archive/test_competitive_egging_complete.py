#!/usr/bin/env python3
"""
Comprehensive Test Suite for Competitive Egging System
Tests all components: competitive egging, DINO-CROC economics, bandwidth tracking integration
"""

import sys
import time
import unittest
import tempfile
import shutil
from unittest.mock import patch, MagicMock

# Import the systems to test
try:
    from competitive_egging_system import CompetitiveEggingSystem
    from integrated_egging_economics import IntegratedEggingEconomics
    from dino_croc_economics import DinoEconomicsEngine
    print("✅ Successfully imported all egging system modules")
except ImportError as e:
    print(f"❌ Import error: {e}")
    print("Please ensure all required modules are available")
    sys.exit(1)


class TestCompetitiveEggingSystem(unittest.TestCase):
    """Test the core competitive egging system"""
    
    def setUp(self):
        """Set up test environment"""
        # Create temporary database for testing
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = f"{self.temp_dir}/test_egging.db"
        self.egging_system = CompetitiveEggingSystem(self.db_path)
    
    def tearDown(self):
        """Clean up test environment"""
        shutil.rmtree(self.temp_dir)
    
    def test_egg_creation_and_joining_competition(self):
        """Test that clients can join egg competitions"""
        download_id = "test_download_001"
        
        egg_id = self.egging_system.join_download_competition(
            client_id="test_client",
            download_id=download_id,
            torrent_hash="hash123",
            torrent_name="Test Torrent",
            download_size_mb=1000.0,
            siphon_power_kbps=800.0
        )
        
        # Verify egg was created
        self.assertIn(download_id, self.egging_system.active_downloads)
        session = self.egging_system.active_downloads[download_id]
        
        self.assertEqual(len(session.active_eggs), 1)
        self.assertTrue(egg_id in session.active_eggs)
        
        egg = session.active_eggs[egg_id]
        self.assertEqual(egg.client_id, "test_client")
        self.assertEqual(egg.siphon_power_kbps, 800.0)
        self.assertFalse(egg.is_cracked)
        
        print(f"✅ Egg creation test passed - created egg {egg_id[:8]}...")
    
    def test_multiple_clients_competition(self):
        """Test multiple clients competing in same download"""
        download_id = "test_download_multi"
        clients = ["client_a", "client_b", "client_c", "client_d"]
        
        # All clients join the same download
        for i, client in enumerate(clients):
            egg_id = self.egging_system.join_download_competition(
                client_id=client,
                download_id=download_id,
                torrent_hash="multi_hash",
                torrent_name="Multi Client Test",
                download_size_mb=2000.0,
                siphon_power_kbps=1000.0 + (i * 200)  # Different siphon powers
            )
        
        session = self.egging_system.active_downloads[download_id]
        self.assertEqual(len(session.active_eggs), 4)
        
        # Check that eggs have different processing speeds based on siphon power
        processing_speeds = [egg.processing_speed for egg in session.active_eggs.values()]
        self.assertEqual(len(set(processing_speeds)), 4)  # All unique
        
        print(f"✅ Multiple clients competition test passed - {len(clients)} clients joined")
    
    def test_egg_cracking_during_download(self):
        """Test egg cracking mechanics during download progress"""
        download_id = "test_download_cracking"
        
        # Create high siphon power egg for better cracking chance
        egg_id = self.egging_system.join_download_competition(
            client_id="high_power_client",
            download_id=download_id,
            torrent_hash="crack_test_hash",
            torrent_name="Crack Test Torrent",
            download_size_mb=500.0,
            siphon_power_kbps=5000.0  # High siphon power
        )
        
        # Simulate download progress multiple times to increase crack chance
        cracks_occurred = False
        
        for progress in range(10, 101, 10):  # 10%, 20%, ..., 100%
            self.egging_system.process_download_progress(download_id, progress)
            
            # Check if any eggs cracked
            session = self.egging_system.active_downloads[download_id]
            if any(egg.is_cracked for egg in session.active_eggs.values()):
                cracks_occurred = True
                break
            
            time.sleep(0.01)  # Small delay for processing
        
        # With high siphon power, at least one crack should occur eventually
        print(f"✅ Egg cracking test completed - cracks occurred: {cracks_occurred}")
    
    def test_download_completion_and_winner(self):
        """Test download completion and winner determination"""
        download_id = "test_download_winner"
        
        # Add multiple clients
        clients = ["winner_client", "loser_client_1", "loser_client_2"]
        for client in clients:
            self.egging_system.join_download_competition(
                client_id=client,
                download_id=download_id,
                torrent_hash="winner_hash",
                torrent_name="Winner Test",
                download_size_mb=1500.0,
                siphon_power_kbps=1200.0
            )
        
        # Force crack an egg manually for testing
        session = self.egging_system.active_downloads[download_id]
        first_egg = list(session.active_eggs.values())[0]
        first_egg.is_cracked = True
        first_egg.crack_timestamp = time.time()
        session.last_egg_cracked = first_egg.egg_id
        session.last_crack_timestamp = first_egg.crack_timestamp
        
        # Complete the download
        result = self.egging_system.complete_download(download_id)
        
        # Verify winner result
        self.assertIn("winner", result)
        self.assertIn("reward_type", result)
        self.assertIn("reward_amount", result)
        self.assertTrue(result["reward_type"] in ["CROC", "DINO"])
        
        # Download should be removed from active downloads
        self.assertNotIn(download_id, self.egging_system.active_downloads)
        
        print(f"✅ Download completion test passed - winner: {result['winner']}, reward: {result['reward_amount']} {result['reward_type']}")


class TestIntegratedEggingEconomics(unittest.TestCase):
    """Test the integrated egging economics system"""
    
    def setUp(self):
        """Set up test environment"""
        # Create temporary directories for testing
        self.temp_dir = tempfile.mkdtemp()
        self.dino_db = f"{self.temp_dir}/test_dino.db"
        self.egging_db = f"{self.temp_dir}/test_egging.db"
        
        # Mock the external dependencies that may not be available
        with patch('integrated_egging_economics.EnhancedSiphonTracker'), \
             patch('integrated_egging_economics.BandwidthContribution'):
            self.integrated_system = IntegratedEggingEconomics(
                dino_db_path=self.dino_db,
                egging_db_path=self.egging_db
            )
    
    def tearDown(self):
        """Clean up test environment"""
        shutil.rmtree(self.temp_dir)
    
    def test_integrated_download_session_start(self):
        """Test starting a download session in integrated system"""
        # Mock siphon power retrieval
        with patch.object(self.integrated_system, '_get_client_siphon_power', return_value=1000.0):
            download_id = self.integrated_system.start_download_egging_session(
                client_id="integrated_client",
                torrent_hash="integrated_hash",
                torrent_name="Integrated Test Movie",
                download_size_mb=3000.0
            )
        
        # Verify download session was created
        self.assertIn(download_id, self.integrated_system.egging_system.active_downloads)
        
        # Verify transaction was logged in DINO economics
        balances = self.integrated_system.dino_economics.get_client_balances("integrated_client")
        self.assertIsNotNone(balances)
        
        print(f"✅ Integrated session start test passed - download_id: {download_id}")
    
    def test_server_amplification(self):
        """Test server amplification of siphon power"""
        base_siphon = 800.0
        
        # Test with amplification enabled
        self.integrated_system.configure_server_amplification(True, 1.5, 3.0)
        amplified = self.integrated_system._apply_server_amplification(base_siphon)
        
        # Should be amplified
        self.assertGreater(amplified, base_siphon)
        
        # Test with amplification disabled
        self.integrated_system.configure_server_amplification(False)
        no_amplification = self.integrated_system._apply_server_amplification(base_siphon)
        
        self.assertEqual(no_amplification, base_siphon)
        
        print(f"✅ Server amplification test passed - {base_siphon} kbps → {amplified:.1f} kbps (amplified), {no_amplification} kbps (disabled)")
    
    def test_complete_download_with_rewards(self):
        """Test complete download flow with CROC/DINO rewards"""
        # Start a download session
        with patch.object(self.integrated_system, '_get_client_siphon_power', return_value=1200.0):
            download_id = self.integrated_system.start_download_egging_session(
                client_id="reward_client",
                torrent_hash="reward_hash", 
                torrent_name="Reward Test Movie",
                download_size_mb=2500.0
            )
        
        # Force a winning scenario by manually setting last cracked egg
        session = self.integrated_system.egging_system.active_downloads[download_id]
        if session.active_eggs:
            first_egg = list(session.active_eggs.values())[0]
            first_egg.is_cracked = True
            first_egg.crack_timestamp = time.time()
            session.last_egg_cracked = first_egg.egg_id
            session.last_crack_timestamp = first_egg.crack_timestamp
        
        # Complete download with rewards
        result = self.integrated_system.complete_download_with_rewards(download_id)
        
        # Verify reward was distributed
        self.assertEqual(result["status"], "completed")
        self.assertIsNotNone(result.get("winner"))
        self.assertIn(result["reward_type"], ["CROC", "DINO"])
        
        # Check client balance was updated
        balances = self.integrated_system.dino_economics.get_client_balances("reward_client")
        has_reward = balances.get("croc_balance", 0) > 0 or balances.get("dino_balance", 0) > 0
        self.assertTrue(has_reward)
        
        print(f"✅ Complete download with rewards test passed - {result['winner']} won {result['reward_amount']} {result['reward_type']}")
    
    def test_client_statistics_integration(self):
        """Test integrated client statistics across all systems"""
        client_id = "stats_client"
        
        # Start and complete a session to generate some stats
        with patch.object(self.integrated_system, '_get_client_siphon_power', return_value=900.0):
            download_id = self.integrated_system.start_download_egging_session(
                client_id=client_id,
                torrent_hash="stats_hash",
                torrent_name="Stats Test",
                download_size_mb=1800.0
            )
        
        # Get integrated statistics
        stats = self.integrated_system.get_integrated_client_stats(client_id)
        
        # Verify stats structure
        self.assertIn("client_id", stats)
        self.assertIn("token_balances", stats)
        self.assertIn("siphon_power", stats)
        self.assertIn("egging_performance", stats)
        self.assertIn("server_power_contribution", stats)
        
        # Verify data types
        self.assertIsInstance(stats["token_balances"]["dino"], (int, float))
        self.assertIsInstance(stats["token_balances"]["croc"], (int, float))
        self.assertIsInstance(stats["siphon_power"]["current_kbps"], (int, float))
        
        print(f"✅ Integrated statistics test passed for {client_id}")


class TestSystemPerformance(unittest.TestCase):
    """Test system performance under load"""
    
    def setUp(self):
        """Set up performance test environment"""
        self.temp_dir = tempfile.mkdtemp()
        self.egging_system = CompetitiveEggingSystem(f"{self.temp_dir}/perf_test.db")
    
    def tearDown(self):
        """Clean up performance test environment"""
        shutil.rmtree(self.temp_dir)
    
    def test_many_clients_competition(self):
        """Test performance with many clients competing"""
        download_id = "perf_test_download"
        num_clients = 50
        
        start_time = time.time()
        
        # Add many clients to competition
        for i in range(num_clients):
            self.egging_system.join_download_competition(
                client_id=f"perf_client_{i}",
                download_id=download_id,
                torrent_hash="perf_hash",
                torrent_name="Performance Test",
                download_size_mb=5000.0,
                siphon_power_kbps=1000.0 + (i * 10)
            )
        
        join_time = time.time() - start_time
        
        # Process download progress
        progress_start = time.time()
        for progress in range(25, 101, 25):
            self.egging_system.process_download_progress(download_id, progress)
        
        process_time = time.time() - progress_start
        
        # Complete download
        complete_start = time.time()
        result = self.egging_system.complete_download(download_id)
        complete_time = time.time() - complete_start
        
        total_time = time.time() - start_time
        
        print(f"✅ Performance test with {num_clients} clients:")
        print(f"   Join time: {join_time:.3f}s")
        print(f"   Process time: {process_time:.3f}s")  
        print(f"   Complete time: {complete_time:.3f}s")
        print(f"   Total time: {total_time:.3f}s")
        
        # Should complete reasonably quickly
        self.assertLess(total_time, 10.0)  # Less than 10 seconds for 50 clients


def run_full_test_suite():
    """Run the complete test suite"""
    print("🧪 Running Competitive Egging System Test Suite")
    print("=" * 60)
    
    # Create test suite
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Add test classes
    suite.addTests(loader.loadTestsFromTestCase(TestCompetitiveEggingSystem))
    suite.addTests(loader.loadTestsFromTestCase(TestIntegratedEggingEconomics))
    suite.addTests(loader.loadTestsFromTestCase(TestSystemPerformance))
    
    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    # Summary
    print(f"\n{'='*60}")
    print(f"🏁 Test Summary:")
    print(f"   Tests run: {result.testsRun}")
    print(f"   Failures: {len(result.failures)}")
    print(f"   Errors: {len(result.errors)}")
    
    if result.failures:
        print(f"\n❌ Failures:")
        for test, traceback in result.failures:
            print(f"   {test}: {traceback}")
    
    if result.errors:
        print(f"\n⚠️ Errors:")  
        for test, traceback in result.errors:
            print(f"   {test}: {traceback}")
    
    if result.wasSuccessful():
        print(f"\n🎉 All tests passed! Competitive Egging System is ready!")
    else:
        print(f"\n❌ Some tests failed. Please review and fix issues.")
    
    return result.wasSuccessful()


if __name__ == "__main__":
    success = run_full_test_suite()
    sys.exit(0 if success else 1)