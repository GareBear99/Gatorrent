#!/usr/bin/env python3
"""
Enhanced Homepage Consensus Integration
- Fixed siphoning contribution display (no more "zero bytes given")
- Real-time consensus updates from egging and YouTube systems
- Browser-side homepage stats synchronized with consensus data
"""

import asyncio
import json
import time
import logging
import sqlite3
import threading
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from pathlib import Path
from flask import Flask, render_template_string, request, jsonify, Response
import weakref

# Import existing systems
try:
    from enhanced_youtube_egging_system import EnhancedYouTubeEggingSystem
    from self_sustaining_egging_system import SelfSustainingEggingSystem
    from server_egg_distribution_pobw import ServerEggDistributionPOBW
except ImportError as e:
    logging.error(f"Failed to import required systems: {e}")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class ClientContribution:
    """Enhanced client contribution with proper byte tracking"""
    client_id: str
    bytes_contributed: int
    kb_contributed: float
    mb_contributed: float
    gb_contributed: float
    active_sessions: int
    completed_sessions: int
    last_activity: float
    egging_power_used: float
    youtube_playlists: int
    consensus_verified: bool

@dataclass
class ConsensusUpdate:
    """Consensus update for homepage broadcasting"""
    update_id: str
    client_id: str
    action: str
    data: Dict
    timestamp: float
    consensus_hash: str

