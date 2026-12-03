#!/usr/bin/env python3
"""
GAT External Wallet System
Handles external redemption of hatched crocs and dinos from the GaTorrent Egging system
with blockchain validation and tracking.
"""

import hashlib
import json
import time
import requests
from typing import Dict, List, Optional
from datetime import datetime


class GATExternalWallet:
    """External wallet for GAT, DINO, and GATGOV tokens"""
    
    def __init__(self, wallet_address: str):
        self.wallet_address = wallet_address
        self.private_key = self.generate_private_key()
        self.public_key = self.generate_public_key()
        
        # Token balances
        self.gat_balance = 0.0
        self.dino_balance = 0.0000
        self.gatgov_balance = 0.0
        
        # Redemption tracking
        self.redeemed_hashes = []  # List of hatch_hash values redeemed
        self.pending_redemptions = {}  # hatch_hash -> redemption_data
        self.transaction_history = []
        
        # Blockchain connection
        self.blockchain_rpc_url = "http://localhost:8545"  # Example RPC endpoint
        self.contract_addresses = {
            "GAT": "0x1234567890123456789012345678901234567890",
            "DINO": "0x0987654321098765432109876543210987654321", 
            "GATGOV": "0xabcdefabcdefabcdefabcdefabcdefabcdefabcd"
        }
    
    def generate_private_key(self) -> str:
        """Generate private key for wallet"""
        import secrets
        return secrets.token_hex(32)
    
    def generate_public_key(self) -> str:
        """Generate public key from private key"""
        # Simplified - in real implementation would use proper cryptography
        data = f"{self.wallet_address}_{self.private_key}"
        return hashlib.sha256(data.encode()).hexdigest()
    
    def redeem_hatched_creature(self, hatch_hash: str, validation_key: str, 
                               creature_type: str, token_amount: float) -> Dict:
        """Redeem a hatched croc or dino using hash and validation key"""
        try:
            # Validate redemption request
            if hatch_hash in self.redeemed_hashes:
                return {
                    "success": False,
                    "error": "Hash already redeemed",
                    "hatch_hash": hatch_hash
                }
            
            # Verify with server that this hash/key combination is valid
            server_validation = self.validate_with_server(hatch_hash, validation_key)
            if not server_validation["valid"]:
                return {
                    "success": False,
                    "error": "Invalid hash or validation key",
                    "hatch_hash": hatch_hash
                }
            
            # Determine token type based on creature
            if creature_type == "croc":
                token_type = "GAT"
                self.gat_balance += token_amount
            elif creature_type == "dino":
                token_type = "DINO"
                self.dino_balance += token_amount
            else:
                return {
                    "success": False,
                    "error": "Invalid creature type",
                    "creature_type": creature_type
                }
            
            # Create blockchain transaction
            tx_hash = self.create_blockchain_transaction(
                token_type, token_amount, hatch_hash
            )
            
            # Record redemption
            redemption_data = {
                "hatch_hash": hatch_hash,
                "creature_type": creature_type,
                "token_type": token_type,
                "amount": token_amount,
                "tx_hash": tx_hash,
                "timestamp": time.time(),
                "status": "pending"
            }
            
            self.redeemed_hashes.append(hatch_hash)
            self.pending_redemptions[hatch_hash] = redemption_data
            self.transaction_history.append(redemption_data)
            
            # Notify server of successful redemption
            self.notify_server_redemption(hatch_hash, self.wallet_address, tx_hash)
            
            return {
                "success": True,
                "hatch_hash": hatch_hash,
                "token_type": token_type,
                "amount": token_amount,
                "tx_hash": tx_hash,
                "wallet_balance": self.get_balance(token_type)
            }
            
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "hatch_hash": hatch_hash
            }
    
    def validate_with_server(self, hatch_hash: str, validation_key: str) -> Dict:
        """Validate hash and key with GaTorrent server"""
        try:
            # In real implementation, this would call your actual server
            validation_request = {
                "action": "validate_redemption",
                "hatch_hash": hatch_hash,
                "validation_key": validation_key,
                "wallet_address": self.wallet_address
            }
            
            # Mock server response for demo
            # In reality: response = requests.post(f"{self.server_url}/validate", json=validation_request)
            return {
                "valid": True,
                "creature_type": "croc",  # Would come from server
                "token_amount": 2.5,      # Would come from server
                "original_contributor": "user_123"
            }
            
        except Exception as e:
            return {
                "valid": False,
                "error": str(e)
            }
    
    def create_blockchain_transaction(self, token_type: str, amount: float, 
                                    reference_hash: str) -> str:
        """Create transaction on blockchain"""
        try:
            # In real implementation, this would interact with actual blockchain
            tx_data = {
                "from": "0x0000000000000000000000000000000000000000",  # Mint address
                "to": self.wallet_address,
                "token_contract": self.contract_addresses[token_type],
                "amount": amount,
                "reference_hash": reference_hash,
                "timestamp": time.time()
            }
            
            # Generate mock transaction hash
            tx_string = json.dumps(tx_data, sort_keys=True)
            tx_hash = hashlib.sha256(tx_string.encode()).hexdigest()
            
            return f"0x{tx_hash}"
            
        except Exception as e:
            raise Exception(f"Blockchain transaction failed: {e}")
    
    def notify_server_redemption(self, hatch_hash: str, wallet_address: str, 
                               tx_hash: str) -> bool:
        """Notify server that redemption was successful"""
        try:
            notification = {
                "action": "confirm_redemption",
                "hatch_hash": hatch_hash,
                "wallet_address": wallet_address,
                "blockchain_tx_hash": tx_hash,
                "timestamp": time.time()
            }
            
            # In real implementation: requests.post(f"{self.server_url}/confirm", json=notification)
            print(f"🔗 Server notified: Hash {hatch_hash[:8]}... claimed by {wallet_address[:8]}...")
            return True
            
        except Exception as e:
            print(f"❌ Failed to notify server: {e}")
            return False
    
    def get_balance(self, token_type: str) -> float:
        """Get current balance for specific token type"""
        if token_type == "GAT":
            return self.gat_balance
        elif token_type == "DINO":
            return self.dino_balance
        elif token_type == "GATGOV":
            return self.gatgov_balance
        return 0.0
    
    def get_all_balances(self) -> Dict:
        """Get all token balances"""
        return {
            "GAT": self.gat_balance,
            "DINO": self.dino_balance,
            "GATGOV": self.gatgov_balance
        }
    
    def check_redemption_status(self, hatch_hash: str) -> Dict:
        """Check status of a specific redemption"""
        if hatch_hash in self.pending_redemptions:
            return self.pending_redemptions[hatch_hash]
        elif hatch_hash in self.redeemed_hashes:
            return {"status": "completed", "hatch_hash": hatch_hash}
        else:
            return {"status": "not_found", "hatch_hash": hatch_hash}
    
    def export_wallet_data(self) -> Dict:
        """Export wallet data for backup/transfer"""
        return {
            "wallet_address": self.wallet_address,
            "public_key": self.public_key,
            "balances": self.get_all_balances(),
            "redeemed_hashes": self.redeemed_hashes,
            "transaction_count": len(self.transaction_history),
            "last_transaction": self.transaction_history[-1] if self.transaction_history else None
        }


