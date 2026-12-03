#!/usr/bin/env python3
"""
Luck & Sparkles System
Implements contribution-based probability system for egg selection, similar to crypto mining pools
"""

import time
import json
import os
import uuid
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import queue as _queue
import threading
from gatorrent_common import STATE_HOME, BoundedQueue, TripleBuffer

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class ContributionRecord:
    """Record of a client's contribution"""
    timestamp: float
    bandwidth_contributed_mbps: float
    duration_seconds: float
    siphon_percentage: float
    contribution_weight: float  # Calculated based on percentage and duration


@dataclass
class LuckStats:
    """Client's luck statistics"""
    client_id: str
    total_contribution_weight: float
    total_bandwidth_contributed_mb: float
    total_siphon_time_hours: float
    sparkles_accumulated: float
    luck_percentage: float  # Current luck based on contribution vs others
    eggs_won: int
    eggs_eligible_for: int
    last_updated: float


class LuckSparklesSystem:
    """Manages luck accumulation based on contribution percentages"""
    
    def __init__(self, data_file: str = "luck_sparkles_data.json"):
        # Single state home: a relative data_file resolves under
        # ~/.eerie_torrenter/ instead of forking state by launch dir.
        self.data_file = (data_file if os.path.isabs(data_file)
                          else str(STATE_HOME / data_file))
        self.clients = {}  # client_id -> LuckStats
        self.contribution_history = {}  # client_id -> List[ContributionRecord]
        self.total_pool_weight = 0.0
        self.sparkle_multiplier = 10.0  # Base sparkles per contribution weight
        
        # Load existing data
        self.load_data()

        # S6: triple buffer holding the latest immutable luck snapshot
        # {client_id, luck_percentage, sparkles, weight, pool stats}.
        # add_contribution() is the single writer; UI readers take `latest`.
        self.snapshot_buffer = TripleBuffer()
        # S6: single-writer thread for the (large) luck data file. Saves are
        # requested via a bounded queue and coalesced to at most one write
        # per drain batch, atomic tmp+rename -- no more full rewrites per
        # contribution.
        self._save_queue = BoundedQueue(1024, "luck_saves")
        self._save_stop = threading.Event()
        self._save_thread = threading.Thread(
            target=self._save_writer_loop, name="luck-save-writer", daemon=True
        )
        self._save_thread.start()

        # System initialized silently
    
    def load_data(self):
        """Load luck data from file"""
        if not os.path.exists(self.data_file):
            return
        
        try:
            with open(self.data_file, 'r') as f:
                data = json.load(f)
            
            # Load client stats
            for client_id, stats_data in data.get('clients', {}).items():
                self.clients[client_id] = LuckStats(
                    client_id=client_id,
                    total_contribution_weight=stats_data.get('total_contribution_weight', 0.0),
                    total_bandwidth_contributed_mb=stats_data.get('total_bandwidth_contributed_mb', 0.0),
                    total_siphon_time_hours=stats_data.get('total_siphon_time_hours', 0.0),
                    sparkles_accumulated=stats_data.get('sparkles_accumulated', 0.0),
                    luck_percentage=stats_data.get('luck_percentage', 0.0),
                    eggs_won=stats_data.get('eggs_won', 0),
                    eggs_eligible_for=stats_data.get('eggs_eligible_for', 0),
                    last_updated=stats_data.get('last_updated', time.time())
                )
            
            # Load contribution history
            for client_id, history_data in data.get('contribution_history', {}).items():
                self.contribution_history[client_id] = [
                    ContributionRecord(
                        timestamp=record.get('timestamp', 0.0),
                        bandwidth_contributed_mbps=record.get('bandwidth_contributed_mbps', 0.0),
                        duration_seconds=record.get('duration_seconds', 0.0),
                        siphon_percentage=record.get('siphon_percentage', 0.0),
                        contribution_weight=record.get('contribution_weight', 0.0)
                    )
                    for record in history_data
                ]
            
            self.total_pool_weight = data.get('total_pool_weight', 0.0)
            
            # Data loaded silently
            
        except Exception as e:
            logger.error(f"❌ Failed to load luck data: {e}")
    
    def save_data(self):
        """Request a durable save of luck data (S6).

        Public API unchanged (returns True/False). The write itself happens
        on the single writer thread, coalesced with other pending saves and
        atomic (tmp+rename). A full queue refuses and counts.
        """
        if not self._save_queue.put_nowait(("save", None)):
            logger.error("Luck save queue full; save refused "
                         f"(refused_total={self._save_queue.stats()['refused_total']})")
            return False
        return True

    def flush(self, timeout: float = 5.0) -> bool:
        """Block until all queued saves are written (shutdown/tests)."""
        done = threading.Event()
        if not self._save_queue.put_nowait(("flush", done)):
            return False
        return done.wait(timeout=timeout)

    def shutdown(self):
        """Stop the save writer thread (flushes pending saves first)."""
        self._save_stop.set()
        self._save_queue.put_nowait(("stop", None))
        self._save_thread.join(timeout=5)

    def _save_writer_loop(self):
        """Single-writer thread: coalesce save requests, write once per batch."""
        dirty = False
        pending_flushes = []
        while not self._save_stop.is_set():
            try:
                item = self._save_queue.get(timeout=0.5)
            except _queue.Empty:
                item = None
            if item is not None:
                kind, payload = item
                if kind == "save":
                    dirty = True
                elif kind == "flush":
                    pending_flushes.append(payload)
                elif kind == "stop":
                    break
                while True:
                    try:
                        extra = self._save_queue.get_nowait()
                    except _queue.Empty:
                        break
                    if extra[0] == "save":
                        dirty = True
                    elif extra[0] == "flush":
                        pending_flushes.append(extra[1])
                    elif extra[0] == "stop":
                        self._save_stop.set()
                        break
            if dirty:
                self._write_data()
                dirty = False
            for event in pending_flushes:
                event.set()
            pending_flushes = []
        if dirty:
            self._write_data()
        for event in pending_flushes:
            event.set()

    def _write_data(self):
        """Write luck data to disk atomically (writer thread only)."""
        try:
            data = {
                'clients': {
                    client_id: {
                        'total_contribution_weight': stats.total_contribution_weight,
                        'total_bandwidth_contributed_mb': stats.total_bandwidth_contributed_mb,
                        'total_siphon_time_hours': stats.total_siphon_time_hours,
                        'sparkles_accumulated': stats.sparkles_accumulated,
                        'luck_percentage': stats.luck_percentage,
                        'eggs_won': stats.eggs_won,
                        'eggs_eligible_for': stats.eggs_eligible_for,
                        'last_updated': stats.last_updated
                    }
                    for client_id, stats in self.clients.items()
                },
                'contribution_history': {
                    client_id: [
                        {
                            'timestamp': record.timestamp,
                            'bandwidth_contributed_mbps': record.bandwidth_contributed_mbps,
                            'duration_seconds': record.duration_seconds,
                            'siphon_percentage': record.siphon_percentage,
                            'contribution_weight': record.contribution_weight
                        }
                        for record in history
                    ]
                    for client_id, history in self.contribution_history.items()
                },
                'total_pool_weight': self.total_pool_weight,
                'last_updated': time.time()
            }

            tmp_file = self.data_file + ".tmp"
            with open(tmp_file, 'w') as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_file, self.data_file)

        except Exception as e:
            logger.error(f"❌ Failed to save luck data: {e}")

    def register_client(self, client_id: str) -> LuckStats:
        """Register a new client or get existing stats"""
        if client_id not in self.clients:
            self.clients[client_id] = LuckStats(
                client_id=client_id,
                total_contribution_weight=0.0,
                total_bandwidth_contributed_mb=0.0,
                total_siphon_time_hours=0.0,
                sparkles_accumulated=0.0,
                luck_percentage=0.0,
                eggs_won=0,
                eggs_eligible_for=0,
                last_updated=time.time()
            )
            self.contribution_history[client_id] = []
            # Client registered silently
        
        return self.clients[client_id]
    
    def add_contribution(self, client_id: str, bandwidth_mbps: float, 
                        duration_seconds: float, siphon_percentage: float) -> float:
        """Add a contribution record and calculate luck percentage"""
        # Ensure client is registered
        stats = self.register_client(client_id)
        
        # Calculate contribution weight (similar to mining pool shares)
        # Weight = bandwidth * duration * siphon_percentage_factor
        # Higher siphon percentage = more commitment = higher weight
        siphon_factor = 1.0 + (siphon_percentage / 2.0)  # 1x to 2x multiplier for 0-2%
        contribution_weight = bandwidth_mbps * (duration_seconds / 3600.0) * siphon_factor
        
        # Create contribution record
        record = ContributionRecord(
            timestamp=time.time(),
            bandwidth_contributed_mbps=bandwidth_mbps,
            duration_seconds=duration_seconds,
            siphon_percentage=siphon_percentage,
            contribution_weight=contribution_weight
        )
        
        # Add to history
        if client_id not in self.contribution_history:
            self.contribution_history[client_id] = []
        
        self.contribution_history[client_id].append(record)
        # C9: contribution history is bounded (newest 1000 per client).
        history = self.contribution_history[client_id]
        if len(history) > 1000:
            del history[:len(history) - 1000]

        # Update client stats
        stats.total_contribution_weight += contribution_weight
        # MB moved: Mbps * seconds / 8. The old formula multiplied by
        # (seconds/3600) * 1024, inflating recorded MB ~1024x (the shipped
        # file's 477,171 MB was really ~466 MB). The weight formula above
        # is unchanged: it is proportional to megabits moved, and the luck
        # ratio cancels any uniform factor, so luck % is unaffected.
        stats.total_bandwidth_contributed_mb += bandwidth_mbps * duration_seconds / 8.0
        stats.total_siphon_time_hours += duration_seconds / 3600.0
        stats.last_updated = time.time()
        
        # Update total pool weight
        self.total_pool_weight += contribution_weight
        
        # Recalculate luck percentages for all clients (replaces sparkles system)
        self._recalculate_luck_percentages()
        
        # Store the luck percentage as "sparkles" for UI compatibility
        # This way the UI shows the actual luck percentage instead of arbitrary sparkles
        stats.sparkles_accumulated = stats.luck_percentage
        
        # Save data (single writer thread, coalesced -- no full rewrite here)
        self.save_data()

        # S6: publish the latest luck snapshot for UI readers.
        snapshot = self.get_client_luck_info(client_id)
        snapshot = dict(snapshot)
        snapshot['client_id'] = client_id
        snapshot['total_pool_weight'] = self.total_pool_weight
        self.snapshot_buffer.publish(snapshot)

        # Removed repetitive logging to reduce spam

        return stats.luck_percentage
    
    def _recalculate_luck_percentages(self):
        """Recalculate luck percentages for all clients"""
        if self.total_pool_weight == 0:
            return
        
        for client_id, stats in self.clients.items():
            # Luck percentage = (client's weight / total pool weight) * 100
            stats.luck_percentage = (stats.total_contribution_weight / self.total_pool_weight) * 100.0
    
    def calculate_egg_selection_probability(self, client_id: str) -> float:
        """Calculate probability of this client being selected for an egg"""
        stats = self.clients.get(client_id)
        if not stats or self.total_pool_weight == 0:
            return 0.0
        
        # Probability = client's contribution weight / total pool weight
        return stats.total_contribution_weight / self.total_pool_weight
    
    def select_winner_for_egg(self, available_clients: List[str]) -> Optional[str]:
        """Select a winner for an egg based on contribution weights (like crypto mining)"""
        if not available_clients:
            return None
        
        # Filter to only clients with contributions
        eligible_clients = [cid for cid in available_clients if cid in self.clients and self.clients[cid].total_contribution_weight > 0]
        
        if not eligible_clients:
            # If no one has contributed, use random selection
            import random
            return random.choice(available_clients) if available_clients else None
        
        # Calculate total eligible weight
        total_eligible_weight = sum(self.clients[cid].total_contribution_weight for cid in eligible_clients)
        
        if total_eligible_weight == 0:
            import random
            return random.choice(eligible_clients)
        
        # Use weighted random selection (like mining pool block rewards)
        import random
        random_weight = random.uniform(0, total_eligible_weight)
        
        current_weight = 0.0
        for client_id in eligible_clients:
            current_weight += self.clients[client_id].total_contribution_weight
            if random_weight <= current_weight:
                # Update winner stats
                self.clients[client_id].eggs_won += 1
                self.clients[client_id].last_updated = time.time()
                
                # Update eligible stats for all
                for cid in eligible_clients:
                    self.clients[cid].eggs_eligible_for += 1
                
                self.save_data()
                
                logger.info(f"🥚 Egg awarded to client {client_id} "
                           f"(luck: {self.clients[client_id].luck_percentage:.4f}%)")
                
                return client_id
        
        # Fallback to first eligible client
        winner = eligible_clients[0]
        self.clients[winner].eggs_won += 1
        self.save_data()
        return winner
    
    def get_client_luck_info(self, client_id: str) -> Dict:
        """Get comprehensive luck information for a client"""
        stats = self.clients.get(client_id)
        if not stats:
            return {
                'registered': False,
                'sparkles': 0.0,
                'luck_percentage': 0.0,
                'contribution_weight': 0.0,
                'total_bandwidth_mb': 0.0,
                'siphon_time_hours': 0.0,
                'eggs_won': 0,
                'eggs_eligible_for': 0,
                'win_rate': 0.0
            }
        
        win_rate = (stats.eggs_won / max(stats.eggs_eligible_for, 1)) * 100.0
        
        return {
            'registered': True,
            'sparkles': stats.luck_percentage,  # Return luck percentage as "sparkles" for UI compatibility
            'luck_percentage': stats.luck_percentage,  # Primary metric: consensus back percentage
            'contribution_weight': stats.total_contribution_weight,
            'total_bandwidth_mb': stats.total_bandwidth_contributed_mb,
            'siphon_time_hours': stats.total_siphon_time_hours,
            'eggs_won': stats.eggs_won,
            'eggs_eligible_for': stats.eggs_eligible_for,
            'win_rate': win_rate,
            'last_updated': stats.last_updated
        }
    
    def get_luck_snapshot(self, client_id: str) -> Optional[Dict]:
        """Latest published luck snapshot for a client, or None (S6)."""
        snapshot = self.snapshot_buffer.snapshot()
        if snapshot is not None and snapshot.get('client_id') == client_id:
            return snapshot
        return None

    def reset_client_data(self, client_id: str):
        """Reset all data for a client (when changing client ID)"""
        if client_id in self.clients:
            # Subtract this client's weight from total pool
            old_weight = self.clients[client_id].total_contribution_weight
            self.total_pool_weight = max(0.0, self.total_pool_weight - old_weight)
            
            # Remove client data
            del self.clients[client_id]
            
        if client_id in self.contribution_history:
            del self.contribution_history[client_id]
        
        # Recalculate luck percentages
        self._recalculate_luck_percentages()
        self.save_data()
        
        logger.info(f"🗑️ Reset all data for client: {client_id}")
    
    def get_pool_stats(self) -> Dict:
        """Get overall pool statistics"""
        return {
            'total_clients': len(self.clients),
            'total_pool_weight': self.total_pool_weight,
            'total_sparkles': sum(stats.sparkles_accumulated for stats in self.clients.values()),
            'total_eggs_distributed': sum(stats.eggs_won for stats in self.clients.values()),
            'active_clients': len([cid for cid, stats in self.clients.items() 
                                 if time.time() - stats.last_updated < 3600])  # Active in last hour
        }
    
    def allocate_egg_to_client(self, requesting_client_id: str, connected_clients: List[str]) -> Optional[str]:
        """Server-side method to allocate an egg based on luck/contribution (like crypto mining)"""
        try:
            # Filter to eligible clients (those who have contributed)
            eligible_clients = []
            for client_id in connected_clients:
                if client_id in self.clients and self.clients[client_id].total_contribution_weight > 0:
                    eligible_clients.append(client_id)
            
            if not eligible_clients:
                # No eligible clients with contributions, return requesting client
                logger.info(f"No eligible clients with contributions, allocating to requesting client: {requesting_client_id}")
                return requesting_client_id
            
            # Select winner based on contribution weights (crypto mining pool style)
            winner = self.select_winner_for_egg(eligible_clients)
            
            if winner:
                stats = self.clients[winner]
                logger.info(
                    f"🎯 Egg allocated to {winner} (luck: {stats.luck_percentage:.4f}%, "
                    f"sparkles: {stats.sparkles_accumulated:.1f}, "
                    f"contribution weight: {stats.total_contribution_weight:.4f})"
                )
                return winner
            
            # Fallback to requesting client
            return requesting_client_id
            
        except Exception as e:
            logger.error(f"Failed to allocate egg: {e}")
            return requesting_client_id