class EnhancedHomepageConsensusIntegration:
    """Enhanced homepage integration with fixed siphoning and real-time consensus"""
    
    def __init__(self, port: int = 8085, db_path: str = "enhanced_homepage.db"):
        self.port = port
        self.db_path = db_path
        
        # Initialize subsystems
        self.youtube_system = EnhancedYouTubeEggingSystem(db_path.replace('.db', '_youtube.db'))
        self.egging_system = SelfSustainingEggingSystem(db_path.replace('.db', '_egging.db'))
        self.pobw_system = ServerEggDistributionPOBW(db_path.replace('.db', '_pobw.db'))
        
        # Client contribution tracking (fixed)
        self.client_contributions: Dict[str, ClientContribution] = {}
        self.consensus_updates: List[ConsensusUpdate] = []
        self.connected_clients = weakref.WeakSet()
        
        # Real-time stats
        self.homepage_stats = {
            'total_clients': 0,
            'total_contributions': 0,
            'total_egging_power_used': 0.0,
            'total_youtube_playlists': 0,
            'total_videos_downloaded': 0,
            'total_bytes_siphoned': 0,
            'last_consensus_update': 0.0,
            'system_health': 'operational'
        }
        
        # Flask app
        self.app = Flask(__name__)
        self.setup_flask_routes()
        
        # Start background tasks
        self.running = True
        self.update_thread = threading.Thread(target=self._run_background_updates, daemon=True)
        self.update_thread.start()
        
        logger.info("🏠 Enhanced Homepage Consensus Integration initialized")
        logger.info(f"   🌐 Port: {port}")
        logger.info(f"   🔄 Real-time consensus updates: ENABLED")
        logger.info(f"   🎯 Fixed siphoning display: ENABLED")
    
    def setup_flask_routes(self):
        """Setup Flask routes for homepage and API"""
        
        @self.app.route('/')
        def home():
            return render_template_string(ENHANCED_HOMEPAGE_HTML)
        
        @self.app.route('/api/consensus_stats')
        def api_consensus_stats():
            """Get real-time consensus statistics"""
            try:
                # Get latest data from all systems
                youtube_data = self.youtube_system.get_consensus_homepage_data()
                egging_data = self.egging_system.get_system_status()
                
                # Aggregate client contributions with fixed siphoning
                all_clients = {}
                total_bytes_siphoned = 0
                
                # Process YouTube system clients
                for client_id, client_data in youtube_data.get('client_stats', {}).items():
                    siphon_data = client_data.get('siphon_contributions', {})
                    
                    bytes_contributed = siphon_data.get('total_bytes_contributed', 0)
                    total_bytes_siphoned += bytes_contributed
                    
                    # Create enhanced contribution record
                    contribution = ClientContribution(
                        client_id=client_id,
                        bytes_contributed=bytes_contributed,
                        kb_contributed=bytes_contributed / 1024.0,
                        mb_contributed=bytes_contributed / (1024.0 * 1024.0),
                        gb_contributed=bytes_contributed / (1024.0 * 1024.0 * 1024.0),
                        active_sessions=siphon_data.get('active_sessions', 0),
                        completed_sessions=siphon_data.get('completed_sessions', 0),
                        last_activity=client_data.get('last_activity', 0),
                        egging_power_used=client_data.get('power_used', 0.0),
                        youtube_playlists=client_data.get('playlists', 0),
                        consensus_verified=True
                    )
                    
                    all_clients[client_id] = asdict(contribution)
                
                # Update homepage stats
                self.homepage_stats.update({
                    'total_clients': len(all_clients),
                    'total_contributions': len([c for c in all_clients.values() if c['bytes_contributed'] > 0]),
                    'total_egging_power_used': sum(c['egging_power_used'] for c in all_clients.values()),
                    'total_youtube_playlists': youtube_data.get('total_playlists', 0),
                    'total_videos_downloaded': youtube_data.get('total_videos_downloaded', 0),
                    'total_bytes_siphoned': total_bytes_siphoned,
                    'last_consensus_update': time.time(),
                    'system_health': 'operational'
                })
                
                return jsonify({
                    'success': True,
                    'timestamp': time.time(),
                    'homepage_stats': self.homepage_stats,
                    'client_contributions': all_clients,
                    'egging_system': {
                        'server_power_pool': egging_data['server_power_pool']['available_for_distribution'],
                        'self_sustaining_cycles': egging_data['system_stats']['self_sustaining_cycles'],
                        'is_sustainable': egging_data['self_sustaining_status']['is_sustainable']
                    },
                    'youtube_system': {
                        'total_playlists': youtube_data.get('total_playlists', 0),
                        'total_videos': youtube_data.get('total_videos_downloaded', 0),
                        'total_power_used': youtube_data.get('total_power_used', 0.0)
                    }
                })
                
            except Exception as e:
                logger.error(f"❌ Failed to get consensus stats: {e}")
                return jsonify({
                    'success': False,
                    'error': str(e),
                    'timestamp': time.time()
                })
        
        @self.app.route('/api/client_contribution/<client_id>')
        def api_client_contribution(client_id: str):
            """Get specific client's contribution with fixed byte display"""
            try:
                # Get client data from YouTube system
                siphon_data = self.youtube_system.get_client_siphon_contributions(client_id)
                
                # Format display with proper byte conversion
                bytes_contributed = siphon_data.get('total_bytes_contributed', 0)
                
                if bytes_contributed >= 1024 * 1024 * 1024:  # GB
                    display_amount = f"{bytes_contributed / (1024 * 1024 * 1024):.2f} GB"
                elif bytes_contributed >= 1024 * 1024:  # MB
                    display_amount = f"{bytes_contributed / (1024 * 1024):.1f} MB"
                elif bytes_contributed >= 1024:  # KB
                    display_amount = f"{bytes_contributed / 1024:.1f} KB"
                elif bytes_contributed > 0:
                    display_amount = f"{bytes_contributed} bytes"
                else:
                    display_amount = "0 bytes"
                
                return jsonify({
                    'success': True,
                    'client_id': client_id,
                    'bytes_contributed': bytes_contributed,
                    'display_amount': display_amount,
                    'kb_contributed': bytes_contributed / 1024.0,
                    'mb_contributed': bytes_contributed / (1024.0 * 1024.0),
                    'active_sessions': siphon_data.get('active_sessions', 0),
                    'completed_sessions': siphon_data.get('completed_sessions', 0),
                    'last_contribution': siphon_data.get('last_contribution', 0)
                })
                
            except Exception as e:
                logger.error(f"❌ Failed to get client contribution: {e}")
                return jsonify({
                    'success': False,
                    'error': str(e),
                    'client_id': client_id,
                    'display_amount': "0 bytes"
                })
        
        @self.app.route('/api/create_youtube_playlist', methods=['POST'])
        def api_create_youtube_playlist():
            """Create YouTube playlist with 10.67% egging power"""
            try:
                data = request.get_json()
                if not data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                client_id = data.get('client_id')
                playlist_url = data.get('playlist_url')
                available_power = data.get('available_power', 10.0)  # Default 10 units from 10.67%
                
                if not client_id or not playlist_url:
                    return jsonify({
                        'success': False,
                        'error': 'client_id and playlist_url required'
                    })
                
                # Create playlist using YouTube system
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self.youtube_system.create_playlist_from_url(
                        client_id, playlist_url, available_power
                    )
                )
                
                if result['success']:
                    # Update consensus
                    self._add_consensus_update(ConsensusUpdate(
                        update_id=str(time.time()),
                        client_id=client_id,
                        action='youtube_playlist_created',
                        data=result,
                        timestamp=time.time(),
                        consensus_hash=''
                    ))
                
                return jsonify(result)
                
            except Exception as e:
                logger.error(f"❌ Failed to create YouTube playlist: {e}")
                return jsonify({
                    'success': False,
                    'error': str(e)
                })
        
        @self.app.route('/api/start_video_download', methods=['POST'])
        def api_start_video_download():
            """Start video download from playlist"""
            try:
                data = request.get_json()
                if not data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                playlist_id = data.get('playlist_id')
                video_index = data.get('video_index', 0)
                
                if not playlist_id:
                    return jsonify({
                        'success': False,
                        'error': 'playlist_id required'
                    })
                
                # Start video download
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self.youtube_system.start_video_download(playlist_id, video_index)
                )
                
                return jsonify(result)
                
            except Exception as e:
                logger.error(f"❌ Failed to start video download: {e}")
                return jsonify({
                    'success': False,
                    'error': str(e)
                })
        
        @self.app.route('/api/complete_video_download', methods=['POST'])
        def api_complete_video_download():
            """Complete video download and update siphoning"""
            try:
                data = request.get_json()
                if not data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                video_id = data.get('video_id')
                actual_size_mb = data.get('actual_size_mb', 0.0)
                
                if not video_id:
                    return jsonify({
                        'success': False,
                        'error': 'video_id required'
                    })
                
                # Complete video download
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self.youtube_system.complete_video_download(video_id, actual_size_mb)
                )
                
                if result['success']:
                    # Update consensus with completion
                    self._add_consensus_update(ConsensusUpdate(
                        update_id=str(time.time()),
                        client_id='system',
                        action='video_download_completed',
                        data=result,
                        timestamp=time.time(),
                        consensus_hash=''
                    ))
                
                return jsonify(result)
                
            except Exception as e:
                logger.error(f"❌ Failed to complete video download: {e}")
                return jsonify({
                    'success': False,
                    'error': str(e)
                })
        
        @self.app.route('/api/consensus_stream')
        def api_consensus_stream():
            """Server-sent events stream for real-time consensus updates"""
            def event_stream():
                """Generate server-sent events"""
                try:
                    while True:
                        # Get latest consensus data
                        stats = self.homepage_stats.copy()
                        
                        # Send stats update
                        yield f"data: {json.dumps(stats)}\n\n"
                        
                        # Wait for next update
                        time.sleep(3)  # Update every 3 seconds
                        
                except GeneratorExit:
                    pass
            
            return Response(
                event_stream(),
                mimetype="text/plain",
                headers={
                    "Cache-Control": "no-cache",
                    "Connection": "keep-alive",
                    "Access-Control-Allow-Origin": "*",
                }
            )
    
    def _add_consensus_update(self, update: ConsensusUpdate):
        """Add consensus update for broadcasting"""
        self.consensus_updates.append(update)
        # Keep only last 50 updates
        if len(self.consensus_updates) > 50:
            self.consensus_updates = self.consensus_updates[-50:]
        
        logger.info(f"🏛️ Consensus update added: {update.action}")
    
    def _run_background_updates(self):
        """Run background consensus and stats updates"""
        try:
            while self.running:
                # Update homepage stats every 5 seconds
                try:
                    self._update_homepage_stats()
                    time.sleep(5)
                except Exception as e:
                    logger.error(f"❌ Background update error: {e}")
                    time.sleep(10)
        except Exception as e:
            logger.error(f"❌ Background thread error: {e}")
    
    def _update_homepage_stats(self):
        """Update homepage statistics from all systems"""
        try:
            # Get latest data
            youtube_data = self.youtube_system.get_consensus_homepage_data()
            egging_data = self.egging_system.get_system_status()
            
            # Calculate totals with fixed byte counting
            total_bytes = 0
            total_clients = 0
            active_contributions = 0
            
            for client_id, client_data in youtube_data.get('client_stats', {}).items():
                total_clients += 1
                siphon_data = client_data.get('siphon_contributions', {})
                bytes_contributed = siphon_data.get('total_bytes_contributed', 0)
                
                if bytes_contributed > 0:
                    active_contributions += 1
                    total_bytes += bytes_contributed
            
            # Update stats
            self.homepage_stats.update({
                'total_clients': total_clients,
                'total_contributions': active_contributions,
                'total_bytes_siphoned': total_bytes,
                'total_egging_power_used': youtube_data.get('total_power_used', 0.0),
                'total_youtube_playlists': youtube_data.get('total_playlists', 0),
                'total_videos_downloaded': youtube_data.get('total_videos_downloaded', 0),
                'egging_pool_available': egging_data['server_power_pool']['available_for_distribution'],
                'egging_cycles': egging_data['system_stats']['self_sustaining_cycles'],
                'last_consensus_update': time.time()
            })
            
        except Exception as e:
            logger.error(f"❌ Failed to update homepage stats: {e}")
    
    def run_server(self):
        """Start the enhanced homepage server"""
        logger.info(f"🚀 Starting Enhanced Homepage Server on port {self.port}")
        logger.info("   🏠 Homepage: http://localhost:8085")
        logger.info("   🔄 Real-time consensus updates: ACTIVE")
        logger.info("   🎯 Fixed siphoning display: ACTIVE")
        
        try:
            self.app.run(
                host='0.0.0.0',
                port=self.port,
                debug=False,
                threaded=True
            )
        except Exception as e:
            logger.error(f"❌ Failed to start server: {e}")
        finally:
            self.running = False
    
    def shutdown(self):
        """Shutdown the system"""
        self.running = False
        logger.info("🛑 Enhanced Homepage Consensus Integration shutdown")

