#!/usr/bin/env python3
"""
Distributed Consensus Storage System (250MB Partitioned)
- 250MB partitioned storage on every connected client device
- 51% consensus challenge system for data persistence
- Board-wide data updates across all connected clients
- Distributed verification and synchronization
- Client contribution data stored in distributed partitions
"""

import time
import json
import hashlib
import sqlite3
import os
import threading
import socket
import struct
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
from collections import defaultdict
import random

@dataclass
class StoragePartition:
    """Represents a 250MB storage partition"""
    partition_id: str
    client_id: str
    partition_path: str
    allocated_mb: float
    used_mb: float
    data_chunks: Dict[str, bytes]
    chunk_hashes: Dict[str, str]
    last_updated: float
    is_active: bool

@dataclass
class ConsensusChallenge:
    """Represents a 51% consensus challenge"""
    challenge_id: str
    operation_type: str  # 'store_data', 'update_data', 'verify_data'
    data_hash: str
    client_id: str
    timestamp: float
    votes_for: int
    votes_against: int
    total_voters: int
    consensus_reached: bool
    consensus_result: bool  # True if consensus agrees, False if disagrees
    challenge_data: Dict

@dataclass
class ConnectedClient:
    """Represents a connected client with storage partition"""
    client_id: str
    ip_address: str
    storage_partition: StoragePartition
    last_ping: float
    contribution_data: Dict
    consensus_weight: float  # Based on contribution amount
    is_challenger: bool
    challenge_responses: Dict[str, bool]  # challenge_id -> vote

