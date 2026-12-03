#!/usr/bin/env python3
"""
Complete POBW System with Server-Side Bandwidth Tracking
Integrates all components including real-time server-side kbps monitoring
"""

import time
import threading
import json
import sqlite3
import webbrowser
from datetime import datetime
from flask import Flask, jsonify, render_template_string
from server_bandwidth_tracker import ServerBandwidthTracker
from pobw_wallet_economics import POBWWalletEconomics
from playlist_video_tracker import PlaylistVideoTracker
from server_client_detection import ServerClientDetection

class POBWServerIntegrated:
    """Master POBW system with server-side bandwidth tracking"""
    
    def __init__(self, bandwidth_port: int = 8881, dashboard_port: int = 5000):
        # Initialize all subsystems
        self.bandwidth_tracker = ServerBandwidthTracker(port=bandwidth_port)
        self.wallet_economics = POBWWalletEconomics()
        self.playlist_tracker = PlaylistVideoTracker()
        self.client_detection = ServerClientDetection()
        
        # Flask dashboard
        self.flask_app = Flask(__name__)
        self.dashboard_port = dashboard_port
        self.dashboard_thread = None
        
        # System state
        self.running = False
        self.stats = {
            'total_bandwidth_contributed': 0.0,
            'total_eggs_distributed': 0,
            'total_rewards_paid': 0.0,
            'system_uptime': 0,
            'halving_events': 0
        }
        
        self._setup_flask_routes()
        
    def _setup_flask_routes(self):
        """Setup Flask dashboard routes"""
        
        @self.flask_app.route('/')
        def dashboard():
            return render_template_string(DASHBOARD_HTML_TEMPLATE)
            
        @self.flask_app.route('/api/stats')
        def api_stats():
            # Get bandwidth stats from server tracker
            bandwidth_stats = self.bandwidth_tracker.get_total_bandwidth_stats()
            active_clients = self.bandwidth_tracker.get_active_clients()
            
            # Get wallet and economics stats
            wallet_stats = self.wallet_economics.get_market_overview()
            
            # Get playlist stats  
            playlist_stats = {
                'playlists': list(self.playlist_tracker.active_sessions.values()) + 
                           list(self.playlist_tracker.completed_sessions.values())
            }
            
            # Combine all stats
            combined_stats = {
                'bandwidth': {
                    'total_upload_kbps': bandwidth_stats.get('total_upload_kbps', 0),
                    'total_download_kbps': bandwidth_stats.get('total_download_kbps', 0),
                    'total_bandwidth_kbps': bandwidth_stats.get('total_bandwidth_kbps', 0),
                    'server_allocation_kbps': bandwidth_stats.get('server_allocation_kbps', 0),
                    'active_clients': len(active_clients),
                    'qualified_clients': bandwidth_stats.get('qualified_clients', 0)
                },
                'economics': {
                    'dino_price': wallet_stats.get('dino_price', 0),
                    'croc_price': wallet_stats.get('croc_price', 0),
                    'gat_price': wallet_stats.get('gat_price', 0),
                    'market_cap': wallet_stats.get('market_cap', 0),
                    'mining_difficulty': wallet_stats.get('mining_difficulty', 1.0),
                    'halving_block': wallet_stats.get('halving_block', 0)
                },
                'playlist': {
                    'total_playlists': len(playlist_stats.get('playlists', [])),
                    'total_videos_tracked': sum(p.get('total_videos', 0) for p in playlist_stats.get('playlists', [])),
                    'completed_videos': sum(p.get('completed_videos', 0) for p in playlist_stats.get('playlists', [])),
                    'total_rewards_distributed': sum(p.get('total_rewards', 0) for p in playlist_stats.get('playlists', []))
                },
                'clients': [
                    {
                        'id': client['client_id'],
                        'upload_kbps': client['upload_kbps'],
                        'download_kbps': client['download_kbps'],
                        'total_kbps': client['total_kbps'],
                        'session_duration': client['session_duration'],
                        'qualified': client['qualified_for_pobw']
                    } for client in active_clients[:10]  # Limit to top 10
                ],
                'system': self.stats
            }
            
            return jsonify(combined_stats)
            
        @self.flask_app.route('/api/trigger_halving')
        def api_trigger_halving():
            """Trigger a halving event manually"""
            old_difficulty = self.wallet_economics.mining_difficulty
            self.wallet_economics.trigger_halving_event()
            new_difficulty = self.wallet_economics.mining_difficulty
            
            self.stats['halving_events'] += 1
            
            return jsonify({
                'success': True,
                'old_difficulty': old_difficulty,
                'new_difficulty': new_difficulty,
                'halving_count': self.stats['halving_events']
            })
            
    def start_system(self):
        """Start all POBW system components"""
        if self.running:
            return
            
        print("🚀 Starting Complete POBW System with Server-Side Tracking...")
        
        # Start bandwidth tracking server
        self.bandwidth_tracker.start_server()
        print("✓ Server-side bandwidth tracker started")
        
        # Start client detection 
        self.client_detection.start_monitoring()
        print("✓ Client detection system started")
        
        # Start Flask dashboard
        self.dashboard_thread = threading.Thread(
            target=lambda: self.flask_app.run(
                host='0.0.0.0', 
                port=self.dashboard_port, 
                debug=False,
                use_reloader=False
            ), 
            daemon=True
        )
        self.dashboard_thread.start()
        print(f"✓ Dashboard server started on http://localhost:{self.dashboard_port}")
        
        self.running = True
        self.stats['system_uptime'] = time.time()
        
        print(f"\n🌟 POBW System Ready!")
        print(f"   📊 Dashboard: http://localhost:{self.dashboard_port}")
        print(f"   🔌 Bandwidth Port: {self.bandwidth_tracker.port}")
        print(f"   📈 Real-time server-side kbps tracking active")
        
    def stop_system(self):
        """Stop all system components"""
        if not self.running:
            return
            
        print("\n🛑 Stopping POBW System...")
        
        self.bandwidth_tracker.stop_server()
        self.client_detection.stop_monitoring()
        self.running = False
        
        print("✓ POBW System stopped")
        
    def simulate_client_bandwidth_contribution(self, client_id: str, duration: int = 60):
        """Simulate a client contributing bandwidth"""
        from server_bandwidth_tracker import MockBandwidthClient
        
        client = MockBandwidthClient(client_id)
        client.connect_and_stream(duration)
        
        return client
        
    def process_torrent_download(self, torrent_info: dict, egg_provider: str):
        """Process a torrent download and distribute DINO rewards"""
        download_size_mb = torrent_info.get('size_mb', 100)
        
        # Track with playlist system
        download_id = f"torrent_{int(time.time())}"
        # Create a mock session for single torrent
        session_id = self.playlist_tracker.start_playlist_tracking(
            client_id=egg_provider,
            playlist_name="single_torrents",
            video_list=[{
                'id': download_id,
                'title': f"Torrent {download_id}",
                'url': 'magnet:torrent',
                'filesize_mb': download_size_mb
            }]
        )
        # Complete the video download
        if session_id:
            self.playlist_tracker.complete_video_download(
                session_id=session_id,
                video_index=0,
                final_egg_hash=f"egg_{int(time.time())}",
                egg_provider_client_id=egg_provider
            )
        
        # Calculate and distribute rewards
        dino_reward = self.wallet_economics.calculate_dino_reward(download_size_mb)
        self.wallet_economics.distribute_dino_reward(egg_provider, dino_reward)
        
        self.stats['total_eggs_distributed'] += 1
        self.stats['total_rewards_paid'] += dino_reward
        
        print(f"🐊 DINO Reward: {dino_reward:.4f} DINO to {egg_provider} for {download_size_mb}MB torrent")
        
        return dino_reward
        
    def process_url_download(self, url_info: dict, egg_provider: str):
        """Process a URL download and distribute CROC rewards"""
        download_size_mb = url_info.get('size_mb', 50)
        
        # Track with playlist system
        download_id = f"url_{int(time.time())}"
        # Create a mock session for single URL
        session_id = self.playlist_tracker.start_playlist_tracking(
            client_id=egg_provider,
            playlist_name="single_urls",
            video_list=[{
                'id': download_id,
                'title': f"URL {download_id}",
                'url': f"http://example.com/{download_id}",
                'filesize_mb': download_size_mb
            }]
        )
        # Complete the video download
        if session_id:
            self.playlist_tracker.complete_video_download(
                session_id=session_id,
                video_index=0,
                final_egg_hash=f"egg_{int(time.time())}",
                egg_provider_client_id=egg_provider
            )
        
        # Calculate and distribute rewards
        croc_reward = self.wallet_economics.calculate_croc_reward(download_size_mb)
        self.wallet_economics.distribute_croc_reward(egg_provider, croc_reward)
        
        self.stats['total_eggs_distributed'] += 1
        self.stats['total_rewards_paid'] += croc_reward
        
        print(f"🐊 CROC Reward: {croc_reward:.4f} CROC to {egg_provider} for {download_size_mb}MB URL")
        
        return croc_reward
        
    def process_playlist_download(self, playlist_info: dict):
        """Process a complete playlist download with per-video tracking"""
        playlist_id = playlist_info.get('id', f"playlist_{int(time.time())}")
        videos = playlist_info.get('videos', [])
        
        print(f"📋 Processing playlist {playlist_id} with {len(videos)} videos...")
        
        # Start playlist tracking session
        session_id = self.playlist_tracker.start_playlist_tracking(
            client_id="playlist_client",
            playlist_name=playlist_id,
            video_list=videos
        )
        
        total_rewards = 0
        for i, video in enumerate(videos):
            video_id = video.get('id')
            size_mb = video.get('size_mb', 25)
            egg_provider = video.get('egg_provider', 'anonymous')
            
            # Start and complete video download
            if session_id:
                self.playlist_tracker.start_video_download(session_id, i)
                self.playlist_tracker.complete_video_download(
                    session_id=session_id,
                    video_index=i,
                    final_egg_hash=f"egg_{int(time.time())}",
                    egg_provider_client_id=egg_provider
                )
            
            # Distribute GAT bonus for playlist videos
            gat_reward = self.wallet_economics.calculate_gat_reward(size_mb)
            self.wallet_economics.distribute_gat_reward(egg_provider, gat_reward)
            
            total_rewards += gat_reward
            self.stats['total_eggs_distributed'] += 1
            
        self.stats['total_rewards_paid'] += total_rewards
        print(f"✨ Playlist complete! Total GAT rewards: {total_rewards:.4f}")
        
        return total_rewards
        
    def get_system_status(self):
        """Get comprehensive system status"""
        uptime = time.time() - self.stats.get('system_uptime', time.time())
        bandwidth_stats = self.bandwidth_tracker.get_total_bandwidth_stats()
        wallet_overview = self.wallet_economics.get_market_overview()
        
        status = {
            'system': {
                'running': self.running,
                'uptime_seconds': uptime,
                'uptime_formatted': f"{int(uptime//3600)}h {int((uptime%3600)//60)}m {int(uptime%60)}s"
            },
            'bandwidth_tracking': {
                'total_bandwidth_kbps': bandwidth_stats.get('total_bandwidth_kbps', 0),
                'active_clients': bandwidth_stats.get('active_clients', 0),
                'qualified_clients': bandwidth_stats.get('qualified_clients', 0),
                'server_allocation_kbps': bandwidth_stats.get('server_allocation_kbps', 0)
            },
            'economics': wallet_overview,
            'performance': {
                'total_eggs_distributed': self.stats['total_eggs_distributed'],
                'total_rewards_paid': self.stats['total_rewards_paid'],
                'halving_events': self.stats['halving_events']
            }
        }
        
        return status

