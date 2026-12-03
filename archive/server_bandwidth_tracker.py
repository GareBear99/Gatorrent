#!/usr/bin/env python3
"""
Server-Side Bandwidth Tracking System for POBW
Monitors actual upload/download kbps from clients contributing 0.001% bandwidth
"""

import time
import threading
import sqlite3
import json
import socket
import struct
from datetime import datetime, timedelta
from collections import defaultdict, deque
import logging
from typing import Dict, List, Tuple, Optional
import hashlib
import uuid

class BandwidthMetrics:
    """Tracks bandwidth metrics for a client"""
    def __init__(self, client_id: str):
        self.client_id = client_id
        self.upload_bytes = 0
        self.download_bytes = 0
        self.upload_samples = deque(maxlen=60)  # 1 minute of samples
        self.download_samples = deque(maxlen=60)
        self.last_update = time.time()
        self.session_start = time.time()
        
    def add_upload_bytes(self, bytes_count: int):
        """Add uploaded bytes"""
        now = time.time()
        self.upload_bytes += bytes_count
        self.upload_samples.append((now, bytes_count))
        self.last_update = now
        
    def add_download_bytes(self, bytes_count: int):
        """Add downloaded bytes"""
        now = time.time()
        self.download_bytes += bytes_count
        self.download_samples.append((now, bytes_count))
        self.last_update = now
        
    def get_upload_kbps(self) -> float:
        """Calculate current upload speed in kbps"""
        return self._calculate_kbps(self.upload_samples)
        
    def get_download_kbps(self) -> float:
        """Calculate current download speed in kbps"""
        return self._calculate_kbps(self.download_samples)
        
    def _calculate_kbps(self, samples: deque) -> float:
        """Calculate kbps from byte samples"""
        if len(samples) < 2:
            return 0.0
            
        now = time.time()
        # Only consider samples from last 10 seconds for real-time calculation
        recent_samples = [(timestamp, bytes_count) for timestamp, bytes_count in samples 
                         if now - timestamp <= 10.0]
        
        if len(recent_samples) < 2:
            return 0.0
            
        total_bytes = sum(bytes_count for _, bytes_count in recent_samples)
        time_span = recent_samples[-1][0] - recent_samples[0][0]
        
        if time_span <= 0:
            return 0.0
            
        # Convert to kbps (bytes/sec * 8 / 1000)
        return (total_bytes / time_span) * 8 / 1000
        
    def get_total_kbytes(self) -> Tuple[float, float]:
        """Get total upload/download in kilobytes"""
        return self.upload_bytes / 1000, self.download_bytes / 1000
        
    def get_session_duration(self) -> float:
        """Get session duration in seconds"""
        return time.time() - self.session_start

