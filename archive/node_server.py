#!/usr/bin/env python3
"""
GaTorrent Node Server
Complete node server implementation for distributed network coordination
"""

import asyncio
import json
import time
import hashlib
import hmac
import random
import logging
import aiohttp
import socket
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from aiohttp import web, WSMsgType, ClientSession
import sqlite3
import psutil
from pathlib import Path

# Import DINO/CROC economics
from dino_croc_economics import DinoEconomicsEngine, TokenType, RedemptionKeyType

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class NodeInfo:
    """Node information and status"""
    node_id: str
    address: str
    port: int
    location: str
    maintainer_wallet: str
    uptime_percentage: float
    current_load: float
    max_connections: int
    active_connections: int
    total_earnings: float
    luck_bonus: float
    status: str  # 'active', 'maintenance', 'offline'


@dataclass
class ClientConnection:
    """Connected client information"""
    client_id: str
    connected_at: float
    last_heartbeat: float
    premium_tier: str
    total_contributed: float
    eggs_processed: int
    luck_bonus_applied: float


class NodeDatabase:
    """Database management for node server"""
    
    def __init__(self, db_path: str = "node_server.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Node information table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS node_info (
                node_id TEXT PRIMARY KEY,
                address TEXT,
                port INTEGER,
                location TEXT,
                maintainer_wallet TEXT,
                uptime_percentage REAL,
                max_connections INTEGER,
                total_earnings REAL DEFAULT 0.0,
                luck_bonus REAL,
                created_at INTEGER,
                last_updated INTEGER
            )
        """)
        
        # Connected clients table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS connected_clients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                connected_at INTEGER,
                disconnected_at INTEGER,
                last_heartbeat INTEGER,
                premium_tier TEXT,
                total_contributed REAL DEFAULT 0.0,
                eggs_processed INTEGER DEFAULT 0,
                luck_bonus_applied REAL,
                earnings_generated REAL DEFAULT 0.0,
                status TEXT DEFAULT 'active'
            )
        """)
        
        # Earnings distribution table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS earnings_distribution (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                earnings_amount REAL,
                distribution_type TEXT,
                transaction_hash TEXT,
                timestamp INTEGER,
                status TEXT DEFAULT 'pending'
            )
        """)
        
        # Network statistics table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS network_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp INTEGER,
                total_connections INTEGER,
                eggs_processed INTEGER,
                total_earnings REAL,
                network_load REAL,
                uptime_status TEXT
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("Node database initialized successfully")
    
    def save_node_info(self, node_info: NodeInfo):
        """Save node information"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO node_info 
            (node_id, address, port, location, maintainer_wallet, 
             uptime_percentage, max_connections, total_earnings, 
             luck_bonus, created_at, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            node_info.node_id,
            node_info.address,
            node_info.port,
            node_info.location,
            node_info.maintainer_wallet,
            node_info.uptime_percentage,
            node_info.max_connections,
            node_info.total_earnings,
            node_info.luck_bonus,
            int(time.time()),
            int(time.time())
        ))
        
        conn.commit()
        conn.close()
    
    def get_node_info(self, node_id: str) -> Optional[Dict]:
        """Get node information"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM node_info WHERE node_id = ?", (node_id,))
        result = cursor.fetchone()
        conn.close()
        
        return dict(result) if result else None
    
    def save_client_connection(self, client_conn: ClientConnection):
        """Save client connection information"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO connected_clients 
            (client_id, connected_at, last_heartbeat, premium_tier, 
             total_contributed, eggs_processed, luck_bonus_applied, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active')
        """, (
            client_conn.client_id,
            int(client_conn.connected_at),
            int(client_conn.last_heartbeat),
            client_conn.premium_tier,
            client_conn.total_contributed,
            client_conn.eggs_processed,
            client_conn.luck_bonus_applied
        ))
        
        conn.commit()
        conn.close()
    
    def update_client_stats(self, client_id: str, stats: Dict):
        """Update client statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE connected_clients 
            SET last_heartbeat = ?, total_contributed = ?, 
                eggs_processed = ?, earnings_generated = ?
            WHERE client_id = ? AND status = 'active'
        """, (
            int(time.time()),
            stats.get('total_contributed', 0.0),
            stats.get('eggs_processed', 0),
            stats.get('earnings_generated', 0.0),
            client_id
        ))
        
        conn.commit()
        conn.close()
    
    def disconnect_client(self, client_id: str):
        """Mark client as disconnected"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE connected_clients 
            SET status = 'disconnected', disconnected_at = ?
            WHERE client_id = ? AND status = 'active'
        """, (int(time.time()), client_id))
        
        conn.commit()
        conn.close()


class NodeServer:
    """Main node server class"""
    
    def __init__(self, node_config: Dict):
        self.node_config = node_config
        self.node_id = node_config['node_id']
        self.host = node_config.get('host', '0.0.0.0')
        self.port = node_config.get('port', 8080)
        self.location = node_config.get('location', 'Unknown')
        self.maintainer_wallet = node_config.get('maintainer_wallet', '')
        
        self.app = web.Application()
        self.db = NodeDatabase()
        
        # Initialize DINO/CROC economics engine
        self.economics_engine = DinoEconomicsEngine({})
        
        # Server state
        self.connected_clients = {}
        self.websocket_clients = {}
        self.egging_server_url = node_config.get('egging_server_url', 'http://localhost:8080')
        self.max_connections = node_config.get('max_connections', 100)
        self.luck_bonus = 0.10  # 10% luck bonus
        self.earnings_share = 0.01  # 1% earnings share
        
        # Performance monitoring
        self.start_time = time.time()
        self.total_earnings = 0.0
        self.eggs_processed_count = 0
        
        # Setup routes
        self.setup_routes()
        
        logger.info(f"Node server initialized: {self.node_id} on {self.host}:{self.port}")
    
    def setup_routes(self):
        """Setup HTTP routes"""
        self.app.router.add_post('/connect', self.handle_client_connection)
        self.app.router.add_post('/disconnect', self.handle_client_disconnection)
        self.app.router.add_post('/heartbeat', self.handle_heartbeat)
        self.app.router.add_post('/process_egg', self.handle_egg_processing)
        self.app.router.add_get('/node_status', self.get_node_status)
        self.app.router.add_get('/client_stats/{client_id}', self.get_client_stats)
        self.app.router.add_get('/earnings_report', self.get_earnings_report)
        self.app.router.add_post('/distribute_earnings', self.distribute_earnings)
        self.app.router.add_get('/ws', self.websocket_handler)
        
        # DINO/CROC economics endpoints
        self.app.router.add_get('/economics/{client_id}', self.get_client_economics)
        self.app.router.add_post('/redeem_key', self.redeem_key)
        self.app.router.add_post('/record_torrent_activity', self.record_torrent_activity)
        self.app.router.add_get('/generate_keys', self.generate_sample_keys)
        self.app.router.add_get('/vps_metrics', self.get_vps_metrics)
        
        # Health check endpoint
        self.app.router.add_get('/health', self.health_check)
    
    async def websocket_handler(self, request):
        """WebSocket handler for real-time client communication"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        client_id = request.query.get('client_id', f'client_{int(time.time())}')
        self.websocket_clients[client_id] = ws
        
        logger.info(f"WebSocket client connected: {client_id}")
        
        # Send initial node status
        await self.send_to_client(client_id, {
            'type': 'node_status',
            'node_id': self.node_id,
            'luck_bonus': self.luck_bonus,
            'server_time': time.time()
        })
        
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                try:
                    data = json.loads(msg.data)
                    await self.handle_websocket_message(client_id, data)
                except json.JSONDecodeError:
                    logger.error(f"Invalid JSON from {client_id}: {msg.data}")
            elif msg.type == WSMsgType.ERROR:
                logger.error(f'WebSocket error from {client_id}: {ws.exception()}')
        
        # Cleanup
        if client_id in self.websocket_clients:
            del self.websocket_clients[client_id]
        
        logger.info(f"WebSocket client disconnected: {client_id}")
        return ws
    
    async def handle_websocket_message(self, client_id: str, data: Dict):
        """Handle WebSocket messages from clients"""
        msg_type = data.get('type', '')
        
        if msg_type == 'ping':
            await self.send_to_client(client_id, {
                'type': 'pong',
                'timestamp': time.time(),
                'node_id': self.node_id
            })
        
        elif msg_type == 'get_node_stats':
            stats = await self.get_node_statistics()
            await self.send_to_client(client_id, {
                'type': 'node_stats',
                'data': stats
            })
        
        elif msg_type == 'subscribe_updates':
            # Client wants real-time updates
            await self.send_to_client(client_id, {
                'type': 'subscription_confirmed',
                'updates': ['egg_processing', 'earnings', 'node_status']
            })
    
    async def send_to_client(self, client_id: str, message: Dict):
        """Send message to specific WebSocket client"""
        if client_id in self.websocket_clients:
            try:
                await self.websocket_clients[client_id].send_str(json.dumps(message))
            except Exception as e:
                logger.error(f"Failed to send to {client_id}: {e}")
                if client_id in self.websocket_clients:
                    del self.websocket_clients[client_id]
    
    async def broadcast_to_all(self, message: Dict):
        """Broadcast message to all connected WebSocket clients"""
        if not self.websocket_clients:
            return
        
        dead_clients = []
        for client_id, ws in self.websocket_clients.items():
            try:
                await ws.send_str(json.dumps(message))
            except Exception:
                dead_clients.append(client_id)
        
        # Remove dead connections
        for client_id in dead_clients:
            del self.websocket_clients[client_id]
    
    def get_system_stats(self) -> Dict:
        """Get current system performance statistics"""
        # CPU and Memory usage
        cpu_percent = psutil.cpu_percent(interval=1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        
        # Network statistics
        network = psutil.net_io_counters()
        
        return {
            'cpu_usage': cpu_percent,
            'memory_usage': memory.percent,
            'memory_available': memory.available,
            'disk_usage': disk.percent,
            'network_bytes_sent': network.bytes_sent,
            'network_bytes_recv': network.bytes_recv,
            'active_connections': len(self.connected_clients),
            'uptime': time.time() - self.start_time
        }
    
    async def health_check(self, request):
        """Health check endpoint"""
        stats = self.get_system_stats()
        
        # Determine health status
        health_status = 'healthy'
        if stats['cpu_usage'] > 80:
            health_status = 'high_load'
        elif stats['memory_usage'] > 85:
            health_status = 'high_memory'
        elif len(self.connected_clients) >= self.max_connections:
            health_status = 'max_capacity'
        
        return web.json_response({
            'status': health_status,
            'node_id': self.node_id,
            'uptime': stats['uptime'],
            'active_connections': stats['active_connections'],
            'system_stats': stats
        })
    
    async def handle_client_connection(self, request):
        """Handle new client connection requests"""
        try:
            data = await request.json()
            client_id = data['client_id']
            premium_tier = data.get('premium_tier', 'free')
            
            # Check if we can accept more connections
            if len(self.connected_clients) >= self.max_connections:
                return web.json_response({
                    'status': 'rejected',
                    'reason': 'Node at maximum capacity'
                }, status=503)
            
            # Create client connection record
            client_conn = ClientConnection(
                client_id=client_id,
                connected_at=time.time(),
                last_heartbeat=time.time(),
                premium_tier=premium_tier,
                total_contributed=0.0,
                eggs_processed=0,
                luck_bonus_applied=self.luck_bonus
            )
            
            # Save to database and memory
            self.db.save_client_connection(client_conn)
            self.connected_clients[client_id] = client_conn
            
            # Register client with economics engine
            self.economics_engine.register_client(client_id, premium_tier)
            
            # Notify other clients
            await self.broadcast_to_all({
                'type': 'client_connected',
                'client_id': client_id,
                'total_connections': len(self.connected_clients)
            })
            
            logger.info(f"Client {client_id} connected to node {self.node_id}")
            
            return web.json_response({
                'status': 'connected',
                'node_id': self.node_id,
                'luck_bonus': self.luck_bonus,
                'connection_time': client_conn.connected_at
            })
        
        except Exception as e:
            logger.error(f"Error handling client connection: {e}")
            return web.json_response({'error': 'Connection failed'}, status=500)
    
    async def handle_client_disconnection(self, request):
        """Handle client disconnection requests"""
        try:
            data = await request.json()
            client_id = data['client_id']
            
            if client_id in self.connected_clients:
                # Update database
                self.db.disconnect_client(client_id)
                
                # Remove from memory
                del self.connected_clients[client_id]
                
                # Notify other clients
                await self.broadcast_to_all({
                    'type': 'client_disconnected',
                    'client_id': client_id,
                    'total_connections': len(self.connected_clients)
                })
                
                logger.info(f"Client {client_id} disconnected from node {self.node_id}")
                
                return web.json_response({'status': 'disconnected'})
            
            return web.json_response({'error': 'Client not found'}, status=404)
        
        except Exception as e:
            logger.error(f"Error handling client disconnection: {e}")
            return web.json_response({'error': 'Disconnection failed'}, status=500)
    
    async def handle_heartbeat(self, request):
        """Handle client heartbeat updates"""
        try:
            data = await request.json()
            client_id = data['client_id']
            
            if client_id in self.connected_clients:
                # Update heartbeat
                self.connected_clients[client_id].last_heartbeat = time.time()
                
                # Update database with any new stats
                if 'stats' in data:
                    self.db.update_client_stats(client_id, data['stats'])
                    
                    # Update memory stats
                    stats = data['stats']
                    client = self.connected_clients[client_id]
                    client.total_contributed += stats.get('bandwidth_contributed', 0.0)
                    client.eggs_processed += stats.get('eggs_processed', 0)
                    
                    # Update economics engine with bandwidth metrics
                    upload_rate = stats.get('upload_rate', 0.0)
                    download_rate = stats.get('download_rate', 0.0) 
                    bytes_uploaded = stats.get('bytes_uploaded', 0.0)
                    bytes_downloaded = stats.get('bytes_downloaded', 0.0)
                    
                    self.economics_engine.update_bandwidth_metrics(
                        client_id, upload_rate, download_rate, 
                        bytes_uploaded, bytes_downloaded
                    )
                    
                    # Award green eggs for node connection
                    if stats.get('connected_duration', 0) > 3600:  # 1 hour
                        self.economics_engine.award_green_eggs(client_id, 'node_connection')
                
                return web.json_response({
                    'status': 'acknowledged',
                    'server_time': time.time(),
                    'luck_bonus': self.luck_bonus
                })
            
            return web.json_response({'error': 'Client not connected'}, status=404)
        
        except Exception as e:
            logger.error(f"Error handling heartbeat: {e}")
            return web.json_response({'error': 'Heartbeat failed'}, status=500)
    
    async def handle_egg_processing(self, request):
        """Handle egg processing requests from clients"""
        try:
            data = await request.json()
            client_id = data['client_id']
            egg_data = data['egg_data']
            
            if client_id not in self.connected_clients:
                return web.json_response({'error': 'Client not connected'}, status=404)
            
            # Apply luck bonus to egg
            base_value = egg_data.get('base_value', 0.0)
            bonused_value = base_value * (1 + self.luck_bonus)
            
            # Calculate node earnings (1% of bonused value)
            node_earnings = bonused_value * self.earnings_share
            self.total_earnings += node_earnings
            
            # Update client stats
            client = self.connected_clients[client_id]
            client.eggs_processed += 1
            
            # Forward to egging server for final processing
            processed_result = await self.forward_to_egging_server({
                **egg_data,
                'node_bonus': self.luck_bonus,
                'node_id': self.node_id,
                'processed_by_node': True
            })
            
            # Broadcast egg processing event
            await self.broadcast_to_all({
                'type': 'egg_processed',
                'client_id': client_id,
                'base_value': base_value,
                'bonused_value': bonused_value,
                'node_earnings': node_earnings
            })
            
            self.eggs_processed_count += 1
            logger.info(f"Processed egg for client {client_id}, earned {node_earnings:.6f}")
            
            return web.json_response({
                'status': 'processed',
                'base_value': base_value,
                'bonused_value': bonused_value,
                'luck_bonus': self.luck_bonus,
                'node_earnings': node_earnings,
                'server_result': processed_result
            })
        
        except Exception as e:
            logger.error(f"Error processing egg: {e}")
            return web.json_response({'error': 'Processing failed'}, status=500)
    
    async def forward_to_egging_server(self, egg_data: Dict) -> Optional[Dict]:
        """Forward processed egg to main egging server"""
        try:
            # Register node with egging server if not already registered
            if not hasattr(self, 'registered_with_egging_server'):
                await self.register_with_egging_server()
            
            # Submit egg with node processing information
            egg_submission = {
                **egg_data,
                'processed_by_node': True,
                'node_bonus': self.luck_bonus,
                'premium_tier': 'premium_2' if egg_data.get('premium_client') else 'free'
            }
            
            async with ClientSession() as session:
                async with session.post(
                    f"{self.egging_server_url}/submit_egg",
                    json=egg_submission,
                    timeout=aiohttp.ClientTimeout(total=10)
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        logger.info(f"Egg successfully submitted to egging server: {result.get('egg_id')}")
                        return result
                    else:
                        logger.error(f"Egging server returned {response.status}")
                        return None
        except Exception as e:
            logger.error(f"Failed to forward to egging server: {e}")
            return None
    
    async def register_with_egging_server(self):
        """Register this node with the egging server"""
        try:
            registration_data = {
                'node_id': self.node_id,
                'address': f"{self.host}:{self.port}",
                'location': self.location,
                'load': len(self.connected_clients)
            }
            
            async with ClientSession() as session:
                async with session.post(
                    f"{self.egging_server_url}/register_node",
                    json=registration_data,
                    timeout=aiohttp.ClientTimeout(total=5)
                ) as response:
                    if response.status == 200:
                        self.registered_with_egging_server = True
                        logger.info(f"Successfully registered with egging server")
                    else:
                        logger.error(f"Failed to register with egging server: {response.status}")
        except Exception as e:
            logger.error(f"Error registering with egging server: {e}")
    
    async def send_heartbeat_to_egging_server(self):
        """Send heartbeat to egging server"""
        try:
            if hasattr(self, 'registered_with_egging_server'):
                heartbeat_data = {
                    'node_id': self.node_id,
                    'load': len(self.connected_clients),
                    'eggs_processed': self.eggs_processed_count,
                    'status': 'active'
                }
                
                async with ClientSession() as session:
                    async with session.post(
                        f"{self.egging_server_url}/node_heartbeat",
                        json=heartbeat_data,
                        timeout=aiohttp.ClientTimeout(total=5)
                    ) as response:
                        if response.status != 200:
                            logger.warning(f"Egging server heartbeat failed: {response.status}")
        except Exception as e:
            logger.error(f"Error sending heartbeat to egging server: {e}")
    
    async def get_node_status(self, request):
        """Get comprehensive node status"""
        stats = await self.get_node_statistics()
        return web.json_response(stats)
    
    async def get_node_statistics(self) -> Dict:
        """Get comprehensive node statistics"""
        system_stats = self.get_system_stats()
        
        # Calculate uptime percentage (simplified)
        uptime_hours = system_stats['uptime'] / 3600
        uptime_percentage = min(99.9, 95 + (uptime_hours / 100))  # Simulated uptime
        
        # Get client statistics
        total_contributed = sum(client.total_contributed for client in self.connected_clients.values())
        total_eggs = sum(client.eggs_processed for client in self.connected_clients.values())
        
        return {
            'node_info': {
                'node_id': self.node_id,
                'address': f"{self.host}:{self.port}",
                'location': self.location,
                'maintainer_wallet': self.maintainer_wallet,
                'uptime_percentage': uptime_percentage,
                'status': 'active'
            },
            'performance': {
                'cpu_usage': system_stats['cpu_usage'],
                'memory_usage': system_stats['memory_usage'],
                'disk_usage': system_stats['disk_usage'],
                'network_load': 'low' if system_stats['cpu_usage'] < 50 else 'medium' if system_stats['cpu_usage'] < 80 else 'high'
            },
            'connections': {
                'active_connections': len(self.connected_clients),
                'max_connections': self.max_connections,
                'websocket_clients': len(self.websocket_clients)
            },
            'economics': {
                'total_earnings': self.total_earnings,
                'eggs_processed': self.eggs_processed_count,
                'luck_bonus': self.luck_bonus,
                'earnings_share': self.earnings_share
            },
            'statistics': {
                'uptime_seconds': system_stats['uptime'],
                'total_bandwidth_contributed': total_contributed,
                'total_eggs_processed': total_eggs,
                'average_eggs_per_client': total_eggs / max(len(self.connected_clients), 1)
            }
        }
    
    async def get_client_stats(self, request):
        """Get statistics for a specific client"""
        client_id = request.match_info['client_id']
        
        if client_id not in self.connected_clients:
            return web.json_response({'error': 'Client not found'}, status=404)
        
        client = self.connected_clients[client_id]
        connection_duration = time.time() - client.connected_at
        
        return web.json_response({
            'client_id': client_id,
            'connected_at': client.connected_at,
            'connection_duration': connection_duration,
            'last_heartbeat': client.last_heartbeat,
            'premium_tier': client.premium_tier,
            'total_contributed': client.total_contributed,
            'eggs_processed': client.eggs_processed,
            'luck_bonus_applied': client.luck_bonus_applied,
            'earnings_generated': client.eggs_processed * self.earnings_share * 10  # Estimated
        })
    
    async def get_earnings_report(self, request):
        """Get detailed earnings report"""
        # Get earnings data from database
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get earnings distribution history
        cursor.execute("""
            SELECT * FROM earnings_distribution 
            ORDER BY timestamp DESC 
            LIMIT 50
        """)
        earnings_history = [dict(row) for row in cursor.fetchall()]
        
        # Get client earnings summary
        cursor.execute("""
            SELECT client_id, SUM(earnings_generated) as total_earnings, 
                   COUNT(*) as transactions
            FROM connected_clients 
            WHERE status = 'active'
            GROUP BY client_id
        """)
        client_earnings = [dict(row) for row in cursor.fetchall()]
        
        conn.close()
        
        return web.json_response({
            'total_node_earnings': self.total_earnings,
            'eggs_processed': self.eggs_processed_count,
            'earnings_per_egg': self.total_earnings / max(self.eggs_processed_count, 1),
            'earnings_history': earnings_history,
            'client_earnings': client_earnings,
            'maintainer_wallet': self.maintainer_wallet
        })
    
    async def distribute_earnings(self, request):
        """Distribute earnings to maintainer wallet (simulated)"""
        try:
            data = await request.json()
            amount = data.get('amount', self.total_earnings)
            
            if amount <= 0 or amount > self.total_earnings:
                return web.json_response({'error': 'Invalid amount'}, status=400)
            
            # Simulate earnings distribution
            transaction_hash = hashlib.sha256(
                f"{self.node_id}_{amount}_{time.time()}".encode()
            ).hexdigest()
            
            # Record distribution
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO earnings_distribution 
                (client_id, earnings_amount, distribution_type, transaction_hash, timestamp, status)
                VALUES (?, ?, 'node_maintainer', ?, ?, 'completed')
            """, (self.maintainer_wallet, amount, transaction_hash, int(time.time())))
            
            conn.commit()
            conn.close()
            
            # Update total earnings
            self.total_earnings -= amount
            
            logger.info(f"Distributed {amount} earnings to {self.maintainer_wallet}")
            
            return web.json_response({
                'status': 'success',
                'amount_distributed': amount,
                'transaction_hash': transaction_hash,
                'remaining_earnings': self.total_earnings
            })
        
        except Exception as e:
            logger.error(f"Error distributing earnings: {e}")
            return web.json_response({'error': 'Distribution failed'}, status=500)
    
    async def cleanup_inactive_clients(self):
        """Remove inactive clients (heartbeat timeout)"""
        current_time = time.time()
        timeout = 300  # 5 minutes timeout
        
        inactive_clients = []
        for client_id, client in self.connected_clients.items():
            if current_time - client.last_heartbeat > timeout:
                inactive_clients.append(client_id)
        
        for client_id in inactive_clients:
            logger.info(f"Removing inactive client: {client_id}")
            self.db.disconnect_client(client_id)
            del self.connected_clients[client_id]
            
            # Notify remaining clients
            await self.broadcast_to_all({
                'type': 'client_timeout',
                'client_id': client_id,
                'total_connections': len(self.connected_clients)
            })
    
    async def periodic_tasks(self):
        """Run periodic maintenance tasks"""
        heartbeat_counter = 0
        while True:
            try:
                # Cleanup inactive clients
                await self.cleanup_inactive_clients()
                
                # Update node statistics
                stats = await self.get_node_statistics()
                
                # Save network statistics
                conn = sqlite3.connect(self.db.db_path)
                cursor = conn.cursor()
                
                cursor.execute("""
                    INSERT INTO network_stats 
                    (timestamp, total_connections, eggs_processed, total_earnings, 
                     network_load, uptime_status)
                    VALUES (?, ?, ?, ?, ?, 'active')
                """, (
                    int(time.time()),
                    len(self.connected_clients),
                    self.eggs_processed_count,
                    self.total_earnings,
                    stats['performance']['cpu_usage']
                ))
                
                conn.commit()
                conn.close()
                
                # Send heartbeat to egging server every 5 minutes
                heartbeat_counter += 1
                if heartbeat_counter >= 5:  # 5 * 60 seconds = 5 minutes
                    await self.send_heartbeat_to_egging_server()
                    heartbeat_counter = 0
                
                # Broadcast status update
                await self.broadcast_to_all({
                    'type': 'node_status_update',
                    'stats': stats
                })
                
                # Sleep for 1 minute
                await asyncio.sleep(60)
                
            except Exception as e:
                logger.error(f"Error in periodic tasks: {e}")
                await asyncio.sleep(60)
    
    async def get_client_economics(self, request):
        """Get client economics summary"""
        client_id = request.match_info['client_id']
        
        try:
            summary = self.economics_engine.get_client_economics_summary(client_id)
            return web.json_response(summary)
        except Exception as e:
            logger.error(f"Error getting client economics: {e}")
            return web.json_response({'error': 'Failed to get economics data'}, status=500)
    
    async def redeem_key(self, request):
        """Redeem DINO/CROC key"""
        try:
            data = await request.json()
            client_id = data['client_id']
            key_code = data['key_code']
            
            result = self.economics_engine.redeem_key(client_id, key_code)
            return web.json_response(result)
        except Exception as e:
            logger.error(f"Error redeeming key: {e}")
            return web.json_response({'error': 'Key redemption failed'}, status=500)
    
    async def record_torrent_activity(self, request):
        """Record torrent activity for DINO/CROC rewards"""
        try:
            data = await request.json()
            
            result = self.economics_engine.record_torrent_activity(
                client_id=data['client_id'],
                torrent_hash=data['torrent_hash'],
                torrent_name=data['torrent_name'],
                activity_type=data['activity_type'],
                bytes_transferred=data['bytes_transferred'],
                duration=data.get('duration', 0.0),
                peers_connected=data.get('peers_connected', 1)
            )
            
            return web.json_response(result)
        except Exception as e:
            logger.error(f"Error recording torrent activity: {e}")
            return web.json_response({'error': 'Failed to record activity'}, status=500)
    
    async def generate_sample_keys(self, request):
        """Generate sample redemption keys (admin function)"""
        try:
            # Generate DINO keys
            dino_keys = []
            for amount in [100, 50, 25, 10]:
                key = self.economics_engine.generate_redemption_key(
                    RedemptionKeyType.DINO_REDEEM,
                    TokenType.DINO,
                    amount,
                    expiry_hours=48
                )
                dino_keys.append(key.key_code)
            
            # Generate CROC keys
            croc_keys = []
            for amount in [50, 25, 10, 5]:
                key = self.economics_engine.generate_redemption_key(
                    RedemptionKeyType.CROC_REDEEM,
                    TokenType.CROC,
                    amount,
                    expiry_hours=72
                )
                croc_keys.append(key.key_code)
            
            return web.json_response({
                'dino_keys': dino_keys,
                'croc_keys': croc_keys,
                'total_generated': len(dino_keys) + len(croc_keys)
            })
        except Exception as e:
            logger.error(f"Error generating keys: {e}")
            return web.json_response({'error': 'Key generation failed'}, status=500)
    
    async def get_vps_metrics(self, request):
        """Get VPS server metrics with burnage power"""
        try:
            metrics = self.economics_engine.get_vps_server_metrics()
            return web.json_response(metrics)
        except Exception as e:
            logger.error(f"Error getting VPS metrics: {e}")
            return web.json_response({'error': 'Failed to get VPS metrics'}, status=500)
    
    async def start_server(self):
        """Start the node server"""
        # Save initial node info
        node_info = NodeInfo(
            node_id=self.node_id,
            address=self.host,
            port=self.port,
            location=self.location,
            maintainer_wallet=self.maintainer_wallet,
            uptime_percentage=99.0,
            current_load=0.0,
            max_connections=self.max_connections,
            active_connections=0,
            total_earnings=0.0,
            luck_bonus=self.luck_bonus,
            status='active'
        )
        self.db.save_node_info(node_info)
        
        # Start HTTP server
        runner = web.AppRunner(self.app)
        await runner.setup()
        
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        
        logger.info(f"Node server started: {self.node_id}")
        logger.info(f"HTTP endpoint: http://{self.host}:{self.port}")
        logger.info(f"WebSocket endpoint: ws://{self.host}:{self.port}/ws")
        logger.info(f"Health check: http://{self.host}:{self.port}/health")
        
        # Start periodic tasks
        asyncio.create_task(self.periodic_tasks())
        
        return runner


async def main():
    """Main function to run a node server"""
    # Example node configuration
    node_config = {
        'node_id': 'node1.gatorrent.network',
        'host': '0.0.0.0',
        'port': 8080,
        'location': 'US-East',
        'maintainer_wallet': '0x123456789abcdef123456789abcdef123456789a',
        'egging_server_url': 'http://localhost:8080',
        'max_connections': 100
    }
    
    server = NodeServer(node_config)
    runner = await server.start_server()
    
    try:
        # Keep server running
        while True:
            await asyncio.sleep(3600)  # Sleep for 1 hour
    except KeyboardInterrupt:
        logger.info("Shutting down node server...")
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
