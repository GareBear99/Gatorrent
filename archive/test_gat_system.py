#!/usr/bin/env python3
"""
GAT System Test Script
Verify all components are working correctly
"""

import requests
import time
import sys
import subprocess
import os
import json

def test_economics_audit():
    """Test the economics audit system"""
    print("🔍 Testing economics audit...")
    try:
        result = subprocess.run([
            sys.executable, 'GAT_Coin/economics_audit.py'
        ], capture_output=True, text=True, timeout=30)
        
        if result.returncode == 0:
            print("✅ Economics audit PASSED")
            return True
        else:
            print(f"❌ Economics audit FAILED: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ Economics audit ERROR: {e}")
        return False

def test_client_integration():
    """Test client VPS integration"""
    print("🎮 Testing client VPS integration...")
    try:
        # Check if the client integration script is valid
        result = subprocess.run([
            sys.executable, '-c', 
            'import client_vps_integration; print("Client integration import successful")'
        ], capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            print("✅ Client integration import PASSED")
            return True
        else:
            print(f"❌ Client integration FAILED: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ Client integration ERROR: {e}")
        return False

def test_website_components():
    """Test website component creation"""
    print("🌐 Testing website components...")
    try:
        # Test VPS website server import
        result = subprocess.run([
            sys.executable, '-c',
            'import vps_website_server; print("Website server import successful")'
        ], capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            print("✅ Website server import PASSED")
            return True
        else:
            print(f"❌ Website server FAILED: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ Website server ERROR: {e}")
        return False

def test_launcher_config():
    """Test complete system launcher configuration"""
    print("🚀 Testing complete system launcher...")
    try:
        # Test launcher import and config creation
        result = subprocess.run([
            sys.executable, '-c',
            'import launch_gat_complete_system; launcher = launch_gat_complete_system.GATCompleteSystemLauncher(); print("Launcher creation successful")'
        ], capture_output=True, text=True, timeout=10)
        
        if result.returncode == 0:
            print("✅ Complete system launcher PASSED")
            return True
        else:
            print(f"❌ Complete system launcher FAILED: {result.stderr}")
            return False
    except Exception as e:
        print(f"❌ Complete system launcher ERROR: {e}")
        return False

def main():
    """Main test function"""
    print("🐊 GAT VPS System Component Tests")
    print("=" * 50)
    
    tests = [
        ("Economics Audit", test_economics_audit),
        ("Client Integration", test_client_integration), 
        ("Website Components", test_website_components),
        ("Launcher Configuration", test_launcher_config)
    ]
    
    passed = 0
    total = len(tests)
    
    for test_name, test_func in tests:
        print(f"\n📊 Running {test_name}...")
        try:
            if test_func():
                passed += 1
            else:
                print(f"   Test failed")
        except Exception as e:
            print(f"   Test error: {e}")
    
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {passed}/{total} passed")
    
    if passed == total:
        print("🎉 All tests PASSED! The GAT VPS system is ready!")
        print("\nTo start the complete system:")
        print("  python launch_gat_complete_system.py")
        print("\nTo start just the website:")
        print("  python vps_website_server.py")
        print("\nTo start a client:")
        print("  python client_vps_integration.py --gui")
        return True
    else:
        print("❌ Some tests failed. Please check the issues above.")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)