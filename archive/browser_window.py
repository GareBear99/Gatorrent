#!/usr/bin/env python3
"""
Gatorrent Integrated Browser Window
Provides in-app browsing for IMDB, YouTube, Pirate Bay, and Google searches
"""

import sys
import os
from PyQt5 import QtWidgets, QtCore, QtGui, QtWebEngineWidgets
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile
from PyQt5.QtCore import QUrl

class GatorrentBrowser(QtWidgets.QMainWindow):
    def __init__(self, parent=None, initial_url=None, search_type="general"):
        super().__init__(parent)
        self.parent_app = parent
        self.search_type = search_type
        
        # Initialize consensus API connection
        self.consensus_api_base = "http://localhost:8085"
        self.client_id = None
        
        # Try to get client ID from parent app
        if hasattr(parent, 'client_id'):
            self.client_id = getattr(parent, 'client_id', None)
        
        self.init_ui()
        
        # Load initial URL if provided
        if initial_url:
            self.load_url(initial_url)
        else:
            self.load_homepage()

    def init_ui(self):
        """Initialize the browser UI"""
        self.setWindowTitle("Gatorrent Browser")
        self.setGeometry(100, 100, 1200, 800)
        
        # Set window icon
        icon_path = os.path.join(os.path.dirname(__file__), "Art", "gatorrent_icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QtGui.QIcon(icon_path))
        
        # Apply dark theme
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1a1a1a;
                color: #ffffff;
            }
            
            QToolBar {
                background-color: #2d2d2d;
                border: none;
                spacing: 5px;
                padding: 5px;
            }
            
            QToolBar QToolButton {
                background-color: #3d3d3d;
                border: 1px solid #555555;
                border-radius: 6px;
                padding: 8px 12px;
                margin: 2px;
                color: #ffffff;
                font-weight: bold;
            }
            
            QToolBar QToolButton:hover {
                background-color: #4d4d4d;
                border-color: #8a2be2;
            }
            
            QToolBar QToolButton:pressed {
                background-color: #2d2d2d;
            }
            
            QLineEdit {
                background-color: #3d3d3d;
                border: 2px solid #555555;
                border-radius: 8px;
                padding: 8px 12px;
                color: #ffffff;
                font-size: 14px;
                min-height: 20px;
            }
            
            QLineEdit:focus {
                border-color: #8a2be2;
                background-color: #4d4d4d;
            }
            
            QLabel {
                color: #ffffff;
                font-weight: bold;
                padding: 0px 10px;
            }
        """)
        
        # Create central widget
        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QtWidgets.QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Create toolbar
        self.create_toolbar()
        
        # Create web view
        self.web_view = QWebEngineView()
        self.web_view.setStyleSheet("QWebEngineView { border: none; }")
        main_layout.addWidget(self.web_view)
        
        # Connect signals
        self.web_view.urlChanged.connect(self.update_url_bar)
        self.web_view.titleChanged.connect(self.update_title)
        self.web_view.loadProgress.connect(self.update_progress)

    def create_toolbar(self):
        """Create navigation toolbar"""
        toolbar = self.addToolBar("Navigation")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        
        # Back button
        back_action = toolbar.addAction("← Back")
        back_action.triggered.connect(self.web_view.back)
        back_action.setShortcut("Alt+Left")
        
        # Forward button
        forward_action = toolbar.addAction("→ Forward")
        forward_action.triggered.connect(self.web_view.forward)
        forward_action.setShortcut("Alt+Right")
        
        # Refresh button
        refresh_action = toolbar.addAction("⟲ Refresh")
        refresh_action.triggered.connect(self.web_view.reload)
        refresh_action.setShortcut("F5")
        
        # Home button
        home_action = toolbar.addAction("🏠 Home")
        home_action.triggered.connect(self.load_homepage)
        
        toolbar.addSeparator()
        
        # URL bar with label
        toolbar.addWidget(QtWidgets.QLabel("URL:"))
        
        self.url_bar = QtWidgets.QLineEdit()
        self.url_bar.returnPressed.connect(self.navigate_to_url)
        self.url_bar.setPlaceholderText("Enter URL or search terms...")
        toolbar.addWidget(self.url_bar)
        
        toolbar.addSeparator()
        
        # Quick search buttons
        search_label = QtWidgets.QLabel("Quick Search:")
        toolbar.addWidget(search_label)
        
        # IMDB
        imdb_action = toolbar.addAction("🎬 IMDb")
        imdb_action.triggered.connect(self.search_imdb)
        
        # YouTube
        youtube_action = toolbar.addAction("▶️ YouTube")
        youtube_action.triggered.connect(self.search_youtube)
        
        # Pirate Bay
        pb_action = toolbar.addAction("☠️ Pirate Bay")
        pb_action.triggered.connect(self.search_pirate_bay)
        
        # Google
        google_action = toolbar.addAction("🔍 Google")
        google_action.triggered.connect(self.search_google)
        
        toolbar.addSeparator()
        
        # Close button
        close_action = toolbar.addAction("✖ Close")
        close_action.triggered.connect(self.close)

    def load_homepage(self):
        """Load the enhanced homepage with live consensus data"""
        homepage = self._get_dynamic_homepage_html()
        
        self.web_view.setHtml(homepage)
        self.url_bar.setText("gatorrent://home")
    
    def update_client_id(self, client_id: str):
        """Update the client ID for personalized data display"""
        self.client_id = client_id
        
        # If homepage is currently loaded, refresh it with new client ID
        if self.url_bar.text() == "gatorrent://home":
            self.load_homepage()
    
    def get_consensus_data_fallback(self):
        """Get consensus data from parent app as fallback when API is unavailable"""
        fallback_data = {
            'dinos': 0,
            'crocs': 0,
            'gat_tokens': 0.0,
            'sparkles': 0.0,
            'client_id': self.client_id or 'Unknown'
        }
        
        try:
            if self.parent_app:
                # Try to get data from parent app's systems
                if hasattr(self.parent_app, 'get_unclaimed_counts'):
                    unclaimed = self.parent_app.get_unclaimed_counts()
                    fallback_data.update({
                        'dinos': unclaimed.get('dinos', 0),
                        'crocs': unclaimed.get('crocs', 0),
                        'gat_tokens': unclaimed.get('gat_tokens', 0.0)
                    })
                
                # Try to get sparkles from luck system
                if hasattr(self.parent_app, 'get_luck_info'):
                    luck_info = self.parent_app.get_luck_info()
                    if luck_info.get('available'):
                        fallback_data['sparkles'] = luck_info.get('sparkles', 0.0)
                
                # Get client ID from parent
                if hasattr(self.parent_app, 'client_id'):
                    fallback_data['client_id'] = getattr(self.parent_app, 'client_id', 'Unknown')
                    
        except Exception as e:
            print(f"⚠️ Failed to get fallback data from parent app: {e}")
        
        return fallback_data
    
    def _get_dynamic_homepage_html(self):
        """Get the dynamic homepage HTML with live data integration"""
        return """<!DOCTYPE html>
        <html>
        <head>
            <title>🐊 Gatorrent Browser - Enhanced with Live Data</title>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <style>
                body {
                    background: linear-gradient(135deg, #0d1421 0%, #1a2332 50%, #2c3e50 100%);
                    color: #ffffff;
                    font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
                    margin: 0;
                    padding: 20px;
                    min-height: 100vh;
                    overflow-x: hidden;
                }
                
                .header {
                    text-align: center;
                    margin-bottom: 30px;
                    padding: 25px;
                    background: rgba(255, 255, 255, 0.1);
                    border-radius: 15px;
                    backdrop-filter: blur(10px);
                    border: 1px solid rgba(138, 43, 226, 0.3);
                }
                
                .logo {
                    font-size: 3.2em;
                    margin-bottom: 10px;
                    background: linear-gradient(45deg, #8a2be2, #ff6b6b, #4ecdc4);
                    -webkit-background-clip: text;
                    -webkit-text-fill-color: transparent;
                    text-shadow: none;
                }
                
                .welcome {
                    font-size: 1.3em;
                    margin-bottom: 15px;
                    color: #cccccc;
                }
                
                .client-info {
                    font-size: 0.9em;
                    color: #95a5a6;
                    margin-top: 10px;
                }
                
                .balances-row {
                    display: flex;
                    justify-content: center;
                    gap: 20px;
                    margin: 20px 0;
                    flex-wrap: wrap;
                }
                
                .balance-card {
                    background: rgba(255, 255, 255, 0.1);
                    border-radius: 12px;
                    padding: 15px 20px;
                    backdrop-filter: blur(10px);
                    border: 2px solid transparent;
                    transition: all 0.3s ease;
                    min-width: 120px;
                    text-align: center;
                }
                
                .balance-card:hover {
                    transform: translateY(-3px);
                    box-shadow: 0 8px 25px rgba(0, 0, 0, 0.3);
                }
                
                .dino-card {
                    border-color: #17a2b8;
                }
                
                .croc-card {
                    border-color: #28a745;
                }
                
                .gat-card {
                    border-color: #ffc107;
                }
                
                .sparkles-card {
                    border-color: #6f42c1;
                }
                
                .balance-value {
                    font-size: 2em;
                    font-weight: bold;
                    margin: 5px 0;
                }
                
                .balance-label {
                    font-size: 0.9em;
                    opacity: 0.8;
                }
                
                .stats-grid {
                    display: grid;
                    grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
                    gap: 15px;
                    margin-bottom: 25px;
                }
                
                .stat-card {
                    background: rgba(255, 255, 255, 0.08);
                    border-radius: 12px;
                    padding: 20px;
                    backdrop-filter: blur(10px);
                    border: 1px solid rgba(255, 255, 255, 0.1);
                    transition: all 0.3s ease;
                }
                
                .stat-card:hover {
                    background: rgba(255, 255, 255, 0.12);
                    transform: translateY(-2px);
                }
                
                .stat-header {
                    font-size: 1.1em;
                    font-weight: bold;
                    margin-bottom: 10px;
                    color: #4ecdc4;
                }
                
                .stat-value {
                    font-size: 1.8em;
                    font-weight: bold;
                    color: #ffffff;
                }
                
                .stat-detail {
                    font-size: 0.85em;
                    color: #95a5a6;
                    margin-top: 5px;
                }
                
                .search-container {
                    max-width: 600px;
                    margin: 0 auto 25px auto;
                    padding: 25px;
                    background: rgba(138, 43, 226, 0.1);
                    border-radius: 15px;
                    border: 2px solid rgba(138, 43, 226, 0.3);
                    backdrop-filter: blur(10px);
                }
                
                .search-input {
                    width: 100%;
                    padding: 15px;
                    font-size: 16px;
                    border: 2px solid rgba(255, 255, 255, 0.2);
                    border-radius: 10px;
                    background: rgba(255, 255, 255, 0.1);
                    color: white;
                    margin-bottom: 20px;
                    box-sizing: border-box;
                    backdrop-filter: blur(5px);
                }
                
                .search-input:focus {
                    outline: none;
                    border-color: #8a2be2;
                    background: rgba(255, 255, 255, 0.15);
                }
                
                .quick-links {
                    display: flex;
                    justify-content: space-around;
                    flex-wrap: wrap;
                    gap: 10px;
                }
                
                .link-button {
                    padding: 12px 20px;
                    background: linear-gradient(45deg, #8a2be2, #9a3bef);
                    color: white;
                    text-decoration: none;
                    border-radius: 8px;
                    font-weight: bold;
                    transition: all 0.3s;
                    border: none;
                    cursor: pointer;
                    font-size: 13px;
                    box-shadow: 0 4px 15px rgba(138, 43, 226, 0.3);
                }
                
                .link-button:hover {
                    transform: translateY(-2px);
                    box-shadow: 0 6px 20px rgba(138, 43, 226, 0.5);
                }
                
                .status-indicator {
                    display: inline-block;
                    width: 8px;
                    height: 8px;
                    border-radius: 50%;
                    margin-right: 6px;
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
                    color: #7f8c8d;
                    font-size: 0.8em;
                    margin-top: 15px;
                }
                
                .version {
                    position: fixed;
                    bottom: 15px;
                    right: 15px;
                    color: #4a5568;
                    font-size: 10px;
                    background: rgba(0, 0, 0, 0.3);
                    padding: 8px 12px;
                    border-radius: 8px;
                    backdrop-filter: blur(5px);
                }
                
                .loading {
                    opacity: 0.5;
                    animation: loading 1.5s infinite;
                }
                
                @keyframes loading {
                    0%, 100% { opacity: 0.5; }
                    50% { opacity: 0.8; }
                }
            </style>
        </head>
        <body>
            <div class="header">
                <div class="logo">🐊 Gatorrent Browser</div>
                <div class="welcome">Enhanced with Live Consensus Data</div>
                <div class="client-info">
                    Client: <span id="clientId">Loading...</span> • 
                    <span class="status-indicator" id="consensusStatus"></span>
                    Consensus: <span id="consensusText">Connecting...</span>
                </div>
                
                <!-- Live Balance Display -->
                <div class="balances-row">
                    <div class="balance-card dino-card">
                        <div class="balance-value" id="dinoBalance">-</div>
                        <div class="balance-label">🦕 DINOs</div>
                    </div>
                    <div class="balance-card croc-card">
                        <div class="balance-value" id="crocBalance">-</div>
                        <div class="balance-label">🐊 CROCs</div>
                    </div>
                    <div class="balance-card gat-card">
                        <div class="balance-value" id="gatBalance">-</div>
                        <div class="balance-label">💰 GAT</div>
                    </div>
                    <div class="balance-card sparkles-card">
                        <div class="balance-value" id="sparklesBalance">-</div>
                        <div class="balance-label">✨ Sparkles</div>
                    </div>
                </div>
            </div>
            
            <!-- Consensus Stats Grid -->
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-header">🎬 YouTube System</div>
                    <div class="stat-value" id="youtubePlaylists">0</div>
                    <div class="stat-detail">Active Playlists</div>
                    <div class="stat-detail">Videos: <span id="youtubeVideos">0</span></div>
                </div>
                
                <div class="stat-card">
                    <div class="stat-header">🥚 Egging Power</div>
                    <div class="stat-value" id="eggingPower">0.0</div>
                    <div class="stat-detail">Available Server Power</div>
                    <div class="stat-detail">Cycles: <span id="eggingCycles">0</span></div>
                </div>
                
                <div class="stat-card">
                    <div class="stat-header">🔄 Siphon Contributions</div>
                    <div class="stat-value" id="siphonBytes">0 bytes</div>
                    <div class="stat-detail">Total Bytes Siphoned</div>
                    <div class="stat-detail">Sessions: <span id="siphonSessions">0</span></div>
                </div>
                
                <div class="stat-card">
                    <div class="stat-header">👥 Network Stats</div>
                    <div class="stat-value" id="activeClients">0</div>
                    <div class="stat-detail">Connected Clients</div>
                    <div class="stat-detail">Contributing: <span id="contributingClients">0</span></div>
                </div>
            </div>
            
            <div class="search-container">
                <input type="text" class="search-input" placeholder="Search anything..." 
                       onkeypress="if(event.key==='Enter') search(this.value)">
                
                <div class="quick-links">
                    <button class="link-button" onclick="openSite('https://www.imdb.com')">
                        🎬 IMDb Movies
                    </button>
                    <button class="link-button" onclick="openSite('https://www.youtube.com')">
                        ▶️ YouTube
                    </button>
                    <button class="link-button" onclick="openSite('https://www2.thepiratebay3.to')">
                        ☠️ Pirate Bay
                    </button>
                    <button class="link-button" onclick="openSite('https://www.google.com')">
                        🔍 Google
                    </button>
                </div>
            </div>
            
            <div class="update-time" id="updateTime">
                Initializing live data...
            </div>
            
            <div class="version">
                Gatorrent Browser v2.2.0 Enhanced<br>
                <span style="font-size: 9px; opacity: 0.7;">Live Consensus Integration</span>
            </div>
            
            <script>
                let updateCount = 0;
                let currentClientId = null;
                const CONSENSUS_API = 'http://localhost:8085';
                
                // Initialize page
                document.addEventListener('DOMContentLoaded', function() {
                    // Get client ID from Python backend if available
                    const clientIdFromPython = '" + (self.client_id or 'GAT-DEMO-CLIENT') + "';
                    currentClientId = clientIdFromPython;
                    document.getElementById('clientId').textContent = currentClientId;
                    
                    // Start data updates
                    updateConsensusData();
                    setInterval(updateConsensusData, 5000); // Update every 5 seconds
                    
                    // Focus search input
                    document.querySelector('.search-input').focus();
                });
                
                async function updateConsensusData() {
                    try {
                        updateCount++;
                        
                        // Update connection status to connecting
                        document.getElementById('consensusStatus').className = 'status-indicator loading';
                        document.getElementById('consensusText').textContent = 'Updating...';
                        
                        // Fetch consensus stats
                        const response = await fetch(CONSENSUS_API + '/api/consensus_stats');
                        
                        if (!response.ok) {
                            throw new Error(`HTTP ${response.status}`);
                        }
                        
                        const data = await response.json();
                        
                        if (data.success) {
                            // Update connection status to active
                            document.getElementById('consensusStatus').className = 'status-indicator status-active';
                            document.getElementById('consensusText').textContent = 'Connected';
                            
                            // Update homepage stats
                            updateHomepageStats(data.homepage_stats);
                            
                            // Update client balances (try to find current client)
                            updateClientBalances(data.client_contributions);
                            
                            // Update system stats
                            updateSystemStats(data.egging_system, data.youtube_system);
                            
                            // Update timestamp
                            const now = new Date();
                            document.getElementById('updateTime').textContent = 
                                `Updated ${updateCount} times • Last: ${now.toLocaleTimeString()}`;
                        } else {
                            throw new Error(data.error || 'API returned error');
                        }
                    } catch (error) {
                        console.error('Consensus data update failed:', error);
                        
                        // Update connection status to inactive
                        document.getElementById('consensusStatus').className = 'status-indicator status-inactive';
                        document.getElementById('consensusText').textContent = 'Connection Error';
                        
                        document.getElementById('updateTime').textContent = 
                            `Update failed: ${error.message} (Attempt ${updateCount})`;
                    }
                }
                
                function updateHomepageStats(stats) {
                    // Update network stats
                    document.getElementById('activeClients').textContent = stats.total_clients || 0;
                    document.getElementById('contributingClients').textContent = stats.total_contributions || 0;
                    
                    // Update siphon stats with proper byte formatting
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
                    
                    document.getElementById('siphonBytes').textContent = siphonDisplay;
                    document.getElementById('siphonSessions').textContent = stats.total_contributions || 0;
                }
                
                function updateClientBalances(clientContributions) {
                    // Try to find current client data
                    let clientData = null;
                    
                    if (currentClientId && clientContributions && clientContributions[currentClientId]) {
                        clientData = clientContributions[currentClientId];
                    } else if (clientContributions) {
                        // If current client not found, use the first available client's data
                        const clientIds = Object.keys(clientContributions);
                        if (clientIds.length > 0) {
                            clientData = clientContributions[clientIds[0]];
                        }
                    }
                    
                    if (clientData) {
                        // Update DINO balance (would normally come from wallet/consensus)
                        const dinoBalance = clientData.dinos_balance || 0;
                        document.getElementById('dinoBalance').textContent = dinoBalance;
                        
                        // Update CROC balance
                        const crocBalance = clientData.crocs_balance || 0;
                        document.getElementById('crocBalance').textContent = crocBalance;
                        
                        // Update GAT balance
                        const gatBalance = clientData.gat_balance || 0.0;
                        document.getElementById('gatBalance').textContent = gatBalance.toFixed(2);
                        
                        // Update Sparkles
                        const sparkles = clientData.sparkles || 0.0;
                        document.getElementById('sparklesBalance').textContent = sparkles.toFixed(0);
                    } else {
                        // Default values if no client data available
                        document.getElementById('dinoBalance').textContent = '0';
                        document.getElementById('crocBalance').textContent = '0';
                        document.getElementById('gatBalance').textContent = '0.00';
                        document.getElementById('sparklesBalance').textContent = '0';
                    }
                }
                
                function updateSystemStats(eggingSystem, youtubeSystem) {
                    // Update YouTube stats
                    if (youtubeSystem) {
                        document.getElementById('youtubePlaylists').textContent = youtubeSystem.total_playlists || 0;
                        document.getElementById('youtubeVideos').textContent = youtubeSystem.total_videos || 0;
                    }
                    
                    // Update egging system stats
                    if (eggingSystem) {
                        const serverPower = eggingSystem.server_power_pool || 0;
                        document.getElementById('eggingPower').textContent = serverPower.toFixed(2);
                        document.getElementById('eggingCycles').textContent = eggingSystem.self_sustaining_cycles || 0;
                    }
                }
                
                // Search functionality
                function search(query) {
                    if (query.trim()) {
                        window.location.href = 'https://www.google.com/search?q=' + encodeURIComponent(query);
                    }
                }
                
                function openSite(url) {
                    window.location.href = url;
                }
            </script>
        </body>
        </html>
        """
        
        self.web_view.setHtml(homepage)
        self.url_bar.setText("gatorrent://home")

    def navigate_to_url(self):
        """Navigate to URL entered in address bar"""
        url_text = self.url_bar.text().strip()
        
        if not url_text:
            return
        
        # Check if it's a search query or URL
        if not (url_text.startswith('http://') or url_text.startswith('https://') or url_text.startswith('gatorrent://')):
            # Treat as search query
            url_text = f"https://www.google.com/search?q={url_text}"
        
        if url_text.startswith('gatorrent://'):
            if url_text == 'gatorrent://home':
                self.load_homepage()
                return
        
        self.load_url(url_text)

    def load_url(self, url):
        """Load a specific URL"""
        if isinstance(url, str):
            url = QUrl(url)
        
        self.web_view.load(url)

    def update_url_bar(self, qurl):
        """Update URL bar when page changes"""
        if qurl.scheme() == 'data':
            self.url_bar.setText("gatorrent://home")
        else:
            self.url_bar.setText(qurl.toString())

    def update_title(self, title):
        """Update window title"""
        if title:
            self.setWindowTitle(f"Gatorrent Browser - {title}")
        else:
            self.setWindowTitle("Gatorrent Browser")

    def update_progress(self, progress):
        """Update loading progress (could add a progress bar later)"""
        pass

    def search_imdb(self):
        """Quick IMDB search"""
        search_term = self.url_bar.text().strip() or "latest movies"
        url = f"https://www.imdb.com/find?q={search_term}"
        self.load_url(url)

    def search_youtube(self):
        """Quick YouTube search"""
        search_term = self.url_bar.text().strip() or "trending"
        url = f"https://www.youtube.com/results?search_query={search_term}"
        self.load_url(url)

    def search_pirate_bay(self):
        """Quick Pirate Bay search"""
        search_term = self.url_bar.text().strip() or ""
        if search_term:
            url = f"https://www2.thepiratebay3.to/s/?q={search_term}"
        else:
            url = "https://www2.thepiratebay3.to"
        self.load_url(url)

    def search_google(self):
        """Quick Google search"""
        search_term = self.url_bar.text().strip() or "gatorrent"
        url = f"https://www.google.com/search?q={search_term}"
        self.load_url(url)

    def closeEvent(self, event):
        """Handle window close event"""
        event.accept()

def open_browser_window(parent=None, url=None, search_type="general"):
    """Factory function to open browser window"""
    browser = GatorrentBrowser(parent, url, search_type)
    browser.show()
    return browser

# Test the browser independently
if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    
    browser = GatorrentBrowser()
    browser.show()
    
    sys.exit(app.exec_())