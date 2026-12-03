#!/usr/bin/env python3
"""
Self-Sustaining Egging Power System
78% of egg power recycled back to server, 11.33% VPS allocation, hash-backed downloads
"""

import asyncio
import json
import time
import hashlib
import hmac
import sqlite3
import uuid
import logging
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class EggingPowerEntry:
    """Individual egging power contribution entry"""
    entry_id: str
    client_id: str
    download_hash: str
    file_name: str
    download_speed_mb: float
    eggs_used_for_download: float
    siphon_contribution: float  # Amount siphoned during download
    post_download_egging_power: float
    total_power_contributed: float
    timestamp: float
    hash_verification: str

@dataclass
class PowerRedistribution:
    """Power redistribution calculation"""
    redistribution_id: str
    source_entries: List[str]  # Entry IDs that contributed
    total_power_in: float
    
    # Redistribution splits
    server_recycled_power: float      # 78% back to server
    vps_allocation_power: float       # 11.33% to VPS
    client_retained_power: float      # Remaining for client
    
    # Hash-backed verification
    redistribution_hash: str
    verification_signature: str
    processed_timestamp: float

@dataclass
class HashBackedDownload:
    """Download powered by hash-backed eggs"""
    download_id: str
    client_id: str
    file_hash: str
    required_eggs: float
    eggs_consumed: List[str]  # Egg hashes used
    download_speed_achieved: float
    power_efficiency: float
    completion_status: str
    created_timestamp: float

