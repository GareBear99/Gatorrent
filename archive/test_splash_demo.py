#!/usr/bin/env python3
"""
Demo script for the enhanced cross-platform POBW splash screen
Tests dependency installation, GUI fallbacks, and POBW integration
"""

import sys
import os

# Add current directory to path for imports
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, current_dir)

def main():
    print("🚀 Gatorrent POBW Splash Screen Demo")
    print("=" * 50)
    
    try:
        # Import the enhanced splash screen
        from pobw_splash_screen import integrate_cross_platform_pobw_splash
        
        # Run the integration
        pobw_integration, client_id, success = integrate_cross_platform_pobw_splash()
        
        print("\n🎉 Demo completed successfully!")
        print(f"   Integration result: {'Success' if success else 'Failed/Offline'}")
        print(f"   Client ID: {client_id or 'None'}")
        
        if success:
            print("\n💡 You can now:")
            print("   - Access the POBW dashboard at http://localhost:5000")
            print("   - Use the client ID for board-wide consensus")
            print("   - Enjoy enhanced torrenting with POBW validation")
        else:
            print("\n💡 Running in standard mode:")
            print("   - Basic torrenting features available")
            print("   - POBW consensus features disabled")
            
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("   Make sure pobw_splash_screen.py is in the same directory")
    except Exception as e:
        print(f"❌ Demo error: {e}")
        print("   Check the console output above for details")
        
    print("\n🎯 Demo finished!")

if __name__ == "__main__":
    main()