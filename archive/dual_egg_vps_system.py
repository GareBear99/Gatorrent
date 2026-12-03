#!/usr/bin/env python3
"""
Dual Egg VPS System
DINO eggs for torrents, CROC eggs for downloads
11.33% of siphoning power goes to VPS, rest to egg distribution processing
Last egg supplier gets rewarded for each playlist link processed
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


class EggType(Enum):
    DINO = "DINO"  # For torrent operations
    CROC = "CROC"  # For direct downloads


@dataclass
class SiphonedEgg:
    """Represents an egg generated from client siphoning"""
    egg_id: str
    client_id: str
    egg_type: EggType
    siphon_power_kbps: float
    crack_timestamp: float
    processing_power: float  # Power available for distribution processing
    is_consumed: bool = False
    consumed_at: Optional[float] = None
    link_id: Optional[str] = None  # Which playlist link consumed this egg


@dataclass
class PlaylistLink:
    """Individual link in a playlist requiring egg processing"""
    link_id: str
    link_url: str
    file_name: str
    file_size_mb: float
    link_type: str  # "torrent" or "download"
    playlist_name: str
    required_egg_type: EggType
    eggs_required: int
    processing_status: str = "pending"  # pending, processing, completed
    eggs_assigned: List[str] = field(default_factory=list)
    last_egg_cracked_client: Optional[str] = None
    started_at: Optional[float] = None
    completed_at: Optional[float] = None


@dataclass
class VPSPowerAllocation:
    """VPS power allocation tracking"""
    total_siphon_power_kbps: float
    vps_allocation_kbps: float  # 11.33%
    egg_processing_power_kbps: float  # Remaining 88.67%
    timestamp: float
    active_clients: int


@dataclass
class ClientSiphonContribution:
    """Client's siphoning contribution with VPS allocation"""
    client_id: str
    total_siphon_kbps: float
    vps_contribution_kbps: float  # 11.33% to VPS
    egg_power_kbps: float  # 88.67% to egg processing
    dino_eggs_generated: int
    croc_eggs_generated: int
    total_power_contributed: float
    session_start: float
    last_activity: float


