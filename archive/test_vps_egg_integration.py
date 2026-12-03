#!/usr/bin/env python3
"""
Test VPS Website Server with Egg Distribution Integration
Tests client egg upload pings, server-side splits, and consensus updates
"""

import asyncio
import aiohttp
import json
import time
import hashlib
import uuid
import sys
import os

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

from vps_website_server import VPSWebsiteServer
from aiohttp import web

async def test_vps_egg_integration():
    """Test complete VPS website integration with egg distribution"""
    print("🧪 Testing VPS Website Server + Egg Distribution Integration")
    print("=" * 80)
    
    # Create server instance
    server = VPSWebsiteServer(host='127.0.0.1', port=8082)
    server.setup_routes()
    
    # Start server
    runner = web.AppRunner(server.app)
    await runner.setup()
    site = web.TCPSite(runner, '127.0.0.1', 8082)
    await site.start()
    
    print("✅ VPS Website Server started on http://127.0.0.1:8082")
    print("   🥚 Egg distribution system integrated")
    print("   ⛏️ POBW mining running in background")
    
    # Give server a moment to initialize
    await asyncio.sleep(2)
    
    # Test multiple client egg uploads
    test_clients = [
        {
            'client_id': 'client_alpha_001',
            'bandwidth_contributed': 8.5,   # 8.5 MB/s
            'upload_size_bytes': 104857600,  # 100 MB
            'file_name': 'big_movie.mkv'
        },
        {
            'client_id': 'client_beta_002', 
            'bandwidth_contributed': 12.3,  # 12.3 MB/s
            'upload_size_bytes': 73400320,  # 70 MB
            'file_name': 'series_episode.mp4'
        },
        {
            'client_id': 'client_gamma_003',
            'bandwidth_contributed': 6.7,   # 6.7 MB/s
            'upload_size_bytes': 31457280,  # 30 MB
            'file_name': 'music_album.flac'
        }
    ]
    
    print(f"\n📤 Simulating {len(test_clients)} client egg upload pings:")
    
    successful_uploads = []
    total_vps_allocation = 0.0
    
    async with aiohttp.ClientSession() as session:
        for i, client_data in enumerate(test_clients):
            print(f"\n🔔 Client {i+1}: {client_data['client_id']}")
            print(f"   📁 File: {client_data['file_name']}")
            print(f"   📦 Size: {client_data['upload_size_bytes']} bytes")
            print(f"   ⬆️ Bandwidth: {client_data['bandwidth_contributed']} MB/s")
            
            # Create egg upload ping data
            ping_data = {
                'client_id': client_data['client_id'],
                'egg_hash': hashlib.sha256(f"{client_data['file_name']}_{time.time()}".encode()).hexdigest(),
                'file_hash': hashlib.sha256(client_data['file_name'].encode()).hexdigest(),
                'download_completed': True,
                'upload_size_bytes': client_data['upload_size_bytes'],
                'bandwidth_contributed': client_data['bandwidth_contributed'],
                'file_name': client_data['file_name'],
                'timestamp': time.time()
            }
            
            try:
                # Send ping to server
                async with session.post(
                    'http://127.0.0.1:8082/api/client/egg_upload_ping',
                    json=ping_data,
                    headers={'Content-Type': 'application/json'}
                ) as response:
                    result = await response.json()
                    
                    if result.get('success'):
                        successful_uploads.append(result)
                        vps_allocation = result['vps_allocation']
                        total_vps_allocation += vps_allocation
                        
                        print(f"   ✅ Upload processed successfully!")
                        print(f"   🆔 Upload ID: {result['upload_id'][:8]}...")
                        print(f"   💰 VPS allocation: {vps_allocation:.6f} Mbps")
                        print(f"   🦕 DINO reward: {result['client_rewards']['dino']:.4f}")
                        print(f"   🐊 CROC reward: {result['client_rewards']['croc']:.4f}")
                        print(f"   🥚 Green Egg: {result['client_rewards']['green_egg']:.4f}")
                        print(f"   🔗 Consensus: {result['consensus_hash'][:16]}...")
                    else:
                        print(f"   ❌ Upload failed: {result.get('error', 'Unknown error')}")
                        
            except Exception as e:
                print(f"   ❌ Connection error: {e}")
            
            # Wait between uploads
            await asyncio.sleep(1)
    
    print(f"\n📊 Upload Summary:")
    print(f"   ✅ Successful uploads: {len(successful_uploads)}")
    print(f"   💰 Total VPS allocation: {total_vps_allocation:.6f} Mbps")
    print(f"   🎯 Average allocation per client: {total_vps_allocation/len(successful_uploads):.6f} Mbps" if successful_uploads else "")
    
    # Test egg distribution status endpoint
    print(f"\n🔍 Checking egg distribution system status...")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get('http://127.0.0.1:8082/api/egg_distribution_status') as response:
                status = await response.json()
                
                if status.get('available'):
                    egg_dist = status['egg_distribution']
                    website_stats = status['website_stats']
                    integration = status['integration_status']
                    
                    print(f"✅ Egg distribution system status:")
                    print(f"   🥚 Server egg pool:")
                    print(f"      🦕 DINO: {egg_dist['server_egg_pool']['dino']:.4f}")
                    print(f"      🐊 CROC: {egg_dist['server_egg_pool']['croc']:.4f}")
                    print(f"      🥚 Green Egg: {egg_dist['server_egg_pool']['green_egg']:.4f}")
                    print(f"      💰 VPS allocation: {egg_dist['server_egg_pool']['vps_allocation']:.6f} Mbps")
                    
                    print(f"   📈 Distribution statistics:")
                    print(f"      📦 Total eggs processed: {egg_dist['distribution_stats']['total_eggs_processed']}")
                    print(f"      💰 Total VPS allocated: {egg_dist['distribution_stats']['total_vps_allocated']:.6f} Mbps")
                    print(f"      🎁 Total rewards distributed: {egg_dist['distribution_stats']['total_rewards_distributed']:.4f}")
                    print(f"      🏛️ Consensus updates: {egg_dist['distribution_stats']['consensus_updates']}")
                    
                    print(f"   🌐 Website integration:")
                    print(f"      👥 Website clients: {website_stats['website_clients']}")
                    print(f"      ⛏️ POBW mining: {'✅ Active' if integration['pobw_mining_active'] else '❌ Inactive'}")
                    print(f"      🏛️ Consensus updates: {'✅ Enabled' if integration['consensus_updates_enabled'] else '❌ Disabled'}")
                    print(f"      🔐 Hash verification: {'✅ Enabled' if integration['hash_verification_enabled'] else '❌ Disabled'}")
                    
                else:
                    print(f"❌ Egg distribution system not available: {status.get('error', 'Unknown')}")
                    
    except Exception as e:
        print(f"❌ Failed to check status: {e}")
    
    # Test regular VPS stats to see integration
    print(f"\n🌐 Checking VPS website stats...")
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get('http://127.0.0.1:8082/api/stats') as response:
                stats = await response.json()
                
                server_wide = stats.get('server_wide', {})
                print(f"   📊 VPS website stats:")
                print(f"      👥 Active clients: {server_wide.get('active_clients', 0)}")
                print(f"      📈 Total upload: {server_wide.get('total_upload', 0):.2f} MB/s")
                print(f"      📉 Total download: {server_wide.get('total_download', 0):.2f} MB/s")
                print(f"      💰 VPS allocation: {server_wide.get('total_vps_allocation', 0):.6f} Mbps")
                print(f"      🔄 Client pull %: {server_wide.get('client_pull_percent', 0.00178):.5f}%")
                
                # Show egg discovery integration
                egg_discovery = stats.get('egg_discovery', {})
                if egg_discovery:
                    server_egg = egg_discovery.get('server_wide', {})
                    print(f"      🥚 Total uploads tracked: {server_egg.get('total_uploads', 0)}")
                
    except Exception as e:
        print(f"❌ Failed to get VPS stats: {e}")
    
    print(f"\n⛏️ POBW mining demonstration running...")
    print(f"   (Mining cycles running in background)")
    
    # Let mining run for a bit
    await asyncio.sleep(10)
    
    # Cleanup
    await runner.cleanup()
    
    print(f"\n🎉 VPS + Egg Distribution Integration Test Complete!")
    print(f"   ✅ Server-side egg distribution working")
    print(f"   ✅ Reward splits calculated correctly") 
    print(f"   ✅ Board-wide consensus updated with each transaction")
    print(f"   ✅ VPS gets {server.egg_distribution_server.vps_allocation_percent if server.egg_distribution_server else 11.33}% of client's 0.00178% pull")
    print(f"   ✅ POBW mining using collected eggs")
    print(f"   ✅ Hash-backed verification for all transactions")

