#!/usr/bin/env python3
"""
Siphon-Powered Download Server
Server downloads only run off cracked eggs generated from client bandwidth siphoning
"""

import time
import logging
import threading
import queue
from typing import Dict, List, Optional, Set
from dataclasses import dataclass, field
from collections import deque
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class CrackedEgg:
    """Represents a cracked egg from client siphoning"""
    egg_id: str
    client_id: str
    siphon_power_kbps: float  # Bandwidth that cracked this egg
    crack_timestamp: float
    power_units: float        # How much download power this egg provides
    is_consumed: bool = False
    consumed_at: Optional[float] = None
    download_id: Optional[str] = None


@dataclass
class DownloadRequest:
    """A download request waiting for egg power"""
    request_id: str
    client_id: str
    file_name: str
    file_size_mb: float
    torrent_hash: str
    requested_at: float
    priority: int = 1
    eggs_required: int = 0        # How many eggs needed to power this download
    eggs_assigned: List[str] = field(default_factory=list)  # Assigned egg IDs
    is_active: bool = False
    download_speed_kbps: float = 0.0


@dataclass
class ClientSiphonState:
    """Current siphoning state for a client"""
    client_id: str
    current_siphon_kbps: float
    total_eggs_cracked: int
    total_power_contributed: float
    last_egg_crack: Optional[float]
    active_siphon: bool
    session_start: float


