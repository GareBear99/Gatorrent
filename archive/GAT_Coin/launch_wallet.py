#!/usr/bin/env python3
"""
GAT Coin Wallet Launcher
Simple launcher for the standalone GAT Wallet application
"""

import sys
import os

def main():
    """Launch the GAT Wallet application"""
    print("🐊 Starting GAT Coin Wallet...")
    
    # Change to wallet directory
    wallet_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(wallet_dir)
    
    # Add current directory to Python path
    if wallet_dir not in sys.path:
        sys.path.insert(0, wallet_dir)
    
    try:
        # Import and run the wallet application
        import gat_wallet_app
        gat_wallet_app.main()
    except ImportError as e:
        print(f"❌ Error importing wallet application: {e}")
        print("Please ensure all required files are present and PyQt5 is installed.")
        input("Press Enter to exit...")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error starting GAT Wallet: {e}")
        input("Press Enter to exit...")
        sys.exit(1)

if __name__ == "__main__":
    main()