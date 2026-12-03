#!/usr/bin/env python3
"""
Server-Side Client Detection System
Detects active POBW mining clients by their 0.001% bandwidth contribution
Integrates with VPS website dashboard for real-time client monitoring
"""

import time
import json
import logging
import threading
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from pathlib import Path
import sqlite3

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class DetectedClient:
    """Represents a detected POBW mining client"""
    client_id: str
    client_key_id: str
    last_contribution_timestamp: float
    contribution_rate_kbps: float
    total_bandwidth_contributed_mb: float
    upload_speed_bps: float
    download_speed_bps: float
    vps_allocation_percentage: float
    egg_power_percentage: float
    halving_epoch: int
    mining_difficulty: float
    client_location: Optional[str]
    wallet_address: Optional[str]
    is_active: bool
    session_start: float
    rewards_earned: Dict[str, Any]


@dataclass
class VPSAllocation:
    """Tracks VPS allocation from client contributions"""
    total_vps_bandwidth_mb: float
    total_egg_power_mb: float
    active_contributors: int
    website_uptime_hours: float
    bandwidth_cost_covered_usd: float
    projected_monthly_revenue_usd: float


class ServerClientDetection:
    """Server-side system for detecting and tracking POBW mining clients"""
    
    def __init__(self, server_host: str = "localhost", server_port: int = 8080):
        self.server_host = server_host
        self.server_port = server_port
        
        # Client tracking
        self.detected_clients: Dict[str, DetectedClient] = {}
        self.client_activity_threshold = 300  # 5 minutes without activity = inactive
        
        # VPS allocation tracking
        self.vps_allocation = VPSAllocation(
            total_vps_bandwidth_mb=0.0,
            total_egg_power_mb=0.0,
            active_contributors=0,
            website_uptime_hours=0.0,
            bandwidth_cost_covered_usd=0.0,
            projected_monthly_revenue_usd=0.0
        )
        
        # Database setup
        self.db_path = Path("server_client_detection.db")
        self.init_database()
        
        # Monitoring thread
        self.monitoring_active = False
        self.monitoring_thread = None
        
        logger.info(f"🕵️ Server Client Detection System initialized")
        logger.info(f"📡 Server: {server_host}:{server_port}")
    
    def init_database(self):
        """Initialize SQLite database for client tracking"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Detected clients table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS detected_clients (
                client_id TEXT PRIMARY KEY,
                client_key_id TEXT,
                last_contribution_timestamp REAL,
                contribution_rate_kbps REAL,
                total_bandwidth_contributed_mb REAL,
                upload_speed_bps REAL,
                download_speed_bps REAL,
                vps_allocation_percentage REAL,
                egg_power_percentage REAL,
                halving_epoch INTEGER,
                mining_difficulty REAL,
                client_location TEXT,
                wallet_address TEXT,
                is_active INTEGER,
                session_start REAL,
                rewards_earned TEXT
            )
        """)
        
        # VPS allocation tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vps_allocation_history (
                timestamp REAL PRIMARY KEY,
                total_vps_bandwidth_mb REAL,
                total_egg_power_mb REAL,
                active_contributors INTEGER,
                website_uptime_hours REAL,
                bandwidth_cost_covered_usd REAL,
                projected_monthly_revenue_usd REAL
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("📊 Client detection database initialized")
    
    def start_monitoring(self):
        """Start monitoring for client activity"""
        if self.monitoring_active:
            logger.warning("Client monitoring already active")
            return
        
        self.monitoring_active = True
        self.monitoring_thread = threading.Thread(target=self._monitoring_loop, daemon=True)
        self.monitoring_thread.start()
        
        logger.info("🔍 Client detection monitoring started")
    
    def stop_monitoring(self):
        """Stop client monitoring"""
        self.monitoring_active = False
        if self.monitoring_thread:
            self.monitoring_thread.join(timeout=5)
        
        logger.info("⏹️ Client detection monitoring stopped")
    
    def process_client_contribution(self, contribution_data: Dict[str, Any]) -> bool:
        """Process incoming client contribution data"""
        try:
            client_id = contribution_data.get('client_id')
            if not client_id:
                return False
            
            current_time = time.time()
            
            # Update or create client record
            if client_id in self.detected_clients:
                client = self.detected_clients[client_id]
                # Update existing client
                client.last_contribution_timestamp = current_time
                client.contribution_rate_kbps = contribution_data.get('contribution_kbps', 0.0)
                client.upload_speed_bps = contribution_data.get('upload_speed_bps', 0.0)
                client.download_speed_bps = contribution_data.get('download_speed_bps', 0.0)
                client.is_active = True
                
                # Accumulate bandwidth contribution
                contribution_mb = (contribution_data.get('contribution_kbps', 0.0) * 5) / 1024.0
                client.total_bandwidth_contributed_mb += contribution_mb
                
            else:
                # Create new client record
                client = DetectedClient(
                    client_id=client_id,
                    client_key_id=contribution_data.get('client_key_id', 'unknown'),
                    last_contribution_timestamp=current_time,
                    contribution_rate_kbps=contribution_data.get('contribution_kbps', 0.0),
                    total_bandwidth_contributed_mb=0.0,
                    upload_speed_bps=contribution_data.get('upload_speed_bps', 0.0),
                    download_speed_bps=contribution_data.get('download_speed_bps', 0.0),
                    vps_allocation_percentage=contribution_data.get('vps_allocation_percentage', 11.33),
                    egg_power_percentage=contribution_data.get('egg_power_percentage', 88.67),
                    halving_epoch=contribution_data.get('halving_epoch', 1),
                    mining_difficulty=contribution_data.get('difficulty', 1.0),
                    client_location=None,  # Could be determined from IP
                    wallet_address=None,   # Retrieved from client key mapping
                    is_active=True,
                    session_start=current_time,
                    rewards_earned={'dinos': 0, 'crocs': 0, 'gat': 0.0}
                )
                
                self.detected_clients[client_id] = client
                logger.info(f"🆕 New POBW client detected: {client_id[:12]}...")
            
            # Update VPS allocation calculations
            self._update_vps_allocation()
            
            # Save to database
            self._save_client_data(client)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to process client contribution: {e}")
            return False
    
    def _monitoring_loop(self):
        """Main monitoring loop to detect inactive clients"""
        logger.info("🔄 Client detection monitoring loop started")
        
        while self.monitoring_active:
            try:
                current_time = time.time()
                
                # Check for inactive clients
                inactive_clients = []
                for client_id, client in self.detected_clients.items():
                    time_since_contribution = current_time - client.last_contribution_timestamp
                    
                    if time_since_contribution > self.client_activity_threshold:
                        client.is_active = False
                        inactive_clients.append(client_id)
                
                # Log inactive clients
                for client_id in inactive_clients:
                    logger.info(f"😴 Client became inactive: {client_id[:12]}...")
                
                # Update VPS allocation
                self._update_vps_allocation()
                
                # Save periodic snapshots
                self._save_vps_allocation_snapshot()
                
                # Sleep for monitoring interval
                time.sleep(30)  # Check every 30 seconds
                
            except Exception as e:
                logger.error(f"Client monitoring error: {e}")
                time.sleep(60)  # Wait longer on error
    
    def _update_vps_allocation(self):
        """Update VPS allocation calculations based on active clients"""
        active_clients = [c for c in self.detected_clients.values() if c.is_active]
        
        # Calculate total bandwidth allocations
        total_vps_bandwidth = 0.0
        total_egg_power = 0.0
        
        for client in active_clients:
            contribution_mb = client.total_bandwidth_contributed_mb
            vps_share = contribution_mb * (client.vps_allocation_percentage / 100.0)
            egg_share = contribution_mb * (client.egg_power_percentage / 100.0)
            
            total_vps_bandwidth += vps_share
            total_egg_power += egg_share
        
        # Update VPS allocation stats
        self.vps_allocation.total_vps_bandwidth_mb = total_vps_bandwidth
        self.vps_allocation.total_egg_power_mb = total_egg_power
        self.vps_allocation.active_contributors = len(active_clients)
        
        # Calculate website uptime coverage (approximate)
        # Assume 1MB of contributed bandwidth covers 1 hour of website hosting
        self.vps_allocation.website_uptime_hours = total_vps_bandwidth
        
        # Estimate cost coverage (approximate)
        # Assume $0.10 per GB of bandwidth for VPS hosting
        bandwidth_gb = total_vps_bandwidth / 1024.0
        self.vps_allocation.bandwidth_cost_covered_usd = bandwidth_gb * 0.10
        
        # Project monthly revenue potential
        daily_rate = self.vps_allocation.bandwidth_cost_covered_usd
        self.vps_allocation.projected_monthly_revenue_usd = daily_rate * 30
    
    def get_active_clients_for_dashboard(self) -> Dict[str, Any]:
        """Get active client data formatted for website dashboard"""
        active_clients = [c for c in self.detected_clients.values() if c.is_active]
        
        # Format client data for dashboard
        dashboard_clients = []
        for client in active_clients:
            dashboard_clients.append({
                'id': client.client_id[:8] + '...' + client.client_id[-4:],  # Truncated for privacy
                'contribution_rate': f"{client.contribution_rate_kbps:.2f} Kbps",
                'total_contributed': f"{client.total_bandwidth_contributed_mb:.1f} MB",
                'upload_speed': f"{client.upload_speed_bps / 1024:.1f} KBps",
                'download_speed': f"{client.download_speed_bps / 1024:.1f} KBps",
                'mining_epoch': client.halving_epoch,
                'session_duration': self._format_duration(time.time() - client.session_start),
                'vps_contribution': f"{client.vps_allocation_percentage:.2f}%",
                'egg_power': f"{client.egg_power_percentage:.2f}%",
                'location': client.client_location or "Unknown",
                'status': "🟢 Active"
            })
        
        return {
            'total_active_clients': len(active_clients),
            'total_detected_clients': len(self.detected_clients),
            'clients': dashboard_clients,
            'vps_allocation': {
                'total_vps_bandwidth_mb': round(self.vps_allocation.total_vps_bandwidth_mb, 2),
                'total_egg_power_mb': round(self.vps_allocation.total_egg_power_mb, 2),
                'active_contributors': self.vps_allocation.active_contributors,
                'website_uptime_hours': round(self.vps_allocation.website_uptime_hours, 1),
                'bandwidth_cost_covered_usd': round(self.vps_allocation.bandwidth_cost_covered_usd, 2),
                'projected_monthly_revenue_usd': round(self.vps_allocation.projected_monthly_revenue_usd, 2)
            },
            'pobw_stats': {
                'total_bandwidth_contributed_mb': sum(c.total_bandwidth_contributed_mb for c in active_clients),
                'average_contribution_rate_kbps': sum(c.contribution_rate_kbps for c in active_clients) / len(active_clients) if active_clients else 0,
                'unique_mining_epochs': len(set(c.halving_epoch for c in active_clients)),
                'total_rewards_distributed': sum(c.rewards_earned.get('dinos', 0) + c.rewards_earned.get('crocs', 0) for c in active_clients)
            },
            'last_updated': datetime.now().isoformat()
        }
    
    def get_client_stats(self, client_id: str) -> Optional[Dict[str, Any]]:
        """Get detailed stats for a specific client"""
        if client_id not in self.detected_clients:
            return None
        
        client = self.detected_clients[client_id]
        
        return {
            'client_id': client.client_id,
            'is_active': client.is_active,
            'contribution_stats': {
                'current_rate_kbps': client.contribution_rate_kbps,
                'total_contributed_mb': client.total_bandwidth_contributed_mb,
                'vps_contribution_mb': client.total_bandwidth_contributed_mb * (client.vps_allocation_percentage / 100.0),
                'egg_power_contributed_mb': client.total_bandwidth_contributed_mb * (client.egg_power_percentage / 100.0)
            },
            'network_stats': {
                'upload_speed_bps': client.upload_speed_bps,
                'download_speed_bps': client.download_speed_bps,
                'total_speed_bps': client.upload_speed_bps + client.download_speed_bps
            },
            'pobw_stats': {
                'halving_epoch': client.halving_epoch,
                'mining_difficulty': client.mining_difficulty,
                'session_duration_seconds': time.time() - client.session_start,
                'rewards_earned': client.rewards_earned
            },
            'last_seen': client.last_contribution_timestamp,
            'wallet_address': client.wallet_address
        }
    
    def _format_duration(self, seconds: float) -> str:
        """Format duration in human-readable format"""
        if seconds < 60:
            return f"{int(seconds)}s"
        elif seconds < 3600:
            return f"{int(seconds/60)}m {int(seconds%60)}s"
        else:
            hours = int(seconds / 3600)
            minutes = int((seconds % 3600) / 60)
            return f"{hours}h {minutes}m"
    
    def _save_client_data(self, client: DetectedClient):
        """Save client data to database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT OR REPLACE INTO detected_clients
                (client_id, client_key_id, last_contribution_timestamp, contribution_rate_kbps,
                 total_bandwidth_contributed_mb, upload_speed_bps, download_speed_bps,
                 vps_allocation_percentage, egg_power_percentage, halving_epoch,
                 mining_difficulty, client_location, wallet_address, is_active,
                 session_start, rewards_earned)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                client.client_id, client.client_key_id, client.last_contribution_timestamp,
                client.contribution_rate_kbps, client.total_bandwidth_contributed_mb,
                client.upload_speed_bps, client.download_speed_bps,
                client.vps_allocation_percentage, client.egg_power_percentage,
                client.halving_epoch, client.mining_difficulty, client.client_location,
                client.wallet_address, int(client.is_active), client.session_start,
                json.dumps(client.rewards_earned)
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Failed to save client data: {e}")
    
    def _save_vps_allocation_snapshot(self):
        """Save VPS allocation snapshot to database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO vps_allocation_history
                (timestamp, total_vps_bandwidth_mb, total_egg_power_mb,
                 active_contributors, website_uptime_hours, bandwidth_cost_covered_usd,
                 projected_monthly_revenue_usd)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                time.time(),
                self.vps_allocation.total_vps_bandwidth_mb,
                self.vps_allocation.total_egg_power_mb,
                self.vps_allocation.active_contributors,
                self.vps_allocation.website_uptime_hours,
                self.vps_allocation.bandwidth_cost_covered_usd,
                self.vps_allocation.projected_monthly_revenue_usd
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Failed to save VPS allocation snapshot: {e}")


