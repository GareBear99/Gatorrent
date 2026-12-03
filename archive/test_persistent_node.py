#!/usr/bin/env python3
"""
Persistent test for GaTorrent Node Server with WebSocket connections
"""

import asyncio
import aiohttp
import json
from node_server import NodeServer

async def websocket_client_test(session):
    """Test WebSocket connection"""
    try:
        ws = await session.ws_connect('ws://127.0.0.1:8083/ws?client_id=ws_test_client')
        
        # Send ping
        await ws.send_str(json.dumps({'type': 'ping'}))
        msg = await ws.receive()
        
        if msg.type == aiohttp.WSMsgType.TEXT:
            data = json.loads(msg.data)
            print(f'📡 WebSocket Response: {data["type"]}')
        
        # Subscribe to updates
        await ws.send_str(json.dumps({'type': 'subscribe_updates'}))
        msg = await ws.receive()
        
        if msg.type == aiohttp.WSMsgType.TEXT:
            data = json.loads(msg.data)
            print(f'📡 Subscription: {data["type"]} - {data.get("updates", [])}')
        
        await ws.close()
        return True
    except Exception as e:
        print(f'❌ WebSocket test failed: {e}')
        return False

async def simulate_client_activity(session):
    """Simulate extended client activity"""
    clients = []
    
    # Connect multiple clients
    for i in range(3):
        client_data = {
            'client_id': f'sim_client_{i}',
            'premium_tier': 'premium_2' if i == 0 else 'free'
        }
        
        async with session.post('http://127.0.0.1:8083/connect', json=client_data) as resp:
            if resp.status == 200:
                clients.append(client_data['client_id'])
                print(f'✅ Connected client {i+1}/3')
    
    # Simulate activity for each client
    for client_id in clients:
        # Send heartbeats
        heartbeat_data = {
            'client_id': client_id,
            'stats': {
                'bandwidth_contributed': 512.0 * (clients.index(client_id) + 1),
                'eggs_processed': 2
            }
        }
        
        async with session.post('http://127.0.0.1:8083/heartbeat', json=heartbeat_data) as resp:
            if resp.status == 200:
                print(f'💓 Heartbeat sent for {client_id}')
        
        # Process some eggs
        for egg_num in range(2):
            egg_data = {
                'client_id': client_id,
                'egg_data': {
                    'base_value': 0.0005 * (egg_num + 1),
                    'torrent_hash': f'sim_hash_{client_id}_{egg_num}'
                }
            }
            
            async with session.post('http://127.0.0.1:8083/process_egg', json=egg_data) as resp:
                if resp.status == 200:
                    result = await resp.json()
                    print(f'🥚 Processed egg {egg_num+1} for {client_id}: +{result["node_earnings"]:.6f} earnings')
    
    return clients

async def run_persistent_test():
    """Run a persistent server test"""
    node_config = {
        'node_id': 'persistent-test.gatorrent.network',
        'host': '127.0.0.1',
        'port': 8083,
        'location': 'Test-Lab-Persistent',
        'maintainer_wallet': '0xpersistent123456789abcdef123456789abcdef12',
        'egging_server_url': 'http://localhost:8080',
        'max_connections': 50
    }
    
    print('🚀 Starting Persistent GaTorrent Node Server Test...')
    server = NodeServer(node_config)
    runner = await server.start_server()
    
    # Wait for server to initialize
    await asyncio.sleep(2)
    
    async with aiohttp.ClientSession() as session:
        # Test WebSocket connection
        print('\n📡 Testing WebSocket connection...')
        await websocket_client_test(session)
        
        # Simulate client activity
        print('\n👥 Simulating client activity...')
        connected_clients = await simulate_client_activity(session)
        
        # Check server status multiple times
        print('\n📊 Monitoring server status...')
        for round_num in range(3):
            await asyncio.sleep(2)
            
            async with session.get('http://127.0.0.1:8083/node_status') as resp:
                status = await resp.json()
                print(f'📈 Round {round_num + 1}:')
                print(f'   - Active Connections: {status["connections"]["active_connections"]}')
                print(f'   - Total Earnings: {status["economics"]["total_earnings"]:.6f}')
                print(f'   - Eggs Processed: {status["economics"]["eggs_processed"]}')
                print(f'   - CPU Usage: {status["performance"]["cpu_usage"]:.1f}%')
                print(f'   - Memory Usage: {status["performance"]["memory_usage"]:.1f}%')
        
        # Test earnings distribution
        print('\n💰 Testing earnings distribution...')
        async with session.post('http://127.0.0.1:8083/distribute_earnings', 
                                json={'amount': 0.000001}) as resp:
            if resp.status == 200:
                dist_result = await resp.json()
                print(f'✅ Distributed earnings: {dist_result["amount_distributed"]:.6f}')
                print(f'   - Transaction Hash: {dist_result["transaction_hash"][:16]}...')
            else:
                print('❌ Earnings distribution failed')
        
        # Disconnect clients
        print('\n👋 Disconnecting clients...')
        for client_id in connected_clients:
            async with session.post('http://127.0.0.1:8083/disconnect', 
                                  json={'client_id': client_id}) as resp:
                if resp.status == 200:
                    print(f'✅ Disconnected {client_id}')
        
        # Final status check
        print('\n📊 Final status check...')
        async with session.get('http://127.0.0.1:8083/node_status') as resp:
            final_status = await resp.json()
            print(f'🎯 Final Results:')
            print(f'   - Active Connections: {final_status["connections"]["active_connections"]}')
            print(f'   - Total Earnings: {final_status["economics"]["total_earnings"]:.6f}')
            print(f'   - Total Eggs Processed: {final_status["economics"]["eggs_processed"]}')
            print(f'   - Uptime: {final_status["statistics"]["uptime_seconds"]:.1f}s')
    
    print('\n🏁 Persistent test completed successfully!')
    
    # Keep server running for a few more seconds to test periodic tasks
    print('⏰ Testing periodic cleanup tasks...')
    await asyncio.sleep(5)
    
    # Cleanup
    await runner.cleanup()
    print('🛑 Server shut down cleanly after persistent test.')

if __name__ == "__main__":
    asyncio.run(run_persistent_test())