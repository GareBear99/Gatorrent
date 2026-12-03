#!/usr/bin/env python3
"""
Integrated Economics Bridge
Complete bridge connecting GAT wallet app, blockchain integration, and economics engine
"""

import asyncio
import json
import time
import hashlib
import logging
import sqlite3
import threading
from typing import Dict, List, Optional, Any
from datetime import datetime
import requests
import os
import sys

# Add parent directory for imports
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from blockchain_integration import GATBlockchainIntegration
from gat_wallet_app import WalletConfigManager
try:
    from dino_croc_economics import DinoEconomicsEngine
except ImportError:
    sys.path.append('..')
    from dino_croc_economics import DinoEconomicsEngine

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class IntegratedEconomicsBridge:
    """Bridge connecting economics, blockchain, and wallet systems"""
    
    def __init__(self, config: Dict):
        self.config = config
        
        # Initialize components
        self.economics_engine = DinoEconomicsEngine(config.get('economics', {}))
        self.blockchain = GATBlockchainIntegration(config.get('blockchain', {}))
        self.wallet_manager = WalletConfigManager(config.get('wallet_config', 'wallet_config.json'))
        
        # Auto-distribution settings
        self.auto_distribution = config.get('auto_distribution', {
            'enabled': True,
            'interval_seconds': 300,  # 5 minutes
            'min_balance_threshold': {
                'DINO': 1.0,
                'CROC': 0.5,
                'GREEN_EGG': 5.0
            },
            'distribution_percentage': 80.0  # Distribute 80% of earnings, keep 20% for continuous play
        })
        
        # VPS metrics tracking
        self.vps_earnings_tracker = {
            'total_distributed': 0.0,
            'last_distribution': 0,
            'distribution_count': 0
        }
        
        # Background threads
        self.distribution_thread = None
        self.running = False
        
        logger.info("Integrated Economics Bridge initialized")
    
    def start_bridge(self):
        """Start the bridge system"""
        self.running = True
        
        if self.auto_distribution['enabled']:
            self.distribution_thread = threading.Thread(target=self._distribution_loop, daemon=True)
            self.distribution_thread.start()
            logger.info("Auto-distribution system started")
        
        logger.info("Economics Bridge is running")
    
    def stop_bridge(self):
        """Stop the bridge system"""
        self.running = False
        
        if self.distribution_thread and self.distribution_thread.is_alive():
            self.distribution_thread.join(timeout=5)
        
        logger.info("Economics Bridge stopped")
    
    def register_client_with_wallet(self, client_id: str, wallet_address: str, premium_tier: str = 'free') -> Dict:
        """Register client with both economics and blockchain wallet"""
        try:
            # Register with economics engine
            self.economics_engine.register_client(client_id, premium_tier)
            
            # Initialize blockchain wallet
            wallet_balance = self.blockchain.get_wallet_balance(wallet_address)
            
            # Store client-wallet mapping
            self._store_client_wallet_mapping(client_id, wallet_address)
            
            logger.info(f"Client {client_id} registered with wallet {wallet_address[:10]}...")
            
            return {
                'success': True,
                'client_id': client_id,
                'wallet_address': wallet_address,
                'premium_tier': premium_tier,
                'initial_balance': {
                    'economics': self.economics_engine.db.get_token_balance(client_id).__dict__,
                    'blockchain': wallet_balance.__dict__
                }
            }
        
        except Exception as e:
            logger.error(f"Failed to register client {client_id}: {e}")
            return {'error': str(e)}
    
    def set_client_vps_siphon(self, client_id: str, siphon_percentage: float) -> Dict:
        """Set client VPS siphon and return comprehensive status"""
        try:
            result = self.economics_engine.set_client_vps_siphon(client_id, siphon_percentage)
            
            # Add additional bridge information
            wallet_address = self._get_client_wallet(client_id)
            if wallet_address:
                blockchain_balance = self.blockchain.get_wallet_balance(wallet_address)
                result['blockchain_balance'] = blockchain_balance.__dict__
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to set VPS siphon for {client_id}: {e}")
            return {'error': str(e)}
    
    def process_bandwidth_update(self, client_id: str, upload_rate: float, download_rate: float, 
                                bytes_uploaded: float = 0.0, bytes_downloaded: float = 0.0) -> Dict:
        """Process bandwidth update with VPS siphon calculations"""
        try:
            # Update economics engine
            self.economics_engine.update_bandwidth_metrics(
                client_id, upload_rate, download_rate, bytes_uploaded, bytes_downloaded
            )
            
            # Get updated balance
            balance = self.economics_engine.db.get_token_balance(client_id)
            
            # Calculate VPS siphon contribution
            siphon_rate = self.economics_engine.calculate_client_siphon_rate(client_id)
            
            return {
                'success': True,
                'updated_balance': balance.__dict__ if balance else None,
                'vps_siphon_rate_mbps': siphon_rate,
                'bandwidth_stats': {
                    'upload_rate': upload_rate,
                    'download_rate': download_rate,
                    'total_uploaded': bytes_uploaded,
                    'total_downloaded': bytes_downloaded
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to process bandwidth update for {client_id}: {e}")
            return {'error': str(e)}
    
    def process_egging_activity(self, client_id: str, egging_power: float, duration_seconds: float) -> Dict:
        """Process egging activity with VPS siphon boost"""
        try:
            # Calculate green eggs based on egging power and duration
            base_green_eggs = egging_power * (duration_seconds / 3600)  # Eggs per hour
            
            # Award with VPS siphon multiplier
            awarded_eggs = self.economics_engine.award_green_eggs(client_id, 'node_connection', base_green_eggs)
            
            # Get updated balance
            balance = self.economics_engine.db.get_token_balance(client_id)
            
            return {
                'success': True,
                'base_egging_power': egging_power,
                'duration_hours': duration_seconds / 3600,
                'base_green_eggs': base_green_eggs,
                'awarded_green_eggs': awarded_eggs,
                'vps_siphon_multiplier': self.economics_engine.active_clients.get(client_id, {}).get('egging_power_multiplier', 1.0),
                'updated_balance': balance.__dict__ if balance else None
            }
            
        except Exception as e:
            logger.error(f"Failed to process egging activity for {client_id}: {e}")
            return {'error': str(e)}
    
    def process_egg_discovery(self, client_id: str, rarity: str, gat_reward: float, source: str = 'Unknown') -> Dict:
        """Process egg discovery and award GAT tokens through economics system"""
        try:
            # Map rarity to green egg values
            rarity_multipliers = {
                'common': 1.0,
                'uncommon': 2.5,
                'rare': 5.0,
                'epic': 10.0,
                'legendary': 25.0,
                'mythical': 50.0
            }
            
            # Convert GAT reward to green eggs using rarity multiplier
            base_green_eggs = gat_reward * rarity_multipliers.get(rarity.lower(), 1.0)
            
            # Award eggs through economics system with source tracking
            awarded_eggs = self.economics_engine.award_green_eggs(
                client_id, 
                f'egg_discovery_{source.lower().replace(" ", "_")}', 
                base_green_eggs
            )
            
            # Record in VPS earnings tracking
            self.vps_earnings_tracker['total_distributed'] += awarded_eggs
            
            # Update client stats if available
            if client_id in self.economics_engine.active_clients:
                client_stats = self.economics_engine.active_clients[client_id]
                if 'egg_discoveries' not in client_stats:
                    client_stats['egg_discoveries'] = {'total': 0, 'by_rarity': {}}
                
                client_stats['egg_discoveries']['total'] += 1
                client_stats['egg_discoveries']['by_rarity'][rarity.lower()] = \
                    client_stats['egg_discoveries']['by_rarity'].get(rarity.lower(), 0) + 1
            
            # Get updated balance
            balance = self.economics_engine.db.get_token_balance(client_id)
            
            logger.info(f"Processed {rarity} egg discovery for {client_id}: +{awarded_eggs:.4f} Green Eggs")
            
            return {
                'success': True,
                'client_id': client_id,
                'rarity': rarity,
                'gat_reward': gat_reward,
                'green_eggs_awarded': awarded_eggs,
                'source': source,
                'updated_balance': balance.__dict__ if balance else None,
                'vps_siphon_multiplier': self.economics_engine.active_clients.get(client_id, {}).get('egging_power_multiplier', 1.0)
            }
            
        except Exception as e:
            logger.error(f"Failed to process egg discovery for {client_id}: {e}")
            return {'error': str(e)}
    
    def manual_token_redemption(self, client_id: str, redeem_percentage: float = 100.0) -> Dict:
        """Manually redeem tokens from economics to blockchain"""
        try:
            wallet_address = self._get_client_wallet(client_id)
            if not wallet_address:
                return {'error': 'No wallet address found for client'}
            
            # Perform redemption
            result = self.blockchain.redeem_from_economics_engine(client_id, wallet_address, redeem_percentage)
            
            if result.get('success'):
                # Add hatching keys to wallet config for GUI
                for token_type, amount in result['tokens_redeemed'].items():
                    if amount > 0 and token_type != 'GAT_equivalent':
                        hatch_hash = self._generate_hatch_hash(client_id, token_type, amount)
                        validation_key = self._generate_validation_key(hatch_hash)
                        
                        self.wallet_manager.add_hatching_key(
                            hatch_hash, validation_key, token_type.lower(), amount
                        )
                
                logger.info(f"Manual redemption completed for {client_id}: {result['tokens_redeemed']}")
            
            return result
            
        except Exception as e:
            logger.error(f"Manual redemption failed for {client_id}: {e}")
            return {'error': str(e)}
    
    def get_comprehensive_client_status(self, client_id: str) -> Dict:
        """Get comprehensive status for client across all systems"""
        try:
            # Economics status
            economics_balance = self.economics_engine.db.get_token_balance(client_id)
            
            # Blockchain status
            wallet_address = self._get_client_wallet(client_id)
            blockchain_balance = None
            if wallet_address:
                blockchain_balance = self.blockchain.get_wallet_balance(wallet_address)
            
            # VPS siphon status
            vps_siphon_info = {
                'percentage': self.economics_engine.active_clients.get(client_id, {}).get('vps_siphon_percentage', 0.0),
                'egging_multiplier': self.economics_engine.active_clients.get(client_id, {}).get('egging_power_multiplier', 1.0),
                'current_siphon_rate_mbps': self.economics_engine.calculate_client_siphon_rate(client_id)
            }
            
            # Recent activity
            recent_transactions = self._get_recent_client_transactions(client_id)
            
            return {
                'client_id': client_id,
                'wallet_address': wallet_address,
                'economics_balance': economics_balance.__dict__ if economics_balance else None,
                'blockchain_balance': blockchain_balance.__dict__ if blockchain_balance else None,
                'vps_siphon': vps_siphon_info,
                'recent_transactions': recent_transactions,
                'auto_distribution_status': {
                    'enabled': self.auto_distribution['enabled'],
                    'next_check_in_seconds': self._time_until_next_distribution(),
                    'thresholds': self.auto_distribution['min_balance_threshold']
                }
            }
            
        except Exception as e:
            logger.error(f"Failed to get client status for {client_id}: {e}")
            return {'error': str(e)}
    
    def _distribution_loop(self):
        """Background loop for automatic token distribution"""
        while self.running:
            try:
                self._process_auto_distribution()
                time.sleep(self.auto_distribution['interval_seconds'])
            except Exception as e:
                logger.error(f"Error in distribution loop: {e}")
                time.sleep(60)  # Wait 1 minute before retrying
    
    def _process_auto_distribution(self):
        """Process automatic distribution for all clients"""
        # Get all clients with economics balances
        conn = sqlite3.connect(self.economics_engine.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT client_id FROM token_balances")
        client_ids = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        distributed_count = 0
        total_distributed = 0.0
        
        for client_id in client_ids:
            try:
                balance = self.economics_engine.db.get_token_balance(client_id)
                if not balance:
                    continue
                
                # Check if any token meets threshold
                should_distribute = (
                    balance.dino_balance >= self.auto_distribution['min_balance_threshold']['DINO'] or
                    balance.croc_balance >= self.auto_distribution['min_balance_threshold']['CROC'] or
                    balance.green_egg_balance >= self.auto_distribution['min_balance_threshold']['GREEN_EGG']
                )
                
                if should_distribute:
                    result = self.manual_token_redemption(client_id, self.auto_distribution['distribution_percentage'])
                    
                    if result.get('success'):
                        distributed_count += 1
                        gat_equivalent = result.get('tokens_redeemed', {}).get('GAT_equivalent', 0)
                        total_distributed += gat_equivalent
                        
                        logger.info(f"Auto-distributed tokens for {client_id}: {gat_equivalent:.2f} GAT equivalent")
            
            except Exception as e:
                logger.error(f"Auto-distribution failed for {client_id}: {e}")
        
        if distributed_count > 0:
            self.vps_earnings_tracker['total_distributed'] += total_distributed
            self.vps_earnings_tracker['last_distribution'] = time.time()
            self.vps_earnings_tracker['distribution_count'] += distributed_count
            
            logger.info(f"Auto-distribution completed: {distributed_count} clients, {total_distributed:.2f} GAT equivalent")
    
    def _store_client_wallet_mapping(self, client_id: str, wallet_address: str):
        """Store client to wallet mapping"""
        conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), 'bridge_mappings.db'))
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS client_wallet_mappings (
                client_id TEXT PRIMARY KEY,
                wallet_address TEXT,
                created_at INTEGER,
                last_updated INTEGER
            )
        """)
        
        cursor.execute("""
            INSERT OR REPLACE INTO client_wallet_mappings 
            (client_id, wallet_address, created_at, last_updated)
            VALUES (?, ?, ?, ?)
        """, (client_id, wallet_address, int(time.time()), int(time.time())))
        
        conn.commit()
        conn.close()
    
    def _get_client_wallet(self, client_id: str) -> Optional[str]:
        """Get wallet address for client"""
        try:
            conn = sqlite3.connect(os.path.join(os.path.dirname(__file__), 'bridge_mappings.db'))
            cursor = conn.cursor()
            
            cursor.execute("SELECT wallet_address FROM client_wallet_mappings WHERE client_id = ?", (client_id,))
            result = cursor.fetchone()
            conn.close()
            
            return result[0] if result else None
        except:
            return None
    
    def _get_recent_client_transactions(self, client_id: str, limit: int = 10) -> List[Dict]:
        """Get recent transactions for client"""
        try:
            conn = sqlite3.connect(self.economics_engine.db.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT * FROM token_transactions 
                WHERE client_id = ? 
                ORDER BY timestamp DESC 
                LIMIT ?
            """, (client_id, limit))
            
            transactions = [dict(row) for row in cursor.fetchall()]
            conn.close()
            
            return transactions
        except Exception as e:
            logger.error(f"Failed to get transactions for {client_id}: {e}")
            return []
    
    def _generate_hatch_hash(self, client_id: str, token_type: str, amount: float) -> str:
        """Generate hash for hatching key"""
        data = f"{client_id}{token_type}{amount}{time.time()}"
        return hashlib.sha256(data.encode()).hexdigest()
    
    def _generate_validation_key(self, hatch_hash: str) -> str:
        """Generate validation key for hatching"""
        return hashlib.sha256(f"validation_{hatch_hash}".encode()).hexdigest()
    
    def _time_until_next_distribution(self) -> int:
        """Calculate time until next auto-distribution"""
        if not self.auto_distribution['enabled']:
            return -1
        
        last_distribution = self.vps_earnings_tracker.get('last_distribution', 0)
        next_distribution = last_distribution + self.auto_distribution['interval_seconds']
        return max(0, int(next_distribution - time.time()))