class SiphonPoweredDownloadServer:
    """Server that only provides downloads when powered by client-siphoned cracked eggs"""
    
    def __init__(self):
        # Cracked egg power pool
        self.cracked_egg_pool: deque[CrackedEgg] = deque()
        self.consumed_eggs: List[CrackedEgg] = []
        self.total_egg_power: float = 0.0
        
        # Download management
        self.download_queue: queue.PriorityQueue = queue.PriorityQueue()
        self.active_downloads: Dict[str, DownloadRequest] = {}
        self.pending_downloads: Dict[str, DownloadRequest] = {}
        
        # Client siphoning tracking
        self.client_siphon_states: Dict[str, ClientSiphonState] = {}
        
        # Server configuration
        self.egg_power_per_crack = 10.0      # Power units per cracked egg
        self.power_per_mb_download = 0.5     # Power units needed per MB download
        self.min_eggs_for_download = 3       # Minimum eggs needed to start any download
        self.max_concurrent_downloads = 5    # Max downloads the server can handle
        self.egg_expiry_seconds = 300        # Eggs expire after 5 minutes
        
        # Server state
        self.server_running = True
        self.download_thread = None
        self.egg_processor_thread = None
        
        # Statistics
        self.stats = {
            'total_eggs_received': 0,
            'total_eggs_consumed': 0,
            'total_downloads_completed': 0,
            'total_downloads_rejected': 0,
            'total_power_generated': 0.0,
            'total_power_consumed': 0.0
        }
        
        logger.info("🥚 Siphon-Powered Download Server initialized")
        self.start_background_threads()
    
    def start_background_threads(self):
        """Start background processing threads"""
        self.download_thread = threading.Thread(target=self._download_processor, daemon=True)
        self.egg_processor_thread = threading.Thread(target=self._egg_processor, daemon=True)
        
        self.download_thread.start()
        self.egg_processor_thread.start()
        
        logger.info("🔄 Background processors started")
    
    def register_client_siphon(self, client_id: str, siphon_kbps: float):
        """Register or update client siphoning state"""
        if client_id not in self.client_siphon_states:
            self.client_siphon_states[client_id] = ClientSiphonState(
                client_id=client_id,
                current_siphon_kbps=siphon_kbps,
                total_eggs_cracked=0,
                total_power_contributed=0.0,
                last_egg_crack=None,
                active_siphon=True,
                session_start=time.time()
            )
            logger.info(f"📡 New client siphoning: {client_id} ({siphon_kbps:.1f} kbps)")
        else:
            # Update existing client
            state = self.client_siphon_states[client_id]
            state.current_siphon_kbps = siphon_kbps
            state.active_siphon = True
        
        # Generate cracked eggs based on siphon power
        self._generate_cracked_eggs_from_siphon(client_id, siphon_kbps)
    
    def _generate_cracked_eggs_from_siphon(self, client_id: str, siphon_kbps: float):
        """Generate cracked eggs based on client's siphon power"""
        state = self.client_siphon_states[client_id]
        current_time = time.time()
        
        # Calculate egg generation rate based on siphon power
        # Higher siphon = more frequent egg cracks
        base_crack_interval = 10.0  # Base: 1 egg per 10 seconds
        siphon_multiplier = min(siphon_kbps / 1000.0, 5.0)  # Up to 5x faster with high siphon
        crack_interval = base_crack_interval / max(siphon_multiplier, 0.1)
        
        # Check if enough time has passed for a new egg
        if (state.last_egg_crack is None or 
            current_time - state.last_egg_crack >= crack_interval):
            
            # Generate a new cracked egg
            egg_id = f"egg_{client_id}_{int(current_time)}_{len(self.cracked_egg_pool)}"
            power_units = self.egg_power_per_crack * (1 + siphon_kbps / 2000.0)  # More power from higher siphon
            
            cracked_egg = CrackedEgg(
                egg_id=egg_id,
                client_id=client_id,
                siphon_power_kbps=siphon_kbps,
                crack_timestamp=current_time,
                power_units=power_units
            )
            
            # Add to server's egg pool
            self.cracked_egg_pool.append(cracked_egg)
            self.total_egg_power += power_units
            
            # Update client state
            state.total_eggs_cracked += 1
            state.total_power_contributed += power_units
            state.last_egg_crack = current_time
            
            # Update server stats
            self.stats['total_eggs_received'] += 1
            self.stats['total_power_generated'] += power_units
            
            logger.info(f"🥚💥 Client {client_id} cracked egg {egg_id[:12]}... (+{power_units:.1f} power, total: {self.total_egg_power:.1f})")
            
            # Try to process pending downloads
            self._try_process_pending_downloads()
    
    def request_download(self, client_id: str, file_name: str, file_size_mb: float, 
                        torrent_hash: str, priority: int = 1) -> str:
        """Request a download - will only proceed if server has enough cracked egg power"""
        
        request_id = f"dl_{client_id}_{int(time.time())}_{hash(torrent_hash) % 1000}"
        
        # Calculate power requirements
        eggs_required = max(
            int(file_size_mb * self.power_per_mb_download / self.egg_power_per_crack),
            self.min_eggs_for_download
        )
        
        download_request = DownloadRequest(
            request_id=request_id,
            client_id=client_id,
            file_name=file_name,
            file_size_mb=file_size_mb,
            torrent_hash=torrent_hash,
            requested_at=time.time(),
            priority=priority,
            eggs_required=eggs_required
        )
        
        logger.info(f"📥 Download requested: {file_name} ({file_size_mb:.1f} MB) - requires {eggs_required} cracked eggs")
        
        # Check if we have enough egg power immediately
        if self._can_power_download(download_request):
            self._start_download(download_request)
        else:
            # Queue for when more eggs become available
            self.pending_downloads[request_id] = download_request
            self.download_queue.put((priority, time.time(), request_id))
            
            available_eggs = len(self.cracked_egg_pool)
            logger.info(f"⏳ Download queued - need {eggs_required} eggs, have {available_eggs} cracked eggs available")
        
        return request_id
    
    def _can_power_download(self, download_request: DownloadRequest) -> bool:
        """Check if there are enough cracked eggs to power this download"""
        available_eggs = len([egg for egg in self.cracked_egg_pool if not egg.is_consumed])
        can_start = (available_eggs >= download_request.eggs_required and 
                    len(self.active_downloads) < self.max_concurrent_downloads)
        
        return can_start
    
    def _start_download(self, download_request: DownloadRequest):
        """Start a download by consuming cracked eggs"""
        
        # Assign eggs to this download
        eggs_assigned = 0
        assigned_egg_ids = []
        total_power = 0.0
        
        # Take the freshest eggs first
        eggs_to_remove = []
        for egg in list(self.cracked_egg_pool):
            if eggs_assigned >= download_request.eggs_required:
                break
                
            if not egg.is_consumed:
                egg.is_consumed = True
                egg.consumed_at = time.time()
                egg.download_id = download_request.request_id
                
                assigned_egg_ids.append(egg.egg_id)
                total_power += egg.power_units
                eggs_assigned += 1
                
                # Move to consumed list
                self.consumed_eggs.append(egg)
                eggs_to_remove.append(egg)
        
        # Remove consumed eggs from pool
        for egg in eggs_to_remove:
            try:
                self.cracked_egg_pool.remove(egg)
            except ValueError:
                pass  # Already removed
        
        # Update power tracking
        self.total_egg_power -= total_power
        self.stats['total_eggs_consumed'] += eggs_assigned
        self.stats['total_power_consumed'] += total_power
        
        # Configure download
        download_request.eggs_assigned = assigned_egg_ids
        download_request.is_active = True
        download_request.download_speed_kbps = total_power * 100  # Convert power to download speed
        
        # Move to active downloads
        self.active_downloads[download_request.request_id] = download_request
        if download_request.request_id in self.pending_downloads:
            del self.pending_downloads[download_request.request_id]
        
        logger.info(f"🚀 Download started: {download_request.file_name}")
        logger.info(f"   🥚 Consumed {eggs_assigned} eggs ({total_power:.1f} power units)")
        logger.info(f"   ⚡ Download speed: {download_request.download_speed_kbps:.1f} kbps")
        logger.info(f"   🔋 Remaining server power: {self.total_egg_power:.1f} units")
    
    def _try_process_pending_downloads(self):
        """Try to start pending downloads with newly available egg power"""
        
        processed_requests = []
        
        # Process queue in priority order
        temp_queue = []
        while not self.download_queue.empty():
            try:
                priority, timestamp, request_id = self.download_queue.get_nowait()
                
                if request_id in self.pending_downloads:
                    download_request = self.pending_downloads[request_id]
                    
                    if self._can_power_download(download_request):
                        self._start_download(download_request)
                        processed_requests.append(request_id)
                    else:
                        # Put back in queue
                        temp_queue.append((priority, timestamp, request_id))
                
            except queue.Empty:
                break
        
        # Put unprocessed items back in queue
        for item in temp_queue:
            self.download_queue.put(item)
    
    def complete_download(self, request_id: str):
        """Mark download as completed and free up server capacity"""
        if request_id in self.active_downloads:
            download_request = self.active_downloads[request_id]
            
            logger.info(f"✅ Download completed: {download_request.file_name}")
            logger.info(f"   🥚 Released {len(download_request.eggs_assigned)} consumed eggs")
            
            # Update stats
            self.stats['total_downloads_completed'] += 1
            
            # Remove from active downloads
            del self.active_downloads[request_id]
            
            # Try to process more pending downloads
            self._try_process_pending_downloads()
    
    def _download_processor(self):
        """Background thread to simulate download progress"""
        while self.server_running:
            try:
                # Simulate download progress for active downloads
                for request_id, download in list(self.active_downloads.items()):
                    # Simulate download completion after some time
                    elapsed = time.time() - download.requested_at
                    estimated_time = download.file_size_mb / (download.download_speed_kbps / 8 / 1024)  # Rough estimate
                    
                    if elapsed > min(estimated_time, 30):  # Max 30 seconds for demo
                        self.complete_download(request_id)
                
                time.sleep(2)  # Check every 2 seconds
                
            except Exception as e:
                logger.error(f"Download processor error: {e}")
                time.sleep(5)
    
    def _egg_processor(self):
        """Background thread to clean up expired eggs"""
        while self.server_running:
            try:
                current_time = time.time()
                expired_eggs = []
                
                # Find expired eggs
                for egg in list(self.cracked_egg_pool):
                    if current_time - egg.crack_timestamp > self.egg_expiry_seconds:
                        expired_eggs.append(egg)
                
                # Remove expired eggs
                for egg in expired_eggs:
                    try:
                        self.cracked_egg_pool.remove(egg)
                        self.total_egg_power -= egg.power_units
                        logger.info(f"⏰ Expired egg {egg.egg_id[:12]}... (-{egg.power_units:.1f} power)")
                    except ValueError:
                        pass
                
                time.sleep(10)  # Clean up every 10 seconds
                
            except Exception as e:
                logger.error(f"Egg processor error: {e}")
                time.sleep(10)
    
    def get_server_status(self) -> Dict:
        """Get current server status"""
        return {
            'egg_pool': {
                'total_cracked_eggs': len(self.cracked_egg_pool),
                'total_power_available': self.total_egg_power,
                'consumed_eggs': len(self.consumed_eggs)
            },
            'downloads': {
                'active_downloads': len(self.active_downloads),
                'pending_downloads': len(self.pending_downloads),
                'max_concurrent': self.max_concurrent_downloads
            },
            'clients': {
                'active_siphoners': len([s for s in self.client_siphon_states.values() if s.active_siphon]),
                'total_siphon_power': sum(s.current_siphon_kbps for s in self.client_siphon_states.values() if s.active_siphon)
            },
            'statistics': self.stats.copy(),
            'configuration': {
                'egg_power_per_crack': self.egg_power_per_crack,
                'power_per_mb_download': self.power_per_mb_download,
                'min_eggs_for_download': self.min_eggs_for_download,
                'egg_expiry_seconds': self.egg_expiry_seconds
            }
        }
    
    def get_client_siphon_stats(self, client_id: str) -> Dict:
        """Get siphoning statistics for a client"""
        if client_id not in self.client_siphon_states:
            return {'error': 'Client not found'}
        
        state = self.client_siphon_states[client_id]
        
        # Count client's eggs in various states
        eggs_in_pool = len([e for e in self.cracked_egg_pool if e.client_id == client_id])
        eggs_consumed = len([e for e in self.consumed_eggs if e.client_id == client_id])
        
        session_duration = time.time() - state.session_start
        
        return {
            'client_id': client_id,
            'siphon_status': {
                'current_siphon_kbps': state.current_siphon_kbps,
                'active_siphon': state.active_siphon,
                'session_duration_minutes': session_duration / 60
            },
            'egg_contribution': {
                'total_eggs_cracked': state.total_eggs_cracked,
                'total_power_contributed': state.total_power_contributed,
                'eggs_in_server_pool': eggs_in_pool,
                'eggs_consumed_by_downloads': eggs_consumed,
                'last_egg_crack': state.last_egg_crack
            },
            'efficiency_metrics': {
                'eggs_per_minute': state.total_eggs_cracked / max(session_duration / 60, 1),
                'power_per_minute': state.total_power_contributed / max(session_duration / 60, 1),
                'average_power_per_egg': state.total_power_contributed / max(state.total_eggs_cracked, 1)
            }
        }
    
    def shutdown(self):
        """Shutdown the server"""
        logger.info("🛑 Shutting down Siphon-Powered Download Server...")
        self.server_running = False


