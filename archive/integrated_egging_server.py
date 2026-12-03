#!/usr/bin/env python3
"""
Integrated GaTorrent Egging Server
Complete egg processing system with queue management and rotten egg handling
"""

import asyncio
import json
import time
import hashlib
import hmac
import random
import logging
import aiohttp
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from aiohttp import web, WSMsgType, ClientSession
import sqlite3
from enum import Enum
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EggStatus(Enum):
    """Egg processing status"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    ROTTEN = "rotten"
    QUEUED = "queued"


class EggType(Enum):
    """Types of eggs"""
    NORMAL = "normal"
    GREEN = "green"
    PREMIUM = "premium"
    BONUS = "bonus"


@dataclass
class EggData:
    """Complete egg data structure"""
    egg_id: str
    client_id: str
    node_id: Optional[str]
    egg_type: EggType
    base_value: float
    bonused_value: float
    luck_bonus: float
    torrent_hash: str
    metadata: Dict
    status: EggStatus
    created_at: float
    processed_at: Optional[float]
    failed_at: Optional[float]
    failure_reason: Optional[str]
    retry_count: int
    max_retries: int
    queue_position: int
    processing_node: Optional[str]


@dataclass
class RottenEgg:
    """Rotten egg data for failed processing"""
    rotten_id: str
    original_egg_id: str
    client_id: str
    failure_type: str
    failure_reason: str
    failure_count: int
    created_at: float
    data_dump: str
    recovery_attempts: int
    is_recoverable: bool


class EggQueue:
    """Advanced egg queue management system"""
    
    def __init__(self):
        self.normal_queue = asyncio.Queue()
        self.priority_queue = asyncio.Queue()
        self.green_queue = asyncio.Queue()
        self.failed_queue = asyncio.Queue()
        self.processing_eggs = {}
        self.queue_stats = {
            'total_queued': 0,
            'total_processed': 0,
            'total_failed': 0,
            'total_rotten': 0
        }
        self._lock = asyncio.Lock()
    
    async def add_egg(self, egg: EggData, priority: bool = False):
        """Add egg to appropriate queue"""
        async with self._lock:
            egg.queue_position = self.queue_stats['total_queued']
            self.queue_stats['total_queued'] += 1
            
            if egg.egg_type == EggType.GREEN:
                await self.green_queue.put(egg)
            elif priority or egg.egg_type == EggType.PREMIUM:
                await self.priority_queue.put(egg)
            else:
                await self.normal_queue.put(egg)
    
    async def get_next_egg(self) -> Optional[EggData]:
        """Get next egg for processing (priority order)"""
        try:
            # Priority: Green eggs > Premium/Priority > Normal > Failed retry
            for queue in [self.green_queue, self.priority_queue, self.normal_queue, self.failed_queue]:
                try:
                    egg = queue.get_nowait()
                    async with self._lock:
                        self.processing_eggs[egg.egg_id] = egg
                    return egg
                except asyncio.QueueEmpty:
                    continue
            return None
        except Exception as e:
            logger.error(f"Error getting next egg: {e}")
            return None
    
    async def complete_egg(self, egg_id: str):
        """Mark egg as completed"""
        async with self._lock:
            if egg_id in self.processing_eggs:
                del self.processing_eggs[egg_id]
                self.queue_stats['total_processed'] += 1
    
    async def fail_egg(self, egg_id: str, egg: EggData):
        """Handle failed egg processing"""
        async with self._lock:
            if egg_id in self.processing_eggs:
                del self.processing_eggs[egg_id]
                self.queue_stats['total_failed'] += 1
                
                if egg.retry_count < egg.max_retries:
                    egg.retry_count += 1
                    egg.status = EggStatus.QUEUED
                    await self.failed_queue.put(egg)
                else:
                    egg.status = EggStatus.ROTTEN
                    self.queue_stats['total_rotten'] += 1
    
    def get_stats(self) -> Dict:
        """Get queue statistics"""
        return {
            **self.queue_stats,
            'queues': {
                'normal': self.normal_queue.qsize(),
                'priority': self.priority_queue.qsize(),
                'green': self.green_queue.qsize(),
                'failed': self.failed_queue.qsize(),
                'processing': len(self.processing_eggs)
            }
        }


class EggDatabase:
    """Database management for egg processing"""
    
    def __init__(self, db_path: str = "egging_server.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Eggs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS eggs (
                egg_id TEXT PRIMARY KEY,
                client_id TEXT,
                node_id TEXT,
                egg_type TEXT,
                base_value REAL,
                bonused_value REAL,
                luck_bonus REAL,
                torrent_hash TEXT,
                metadata TEXT,
                status TEXT,
                created_at INTEGER,
                processed_at INTEGER,
                failed_at INTEGER,
                failure_reason TEXT,
                retry_count INTEGER DEFAULT 0,
                max_retries INTEGER DEFAULT 3,
                queue_position INTEGER,
                processing_node TEXT
            )
        """)
        
        # Rotten eggs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS rotten_eggs (
                rotten_id TEXT PRIMARY KEY,
                original_egg_id TEXT,
                client_id TEXT,
                failure_type TEXT,
                failure_reason TEXT,
                failure_count INTEGER,
                created_at INTEGER,
                data_dump TEXT,
                recovery_attempts INTEGER DEFAULT 0,
                is_recoverable BOOLEAN DEFAULT 1,
                FOREIGN KEY(original_egg_id) REFERENCES eggs(egg_id)
            )
        """)
        
        # Processing statistics table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS processing_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp INTEGER,
                total_eggs INTEGER,
                successful_eggs INTEGER,
                failed_eggs INTEGER,
                rotten_eggs INTEGER,
                average_processing_time REAL,
                queue_size INTEGER,
                active_nodes INTEGER
            )
        """)
        
        # Node performance table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS node_performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                node_id TEXT,
                timestamp INTEGER,
                eggs_processed INTEGER,
                success_rate REAL,
                average_processing_time REAL,
                current_load INTEGER,
                status TEXT
            )
        """)
        
        # Client statistics table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS client_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT,
                timestamp INTEGER,
                eggs_submitted INTEGER,
                eggs_successful INTEGER,
                eggs_failed INTEGER,
                total_earnings REAL,
                premium_tier TEXT
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("Egging database initialized successfully")
    
    def save_egg(self, egg: EggData):
        """Save egg to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO eggs 
            (egg_id, client_id, node_id, egg_type, base_value, bonused_value, 
             luck_bonus, torrent_hash, metadata, status, created_at, 
             processed_at, failed_at, failure_reason, retry_count, 
             max_retries, queue_position, processing_node)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            egg.egg_id, egg.client_id, egg.node_id, egg.egg_type.value,
            egg.base_value, egg.bonused_value, egg.luck_bonus,
            egg.torrent_hash, json.dumps(egg.metadata), egg.status.value,
            int(egg.created_at), 
            int(egg.processed_at) if egg.processed_at else None,
            int(egg.failed_at) if egg.failed_at else None,
            egg.failure_reason, egg.retry_count, egg.max_retries,
            egg.queue_position, egg.processing_node
        ))
        
        conn.commit()
        conn.close()
    
    def save_rotten_egg(self, rotten: RottenEgg):
        """Save rotten egg to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO rotten_eggs 
            (rotten_id, original_egg_id, client_id, failure_type, 
             failure_reason, failure_count, created_at, data_dump, 
             recovery_attempts, is_recoverable)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            rotten.rotten_id, rotten.original_egg_id, rotten.client_id,
            rotten.failure_type, rotten.failure_reason, rotten.failure_count,
            int(rotten.created_at), rotten.data_dump, rotten.recovery_attempts,
            rotten.is_recoverable
        ))
        
        conn.commit()
        conn.close()
    
    def get_processing_stats(self) -> Dict:
        """Get processing statistics"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Get overall stats
        cursor.execute("""
            SELECT 
                COUNT(*) as total_eggs,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as successful,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'rotten' THEN 1 ELSE 0 END) as rotten,
                AVG(CASE WHEN processed_at IS NOT NULL THEN processed_at - created_at ELSE NULL END) as avg_time
            FROM eggs
        """)
        
        stats = dict(cursor.fetchone() or {})
        
        # Get rotten egg count
        cursor.execute("SELECT COUNT(*) as rotten_count FROM rotten_eggs")
        rotten_data = cursor.fetchone()
        stats['rotten_eggs_total'] = rotten_data['rotten_count'] if rotten_data else 0
        
        conn.close()
        return stats
    
    def get_rotten_eggs(self, limit: int = 50) -> List[Dict]:
        """Get rotten eggs for analysis"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM rotten_eggs 
            ORDER BY created_at DESC 
            LIMIT ?
        """, (limit,))
        
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return results