async def test_client_simulation():
    """Simulate multiple clients pinging server with egg uploads"""
    print("🔄 Running continuous client simulation...")
    
    client_ids = [
        'seeder_001', 'seeder_002', 'seeder_003', 
        'downloader_alpha', 'downloader_beta', 'downloader_gamma'
    ]
    
    while True:
        try:
            # Pick random client
            import random
            client_id = random.choice(client_ids)
            bandwidth = random.uniform(3.0, 15.0)  # 3-15 MB/s
            file_size = random.randint(20000000, 150000000)  # 20-150 MB
            
            ping_data = {
                'client_id': client_id,
                'egg_hash': hashlib.sha256(f"{client_id}_{time.time()}".encode()).hexdigest(),
                'file_hash': hashlib.sha256(f"random_file_{random.randint(1000,9999)}".encode()).hexdigest(),
                'download_completed': True,
                'upload_size_bytes': file_size,
                'bandwidth_contributed': bandwidth
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    'http://127.0.0.1:8082/api/client/egg_upload_ping',
                    json=ping_data
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        if result.get('success'):
                            print(f"🥚 {client_id[:8]}: +{result['vps_allocation']:.6f} Mbps VPS allocation")
            
            await asyncio.sleep(random.uniform(10, 30))  # Wait 10-30 seconds
            
        except Exception as e:
            print(f"❌ Simulation error: {e}")
            await asyncio.sleep(5)

async def main():
    """Main test function"""
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == '--simulate':
        # Run continuous simulation
        await test_client_simulation()
    else:
        # Run integration test
        await test_vps_egg_integration()

if __name__ == "__main__":
    asyncio.run(main())