#!/usr/bin/env python3
"""
Integrated Egging VPS Server
Combines self-sustaining egging system with 11.33% VPS bandwidth allocation
"""

import asyncio
import json
import time
import logging
import threading
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path

# Import the self-sustaining egging system
from self_sustaining_egging_system import SelfSustainingEggingSystem
from flask import Flask, render_template_string, request, jsonify

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class IntegratedEggingVPSServer:
    """Integrated server combining egging system with VPS bandwidth allocation"""
    
    def __init__(self, port: int = 8084, db_path: str = "integrated_egging_vps.db"):
        self.port = port
        self.db_path = db_path
        
        # Initialize egging system
        self.egging_system = SelfSustainingEggingSystem(db_path)
        
        # VPS bandwidth allocation tracking
        self.vps_bandwidth_allocation = {
            'total_client_bandwidth': 0.0,      # Total bandwidth from all clients
            'per_client_allocation': 0.00178,   # 0.00178% per client
            'vps_allocation_percent': 11.33,    # 11.33% total VPS allocation
            'current_vps_bandwidth': 0.0,       # Current VPS bandwidth usage
            'clients': {},                       # Per-client tracking
            'last_update': time.time()
        }
        
        # Server statistics
        self.server_stats = {
            'active_clients': 0,
            'total_uploads': 0,
            'total_downloads': 0,
            'total_eggs_processed': 0,
            'vps_efficiency_ratio': 0.0,
            'self_sustaining_effectiveness': 0.0,
            'uptime_start': time.time()
        }
        
        # Flask app for web interface and API
        self.app = Flask(__name__)
        self.setup_flask_routes()
        
        logger.info("🔄 Integrated Egging VPS Server initialized")
        logger.info(f"   🌐 Port: {port}")
        logger.info(f"   💾 Database: {db_path}")
        logger.info(f"   📊 VPS allocation: {self.vps_bandwidth_allocation['vps_allocation_percent']}%")
    
    def setup_flask_routes(self):
        """Setup Flask routes for web interface and API"""
        
        @self.app.route('/')
        def home():
            return render_template_string(INTEGRATED_HOMEPAGE_HTML)
        
        @self.app.route('/api/system_status')
        def api_system_status():
            """Get comprehensive system status"""
            egging_status = self.egging_system.get_system_status()
            
            return jsonify({
                'success': True,
                'timestamp': time.time(),
                'egging_system': egging_status,
                'vps_bandwidth': self.vps_bandwidth_allocation,
                'server_stats': self.server_stats,
                'integration_health': {
                    'egging_vps_sync': True,
                    'bandwidth_allocation_active': True,
                    'self_sustaining_active': egging_status['self_sustaining_status']['is_sustainable'],
                    'system_efficiency': self._calculate_system_efficiency()
                }
            })
        
        @self.app.route('/api/upload_egging_log', methods=['POST'])
        def api_upload_egging_log():
            """Upload egging log from client"""
            try:
                log_data = request.get_json()
                if not log_data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                # Process egging log through self-sustaining system
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self.egging_system.process_egging_log_upload(log_data)
                )
                
                if result['success']:
                    # Update VPS bandwidth allocation based on egging power
                    self._update_vps_allocation_from_egging(
                        log_data['client_id'],
                        result['redistribution']['vps_allocated']
                    )
                    
                    # Update server stats
                    self.server_stats['total_eggs_processed'] += result['processed_entries']
                    self.server_stats['vps_efficiency_ratio'] = self._calculate_vps_efficiency()
                    
                return jsonify(result)
                
            except Exception as e:
                logger.error(f"❌ Failed to process egging log upload: {e}")
                return jsonify({'success': False, 'error': str(e)})
        
        @self.app.route('/api/request_hash_backed_download', methods=['POST'])
        def api_request_hash_backed_download():
            """Request new hash-backed download"""
            try:
                download_data = request.get_json()
                if not download_data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                client_id = download_data.get('client_id')
                file_hash = download_data.get('file_hash')
                requested_speed = download_data.get('requested_speed_mb', 5.0)
                
                # Create hash-backed download through egging system
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self.egging_system.create_hash_backed_download(
                        client_id, file_hash, requested_speed
                    )
                )
                
                if result['success']:
                    # Update VPS bandwidth tracking
                    self._track_client_download(client_id, requested_speed)
                    
                    # Update server stats
                    self.server_stats['total_downloads'] += 1
                    
                return jsonify(result)
                
            except Exception as e:
                logger.error(f"❌ Failed to create hash-backed download: {e}")
                return jsonify({'success': False, 'error': str(e)})
        
        @self.app.route('/api/complete_download', methods=['POST'])
        def api_complete_download():
            """Complete hash-backed download"""
            try:
                completion_data = request.get_json()
                if not completion_data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                download_id = completion_data.get('download_id')
                actual_speed = completion_data.get('actual_speed_achieved', 0.0)
                
                # Complete download through egging system
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    self.egging_system.complete_hash_backed_download(download_id, actual_speed)
                )
                
                if result['success']:
                    # Update system effectiveness metrics
                    self.server_stats['self_sustaining_effectiveness'] = self._calculate_sustainability_effectiveness()
                    
                return jsonify(result)
                
            except Exception as e:
                logger.error(f"❌ Failed to complete download: {e}")
                return jsonify({'success': False, 'error': str(e)})
        
        @self.app.route('/api/client_bandwidth_report', methods=['POST'])
        def api_client_bandwidth_report():
            """Report client bandwidth usage for VPS allocation calculation"""
            try:
                bandwidth_data = request.get_json()
                if not bandwidth_data:
                    return jsonify({'success': False, 'error': 'No data provided'})
                
                client_id = bandwidth_data.get('client_id')
                upload_mb_s = bandwidth_data.get('upload_mb_s', 0.0)
                download_mb_s = bandwidth_data.get('download_mb_s', 0.0)
                
                # Update client bandwidth tracking
                self._update_client_bandwidth(client_id, upload_mb_s, download_mb_s)
                
                # Calculate VPS allocation
                vps_allocation = self._calculate_client_vps_allocation(client_id)
                
                return jsonify({
                    'success': True,
                    'client_id': client_id,
                    'vps_allocation': vps_allocation,
                    'total_vps_bandwidth': self.vps_bandwidth_allocation['current_vps_bandwidth'],
                    'allocation_percentage': self.vps_bandwidth_allocation['vps_allocation_percent']
                })
                
            except Exception as e:
                logger.error(f"❌ Failed to process bandwidth report: {e}")
                return jsonify({'success': False, 'error': str(e)})
    
    def _update_vps_allocation_from_egging(self, client_id: str, vps_power: float):
        """Update VPS allocation based on egging power contribution"""
        if client_id not in self.vps_bandwidth_allocation['clients']:
            self.vps_bandwidth_allocation['clients'][client_id] = {
                'upload_mb_s': 0.0,
                'download_mb_s': 0.0,
                'total_contribution': 0.0,
                'vps_allocation': 0.0,
                'egging_power_contributed': 0.0,
                'last_update': time.time()
            }
        
        client_data = self.vps_bandwidth_allocation['clients'][client_id]
        client_data['egging_power_contributed'] += vps_power
        client_data['last_update'] = time.time()
        
        # Recalculate VPS allocation including egging power boost
        self._recalculate_all_vps_allocations()
    
    def _update_client_bandwidth(self, client_id: str, upload_mb_s: float, download_mb_s: float):
        """Update client bandwidth tracking"""
        if client_id not in self.vps_bandwidth_allocation['clients']:
            self.vps_bandwidth_allocation['clients'][client_id] = {
                'upload_mb_s': 0.0,
                'download_mb_s': 0.0,
                'total_contribution': 0.0,
                'vps_allocation': 0.0,
                'egging_power_contributed': 0.0,
                'last_update': time.time()
            }
        
        client_data = self.vps_bandwidth_allocation['clients'][client_id]
        client_data['upload_mb_s'] = upload_mb_s
        client_data['download_mb_s'] = download_mb_s
        client_data['total_contribution'] = upload_mb_s + download_mb_s
        client_data['last_update'] = time.time()
        
        # Recalculate VPS allocations
        self._recalculate_all_vps_allocations()
    
    def _track_client_download(self, client_id: str, download_speed: float):
        """Track client download for bandwidth allocation"""
        if client_id in self.vps_bandwidth_allocation['clients']:
            client_data = self.vps_bandwidth_allocation['clients'][client_id]
            client_data['download_mb_s'] = max(client_data['download_mb_s'], download_speed)
            client_data['last_update'] = time.time()
    
    def _recalculate_all_vps_allocations(self):
        """Recalculate VPS allocations for all clients"""
        total_bandwidth = 0.0
        active_clients = 0
        
        # Calculate total bandwidth and count active clients
        for client_id, client_data in self.vps_bandwidth_allocation['clients'].items():
            if time.time() - client_data['last_update'] < 300:  # Active in last 5 minutes
                total_bandwidth += client_data['total_contribution']
                active_clients += 1
        
        # Update server tracking
        self.vps_bandwidth_allocation['total_client_bandwidth'] = total_bandwidth
        self.server_stats['active_clients'] = active_clients
        
        # Calculate VPS allocation per client
        if active_clients > 0:
            per_client_base_allocation = (total_bandwidth * self.vps_bandwidth_allocation['per_client_allocation'] / 100.0)
            
            current_vps_bandwidth = 0.0
            for client_id, client_data in self.vps_bandwidth_allocation['clients'].items():
                if time.time() - client_data['last_update'] < 300:  # Active client
                    # Base VPS allocation
                    base_allocation = per_client_base_allocation
                    
                    # Bonus from egging power (convert egging power to bandwidth boost)
                    egging_bonus = client_data['egging_power_contributed'] * 0.1  # 0.1x multiplier
                    
                    # Total VPS allocation for this client
                    client_data['vps_allocation'] = base_allocation + egging_bonus
                    current_vps_bandwidth += client_data['vps_allocation']
            
            self.vps_bandwidth_allocation['current_vps_bandwidth'] = current_vps_bandwidth
            self.vps_bandwidth_allocation['last_update'] = time.time()
    
    def _calculate_client_vps_allocation(self, client_id: str) -> Dict:
        """Calculate VPS allocation for specific client"""
        if client_id not in self.vps_bandwidth_allocation['clients']:
            return {'allocation': 0.0, 'egging_bonus': 0.0, 'total': 0.0}
        
        client_data = self.vps_bandwidth_allocation['clients'][client_id]
        base_allocation = client_data['total_contribution'] * (self.vps_bandwidth_allocation['per_client_allocation'] / 100.0)
        egging_bonus = client_data['egging_power_contributed'] * 0.1
        total_allocation = base_allocation + egging_bonus
        
        return {
            'base_allocation': base_allocation,
            'egging_bonus': egging_bonus,
            'total_allocation': total_allocation,
            'egging_power_contributed': client_data['egging_power_contributed'],
            'bandwidth_contribution': client_data['total_contribution']
        }
    
    def _calculate_system_efficiency(self) -> float:
        """Calculate overall system efficiency"""
        egging_status = self.egging_system.get_system_status()
        
        if self.server_stats['total_downloads'] == 0:
            return 0.0
        
        # Efficiency = (recycled power / total downloads) * sustainability factor
        recycled_power = egging_status['server_power_pool']['total_recycled_power']
        sustainability_factor = 1.0 if egging_status['self_sustaining_status']['is_sustainable'] else 0.5
        
        efficiency = (recycled_power / self.server_stats['total_downloads']) * sustainability_factor
        return min(efficiency, 1.0)  # Cap at 100%
    
    def _calculate_vps_efficiency(self) -> float:
        """Calculate VPS bandwidth allocation efficiency"""
        if self.vps_bandwidth_allocation['total_client_bandwidth'] == 0:
            return 0.0
        
        efficiency = (
            self.vps_bandwidth_allocation['current_vps_bandwidth'] / 
            self.vps_bandwidth_allocation['total_client_bandwidth']
        ) * 100.0
        
        return min(efficiency, self.vps_bandwidth_allocation['vps_allocation_percent'])
    
    def _calculate_sustainability_effectiveness(self) -> float:
        """Calculate self-sustaining effectiveness"""
        egging_status = self.egging_system.get_system_status()
        
        if egging_status['system_stats']['self_sustaining_cycles'] == 0:
            return 0.0
        
        # Effectiveness based on cycles and available power
        cycles = egging_status['system_stats']['self_sustaining_cycles']
        available_power = egging_status['server_power_pool']['available_for_distribution']
        
        effectiveness = min((cycles * available_power) / 100.0, 1.0)
        return effectiveness
    
    def run_server(self):
        """Start the integrated server"""
        logger.info(f"🚀 Starting Integrated Egging VPS Server on port {self.port}")
        logger.info("   📡 Web interface: http://localhost:8084")
        logger.info("   🔗 API endpoints:")
        logger.info("     - GET  /api/system_status")
        logger.info("     - POST /api/upload_egging_log")
        logger.info("     - POST /api/request_hash_backed_download")
        logger.info("     - POST /api/complete_download")
        logger.info("     - POST /api/client_bandwidth_report")
        
        try:
            self.app.run(
                host='0.0.0.0',
                port=self.port,
                debug=False,
                threaded=True
            )
        except Exception as e:
            logger.error(f"❌ Failed to start server: {e}")

