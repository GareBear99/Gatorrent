#!/usr/bin/env python3
"""
Complete GaTorrent System Launcher
Launch all services: Egging Server, Node Server, Web Interface, and Economics
"""

import asyncio
import subprocess
import time
import json
import signal
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent))

from integrated_egging_server import IntegratedEggingServer
from node_server import NodeServer
from GAT_Coin.blockchain_integration import GATBlockchainIntegration

class GaTorrentSystemManager:
    """Manages all GaTorrent services"""
    
    def __init__(self):
        self.services = {}
        self.running = False
        
        # Service configurations
        self.egging_config = {
            'server_id': 'main-egging-server',
            'host': '0.0.0.0',
            'port': 8080,
            'worker_count': 4
        }
        
        self.node_configs = [
            {
                'node_id': 'primary-node.gatorrent.network',
                'host': '0.0.0.0',
                'port': 8081,
                'location': 'VPS-Primary',
                'maintainer_wallet': '0xprimary123456789abcdef123456789abcdef123456',
                'egging_server_url': 'http://localhost:8080',
                'max_connections': 200
            },
            {
                'node_id': 'backup-node.gatorrent.network',
                'host': '0.0.0.0',
                'port': 8082,
                'location': 'VPS-Backup',
                'maintainer_wallet': '0xbackup123456789abcdef123456789abcdef123456',
                'egging_server_url': 'http://localhost:8080',
                'max_connections': 150
            }
        ]
        
        self.blockchain_config = {
            'rpc_url': 'http://localhost:8545',
            'chain_id': 1337,
            'vps_wallet': '0xvps123456789abcdef123456789abcdef123456789'
        }
    
    async def start_egging_server(self):
        """Start the integrated egging server"""
        print("🥚 Starting Egging Server...")
        egging_server = IntegratedEggingServer(self.egging_config)
        runner = await egging_server.start_server()
        self.services['egging_server'] = {
            'instance': egging_server,
            'runner': runner,
            'type': 'egging'
        }
        print(f"✅ Egging Server started on http://localhost:8080")
        return egging_server
    
    async def start_node_servers(self):
        """Start all node servers"""
        node_instances = []
        
        for i, config in enumerate(self.node_configs):
            print(f"🔗 Starting Node Server {i+1}...")
            node_server = NodeServer(config)
            runner = await node_server.start_server()
            
            service_key = f'node_server_{i+1}'
            self.services[service_key] = {
                'instance': node_server,
                'runner': runner,
                'type': 'node',
                'config': config
            }
            
            node_instances.append(node_server)
            print(f"✅ Node Server {i+1} started on http://localhost:{config['port']}")
        
        return node_instances
    
    async def start_blockchain_integration(self):
        """Start blockchain integration"""
        print("🔗 Initializing Blockchain Integration...")
        blockchain = GATBlockchainIntegration(self.blockchain_config)
        self.services['blockchain'] = {
            'instance': blockchain,
            'runner': None,
            'type': 'blockchain'
        }
        print("✅ Blockchain Integration initialized")
        return blockchain
    
    async def simulate_client_activity(self, egging_server, node_servers):
        """Simulate realistic client activity"""
        print("\n👥 Simulating Client Activity...")
        
        # Register test clients with different tiers
        test_clients = [
            {'id': 'seeder_user_1', 'tier': 'premium_2', 'activity': 'seeding'},
            {'id': 'downloader_user_1', 'tier': 'free', 'activity': 'downloading'},
            {'id': 'hybrid_user_1', 'tier': 'premium_2', 'activity': 'both'},
            {'id': 'casual_user_1', 'tier': 'free', 'activity': 'occasional'},
        ]
        
        # Connect clients to nodes
        for i, client in enumerate(test_clients):
            node_server = node_servers[i % len(node_servers)]
            
            # Register with economics engine
            node_server.economics_engine.register_client(client['id'], client['tier'])
            
            print(f"   📱 {client['id']} ({client['tier']}) connected to {node_server.node_id}")
        
        # Simulate ongoing activity
        activity_count = 0
        while self.running and activity_count < 20:
            for client in test_clients:
                await self.simulate_client_session(client, egging_server, node_servers)
            
            activity_count += 1
            await asyncio.sleep(5)  # 5 second intervals
    
    async def simulate_client_session(self, client, egging_server, node_servers):
        """Simulate a single client session"""
        node_server = node_servers[0]  # Use primary node
        client_id = client['id']
        
        # Update bandwidth metrics (continuous earnings)
        if client['activity'] == 'seeding':
            # Seeding: High upload, low download
            upload_rate = 15.0 + (hash(client_id) % 10)  # 15-25 MB/s
            download_rate = 0.5 + (hash(client_id) % 2)   # 0.5-2.5 MB/s
            bytes_uploaded = upload_rate * 5  # 5 second interval
            bytes_downloaded = download_rate * 5
            
        elif client['activity'] == 'downloading':
            # Downloading: Low upload, high download
            upload_rate = 1.0 + (hash(client_id) % 3)     # 1-4 MB/s
            download_rate = 20.0 + (hash(client_id) % 15) # 20-35 MB/s
            bytes_uploaded = upload_rate * 5
            bytes_downloaded = download_rate * 5
            
        elif client['activity'] == 'both':
            # Balanced activity
            upload_rate = 8.0 + (hash(client_id) % 8)     # 8-16 MB/s
            download_rate = 12.0 + (hash(client_id) % 10) # 12-22 MB/s
            bytes_uploaded = upload_rate * 5
            bytes_downloaded = download_rate * 5
            
        else:  # casual
            # Light activity
            upload_rate = 0.5 + (hash(client_id) % 2)     # 0.5-2.5 MB/s
            download_rate = 2.0 + (hash(client_id) % 5)   # 2-7 MB/s
            bytes_uploaded = upload_rate * 5
            bytes_downloaded = download_rate * 5
        
        # Update bandwidth metrics (triggers VPS burnage calculation)
        node_server.economics_engine.update_bandwidth_metrics(
            client_id, upload_rate, download_rate, bytes_uploaded, bytes_downloaded
        )
        
        # Randomly submit eggs to egging server
        if hash(client_id + str(time.time())) % 3 == 0:  # 33% chance
            await self.submit_test_egg(client, egging_server)
    
    async def submit_test_egg(self, client, egging_server):
        """Submit a test egg to the egging server"""
        # Create test egg data
        import random
        
        egg_types = ['normal', 'green', 'premium'] if client['tier'] == 'premium_2' else ['normal']
        
        test_egg = {
            'client_id': client['id'],
            'base_value': round(random.uniform(0.001, 0.01), 6),
            'torrent_hash': f"test_hash_{client['id']}_{int(time.time())}",
            'egg_type': random.choice(egg_types),
            'premium_tier': client['tier'],
            'metadata': {
                'activity_type': client['activity'],
                'session_id': f"session_{int(time.time())}"
            }
        }
        
        # Add to egging server queue (create_egg_from_data is a helper on
        # this launcher class, not on the egging server)
        await egging_server.queue.add_egg(self.create_egg_from_data(egging_server, test_egg))
        
        print(f"   🥚 {client['id']} submitted {test_egg['egg_type']} egg (value: {test_egg['base_value']})")
    
    def create_egg_from_data(self, egging_server, egg_data):
        """Helper to create EggData object"""
        from integrated_egging_server import EggData, EggStatus, EggType
        import uuid
        
        return EggData(
            egg_id=str(uuid.uuid4()),
            client_id=egg_data['client_id'],
            node_id=None,
            egg_type=EggType(egg_data.get('egg_type', 'normal')),
            base_value=egg_data['base_value'],
            bonused_value=egg_data['base_value'],
            luck_bonus=0.0,
            torrent_hash=egg_data['torrent_hash'],
            metadata=egg_data.get('metadata', {}),
            status=EggStatus.QUEUED,
            created_at=time.time(),
            processed_at=None,
            failed_at=None,
            failure_reason=None,
            retry_count=0,
            max_retries=3,
            queue_position=0,
            processing_node=None
        )
    
    async def monitor_system_health(self):
        """Monitor system health and display metrics"""
        print("\n📊 Starting System Health Monitor...")
        
        monitor_count = 0
        while self.running and monitor_count < 30:  # Run for ~5 minutes
            try:
                print(f"\n{'='*60}")
                print(f"📈 System Health Report #{monitor_count + 1}")
                print(f"{'='*60}")
                
                # Check egging server status
                if 'egging_server' in self.services:
                    egging_server = self.services['egging_server']['instance']
                    queue_stats = egging_server.queue.get_stats()
                    
                    print(f"🥚 Egging Server Status:")
                    print(f"   Total Queued: {queue_stats['total_queued']}")
                    print(f"   Total Processed: {queue_stats['total_processed']}")
                    print(f"   Total Failed: {queue_stats['total_failed']}")
                    print(f"   Total Rotten: {queue_stats['total_rotten']}")
                    print(f"   Active Workers: {len(egging_server.processing_workers)}")
                    
                    queues = queue_stats['queues']
                    print(f"   Queue Status: Normal({queues['normal']}) Priority({queues['priority']}) Green({queues['green']}) Failed({queues['failed']}) Processing({queues['processing']})")
                
                # Check node server status
                for i in range(len(self.node_configs)):
                    service_key = f'node_server_{i+1}'
                    if service_key in self.services:
                        node_server = self.services[service_key]['instance']
                        node_config = self.services[service_key]['config']
                        
                        print(f"\n🔗 Node Server {i+1} ({node_config['node_id']}):")
                        print(f"   Active Connections: {len(node_server.connected_clients)}")
                        print(f"   Total Earnings: {node_server.total_earnings:.6f}")
                        print(f"   Eggs Processed: {node_server.eggs_processed_count}")
                        
                        # VPS metrics
                        vps_metrics = node_server.economics_engine.get_vps_server_metrics()
                        burnage = vps_metrics['burnage_power_metrics']
                        sustainability = vps_metrics['sustainability_metrics']
                        
                        print(f"   VPS Burnage: {burnage['total_burnage_power_per_hour']:.6f}/hour")
                        print(f"   Cost Coverage: {sustainability['cost_coverage_percentage']:.1f}%")
                        print(f"   Sustainable: {sustainability['burnage_power_sustains_vps']}")
                
                # Check blockchain status
                if 'blockchain' in self.services:
                    blockchain = self.services['blockchain']['instance']
                    vps_balance = blockchain.get_wallet_balance(blockchain.vps_wallet)
                    
                    print(f"\n💰 Blockchain Status:")
                    print(f"   VPS GAT Balance: {vps_balance.gat_balance:.6f}")
                    print(f"   Exchange Rates: 1 DINO = {blockchain.exchange_rates['DINO_TO_GAT']} GAT")
                    print(f"                  1 CROC = {blockchain.exchange_rates['CROC_TO_GAT']} GAT")
                
                print(f"\n⏰ System Uptime: {monitor_count * 10} seconds")
                
            except Exception as e:
                print(f"❌ Error in health monitoring: {e}")
            
            monitor_count += 1
            await asyncio.sleep(10)  # Update every 10 seconds
    
    def setup_signal_handlers(self):
        """Setup graceful shutdown handlers"""
        def signal_handler(signum, frame):
            print(f"\n🛑 Received signal {signum}, shutting down...")
            self.running = False
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    async def shutdown_services(self):
        """Gracefully shutdown all services"""
        print("\n🛑 Shutting down services...")
        
        for service_name, service_info in self.services.items():
            try:
                if service_info['runner']:
                    await service_info['runner'].cleanup()
                print(f"   ✅ {service_name} shut down")
            except Exception as e:
                print(f"   ❌ Error shutting down {service_name}: {e}")
    
    async def run_complete_system(self):
        """Run the complete GaTorrent system"""
        self.running = True
        self.setup_signal_handlers()
        
        try:
            print("🚀 Starting Complete GaTorrent System")
            print("="*50)
            
            # Start all services
            egging_server = await self.start_egging_server()
            await asyncio.sleep(2)  # Let egging server fully initialize
            
            node_servers = await self.start_node_servers()
            await asyncio.sleep(2)  # Let node servers register
            
            blockchain = await self.start_blockchain_integration()
            
            print("\n✅ All services started successfully!")
            print("\n📍 Service Endpoints:")
            print(f"   Egging Server:  http://localhost:8080")
            print(f"   Primary Node:   http://localhost:8081")
            print(f"   Backup Node:    http://localhost:8082")
            print(f"   Health Checks:  /health on each endpoint")
            print(f"   Queue Status:   http://localhost:8080/queue_status")
            print(f"   VPS Metrics:    http://localhost:8081/vps_metrics")
            
            # Start parallel tasks
            tasks = [
                asyncio.create_task(self.simulate_client_activity(egging_server, node_servers)),
                asyncio.create_task(self.monitor_system_health())
            ]
            
            # Wait for completion or interruption
            await asyncio.gather(*tasks, return_exceptions=True)
            
        except KeyboardInterrupt:
            print("\n🛑 Received keyboard interrupt")
        except Exception as e:
            print(f"\n❌ System error: {e}")
        finally:
            self.running = False
            await self.shutdown_services()
            print("\n👋 GaTorrent system shutdown complete")


async def main():
    """Main function to run the complete system"""
    system = GaTorrentSystemManager()
    await system.run_complete_system()


if __name__ == "__main__":
    print("🐊 GaTorrent Complete System Launcher")
    print("=====================================")
    asyncio.run(main())