class SelfSustainingEggingSystem:
    """Main self-sustaining egging power system"""
    
    def __init__(self, db_path: str = "self_sustaining_egging.db"):
        self.db_path = db_path
        
        # System configuration
        self.server_recycle_percent = 78.0      # 78% goes back to server
        self.vps_allocation_percent = 11.33     # 11.33% to VPS
        self.client_retention_percent = 10.67   # Remaining for client
        
        # Power pools
        self.server_power_pool = {
            'total_recycled_power': 0.0,
            'available_for_distribution': 0.0,
            'vps_allocated_power': 0.0,
            'last_update': time.time()
        }
        
        # Client tracking
        self.client_contributions = {}  # client_id -> contribution data
        self.active_downloads = {}      # download_id -> download data
        self.power_entries = {}         # entry_id -> power entry
        
        # Hash verification system
        self.system_salt = self._generate_system_salt()
        self.power_chain_hash = self._calculate_genesis_hash()
        
        # Statistics
        self.system_stats = {
            'total_power_processed': 0.0,
            'total_downloads_powered': 0,
            'efficiency_ratio': 0.0,
            'self_sustaining_cycles': 0,
            'last_cycle_timestamp': 0.0
        }
        
        # Initialize database and load existing data
        self.init_database()
        self.load_existing_data()
        
        logger.info("🔄 Self-Sustaining Egging System initialized")
        logger.info(f"   ♻️ Server recycle rate: {self.server_recycle_percent}%")
        logger.info(f"   💰 VPS allocation: {self.vps_allocation_percent}%")
        logger.info(f"   👤 Client retention: {self.client_retention_percent}%")
    
    def init_database(self):
        """Initialize SQLite database for persistence"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Egging power entries table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS egging_power_entries (
                entry_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                download_hash TEXT NOT NULL,
                file_name TEXT NOT NULL,
                download_speed_mb REAL NOT NULL,
                eggs_used_for_download REAL NOT NULL,
                siphon_contribution REAL NOT NULL,
                post_download_egging_power REAL NOT NULL,
                total_power_contributed REAL NOT NULL,
                timestamp REAL NOT NULL,
                hash_verification TEXT NOT NULL
            )
        """)
        
        # Power redistributions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS power_redistributions (
                redistribution_id TEXT PRIMARY KEY,
                source_entries TEXT NOT NULL,
                total_power_in REAL NOT NULL,
                server_recycled_power REAL NOT NULL,
                vps_allocation_power REAL NOT NULL,
                client_retained_power REAL NOT NULL,
                redistribution_hash TEXT NOT NULL,
                verification_signature TEXT NOT NULL,
                processed_timestamp REAL NOT NULL
            )
        """)
        
        # Hash-backed downloads table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS hash_backed_downloads (
                download_id TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                required_eggs REAL NOT NULL,
                eggs_consumed TEXT NOT NULL,
                download_speed_achieved REAL NOT NULL,
                power_efficiency REAL NOT NULL,
                completion_status TEXT NOT NULL,
                created_timestamp REAL NOT NULL
            )
        """)
        
        # Server power pool table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS server_power_pool (
                pool_type TEXT PRIMARY KEY,
                amount REAL NOT NULL,
                last_updated REAL NOT NULL
            )
        """)
        
        # Client contributions tracking
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS client_contributions (
                client_id TEXT PRIMARY KEY,
                total_power_contributed REAL NOT NULL,
                downloads_powered REAL NOT NULL,
                efficiency_score REAL NOT NULL,
                last_contribution REAL NOT NULL,
                contribution_hash TEXT NOT NULL
            )
        """)
        
        conn.commit()
        conn.close()
    
    def _generate_system_salt(self) -> str:
        """Generate system-wide salt for hash verification"""
        return hashlib.sha256(f"SELF_SUSTAINING_EGGING_{time.time()}".encode()).hexdigest()
    
    def _calculate_genesis_hash(self) -> str:
        """Calculate genesis hash for power chain"""
        genesis_data = {
            'system': 'SELF_SUSTAINING_EGGING_POWER',
            'recycle_rate': self.server_recycle_percent,
            'vps_allocation': self.vps_allocation_percent,
            'salt': self.system_salt
        }
        return hashlib.sha256(json.dumps(genesis_data, sort_keys=True).encode()).hexdigest()
    
    def load_existing_data(self):
        """Load existing data from database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Load server power pool
        cursor.execute("SELECT pool_type, amount FROM server_power_pool")
        rows = cursor.fetchall()
        if not rows:
            # Initialize pool
            for pool_type in ['total_recycled_power', 'available_for_distribution', 'vps_allocated_power']:
                cursor.execute("""
                    INSERT INTO server_power_pool (pool_type, amount, last_updated)
                    VALUES (?, ?, ?)
                """, (pool_type, 0.0, time.time()))
                self.server_power_pool[pool_type] = 0.0
        else:
            for pool_type, amount in rows:
                if pool_type in self.server_power_pool:
                    self.server_power_pool[pool_type] = amount
        
        # Load client contributions
        cursor.execute("SELECT * FROM client_contributions")
        for row in cursor.fetchall():
            client_id = row[0]
            self.client_contributions[client_id] = {
                'total_power_contributed': row[1],
                'downloads_powered': row[2],
                'efficiency_score': row[3],
                'last_contribution': row[4],
                'contribution_hash': row[5]
            }
        
        conn.commit()
        conn.close()
    
    async def process_egging_log_upload(self, log_data: Dict) -> Dict:
        """Process uploaded egging log from client"""
        try:
            client_id = log_data['client_id']
            log_entries = log_data.get('egging_entries', [])
            
            logger.info(f"🔄 Processing egging log upload from {client_id[:8]}")
            logger.info(f"   📊 Log entries: {len(log_entries)}")
            
            processed_entries = []
            total_power_in = 0.0
            
            for entry in log_entries:
                # Parse egging log entry
                power_entry = await self._parse_egging_entry(client_id, entry)
                if power_entry:
                    processed_entries.append(power_entry)
                    total_power_in += power_entry.total_power_contributed
                    
                    # Store in database
                    await self._store_power_entry(power_entry)
            
            if total_power_in > 0:
                # Process power redistribution
                redistribution = await self._calculate_power_redistribution(processed_entries)
                
                # Update server power pool
                await self._update_server_power_pool(redistribution)
                
                # Update client contributions
                await self._update_client_contributions(client_id, total_power_in)
                
                # Check if we can start new hash-backed downloads
                await self._process_pending_downloads()
                
                logger.info(f"✅ Egging log processed successfully")
                logger.info(f"   ⚡ Total power in: {total_power_in:.4f}")
                logger.info(f"   ♻️ Server recycled: {redistribution.server_recycled_power:.4f} ({self.server_recycle_percent}%)")
                logger.info(f"   💰 VPS allocated: {redistribution.vps_allocation_power:.4f} ({self.vps_allocation_percent}%)")
                
                return {
                    'success': True,
                    'processed_entries': len(processed_entries),
                    'total_power_contributed': total_power_in,
                    'redistribution': {
                        'server_recycled': redistribution.server_recycled_power,
                        'vps_allocated': redistribution.vps_allocation_power,
                        'client_retained': redistribution.client_retained_power
                    },
                    'server_pool_status': self.server_power_pool.copy(),
                    'hash_verification': redistribution.redistribution_hash
                }
            else:
                return {
                    'success': False,
                    'error': 'No valid egging entries found in log',
                    'processed_entries': 0
                }
                
        except Exception as e:
            logger.error(f"❌ Failed to process egging log: {e}")
            return {
                'success': False,
                'error': str(e),
                'processed_entries': 0
            }
    
    async def _parse_egging_entry(self, client_id: str, entry: Dict) -> Optional[EggingPowerEntry]:
        """Parse individual egging log entry"""
        try:
            # Extract data from log entry
            download_hash = entry.get('download_hash', '')
            file_name = entry.get('file_name', 'unknown')
            download_speed = entry.get('download_speed_mb', 0.0)
            eggs_used = entry.get('eggs_used_for_download', 0.0)
            
            # Calculate siphon contribution (during download process)
            siphon_contribution = download_speed * 0.02  # 2% siphon during download
            
            # Calculate post-download egging power
            post_download_power = eggs_used * 1.5  # Multiplier for completed downloads
            
            # Total power contributed = siphon + post-download power
            total_power = siphon_contribution + post_download_power
            
            # Create power entry
            entry_id = str(uuid.uuid4())
            power_entry = EggingPowerEntry(
                entry_id=entry_id,
                client_id=client_id,
                download_hash=download_hash,
                file_name=file_name,
                download_speed_mb=download_speed,
                eggs_used_for_download=eggs_used,
                siphon_contribution=siphon_contribution,
                post_download_egging_power=post_download_power,
                total_power_contributed=total_power,
                timestamp=time.time(),
                hash_verification=self._generate_entry_hash(entry_id, client_id, total_power)
            )
            
            logger.info(f"📊 Parsed egging entry: {file_name}")
            logger.info(f"   🏃 Download speed: {download_speed:.2f} MB/s")
            logger.info(f"   🥚 Eggs used: {eggs_used:.4f}")
            logger.info(f"   🔄 Siphon contribution: {siphon_contribution:.4f}")
            logger.info(f"   ⚡ Post-download power: {post_download_power:.4f}")
            logger.info(f"   💪 Total power: {total_power:.4f}")
            
            return power_entry
            
        except Exception as e:
            logger.error(f"❌ Failed to parse egging entry: {e}")
            return None
    
    def _generate_entry_hash(self, entry_id: str, client_id: str, power: float) -> str:
        """Generate hash verification for power entry"""
        entry_data = {
            'entry_id': entry_id,
            'client_id': client_id,
            'power': power,
            'timestamp': time.time(),
            'salt': self.system_salt
        }
        return hashlib.sha256(json.dumps(entry_data, sort_keys=True).encode()).hexdigest()
    
    async def _calculate_power_redistribution(self, entries: List[EggingPowerEntry]) -> PowerRedistribution:
        """Calculate power redistribution splits"""
        total_power_in = sum(entry.total_power_contributed for entry in entries)
        
        # Calculate splits
        server_recycled = total_power_in * (self.server_recycle_percent / 100.0)
        vps_allocated = total_power_in * (self.vps_allocation_percent / 100.0)
        client_retained = total_power_in * (self.client_retention_percent / 100.0)
        
        # Create redistribution record
        redistribution_id = str(uuid.uuid4())
        redistribution = PowerRedistribution(
            redistribution_id=redistribution_id,
            source_entries=[entry.entry_id for entry in entries],
            total_power_in=total_power_in,
            server_recycled_power=server_recycled,
            vps_allocation_power=vps_allocated,
            client_retained_power=client_retained,
            redistribution_hash="",  # Will be calculated
            verification_signature="",  # Will be calculated
            processed_timestamp=time.time()
        )
        
        # Generate hash verification
        redistribution_data = {
            'redistribution_id': redistribution_id,
            'total_power_in': total_power_in,
            'splits': {
                'server_recycled': server_recycled,
                'vps_allocated': vps_allocated,
                'client_retained': client_retained
            },
            'timestamp': redistribution.processed_timestamp,
            'previous_chain_hash': self.power_chain_hash
        }
        
        redistribution.redistribution_hash = hashlib.sha256(
            json.dumps(redistribution_data, sort_keys=True).encode()
        ).hexdigest()
        
        redistribution.verification_signature = hmac.new(
            self.system_salt.encode(),
            redistribution.redistribution_hash.encode(),
            hashlib.sha256
        ).hexdigest()
        
        # Update power chain
        self.power_chain_hash = redistribution.redistribution_hash
        
        # Store redistribution
        await self._store_power_redistribution(redistribution)
        
        return redistribution
    
    async def _update_server_power_pool(self, redistribution: PowerRedistribution):
        """Update server power pool with new redistribution"""
        self.server_power_pool['total_recycled_power'] += redistribution.server_recycled_power
        self.server_power_pool['available_for_distribution'] += redistribution.server_recycled_power
        self.server_power_pool['vps_allocated_power'] += redistribution.vps_allocation_power
        self.server_power_pool['last_update'] = time.time()
        
        # Update database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        for pool_type, amount in self.server_power_pool.items():
            if pool_type != 'last_update':
                cursor.execute("""
                    UPDATE server_power_pool 
                    SET amount = ?, last_updated = ?
                    WHERE pool_type = ?
                """, (amount, time.time(), pool_type))
        
        conn.commit()
        conn.close()
    
    async def _update_client_contributions(self, client_id: str, power_contributed: float):
        """Update client contribution tracking"""
        if client_id not in self.client_contributions:
            self.client_contributions[client_id] = {
                'total_power_contributed': 0.0,
                'downloads_powered': 0.0,
                'efficiency_score': 1.0,
                'last_contribution': 0.0,
                'contribution_hash': ''
            }
        
        client_data = self.client_contributions[client_id]
        client_data['total_power_contributed'] += power_contributed
        client_data['last_contribution'] = time.time()
        
        # Calculate efficiency score
        if client_data['downloads_powered'] > 0:
            client_data['efficiency_score'] = client_data['total_power_contributed'] / client_data['downloads_powered']
        
        # Generate contribution hash
        contribution_data = {
            'client_id': client_id,
            'total_contributed': client_data['total_power_contributed'],
            'timestamp': client_data['last_contribution']
        }
        client_data['contribution_hash'] = hashlib.sha256(
            json.dumps(contribution_data, sort_keys=True).encode()
        ).hexdigest()
        
        # Update database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO client_contributions 
            (client_id, total_power_contributed, downloads_powered, efficiency_score, last_contribution, contribution_hash)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            client_id,
            client_data['total_power_contributed'],
            client_data['downloads_powered'],
            client_data['efficiency_score'],
            client_data['last_contribution'],
            client_data['contribution_hash']
        ))
        
        conn.commit()
        conn.close()
    
    async def create_hash_backed_download(self, client_id: str, file_hash: str, required_speed_mb: float) -> Dict:
        """Create new hash-backed download using server power pool"""
        try:
            # Calculate required eggs for download speed
            required_eggs = required_speed_mb * 2.0  # 2 eggs per MB/s
            
            # Check if server has enough power
            available_power = self.server_power_pool['available_for_distribution']
            if available_power < required_eggs:
                return {
                    'success': False,
                    'error': f'Insufficient server power. Required: {required_eggs:.4f}, Available: {available_power:.4f}',
                    'recommended_speed': available_power / 2.0
                }
            
            # Create hash-backed download
            download_id = str(uuid.uuid4())
            
            # Generate hash-backed eggs for this download
            eggs_consumed = []
            for i in range(int(required_eggs) + 1):
                egg_hash = hashlib.sha256(f"{download_id}_{i}_{self.system_salt}".encode()).hexdigest()
                eggs_consumed.append(egg_hash)
            
            download = HashBackedDownload(
                download_id=download_id,
                client_id=client_id,
                file_hash=file_hash,
                required_eggs=required_eggs,
                eggs_consumed=eggs_consumed,
                download_speed_achieved=required_speed_mb,
                power_efficiency=required_eggs / required_speed_mb if required_speed_mb > 0 else 0,
                completion_status='active',
                created_timestamp=time.time()
            )
            
            # Reserve power from server pool
            self.server_power_pool['available_for_distribution'] -= required_eggs
            
            # Store download
            await self._store_hash_backed_download(download)
            self.active_downloads[download_id] = download
            
            # Update client stats
            if client_id in self.client_contributions:
                self.client_contributions[client_id]['downloads_powered'] += 1
            
            logger.info(f"🎯 Created hash-backed download for {client_id[:8]}")
            logger.info(f"   📁 File hash: {file_hash[:16]}...")
            logger.info(f"   🥚 Eggs consumed: {required_eggs:.4f}")
            logger.info(f"   🏃 Speed achieved: {required_speed_mb:.2f} MB/s")
            logger.info(f"   🔗 Hash-backed eggs: {len(eggs_consumed)}")
            
            return {
                'success': True,
                'download_id': download_id,
                'eggs_consumed': required_eggs,
                'hash_backed_eggs': eggs_consumed,
                'download_speed_mb': required_speed_mb,
                'power_efficiency': download.power_efficiency,
                'server_pool_remaining': self.server_power_pool['available_for_distribution']
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to create hash-backed download: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def complete_hash_backed_download(self, download_id: str, actual_speed_achieved: float) -> Dict:
        """Complete hash-backed download and trigger 78% recycling"""
        try:
            if download_id not in self.active_downloads:
                return {
                    'success': False,
                    'error': 'Download not found or already completed'
                }
            
            download = self.active_downloads[download_id]
            download.completion_status = 'completed'
            download.download_speed_achieved = actual_speed_achieved
            
            # Calculate 78% recycling of the download speed back to server
            recycled_power = actual_speed_achieved * (78.0 / 100.0)
            
            # Add recycled power back to server pool
            self.server_power_pool['total_recycled_power'] += recycled_power
            self.server_power_pool['available_for_distribution'] += recycled_power
            
            # Update system stats
            self.system_stats['total_downloads_powered'] += 1
            self.system_stats['self_sustaining_cycles'] += 1
            self.system_stats['last_cycle_timestamp'] = time.time()
            
            # Update database
            await self._update_download_completion(download)
            await self._update_server_power_pool_direct(recycled_power)
            
            logger.info(f"🎉 Hash-backed download completed: {download_id[:8]}")
            logger.info(f"   🏃 Speed achieved: {actual_speed_achieved:.2f} MB/s")
            logger.info(f"   ♻️ Recycled to server: {recycled_power:.4f} ({78.0}%)")
            logger.info(f"   📊 Server pool now: {self.server_power_pool['available_for_distribution']:.4f}")
            
            # Remove from active downloads
            del self.active_downloads[download_id]
            
            return {
                'success': True,
                'download_id': download_id,
                'speed_achieved': actual_speed_achieved,
                'recycled_power': recycled_power,
                'server_pool_status': self.server_power_pool.copy(),
                'cycle_completed': True
            }
            
        except Exception as e:
            logger.error(f"❌ Failed to complete download: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _process_pending_downloads(self):
        """Process any pending downloads that can now be powered"""
        # This would check for queued download requests
        # and start them if server has enough power
        pass
    
    async def _store_power_entry(self, entry: EggingPowerEntry):
        """Store power entry in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO egging_power_entries VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            entry.entry_id, entry.client_id, entry.download_hash, entry.file_name,
            entry.download_speed_mb, entry.eggs_used_for_download, entry.siphon_contribution,
            entry.post_download_egging_power, entry.total_power_contributed,
            entry.timestamp, entry.hash_verification
        ))
        
        conn.commit()
        conn.close()
    
    async def _store_power_redistribution(self, redistribution: PowerRedistribution):
        """Store power redistribution in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO power_redistributions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            redistribution.redistribution_id,
            json.dumps(redistribution.source_entries),
            redistribution.total_power_in,
            redistribution.server_recycled_power,
            redistribution.vps_allocation_power,
            redistribution.client_retained_power,
            redistribution.redistribution_hash,
            redistribution.verification_signature,
            redistribution.processed_timestamp
        ))
        
        conn.commit()
        conn.close()
    
    async def _store_hash_backed_download(self, download: HashBackedDownload):
        """Store hash-backed download in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO hash_backed_downloads VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            download.download_id, download.client_id, download.file_hash,
            download.required_eggs, json.dumps(download.eggs_consumed),
            download.download_speed_achieved, download.power_efficiency,
            download.completion_status, download.created_timestamp
        ))
        
        conn.commit()
        conn.close()
    
    async def _update_download_completion(self, download: HashBackedDownload):
        """Update download completion in database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE hash_backed_downloads 
            SET download_speed_achieved = ?, completion_status = ?
            WHERE download_id = ?
        """, (download.download_speed_achieved, download.completion_status, download.download_id))
        
        conn.commit()
        conn.close()
    
    async def _update_server_power_pool_direct(self, additional_power: float):
        """Direct update to server power pool"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE server_power_pool 
            SET amount = amount + ?, last_updated = ?
            WHERE pool_type = 'available_for_distribution'
        """, (additional_power, time.time()))
        
        cursor.execute("""
            UPDATE server_power_pool 
            SET amount = amount + ?, last_updated = ?
            WHERE pool_type = 'total_recycled_power'
        """, (additional_power, time.time()))
        
        conn.commit()
        conn.close()
    
    def get_system_status(self) -> Dict:
        """Get comprehensive system status"""
        return {
            'system_config': {
                'server_recycle_percent': self.server_recycle_percent,
                'vps_allocation_percent': self.vps_allocation_percent,
                'client_retention_percent': self.client_retention_percent
            },
            'server_power_pool': self.server_power_pool.copy(),
            'system_stats': self.system_stats.copy(),
            'active_downloads': len(self.active_downloads),
            'tracked_clients': len(self.client_contributions),
            'power_chain_hash': self.power_chain_hash,
            'self_sustaining_status': {
                'is_sustainable': self.server_power_pool['available_for_distribution'] > 10.0,
                'sustainability_ratio': self.system_stats.get('efficiency_ratio', 0.0),
                'last_cycle': self.system_stats.get('last_cycle_timestamp', 0.0)
            }
        }

