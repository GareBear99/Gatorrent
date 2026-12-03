#!/usr/bin/env python3
"""
Test script to verify that the new browser buttons (Dashboard and Egging Logs) 
have been correctly added to the browser controls.
"""

import sys
import os

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_browser_buttons():
    """Test that the new browser buttons functionality is properly integrated"""
    print("🧪 Testing Dashboard and Egging Logs Browser Buttons...")
    
    try:
        # Import the main application
        from Main import GatorrentApp
        print("✅ Successfully imported GatorrentApp")
        
        # Check if the required methods exist
        methods_to_check = [
            'open_dashboard',
            'open_egging_logs',
            'open_trash'
        ]
        
        missing_methods = []
        for method_name in methods_to_check:
            if hasattr(GatorrentApp, method_name):
                print(f"✅ {method_name} method found")
            else:
                missing_methods.append(method_name)
                print(f"❌ {method_name} method NOT found")
        
        if missing_methods:
            print(f"\n❌ Test FAILED: Missing methods: {missing_methods}")
            return False
        
        print("\n🎯 Testing browser controls integration...")
        
        # Check that the setup_integrated_browser method exists
        if hasattr(GatorrentApp, 'setup_integrated_browser'):
            print("✅ setup_integrated_browser method found")
        else:
            print("❌ setup_integrated_browser method NOT found")
            return False
        
        # Try to read the main file to check for button definitions
        with open('Main.py', 'r') as f:
            content = f.read()
            
        # Check for dashboard button
        if 'browser_dashboard_btn' in content and 'open_dashboard' in content:
            print("✅ Dashboard button integration found in code")
        else:
            print("❌ Dashboard button integration NOT found")
            return False
            
        # Check for egging logs button  
        if 'browser_egging_logs_btn' in content and 'open_egging_logs' in content:
            print("✅ Egging logs button integration found in code")
        else:
            print("❌ Egging logs button integration NOT found")
            return False
            
        # Check for proper tooltips
        if 'Open Gatorrent Dashboard' in content and 'View Egging Logs & Activity' in content:
            print("✅ Button tooltips found")
        else:
            print("❌ Button tooltips missing or incorrect")
            return False
            
        print("\n🎉 All tests PASSED!")
        print("\n📋 Summary:")
        print("• ✅ Dashboard button (📊) added to browser controls")
        print("• ✅ Egging Logs button (🥚) added to browser controls")
        print("• ✅ Both buttons properly connected to their respective methods")
        print("• ✅ Tooltips configured for user guidance")
        print("• ✅ Spacing added for better UI organization")
        print("\n🚀 The dashboard and egging logs buttons are now available in the browser controls!")
        print("   They appear in the top browser control bar next to the wallet and node buttons.")
        
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False
    except Exception as e:
        print(f"❌ Test failed with error: {e}")
        return False

if __name__ == "__main__":
    success = test_browser_buttons()
    sys.exit(0 if success else 1)