#!/usr/bin/env python3
"""
Website-Client Linking System
Allows clients to link desktop app with website account for egg collection
Provides QR codes, linking codes, and real-time synchronization
"""

import json
import time
import hashlib
import uuid
import os
import qrcode
from io import BytesIO
import base64
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
import logging
from gatorrent_common import STATE_HOME

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class LinkingSession:
    """Represents an active linking session between website and client"""
    session_id: str
    client_key_id: str
    website_session_id: str
    linking_code: str
    qr_code_data: str
    created_at: float
    expires_at: float
    status: str  # 'pending', 'active', 'expired', 'revoked'
    last_sync: float
    sync_hash: str

@dataclass
class EggCollectionRecord:
    """Records egg collection from website interface"""
    collection_id: str
    client_key_id: str
    website_session_id: str
    eggs_collected: Dict[str, int]  # {'crocs': 5, 'dinos': 3}
    collection_timestamp: float
    collection_hash: str
    distribution_source: str  # Which download/completion generated these eggs

@dataclass
class ClientLinkStatus:
    """Current linking status for a client"""
    client_key_id: str
    is_linked: bool
    website_session_id: Optional[str]
    link_established_at: Optional[float]
    pending_collections: Dict[str, int]
    total_collected: Dict[str, int]
    last_activity: float
    link_health: str  # 'healthy', 'stale', 'disconnected'

