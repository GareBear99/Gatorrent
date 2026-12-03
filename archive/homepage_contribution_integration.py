#!/usr/bin/env python3
"""
Homepage Integration for Server-Backed Client Contributions
- Displays client contribution amounts linked to client ID
- Server-backed verification and persistence
- Real-time homepage updates
- Integration with Main.py application
"""

import time
from typing import Dict, List
from server_backed_contribution_system import ServerBackedContributionSystem

class HomepageContributionDisplay:
    """Manages homepage display of server-backed client contributions"""
    
    def __init__(self, main_app, server_url: str = "http://localhost:5000"):
        self.main_app = main_app
        self.server_contribution_system = ServerBackedContributionSystem(server_url)
        self.server_contribution_system.start_background_sync()
        
        # Initialize with main app client ID if available
        self.client_id = getattr(main_app, 'client_id', 'DEFAULT_CLIENT')
        
        print(f"🏠 Homepage Contribution Display initialized for client: {self.client_id}")
        
    def record_download_contribution(self, file_name: str, file_size_mb: float, 
                                   bandwidth_kb: float, download_type: str):
        """Record a contribution during download (called from DownloadItem)"""
        file_id = f"download_{hash(file_name)}_{int(time.time())}"
        
        self.server_contribution_system.record_contribution(
            self.client_id, file_id, file_name, file_size_mb, bandwidth_kb, download_type
        )
        
        # Update homepage if method exists
        if hasattr(self.main_app, 'update_homepage_contributions'):
            self.main_app.update_homepage_contributions()
            
    def complete_download(self, file_name: str) -> bool:
        """Mark download as completed"""
        file_id = f"download_{hash(file_name)}_{int(time.time())}"
        return self.server_contribution_system.complete_file_download(self.client_id, file_id)
        
    def get_client_homepage_data(self) -> Dict:
        """Get current client's homepage contribution data"""
        return self.server_contribution_system.get_client_contribution_for_homepage(self.client_id)
        
    def get_all_clients_homepage_data(self) -> List[Dict]:
        """Get all clients for homepage display"""
        return self.server_contribution_system.get_all_clients_for_homepage()
        
    def get_contribution_for_file(self, file_name: str) -> str:
        """Get contribution amount for specific file (for yellow text below progress bar)"""
        file_id = f"download_{hash(file_name)}"
        
        if file_id in self.server_contribution_system.file_contributions:
            if self.client_id in self.server_contribution_system.file_contributions[file_id]:
                file_record = self.server_contribution_system.file_contributions[file_id][self.client_id]
                kb = file_record.contributed_kb
                
                # Return formatted contribution amount (KB to TB scale)
                if kb >= 1024 * 1024 * 1024:  # TB
                    return f"{kb/(1024*1024*1024):.2f} TB"
                elif kb >= 1024 * 1024:  # GB
                    return f"{kb/(1024*1024):.2f} GB"
                elif kb >= 1024:  # MB
                    return f"{kb/1024:.1f} MB"
                else:  # KB
                    return f"{kb:.1f} KB"
                    
        return "0 KB"
        
    def generate_homepage_html(self) -> str:
        """Generate HTML for homepage client contribution display"""
        homepage_clients = self.get_all_clients_homepage_data()
        current_client = self.get_client_homepage_data()
        
        html = f"""
        <div class="contribution-dashboard">
            <h2>🌐 Active Client Contributions (Server-Backed)</h2>
            
            <!-- Current Client Info -->
            <div class="current-client">
                <h3>Your Contribution (ID: {self.client_id})</h3>
                <div class="client-stats">
                    <span class="total-contrib">{current_client['total_contribution']}</span>
                    <span class="files-count">{current_client['files_contributed_to']} files</span>
                    <span class="sessions">{current_client['download_sessions']} sessions</span>
                    <span class="sync-status">{'✅ Synced' if current_client['server_verified'] else '🔄 Syncing'}</span>
                </div>
            </div>
            
            <!-- All Active Clients -->
            <div class="all-clients">
                <h3>All Active Clients</h3>
                <div class="client-list">
        """
        
        for client_data in homepage_clients[:10]:  # Show top 10 clients
            status_icon = "🟢" if client_data['recently_active'] else "🔶"
            sync_icon = "✅" if client_data['server_verified'] else "🔄"
            
            html += f"""
                <div class="client-item {'active' if client_data['recently_active'] else 'idle'}">
                    <div class="client-id">{status_icon} {client_data['client_id']}</div>
                    <div class="client-contrib">{client_data['total_contribution']}</div>
                    <div class="client-files">{client_data['active_files']}A / {client_data['completed_files']}C files</div>
                    <div class="client-sync">{sync_icon}</div>
                    <div class="client-last">{client_data['last_contribution']}</div>
                </div>
            """
            
        html += """
                </div>
            </div>
        </div>
        
        <style>
        .contribution-dashboard {
            background: #1a1a1a;
            color: white;
            padding: 20px;
            border-radius: 10px;
            margin: 10px 0;
        }
        
        .current-client {
            background: linear-gradient(135deg, #2a4858 0%, #1e3c72 100%);
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
        }
        
        .client-stats {
            display: flex;
            gap: 15px;
            margin-top: 10px;
        }
        
        .client-stats span {
            background: rgba(255,255,255,0.1);
            padding: 5px 10px;
            border-radius: 5px;
            font-size: 12px;
        }
        
        .total-contrib {
            background: #ffa500 !important;
            color: black !important;
            font-weight: bold;
        }
        
        .client-list {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 10px;
        }
        
        .client-item {
            background: #2a2a2a;
            padding: 10px;
            border-radius: 5px;
            display: grid;
            grid-template-columns: 2fr 1fr 1fr 30px 1fr;
            gap: 10px;
            align-items: center;
            font-size: 11px;
        }
        
        .client-item.active {
            border-left: 4px solid #00ff88;
        }
        
        .client-item.idle {
            border-left: 4px solid #ffa500;
            opacity: 0.7;
        }
        
        .client-contrib {
            color: #ffa500;
            font-weight: bold;
        }
        </style>
        """
        
        return html
        
    def update_main_app_integration(self):
        """Update main application with contribution system"""
        # Add contribution system to main app
        self.main_app.server_contribution_system = self.server_contribution_system
        
        # Add homepage update method
        def update_homepage_contributions():
            # This would update the homepage display in the actual application
            pass
            
        self.main_app.update_homepage_contributions = update_homepage_contributions
        
        print(f"✅ Main app integration updated with server-backed contributions")
        
    def shutdown(self):
        """Clean shutdown of contribution system"""
        self.server_contribution_system.stop_background_sync()
        print("🛑 Homepage contribution display shutdown complete")

