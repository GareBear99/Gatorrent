#!/usr/bin/env python3
"""
Capped Dual-Channel Egg Distribution Server
Client siphoning powers server with separate 5Mbps caps:
- 5Mbps cap for torrent server (DINO egg distribution)
- 5Mbps cap for download server (CROC egg distribution)
11.33% to VPS, 88.67% to egg distribution processing
"""

import time
import logging
import threading
import queue
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from collections import deque
from enum import Enum
import json

from dino_croc_economics import DinoEconomicsEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ServerChannel(Enum):
    TORRENT = "TORRENT"    # DINO egg distribution
    DOWNLOAD = "DOWNLOAD"  # CROC egg distribution


@dataclass
class ChannelSiphonedEgg:
    """Egg generated for specific server channel"""
    egg_id: str
    client_id: str
    server_channel: ServerChannel
    siphon_power_kbps: float
    crack_timestamp: float
    processing_power: float
    channel_allocation: float  # How much power allocated to this channel
    is_consumed: bool = False
    consumed_at: Optional[float] = None
    request_id: Optional[str] = None


@dataclass
class ServerChannelState:
    """State of a server processing channel"""
    channel_type: ServerChannel
    max_capacity_mbps: float = 5.0  # 5Mbps cap per channel
    current_allocation_kbps: float = 0.0
    available_capacity_kbps: float = 5000.0  # 5Mbps in kbps
    active_eggs: int = 0
    total_eggs_processed: int = 0
    total_power_consumed: float = 0.0
    queue_length: int = 0
    processing_efficiency: float = 1.0


@dataclass
class ProcessingRequest:
    """Request for server processing (torrent or download)"""
    request_id: str
    client_id: str
    request_type: str  # "torrent" or "download"
    file_name: str
    file_size_mb: float
    server_channel: ServerChannel
    eggs_required: int
    power_needed: float
    requested_at: float
    priority: int = 1
    processing_status: str = "queued"  # queued, processing, completed, failed
    eggs_assigned: List[str] = field(default_factory=list)
    last_egg_supplier: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None


@dataclass
class ClientChannelContribution:
    """Client's contribution to each server channel"""
    client_id: str
    total_siphon_kbps: float
    vps_contribution_kbps: float  # 11.33% to VPS
    
    # Channel allocations from remaining 88.67%
    torrent_channel_kbps: float   # For DINO egg generation
    download_channel_kbps: float  # For CROC egg generation
    
    # Statistics
    dino_eggs_contributed: int = 0
    croc_eggs_contributed: int = 0
    total_power_contributed: float = 0.0
    session_start: float = 0.0
    last_activity: float = 0.0


