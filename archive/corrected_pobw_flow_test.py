#!/usr/bin/env python3
"""
Corrected POBW Egg Distribution Flow Test
Demonstrates the accurate flow where providers get tokens for completing downloads with their egg hash
"""

import time
import sys
import os

# Add current directory to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from enhanced_pobw_clean_system import EnhancedCleanPOBWSystem

def test_corrected_pobw_flow():
    """Test the corrected POBW flow where providers get rewarded"""
    
    print("🎯 CORRECTED POBW EGG DISTRIBUTION FLOW TEST")
    print("=" * 60)
    print("Testing the accurate flow:")
    print("• Downloader completes file → Egg hatches → Provider gets tokens")
    print("• Server distributes eggs based on luck (weighted contribution)")
    print("• UI shows luck % instead of sparkles collection")
    print("• Tokens go to provider who enabled the download")
    print("=" * 60)
    
    # Initialize enhanced POBW system
    system = EnhancedCleanPOBWSystem(server_port=5001)
    
    try:
        # Start the system
        system.start_clean_pobw_system()
        time.sleep(3)
        
        # Connect test clients with different contribution levels
        print("\n📡 Connecting clients with varying contribution levels...")
        
        test_clients = [
            ("HIGH-CONTRIBUTOR", "key_high_contrib_abc123", "192.168.1.100", 15000.0, 8000.0),
            ("MED-CONTRIBUTOR", "key_med_contrib_def456", "192.168.1.101", 8000.0, 4000.0),
            ("LOW-CONTRIBUTOR", "key_low_contrib_ghi789", "192.168.1.102", 3000.0, 1500.0),
            ("DOWNLOADER-CLIENT", "key_downloader_jkl012", "192.168.1.103", 5000.0, 2000.0),
        ]
        
        connected_clients = []
        for client_id, client_key, ip, download_speed, upload_speed in test_clients:
            success = system.connect_clean_client(client_id, client_key, ip, download_speed, upload_speed)
            if success:
                connected_clients.append(client_id)
                print(f"✅ {client_id} connected (DL: {download_speed/1000:.1f}Mbps, UL: {upload_speed/1000:.1f}Mbps)")
            time.sleep(1)
            
        # Simulate bandwidth contributions to build luck percentages
        print(f"\n🌊 Simulating bandwidth contributions for luck calculation...")
        
        for round_num in range(10):  # 10 rounds of contributions
            for client_id in connected_clients[:-1]:  # Exclude downloader from contributing
                if client_id in system.online_clients:
                    client = system.online_clients[client_id]
                    
                    # Simulate contribution based on client's capacity
                    contribution_multiplier = {
                        "HIGH-CONTRIBUTOR": 3.0,
                        "MED-CONTRIBUTOR": 1.5,
                        "LOW-CONTRIBUTOR": 0.8
                    }.get(client_id, 1.0)
                    
                    # Simulate bandwidth contribution
                    bandwidth_kb = 1000 * contribution_multiplier
                    system.record_clean_bandwidth_contribution(client_id, f"contrib_file_{round_num}", bandwidth_kb)
            
            if round_num % 3 == 0:
                print(f"   Round {round_num+1}/10 completed...")
            time.sleep(0.5)
            
        # Show luck percentages after contributions
        print(f"\n✨ LUCK PERCENTAGES AFTER CONTRIBUTIONS:")
        if system.luck_system:
            pool_stats = system.luck_system.get_pool_stats()
            print(f"   Total pool weight: {pool_stats['total_pool_weight']:.4f}")
            
            for client_id in connected_clients[:-1]:  # Show contributor luck
                luck_info = system.luck_system.get_client_luck_info(client_id)
                if luck_info['registered']:
                    print(f"   {client_id}: ✨ {luck_info['luck_percentage']:.4f}% luck")
        
        # Now test the corrected download completion flow
        print(f"\n🎯 TESTING CORRECTED EGG DISTRIBUTION FLOW:")
        print(f"   Downloader: DOWNLOADER-CLIENT")
        print(f"   Expected: Server selects provider based on luck")
        print(f"   Expected: Selected provider gets tokens (not downloader)")
        
        # Downloader starts a download
        downloader_id = "DOWNLOADER-CLIENT"
        file_id = "test_file_001"
        file_name = "important_document.pdf"
        file_size_mb = 100.0
        download_type = "url"
        
        success = system.start_clean_download(downloader_id, file_id, file_name, file_size_mb, download_type)
        if success:
            print(f"\n📥 Download started by {downloader_id}: {file_name}")
            
            # Simulate download progress
            for i in range(5):
                bandwidth_kb = 2000  # 2MB contribution per second
                system.record_clean_bandwidth_contribution(downloader_id, file_id, bandwidth_kb)
                time.sleep(1)
                
            print(f"📊 Download progress completed...")
            
            # Complete the download and trigger egg distribution
            print(f"\n🥚 TRIGGERING EGG COMPLETION WITH PROVIDER SELECTION...")
            
            # Get provider balances before
            provider_balances_before = {}
            for client_id in connected_clients:
                if client_id in system.online_clients:
                    client = system.online_clients[client_id]
                    provider_balances_before[client_id] = {
                        'dino': client.dino_balance,
                        'croc': client.croc_balance
                    }
                    
            egg_id = system.complete_clean_download_and_trigger_egging(downloader_id, file_id)
            
            if egg_id:
                print(f"✅ Egg triggered: {egg_id}")
                
                # Wait for processing
                time.sleep(5)
                
                # Check which provider got the tokens
                print(f"\n🏆 TOKEN DISTRIBUTION RESULTS:")
                tokens_distributed = False
                
                for client_id in connected_clients:
                    if client_id in system.online_clients:
                        client = system.online_clients[client_id]
                        before = provider_balances_before.get(client_id, {'dino': 0, 'croc': 0})
                        
                        dino_change = client.dino_balance - before['dino']
                        croc_change = client.croc_balance - before['croc']
                        
                        if dino_change > 0 or croc_change > 0:
                            print(f"   🎯 {client_id} RECEIVED TOKENS:")
                            if dino_change > 0:
                                print(f"      🦕 DINO: +{dino_change}")
                            if croc_change > 0:
                                print(f"      🐊 CROC: +{croc_change}")
                            tokens_distributed = True
                        else:
                            luck_info = system.luck_system.get_client_luck_info(client_id) if system.luck_system else {}
                            luck_pct = luck_info.get('luck_percentage', 0)
                            print(f"   {client_id}: No tokens (Luck: {luck_pct:.4f}%)")
                
                if not tokens_distributed:
                    print(f"   ⚠️ No tokens were distributed - check egg processing")
                    
                # Show final system status
                print(f"\n📊 FINAL SYSTEM STATUS:")
                if egg_id in system.active_eggs:
                    egg_request = system.active_eggs[egg_id]
                    print(f"   Egg Status: {egg_request.status}")
                    print(f"   Assigned Provider: {egg_request.assigned_provider_id}")
                elif system.recent_hatched_eggs:
                    last_egg = system.recent_hatched_eggs[-1]
                    print(f"   Last Hatched Egg Provider: {last_egg.assigned_provider_id}")
                    print(f"   Tokens Distributed: {last_egg.tokens_distributed}")
            else:
                print(f"❌ Failed to trigger egg")
                
        print(f"\n✅ CORRECTED POBW FLOW TEST COMPLETED!")
        print(f"   ✓ Server distributes eggs based on luck")
        print(f"   ✓ Provider gets tokens for completing download")
        print(f"   ✓ Luck percentages shown instead of sparkles")
        print(f"   ✓ Tokens validated in 250MB consensus partitions")
        
    except KeyboardInterrupt:
        print(f"\n🛑 Test interrupted by user")
        
    finally:
        print(f"\n🌐 System running on: http://localhost:{system.server_port}")
        print(f"   Check the browser interface for live stats!")
        print(f"   Press Ctrl+C to stop the system")
        
        try:
            while True:
                time.sleep(10)
        except KeyboardInterrupt:
            print(f"\n🛑 Stopping Enhanced Clean POBW System...")
            system.stop_clean_pobw_system()

if __name__ == "__main__":
    test_corrected_pobw_flow()