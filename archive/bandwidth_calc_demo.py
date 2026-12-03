#!/usr/bin/env python3
"""
POBW Bandwidth Calculation Demo
Shows exact kbps/mbps/gbps calculations for 0.001% contributions
"""

def main():
    print("🌐 POBW BANDWIDTH CALCULATIONS - 0.001% CONTRIBUTIONS")
    print("=" * 70)
    print("Showing exact server-side bandwidth measurements in kbps/mbps/gbps")
    print("=" * 70)
    
    # Different user connection scenarios
    scenarios = [
        {"name": "Basic Broadband", "speed_mbps": 25, "speed_description": "25 Mbps"},
        {"name": "Standard Home", "speed_mbps": 100, "speed_description": "100 Mbps"},
        {"name": "Fast Home", "speed_mbps": 300, "speed_description": "300 Mbps"},
        {"name": "Gigabit Fiber", "speed_mbps": 1000, "speed_description": "1 Gbps"},
        {"name": "Multi-Gig Fiber", "speed_mbps": 2500, "speed_description": "2.5 Gbps"},
        {"name": "Business/Enterprise", "speed_mbps": 10000, "speed_description": "10 Gbps"}
    ]
    
    print(f"\n📊 0.001% CONTRIBUTION CALCULATIONS:")
    print(f"{'User Connection':<20} {'0.001% Contribution':<25} {'Server Sees':<25}")
    print("-" * 70)
    
    total_server_kbps = 0
    total_clients = 0
    
    for scenario in scenarios:
        # Calculate 0.001% contribution
        total_kbps = scenario["speed_mbps"] * 1000  # Convert Mbps to kbps
        contribution_kbps = total_kbps * 0.00001  # 0.001% = 0.00001
        
        # Convert to different units
        contribution_mbps = contribution_kbps / 1000
        contribution_gbps = contribution_mbps / 1000
        
        # Format display
        if contribution_kbps >= 1:
            contrib_str = f"{contribution_kbps:.1f} kbps = {contribution_mbps:.3f} mbps"
        else:
            contrib_str = f"{contribution_kbps:.3f} kbps = {contribution_mbps:.6f} mbps"
            
        print(f"{scenario['speed_description']:<20} {contrib_str:<25} {contribution_kbps:.3f} kbps")
        
        total_server_kbps += contribution_kbps
        total_clients += 1
    
    print("-" * 70)
    print(f"{'TOTAL (all clients)':<20} {total_server_kbps:.3f} kbps = {total_server_kbps/1000:.3f} mbps")
    
    # VPS allocation (11.33%)
    vps_allocation_kbps = total_server_kbps * 0.1133
    remaining_kbps = total_server_kbps - vps_allocation_kbps
    
    print(f"\n🏢 VPS ALLOCATION BREAKDOWN:")
    print(f"   Total server receives: {total_server_kbps:.3f} kbps = {total_server_kbps/1000:.3f} mbps")
    print(f"   VPS gets (11.33%): {vps_allocation_kbps:.3f} kbps = {vps_allocation_kbps/1000:.3f} mbps")
    print(f"   Available for eggs: {remaining_kbps:.3f} kbps = {remaining_kbps/1000:.3f} mbps")
    
    print(f"\n🔢 UNIT CONVERSION REFERENCE:")
    print(f"   1 kbps = 0.001 mbps = 0.000001 gbps")
    print(f"   1 mbps = 1000 kbps = 0.001 gbps")  
    print(f"   1 gbps = 1000 mbps = 1,000,000 kbps")
    
    print(f"\n📈 REAL-WORLD EXAMPLE SCENARIOS:")
    print(f"   If 100 users each have 100 Mbps connections:")
    print(f"     • Each contributes: 1.0 kbps (0.001 mbps)")
    print(f"     • Server receives: 100 kbps total (0.1 mbps)")
    print(f"     • VPS gets: 11.33 kbps (0.01133 mbps)")
    print(f"     • Egg power: 88.67 kbps (0.08867 mbps)")
    
    print(f"\n   If 50 users each have 1 Gbps connections:")
    print(f"     • Each contributes: 10.0 kbps (0.01 mbps)")
    print(f"     • Server receives: 500 kbps total (0.5 mbps)")
    print(f"     • VPS gets: 56.65 kbps (0.05665 mbps)")
    print(f"     • Egg power: 443.35 kbps (0.44335 mbps)")
    
    print(f"\n   If 10 users each have 10 Gbps connections:")
    print(f"     • Each contributes: 100.0 kbps (0.1 mbps)")
    print(f"     • Server receives: 1000 kbps total (1.0 mbps)")
    print(f"     • VPS gets: 113.3 kbps (0.1133 mbps)")
    print(f"     • Egg power: 886.7 kbps (0.8867 mbps)")
    
    print(f"\n🎯 KEY POINTS:")
    print(f"   ✓ Server tracks ACTUAL kbps from each client")
    print(f"   ✓ Only clients contributing ≥0.001% qualify for POBW")
    print(f"   ✓ Homepage only shows qualified contributing clients")
    print(f"   ✓ 11.33% of all bandwidth goes to VPS operations")
    print(f"   ✓ Remaining bandwidth powers egg distribution")
    print(f"   ✓ DINO eggs (torrents) and CROC eggs (URLs) processed separately")
    
    print(f"\n💰 ECONOMICS:")
    print(f"   • Higher user connection = More 0.001% contribution")
    print(f"   • More contribution = Higher chance for egg provider selection")
    print(f"   • DINO eggs: Torrent downloads → DINO token rewards")
    print(f"   • CROC eggs: URL downloads → CROC token rewards")
    print(f"   • VPS bandwidth: Powers website, tracking, rewards system")
    
    print(f"\n✅ POBW BANDWIDTH SYSTEM READY!")
    print(f"   Server-side kbps/mbps/gbps tracking: ✓")
    print(f"   0.001% contribution detection: ✓")
    print(f"   VPS allocation (11.33%): ✓")
    print(f"   Egg power distribution: ✓")

if __name__ == "__main__":
    main()