class CappedDualChannelEggServer:
    """Dual-channel server with 5Mbps caps powered by client siphoning"""
    
    def __init__(self, dino_db_path: str = "dino_economics.db"):
        
        # Core systems
        self.dino_economics = DinoEconomicsEngine(dino_db_path)
        
        # Dual server channels with 5Mbps caps
        self.torrent_channel = ServerChannelState(ServerChannel.TORRENT)
        self.download_channel = ServerChannelState(ServerChannel.DOWNLOAD)
        
        # Egg pools per channel
        self.torrent_egg_pool: deque[ChannelSiphonedEgg] = deque()  # DINO eggs
        self.download_egg_pool: deque[ChannelSiphonedEgg] = deque()  # CROC eggs
        self.consumed_eggs: List[ChannelSiphonedEgg] = []
        
        # Processing management
        self.torrent_processing_queue: queue.PriorityQueue = queue.PriorityQueue()
        self.download_processing_queue: queue.PriorityQueue = queue.PriorityQueue()
        self.active_requests: Dict[str, ProcessingRequest] = {}
        
        # Client tracking
        self.client_contributions: Dict[str, ClientChannelContribution] = {}
        
        # System configuration
        self.vps_power_percentage = 0.1133  # 11.33% to VPS
        self.processing_power_percentage = 0.8867  # 88.67% to processing
        self.max_channel_capacity_kbps = 5000  # 5Mbps per channel
        
        # Egg power values
        self.dino_egg_power = 20.0  # Power per DINO egg
        self.croc_egg_power = 18.0  # Power per CROC egg
        self.power_per_mb = 2.0     # Power needed per MB
        
        # Background processing
        self.server_running = True
        self.egg_generator_thread = None
        self.torrent_processor_thread = None
        self.download_processor_thread = None
        
        # Statistics
        self.stats = {
            'total_vps_power': 0.0,
            'torrent_channel_power': 0.0,
            'download_channel_power': 0.0,
            'dino_eggs_generated': 0,
            'croc_eggs_generated': 0,
            'torrent_requests_processed': 0,
            'download_requests_processed': 0,
            'total_rewards_distributed': 0.0
        }
        
        logger.info("🥚🔄 Capped Dual-Channel Egg Server initialized")
        logger.info("🐕 Torrent channel: 5Mbps capacity for DINO egg distribution")
        logger.info("🐊 Download channel: 5Mbps capacity for CROC egg distribution")
        self.start_background_processing()
    
    def start_background_processing(self):
        """Start background threads for each channel"""
        self.egg_generator_thread = threading.Thread(target=self._egg_generator_loop, daemon=True)
        self.torrent_processor_thread = threading.Thread(target=self._torrent_processor_loop, daemon=True)
        self.download_processor_thread = threading.Thread(target=self._download_processor_loop, daemon=True)
        
        self.egg_generator_thread.start()
        self.torrent_processor_thread.start()
        self.download_processor_thread.start()
        
        logger.info("🔄 Background processing started for both channels")
    
    def register_siphoning_client(self, client_id: str, siphon_kbps: float):
        """Register client and allocate power between VPS and dual channels"""
        
        # Cap total siphon at 10Mbps (5Mbps per channel max)
        capped_siphon = min(siphon_kbps, 10000)  # 10Mbps total cap
        
        # Calculate VPS allocation (11.33%)
        vps_power = capped_siphon * self.vps_power_percentage
        
        # Remaining power for processing (88.67%)
        processing_power = capped_siphon * self.processing_power_percentage
        
        # Split processing power between channels (50/50 default)
        torrent_power = min(processing_power * 0.5, self.max_channel_capacity_kbps)
        download_power = min(processing_power * 0.5, self.max_channel_capacity_kbps)
        
        # Create or update client contribution
        if client_id not in self.client_contributions:
            self.client_contributions[client_id] = ClientChannelContribution(
                client_id=client_id,
                total_siphon_kbps=capped_siphon,
                vps_contribution_kbps=vps_power,
                torrent_channel_kbps=torrent_power,
                download_channel_kbps=download_power,
                session_start=time.time(),
                last_activity=time.time()
            )
        else:
            contribution = self.client_contributions[client_id]
            contribution.total_siphon_kbps = capped_siphon
            contribution.vps_contribution_kbps = vps_power
            contribution.torrent_channel_kbps = torrent_power
            contribution.download_channel_kbps = download_power
            contribution.last_activity = time.time()
        
        # Update channel allocations
        self._update_channel_allocations()
        
        # Register with economics
        self.dino_economics.register_client(client_id)
        
        # Update statistics
        self.stats['total_vps_power'] += vps_power
        self.stats['torrent_channel_power'] += torrent_power
        self.stats['download_channel_power'] += download_power
        
        logger.info(f"🔌 Client {client_id} registered (capped: {capped_siphon:.1f} kbps):")
        logger.info(f"   🌐 VPS: {vps_power:.1f} kbps ({self.vps_power_percentage*100:.1f}%)")
        logger.info(f"   🐕 Torrent channel: {torrent_power:.1f} kbps (cap: 5Mbps)")
        logger.info(f"   🐊 Download channel: {download_power:.1f} kbps (cap: 5Mbps)")
    
    def _update_channel_allocations(self):
        """Update server channel states with current allocations"""
        
        # Calculate total allocations per channel
        total_torrent_allocation = sum(c.torrent_channel_kbps for c in self.client_contributions.values())
        total_download_allocation = sum(c.download_channel_kbps for c in self.client_contributions.values())
        
        # Cap at 5Mbps per channel
        self.torrent_channel.current_allocation_kbps = min(total_torrent_allocation, self.max_channel_capacity_kbps)
        self.download_channel.current_allocation_kbps = min(total_download_allocation, self.max_channel_capacity_kbps)
        
        # Calculate available capacity
        self.torrent_channel.available_capacity_kbps = max(0, self.max_channel_capacity_kbps - self.torrent_channel.current_allocation_kbps)
        self.download_channel.available_capacity_kbps = max(0, self.max_channel_capacity_kbps - self.download_channel.current_allocation_kbps)
        
        # Update processing efficiency (how much of capacity is being used)
        self.torrent_channel.processing_efficiency = min(1.0, self.torrent_channel.current_allocation_kbps / self.max_channel_capacity_kbps)
        self.download_channel.processing_efficiency = min(1.0, self.download_channel.current_allocation_kbps / self.max_channel_capacity_kbps)
    
    def request_processing(self, client_id: str, request_type: str, file_name: str, 
                          file_size_mb: float, priority: int = 1) -> str:
        """Request processing on appropriate channel"""
        
        # Determine server channel
        if request_type.lower() == "torrent":
            server_channel = ServerChannel.TORRENT
            target_queue = self.torrent_processing_queue
            channel_state = self.torrent_channel
        else:  # download
            server_channel = ServerChannel.DOWNLOAD
            target_queue = self.download_processing_queue
            channel_state = self.download_channel
        
        # Calculate requirements
        power_needed = file_size_mb * self.power_per_mb
        if server_channel == ServerChannel.TORRENT:
            eggs_required = max(int(power_needed / self.dino_egg_power), 1)
        else:
            eggs_required = max(int(power_needed / self.croc_egg_power), 1)
        
        # Create processing request
        request_id = f"{request_type}_{client_id}_{int(time.time())}_{hash(file_name) % 1000}"
        
        processing_request = ProcessingRequest(
            request_id=request_id,
            client_id=client_id,
            request_type=request_type,
            file_name=file_name,
            file_size_mb=file_size_mb,
            server_channel=server_channel,
            eggs_required=eggs_required,
            power_needed=power_needed,
            requested_at=time.time(),
            priority=priority
        )
        
        # Check channel capacity
        if channel_state.current_allocation_kbps < self.max_channel_capacity_kbps * 0.1:  # Need at least 10% capacity
            logger.warning(f"❌ Insufficient channel capacity for {request_type}: {channel_state.current_allocation_kbps:.1f} kbps")
            processing_request.processing_status = "failed"
            return request_id
        
        # Queue for processing
        target_queue.put((priority, time.time(), request_id))
        self.active_requests[request_id] = processing_request
        channel_state.queue_length += 1
        
        channel_emoji = "🐕" if server_channel == ServerChannel.TORRENT else "🐊"
        logger.info(f"📥 {channel_emoji} {request_type.title()} request: {file_name} ({file_size_mb:.1f}MB, {eggs_required} eggs)")
        logger.info(f"   Channel capacity: {channel_state.current_allocation_kbps:.1f}/{self.max_channel_capacity_kbps} kbps")
        
        return request_id
    
    def _egg_generator_loop(self):
        """Generate eggs for both channels based on client contributions"""
        while self.server_running:
            try:
                current_time = time.time()
                
                for client_id, contribution in self.client_contributions.items():
                    # Generate DINO eggs for torrent channel
                    if contribution.torrent_channel_kbps > 0:
                        self._generate_channel_eggs(client_id, contribution, ServerChannel.TORRENT, current_time)
                    
                    # Generate CROC eggs for download channel  
                    if contribution.download_channel_kbps > 0:
                        self._generate_channel_eggs(client_id, contribution, ServerChannel.DOWNLOAD, current_time)
                
                time.sleep(3)  # Generate eggs every 3 seconds
                
            except Exception as e:
                logger.error(f"Egg generation error: {e}")
                time.sleep(5)
    
    def _generate_channel_eggs(self, client_id: str, contribution: ClientChannelContribution, 
                              channel: ServerChannel, current_time: float):
        """Generate eggs for specific channel"""
        
        # Get channel-specific power allocation
        if channel == ServerChannel.TORRENT:
            channel_power = contribution.torrent_channel_kbps
            egg_power = self.dino_egg_power
            egg_pool = self.torrent_egg_pool
        else:
            channel_power = contribution.download_channel_kbps  
            egg_power = self.croc_egg_power
            egg_pool = self.download_egg_pool
        
        if channel_power <= 0:
            return
        
        # Time-based generation with channel power scaling
        time_since_last = current_time - contribution.last_activity
        if time_since_last < 4.0:  # At least 4 seconds between eggs per channel
            return
        
        # Generate eggs based on channel power (1 egg per 1500 kbps)
        eggs_to_generate = max(1, int(channel_power / 1500))
        
        for _ in range(eggs_to_generate):
            egg_id = f"{channel.value.lower()}_{client_id}_{int(current_time)}_{len(egg_pool)}"
            
            # Create channel egg with power bonus from high allocation
            processing_power = egg_power * (1 + channel_power / 3000)
            
            channel_egg = ChannelSiphonedEgg(
                egg_id=egg_id,
                client_id=client_id,
                server_channel=channel,
                siphon_power_kbps=contribution.total_siphon_kbps,
                crack_timestamp=current_time,
                processing_power=processing_power,
                channel_allocation=channel_power
            )
            
            # Add to appropriate pool
            egg_pool.append(channel_egg)
            contribution.total_power_contributed += processing_power
            
            # Update statistics
            if channel == ServerChannel.TORRENT:
                contribution.dino_eggs_contributed += 1
                self.stats['dino_eggs_generated'] += 1
            else:
                contribution.croc_eggs_contributed += 1
                self.stats['croc_eggs_generated'] += 1
            
            channel_emoji = "🐕" if channel == ServerChannel.TORRENT else "🐊"
            logger.info(f"{channel_emoji}🥚 Client {client_id} → {channel.value} egg (+{processing_power:.1f} power)")
        
        contribution.last_activity = current_time
    
    def _torrent_processor_loop(self):
        """Process torrent requests using DINO eggs"""
        while self.server_running:
            self._process_channel_requests(
                self.torrent_processing_queue, 
                self.torrent_egg_pool,
                self.torrent_channel,
                ServerChannel.TORRENT
            )
            time.sleep(1)
    
    def _download_processor_loop(self):
        """Process download requests using CROC eggs"""
        while self.server_running:
            self._process_channel_requests(
                self.download_processing_queue,
                self.download_egg_pool, 
                self.download_channel,
                ServerChannel.DOWNLOAD
            )
            time.sleep(1)
    
    def _process_channel_requests(self, request_queue: queue.PriorityQueue, 
                                 egg_pool: deque, channel_state: ServerChannelState,
                                 channel_type: ServerChannel):
        """Process requests for a specific channel"""
        try:
            if not request_queue.empty():
                try:
                    priority, timestamp, request_id = request_queue.get_nowait()
                    
                    if request_id in self.active_requests:
                        request = self.active_requests[request_id]
                        
                        if request.processing_status == "queued":
                            if self._can_process_request(request, egg_pool):
                                self._start_request_processing(request, egg_pool, channel_state)
                            else:
                                # Put back in queue
                                request_queue.put((priority, timestamp, request_id))
                
                except queue.Empty:
                    pass
            
            # Update active processing
            self._update_channel_processing(channel_state, channel_type)
            
        except Exception as e:
            logger.error(f"Channel processing error: {e}")
    
    def _can_process_request(self, request: ProcessingRequest, egg_pool: deque) -> bool:
        """Check if we have enough eggs to process request"""
        available_eggs = len([e for e in egg_pool if not e.is_consumed])
        return available_eggs >= request.eggs_required
    
    def _start_request_processing(self, request: ProcessingRequest, egg_pool: deque, 
                                 channel_state: ServerChannelState):
        """Start processing a request by consuming eggs"""
        
        # Consume eggs for this request
        eggs_consumed = 0
        total_power = 0.0
        last_egg_supplier = None
        
        eggs_to_remove = []
        for egg in list(egg_pool):
            if eggs_consumed >= request.eggs_required:
                break
            
            if not egg.is_consumed:
                egg.is_consumed = True
                egg.consumed_at = time.time()
                egg.request_id = request.request_id
                
                request.eggs_assigned.append(egg.egg_id)
                total_power += egg.processing_power
                last_egg_supplier = egg.client_id  # Last egg = winner
                eggs_consumed += 1
                
                self.consumed_eggs.append(egg)
                eggs_to_remove.append(egg)
        
        # Remove consumed eggs
        for egg in eggs_to_remove:
            try:
                egg_pool.remove(egg)
            except ValueError:
                pass
        
        # Update request status
        request.processing_status = "processing"
        request.started_at = time.time()
        request.last_egg_supplier = last_egg_supplier
        
        # Update channel state
        channel_state.active_eggs += eggs_consumed
        channel_state.total_power_consumed += total_power
        channel_state.queue_length -= 1
        
        channel_emoji = "🐕" if request.server_channel == ServerChannel.TORRENT else "🐊"
        logger.info(f"🚀 {channel_emoji} Started processing: {request.file_name}")
        logger.info(f"   Consumed {eggs_consumed} eggs ({total_power:.1f} power)")
        logger.info(f"   Last egg supplier: {last_egg_supplier}")
    
    def _update_channel_processing(self, channel_state: ServerChannelState, channel_type: ServerChannel):
        """Update active processing for channel"""
        
        completed_requests = []
        
        for request_id, request in list(self.active_requests.items()):
            if (request.server_channel == channel_type and 
                request.processing_status == "processing" and 
                request.started_at):
                
                elapsed = time.time() - request.started_at
                estimated_time = request.file_size_mb / 200  # 200MB per second processing
                
                if elapsed >= min(estimated_time, 15):  # Max 15 seconds for demo
                    self._complete_request_processing(request, channel_state)
                    completed_requests.append(request_id)
        
        # Clean up completed requests
        for request_id in completed_requests:
            if request_id in self.active_requests:
                del self.active_requests[request_id]
    
    def _complete_request_processing(self, request: ProcessingRequest, channel_state: ServerChannelState):
        """Complete request processing and reward last egg supplier"""
        
        request.processing_status = "completed"
        request.completed_at = time.time()
        
        # Update channel statistics
        channel_state.total_eggs_processed += len(request.eggs_assigned)
        channel_state.active_eggs -= len(request.eggs_assigned)
        
        # Award tokens to last egg supplier
        if request.last_egg_supplier:
            reward_amount = 1.0
            
            if request.server_channel == ServerChannel.TORRENT:
                # Award DINO tokens
                self._award_dino_tokens(request.last_egg_supplier, reward_amount,
                                      f"Last DINO egg for torrent: {request.file_name}")
                self.stats['torrent_requests_processed'] += 1
            else:
                # Award CROC tokens
                self._award_croc_tokens(request.last_egg_supplier, reward_amount,
                                      f"Last CROC egg for download: {request.file_name}")
                self.stats['download_requests_processed'] += 1
            
            self.stats['total_rewards_distributed'] += reward_amount
            
            channel_emoji = "🐕" if request.server_channel == ServerChannel.TORRENT else "🐊"
            token_type = "DINO" if request.server_channel == ServerChannel.TORRENT else "CROC"
            logger.info(f"✅ {channel_emoji} Completed: {request.file_name}")
            logger.info(f"🏆 Rewarded {request.last_egg_supplier} with {reward_amount} {token_type}")
    
    def _award_dino_tokens(self, client_id: str, amount: float, reason: str):
        """Award DINO tokens"""
        balance = self.dino_economics.db.get_token_balance(client_id)
        if not balance:
            self.dino_economics.register_client(client_id)
            balance = self.dino_economics.db.get_token_balance(client_id)
        
        balance.dino_balance += amount
        balance.total_earned += amount
        balance.last_updated = time.time()
        
        self.dino_economics.db.save_token_balance(balance)
        self.dino_economics.db.record_token_transaction(
            client_id, 'DINO', amount, 'earn', 'channel_processing', 'last_egg_supplier',
            metadata={'reason': reason}
        )
        
        logger.info(f"🐕 Awarded {amount} DINO to {client_id}")
    
    def _award_croc_tokens(self, client_id: str, amount: float, reason: str):
        """Award CROC tokens"""
        balance = self.dino_economics.db.get_token_balance(client_id)
        if not balance:
            self.dino_economics.register_client(client_id)
            balance = self.dino_economics.db.get_token_balance(client_id)
        
        balance.croc_balance += amount
        balance.total_earned += amount
        balance.last_updated = time.time()
        
        self.dino_economics.db.save_token_balance(balance)
        self.dino_economics.db.record_token_transaction(
            client_id, 'CROC', amount, 'earn', 'channel_processing', 'last_egg_supplier',
            metadata={'reason': reason}
        )
        
        logger.info(f"🐊 Awarded {amount} CROC to {client_id}")
    
    def get_server_status(self) -> Dict:
        """Get comprehensive server status"""
        return {
            'channels': {
                'torrent_channel': {
                    'capacity_kbps': self.max_channel_capacity_kbps,
                    'current_allocation_kbps': self.torrent_channel.current_allocation_kbps,
                    'available_capacity_kbps': self.torrent_channel.available_capacity_kbps,
                    'processing_efficiency': self.torrent_channel.processing_efficiency,
                    'queue_length': self.torrent_channel.queue_length,
                    'active_eggs': self.torrent_channel.active_eggs
                },
                'download_channel': {
                    'capacity_kbps': self.max_channel_capacity_kbps,
                    'current_allocation_kbps': self.download_channel.current_allocation_kbps,
                    'available_capacity_kbps': self.download_channel.available_capacity_kbps,
                    'processing_efficiency': self.download_channel.processing_efficiency,
                    'queue_length': self.download_channel.queue_length,
                    'active_eggs': self.download_channel.active_eggs
                }
            },
            'egg_pools': {
                'dino_eggs_available': len(self.torrent_egg_pool),
                'croc_eggs_available': len(self.download_egg_pool),
                'total_consumed': len(self.consumed_eggs)
            },
            'statistics': self.stats.copy()
        }
    
    def get_client_stats(self, client_id: str) -> Dict:
        """Get client statistics"""
        if client_id not in self.client_contributions:
            return {'error': 'Client not found'}
        
        contribution = self.client_contributions[client_id]
        balance = self.dino_economics.db.get_token_balance(client_id)
        
        return {
            'client_id': client_id,
            'siphon_allocation': {
                'total_siphon_kbps': contribution.total_siphon_kbps,
                'vps_contribution_kbps': contribution.vps_contribution_kbps,
                'torrent_channel_kbps': contribution.torrent_channel_kbps,
                'download_channel_kbps': contribution.download_channel_kbps
            },
            'egg_contributions': {
                'dino_eggs_contributed': contribution.dino_eggs_contributed,
                'croc_eggs_contributed': contribution.croc_eggs_contributed,
                'total_power_contributed': contribution.total_power_contributed
            },
            'token_balances': {
                'dino_balance': balance.dino_balance if balance else 0.0,
                'croc_balance': balance.croc_balance if balance else 0.0
            }
        }
    
    def shutdown(self):
        """Shutdown server"""
        logger.info("🛑 Shutting down Capped Dual-Channel Egg Server...")
        self.server_running = False


