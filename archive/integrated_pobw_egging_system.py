#!/usr/bin/env python3
"""
Integrated POBW Egging System
- Egging starts upon download completion
- CROCs for URL downloads, DINOs for torrents with seeding
- Per-file contribution tracking (KB to TB scale)
- 0.00178% bandwidth tracking with homepage updates
- Mining pool luck-based allocation priority
- Server pinging for token distribution
"""

import time
import json
import hashlib
import threading
import sqlite3
import os
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from collections import defaultdict
from flask import Flask, jsonify, render_template_string
from pobw_bandwidth_dampener import BandwidthDampenerSystem, MiningPoolLuck

@dataclass
class FileContribution:
    """Tracks contribution to a specific file"""
    file_id: str
    file_name: str
    file_size_mb: float
    client_id: str
    total_contributed_kb: float  # Total KB contributed so far
    contribution_percentage: float  # % of file contributed to
    started_timestamp: float
    last_contribution_timestamp: float
    download_type: str  # 'url' or 'torrent'
    
    def get_contribution_display(self) -> str:
        """Get human-readable contribution amount"""
        kb = self.total_contributed_kb
        if kb < 1024:
            return f"{kb:.1f} KB"
        elif kb < 1024 * 1024:
            return f"{kb/1024:.1f} MB"
        elif kb < 1024 * 1024 * 1024:
            return f"{kb/(1024*1024):.1f} GB"
        else:
            return f"{kb/(1024*1024*1024):.1f} TB"

@dataclass
class EggRequest:
    """Represents an egg request triggered by download completion"""
    egg_id: str
    file_id: str
    file_name: str
    download_type: str  # 'url' or 'torrent'
    requester_client_id: str
    file_contribution: FileContribution
    completion_hash: str
    requested_timestamp: float
    status: str  # 'pending', 'processing', 'completed', 'failed'
    assigned_provider: Optional[str] = None
    egg_hash: Optional[str] = None
    completion_timestamp: Optional[float] = None
    token_distribution: Dict[str, int] = None  # {'CROC': amount, 'DINO': amount}

@dataclass
class TokenBalance:
    """Client's token balance"""
    client_id: str
    croc_balance: int
    dino_balance: int
    gat_balance: float
    last_updated: float

