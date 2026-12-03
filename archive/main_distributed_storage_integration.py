#!/usr/bin/env python3
"""
Main Application Integration for Distributed 250MB Consensus Storage
- Integrates with existing Main.py application
- Links client contributions to distributed storage
- 51% consensus for all data persistence
- Board-wide updates across connected clients
- Homepage display with consensus-verified data
"""

import time
import os
from typing import Dict, List
from distributed_consensus_storage import DistributedConsensusStorage

class MainAppDistributedStorage:
    """Integration layer between Main.py and distributed consensus storage"""
    
    def __init__(self, main_app, client_id: str = None):
        self.main_app = main_app
        
        # Get client ID from main app or generate one
        if hasattr(main_app, 'client_id'):
            self.client_id = main_app.client_id
        elif client_id:
            self.client_id = client_id
            main_app.client_id = client_id
        else:
            self.client_id = f"GAT-{int(time.time())}"
            main_app.client_id = self.client_id
            
        # Initialize distributed storage (250MB partition will be created)
        storage_dir = os.path.join(os.getcwd(), "gatorrent_distributed_storage")
        self.distributed_storage = DistributedConsensusStorage(
            storage_dir=storage_dir,
            client_id=self.client_id
        )
        
        # Start distributed system
        self.distributed_storage.start_distributed_system()
        
        # Integration state
        self.contribution_cache = {}
        self.last_sync_time = 0
        
        # Add methods to main app
        self._integrate_with_main_app()
        
        print(f"🔗 Main App Distributed Storage Integration Active")
        print(f"   Client ID: {self.client_id}")
        print(f"   250MB partition allocated per connected device")
        print(f"   51% consensus required for data persistence")
        
    def _integrate_with_main_app(self):
        """Add distributed storage methods to main application"""
        
        # Add contribution recording method
        self.main_app.record_distributed_contribution = self.record_contribution
        
        # Add homepage data method
        self.main_app.get_homepage_distributed_data = self.get_homepage_data
        
        # Add personal contribution method
        self.main_app.get_my_distributed_contribution = self.get_my_contribution
        
        # Add storage statistics method
        self.main_app.get_distributed_storage_stats = self.get_storage_stats
        
        # Add consensus verification method
        self.main_app.verify_with_consensus = self.verify_data_with_consensus
        
        print("✅ Methods integrated with main application")
        
    def record_contribution(self, file_name: str, file_size_mb: float, 
                          bandwidth_kb: float, download_type: str) -> bool:
        """Record contribution with 51% consensus verification"""
        
        # Calculate 0.00178% contribution
        actual_contribution_kb = bandwidth_kb * 0.0000178
        
        # Update local cache
        if self.client_id not in self.contribution_cache:
            self.contribution_cache[self.client_id] = {
                'total_contributed_kb': 0.0,
                'files_contributed_to': set(),
                'download_sessions': 0,
                'first_contribution_time': time.time(),
                'last_contribution_time': time.time()
            }
            
        cache = self.contribution_cache[self.client_id]
        cache['total_contributed_kb'] += actual_contribution_kb
        cache['files_contributed_to'].add(file_name)
        cache['last_contribution_time'] = time.time()
        
        # Periodically sync with distributed storage (every 30 seconds)
        current_time = time.time()
        if current_time - self.last_sync_time >= 30:
            return self._sync_to_distributed_storage()
            
        print(f"📊 Contribution recorded: {actual_contribution_kb:.3f} KB to {file_name}")
        print(f"   Total this session: {cache['total_contributed_kb']:.2f} KB")
        
        return True
        
    def _sync_to_distributed_storage(self) -> bool:
        """Sync contribution data to distributed storage with consensus"""
        if self.client_id not in self.contribution_cache:
            return False
            
        cache = self.contribution_cache[self.client_id]
        
        # Prepare contribution data for consensus storage
        contribution_data = {
            'client_id': self.client_id,
            'total_contributed_kb': cache['total_contributed_kb'],
            'files_contributed_to': len(cache['files_contributed_to']),
            'download_sessions': cache['download_sessions'],
            'first_contribution_time': cache['first_contribution_time'],
            'last_contribution_time': cache['last_contribution_time']
        }
        
        print(f"🔄 Syncing to distributed storage with 51% consensus...")
        
        # Store with 51% consensus across all connected clients
        success = self.distributed_storage.store_client_contribution(
            self.client_id, 
            contribution_data
        )
        
        if success:
            self.last_sync_time = time.time()
            print(f"✅ Contribution data verified by 51% consensus and stored")
            print(f"   Data now distributed across all 250MB partitions")
        else:
            print(f"❌ Consensus not reached - data not stored")
            
        return success
        
    def get_homepage_data(self) -> List[Dict]:
        """Get consensus-verified contribution data for homepage"""
        
        # Get all consensus-verified contributions from distributed storage
        verified_contributions = self.distributed_storage.get_all_consensus_verified_contributions()
        
        homepage_data = []
        current_time = time.time()
        
        for contrib in verified_contributions:
            # Determine if client is recently active (contributed in last 5 minutes)
            time_since_last = current_time - contrib.get('last_contribution_time', 0)
            is_active = time_since_last <= 300
            
            client_info = {
                'client_id': contrib['client_id'],
                'total_contribution': contrib['total_contribution_display'],
                'total_contributed_kb': contrib['total_contributed_kb'],
                'files_contributed_to': contrib['files_contributed_to'],
                'download_sessions': contrib['download_sessions'],
                'recently_active': is_active,
                'last_contribution': self._format_time_since(contrib.get('last_contribution_time', 0)),
                'first_contribution': self._format_time_since(contrib.get('first_contribution_time', 0)),
                'consensus_verified': True,
                'consensus_timestamp': contrib.get('consensus_timestamp', 0),
                'source_partition': contrib.get('source_partition', 'unknown')
            }
            
            homepage_data.append(client_info)
            
        # Sort by most recent contribution
        homepage_data.sort(key=lambda x: x.get('consensus_timestamp', 0), reverse=True)
        
        return homepage_data
        
    def get_my_contribution(self) -> Dict:
        """Get this client's contribution data"""
        
        # First check distributed storage for consensus-verified data
        verified_contributions = self.distributed_storage.get_all_consensus_verified_contributions()
        
        for contrib in verified_contributions:
            if contrib['client_id'] == self.client_id:
                return {
                    'client_id': self.client_id,
                    'total_contribution': contrib['total_contribution_display'],
                    'total_contributed_kb': contrib['total_contributed_kb'],
                    'files_contributed_to': contrib['files_contributed_to'],
                    'download_sessions': contrib['download_sessions'],
                    'consensus_verified': True,
                    'last_sync': self._format_time_since(contrib.get('consensus_timestamp', 0)),
                    'source': 'distributed_consensus_storage'
                }
                
        # Fallback to local cache if no consensus data
        if self.client_id in self.contribution_cache:
            cache = self.contribution_cache[self.client_id]
            total_kb = cache['total_contributed_kb']
            
            return {
                'client_id': self.client_id,
                'total_contribution': self._format_contribution(total_kb),
                'total_contributed_kb': total_kb,
                'files_contributed_to': len(cache['files_contributed_to']),
                'download_sessions': cache['download_sessions'],
                'consensus_verified': False,
                'last_sync': 'Pending consensus...',
                'source': 'local_cache_awaiting_consensus'
            }
            
        return {
            'client_id': self.client_id,
            'total_contribution': '0 KB',
            'total_contributed_kb': 0.0,
            'files_contributed_to': 0,
            'download_sessions': 0,
            'consensus_verified': False,
            'last_sync': 'Never',
            'source': 'no_data'
        }
        
    def verify_data_with_consensus(self, data_type: str, data: Dict) -> bool:
        """Verify any data using 51% consensus system"""
        
        if data_type == 'contribution':
            return self.distributed_storage.store_client_contribution(
                data.get('client_id', self.client_id),
                data
            )
            
        # Can be extended for other data types
        return False
        
    def get_storage_stats(self) -> Dict:
        """Get distributed storage statistics"""
        base_stats = self.distributed_storage.get_storage_statistics()
        
        # Add integration-specific stats
        integration_stats = {
            'client_id': self.client_id,
            'local_cache_size': len(self.contribution_cache),
            'last_sync_time': self.last_sync_time,
            'sync_status': 'Synced' if time.time() - self.last_sync_time < 60 else 'Pending',
        }
        
        return {**base_stats, **integration_stats}
        
    def get_contribution_for_yellow_text(self, file_name: str) -> str:
        """Get contribution amount for yellow text below progress bar"""
        
        # Check if we have local cache data for this file
        if self.client_id in self.contribution_cache:
            cache = self.contribution_cache[self.client_id]
            if file_name in cache.get('files_contributed_to', set()):
                # Estimate contribution to this specific file
                avg_per_file = cache['total_contributed_kb'] / len(cache['files_contributed_to'])
                return self._format_contribution(avg_per_file)
                
        return "0 KB"
        
    def _format_contribution(self, kb: float) -> str:
        """Format contribution in KB to TB scale"""
        if kb >= 1024 * 1024 * 1024:  # TB
            return f"{kb/(1024*1024*1024):.2f} TB"
        elif kb >= 1024 * 1024:  # GB
            return f"{kb/(1024*1024):.2f} GB"
        elif kb >= 1024:  # MB
            return f"{kb/1024:.1f} MB"
        else:  # KB
            return f"{kb:.1f} KB"
            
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
            
    def shutdown(self):
        """Clean shutdown of distributed storage system"""
        
        # Final sync before shutdown
        if self.contribution_cache:
            print("🔄 Final sync before shutdown...")
            self._sync_to_distributed_storage()
            
        # Stop distributed system
        self.distributed_storage.stop_distributed_system()
        
        print("🛑 Main App Distributed Storage Integration shutdown complete")