class DualEggVPSSystem:
    """System managing DINO/CROC egg distribution with VPS power allocation"""
    
    def __init__(self, dino_db_path: str = "dino_economics.db"):
        
        # Core systems
        self.dino_economics = DinoEconomicsEngine(dino_db_path)
        
        # Egg pools
        self.dino_egg_pool: deque[SiphonedEgg] = deque()
        self.croc_egg_pool: deque[SiphonedEgg] = deque()
        self.consumed_eggs: List[SiphonedEgg] = []
        
        # Playlist and link management
        self.active_playlists: Dict[str, List[PlaylistLink]] = {}
        self.processing_queue: queue.PriorityQueue = queue.PriorityQueue()
        self.active_link_processing: Dict[str, PlaylistLink] = {}
        
        # Client and VPS tracking
        self.client_contributions: Dict[str, ClientSiphonContribution] = {}
        self.vps_allocations: List[VPSPowerAllocation] = []
        
        # System configuration
        self.vps_power_percentage = 0.1133  # 11.33% to VPS
        self.egg_power_percentage = 0.8867  # 88.67% to egg processing
        self.dino_egg_power_per_unit = 15.0  # Power per DINO egg
        self.croc_egg_power_per_unit = 12.0  # Power per CROC egg
        self.power_per_mb_processing = 1.0   # Power needed per MB
        
        # Background processing
        self.system_running = True
        self.egg_generator_thread = None
        self.link_processor_thread = None
        
        # Statistics
        self.stats = {
            'total_vps_power_allocated': 0.0,
            'total_egg_power_generated': 0.0,
            'dino_eggs_created': 0,
            'croc_eggs_created': 0,
            'dino_eggs_consumed': 0,
            'croc_eggs_consumed': 0,
            'playlist_links_completed': 0,
            'total_rewards_distributed': 0.0
        }
        
        logger.info("🥚🔄 Dual Egg VPS System initialized")
        self.start_background_processing()
    
    def start_background_processing(self):
        """Start background threads for egg generation and link processing"""
        self.egg_generator_thread = threading.Thread(target=self._egg_generator_loop, daemon=True)
        self.link_processor_thread = threading.Thread(target=self._link_processor_loop, daemon=True)
        
        self.egg_generator_thread.start()
        self.link_processor_thread.start()
        
        logger.info("🔄 Background processing started")
    
    def register_siphoning_client(self, client_id: str, siphon_kbps: float):
        """Register client and allocate siphon power between VPS and egg processing"""
        
        # Calculate VPS and egg power allocation
        vps_power = siphon_kbps * self.vps_power_percentage
        egg_power = siphon_kbps * self.egg_power_percentage
        
        if client_id not in self.client_contributions:
            self.client_contributions[client_id] = ClientSiphonContribution(
                client_id=client_id,
                total_siphon_kbps=siphon_kbps,
                vps_contribution_kbps=vps_power,
                egg_power_kbps=egg_power,
                dino_eggs_generated=0,
                croc_eggs_generated=0,
                total_power_contributed=0.0,
                session_start=time.time(),
                last_activity=time.time()
            )
        else:
            # Update existing client
            contribution = self.client_contributions[client_id]
            contribution.total_siphon_kbps = siphon_kbps
            contribution.vps_contribution_kbps = vps_power
            contribution.egg_power_kbps = egg_power
            contribution.last_activity = time.time()
        
        # Register with economics engine
        self.dino_economics.register_client(client_id)
        
        # Track VPS power allocation
        total_siphon = sum(c.total_siphon_kbps for c in self.client_contributions.values())
        total_vps = sum(c.vps_contribution_kbps for c in self.client_contributions.values())
        
        vps_allocation = VPSPowerAllocation(
            total_siphon_power_kbps=total_siphon,
            vps_allocation_kbps=total_vps,
            egg_processing_power_kbps=total_siphon - total_vps,
            timestamp=time.time(),
            active_clients=len(self.client_contributions)
        )
        
        self.vps_allocations.append(vps_allocation)
        self.stats['total_vps_power_allocated'] += vps_power
        
        logger.info(f"🔌 Client {client_id} registered:")
        logger.info(f"   Total siphon: {siphon_kbps:.1f} kbps")
        logger.info(f"   🌐 VPS allocation: {vps_power:.1f} kbps ({self.vps_power_percentage*100:.1f}%)")
        logger.info(f"   🥚 Egg processing: {egg_power:.1f} kbps ({self.egg_power_percentage*100:.1f}%)")
    
    def create_playlist_with_links(self, playlist_name: str, links: List[Dict]) -> bool:
        """Create playlist with differentiated torrent/download links"""
        
        playlist_links = []
        
        for i, link_data in enumerate(links):
            link_type = link_data.get('type', 'download').lower()
            egg_type = EggType.DINO if link_type == 'torrent' else EggType.CROC
            
            # Calculate eggs required based on file size
            file_size_mb = link_data.get('size_mb', 100)
            power_needed = file_size_mb * self.power_per_mb_processing
            
            if egg_type == EggType.DINO:
                eggs_required = max(int(power_needed / self.dino_egg_power_per_unit), 1)
            else:
                eggs_required = max(int(power_needed / self.croc_egg_power_per_unit), 1)
            
            playlist_link = PlaylistLink(
                link_id=f"{playlist_name}_link_{i}_{int(time.time())}",
                link_url=link_data.get('url', ''),
                file_name=link_data.get('name', f'File_{i}'),
                file_size_mb=file_size_mb,
                link_type=link_type,
                playlist_name=playlist_name,
                required_egg_type=egg_type,
                eggs_required=eggs_required
            )
            
            playlist_links.append(playlist_link)
        
        self.active_playlists[playlist_name] = playlist_links
        
        # Queue links for processing
        for link in playlist_links:
            priority = 1 if link.required_egg_type == EggType.CROC else 2  # Downloads first
            self.processing_queue.put((priority, time.time(), link.link_id))
        
        logger.info(f"🎵 Created playlist '{playlist_name}' with {len(playlist_links)} links:")
        for link in playlist_links:
            egg_emoji = "🐕" if link.required_egg_type == EggType.DINO else "🐊"
            logger.info(f"   {egg_emoji} {link.file_name} ({link.file_size_mb:.1f}MB, {link.eggs_required} eggs, {link.link_type})")
        
        return True
    
    def _egg_generator_loop(self):
        """Background loop to generate eggs from client siphoning"""
        while self.system_running:
            try:
                current_time = time.time()
                
                for client_id, contribution in self.client_contributions.items():
                    # Generate eggs based on available egg processing power
                    self._generate_client_eggs(client_id, contribution, current_time)
                
                time.sleep(2)  # Generate eggs every 2 seconds
                
            except Exception as e:
                logger.error(f"Egg generation error: {e}")
                time.sleep(5)
    
    def _generate_client_eggs(self, client_id: str, contribution: ClientSiphonContribution, current_time: float):
        """Generate DINO and CROC eggs for a client based on their egg processing power"""
        
        # Calculate egg generation rate based on processing power
        egg_power = contribution.egg_power_kbps
        
        if egg_power <= 0:
            return
        
        # Time-based egg generation (higher power = more frequent eggs)
        time_since_last = current_time - contribution.last_activity
        if time_since_last < 3.0:  # At least 3 seconds between eggs
            return
        
        # Generate both DINO and CROC eggs (alternating preference)
        eggs_to_generate = max(1, int(egg_power / 1000))  # 1 egg per 1000 kbps
        
        for _ in range(eggs_to_generate):
            # Determine egg type (prefer type with fewer eggs in pool)
            dino_count = len([e for e in self.dino_egg_pool if e.client_id == client_id])
            croc_count = len([e for e in self.croc_egg_pool if e.client_id == client_id])
            
            if dino_count <= croc_count:
                egg_type = EggType.DINO
                processing_power = self.dino_egg_power_per_unit
            else:
                egg_type = EggType.CROC
                processing_power = self.croc_egg_power_per_unit
            
            # Create the egg
            egg_id = f"{egg_type.value.lower()}_{client_id}_{int(current_time)}_{len(self.dino_egg_pool) + len(self.croc_egg_pool)}"
            
            siphoned_egg = SiphonedEgg(
                egg_id=egg_id,
                client_id=client_id,
                egg_type=egg_type,
                siphon_power_kbps=contribution.total_siphon_kbps,
                crack_timestamp=current_time,
                processing_power=processing_power * (1 + egg_power / 2000)  # Bonus from higher egg power
            )
            
            # Add to appropriate pool
            if egg_type == EggType.DINO:
                self.dino_egg_pool.append(siphoned_egg)
                contribution.dino_eggs_generated += 1
                self.stats['dino_eggs_created'] += 1
            else:
                self.croc_egg_pool.append(siphoned_egg)
                contribution.croc_eggs_generated += 1
                self.stats['croc_eggs_created'] += 1
            
            contribution.total_power_contributed += siphoned_egg.processing_power
            self.stats['total_egg_power_generated'] += siphoned_egg.processing_power
            
            egg_emoji = "🐕" if egg_type == EggType.DINO else "🐊"
            logger.info(f"{egg_emoji}🥚 Client {client_id} generated {egg_type.value} egg: +{siphoned_egg.processing_power:.1f} power")
        
        contribution.last_activity = current_time
    
    def _link_processor_loop(self):
        """Background loop to process playlist links using available eggs"""
        while self.system_running:
            try:
                # Process queued links
                if not self.processing_queue.empty():
                    try:
                        priority, timestamp, link_id = self.processing_queue.get_nowait()
                        
                        # Find the link in playlists
                        playlist_link = self._find_link_by_id(link_id)
                        if playlist_link and playlist_link.processing_status == "pending":
                            
                            if self._can_process_link(playlist_link):
                                self._start_link_processing(playlist_link)
                            else:
                                # Put back in queue for later
                                self.processing_queue.put((priority, timestamp, link_id))
                    
                    except queue.Empty:
                        pass
                
                # Update active processing
                self._update_active_processing()
                
                time.sleep(1)  # Check every second
                
            except Exception as e:
                logger.error(f"Link processing error: {e}")
                time.sleep(5)
    
    def _find_link_by_id(self, link_id: str) -> Optional[PlaylistLink]:
        """Find a playlist link by its ID"""
        for playlist_links in self.active_playlists.values():
            for link in playlist_links:
                if link.link_id == link_id:
                    return link
        return None
    
    def _can_process_link(self, link: PlaylistLink) -> bool:
        """Check if we have enough eggs to process a link"""
        if link.required_egg_type == EggType.DINO:
            available_eggs = len([e for e in self.dino_egg_pool if not e.is_consumed])
        else:
            available_eggs = len([e for e in self.croc_egg_pool if not e.is_consumed])
        
        return available_eggs >= link.eggs_required
    
    def _start_link_processing(self, link: PlaylistLink):
        """Start processing a playlist link by consuming eggs"""
        
        # Get the appropriate egg pool
        if link.required_egg_type == EggType.DINO:
            egg_pool = self.dino_egg_pool
            stat_key = 'dino_eggs_consumed'
        else:
            egg_pool = self.croc_egg_pool
            stat_key = 'croc_eggs_consumed'
        
        # Consume eggs for this link
        eggs_consumed = 0
        total_processing_power = 0.0
        last_egg_client = None
        
        eggs_to_remove = []
        for egg in list(egg_pool):
            if eggs_consumed >= link.eggs_required:
                break
            
            if not egg.is_consumed:
                egg.is_consumed = True
                egg.consumed_at = time.time()
                egg.link_id = link.link_id
                
                link.eggs_assigned.append(egg.egg_id)
                total_processing_power += egg.processing_power
                last_egg_client = egg.client_id  # Last egg processed = winner
                eggs_consumed += 1
                
                # Move to consumed list
                self.consumed_eggs.append(egg)
                eggs_to_remove.append(egg)
        
        # Remove consumed eggs from pool
        for egg in eggs_to_remove:
            try:
                egg_pool.remove(egg)
            except ValueError:
                pass
        
        # Update link status
        link.processing_status = "processing"
        link.started_at = time.time()
        link.last_egg_cracked_client = last_egg_client
        self.active_link_processing[link.link_id] = link
        
        # Update statistics
        self.stats[stat_key] += eggs_consumed
        
        egg_emoji = "🐕" if link.required_egg_type == EggType.DINO else "🐊"
        logger.info(f"🚀 Started processing: {link.file_name}")
        logger.info(f"   {egg_emoji} Consumed {eggs_consumed} {link.required_egg_type.value} eggs")
        logger.info(f"   ⚡ Total processing power: {total_processing_power:.1f}")
        logger.info(f"   🏆 Last egg supplier: {last_egg_client}")
    
    def _update_active_processing(self):
        """Update active processing and complete finished links"""
        
        completed_links = []
        
        for link_id, link in list(self.active_link_processing.items()):
            # Simulate processing time based on file size
            if link.started_at:
                elapsed = time.time() - link.started_at
                estimated_time = link.file_size_mb / 100  # 100MB per second processing
                
                if elapsed >= min(estimated_time, 10):  # Max 10 seconds for demo
                    self._complete_link_processing(link)
                    completed_links.append(link_id)
        
        # Remove completed links
        for link_id in completed_links:
            if link_id in self.active_link_processing:
                del self.active_link_processing[link_id]
    
    def _complete_link_processing(self, link: PlaylistLink):
        """Complete processing of a playlist link and reward the last egg supplier"""
        
        link.processing_status = "completed"
        link.completed_at = time.time()
        
        # Award token to last egg supplier
        if link.last_egg_cracked_client:
            reward_amount = 1.0
            
            if link.required_egg_type == EggType.DINO:
                # Award DINO tokens for torrent links
                self._award_dino_tokens(link.last_egg_cracked_client, reward_amount, 
                                      f"Last DINO egg supplier for {link.file_name}")
            else:
                # Award CROC tokens for download links
                self._award_croc_tokens(link.last_egg_cracked_client, reward_amount,
                                      f"Last CROC egg supplier for {link.file_name}")
            
            self.stats['total_rewards_distributed'] += reward_amount
            self.stats['playlist_links_completed'] += 1
            
            token_type = link.required_egg_type.value
            logger.info(f"✅ Link completed: {link.file_name}")
            logger.info(f"🏆 Rewarded {link.last_egg_cracked_client} with {reward_amount} {token_type}")
    
    def _award_dino_tokens(self, client_id: str, amount: float, reason: str):
        """Award DINO tokens directly to client"""
        balance = self.dino_economics.db.get_token_balance(client_id)
        if not balance:
            self.dino_economics.register_client(client_id)
            balance = self.dino_economics.db.get_token_balance(client_id)
        
        balance.dino_balance += amount
        balance.total_earned += amount
        balance.last_updated = time.time()
        
        self.dino_economics.db.save_token_balance(balance)
        self.dino_economics.db.record_token_transaction(
            client_id, 'DINO', amount, 'earn', 'egg_processing', 'last_egg_supplier',
            metadata={'reason': reason}
        )
        
        logger.info(f"🐕 Awarded {amount} DINO to {client_id}: {reason}")
    
    def _award_croc_tokens(self, client_id: str, amount: float, reason: str):
        """Award CROC tokens directly to client"""
        balance = self.dino_economics.db.get_token_balance(client_id)
        if not balance:
            self.dino_economics.register_client(client_id)
            balance = self.dino_economics.db.get_token_balance(client_id)
        
        balance.croc_balance += amount
        balance.total_earned += amount
        balance.last_updated = time.time()
        
        self.dino_economics.db.save_token_balance(balance)
        self.dino_economics.db.record_token_transaction(
            client_id, 'CROC', amount, 'earn', 'egg_processing', 'last_egg_supplier',
            metadata={'reason': reason}
        )
        
        logger.info(f"🐊 Awarded {amount} CROC to {client_id}: {reason}")
    
    def get_system_status(self) -> Dict:
        """Get comprehensive system status"""
        return {
            'egg_pools': {
                'dino_eggs_available': len(self.dino_egg_pool),
                'croc_eggs_available': len(self.croc_egg_pool),
                'total_consumed_eggs': len(self.consumed_eggs)
            },
            'vps_allocation': {
                'vps_power_percentage': self.vps_power_percentage * 100,
                'egg_power_percentage': self.egg_power_percentage * 100,
                'total_vps_power_allocated': self.stats['total_vps_power_allocated'],
                'total_egg_power_generated': self.stats['total_egg_power_generated']
            },
            'processing': {
                'active_playlists': len(self.active_playlists),
                'active_link_processing': len(self.active_link_processing),
                'links_completed': self.stats['playlist_links_completed']
            },
            'clients': {
                'active_siphoners': len(self.client_contributions),
                'total_siphon_power': sum(c.total_siphon_kbps for c in self.client_contributions.values())
            },
            'statistics': self.stats.copy()
        }
    
    def get_client_stats(self, client_id: str) -> Dict:
        """Get detailed client statistics"""
        if client_id not in self.client_contributions:
            return {'error': 'Client not found'}
        
        contribution = self.client_contributions[client_id]
        
        # Get token balances
        balance = self.dino_economics.db.get_token_balance(client_id)
        
        # Count rewards received
        dino_rewards = len([e for e in self.consumed_eggs 
                           if e.client_id == client_id and e.egg_type == EggType.DINO])
        croc_rewards = len([e for e in self.consumed_eggs 
                           if e.client_id == client_id and e.egg_type == EggType.CROC])
        
        return {
            'client_id': client_id,
            'siphon_contribution': {
                'total_siphon_kbps': contribution.total_siphon_kbps,
                'vps_contribution_kbps': contribution.vps_contribution_kbps,
                'egg_processing_kbps': contribution.egg_power_kbps
            },
            'egg_generation': {
                'dino_eggs_generated': contribution.dino_eggs_generated,
                'croc_eggs_generated': contribution.croc_eggs_generated,
                'total_power_contributed': contribution.total_power_contributed
            },
            'rewards_earned': {
                'dino_rewards': dino_rewards,
                'croc_rewards': croc_rewards,
                'dino_balance': balance.dino_balance if balance else 0.0,
                'croc_balance': balance.croc_balance if balance else 0.0
            },
            'session_info': {
                'session_duration_minutes': (time.time() - contribution.session_start) / 60,
                'last_activity': contribution.last_activity
            }
        }
    
    def shutdown(self):
        """Shutdown the system"""
        logger.info("🛑 Shutting down Dual Egg VPS System...")
        self.system_running = False


