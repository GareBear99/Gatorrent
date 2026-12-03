#!/usr/bin/env python3
"""
Test Enhanced Browser Homepage with Live Consensus Integration

This script tests the enhanced browser window that displays live DINO/CROC balances
and other consensus data from the GAT egging system.
"""

import sys
import os
import asyncio
import time
import threading
from PyQt5 import QtWidgets, QtCore

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(__file__))

try:
    from browser_window import GatorrentBrowser
    from enhanced_homepage_consensus_integration import EnhancedHomepageConsensusIntegration
    print("✅ Successfully imported browser and consensus systems")
except ImportError as e:
    print(f"❌ Failed to import required modules: {e}")
    sys.exit(1)

class MockParentApp:
    """Mock parent app for testing browser integration"""
    
    def __init__(self):
        self.client_id = "GAT-TEST-BROWSER-2025"
        
        # Mock balance data
        self._mock_balances = {
            'dinos': 5,
            'crocs': 3,
            'gat_tokens': 12.34,
            'sparkles': 45.67
        }
        
        print(f"🔧 Mock parent app initialized with client ID: {self.client_id}")
    
    def get_unclaimed_counts(self):
        """Mock unclaimed counts method"""
        return {
            'dinos': self._mock_balances['dinos'],
            'crocs': self._mock_balances['crocs'],
            'gat_tokens': self._mock_balances['gat_tokens'],
            'dino_tokens': 0.0  # Backward compatibility
        }
    
    def get_luck_info(self):
        """Mock luck info method"""
        return {
            'available': True,
            'sparkles': self._mock_balances['sparkles'],
            'luck_percentage': 15.32,
            'eggs_won': 8,
            'server_synced': True
        }
    
    def update_balances(self, dinos=None, crocs=None, gat=None, sparkles=None):
        """Update mock balances for testing"""
        if dinos is not None:
            self._mock_balances['dinos'] = dinos
        if crocs is not None:
            self._mock_balances['crocs'] = crocs
        if gat is not None:
            self._mock_balances['gat_tokens'] = gat
        if sparkles is not None:
            self._mock_balances['sparkles'] = sparkles
        
        print(f"🔄 Mock balances updated: {self._mock_balances}")

class EnhancedBrowserTestApp(QtWidgets.QApplication):
    """Test application for the enhanced browser homepage"""
    
    def __init__(self):
        super().__init__(sys.argv)
        
        self.setApplicationName("GAT Enhanced Browser Test")
        self.setApplicationVersion("2.2.0")
        
        # Initialize mock parent app
        self.mock_parent = MockParentApp()
        
        # Initialize consensus system (optional - browser should work without it)
        self.consensus_system = None
        self.consensus_thread = None
        
        # Initialize browser
        self.browser = None
        
        print("🚀 Enhanced Browser Test App initialized")
    
    def start_consensus_system(self):
        """Start the consensus system in a separate thread"""
        try:
            self.consensus_system = EnhancedHomepageConsensusIntegration(port=8085)
            
            def run_consensus():
                print("🏛️ Starting consensus system on port 8085...")
                self.consensus_system.run_server()
            
            self.consensus_thread = threading.Thread(target=run_consensus, daemon=True)
            self.consensus_thread.start()
            
            # Wait a moment for server to start
            time.sleep(2)
            
            print("✅ Consensus system started successfully")
            return True
            
        except Exception as e:
            print(f"⚠️ Failed to start consensus system: {e}")
            print("   📝 Browser will work with fallback data only")
            return False
    
    def create_browser(self):
        """Create and configure the enhanced browser"""
        try:
            self.browser = GatorrentBrowser(
                parent=self.mock_parent,
                initial_url=None,
                search_type="general"
            )
            
            # Set window properties
            self.browser.setWindowTitle("🐊 GAT Enhanced Browser - Live Consensus Test")
            self.browser.setGeometry(100, 100, 1400, 900)
            
            # Update client ID to ensure it's set
            self.browser.update_client_id(self.mock_parent.client_id)
            
            print(f"🌐 Enhanced browser created with client ID: {self.browser.client_id}")
            return True
            
        except Exception as e:
            print(f"❌ Failed to create browser: {e}")
            return False
    
    def show_browser(self):
        """Show the browser window"""
        if self.browser:
            self.browser.show()
            self.browser.raise_()
            self.browser.activateWindow()
            print("📺 Browser window displayed")
            return True
        return False
    
    def simulate_balance_changes(self):
        """Simulate changing balances for testing"""
        def update_balances():
            time.sleep(5)  # Wait for initial load
            
            # Simulate earning some rewards
            print("💰 Simulating reward earnings...")
            self.mock_parent.update_balances(dinos=8, crocs=6, gat=25.67, sparkles=89.12)
            
            time.sleep(10)
            
            # Simulate more earnings
            print("🎉 Simulating more rewards...")
            self.mock_parent.update_balances(dinos=12, crocs=9, gat=45.89, sparkles=156.34)
            
            time.sleep(10)
            
            # Simulate big payout
            print("🚀 Simulating big payout!")
            self.mock_parent.update_balances(dinos=25, crocs=18, gat=123.45, sparkles=345.67)
        
        balance_thread = threading.Thread(target=update_balances, daemon=True)
        balance_thread.start()

