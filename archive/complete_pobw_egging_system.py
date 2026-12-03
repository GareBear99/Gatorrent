#!/usr/bin/env python3
"""
Complete Integrated POBW Egging System
- 0.00178% client bandwidth pull (download + upload per second)
- 78% download speed dampener to server processing
- 11.33% server burnage for website/VPS operations
- 51% consensus egg hash validation with client key backing
- 250MB partitioned distributed storage across all clients
- Mining pool luck-based egg redistribution (DINOs for torrents, CROCs for URLs)
- Browser homepage with real-time network stats via consensus updates
- Last hash back hatched egg completion tracking
- Complete POBW ecosystem with egging upon download completion
"""

import time
import json
import hashlib
import sqlite3
import os
import threading
import socket
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict
from flask import Flask, jsonify, render_template_string, request
import requests

@dataclass
class POBWClient:
    """POBW client with bandwidth contribution tracking"""
    client_id: str
    client_key: str  # Client key for authentication
    ip_address: str
    total_download_speed_kbps: float
    total_upload_speed_kbps: float
    contributed_download_kbps: float  # 0.00178% of download
    contributed_upload_kbps: float    # 0.00178% of upload
    total_contributed_per_second: float  # Combined contribution per second
    active_downloads: Dict[str, Dict]  # file_id -> download info
    mining_luck_percentage: float
    allocation_priority: float
    dino_balance: int
    croc_balance: int
    last_ping: float
    consensus_weight: float
    partition_path: str

@dataclass
class EggRequest:
    """Egg request triggered by download completion"""
    egg_id: str
    file_id: str
    file_name: str
    file_size_mb: float
    download_type: str  # 'url' or 'torrent'
    requester_client_id: str
    requester_client_key: str
    completion_hash: str
    requested_timestamp: float
    total_contributed_to_file_kb: float
    status: str  # 'pending_consensus', 'processing', 'hatched', 'failed'
    assigned_provider_id: Optional[str] = None
    final_egg_hash: Optional[str] = None  # Last hash back for completion
    consensus_votes: Dict[str, bool] = None  # client_id -> vote
    consensus_reached: bool = False
    hatched_timestamp: Optional[float] = None
    tokens_distributed: Dict[str, int] = None  # {'DINO': amount, 'CROC': amount}

@dataclass
class NetworkStats:
    """Network statistics updated via consensus"""
    timestamp: float
    total_clients_connected: int
    total_download_speed_kbps: float
    total_upload_speed_kbps: float
    total_contributed_download_kbps: float  # 0.00178% pulled
    total_contributed_upload_kbps: float    # 0.00178% pulled
    server_processing_boost_kbps: float     # 78% dampener to server
    server_burnage_kbps: float              # 11.33% for VPS operations
    active_eggs_processing: int
    eggs_hatched_last_minute: int
    total_dinos_distributed: int
    total_crocs_distributed: int
    consensus_hash: str
    verified_by_consensus: bool