class IntegratedEggingSystem:
    """Complete integrated POBW egging system with mining pool luck"""
    
    def __init__(self, storage_dir: str = "integrated_pobw_storage"):
        # Core systems integration
        self.dampener_system = BandwidthDampenerSystem()
        
        # Storage and tracking
        self.storage_dir = storage_dir
        self.db_path = os.path.join(storage_dir, "pobw_egging.db")
        
        # File contribution tracking
        self.file_contributions: Dict[str, Dict[str, FileContribution]] = {}  # file_id -> client_id -> contribution
        self.active_downloads: Dict[str, str] = {}  # download_id -> file_id mapping
        
        # Egging queue and processing
        self.pending_eggs: Dict[str, EggRequest] = {}
        self.processing_eggs: Dict[str, EggRequest] = {}
        self.completed_eggs: List[EggRequest] = []
        
        # Token balances
        self.token_balances: Dict[str, TokenBalance] = {}
        
        # Configuration
        self.contribution_rate = 0.0000178  # 0.00178%
        self.croc_reward_per_url = 5  # CROCs per completed URL download
        self.dino_reward_per_torrent = 10  # DINOs per completed torrent
        self.seeding_multiplier = 1.5  # Multiplier for seeded torrents
        
        # Download queue management
        self.download_queue: List[Dict] = []  # Active downloads in queue
        self.completed_downloads_removed: List[Dict] = []  # Downloads removed from queue
        
        # Homepage client tracking
        self.connected_clients: Dict[str, Dict] = {}
        self.client_bandwidth_contributions: Dict[str, float] = {}  # client_id -> total_kb_contributed
        
        self._initialize_storage()
        self._initialize_database()
        
        print("🥚 Integrated POBW Egging System Initialized")
        print(f"   Per-file contribution tracking: Active")
        print(f"   Mining pool luck allocation: Active")
        print(f"   CROC rewards (URL): {self.croc_reward_per_url} per completion")
        print(f"   DINO rewards (Torrent): {self.dino_reward_per_torrent} per completion")
        print(f"   Contribution rate: {self.contribution_rate * 100:.5f}%")
        
    def _initialize_storage(self):
        """Initialize storage directories"""
        if not os.path.exists(self.storage_dir):
            os.makedirs(self.storage_dir)
            
    def _initialize_database(self):
        """Initialize SQLite database for persistent storage"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # File contributions table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS file_contributions (
                    file_id TEXT,
                    client_id TEXT,
                    file_name TEXT,
                    file_size_mb REAL,
                    total_contributed_kb REAL,
                    contribution_percentage REAL,
                    started_timestamp REAL,
                    last_contribution_timestamp REAL,
                    download_type TEXT,
                    PRIMARY KEY (file_id, client_id)
                )
            ''')
            
            # Egg requests table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS egg_requests (
                    egg_id TEXT PRIMARY KEY,
                    file_id TEXT,
                    file_name TEXT,
                    download_type TEXT,
                    requester_client_id TEXT,
                    completion_hash TEXT,
                    requested_timestamp REAL,
                    status TEXT,
                    assigned_provider TEXT,
                    egg_hash TEXT,
                    completion_timestamp REAL
                )
            ''')
            
            # Token balances table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS token_balances (
                    client_id TEXT PRIMARY KEY,
                    croc_balance INTEGER DEFAULT 0,
                    dino_balance INTEGER DEFAULT 0,
                    gat_balance REAL DEFAULT 0.0,
                    last_updated REAL
                )
            ''')
            
            conn.commit()
            
    def start_download_contribution(self, client_id: str, file_id: str, file_name: str, 
                                 file_size_mb: float, download_type: str) -> str:
        """Start tracking contribution to a specific file download"""
        
        # Initialize file contribution tracking
        if file_id not in self.file_contributions:
            self.file_contributions[file_id] = {}
            
        if client_id not in self.file_contributions[file_id]:
            contribution = FileContribution(
                file_id=file_id,
                file_name=file_name,
                file_size_mb=file_size_mb,
                client_id=client_id,
                total_contributed_kb=0.0,
                contribution_percentage=0.0,
                started_timestamp=time.time(),
                last_contribution_timestamp=time.time(),
                download_type=download_type
            )
            self.file_contributions[file_id][client_id] = contribution
            
        # Start download in dampener system with luck-based priority
        download_id = self.dampener_system.start_download(
            client_id, download_type, file_size_mb, 1000, priority=3
        )
        
        # Map download to file
        self.active_downloads[download_id] = file_id
        
        # Add to download queue (files actively being downloaded)
        queue_item = {
            'download_id': download_id,
            'file_id': file_id,
            'file_name': file_name,
            'client_id': client_id,
            'download_type': download_type,
            'file_size_mb': file_size_mb,
            'progress_percentage': 0.0,
            'added_to_queue': time.time(),
            'status': 'in_queue'
        }
        self.download_queue.append(queue_item)
        
        # Update connected clients for homepage
        self._update_client_connection(client_id, file_name, download_type)
        
        print(f"📥 Started tracking contribution for {download_type}: {file_name}")
        print(f"   Client: {client_id}")
        print(f"   File size: {file_size_mb:.1f} MB")
        print(f"   Mining luck priority applied")
        
        return download_id
        
    def record_bandwidth_contribution(self, client_id: str, file_id: str, 
                                   bandwidth_kb: float):
        """Record bandwidth contribution to specific file"""
        if file_id not in self.file_contributions or client_id not in self.file_contributions[file_id]:
            return
            
        contribution = self.file_contributions[file_id][client_id]
        
        # Calculate contribution based on 0.00178% rate
        actual_contribution = bandwidth_kb * self.contribution_rate
        contribution.total_contributed_kb += actual_contribution
        contribution.last_contribution_timestamp = time.time()
        
        # Update percentage contributed
        file_size_kb = contribution.file_size_mb * 1024
        contribution.contribution_percentage = (contribution.total_contributed_kb / file_size_kb) * 100
        
        # Update client's total bandwidth contribution for homepage
        if client_id not in self.client_bandwidth_contributions:
            self.client_bandwidth_contributions[client_id] = 0.0
        self.client_bandwidth_contributions[client_id] += actual_contribution
        
        # Record in mining pool luck system
        self.dampener_system.record_bandwidth_share(client_id, bandwidth_kb)
        
        # Update database
        self._save_file_contribution(contribution)
        
        print(f"📊 Bandwidth contributed to {contribution.file_name}:")
        print(f"   Client: {client_id}")
        print(f"   Contributed: {contribution.get_contribution_display()} ({contribution.contribution_percentage:.2f}%)")
        print(f"   Total client contribution: {self._format_bandwidth(self.client_bandwidth_contributions[client_id])}")
        
    def update_download_progress(self, download_id: str, progress_percentage: float) -> bool:
        """Update download progress and check for 100% completion"""
        if download_id not in self.active_downloads:
            return False
            
        file_id = self.active_downloads[download_id]
        
        # Update progress in queue tracking
        for queue_item in self.download_queue:
            if queue_item['download_id'] == download_id:
                queue_item['progress_percentage'] = progress_percentage
                break
        
        # Update progress in dampener system
        if file_id in self.file_contributions:
            for client_id, contribution in self.file_contributions[file_id].items():
                # Calculate downloaded MB based on progress
                downloaded_mb = (progress_percentage / 100.0) * contribution.file_size_mb
                self.dampener_system.update_download_progress(download_id, downloaded_mb)
                break
        
        print(f"📊 Download progress updated: {progress_percentage:.1f}%")
        
        # Check if download bar is complete (100%)
        if progress_percentage >= 100.0:
            return self._handle_download_completion(download_id)
            
        return True
        
    def _handle_download_completion(self, download_id: str) -> bool:
        """Handle when download bar reaches 100% - remove from queue then start egging"""
        if download_id not in self.active_downloads:
            return False
            
        file_id = self.active_downloads[download_id]
        
        # STEP 1: Complete download in dampener system (removes from queue)
        download_success = self.dampener_system.complete_download(download_id)
        
        if not download_success:
            return False
            
        print(f"✅ Download bar completed (100%) - REMOVED from queue")
        
        # Get download info from dampener system
        completed_downloads = [d for d in self.dampener_system.completed_downloads 
                             if d.download_id == download_id]
        
        if not completed_downloads:
            return False
            
        download_info = completed_downloads[-1]
        client_id = download_info.client_id
        
        # Remove from our active downloads tracking
        del self.active_downloads[download_id]
        
        # CRITICAL: Remove from download queue (this is what enables egging)
        queue_item_to_remove = None
        for i, queue_item in enumerate(self.download_queue):
            if queue_item['download_id'] == download_id:
                queue_item_to_remove = i
                queue_item['status'] = 'completed_removed'
                queue_item['removed_from_queue'] = time.time()
                # Move to completed/removed list
                self.completed_downloads_removed.append(queue_item)
                break
                
        if queue_item_to_remove is not None:
            del self.download_queue[queue_item_to_remove]
            
        # Record successful completion in mining pool luck
        self.dampener_system.record_download_outcome(client_id, True)
        
        print(f"📤 Download REMOVED from queue - now eligible for egging")
        print(f"   Queue size before removal: {len(self.download_queue) + 1}")
        print(f"   Queue size after removal: {len(self.download_queue)}")
        
        # STEP 2: NOW start egging (only after removal from queue)
        egg_id = self._commence_egging_after_queue_removal(file_id, client_id)
        
        return egg_id is not None
        
    def _commence_egging_after_queue_removal(self, file_id: str, client_id: str) -> Optional[str]:
        """Commence egging ONLY after file is completely downloaded and removed from queue"""
        
        # Get file contribution info
        if file_id not in self.file_contributions or client_id not in self.file_contributions[file_id]:
            return None
            
        file_contribution = self.file_contributions[file_id][client_id]
        
        # Create completion hash
        completion_data = f"{file_id}_{client_id}_{time.time()}"
        completion_hash = hashlib.sha256(completion_data.encode()).hexdigest()
        
        # Create egg request (egging commences ONLY after queue removal)
        egg_id = f"egg_{file_id}_{client_id}_{int(time.time())}"
        egg_request = EggRequest(
            egg_id=egg_id,
            file_id=file_id,
            file_name=file_contribution.file_name,
            download_type=file_contribution.download_type,
            requester_client_id=client_id,
            file_contribution=file_contribution,
            completion_hash=completion_hash,
            requested_timestamp=time.time(),
            status='pending'
        )
        
        # Add to pending eggs queue
        self.pending_eggs[egg_id] = egg_request
        
        # Save to database
        self._save_egg_request(egg_request)
        
        print(f"🥚 EGGING COMMENCES - Download bar completed & removed from queue!")
        print(f"   File: {file_contribution.file_name}")
        print(f"   Type: {file_contribution.download_type}")
        print(f"   Client: {client_id}")
        print(f"   Total contributed: {file_contribution.get_contribution_display()}")
        print(f"   Completion hash: {completion_hash[:16]}...")
        print(f"   Egg ID: {egg_id}")
        print(f"   ✅ File is NO LONGER in download queue")
        
        # Start processing the egg
        self._process_egg_request(egg_id)
        
        return egg_id
        
    def _process_egg_request(self, egg_id: str):
        """Process egg request with mining pool luck allocation"""
        if egg_id not in self.pending_eggs:
            return
            
        egg_request = self.pending_eggs[egg_id]
        
        # Move to processing
        self.processing_eggs[egg_id] = egg_request
        del self.pending_eggs[egg_id]
        egg_request.status = 'processing'
        
        # Use mining pool luck to determine egg provider (if multiple clients available)
        available_clients = list(self.connected_clients.keys())
        if available_clients:
            # Use luck-based selection from dampener system
            luck_system = self.dampener_system
            provider_weights = {}
            
            for client_id in available_clients:
                luck = luck_system._ensure_client_luck(client_id)
                provider_weights[client_id] = luck.allocation_priority
                
            # Weighted random selection
            total_weight = sum(provider_weights.values())
            if total_weight > 0:
                random_weight = random.uniform(0, total_weight)
                current_weight = 0.0
                
                for client_id, weight in provider_weights.items():
                    current_weight += weight
                    if random_weight <= current_weight:
                        egg_request.assigned_provider = client_id
                        break
                        
        if not egg_request.assigned_provider:
            egg_request.assigned_provider = egg_request.requester_client_id
            
        # Generate egg hash
        egg_data = f"{egg_request.completion_hash}_{egg_request.assigned_provider}_{time.time()}"
        egg_request.egg_hash = hashlib.sha256(egg_data.encode()).hexdigest()
        
        print(f"🎯 Egg processing assigned via mining pool luck:")
        print(f"   Provider: {egg_request.assigned_provider}")
        print(f"   Egg hash: {egg_request.egg_hash[:16]}...")
        
        # Complete egg processing and distribute tokens
        self._complete_egg_and_distribute_tokens(egg_id)
        
    def _complete_egg_and_distribute_tokens(self, egg_id: str):
        """Complete egg processing and distribute appropriate tokens"""
        if egg_id not in self.processing_eggs:
            return
            
        egg_request = self.processing_eggs[egg_id]
        
        # Move to completed
        self.completed_eggs.append(egg_request)
        del self.processing_eggs[egg_id]
        
        egg_request.status = 'completed'
        egg_request.completion_timestamp = time.time()
        
        # Determine token rewards based on download type
        client_id = egg_request.requester_client_id
        download_type = egg_request.download_type
        
        tokens_distributed = {'CROC': 0, 'DINO': 0}
        
        if download_type == 'url':
            # Distribute CROCs for URL downloads
            croc_amount = self.croc_reward_per_url
            tokens_distributed['CROC'] = croc_amount
            self._add_tokens(client_id, croc_amount, 0, 0)
            
            print(f"🐊 CROC tokens distributed for URL download completion:")
            print(f"   Client: {client_id}")
            print(f"   CROCs awarded: {croc_amount}")
            
        elif download_type == 'torrent':
            # Distribute DINOs for torrent downloads
            base_dino_amount = self.dino_reward_per_torrent
            
            # Check if client is seeding (simulate seeding check)
            is_seeding = random.choice([True, False])  # In real implementation, check actual seeding
            
            if is_seeding:
                # Apply seeding multiplier
                dino_amount = int(base_dino_amount * self.seeding_multiplier)
                print(f"🌱 Seeding detected - DINO bonus applied!")
            else:
                dino_amount = base_dino_amount
                
            tokens_distributed['DINO'] = dino_amount
            self._add_tokens(client_id, 0, dino_amount, 0)
            
            print(f"🦕 DINO tokens distributed for torrent completion:")
            print(f"   Client: {client_id}")
            print(f"   DINOs awarded: {dino_amount}")
            print(f"   Seeding bonus: {'✅' if is_seeding else '❌'}")
            
        egg_request.token_distribution = tokens_distributed
        
        # Ping server for token distribution (simulate server ping)
        self._ping_server_for_token_distribution(client_id, tokens_distributed, egg_request.egg_hash)
        
        # Update database
        self._save_egg_request(egg_request)
        
        print(f"✅ Egg completed and tokens distributed!")
        print(f"   Egg ID: {egg_id}")
        print(f"   Final hash: {egg_request.egg_hash[:16]}...")
        print(f"   Processing time: {egg_request.completion_timestamp - egg_request.requested_timestamp:.2f}s")
        
    def _ping_server_for_token_distribution(self, client_id: str, tokens: Dict[str, int], 
                                          verification_hash: str):
        """Ping server to confirm and distribute tokens"""
        try:
            # Simulate server ping for token distribution
            ping_data = {
                'client_id': client_id,
                'tokens': tokens,
                'verification_hash': verification_hash,
                'timestamp': time.time()
            }
            
            # In real implementation, this would be an HTTP request to the server
            print(f"📡 Pinging server for token distribution:")
            print(f"   Client: {client_id}")
            print(f"   Tokens: {tokens}")
            print(f"   Verification: {verification_hash[:16]}...")
            
            # Simulate server response
            server_response = {
                'status': 'confirmed',
                'transaction_id': hashlib.sha256(str(ping_data).encode()).hexdigest()[:16],
                'confirmed_at': time.time()
            }
            
            print(f"✅ Server confirmed token distribution:")
            print(f"   Transaction ID: {server_response['transaction_id']}")
            
        except Exception as e:
            print(f"❌ Server ping failed: {e}")
            
    def _update_client_connection(self, client_id: str, file_name: str, download_type: str):
        """Update client connection for homepage display"""
        self.connected_clients[client_id] = {
            'client_id': client_id,
            'connected_timestamp': time.time(),
            'current_download': file_name,
            'download_type': download_type,
            'total_contribution': self.client_bandwidth_contributions.get(client_id, 0.0),
            'last_activity': time.time(),
            'qualified_for_pobw': True
        }
        
    def get_homepage_client_info(self) -> List[Dict]:
        """Get client info for homepage display with 0.00178% contributions"""
        current_time = time.time()
        active_clients = []
        
        for client_id, client_info in self.connected_clients.items():
            # Client is active if activity within last 30 seconds
            if current_time - client_info['last_activity'] <= 30:
                # Get mining pool luck info
                luck = self.dampener_system._ensure_client_luck(client_id)
                
                # Get token balance
                token_balance = self._get_token_balance(client_id)
                
                client_display = {
                    'client_id': client_id,
                    'total_contribution': self._format_bandwidth(client_info['total_contribution']),
                    'current_download': client_info.get('current_download', 'None'),
                    'download_type': client_info.get('download_type', ''),
                    'mining_luck': f"{luck.current_luck_factor:.1f}%",
                    'allocation_priority': f"{luck.allocation_priority:.2f}x",
                    'croc_balance': token_balance.croc_balance,
                    'dino_balance': token_balance.dino_balance,
                    'connected_duration': self._format_duration(current_time - client_info['connected_timestamp'])
                }
                active_clients.append(client_display)
                
        return active_clients
        
    def _format_bandwidth(self, kb: float) -> str:
        """Format bandwidth amount in appropriate scale"""
        if kb < 1024:
            return f"{kb:.1f} KB"
        elif kb < 1024 * 1024:
            return f"{kb/1024:.1f} MB"
        elif kb < 1024 * 1024 * 1024:
            return f"{kb/(1024*1024):.1f} GB"
        else:
            return f"{kb/(1024*1024*1024):.1f} TB"
            
    def _format_duration(self, seconds: float) -> str:
        """Format duration in human readable format"""
        if seconds < 60:
            return f"{seconds:.0f}s"
        elif seconds < 3600:
            return f"{seconds/60:.0f}m"
        else:
            return f"{seconds/3600:.1f}h"
            
    def _add_tokens(self, client_id: str, crocs: int, dinos: int, gat: float):
        """Add tokens to client balance"""
        if client_id not in self.token_balances:
            self.token_balances[client_id] = TokenBalance(
                client_id=client_id,
                croc_balance=0,
                dino_balance=0,
                gat_balance=0.0,
                last_updated=time.time()
            )
            
        balance = self.token_balances[client_id]
        balance.croc_balance += crocs
        balance.dino_balance += dinos
        balance.gat_balance += gat
        balance.last_updated = time.time()
        
        # Save to database
        self._save_token_balance(balance)
        
    def _get_token_balance(self, client_id: str) -> TokenBalance:
        """Get client token balance"""
        if client_id not in self.token_balances:
            self.token_balances[client_id] = TokenBalance(
                client_id=client_id,
                croc_balance=0,
                dino_balance=0,
                gat_balance=0.0,
                last_updated=time.time()
            )
        return self.token_balances[client_id]
        
    def _save_file_contribution(self, contribution: FileContribution):
        """Save file contribution to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO file_contributions 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                contribution.file_id, contribution.client_id, contribution.file_name,
                contribution.file_size_mb, contribution.total_contributed_kb,
                contribution.contribution_percentage, contribution.started_timestamp,
                contribution.last_contribution_timestamp, contribution.download_type
            ))
            conn.commit()
            
    def _save_egg_request(self, egg_request: EggRequest):
        """Save egg request to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO egg_requests 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                egg_request.egg_id, egg_request.file_id, egg_request.file_name,
                egg_request.download_type, egg_request.requester_client_id,
                egg_request.completion_hash, egg_request.requested_timestamp,
                egg_request.status, egg_request.assigned_provider,
                egg_request.egg_hash, egg_request.completion_timestamp
            ))
            conn.commit()
            
    def _save_token_balance(self, balance: TokenBalance):
        """Save token balance to database"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO token_balances 
                VALUES (?, ?, ?, ?, ?)
            ''', (
                balance.client_id, balance.croc_balance, balance.dino_balance,
                balance.gat_balance, balance.last_updated
            ))
            conn.commit()
            
    def show_current_queue_status(self):
        """Display current download queue status"""
        print(f"\n📋 CURRENT DOWNLOAD QUEUE STATUS:")
        print(f"   Files in queue: {len(self.download_queue)}")
        print(f"   Files completed & removed: {len(self.completed_downloads_removed)}")
        
        if self.download_queue:
            print(f"\n   📥 ACTIVE DOWNLOADS IN QUEUE:")
            for item in self.download_queue:
                print(f"      • {item['file_name']} ({item['client_id']}) - {item['progress_percentage']:.1f}%")
        
        if self.completed_downloads_removed:
            print(f"\n   ✅ COMPLETED & REMOVED FROM QUEUE:")
            for item in self.completed_downloads_removed[-3:]:  # Show last 3
                print(f"      • {item['file_name']} ({item['client_id']}) - REMOVED")
                
    def get_system_status(self) -> Dict:
        """Get complete system status"""
        return {
            'files_in_queue': len(self.download_queue),
            'files_completed_removed': len(self.completed_downloads_removed),
            'active_downloads': len(self.active_downloads),
            'pending_eggs': len(self.pending_eggs),
            'processing_eggs': len(self.processing_eggs),
            'completed_eggs': len(self.completed_eggs),
            'connected_clients': len(self.connected_clients),
            'total_crocs_distributed': sum(b.croc_balance for b in self.token_balances.values()),
            'total_dinos_distributed': sum(b.dino_balance for b in self.token_balances.values()),
            'total_bandwidth_contributed': sum(self.client_bandwidth_contributions.values()),
            'contribution_rate': self.contribution_rate,
            'dampener_system': self.dampener_system.get_dampener_status()
        }

# Demo and testing functions
def simulate_complete_flow():
    """Simulate complete flow from download to token distribution"""
    print("🚀 SIMULATING COMPLETE POBW EGGING FLOW\n")
    
    # Initialize system
    system = IntegratedEggingSystem()
    
    # Simulate clients starting downloads
    clients_and_files = [
        ("GAT-USER-0001", "video1.mp4", 250.0, "url"),
        ("GAT-USER-0002", "movie.torrent", 1500.0, "torrent"),
        ("GAT-USER-0003", "series_ep1.mp4", 400.0, "url"),
        ("GAT-USER-0004", "album.torrent", 800.0, "torrent")
    ]
    
    download_ids = []
    for client_id, file_name, size_mb, d_type in clients_and_files:
        file_id = f"file_{client_id}_{int(time.time())}"
        download_id = system.start_download_contribution(
            client_id, file_id, file_name, size_mb, d_type
        )
        download_ids.append((download_id, file_id, client_id))
        
        # Simulate some bandwidth contribution
        for _ in range(3):
            system.record_bandwidth_contribution(client_id, file_id, random.uniform(100, 500))
            time.sleep(0.2)
            
    # Show initial queue status
    system.show_current_queue_status()
    
    print(f"\n📊 Homepage Active Clients:")
    for client_info in system.get_homepage_client_info():
        print(f"   {client_info['client_id']}: {client_info['total_contribution']} "
              f"(luck: {client_info['mining_luck']}, tokens: {client_info['croc_balance']} CROCs, "
              f"{client_info['dino_balance']} DINOs)")
    
    # Simulate download progress and completion with proper egging flow
    print(f"\n📊 SIMULATING DOWNLOAD PROGRESS BARS...")
    
    for download_id, file_id, client_id in download_ids:
        print(f"\n📥 Progressing download: {download_id}")
        
        # Simulate progress bar going from 0% to 100%
        for progress in [10, 25, 50, 75, 90, 95, 99, 100]:
            print(f"   Progress: {progress}% {'⬜' * (progress//10)}{'⬛' * (10-progress//10)}")
            
            # Record bandwidth contribution during progress
            system.record_bandwidth_contribution(client_id, file_id, random.uniform(50, 200))
            
            # Update progress (egging only triggers at 100%)
            completion_result = system.update_download_progress(download_id, progress)
            
            if progress < 100:
                time.sleep(0.1)  # Brief pause between progress updates
            else:
                print(f"\n🎯 DOWNLOAD BAR COMPLETED (100%) - File removed from queue")
                print(f"🥚 EGGING COMMENCES for {client_id}")
                
                # Show queue status after removal
                system.show_current_queue_status()
                time.sleep(0.5)  # Pause to show egging start
    
    # Show final system status
    status = system.get_system_status()
    print(f"\n📊 FINAL SYSTEM STATUS:")
    print(f"   Completed eggs: {status['completed_eggs']}")
    print(f"   Total CROCs distributed: {status['total_crocs_distributed']}")
    print(f"   Total DINOs distributed: {status['total_dinos_distributed']}")
    print(f"   Total bandwidth contributed: {system._format_bandwidth(status['total_bandwidth_contributed'])}")
    
    return system

if __name__ == "__main__":
    # Run the complete flow simulation
    system = simulate_complete_flow()