#!/usr/bin/env python3
"""
Server-Backed Client Contribution System
- Links contributions to client ID
- Server-backed persistence and verification
- Homepage display integration
- Per-file and total contribution tracking
- Real-time sync with VPS server
"""

import time
import json
import sqlite3
import os
import requests
import threading
from typing import Dict, List, Optional
from dataclasses import dataclass
from datetime import datetime

@dataclass
class ClientContribution:
    """Server-backed client contribution data"""
    client_id: str
    total_contributed_kb: float
    total_contributed_mb: float
    total_contributed_gb: float
    total_contributed_tb: float
    files_contributed_to: int
    total_download_sessions: int
    first_contribution_time: float
    last_contribution_time: float
    server_verified: bool
    last_server_sync: float
    
    def get_total_display(self) -> str:
        """Get human-readable total contribution"""
        if self.total_contributed_tb >= 1.0:
            return f"{self.total_contributed_tb:.2f} TB"
        elif self.total_contributed_gb >= 1.0:
            return f"{self.total_contributed_gb:.2f} GB"
        elif self.total_contributed_mb >= 1.0:
            return f"{self.total_contributed_mb:.1f} MB"
        else:
            return f"{self.total_contributed_kb:.1f} KB"

@dataclass
class FileContributionRecord:
    """Per-file contribution record"""
    client_id: str
    file_id: str
    file_name: str
    file_size_mb: float
    contributed_kb: float
    contribution_percentage: float
    download_type: str  # 'url' or 'torrent'
    started_time: float
    last_update_time: float
    completed: bool
    server_verified: bool