# Flask API endpoints for website integration
def create_dashboard_api(client_detector: ServerClientDetection):
    """Create Flask API endpoints for dashboard integration"""
    try:
        from flask import Flask, jsonify, render_template_string
        from flask_cors import CORS
        
        app = Flask(__name__)
        CORS(app)  # Enable CORS for cross-origin requests
        
        @app.route('/api/dashboard/clients', methods=['GET'])
        def get_dashboard_clients():
            """API endpoint for dashboard client data"""
            return jsonify(client_detector.get_active_clients_for_dashboard())
        
        @app.route('/api/dashboard/client/<client_id>', methods=['GET'])
        def get_client_details(client_id):
            """API endpoint for specific client details"""
            stats = client_detector.get_client_stats(client_id)
            if stats:
                return jsonify(stats)
            else:
                return jsonify({'error': 'Client not found'}), 404
        
        @app.route('/dashboard', methods=['GET'])
        def dashboard():
            """Simple dashboard page"""
            dashboard_html = """
            <!DOCTYPE html>
            <html>
            <head>
                <title>POBW Mining Dashboard</title>
                <style>
                    body { font-family: Arial, sans-serif; margin: 20px; background: #1a1a1a; color: #fff; }
                    .container { max-width: 1200px; margin: 0 auto; }
                    .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 20px; margin: 20px 0; }
                    .stat-card { background: #333; border: 1px solid #555; border-radius: 8px; padding: 15px; }
                    .stat-title { font-size: 14px; color: #aaa; margin-bottom: 5px; }
                    .stat-value { font-size: 24px; font-weight: bold; color: #4ecdc4; }
                    .client-list { background: #333; border-radius: 8px; padding: 20px; }
                    .client-item { background: #222; border-left: 4px solid #4ecdc4; margin: 10px 0; padding: 10px; }
                    .refresh-btn { background: #4ecdc4; color: black; border: none; padding: 10px 20px; border-radius: 5px; cursor: pointer; }
                </style>
            </head>
            <body>
                <div class="container">
                    <h1>🔨 POBW Mining Dashboard</h1>
                    <button class="refresh-btn" onclick="loadDashboard()">🔄 Refresh</button>
                    
                    <div id="dashboard-content">Loading...</div>
                </div>
                
                <script>
                    async function loadDashboard() {
                        try {
                            const response = await fetch('/api/dashboard/clients');
                            const data = await response.json();
                            
                            document.getElementById('dashboard-content').innerHTML = `
                                <div class="stats-grid">
                                    <div class="stat-card">
                                        <div class="stat-title">Active Clients</div>
                                        <div class="stat-value">${data.total_active_clients}</div>
                                    </div>
                                    <div class="stat-card">
                                        <div class="stat-title">VPS Bandwidth (MB)</div>
                                        <div class="stat-value">${data.vps_allocation.total_vps_bandwidth_mb}</div>
                                    </div>
                                    <div class="stat-card">
                                        <div class="stat-title">Egg Power (MB)</div>
                                        <div class="stat-value">${data.vps_allocation.total_egg_power_mb}</div>
                                    </div>
                                    <div class="stat-card">
                                        <div class="stat-title">Revenue (USD/month)</div>
                                        <div class="stat-value">$${data.vps_allocation.projected_monthly_revenue_usd}</div>
                                    </div>
                                </div>
                                
                                <div class="client-list">
                                    <h3>Active POBW Miners</h3>
                                    ${data.clients.map(client => `
                                        <div class="client-item">
                                            <strong>${client.id}</strong> - ${client.contribution_rate} 
                                            (${client.total_contributed} contributed)
                                            <br>Session: ${client.session_duration} | VPS: ${client.vps_contribution}
                                        </div>
                                    `).join('')}
                                </div>
                            `;
                        } catch (error) {
                            document.getElementById('dashboard-content').innerHTML = 'Error loading dashboard: ' + error;
                        }
                    }
                    
                    // Load dashboard on page load
                    loadDashboard();
                    
                    // Auto-refresh every 30 seconds
                    setInterval(loadDashboard, 30000);
                </script>
            </body>
            </html>
            """
            return render_template_string(dashboard_html)
        
        return app
        
    except ImportError:
        logger.warning("Flask not available - dashboard API disabled")
        return None