# Enhanced HTML template with fixed siphoning display and real-time updates
ENHANCED_HOMEPAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>🏠 Enhanced GAT Homepage - Consensus & Siphoning</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #0d1421, #1a2332, #2c3e50);
            color: #ffffff;
            margin: 0;
            padding: 20px;
            min-height: 100vh;
        }
        
        .header {
            text-align: center;
            margin-bottom: 30px;
            padding: 25px;
            background: rgba(255, 255, 255, 0.1);
            border-radius: 15px;
            backdrop-filter: blur(10px);
        }
        
        .header h1 {
            font-size: 2.8em;
            margin: 0 0 10px 0;
            background: linear-gradient(45deg, #ff6b6b, #4ecdc4, #45b7d1, #f7dc6f);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }
        
        .stat-card {
            background: rgba(255, 255, 255, 0.1);
            border-radius: 15px;
            padding: 25px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.2);
            transition: all 0.3s ease;
        }
        
        .stat-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 15px 35px rgba(0, 0, 0, 0.3);
        }
        
        .stat-value {
            font-size: 2.5em;
            font-weight: bold;
            margin: 15px 0;
            color: #4ecdc4;
        }
        
        .stat-label {
            font-size: 1.1em;
            color: #b0b0b0;
            margin: 8px 0;
        }
        
        .siphon-contribution {
            color: #f7dc6f !important;
            font-weight: bold;
            font-size: 1.8em !important;
        }
        
        .egging-power {
            color: #ff6b6b;
            font-weight: bold;
        }
        
        .consensus-hash {
            font-family: monospace;
            font-size: 0.9em;
            color: #95a5a6;
            word-break: break-all;
        }
        
        .client-list {
            max-height: 400px;
            overflow-y: auto;
            background: rgba(0, 0, 0, 0.2);
            border-radius: 10px;
            padding: 15px;
        }
        
        .client-item {
            background: rgba(255, 255, 255, 0.1);
            border-radius: 8px;
            padding: 15px;
            margin: 10px 0;
            border-left: 4px solid #4ecdc4;
        }
        
        .client-contribution {
            color: #f7dc6f;
            font-weight: bold;
            font-size: 1.2em;
        }
        
        .status-indicator {
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            margin-right: 8px;
        }
        
        .status-active {
            background: #2ecc71;
            box-shadow: 0 0 10px #2ecc71;
            animation: pulse 2s infinite;
        }
        
        .status-inactive {
            background: #e74c3c;
        }
        
        @keyframes pulse {
            0% { opacity: 1; }
            50% { opacity: 0.5; }
            100% { opacity: 1; }
        }
        
        .update-time {
            text-align: center;
            color: #95a5a6;
            font-size: 0.9em;
            margin-top: 20px;
        }
        
        .youtube-section {
            background: rgba(255, 0, 0, 0.1);
            border: 1px solid rgba(255, 0, 0, 0.3);
        }
        
        .egging-section {
            background: rgba(138, 43, 226, 0.1);
            border: 1px solid rgba(138, 43, 226, 0.3);
        }
        
        .consensus-section {
            background: rgba(46, 204, 113, 0.1);
            border: 1px solid rgba(46, 204, 113, 0.3);
        }
    </style>