# Demo usage
if __name__ == "__main__":
    print("🥚🔄 Capped Dual-Channel Egg Distribution Server")
    print("=" * 70)
    print("🐕 Torrent Server: 5Mbps cap for DINO egg distribution")  
    print("🐊 Download Server: 5Mbps cap for CROC egg distribution")
    print("🌐 11.33% siphon → VPS | 88.67% → Dual channel processing")
    print()
    
    # Initialize server
    server = CappedDualChannelEggServer()
    
    # Register clients with different siphon powers
    clients = [
        {"id": "alice", "siphon_kbps": 3000},      # Will be capped
        {"id": "bob", "siphon_kbps": 2500},        # Will be capped
        {"id": "charlie", "siphon_kbps": 4000},    # Will be capped
        {"id": "diana", "siphon_kbps": 1800}       # Under cap
    ]
    
    print("📡 Registering clients:")
    for client in clients:
        server.register_siphoning_client(client["id"], client["siphon_kbps"])
    print()
    
    # Wait for egg generation
    print("⏳ Generating eggs for both channels...")
    time.sleep(8)
    
    # Request processing on both channels
    requests = [
        {"client": "alice", "type": "torrent", "file": "Movie_Collection.mkv", "size_mb": 2000},
        {"client": "bob", "type": "download", "file": "Series_Pack.zip", "size_mb": 1500}, 
        {"client": "charlie", "type": "torrent", "file": "Album_FLAC.rar", "size_mb": 800},
        {"client": "diana", "type": "download", "file": "Documentary_4K.mp4", "size_mb": 1200},
        {"client": "alice", "type": "torrent", "file": "Game_ISO.bin", "size_mb": 600},
        {"client": "bob", "type": "download", "file": "Software.dmg", "size_mb": 400}
    ]
    
    print("📋 Requesting processing on both channels:")
    for req in requests:
        request_id = server.request_processing(
            req["client"], req["type"], req["file"], req["size_mb"]
        )
    print()
    
    # Let processing complete
    print("🔄 Processing requests...")
    time.sleep(20)
    
    # Show final status
    print("📊 Final Server Status:")
    status = server.get_server_status()
    
    print(f"🐕 Torrent Channel:")
    torrent_ch = status['channels']['torrent_channel']
    print(f"   Capacity: {torrent_ch['current_allocation_kbps']:.1f}/{torrent_ch['capacity_kbps']} kbps")
    print(f"   Efficiency: {torrent_ch['processing_efficiency']*100:.1f}%")
    print(f"   Queue: {torrent_ch['queue_length']} | Active eggs: {torrent_ch['active_eggs']}")
    
    print(f"🐊 Download Channel:")
    download_ch = status['channels']['download_channel'] 
    print(f"   Capacity: {download_ch['current_allocation_kbps']:.1f}/{download_ch['capacity_kbps']} kbps")
    print(f"   Efficiency: {download_ch['processing_efficiency']*100:.1f}%")
    print(f"   Queue: {download_ch['queue_length']} | Active eggs: {download_ch['active_eggs']}")
    
    print(f"\n🥚 Egg Pool Status:")
    print(f"   DINO eggs available: {status['egg_pools']['dino_eggs_available']}")
    print(f"   CROC eggs available: {status['egg_pools']['croc_eggs_available']}")
    print(f"   Total eggs consumed: {status['egg_pools']['total_consumed']}")
    
    print(f"\n📈 Processing Statistics:")
    stats = status['statistics']
    print(f"   Torrent requests processed: {stats['torrent_requests_processed']}")
    print(f"   Download requests processed: {stats['download_requests_processed']}")
    print(f"   Total rewards distributed: {stats['total_rewards_distributed']:.1f}")
    print(f"   DINO eggs generated: {stats['dino_eggs_generated']}")
    print(f"   CROC eggs generated: {stats['croc_eggs_generated']}")
    
    print(f"\n👤 Client Channel Contributions:")
    for client in clients:
        stats = server.get_client_stats(client["id"])
        if 'error' not in stats:
            alloc = stats['siphon_allocation']
            contrib = stats['egg_contributions'] 
            balances = stats['token_balances']
            print(f"   {client['id']}:")
            print(f"     🐕 Torrent: {alloc['torrent_channel_kbps']:.1f} kbps → {contrib['dino_eggs_contributed']} eggs → {balances['dino_balance']:.1f} DINO")
            print(f"     🐊 Download: {alloc['download_channel_kbps']:.1f} kbps → {contrib['croc_eggs_contributed']} eggs → {balances['croc_balance']:.1f} CROC")
    
    # Shutdown
    server.shutdown()
    print(f"\n✅ Demo completed!")
    print(f"🎯 Key Features:")
    print(f"   🔒 5Mbps capacity cap per channel ensures fair resource distribution")
    print(f"   🐕🐊 Separate processing for torrents (DINO) and downloads (CROC)")
    print(f"   🏆 Last egg supplier rewarded for each completed request")
    print(f"   🌐 Sustainable VPS funding from 11.33% of all client siphoning")