# Test function
async def test_self_sustaining_system():
    """Test the self-sustaining egging system"""
    print("🧪 Testing Self-Sustaining Egging Power System")
    print("=" * 70)
    
    # Initialize system
    system = SelfSustainingEggingSystem("test_self_sustaining.db")
    
    # Test 1: Process egging log upload
    print("\n📤 Test 1: Processing egging log upload")
    test_log_data = {
        'client_id': 'test_client_alpha',
        'egging_entries': [
            {
                'download_hash': 'abc123def456',
                'file_name': 'big_movie.mkv',
                'download_speed_mb': 15.5,
                'eggs_used_for_download': 31.0
            },
            {
                'download_hash': 'def456ghi789',
                'file_name': 'series_s01e01.mp4',
                'download_speed_mb': 8.2,
                'eggs_used_for_download': 16.4
            }
        ]
    }
    
    result1 = await system.process_egging_log_upload(test_log_data)
    if result1['success']:
        print(f"✅ Log processed: {result1['processed_entries']} entries")
        print(f"   Total power in: {result1['total_power_contributed']:.4f}")
        print(f"   Server recycled (78%): {result1['redistribution']['server_recycled']:.4f}")
        print(f"   VPS allocated (11.33%): {result1['redistribution']['vps_allocated']:.4f}")
    
    # Test 2: Create hash-backed download
    print("\n🎯 Test 2: Creating hash-backed download")
    result2 = await system.create_hash_backed_download(
        'test_client_beta',
        'fedcba987654321',
        12.0  # 12 MB/s requested speed
    )
    
    if result2['success']:
        print(f"✅ Hash-backed download created")
        print(f"   Download ID: {result2['download_id'][:8]}...")
        print(f"   Eggs consumed: {result2['eggs_consumed']:.4f}")
        print(f"   Speed: {result2['download_speed_mb']:.2f} MB/s")
        print(f"   Hash-backed eggs: {len(result2['hash_backed_eggs'])}")
        
        # Test 3: Complete download (triggers 78% recycling)
        print("\n🎉 Test 3: Completing download (78% recycling)")
        result3 = await system.complete_hash_backed_download(
            result2['download_id'],
            11.8  # Actual achieved speed
        )
        
        if result3['success']:
            print(f"✅ Download completed with recycling")
            print(f"   Speed achieved: {result3['speed_achieved']:.2f} MB/s")
            print(f"   Recycled power (78%): {result3['recycled_power']:.4f}")
            print(f"   Self-sustaining cycle: ✅ Complete")
    
    # Show final system status
    status = system.get_system_status()
    print(f"\n📊 Final System Status:")
    print(f"   Server power pool: {status['server_power_pool']['available_for_distribution']:.4f}")
    print(f"   Total recycled: {status['server_power_pool']['total_recycled_power']:.4f}")
    print(f"   VPS allocated: {status['server_power_pool']['vps_allocated_power']:.4f}")
    print(f"   Self-sustaining cycles: {status['system_stats']['self_sustaining_cycles']}")
    print(f"   Is sustainable: {'✅' if status['self_sustaining_status']['is_sustainable'] else '❌'}")
    
    print(f"\n🎉 Self-Sustaining System Test Complete!")

if __name__ == "__main__":
    asyncio.run(test_self_sustaining_system())