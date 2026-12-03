#!/usr/bin/env python3
"""
Server-Side Hash-Backed POBW Egg Distribution System
Handles egg upload pings, reward splits, consensus updates, and mining
"""

import asyncio
import json
import time
import hashlib
import hmac
import random
import logging
import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path
from enum import Enum

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EggStatus(Enum):
    """Egg processing status"""
    UPLOADED = "uploaded"
    PENDING_DISTRIBUTION = "pending_distribution"
    SPLIT_CALCULATED = "split_calculated"
    VPS_ALLOCATED = "vps_allocated"
    DISTRIBUTED = "distributed"
    CONSENSUS_UPDATED = "consensus_updated"
    FAILED = "failed"
    MINING_COMPLETE = "mining_complete"

class RewardType(Enum):
    """Types of rewards"""
    DINO = "dino"
    CROC = "croc"
    GREEN_EGG = "green_egg"
    VPS_ALLOCATION = "vps_allocation"

@dataclass
class EggUpload:
    """Client egg upload data"""
    upload_id: str
    client_id: str
    egg_hash: str
    file_hash: str
    download_completed: bool
    upload_size_bytes: int
    bandwidth_contributed: float  # MB/s
    client_pull_mbps: float       # Client's 0.00178% contribution
    timestamp: float
    status: EggStatus
    consensus_hash: Optional[str]

@dataclass
class RewardSplit:
    """Server-calculated reward splits"""
    split_id: str
    upload_id: str
    total_reward_value: float
    
    # VPS allocation (11.33% of client's 0.00178% pull)
    vps_allocation: float
    vps_percentage: float  # 11.33%
    
    # Client rewards (after VPS allocation)
    client_dino_reward: float
    client_croc_reward: float
    client_green_egg_reward: float
    
    # Hash verification
    split_hash: str
    verification_hash: str
    consensus_validated: bool
    
    created_at: float

@dataclass 
class BoardWideConsensusUpdate:
    """Board-wide consensus update record"""
    consensus_id: str
    client_id: str
    update_type: str  # egg_distribution, vps_allocation, reward_split
    previous_hash: str
    current_hash: str
    data_payload: Dict
    validator_count: int
    validation_threshold: float  # 51% consensus
    validated: bool
    timestamp: float

