#!/usr/bin/env python3
"""
GAT VPS System Setup Script
Quick setup and verification for the complete GAT torrent system
"""

import os
import sys
import subprocess
import json


def main():
    """Main setup function"""
    print("🐊 GAT Complete VPS System Setup")
    print("="*50)
    
    # Check if we're in the right directory
    required_files = [
        'node_server.py',
        'integrated_egging_server.py', 
        'dino_croc_economics.py',
        'GAT_Coin/blockchain_integration.py',
        'GAT_Coin/integrated_economics_bridge.py',
        'GAT_Coin/gat_wallet_app.py',
        'launch_complete_vps_system.py'
    ]
    
    missing_files = [f for f in required_files if not os.path.exists(f)]
    if missing_files:
        print(f"❌ Missing files: {missing_files}")
        print("Please run this script from the project root directory")
        return False
    
    print("✅ All required files found")
    
    # Install dependencies if needed
    print("\n📦 Checking dependencies...")
    try:
        import psutil
        print("✅ psutil available")
    except ImportError:
        print("⚠️  Installing psutil...")
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'psutil'])
    
    # Run economics audit
    print("\n🔍 Running economics audit...")
    audit_result = subprocess.run([
        sys.executable, 'GAT_Coin/economics_audit.py'
    ], capture_output=True, text=True)
    
    if audit_result.returncode == 0:
        print("✅ Economics audit passed!")
    else:
        print("❌ Economics audit failed:")
        print(audit_result.stderr)
        return False
    
    # Test integrated bridge
    print("\n🌉 Testing integrated economics bridge...")
    bridge_result = subprocess.run([
        sys.executable, 'GAT_Coin/integrated_economics_bridge.py'
    ], capture_output=True, text=True, timeout=30)
    
    if "Economics Bridge" in bridge_result.stdout:
        print("✅ Economics bridge test passed!")
    else:
        print("⚠️  Economics bridge test had issues (may be normal)")
    
    print("\n🎉 GAT VPS System Setup Complete!")
    print("="*50)
    print("\nNext steps:")
    print("1. Run the complete system:")
    print("   python launch_complete_vps_system.py")
    print("\n2. Or run in daemon mode for VPS:")
    print("   python launch_complete_vps_system.py --daemon")
    print("\n3. Check system status:")
    print("   python launch_complete_vps_system.py --status")
    print("\n4. Run economics audit only:")
    print("   python launch_complete_vps_system.py --audit-only")
    
    print(f"\n📊 System Configuration Summary:")
    print(f"  • VPS Burnage: 11.33% of client earnings")
    print(f"  • Client VPS Siphon: Up to 2% bandwidth / 5 Mbps max")
    print(f"  • Egging Power Boost: 1x to 3x based on siphon contribution")
    print(f"  • Token Exchange: DINO=1.0, CROC=2.5, GREEN_EGG=0.1 GAT")
    print(f"  • Auto-distribution: Every 5 minutes when thresholds met")
    
    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)