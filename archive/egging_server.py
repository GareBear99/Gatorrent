#!/usr/bin/env python3
"""
GaTorrent Egging Server
Complete server-side egging system with validation, rewards, and Green Eggs governance
"""

import asyncio
import json
import time
import hashlib
import hmac
import random
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
import aiohttp
from aiohttp import web, WSMsgType
import aiofiles
import sqlite3
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class EggSubmission:
    """Represents an egg submission from client"""
    client_id: str
    egg_id: str
    bandwidth_contributed: float
    seeding_time: int
    torrent_hash: str
    timestamp: float
    premium_tier: str
    connected_nodes: List[str]
    signature: str


@dataclass
class ProcessedEgg:
    """Represents a processed egg with rewards"""
    egg_id: str
    client_id: str
    base_reward: float
    luck_bonus: float
    premium_bonus: float
    node_bonus: float
    final_reward: float
    creature_type: str  # 'croc', 'dino', or 'green_egg'
    is_green_egg: bool
    green_eggs_amount: float
    staking_bonus: float
    timestamp: float
    validation_status: str


class EggingDatabase:
    """Database management for egging server"""
    
    def __init__(self, db_path: str = "egging_server.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Clients table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clients (
                client_id TEXT PRIMARY KEY,
                wallet_address TEXT,
                premium_tier TEXT DEFAULT 'free',
                total_bandwidth INTEGER DEFAULT 0,
                total_eggs_processed INTEGER DEFAULT 0,
                total_rewards REAL DEFAULT 0.0,
                green_eggs_balance REAL DEFAULT 0.0,
                staked_green_eggs REAL DEFAULT 0.0,
                last_seen INTEGER,
                created_at INTEGER
            )
        """)
        
        # Egg submissions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS egg_submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                egg_id TEXT UNIQUE,
                bandwidth_contributed REAL,
                seeding_time INTEGER,
                torrent_hash TEXT,
                premium_tier TEXT,
                connected_nodes TEXT,
                submitted_at INTEGER,
                processed_at INTEGER,
                validation_status TEXT,
                FOREIGN KEY (client_id) REFERENCES clients (client_id)
            )
        """)
        
        # Processed eggs table  
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS processed_eggs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                egg_id TEXT UNIQUE,
                client_id TEXT,
                base_reward REAL,
                luck_bonus REAL,
                premium_bonus REAL,
                node_bonus REAL,
                final_reward REAL,
                creature_type TEXT,
                is_green_egg INTEGER,
                green_eggs_amount REAL,
                staking_bonus REAL,
                processed_at INTEGER,
                FOREIGN KEY (client_id) REFERENCES clients (client_id)
            )
        """)
        
        # Node connections table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS node_connections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                node_address TEXT,
                connected_at INTEGER,
                disconnected_at INTEGER,
                luck_bonus REAL,
                total_earnings REAL DEFAULT 0.0,
                status TEXT DEFAULT 'active',
                FOREIGN KEY (client_id) REFERENCES clients (client_id)
            )
        """)
        
        # Green Eggs staking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS green_eggs_staking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                action_type TEXT,
                amount REAL,
                staked_balance REAL,
                rewards_earned REAL,
                apy_rate REAL,
                dino_bonus REAL,
                timestamp INTEGER,
                FOREIGN KEY (client_id) REFERENCES clients (client_id)
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("Database initialized successfully")
    
    def get_client(self, client_id: str) -> Optional[Dict]:
        """Get client information"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM clients WHERE client_id = ?", (client_id,))
        result = cursor.fetchone()
        conn.close()
        
        return dict(result) if result else None
    
    def upsert_client(self, client_data: Dict):
        """Insert or update client information"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO clients 
            (client_id, wallet_address, premium_tier, total_bandwidth, 
             total_eggs_processed, total_rewards, green_eggs_balance, 
             staked_green_eggs, last_seen, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            client_data['client_id'],
            client_data.get('wallet_address', ''),
            client_data.get('premium_tier', 'free'),
            client_data.get('total_bandwidth', 0),
            client_data.get('total_eggs_processed', 0),
            client_data.get('total_rewards', 0.0),
            client_data.get('green_eggs_balance', 0.0),
            client_data.get('staked_green_eggs', 0.0),
            int(time.time()),
            client_data.get('created_at', int(time.time()))
        ))
        
        conn.commit()
        conn.close()
    
    def save_egg_submission(self, submission: EggSubmission):
        """Save egg submission to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO egg_submissions 
            (client_id, egg_id, bandwidth_contributed, seeding_time, 
             torrent_hash, premium_tier, connected_nodes, submitted_at, validation_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (
            submission.client_id,
            submission.egg_id,
            submission.bandwidth_contributed,
            submission.seeding_time,
            submission.torrent_hash,
            submission.premium_tier,
            json.dumps(submission.connected_nodes),
            int(submission.timestamp)
        ))
        
        conn.commit()
        conn.close()
    
    def save_processed_egg(self, processed: ProcessedEgg):
        """Save processed egg results"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO processed_eggs 
            (egg_id, client_id, base_reward, luck_bonus, premium_bonus, 
             node_bonus, final_reward, creature_type, is_green_egg, 
             green_eggs_amount, staking_bonus, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            processed.egg_id,
            processed.client_id,
            processed.base_reward,
            processed.luck_bonus,
            processed.premium_bonus,
            processed.node_bonus,
            processed.final_reward,
            processed.creature_type,
            1 if processed.is_green_egg else 0,
            processed.green_eggs_amount,
            processed.staking_bonus,
            int(processed.timestamp)
        ))
        
        # Update egg submission status
        cursor.execute("""
            UPDATE egg_submissions 
            SET processed_at = ?, validation_status = ?
            WHERE egg_id = ?
        """, (int(processed.timestamp), processed.validation_status, processed.egg_id))
        
        conn.commit()
        conn.close()