</head>
<body>
    <div class="header">
        <h1>🏠 Enhanced GAT Homepage</h1>
        <p>Real-time Consensus Updates • Fixed Siphoning Display • YouTube Playlist Integration</p>
        <p>
            <span class="status-indicator status-active" id="connectionStatus"></span>
            <span id="connectionText">Connected</span> • 
            Last Update: <span id="lastUpdate">Never</span>
        </p>
    </div>
    
    <div class="stats-grid">
        <!-- Total Clients -->
        <div class="stat-card">
            <h3>👥 Active Clients</h3>
            <div class="stat-value" id="totalClients">0</div>
            <div class="stat-label">Connected Clients</div>
            <div class="stat-label">Contributing: <span id="activeContributions">0</span></div>
        </div>
        
        <!-- Siphoning Contributions (FIXED) -->
        <div class="stat-card">
            <h3>🔄 Siphoning Contributions</h3>
            <div class="stat-value siphon-contribution" id="totalSiphonBytes">0 bytes</div>
            <div class="stat-label">Total Bytes Siphoned</div>
            <div class="stat-label">Sessions: <span id="siphonSessions">0</span></div>
        </div>
        
        <!-- YouTube System -->
        <div class="stat-card youtube-section">
            <h3>🎬 YouTube System</h3>
            <div class="stat-value" id="youtubePlaylists">0</div>
            <div class="stat-label">Active Playlists</div>
            <div class="stat-value" id="youtubeVideos">0</div>
            <div class="stat-label">Videos Downloaded</div>
            <div class="stat-label egging-power">Power Used: <span id="youtubePowerUsed">0.0</span></div>
        </div>
        
        <!-- Egging System -->
        <div class="stat-card egging-section">
            <h3>🥚 Egging Power System</h3>
            <div class="stat-value" id="eggingPool">0.0</div>
            <div class="stat-label">Available Server Power</div>
            <div class="stat-value" id="eggingCycles">0</div>
            <div class="stat-label">Self-Sustaining Cycles</div>
            <div class="stat-label">Status: <span id="eggingStatus">Initializing</span></div>
        </div>
        
        <!-- Consensus System -->
        <div class="stat-card consensus-section">
            <h3>🏛️ Consensus System</h3>
            <div class="stat-value" id="consensusUpdates">0</div>
            <div class="stat-label">Consensus Updates</div>
            <div class="stat-label">System Health: <span id="systemHealth">Operational</span></div>
            <div class="stat-label consensus-hash" id="lastConsensusHash">No hash available</div>
        </div>
        
        <!-- 10.67% Power Available -->
        <div class="stat-card">
            <h3>💰 10.67% Power Available</h3>
            <div class="stat-value" id="clientPowerAvailable">0.0</div>
            <div class="stat-label">Available for YouTube Downloads</div>
            <div class="stat-label">Used: <span id="clientPowerUsed">0.0</span></div>
        </div>
    </div>
    
    <!-- Client Details -->
    <div class="stat-card">
        <h3>📊 Client Contribution Details</h3>
        <div class="client-list" id="clientList">
            <div style="text-align: center; color: #95a5a6;">Loading client data...</div>
        </div>
    </div>
    
    <div class="update-time" id="updateTime">
        System initializing...
    </div>
    
    <script>
        let updateCount = 0;
        let lastUpdateTime = 0;
        
        async function updateStats() {
            try {
                const response = await fetch('/api/consensus_stats');
                const data = await response.json();
                
                if (data.success) {
                    updateCount++;
                    lastUpdateTime = data.timestamp;
                    
                    // Update connection status
                    document.getElementById('connectionStatus').className = 'status-indicator status-active';
                    document.getElementById('connectionText').textContent = 'Connected';
                    
                    // Update main stats
                    const stats = data.homepage_stats;
                    document.getElementById('totalClients').textContent = stats.total_clients || 0;
                    document.getElementById('activeContributions').textContent = stats.total_contributions || 0;
                    
                    // Update siphoning (FIXED display)
                    const totalBytes = stats.total_bytes_siphoned || 0;
                    let siphonDisplay = "0 bytes";
                    
                    if (totalBytes >= 1024 * 1024 * 1024) {
                        siphonDisplay = (totalBytes / (1024 * 1024 * 1024)).toFixed(2) + " GB";
                    } else if (totalBytes >= 1024 * 1024) {
                        siphonDisplay = (totalBytes / (1024 * 1024)).toFixed(1) + " MB";
                    } else if (totalBytes >= 1024) {
                        siphonDisplay = (totalBytes / 1024).toFixed(1) + " KB";
                    } else if (totalBytes > 0) {
                        siphonDisplay = totalBytes + " bytes";
                    }
                    
                    document.getElementById('totalSiphonBytes').textContent = siphonDisplay;
                    document.getElementById('siphonSessions').textContent = Object.keys(data.client_contributions).length;
                    
                    // Update YouTube system
                    const youtube = data.youtube_system;
                    document.getElementById('youtubePlaylists').textContent = youtube.total_playlists || 0;
                    document.getElementById('youtubeVideos').textContent = youtube.total_videos || 0;
                    document.getElementById('youtubePowerUsed').textContent = (youtube.total_power_used || 0).toFixed(2);
                    
                    // Update egging system
                    const egging = data.egging_system;
                    document.getElementById('eggingPool').textContent = (egging.server_power_pool || 0).toFixed(2);
                    document.getElementById('eggingCycles').textContent = egging.self_sustaining_cycles || 0;
                    document.getElementById('eggingStatus').textContent = egging.is_sustainable ? '✅ Sustainable' : '🔄 Building';
                    
                    // Update consensus
                    document.getElementById('consensusUpdates').textContent = updateCount;
                    document.getElementById('systemHealth').textContent = stats.system_health || 'Operational';
                    
                    // Calculate 10.67% available power (from egging returns)
                    const totalEggingPower = egging.server_power_pool || 0;
                    const clientAvailable = totalEggingPower * 0.1067;
                    const powerUsed = youtube.total_power_used || 0;
                    
                    document.getElementById('clientPowerAvailable').textContent = clientAvailable.toFixed(2);
                    document.getElementById('clientPowerUsed').textContent = powerUsed.toFixed(2);
                    
                    // Update client list
                    updateClientList(data.client_contributions);
                    
                    // Update timestamps
                    document.getElementById('lastUpdate').textContent = new Date().toLocaleTimeString();
                    document.getElementById('updateTime').textContent = 
                        `Stats updated ${updateCount} times • Last: ${new Date().toLocaleString()}`;
                    
                } else {
                    throw new Error(data.error || 'Unknown error');
                }
                
            } catch (error) {
                console.error('Update failed:', error);
                document.getElementById('connectionStatus').className = 'status-indicator status-inactive';
                document.getElementById('connectionText').textContent = 'Connection Error';
                document.getElementById('updateTime').textContent = `Update failed: ${error.message}`;
            }
        }
        
        function updateClientList(clients) {
            const clientList = document.getElementById('clientList');
            
            if (!clients || Object.keys(clients).length === 0) {
                clientList.innerHTML = '<div style="text-align: center; color: #95a5a6;">No active clients</div>';
                return;
            }
            
            let html = '';
            for (const [clientId, clientData] of Object.entries(clients)) {
                const bytes = clientData.bytes_contributed || 0;
                let displayAmount = "0 bytes";
                
                if (bytes >= 1024 * 1024 * 1024) {
                    displayAmount = (bytes / (1024 * 1024 * 1024)).toFixed(2) + " GB";
                } else if (bytes >= 1024 * 1024) {
                    displayAmount = (bytes / (1024 * 1024)).toFixed(1) + " MB";
                } else if (bytes >= 1024) {
                    displayAmount = (bytes / 1024).toFixed(1) + " KB";
                } else if (bytes > 0) {
                    displayAmount = bytes + " bytes";
                }
                
                const isActive = clientData.active_sessions > 0;
                const statusIcon = isActive ? '🟢' : '🟡';
                
                html += `
                    <div class="client-item">
                        <div style="display: flex; justify-content: space-between; align-items: center;">
                            <div>
                                <strong>${statusIcon} ${clientId}</strong><br>
                                <span class="client-contribution">${displayAmount}</span>
                            </div>
                            <div style="text-align: right; font-size: 0.9em; color: #95a5a6;">
                                Playlists: ${clientData.youtube_playlists || 0}<br>
                                Power Used: ${(clientData.egging_power_used || 0).toFixed(2)}<br>
                                Sessions: ${clientData.active_sessions}/${clientData.completed_sessions}
                            </div>
                        </div>
                    </div>
                `;
            }
            
            clientList.innerHTML = html;
        }
        
        // Update every 3 seconds
        updateStats();
        setInterval(updateStats, 3000);
        
        // Page load animation
        document.addEventListener('DOMContentLoaded', function() {
            const cards = document.querySelectorAll('.stat-card');
            cards.forEach((card, index) => {
                card.style.opacity = '0';
                card.style.transform = 'translateY(20px)';
                setTimeout(() => {
                    card.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
                    card.style.opacity = '1';
                    card.style.transform = 'translateY(0)';
                }, index * 100);
            });
        });
    </script>
</body>
</html>
"""

# Test function
async def test_enhanced_homepage():
    """Test the enhanced homepage system"""
    print("🧪 Testing Enhanced Homepage Consensus Integration")
    print("=" * 60)
    
    # Initialize system
    homepage = EnhancedHomepageConsensusIntegration(port=8086)
    
    # Test in a separate thread since it runs flask
    import threading
    server_thread = threading.Thread(target=homepage.run_server, daemon=True)
    server_thread.start()
    
    print("✅ Enhanced Homepage Server started on port 8086")
    print("   🏠 Open http://localhost:8086 to view")
    print("   🔄 Real-time consensus updates active")
    print("   🎯 Fixed siphoning display active")
    
    # Keep test running
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n🛑 Test terminated")
        homepage.shutdown()

if __name__ == "__main__":
    asyncio.run(test_enhanced_homepage())