class ServerBackedContributionSystem:
    """Manages client contributions with server backing"""
    
    def __init__(self, server_url: str = "http://localhost:5000", db_path: str = "client_contributions.db"):
        self.server_url = server_url
        self.db_path = db_path
        
        # Local storage
        self.client_contributions: Dict[str, ClientContribution] = {}
        self.file_contributions: Dict[str, Dict[str, FileContributionRecord]] = {}  # file_id -> client_id -> record
        
        # Configuration
        self.contribution_rate = 0.0000178  # 0.00178%
        self.sync_interval = 30  # Sync with server every 30 seconds
        self.last_server_sync = 0
        
        # Threading
        self.sync_thread = None
        self.running = False
        self.lock = threading.Lock()
        
        self._initialize_database()
        self._load_local_data()
        
        print("🌐 Server-Backed Client Contribution System Initialized")
        print(f"   Server URL: {self.server_url}")
        print(f"   Contribution rate: {self.contribution_rate * 100:.5f}%")
        print(f"   Sync interval: {self.sync_interval}s")
        
    def _initialize_database(self):
        """Initialize local SQLite database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Client contributions table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS client_contributions (
                    client_id TEXT PRIMARY KEY,
                    total_contributed_kb REAL,
                    total_contributed_mb REAL,
                    total_contributed_gb REAL,
                    total_contributed_tb REAL,
                    files_contributed_to INTEGER,
                    total_download_sessions INTEGER,
                    first_contribution_time REAL,
                    last_contribution_time REAL,
                    server_verified BOOLEAN,
                    last_server_sync REAL
                )
            ''')
            
            # File contributions table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS file_contributions (
                    client_id TEXT,
                    file_id TEXT,
                    file_name TEXT,
                    file_size_mb REAL,
                    contributed_kb REAL,
                    contribution_percentage REAL,
                    download_type TEXT,
                    started_time REAL,
                    last_update_time REAL,
                    completed BOOLEAN,
                    server_verified BOOLEAN,
                    PRIMARY KEY (client_id, file_id)
                )
            ''')
            
            conn.commit()
            
    def _load_local_data(self):
        """Load data from local database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # Load client contributions
            cursor.execute('SELECT * FROM client_contributions')
            for row in cursor.fetchall():
                client_contribution = ClientContribution(*row)
                self.client_contributions[client_contribution.client_id] = client_contribution
                
            # Load file contributions
            cursor.execute('SELECT * FROM file_contributions')
            for row in cursor.fetchall():
                file_record = FileContributionRecord(*row)
                if file_record.file_id not in self.file_contributions:
                    self.file_contributions[file_record.file_id] = {}
                self.file_contributions[file_record.file_id][file_record.client_id] = file_record
                
        print(f"📊 Loaded {len(self.client_contributions)} client records and {len(self.file_contributions)} file records")
        
    def start_background_sync(self):
        """Start background server sync thread"""
        if self.running:
            return
            
        self.running = True
        self.sync_thread = threading.Thread(target=self._sync_loop, daemon=True)
        self.sync_thread.start()
        print("🔄 Background server sync started")
        
    def stop_background_sync(self):
        """Stop background server sync"""
        self.running = False
        if self.sync_thread:
            self.sync_thread.join(timeout=5)
        print("🛑 Background server sync stopped")
        
    def _sync_loop(self):
        """Background sync loop"""
        while self.running:
            try:
                current_time = time.time()
                if current_time - self.last_server_sync >= self.sync_interval:
                    self._sync_with_server()
                    self.last_server_sync = current_time
                    
                time.sleep(5)  # Check every 5 seconds
                
            except Exception as e:
                print(f"❌ Sync loop error: {e}")
                time.sleep(10)  # Wait longer on error
                
    def record_contribution(self, client_id: str, file_id: str, file_name: str, 
                          file_size_mb: float, bandwidth_kb: float, download_type: str):
        """Record a bandwidth contribution for a specific client and file"""
        with self.lock:
            # Calculate actual contribution based on 0.00178% rate
            actual_contribution_kb = bandwidth_kb * self.contribution_rate
            
            # Initialize client record if needed
            if client_id not in self.client_contributions:
                self.client_contributions[client_id] = ClientContribution(
                    client_id=client_id,
                    total_contributed_kb=0.0,
                    total_contributed_mb=0.0,
                    total_contributed_gb=0.0,
                    total_contributed_tb=0.0,
                    files_contributed_to=0,
                    total_download_sessions=0,
                    first_contribution_time=time.time(),
                    last_contribution_time=time.time(),
                    server_verified=False,
                    last_server_sync=0
                )
                
            client_record = self.client_contributions[client_id]
            
            # Initialize file record if needed
            if file_id not in self.file_contributions:
                self.file_contributions[file_id] = {}
                
            if client_id not in self.file_contributions[file_id]:
                self.file_contributions[file_id][client_id] = FileContributionRecord(
                    client_id=client_id,
                    file_id=file_id,
                    file_name=file_name,
                    file_size_mb=file_size_mb,
                    contributed_kb=0.0,
                    contribution_percentage=0.0,
                    download_type=download_type,
                    started_time=time.time(),
                    last_update_time=time.time(),
                    completed=False,
                    server_verified=False
                )
                client_record.files_contributed_to += 1
                
            file_record = self.file_contributions[file_id][client_id]
            
            # Update file contribution
            file_record.contributed_kb += actual_contribution_kb
            file_record.contribution_percentage = (file_record.contributed_kb / (file_size_mb * 1024)) * 100
            file_record.last_update_time = time.time()
            
            # Update client total contribution
            client_record.total_contributed_kb += actual_contribution_kb
            client_record.total_contributed_mb = client_record.total_contributed_kb / 1024
            client_record.total_contributed_gb = client_record.total_contributed_mb / 1024
            client_record.total_contributed_tb = client_record.total_contributed_gb / 1024
            client_record.last_contribution_time = time.time()
            client_record.server_verified = False  # Mark for server sync
            
            # Save to local database
            self._save_client_contribution(client_record)
            self._save_file_contribution(file_record)
            
            print(f"📊 Recorded contribution: {client_id}")
            print(f"   File: {file_name}")
            print(f"   This file: {file_record.contributed_kb:.1f} KB ({file_record.contribution_percentage:.2f}%)")
            print(f"   Total client: {client_record.get_total_display()}")
            
    def complete_file_download(self, client_id: str, file_id: str) -> bool:
        """Mark file download as completed"""
        with self.lock:
            if file_id in self.file_contributions and client_id in self.file_contributions[file_id]:
                file_record = self.file_contributions[file_id][client_id]
                file_record.completed = True
                file_record.last_update_time = time.time()
                file_record.server_verified = False  # Mark for server sync
                
                # Update client session count
                if client_id in self.client_contributions:
                    self.client_contributions[client_id].total_download_sessions += 1
                    self.client_contributions[client_id].server_verified = False
                    
                self._save_file_contribution(file_record)
                self._save_client_contribution(self.client_contributions[client_id])
                
                print(f"✅ File download completed: {file_record.file_name}")
                print(f"   Client {client_id} contributed: {file_record.contributed_kb:.1f} KB total")
                return True
                
        return False
        
    def get_client_contribution_for_homepage(self, client_id: str) -> Dict:
        """Get client contribution data for homepage display"""
        with self.lock:
            if client_id not in self.client_contributions:
                return {
                    'client_id': client_id,
                    'total_contribution': '0 KB',
                    'total_contributed_kb': 0.0,
                    'files_contributed_to': 0,
                    'download_sessions': 0,
                    'server_verified': False,
                    'last_sync': 'Never',
                    'active_files': 0,
                    'completed_files': 0
                }
                
            client_record = self.client_contributions[client_id]
            
            # Count active and completed files for this client
            active_files = 0
            completed_files = 0
            for file_contributions in self.file_contributions.values():
                if client_id in file_contributions:
                    if file_contributions[client_id].completed:
                        completed_files += 1
                    else:
                        active_files += 1
                        
            return {
                'client_id': client_id,
                'total_contribution': client_record.get_total_display(),
                'total_contributed_kb': client_record.total_contributed_kb,
                'files_contributed_to': client_record.files_contributed_to,
                'download_sessions': client_record.total_download_sessions,
                'server_verified': client_record.server_verified,
                'last_sync': self._format_time_since(client_record.last_server_sync) if client_record.last_server_sync > 0 else 'Never',
                'active_files': active_files,
                'completed_files': completed_files,
                'first_contribution': self._format_time_since(client_record.first_contribution_time),
                'last_contribution': self._format_time_since(client_record.last_contribution_time)
            }
            
    def get_all_clients_for_homepage(self) -> List[Dict]:
        """Get all client contributions for homepage display"""
        current_time = time.time()
        homepage_clients = []
        
        with self.lock:
            for client_id in self.client_contributions.keys():
                client_data = self.get_client_contribution_for_homepage(client_id)
                
                # Only show clients that have contributed within last 5 minutes for "active" status
                last_contribution_time = self.client_contributions[client_id].last_contribution_time
                is_recently_active = (current_time - last_contribution_time) <= 300  # 5 minutes
                
                client_data['recently_active'] = is_recently_active
                homepage_clients.append(client_data)
                
        # Sort by most recent contribution first
        homepage_clients.sort(key=lambda x: self.client_contributions[x['client_id']].last_contribution_time, reverse=True)
        
        return homepage_clients
        
    def _sync_with_server(self):
        """Sync client contributions with server"""
        try:
            # Prepare sync data
            sync_data = {
                'timestamp': time.time(),
                'clients': {}
            }
            
            with self.lock:
                for client_id, client_record in self.client_contributions.items():
                    if not client_record.server_verified:  # Only sync unverified data
                        sync_data['clients'][client_id] = {
                            'total_contributed_kb': client_record.total_contributed_kb,
                            'files_contributed_to': client_record.files_contributed_to,
                            'download_sessions': client_record.total_download_sessions,
                            'first_contribution_time': client_record.first_contribution_time,
                            'last_contribution_time': client_record.last_contribution_time
                        }
                        
            if not sync_data['clients']:
                return  # Nothing to sync
                
            # Send to server
            response = requests.post(
                f"{self.server_url}/api/sync_contributions",
                json=sync_data,
                timeout=10
            )
            
            if response.status_code == 200:
                server_response = response.json()
                
                # Mark synced clients as verified
                with self.lock:
                    for client_id in sync_data['clients'].keys():
                        if client_id in self.client_contributions:
                            self.client_contributions[client_id].server_verified = True
                            self.client_contributions[client_id].last_server_sync = time.time()
                            self._save_client_contribution(self.client_contributions[client_id])
                            
                print(f"✅ Synced contributions for {len(sync_data['clients'])} clients with server")
                
            else:
                print(f"❌ Server sync failed: {response.status_code}")
                
        except requests.RequestException as e:
            print(f"🌐 Server sync failed (connection): {e}")
        except Exception as e:
            print(f"❌ Server sync error: {e}")
            
    def _save_client_contribution(self, client_record: ClientContribution):
        """Save client contribution to local database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO client_contributions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                client_record.client_id, client_record.total_contributed_kb, client_record.total_contributed_mb,
                client_record.total_contributed_gb, client_record.total_contributed_tb, client_record.files_contributed_to,
                client_record.total_download_sessions, client_record.first_contribution_time,
                client_record.last_contribution_time, client_record.server_verified, client_record.last_server_sync
            ))
            conn.commit()
            
    def _save_file_contribution(self, file_record: FileContributionRecord):
        """Save file contribution to local database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO file_contributions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                file_record.client_id, file_record.file_id, file_record.file_name,
                file_record.file_size_mb, file_record.contributed_kb, file_record.contribution_percentage,
                file_record.download_type, file_record.started_time, file_record.last_update_time,
                file_record.completed, file_record.server_verified
            ))
            conn.commit()
            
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
            
    def get_system_stats(self) -> Dict:
        """Get system statistics"""
        with self.lock:
            total_clients = len(self.client_contributions)
            total_contributed_tb = sum(c.total_contributed_tb for c in self.client_contributions.values())
            total_files = sum(len(files) for files in self.file_contributions.values())
            verified_clients = len([c for c in self.client_contributions.values() if c.server_verified])
            
            return {
                'total_clients': total_clients,
                'total_contributed_tb': total_contributed_tb,
                'total_files_tracked': total_files,
                'server_verified_clients': verified_clients,
                'last_server_sync': self._format_time_since(self.last_server_sync)
            }