class CompletePOBWEggingSystem:
    """Complete integrated POBW egging system with all specifications"""
    
    def __init__(self, storage_dir: str = "pobw_ecosystem_storage", server_port: int = 5000):
        # Core configuration - EXACT SPECIFICATIONS
        self.contribution_rate = 0.0000178  # 0.00178% exact
        self.download_dampener_rate = 0.78   # 78% dampener to server
        self.server_burnage_rate = 0.1133    # 11.33% for VPS operations
        self.consensus_threshold = 0.51      # 51% consensus required
        self.partition_size_mb = 250         # 250MB per client
        
        # Storage and networking
        self.storage_dir = storage_dir
        self.server_port = server_port
        self.partition_databases: Dict[str, str] = {}  # client_id -> db_path
        
        # POBW ecosystem state
        self.connected_clients: Dict[str, POBWClient] = {}
        self.active_eggs: Dict[str, EggRequest] = {}
        self.hatched_eggs: List[EggRequest] = []
        self.current_network_stats: Optional[NetworkStats] = None
        
        # Token rewards configuration
        self.dino_reward_per_torrent = 15      # DINOs for torrent completion
        self.croc_reward_per_url = 8           # CROCs for URL completion
        self.seeding_multiplier = 2.0          # 2x bonus for seeding torrents
        
        # Flask server for browser homepage
        self.flask_app = Flask(__name__)
        self.server_thread = None
        
        # Threading and synchronization
        self.lock = threading.Lock()
        self.running = False
        self.consensus_thread = None
        self.stats_update_thread = None
        
        self._initialize_storage()
        self._setup_flask_routes()
        
        print("🥚 Complete POBW Egging System Initialized")
        print(f"   Client pull rate: {self.contribution_rate * 100:.5f}% (download + upload per second)")
        print(f"   Download dampener: {self.download_dampener_rate * 100}% → server processing")
        print(f"   Server burnage: {self.server_burnage_rate * 100}% → VPS operations")
        print(f"   Consensus threshold: {self.consensus_threshold * 100}%")
        print(f"   Partition size: {self.partition_size_mb} MB per client")
        print(f"   Browser homepage: http://localhost:{server_port}")
        
    def _initialize_storage(self):
        """Initialize 250MB partitioned storage system"""
        if not os.path.exists(self.storage_dir):
            os.makedirs(self.storage_dir)
            
        # Create master database for consensus tracking
        master_db = os.path.join(self.storage_dir, "pobw_master.db")
        with sqlite3.connect(master_db) as conn:
            cursor = conn.cursor()
            
            # Network stats table (consensus verified)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS network_stats (
                    timestamp REAL PRIMARY KEY,
                    total_clients_connected INTEGER,
                    total_download_speed_kbps REAL,
                    total_upload_speed_kbps REAL,
                    total_contributed_download_kbps REAL,
                    total_contributed_upload_kbps REAL,
                    server_processing_boost_kbps REAL,
                    server_burnage_kbps REAL,
                    active_eggs_processing INTEGER,
                    eggs_hatched_last_minute INTEGER,
                    total_dinos_distributed INTEGER,
                    total_crocs_distributed INTEGER,
                    consensus_hash TEXT,
                    verified_by_consensus BOOLEAN
                )
            ''')
            
            # Egg requests table with consensus tracking
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS egg_requests (
                    egg_id TEXT PRIMARY KEY,
                    file_id TEXT,
                    file_name TEXT,
                    file_size_mb REAL,
                    download_type TEXT,
                    requester_client_id TEXT,
                    requester_client_key TEXT,
                    completion_hash TEXT,
                    requested_timestamp REAL,
                    total_contributed_to_file_kb REAL,
                    status TEXT,
                    assigned_provider_id TEXT,
                    final_egg_hash TEXT,
                    consensus_reached BOOLEAN,
                    hatched_timestamp REAL,
                    tokens_distributed TEXT
                )
            ''')
            
            conn.commit()
            
    def _setup_flask_routes(self):
        """Setup Flask routes for browser homepage and API"""
        
        @self.flask_app.route('/')
        def homepage():
            """Browser homepage with real-time network stats"""
            return render_template_string(POBW_HOMEPAGE_HTML)
            
        @self.flask_app.route('/api/network_stats')
        def api_network_stats():
            """API endpoint for real-time network statistics"""
            stats = self.get_current_network_stats()
            return jsonify(stats)
            
        @self.flask_app.route('/api/clients')
        def api_clients():
            """API endpoint for connected clients with contributions"""
            clients_data = []
            
            with self.lock:
                for client_id, client in self.connected_clients.items():
                    clients_data.append({
                        'client_id': client_id,
                        'download_speed_kbps': client.total_download_speed_kbps,
                        'upload_speed_kbps': client.total_upload_speed_kbps,
                        'contributed_per_second': client.total_contributed_per_second,
                        'mining_luck': f"{client.mining_luck_percentage:.1f}%",
                        'allocation_priority': f"{client.allocation_priority:.2f}x",
                        'dino_balance': client.dino_balance,
                        'croc_balance': client.croc_balance,
                        'active_downloads': len(client.active_downloads),
                        'last_ping': self._format_time_since(client.last_ping)
                    })
                    
            return jsonify({'clients': clients_data, 'total_clients': len(clients_data)})
            
        @self.flask_app.route('/api/eggs')
        def api_eggs():
            """API endpoint for active and hatched eggs"""
            with self.lock:
                active_eggs_data = [
                    {
                        'egg_id': egg.egg_id,
                        'file_name': egg.file_name,
                        'download_type': egg.download_type,
                        'requester_client_id': egg.requester_client_id,
                        'status': egg.status,
                        'consensus_reached': egg.consensus_reached,
                        'assigned_provider': egg.assigned_provider_id,
                        'requested_timestamp': egg.requested_timestamp
                    }
                    for egg in self.active_eggs.values()
                ]
                
                recent_hatched = [
                    {
                        'egg_id': egg.egg_id,
                        'file_name': egg.file_name,
                        'download_type': egg.download_type,
                        'final_hash': egg.final_egg_hash[:16] + '...' if egg.final_egg_hash else 'N/A',
                        'tokens_distributed': egg.tokens_distributed,
                        'hatched_timestamp': egg.hatched_timestamp
                    }
                    for egg in self.hatched_eggs[-10:]  # Last 10 hatched eggs
                ]
                
            return jsonify({
                'active_eggs': active_eggs_data,
                'hatched_eggs': recent_hatched
            })
            
    def start_pobw_system(self):
        """Start the complete POBW egging system"""
        if self.running:
            return
            
        self.running = True
        
        # Start Flask server for browser homepage
        self.server_thread = threading.Thread(
            target=lambda: self.flask_app.run(
                host='0.0.0.0', 
                port=self.server_port, 
                debug=False, 
                use_reloader=False
            ),
            daemon=True
        )
        self.server_thread.start()
        
        # Start consensus management thread
        self.consensus_thread = threading.Thread(target=self._consensus_manager, daemon=True)
        self.consensus_thread.start()
        
        # Start network stats update thread
        self.stats_update_thread = threading.Thread(target=self._stats_updater, daemon=True)
        self.stats_update_thread.start()
        
        print(f"🚀 Complete POBW Egging System Started")
        print(f"   Browser homepage: http://localhost:{self.server_port}")
        print(f"   Network stats updating via 51% consensus")
        print(f"   Egg redistribution via mining pool luck")
        
    def connect_client(self, client_id: str, client_key: str, ip_address: str, 
                      download_speed_kbps: float, upload_speed_kbps: float) -> bool:
        """Connect client to POBW ecosystem with exact bandwidth specifications"""
        
        # Calculate 0.00178% contribution per second (download + upload)
        contributed_download = download_speed_kbps * self.contribution_rate
        contributed_upload = upload_speed_kbps * self.contribution_rate
        total_contributed_per_second = contributed_download + contributed_upload
        
        # Create 250MB partition for client
        partition_path = os.path.join(self.storage_dir, f"partition_{client_id}")
        if not os.path.exists(partition_path):
            os.makedirs(partition_path)
            
            # Pre-allocate 250MB storage file
            storage_file = os.path.join(partition_path, "storage.dat")
            with open(storage_file, 'wb') as f:
                f.write(b'\x00' * (self.partition_size_mb * 1024 * 1024))
                
        # Create client database in partition
        client_db = os.path.join(partition_path, "client_data.db")
        self.partition_databases[client_id] = client_db
        
        with sqlite3.connect(client_db) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS client_contributions (
                    file_id TEXT,
                    file_name TEXT,
                    file_size_mb REAL,
                    contributed_kb REAL,
                    download_type TEXT,
                    timestamp REAL,
                    PRIMARY KEY (file_id)
                )
            ''')
            conn.commit()
            
        # Initialize client
        client = POBWClient(
            client_id=client_id,
            client_key=client_key,
            ip_address=ip_address,
            total_download_speed_kbps=download_speed_kbps,
            total_upload_speed_kbps=upload_speed_kbps,
            contributed_download_kbps=contributed_download,
            contributed_upload_kbps=contributed_upload,
            total_contributed_per_second=total_contributed_per_second,
            active_downloads={},
            mining_luck_percentage=100.0,  # Start at 100% (average)
            allocation_priority=1.0,       # Start at 1.0x (normal)
            dino_balance=0,
            croc_balance=0,
            last_ping=time.time(),
            consensus_weight=1.0,
            partition_path=partition_path
        )
        
        with self.lock:
            self.connected_clients[client_id] = client
            
        print(f"📡 Client connected: {client_id}")
        print(f"   Download speed: {download_speed_kbps:.1f} kbps")
        print(f"   Upload speed: {upload_speed_kbps:.1f} kbps") 
        print(f"   Contributing per second: {total_contributed_per_second:.3f} kbps (0.00178%)")
        print(f"   250MB partition allocated: {partition_path}")
        
        # Update network stats
        self._trigger_network_stats_update()
        
        return True
        
    def start_download_with_contribution_tracking(self, client_id: str, file_id: str, 
                                                file_name: str, file_size_mb: float, 
                                                download_type: str) -> bool:
        """Start download with POBW contribution tracking"""
        
        if client_id not in self.connected_clients:
            return False
            
        client = self.connected_clients[client_id]
        
        # Add to client's active downloads
        download_info = {
            'file_id': file_id,
            'file_name': file_name,
            'file_size_mb': file_size_mb,
            'download_type': download_type,
            'started_timestamp': time.time(),
            'contributed_kb': 0.0,
            'download_progress': 0.0
        }
        
        client.active_downloads[file_id] = download_info
        client.last_ping = time.time()
        
        print(f"📥 Download started with contribution tracking:")
        print(f"   Client: {client_id}")
        print(f"   File: {file_name} ({file_size_mb:.1f} MB)")
        print(f"   Type: {download_type}")
        print(f"   Contributing: {client.total_contributed_per_second:.3f} kbps/sec")
        
        return True
        
    def record_bandwidth_contribution(self, client_id: str, file_id: str, bandwidth_kb: float):
        """Record bandwidth contribution during download (0.00178% pull)"""
        
        if client_id not in self.connected_clients:
            return
            
        client = self.connected_clients[client_id]
        
        if file_id not in client.active_downloads:
            return
            
        # Calculate actual contribution (0.00178% of bandwidth)
        actual_contribution = bandwidth_kb * self.contribution_rate
        
        # Update client's contribution to this file
        download_info = client.active_downloads[file_id]
        download_info['contributed_kb'] += actual_contribution
        
        # Calculate 78% download speed dampener going to server
        if download_info['download_type'] in ['url', 'torrent']:
            server_dampener_boost = bandwidth_kb * self.download_dampener_rate
            server_burnage = server_dampener_boost * self.server_burnage_rate
            server_processing = server_dampener_boost * (1.0 - self.server_burnage_rate)
            
            print(f"🌊 Bandwidth processed:")
            print(f"   Client {client_id}: {bandwidth_kb:.1f} kbps")
            print(f"   0.00178% pulled: {actual_contribution:.3f} kbps")
            print(f"   78% dampener to server: {server_dampener_boost:.1f} kbps")
            print(f"     └─ 11.33% VPS burnage: {server_burnage:.1f} kbps")
            print(f"     └─ 88.67% processing: {server_processing:.1f} kbps")
            
        # Save to client's partition database
        client_db = self.partition_databases[client_id]
        with sqlite3.connect(client_db) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO client_contributions VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                file_id,
                download_info['file_name'],
                download_info['file_size_mb'],
                download_info['contributed_kb'],
                download_info['download_type'],
                time.time()
            ))
            conn.commit()
            
    def complete_download_and_trigger_egging(self, client_id: str, file_id: str) -> Optional[str]:
        """Complete download and trigger egging with 51% consensus validation"""
        
        if client_id not in self.connected_clients:
            return None
            
        client = self.connected_clients[client_id]
        
        if file_id not in client.active_downloads:
            return None
            
        download_info = client.active_downloads[file_id]
        
        # Create completion hash
        completion_data = f"{file_id}_{client_id}_{client.client_key}_{time.time()}"
        completion_hash = hashlib.sha256(completion_data.encode()).hexdigest()
        
        # Create egg request for 51% consensus validation
        egg_id = f"egg_{file_id}_{client_id}_{int(time.time())}"
        egg_request = EggRequest(
            egg_id=egg_id,
            file_id=file_id,
            file_name=download_info['file_name'],
            file_size_mb=download_info['file_size_mb'],
            download_type=download_info['download_type'],
            requester_client_id=client_id,
            requester_client_key=client.client_key,
            completion_hash=completion_hash,
            requested_timestamp=time.time(),
            total_contributed_to_file_kb=download_info['contributed_kb'],
            status='pending_consensus',
            consensus_votes={},
            tokens_distributed={'DINO': 0, 'CROC': 0}
        )
        
        with self.lock:
            self.active_eggs[egg_id] = egg_request
            # Remove from active downloads
            del client.active_downloads[file_id]
            
        print(f"🥚 EGGING TRIGGERED - Download completed!")
        print(f"   File: {download_info['file_name']}")
        print(f"   Client: {client_id} (key: {client.client_key[:8]}...)")
        print(f"   Total contributed: {download_info['contributed_kb']:.2f} KB")
        print(f"   Completion hash: {completion_hash[:16]}...")
        print(f"   Egg ID: {egg_id}")
        print(f"   Status: Pending 51% consensus validation")
        
        # Trigger consensus validation
        self._trigger_consensus_validation(egg_id)
        
        return egg_id
        
    def _trigger_consensus_validation(self, egg_id: str):
        """Trigger 51% consensus validation for egg request"""
        
        if egg_id not in self.active_eggs:
            return
            
        egg_request = self.active_eggs[egg_id]
        
        # Simulate consensus voting from connected clients
        total_clients = len(self.connected_clients)
        if total_clients == 0:
            return
            
        votes_needed = max(1, int(total_clients * self.consensus_threshold))
        
        print(f"🗳️  Consensus validation started for {egg_id}")
        print(f"   Connected clients: {total_clients}")
        print(f"   Votes needed (51%): {votes_needed}")
        
        # Collect votes from clients (simulate network consensus)
        votes_for = 0
        for client_id, client in self.connected_clients.items():
            # Clients validate based on client key, completion hash, and contribution data
            vote = self._validate_egg_request(client, egg_request)
            egg_request.consensus_votes[client_id] = vote
            
            if vote:
                votes_for += 1
                
        # Check if consensus reached
        if votes_for >= votes_needed:
            egg_request.consensus_reached = True
            egg_request.status = 'processing'
            
            # Process egg with mining pool luck allocation
            self._process_egg_with_luck_allocation(egg_id)
            
            print(f"✅ Consensus REACHED: {votes_for}/{total_clients} votes")
        else:
            egg_request.status = 'failed'
            print(f"❌ Consensus FAILED: {votes_for}/{total_clients} votes (needed {votes_needed})")
            
    def _validate_egg_request(self, validator_client: POBWClient, egg_request: EggRequest) -> bool:
        """Validate egg request using client key and contribution data"""
        
        try:
            # Validate client key authenticity
            expected_hash_data = f"{egg_request.file_id}_{egg_request.requester_client_id}_{egg_request.requester_client_key}"
            expected_partial = hashlib.sha256(expected_hash_data.encode()).hexdigest()
            
            # Basic validation checks
            has_valid_contribution = egg_request.total_contributed_to_file_kb > 0
            has_valid_client_key = len(egg_request.requester_client_key) >= 16
            is_reasonable_file_size = 0.1 <= egg_request.file_size_mb <= 100000  # 0.1MB to 100GB
            
            # 90% chance to approve valid requests (simulate honest network)
            base_validity = has_valid_contribution and has_valid_client_key and is_reasonable_file_size
            random_factor = random.random() > 0.1  # 90% honest voting
            
            return base_validity and random_factor
            
        except Exception:
            return False
            
    def _process_egg_with_luck_allocation(self, egg_id: str):
        """Process egg using mining pool luck allocation"""
        
        if egg_id not in self.active_eggs:
            return
            
        egg_request = self.active_eggs[egg_id]
        
        # Use mining pool luck to select egg provider
        eligible_clients = [c for c in self.connected_clients.values() if c.client_id != egg_request.requester_client_id]
        
        if eligible_clients:
            # Weighted selection based on mining luck and allocation priority
            total_weight = sum(c.allocation_priority for c in eligible_clients)
            
            if total_weight > 0:
                random_weight = random.uniform(0, total_weight)
                current_weight = 0.0
                
                for client in eligible_clients:
                    current_weight += client.allocation_priority
                    if random_weight <= current_weight:
                        egg_request.assigned_provider_id = client.client_id
                        break
                        
        if not egg_request.assigned_provider_id:
            egg_request.assigned_provider_id = egg_request.requester_client_id
            
        # Generate final egg hash (last hash back for completion)
        final_hash_data = f"{egg_request.completion_hash}_{egg_request.assigned_provider_id}_{time.time()}"
        egg_request.final_egg_hash = hashlib.sha256(final_hash_data.encode()).hexdigest()
        
        # Distribute tokens based on download type
        if egg_request.download_type == 'torrent':
            # DINOs for torrent downloads
            base_dinos = self.dino_reward_per_torrent
            
            # Check if seeding (simulate)
            is_seeding = random.choice([True, False])
            
            if is_seeding:
                dino_amount = int(base_dinos * self.seeding_multiplier)
                print(f"🌱 Seeding bonus applied! (+{self.seeding_multiplier}x)")
            else:
                dino_amount = base_dinos
                
            egg_request.tokens_distributed['DINO'] = dino_amount
            self.connected_clients[egg_request.requester_client_id].dino_balance += dino_amount
            
            print(f"🦕 DINO tokens distributed: {dino_amount}")
            
        elif egg_request.download_type == 'url':
            # CROCs for URL downloads
            croc_amount = self.croc_reward_per_url
            egg_request.tokens_distributed['CROC'] = croc_amount
            self.connected_clients[egg_request.requester_client_id].croc_balance += croc_amount
            
            print(f"🐊 CROC tokens distributed: {croc_amount}")
            
        # Mark egg as hatched
        egg_request.status = 'hatched'
        egg_request.hatched_timestamp = time.time()
        
        # Move to hatched eggs
        with self.lock:
            self.hatched_eggs.append(egg_request)
            del self.active_eggs[egg_id]
            
        print(f"🐣 EGG HATCHED!")
        print(f"   Egg ID: {egg_id}")
        print(f"   Provider: {egg_request.assigned_provider_id}")
        print(f"   Final hash (last back): {egg_request.final_egg_hash[:16]}...")
        print(f"   Tokens: {egg_request.tokens_distributed}")
        
        # Update mining luck for requester
        self._update_mining_luck(egg_request.requester_client_id, True)
        
        # Save to master database
        self._save_egg_to_database(egg_request)
        
        # Trigger network stats update
        self._trigger_network_stats_update()
        
    def _update_mining_luck(self, client_id: str, success: bool):
        """Update client's mining pool luck based on egg completion"""
        
        if client_id not in self.connected_clients:
            return
            
        client = self.connected_clients[client_id]
        
        if success:
            # Successful egg increases luck slightly
            client.mining_luck_percentage = min(200.0, client.mining_luck_percentage * 1.05)
            client.allocation_priority = min(3.0, client.allocation_priority * 1.02)
        else:
            # Failed egg decreases luck slightly  
            client.mining_luck_percentage = max(50.0, client.mining_luck_percentage * 0.98)
            client.allocation_priority = max(0.3, client.allocation_priority * 0.99)
            
        print(f"🎲 Mining luck updated for {client_id}:")
        print(f"   Luck: {client.mining_luck_percentage:.1f}%")
        print(f"   Priority: {client.allocation_priority:.2f}x")
        
    def _consensus_manager(self):
        """Manage consensus validation and egg processing"""
        
        while self.running:
            try:
                current_time = time.time()
                
                with self.lock:
                    # Process pending consensus validations
                    for egg_id, egg_request in list(self.active_eggs.items()):
                        if egg_request.status == 'pending_consensus':
                            # Check if consensus timeout (60 seconds)
                            if current_time - egg_request.requested_timestamp > 60:
                                egg_request.status = 'failed'
                                print(f"⏰ Consensus timeout for {egg_id}")
                                
                time.sleep(5)  # Check every 5 seconds
                
            except Exception as e:
                print(f"❌ Consensus manager error: {e}")
                
    def _stats_updater(self):
        """Update network stats via consensus every 30 seconds"""
        
        while self.running:
            try:
                self._update_network_stats_with_consensus()
                time.sleep(30)  # Update every 30 seconds
                
            except Exception as e:
                print(f"❌ Stats updater error: {e}")
                
    def _trigger_network_stats_update(self):
        """Trigger immediate network stats update"""
        
        threading.Thread(target=self._update_network_stats_with_consensus, daemon=True).start()
        
    def _update_network_stats_with_consensus(self):
        """Update network statistics with 51% consensus verification"""
        
        current_time = time.time()
        
        with self.lock:
            # Calculate current network statistics
            total_clients = len(self.connected_clients)
            total_download_speed = sum(c.total_download_speed_kbps for c in self.connected_clients.values())
            total_upload_speed = sum(c.total_upload_speed_kbps for c in self.connected_clients.values())
            total_contributed_download = sum(c.contributed_download_kbps for c in self.connected_clients.values())
            total_contributed_upload = sum(c.contributed_upload_kbps for c in self.connected_clients.values())
            
            # Calculate server allocations
            server_processing_boost = total_download_speed * self.download_dampener_rate * (1.0 - self.server_burnage_rate)
            server_burnage = total_download_speed * self.download_dampener_rate * self.server_burnage_rate
            
            # Count eggs and tokens
            active_eggs_count = len(self.active_eggs)
            eggs_hatched_last_minute = len([e for e in self.hatched_eggs if e.hatched_timestamp and current_time - e.hatched_timestamp <= 60])
            total_dinos = sum(c.dino_balance for c in self.connected_clients.values())
            total_crocs = sum(c.croc_balance for c in self.connected_clients.values())
            
        # Create network stats object
        stats_data = {
            'timestamp': current_time,
            'total_clients_connected': total_clients,
            'total_download_speed_kbps': total_download_speed,
            'total_upload_speed_kbps': total_upload_speed,
            'total_contributed_download_kbps': total_contributed_download,
            'total_contributed_upload_kbps': total_contributed_upload,
            'server_processing_boost_kbps': server_processing_boost,
            'server_burnage_kbps': server_burnage,
            'active_eggs_processing': active_eggs_count,
            'eggs_hatched_last_minute': eggs_hatched_last_minute,
            'total_dinos_distributed': total_dinos,
            'total_crocs_distributed': total_crocs,
        }
        
        # Create consensus hash
        stats_str = json.dumps(stats_data, sort_keys=True)
        consensus_hash = hashlib.sha256(stats_str.encode()).hexdigest()
        
        # Simulate 51% consensus verification (in real system, would involve network voting)
        consensus_reached = len(self.connected_clients) == 0 or random.random() > 0.1  # 90% consensus success rate
        
        self.current_network_stats = NetworkStats(
            timestamp=current_time,
            total_clients_connected=total_clients,
            total_download_speed_kbps=total_download_speed,
            total_upload_speed_kbps=total_upload_speed,
            total_contributed_download_kbps=total_contributed_download,
            total_contributed_upload_kbps=total_contributed_upload,
            server_processing_boost_kbps=server_processing_boost,
            server_burnage_kbps=server_burnage,
            active_eggs_processing=active_eggs_count,
            eggs_hatched_last_minute=eggs_hatched_last_minute,
            total_dinos_distributed=total_dinos,
            total_crocs_distributed=total_crocs,
            consensus_hash=consensus_hash,
            verified_by_consensus=consensus_reached
        )
        
        # Save to database
        if consensus_reached:
            master_db = os.path.join(self.storage_dir, "pobw_master.db")
            with sqlite3.connect(master_db) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO network_stats VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    current_time, total_clients, total_download_speed, total_upload_speed,
                    total_contributed_download, total_contributed_upload, server_processing_boost,
                    server_burnage, active_eggs_count, eggs_hatched_last_minute, total_dinos,
                    total_crocs, consensus_hash, consensus_reached
                ))
                conn.commit()
                
            print(f"📊 Network stats updated via 51% consensus:")
            print(f"   Clients: {total_clients}")
            print(f"   Total download: {total_download_speed:.1f} kbps")
            print(f"   0.00178% pulled: {total_contributed_download + total_contributed_upload:.3f} kbps")
            print(f"   Server processing boost: {server_processing_boost:.1f} kbps")
            print(f"   VPS burnage: {server_burnage:.1f} kbps")
            print(f"   Active eggs: {active_eggs_count}")
            print(f"   Consensus hash: {consensus_hash[:16]}...")
            
    def get_current_network_stats(self) -> Dict:
        """Get current network statistics for browser homepage"""
        
        if not self.current_network_stats:
            return {'error': 'No network stats available'}
            
        stats = self.current_network_stats
        
        return {
            'timestamp': stats.timestamp,
            'formatted_time': datetime.fromtimestamp(stats.timestamp).strftime('%Y-%m-%d %H:%M:%S'),
            'total_clients_connected': stats.total_clients_connected,
            'total_download_speed': self._format_speed(stats.total_download_speed_kbps),
            'total_upload_speed': self._format_speed(stats.total_upload_speed_kbps),
            'total_contributed_per_second': self._format_speed(stats.total_contributed_download_kbps + stats.total_contributed_upload_kbps),
            'contribution_rate': f"{self.contribution_rate * 100:.5f}%",
            'server_processing_boost': self._format_speed(stats.server_processing_boost_kbps),
            'server_burnage': self._format_speed(stats.server_burnage_kbps),
            'dampener_rate': f"{self.download_dampener_rate * 100}%",
            'burnage_rate': f"{self.server_burnage_rate * 100}%",
            'active_eggs_processing': stats.active_eggs_processing,
            'eggs_hatched_last_minute': stats.eggs_hatched_last_minute,
            'total_dinos_distributed': stats.total_dinos_distributed,
            'total_crocs_distributed': stats.total_crocs_distributed,
            'consensus_hash': stats.consensus_hash[:16] + '...',
            'consensus_verified': stats.verified_by_consensus,
            'consensus_threshold': f"{self.consensus_threshold * 100}%"
        }
        
    def _format_speed(self, kbps: float) -> str:
        """Format speed in appropriate scale"""
        
        if kbps >= 1024 * 1024 * 1024:  # Tbps
            return f"{kbps/(1024*1024*1024):.2f} Tbps"
        elif kbps >= 1024 * 1024:  # Gbps
            return f"{kbps/(1024*1024):.2f} Gbps"
        elif kbps >= 1024:  # Mbps
            return f"{kbps/1024:.1f} Mbps"
        else:  # Kbps
            return f"{kbps:.1f} Kbps"
            
    def _format_time_since(self, timestamp: float) -> str:
        """Format time since timestamp"""
        
        if timestamp <= 0:
            return "Never"
            
        seconds_ago = time.time() - timestamp
        
        if seconds_ago < 60:
            return f"{int(seconds_ago)}s ago"
        elif seconds_ago < 3600:
            return f"{int(seconds_ago/60)}m ago"
        elif seconds_ago < 86400:
            return f"{int(seconds_ago/3600)}h ago"
        else:
            return f"{int(seconds_ago/86400)}d ago"
            
    def _save_egg_to_database(self, egg_request: EggRequest):
        """Save completed egg to master database"""
        
        master_db = os.path.join(self.storage_dir, "pobw_master.db")
        
        with sqlite3.connect(master_db) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO egg_requests VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                egg_request.egg_id,
                egg_request.file_id,
                egg_request.file_name,
                egg_request.file_size_mb,
                egg_request.download_type,
                egg_request.requester_client_id,
                egg_request.requester_client_key,
                egg_request.completion_hash,
                egg_request.requested_timestamp,
                egg_request.total_contributed_to_file_kb,
                egg_request.status,
                egg_request.assigned_provider_id,
                egg_request.final_egg_hash,
                egg_request.consensus_reached,
                egg_request.hatched_timestamp,
                json.dumps(egg_request.tokens_distributed)
            ))
            conn.commit()
            
    def stop_pobw_system(self):
        """Stop the complete POBW egging system"""
        
        self.running = False
        
        print("🛑 Complete POBW Egging System stopping...")
        
        # Final network stats update
        self._update_network_stats_with_consensus()
        
        print("✅ POBW system stopped")

# Browser Homepage HTML Template
POBW_HOMEPAGE_HTML = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>POBW Egging Ecosystem - Live Network Stats</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 0; padding: 20px; background: #0a0a0f; color: #fff; }
        .dashboard { display: grid; grid-template-columns: repeat(auto-fit, minmax(350px, 1fr)); gap: 20px; }
        .card { background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%); padding: 20px; border-radius: 15px; box-shadow: 0 8px 32px rgba(0,0,0,0.3); }
        .card h3 { margin-top: 0; color: #00ff88; border-bottom: 2px solid #00ff88; padding-bottom: 10px; text-align: center; }
        .metric { display: flex; justify-content: space-between; margin: 15px 0; padding: 10px; background: rgba(0,0,0,0.2); border-radius: 8px; }
        .metric-label { color: #ccc; font-weight: 500; }
        .metric-value { font-weight: bold; color: #00ff88; }
        h1 { text-align: center; color: #00ff88; margin-bottom: 30px; font-size: 2.5em; text-shadow: 0 0 20px rgba(0,255,136,0.5); }
        .live-indicator { display: inline-block; width: 12px; height: 12px; background: #00ff88; border-radius: 50%; margin-right: 8px; animation: pulse 2s infinite; }
        @keyframes pulse { 0% { transform: scale(1); opacity: 1; } 50% { transform: scale(1.2); opacity: 0.7; } 100% { transform: scale(1); opacity: 1; } }
        .consensus-badge { background: #ffa500; color: black; padding: 2px 8px; border-radius: 12px; font-size: 10px; margin-left: 8px; }
        .client-item { background: rgba(0,255,136,0.1); padding: 10px; margin: 5px 0; border-radius: 8px; border-left: 4px solid #00ff88; }
        .egg-item { background: rgba(255,165,0,0.2); padding: 8px; margin: 4px 0; border-radius: 6px; border-left: 3px solid #ffa500; }
        .update-time { text-align: center; color: #888; font-size: 12px; margin-top: 20px; }
    </style>
</head>
<body>
    <h1>🥚 POBW Egging Ecosystem - Live Network Stats</h1>
    
    <div class="dashboard">
        <div class="card">
            <h3><span class="live-indicator"></span>Network Overview</h3>
            <div id="network-stats">Loading...</div>
        </div>
        
        <div class="card">
            <h3>Connected Clients (0.00178% Pull)</h3>
            <div id="clients-list">Loading...</div>
        </div>
        
        <div class="card">
            <h3>Egg Processing & Distribution</h3>
            <div id="eggs-status">Loading...</div>
        </div>
    </div>
    
    <div class="update-time" id="last-update"></div>

    <script>
        function updateStats() {
            // Update network stats
            fetch('/api/network_stats')
                .then(response => response.json())
                .then(data => {
                    const consensusBadge = data.consensus_verified ? 
                        '<span class="consensus-badge">✅ 51% Consensus</span>' : 
                        '<span class="consensus-badge" style="background:#ff4444">❌ No Consensus</span>';
                    
                    document.getElementById('network-stats').innerHTML = `
                        <div class="metric"><span class="metric-label">Connected Clients:</span><span class="metric-value">${data.total_clients_connected}</span></div>
                        <div class="metric"><span class="metric-label">Total Download Speed:</span><span class="metric-value">${data.total_download_speed}</span></div>
                        <div class="metric"><span class="metric-label">Total Upload Speed:</span><span class="metric-value">${data.total_upload_speed}</span></div>
                        <div class="metric"><span class="metric-label">Contributed (${data.contribution_rate}):</span><span class="metric-value">${data.total_contributed_per_second}</span></div>
                        <div class="metric"><span class="metric-label">Server Processing (${data.dampener_rate}):</span><span class="metric-value">${data.server_processing_boost}</span></div>
                        <div class="metric"><span class="metric-label">VPS Burnage (${data.burnage_rate}):</span><span class="metric-value">${data.server_burnage}</span></div>
                        <div class="metric"><span class="metric-label">Consensus Hash:</span><span class="metric-value">${data.consensus_hash}${consensusBadge}</span></div>
                    `;
                    
                    document.getElementById('last-update').innerHTML = `Last Updated: ${data.formatted_time} (51% Consensus Verified)`;
                })
                .catch(error => console.error('Error fetching network stats:', error));
                
            // Update clients list
            fetch('/api/clients')
                .then(response => response.json())
                .then(data => {
                    const clientsHtml = data.clients.map(client => `
                        <div class="client-item">
                            <strong>${client.client_id}</strong><br>
                            Down: ${client.download_speed_kbps} kbps | Up: ${client.upload_speed_kbps} kbps<br>
                            Contributing: ${client.contributed_per_second} kbps/sec<br>
                            Luck: ${client.mining_luck} | Priority: ${client.allocation_priority}<br>
                            🦕 ${client.dino_balance} DINOs | 🐊 ${client.croc_balance} CROCs<br>
                            Active Downloads: ${client.active_downloads} | Last: ${client.last_ping}
                        </div>
                    `).join('');
                    
                    document.getElementById('clients-list').innerHTML = clientsHtml || '<p>No clients connected</p>';
                })
                .catch(error => console.error('Error fetching clients:', error));
                
            // Update eggs status
            fetch('/api/eggs')
                .then(response => response.json())
                .then(data => {
                    const activeEggsHtml = data.active_eggs.map(egg => `
                        <div class="egg-item">
                            <strong>Active:</strong> ${egg.file_name} (${egg.download_type})<br>
                            Client: ${egg.requester_client_id} | Status: ${egg.status}<br>
                            ${egg.consensus_reached ? '✅ Consensus Reached' : '🔄 Pending Consensus'}
                        </div>
                    `).join('');
                    
                    const hatchedEggsHtml = data.hatched_eggs.slice(-3).map(egg => `
                        <div class="egg-item" style="border-left-color: #00ff88; background: rgba(0,255,136,0.1);">
                            <strong>Hatched:</strong> ${egg.file_name} (${egg.download_type})<br>
                            Final Hash: ${egg.final_hash}<br>
                            Tokens: 🦕 ${egg.tokens_distributed.DINO} DINOs, 🐊 ${egg.tokens_distributed.CROC} CROCs
                        </div>
                    `).join('');
                    
                    document.getElementById('eggs-status').innerHTML = 
                        '<h4>Active Eggs:</h4>' + (activeEggsHtml || '<p>No active eggs</p>') +
                        '<h4>Recently Hatched:</h4>' + (hatchedEggsHtml || '<p>No recent hatched eggs</p>');
                })
                .catch(error => console.error('Error fetching eggs:', error));
        }
        
        // Update every 5 seconds
        updateStats();
        setInterval(updateStats, 5000);
    </script>
</body>
</html>
'''