class GATRedemptionServer:
    """Server-side redemption tracking and validation"""
    
    def __init__(self):
        self.hatched_eggs_database = {}  # hatch_hash -> egg_data
        self.redemption_log = []  # All redemptions
        self.blockchain_confirmations = {}  # tx_hash -> confirmation_data
    
    def register_hatched_egg(self, egg_data: Dict) -> bool:
        """Register a newly hatched egg for potential redemption"""
        hatch_hash = egg_data.get("hatch_hash")
        if hatch_hash:
            self.hatched_eggs_database[hatch_hash] = {
                **egg_data,
                "registered_at": time.time(),
                "status": "pending_redemption"
            }
            return True
        return False
    
    def validate_redemption_request(self, hatch_hash: str, validation_key: str, 
                                  wallet_address: str) -> Dict:
        """Validate a redemption request"""
        if hatch_hash not in self.hatched_eggs_database:
            return {"valid": False, "error": "Hash not found"}
        
        egg_data = self.hatched_eggs_database[hatch_hash]
        
        # Check if already redeemed
        if egg_data.get("status") == "redeemed":
            return {"valid": False, "error": "Already redeemed"}
        
        # Validate key
        if egg_data.get("validation_key") != validation_key:
            return {"valid": False, "error": "Invalid validation key"}
        
        return {
            "valid": True,
            "creature_type": egg_data.get("evolution_stage"),
            "token_amount": egg_data.get("reward_amount", 0),
            "contributor_id": egg_data.get("contributor_id")
        }
    
    def confirm_redemption(self, hatch_hash: str, wallet_address: str, 
                         tx_hash: str) -> bool:
        """Confirm successful redemption and update blockchain status"""
        if hatch_hash in self.hatched_eggs_database:
            # Update egg status
            self.hatched_eggs_database[hatch_hash]["status"] = "redeemed"
            self.hatched_eggs_database[hatch_hash]["redeemed_by"] = wallet_address
            self.hatched_eggs_database[hatch_hash]["blockchain_tx"] = tx_hash
            self.hatched_eggs_database[hatch_hash]["redeemed_at"] = time.time()
            
            # Log redemption
            redemption_record = {
                "hatch_hash": hatch_hash,
                "wallet_address": wallet_address,
                "blockchain_tx": tx_hash,
                "timestamp": time.time(),
                "creature_type": self.hatched_eggs_database[hatch_hash].get("evolution_stage")
            }
            self.redemption_log.append(redemption_record)
            
            print(f"✅ Redemption confirmed: {hatch_hash[:8]}... → {wallet_address[:8]}...")
            return True
        
        return False
    
    def get_redemption_statistics(self) -> Dict:
        """Get server-wide redemption statistics"""
        total_hatched = len(self.hatched_eggs_database)
        total_redeemed = len([egg for egg in self.hatched_eggs_database.values() 
                            if egg.get("status") == "redeemed"])
        
        crocs_redeemed = len([egg for egg in self.hatched_eggs_database.values() 
                            if egg.get("evolution_stage") == "croc" and egg.get("status") == "redeemed"])
        
        dinos_redeemed = len([egg for egg in self.hatched_eggs_database.values() 
                            if egg.get("evolution_stage") == "dino" and egg.get("status") == "redeemed"])
        
        return {
            "total_hatched_creatures": total_hatched,
            "total_redeemed": total_redeemed,
            "redemption_rate": (total_redeemed / total_hatched * 100) if total_hatched > 0 else 0,
            "crocs_redeemed": crocs_redeemed,
            "dinos_redeemed": dinos_redeemed,
            "pending_redemptions": total_hatched - total_redeemed
        }


# Example usage
if __name__ == "__main__":
    # Create external wallet
    wallet = GATExternalWallet("0x742d35Cc7579C3D4F78F5a7c67b3B2f0c1234567")
    
    # Mock redemption
    result = wallet.redeem_hatched_creature(
        hatch_hash="abc123def456...",
        validation_key="secret_validation_key_here",
        creature_type="croc",
        token_amount=5.0
    )
    
    print("🐊 Redemption Result:")
    print(json.dumps(result, indent=2))
    
    print("\n💰 Wallet Balances:")
    print(json.dumps(wallet.get_all_balances(), indent=2))