# Integration helper for Main.py
def initialize_homepage_contributions(main_app, client_id: str = None):
    """Initialize homepage contributions for Main.py application"""
    
    # Set client ID if provided
    if client_id:
        main_app.client_id = client_id
    elif not hasattr(main_app, 'client_id'):
        main_app.client_id = 'DEFAULT_CLIENT'
        
    # Create homepage contribution display
    homepage_display = HomepageContributionDisplay(main_app)
    homepage_display.update_main_app_integration()
    
    # Add methods to main app for easy access
    main_app.record_contribution = homepage_display.record_download_contribution
    main_app.complete_contribution = homepage_display.complete_download
    main_app.get_homepage_contributions = homepage_display.get_all_clients_homepage_data
    main_app.get_my_contribution = homepage_display.get_client_homepage_data
    main_app.get_file_contribution = homepage_display.get_contribution_for_file
    
    print(f"🏠 Homepage contributions initialized for Main.py with client ID: {main_app.client_id}")
    
    return homepage_display

# Example usage in Main.py
"""
# In Main.py __init__ method:
from homepage_contribution_integration import initialize_homepage_contributions

# Initialize with user's client ID
self.homepage_contributions = initialize_homepage_contributions(self, "GAT-USER-0001")

# In DownloadItem.update_egging_status method:
if hasattr(self.app, 'record_contribution'):
    self.app.record_contribution(
        file_name=self.download.get('name', 'Unknown'),
        file_size_mb=100.0,  # Get actual file size
        bandwidth_kb=current_speed_kbps,
        download_type='torrent'  # or 'url'
    )

# In DownloadItem completion methods:
if hasattr(self.app, 'complete_contribution'):
    self.app.complete_contribution(self.download.get('name', 'Unknown'))

# For homepage display:
homepage_data = self.get_homepage_contributions()
my_data = self.get_my_contribution()
"""