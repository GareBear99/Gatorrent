#!/usr/bin/env python3
"""
Server-Side Bandwidth Tracking Demo
Shows real-time kbps monitoring for POBW system
"""

import time
import webbrowser
from server_bandwidth_tracker import ServerBandwidthTracker, MockBandwidthClient

def main():
    print("🐊 POBW Server-Side Bandwidth Tracking Demo")
    print("=" * 55)
    print()
    
    # Initialize server-side bandwidth tracker
    tracker = ServerBandwidthTracker(port=8881)
    tracker.start_server()
    
    print("✅ Server-side bandwidth tracker started on port 8881")
    print("📊 Real-time kbps tracking active")
    print()
    
    # Wait for server to be ready
    time.sleep(2)
    
    # Start mock clients simulating 0.001% bandwidth contribution
    print("🔌 Starting clients contributing 0.001% bandwidth...")
    clients = []
    
    client_configs = [
        {"id": "gatorrent_client_1", "description": "Desktop Client (Mac)"},
        {"id": "gatorrent_client_2", "description": "Mobile Client (iOS)"},
        {"id": "gatorrent_client_3", "description": "Web Client (Browser)"},
        {"id": "gatorrent_client_4", "description": "Desktop Client (Windows)"}
    ]
    
    for config in client_configs:
        client = MockBandwidthClient(config["id"])
        client.connect_and_stream(duration=90)
        clients.append(client)
        print(f"   ✓ {config['description']} connected")
        time.sleep(1)
    
    print(f"\n📈 Monitoring server-side bandwidth for 60 seconds...")
    print("    (Only showing clients contributing at 0.001% rate)")
    print()
    
    # Monitor bandwidth for 60 seconds with detailed reporting
    for sample in range(12):  # 12 samples over 60 seconds
        time.sleep(5)
        
        # Get server-side statistics
        stats = tracker.get_total_bandwidth_stats()
        active_clients = tracker.get_active_clients()
        qualified_count = tracker.get_qualified_clients_count()
        
        print(f"Sample {sample + 1}:")
        print(f"   📊 Total Upload: {stats['total_upload_kbps']} kbps")
        print(f"   📊 Total Download: {stats['total_download_kbps']} kbps") 
        print(f"   📊 Combined Bandwidth: {stats['total_bandwidth_kbps']} kbps")
        print(f"   🏢 Server Allocation (11.33%): {stats['server_allocation_kbps']} kbps")
        print(f"   👥 Active Clients: {stats['active_clients']}")
        print(f"   ✅ POBW Qualified: {qualified_count}")
        
        # Show qualified clients only (as per requirement)
        qualified_clients = [c for c in active_clients if c['qualified_for_pobw']]
        if qualified_clients:
            print(f"   🌟 Qualified Client Details:")
            for client in qualified_clients[:3]:  # Show top 3
                print(f"      • {client['client_id'][:20]}: "
                      f"↑{client['upload_kbps']} ↓{client['download_kbps']} kbps "
                      f"(session: {client['session_duration']:.0f}s)")
        else:
            print(f"   ⏳ Clients building up session time for POBW qualification...")
        
        print()
        
        # After 30 seconds, clients should be qualified
        if sample >= 6:  # 30+ seconds in
            if qualified_count > 0:
                print(f"   🎯 POBW System: {qualified_count} clients qualified for rewards")
            else:
                print(f"   🕒 POBW System: Clients still building session time...")
        
    print("\n" + "="*60)
    print("📈 FINAL SERVER-SIDE BANDWIDTH STATISTICS")
    print("="*60)
    
    final_stats = tracker.get_total_bandwidth_stats()
    final_active = tracker.get_active_clients()
    final_qualified = [c for c in final_active if c['qualified_for_pobw']]
    
    print(f"Server-Side Measurements:")
    print(f"   Total Bandwidth Tracked: {final_stats['total_bandwidth_kbps']} kbps")
    print(f"   Upload Bandwidth: {final_stats['total_upload_kbps']} kbps")
    print(f"   Download Bandwidth: {final_stats['total_download_kbps']} kbps")
    print(f"   Server Operations (11.33%): {final_stats['server_allocation_kbps']} kbps")
    print()
    
    print(f"Client Status:")
    print(f"   Connected Clients: {final_stats['active_clients']}")
    print(f"   POBW Qualified Clients: {len(final_qualified)}")
    print(f"   Unqualified Clients: {final_stats['active_clients'] - len(final_qualified)}")
    print()
    
    print(f"POBW Homepage Display (Only Qualified Clients):")
    if final_qualified:
        for i, client in enumerate(final_qualified):
            print(f"   {i+1}. {client['client_id'][:25]}")
            print(f"      Bandwidth: {client['total_kbps']} kbps (↑{client['upload_kbps']} ↓{client['download_kbps']})")
            print(f"      Session: {client['session_duration']:.0f}s")
            print(f"      Status: ✅ Contributing 0.001% bandwidth")
    else:
        print(f"   No clients currently qualified for display")
    
    print()
    print(f"🥚 Egg/Reward Distribution:")
    print(f"   Available for DINOs (torrents): {len(final_qualified)} clients")
    print(f"   Available for CROCs (URLs): {len(final_qualified)} clients")
    print(f"   Total contribution pool: {final_stats['total_bandwidth_kbps']} kbps")
    
    # Stop all clients
    print(f"\n🛑 Stopping demo...")
    for client in clients:
        client.stop()
        
    tracker.stop_server()
    print(f"✅ Server-side bandwidth tracking demo completed!")
    
    print(f"\n🎯 Key Features Demonstrated:")
    print(f"   ✓ Server-side bandwidth tracking (not client-side)")
    print(f"   ✓ Real-time kbps upload/download measurement") 
    print(f"   ✓ 0.001% contribution rate detection")
    print(f"   ✓ Only qualified clients counted for homepage")
    print(f"   ✓ 11.33% server allocation calculation")
    print(f"   ✓ Client session duration tracking")
    print(f"   ✓ POBW qualification logic")

if __name__ == "__main__":
    main()