# Mock server endpoint for testing
class MockContributionServer:
    """Mock server for testing contribution sync"""
    
    def __init__(self):
        self.client_data = {}
        
    def sync_contributions(self, data):
        """Mock endpoint for syncing contributions"""
        timestamp = data.get('timestamp', time.time())
        clients = data.get('clients', {})
        
        for client_id, client_data in clients.items():
            self.client_data[client_id] = {
                **client_data,
                'server_timestamp': timestamp,
                'verified': True
            }
            
        return {'status': 'success', 'synced_clients': len(clients)}

# Demo and testing
def demo_server_backed_contributions():
    """Demonstrate server-backed contribution system"""
    print("🚀 DEMONSTRATING SERVER-BACKED CONTRIBUTION SYSTEM\n")
    
    # Initialize system
    contribution_system = ServerBackedContributionSystem()
    contribution_system.start_background_sync()
    
    # Simulate client contributions
    clients_and_files = [
        ("GAT-USER-0001", "file_001", "video1.mp4", 250.0, "url"),
        ("GAT-USER-0002", "file_002", "movie.torrent", 1500.0, "torrent"),
        ("GAT-USER-0001", "file_003", "series_ep1.mp4", 400.0, "url"),  # Same client, different file
        ("GAT-USER-0003", "file_004", "album.torrent", 800.0, "torrent")
    ]
    
    # Record contributions
    for client_id, file_id, file_name, size_mb, d_type in clients_and_files:
        print(f"📥 Starting contribution tracking: {client_id} -> {file_name}")
        
        # Simulate bandwidth contributions over time
        for i in range(5):
            bandwidth_kb = random.uniform(200, 800)
            contribution_system.record_contribution(
                client_id, file_id, file_name, size_mb, bandwidth_kb, d_type
            )
            time.sleep(0.3)
            
        # Complete some downloads
        if random.choice([True, False]):
            contribution_system.complete_file_download(client_id, file_id)
            
        time.sleep(0.5)
        
    # Show homepage data
    print(f"\n🏠 HOMEPAGE CLIENT CONTRIBUTION DISPLAY:")
    homepage_clients = contribution_system.get_all_clients_for_homepage()
    
    for client_data in homepage_clients:
        status = "🟢 ACTIVE" if client_data['recently_active'] else "🔶 IDLE"
        sync_status = "✅ SYNCED" if client_data['server_verified'] else "🔄 SYNCING"
        
        print(f"   {client_data['client_id']}: {client_data['total_contribution']} {status} {sync_status}")
        print(f"      Files: {client_data['active_files']} active, {client_data['completed_files']} completed")
        print(f"      Sessions: {client_data['download_sessions']}, Last: {client_data['last_contribution']}")
        
    # Show system stats
    stats = contribution_system.get_system_stats()
    print(f"\n📊 SYSTEM STATISTICS:")
    print(f"   Total clients: {stats['total_clients']}")
    print(f"   Total contributed: {stats['total_contributed_tb']:.4f} TB")
    print(f"   Files tracked: {stats['total_files_tracked']}")
    print(f"   Server verified: {stats['server_verified_clients']}/{stats['total_clients']}")
    
    # Wait for server sync
    time.sleep(3)
    contribution_system.stop_background_sync()
    
    return contribution_system

if __name__ == "__main__":
    import random
    system = demo_server_backed_contributions()