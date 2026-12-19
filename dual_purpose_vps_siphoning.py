#!/usr/bin/env python3
"""
Dual-Purpose VPS Power Siphoning System
11.33% of siphoned bandwidth/power goes to VPS operations
Remainder powers P2P distribution with hash-backed contribution tracking
"""

import json
import time
import hashlib
import uuid
import os
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
import logging
from gatorrent_common import STATE_HOME

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class SiphonContribution:
    """Records a siphon contribution with hash verification"""
    contribution_id: str
    client_key: str
    timestamp: float
    bandwidth_mb: float
    vps_allocation: float  # 11.33% allocation
    p2p_allocation: float  # 88.67% allocation
    siphon_type: str  # 'download', 'upload', 'seeding'
    source_url: Optional[str]
    contribution_hash: str
    hash_chain: List[str]
    
    def __post_init__(self):
        if not self.hash_chain:
            self.hash_chain = [self.contribution_hash]

@dataclass
class VPSPowerAllocation:
    """Tracks VPS power allocation from siphoned resources"""
    allocation_id: str
    total_bandwidth_mb: float
    vps_power_mw: float  # Power allocated to VPS in milliwatts
    p2p_power_mw: float  # Power allocated to P2P distribution
    timestamp: float
    active_contributors: int
    allocation_hash: str
    verification_chain: List[str]

@dataclass
class LiveContribution:
    """Tracks live contributions with real-time hash verification"""
    contribution_id: str
    client_key: str
    start_time: float
    current_bandwidth_mbps: float
    total_contributed_mb: float
    vps_contribution_mb: float
    p2p_contribution_mb: float
    live_hash: str
    last_update: float

