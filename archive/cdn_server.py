#!/usr/bin/env python3
"""
Simple CDN Server for Bandwidth Contribution System
Handles bandwidth contributions from clients and coordinates content delivery.
"""

import socket
import threading
import json
import time
import os
from datetime import datetime
from typing import Dict, List, Set


class ContributionServer:
    """Server to manage bandwidth contributions from clients"""
    
    def __init__(self, host='localhost', port=8080):
        self.host = host
        self.port = port
        self.running = False
        
        # Client management
        self.connected_clients: Dict[str, dict] = {}  # client_id -> client_info
        self.client_sockets: Dict[str, socket.socket] = {}  # client_id -> socket
        
        # Content delivery
        self.content_cache = {}  # file_hash -> content_data
        self.download_requests = []  # pending download requests
        
        # Statistics
        self.total_bandwidth_contributed = 0.0
        self.active_transfers = 0
        
        # Torrent bandwidth tracking
        self.total_torrent_siphoned = 0.0
        self.active_torrent_downloads = 0
        self.active_torrent_seeding_dirs = 0
        self.torrent_boost_pool = 0.0  # Available bandwidth for GaTorrent speed boost
        
    def start(self):
        """Start the contribution server"""
        self.running = True
        
        # Create server socket
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(100)  # Allow many connections
        
        print(f"🌐 CDN Server started on {self.host}:{self.port}")
        print("📡 Ready to accept bandwidth contributions...")
        
        # Start background tasks
        threading.Thread(target=self._stats_reporter, daemon=True).start()
        threading.Thread(target=self._content_manager, daemon=True).start()
        
        # Accept client connections
        try:
            while self.running:
                try:
                    client_socket, addr = self.server_socket.accept()
                    print(f"📱 New connection from {addr}")
                    
                    # Handle client in separate thread
                    client_thread = threading.Thread(
                        target=self._handle_client,
                        args=(client_socket, addr),
                        daemon=True
                    )
                    client_thread.start()
                    
                except socket.error as e:
                    if self.running:
                        print(f"❌ Socket error: {e}")
                    break
                    
        except KeyboardInterrupt:
            print("\\n🛑 Server shutdown requested...")
        finally:
            self.stop()
    
    def stop(self):
        """Stop the contribution server"""
        self.running = False
        
        # Close all client connections
        for client_id, sock in self.client_sockets.items():
            try:
                sock.close()
            except:
                pass
        
        # Close server socket
        try:
            self.server_socket.close()
        except:
            pass
        
        print("✅ Server stopped")
    
    def _handle_client(self, client_socket, addr):
        """Handle individual client connection"""
        client_id = None
        
        try:
            client_socket.settimeout(5.0)
            
            # Receive initial client info
            data = client_socket.recv(4096)
            if not data:
                return
                
            client_info = json.loads(data.decode().strip())
            client_id = client_info.get('client_id')
            
            if not client_id:
                print(f"❌ No client ID from {addr}")
                return
            
            # Store client info
            self.connected_clients[client_id] = {
                'info': client_info,
                'addr': addr,
                'connected_at': datetime.now(),
                'bytes_served': 0,
                'last_activity': time.time()
            }
            self.client_sockets[client_id] = client_socket
            
            total_contribution_mbps = client_info.get('total_contribution_mbps', 0)
            base_contribution_mbps = client_info.get('base_contribution_mbps', 0)
            bonus_contribution_mbps = client_info.get('bonus_contribution_mbps', 0)
            torrent_siphoned_mbps = client_info.get('torrent_siphoned_mbps', 0)
            upload_mbps = client_info.get('upload_speed_mbps', 0)
            active_downloads = client_info.get('active_torrent_downloads', 0)
            active_seeding = client_info.get('active_torrent_seeding_dirs', 0)
            
            print(f"✅ Client registered: {client_id}")
            print(f"   📊 Upload: {upload_mbps:.1f} Mbps")
            print(f"   🤝 Base: {base_contribution_mbps:.3f} Mbps, Bonus: {bonus_contribution_mbps:.3f} Mbps")
            print(f"   🌊 Torrent Siphoned: {torrent_siphoned_mbps:.3f} Mbps")
            print(f"   📥 Total Contributing: {total_contribution_mbps:.3f} Mbps")
            if active_downloads or active_seeding:
                print(f"   🔄 Torrents: {active_downloads} downloading, {active_seeding} seeding dirs")
            
            # Send welcome message
            welcome = {
                'type': 'welcome',
                'message': 'Connected to CDN network',
                'server_time': datetime.now().isoformat()
            }
            client_socket.send(json.dumps(welcome).encode() + b'\\n')
            
            # Keep connection alive and handle requests
            while self.running:
                try:
                    client_socket.settimeout(30.0)  # 30 second timeout
                    data = client_socket.recv(4096)
                    
                    if not data:
                        break
                    
                    message = data.decode().strip()
                    
                    if message == 'KEEPALIVE':
                        self.connected_clients[client_id]['last_activity'] = time.time()
                        continue
                    
                    # Handle client messages
                    try:
                        client_request = json.loads(message)
                        self._handle_client_request(client_socket, client_id, client_request)
                    except json.JSONDecodeError:
                        print(f"⚠️  Invalid JSON from {client_id}: {message}")
                
                except socket.timeout:
                    # Send stats request to keep client busy
                    stats_request = {'type': 'stats_request'}
                    try:
                        client_socket.send(json.dumps(stats_request).encode() + b'\\n')
                    except:
                        break
                except Exception as e:
                    print(f"❌ Error handling client {client_id}: {e}")
                    break
        
        except Exception as e:
            print(f"❌ Client connection error from {addr}: {e}")
        finally:
            # Clean up client
            if client_id:
                self.connected_clients.pop(client_id, None)
                self.client_sockets.pop(client_id, None)
                print(f"👋 Client disconnected: {client_id}")
            
            try:
                client_socket.close()
            except:
                pass
    
    def _handle_client_request(self, client_socket, client_id, request):
        """Handle specific requests from clients"""
        request_type = request.get('type')
        
        if request_type == 'stats_response':
            # Client sent stats
            stats = request
            client_info = self.connected_clients.get(client_id, {})
            client_info['stats'] = stats
            client_info['last_activity'] = time.time()
            
        elif request_type == 'content_request':
            # Client wants to download content
            self._handle_content_request(client_socket, client_id, request)
            
        elif request_type == 'content_available':
            # Client has content available to share
            self._register_content(client_id, request)
    
    def _handle_content_request(self, client_socket, client_id, request):
        """Handle content download request from client"""
        file_hash = request.get('file_hash')
        if not file_hash:
            return
        
        # Find clients that have this content
        available_clients = []
        for cid, info in self.connected_clients.items():
            if cid != client_id and 'available_content' in info:
                if file_hash in info['available_content']:
                    available_clients.append(cid)
        
        if available_clients:
            # Tell client where to get the content
            response = {
                'type': 'content_sources',
                'file_hash': file_hash,
                'sources': available_clients[:5]  # Max 5 sources
            }
            client_socket.send(json.dumps(response).encode() + b'\\n')
    
    def _register_content(self, client_id, request):
        """Register content available from a client"""
        if client_id not in self.connected_clients:
            return
            
        file_hash = request.get('file_hash')
        file_size = request.get('file_size', 0)
        
        client_info = self.connected_clients[client_id]
        if 'available_content' not in client_info:
            client_info['available_content'] = {}
        
        client_info['available_content'][file_hash] = {
            'size': file_size,
            'registered_at': time.time()
        }
    
    def _stats_reporter(self):
        """Background task to report server statistics"""
        while self.running:
            try:
                total_clients = len(self.connected_clients)
                total_contribution = sum(
                    client['info'].get('total_contribution_mbps', 0) 
                    for client in self.connected_clients.values()
                )
                
                # Calculate torrent-specific stats
                total_torrent_siphoned = sum(
                    client['info'].get('torrent_siphoned_mbps', 0)
                    for client in self.connected_clients.values()
                )
                
                total_torrent_downloads = sum(
                    client['info'].get('active_torrent_downloads', 0)
                    for client in self.connected_clients.values()
                )
                
                total_seeding_dirs = sum(
                    client['info'].get('active_torrent_seeding_dirs', 0)
                    for client in self.connected_clients.values()
                )
                
                # Update global stats
                self.total_torrent_siphoned = total_torrent_siphoned
                self.active_torrent_downloads = total_torrent_downloads
                self.active_torrent_seeding_dirs = total_seeding_dirs
                self.torrent_boost_pool = total_torrent_siphoned  # Available for redistribution
                
                if total_clients > 0:
                    print(f"\\n📊 CDN Stats:")
                    print(f"   👥 Active clients: {total_clients}")
                    print(f"   📡 Total bandwidth pool: {total_contribution:.2f} Mbps")
                    print(f"   🌊 Torrent siphoned: {total_torrent_siphoned:.2f} Mbps")
                    print(f"   🔄 Active transfers: {self.active_transfers}")
                    
                    if total_torrent_downloads or total_seeding_dirs:
                        print(f"   🧿 GaTorrent Activity: {total_torrent_downloads} downloads, {total_seeding_dirs} seeding dirs")
                        print(f"   🚀 Torrent boost pool: {self.torrent_boost_pool:.2f} Mbps available")
                    
                    if total_contribution > 0:
                        print(f"   💪 Network capacity: ~{total_contribution * 8:.1f} GB/hour")
                
                time.sleep(60)  # Report every minute
                
            except Exception as e:
                print(f"❌ Stats reporter error: {e}")
                time.sleep(5)
    
    def _content_manager(self):
        """Background task to manage content distribution"""
        while self.running:
            try:
                # Clean up old content registrations
                current_time = time.time()
                for client_id, client_info in list(self.connected_clients.items()):
                    if 'available_content' in client_info:
                        expired = []
                        for file_hash, content_info in client_info['available_content'].items():
                            # Remove content older than 1 hour
                            if current_time - content_info['registered_at'] > 3600:
                                expired.append(file_hash)
                        
                        for file_hash in expired:
                            del client_info['available_content'][file_hash]
                
                time.sleep(300)  # Run every 5 minutes
                
            except Exception as e:
                print(f"❌ Content manager error: {e}")
                time.sleep(30)
    
    def get_network_stats(self):
        """Get current network statistics"""
        total_clients = len(self.connected_clients)
        total_bandwidth = sum(
            client['info'].get('contribution_mbps', 0) 
            for client in self.connected_clients.values()
        )
        
        return {
            'total_clients': total_clients,
            'total_bandwidth_mbps': total_bandwidth,
            'active_transfers': self.active_transfers,
            'connected_clients': list(self.connected_clients.keys())
        }


def main():
    """Main server entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description='CDN Contribution Server')
    parser.add_argument('--host', default='localhost', help='Server host')
    parser.add_argument('--port', type=int, default=8080, help='Server port')
    args = parser.parse_args()
    
    # Create and start server
    server = ContributionServer(args.host, args.port)
    
    try:
        server.start()
    except KeyboardInterrupt:
        print("\\n🛑 Shutting down server...")
        server.stop()


if __name__ == '__main__':
    main()