# Demo usage
if __name__ == "__main__":
    print("🥚 Siphon-Powered Download Server Demo")
    print("=" * 60)
    
    # Initialize server
    server = SiphonPoweredDownloadServer()
    
    # Simulate clients with different siphon powers
    clients = [
        {"id": "alice", "siphon_kbps": 1500},
        {"id": "bob", "siphon_kbps": 800},
        {"id": "charlie", "siphon_kbps": 2000},
        {"id": "diana", "siphon_kbps": 1200}
    ]
    
    print(f"\n📡 Registering {len(clients)} siphoning clients:")
    for client in clients:
        server.register_client_siphon(client["id"], client["siphon_kbps"])
        print(f"   • {client['id']}: {client['siphon_kbps']} kbps")
    
    print(f"\n⏳ Waiting for clients to generate cracked eggs...")
    time.sleep(5)  # Let some eggs accumulate
    
    # Request some downloads
    downloads = [
        {"client": "alice", "file": "Movie1.mp4", "size_mb": 800},
        {"client": "bob", "file": "Episode1.mkv", "size_mb": 400},
        {"client": "charlie", "file": "Song.mp3", "size_mb": 8},
        {"client": "diana", "file": "Documentary.webm", "size_mb": 1200}
    ]
    
    print(f"\n📥 Requesting downloads:")
    for dl in downloads:
        request_id = server.request_download(
            dl["client"], dl["file"], dl["size_mb"], f"hash_{dl['file']}"
        )
        print(f"   • {dl['client']}: {dl['file']} ({dl['size_mb']} MB) - ID: {request_id[:12]}...")
    
    print(f"\n🔄 Letting downloads process...")
    time.sleep(10)  # Let downloads process
    
    # Continue generating eggs
    print(f"\n📡 Continuing to generate eggs from client siphoning...")
    for i in range(3):  # Update siphon states to generate more eggs
        time.sleep(5)
        for client in clients:
            # Vary siphon power slightly
            varied_siphon = client["siphon_kbps"] + (i * 100)
            server.register_client_siphon(client["id"], varied_siphon)
    
    time.sleep(15)  # Let more downloads complete
    
    # Show final status
    print(f"\n📊 Final Server Status:")
    status = server.get_server_status()
    print(f"   🥚 Cracked eggs in pool: {status['egg_pool']['total_cracked_eggs']}")
    print(f"   ⚡ Total power available: {status['egg_pool']['total_power_available']:.1f}")
    print(f"   🚀 Active downloads: {status['downloads']['active_downloads']}")
    print(f"   ⏳ Pending downloads: {status['downloads']['pending_downloads']}")
    print(f"   ✅ Downloads completed: {status['statistics']['total_downloads_completed']}")
    print(f"   🥚 Total eggs consumed: {status['statistics']['total_eggs_consumed']}")
    
    print(f"\n👤 Client Siphon Statistics:")
    for client in clients:
        stats = server.get_client_siphon_stats(client["id"])
        if 'error' not in stats:
            contrib = stats['egg_contribution']
            efficiency = stats['efficiency_metrics']
            print(f"   {client['id']}:")
            print(f"     🥚 Total eggs cracked: {contrib['total_eggs_cracked']}")
            print(f"     ⚡ Power contributed: {contrib['total_power_contributed']:.1f}")
            print(f"     📈 Eggs/min: {efficiency['eggs_per_minute']:.2f}")
    
    # Shutdown
    server.shutdown()
    print(f"\n✅ Demo completed - Server powered entirely by client-siphoned cracked eggs!")