# Integration function for Main.py
def integrate_distributed_storage_with_main_app(main_app, client_id: str = None):
    """
    Integrate distributed 250MB consensus storage with Main.py application
    
    Usage in Main.py __init__:
    from main_distributed_storage_integration import integrate_distributed_storage_with_main_app
    
    # Initialize distributed storage with client ID
    self.distributed_storage_integration = integrate_distributed_storage_with_main_app(self, "GAT-USER-0001")
    
    # Now you can use:
    # self.record_distributed_contribution(file_name, file_size_mb, bandwidth_kb, download_type)
    # self.get_homepage_distributed_data()  # For homepage display
    # self.get_my_distributed_contribution()  # For user's own data
    """
    
    integration = MainAppDistributedStorage(main_app, client_id)
    
    # Store reference for cleanup
    main_app.distributed_storage_integration = integration
    
    return integration

# Demo usage
def demo_main_app_integration():
    """Demonstrate Main.py integration"""
    
    class MockMainApp:
        """Mock main application for testing"""
        def __init__(self):
            pass
    
    print("🚀 DEMONSTRATING MAIN APP INTEGRATION\n")
    
    # Create mock main app
    mock_app = MockMainApp()
    
    # Integrate distributed storage
    integration = integrate_distributed_storage_with_main_app(mock_app, "GAT-DEMO-USER")
    
    # Simulate contributions
    print("📥 Simulating download contributions...")
    
    files = [
        ("video1.mp4", 250.0, "url"),
        ("movie.torrent", 1500.0, "torrent"),
        ("series_ep1.mp4", 400.0, "url")
    ]
    
    for file_name, file_size_mb, download_type in files:
        # Simulate bandwidth during download
        for _ in range(10):
            bandwidth_kb = random.uniform(500, 1500)
            mock_app.record_distributed_contribution(
                file_name, file_size_mb, bandwidth_kb, download_type
            )
            time.sleep(0.1)
            
    # Show personal contribution
    my_data = mock_app.get_my_distributed_contribution()
    print(f"\n👤 My Contribution Data:")
    print(f"   Total: {my_data['total_contribution']}")
    print(f"   Files: {my_data['files_contributed_to']}")
    print(f"   Consensus: {'✅' if my_data['consensus_verified'] else '🔄 Pending'}")
    print(f"   Source: {my_data['source']}")
    
    # Show homepage data
    homepage_data = mock_app.get_homepage_distributed_data()
    print(f"\n🏠 Homepage Data ({len(homepage_data)} clients):")
    for client in homepage_data:
        status = "🟢" if client['recently_active'] else "🔶"
        print(f"   {status} {client['client_id']}: {client['total_contribution']} (✅ consensus verified)")
        
    # Show storage statistics
    stats = mock_app.get_distributed_storage_stats()
    print(f"\n📊 Distributed Storage Statistics:")
    print(f"   Total partitions: {stats['total_partitions']} x 250MB")
    print(f"   Total allocated: {stats['total_allocated_mb']} MB")
    print(f"   Usage: {stats['usage_percentage']:.1f}%")
    print(f"   Consensus threshold: {stats['consensus_threshold']}%")
    
    # Cleanup
    integration.shutdown()
    
    return integration

if __name__ == "__main__":
    import random
    demo = demo_main_app_integration()