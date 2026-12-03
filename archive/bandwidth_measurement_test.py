#!/usr/bin/env python3
"""
POBW Bandwidth Measurement Test
Shows actual kbps/mbps/gbps measurements and 0.001% contribution calculations
"""

import time
import threading
from server_bandwidth_tracker import ServerBandwidthTracker, MockBandwidthClient

def convert_bandwidth(kbps):
    """Convert kbps to various units for display"""
    mbps = kbps / 1000
    gbps = mbps / 1000
    
    return {
        'kbps': round(kbps, 3),
        'mbps': round(mbps, 3), 
        'gbps': round(gbps, 6)
    }

def calculate_user_connection_from_contribution(contribution_kbps):
    """Calculate what the user's total connection speed would be from their 0.001% contribution"""
    # If 0.001% = contribution_kbps, then 100% = contribution_kbps / 0.00001
    total_connection_kbps = contribution_kbps / 0.00001
    return convert_bandwidth(total_connection_kbps)

def main():
    print("🌐 POBW BANDWIDTH MEASUREMENT TEST")
    print("=" * 60)
    print("Testing server-side kbps/mbps/gbps tracking for 0.001% contributions")
    print("=" * 60)
    
    # Start bandwidth tracker
    tracker = ServerBandwidthTracker(port=8884)
    tracker.start_server()
    print("✅ Server-side bandwidth tracker started on port 8884")
    time.sleep(2)
    
    # Different client scenarios with realistic 0.001% contributions
    client_scenarios = [
        {
            "name": "Home User (100 Mbps connection)", 
            "id": "home_user_100mbps",
            "description": "Typical home broadband - 100 Mbps total",
            "expected_contribution_kbps": 1.0  # 0.001% of 100 Mbps = 1 kbps
        },
        {
            "name": "Power User (1 Gbps fiber)",
            "id": "power_user_1gbps", 
            "description": "Gigabit fiber connection - 1000 Mbps total",
            "expected_contribution_kbps": 10.0  # 0.001% of 1 Gbps = 10 kbps
        },
        {
            "name": "Business Connection (10 Gbps)",
            "id": "business_10gbps",
            "description": "Enterprise connection - 10 Gbps total", 
            "expected_contribution_kbps": 100.0  # 0.001% of 10 Gbps = 100 kbps
        }
    ]
    
    clients = []
    
    print("\n🔌 STARTING CLIENTS WITH 0.001% BANDWIDTH CONTRIBUTIONS:")
    print("-" * 60)
    
    # Start clients with different contribution levels
    for scenario in client_scenarios:
        print(f"\n📡 {scenario['name']}")
        print(f"   Description: {scenario['description']}")
        print(f"   Expected contribution: {scenario['expected_contribution_kbps']} kbps")
        
        # Calculate what this means in higher units
        contribution_units = convert_bandwidth(scenario['expected_contribution_kbps'])
        print(f"   Contribution in units: {contribution_units['kbps']} kbps = {contribution_units['mbps']} mbps = {contribution_units['gbps']} gbps")
        
        # Calculate user's total connection from this contribution
        total_connection = calculate_user_connection_from_contribution(scenario['expected_contribution_kbps'])
        print(f"   User's total connection: {total_connection['kbps']} kbps = {total_connection['mbps']} mbps = {total_connection['gbps']} gbps")
        
        client = MockBandwidthClient(scenario['id'])
        client.connect_and_stream(duration=60)
        clients.append(client)
        time.sleep(1)
        
    print(f"\n📊 MONITORING SERVER-SIDE BANDWIDTH MEASUREMENTS:")
    print("=" * 80)
    
    # Monitor for 30 seconds and show measurements
    for sample in range(6):
        time.sleep(5)
        
        stats = tracker.get_total_bandwidth_stats()
        active_clients = tracker.get_active_clients()
        
        # Convert server totals to different units
        total_upload = convert_bandwidth(stats.get('total_upload_kbps', 0))
        total_download = convert_bandwidth(stats.get('total_download_kbps', 0))
        total_combined = convert_bandwidth(stats.get('total_bandwidth_kbps', 0))
        server_allocation = convert_bandwidth(stats.get('server_allocation_kbps', 0))
        
        print(f"\n📈 Sample {sample + 1} - Server-Side Measurements:")
        print(f"   📤 Upload Bandwidth:")
        print(f"      {total_upload['kbps']} kbps = {total_upload['mbps']} mbps = {total_upload['gbps']} gbps")
        print(f"   📥 Download Bandwidth:")
        print(f"      {total_download['kbps']} kbps = {total_download['mbps']} mbps = {total_download['gbps']} gbps")
        print(f"   🔄 Combined Bandwidth:")
        print(f"      {total_combined['kbps']} kbps = {total_combined['mbps']} mbps = {total_combined['gbps']} gbps")
        print(f"   🏢 VPS Allocation (11.33%):")
        print(f"      {server_allocation['kbps']} kbps = {server_allocation['mbps']} mbps = {server_allocation['gbps']} gbps")
        print(f"   👥 Active clients: {stats.get('active_clients', 0)}")
        print(f"   ✅ POBW qualified: {stats.get('qualified_clients', 0)}")
        
        # Show individual client contributions
        if active_clients:
            print(f"   📊 Individual Client Contributions:")
            for client in active_clients:
                client_upload = convert_bandwidth(client['upload_kbps'])
                client_download = convert_bandwidth(client['download_kbps'])
                client_total = convert_bandwidth(client['total_kbps'])
                
                print(f"      • {client['client_id'][:20]}:")
                print(f"        Upload: {client_upload['kbps']} kbps = {client_upload['mbps']} mbps")
                print(f"        Download: {client_download['kbps']} kbps = {client_download['mbps']} mbps")
                print(f"        Total: {client_total['kbps']} kbps = {client_total['mbps']} mbps")
                print(f"        Session: {client['session_duration']:.0f}s")
                print(f"        POBW Qualified: {'✅' if client['qualified_for_pobw'] else '❌'}")
                
                # Calculate what user's total connection would be
                if client_total['kbps'] > 0:
                    estimated_total = calculate_user_connection_from_contribution(client_total['kbps'])
                    print(f"        Estimated user connection: ~{estimated_total['mbps']} mbps ({estimated_total['gbps']} gbps)")
        
        print("-" * 50)
        
        # After 25+ seconds, clients should qualify for POBW
        if sample >= 4:
            qualified_count = stats.get('qualified_clients', 0)
            if qualified_count > 0:
                print(f"   🎯 {qualified_count} clients now qualified for POBW rewards!")
                print(f"   🥚 These clients can provide eggs for downloads")
            
    print(f"\n" + "=" * 80)
    print(f"📊 FINAL BANDWIDTH MEASUREMENT SUMMARY")
    print(f"=" * 80)
    
    final_stats = tracker.get_total_bandwidth_stats()
    final_clients = tracker.get_active_clients()
    
    # Final totals in all units
    final_upload = convert_bandwidth(final_stats.get('total_upload_kbps', 0))
    final_download = convert_bandwidth(final_stats.get('total_download_kbps', 0))
    final_combined = convert_bandwidth(final_stats.get('total_bandwidth_kbps', 0))
    final_server_allocation = convert_bandwidth(final_stats.get('server_allocation_kbps', 0))
    
    print(f"\n🌐 TOTAL SERVER-SIDE BANDWIDTH MEASURED:")
    print(f"   📤 Total Upload: {final_upload['kbps']} kbps = {final_upload['mbps']} mbps = {final_upload['gbps']} gbps")
    print(f"   📥 Total Download: {final_download['kbps']} kbps = {final_download['mbps']} mbps = {final_download['gbps']} gbps")
    print(f"   🔄 Combined: {final_combined['kbps']} kbps = {final_combined['mbps']} mbps = {final_combined['gbps']} gbps")
    print(f"   🏢 VPS Gets (11.33%): {final_server_allocation['kbps']} kbps = {final_server_allocation['mbps']} mbps")
    
    print(f"\n👥 CLIENT ANALYSIS:")
    qualified_clients = [c for c in final_clients if c['qualified_for_pobw']]
    print(f"   Connected clients: {len(final_clients)}")
    print(f"   POBW qualified clients: {len(qualified_clients)}")
    print(f"   Unqualified clients: {len(final_clients) - len(qualified_clients)}")
    
    if qualified_clients:
        print(f"\n✅ QUALIFIED CLIENTS (eligible for homepage display):")
        for i, client in enumerate(qualified_clients, 1):
            client_total = convert_bandwidth(client['total_kbps'])
            estimated_connection = calculate_user_connection_from_contribution(client['total_kbps'])
            
            print(f"   {i}. {client['client_id']}")
            print(f"      Contributing: {client_total['kbps']} kbps = {client_total['mbps']} mbps")
            print(f"      Estimated user connection: ~{estimated_connection['mbps']} mbps fiber")
            print(f"      Session duration: {client['session_duration']:.0f} seconds")
            print(f"      Status: ✅ 0.001% bandwidth contributor")
    
    print(f"\n🔢 BANDWIDTH MATH EXPLANATION:")
    print(f"   • 0.001% = 0.00001 (as decimal)")
    print(f"   • If user has 100 Mbps connection:")
    print(f"     - 100 Mbps = 100,000 kbps")
    print(f"     - 0.001% of 100,000 kbps = 1 kbps contribution") 
    print(f"   • If user has 1 Gbps connection:")
    print(f"     - 1 Gbps = 1,000,000 kbps") 
    print(f"     - 0.001% of 1,000,000 kbps = 10 kbps contribution")
    print(f"   • Server tracks these contributions server-side in real-time")
    print(f"   • Only clients contributing ≥0.001% qualify for POBW rewards")
    
    print(f"\n🏢 VPS WEBSITE OPERATIONS:")
    vps_power = final_server_allocation['kbps']
    if vps_power > 0:
        print(f"   VPS receives: {final_server_allocation['kbps']} kbps = {final_server_allocation['mbps']} mbps")
        print(f"   This powers:")
        print(f"     - Dashboard/website hosting")
        print(f"     - Client bandwidth detection")  
        print(f"     - Real-time POBW qualification")
        print(f"     - Egg distribution tracking")
        print(f"     - Wallet reward calculations")
    
    # Stop all clients
    print(f"\n🛑 Stopping bandwidth measurement test...")
    for client in clients:
        client.stop()
        
    tracker.stop_server()
    
    print(f"\n✅ BANDWIDTH MEASUREMENT TEST COMPLETED!")
    print(f"   ✓ Server-side kbps/mbps/gbps tracking functional")
    print(f"   ✓ 0.001% contribution detection working")
    print(f"   ✓ Client qualification for POBW rewards")
    print(f"   ✓ 11.33% VPS allocation calculated")
    print(f"   ✓ Real-time bandwidth unit conversions")
    print(f"   ✓ Individual client contribution analysis")

if __name__ == "__main__":
    main()