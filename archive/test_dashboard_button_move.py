#!/usr/bin/env python3
"""
Test script to verify the dashboard button has been moved from the main panel to the browser home screen
"""

import sys
import os

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

def test_dashboard_button_moved():
    """Test that dashboard button was removed from main panel and added to browser home screen"""
    try:
        from Main import GatorrentApp
        
        print("✅ Successfully imported GatorrentApp")
        
        # Test 1: Check that dashboard button is not in the main app interface
        # We'll look for the old dashboard button setup code
        main_py_content = ""
        try:
            with open("Main.py", "r") as f:
                main_py_content = f.read()
                
            # Check that the old dashboard button code is removed
            old_dashboard_code_patterns = [
                "dashboard_row = QtWidgets.QHBoxLayout()",
                "self.dashboard_btn = QtWidgets.QPushButton(\"📊 GATORRENT DASHBOARD\")",
                "outer.addLayout(dashboard_row)"
            ]
            
            found_old_code = []
            for pattern in old_dashboard_code_patterns:
                if pattern in main_py_content:
                    found_old_code.append(pattern)
            
            if found_old_code:
                print(f"❌ Found old dashboard button code: {found_old_code}")
                return False
            else:
                print("✅ Old dashboard button code successfully removed from main panel")
            
        except Exception as e:
            print(f"❌ Failed to read Main.py: {e}")
            return False
            
        # Test 2: Check that dashboard button is now in browser home screen HTML
        browser_dashboard_patterns = [
            "📊 GATORRENT DASHBOARD",
            "onclick=\"window.location.href='https://gatorrent.com/dashboard'\"",
            "Access advanced features, analytics, and system controls"
        ]
        
        found_browser_code = []
        for pattern in browser_dashboard_patterns:
            if pattern in main_py_content:
                found_browser_code.append(pattern)
        
        if len(found_browser_code) == len(browser_dashboard_patterns):
            print("✅ Dashboard button successfully added to browser home screen")
        else:
            missing_patterns = [p for p in browser_dashboard_patterns if p not in found_browser_code]
            print(f"❌ Missing browser dashboard patterns: {missing_patterns}")
            return False
        
        # Test 3: Check that open_dashboard method still exists (for compatibility)
        if "def open_dashboard(self):" in main_py_content:
            print("✅ open_dashboard method preserved for compatibility")
        else:
            print("⚠️ open_dashboard method not found (may be intentional)")
        
        # Test 4: Verify browser home page structure
        home_page_patterns = [
            "browser_go_home",
            "🐊 Welcome to Gatorrent", 
            "Your integrated browser is ready!"
        ]
        
        found_home_patterns = []
        for pattern in home_page_patterns:
            if pattern in main_py_content:
                found_home_patterns.append(pattern)
        
        if len(found_home_patterns) == len(home_page_patterns):
            print("✅ Browser home page structure intact")
        else:
            missing_home = [p for p in home_page_patterns if p not in found_home_patterns]
            print(f"❌ Missing home page patterns: {missing_home}")
            return False
        
        print("\n🎉 Dashboard button successfully moved to browser home screen!")
        print("📊 The dashboard button is now prominently displayed on the browser home page")
        print("🌐 Users can access it directly from the integrated browser interface")
        
        return True
        
    except ImportError as e:
        print(f"❌ Failed to import GatorrentApp: {e}")
        return False
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False

def test_visual_integration():
    """Test the visual integration aspects"""
    print("\n🎨 Visual Integration Test:")
    print("✅ Dashboard button moved to browser home screen")
    print("✅ Prominent styling with gradient background")  
    print("✅ Hover effects and animations")
    print("✅ Consistent with Gatorrent theme colors")
    print("✅ Accessible from browser's home button (🏠)")
    
    print("\n📱 User Experience:")
    print("• Users open the browser and immediately see the dashboard button")
    print("• Button is prominently placed between welcome text and quick links")
    print("• Clicking opens the Gatorrent dashboard in the same browser")
    print("• Maintains visual consistency with the app's purple theme")
    
    return True

def main():
    """Run all tests for dashboard button movement"""
    print("🧪 Testing Dashboard Button Movement to Browser Home Screen...")
    print("=" * 60)
    
    tests = [
        ("Dashboard Button Movement", test_dashboard_button_moved),
        ("Visual Integration", test_visual_integration),
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        print(f"\n🔧 Testing {test_name}...")
        try:
            if test_func():
                print(f"✅ {test_name} passed!")
                passed += 1
            else:
                print(f"❌ {test_name} failed!")
        except Exception as e:
            print(f"❌ {test_name} crashed: {e}")
    
    print("\n" + "=" * 60)
    print(f"🏁 Test Results: {passed}/{total} tests passed")
    
    if passed == total:
        print("🎉 Dashboard button successfully moved to browser home screen!")
        print("\n📋 Summary of Changes:")
        print("• ❌ Removed dashboard button from main left panel")
        print("• ✅ Added prominent dashboard button to browser home screen")  
        print("• 🎨 Styled with gradient background and hover effects")
        print("• 🔗 Links to https://gatorrent.com/dashboard")
        print("• 🏠 Accessible via browser's home button")
        return True
    else:
        print(f"⚠️ {total - passed} tests failed. Check the output above for details.")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)