class WebsiteClientLinking:
    """Manages linking between desktop clients and website accounts"""
    
    def __init__(self, client_key_tracker=None, storage_path: str = None):
        self.client_key_tracker = client_key_tracker
        # Single state home (was os.getcwd() -- forked state by launch dir).
        self.storage_path = storage_path or str(STATE_HOME / "website_linking_data")
        os.makedirs(self.storage_path, exist_ok=True)
        
        # Storage files
        self.linking_sessions_file = os.path.join(self.storage_path, "linking_sessions.json")
        self.collection_records_file = os.path.join(self.storage_path, "egg_collections.json")
        self.client_statuses_file = os.path.join(self.storage_path, "client_link_status.json")
        
        # Load existing data
        self.linking_sessions: Dict[str, LinkingSession] = self._load_linking_sessions()
        self.collection_records: List[EggCollectionRecord] = self._load_collection_records()
        self.client_statuses: Dict[str, ClientLinkStatus] = self._load_client_statuses()
        
        # Configuration
        self.link_expiry_hours = 24  # Links expire after 24 hours of inactivity
        self.code_expiry_minutes = 15  # Linking codes expire after 15 minutes
        
        logger.info(f"Website-Client Linking initialized: {len(self.linking_sessions)} active sessions, {len(self.client_statuses)} linked clients")
    
    def create_linking_session(self, client_key_id: str) -> Dict:
        """Create a new linking session with QR code for website connection"""
        if not self.client_key_tracker or client_key_id not in self.client_key_tracker.client_keys:
            return {"success": False, "error": "Invalid client key"}
        
        session_id = str(uuid.uuid4())
        current_time = time.time()
        
        # Generate linking code (8-digit alphanumeric)
        import random
        import string
        linking_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        
        # Create QR code data
        qr_data = {
            "type": "gatorrent_link",
            "session_id": session_id,
            "client_key": client_key_id,
            "linking_code": linking_code,
            "expires": current_time + (self.code_expiry_minutes * 60)
        }
        
        # Generate QR code image
        qr_code_data = self._generate_qr_code(json.dumps(qr_data))
        
        # Generate sync hash
        sync_data = f"{session_id}:{client_key_id}:{linking_code}:{current_time}"
        sync_hash = hashlib.sha256(sync_data.encode()).hexdigest()
        
        # Create linking session
        linking_session = LinkingSession(
            session_id=session_id,
            client_key_id=client_key_id,
            website_session_id="",  # Will be filled when website connects
            linking_code=linking_code,
            qr_code_data=qr_code_data,
            created_at=current_time,
            expires_at=current_time + (self.code_expiry_minutes * 60),
            status="pending",
            last_sync=current_time,
            sync_hash=sync_hash
        )
        
        self.linking_sessions[session_id] = linking_session
        self._save_linking_sessions()
        
        logger.info(f"Created linking session {session_id} for client {client_key_id} with code {linking_code}")
        
        return {
            "success": True,
            "session_id": session_id,
            "linking_code": linking_code,
            "qr_code_data": qr_code_data,
            "expires_in_minutes": self.code_expiry_minutes,
            "instructions": f"Visit gatorrent.com/link and enter code {linking_code} or scan QR code"
        }
    
    def complete_website_link(self, linking_code: str, website_session_id: str) -> Dict:
        """Complete the linking process from website side"""
        current_time = time.time()
        
        # Find linking session by code
        target_session = None
        for session in self.linking_sessions.values():
            if session.linking_code == linking_code and session.status == "pending":
                target_session = session
                break
        
        if not target_session:
            return {"success": False, "error": "Invalid or expired linking code"}
        
        # Check if code has expired
        if current_time > target_session.expires_at:
            target_session.status = "expired"
            self._save_linking_sessions()
            return {"success": False, "error": "Linking code has expired"}
        
        # Complete the link
        target_session.website_session_id = website_session_id
        target_session.status = "active"
        target_session.last_sync = current_time
        
        # Update client key tracker
        if self.client_key_tracker:
            self.client_key_tracker.link_website_session(target_session.client_key_id, website_session_id)
        
        # Create or update client status
        client_status = ClientLinkStatus(
            client_key_id=target_session.client_key_id,
            is_linked=True,
            website_session_id=website_session_id,
            link_established_at=current_time,
            pending_collections={"crocs": 0, "dinos": 0},
            total_collected={"crocs": 0, "dinos": 0},
            last_activity=current_time,
            link_health="healthy"
        )
        
        self.client_statuses[target_session.client_key_id] = client_status
        
        self._save_linking_sessions()
        self._save_client_statuses()
        
        # Get client balance for initial sync
        balance = {}
        if self.client_key_tracker:
            balance = self.client_key_tracker.get_client_egg_balance(target_session.client_key_id)
        
        logger.info(f"Completed website link for client {target_session.client_key_id} with session {website_session_id}")
        
        return {
            "success": True,
            "client_key_id": target_session.client_key_id,
            "session_id": target_session.session_id,
            "client_balance": balance,
            "link_established": True
        }
    
    def sync_pending_eggs(self, client_key_id: str) -> Dict:
        """Sync pending eggs from download completions to website account"""
        if client_key_id not in self.client_statuses:
            return {"success": False, "error": "Client not linked"}
        
        client_status = self.client_statuses[client_key_id]
        if not client_status.is_linked:
            return {"success": False, "error": "Client not linked to website"}
        
        current_time = time.time()
        
        # Get pending eggs from client key tracker
        pending_eggs = {"crocs": 0, "dinos": 0}
        if self.client_key_tracker:
            balance = self.client_key_tracker.get_client_egg_balance(client_key_id)
            pending_eggs["crocs"] = balance.get("pending_crocs", 0)
            pending_eggs["dinos"] = balance.get("pending_dinos", 0)
        
        # Update client status with new pending amounts
        client_status.pending_collections["crocs"] = pending_eggs["crocs"]
        client_status.pending_collections["dinos"] = pending_eggs["dinos"]
        client_status.last_activity = current_time
        client_status.link_health = "healthy"
        
        self._save_client_statuses()
        
        return {
            "success": True,
            "client_key_id": client_key_id,
            "pending_eggs": pending_eggs,
            "total_pending": pending_eggs["crocs"] + pending_eggs["dinos"],
            "last_sync": current_time
        }
    
    def collect_eggs_from_website(self, website_session_id: str, egg_types: Dict[str, int]) -> Dict:
        """Process egg collection initiated from website interface"""
        # Find client by website session
        client_key_id = None
        for status in self.client_statuses.values():
            if status.website_session_id == website_session_id and status.is_linked:
                client_key_id = status.client_key_id
                break
        
        if not client_key_id:
            return {"success": False, "error": "No linked client found for this session"}
        
        client_status = self.client_statuses[client_key_id]
        current_time = time.time()
        
        # Validate requested collection against pending amounts
        collection_request = {"crocs": egg_types.get("crocs", 0), "dinos": egg_types.get("dinos", 0)}
        
        # Check if client has enough pending eggs
        if (collection_request["crocs"] > client_status.pending_collections["crocs"] or 
            collection_request["dinos"] > client_status.pending_collections["dinos"]):
            return {"success": False, "error": "Insufficient pending eggs for collection"}
        
        # Create collection record
        collection_id = str(uuid.uuid4())
        collection_hash = hashlib.sha256(f"{collection_id}:{client_key_id}:{json.dumps(collection_request)}:{current_time}".encode()).hexdigest()
        
        collection_record = EggCollectionRecord(
            collection_id=collection_id,
            client_key_id=client_key_id,
            website_session_id=website_session_id,
            eggs_collected=collection_request,
            collection_timestamp=current_time,
            collection_hash=collection_hash,
            distribution_source="download_completion"
        )
        
        self.collection_records.append(collection_record)
        del self.collection_records[:-1000]  # bounded history: newest 1000 kept
        
        # Update client status
        client_status.pending_collections["crocs"] -= collection_request["crocs"]
        client_status.pending_collections["dinos"] -= collection_request["dinos"]
        client_status.total_collected["crocs"] += collection_request["crocs"]
        client_status.total_collected["dinos"] += collection_request["dinos"]
        client_status.last_activity = current_time
        
        self._save_collection_records()
        self._save_client_statuses()
        
        logger.info(f"Processed egg collection for client {client_key_id}: {collection_request['crocs']} CROCs, {collection_request['dinos']} DINOs")
        
        return {
            "success": True,
            "collection_id": collection_id,
            "eggs_collected": collection_request,
            "remaining_pending": client_status.pending_collections,
            "total_collected": client_status.total_collected,
            "collection_hash": collection_hash[:16]
        }
    
    def get_client_link_info(self, client_key_id: str) -> Dict:
        """Get comprehensive linking information for a client"""
        if client_key_id not in self.client_statuses:
            return {"linked": False, "client_key_id": client_key_id}
        
        client_status = self.client_statuses[client_key_id]
        current_time = time.time()
        
        # Check link health
        if client_status.last_activity < current_time - (self.link_expiry_hours * 3600):
            client_status.link_health = "stale"
        if client_status.last_activity < current_time - (self.link_expiry_hours * 2 * 3600):
            client_status.link_health = "disconnected"
            client_status.is_linked = False
        
        # Get recent collections
        recent_collections = [
            {
                "collection_id": record.collection_id,
                "eggs_collected": record.eggs_collected,
                "timestamp": record.collection_timestamp,
                "hash": record.collection_hash[:16]
            }
            for record in self.collection_records[-10:]
            if record.client_key_id == client_key_id
        ]
        
        return {
            "client_key_id": client_key_id,
            "linked": client_status.is_linked,
            "website_session_id": client_status.website_session_id,
            "link_health": client_status.link_health,
            "link_established_at": client_status.link_established_at,
            "last_activity": client_status.last_activity,
            "pending_collections": client_status.pending_collections,
            "total_collected": client_status.total_collected,
            "recent_collections": recent_collections,
            "sync_needed": current_time - client_status.last_activity > 300  # 5 minutes
        }
    
    def get_website_dashboard_data(self, website_session_id: str) -> Dict:
        """Get dashboard data for website interface"""
        # Find linked client
        linked_client = None
        for status in self.client_statuses.values():
            if status.website_session_id == website_session_id and status.is_linked:
                linked_client = status
                break
        
        if not linked_client:
            return {"linked": False, "message": "No client linked to this session"}
        
        # Get comprehensive client info
        client_info = self.get_client_link_info(linked_client.client_key_id)
        
        # Get client contribution stats if available
        contribution_stats = {}
        if hasattr(self, 'vps_siphoning') and self.vps_siphoning:
            contribution_stats = self.vps_siphoning.get_client_contribution_stats(linked_client.client_key_id)
        
        # Get client balance from tracker
        balance_info = {}
        if self.client_key_tracker:
            balance_info = self.client_key_tracker.get_client_egg_balance(linked_client.client_key_id)
        
        return {
            "linked": True,
            "client_info": client_info,
            "balance_info": balance_info,
            "contribution_stats": contribution_stats,
            "website_session_id": website_session_id,
            "dashboard_ready": True
        }
    
    def _generate_qr_code(self, data: str) -> str:
        """Generate base64-encoded QR code image"""
        try:
            qr = qrcode.QRCode(version=1, box_size=10, border=5)
            qr.add_data(data)
            qr.make(fit=True)
            
            img = qr.make_image(fill_color="black", back_color="white")
            
            # Convert to base64
            buffer = BytesIO()
            img.save(buffer, format='PNG')
            img_str = base64.b64encode(buffer.getvalue()).decode()
            
            return f"data:image/png;base64,{img_str}"
        except Exception as e:
            logger.error(f"Failed to generate QR code: {e}")
            return ""
    
    def cleanup_expired_sessions(self):
        """Clean up expired linking sessions"""
        current_time = time.time()
        expired_sessions = []
        
        for session_id, session in self.linking_sessions.items():
            if session.status == "pending" and current_time > session.expires_at:
                session.status = "expired"
                expired_sessions.append(session_id)
        
        if expired_sessions:
            self._save_linking_sessions()
            logger.info(f"Marked {len(expired_sessions)} sessions as expired")
    
    # Storage methods
    def _load_linking_sessions(self) -> Dict[str, LinkingSession]:
        try:
            if os.path.exists(self.linking_sessions_file):
                with open(self.linking_sessions_file, 'r') as f:
                    data = json.load(f)
                    return {k: LinkingSession(**v) for k, v in data.items()}
        except Exception as e:
            logger.error(f"Error loading linking sessions: {e}")
        return {}
    
    def _save_linking_sessions(self):
        try:
            data = {k: asdict(v) for k, v in self.linking_sessions.items()}
            with open(self.linking_sessions_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving linking sessions: {e}")
    
    def _load_collection_records(self) -> List[EggCollectionRecord]:
        try:
            if os.path.exists(self.collection_records_file):
                with open(self.collection_records_file, 'r') as f:
                    data = json.load(f)
                    return [EggCollectionRecord(**item) for item in data]
        except Exception as e:
            logger.error(f"Error loading collection records: {e}")
        return []
    
    def _save_collection_records(self):
        try:
            data = [asdict(record) for record in self.collection_records]
            with open(self.collection_records_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving collection records: {e}")
    
    def _load_client_statuses(self) -> Dict[str, ClientLinkStatus]:
        try:
            if os.path.exists(self.client_statuses_file):
                with open(self.client_statuses_file, 'r') as f:
                    data = json.load(f)
                    return {k: ClientLinkStatus(**v) for k, v in data.items()}
        except Exception as e:
            logger.error(f"Error loading client statuses: {e}")
        return {}
    
    def _save_client_statuses(self):
        try:
            data = {k: asdict(v) for k, v in self.client_statuses.items()}
            with open(self.client_statuses_file, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving client statuses: {e}")


def test_website_client_linking():
    """Test the website-client linking system"""
    print("🧪 Testing Website-Client Linking System...")
    
    # Mock client key tracker
    class MockClientKeyTracker:
        def __init__(self):
            self.client_keys = {"client_001": {"key_id": "client_001"}}
        
        def link_website_session(self, client_key_id, website_session_id):
            print(f"Linked {client_key_id} to {website_session_id}")
        
        def get_client_egg_balance(self, client_key_id):
            return {"pending_crocs": 5, "pending_dinos": 3, "total_gat_contributed": 45.67}
    
    tracker = MockClientKeyTracker()
    linking = WebsiteClientLinking(client_key_tracker=tracker)
    
    # Test creating linking session
    client_key_id = "client_001"
    session_result = linking.create_linking_session(client_key_id)
    print(f"Linking session created: {session_result}")
    
    # Test completing website link
    if session_result["success"]:
        link_result = linking.complete_website_link(
            session_result["linking_code"], 
            "website_session_123"
        )
        print(f"Website link completed: {link_result}")
        
        # Test syncing eggs
        sync_result = linking.sync_pending_eggs(client_key_id)
        print(f"Egg sync result: {sync_result}")
        
        # Test collecting eggs from website
        collection_result = linking.collect_eggs_from_website(
            "website_session_123", 
            {"crocs": 3, "dinos": 2}
        )
        print(f"Egg collection result: {collection_result}")
        
        # Test getting client info
        client_info = linking.get_client_link_info(client_key_id)
        print(f"Client link info: {client_info}")
        
        # Test getting website dashboard data
        dashboard_data = linking.get_website_dashboard_data("website_session_123")
        print(f"Website dashboard data: {dashboard_data}")


if __name__ == "__main__":
    test_website_client_linking()