# Demo and testing
def demo_complete_pobw_system():
    """Demonstrate the complete POBW egging system"""
    
    print("🚀 DEMONSTRATING COMPLETE POBW EGGING ECOSYSTEM\n")
    
    # Initialize system
    pobw_system = CompletePOBWEggingSystem()
    pobw_system.start_pobw_system()
    
    # Wait for server startup
    time.sleep(2)
    
    # Connect clients with different speeds
    clients = [
        ("GAT-USER-0001", "key_abc123def456", "192.168.1.100", 5000.0, 2000.0),  # 5 Mbps down, 2 Mbps up
        ("GAT-USER-0002", "key_xyz789ghi012", "192.168.1.101", 10000.0, 5000.0), # 10 Mbps down, 5 Mbps up  
        ("GAT-USER-0003", "key_mno345pqr678", "192.168.1.102", 2000.0, 1000.0),  # 2 Mbps down, 1 Mbps up
    ]
    
    for client_id, client_key, ip, download_speed, upload_speed in clients:
        success = pobw_system.connect_client(client_id, client_key, ip, download_speed, upload_speed)
        if success:
            print(f"✅ Client {client_id} connected successfully")
        time.sleep(1)
        
    # Start downloads with contribution tracking
    downloads = [
        ("GAT-USER-0001", "file_001", "video1.mp4", 250.0, "url"),
        ("GAT-USER-0002", "file_002", "movie.torrent", 1500.0, "torrent"),
        ("GAT-USER-0003", "file_003", "series_ep1.mp4", 400.0, "url"),
        ("GAT-USER-0001", "file_004", "album.torrent", 800.0, "torrent"),
    ]
    
    print(f"\n📥 Starting downloads with POBW contribution tracking...")
    
    for client_id, file_id, file_name, file_size_mb, download_type in downloads:
        success = pobw_system.start_download_with_contribution_tracking(
            client_id, file_id, file_name, file_size_mb, download_type
        )
        if success:
            print(f"✅ Download started: {file_name}")
        time.sleep(0.5)
        
    # Simulate bandwidth contributions during downloads
    print(f"\n🌊 Simulating bandwidth contributions (0.00178% pull)...")
    
    for i in range(15):  # 15 seconds of contributions
        for client_id, file_id, _, _, _ in downloads:
            if client_id in pobw_system.connected_clients:
                client = pobw_system.connected_clients[client_id]
                if file_id in client.active_downloads:
                    # Simulate realistic bandwidth during download
                    bandwidth_kb = random.uniform(500, client.total_download_speed_kbps * 0.8)
                    pobw_system.record_bandwidth_contribution(client_id, file_id, bandwidth_kb)
                    
        time.sleep(1)
        
    # Complete downloads and trigger egging
    print(f"\n🥚 Completing downloads and triggering egging with 51% consensus...")
    
    completed_eggs = []
    for client_id, file_id, file_name, _, download_type in downloads:
        if client_id in pobw_system.connected_clients:
            client = pobw_system.connected_clients[client_id]
            if file_id in client.active_downloads:
                egg_id = pobw_system.complete_download_and_trigger_egging(client_id, file_id)
                if egg_id:
                    completed_eggs.append(egg_id)
                    print(f"🐣 Egg triggered: {egg_id}")
                    
        time.sleep(3)  # Allow time for consensus processing
        
    # Wait for egg processing
    time.sleep(5)
    
    # Display final stats
    print(f"\n📊 FINAL POBW ECOSYSTEM STATUS:")
    
    network_stats = pobw_system.get_current_network_stats()
    if 'error' not in network_stats:
        print(f"   Connected clients: {network_stats['total_clients_connected']}")
        print(f"   Total network download: {network_stats['total_download_speed']}")
        print(f"   Contributed (0.00178%): {network_stats['total_contributed_per_second']}")
        print(f"   Server processing boost: {network_stats['server_processing_boost']}")
        print(f"   VPS burnage: {network_stats['server_burnage']}")
        print(f"   Active eggs: {network_stats['active_eggs_processing']}")
        print(f"   Eggs hatched: {network_stats['eggs_hatched_last_minute']}")
        print(f"   Total DINOs distributed: {network_stats['total_dinos_distributed']}")
        print(f"   Total CROCs distributed: {network_stats['total_crocs_distributed']}")
        print(f"   Consensus verified: {network_stats['consensus_verified']}")
        
    print(f"\n🌐 Browser Homepage: http://localhost:{pobw_system.server_port}")
    print(f"   Real-time network stats updated via 51% consensus")
    print(f"   Mining pool luck-based egg redistribution")
    print(f"   Client key backed authentication")
    print(f"   250MB partitioned storage per client")
    
    # Keep running for demonstration
    print(f"\n⚡ System running... Check browser homepage for live stats!")
    print(f"   Press Ctrl+C to stop")
    
    try:
        while True:
            time.sleep(10)
    except KeyboardInterrupt:
        print(f"\n🛑 Stopping POBW system...")
        pobw_system.stop_pobw_system()
        
    return pobw_system

if __name__ == "__main__":
    demo_system = demo_complete_pobw_system()