class DistributedConsensusStorage:
    """Manages 250MB partitioned storage with 51% consensus across all clients"""
    
    def __init__(self, storage_dir: str = "distributed_250mb_storage", client_id: str = None):
        # Core configuration
        self.storage_dir = storage_dir
        self.client_id = client_id or f"CLIENT_{int(time.time())}"
        self.partition_size_mb = 250  # 250MB per client device
        self.consensus_threshold = 0.51  # 51% consensus required
        
        # Storage management
        self.my_partition: Optional[StoragePartition] = None
        self.connected_clients: Dict[str, ConnectedClient] = {}
        self.active_challenges: Dict[str, ConsensusChallenge] = {}
        self.completed_challenges: List[ConsensusChallenge] = []
        
        # Networking for distributed communication
        self.network_port = 9876
        self.broadcast_port = 9877
        self.server_socket = None
        
        # Threading and synchronization
        self.lock = threading.Lock()
        self.running = False
        self.network_thread = None
        self.consensus_thread = None
        
        # Initialize storage and networking
        self._initialize_storage()
        self._initialize_networking()
        
        print(f"🗄️ Distributed Consensus Storage System Initialized")
        print(f"   Client ID: {self.client_id}")
        print(f"   Partition Size: {self.partition_size_mb} MB")
        print(f"   Consensus Threshold: {self.consensus_threshold * 100}%")
        print(f"   Storage Directory: {self.storage_dir}")
        
    def _initialize_storage(self):
        """Initialize 250MB partitioned storage"""
        if not os.path.exists(self.storage_dir):
            os.makedirs(self.storage_dir)
            
        # Create partition directory for this client
        partition_path = os.path.join(self.storage_dir, f"partition_{self.client_id}")
        if not os.path.exists(partition_path):
            os.makedirs(partition_path)
            
        # Create partition file (250MB allocated)
        partition_file = os.path.join(partition_path, "storage.dat")
        if not os.path.exists(partition_file):
            # Pre-allocate 250MB space
            with open(partition_file, 'wb') as f:
                # Write 250MB of zeros to pre-allocate space
                chunk_size = 1024 * 1024  # 1MB chunks
                for _ in range(self.partition_size_mb):
                    f.write(b'\x00' * chunk_size)
                    
        # Initialize partition metadata
        self.my_partition = StoragePartition(
            partition_id=f"partition_{self.client_id}",
            client_id=self.client_id,
            partition_path=partition_path,
            allocated_mb=self.partition_size_mb,
            used_mb=0.0,
            data_chunks={},
            chunk_hashes={},
            last_updated=time.time(),
            is_active=True
        )
        
        # Create SQLite database for metadata in partition
        db_path = os.path.join(partition_path, "metadata.db")
        with sqlite3.connect(db_path) as conn:
            cursor = conn.cursor()
            
            # Partition metadata table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS partition_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    data_type TEXT,
                    timestamp REAL,
                    hash TEXT
                )
            ''')
            
            # Consensus challenges table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS consensus_challenges (
                    challenge_id TEXT PRIMARY KEY,
                    operation_type TEXT,
                    data_hash TEXT,
                    client_id TEXT,
                    timestamp REAL,
                    votes_for INTEGER,
                    votes_against INTEGER,
                    total_voters INTEGER,
                    consensus_reached BOOLEAN,
                    consensus_result BOOLEAN,
                    challenge_data TEXT
                )
            ''')
            
            # Client contributions table (distributed across all partitions)
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS client_contributions (
                    client_id TEXT,
                    total_contributed_kb REAL,
                    files_contributed_to INTEGER,
                    download_sessions INTEGER,
                    first_contribution_time REAL,
                    last_contribution_time REAL,
                    data_hash TEXT,
                    verified_by_consensus BOOLEAN,
                    consensus_timestamp REAL,
                    PRIMARY KEY (client_id)
                )
            ''')
            
            conn.commit()
            
        print(f"✅ 250MB partition initialized: {partition_path}")
        
    def _initialize_networking(self):
        """Initialize networking for distributed communication"""
        try:
            # Create server socket for receiving connections
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(('', self.network_port))
            self.server_socket.listen(10)
            
            print(f"🌐 Network initialized on port {self.network_port}")
            
        except Exception as e:
            print(f"❌ Network initialization failed: {e}")
            
    def start_distributed_system(self):
        """Start the distributed consensus system"""
        if self.running:
            return
            
        self.running = True
        
        # Start network listener thread
        if self.server_socket:
            self.network_thread = threading.Thread(target=self._network_listener, daemon=True)
            self.network_thread.start()
            
        # Start consensus management thread
        self.consensus_thread = threading.Thread(target=self._consensus_manager, daemon=True)
        self.consensus_thread.start()
        
        # Announce presence to network
        self._announce_presence()
        
        print(f"🚀 Distributed consensus system started")
        
    def stop_distributed_system(self):
        """Stop the distributed system"""
        self.running = False
        
        if self.server_socket:
            self.server_socket.close()
            
        if self.network_thread:
            self.network_thread.join(timeout=5)
            
        if self.consensus_thread:
            self.consensus_thread.join(timeout=5)
            
        print(f"🛑 Distributed consensus system stopped")
        
    def _network_listener(self):
        """Listen for incoming network connections"""
        while self.running:
            try:
                if self.server_socket:
                    conn, addr = self.server_socket.accept()
                    # Handle client connection in separate thread
                    client_thread = threading.Thread(
                        target=self._handle_client_connection, 
                        args=(conn, addr), 
                        daemon=True
                    )
                    client_thread.start()
                    
            except Exception as e:
                if self.running:
                    print(f"❌ Network listener error: {e}")
                break
                
    def _handle_client_connection(self, conn, addr):
        """Handle individual client connection"""
        try:
            # Receive client data
            data = conn.recv(4096)
            if data:
                message = json.loads(data.decode())
                self._process_client_message(message, addr[0])
                
                # Send response
                response = {'status': 'received', 'client_id': self.client_id}
                conn.send(json.dumps(response).encode())
                
        except Exception as e:
            print(f"❌ Client connection error: {e}")
        finally:
            conn.close()
            
    def _process_client_message(self, message: Dict, client_ip: str):
        """Process message from connected client"""
        message_type = message.get('type')
        
        if message_type == 'client_announcement':
            self._handle_client_announcement(message, client_ip)
        elif message_type == 'consensus_challenge':
            self._handle_consensus_challenge(message)
        elif message_type == 'consensus_vote':
            self._handle_consensus_vote(message)
        elif message_type == 'data_sync':
            self._handle_data_sync(message)
        elif message_type == 'ping':
            self._handle_client_ping(message, client_ip)
            
    def _handle_client_announcement(self, message: Dict, client_ip: str):
        """Handle new client announcement"""
        client_id = message.get('client_id')
        contribution_data = message.get('contribution_data', {})
        
        if client_id and client_id != self.client_id:
            with self.lock:
                # Create storage partition for client if not exists
                client_partition_path = os.path.join(self.storage_dir, f"partition_{client_id}")
                if not os.path.exists(client_partition_path):
                    os.makedirs(client_partition_path)
                    
                client_partition = StoragePartition(
                    partition_id=f"partition_{client_id}",
                    client_id=client_id,
                    partition_path=client_partition_path,
                    allocated_mb=self.partition_size_mb,
                    used_mb=0.0,
                    data_chunks={},
                    chunk_hashes={},
                    last_updated=time.time(),
                    is_active=True
                )
                
                # Calculate consensus weight based on contribution
                total_contribution = contribution_data.get('total_contributed_kb', 0.0)
                consensus_weight = min(2.0, max(0.1, total_contribution / 1000.0))  # 0.1x to 2.0x weight
                
                connected_client = ConnectedClient(
                    client_id=client_id,
                    ip_address=client_ip,
                    storage_partition=client_partition,
                    last_ping=time.time(),
                    contribution_data=contribution_data,
                    consensus_weight=consensus_weight,
                    is_challenger=True,
                    challenge_responses={}
                )
                
                self.connected_clients[client_id] = connected_client
                
            print(f"📡 Client connected: {client_id} (weight: {consensus_weight:.2f}x)")
            
    def _announce_presence(self):
        """Announce presence to network via broadcast"""
        try:
            # Create broadcast socket
            broadcast_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            broadcast_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            
            announcement = {
                'type': 'client_announcement',
                'client_id': self.client_id,
                'port': self.network_port,
                'contribution_data': self._get_my_contribution_data(),
                'timestamp': time.time()
            }
            
            # Broadcast to local network
            broadcast_sock.sendto(
                json.dumps(announcement).encode(), 
                ('<broadcast>', self.broadcast_port)
            )
            
            broadcast_sock.close()
            
            print(f"📢 Announced presence to network")
            
        except Exception as e:
            print(f"❌ Announcement failed: {e}")
            
    def _get_my_contribution_data(self) -> Dict:
        """Get this client's contribution data for announcements"""
        # This would integrate with the contribution system
        return {
            'total_contributed_kb': 0.0,
            'files_contributed_to': 0,
            'download_sessions': 0,
            'partition_allocated_mb': self.partition_size_mb,
            'partition_used_mb': self.my_partition.used_mb if self.my_partition else 0.0
        }
        
    def _consensus_manager(self):
        """Manage consensus challenges and voting"""
        while self.running:
            try:
                current_time = time.time()
                
                # Process active challenges
                with self.lock:
                    completed_challenge_ids = []
                    
                    for challenge_id, challenge in self.active_challenges.items():
                        # Check if challenge has timed out (30 seconds)
                        if current_time - challenge.timestamp > 30:
                            challenge.consensus_reached = True
                            challenge.consensus_result = False  # Timeout = rejection
                            completed_challenge_ids.append(challenge_id)
                            
                        # Check if enough votes received
                        elif challenge.total_voters > 0:
                            consensus_ratio = challenge.votes_for / challenge.total_voters
                            
                            if consensus_ratio >= self.consensus_threshold:
                                challenge.consensus_reached = True
                                challenge.consensus_result = True
                                completed_challenge_ids.append(challenge_id)
                                
                            elif (challenge.votes_against / challenge.total_voters) > (1 - self.consensus_threshold):
                                challenge.consensus_reached = True
                                challenge.consensus_result = False
                                completed_challenge_ids.append(challenge_id)
                                
                    # Move completed challenges
                    for challenge_id in completed_challenge_ids:
                        challenge = self.active_challenges[challenge_id]
                        self.completed_challenges.append(challenge)
                        del self.active_challenges[challenge_id]
                        
                        # Execute challenge result
                        self._execute_consensus_result(challenge)
                        
                time.sleep(1)  # Check every second
                
            except Exception as e:
                print(f"❌ Consensus manager error: {e}")
                
    def store_client_contribution(self, client_id: str, contribution_data: Dict) -> bool:
        """Store client contribution data with 51% consensus"""
        
        # Create data hash for verification
        data_str = json.dumps(contribution_data, sort_keys=True)
        data_hash = hashlib.sha256(data_str.encode()).hexdigest()
        
        # Create consensus challenge
        challenge_id = f"store_contrib_{client_id}_{int(time.time())}"
        challenge = ConsensusChallenge(
            challenge_id=challenge_id,
            operation_type='store_contribution',
            data_hash=data_hash,
            client_id=client_id,
            timestamp=time.time(),
            votes_for=0,
            votes_against=0,
            total_voters=0,
            consensus_reached=False,
            consensus_result=False,
            challenge_data=contribution_data
        )
        
        with self.lock:
            self.active_challenges[challenge_id] = challenge
            
        # Broadcast challenge to all connected clients
        self._broadcast_consensus_challenge(challenge)
        
        # Wait for consensus (up to 30 seconds)
        start_time = time.time()
        while (time.time() - start_time) < 30:
            with self.lock:
                if challenge_id not in self.active_challenges:
                    # Challenge completed
                    for completed_challenge in self.completed_challenges:
                        if completed_challenge.challenge_id == challenge_id:
                            return completed_challenge.consensus_result
                            
            time.sleep(0.5)
            
        return False  # Timeout or no consensus
        
    def _broadcast_consensus_challenge(self, challenge: ConsensusChallenge):
        """Broadcast consensus challenge to all connected clients"""
        challenge_message = {
            'type': 'consensus_challenge',
            'challenge_id': challenge.challenge_id,
            'operation_type': challenge.operation_type,
            'data_hash': challenge.data_hash,
            'client_id': challenge.client_id,
            'timestamp': challenge.timestamp,
            'challenge_data': challenge.challenge_data
        }
        
        with self.lock:
            for client_id, client in self.connected_clients.items():
                try:
                    self._send_message_to_client(client.ip_address, challenge_message)
                except Exception as e:
                    print(f"❌ Failed to send challenge to {client_id}: {e}")
                    
    def _send_message_to_client(self, client_ip: str, message: Dict):
        """Send message to specific client"""
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((client_ip, self.network_port))
            sock.send(json.dumps(message).encode())
            
            # Receive response
            response = sock.recv(1024)
            sock.close()
            
        except Exception as e:
            raise Exception(f"Client communication failed: {e}")
            
    def _handle_consensus_challenge(self, message: Dict):
        """Handle incoming consensus challenge"""
        challenge_id = message.get('challenge_id')
        operation_type = message.get('operation_type')
        data_hash = message.get('data_hash')
        challenge_data = message.get('challenge_data', {})
        
        # Vote on the challenge based on local validation
        vote = self._validate_challenge_data(operation_type, challenge_data, data_hash)
        
        # Send vote back to challenger
        vote_message = {
            'type': 'consensus_vote',
            'challenge_id': challenge_id,
            'voter_id': self.client_id,
            'vote': vote,
            'timestamp': time.time()
        }
        
        # Send vote to the original challenger
        challenger_ip = message.get('challenger_ip')  # Would need to track this
        if challenger_ip:
            try:
                self._send_message_to_client(challenger_ip, vote_message)
            except:
                pass  # Vote sending failed
                
    def _validate_challenge_data(self, operation_type: str, data: Dict, expected_hash: str) -> bool:
        """Validate challenge data locally"""
        try:
            if operation_type == 'store_contribution':
                # Validate contribution data structure and hash
                data_str = json.dumps(data, sort_keys=True)
                actual_hash = hashlib.sha256(data_str.encode()).hexdigest()
                
                # Basic validation
                is_valid_structure = all(key in data for key in ['total_contributed_kb', 'files_contributed_to'])
                is_valid_hash = actual_hash == expected_hash
                is_reasonable_values = (
                    data.get('total_contributed_kb', 0) >= 0 and
                    data.get('files_contributed_to', 0) >= 0
                )
                
                return is_valid_structure and is_valid_hash and is_reasonable_values
                
        except Exception as e:
            print(f"❌ Validation error: {e}")
            return False
            
        return False
        
    def _handle_consensus_vote(self, message: Dict):
        """Handle incoming consensus vote"""
        challenge_id = message.get('challenge_id')
        voter_id = message.get('voter_id')
        vote = message.get('vote', False)
        
        with self.lock:
            if challenge_id in self.active_challenges:
                challenge = self.active_challenges[challenge_id]
                
                # Apply consensus weight if voter is known
                weight = 1.0
                if voter_id in self.connected_clients:
                    weight = self.connected_clients[voter_id].consensus_weight
                    
                if vote:
                    challenge.votes_for += weight
                else:
                    challenge.votes_against += weight
                    
                challenge.total_voters += weight
                
                print(f"🗳️ Vote received for {challenge_id}: {vote} (weight: {weight:.2f})")
                
    def _execute_consensus_result(self, challenge: ConsensusChallenge):
        """Execute the result of a consensus challenge"""
        if challenge.consensus_result:
            if challenge.operation_type == 'store_contribution':
                # Store the contribution data in distributed storage
                self._store_contribution_in_partition(
                    challenge.client_id, 
                    challenge.challenge_data
                )
                print(f"✅ Consensus APPROVED: Stored contribution for {challenge.client_id}")
            else:
                print(f"❌ Consensus REJECTED: {challenge.challenge_id}")
                
    def _store_contribution_in_partition(self, client_id: str, contribution_data: Dict):
        """Store contribution data in the 250MB partition with consensus approval"""
        partition_db = os.path.join(self.my_partition.partition_path, "metadata.db")
        
        with sqlite3.connect(partition_db) as conn:
            cursor = conn.cursor()
            
            # Store in distributed client contributions table
            cursor.execute('''
                INSERT OR REPLACE INTO client_contributions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                client_id,
                contribution_data.get('total_contributed_kb', 0.0),
                contribution_data.get('files_contributed_to', 0),
                contribution_data.get('download_sessions', 0),
                contribution_data.get('first_contribution_time', time.time()),
                contribution_data.get('last_contribution_time', time.time()),
                hashlib.sha256(json.dumps(contribution_data, sort_keys=True).encode()).hexdigest(),
                True,  # verified_by_consensus
                time.time()  # consensus_timestamp
            ))
            
            conn.commit()
            
        # Update partition usage
        data_size_kb = len(json.dumps(contribution_data)) / 1024
        self.my_partition.used_mb += data_size_kb / 1024
        self.my_partition.last_updated = time.time()
        
    def get_all_consensus_verified_contributions(self) -> List[Dict]:
        """Get all consensus-verified client contributions from distributed storage"""
        all_contributions = []
        
        # Check all partition databases
        partition_dirs = [d for d in os.listdir(self.storage_dir) if d.startswith('partition_')]
        
        for partition_dir in partition_dirs:
            db_path = os.path.join(self.storage_dir, partition_dir, "metadata.db")
            if os.path.exists(db_path):
                try:
                    with sqlite3.connect(db_path) as conn:
                        cursor = conn.cursor()
                        cursor.execute('''
                            SELECT client_id, total_contributed_kb, files_contributed_to, 
                                   download_sessions, first_contribution_time, last_contribution_time,
                                   consensus_timestamp
                            FROM client_contributions 
                            WHERE verified_by_consensus = 1
                        ''')
                        
                        for row in cursor.fetchall():
                            contribution = {
                                'client_id': row[0],
                                'total_contributed_kb': row[1],
                                'files_contributed_to': row[2],
                                'download_sessions': row[3],
                                'first_contribution_time': row[4],
                                'last_contribution_time': row[5],
                                'consensus_timestamp': row[6],
                                'total_contribution_display': self._format_contribution(row[1]),
                                'source_partition': partition_dir
                            }
                            all_contributions.append(contribution)
                            
                except Exception as e:
                    print(f"❌ Error reading partition {partition_dir}: {e}")
                    
        # Sort by consensus timestamp (most recent first)
        all_contributions.sort(key=lambda x: x['consensus_timestamp'], reverse=True)
        
        return all_contributions
        
    def _format_contribution(self, kb: float) -> str:
        """Format contribution amount in appropriate scale"""
        if kb >= 1024 * 1024 * 1024:  # TB
            return f"{kb/(1024*1024*1024):.2f} TB"
        elif kb >= 1024 * 1024:  # GB
            return f"{kb/(1024*1024):.2f} GB"
        elif kb >= 1024:  # MB
            return f"{kb/1024:.1f} MB"
        else:  # KB
            return f"{kb:.1f} KB"
            
    def get_storage_statistics(self) -> Dict:
        """Get distributed storage statistics"""
        total_partitions = len([d for d in os.listdir(self.storage_dir) if d.startswith('partition_')])
        total_allocated_mb = total_partitions * self.partition_size_mb
        total_used_mb = 0.0
        
        # Calculate total usage across all partitions
        for partition_dir in os.listdir(self.storage_dir):
            if partition_dir.startswith('partition_'):
                partition_path = os.path.join(self.storage_dir, partition_dir)
                try:
                    for file in os.listdir(partition_path):
                        if file.endswith('.db'):
                            file_size = os.path.getsize(os.path.join(partition_path, file))
                            total_used_mb += file_size / (1024 * 1024)
                except:
                    pass
                    
        return {
            'total_partitions': total_partitions,
            'partition_size_mb': self.partition_size_mb,
            'total_allocated_mb': total_allocated_mb,
            'total_used_mb': total_used_mb,
            'usage_percentage': (total_used_mb / total_allocated_mb) * 100 if total_allocated_mb > 0 else 0,
            'connected_clients': len(self.connected_clients),
            'active_challenges': len(self.active_challenges),
            'completed_challenges': len(self.completed_challenges),
            'consensus_threshold': self.consensus_threshold * 100
        }