class DualPurposeVPSSiphoning:
    """Manages dual-purpose siphoning with VPS allocation and hash tracking"""
    
    def __init__(self, storage_path: str = None):
        # Single state home (was os.getcwd() -- forked state by launch dir).
        self.storage_path = storage_path or str(STATE_HOME / "vps_siphoning_data")
        os.makedirs(self.storage_path, exist_ok=True)
        
        # Configuration
        self.vps_allocation_percentage = 11.33
        self.p2p_allocation_percentage = 88.67
        
        # Storage files
        self.contributions_file = os.path.join(self.storage_path, "siphon_contributions.json")
        self.vps_allocations_file = os.path.join(self.storage_path, "vps_power_allocations.json")
        self.live_contributions_file = os.path.join(self.storage_path, "live_contributions.json")
        
        # Load existing data
        self.contributions: List[SiphonContribution] = self._load_contributions()
        self.vps_allocations: List[VPSPowerAllocation] = self._load_vps_allocations()
        self.live_contributions: Dict[str, LiveContribution] = self._load_live_contributions()
        
        # Statistics tracking
        self.total_vps_power_mw = 0.0
        self.total_p2p_power_mw = 0.0
        self.session_start_time = time.time()
        
        logger.info(f"Dual-Purpose VPS Siphoning initialized: {len(self.contributions)} contributions, {len(self.live_contributions)} active")
    
    def start_live_contribution(self, client_key: str, siphon_type: str, 
                               source_url: Optional[str] = None) -> str:
        """Start tracking a live siphon contribution"""
        contribution_id = str(uuid.uuid4())
        timestamp = time.time()
        
        # Generate initial live hash
        live_data = f"{contribution_id}:{client_key}:{siphon_type}:{timestamp}"
        live_hash = hashlib.sha256(live_data.encode()).hexdigest()
        
        live_contribution = LiveContribution(
            contribution_id=contribution_id,
            client_key=client_key,
            start_time=timestamp,
            current_bandwidth_mbps=0.0,
            total_contributed_mb=0.0,
            vps_contribution_mb=0.0,
            p2p_contribution_mb=0.0,
            live_hash=live_hash,
            last_update=timestamp
        )
        
        self.live_contributions[contribution_id] = live_contribution
        self._save_live_contributions()
        
        logger.info(f"Started live contribution: {contribution_id} for {client_key} ({siphon_type})")
        return contribution_id
    
    def update_live_contribution(self, contribution_id: str, bandwidth_mbps: float, 
                                data_mb: float) -> bool:
        """Update live contribution with current bandwidth and data"""
        if contribution_id not in self.live_contributions:
            return False
        
        live_contrib = self.live_contributions[contribution_id]
        current_time = time.time()
        
        # Update contribution data
        live_contrib.current_bandwidth_mbps = bandwidth_mbps
        live_contrib.total_contributed_mb += data_mb
        
        # Calculate VPS and P2P allocations
        vps_allocation = data_mb * (self.vps_allocation_percentage / 100.0)
        p2p_allocation = data_mb * (self.p2p_allocation_percentage / 100.0)
        
        live_contrib.vps_contribution_mb += vps_allocation
        live_contrib.p2p_contribution_mb += p2p_allocation
        live_contrib.last_update = current_time
        
        # Update live hash with new data
        hash_update_data = f"{live_contrib.live_hash}:{bandwidth_mbps}:{data_mb}:{current_time}"
        live_contrib.live_hash = hashlib.sha256(hash_update_data.encode()).hexdigest()
        
        self._save_live_contributions()
        
        # Update power allocations
        self._update_power_allocations(vps_allocation, p2p_allocation)
        
        return True
    
    def finalize_contribution(self, contribution_id: str, source_url: Optional[str] = None) -> Optional[SiphonContribution]:
        """Finalize a live contribution and create permanent record"""
        if contribution_id not in self.live_contributions:
            return None
        
        live_contrib = self.live_contributions[contribution_id]
        completion_time = time.time()
        
        # Generate final contribution hash
        contribution_data = (
            f"{contribution_id}:{live_contrib.client_key}:{live_contrib.total_contributed_mb}:"
            f"{live_contrib.vps_contribution_mb}:{live_contrib.p2p_contribution_mb}:{completion_time}"
        )
        contribution_hash = hashlib.sha256(contribution_data.encode()).hexdigest()
        
        # Create finalized contribution record
        siphon_contribution = SiphonContribution(
            contribution_id=contribution_id,
            client_key=live_contrib.client_key,
            timestamp=completion_time,
            bandwidth_mb=live_contrib.total_contributed_mb,
            vps_allocation=live_contrib.vps_contribution_mb,
            p2p_allocation=live_contrib.p2p_contribution_mb,
            siphon_type="live_siphon",
            source_url=source_url,
            contribution_hash=contribution_hash,
            hash_chain=[live_contrib.live_hash, contribution_hash]
        )
        
        # Add to permanent contributions
        self.contributions.append(siphon_contribution)
        
        # Remove from live contributions
        del self.live_contributions[contribution_id]
        
        # Save updates
        self._save_contributions()
        self._save_live_contributions()
        
        logger.info(f"Finalized contribution {contribution_id}: {live_contrib.total_contributed_mb:.2f}MB "
                   f"(VPS: {live_contrib.vps_contribution_mb:.2f}MB, P2P: {live_contrib.p2p_contribution_mb:.2f}MB)")
        
        return siphon_contribution
    
    def record_bandwidth_contribution(self, client_key: str, bandwidth_mb: float, 
                                    siphon_type: str, source_url: Optional[str] = None) -> SiphonContribution:
        """Record a direct bandwidth contribution (for completed downloads)"""
        contribution_id = str(uuid.uuid4())
        timestamp = time.time()
        
        # Calculate allocations
        vps_allocation = bandwidth_mb * (self.vps_allocation_percentage / 100.0)
        p2p_allocation = bandwidth_mb * (self.p2p_allocation_percentage / 100.0)
        
        # Generate contribution hash
        contribution_data = f"{contribution_id}:{client_key}:{bandwidth_mb}:{vps_allocation}:{p2p_allocation}:{timestamp}"
        contribution_hash = hashlib.sha256(contribution_data.encode()).hexdigest()
        
        # Create contribution record
        contribution = SiphonContribution(
            contribution_id=contribution_id,
            client_key=client_key,
            timestamp=timestamp,
            bandwidth_mb=bandwidth_mb,
            vps_allocation=vps_allocation,
            p2p_allocation=p2p_allocation,
            siphon_type=siphon_type,
            source_url=source_url,
            contribution_hash=contribution_hash,
            hash_chain=[contribution_hash]
        )
        
        self.contributions.append(contribution)
        del self.contributions[:-1000]  # bounded history: newest 1000 kept
        self._save_contributions()
        
        # Update power allocations
        self._update_power_allocations(vps_allocation, p2p_allocation)
        
        logger.info(f"Recorded {siphon_type} contribution: {bandwidth_mb:.2f}MB "
                   f"(VPS: {vps_allocation:.2f}MB, P2P: {p2p_allocation:.2f}MB)")
        
        return contribution
    
    def _update_power_allocations(self, vps_mb: float, p2p_mb: float):
        """Update total power allocations based on bandwidth"""
        # Convert MB to estimated power consumption (rough approximation)
        # Assume 1MB of bandwidth processing = ~0.1 mW of power
        vps_power_increase = vps_mb * 0.1
        p2p_power_increase = p2p_mb * 0.1
        
        self.total_vps_power_mw += vps_power_increase
        self.total_p2p_power_mw += p2p_power_increase
        
        # Create power allocation record every 100MW of allocation
        total_power = self.total_vps_power_mw + self.total_p2p_power_mw
        if total_power >= len(self.vps_allocations) * 100:
            self._create_power_allocation_record()
    
    def _create_power_allocation_record(self):
        """Create a power allocation record for tracking purposes"""
        allocation_id = str(uuid.uuid4())
        timestamp = time.time()
        
        # Calculate total bandwidth from all contributions
        total_bandwidth = sum(c.bandwidth_mb for c in self.contributions) + \
                         sum(lc.total_contributed_mb for lc in self.live_contributions.values())
        
        active_contributors = len(set(c.client_key for c in self.contributions[-100:])) + \
                            len(self.live_contributions)
        
        # Generate allocation hash
        allocation_data = f"{allocation_id}:{total_bandwidth}:{self.total_vps_power_mw}:{self.total_p2p_power_mw}:{timestamp}"
        allocation_hash = hashlib.sha256(allocation_data.encode()).hexdigest()
        
        # Create verification chain from recent contribution hashes
        recent_hashes = [c.contribution_hash for c in self.contributions[-10:]]
        recent_hashes.append(allocation_hash)
        
        allocation = VPSPowerAllocation(
            allocation_id=allocation_id,
            total_bandwidth_mb=total_bandwidth,
            vps_power_mw=self.total_vps_power_mw,
            p2p_power_mw=self.total_p2p_power_mw,
            timestamp=timestamp,
            active_contributors=active_contributors,
            allocation_hash=allocation_hash,
            verification_chain=recent_hashes
        )
        
        self.vps_allocations.append(allocation)
        del self.vps_allocations[:-1000]  # bounded history: newest 1000 kept
        self._save_vps_allocations()
        
        logger.info(f"Created power allocation record: {self.total_vps_power_mw:.1f}mW VPS, {self.total_p2p_power_mw:.1f}mW P2P")
    
    def get_client_contribution_stats(self, client_key: str) -> Dict:
        """Get comprehensive contribution statistics for a client"""
        # Historical contributions
        client_contributions = [c for c in self.contributions if c.client_key == client_key]
        
        total_bandwidth = sum(c.bandwidth_mb for c in client_contributions)
        total_vps_contribution = sum(c.vps_allocation for c in client_contributions)
        total_p2p_contribution = sum(c.p2p_allocation for c in client_contributions)
        
        # Live contributions
        live_contribution = None
        for contrib in self.live_contributions.values():
            if contrib.client_key == client_key:
                live_contribution = contrib
                break
        
        return {
            "client_key": client_key,
            "total_contributions": len(client_contributions),
            "total_bandwidth_mb": total_bandwidth,
            "vps_contribution_mb": total_vps_contribution,
            "p2p_contribution_mb": total_p2p_contribution,
            "vps_allocation_percentage": self.vps_allocation_percentage,
            "live_contribution": {
                "active": live_contribution is not None,
                "current_bandwidth_mbps": live_contribution.current_bandwidth_mbps if live_contribution else 0.0,
                "session_contributed_mb": live_contribution.total_contributed_mb if live_contribution else 0.0
            },
            "contribution_efficiency": (total_vps_contribution + total_p2p_contribution) / max(1, total_bandwidth),
            "last_contribution": max([c.timestamp for c in client_contributions]) if client_contributions else None
        }
    
    def get_system_stats(self) -> Dict:
        """Get comprehensive system statistics"""
        current_time = time.time()
        
        # Calculate totals
        total_contributions = len(self.contributions)
        total_bandwidth = sum(c.bandwidth_mb for c in self.contributions)
        total_vps_allocation = sum(c.vps_allocation for c in self.contributions)
        total_p2p_allocation = sum(c.p2p_allocation for c in self.contributions)
        
        # Active live contributions
        active_contributors = len(self.live_contributions)
        live_bandwidth = sum(lc.current_bandwidth_mbps for lc in self.live_contributions.values())
        
        # Unique contributors
        unique_contributors = len(set(c.client_key for c in self.contributions))
        
        return {
            "total_contributions": total_contributions,
            "unique_contributors": unique_contributors,
            "active_live_contributors": active_contributors,
            "total_bandwidth_mb": total_bandwidth,
            "vps_allocation_mb": total_vps_allocation,
            "p2p_allocation_mb": total_p2p_allocation,
            "vps_allocation_percentage": self.vps_allocation_percentage,
            "p2p_allocation_percentage": self.p2p_allocation_percentage,
            "total_vps_power_mw": self.total_vps_power_mw,
            "total_p2p_power_mw": self.total_p2p_power_mw,
            "current_live_bandwidth_mbps": live_bandwidth,
            "session_uptime_hours": (current_time - self.session_start_time) / 3600.0,
            "power_allocation_records": len(self.vps_allocations),
            "hash_verification_enabled": True
        }
    
    def verify_contribution_chain(self, contribution_id: str) -> Dict:
        """Verify the hash chain for a specific contribution"""
        # Find contribution
        contribution = None
        for c in self.contributions:
            if c.contribution_id == contribution_id:
                contribution = c
                break
        
        if not contribution:
            return {"valid": False, "error": "Contribution not found"}
        
        # Verify hash chain
        verification_results = []
        for i, hash_value in enumerate(contribution.hash_chain):
            if i == 0:
                # Verify initial hash
                expected_data = f"{contribution.contribution_id}:{contribution.client_key}:{contribution.timestamp}"
                expected_hash = hashlib.sha256(expected_data.encode()).hexdigest()
                is_valid = hash_value.startswith(expected_hash[:16])  # Partial match for verification
                verification_results.append({"step": i, "valid": is_valid, "hash": hash_value[:16]})
            else:
                # Verify chain continuity
                prev_hash = contribution.hash_chain[i-1]
                chain_data = f"{prev_hash}:{contribution.bandwidth_mb}:{contribution.timestamp}"
                expected_hash = hashlib.sha256(chain_data.encode()).hexdigest()
                is_valid = hash_value.startswith(expected_hash[:16])
                verification_results.append({"step": i, "valid": is_valid, "hash": hash_value[:16]})
        
        all_valid = all(result["valid"] for result in verification_results)
        
        return {
            "contribution_id": contribution_id,
            "valid": all_valid,
            "verification_steps": verification_results,
            "hash_chain_length": len(contribution.hash_chain),
            "final_hash": contribution.contribution_hash[:16]
        }
    
    # Storage methods
    def _load_contributions(self) -> List[SiphonContribution]:
        try:
            if os.path.exists(self.contributions_file):
                with open(self.contributions_file, 'r') as f:
                    data = json.load(f)
                    return [SiphonContribution(**item) for item in data]
        except Exception as e:
            logger.error(f"Error loading contributions: {e}")
        return []
    
    def _save_contributions(self):
        try:
            data = [asdict(c) for c in self.contributions]
            with open(self.contributions_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving contributions: {e}")
    
    def _load_vps_allocations(self) -> List[VPSPowerAllocation]:
        try:
            if os.path.exists(self.vps_allocations_file):
                with open(self.vps_allocations_file, 'r') as f:
                    data = json.load(f)
                    return [VPSPowerAllocation(**item) for item in data]
        except Exception as e:
            logger.error(f"Error loading VPS allocations: {e}")
        return []
    
    def _save_vps_allocations(self):
        try:
            data = [asdict(a) for a in self.vps_allocations]
            with open(self.vps_allocations_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving VPS allocations: {e}")
    
    def _load_live_contributions(self) -> Dict[str, LiveContribution]:
        try:
            if os.path.exists(self.live_contributions_file):
                with open(self.live_contributions_file, 'r') as f:
                    data = json.load(f)
                    return {k: LiveContribution(**v) for k, v in data.items()}
        except Exception as e:
            logger.error(f"Error loading live contributions: {e}")
        return {}
    
    def _save_live_contributions(self):
        try:
            data = {k: asdict(v) for k, v in self.live_contributions.items()}
            with open(self.live_contributions_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving live contributions: {e}")


def test_dual_purpose_siphoning():
    """Test the dual-purpose VPS siphoning system"""
    print("🧪 Testing Dual-Purpose VPS Siphoning System...")
    
    siphoning = DualPurposeVPSSiphoning()
    
    # Test client keys (would come from client key tracker)
    client_key_1 = "client_001"
    client_key_2 = "client_002"
    
    # Test live contributions
    contrib_1 = siphoning.start_live_contribution(client_key_1, "download", "https://example.com/file.torrent")
    contrib_2 = siphoning.start_live_contribution(client_key_2, "upload", "magnet:?xt=urn:btih:test")
    
    # Simulate bandwidth updates
    for i in range(5):
        siphoning.update_live_contribution(contrib_1, 15.5, 10.0)  # 15.5 Mbps, 10MB transferred
        siphoning.update_live_contribution(contrib_2, 8.2, 5.0)   # 8.2 Mbps, 5MB transferred
        time.sleep(0.1)
    
    # Finalize contributions
    final_1 = siphoning.finalize_contribution(contrib_1, "https://example.com/file.torrent")
    final_2 = siphoning.finalize_contribution(contrib_2, "magnet:?xt=urn:btih:test")
    
    print(f"Finalized contribution 1: {final_1.bandwidth_mb:.2f}MB total, {final_1.vps_allocation:.2f}MB to VPS")
    print(f"Finalized contribution 2: {final_2.bandwidth_mb:.2f}MB total, {final_2.vps_allocation:.2f}MB to VPS")
    
    # Test direct contribution
    direct_contrib = siphoning.record_bandwidth_contribution(client_key_1, 200.0, "seeding", "completed_torrent")
    print(f"Direct contribution: {direct_contrib.bandwidth_mb:.2f}MB total, {direct_contrib.vps_allocation:.2f}MB to VPS")
    
    # Get client stats
    stats_1 = siphoning.get_client_contribution_stats(client_key_1)
    print(f"Client 1 stats: {stats_1}")
    
    # Get system stats
    system_stats = siphoning.get_system_stats()
    print(f"System stats: {system_stats}")
    
    # Verify contribution chain
    verification = siphoning.verify_contribution_chain(final_1.contribution_id)
    print(f"Contribution verification: {verification}")


if __name__ == "__main__":
    test_dual_purpose_siphoning()