if __name__ == "__main__":
    # Demo server client detection
    print("🕵️ Server Client Detection Demo")
    print("=" * 50)
    
    detector = ServerClientDetection()
    detector.start_monitoring()
    
    # Create dashboard API if Flask is available
    dashboard_app = create_dashboard_api(detector)
    
    try:
        # Simulate client contributions
        for i in range(3):
            client_data = {
                'client_id': f'demo_client_{i+1}_{"x" * 16}',
                'contribution_kbps': 2.5 + i,
                'upload_speed_bps': 1024 * 100 * (i + 1),
                'download_speed_bps': 1024 * 500 * (i + 1),
                'vps_allocation_percentage': 11.33,
                'egg_power_percentage': 88.67,
                'halving_epoch': 1,
                'difficulty': 1.0
            }
            
            detector.process_client_contribution(client_data)
            time.sleep(1)
        
        # Show dashboard data
        dashboard_data = detector.get_active_clients_for_dashboard()
        print(f"\n📊 Dashboard Data:")
        print(f"Active clients: {dashboard_data['total_active_clients']}")
        print(f"VPS bandwidth: {dashboard_data['vps_allocation']['total_vps_bandwidth_mb']:.2f} MB")
        print(f"Projected revenue: ${dashboard_data['vps_allocation']['projected_monthly_revenue_usd']:.2f}/month")
        
        # Run dashboard if available
        if dashboard_app:
            print(f"\n🌐 Starting dashboard server on http://localhost:5000/dashboard")
            dashboard_app.run(host='0.0.0.0', port=5000, debug=False)
        
    finally:
        detector.stop_monitoring()