class EggingServer:
    """Main egging server class"""
    
    def __init__(self, host: str = "0.0.0.0", port: int = 8080):
        self.host = host
        self.port = port
        self.app = web.Application()
        self.db = EggingDatabase()
        self.websocket_clients = {}
        self.node_network = {}
        
        # Server configuration
        self.server_secret = "gatorrent_egging_secret_key_2023"
        self.green_egg_base_chance = 0.05  # 5%
        self.premium_green_egg_bonus = 0.05  # Additional 5% for premium
        self.base_luck_bonus = 0.10  # 10% per connected node
        self.node_earnings_share = 0.01  # 1% to node maintainers
        
        # Setup routes
        self.setup_routes()
        
        logger.info(f"Egging server initialized on {host}:{port}")
    
    def setup_routes(self):
        """Setup HTTP routes"""
        self.app.router.add_post('/submit_egg', self.submit_egg)
        self.app.router.add_post('/validate_premium', self.validate_premium)
        self.app.router.add_get('/node_status', self.get_node_status)
        self.app.router.add_post('/connect_node', self.connect_node)
        self.app.router.add_post('/disconnect_node', self.disconnect_node)
        self.app.router.add_post('/stake_green_eggs', self.stake_green_eggs)
        self.app.router.add_post('/claim_rewards', self.claim_staking_rewards)
        self.app.router.add_get('/client_stats/{client_id}', self.get_client_stats)
        self.app.router.add_get('/server_stats', self.get_server_stats)
        self.app.router.add_get('/ws', self.websocket_handler)
        
        # Static files for admin interface
        self.app.router.add_static('/', path='static', name='static')
    
    async def websocket_handler(self, request):
        """WebSocket handler for real-time updates"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        client_id = request.query.get('client_id', f'client_{int(time.time())}')
        self.websocket_clients[client_id] = ws
        
        logger.info(f"WebSocket client connected: {client_id}")
        
        # Send initial status
        await self.send_to_client(client_id, {
            'type': 'connected',
            'server_time': time.time(),
            'message': 'Connected to GaTorrent Egging Server'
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
        
        # Cleanup on disconnect
        if client_id in self.websocket_clients:
            del self.websocket_clients[client_id]
        
        logger.info(f"WebSocket client disconnected: {client_id}")
        return ws
    
    async def handle_websocket_message(self, client_id: str, data: Dict):
        """Handle incoming WebSocket messages"""
        msg_type = data.get('type', '')
        
        if msg_type == 'ping':
            await self.send_to_client(client_id, {'type': 'pong', 'timestamp': time.time()})
        
        elif msg_type == 'get_status':
            stats = await self.get_client_statistics(client_id)
            await self.send_to_client(client_id, {'type': 'status_update', 'data': stats})
        
        elif msg_type == 'subscribe_updates':
            # Client wants real-time updates
            await self.send_to_client(client_id, {
                'type': 'subscription_confirmed',
                'updates': ['egg_processing', 'rewards', 'node_connections', 'green_eggs']
            })
    
    async def send_to_client(self, client_id: str, message: Dict):
        """Send message to specific WebSocket client"""
        if client_id in self.websocket_clients:
            try:
                await self.websocket_clients[client_id].send_str(json.dumps(message))
            except Exception as e:
                logger.error(f"Failed to send to {client_id}: {e}")
                # Remove dead connection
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
    
    def validate_signature(self, data: Dict, signature: str) -> bool:
        """Validate request signature"""
        # Create signature from data
        message = json.dumps(data, sort_keys=True).encode()
        expected_sig = hmac.new(
            self.server_secret.encode(),
            message,
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(signature, expected_sig)
    
    def calculate_egg_rewards(self, submission: EggSubmission) -> ProcessedEgg:
        """Calculate rewards for an egg submission"""
        # Base reward calculation
        base_reward = min(submission.bandwidth_contributed * 0.1, 100.0)  # Cap at 100
        base_reward += min(submission.seeding_time * 0.01, 50.0)  # Seeding bonus
        
        # Node luck bonus
        luck_bonus = len(submission.connected_nodes) * self.base_luck_bonus
        
        # Premium bonus
        premium_bonus = 0.0
        if submission.premium_tier == 'basic':
            premium_bonus = 0.20  # 20% bonus
        elif submission.premium_tier == 'premium':
            premium_bonus = 0.25  # 25% bonus
        elif submission.premium_tier == 'lifetime':
            premium_bonus = 0.05  # 5% permanent bonus
        
        # Node maintainer share
        node_bonus = (base_reward + (base_reward * luck_bonus)) * self.node_earnings_share
        
        # Calculate final reward
        final_reward = base_reward * (1 + luck_bonus + premium_bonus)
        
        # Determine if it's a Green Egg
        green_egg_chance = self.green_egg_base_chance
        if submission.premium_tier == 'premium':  # $2 tier gets bonus
            green_egg_chance += self.premium_green_egg_bonus
        
        is_green_egg = random.random() < green_egg_chance
        green_eggs_amount = 0.0
        staking_bonus = 0.0
        creature_type = 'croc'  # Default
        
        if is_green_egg:
            green_eggs_amount = final_reward * 0.1  # 10% of final value
            creature_type = 'green_egg'
            
            # Calculate staking bonus (would normally get DINO balance from client data)
            client = self.db.get_client(submission.client_id)
            if client:
                staked_green_eggs = client.get('staked_green_eggs', 0.0)
                # Simple staking calculation (5% APY + 3% DINO bonus)
                daily_rate = (0.05 + 0.03) / 365  # Combined APY as daily rate
                staking_bonus = staked_green_eggs * daily_rate
        else:
            # Regular egg - determine creature type based on value
            if final_reward >= 50.0:
                creature_type = 'dino'
            else:
                creature_type = 'croc'
        
        return ProcessedEgg(
            egg_id=submission.egg_id,
            client_id=submission.client_id,
            base_reward=base_reward,
            luck_bonus=luck_bonus,
            premium_bonus=premium_bonus,
            node_bonus=node_bonus,
            final_reward=final_reward,
            creature_type=creature_type,
            is_green_egg=is_green_egg,
            green_eggs_amount=green_eggs_amount,
            staking_bonus=staking_bonus,
            timestamp=time.time(),
            validation_status='validated'
        )
    
    async def submit_egg(self, request):
        """Handle egg submission from clients"""
        try:
            data = await request.json()
            
            # Create egg submission object
            submission = EggSubmission(
                client_id=data['client_id'],
                egg_id=data['egg_id'],
                bandwidth_contributed=data['bandwidth_contributed'],
                seeding_time=data['seeding_time'],
                torrent_hash=data['torrent_hash'],
                timestamp=data['timestamp'],
                premium_tier=data.get('premium_tier', 'free'),
                connected_nodes=data.get('connected_nodes', []),
                signature=data['signature']
            )
            
            # Validate signature (in production)
            # if not self.validate_signature(data, submission.signature):
            #     return web.json_response({'error': 'Invalid signature'}, status=403)
            
            # Save submission
            self.db.save_egg_submission(submission)
            
            # Process the egg
            processed_egg = self.calculate_egg_rewards(submission)
            
            # Save processed results
            self.db.save_processed_egg(processed_egg)
            
            # Update client statistics
            client = self.db.get_client(submission.client_id) or {}
            client.update({
                'client_id': submission.client_id,
                'premium_tier': submission.premium_tier,
                'total_eggs_processed': client.get('total_eggs_processed', 0) + 1,
                'total_rewards': client.get('total_rewards', 0.0) + processed_egg.final_reward
            })
            
            if processed_egg.is_green_egg:
                client['green_eggs_balance'] = client.get('green_eggs_balance', 0.0) + processed_egg.green_eggs_amount
            
            self.db.upsert_client(client)
            
            # Send real-time update to client
            await self.send_to_client(submission.client_id, {
                'type': 'egg_processed',
                'data': asdict(processed_egg)
            })
            
            # Broadcast Green Egg events
            if processed_egg.is_green_egg:
                await self.broadcast_to_all({
                    'type': 'green_egg_processed',
                    'client_id': submission.client_id,
                    'amount': processed_egg.green_eggs_amount,
                    'timestamp': processed_egg.timestamp
                })
            
            logger.info(f"Processed egg {submission.egg_id} for client {submission.client_id}")
            
            return web.json_response({
                'status': 'success',
                'egg_id': processed_egg.egg_id,
                'final_reward': processed_egg.final_reward,
                'creature_type': processed_egg.creature_type,
                'is_green_egg': processed_egg.is_green_egg,
                'green_eggs_amount': processed_egg.green_eggs_amount,
                'staking_bonus': processed_egg.staking_bonus
            })
        
        except Exception as e:
            logger.error(f"Error processing egg submission: {e}")
            return web.json_response({'error': 'Processing failed'}, status=500)
    
    async def validate_premium(self, request):
        """Validate premium subscription status"""
        try:
            data = await request.json()
            client_id = data['client_id']
            premium_tier = data.get('premium_tier', 'free')
            validation_key = data.get('validation_key', '')
            
            # In production, this would validate against payment processor
            is_valid = True  # Demo: always valid
            
            # Update client premium status
            client = self.db.get_client(client_id) or {}
            client.update({
                'client_id': client_id,
                'premium_tier': premium_tier
            })
            self.db.upsert_client(client)
            
            return web.json_response({
                'status': 'success',
                'premium_valid': is_valid,
                'tier': premium_tier,
                'green_egg_bonus': 0.05 if premium_tier == 'premium' else 0.0
            })
        
        except Exception as e:
            logger.error(f"Error validating premium: {e}")
            return web.json_response({'error': 'Validation failed'}, status=500)
    
    async def connect_node(self, request):
        """Handle node connection requests"""
        try:
            data = await request.json()
            client_id = data['client_id']
            node_address = data['node_address']
            
            # Record node connection
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO node_connections 
                (client_id, node_address, connected_at, luck_bonus, status)
                VALUES (?, ?, ?, ?, 'active')
            """, (client_id, node_address, int(time.time()), self.base_luck_bonus))
            
            conn.commit()
            conn.close()
            
            # Send real-time update
            await self.send_to_client(client_id, {
                'type': 'node_connected',
                'node_address': node_address,
                'luck_bonus': self.base_luck_bonus
            })
            
            return web.json_response({
                'status': 'success',
                'node_address': node_address,
                'luck_bonus': self.base_luck_bonus
            })
        
        except Exception as e:
            logger.error(f"Error connecting node: {e}")
            return web.json_response({'error': 'Connection failed'}, status=500)
    
    async def disconnect_node(self, request):
        """Handle node disconnection requests"""
        try:
            data = await request.json()
            client_id = data['client_id']

            # Mark the client's node connections inactive
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                UPDATE node_connections
                SET status = 'inactive'
                WHERE client_id = ? AND status = 'active'
            """, (client_id,))

            conn.commit()
            conn.close()

            # Send real-time update
            await self.send_to_client(client_id, {
                'type': 'node_disconnected',
                'client_id': client_id
            })

            return web.json_response({
                'status': 'success',
                'client_id': client_id
            })

        except Exception as e:
            logger.error(f"Error disconnecting node: {e}")
            return web.json_response({'error': 'Disconnection failed'}, status=500)

    async def get_client_stats(self, request):
        """Get client statistics"""
        client_id = request.match_info['client_id']
        stats = await self.get_client_statistics(client_id)
        return web.json_response(stats)
    
    async def get_client_statistics(self, client_id: str) -> Dict:
        """Get comprehensive client statistics"""
        client = self.db.get_client(client_id)
        if not client:
            return {'error': 'Client not found'}
        
        # Get recent processed eggs
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM processed_eggs 
            WHERE client_id = ? 
            ORDER BY processed_at DESC 
            LIMIT 10
        """, (client_id,))
        recent_eggs = [dict(row) for row in cursor.fetchall()]
        
        # Get active node connections
        cursor.execute("""
            SELECT * FROM node_connections 
            WHERE client_id = ? AND status = 'active'
        """, (client_id,))
        active_nodes = [dict(row) for row in cursor.fetchall()]
        
        conn.close()
        
        return {
            'client_info': client,
            'recent_eggs': recent_eggs,
            'active_nodes': active_nodes,
            'total_luck_bonus': len(active_nodes) * self.base_luck_bonus,
            'green_egg_chance': self.green_egg_base_chance + 
                (self.premium_green_egg_bonus if client.get('premium_tier') == 'premium' else 0)
        }
    
    async def get_server_stats(self, request):
        """Get overall server statistics"""
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Total clients
        cursor.execute("SELECT COUNT(*) as total_clients FROM clients")
        total_clients = cursor.fetchone()['total_clients']
        
        # Total eggs processed
        cursor.execute("SELECT COUNT(*) as total_eggs FROM processed_eggs")
        total_eggs = cursor.fetchone()['total_eggs']
        
        # Total rewards distributed
        cursor.execute("SELECT SUM(final_reward) as total_rewards FROM processed_eggs")
        total_rewards = cursor.fetchone()['total_rewards'] or 0.0
        
        # Green Eggs statistics
        cursor.execute("""
            SELECT COUNT(*) as green_eggs_count, SUM(green_eggs_amount) as total_green_eggs
            FROM processed_eggs WHERE is_green_egg = 1
        """)
        green_stats = cursor.fetchone()
        
        # Active connections
        cursor.execute("""
            SELECT COUNT(*) as active_connections
            FROM node_connections WHERE status = 'active'
        """)
        active_connections = cursor.fetchone()['active_connections']
        
        conn.close()
        
        return web.json_response({
            'total_clients': total_clients,
            'total_eggs_processed': total_eggs,
            'total_rewards_distributed': total_rewards,
            'green_eggs_processed': green_stats['green_eggs_count'] or 0,
            'total_green_eggs_issued': green_stats['total_green_eggs'] or 0.0,
            'active_node_connections': active_connections,
            'server_uptime': time.time() - self.start_time if hasattr(self, 'start_time') else 0,
            'connected_websocket_clients': len(self.websocket_clients)
        })
    
    async def stake_green_eggs(self, request):
        """Handle Green Eggs staking requests"""
        try:
            data = await request.json()
            client_id = data['client_id']
            amount = float(data['amount'])
            action = data.get('action', 'stake')  # 'stake' or 'unstake'
            
            client = self.db.get_client(client_id)
            if not client:
                return web.json_response({'error': 'Client not found'}, status=404)
            
            green_eggs_balance = client.get('green_eggs_balance', 0.0)
            staked_balance = client.get('staked_green_eggs', 0.0)
            
            if action == 'stake':
                if amount > green_eggs_balance:
                    return web.json_response({'error': 'Insufficient balance'}, status=400)
                
                # Update balances
                client['green_eggs_balance'] = green_eggs_balance - amount
                client['staked_green_eggs'] = staked_balance + amount
                
            elif action == 'unstake':
                if amount > staked_balance:
                    return web.json_response({'error': 'Insufficient staked balance'}, status=400)
                
                # Update balances
                client['green_eggs_balance'] = green_eggs_balance + amount
                client['staked_green_eggs'] = staked_balance - amount
            
            # Save updated client data
            self.db.upsert_client(client)
            
            # Record staking transaction
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO green_eggs_staking 
                (client_id, action_type, amount, staked_balance, apy_rate, timestamp)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                client_id, action, amount, client['staked_green_eggs'], 
                0.05, int(time.time())  # 5% base APY
            ))
            
            conn.commit()
            conn.close()
            
            # Send real-time update
            await self.send_to_client(client_id, {
                'type': 'staking_update',
                'action': action,
                'amount': amount,
                'new_balance': client['green_eggs_balance'],
                'staked_balance': client['staked_green_eggs']
            })
            
            return web.json_response({
                'status': 'success',
                'action': action,
                'amount': amount,
                'green_eggs_balance': client['green_eggs_balance'],
                'staked_balance': client['staked_green_eggs']
            })
        
        except Exception as e:
            logger.error(f"Error processing staking request: {e}")
            return web.json_response({'error': 'Staking failed'}, status=500)
    
    async def claim_staking_rewards(self, request):
        """Handle staking rewards claiming"""
        try:
            data = await request.json()
            client_id = data['client_id']
            
            client = self.db.get_client(client_id)
            if not client:
                return web.json_response({'error': 'Client not found'}, status=404)
            
            staked_balance = client.get('staked_green_eggs', 0.0)
            if staked_balance == 0:
                return web.json_response({'error': 'No staked balance'}, status=400)
            
            # Calculate rewards (simplified daily calculation)
            daily_apy = 0.05 / 365  # 5% APY as daily rate
            rewards = staked_balance * daily_apy
            
            # Add rewards to balance
            client['green_eggs_balance'] = client.get('green_eggs_balance', 0.0) + rewards
            self.db.upsert_client(client)
            
            # Record rewards claim
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO green_eggs_staking 
                (client_id, action_type, amount, staked_balance, rewards_earned, apy_rate, timestamp)
                VALUES (?, 'claim_rewards', 0, ?, ?, ?, ?)
            """, (client_id, staked_balance, rewards, 0.05, int(time.time())))
            
            conn.commit()
            conn.close()
            
            # Send real-time update
            await self.send_to_client(client_id, {
                'type': 'rewards_claimed',
                'rewards_amount': rewards,
                'new_balance': client['green_eggs_balance']
            })
            
            return web.json_response({
                'status': 'success',
                'rewards_claimed': rewards,
                'new_balance': client['green_eggs_balance']
            })
        
        except Exception as e:
            logger.error(f"Error claiming rewards: {e}")
            return web.json_response({'error': 'Claim failed'}, status=500)
    
    async def get_node_status(self, request):
        """Get node network status"""
        # Get available nodes (would be dynamic in production)
        available_nodes = [
            {
                'address': 'node1.gatorrent.network',
                'port': 8080,
                'location': 'US-East',
                'uptime': 99.5,
                'load': 'low',
                'maintainer': '0x123...abc',
                'luck_bonus': self.base_luck_bonus
            },
            {
                'address': 'node2.gatorrent.network',
                'port': 8080,
                'location': 'EU-West',
                'uptime': 98.2,
                'load': 'medium',
                'maintainer': '0x456...def',
                'luck_bonus': self.base_luck_bonus
            },
            {
                'address': 'node3.gatorrent.network',
                'port': 8080,
                'location': 'Asia-Pacific',
                'uptime': 97.8,
                'load': 'high',
                'maintainer': '0x789...ghi',
                'luck_bonus': self.base_luck_bonus
            }
        ]
        
        # Get active connections count
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as active FROM node_connections WHERE status = 'active'")
        active_connections = cursor.fetchone()[0]
        conn.close()
        
        return web.json_response({
            'available_nodes': available_nodes,
            'total_active_connections': active_connections,
            'base_luck_bonus': self.base_luck_bonus,
            'node_earnings_share': self.node_earnings_share
        })
    
    async def start_server(self):
        """Start the egging server"""
        self.start_time = time.time()
        
        runner = web.AppRunner(self.app)
        await runner.setup()
        
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        
        logger.info(f"Egging server started on http://{self.host}:{self.port}")
        logger.info(f"WebSocket endpoint: ws://{self.host}:{self.port}/ws")
        logger.info(f"Server stats: http://{self.host}:{self.port}/server_stats")
        
        return runner


async def main():
    """Main function to run the egging server"""
    server = EggingServer()
    runner = await server.start_server()
    
    try:
        # Keep server running
        while True:
            await asyncio.sleep(3600)  # Sleep for 1 hour
    except KeyboardInterrupt:
        logger.info("Shutting down egging server...")
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())