def run_enhanced_browser_test():
    """Main test function"""
    print("=" * 80)
    print("🧪 ENHANCED BROWSER HOMEPAGE TEST")
    print("=" * 80)
    print()
    
    # Create test application
    app = EnhancedBrowserTestApp()
    
    print("📋 Test Plan:")
    print("   1. Start consensus system (optional)")
    print("   2. Create enhanced browser with live data integration")
    print("   3. Display homepage with DINO/CROC balances")
    print("   4. Test real-time consensus data updates")
    print("   5. Simulate balance changes")
    print()
    
    # Step 1: Start consensus system
    print("🔧 Step 1: Starting consensus system...")
    consensus_started = app.start_consensus_system()
    if consensus_started:
        print("   ✅ Consensus system running on http://localhost:8085")
        print("   🌐 Browser will connect to live consensus API")
    else:
        print("   ⚠️ Consensus system not available")
        print("   📱 Browser will use fallback data from mock parent app")
    print()
    
    # Step 2: Create browser
    print("🔧 Step 2: Creating enhanced browser...")
    browser_created = app.create_browser()
    if not browser_created:
        print("❌ Failed to create browser, exiting test")
        return False
    print("   ✅ Enhanced browser created successfully")
    print()
    
    # Step 3: Show browser
    print("🔧 Step 3: Displaying browser homepage...")
    browser_shown = app.show_browser()
    if not browser_shown:
        print("❌ Failed to show browser, exiting test")
        return False
    print("   ✅ Browser homepage displayed with live data integration")
    print()
    
    # Step 4: Start balance simulation
    print("🔧 Step 4: Starting balance change simulation...")
    app.simulate_balance_changes()
    print("   ✅ Balance changes will occur every 10 seconds")
    print()
    
    # Display test instructions
    print("📖 TEST INSTRUCTIONS:")
    print("   • The browser homepage should display live DINO/CROC balances")
    print("   • Consensus data should update every 5 seconds")
    print("   • Balance cards should show current values")
    print("   • Network stats should reflect system activity")
    print("   • Mock balances will change automatically during test")
    print()
    
    if consensus_started:
        print("🌐 CONSENSUS INTEGRATION:")
        print("   • Green status indicator = Connected to consensus API")
        print("   • Data updates from live system every 5 seconds") 
        print("   • View full consensus dashboard: http://localhost:8085")
        print()
    else:
        print("📱 FALLBACK MODE:")
        print("   • Orange status indicator = Using fallback data")
        print("   • Data from mock parent app")
        print("   • Still demonstrates UI functionality")
        print()
    
    print("🎮 TESTING CHECKLIST:")
    print("   [ ] Homepage loads with enhanced design")
    print("   [ ] DINO/CROC balance cards display properly")
    print("   [ ] Client ID shows correctly")
    print("   [ ] Consensus status indicator works")
    print("   [ ] Stats update automatically")
    print("   [ ] Search functionality works")
    print("   [ ] Quick links work")
    print("   [ ] Page is responsive and styled correctly")
    print()
    
    print("⌨️ Press Ctrl+C to exit test")
    print("=" * 80)
    
    # Run the application
    try:
        return app.exec_()
    except KeyboardInterrupt:
        print("\n🛑 Test interrupted by user")
        return 0
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        return 1

if __name__ == "__main__":
    exit_code = run_enhanced_browser_test()
    print(f"\n🏁 Test completed with exit code: {exit_code}")
    sys.exit(exit_code)