#!/usr/bin/env python3

"""
Demonstration of the complete server-linked DINO/CROC validation system
with 16-word recovery phrases and 24-hour reveal restrictions.
"""

import sys
import os
import json
import time
sys.path.append(os.path.dirname(__file__))

def demo_recovery_system():
    """Demonstrate the recovery phrase system functionality"""
    print("🎭 GaTorrent Recovery Phrase System Demo")
    print("=" * 50)
    
    print("\n🔐 WHAT THIS SYSTEM PROVIDES:")
    print("   • Each client ID is backed by a secure 16-word recovery phrase")
    print("   • Recovery phrases can only be viewed ONCE within 24 hours of ID change")
    print("   • DINO/CROC counts are linked to your client ID on the server")
    print("   • Phrases are stored locally in encrypted format")
    
    print("\n📋 HOW TO USE:")
    print("   1. Launch GaTorrent application")
    print("   2. Go to Settings → 🐊 Egging System")
    print("   3. Navigate to the 🌐 Server tab")
    print("   4. Change your Client ID (triggers recovery phrase generation)")
    print("   5. Click '🔍 Reveal Recovery Phrase' to see it (ONE TIME ONLY)")
    print("   6. Write down the 16-word phrase securely")
    
    print("\n🚨 SECURITY FEATURES:")
    print("   • Phrase can only be shown ONCE per ID change")
    print("   • 24-hour window after ID change to reveal")
    print("   • After reveal or 24h expiry, phrase is permanently hidden")
    print("   • Each client ID has its own unique phrase")
    
    print("\n📊 SERVER INTEGRATION:")
    print("   • Your DINO/CROC counts are fetched from the server")
    print("   • Client ID links your local app to server rewards")
    print("   • Recovery phrase allows restoration if you lose access")
    print("   • Server-backed data shows in Egging System dialog")
    
    print("\n⚠️  IMPORTANT WARNINGS:")
    print("   • WRITE DOWN YOUR RECOVERY PHRASE IMMEDIATELY")
    print("   • You cannot see it again after the first reveal")
    print("   • Loss of recovery phrase = permanent loss of client ID access")
    print("   • Changing client ID resets all previous rewards")
    
    print("\n🎯 FILES CREATED:")
    print("   • client_recovery_phrases.json - Stores encrypted phrase data")
    print("   • Contains timestamps and reveal tracking")
    print("   • Only readable by the application")
    
    print("\n🧪 TESTING THE SYSTEM:")
    print("   1. Change client ID in Egging System")
    print("   2. Check 'Recovery Status' shows 🔓 Available")  
    print("   3. Click 'Reveal Recovery Phrase' - phrase appears")
    print("   4. Try to reveal again - should show 'already revealed'")
    print("   5. Check server data shows your actual DINO/CROC counts")
    
    # Show current recovery store if it exists
    recovery_file = os.path.join(os.path.dirname(__file__), "client_recovery_phrases.json")
    if os.path.exists(recovery_file):
        try:
            with open(recovery_file, 'r') as f:
                data = json.load(f)
                client_count = len(data.get("client_ids", {}))
                print(f"\n📁 Current Recovery Store: {client_count} client ID(s) registered")
                
                for client_id, entry in data.get("client_ids", {}).items():
                    changed_ago = int(time.time()) - entry.get("id_changed_at", 0)
                    revealed = "Yes" if entry.get("last_reveal_at") else "No"
                    print(f"   • {client_id}: Changed {changed_ago//3600}h ago, Revealed: {revealed}")
        except:
            print("\n📁 Recovery store exists but couldn't read details")
    else:
        print("\n📁 No recovery store found (will be created on first ID change)")
    
    print("\n✅ System is ready! Launch the main application to test.")
    print("=" * 50)

if __name__ == "__main__":
    demo_recovery_system()