#!/usr/bin/env python3
"""
User ID System
Manages server-validated user IDs with key linking for automatic DINO/CROC transfers
"""

import json
import time
import random
import string
import hashlib
import requests
import os
from typing import Dict, Optional, List, Tuple
from datetime import datetime

class UserIDManager:
    """Manages user ID system with server validation and key linking"""
    
    def __init__(self, app_instance=None):
        self.app = app_instance
        self.config_file = "user_id_config.json"
        self.config = self.load_config()
        
        # Current user ID and server key
        self.user_id = self.config.get("user_id", None)
        self.server_key = self.config.get("server_key", None)
        self.validation_status = self.config.get("validation_status", "unvalidated")
        
        # Server endpoints for validation
        self.server_endpoints = [
            "https://gatorrent-server.com/api/user",
            "https://backup-gat-server.com/api/user",
            "http://localhost:8080/api/user"  # Local development
        ]
        
        # Statistics
        self.total_dinos_sent = self.config.get("total_dinos_sent", 0)
        self.total_crocs_sent = self.config.get("total_crocs_sent", 0)
        self.successful_transfers = self.config.get("successful_transfers", 0)
        self.failed_transfers = self.config.get("failed_transfers", 0)
        
        # Auto-generate ID if none exists
        if not self.user_id:
            self.generate_new_id()
        
        print(f"🆔 User ID Manager initialized")
        print(f"   Current ID: {self.user_id}")
        print(f"   Server Key: {self.server_key[:8] + '...' if self.server_key else 'Not linked'}")
        print(f"   Status: {self.validation_status}")
    
    def load_config(self) -> Dict:
        """Load user ID configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading user ID config: {e}")
        
        return {
            "user_id": None,
            "server_key": None,
            "validation_status": "unvalidated",
            "id_generation_time": None,
            "last_validation_time": None,
            "validation_attempts": 0,
            "transfer_history": [],
            "total_dinos_sent": 0,
            "total_crocs_sent": 0,
            "successful_transfers": 0,
            "failed_transfers": 0
        }
    
    def save_config(self):
        """Save user ID configuration"""
        try:
            config_data = {
                "user_id": self.user_id,
                "server_key": self.server_key,
                "validation_status": self.validation_status,
                "id_generation_time": self.config.get("id_generation_time"),
                "last_validation_time": time.time(),
                "validation_attempts": self.config.get("validation_attempts", 0) + 1,
                "transfer_history": self.config.get("transfer_history", [])[-100:],  # Keep last 100
                "total_dinos_sent": self.total_dinos_sent,
                "total_crocs_sent": self.total_crocs_sent,
                "successful_transfers": self.successful_transfers,
                "failed_transfers": self.failed_transfers,
                "last_updated": time.time()
            }
            
            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving user ID config: {e}")
    
    def generate_random_id(self) -> str:
        """Generate a random user ID"""
        # Format: GAT-XXXX-XXXX-XXXX (where X is alphanumeric)
        segments = []
        for _ in range(3):
            segment = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
            segments.append(segment)
        
        return f"GAT-{'-'.join(segments)}"
    
    def validate_id_with_server(self, user_id: str) -> Dict:
        """Validate user ID with server and get associated key"""
        for endpoint in self.server_endpoints:
            try:
                response = requests.post(
                    f"{endpoint}/validate",
                    json={
                        "user_id": user_id,
                        "action": "validate",
                        "timestamp": time.time()
                    },
                    timeout=10
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get("success"):
                        return {
                            "success": True,
                            "server_key": data.get("server_key"),
                            "validation_token": data.get("validation_token"),
                            "server_endpoint": endpoint,
                            "is_available": True
                        }
                    else:
                        return {
                            "success": False,
                            "error": data.get("error", "ID already in use"),
                            "server_endpoint": endpoint
                        }
                
            except requests.exceptions.RequestException as e:
                print(f"⚠️ Server {endpoint} unavailable: {e}")
                continue
        
        # If all servers are unavailable, generate locally and mark for validation
        return {
            "success": True,
            "server_key": self.generate_local_key(user_id),
            "validation_token": "pending_server_validation",
            "server_endpoint": "local_fallback",
            "is_available": False
        }
    
    def generate_local_key(self, user_id: str) -> str:
        """Generate a local server key for offline mode"""
        # Create a deterministic key based on user ID and timestamp
        key_data = f"{user_id}_{int(time.time() / 3600)}_gatorrent_key"
        return hashlib.sha256(key_data.encode()).hexdigest()
    
    def generate_new_id(self) -> Dict:
        """Generate a new user ID and validate it"""
        max_attempts = 10
        attempts = 0
        
        while attempts < max_attempts:
            attempts += 1
            candidate_id = self.generate_random_id()
            
            print(f"🔄 Attempting ID validation ({attempts}/{max_attempts}): {candidate_id}")
            
            validation_result = self.validate_id_with_server(candidate_id)
            
            if validation_result["success"]:
                self.user_id = candidate_id
                self.server_key = validation_result["server_key"]
                self.validation_status = "validated" if validation_result["is_available"] else "pending_validation"
                self.config["id_generation_time"] = time.time()
                
                self.save_config()
                
                print(f"✅ New user ID generated and validated: {self.user_id}")
                print(f"🔑 Server key: {self.server_key[:8]}...")
                
                return {
                    "success": True,
                    "user_id": self.user_id,
                    "server_key": self.server_key,
                    "validation_status": self.validation_status
                }
        
        # If all attempts failed, use local fallback
        fallback_id = self.generate_random_id()
        self.user_id = fallback_id
        self.server_key = self.generate_local_key(fallback_id)
        self.validation_status = "local_fallback"
        
        self.save_config()
        
        return {
            "success": True,
            "user_id": self.user_id,
            "server_key": self.server_key,
            "validation_status": self.validation_status,
            "warning": "Using local fallback - server validation failed"
        }
    
    def change_user_id(self, new_id: str = None) -> Dict:
        """Change to a new user ID (either specified or random)"""
        if new_id:
            # Validate the specified ID
            if not self.is_valid_id_format(new_id):
                return {
                    "success": False,
                    "error": "Invalid ID format. Must be GAT-XXXX-XXXX-XXXX"
                }
            
            validation_result = self.validate_id_with_server(new_id)
            
            if validation_result["success"]:
                old_id = self.user_id
                self.user_id = new_id
                self.server_key = validation_result["server_key"]
                self.validation_status = "validated" if validation_result["is_available"] else "pending_validation"
                
                self.save_config()
                
                print(f"✅ User ID changed from {old_id} to {self.user_id}")
                return {
                    "success": True,
                    "old_id": old_id,
                    "new_id": self.user_id,
                    "server_key": self.server_key,
                    "validation_status": self.validation_status
                }
            else:
                return {
                    "success": False,
                    "error": validation_result["error"]
                }
        else:
            # Generate a new random ID
            return self.generate_new_id()
    
    def is_valid_id_format(self, user_id: str) -> bool:
        """Check if user ID follows the correct format"""
        import re
        pattern = r"^GAT-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$"
        return bool(re.match(pattern, user_id))
    
    def send_final_eggs_to_server(self, download_completed: Dict) -> Dict:
        """Send final eggs (DINOs/CROCs) to server key upon download completion"""
        try:
            # Get current egging system stats
            if not hasattr(self.app, 'integrated_egging_system') or not self.app.integrated_egging_system:
                return {"success": False, "error": "Egging system not available"}
            
            egging_status = self.app.integrated_egging_system.get_system_status()
            egging_stats = egging_status.get("egging_stats", {})
            
            # Get unclaimed DINOs and CROCs
            unclaimed_dinos = egging_stats.get("unclaimed_dinos", 0)
            unclaimed_crocs = egging_stats.get("unclaimed_crocs", 0)
            
            if unclaimed_dinos == 0 and unclaimed_crocs == 0:
                print("🥚 No final eggs to send to server")
                return {"success": True, "message": "No eggs to transfer"}
            
            # Prepare transfer data
            transfer_data = {
                "user_id": self.user_id,
                "server_key": self.server_key,
                "validation_token": self.config.get("validation_token", ""),
                "transfer_type": "download_completion",
                "download_info": {
                    "download_id": download_completed.get("download_id"),
                    "download_name": download_completed.get("name"),
                    "completion_time": time.time(),
                    "file_size": download_completed.get("size", 0)
                },
                "eggs_to_transfer": {
                    "dinos": unclaimed_dinos,
                    "crocs": unclaimed_crocs
                },
                "timestamp": time.time()
            }
            
            # Attempt to send to server
            transfer_result = self.send_eggs_to_server_endpoint(transfer_data)
            
            if transfer_result["success"]:
                # Update local stats
                self.total_dinos_sent += unclaimed_dinos
                self.total_crocs_sent += unclaimed_crocs
                self.successful_transfers += 1
                
                # Clear unclaimed eggs from local system
                if hasattr(self.app.integrated_egging_system, 'clear_unclaimed_eggs'):
                    self.app.integrated_egging_system.clear_unclaimed_eggs()
                
                # Record transfer history
                transfer_record = {
                    "timestamp": time.time(),
                    "download_name": download_completed.get("name", "Unknown"),
                    "dinos_sent": unclaimed_dinos,
                    "crocs_sent": unclaimed_crocs,
                    "server_response": transfer_result.get("server_response", ""),
                    "status": "success"
                }
                
                if "transfer_history" not in self.config:
                    self.config["transfer_history"] = []
                self.config["transfer_history"].append(transfer_record)
                
                self.save_config()
                
                print(f"🎯 Final eggs sent to server key!")
                print(f"   DINOs: {unclaimed_dinos}")
                print(f"   CROCs: {unclaimed_crocs}")
                print(f"   Download: {download_completed.get('name', 'Unknown')}")
                
                return {
                    "success": True,
                    "dinos_sent": unclaimed_dinos,
                    "crocs_sent": unclaimed_crocs,
                    "transfer_record": transfer_record
                }
            else:
                self.failed_transfers += 1
                self.save_config()
                
                print(f"❌ Failed to send final eggs to server: {transfer_result.get('error')}")
                return transfer_result
                
        except Exception as e:
            self.failed_transfers += 1
            self.save_config()
            print(f"❌ Error sending final eggs: {e}")
            return {"success": False, "error": str(e)}
    
    def send_eggs_to_server_endpoint(self, transfer_data: Dict) -> Dict:
        """Send eggs to server endpoint"""
        for endpoint in self.server_endpoints:
            try:
                response = requests.post(
                    f"{endpoint}/transfer_eggs",
                    json=transfer_data,
                    timeout=15
                )
                
                if response.status_code == 200:
                    data = response.json()
                    if data.get("success"):
                        return {
                            "success": True,
                            "server_response": data.get("message", "Transfer successful"),
                            "transaction_id": data.get("transaction_id"),
                            "server_endpoint": endpoint
                        }
                    else:
                        print(f"⚠️ Server rejected transfer: {data.get('error')}")
                        continue
                
            except requests.exceptions.RequestException as e:
                print(f"⚠️ Transfer failed to {endpoint}: {e}")
                continue
        
        # If all servers failed, store locally for retry
        return {
            "success": False,
            "error": "All server endpoints unavailable - transfer queued for retry",
            "queued_for_retry": True
        }
    
    def get_user_stats(self) -> Dict:
        """Get user ID and transfer statistics"""
        return {
            "user_id": self.user_id,
            "server_key": self.server_key,
            "validation_status": self.validation_status,
            "total_dinos_sent": self.total_dinos_sent,
            "total_crocs_sent": self.total_crocs_sent,
            "successful_transfers": self.successful_transfers,
            "failed_transfers": self.failed_transfers,
            "transfer_success_rate": (
                self.successful_transfers / max(self.successful_transfers + self.failed_transfers, 1) * 100
            ),
            "id_generation_time": self.config.get("id_generation_time"),
            "last_validation_time": self.config.get("last_validation_time"),
            "recent_transfers": self.config.get("transfer_history", [])[-10:]  # Last 10 transfers
        }
    
    def validate_current_id(self) -> Dict:
        """Re-validate current user ID with server"""
        if not self.user_id:
            return {"success": False, "error": "No user ID to validate"}
        
        validation_result = self.validate_id_with_server(self.user_id)
        
        if validation_result["success"]:
            self.server_key = validation_result["server_key"]
            self.validation_status = "validated" if validation_result["is_available"] else "pending_validation"
            self.save_config()
            
            print(f"✅ User ID {self.user_id} re-validated successfully")
            return {
                "success": True,
                "validation_status": self.validation_status,
                "server_key": self.server_key
            }
        else:
            print(f"❌ User ID validation failed: {validation_result.get('error')}")
            return validation_result