class IntegratedEggingServer:
    """Main integrated egging server"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.host = config.get('host', '0.0.0.0')
        self.port = config.get('port', 8080)
        self.server_id = config.get('server_id', 'main-egging-server')
        
        self.app = web.Application()
        self.db = EggDatabase()
        self.queue = EggQueue()
        
        # Server state
        self.connected_nodes = {}
        self.websocket_clients = {}
        self.processing_workers = []
        self.worker_count = config.get('worker_count', 4)
        
        # Statistics
        self.start_time = time.time()
        self.total_processed = 0
        self.total_earnings = 0.0
        
        # Setup routes
        self.setup_routes()
        
        logger.info(f"Integrated egging server initialized: {self.server_id}")
    
    def setup_routes(self):
        """Setup HTTP routes"""
        # Egg submission and processing
        self.app.router.add_post('/submit_egg', self.submit_egg)
        self.app.router.add_post('/submit_batch_eggs', self.submit_batch_eggs)
        self.app.router.add_get('/egg_status/{egg_id}', self.get_egg_status)
        self.app.router.add_get('/queue_status', self.get_queue_status)
        
        # Rotten egg management
        self.app.router.add_get('/rotten_eggs', self.get_rotten_eggs)
        self.app.router.add_post('/recover_rotten_egg', self.recover_rotten_egg)
        self.app.router.add_post('/purge_rotten_eggs', self.purge_rotten_eggs)
        
        # Node management
        self.app.router.add_post('/register_node', self.register_node)
        self.app.router.add_post('/node_heartbeat', self.node_heartbeat)
        self.app.router.add_get('/active_nodes', self.get_active_nodes)
        
        # Statistics and monitoring
        self.app.router.add_get('/stats', self.get_server_stats)
        self.app.router.add_get('/processing_stats', self.get_processing_stats)
        self.app.router.add_get('/client_stats/{client_id}', self.get_client_stats)
        
        # Real-time updates
        self.app.router.add_get('/ws', self.websocket_handler)
        
        # Health and management
        self.app.router.add_get('/health', self.health_check)
        self.app.router.add_post('/shutdown', self.graceful_shutdown)
    
    async def submit_egg(self, request):
        """Submit single egg for processing"""
        try:
            data = await request.json()
            
            # Create egg data
            egg = EggData(
                egg_id=str(uuid.uuid4()),
                client_id=data.get('client_id', 'unknown'),
                node_id=data.get('node_id'),
                egg_type=EggType(data.get('egg_type', 'normal')),
                base_value=float(data.get('base_value', 0.0)),
                bonused_value=float(data.get('bonused_value', data.get('base_value', 0.0))),
                luck_bonus=float(data.get('luck_bonus', 0.0)),
                torrent_hash=data.get('torrent_hash', ''),
                metadata=data.get('metadata', {}),
                status=EggStatus.QUEUED,
                created_at=time.time(),
                processed_at=None,
                failed_at=None,
                failure_reason=None,
                retry_count=0,
                max_retries=data.get('max_retries', 3),
                queue_position=0,
                processing_node=None
            )
            
            # Apply node bonus if processed by node
            if data.get('processed_by_node', False):
                egg.luck_bonus = data.get('node_bonus', 0.0)
                egg.bonused_value = egg.base_value * (1 + egg.luck_bonus)
            
            # Determine if green egg processing
            if self.should_process_as_green_egg(egg.client_id, data.get('premium_tier', 'free')):
                egg.egg_type = EggType.GREEN
                egg.bonused_value *= 1.2  # Additional 20% bonus for green eggs
            
            # Save to database and add to queue
            self.db.save_egg(egg)
            await self.queue.add_egg(egg, priority=egg.egg_type == EggType.PREMIUM)
            
            # Broadcast egg submission
            await self.broadcast_update({
                'type': 'egg_submitted',
                'egg_id': egg.egg_id,
                'client_id': egg.client_id,
                'egg_type': egg.egg_type.value,
                'queue_position': egg.queue_position
            })
            
            logger.info(f"Egg submitted: {egg.egg_id} from {egg.client_id}")
            
            return web.json_response({
                'status': 'queued',
                'egg_id': egg.egg_id,
                'queue_position': egg.queue_position,
                'estimated_processing_time': self.estimate_processing_time(),
                'bonused_value': egg.bonused_value
            })
        
        except Exception as e:
            logger.error(f"Error submitting egg: {e}")
            return web.json_response({'error': 'Egg submission failed'}, status=500)
    
    async def submit_batch_eggs(self, request):
        """Submit multiple eggs at once"""
        try:
            data = await request.json()
            eggs_data = data.get('eggs', [])
            
            submitted_eggs = []
            
            for egg_data in eggs_data:
                egg = EggData(
                    egg_id=str(uuid.uuid4()),
                    client_id=egg_data.get('client_id', 'unknown'),
                    node_id=egg_data.get('node_id'),
                    egg_type=EggType(egg_data.get('egg_type', 'normal')),
                    base_value=float(egg_data.get('base_value', 0.0)),
                    bonused_value=float(egg_data.get('bonused_value', egg_data.get('base_value', 0.0))),
                    luck_bonus=float(egg_data.get('luck_bonus', 0.0)),
                    torrent_hash=egg_data.get('torrent_hash', ''),
                    metadata=egg_data.get('metadata', {}),
                    status=EggStatus.QUEUED,
                    created_at=time.time(),
                    processed_at=None,
                    failed_at=None,
                    failure_reason=None,
                    retry_count=0,
                    max_retries=egg_data.get('max_retries', 3),
                    queue_position=0,
                    processing_node=None
                )
                
                self.db.save_egg(egg)
                await self.queue.add_egg(egg)
                submitted_eggs.append({
                    'egg_id': egg.egg_id,
                    'queue_position': egg.queue_position
                })
            
            return web.json_response({
                'status': 'batch_queued',
                'submitted_count': len(submitted_eggs),
                'eggs': submitted_eggs
            })
        
        except Exception as e:
            logger.error(f"Error submitting batch eggs: {e}")
            return web.json_response({'error': 'Batch submission failed'}, status=500)
    
    def should_process_as_green_egg(self, client_id: str, premium_tier: str) -> bool:
        """Determine if egg should be processed as green egg"""
        base_chance = 0.05  # 5% base chance
        premium_bonus = 0.05 if premium_tier == 'premium_2' else 0.0
        
        return random.random() < (base_chance + premium_bonus)
    
    def estimate_processing_time(self) -> int:
        """Estimate processing time based on queue size"""
        queue_stats = self.queue.get_stats()
        total_queued = sum(queue_stats['queues'].values())
        
        # Estimate 1-3 seconds per egg based on load
        base_time = max(1, min(3, total_queued // 10))
        return total_queued * base_time
    
    async def get_egg_status(self, request):
        """Get status of specific egg"""
        egg_id = request.match_info['egg_id']
        
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM eggs WHERE egg_id = ?", (egg_id,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return web.json_response(dict(result))
        else:
            return web.json_response({'error': 'Egg not found'}, status=404)
    
    async def get_queue_status(self, request):
        """Get current queue status"""
        stats = self.queue.get_stats()
        return web.json_response({
            'queue_stats': stats,
            'estimated_wait_time': self.estimate_processing_time(),
            'active_workers': len([w for w in self.processing_workers if not w.done()]),
            'server_uptime': time.time() - self.start_time
        })
    
    async def get_rotten_eggs(self, request):
        """Get rotten eggs for analysis"""
        limit = int(request.query.get('limit', 50))
        rotten_eggs = self.db.get_rotten_eggs(limit)
        
        return web.json_response({
            'rotten_eggs': rotten_eggs,
            'total_count': len(rotten_eggs),
            'recoverable_count': len([r for r in rotten_eggs if r['is_recoverable']])
        })
    
    async def recover_rotten_egg(self, request):
        """Attempt to recover a rotten egg"""
        try:
            data = await request.json()
            rotten_id = data['rotten_id']
            
            conn = sqlite3.connect(self.db.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("SELECT * FROM rotten_eggs WHERE rotten_id = ?", (rotten_id,))
            rotten_data = cursor.fetchone()
            
            if not rotten_data:
                return web.json_response({'error': 'Rotten egg not found'}, status=404)
            
            if not rotten_data['is_recoverable']:
                return web.json_response({'error': 'Rotten egg is not recoverable'}, status=400)
            
            # Create new egg from rotten data
            original_data = json.loads(rotten_data['data_dump'])
            recovered_egg = EggData(
                egg_id=str(uuid.uuid4()),
                client_id=rotten_data['client_id'],
                node_id=None,
                egg_type=EggType.NORMAL,
                base_value=original_data.get('base_value', 0.0),
                bonused_value=original_data.get('bonused_value', 0.0),
                luck_bonus=0.0,
                torrent_hash=original_data.get('torrent_hash', ''),
                metadata=original_data.get('metadata', {}),
                status=EggStatus.QUEUED,
                created_at=time.time(),
                processed_at=None,
                failed_at=None,
                failure_reason=None,
                retry_count=0,
                max_retries=1,  # Single retry for recovered eggs
                queue_position=0,
                processing_node=None
            )
            
            # Update recovery attempts
            cursor.execute("""
                UPDATE rotten_eggs 
                SET recovery_attempts = recovery_attempts + 1 
                WHERE rotten_id = ?
            """, (rotten_id,))
            
            conn.commit()
            conn.close()
            
            # Save and queue recovered egg
            self.db.save_egg(recovered_egg)
            await self.queue.add_egg(recovered_egg, priority=True)
            
            logger.info(f"Recovered rotten egg {rotten_id} as {recovered_egg.egg_id}")
            
            return web.json_response({
                'status': 'recovered',
                'new_egg_id': recovered_egg.egg_id,
                'original_rotten_id': rotten_id
            })
        
        except Exception as e:
            logger.error(f"Error recovering rotten egg: {e}")
            return web.json_response({'error': 'Recovery failed'}, status=500)
    
    async def purge_rotten_eggs(self, request):
        """Purge old rotten eggs"""
        try:
            data = await request.json()
            days_old = data.get('days_old', 7)
            cutoff_time = time.time() - (days_old * 24 * 3600)
            
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                DELETE FROM rotten_eggs 
                WHERE created_at < ? AND is_recoverable = 0
            """, (cutoff_time,))
            
            purged_count = cursor.rowcount
            conn.commit()
            conn.close()
            
            logger.info(f"Purged {purged_count} old rotten eggs")
            
            return web.json_response({
                'status': 'purged',
                'purged_count': purged_count,
                'cutoff_days': days_old
            })
        
        except Exception as e:
            logger.error(f"Error purging rotten eggs: {e}")
            return web.json_response({'error': 'Purge failed'}, status=500)
    
    async def process_egg_worker(self, worker_id: int):
        """Worker process for egg processing"""
        logger.info(f"Starting egg processing worker {worker_id}")
        
        while True:
            try:
                # Get next egg from queue
                egg = await self.queue.get_next_egg()
                if not egg:
                    await asyncio.sleep(1)
                    continue
                
                logger.info(f"Worker {worker_id} processing egg {egg.egg_id}")
                
                # Update egg status
                egg.status = EggStatus.PROCESSING
                egg.processing_node = f"worker_{worker_id}"
                self.db.save_egg(egg)
                
                # Simulate egg processing
                success = await self.simulate_egg_processing(egg)
                
                if success:
                    # Successful processing
                    egg.status = EggStatus.COMPLETED
                    egg.processed_at = time.time()
                    self.db.save_egg(egg)
                    await self.queue.complete_egg(egg.egg_id)
                    
                    self.total_processed += 1
                    self.total_earnings += egg.bonused_value
                    
                    # Broadcast completion
                    await self.broadcast_update({
                        'type': 'egg_completed',
                        'egg_id': egg.egg_id,
                        'client_id': egg.client_id,
                        'bonused_value': egg.bonused_value,
                        'processing_time': egg.processed_at - egg.created_at
                    })
                    
                    logger.info(f"Egg {egg.egg_id} processed successfully")
                
                else:
                    # Failed processing
                    await self.handle_failed_egg(egg, f"Processing failed in worker {worker_id}")
                
            except Exception as e:
                logger.error(f"Worker {worker_id} error: {e}")
                if 'egg' in locals():
                    await self.handle_failed_egg(egg, f"Worker exception: {str(e)}")
                await asyncio.sleep(1)
    
    async def simulate_egg_processing(self, egg: EggData) -> bool:
        """Simulate egg processing with realistic success/failure rates"""
        # Processing time simulation
        processing_time = random.uniform(0.5, 2.0)
        await asyncio.sleep(processing_time)
        
        # Success rate based on egg type and retry count
        base_success_rate = 0.95
        
        if egg.egg_type == EggType.GREEN:
            success_rate = 0.98
        elif egg.retry_count > 0:
            success_rate = max(0.7, base_success_rate - (egg.retry_count * 0.1))
        else:
            success_rate = base_success_rate
        
        return random.random() < success_rate
    
    async def handle_failed_egg(self, egg: EggData, failure_reason: str):
        """Handle failed egg processing"""
        egg.status = EggStatus.FAILED
        egg.failed_at = time.time()
        egg.failure_reason = failure_reason
        
        await self.queue.fail_egg(egg.egg_id, egg)
        
        # If egg becomes rotten (max retries exceeded)
        if egg.retry_count >= egg.max_retries:
            rotten_egg = RottenEgg(
                rotten_id=str(uuid.uuid4()),
                original_egg_id=egg.egg_id,
                client_id=egg.client_id,
                failure_type="max_retries_exceeded",
                failure_reason=failure_reason,
                failure_count=egg.retry_count + 1,
                created_at=time.time(),
                data_dump=json.dumps({
                    'base_value': egg.base_value,
                    'bonused_value': egg.bonused_value,
                    'torrent_hash': egg.torrent_hash,
                    'metadata': egg.metadata
                }),
                recovery_attempts=0,
                is_recoverable=True
            )
            
            self.db.save_rotten_egg(rotten_egg)
            
            # Broadcast rotten egg creation
            await self.broadcast_update({
                'type': 'egg_rotten',
                'egg_id': egg.egg_id,
                'rotten_id': rotten_egg.rotten_id,
                'client_id': egg.client_id,
                'failure_reason': failure_reason
            })
            
            logger.warning(f"Egg {egg.egg_id} became rotten: {failure_reason}")
        
        self.db.save_egg(egg)
    
    async def websocket_handler(self, request):
        """WebSocket handler for real-time updates"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        client_id = request.query.get('client_id', f'ws_client_{int(time.time())}')
        self.websocket_clients[client_id] = ws
        
        logger.info(f"WebSocket client connected: {client_id}")
        
        # Send initial status
        await ws.send_str(json.dumps({
            'type': 'server_status',
            'queue_stats': self.queue.get_stats(),
            'total_processed': self.total_processed,
            'total_earnings': self.total_earnings,
            'uptime': time.time() - self.start_time
        }))
        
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
        """Handle WebSocket messages"""
        msg_type = data.get('type', '')
        
        if msg_type == 'get_queue_status':
            await self.websocket_clients[client_id].send_str(json.dumps({
                'type': 'queue_status',
                'data': self.queue.get_stats()
            }))
        
        elif msg_type == 'get_rotten_count':
            rotten_count = len(self.db.get_rotten_eggs(1000))
            await self.websocket_clients[client_id].send_str(json.dumps({
                'type': 'rotten_count',
                'count': rotten_count
            }))
    
    async def broadcast_update(self, message: Dict):
        """Broadcast update to all WebSocket clients"""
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
    
    async def register_node(self, request):
        """Register a processing node"""
        try:
            data = await request.json()
            node_id = data['node_id']
            
            self.connected_nodes[node_id] = {
                'node_id': node_id,
                'address': data.get('address', ''),
                'last_heartbeat': time.time(),
                'status': 'active',
                'eggs_processed': 0,
                'load': data.get('load', 0)
            }
            
            logger.info(f"Node registered: {node_id}")
            
            return web.json_response({
                'status': 'registered',
                'server_id': self.server_id
            })
        
        except Exception as e:
            logger.error(f"Error registering node: {e}")
            return web.json_response({'error': 'Registration failed'}, status=500)
    
    async def node_heartbeat(self, request):
        """Handle node heartbeat"""
        try:
            data = await request.json()
            node_id = data['node_id']
            
            if node_id in self.connected_nodes:
                self.connected_nodes[node_id]['last_heartbeat'] = time.time()
                self.connected_nodes[node_id]['load'] = data.get('load', 0)
                
                return web.json_response({'status': 'acknowledged'})
            else:
                return web.json_response({'error': 'Node not registered'}, status=404)
        
        except Exception as e:
            logger.error(f"Error handling node heartbeat: {e}")
            return web.json_response({'error': 'Heartbeat failed'}, status=500)
    
    async def get_active_nodes(self, request):
        """Get list of active nodes"""
        current_time = time.time()
        active_nodes = {}
        
        for node_id, node_data in self.connected_nodes.items():
            if current_time - node_data['last_heartbeat'] < 300:  # 5 minute timeout
                active_nodes[node_id] = node_data
        
        return web.json_response({
            'active_nodes': active_nodes,
            'total_count': len(active_nodes)
        })
    
    async def get_server_stats(self, request):
        """Get comprehensive server statistics"""
        stats = self.db.get_processing_stats()
        queue_stats = self.queue.get_stats()
        
        return web.json_response({
            'server_id': self.server_id,
            'uptime': time.time() - self.start_time,
            'processing_stats': stats,
            'queue_stats': queue_stats,
            'total_processed': self.total_processed,
            'total_earnings': self.total_earnings,
            'active_nodes': len(self.connected_nodes),
            'active_workers': len([w for w in self.processing_workers if not w.done()]),
            'websocket_clients': len(self.websocket_clients)
        })
    
    async def get_processing_stats(self, request):
        """Get processing statistics (route handler wrapping EggDatabase)."""
        return web.json_response(self.db.get_processing_stats())

    async def get_client_stats(self, request):
        """Get per-client egg statistics."""
        client_id = request.match_info['client_id']
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT
                COUNT(*) as total_eggs,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as successful,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed,
                SUM(CASE WHEN status = 'rotten' THEN 1 ELSE 0 END) as rotten,
                COALESCE(SUM(bonused_value), 0.0) as total_value
            FROM eggs WHERE client_id = ?
        """, (client_id,))
        stats = dict(cursor.fetchone() or {})
        conn.close()
        stats['client_id'] = client_id
        return web.json_response(stats)

    async def graceful_shutdown(self, request):
        """Graceful shutdown endpoint: stop workers, then report shutdown.

        The HTTP runner is owned by start_server()/main(); this handler
        cancels the processing workers and lets the caller tear down the
        runner. It does not kill the process mid-request.
        """
        for worker in self.processing_workers:
            worker.cancel()
        self.processing_workers = []
        logger.info("Graceful shutdown requested via /shutdown")
        return web.json_response({'status': 'shutting_down'})

    async def health_check(self, request):
        """Health check endpoint"""
        queue_stats = self.queue.get_stats()
        total_queued = sum(queue_stats['queues'].values())
        
        health_status = 'healthy'
        if total_queued > 1000:
            health_status = 'overloaded'
        elif len(self.processing_workers) < self.worker_count:
            health_status = 'degraded'
        
        return web.json_response({
            'status': health_status,
            'uptime': time.time() - self.start_time,
            'queue_size': total_queued,
            'workers_active': len([w for w in self.processing_workers if not w.done()]),
            'total_processed': self.total_processed
        })
    
    async def start_server(self):
        """Start the egging server"""
        # Start processing workers
        for i in range(self.worker_count):
            worker = asyncio.create_task(self.process_egg_worker(i))
            self.processing_workers.append(worker)
        
        # Start HTTP server
        runner = web.AppRunner(self.app)
        await runner.setup()
        
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        
        logger.info(f"Integrated egging server started: {self.server_id}")
        logger.info(f"HTTP endpoint: http://{self.host}:{self.port}")
        logger.info(f"WebSocket endpoint: ws://{self.host}:{self.port}/ws")
        logger.info(f"Processing workers: {self.worker_count}")
        
        return runner


async def main():
    """Main function to run the integrated egging server"""
    config = {
        'server_id': 'main-egging-server',
        'host': '0.0.0.0',
        'port': 8080,
        'worker_count': 4
    }
    
    server = IntegratedEggingServer(config)
    runner = await server.start_server()
    
    try:
        # Keep server running
        while True:
            await asyncio.sleep(3600)  # Sleep for 1 hour
    except KeyboardInterrupt:
        logger.info("Shutting down egging server...")
    finally:
        # Stop workers
        for worker in server.processing_workers:
            worker.cancel()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())