def create_default_bridge_config() -> Dict:
    """Create default configuration for the economics bridge"""
    return {
        'economics': {
            'database_path': '../dino_economics.db'
        },
        'blockchain': {
            'rpc_url': 'http://localhost:8545',
            'chain_id': 1337,
            'vps_wallet': '0x' + 'v' * 39 + '1'
        },
        'wallet_config': 'wallet_config.json',
        'auto_distribution': {
            'enabled': True,
            'interval_seconds': 300,  # 5 minutes
            'min_balance_threshold': {
                'DINO': 5.0,      # Auto-distribute when >= 5 DINO
                'CROC': 2.0,      # Auto-distribute when >= 2 CROC
                'GREEN_EGG': 10.0 # Auto-distribute when >= 10 Green Eggs
            },
            'distribution_percentage': 75.0  # Distribute 75%, keep 25% for play
        }
    }


# Example usage and testing
def test_integrated_bridge():
    """Test the integrated economics bridge"""
    config = create_default_bridge_config()
    bridge = IntegratedEconomicsBridge(config)
    
    # Start the bridge
    bridge.start_bridge()
    
    # Test client registration
    test_wallet = "0x" + "1234567890abcdef" * 2 + "12345678"
    result = bridge.register_client_with_wallet("test_bridge_client", test_wallet, "premium_2")
    print(f"Client registration: {result}")
    
    # Test VPS siphon
    siphon_result = bridge.set_client_vps_siphon("test_bridge_client", 1.5)  # 1.5%
    print(f"VPS siphon set: {siphon_result}")
    
    # Test bandwidth processing
    bandwidth_result = bridge.process_bandwidth_update("test_bridge_client", 2.5, 5.0, 1024*50, 1024*100)
    print(f"Bandwidth processed: {bandwidth_result}")
    
    # Test egging activity
    egging_result = bridge.process_egging_activity("test_bridge_client", 0.1, 3600)  # 1 hour
    print(f"Egging processed: {egging_result}")
    
    # Get comprehensive status
    status = bridge.get_comprehensive_client_status("test_bridge_client")
    print(f"Client status: {json.dumps(status, indent=2, default=str)}")
    
    # Test manual redemption
    redemption_result = bridge.manual_token_redemption("test_bridge_client", 50.0)  # 50%
    print(f"Manual redemption: {redemption_result}")
    
    # Wait a moment then stop
    time.sleep(2)
    bridge.stop_bridge()


if __name__ == "__main__":
    test_integrated_bridge()