class ServerBandwidthTracker:
    """Server-side bandwidth tracking for POBW clients"""
    
    def __init__(self, db_path: str = "bandwidth_tracking.db", port: int = 8881):
        self.db_path = db_path
        self.port = port
        self.clients: Dict[str, BandwidthMetrics] = {}
        self.running = False
        self.server_thread = None
        self.stats_thread = None
        self.server_socket = None
        
        # Setup logging
        logging.basicConfig(level=logging.INFO)
        self.logger = logging.getLogger(__name__)
        
        # Initialize database
        self._init_database()
        
        # POBW requirements
        self.target_contribution_rate = 0.00001  # 0.001% as decimal
        self.minimum_session_duration = 30  # seconds
        
    def _init_database(self):
        """Initialize SQLite database for bandwidth tracking"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bandwidth_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL,
                session_start TIMESTAMP,
                session_end TIMESTAMP,
                total_upload_bytes INTEGER,
                total_download_bytes INTEGER,
                avg_upload_kbps REAL,
                avg_download_kbps REAL,
                contribution_rate REAL,
                qualified_for_pobw BOOLEAN,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS bandwidth_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                client_id TEXT NOT NULL,
                timestamp TIMESTAMP,
                upload_bytes INTEGER,
                download_bytes INTEGER,
                upload_kbps REAL,
                download_kbps REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
        
    def start_server(self):
        """Start the bandwidth tracking server"""
        if self.running:
            return
            
        self.running = True
        self.server_thread = threading.Thread(target=self._run_server, daemon=True)
        self.stats_thread = threading.Thread(target=self._stats_collector, daemon=True)
        
        self.server_thread.start()
        self.stats_thread.start()
        
        self.logger.info(f"Bandwidth tracking server started on port {self.port}")
        
    def stop_server(self):
        """Stop the bandwidth tracking server"""
        self.running = False
        if self.server_socket:
            self.server_socket.close()
        self.logger.info("Bandwidth tracking server stopped")
        
    def _run_server(self):
        """Run the TCP server to receive bandwidth data from clients"""
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(('0.0.0.0', self.port))
            self.server_socket.listen(10)
            
            self.logger.info(f"Listening for bandwidth data on port {self.port}")
            
            while self.running:
                try:
                    self.server_socket.settimeout(1.0)
                    client_socket, address = self.server_socket.accept()
                    threading.Thread(
                        target=self._handle_client,
                        args=(client_socket, address),
                        daemon=True
                    ).start()
                except socket.timeout:
                    continue
                except OSError:
                    if self.running:
                        self.logger.error("Server socket error")
                    break
                    
        except Exception as e:
            self.logger.error(f"Server error: {e}")
            
    def _handle_client(self, client_socket: socket.socket, address: Tuple[str, int]):
        """Handle individual client connection for bandwidth data"""
        try:
            # Receive client identification
            data = client_socket.recv(1024)
            if not data:
                return
                
            client_info = json.loads(data.decode())
            client_id = client_info.get('client_id')
            
            if not client_id:
                client_id = f"{address[0]}:{address[1]}:{int(time.time())}"
                
            self.logger.info(f"Client connected: {client_id} from {address}")
            
            # Initialize client metrics if new
            if client_id not in self.clients:
                self.clients[client_id] = BandwidthMetrics(client_id)
                
            # Send acknowledgment
            response = {"status": "connected", "client_id": client_id}
            client_socket.send(json.dumps(response).encode())
            
            # Receive bandwidth data continuously
            while self.running:
                try:
                    client_socket.settimeout(5.0)
                    data = client_socket.recv(1024)
                    if not data:
                        break
                        
                    bandwidth_data = json.loads(data.decode())
                    self._process_bandwidth_data(client_id, bandwidth_data)
                    
                except socket.timeout:
                    continue
                except json.JSONDecodeError:
                    self.logger.warning(f"Invalid JSON from client {client_id}")
                    continue
                    
        except Exception as e:
            self.logger.error(f"Client handler error: {e}")
        finally:
            client_socket.close()
            self.logger.info(f"Client disconnected: {client_id if 'client_id' in locals() else address}")
            
    def _process_bandwidth_data(self, client_id: str, data: Dict):
        """Process incoming bandwidth data from client"""
        try:
            upload_bytes = data.get('upload_bytes', 0)
            download_bytes = data.get('download_bytes', 0)
            
            if client_id in self.clients:
                metrics = self.clients[client_id]
                
                if upload_bytes > 0:
                    metrics.add_upload_bytes(upload_bytes)
                    
                if download_bytes > 0:
                    metrics.add_download_bytes(download_bytes)
                    
        except Exception as e:
            self.logger.error(f"Error processing bandwidth data: {e}")
            
    def _stats_collector(self):
        """Collect and store bandwidth statistics periodically"""
        while self.running:
            try:
                self._collect_stats()
                time.sleep(5)  # Collect stats every 5 seconds
            except Exception as e:
                self.logger.error(f"Stats collector error: {e}")
                
    def _collect_stats(self):
        """Collect current bandwidth statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        current_time = datetime.now()
        
        for client_id, metrics in self.clients.items():
            upload_kbps = metrics.get_upload_kbps()
            download_kbps = metrics.get_download_kbps()
            
            # Store sample in database
            cursor.execute('''
                INSERT INTO bandwidth_samples 
                (client_id, timestamp, upload_bytes, download_bytes, upload_kbps, download_kbps)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (client_id, current_time, metrics.upload_bytes, metrics.download_bytes, 
                  upload_kbps, download_kbps))
                  
        conn.commit()
        conn.close()
        
    def get_active_clients(self) -> List[Dict]:
        """Get list of currently active clients contributing bandwidth"""
        active_clients = []
        current_time = time.time()
        
        for client_id, metrics in self.clients.items():
            # Consider client active if updated within last 30 seconds
            if current_time - metrics.last_update <= 30:
                upload_kbps = metrics.get_upload_kbps()
                download_kbps = metrics.get_download_kbps()
                total_kbps = upload_kbps + download_kbps
                
                # Check if meeting minimum contribution rate
                session_duration = metrics.get_session_duration()
                qualified = (session_duration >= self.minimum_session_duration and 
                           total_kbps > 0)
                
                total_upload_kb, total_download_kb = metrics.get_total_kbytes()
                
                active_clients.append({
                    'client_id': client_id,
                    'upload_kbps': round(upload_kbps, 2),
                    'download_kbps': round(download_kbps, 2),
                    'total_kbps': round(total_kbps, 2),
                    'total_upload_kb': round(total_upload_kb, 2),
                    'total_download_kb': round(total_download_kb, 2),
                    'session_duration': round(session_duration, 1),
                    'qualified_for_pobw': qualified,
                    'last_seen': metrics.last_update
                })
                
        return active_clients
        
    def get_qualified_clients_count(self) -> int:
        """Get count of clients qualified for POBW rewards"""
        active_clients = self.get_active_clients()
        return len([client for client in active_clients if client['qualified_for_pobw']])
        
    def get_total_bandwidth_stats(self) -> Dict:
        """Get total bandwidth statistics across all clients"""
        total_upload_kbps = 0
        total_download_kbps = 0
        total_clients = 0
        qualified_clients = 0
        
        for client_id, metrics in self.clients.items():
            if time.time() - metrics.last_update <= 30:  # Active clients only
                total_upload_kbps += metrics.get_upload_kbps()
                total_download_kbps += metrics.get_download_kbps()
                total_clients += 1
                
                if metrics.get_session_duration() >= self.minimum_session_duration:
                    qualified_clients += 1
                    
        return {
            'total_upload_kbps': round(total_upload_kbps, 2),
            'total_download_kbps': round(total_download_kbps, 2),
            'total_bandwidth_kbps': round(total_upload_kbps + total_download_kbps, 2),
            'active_clients': total_clients,
            'qualified_clients': qualified_clients,
            'server_allocation_kbps': round((total_upload_kbps + total_download_kbps) * 0.1133, 2)  # 11.33%
        }
        
    def cleanup_old_data(self, days: int = 7):
        """Clean up old bandwidth data"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cutoff_date = datetime.now() - timedelta(days=days)
        
        cursor.execute('DELETE FROM bandwidth_samples WHERE created_at < ?', (cutoff_date,))
        cursor.execute('DELETE FROM bandwidth_sessions WHERE created_at < ?', (cutoff_date,))
        
        conn.commit()
        conn.close()
        
        self.logger.info(f"Cleaned up bandwidth data older than {days} days")

class MockBandwidthClient:
    """Mock client for testing bandwidth tracking"""
    
    def __init__(self, client_id: str = None, server_host: str = "localhost", server_port: int = 8881):
        self.client_id = client_id or str(uuid.uuid4())
        self.server_host = server_host
        self.server_port = server_port
        self.socket = None
        self.running = False
        self.thread = None
        
    def connect_and_stream(self, duration: int = 60):
        """Connect to server and stream bandwidth data"""
        self.running = True
        self.thread = threading.Thread(target=self._stream_data, args=(duration,), daemon=True)
        self.thread.start()
        
    def _stream_data(self, duration: int):
        """Stream simulated bandwidth data to server"""
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.connect((self.server_host, self.server_port))
            
            # Send client identification
            client_info = {"client_id": self.client_id}
            self.socket.send(json.dumps(client_info).encode())
            
            # Receive acknowledgment
            response = self.socket.recv(1024)
            print(f"Client {self.client_id}: Connected to server")
            
            start_time = time.time()
            
            while self.running and (time.time() - start_time) < duration:
                # Simulate bandwidth contribution (0.001% of typical home connection)
                # Assume 100 Mbps home connection = 12.5 MB/s
                # 0.001% = 0.125 KB/s = 125 bytes/second
                
                upload_bytes = int(60 + (time.time() % 30))  # 60-90 bytes/sec
                download_bytes = int(65 + (time.time() % 25))  # 65-90 bytes/sec
                
                bandwidth_data = {
                    "upload_bytes": upload_bytes,
                    "download_bytes": download_bytes,
                    "timestamp": time.time()
                }
                
                self.socket.send(json.dumps(bandwidth_data).encode())
                time.sleep(1)  # Send data every second
                
        except Exception as e:
            print(f"Client {self.client_id} error: {e}")
        finally:
            if self.socket:
                self.socket.close()
            print(f"Client {self.client_id}: Disconnected")
            
    def stop(self):
        """Stop the client"""
        self.running = False

def main():
    """Demo of server-side bandwidth tracking"""
    print("=== Server-Side Bandwidth Tracking Demo ===\n")
    
    # Initialize and start bandwidth tracker
    tracker = ServerBandwidthTracker()
    tracker.start_server()
    
    print("✓ Bandwidth tracking server started")
    time.sleep(2)
    
    # Start mock clients
    clients = []
    for i in range(3):
        client = MockBandwidthClient(f"client_{i+1}")
        client.connect_and_stream(duration=30)
        clients.append(client)
        time.sleep(1)
        
    print("✓ Started 3 mock clients contributing bandwidth")
    print("\n--- Monitoring bandwidth for 20 seconds ---\n")
    
    # Monitor for 20 seconds
    for i in range(4):
        time.sleep(5)
        
        stats = tracker.get_total_bandwidth_stats()
        active_clients = tracker.get_active_clients()
        
        print(f"Sample {i+1}:")
        print(f"  Total Upload: {stats['total_upload_kbps']} kbps")
        print(f"  Total Download: {stats['total_download_kbps']} kbps") 
        print(f"  Combined: {stats['total_bandwidth_kbps']} kbps")
        print(f"  Active Clients: {stats['active_clients']}")
        print(f"  Qualified for POBW: {stats['qualified_clients']}")
        print(f"  Server Allocation (11.33%): {stats['server_allocation_kbps']} kbps")
        
        if active_clients:
            print("  Client Details:")
            for client in active_clients[:2]:  # Show first 2 clients
                print(f"    {client['client_id']}: "
                      f"{client['upload_kbps']}↑ {client['download_kbps']}↓ kbps "
                      f"({'✓' if client['qualified_for_pobw'] else '✗'} POBW)")
        print()
        
    # Stop clients
    for client in clients:
        client.stop()
        
    print("=== Final Statistics ===")
    final_stats = tracker.get_total_bandwidth_stats()
    print(f"Total server bandwidth tracked: {final_stats['total_bandwidth_kbps']} kbps")
    print(f"Bandwidth allocated to server operations: {final_stats['server_allocation_kbps']} kbps")
    print(f"Clients qualified for POBW rewards: {final_stats['qualified_clients']}")
    
    tracker.stop_server()
    print("\n✓ Server-side bandwidth tracking demo completed")

if __name__ == "__main__":
    main()