class ServerEggDistributionPOBW:
    """Main server-side egg distribution and POBW mining system"""
    
    def __init__(self, db_path: str = "server_egg_distribution.db"):
        self.db_path = db_path
        
        # System configuration
        self.vps_allocation_percent = 11.33
        self.client_pull_percent = 0.00178
        self.consensus_threshold = 0.51  # 51% consensus required
        
        # In-memory tracking
        self.pending_uploads: Dict[str, EggUpload] = {}
        self.active_splits: Dict[str, RewardSplit] = {}
        self.consensus_chain: List[BoardWideConsensusUpdate] = []
        self.server_egg_pool = {
            'dino': 0.0,
            'croc': 0.0, 
            'green_egg': 0.0,
            'vps_allocation': 0.0
        }
        
        # Hash-backed verification
        self.system_salt = self._generate_system_salt()
        self.current_consensus_hash = self._calculate_genesis_hash()
        
        # Statistics
        self.distribution_stats = {
            'total_eggs_processed': 0,
            'total_vps_allocated': 0.0,
            'total_rewards_distributed': 0.0,
            'consensus_updates': 0,
            'failed_distributions': 0
        }
        
        # Initialize database
        self.init_database()
        
        logger.info("🥚 Server-Side POBW Egg Distribution System initialized")
        logger.info(f"   💰 VPS allocation: {self.vps_allocation_percent}% of client's {self.client_pull_percent}% pull")
        logger.info(f"   🏛️ Consensus threshold: {self.consensus_threshold*100}%")
    
    def init_database(self):
        """Initialize SQLite database for persistence"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Egg uploads table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS egg_uploads (
                upload_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                egg_hash TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                download_completed BOOLEAN NOT NULL,
                upload_size_bytes INTEGER NOT NULL,
                bandwidth_contributed REAL NOT NULL,
                client_pull_mbps REAL NOT NULL,
                timestamp REAL NOT NULL,
                status TEXT NOT NULL,
                consensus_hash TEXT
            )
        """)
        
        # Reward splits table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reward_splits (
                split_id TEXT PRIMARY KEY,
                upload_id TEXT NOT NULL,
                total_reward_value REAL NOT NULL,
                vps_allocation REAL NOT NULL,
                vps_percentage REAL NOT NULL,
                client_dino_reward REAL NOT NULL,
                client_croc_reward REAL NOT NULL,
                client_green_egg_reward REAL NOT NULL,
                split_hash TEXT NOT NULL,
                verification_hash TEXT NOT NULL,
                consensus_validated BOOLEAN NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY (upload_id) REFERENCES egg_uploads (upload_id)
            )
        """)
        
        # Consensus updates table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS consensus_updates (
                consensus_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                update_type TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                current_hash TEXT NOT NULL,
                data_payload TEXT NOT NULL,
                validator_count INTEGER NOT NULL,
                validation_threshold REAL NOT NULL,
                validated BOOLEAN NOT NULL,
                timestamp REAL NOT NULL
            )
        """)
        
        # Server egg pool table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS server_egg_pool (
                pool_type TEXT PRIMARY KEY,
                amount REAL NOT NULL,
                last_updated REAL NOT NULL
            )
        """)
        
        conn.commit()
        conn.close()
        
        # Initialize server pool if empty
        self._initialize_server_pool()
    
    def _generate_system_salt(self) -> str:
        """Generate system-wide salt for hash verification"""
        return hashlib.sha256(f"GAT_POBW_SERVER_{time.time()}".encode()).hexdigest()
    
    def _calculate_genesis_hash(self) -> str:
        """Calculate genesis hash for consensus chain"""
        genesis_data = {
            'system': 'GAT_POBW_EGG_DISTRIBUTION',
            'version': '1.0.0',
            'vps_allocation': self.vps_allocation_percent,
            'client_pull': self.client_pull_percent,
            'salt': self.system_salt
        }
        return hashlib.sha256(json.dumps(genesis_data, sort_keys=True).encode()).hexdigest()
    
    def _initialize_server_pool(self):
        """Initialize server egg pool from database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT pool_type, amount FROM server_egg_pool")
        rows = cursor.fetchall()
        
        if not rows:
            # Initialize with zero values
            for pool_type in ['dino', 'croc', 'green_egg', 'vps_allocation']:
                cursor.execute("""
                    INSERT INTO server_egg_pool (pool_type, amount, last_updated)
                    VALUES (?, ?, ?)
                """, (pool_type, 0.0, time.time()))
                self.server_egg_pool[pool_type] = 0.0
        else:
            for pool_type, amount in rows:
                self.server_egg_pool[pool_type] = amount
        
        conn.commit()
        conn.close()
    
    async def handle_egg_upload_ping(self, client_data: Dict) -> Dict:
        """Handle client ping when final egg is uploaded"""
        try:
            # Extract client data
            client_id = client_data['client_id']
            egg_hash = client_data['egg_hash']
            file_hash = client_data['file_hash']
            download_completed = client_data.get('download_completed', False)
            upload_size_bytes = client_data.get('upload_size_bytes', 0)
            bandwidth_contributed = client_data.get('bandwidth_contributed', 0.0)
            
            logger.info(f"🔔 Received egg upload ping from client {client_id[:8]}")
            logger.info(f"   📁 Egg hash: {egg_hash[:16]}...")
            logger.info(f"   📦 File size: {upload_size_bytes} bytes")
            logger.info(f"   ⬆️ Bandwidth: {bandwidth_contributed:.2f} MB/s")
            
            # Calculate client's 0.00178% pull contribution
            client_total_mbps = bandwidth_contributed * 8.0  # Convert to Mbps
            client_pull_mbps = client_total_mbps * (self.client_pull_percent / 100.0)
            
            # Create egg upload record
            upload_id = str(uuid.uuid4())
            egg_upload = EggUpload(
                upload_id=upload_id,
                client_id=client_id,
                egg_hash=egg_hash,
                file_hash=file_hash,
                download_completed=download_completed,
                upload_size_bytes=upload_size_bytes,
                bandwidth_contributed=bandwidth_contributed,
                client_pull_mbps=client_pull_mbps,
                timestamp=time.time(),
                status=EggStatus.UPLOADED,
                consensus_hash=None
            )
            
            # Store in database
            await self._store_egg_upload(egg_upload)
            self.pending_uploads[upload_id] = egg_upload
            
            # Process the upload and calculate splits
            split_result = await self._process_egg_upload(egg_upload)
            
            # Update board-wide consensus
            consensus_update = await self._update_board_consensus(
                client_id, "egg_distribution", {"upload_id": upload_id, "split_id": split_result['split_id']}
            )
            
            logger.info(f"✅ Egg upload processed successfully")
            logger.info(f"   🆔 Upload ID: {upload_id}")
            logger.info(f"   💰 VPS allocation: {split_result['vps_allocation']:.6f} Mbps")
            logger.info(f"   🏛️ Consensus hash: {consensus_update['current_hash'][:16]}...")
            
            return {
                'success': True,
                'upload_id': upload_id,
                'split_id': split_result['split_id'],
                'vps_allocation': split_result['vps_allocation'],
                'client_rewards': split_result['client_rewards'],
                'consensus_hash': consensus_update['current_hash'],
                'server_response': {
                    'processed_at': time.time(),
                    'server_pool_status': self.server_egg_pool.copy(),
                    'distribution_stats': self.distribution_stats.copy()
                }
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to process egg upload ping: {e}")
            return {
                'success': False,
                'error': str(e),
                'timestamp': time.time()
            }
    
    async def _process_egg_upload(self, egg_upload: EggUpload) -> Dict:
        """Process egg upload and calculate reward splits"""
        try:
            logger.info(f"🔄 Processing egg upload {egg_upload.upload_id[:8]}...")
            
            # Calculate VPS allocation (11.33% of client's 0.00178% pull)
            vps_allocation_mbps = egg_upload.client_pull_mbps * (self.vps_allocation_percent / 100.0)
            
            # Calculate base rewards (simplified for demo)
            base_reward_multiplier = 1.0 + (egg_upload.upload_size_bytes / 1000000.0)  # 1 + MB
            
            client_dino_reward = base_reward_multiplier * 0.5
            client_croc_reward = base_reward_multiplier * 0.3
            client_green_egg_reward = base_reward_multiplier * 0.2
            total_client_rewards = client_dino_reward + client_croc_reward + client_green_egg_reward
            
            # Create reward split
            split_id = str(uuid.uuid4())
            reward_split = RewardSplit(
                split_id=split_id,
                upload_id=egg_upload.upload_id,
                total_reward_value=total_client_rewards + vps_allocation_mbps,
                vps_allocation=vps_allocation_mbps,
                vps_percentage=self.vps_allocation_percent,
                client_dino_reward=client_dino_reward,
                client_croc_reward=client_croc_reward,
                client_green_egg_reward=client_green_egg_reward,
                split_hash="",  # Will be calculated
                verification_hash="",  # Will be calculated
                consensus_validated=False,
                created_at=time.time()
            )
            
            # Generate hash-backed verification
            split_data = {
                'upload_id': egg_upload.upload_id,
                'client_id': egg_upload.client_id,
                'vps_allocation': vps_allocation_mbps,
                'client_rewards': {
                    'dino': client_dino_reward,
                    'croc': client_croc_reward,
                    'green_egg': client_green_egg_reward
                },
                'timestamp': reward_split.created_at,
                'salt': self.system_salt
            }
            
            reward_split.split_hash = hashlib.sha256(
                json.dumps(split_data, sort_keys=True).encode()
            ).hexdigest()
            
            reward_split.verification_hash = hmac.new(
                self.system_salt.encode(),
                reward_split.split_hash.encode(),
                hashlib.sha256
            ).hexdigest()
            
            # Store split in database
            await self._store_reward_split(reward_split)
            self.active_splits[split_id] = reward_split
            
            # Add to server egg pool
            self.server_egg_pool['dino'] += client_dino_reward
            self.server_egg_pool['croc'] += client_croc_reward
            self.server_egg_pool['green_egg'] += client_green_egg_reward
            self.server_egg_pool['vps_allocation'] += vps_allocation_mbps
            
            # Update server pool in database
            await self._update_server_pool()
            
            # Update statistics
            self.distribution_stats['total_eggs_processed'] += 1
            self.distribution_stats['total_vps_allocated'] += vps_allocation_mbps
            self.distribution_stats['total_rewards_distributed'] += total_client_rewards
            
            logger.info(f"💰 Reward split calculated:")
            logger.info(f"   🏢 VPS allocation: {vps_allocation_mbps:.6f} Mbps ({self.vps_allocation_percent}%)")
            logger.info(f"   🦕 DINO reward: {client_dino_reward:.4f}")
            logger.info(f"   🐊 CROC reward: {client_croc_reward:.4f}")
            logger.info(f"   🥚 Green Egg reward: {client_green_egg_reward:.4f}")
            logger.info(f"   🔐 Split hash: {reward_split.split_hash[:16]}...")
            
            return {
                'split_id': split_id,
                'vps_allocation': vps_allocation_mbps,
                'client_rewards': {
                    'dino': client_dino_reward,
                    'croc': client_croc_reward,
                    'green_egg': client_green_egg_reward
                },
                'split_hash': reward_split.split_hash,
                'verification_hash': reward_split.verification_hash
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to process egg upload: {e}")
            raise
    
    async def _update_board_consensus(self, client_id: str, update_type: str, data: Dict) -> Dict:
        """Update board-wide consensus with new transaction"""
        try:
            logger.info(f"🏛️ Updating board-wide consensus...")
            
            consensus_id = str(uuid.uuid4())
            previous_hash = self.current_consensus_hash
            
            # Create consensus update data
            consensus_data = {
                'client_id': client_id,
                'update_type': update_type,
                'data': data,
                'timestamp': time.time(),
                'server_pool': self.server_egg_pool.copy(),
                'stats': self.distribution_stats.copy(),
                'previous_hash': previous_hash
            }
            
            # Calculate new consensus hash
            current_hash = hashlib.sha256(
                json.dumps(consensus_data, sort_keys=True).encode()
            ).hexdigest()
            
            # Simulate validator consensus (in real system, this would involve multiple nodes)
            validator_count = 3  # Simulated validators
            validation_threshold = self.consensus_threshold
            validated = True  # Auto-validate for demo
            
            consensus_update = BoardWideConsensusUpdate(
                consensus_id=consensus_id,
                client_id=client_id,
                update_type=update_type,
                previous_hash=previous_hash,
                current_hash=current_hash,
                data_payload=data,
                validator_count=validator_count,
                validation_threshold=validation_threshold,
                validated=validated,
                timestamp=time.time()
            )
            
            # Store consensus update
            await self._store_consensus_update(consensus_update)
            self.consensus_chain.append(consensus_update)
            
            # Update current consensus hash
            self.current_consensus_hash = current_hash
            self.distribution_stats['consensus_updates'] += 1
            
            logger.info(f"✅ Board-wide consensus updated")
            logger.info(f"   🆔 Consensus ID: {consensus_id[:8]}")
            logger.info(f"   🔗 Previous hash: {previous_hash[:16]}...")
            logger.info(f"   🔗 Current hash: {current_hash[:16]}...")
            logger.info(f"   ✅ Validated: {validated} ({validator_count} validators)")
            
            return {
                'consensus_id': consensus_id,
                'previous_hash': previous_hash,
                'current_hash': current_hash,
                'validated': validated,
                'validator_count': validator_count
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to update board consensus: {e}")
            raise
    
    async def _store_egg_upload(self, egg_upload: EggUpload):
        """Store egg upload in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO egg_uploads VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            egg_upload.upload_id,
            egg_upload.client_id,
            egg_upload.egg_hash,
            egg_upload.file_hash,
            egg_upload.download_completed,
            egg_upload.upload_size_bytes,
            egg_upload.bandwidth_contributed,
            egg_upload.client_pull_mbps,
            egg_upload.timestamp,
            egg_upload.status.value,
            egg_upload.consensus_hash
        ))
        
        conn.commit()
        conn.close()
    
    async def _store_reward_split(self, reward_split: RewardSplit):
        """Store reward split in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO reward_splits VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            reward_split.split_id,
            reward_split.upload_id,
            reward_split.total_reward_value,
            reward_split.vps_allocation,
            reward_split.vps_percentage,
            reward_split.client_dino_reward,
            reward_split.client_croc_reward,
            reward_split.client_green_egg_reward,
            reward_split.split_hash,
            reward_split.verification_hash,
            reward_split.consensus_validated,
            reward_split.created_at
        ))
        
        conn.commit()
        conn.close()
    
    async def _store_consensus_update(self, consensus_update: BoardWideConsensusUpdate):
        """Store consensus update in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO consensus_updates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            consensus_update.consensus_id,
            consensus_update.client_id,
            consensus_update.update_type,
            consensus_update.previous_hash,
            consensus_update.current_hash,
            json.dumps(consensus_update.data_payload),
            consensus_update.validator_count,
            consensus_update.validation_threshold,
            consensus_update.validated,
            consensus_update.timestamp
        ))
        
        conn.commit()
        conn.close()
    
    async def _update_server_pool(self):
        """Update server egg pool in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        for pool_type, amount in self.server_egg_pool.items():
            cursor.execute("""
                UPDATE server_egg_pool 
                SET amount = ?, last_updated = ?
                WHERE pool_type = ?
            """, (amount, time.time(), pool_type))
        
        conn.commit()
        conn.close()
    
    def get_system_status(self) -> Dict:
        """Get comprehensive system status"""
        return {
            'system_info': {
                'vps_allocation_percent': self.vps_allocation_percent,
                'client_pull_percent': self.client_pull_percent,
                'consensus_threshold': self.consensus_threshold,
                'current_consensus_hash': self.current_consensus_hash
            },
            'server_egg_pool': self.server_egg_pool.copy(),
            'distribution_stats': self.distribution_stats.copy(),
            'active_uploads': len(self.pending_uploads),
            'active_splits': len(self.active_splits),
            'consensus_chain_length': len(self.consensus_chain),
            'last_consensus_update': self.consensus_chain[-1].timestamp if self.consensus_chain else None
        }
    
    async def start_pobw_mining(self):
        """Start POBW mining process using collected eggs"""
        logger.info("⛏️ Starting POBW mining process...")
        logger.info(f"   🥚 Available eggs: DINO={self.server_egg_pool['dino']:.4f}, CROC={self.server_egg_pool['croc']:.4f}")
        logger.info(f"   💰 VPS allocation pool: {self.server_egg_pool['vps_allocation']:.6f} Mbps")
        
        # Simulate mining process (in real system, this would be actual bandwidth work)
        while True:
            try:
                await asyncio.sleep(30)  # Mine every 30 seconds
                
                # Check if we have eggs to mine with
                total_eggs = self.server_egg_pool['dino'] + self.server_egg_pool['croc'] + self.server_egg_pool['green_egg']
                if total_eggs > 0.1:  # Minimum threshold for mining
                    mining_result = await self._perform_mining_cycle()
                    logger.info(f"⛏️ Mining cycle complete: {mining_result}")
                else:
                    logger.info("⏳ Waiting for more eggs to mine...")
                    
            except Exception as e:
                logger.error(f"❌ Mining error: {e}")
                await asyncio.sleep(10)
    
    async def _perform_mining_cycle(self) -> Dict:
        """Perform one mining cycle using server egg pool"""
        try:
            # Calculate mining power based on egg pool
            dino_power = self.server_egg_pool['dino'] * 1.0
            croc_power = self.server_egg_pool['croc'] * 2.5  # CROC is worth more
            green_egg_power = self.server_egg_pool['green_egg'] * 0.1
            total_power = dino_power + croc_power + green_egg_power
            
            # Generate mining hash
            mining_data = {
                'timestamp': time.time(),
                'egg_pool': self.server_egg_pool.copy(),
                'mining_power': total_power,
                'consensus_hash': self.current_consensus_hash,
                'nonce': random.randint(1000000, 9999999)
            }
            
            mining_hash = hashlib.sha256(
                json.dumps(mining_data, sort_keys=True).encode()
            ).hexdigest()
            
            # Check if mining is successful (simplified difficulty)
            difficulty_target = "000"  # Simple difficulty check
            if mining_hash.startswith(difficulty_target):
                # Mining success! Distribute rewards
                mining_reward = total_power * 0.01  # 1% of mining power as reward
                
                # Add mining reward back to pool
                self.server_egg_pool['dino'] += mining_reward * 0.5
                self.server_egg_pool['croc'] += mining_reward * 0.3
                self.server_egg_pool['green_egg'] += mining_reward * 0.2
                
                await self._update_server_pool()
                
                logger.info(f"💎 Mining SUCCESS! Hash: {mining_hash[:16]}...")
                logger.info(f"   ⚡ Mining power: {total_power:.4f}")
                logger.info(f"   🎁 Mining reward: {mining_reward:.4f}")
                
                return {
                    'success': True,
                    'mining_hash': mining_hash,
                    'mining_power': total_power,
                    'reward': mining_reward
                }
            else:
                logger.info(f"⛏️ Mining attempt: {mining_hash[:16]}... (no reward)")
                return {
                    'success': False,
                    'mining_hash': mining_hash,
                    'mining_power': total_power,
                    'reward': 0.0
                }
                
        except Exception as e:
            logger.error(f"❌ Mining cycle failed: {e}")
            return {'success': False, 'error': str(e)}

# Test function
async def test_server_egg_distribution():
    """Test the server-side egg distribution system"""
    print("🧪 Testing Server-Side Hash-Backed POBW Egg Distribution System")
    print("=" * 80)
    
    # Initialize system
    server = ServerEggDistributionPOBW("test_server_distribution.db")
    
    # Simulate client egg upload ping
    test_client_data = {
        'client_id': 'test_client_001',
        'egg_hash': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        'file_hash': 'a665a45920422f9d417e4867efdc4fb8a04a1f3fff1fa07e998e86f7f7a27ae3',
        'download_completed': True,
        'upload_size_bytes': 52428800,  # 50 MB
        'bandwidth_contributed': 5.5  # 5.5 MB/s
    }
    
    print(f"\n📤 Simulating client egg upload ping:")
    print(f"   Client: {test_client_data['client_id']}")
    print(f"   File size: {test_client_data['upload_size_bytes']} bytes")
    print(f"   Bandwidth: {test_client_data['bandwidth_contributed']} MB/s")
    
    # Process the ping
    result = await server.handle_egg_upload_ping(test_client_data)
    
    if result['success']:
        print(f"\n✅ Egg upload processed successfully!")
        print(f"   Upload ID: {result['upload_id']}")
        print(f"   VPS allocation: {result['vps_allocation']:.6f} Mbps")
        print(f"   Client DINO: {result['client_rewards']['dino']:.4f}")
        print(f"   Client CROC: {result['client_rewards']['croc']:.4f}")
        print(f"   Client Green Egg: {result['client_rewards']['green_egg']:.4f}")
        print(f"   Consensus hash: {result['consensus_hash'][:16]}...")
        
        # Show system status
        status = server.get_system_status()
        print(f"\n📊 System Status:")
        print(f"   Server egg pool: {status['server_egg_pool']}")
        print(f"   Distribution stats: {status['distribution_stats']}")
        print(f"   Consensus updates: {status['consensus_chain_length']}")
        
        # Start mining (run for a short time)
        print(f"\n⛏️ Starting POBW mining demonstration...")
        mining_task = asyncio.create_task(server.start_pobw_mining())
        await asyncio.sleep(35)  # Run mining for 35 seconds
        mining_task.cancel()
        
    else:
        print(f"❌ Egg upload failed: {result['error']}")
    
    print(f"\n🎉 Test complete!")

if __name__ == "__main__":
    asyncio.run(test_server_egg_distribution())