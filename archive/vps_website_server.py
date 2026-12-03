#!/usr/bin/env python3
"""
VPS Website Server
Complete VPS-stable website with download page, node connect, and real-time stats
"""

import asyncio
import aiohttp
from aiohttp import web, WSMsgType
import json
import time
import logging
import os
import sys
import sqlite3
import hashlib
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Set
import zipfile
import shutil
from pathlib import Path

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

try:
    from dino_croc_economics import DinoEconomicsEngine
    from GAT_Coin.integrated_economics_bridge import IntegratedEconomicsBridge, create_default_bridge_config
except ImportError as e:
    logging.warning(f"Economics imports failed: {e}")

try:
    from server_egg_distribution_pobw import ServerEggDistributionPOBW
except ImportError as e:
    logging.warning(f"Server egg distribution import failed: {e}")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VPSWebsiteServer:
    """VPS-stable website server with integrated functionality"""
    
    def __init__(self, host: str = '0.0.0.0', port: int = 8080):
        self.host = host
        self.port = port
        self.app = None
        self.connected_nodes = {}  # node_id -> websocket
        self.client_connections = {}  # client_id -> websocket  

        # Siphon normalization config
        self.target_siphon_percent = None
        try:
            env_target = os.environ.get('GAT_TARGET_SIPHON_PERCENT')
            if env_target is not None:
                self.target_siphon_percent = float(env_target)
        except Exception:
            self.target_siphon_percent = None
        self.normalize_siphon = os.environ.get('GAT_NORMALIZE_SIPHON', '0').lower() in ('1', 'true', 'yes', 'on')

        self.bandwidth_stats = {
            'server_wide': {
                'total_upload': 0.0,
                'total_download': 0.0,
                'active_clients': 0,
                'vps_siphon_rate': 0.0,
                'total_vps_allocation': 0.0,       # Total VPS allocation from all clients' 0.00178% pull
                'vps_allocation_percent': 11.33,   # Per-client VPS allocation (11.33% of their 0.00178%)
                'client_pull_percent': 0.00178,    # Each client contributes 0.00178% of their bandwidth
                'last_update': time.time()
            },
            'clients': {}
        }
        
        # Egg discovery tracking
        self.egg_discovery_stats = {
            'server_wide': {
                'total_eggs_found': 0,
                'total_gat_earned': 0.0,
                'total_discoveries': 0,
                'eggs_by_rarity': {
                    'common': 0,
                    'uncommon': 0,
                    'rare': 0,
                    'epic': 0,
                    'legendary': 0,
                    'mythical': 0
                },
                'best_discovery': None,
                'recent_discoveries': [],  # Last 50 discoveries
                'last_update': time.time()
            },
            'clients': {}  # client_id -> egg stats
        }
        
        # Token earnings tracking
        self.token_earnings_stats = {
            'server_wide': {
                'total_dino_earned': 0.0,
                'total_croc_earned': 0.0, 
                'total_gat_earned': 0.0,
                'seeding_contributors': 0,
                'download_completions': 0,
                'last_update': time.time()
            },
            'clients': {}  # client_id -> token earnings
        }
        
        # Initialize economics bridge
        try:
            config = create_default_bridge_config()
            self.economics_bridge = IntegratedEconomicsBridge(config)
            self.economics_bridge.start_bridge()
            logger.info("Economics bridge initialized")
        except Exception as e:
            logger.warning(f"Economics bridge initialization failed: {e}")
            self.economics_bridge = None
            
        # Initialize server-side egg distribution system
        try:
            self.egg_distribution_server = ServerEggDistributionPOBW("vps_egg_distribution.db")
            logger.info("Server-side egg distribution system initialized")
            
            # Start POBW mining in background
            asyncio.create_task(self.egg_distribution_server.start_pobw_mining())
            
        except Exception as e:
            logger.warning(f"Server egg distribution initialization failed: {e}")
            self.egg_distribution_server = None
        
        # File hosting setup
        self.downloads_dir = Path("website_downloads")
        self.downloads_dir.mkdir(exist_ok=True)
        
        # Create download packages
        self.create_download_packages()
        
        logger.info(f"VPS Website Server initialized on {host}:{port}")
    
    def create_download_packages(self):
        """Create downloadable packages for node, wallet, and torrenter"""
        packages = {
            'node': {
                'files': [
                    'node_server.py',
                    'integrated_egging_server.py', 
                    'dino_croc_economics.py',
                    'launch_complete_vps_system.py'
                ],
                'name': 'GAT_Node_Package.zip',
                'description': 'Complete GAT Node Server Package'
            },
            'wallet': {
                'files': [
                    'GAT_Coin/gat_wallet_app.py',
                    'GAT_Coin/blockchain_integration.py',
                    'GAT_Coin/integrated_economics_bridge.py',
                    'GAT_Coin/wallet_config.json'
                ],
                'name': 'GAT_Wallet_Package.zip',
                'description': 'GAT Wallet Application Package'
            },
            'torrenter': {
                'files': [
                    'Main.py',
                    'browser_window.py',
                    'node_connect_system.py',
                    'premium_system.py',
                    'download_speed_manager.py'
                ],
                'name': 'GAT_Torrenter_Package.zip',
                'description': 'GAT Torrenter Client Package'
            }
        }
        
        for package_type, package_info in packages.items():
            zip_path = self.downloads_dir / package_info['name']
            
            try:
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for file_path in package_info['files']:
                        if os.path.exists(file_path):
                            zipf.write(file_path, os.path.basename(file_path))
                        else:
                            logger.warning(f"Missing file for {package_type}: {file_path}")
                
                # Create info file
                info_path = self.downloads_dir / f"{package_type}_info.json"
                with open(info_path, 'w') as f:
                    json.dump({
                        'name': package_info['name'],
                        'description': package_info['description'],
                        'version': '1.0.0',
                        'size_bytes': zip_path.stat().st_size if zip_path.exists() else 0,
                        'created': datetime.now().isoformat(),
                        'files_included': package_info['files']
                    }, f, indent=2)
                
                logger.info(f"Created {package_type} package: {zip_path}")
            
            except Exception as e:
                logger.error(f"Failed to create {package_type} package: {e}")
    
    def setup_routes(self):
        """Setup web routes"""
        self.app = web.Application()
        
        # Static file serving
        self.app.router.add_static('/static/', path='website_static/', name='static')
        self.app.router.add_static('/downloads/', path=str(self.downloads_dir), name='downloads')
        
        # Main website routes
        self.app.router.add_get('/', self.index)
        self.app.router.add_get('/download', self.download_page)
        self.app.router.add_get('/stats', self.stats_page)
        self.app.router.add_get('/about', self.about_page)
        
        # API routes
        self.app.router.add_get('/api/stats', self.api_stats)
        self.app.router.add_get('/api/download/{package}', self.api_download)
        self.app.router.add_post('/api/node/register', self.api_node_register)
        self.app.router.add_post('/api/client/heartbeat', self.api_client_heartbeat)
        self.app.router.add_post('/api/client/egg_upload_ping', self.api_egg_upload_ping)
        self.app.router.add_get('/api/egg_distribution_status', self.api_egg_distribution_status)
        
        # WebSocket routes
        self.app.router.add_get('/ws/node/{node_id}', self.websocket_node)
        self.app.router.add_get('/ws/stats', self.websocket_stats)
        self.app.router.add_get('/ws/logs', self.websocket_logs)
        
    async def index(self, request):
        """Main website index"""
        html = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Torrent Network</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link active">Home</a>
                        <a href="/download" class="nav-link">Download</a>
                        <a href="/stats" class="nav-link">Stats</a>
                        <a href="/about" class="nav-link">About</a>
                        <button id="nodeConnectBtn" class="node-connect-btn">📡 Connect Node</button>
                    </div>
                </nav>
            </header>
            
            <main>
                <section class="hero">
                    <div class="hero-content">
                        <h2>🌟 Decentralized Torrent Network with Token Economics</h2>
                        <p>Join the GAT Network and earn DINO, CROC, and Green Egg tokens through bandwidth sharing and egging power!</p>
                        <div class="cta-buttons">
                            <a href="/download" class="btn btn-primary">📥 Download Now</a>
                            <a href="/stats" class="btn btn-secondary">📊 View Stats</a>
                        </div>
                    </div>
                </section>
                
                <section class="features">
                    <div class="feature-grid">
                        <div class="feature-card vps-allocation-card">
                            <h3>🏗️ VPS Node</h3>
                            <p>Run a GAT network node and earn from the 11.33% VPS burnage system</p>
                            <div class="feature-stats" id="nodeStats">
                                <span class="stat">Active Nodes: <strong id="activeNodes">-</strong></span>
                                <span class="stat">VPS Allocation: <strong id="vpsAllocation">0.00 Mbps (11.33%)</strong></span>
                            </div>
                        </div>
                        
                        <div class="feature-card">
                            <h3>💰 Token Wallet</h3>
                            <p>Manage your DINO, CROC, and Green Egg tokens with blockchain integration</p>
                            <div class="feature-stats" id="walletStats">
                                <span class="stat">Total Value Locked: <strong>-</strong></span>
                            </div>
                        </div>
                        
                        <div class="feature-card client-stats-card">
                            <h3>🌊 Torrenter</h3>
                            <p>Stream and download content while earning tokens through bandwidth contribution</p>
                            <div class="feature-stats" id="clientStats">
                                <span class="stat">Active Users: <strong id="activeUsers">0</strong></span>
                                <span class="stat">Total Upload: <strong id="totalUploadStat">0.00 MB/s</strong></span>
                                <span class="stat">Total Download: <strong id="totalDownloadStat">0.00 MB/s</strong></span>
                            </div>
                        </div>
                        
                        <div class="feature-card">
                            <h3>🔄 VPS Siphon</h3>
                            <p>Dedicate up to 2% bandwidth for 3x egging power multiplier</p>
                            <div class="feature-stats" id="siphonStats">
                                <span class="stat">Network Siphon: <strong>-</strong> Mbps</span>
                            </div>
                        </div>
                    </div>
                </section>
                
                <section class="roadmap-section">
                    <div class="roadmap-header">
                        <h2>🗺️ GAT Network Roadmap</h2>
                        <p>Our development roadmap and future plans</p>
                    </div>
                    
                    <div class="roadmap-container">
                        <!-- Core Foundation -->
                        <div class="roadmap-item completed">
                            <div class="roadmap-node" data-phase="foundation">
                                <div class="node-icon">🏗️</div>
                                <div class="node-title">Foundation</div>
                                <div class="node-status">✅ Complete</div>
                            </div>
                            <div class="roadmap-dropdown" id="dropdown-foundation">
                                <div class="dropdown-content">
                                    <h4>🏗️ Core Foundation</h4>
                                    <ul>
                                        <li>✅ Base torrent client with Qt interface</li>
                                        <li>✅ Basic download and streaming functionality</li>
                                        <li>✅ Dark/Light theme system</li>
                                        <li>✅ Video/Audio player integration</li>
                                        <li>✅ File management system</li>
                                    </ul>
                                </div>
                            </div>
                        </div>
                        
                        <!-- Token Economics -->
                        <div class="roadmap-item completed">
                            <div class="roadmap-node" data-phase="economics">
                                <div class="node-icon">💰</div>
                                <div class="node-title">Token Economics</div>
                                <div class="node-status">✅ Complete</div>
                            </div>
                            <div class="roadmap-dropdown" id="dropdown-economics">
                                <div class="dropdown-content">
                                    <h4>💰 Token Economics System</h4>
                                    <ul>
                                        <li>✅ DINO, CROC, and Green Egg token system</li>
                                        <li>✅ Blockchain integration and wallet</li>
                                        <li>✅ Egging power and bandwidth rewards</li>
                                        <li>✅ VPS burnage system (11.33%)</li>
                                        <li>✅ Premium wallet features</li>
                                    </ul>
                                </div>
                            </div>
                        </div>
                        
                        <!-- Network Infrastructure -->
                        <div class="roadmap-item current">
                            <div class="roadmap-node" data-phase="network">
                                <div class="node-icon">🌐</div>
                                <div class="node-title">Network Infrastructure</div>
                                <div class="node-status">🔄 Current</div>
                            </div>
                            <div class="roadmap-dropdown" id="dropdown-network">
                                <div class="dropdown-content">
                                    <h4>🌐 Network Infrastructure</h4>
                                    <ul>
                                        <li>✅ VPS website server deployment</li>
                                        <li>✅ Node connection and management</li>
                                        <li>🔄 Real-time stats and monitoring</li>
                                        <li>🔄 Bandwidth siphon optimization</li>
                                        <li>⏳ Load balancing and scaling</li>
                                    </ul>
                                </div>
                            </div>
                        </div>
                        
                        <!-- Mobile & Cross-platform -->
                        <div class="roadmap-item future">
                            <div class="roadmap-node" data-phase="mobile">
                                <div class="node-icon">📱</div>
                                <div class="node-title">Mobile & Cross-platform</div>
                                <div class="node-status">⏳ Planned</div>
                            </div>
                            <div class="roadmap-dropdown" id="dropdown-mobile">
                                <div class="dropdown-content">
                                    <h4>📱 Mobile & Cross-platform</h4>
                                    <ul>
                                        <li>⏳ iOS mobile app</li>
                                        <li>⏳ Android mobile app</li>
                                        <li>⏳ Web-based client interface</li>
                                        <li>⏳ Cross-platform synchronization</li>
                                        <li>⏳ Mobile wallet integration</li>
                                    </ul>
                                </div>
                            </div>
                        </div>
                        
                        <!-- Advanced Features -->
                        <div class="roadmap-item future">
                            <div class="roadmap-node" data-phase="advanced">
                                <div class="node-icon">🚀</div>
                                <div class="node-title">Advanced Features</div>
                                <div class="node-status">🔮 Future</div>
                            </div>
                            <div class="roadmap-dropdown" id="dropdown-advanced">
                                <div class="dropdown-content">
                                    <h4>🚀 Advanced Features</h4>
                                    <ul>
                                        <li>🔮 AI-powered content recommendations</li>
                                        <li>🔮 Decentralized content marketplace</li>
                                        <li>🔮 Smart contracts for content licensing</li>
                                        <li>🔮 Multi-chain token support</li>
                                        <li>🔮 Anonymous content sharing</li>
                                    </ul>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
                
                <section class="live-stats" id="liveStats">
                    <h3>🔴 Live Network Statistics</h3>
                    <div class="stats-grid">
                        <div class="stat-card">
                            <h4>📈 Total Upload</h4>
                            <span class="stat-value" id="totalUpload">0 MB/s</span>
                        </div>
                        <div class="stat-card">
                            <h4>📉 Total Download</h4>
                            <span class="stat-value" id="totalDownload">0 MB/s</span>
                        </div>
                        <div class="stat-card">
                            <h4>👥 Active Clients</h4>
                            <span class="stat-value" id="activeClients">0</span>
                        </div>
                        <div class="stat-card">
                            <h4>🔄 VPS Siphon</h4>
                            <span class="stat-value" id="vpsSiphon">0 Mbps</span>
                        </div>
                    </div>
                    
                    <!-- Egg Discovery Stats -->
                    <div class="egg-discovery-section">
                        <h3>🥚 Live Egg Discovery Feed</h3>
                        <div class="stats-grid egg-stats">
                            <div class="stat-card egg-card">
                                <h4>🥚 Total Eggs Found</h4>
                                <span class="stat-value" id="totalEggsFound">0</span>
                            </div>
                            <div class="stat-card egg-card">
                                <h4>💰 Total GAT Earned</h4>
                                <span class="stat-value" id="totalGATEarned">0.0000</span>
                            </div>
                            <div class="stat-card egg-card">
                                <h4>🏆 Best Discovery</h4>
                                <span class="stat-value" id="bestDiscovery">None</span>
                            </div>
                            <div class="stat-card egg-card">
                                <h4>🔥 Recent Activity</h4>
                                <span class="stat-value" id="recentActivity">Waiting...</span>
                            </div>
                        </div>
                        
                        <!-- Recent Discoveries Feed -->
                        <div class="discoveries-feed">
                            <h4>📜 Recent Discoveries</h4>
                            <div class="discoveries-list" id="discoveriesList">
                                <div class="discovery-placeholder">Waiting for egg discoveries...</div>
                            </div>
                        </div>
                        
                        <!-- Rarity Distribution -->
                        <div class="rarity-distribution">
                            <h4>🌈 Egg Rarity Distribution</h4>
                            <div class="rarity-bars">
                                <div class="rarity-bar" data-rarity="common">
                                    <span class="rarity-label">🥚 Common</span>
                                    <div class="bar-fill" id="rarityCommon"></div>
                                    <span class="rarity-count" id="countCommon">0</span>
                                </div>
                                <div class="rarity-bar" data-rarity="uncommon">
                                    <span class="rarity-label">🟤 Uncommon</span>
                                    <div class="bar-fill" id="rarityUncommon"></div>
                                    <span class="rarity-count" id="countUncommon">0</span>
                                </div>
                                <div class="rarity-bar" data-rarity="rare">
                                    <span class="rarity-label">🔵 Rare</span>
                                    <div class="bar-fill" id="rarityRare"></div>
                                    <span class="rarity-count" id="countRare">0</span>
                                </div>
                                <div class="rarity-bar" data-rarity="epic">
                                    <span class="rarity-label">🟣 Epic</span>
                                    <div class="bar-fill" id="rarityEpic"></div>
                                    <span class="rarity-count" id="countEpic">0</span>
                                </div>
                                <div class="rarity-bar" data-rarity="legendary">
                                    <span class="rarity-label">🟡 Legendary</span>
                                    <div class="bar-fill" id="rarityLegendary"></div>
                                    <span class="rarity-count" id="countLegendary">0</span>
                                </div>
                                <div class="rarity-bar" data-rarity="mythical">
                                    <span class="rarity-label">⭐ Mythical</span>
                                    <div class="bar-fill" id="rarityMythical"></div>
                                    <span class="rarity-count" id="countMythical">0</span>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
            </main>
            
            <!-- Node Connect Log Overlay -->
            <div id="nodeLogOverlay" class="log-overlay hidden">
                <div class="log-container">
                    <div class="log-header">
                        <h3>📡 Node Logs</h3>
                        <button id="closeLogOverlay" class="close-btn">✕</button>
                    </div>
                    <div class="log-content" id="logContent">
                        <div class="log-entry">Connecting to node...</div>
                    </div>
                    <div class="log-controls">
                        <button id="clearLogs" class="btn btn-small">🗑️ Clear</button>
                        <button id="exportLogs" class="btn btn-small">💾 Export</button>
                        <label class="checkbox-label">
                            <input type="checkbox" id="autoScroll" checked>
                            Auto-scroll
                        </label>
                    </div>
                </div>
            </div>
            
            <script src="/static/main.js"></script>
            <script>
                // Update VPS allocation and client stats
                async function updateVPSStats() {
                    try {
                        const response = await fetch('/api/stats');
                        const data = await response.json();
                        
                        // Update VPS allocation (per-client based on 0.00178% pull)
                        const totalVpsAllocation = data.server_wide?.total_vps_allocation || 0;
                        const vpsPercent = data.server_wide?.vps_allocation_percent || 11.33;
                        const clientPullPercent = data.server_wide?.client_pull_percent || 0.00178;
                        document.getElementById('vpsAllocation').textContent = 
                            `${totalVpsAllocation.toFixed(4)} Mbps (${vpsPercent}% of ${clientPullPercent}% pull)`;
                        
                        // Update active nodes and users
                        document.getElementById('activeNodes').textContent = data.node_count || 0;
                        document.getElementById('activeUsers').textContent = data.server_wide?.active_clients || 0;
                        
                        // Update total upload/download
                        const totalUpload = data.server_wide?.total_upload || 0;
                        const totalDownload = data.server_wide?.total_download || 0;
                        document.getElementById('totalUploadStat').textContent = `${totalUpload.toFixed(2)} MB/s`;
                        document.getElementById('totalDownloadStat').textContent = `${totalDownload.toFixed(2)} MB/s`;
                        
                        // Update main live stats section
                        document.getElementById('totalUpload').textContent = `${totalUpload.toFixed(2)} MB/s`;
                        document.getElementById('totalDownload').textContent = `${totalDownload.toFixed(2)} MB/s`;
                        document.getElementById('activeClients').textContent = data.server_wide?.active_clients || 0;
                        document.getElementById('vpsSiphon').textContent = `${totalVpsAllocation.toFixed(4)} Mbps (VPS Allocation)`;
                        
                    } catch (error) {
                        console.error('Failed to update VPS stats:', error);
                    }
                }
                
                // Update every 3 seconds
                updateVPSStats();
                setInterval(updateVPSStats, 3000);
            </script>
        </body>
        </html>
        """
        return web.Response(text=html, content_type='text/html')
    
    async def download_page(self, request):
        """Download page with all packages"""
        
        # Get package info
        packages_info = {}
        for package_type in ['node', 'wallet', 'torrenter']:
            info_path = self.downloads_dir / f"{package_type}_info.json"
            try:
                with open(info_path, 'r') as f:
                    packages_info[package_type] = json.load(f)
            except:
                packages_info[package_type] = {
                    'name': f'GAT_{package_type.title()}_Package.zip',
                    'description': f'GAT {package_type.title()} Package',
                    'size_bytes': 0,
                    'version': '1.0.0'
                }
        
        html = f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>📥 Downloads - GAT Network</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/download" class="nav-link active">Download</a>
                        <a href="/stats" class="nav-link">Stats</a>
                        <a href="/about" class="nav-link">About</a>
                        <button id="nodeConnectBtn" class="node-connect-btn">📡 Connect Node</button>
                    </div>
                </nav>
            </header>
            
            <main class="download-page">
                <section class="page-header">
                    <h2>📥 Download GAT Network Components</h2>
                    <p>Choose your role in the GAT network ecosystem</p>
                </section>
                
                <section class="download-grid">
                    <div class="download-card">
                        <div class="card-icon">🏗️</div>
                        <h3>GAT Node Server</h3>
                        <p>Run a full GAT network node and earn from VPS burnage system</p>
                        <div class="package-details">
                            <div class="detail">
                                <span class="label">Version:</span>
                                <span class="value">{packages_info['node']['version']}</span>
                            </div>
                            <div class="detail">
                                <span class="label">Size:</span>
                                <span class="value">{packages_info['node']['size_bytes'] // 1024} KB</span>
                            </div>
                        </div>
                        <div class="features-list">
                            <ul>
                                <li>✅ Complete node server</li>
                                <li>✅ Integrated egging system</li>
                                <li>✅ Economics engine</li>
                                <li>✅ VPS launcher</li>
                                <li>✅ 11.33% VPS earnings</li>
                            </ul>
                        </div>
                        <a href="/downloads/{packages_info['node']['name']}" class="btn btn-primary download-btn" download>
                            📥 Download Node ({packages_info['node']['size_bytes'] // 1024} KB)
                        </a>
                    </div>
                    
                    <div class="download-card">
                        <div class="card-icon">💰</div>
                        <h3>GAT Wallet</h3>
                        <p>Manage DINO, CROC, and Green Egg tokens with blockchain integration</p>
                        <div class="package-details">
                            <div class="detail">
                                <span class="label">Version:</span>
                                <span class="value">{packages_info['wallet']['version']}</span>
                            </div>
                            <div class="detail">
                                <span class="label">Size:</span>
                                <span class="value">{packages_info['wallet']['size_bytes'] // 1024} KB</span>
                            </div>
                        </div>
                        <div class="features-list">
                            <ul>
                                <li>✅ Token management</li>
                                <li>✅ Blockchain integration</li>
                                <li>✅ Staking system</li>
                                <li>✅ Economics bridge</li>
                                <li>✅ Auto-redemption</li>
                            </ul>
                        </div>
                        <a href="/downloads/{packages_info['wallet']['name']}" class="btn btn-primary download-btn" download>
                            📥 Download Wallet ({packages_info['wallet']['size_bytes'] // 1024} KB)
                        </a>
                    </div>
                    
                    <div class="download-card featured">
                        <div class="card-icon">🌊</div>
                        <div class="featured-badge">Most Popular</div>
                        <h3>GAT Torrenter</h3>
                        <p>Stream and download content while earning tokens through bandwidth</p>
                        <div class="package-details">
                            <div class="detail">
                                <span class="label">Version:</span>
                                <span class="value">{packages_info['torrenter']['version']}</span>
                            </div>
                            <div class="detail">
                                <span class="label">Size:</span>
                                <span class="value">{packages_info['torrenter']['size_bytes'] // 1024} KB</span>
                            </div>
                        </div>
                        <div class="features-list">
                            <ul>
                                <li>✅ Media streaming</li>
                                <li>✅ Node connectivity</li>
                                <li>✅ Premium system</li>
                                <li>✅ Speed management</li>
                                <li>✅ VPS siphon (up to 2%)</li>
                                <li>✅ 3x egging multiplier</li>
                            </ul>
                        </div>
                        <a href="/downloads/{packages_info['torrenter']['name']}" class="btn btn-primary download-btn featured-btn" download>
                            🌟 Download Torrenter ({packages_info['torrenter']['size_bytes'] // 1024} KB)
                        </a>
                    </div>
                </section>
                
                <section class="installation-guide">
                    <h3>🔧 Installation Guide</h3>
                    <div class="guide-tabs">
                        <button class="tab-btn active" data-tab="node">Node Setup</button>
                        <button class="tab-btn" data-tab="wallet">Wallet Setup</button>
                        <button class="tab-btn" data-tab="torrenter">Torrenter Setup</button>
                    </div>
                    
                    <div class="tab-content active" id="node-tab">
                        <div class="guide-steps">
                            <div class="step">
                                <div class="step-number">1</div>
                                <div class="step-content">
                                    <h4>Download & Extract</h4>
                                    <p>Download the node package and extract to your VPS</p>
                                    <code>unzip GAT_Node_Package.zip</code>
                                </div>
                            </div>
                            <div class="step">
                                <div class="step-number">2</div>
                                <div class="step-content">
                                    <h4>Install Dependencies</h4>
                                    <p>Install required Python packages</p>
                                    <code>pip install -r requirements.txt</code>
                                </div>
                            </div>
                            <div class="step">
                                <div class="step-number">3</div>
                                <div class="step-content">
                                    <h4>Launch System</h4>
                                    <p>Start the complete VPS system</p>
                                    <code>python launch_complete_vps_system.py --daemon</code>
                                </div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="tab-content" id="wallet-tab">
                        <div class="guide-steps">
                            <div class="step">
                                <div class="step-number">1</div>
                                <div class="step-content">
                                    <h4>Download & Extract</h4>
                                    <p>Download wallet package and extract</p>
                                    <code>unzip GAT_Wallet_Package.zip</code>
                                </div>
                            </div>
                            <div class="step">
                                <div class="step-number">2</div>
                                <div class="step-content">
                                    <h4>Launch Wallet</h4>
                                    <p>Start the GAT wallet application</p>
                                    <code>python gat_wallet_app.py</code>
                                </div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="tab-content" id="torrenter-tab">
                        <div class="guide-steps">
                            <div class="step">
                                <div class="step-number">1</div>
                                <div class="step-content">
                                    <h4>Download & Extract</h4>
                                    <p>Download torrenter package</p>
                                    <code>unzip GAT_Torrenter_Package.zip</code>
                                </div>
                            </div>
                            <div class="step">
                                <div class="step-number">2</div>
                                <div class="step-content">
                                    <h4>Launch Torrenter</h4>
                                    <p>Start the GAT torrenter client</p>
                                    <code>python Main.py</code>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
            </main>
            
            <!-- Node Connect Log Overlay -->
            <div id="nodeLogOverlay" class="log-overlay hidden">
                <div class="log-container">
                    <div class="log-header">
                        <h3>📡 Node Logs</h3>
                        <button id="closeLogOverlay" class="close-btn">✕</button>
                    </div>
                    <div class="log-content" id="logContent">
                        <div class="log-entry">Connecting to node...</div>
                    </div>
                    <div class="log-controls">
                        <button id="clearLogs" class="btn btn-small">🗑️ Clear</button>
                        <button id="exportLogs" class="btn btn-small">💾 Export</button>
                        <label class="checkbox-label">
                            <input type="checkbox" id="autoScroll" checked>
                            Auto-scroll
                        </label>
                    </div>
                </div>
            </div>
            
            <script src="/static/main.js"></script>
        </body>
        </html>
        """
        return web.Response(text=html, content_type='text/html')
    
    async def stats_page(self, request):
        """Stats page with real-time bandwidth and economics data"""
        html = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>📊 Stats - GAT Network</title>
            <link rel="stylesheet" href="/static/styles.css">
            <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/download" class="nav-link">Download</a>
                        <a href="/stats" class="nav-link active">Stats</a>
                        <a href="/about" class="nav-link">About</a>
                        <button id="nodeConnectBtn" class="node-connect-btn">📡 Connect Node</button>
                    </div>
                </nav>
            </header>
            
            <main class="stats-page">
                <section class="page-header">
                    <h2>📊 Network Statistics</h2>
                    <p>Real-time GAT network performance and economics</p>
                </section>
                
                <section class="stats-overview">
                    <div class="stats-cards">
                        <div class="stat-card-large">
                            <h3>🌐 Network Overview</h3>
                            <div class="stat-grid">
                                <div class="stat-item">
                                    <span class="stat-label">Total Nodes</span>
                                    <span class="stat-value" id="totalNodes">0</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">Active Clients</span>
                                    <span class="stat-value" id="activeClients">0</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">Network Health</span>
                                    <span class="stat-value health-good" id="networkHealth">Good</span>
                                </div>
                            </div>
                        </div>
                        
                        <div class="stat-card-large">
                            <h3>📈 Bandwidth Stats</h3>
                            <div class="stat-grid">
                                <div class="stat-item">
                                    <span class="stat-label">Total Upload</span>
                                    <span class="stat-value" id="totalUploadRate">0 MB/s</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">Total Download</span>
                                    <span class="stat-value" id="totalDownloadRate">0 MB/s</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">Client VPS Siphon</span>
                                    <span class="stat-value" id="vpsSiphonRate">0 Mbps</span>
                                </div>
                                <div class="stat-item vps-allocation-stat">
                                    <span class="stat-label">VPS Allocation (11.33%)</span>
                                    <span class="stat-value" id="vpsAllocationRate">0.00 Mbps</span>
                                </div>
                            </div>
                        </div>
                        
                        <div class="stat-card-large">
                            <h3>💰 Token Economics</h3>
                            <div class="stat-grid">
                                <div class="stat-item">
                                    <span class="stat-label">DINO Circulating</span>
                                    <span class="stat-value" id="dinoSupply">0</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">CROC Circulating</span>
                                    <span class="stat-value" id="crocSupply">0</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">VPS Burnage</span>
                                    <span class="stat-value" id="vpsBurnage">11.33%</span>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
                
                <section class="charts-section">
                    <div class="chart-container">
                        <h3>📊 Bandwidth History</h3>
                        <canvas id="bandwidthChart" width="400" height="200"></canvas>
                    </div>
                    
                    <div class="chart-container">
                        <h3>🔄 VPS Siphon Distribution</h3>
                        <canvas id="siphonChart" width="400" height="200"></canvas>
                    </div>
                </section>
                
                <section class="client-list">
                    <h3>👥 Active Clients</h3>
                    <div class="client-table-container">
                        <table class="client-table" id="clientTable">
                            <thead>
                                <tr>
                                    <th>Client ID</th>
                                    <th>Upload Rate</th>
                                    <th>Download Rate</th>
                                    <th>VPS Siphon</th>
                                    <th>Egging Multiplier</th>
                                    <th>Status</th>
                                </tr>
                            </thead>
                            <tbody id="clientTableBody">
                                <tr>
                                    <td colspan="6" class="no-data">No active clients</td>
                                </tr>
                            </tbody>
                        </table>
                    </div>
                </section>
            </main>
            
            <!-- Node Connect Log Overlay -->
            <div id="nodeLogOverlay" class="log-overlay hidden">
                <div class="log-container">
                    <div class="log-header">
                        <h3>📡 Node Logs</h3>
                        <button id="closeLogOverlay" class="close-btn">✕</button>
                    </div>
                    <div class="log-content" id="logContent">
                        <div class="log-entry">Connecting to node...</div>
                    </div>
                    <div class="log-controls">
                        <button id="clearLogs" class="btn btn-small">🗑️ Clear</button>
                        <button id="exportLogs" class="btn btn-small">💾 Export</button>
                        <label class="checkbox-label">
                            <input type="checkbox" id="autoScroll" checked>
                            Auto-scroll
                        </label>
                    </div>
                </div>
            </div>
            
            <script src="/static/stats.js"></script>
        </body>
        </html>
        """
        return web.Response(text=html, content_type='text/html')
    
    async def about_page(self, request):
        """About page"""
        html = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>ℹ️ About - GAT Network</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/download" class="nav-link">Download</a>
                        <a href="/stats" class="nav-link">Stats</a>
                        <a href="/about" class="nav-link active">About</a>
                        <button id="nodeConnectBtn" class="node-connect-btn">📡 Connect Node</button>
                    </div>
                </nav>
            </header>
            
            <main class="about-page">
                <section class="page-header">
                    <h2>ℹ️ About GAT Network</h2>
                    <p>The future of decentralized content distribution with token economics</p>
                </section>
                
                <section class="about-content">
                    <div class="about-section">
                        <h3>🌟 What is GAT Network?</h3>
                        <p>GAT Network is a revolutionary decentralized torrent system that combines content distribution with token economics. Users earn DINO, CROC, and Green Egg tokens by contributing bandwidth, running nodes, and participating in the egging system.</p>
                    </div>
                    
                    <div class="about-section">
                        <h3>💰 Token Economics</h3>
                        <div class="token-info">
                            <div class="token-card">
                                <h4>🦕 DINO Tokens</h4>
                                <p>Earned through bandwidth contribution (upload/download)</p>
                                <div class="token-rate">1 DINO = 1 GAT</div>
                            </div>
                            <div class="token-card">
                                <h4>🐊 CROC Tokens</h4>
                                <p>Earned through torrent completion and high ratio maintenance</p>
                                <div class="token-rate">1 CROC = 2.5 GAT</div>
                            </div>
                            <div class="token-card">
                                <h4>🥚 Green Eggs</h4>
                                <p>Earned through node connection and egging power</p>
                                <div class="token-rate">1 Green Egg = 0.1 GAT</div>
                            </div>
                        </div>
                    </div>
                    
                    <div class="about-section">
                        <h3>🔄 VPS System</h3>
                        <p>The GAT Network operates on a sustainable VPS model:</p>
                        <ul>
                            <li><strong>11.33% VPS Burnage:</strong> A portion of all earnings supports network infrastructure</li>
                            <li><strong>Client VPS Siphon:</strong> Users can dedicate up to 2% bandwidth (max 5 Mbps) for egging power boost</li>
                            <li><strong>Egging Multiplier:</strong> Linear scaling from 1x to 3x based on VPS siphon contribution</li>
                            <li><strong>Auto-Distribution:</strong> Tokens automatically distributed to blockchain wallets</li>
                        </ul>
                    </div>
                    
                    <div class="about-section">
                        <h3>🏗️ Architecture</h3>
                        <div class="architecture-grid">
                            <div class="arch-component">
                                <h4>🌐 Node Server</h4>
                                <p>Handles client connections and economics tracking</p>
                            </div>
                            <div class="arch-component">
                                <h4>🥚 Egging Server</h4>
                                <p>Processes egging activities with queue system</p>
                            </div>
                            <div class="arch-component">
                                <h4>⛓️ Blockchain Integration</h4>
                                <p>Manages token minting and wallet interactions</p>
                            </div>
                            <div class="arch-component">
                                <h4>🌉 Economics Bridge</h4>
                                <p>Connects all systems for seamless token flow</p>
                            </div>
                        </div>
                    </div>
                </section>
            </main>
            
            <!-- Node Connect Log Overlay -->
            <div id="nodeLogOverlay" class="log-overlay hidden">
                <div class="log-container">
                    <div class="log-header">
                        <h3>📡 Node Logs</h3>
                        <button id="closeLogOverlay" class="close-btn">✕</button>
                    </div>
                    <div class="log-content" id="logContent">
                        <div class="log-entry">Connecting to node...</div>
                    </div>
                    <div class="log-controls">
                        <button id="clearLogs" class="btn btn-small">🗑️ Clear</button>
                        <button id="exportLogs" class="btn btn-small">💾 Export</button>
                        <label class="checkbox-label">
                            <input type="checkbox" id="autoScroll" checked>
                            Auto-scroll
                        </label>
                    </div>
                </div>
            </div>
            
            <script src="/static/main.js"></script>
        </body>
        </html>
        """
        return web.Response(text=html, content_type='text/html')
    
    # API Routes
    async def api_stats(self, request):
        """API endpoint for real-time stats"""
        stats = {
            'server_wide': self.bandwidth_stats['server_wide'],
            'clients': list(self.bandwidth_stats['clients'].values()),
            'node_count': len(self.connected_nodes),
            'egg_discovery': {
                'server_wide': self.egg_discovery_stats['server_wide'],
                'clients': list(self.egg_discovery_stats['clients'].values())
            },
            'token_earnings': {
                'server_wide': self.token_earnings_stats['server_wide'],
                'clients': list(self.token_earnings_stats['clients'].values())
            }
        }
        
        if self.economics_bridge:
            try:
                # Get aggregated economics data
                stats['economics'] = {
                    'total_distributed': self.economics_bridge.vps_earnings_tracker.get('total_distributed', 0),
                    'distribution_count': self.economics_bridge.vps_earnings_tracker.get('distribution_count', 0),
                    'auto_distribution_enabled': self.economics_bridge.auto_distribution.get('enabled', False)
                }
            except Exception as e:
                logger.warning(f"Failed to get economics stats: {e}")
        
        return web.json_response(stats)
    
    async def api_download(self, request):
        """API endpoint for download info"""
        package = request.match_info['package']
        info_path = self.downloads_dir / f"{package}_info.json"
        
        if info_path.exists():
            with open(info_path, 'r') as f:
                info = json.load(f)
            return web.json_response(info)
        else:
            return web.json_response({'error': 'Package not found'}, status=404)
    
    async def api_node_register(self, request):
        """API endpoint for node registration"""
        data = await request.json()
        node_id = data.get('node_id', str(uuid.uuid4()))
        
        # Register node
        self.connected_nodes[node_id] = {
            'registered_at': time.time(),
            'last_heartbeat': time.time(),
            'info': data
        }
        
        logger.info(f"Node registered: {node_id}")
        
        return web.json_response({
            'success': True,
            'node_id': node_id,
            'websocket_url': f'/ws/node/{node_id}'
        })
    
    async def api_client_heartbeat(self, request):
        """API endpoint for client heartbeat with bandwidth stats"""
        data = await request.json()
        client_id = data.get('client_id')
        
        if not client_id:
            return web.json_response({'error': 'Missing client_id'}, status=400)
        
        # Update bandwidth stats
        upload_rate = data.get('upload_rate', 0.0)  # MB/s
        download_rate = data.get('download_rate', 0.0)  # MB/s
        vps_siphon_rate = data.get('vps_siphon_rate', 0.0)  # Mbps

        # Optionally normalize siphon rate to a target percentage of total throughput
        try:
            if getattr(self, 'normalize_siphon', False) and getattr(self, 'target_siphon_percent', None) is not None:
                total_mb_s = max(upload_rate + download_rate, 0.0)  # MB/s
                vps_siphon_rate = (total_mb_s * 8.0) * (self.target_siphon_percent / 100.0)  # Mbps
        except Exception:
            pass

        client_stats = {
            'client_id': client_id,
            'upload_rate': upload_rate,
            'download_rate': download_rate,
            'vps_siphon_rate': vps_siphon_rate,
            'egging_multiplier': data.get('egging_multiplier', 1.0),
            'last_update': time.time()
        }
        
        # Process egg discovery data if present
        egg_data = data.get('egg_discovery', {})
        if egg_data:
            self.process_egg_discovery_update(client_id, egg_data)
        
        # Process token earnings data if present
        token_data = data.get('token_earnings', {})
        if token_data:
            self.process_token_earnings_update(client_id, token_data)
        
        self.bandwidth_stats['clients'][client_id] = client_stats
        
        # Calculate per-client VPS allocation based on their 0.00178% pull
        total_upload = sum(c.get('upload_rate', 0) for c in self.bandwidth_stats['clients'].values())
        total_download = sum(c.get('download_rate', 0) for c in self.bandwidth_stats['clients'].values())
        total_siphon = sum(c.get('vps_siphon_rate', 0) for c in self.bandwidth_stats['clients'].values())
        
        # Calculate VPS allocation per client: each client contributes 0.00178% of their bandwidth
        # VPS gets 11.33% of each client's 0.00178% contribution
        total_vps_allocation = 0.0
        client_pull_percent = self.bandwidth_stats['server_wide']['client_pull_percent']
        vps_allocation_percent = self.bandwidth_stats['server_wide']['vps_allocation_percent']
        
        for client in self.bandwidth_stats['clients'].values():
            # Client's total bandwidth in Mbps
            client_total_mbps = (client.get('upload_rate', 0) + client.get('download_rate', 0)) * 8.0
            
            # Client's 0.00178% pull contribution in Mbps
            client_pull_mbps = client_total_mbps * (client_pull_percent / 100.0)
            
            # VPS gets 11.33% of client's pull
            client_vps_allocation = client_pull_mbps * (vps_allocation_percent / 100.0)
            
            # Add to total VPS allocation
            total_vps_allocation += client_vps_allocation
            
            # Store per-client VPS allocation
            client['client_pull_mbps'] = client_pull_mbps
            client['vps_allocation_mbps'] = client_vps_allocation
        
        self.bandwidth_stats['server_wide'].update({
            'total_upload': total_upload,
            'total_download': total_download,
            'vps_siphon_rate': total_siphon,
            'total_vps_allocation': total_vps_allocation,
            'active_clients': len(self.bandwidth_stats['clients']),
            'last_update': time.time()
        })
        
        # Update economics if available
        if self.economics_bridge:
            try:
                self.economics_bridge.process_bandwidth_update(
                    client_id, 
                    client_stats['upload_rate'],
                    client_stats['download_rate']
                )
            except Exception as e:
                logger.warning(f"Economics update failed for {client_id}: {e}")
        
        return web.json_response({'success': True, 'server_stats': self.bandwidth_stats['server_wide']})
    
    async def api_egg_upload_ping(self, request):
        """API endpoint for client egg upload ping"""
        try:
            if not self.egg_distribution_server:
                return web.json_response({
                    'success': False,
                    'error': 'Egg distribution server not initialized'
                }, status=500)
            
            data = await request.json()
            
            # Add client IP and timestamp
            client_ip = request.remote
            data['client_ip'] = client_ip
            data['server_timestamp'] = time.time()
            
            logger.info(f"🔔 Received egg upload ping from {data.get('client_id', 'unknown')[:8]} at {client_ip}")
            
            # Process through server-side egg distribution system
            result = await self.egg_distribution_server.handle_egg_upload_ping(data)
            
            # Update VPS website statistics if successful
            if result['success']:
                # Update egg discovery stats for website
                if 'egg_discovery' not in self.egg_discovery_stats['server_wide']:
                    self.egg_discovery_stats['server_wide']['total_uploads'] = 0
                
                self.egg_discovery_stats['server_wide']['total_uploads'] = \
                    self.egg_discovery_stats['server_wide'].get('total_uploads', 0) + 1
                self.egg_discovery_stats['server_wide']['last_update'] = time.time()
                
                # Add VPS allocation to bandwidth stats
                self.bandwidth_stats['server_wide']['total_vps_allocation'] += result['vps_allocation']
            
            return web.json_response(result)
            
        except Exception as e:
            logger.error(f"❌ Egg upload ping failed: {e}")
            return web.json_response({
                'success': False,
                'error': str(e),
                'timestamp': time.time()
            }, status=500)
    
    async def api_egg_distribution_status(self, request):
        """API endpoint for egg distribution system status"""
        try:
            if not self.egg_distribution_server:
                return web.json_response({
                    'error': 'Egg distribution server not initialized',
                    'available': False
                })
            
            # Get comprehensive system status
            status = self.egg_distribution_server.get_system_status()
            
            # Add website-specific stats
            website_stats = {
                'website_clients': len(self.bandwidth_stats['clients']),
                'total_bandwidth': {
                    'upload': self.bandwidth_stats['server_wide']['total_upload'],
                    'download': self.bandwidth_stats['server_wide']['total_download']
                },
                'vps_website_allocation': self.bandwidth_stats['server_wide'].get('total_vps_allocation', 0.0)
            }
            
            return web.json_response({
                'available': True,
                'egg_distribution': status,
                'website_stats': website_stats,
                'integration_status': {
                    'pobw_mining_active': True,
                    'consensus_updates_enabled': True,
                    'hash_verification_enabled': True
                }
            })
            
        except Exception as e:
            logger.error(f"❌ Failed to get egg distribution status: {e}")
            return web.json_response({
                'error': str(e),
                'available': False
            }, status=500)
    
    def process_egg_discovery_update(self, client_id: str, egg_data: dict):
        """Process egg discovery data from client"""
        try:
            current_time = time.time()
            
            # Update or create client egg stats
            if client_id not in self.egg_discovery_stats['clients']:
                self.egg_discovery_stats['clients'][client_id] = {
                    'total_eggs_found': 0,
                    'session_eggs_found': 0,
                    'total_gat_earned': 0.0,
                    'session_gat_earned': 0.0,
                    'discovery_streak': 0,
                    'eggs_by_rarity': {
                        'common': 0,
                        'uncommon': 0,
                        'rare': 0,
                        'epic': 0,
                        'legendary': 0,
                        'mythical': 0
                    },
                    'best_discovery': None,
                    'last_discovery_time': None,
                    'last_update': current_time
                }
            
            client_stats = self.egg_discovery_stats['clients'][client_id]
            
            # Process new discoveries if any
            new_discoveries = egg_data.get('new_discoveries', [])
            for discovery in new_discoveries:
                rarity = discovery.get('rarity', 'common').lower()
                gat_reward = discovery.get('gat_reward', 0.0)
                
                # Update client stats
                client_stats['total_eggs_found'] += 1
                client_stats['session_eggs_found'] += 1
                client_stats['total_gat_earned'] += gat_reward
                client_stats['session_gat_earned'] += gat_reward
                client_stats['discovery_streak'] = egg_data.get('current_streak', 0)
                
                if rarity in client_stats['eggs_by_rarity']:
                    client_stats['eggs_by_rarity'][rarity] += 1
                
                # Update best discovery
                if not client_stats['best_discovery'] or gat_reward > client_stats['best_discovery'].get('gat_reward', 0):
                    client_stats['best_discovery'] = discovery
                
                client_stats['last_discovery_time'] = current_time
                
                # Update server-wide stats
                server_stats = self.egg_discovery_stats['server_wide']
                server_stats['total_eggs_found'] += 1
                server_stats['total_gat_earned'] += gat_reward
                server_stats['total_discoveries'] += 1
                
                if rarity in server_stats['eggs_by_rarity']:
                    server_stats['eggs_by_rarity'][rarity] += 1
                
                # Update best discovery
                if not server_stats['best_discovery'] or gat_reward > server_stats['best_discovery'].get('gat_reward', 0):
                    server_stats['best_discovery'] = {
                        'client_id': client_id,
                        'rarity': rarity,
                        'gat_reward': gat_reward,
                        'timestamp': current_time,
                        'discovery_title': discovery.get('title', f'{rarity.title()} Egg')
                    }
                
                # Add to recent discoveries (keep last 50)
                recent_discovery = {
                    'client_id': client_id,
                    'rarity': rarity,
                    'gat_reward': gat_reward,
                    'timestamp': current_time,
                    'title': discovery.get('title', f'{rarity.title()} Egg'),
                    'source': discovery.get('source', 'Unknown')
                }
                
                server_stats['recent_discoveries'].insert(0, recent_discovery)
                if len(server_stats['recent_discoveries']) > 50:
                    server_stats['recent_discoveries'] = server_stats['recent_discoveries'][:50]
                
                logger.info(f"🥚 Egg discovered by {client_id[:8]}: {rarity.title()} Egg (+{gat_reward:.4f} GAT)")
                
                # Record egg discovery in economics system
                if self.economics_bridge:
                    try:
                        self.economics_bridge.process_egg_discovery(
                            client_id,
                            rarity,
                            gat_reward,
                            discovery.get('source', 'Unknown')
                        )
                    except Exception as e:
                        logger.warning(f"Failed to record egg discovery in economics: {e}")
                
                # Broadcast egg discovery to all WebSocket connections
                asyncio.create_task(self.broadcast_egg_discovery(recent_discovery))
            
            # Update general stats from egg data
            if 'total_eggs_found' in egg_data:
                client_stats['total_eggs_found'] = egg_data['total_eggs_found']
            if 'total_gat_earned' in egg_data:
                client_stats['total_gat_earned'] = egg_data['total_gat_earned']
            if 'current_streak' in egg_data:
                client_stats['discovery_streak'] = egg_data['current_streak']
            
            client_stats['last_update'] = current_time
            server_stats['last_update'] = current_time
            
        except Exception as e:
            logger.error(f"Failed to process egg discovery update for {client_id}: {e}")
    
    def process_token_earnings_update(self, client_id: str, token_data: dict):
        """Process token earnings data from client"""
        try:
            current_time = time.time()
            
            # Initialize client token stats if not exists
            if client_id not in self.token_earnings_stats['clients']:
                self.token_earnings_stats['clients'][client_id] = {
                    'total_dino_earned': 0.0,
                    'total_croc_earned': 0.0,
                    'total_gat_earned': 0.0,
                    'session_dino_earned': 0.0,
                    'session_croc_earned': 0.0,
                    'session_gat_earned': 0.0,
                    'last_update': current_time,
                    'earning_sources': []
                }
            
            client_stats = self.token_earnings_stats['clients'][client_id]
            server_stats = self.token_earnings_stats['server_wide']
            
            # Process DINO earnings from seeding
            new_dino = token_data.get('new_dino_earned', 0.0)
            if new_dino > 0:
                client_stats['total_dino_earned'] = token_data.get('total_dino_earned', 0.0)
                client_stats['session_dino_earned'] = token_data.get('session_dino_earned', 0.0)
                
                # Update server-wide stats
                server_stats['total_dino_earned'] += new_dino
                server_stats['seeding_contributors'] = len([
                    c for c in self.token_earnings_stats['clients'].values() 
                    if c['total_dino_earned'] > 0
                ])
                
                logger.info(f"🦕 {client_id[:8]} earned {new_dino:.4f} DINO from {token_data.get('earning_source', 'seeding')}")
                
                # Record in economics system if available
                if self.economics_bridge:
                    try:
                        self.economics_bridge.process_dino_earnings(
                            client_id,
                            new_dino,
                            token_data.get('earning_source', 'seeding_siphon')
                        )
                    except Exception as e:
                        logger.warning(f"Failed to record DINO earnings in economics: {e}")
            
            # Update source tracking
            earning_source = token_data.get('earning_source', 'unknown')
            if earning_source not in client_stats['earning_sources']:
                client_stats['earning_sources'].append(earning_source)
            
            client_stats['last_update'] = current_time
            server_stats['last_update'] = current_time
            
        except Exception as e:
            logger.error(f"Failed to process token earnings update for {client_id}: {e}")
    
    async def broadcast_egg_discovery(self, discovery_data: dict):
        """Broadcast egg discovery to all WebSocket connections"""
        try:
            message = {
                'type': 'egg_discovery',
                'data': discovery_data
            }
            
            # Broadcast to stats WebSocket connections
            if hasattr(self, 'stats_viewers'):
                await self.broadcast_to_stats_viewers(json.dumps(message))
            
            # Broadcast to log viewers as special log entry
            log_message = {
                'type': 'log',
                'timestamp': discovery_data['timestamp'],
                'node_id': 'egging_system', 
                'level': 'EGG',
                'message': f"🥚 {discovery_data['title']} found by {discovery_data['client_id'][:8]} (+{discovery_data['gat_reward']:.4f} GAT)"
            }
            
            await self.broadcast_to_log_viewers(log_message)
            
        except Exception as e:
            logger.error(f"Failed to broadcast egg discovery: {e}")
    
    # WebSocket Routes
    async def websocket_node(self, request):
        """WebSocket for node connection and logs"""
        node_id = request.match_info['node_id']
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        logger.info(f"Node WebSocket connected: {node_id}")
        
        # Update node connection
        if node_id in self.connected_nodes:
            self.connected_nodes[node_id]['websocket'] = ws
        
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        msg_type = data.get('type')
                        
                        if msg_type == 'log':
                            # Broadcast log to all connected log viewers
                            log_data = {
                                'type': 'log',
                                'timestamp': time.time(),
                                'node_id': node_id,
                                'level': data.get('level', 'INFO'),
                                'message': data.get('message', '')
                            }
                            await self.broadcast_to_log_viewers(log_data)
                        
                        elif msg_type == 'heartbeat':
                            # Update node heartbeat
                            if node_id in self.connected_nodes:
                                self.connected_nodes[node_id]['last_heartbeat'] = time.time()
                                
                    except json.JSONDecodeError:
                        logger.warning(f"Invalid JSON from node {node_id}")
                
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"WebSocket error from node {node_id}: {ws.exception()}")
        
        except Exception as e:
            logger.error(f"Node WebSocket error: {e}")
        
        finally:
            # Clean up node connection
            if node_id in self.connected_nodes:
                self.connected_nodes[node_id].pop('websocket', None)
            logger.info(f"Node WebSocket disconnected: {node_id}")
        
        return ws
    
    async def websocket_stats(self, request):
        """WebSocket for real-time stats"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        logger.info("Stats WebSocket connected")
        
        # Add to stats viewers list
        if not hasattr(self, 'stats_viewers'):
            self.stats_viewers = set()
        self.stats_viewers.add(ws)
        
        try:
            # Send initial stats
            await ws.send_str(json.dumps({
                'type': 'stats',
                'data': {
                    'server_wide': self.bandwidth_stats['server_wide'],
                    'clients': list(self.bandwidth_stats['clients'].values()),
                    'egg_discovery': {
                        'server_wide': self.egg_discovery_stats['server_wide'],
                        'clients': list(self.egg_discovery_stats['clients'].values())
                    }
                }
            }))
            
            # Keep connection alive and send periodic updates
            while not ws.closed:
                await asyncio.sleep(5)  # Update every 5 seconds
                
                if not ws.closed:
                    await ws.send_str(json.dumps({
                        'type': 'stats',
                        'data': {
                            'server_wide': self.bandwidth_stats['server_wide'],
                            'clients': list(self.bandwidth_stats['clients'].values()),
                            'egg_discovery': {
                                'server_wide': self.egg_discovery_stats['server_wide'],
                                'clients': list(self.egg_discovery_stats['clients'].values())
                            }
                        }
                    }))
        
        except Exception as e:
            logger.error(f"Stats WebSocket error: {e}")
        
        finally:
            # Remove from stats viewers
            if hasattr(self, 'stats_viewers') and ws in self.stats_viewers:
                self.stats_viewers.remove(ws)
        
        logger.info("Stats WebSocket disconnected")
        return ws
    
    async def websocket_logs(self, request):
        """WebSocket for node log viewing"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        logger.info("Log viewer WebSocket connected")
        
        # Add to log viewers list
        if not hasattr(self, 'log_viewers'):
            self.log_viewers = set()
        self.log_viewers.add(ws)
        
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    # Handle log viewer commands
                    try:
                        data = json.loads(msg.data)
                        if data.get('type') == 'request_logs':
                            # Send recent logs
                            await ws.send_str(json.dumps({
                                'type': 'log',
                                'timestamp': time.time(),
                                'node_id': 'system',
                                'level': 'INFO',
                                'message': 'Log viewer connected'
                            }))
                    except:
                        pass
                
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"Log WebSocket error: {ws.exception()}")
        
        except Exception as e:
            logger.error(f"Log WebSocket error: {e}")
        
        finally:
            # Remove from log viewers
            if hasattr(self, 'log_viewers') and ws in self.log_viewers:
                self.log_viewers.remove(ws)
            logger.info("Log viewer WebSocket disconnected")
        
        return ws
    
    async def broadcast_to_log_viewers(self, log_data):
        """Broadcast log data to all connected log viewers"""
        if not hasattr(self, 'log_viewers'):
            return
        
        message = json.dumps(log_data)
        disconnected = set()
        
        for ws in self.log_viewers:
            try:
                if not ws.closed:
                    await ws.send_str(message)
                else:
                    disconnected.add(ws)
            except:
                disconnected.add(ws)
        
        # Clean up disconnected viewers
        for ws in disconnected:
            self.log_viewers.discard(ws)
    
    async def broadcast_to_stats_viewers(self, message):
        """Broadcast message to all connected stats viewers"""
        if not hasattr(self, 'stats_viewers'):
            return
        
        disconnected = set()
        
        for ws in self.stats_viewers:
            try:
                if not ws.closed:
                    await ws.send_str(message)
                else:
                    disconnected.add(ws)
            except:
                disconnected.add(ws)
        
        # Clean up disconnected viewers
        for ws in disconnected:
            self.stats_viewers.discard(ws)
    
    async def start_server(self):
        """Start the web server"""
        # Create static directory first
        os.makedirs('website_static', exist_ok=True)
        self.create_static_files()
        
        # Then setup routes (which references static directory)
        self.setup_routes()
        
        runner = web.AppRunner(self.app)
        await runner.setup()
        
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        
        logger.info(f"🌐 VPS Website Server running on http://{self.host}:{self.port}")
        
        return runner
    
    def create_static_files(self):
        """Create static CSS and JS files"""
        self.create_css_file()
        self.create_js_file()
        self.create_stats_js_file()
    
    def create_css_file(self):
        """Create main CSS file"""
        css_content = """
        /* GAT Network Website Styles - Dark Theme Matching Client */
        :root {
            --primary-color: #6a0dad;
            --primary-hover: #8a2dd4;
            --primary-pressed: #ffffff;
            --background-color: #0a0a0f;
            --surface-color: #13131a;
            --surface-hover: #1a1a24;
            --accent-color: #6a0dad;
            --text-color: #ffffff;
            --text-muted: #e8e8e8;
            --border-color: #6a0dad;
            --border-hover: #8a2dd4;
            --success-color: #27ae60;
            --warning-color: #f39c12;
            --error-color: #e74c3c;
            --card-bg: #13131a;
            --card-border: #6a0dad;
            --button-bg: transparent;
            --button-hover-bg: rgba(106,13,173,0.2);
            --button-pressed-bg: rgba(255,255,255,0.1);
        }
        
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: var(--background-color);
            color: var(--text-color);
            line-height: 1.6;
        }
        
        /* Navigation */
        .navbar {
            background: var(--surface-color);
            padding: 1rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--border-color);
        }
        
        .nav-brand h1 {
            color: var(--accent-color);
            font-size: 1.5rem;
            font-weight: bold;
        }
        
        .nav-menu {
            display: flex;
            align-items: center;
            gap: 2rem;
        }
        
        .nav-link {
            color: var(--text-color);
            text-decoration: none;
            padding: 0.5rem 1rem;
            border: 2px solid var(--border-color);
            border-radius: 8px;
            transition: all 0.2s;
            background: var(--button-bg);
        }
        
        .nav-link:hover,
        .nav-link.active {
            border-color: var(--border-hover);
            background-color: var(--button-hover-bg);
        }
        
        .node-connect-btn {
            background: var(--button-bg);
            color: var(--text-color);
            border: 2px solid var(--border-color);
            padding: 0.5rem 1rem;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s;
            font-weight: bold;
        }
        
        .node-connect-btn:hover {
            border-color: var(--border-hover);
            background: var(--button-hover-bg);
        }
        
        .node-connect-btn:active {
            border-color: var(--primary-pressed);
            background: var(--button-pressed-bg);
        }
        
        .node-connect-btn.connected {
            background: var(--success-color);
            border-color: var(--success-color);
            color: white;
        }
        
        /* Main content */
        main {
            max-width: 1200px;
            margin: 0 auto;
            padding: 2rem;
        }
        
        /* Hero section */
        .hero {
            text-align: center;
            padding: 4rem 0;
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            margin-bottom: 2rem;
        }
        
        .hero h2 {
            font-size: 2.5rem;
            margin-bottom: 1rem;
        }
        
        .hero p {
            font-size: 1.2rem;
            margin-bottom: 2rem;
            color: var(--text-muted);
        }
        
        .cta-buttons {
            display: flex;
            gap: 1rem;
            justify-content: center;
        }
        
        /* Buttons */
        .btn {
            display: inline-block;
            padding: 0.75rem 1.5rem;
            border-radius: 8px;
            text-decoration: none;
            font-weight: bold;
            cursor: pointer;
            border: 2px solid var(--border-color);
            background: var(--button-bg);
            color: var(--text-color);
            transition: all 0.2s;
        }
        
        .btn-primary {
            border-color: var(--primary-color);
            color: var(--primary-color);
        }
        
        .btn-primary:hover {
            border-color: var(--primary-hover);
            background: var(--button-hover-bg);
            transform: translateY(-2px);
        }
        
        .btn-primary:active {
            border-color: var(--primary-pressed);
            background: var(--button-pressed-bg);
        }
        
        .btn-secondary {
            border-color: var(--border-color);
            color: var(--text-color);
        }
        
        .btn-secondary:hover {
            border-color: var(--border-hover);
            background: var(--button-hover-bg);
            transform: translateY(-2px);
        }
        
        .btn-small {
            padding: 0.25rem 0.5rem;
            font-size: 0.8rem;
        }
        
        /* Feature cards */
        .features {
            margin-bottom: 3rem;
        }
        
        .feature-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .feature-card {
            background: var(--card-bg);
            padding: 2rem;
            border-radius: 8px;
            border: 1px solid var(--card-border);
            transition: all 0.2s;
        }
        
        .feature-card:hover {
            border-color: var(--border-hover);
            background: var(--surface-hover);
        }
        
        .feature-card h3 {
            color: var(--accent-color);
            margin-bottom: 1rem;
            font-weight: bold;
        }
        
        .feature-stats {
            margin-top: 1rem;
            padding-top: 1rem;
            border-top: 1px solid var(--border-color);
            color: var(--text-muted);
        }
        
        /* Live stats */
        .live-stats {
            background: var(--surface-color);
            padding: 2rem;
            border-radius: 8px;
            border: 1px solid var(--border-color);
        }
        
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1rem;
            margin-top: 1rem;
        }
        
        .stat-card {
            background: var(--background-color);
            padding: 1.5rem;
            border-radius: 4px;
            text-align: center;
        }
        
        .stat-card h4 {
            color: var(--text-muted);
            font-size: 0.9rem;
            margin-bottom: 0.5rem;
        }
        
        .stat-value {
            font-size: 1.5rem;
            font-weight: bold;
            color: var(--accent-color);
        }
        
        /* Roadmap Section */
        .roadmap-section {
            margin: 3rem 0;
            padding: 2rem;
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
        }
        
        .roadmap-header {
            text-align: center;
            margin-bottom: 3rem;
        }
        
        .roadmap-header h2 {
            color: var(--accent-color);
            font-size: 2.5rem;
            margin-bottom: 1rem;
            font-weight: bold;
        }
        
        .roadmap-header p {
            color: var(--text-muted);
            font-size: 1.1rem;
        }
        
        .roadmap-container {
            display: flex;
            flex-direction: column;
            gap: 2rem;
            position: relative;
        }
        
        .roadmap-item {
            position: relative;
            display: flex;
            align-items: flex-start;
            gap: 1rem;
        }
        
        .roadmap-node {
            display: flex;
            flex-direction: column;
            align-items: center;
            min-width: 150px;
            padding: 1rem;
            background: var(--button-bg);
            border: 2px solid var(--border-color);
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.3s ease;
            z-index: 2;
        }
        
        .roadmap-item.completed .roadmap-node {
            border-color: var(--success-color);
            background: rgba(39, 174, 96, 0.1);
        }
        
        .roadmap-item.current .roadmap-node {
            border-color: var(--primary-color);
            background: var(--button-hover-bg);
            animation: pulse 2s infinite;
        }
        
        .roadmap-item.future .roadmap-node {
            border-color: var(--border-color);
            background: var(--button-bg);
            opacity: 0.8;
        }
        
        .roadmap-node:hover {
            border-color: var(--border-hover);
            background: var(--button-hover-bg);
            transform: translateY(-2px);
        }
        
        .node-icon {
            font-size: 2rem;
            margin-bottom: 0.5rem;
        }
        
        .node-title {
            font-weight: bold;
            color: var(--text-color);
            text-align: center;
            font-size: 1rem;
            margin-bottom: 0.5rem;
        }
        
        .node-status {
            font-size: 0.8rem;
            color: var(--text-muted);
            text-align: center;
        }
        
        .roadmap-item.completed .node-status {
            color: var(--success-color);
            font-weight: bold;
        }
        
        .roadmap-item.current .node-status {
            color: var(--primary-color);
            font-weight: bold;
        }
        
        .roadmap-dropdown {
            flex: 1;
            background: var(--surface-color);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 1.5rem;
            opacity: 0;
            max-height: 0;
            overflow: hidden;
            transition: all 0.3s ease;
            margin-left: 1rem;
        }
        
        .roadmap-dropdown.active {
            opacity: 1;
            max-height: 300px;
        }
        
        .dropdown-content h4 {
            color: var(--accent-color);
            margin-bottom: 1rem;
            font-size: 1.2rem;
            font-weight: bold;
        }
        
        .dropdown-content ul {
            list-style: none;
            padding: 0;
        }
        
        .dropdown-content li {
            padding: 0.5rem 0;
            color: var(--text-color);
            border-bottom: 1px solid rgba(106, 13, 173, 0.2);
        }
        
        .dropdown-content li:last-child {
            border-bottom: none;
        }
        
        /* Pulse animation for current phase */
        @keyframes pulse {
            0% {
                box-shadow: 0 0 0 0 rgba(106, 13, 173, 0.7);
            }
            70% {
                box-shadow: 0 0 0 10px rgba(106, 13, 173, 0);
            }
            100% {
                box-shadow: 0 0 0 0 rgba(106, 13, 173, 0);
            }
        }
        
        /* Responsive roadmap */
        @media (max-width: 768px) {
            .roadmap-item {
                flex-direction: column;
            }
            
            .roadmap-dropdown {
                margin-left: 0;
                margin-top: 1rem;
            }
            
            .roadmap-node {
                min-width: auto;
                width: 100%;
            }
        }
        
        /* Download page */
        .download-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 2rem;
            margin: 2rem 0;
        }
        
        .download-card {
            background: var(--surface-color);
            border-radius: 8px;
            padding: 2rem;
            border: 1px solid var(--border-color);
            position: relative;
        }
        
        .download-card.featured {
            border: 2px solid var(--accent-color);
        }
        
        .featured-badge {
            position: absolute;
            top: -10px;
            right: 20px;
            background: var(--accent-color);
            color: white;
            padding: 0.25rem 0.5rem;
            border-radius: 4px;
            font-size: 0.8rem;
        }
        
        .card-icon {
            font-size: 3rem;
            text-align: center;
            margin-bottom: 1rem;
        }
        
        .package-details {
            margin: 1rem 0;
        }
        
        .detail {
            display: flex;
            justify-content: space-between;
            margin-bottom: 0.5rem;
        }
        
        .features-list ul {
            list-style: none;
        }
        
        .features-list li {
            padding: 0.25rem 0;
        }
        
        .download-btn {
            width: 100%;
            text-align: center;
            margin-top: 1rem;
        }
        
        .featured-btn {
            background: var(--accent-color);
            font-size: 1.1rem;
        }
        
        /* Installation guide */
        .installation-guide {
            margin-top: 3rem;
        }
        
        .guide-tabs {
            display: flex;
            margin-bottom: 2rem;
        }
        
        .tab-btn {
            background: var(--surface-color);
            border: 1px solid var(--border-color);
            color: var(--text-color);
            padding: 0.75rem 1.5rem;
            cursor: pointer;
            border-radius: 4px 4px 0 0;
        }
        
        .tab-btn.active {
            background: var(--primary-color);
        }
        
        .tab-content {
            display: none;
            background: var(--surface-color);
            padding: 2rem;
            border-radius: 0 8px 8px 8px;
        }
        
        .tab-content.active {
            display: block;
        }
        
        .guide-steps {
            display: flex;
            flex-direction: column;
            gap: 2rem;
        }
        
        .step {
            display: flex;
            gap: 1rem;
        }
        
        .step-number {
            background: var(--accent-color);
            color: white;
            width: 2rem;
            height: 2rem;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            flex-shrink: 0;
        }
        
        .step-content code {
            background: var(--background-color);
            padding: 0.5rem;
            border-radius: 4px;
            display: block;
            margin-top: 0.5rem;
        }
        
        /* Log overlay */
        .log-overlay {
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.8);
            z-index: 1000;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        
        .log-overlay.hidden {
            display: none;
        }
        
        .log-container {
            background: var(--surface-color);
            width: 90%;
            max-width: 800px;
            height: 80%;
            border-radius: 8px;
            display: flex;
            flex-direction: column;
        }
        
        .log-header {
            padding: 1rem;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .close-btn {
            background: var(--error-color);
            color: white;
            border: none;
            width: 2rem;
            height: 2rem;
            border-radius: 4px;
            cursor: pointer;
        }
        
        .log-content {
            flex: 1;
            overflow-y: auto;
            padding: 1rem;
            background: var(--background-color);
            font-family: monospace;
            font-size: 0.9rem;
        }
        
        .log-entry {
            padding: 0.25rem 0;
            border-bottom: 1px solid var(--border-color);
        }
        
        .log-entry.info { color: #3498db; }
        .log-entry.warning { color: #f39c12; }
        .log-entry.error { color: #e74c3c; }
        .log-entry.success { color: #27ae60; }
        
        .log-controls {
            padding: 1rem;
            border-top: 1px solid var(--border-color);
            display: flex;
            gap: 1rem;
            align-items: center;
        }
        
        .checkbox-label {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            color: var(--text-muted);
            margin-left: auto;
        }
        
        /* Stats page */
        .stats-overview {
            margin-bottom: 3rem;
        }
        
        .stats-cards {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 2rem;
        }
        
        .stat-card-large {
            background: var(--surface-color);
            padding: 2rem;
            border-radius: 8px;
            border: 1px solid var(--border-color);
        }
        
        .stat-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 1rem;
            margin-top: 1rem;
        }
        
        .stat-item {
            text-align: center;
        }
        
        .stat-label {
            display: block;
            color: var(--text-muted);
            font-size: 0.9rem;
        }
        
        .health-good { color: var(--success-color); }
        .health-warning { color: var(--warning-color); }
        .health-error { color: var(--error-color); }
        
        .charts-section {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 2rem;
            margin-bottom: 3rem;
        }
        
        .chart-container {
            background: var(--surface-color);
            padding: 2rem;
            border-radius: 8px;
            border: 1px solid var(--border-color);
        }
        
        /* Client table */
        .client-table-container {
            background: var(--surface-color);
            border-radius: 8px;
            overflow: hidden;
            border: 1px solid var(--border-color);
        }
        
        .client-table {
            width: 100%;
            border-collapse: collapse;
        }
        
        .client-table th,
        .client-table td {
            padding: 1rem;
            text-align: left;
            border-bottom: 1px solid var(--border-color);
        }
        
        .client-table th {
            background: var(--background-color);
            color: var(--text-muted);
            font-weight: bold;
        }
        
        .no-data {
            text-align: center;
            color: var(--text-muted);
        }
        
        /* About page */
        .about-content {
            display: flex;
            flex-direction: column;
            gap: 3rem;
        }
        
        .about-section {
            background: var(--surface-color);
            padding: 2rem;
            border-radius: 8px;
            border: 1px solid var(--border-color);
        }
        
        .token-info {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 1rem;
            margin-top: 1rem;
        }
        
        .token-card {
            background: var(--background-color);
            padding: 1.5rem;
            border-radius: 4px;
            text-align: center;
        }
        
        .token-rate {
            background: var(--accent-color);
            color: white;
            padding: 0.5rem;
            border-radius: 4px;
            margin-top: 1rem;
            font-weight: bold;
        }
        
        .architecture-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 1rem;
            margin-top: 1rem;
        }
        
        .arch-component {
            background: var(--background-color);
            padding: 1.5rem;
            border-radius: 4px;
            text-align: center;
        }
        
        /* Egg Discovery Section */
        .egg-discovery-section {
            margin-top: 2rem;
            background: var(--surface-color);
            border-radius: 8px;
            padding: 2rem;
            border: 1px solid var(--border-color);
        }
        
        .egg-discovery-section h3 {
            color: var(--accent-color);
            margin-bottom: 1.5rem;
            text-align: center;
            font-size: 1.8rem;
        }
        
        .egg-stats {
            margin-bottom: 2rem;
        }
        
        .egg-card {
            background: linear-gradient(45deg, var(--surface-color), var(--surface-hover));
            border: 2px solid var(--accent-color);
            position: relative;
            overflow: hidden;
        }
        
        .egg-card::before {
            content: '';
            position: absolute;
            top: 0;
            left: -100%;
            width: 100%;
            height: 100%;
            background: linear-gradient(90deg, transparent, rgba(106, 13, 173, 0.2), transparent);
            animation: shimmer 3s infinite;
        }
        
        @keyframes shimmer {
            0% { left: -100%; }
            100% { left: 100%; }
        }
        
        .discoveries-feed {
            margin: 2rem 0;
        }
        
        .discoveries-feed h4 {
            color: var(--text-color);
            margin-bottom: 1rem;
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }
        
        .discoveries-list {
            background: var(--background-color);
            border-radius: 4px;
            max-height: 300px;
            overflow-y: auto;
            border: 1px solid var(--border-color);
        }
        
        .discovery-item {
            padding: 0.75rem 1rem;
            border-bottom: 1px solid rgba(106, 13, 173, 0.2);
            display: flex;
            align-items: center;
            gap: 0.5rem;
            transition: background 0.3s ease;
            animation: fadeInDown 0.5s ease-out;
        }
        
        .discovery-item:hover {
            background: var(--surface-hover);
        }
        
        .discovery-item:last-child {
            border-bottom: none;
        }
        
        @keyframes fadeInDown {
            from {
                opacity: 0;
                transform: translateY(-10px);
            }
            to {
                opacity: 1;
                transform: translateY(0);
            }
        }
        
        .discovery-rarity {
            font-size: 1.2rem;
            margin-right: 0.5rem;
        }
        
        .discovery-info {
            flex: 1;
        }
        
        .discovery-title {
            font-weight: bold;
            color: var(--text-color);
        }
        
        .discovery-details {
            font-size: 0.9rem;
            color: var(--text-muted);
        }
        
        .discovery-gat {
            color: var(--success-color);
            font-weight: bold;
            font-size: 1.1rem;
        }
        
        .discovery-placeholder {
            text-align: center;
            color: var(--text-muted);
            padding: 2rem;
            font-style: italic;
        }
        
        .rarity-distribution {
            margin-top: 2rem;
        }
        
        .rarity-distribution h4 {
            color: var(--text-color);
            margin-bottom: 1rem;
        }
        
        .rarity-bars {
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }
        
        .rarity-bar {
            display: flex;
            align-items: center;
            gap: 1rem;
            padding: 0.5rem;
            background: var(--background-color);
            border-radius: 4px;
            border: 1px solid var(--border-color);
        }
        
        .rarity-label {
            min-width: 120px;
            font-weight: bold;
        }
        
        .bar-fill {
            flex: 1;
            height: 20px;
            background: var(--surface-color);
            border-radius: 10px;
            position: relative;
            overflow: hidden;
        }
        
        .bar-fill::after {
            content: '';
            position: absolute;
            left: 0;
            top: 0;
            height: 100%;
            width: var(--fill-percent, 0%);
            background: var(--rarity-color, var(--accent-color));
            border-radius: 10px;
            transition: width 0.5s ease;
        }
        
        .rarity-bar[data-rarity="common"] .bar-fill::after {
            background: #888888;
        }
        
        .rarity-bar[data-rarity="uncommon"] .bar-fill::after {
            background: #8B4513;
        }
        
        .rarity-bar[data-rarity="rare"] .bar-fill::after {
            background: #0066CC;
        }
        
        .rarity-bar[data-rarity="epic"] .bar-fill::after {
            background: #8B00FF;
        }
        
        .rarity-bar[data-rarity="legendary"] .bar-fill::after {
            background: #FFD700;
        }
        
        .rarity-bar[data-rarity="mythical"] .bar-fill::after {
            background: #FF1493;
        }
        
        .rarity-count {
            min-width: 50px;
            text-align: right;
            font-weight: bold;
            color: var(--text-color);
        }
        
        /* Responsive */
        @media (max-width: 768px) {
            .nav-menu {
                flex-direction: column;
                gap: 1rem;
            }
            
            .hero h2 {
                font-size: 2rem;
            }
            
            .cta-buttons {
                flex-direction: column;
                align-items: center;
            }
            
            main {
                padding: 1rem;
            }
            
            .log-container {
                width: 95%;
                height: 90%;
            }
            
            .rarity-bar {
                flex-direction: column;
                align-items: flex-start;
                gap: 0.5rem;
            }
            
            .bar-fill {
                width: 100%;
            }
        }
        """
        
        with open('website_static/styles.css', 'w') as f:
            f.write(css_content)
    
    def create_js_file(self):
        """Create main JavaScript file"""
        js_content = """
        // GAT Network Website JavaScript
        class GATWebsite {
            constructor() {
                this.statsWS = null;
                this.logWS = null;
                this.nodeConnected = false;
                this.autoScroll = true;
                
                this.init();
            }
            
            init() {
                this.setupEventListeners();
                this.setupRoadmap();
                this.connectStatsWebSocket();
                this.setupTabs();
                this.loadInitialStats();
            }
            
            setupEventListeners() {
                // Node connect button
                const nodeConnectBtn = document.getElementById('nodeConnectBtn');
                if (nodeConnectBtn) {
                    nodeConnectBtn.addEventListener('click', () => this.toggleNodeConnection());
                }
                
                // Log overlay controls
                const closeLogOverlay = document.getElementById('closeLogOverlay');
                if (closeLogOverlay) {
                    closeLogOverlay.addEventListener('click', () => this.hideLogOverlay());
                }
                
                const clearLogs = document.getElementById('clearLogs');
                if (clearLogs) {
                    clearLogs.addEventListener('click', () => this.clearLogs());
                }
                
                const exportLogs = document.getElementById('exportLogs');
                if (exportLogs) {
                    exportLogs.addEventListener('click', () => this.exportLogs());
                }
                
                const autoScrollCheckbox = document.getElementById('autoScroll');
                if (autoScrollCheckbox) {
                    autoScrollCheckbox.addEventListener('change', (e) => {
                        this.autoScroll = e.target.checked;
                    });
                }
                
                // Close overlay on escape
                document.addEventListener('keydown', (e) => {
                    if (e.key === 'Escape') {
                        this.hideLogOverlay();
                    }
                });
            }
            
            setupRoadmap() {
                // Setup roadmap node click handlers
                const roadmapNodes = document.querySelectorAll('.roadmap-node');
                
                roadmapNodes.forEach(node => {
                    node.addEventListener('click', () => {
                        const phase = node.dataset.phase;
                        const dropdown = document.getElementById(`dropdown-${phase}`);
                        
                        if (dropdown) {
                            // Close all other dropdowns
                            const allDropdowns = document.querySelectorAll('.roadmap-dropdown');
                            allDropdowns.forEach(dd => {
                                if (dd !== dropdown) {
                                    dd.classList.remove('active');
                                }
                            });
                            
                            // Toggle current dropdown
                            dropdown.classList.toggle('active');
                        }
                    });
                });
                
                // Close dropdowns when clicking outside
                document.addEventListener('click', (e) => {
                    if (!e.target.closest('.roadmap-item')) {
                        const allDropdowns = document.querySelectorAll('.roadmap-dropdown');
                        allDropdowns.forEach(dropdown => {
                            dropdown.classList.remove('active');
                        });
                    }
                });
            }
            
            setupTabs() {
                const tabBtns = document.querySelectorAll('.tab-btn');
                const tabContents = document.querySelectorAll('.tab-content');
                
                tabBtns.forEach(btn => {
                    btn.addEventListener('click', () => {
                        const tabId = btn.dataset.tab;
                        
                        // Update buttons
                        tabBtns.forEach(b => b.classList.remove('active'));
                        btn.classList.add('active');
                        
                        // Update content
                        tabContents.forEach(content => {
                            content.classList.remove('active');
                            if (content.id === `${tabId}-tab`) {
                                content.classList.add('active');
                            }
                        });
                    });
                });
            }
            
            connectStatsWebSocket() {
                const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
                const wsUrl = `${protocol}//${window.location.host}/ws/stats`;
                
                this.statsWS = new WebSocket(wsUrl);
                
                this.statsWS.onopen = () => {
                    console.log('Stats WebSocket connected');
                };
                
                this.statsWS.onmessage = (event) => {
                    const data = JSON.parse(event.data);
                    if (data.type === 'stats') {
                        this.updateStats(data.data);
                    } else if (data.type === 'egg_discovery') {
                        this.handleEggDiscovery(data.data);
                    }
                };
                
                this.statsWS.onclose = () => {
                    console.log('Stats WebSocket disconnected, reconnecting...');
                    setTimeout(() => this.connectStatsWebSocket(), 5000);
                };
                
                this.statsWS.onerror = (error) => {
                    console.error('Stats WebSocket error:', error);
                };
            }
            
            connectLogWebSocket() {
                const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
                const wsUrl = `${protocol}//${window.location.host}/ws/logs`;
                
                this.logWS = new WebSocket(wsUrl);
                
                this.logWS.onopen = () => {
                    console.log('Log WebSocket connected');
                    this.addLogEntry('system', 'INFO', 'Connected to node logs');
                };
                
                this.logWS.onmessage = (event) => {
                    const data = JSON.parse(event.data);
                    if (data.type === 'log') {
                        this.addLogEntry(data.node_id, data.level, data.message, data.timestamp);
                    }
                };
                
                this.logWS.onclose = () => {
                    console.log('Log WebSocket disconnected');
                    this.addLogEntry('system', 'WARNING', 'Disconnected from node logs');
                };
                
                this.logWS.onerror = (error) => {
                    console.error('Log WebSocket error:', error);
                    this.addLogEntry('system', 'ERROR', `WebSocket error: ${error}`);
                };
            }
            
            toggleNodeConnection() {
                const btn = document.getElementById('nodeConnectBtn');
                const overlay = document.getElementById('nodeLogOverlay');
                
                if (!this.nodeConnected) {
                    // Connect to node
                    this.nodeConnected = true;
                    btn.textContent = '📡 Connected';
                    btn.classList.add('connected');
                    
                    // Show log overlay
                    overlay.classList.remove('hidden');
                    
                    // Connect to log WebSocket
                    this.connectLogWebSocket();
                } else {
                    // Disconnect from node
                    this.nodeConnected = false;
                    btn.textContent = '📡 Connect Node';
                    btn.classList.remove('connected');
                    
                    // Hide log overlay
                    overlay.classList.add('hidden');
                    
                    // Disconnect log WebSocket
                    if (this.logWS) {
                        this.logWS.close();
                        this.logWS = null;
                    }
                }
            }
            
            hideLogOverlay() {
                const overlay = document.getElementById('nodeLogOverlay');
                overlay.classList.add('hidden');
                
                // Update button state
                const btn = document.getElementById('nodeConnectBtn');
                this.nodeConnected = false;
                btn.textContent = '📡 Connect Node';
                btn.classList.remove('connected');
                
                // Disconnect WebSocket
                if (this.logWS) {
                    this.logWS.close();
                    this.logWS = null;
                }
            }
            
            addLogEntry(nodeId, level, message, timestamp = null) {
                const logContent = document.getElementById('logContent');
                if (!logContent) return;
                
                const time = timestamp ? new Date(timestamp * 1000) : new Date();
                const timeStr = time.toLocaleTimeString();
                
                const entry = document.createElement('div');
                entry.className = `log-entry ${level.toLowerCase()}`;
                entry.innerHTML = `[${timeStr}] [${nodeId}] [${level}] ${this.escapeHtml(message)}`;
                
                logContent.appendChild(entry);
                
                // Auto-scroll to bottom
                if (this.autoScroll) {
                    logContent.scrollTop = logContent.scrollHeight;
                }
                
                // Limit log entries to prevent memory issues
                const entries = logContent.children;
                if (entries.length > 1000) {
                    logContent.removeChild(entries[0]);
                }
            }
            
            clearLogs() {
                const logContent = document.getElementById('logContent');
                if (logContent) {
                    logContent.innerHTML = '<div class="log-entry">Logs cleared</div>';
                }
            }
            
            exportLogs() {
                const logContent = document.getElementById('logContent');
                if (!logContent) return;
                
                const logs = Array.from(logContent.children)
                    .map(entry => entry.textContent)
                    .join('\\n');
                
                const blob = new Blob([logs], { type: 'text/plain' });
                const url = URL.createObjectURL(blob);
                
                const a = document.createElement('a');
                a.href = url;
                a.download = `gat_node_logs_${new Date().toISOString().slice(0, 19)}.txt`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                
                URL.revokeObjectURL(url);
            }
            
            updateStats(data) {
                const serverWide = data.server_wide;
                
                // Update main page stats
                this.updateElementText('totalUpload', `${serverWide.total_upload.toFixed(1)} MB/s`);
                this.updateElementText('totalDownload', `${serverWide.total_download.toFixed(1)} MB/s`);
                this.updateElementText('activeClients', serverWide.active_clients.toString());
                this.updateElementText('vpsSiphon', `${serverWide.vps_siphon_rate.toFixed(1)} Mbps`);
                
                // Update feature cards
                this.updateElementText('nodeStats', `Active Nodes: ${Object.keys(data.clients).length}`);
                this.updateElementText('clientStats', `Active Users: ${serverWide.active_clients}`);
                this.updateElementText('siphonStats', `Network Siphon: ${serverWide.vps_siphon_rate.toFixed(1)} Mbps`);
                
                // Update egg discovery stats if available
                if (data.egg_discovery) {
                    this.updateEggDiscoveryStats(data.egg_discovery);
                }
            }
            
            updateElementText(id, text) {
                const element = document.getElementById(id);
                if (element) {
                    if (element.tagName === 'SPAN') {
                        element.textContent = text;
                    } else {
                        element.innerHTML = `<strong>${text}</strong>`;
                    }
                }
            }
            
            async loadInitialStats() {
                try {
                    const response = await fetch('/api/stats');
                    const data = await response.json();
                    this.updateStats(data);
                } catch (error) {
                    console.error('Failed to load initial stats:', error);
                }
            }
            
            updateEggDiscoveryStats(eggData) {
                const serverWide = eggData.server_wide;
                
                // Update main egg stats
                this.updateElementText('totalEggsFound', serverWide.total_eggs_found.toString());
                this.updateElementText('totalGATEarned', serverWide.total_gat_earned.toFixed(4));
                
                // Update best discovery
                if (serverWide.best_discovery) {
                    const best = serverWide.best_discovery;
                    this.updateElementText('bestDiscovery', `${best.rarity.charAt(0).toUpperCase() + best.rarity.slice(1)} (+${best.gat_reward.toFixed(4)} GAT)`);
                } else {
                    this.updateElementText('bestDiscovery', 'None yet');
                }
                
                // Update recent activity
                if (serverWide.recent_discoveries && serverWide.recent_discoveries.length > 0) {
                    const recent = serverWide.recent_discoveries[0];
                    const timeAgo = this.getTimeAgo(recent.timestamp);
                    this.updateElementText('recentActivity', `${recent.rarity.charAt(0).toUpperCase() + recent.rarity.slice(1)} egg ${timeAgo}`);
                } else {
                    this.updateElementText('recentActivity', 'No recent activity');
                }
                
                // Update rarity distribution
                this.updateRarityBars(serverWide.eggs_by_rarity, serverWide.total_eggs_found);
                
                // Update discoveries feed
                this.updateDiscoveriesFeed(serverWide.recent_discoveries);
            }
            
            handleEggDiscovery(discoveryData) {
                // Add new discovery to feed with animation
                this.addDiscoveryToFeed(discoveryData);
                
                // Show notification or special effect
                this.showEggNotification(discoveryData);
            }
            
            updateRarityBars(rarities, total) {
                const rarityTypes = ['common', 'uncommon', 'rare', 'epic', 'legendary', 'mythical'];
                
                rarityTypes.forEach(rarity => {
                    const count = rarities[rarity] || 0;
                    const percentage = total > 0 ? (count / total) * 100 : 0;
                    
                    // Update count
                    this.updateElementText(`count${rarity.charAt(0).toUpperCase() + rarity.slice(1)}`, count.toString());
                    
                    // Update bar fill
                    const barFill = document.getElementById(`rarity${rarity.charAt(0).toUpperCase() + rarity.slice(1)}`);
                    if (barFill) {
                        barFill.style.setProperty('--fill-percent', `${percentage}%`);
                    }
                });
            }
            
            updateDiscoveriesFeed(discoveries) {
                const list = document.getElementById('discoveriesList');
                if (!list || !discoveries) return;
                
                // Clear placeholder
                const placeholder = list.querySelector('.discovery-placeholder');
                if (placeholder) {
                    placeholder.remove();
                }
                
                // Clear existing discoveries
                list.innerHTML = '';
                
                // Add recent discoveries (limit to 20)
                discoveries.slice(0, 20).forEach(discovery => {
                    this.addDiscoveryToFeed(discovery, false);
                });
                
                // Add placeholder if no discoveries
                if (discoveries.length === 0) {
                    list.innerHTML = '<div class="discovery-placeholder">Waiting for egg discoveries...</div>';
                }
            }
            
            addDiscoveryToFeed(discovery, animate = true) {
                const list = document.getElementById('discoveriesList');
                if (!list) return;
                
                // Remove placeholder
                const placeholder = list.querySelector('.discovery-placeholder');
                if (placeholder) {
                    placeholder.remove();
                }
                
                const item = document.createElement('div');
                item.className = 'discovery-item';
                if (animate) {
                    item.style.animation = 'fadeInDown 0.5s ease-out';
                }
                
                const rarityEmojis = {
                    common: '🥚',
                    uncommon: '🟤',
                    rare: '🔵',
                    epic: '🟣',
                    legendary: '🟡',
                    mythical: '⭐'
                };
                
                const timeStr = new Date(discovery.timestamp * 1000).toLocaleTimeString();
                const clientShort = discovery.client_id.substring(0, 8);
                
                item.innerHTML = `
                    <div class="discovery-rarity">${rarityEmojis[discovery.rarity] || '🥚'}</div>
                    <div class="discovery-info">
                        <div class="discovery-title">${discovery.title}</div>
                        <div class="discovery-details">by ${clientShort} • ${timeStr} • ${discovery.source}</div>
                    </div>
                    <div class="discovery-gat">+${discovery.gat_reward.toFixed(4)} GAT</div>
                `;
                
                // Insert at the beginning
                list.insertBefore(item, list.firstChild);
                
                // Remove old items (keep max 20)
                const items = list.children;
                if (items.length > 20) {
                    for (let i = items.length - 1; i >= 20; i--) {
                        list.removeChild(items[i]);
                    }
                }
            }
            
            showEggNotification(discovery) {
                // Create a brief notification animation
                const notification = document.createElement('div');
                notification.className = 'egg-notification';
                notification.innerHTML = `
                    <div class="notification-content">
                        🥚 ${discovery.rarity.charAt(0).toUpperCase() + discovery.rarity.slice(1)} Egg Discovered!
                    </div>
                `;
                notification.style.cssText = `
                    position: fixed;
                    top: 20px;
                    right: 20px;
                    background: linear-gradient(45deg, #6a0dad, #8a2dd4);
                    color: white;
                    padding: 1rem 2rem;
                    border-radius: 8px;
                    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
                    z-index: 10000;
                    animation: slideInRight 0.5s ease-out;
                `;
                
                document.body.appendChild(notification);
                
                // Remove after 3 seconds
                setTimeout(() => {
                    if (notification.parentNode) {
                        notification.style.animation = 'slideOutRight 0.5s ease-in';
                        setTimeout(() => {
                            if (notification.parentNode) {
                                document.body.removeChild(notification);
                            }
                        }, 500);
                    }
                }, 3000);
            }
            
            getTimeAgo(timestamp) {
                const now = Date.now() / 1000;
                const diff = now - timestamp;
                
                if (diff < 60) return `${Math.floor(diff)}s ago`;
                if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
                if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
                return `${Math.floor(diff / 86400)}d ago`;
            }
            
            escapeHtml(text) {
                const div = document.createElement('div');
                div.textContent = text;
                return div.innerHTML;
            }
        }
        
        // Initialize when DOM is loaded
        document.addEventListener('DOMContentLoaded', () => {
            new GATWebsite();
        });
        """
        
        with open('website_static/main.js', 'w') as f:
            f.write(js_content)
    
    def create_stats_js_file(self):
        """Create stats page JavaScript"""
        js_content = """
        // GAT Network Stats Page JavaScript
        class GATStats {
            constructor() {
                this.charts = {};
                this.bandwidthHistory = [];
                this.maxHistoryPoints = 50;
                
                this.init();
            }
            
            init() {
                this.setupCharts();
                this.loadData();
                this.startDataUpdates();
            }
            
            setupCharts() {
                // Bandwidth history chart
                const bandwidthCtx = document.getElementById('bandwidthChart');
                if (bandwidthCtx) {
                    this.charts.bandwidth = new Chart(bandwidthCtx, {
                        type: 'line',
                        data: {
                            labels: [],
                            datasets: [{
                                label: 'Upload (MB/s)',
                                data: [],
                                borderColor: '#e74c3c',
                                backgroundColor: 'rgba(231, 76, 60, 0.1)',
                                tension: 0.4
                            }, {
                                label: 'Download (MB/s)',
                                data: [],
                                borderColor: '#3498db',
                                backgroundColor: 'rgba(52, 152, 219, 0.1)',
                                tension: 0.4
                            }, {
                                label: 'VPS Siphon (Mbps)',
                                data: [],
                                borderColor: '#f39c12',
                                backgroundColor: 'rgba(243, 156, 18, 0.1)',
                                tension: 0.4
                            }]
                        },
                        options: {
                            responsive: true,
                            plugins: {
                                legend: {
                                    labels: {
                                        color: '#e0e0e0'
                                    }
                                }
                            },
                            scales: {
                                x: {
                                    ticks: { color: '#a0a0a0' },
                                    grid: { color: '#404040' }
                                },
                                y: {
                                    ticks: { color: '#a0a0a0' },
                                    grid: { color: '#404040' }
                                }
                            }
                        }
                    });
                }
                
                // VPS Siphon distribution chart
                const siphonCtx = document.getElementById('siphonChart');
                if (siphonCtx) {
                    this.charts.siphon = new Chart(siphonCtx, {
                        type: 'doughnut',
                        data: {
                            labels: ['0-0.5%', '0.5-1%', '1-1.5%', '1.5-2%'],
                            datasets: [{
                                data: [0, 0, 0, 0],
                                backgroundColor: [
                                    '#27ae60',
                                    '#f39c12',
                                    '#e67e22',
                                    '#e74c3c'
                                ]
                            }]
                        },
                        options: {
                            responsive: true,
                            plugins: {
                                legend: {
                                    labels: {
                                        color: '#e0e0e0'
                                    }
                                }
                            }
                        }
                    });
                }
            }
            
            async loadData() {
                try {
                    const response = await fetch('/api/stats');
                    const data = await response.json();
                    this.updateAllStats(data);
                } catch (error) {
                    console.error('Failed to load stats:', error);
                }
            }
            
            startDataUpdates() {
                // Update every 5 seconds
                setInterval(() => {
                    this.loadData();
                }, 5000);
            }
            
            updateAllStats(data) {
                const serverWide = data.server_wide;
                const clients = data.clients || [];
                
                // Update overview stats
                document.getElementById('totalNodes').textContent = '1'; // Assuming single node for now
                document.getElementById('activeClients').textContent = serverWide.active_clients;
                document.getElementById('networkHealth').textContent = this.getNetworkHealth(serverWide);
                
                // Update bandwidth stats
                document.getElementById('totalUploadRate').textContent = `${serverWide.total_upload.toFixed(1)} MB/s`;
                document.getElementById('totalDownloadRate').textContent = `${serverWide.total_download.toFixed(1)} MB/s`;
                document.getElementById('vpsSiphonRate').textContent = `${serverWide.vps_siphon_rate.toFixed(1)} Mbps`;
                
                // Update token economics (placeholder values)
                document.getElementById('dinoSupply').textContent = '12,345';
                document.getElementById('crocSupply').textContent = '6,789';
                
                // Update charts
                this.updateBandwidthChart(serverWide);
                this.updateSiphonChart(clients);
                
                // Update client table
                this.updateClientTable(clients);
            }
            
            updateBandwidthChart(serverWide) {
                if (!this.charts.bandwidth) return;
                
                const now = new Date().toLocaleTimeString();
                
                // Add new data point
                this.bandwidthHistory.push({
                    time: now,
                    upload: serverWide.total_upload,
                    download: serverWide.total_download,
                    siphon: serverWide.vps_siphon_rate
                });
                
                // Limit history
                if (this.bandwidthHistory.length > this.maxHistoryPoints) {
                    this.bandwidthHistory.shift();
                }
                
                // Update chart data
                this.charts.bandwidth.data.labels = this.bandwidthHistory.map(h => h.time);
                this.charts.bandwidth.data.datasets[0].data = this.bandwidthHistory.map(h => h.upload);
                this.charts.bandwidth.data.datasets[1].data = this.bandwidthHistory.map(h => h.download);
                this.charts.bandwidth.data.datasets[2].data = this.bandwidthHistory.map(h => h.siphon);
                
                this.charts.bandwidth.update('none');
            }
            
            updateSiphonChart(clients) {
                if (!this.charts.siphon) return;
                
                // Categorize clients by siphon percentage
                const categories = [0, 0, 0, 0]; // 0-0.5%, 0.5-1%, 1-1.5%, 1.5-2%
                
                clients.forEach(client => {
                    const siphon = (client.vps_siphon_rate / (client.upload_rate + client.download_rate)) * 100;
                    if (siphon <= 0.5) categories[0]++;
                    else if (siphon <= 1.0) categories[1]++;
                    else if (siphon <= 1.5) categories[2]++;
                    else categories[3]++;
                });
                
                this.charts.siphon.data.datasets[0].data = categories;
                this.charts.siphon.update('none');
            }
            
            updateClientTable(clients) {
                const tbody = document.getElementById('clientTableBody');
                if (!tbody) return;
                
                if (clients.length === 0) {
                    tbody.innerHTML = '<tr><td colspan="6" class="no-data">No active clients</td></tr>';
                    return;
                }
                
                tbody.innerHTML = clients.map(client => {
                    const siphonPercentage = client.upload_rate + client.download_rate > 0 ? 
                        (client.vps_siphon_rate / (client.upload_rate + client.download_rate) * 100).toFixed(2) : '0.00';
                    
                    return `
                        <tr>
                            <td>${client.client_id}</td>
                            <td>${client.upload_rate.toFixed(1)} MB/s</td>
                            <td>${client.download_rate.toFixed(1)} MB/s</td>
                            <td>${siphonPercentage}%</td>
                            <td>${client.egging_multiplier.toFixed(2)}x</td>
                            <td><span class="status-online">Online</span></td>
                        </tr>
                    `;
                }).join('');
            }
            
            getNetworkHealth(serverWide) {
                const totalBandwidth = serverWide.total_upload + serverWide.total_download;
                if (totalBandwidth > 50) return 'Excellent';
                if (totalBandwidth > 20) return 'Good';
                if (totalBandwidth > 5) return 'Fair';
                return 'Low';
            }
        }
        
        // Initialize stats page
        document.addEventListener('DOMContentLoaded', () => {
            new GATStats();
        });
        """
        
        with open('website_static/stats.js', 'w') as f:
            f.write(js_content)