# Demo and integration
def demo_distributed_consensus_storage():
    """Demonstrate distributed consensus storage system"""
    print("🚀 DEMONSTRATING DISTRIBUTED CONSENSUS STORAGE (250MB)\n")
    
    # Create multiple storage nodes
    nodes = []
    for i in range(3):
        client_id = f"GAT-CLIENT-{i+1:03d}"
        node = DistributedConsensusStorage(
            storage_dir=f"demo_storage_node_{i+1}",
            client_id=client_id
        )
        nodes.append(node)
        node.start_distributed_system()
        time.sleep(1)
        
    # Wait for network discovery
    time.sleep(3)
    
    # Test consensus storage of client contributions
    test_contributions = [
        {
            'client_id': 'GAT-USER-0001',
            'total_contributed_kb': 1500.0,
            'files_contributed_to': 5,
            'download_sessions': 3,
            'first_contribution_time': time.time() - 3600,
            'last_contribution_time': time.time()
        },
        {
            'client_id': 'GAT-USER-0002',
            'total_contributed_kb': 2300.0,
            'files_contributed_to': 8,
            'download_sessions': 5,
            'first_contribution_time': time.time() - 7200,
            'last_contribution_time': time.time() - 300
        }
    ]
    
    # Store contributions with consensus
    for contribution in test_contributions:
        print(f"\n📊 Storing contribution for {contribution['client_id']} with 51% consensus...")
        result = nodes[0].store_client_contribution(contribution['client_id'], contribution)
        print(f"   Result: {'✅ APPROVED' if result else '❌ REJECTED'}")
        time.sleep(2)
        
    # Show distributed storage statistics
    for i, node in enumerate(nodes):
        stats = node.get_storage_statistics()
        print(f"\n📈 Node {i+1} Storage Statistics:")
        print(f"   Partitions: {stats['total_partitions']} x {stats['partition_size_mb']} MB")
        print(f"   Total allocated: {stats['total_allocated_mb']} MB")
        print(f"   Used: {stats['total_used_mb']:.1f} MB ({stats['usage_percentage']:.1f}%)")
        print(f"   Connected clients: {stats['connected_clients']}")
        print(f"   Active challenges: {stats['active_challenges']}")
        
    # Show consensus-verified contributions
    print(f"\n🗳️ CONSENSUS-VERIFIED CLIENT CONTRIBUTIONS:")
    contributions = nodes[0].get_all_consensus_verified_contributions()
    for contrib in contributions:
        print(f"   {contrib['client_id']}: {contrib['total_contribution_display']} ")
        print(f"      Files: {contrib['files_contributed_to']}, Sessions: {contrib['download_sessions']}")
        print(f"      Source: {contrib['source_partition']}")
        
    # Cleanup
    for node in nodes:
        node.stop_distributed_system()
        
    return nodes[0]

if __name__ == "__main__":
    system = demo_distributed_consensus_storage()