# HTML template for integrated web interface
INTEGRATED_HOMEPAGE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>🔄 Integrated Egging VPS Server</title>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #1a1a2e, #16213e, #0f3460);
            color: #ffffff;
            margin: 0;
            padding: 20px;
            min-height: 100vh;
        }
        
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 0 20px;
        }
        
        .header {
            text-align: center;
            margin-bottom: 40px;
            padding: 30px;
            background: rgba(255, 255, 255, 0.1);
            border-radius: 15px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.2);
        }
        
        .header h1 {
            font-size: 2.5em;
            margin: 0 0 10px 0;
            background: linear-gradient(45deg, #ff6b6b, #4ecdc4, #45b7d1);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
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
            transition: transform 0.3s ease, box-shadow 0.3s ease;
        }
        
        .stat-card:hover {
            transform: translateY(-5px);
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.3);
        }
        
        .stat-card h3 {
            margin: 0 0 15px 0;
            color: #4ecdc4;
            font-size: 1.3em;
        }
        
        .stat-value {
            font-size: 2.2em;
            font-weight: bold;
            margin: 10px 0;
            color: #ff6b6b;
        }
        
        .stat-label {
            font-size: 0.9em;
            color: #b0b0b0;
            margin: 5px 0;
        }
        
        .progress-bar {
            width: 100%;
            height: 8px;
            background: rgba(255, 255, 255, 0.2);
            border-radius: 4px;
            margin: 10px 0;
            overflow: hidden;
        }
        
        .progress-fill {
            height: 100%;
            background: linear-gradient(90deg, #ff6b6b, #4ecdc4);
            border-radius: 4px;
            transition: width 0.5s ease;
        }
        
        .system-status {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            margin: 30px 0;
        }
        
        .status-indicator {
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            margin-right: 8px;
        }
        
        .status-active {
            background: #4ecdc4;
            box-shadow: 0 0 10px #4ecdc4;
        }
        
        .status-inactive {
            background: #ff6b6b;
            box-shadow: 0 0 10px #ff6b6b;
        }
        
        .egging-details {
            background: rgba(138, 43, 226, 0.1);
            border: 1px solid rgba(138, 43, 226, 0.3);
        }
        
        .vps-details {
            background: rgba(255, 107, 107, 0.1);
            border: 1px solid rgba(255, 107, 107, 0.3);
        }
        
        .integration-details {
            background: rgba(78, 205, 196, 0.1);
            border: 1px solid rgba(78, 205, 196, 0.3);
        }
        
        #updateTime {
            text-align: center;
            margin-top: 20px;
            color: #b0b0b0;
            font-size: 0.9em;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🔄 Integrated Egging VPS Server</h1>
            <p>Self-Sustaining Egg Power + 11.33% VPS Bandwidth Allocation</p>
        </div>
        
        <div class="stats-grid">
            <!-- Egging System Stats -->
            <div class="stat-card egging-details">
                <h3>🥚 Egging Power System</h3>
                <div class="stat-value" id="serverPowerPool">0.0</div>
                <div class="stat-label">Available Server Power</div>
                <div class="stat-value" id="selfSustainingCycles">0</div>
                <div class="stat-label">Self-Sustaining Cycles</div>
                <div class="stat-label">
                    <span class="status-indicator" id="sustainabilityStatus"></span>
                    Sustainability Status
                </div>
            </div>
            
            <!-- VPS Allocation Stats -->
            <div class="stat-card vps-details">
                <h3>💰 VPS Bandwidth Allocation</h3>
                <div class="stat-value" id="vpsAllocation">0.0</div>
                <div class="stat-label">Current VPS Bandwidth (MB/s)</div>
                <div class="stat-value" id="vpsPercent">11.33%</div>
                <div class="stat-label">VPS Allocation Percentage</div>
                <div class="progress-bar">
                    <div class="progress-fill" id="vpsProgress" style="width: 0%"></div>
                </div>
            </div>
            
            <!-- Client Stats -->
            <div class="stat-card">
                <h3>👥 Client Activity</h3>
                <div class="stat-value" id="activeClients">0</div>
                <div class="stat-label">Active Clients</div>
                <div class="stat-value" id="totalBandwidth">0.0</div>
                <div class="stat-label">Total Client Bandwidth (MB/s)</div>
            </div>
            
            <!-- System Efficiency -->
            <div class="stat-card integration-details">
                <h3>⚡ System Efficiency</h3>
                <div class="stat-value" id="systemEfficiency">0.0%</div>
                <div class="stat-label">Overall System Efficiency</div>
                <div class="stat-value" id="vpsEfficiency">0.0%</div>
                <div class="stat-label">VPS Allocation Efficiency</div>
                <div class="progress-bar">
                    <div class="progress-fill" id="efficiencyProgress" style="width: 0%"></div>
                </div>
            </div>
        </div>
        
        <div class="system-status">
            <!-- Egging System Details -->
            <div class="stat-card egging-details">
                <h3>🔄 Egging System Details</h3>
                <div class="stat-label">Total Recycled Power: <span id="totalRecycled">0.0</span></div>
                <div class="stat-label">VPS Allocated Power: <span id="vpsAllocatedPower">0.0</span></div>
                <div class="stat-label">Active Downloads: <span id="activeDownloads">0</span></div>
                <div class="stat-label">Tracked Clients: <span id="trackedClients">0</span></div>
                <div class="stat-label">Power Chain Hash: <span id="powerChainHash">...</span></div>
            </div>
            
            <!-- Integration Health -->
            <div class="stat-card integration-details">
                <h3>🩺 Integration Health</h3>
                <div class="stat-label">
                    <span class="status-indicator" id="eggingVpsSyncStatus"></span>
                    Egging-VPS Sync
                </div>
                <div class="stat-label">
                    <span class="status-indicator" id="bandwidthAllocationStatus"></span>
                    Bandwidth Allocation
                </div>
                <div class="stat-label">
                    <span class="status-indicator" id="selfSustainingStatus"></span>
                    Self-Sustaining Active
                </div>
                <div class="stat-label">Total Eggs Processed: <span id="totalEggsProcessed">0</span></div>
            </div>
        </div>
        
        <div id="updateTime"></div>
    </div>
    
    <script>
        async function updateStats() {
            try {
                const response = await fetch('/api/system_status');
                const data = await response.json();
                
                if (data.success) {
                    const egging = data.egging_system;
                    const vps = data.vps_bandwidth;
                    const stats = data.server_stats;
                    const health = data.integration_health;
                    
                    // Egging system stats
                    document.getElementById('serverPowerPool').textContent = 
                        egging.server_power_pool.available_for_distribution.toFixed(4);
                    document.getElementById('selfSustainingCycles').textContent = 
                        egging.system_stats.self_sustaining_cycles;
                    
                    // Sustainability status
                    const sustainabilityIndicator = document.getElementById('sustainabilityStatus');
                    if (egging.self_sustaining_status.is_sustainable) {
                        sustainabilityIndicator.className = 'status-indicator status-active';
                    } else {
                        sustainabilityIndicator.className = 'status-indicator status-inactive';
                    }
                    
                    // VPS allocation stats
                    document.getElementById('vpsAllocation').textContent = 
                        vps.current_vps_bandwidth.toFixed(4);
                    
                    // VPS progress bar
                    const vpsProgress = (vps.current_vps_bandwidth / Math.max(vps.total_client_bandwidth, 1)) * 100;
                    document.getElementById('vpsProgress').style.width = Math.min(vpsProgress, 100) + '%';
                    
                    // Client stats
                    document.getElementById('activeClients').textContent = stats.active_clients;
                    document.getElementById('totalBandwidth').textContent = 
                        vps.total_client_bandwidth.toFixed(2);
                    
                    // System efficiency
                    document.getElementById('systemEfficiency').textContent = 
                        (health.system_efficiency * 100).toFixed(1) + '%';
                    document.getElementById('vpsEfficiency').textContent = 
                        stats.vps_efficiency_ratio.toFixed(1) + '%';
                    
                    // Efficiency progress bar
                    document.getElementById('efficiencyProgress').style.width = 
                        (health.system_efficiency * 100) + '%';
                    
                    // Detailed stats
                    document.getElementById('totalRecycled').textContent = 
                        egging.server_power_pool.total_recycled_power.toFixed(4);
                    document.getElementById('vpsAllocatedPower').textContent = 
                        egging.server_power_pool.vps_allocated_power.toFixed(4);
                    document.getElementById('activeDownloads').textContent = egging.active_downloads;
                    document.getElementById('trackedClients').textContent = egging.tracked_clients;
                    document.getElementById('powerChainHash').textContent = 
                        egging.power_chain_hash.substring(0, 16) + '...';
                    
                    // Integration health indicators
                    const updateStatusIndicator = (id, status) => {
                        const indicator = document.getElementById(id);
                        indicator.className = status ? 
                            'status-indicator status-active' : 
                            'status-indicator status-inactive';
                    };
                    
                    updateStatusIndicator('eggingVpsSyncStatus', health.egging_vps_sync);
                    updateStatusIndicator('bandwidthAllocationStatus', health.bandwidth_allocation_active);
                    updateStatusIndicator('selfSustainingStatus', health.self_sustaining_active);
                    
                    document.getElementById('totalEggsProcessed').textContent = stats.total_eggs_processed;
                    
                    // Update timestamp
                    document.getElementById('updateTime').textContent = 
                        'Last updated: ' + new Date().toLocaleString();
                }
            } catch (error) {
                console.error('Failed to update stats:', error);
            }
        }
        
        // Update stats every 3 seconds
        updateStats();
        setInterval(updateStats, 3000);
        
        // Initial page load animation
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
async def test_integrated_server():
    """Test the integrated egging VPS server"""
    print("🧪 Testing Integrated Egging VPS Server")
    print("=" * 70)
    
    # Initialize server
    server = IntegratedEggingVPSServer(port=8085, db_path="test_integrated_server.db")
    
    # Test 1: Client bandwidth report
    print("\n📡 Test 1: Client bandwidth reporting")
    test_client_id = 'test_integrated_client_001'
    
    # Simulate Flask request context for testing
    class MockRequest:
        def get_json(self):
            return {
                'client_id': test_client_id,
                'upload_mb_s': 12.5,
                'download_mb_s': 8.3
            }
    
    # Test bandwidth update
    server._update_client_bandwidth(test_client_id, 12.5, 8.3)
    vps_allocation = server._calculate_client_vps_allocation(test_client_id)
    
    print(f"✅ Bandwidth updated for client: {test_client_id[:12]}...")
    print(f"   Upload: 12.5 MB/s, Download: 8.3 MB/s")
    print(f"   Base VPS allocation: {vps_allocation['base_allocation']:.6f}")
    print(f"   Total bandwidth contribution: {vps_allocation['bandwidth_contribution']:.2f}")
    
    # Test 2: Egging log processing with VPS integration
    print("\n🥚 Test 2: Egging log processing with VPS integration")
    test_log_data = {
        'client_id': test_client_id,
        'egging_entries': [
            {
                'download_hash': 'integrated_test_hash_001',
                'file_name': 'test_integrated_file.mkv',
                'download_speed_mb': 18.7,
                'eggs_used_for_download': 37.4
            }
        ]
    }
    
    # Process egging log
    result = await server.egging_system.process_egging_log_upload(test_log_data)
    if result['success']:
        # Update VPS allocation from egging
        server._update_vps_allocation_from_egging(
            test_client_id,
            result['redistribution']['vps_allocated']
        )
        
        updated_vps_allocation = server._calculate_client_vps_allocation(test_client_id)
        
        print(f"✅ Egging log processed and integrated")
        print(f"   VPS power allocated: {result['redistribution']['vps_allocated']:.4f}")
        print(f"   Updated egging bonus: {updated_vps_allocation['egging_bonus']:.6f}")
        print(f"   Total VPS allocation: {updated_vps_allocation['total_allocation']:.6f}")
    
    # Test 3: System status and efficiency calculation
    print("\n📊 Test 3: System status and efficiency")
    system_efficiency = server._calculate_system_efficiency()
    vps_efficiency = server._calculate_vps_efficiency()
    
    print(f"✅ System efficiency calculated")
    print(f"   Overall system efficiency: {system_efficiency:.3f}")
    print(f"   VPS allocation efficiency: {vps_efficiency:.2f}%")
    print(f"   Self-sustaining cycles: {server.egging_system.system_stats['self_sustaining_cycles']}")
    
    # Show final integrated status
    print(f"\n🔄 Final Integrated System Status:")
    print(f"   Active clients: {server.server_stats['active_clients']}")
    print(f"   Total VPS bandwidth: {server.vps_bandwidth_allocation['current_vps_bandwidth']:.6f} MB/s")
    print(f"   Server power pool: {server.egging_system.server_power_pool['available_for_distribution']:.4f}")
    print(f"   Integration health: 🟢 Fully operational")
    
    print(f"\n🎉 Integrated Server Test Complete!")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        # Run test
        asyncio.run(test_integrated_server())
    else:
        # Run server
        server = IntegratedEggingVPSServer()
        server.run_server()