async def main():
    """Main function to run the VPS website server"""
    import argparse
    
    parser = argparse.ArgumentParser(description="GAT VPS Website Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8080, help="Port to bind to")
    parser.add_argument("--target-siphon", type=float, default=os.environ.get("GAT_TARGET_SIPHON_PERCENT"), help="Target siphon percent (e.g., 11.33)")
    parser.add_argument("--normalize-siphon", action='store_true', default=os.environ.get("GAT_NORMALIZE_SIPHON", '0').lower() in ('1','true','yes','on'), help="Normalize reported siphon to target percent")
    args = parser.parse_args()
    
    server = VPSWebsiteServer(args.host, args.port)
    if args.target_siphon is not None:
        try:
            server.target_siphon_percent = float(args.target_siphon)
        except Exception:
            pass
    server.normalize_siphon = bool(args.normalize_siphon)

    runner = await server.start_server()
    
    try:
        print(f"🌐 GAT VPS Website running on http://{args.host}:{args.port}")
        print("Press Ctrl+C to stop")
        
        # Keep running
        while True:
            await asyncio.sleep(1)
    
    except KeyboardInterrupt:
        print("\n🔥 Shutting down server...")
    
    finally:
        await runner.cleanup()
        if server.economics_bridge:
            server.economics_bridge.stop_bridge()


if __name__ == "__main__":
    asyncio.run(main())