# Demo usage
if __name__ == "__main__":
    print("🥚🔄 Dual Egg VPS System Demo")
    print("=" * 60)
    print("🐕 DINO eggs for torrents | 🐊 CROC eggs for downloads")
    print("🌐 11.33% siphon power to VPS | 🥚 88.67% to egg processing")
    print()
    
    # Initialize system
    system = DualEggVPSSystem()
    
    # Register clients with different siphon powers
    clients = [
        {"id": "alice", "siphon_kbps": 2000},
        {"id": "bob", "siphon_kbps": 1500},
        {"id": "charlie", "siphon_kbps": 2500},
        {"id": "diana", "siphon_kbps": 1200}
    ]
    
    print("📡 Registering siphoning clients:")
    for client in clients:
        system.register_siphoning_client(client["id"], client["siphon_kbps"])
    print()
    
    # Create playlist with mixed torrent/download links
    playlist_links = [
        {"name": "Movie_Torrent.mp4", "url": "magnet:?xt=...", "type": "torrent", "size_mb": 1200},
        {"name": "Episode_Download.mkv", "url": "https://...", "type": "download", "size_mb": 800},
        {"name": "Album_Torrent.zip", "url": "magnet:?xt=...", "type": "torrent", "size_mb": 150},
        {"name": "Documentary_Download.webm", "url": "https://...", "type": "download", "size_mb": 600},
        {"name": "Series_Torrent.mkv", "url": "magnet:?xt=...", "type": "torrent", "size_mb": 900},
        {"name": "Podcast_Download.mp3", "url": "https://...", "type": "download", "size_mb": 50}
    ]
    
    system.create_playlist_with_links("Mixed Media Playlist", playlist_links)
    
    print("\n⏳ Allowing system to generate eggs and process links...")
    time.sleep(15)  # Let system generate eggs and process
    
    print("\n📊 Final System Status:")
    status = system.get_system_status()
    
    print(f"🥚 Egg Pools:")
    print(f"   🐕 DINO eggs available: {status['egg_pools']['dino_eggs_available']}")
    print(f"   🐊 CROC eggs available: {status['egg_pools']['croc_eggs_available']}")
    print(f"   ✅ Total eggs consumed: {status['egg_pools']['total_consumed_eggs']}")
    
    print(f"\n🌐 VPS Power Allocation:")
    print(f"   VPS allocation: {status['vps_allocation']['vps_power_percentage']:.2f}%")
    print(f"   Egg processing: {status['vps_allocation']['egg_power_percentage']:.2f}%")
    print(f"   Total VPS power: {status['vps_allocation']['total_vps_power_allocated']:.1f} kbps")
    
    print(f"\n📈 Processing Results:")
    print(f"   Links completed: {status['processing']['links_completed']}")
    print(f"   Total rewards distributed: {status['statistics']['total_rewards_distributed']:.1f}")
    print(f"   DINO eggs created/consumed: {status['statistics']['dino_eggs_created']}/{status['statistics']['dino_eggs_consumed']}")
    print(f"   CROC eggs created/consumed: {status['statistics']['croc_eggs_created']}/{status['statistics']['croc_eggs_consumed']}")
    
    print(f"\n👤 Client Statistics:")
    for client in clients:
        stats = system.get_client_stats(client["id"])
        if 'error' not in stats:
            print(f"   {client['id']}:")
            print(f"     🌐 VPS contribution: {stats['siphon_contribution']['vps_contribution_kbps']:.1f} kbps")
            print(f"     🥚 Egg power: {stats['siphon_contribution']['egg_processing_kbps']:.1f} kbps")
            print(f"     🐕 DINO: {stats['egg_generation']['dino_eggs_generated']} eggs → {stats['rewards_earned']['dino_balance']:.1f} tokens")
            print(f"     🐊 CROC: {stats['egg_generation']['croc_eggs_generated']} eggs → {stats['rewards_earned']['croc_balance']:.1f} tokens")
    
    # Shutdown
    system.shutdown()
    print(f"\n✅ Demo completed!")
    print(f"🎯 Key Features Demonstrated:")
    print(f"   🐕🐊 Separate DINO/CROC egg types for torrents/downloads")
    print(f"   🌐 11.33% VPS power allocation from all siphoning")
    print(f"   🏆 Last egg supplier rewarded for each playlist link")
    print(f"   🔄 Continuous egg generation from remaining 88.67% power")