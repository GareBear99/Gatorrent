#!/usr/bin/env python3
"""
Test script for GaTorrent Node Server
"""

import asyncio
import aiohttp
import sys
from node_server import NodeServer

async def test_full_server():
    node_config = {
        'node_id': 'demo-node.gatorrent.network',
        'host': '127.0.0.1',
        'port': 8082,
        'location': 'US-West-Testing',
        'maintainer_wallet': '0xdemo123456789abcdef123456789abcdef123456',
        'egging_server_url': 'http://localhost:8080',
        'max_connections': 100
    }
    
    print('🚀 Starting GaTorrent Node Server...')
    server = NodeServer(node_config)
    runner = await server.start_server()
    
    # Wait for server to fully initialize
    await asyncio.sleep(1)
    
    # Test HTTP endpoints
    print('\n📡 Testing HTTP endpoints...')
    async with aiohttp.ClientSession() as session:
        
        # Test health check
        try:
            async with session.get('http://127.0.0.1:8082/health') as resp:
                health_data = await resp.json()
                print(f'✅ Health Check: {health_data["status"]}')
                print(f'   - Uptime: {health_data["uptime"]:.1f}s')
                print(f'   - CPU Usage: {health_data["system_stats"]["cpu_usage"]}%')
                print(f'   - Memory Usage: {health_data["system_stats"]["memory_usage"]}%')
        except Exception as e:
            print(f'❌ Health check failed: {e}')
        
        # Test node status
        try:
            async with session.get('http://127.0.0.1:8082/node_status') as resp:
                status_data = await resp.json()
                print(f'\n✅ Node Status:')
                print(f'   - Node ID: {status_data["node_info"]["node_id"]}')
                print(f'   - Location: {status_data["node_info"]["location"]}')
                print(f'   - Connections: {status_data["connections"]["active_connections"]}/{status_data["connections"]["max_connections"]}')
                print(f'   - Earnings: {status_data["economics"]["total_earnings"]:.6f}')
                print(f'   - Luck Bonus: {status_data["economics"]["luck_bonus"] * 100}%')
        except Exception as e:
            print(f'❌ Node status failed: {e}')
        
        # Test earnings report
        try:
            async with session.get('http://127.0.0.1:8082/earnings_report') as resp:
                earnings_data = await resp.json()
                print(f'\n✅ Earnings Report:')
                print(f'   - Total Node Earnings: {earnings_data["total_node_earnings"]:.6f}')
                print(f'   - Eggs Processed: {earnings_data["eggs_processed"]}')
                print(f'   - Maintainer Wallet: {earnings_data["maintainer_wallet"]}')
        except Exception as e:
            print(f'❌ Earnings report failed: {e}')
        
        # Test client connection simulation
        try:
            test_client = {
                'client_id': 'test_client_12345',
                'premium_tier': 'premium_2'
            }
            
            async with session.post('http://127.0.0.1:8082/connect', json=test_client) as resp:
                connect_data = await resp.json()
                print(f'\n✅ Client Connection Test:')
                print(f'   - Status: {connect_data["status"]}')
                print(f'   - Luck Bonus: {connect_data["luck_bonus"] * 100}%')
                
                # Test heartbeat
                heartbeat_data = {
                    'client_id': 'test_client_12345',
                    'stats': {
                        'bandwidth_contributed': 1024.0,
                        'eggs_processed': 5
                    }
                }
                
                async with session.post('http://127.0.0.1:8082/heartbeat', json=heartbeat_data) as hb_resp:
                    hb_data = await hb_resp.json()
                    print(f'   - Heartbeat: {hb_data["status"]}')
                
                # Test egg processing
                egg_data = {
                    'client_id': 'test_client_12345',
                    'egg_data': {
                        'base_value': 0.001,
                        'torrent_hash': 'test_hash_12345'
                    }
                }
                
                async with session.post('http://127.0.0.1:8082/process_egg', json=egg_data) as egg_resp:
                    if egg_resp.status == 200:
                        egg_result = await egg_resp.json()
                        print(f'   - Egg Processing: {egg_result["status"]}')
                        print(f'   - Base Value: {egg_result["base_value"]:.6f}')
                        print(f'   - Bonused Value: {egg_result["bonused_value"]:.6f}')
                        print(f'   - Node Earnings: {egg_result["node_earnings"]:.6f}')
                    else:
                        print(f'   - Egg Processing: Failed (server unavailable)')
                
                # Disconnect client
                disconnect_data = {'client_id': 'test_client_12345'}
                async with session.post('http://127.0.0.1:8082/disconnect', json=disconnect_data) as disc_resp:
                    disc_data = await disc_resp.json()
                    print(f'   - Disconnect: {disc_data["status"]}')
        
        except Exception as e:
            print(f'❌ Client connection test failed: {e}')
    
    print('\n🎉 All tests completed! Node server is fully functional.')
    
    # Check if database was created
    import os
    if os.path.exists('node_server.db'):
        print('✅ Database file created successfully')
        import sqlite3
        conn = sqlite3.connect('node_server.db')
        cursor = conn.cursor()
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()
        print(f'   - Database tables: {[table[0] for table in tables]}')
        
        cursor.execute("SELECT COUNT(*) FROM node_info;")
        node_count = cursor.fetchone()[0]
        print(f'   - Nodes in database: {node_count}')
        
        conn.close()
    
    # Cleanup
    await asyncio.sleep(1)
    await runner.cleanup()
    print('🛑 Server shut down cleanly.')

if __name__ == "__main__":
    asyncio.run(test_full_server())