# HTML Template for Dashboard
DASHBOARD_HTML_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>POBW Server Dashboard</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 0; padding: 20px; background: #1a1a2e; color: #eee; }
        .dashboard { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
        .card { background: #16213e; padding: 20px; border-radius: 10px; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
        .card h3 { margin-top: 0; color: #4CAF50; border-bottom: 2px solid #4CAF50; padding-bottom: 10px; }
        .stat { display: flex; justify-content: space-between; margin: 10px 0; }
        .stat-label { color: #bbb; }
        .stat-value { font-weight: bold; color: #4CAF50; }
        .client-list { max-height: 200px; overflow-y: auto; }
        .client-item { padding: 8px; margin: 4px 0; background: #0f1419; border-radius: 5px; font-size: 0.9em; }
        .qualified { border-left: 4px solid #4CAF50; }
        .not-qualified { border-left: 4px solid #ff6b6b; }
        .refresh-btn { background: #4CAF50; color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; }
        .refresh-btn:hover { background: #45a049; }
        .halving-btn { background: #ff6b6b; color: white; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; margin-left: 10px; }
        .halving-btn:hover { background: #ff5252; }
        h1 { text-align: center; color: #4CAF50; margin-bottom: 30px; }
    </style>
</head>
<body>
    <h1>🐊 POBW Server Dashboard - Real-time Bandwidth Tracking</h1>
    
    <div class="dashboard">
        <div class="card">
            <h3>📊 Server Bandwidth Stats</h3>
            <div class="stat">
                <span class="stat-label">Total Upload:</span>
                <span class="stat-value" id="upload-kbps">-- kbps</span>
            </div>
            <div class="stat">
                <span class="stat-label">Total Download:</span>
                <span class="stat-value" id="download-kbps">-- kbps</span>
            </div>
            <div class="stat">
                <span class="stat-label">Combined:</span>
                <span class="stat-value" id="total-kbps">-- kbps</span>
            </div>
            <div class="stat">
                <span class="stat-label">Server Allocation (11.33%):</span>
                <span class="stat-value" id="server-allocation">-- kbps</span>
            </div>
        </div>

        <div class="card">
            <h3>👥 Client Activity</h3>
            <div class="stat">
                <span class="stat-label">Active Clients:</span>
                <span class="stat-value" id="active-clients">--</span>
            </div>
            <div class="stat">
                <span class="stat-label">POBW Qualified:</span>
                <span class="stat-value" id="qualified-clients">--</span>
            </div>
        </div>

        <div class="card">
            <h3>💰 Token Economics</h3>
            <div class="stat">
                <span class="stat-label">DINO Price:</span>
                <span class="stat-value" id="dino-price">$--</span>
            </div>
            <div class="stat">
                <span class="stat-label">CROC Price:</span>
                <span class="stat-value" id="croc-price">$--</span>
            </div>
            <div class="stat">
                <span class="stat-label">GAT Price:</span>
                <span class="stat-value" id="gat-price">$--</span>
            </div>
            <div class="stat">
                <span class="stat-label">Market Cap:</span>
                <span class="stat-value" id="market-cap">$--</span>
            </div>
            <div class="stat">
                <span class="stat-label">Mining Difficulty:</span>
                <span class="stat-value" id="mining-difficulty">--</span>
            </div>
        </div>

        <div class="card">
            <h3>📋 Playlist Tracking</h3>
            <div class="stat">
                <span class="stat-label">Total Playlists:</span>
                <span class="stat-value" id="total-playlists">--</span>
            </div>
            <div class="stat">
                <span class="stat-label">Videos Tracked:</span>
                <span class="stat-value" id="total-videos">--</span>
            </div>
            <div class="stat">
                <span class="stat-label">Completed Videos:</span>
                <span class="stat-value" id="completed-videos">--</span>
            </div>
            <div class="stat">
                <span class="stat-label">Rewards Distributed:</span>
                <span class="stat-value" id="playlist-rewards">--</span>
            </div>
        </div>

        <div class="card">
            <h3>🔄 System Control</h3>
            <button class="refresh-btn" onclick="refreshData()">🔄 Refresh Data</button>
            <button class="halving-btn" onclick="triggerHalving()">⚡ Trigger Halving</button>
            <div class="stat" style="margin-top: 15px;">
                <span class="stat-label">Last Update:</span>
                <span class="stat-value" id="last-update">--</span>
            </div>
        </div>

        <div class="card">
            <h3>🖥️ Active Clients</h3>
            <div class="client-list" id="client-list">
                <div style="text-align: center; color: #666;">Loading clients...</div>
            </div>
        </div>
    </div>

    <script>
        function refreshData() {
            fetch('/api/stats')
                .then(response => response.json())
                .then(data => {
                    // Update bandwidth stats
                    document.getElementById('upload-kbps').textContent = data.bandwidth.total_upload_kbps + ' kbps';
                    document.getElementById('download-kbps').textContent = data.bandwidth.total_download_kbps + ' kbps';
                    document.getElementById('total-kbps').textContent = data.bandwidth.total_bandwidth_kbps + ' kbps';
                    document.getElementById('server-allocation').textContent = data.bandwidth.server_allocation_kbps + ' kbps';
                    
                    // Update client stats
                    document.getElementById('active-clients').textContent = data.bandwidth.active_clients;
                    document.getElementById('qualified-clients').textContent = data.bandwidth.qualified_clients;
                    
                    // Update economics
                    document.getElementById('dino-price').textContent = '$' + data.economics.dino_price.toFixed(4);
                    document.getElementById('croc-price').textContent = '$' + data.economics.croc_price.toFixed(4);
                    document.getElementById('gat-price').textContent = '$' + data.economics.gat_price.toFixed(4);
                    document.getElementById('market-cap').textContent = '$' + data.economics.market_cap.toFixed(2);
                    document.getElementById('mining-difficulty').textContent = data.economics.mining_difficulty.toFixed(2);
                    
                    // Update playlist stats
                    document.getElementById('total-playlists').textContent = data.playlist.total_playlists;
                    document.getElementById('total-videos').textContent = data.playlist.total_videos_tracked;
                    document.getElementById('completed-videos').textContent = data.playlist.completed_videos;
                    document.getElementById('playlist-rewards').textContent = data.playlist.total_rewards_distributed.toFixed(4);
                    
                    // Update client list
                    const clientList = document.getElementById('client-list');
                    if (data.clients && data.clients.length > 0) {
                        clientList.innerHTML = data.clients.map(client => 
                            `<div class="client-item ${client.qualified ? 'qualified' : 'not-qualified'}">
                                <strong>${client.id}</strong><br>
                                ↑${client.upload_kbps} ↓${client.download_kbps} kbps (${client.session_duration}s)
                                ${client.qualified ? '✅ POBW' : '❌ Not qualified'}
                            </div>`
                        ).join('');
                    } else {
                        clientList.innerHTML = '<div style="text-align: center; color: #666;">No active clients</div>';
                    }
                    
                    document.getElementById('last-update').textContent = new Date().toLocaleTimeString();
                })
                .catch(error => {
                    console.error('Error fetching data:', error);
                    document.getElementById('last-update').textContent = 'Error loading data';
                });
        }
        
        function triggerHalving() {
            fetch('/api/trigger_halving')
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        alert(`Halving triggered! Difficulty: ${data.old_difficulty.toFixed(2)} → ${data.new_difficulty.toFixed(2)}`);
                        refreshData();
                    }
                })
                .catch(error => console.error('Error triggering halving:', error));
        }

        // Auto-refresh every 5 seconds
        setInterval(refreshData, 5000);
        
        // Initial load
        refreshData();
    </script>
</body>
</html>
'''

def main():
    """Demo of complete POBW system with server-side bandwidth tracking"""
    print("🐊 POBW Complete System Demo - Server-Side Bandwidth Tracking")
    print("=" * 70)
    
    # Initialize the integrated system
    pobw_system = POBWServerIntegrated()
    
    try:
        # Start the system
        pobw_system.start_system()
        time.sleep(3)
        
        # Simulate some clients contributing bandwidth
        print("\n📡 Simulating client bandwidth contributions...")
        clients = []
        for i in range(3):
            client = pobw_system.simulate_client_bandwidth_contribution(f"demo_client_{i+1}", duration=45)
            clients.append(client)
            time.sleep(1)
            
        print("✓ 3 clients now contributing bandwidth to server")
        
        # Let the system collect bandwidth data
        print("\n⏱️  Collecting bandwidth data for 15 seconds...")
        for i in range(3):
            time.sleep(5)
            stats = pobw_system.bandwidth_tracker.get_total_bandwidth_stats()
            print(f"  Sample {i+1}: {stats['total_bandwidth_kbps']} kbps total, "
                  f"{stats['qualified_clients']} qualified clients")
        
        # Simulate some downloads with rewards
        print(f"\n💰 Simulating downloads and reward distribution...")
        
        # Torrent download
        torrent_reward = pobw_system.process_torrent_download(
            {'size_mb': 150}, 
            'demo_client_1'
        )
        
        # URL download  
        url_reward = pobw_system.process_url_download(
            {'size_mb': 75},
            'demo_client_2'
        )
        
        # Playlist download
        playlist_reward = pobw_system.process_playlist_download({
            'id': 'demo_playlist_1',
            'videos': [
                {'id': 'video_1', 'size_mb': 30, 'egg_provider': 'demo_client_1'},
                {'id': 'video_2', 'size_mb': 45, 'egg_provider': 'demo_client_2'},
                {'id': 'video_3', 'size_mb': 25, 'egg_provider': 'demo_client_3'}
            ]
        })
        
        # Show final system status
        print(f"\n📊 Final System Status:")
        status = pobw_system.get_system_status()
        
        print(f"   🔌 Server Bandwidth: {status['bandwidth_tracking']['total_bandwidth_kbps']} kbps")
        print(f"   👥 Qualified Clients: {status['bandwidth_tracking']['qualified_clients']}")
        print(f"   💎 Total Rewards Paid: {status['performance']['total_rewards_paid']:.4f}")
        print(f"   🥚 Eggs Distributed: {status['performance']['total_eggs_distributed']}")
        print(f"   💰 Market Cap: ${status['economics']['market_cap']:.2f}")
        
        # Open dashboard
        print(f"\n🌐 Opening dashboard...")
        webbrowser.open(f"http://localhost:{pobw_system.dashboard_port}")
        
        # Keep system running for demo
        print(f"\n✨ POBW System running with server-side bandwidth tracking!")
        print(f"   Dashboard: http://localhost:{pobw_system.dashboard_port}")
        print(f"   Press Ctrl+C to stop...")
        
        while True:
            time.sleep(10)
            # Show live bandwidth stats
            live_stats = pobw_system.bandwidth_tracker.get_total_bandwidth_stats()
            print(f"   📈 Live: {live_stats['total_bandwidth_kbps']} kbps, "
                  f"{live_stats['qualified_clients']} clients qualified")
            
    except KeyboardInterrupt:
        print(f"\n🛑 Stopping POBW system...")
        
    finally:
        # Stop all clients
        for client in clients:
            client.stop()
        
        pobw_system.stop_system()
        print(f"✓ POBW Server-Side Tracking Demo completed!")

if __name__ == "__main__":
    main()