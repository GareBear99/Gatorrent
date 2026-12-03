#!/usr/bin/env python3
"""
GAT Coin Blockchain Integration
Complete blockchain integration for DINO, CROC, and GREEN_EGG tokens
"""

import asyncio
import json
import time
import hashlib
import hmac
import random
import logging
from gatorrent_common import STATE_HOME
from typing import Dict, List, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import sqlite3
import uuid
import requests
import os
import sys

# Add parent directory to path for imports
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from dino_croc_economics import DinoEconomicsEngine, TokenType, RedemptionKeyType

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class BlockchainTransaction:
    """Blockchain transaction data"""
    tx_hash: str
    from_address: str
    to_address: str
    token_type: str
    amount: float
    gas_used: int
    gas_price: int
    block_number: int
    timestamp: float
    confirmation_status: str
    metadata: Dict


@dataclass
class WalletBalance:
    """Wallet balance for all GAT tokens"""
    wallet_address: str
    dino_balance: float
    croc_balance: float
    green_egg_balance: float
    gat_balance: float  # Main GAT token
    locked_balance: float  # Locked in staking/governance
    last_updated: float


@dataclass
class StakingPosition:
    """Staking position data"""
    position_id: str
    wallet_address: str
    token_type: str
    staked_amount: float
    reward_rate: float
    start_timestamp: float
    end_timestamp: Optional[float]
    accumulated_rewards: float
    status: str  # active, withdrawn, expired


class BlockchainDatabase:
    """Database for blockchain operations"""
    
    def __init__(self, db_path: str = "blockchain.db"):
        # Single state home (was CWD-relative).
        self.db_path = (db_path if os.path.isabs(db_path)
                        else str(STATE_HOME / db_path))
        self.init_database()
    
    def init_database(self):
        """Initialize blockchain database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Blockchain transactions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS blockchain_transactions (
                tx_hash TEXT PRIMARY KEY,
                from_address TEXT,
                to_address TEXT,
                token_type TEXT,
                amount REAL,
                gas_used INTEGER,
                gas_price INTEGER,
                block_number INTEGER,
                timestamp INTEGER,
                confirmation_status TEXT,
                metadata TEXT
            )
        """)
        
        # Wallet balances table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS wallet_balances (
                wallet_address TEXT PRIMARY KEY,
                dino_balance REAL DEFAULT 0.0000,
                croc_balance REAL DEFAULT 0.0000,
                green_egg_balance REAL DEFAULT 0.0,
                gat_balance REAL DEFAULT 0.0,
                locked_balance REAL DEFAULT 0.0,
                last_updated INTEGER
            )
        """)
        
        # Staking positions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS staking_positions (
                position_id TEXT PRIMARY KEY,
                wallet_address TEXT,
                token_type TEXT,
                staked_amount REAL,
                reward_rate REAL,
                start_timestamp INTEGER,
                end_timestamp INTEGER,
                accumulated_rewards REAL DEFAULT 0.0,
                status TEXT DEFAULT 'active'
            )
        """)
        
        # Redemption history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS redemption_history (
                redemption_id TEXT PRIMARY KEY,
                wallet_address TEXT,
                hatch_hash TEXT,
                validation_key TEXT,
                creature_type TEXT,
                amount REAL,
                tx_hash TEXT,
                redeemed_at INTEGER,
                blockchain_confirmed BOOLEAN DEFAULT 0
            )
        """)
        
        # Governance votes table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS governance_votes (
                vote_id TEXT PRIMARY KEY,
                wallet_address TEXT,
                proposal_id TEXT,
                vote_power REAL,
                vote_choice TEXT,
                timestamp INTEGER,
                tx_hash TEXT
            )
        """)
        
        # VPS burnage tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vps_burnage_tracking (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp INTEGER,
                total_burnage_power REAL,
                client_contributions TEXT,
                vps_earnings REAL,
                blockchain_distributed BOOLEAN DEFAULT 0,
                distribution_tx_hash TEXT
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("Blockchain database initialized successfully")


class GATBlockchainIntegration:
    """Main blockchain integration system"""
    
    def __init__(self, config: Dict):
        self.config = config
        self.db = BlockchainDatabase()
        
        # Initialize economics engine
        self.economics_engine = DinoEconomicsEngine({})
        
        # Blockchain configuration
        self.network_config = {
            'rpc_url': config.get('rpc_url', 'http://localhost:8545'),
            'chain_id': config.get('chain_id', 1337),
            'gas_limit': config.get('gas_limit', 500000),
            'gas_price': config.get('gas_price', 20000000000),  # 20 gwei
        }
        
        # Contract addresses (would be deployed contracts)
        self.contracts = {
            'DINO': config.get('dino_contract', '0x' + '0' * 40),
            'CROC': config.get('croc_contract', '0x' + '1' * 40),
            'GREEN_EGG': config.get('green_egg_contract', '0x' + '2' * 40),
            'GAT': config.get('gat_contract', '0x' + '3' * 40),
            'STAKING': config.get('staking_contract', '0x' + '4' * 40),
            'GOVERNANCE': config.get('governance_contract', '0x' + '5' * 40),
        }
        
        # VPS wallet for burnage collection
        self.vps_wallet = config.get('vps_wallet', '0x' + 'f' * 40)
        
        # Token exchange rates
        self.exchange_rates = {
            'DINO_TO_GAT': 1.0,      # 1 DINO = 1 GAT
            'CROC_TO_GAT': 2.5,      # 1 CROC = 2.5 GAT
            'GREEN_EGG_TO_GAT': 0.1,  # 1 GREEN_EGG = 0.1 GAT
        }
        
        logger.info("GAT Blockchain Integration initialized")
    
    def generate_wallet_address(self) -> str:
        """Generate a new wallet address (simplified)"""
        # In production, this would use proper cryptographic key generation
        private_key = hashlib.sha256(str(time.time()).encode()).hexdigest()
        wallet_address = '0x' + hashlib.sha256(private_key.encode()).hexdigest()[:40]
        return wallet_address
    
    def get_wallet_balance(self, wallet_address: str) -> WalletBalance:
        """Get comprehensive wallet balance"""
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM wallet_balances WHERE wallet_address = ?", (wallet_address,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            return WalletBalance(
                wallet_address=result['wallet_address'],
                dino_balance=result['dino_balance'],
                croc_balance=result['croc_balance'],
                green_egg_balance=result['green_egg_balance'],
                gat_balance=result['gat_balance'],
                locked_balance=result['locked_balance'],
                last_updated=result['last_updated']
            )
        else:
            # Create new wallet balance
            balance = WalletBalance(
                wallet_address=wallet_address,
                dino_balance=0.0000,
                croc_balance=0.0000,
                green_egg_balance=0.0,
                gat_balance=0.0,
                locked_balance=0.0,
                last_updated=time.time()
            )
            self.save_wallet_balance(balance)
            return balance
    
    def save_wallet_balance(self, balance: WalletBalance):
        """Save wallet balance to database"""
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO wallet_balances 
            (wallet_address, dino_balance, croc_balance, green_egg_balance, 
             gat_balance, locked_balance, last_updated)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            balance.wallet_address, balance.dino_balance, balance.croc_balance,
            balance.green_egg_balance, balance.gat_balance, balance.locked_balance,
            int(balance.last_updated)
        ))
        
        conn.commit()
        conn.close()
    
    def redeem_from_economics_engine(self, client_id: str, wallet_address: str, redeem_percentage: float = 100.0) -> Dict:
        """Convert economics engine tokens to blockchain tokens"""
        # Get client token balance directly from economics database
        token_balance = self.economics_engine.db.get_token_balance(client_id)
        if not token_balance:
            return {'error': 'Client not found in economics engine'}
        
        # Calculate redemption amounts (percentage of available balance)
        redeem_factor = redeem_percentage / 100.0
        dino_amount = token_balance.dino_balance * redeem_factor
        croc_amount = token_balance.croc_balance * redeem_factor
        green_egg_amount = token_balance.green_egg_balance * redeem_factor
        
        if dino_amount > 0 or croc_amount > 0 or green_egg_amount > 0:
            # Get or create wallet balance
            wallet_balance = self.get_wallet_balance(wallet_address)
            
            # Create blockchain transactions
            transactions = []
            
            if dino_amount > 0:
                tx_hash = self.create_mint_transaction(wallet_address, 'DINO', dino_amount)
                transactions.append(tx_hash)
                wallet_balance.dino_balance += dino_amount
                
                # Deduct from economics balance
                token_balance.dino_balance -= dino_amount
            
            if croc_amount > 0:
                tx_hash = self.create_mint_transaction(wallet_address, 'CROC', croc_amount)
                transactions.append(tx_hash)
                wallet_balance.croc_balance += croc_amount
                
                # Deduct from economics balance  
                token_balance.croc_balance -= croc_amount
            
            if green_egg_amount > 0:
                tx_hash = self.create_mint_transaction(wallet_address, 'GREEN_EGG', green_egg_amount)
                transactions.append(tx_hash)
                wallet_balance.green_egg_balance += green_egg_amount
                
                # Deduct from economics balance
                token_balance.green_egg_balance -= green_egg_amount
            
            # Calculate GAT equivalent
            gat_equivalent = (dino_amount * self.exchange_rates['DINO_TO_GAT'] +
                            croc_amount * self.exchange_rates['CROC_TO_GAT'] +
                            green_egg_amount * self.exchange_rates['GREEN_EGG_TO_GAT'])
            
            wallet_balance.gat_balance += gat_equivalent
            wallet_balance.last_updated = time.time()
            
            # Update economics balance to reflect redemption
            token_balance.last_updated = time.time()
            self.economics_engine.db.save_token_balance(token_balance)
            
            # Save updated blockchain balance
            self.save_wallet_balance(wallet_balance)
            
            # Record redemption transaction in economics engine
            if dino_amount > 0:
                self.economics_engine.db.record_token_transaction(
                    client_id, 'DINO', -dino_amount, 'redeem', 'blockchain', wallet_address,
                    {'blockchain_tx': transactions[0] if transactions else None}
                )
            if croc_amount > 0:
                self.economics_engine.db.record_token_transaction(
                    client_id, 'CROC', -croc_amount, 'redeem', 'blockchain', wallet_address,
                    {'blockchain_tx': transactions[1 if dino_amount > 0 else 0] if transactions else None}
                )
            if green_egg_amount > 0:
                self.economics_engine.db.record_token_transaction(
                    client_id, 'GREEN_EGG', -green_egg_amount, 'redeem', 'blockchain', wallet_address,
                    {'blockchain_tx': transactions[-1] if transactions else None}
                )
            
            logger.info(f"Redeemed {redeem_percentage}% tokens for {wallet_address}: {dino_amount} DINO, {croc_amount} CROC, {green_egg_amount} GREEN_EGG")
            
            return {
                'success': True,
                'transactions': transactions,
                'tokens_redeemed': {
                    'DINO': dino_amount,
                    'CROC': croc_amount,
                    'GREEN_EGG': green_egg_amount,
                    'GAT_equivalent': gat_equivalent
                },
                'remaining_balance': {
                    'DINO': token_balance.dino_balance,
                    'CROC': token_balance.croc_balance,
                    'GREEN_EGG': token_balance.green_egg_balance
                },
                'new_blockchain_balance': asdict(wallet_balance)
            }
        
        return {'error': 'No tokens to redeem'}
    
    def create_mint_transaction(self, to_address: str, token_type: str, amount: float) -> str:
        """Create a mint transaction (simulated blockchain interaction)"""
        tx_hash = '0x' + hashlib.sha256(f"{to_address}{token_type}{amount}{time.time()}".encode()).hexdigest()
        
        # Simulate gas calculation
        gas_used = random.randint(21000, 100000)
        gas_price = self.network_config['gas_price']
        block_number = random.randint(1000000, 2000000)
        
        transaction = BlockchainTransaction(
            tx_hash=tx_hash,
            from_address='0x0000000000000000000000000000000000000000',  # Mint from zero address
            to_address=to_address,
            token_type=token_type,
            amount=amount,
            gas_used=gas_used,
            gas_price=gas_price,
            block_number=block_number,
            timestamp=time.time(),
            confirmation_status='confirmed',
            metadata={
                'transaction_type': 'mint',
                'contract_address': self.contracts[token_type]
            }
        )
        
        # Save transaction
        self.save_transaction(transaction)
        
        return tx_hash
    
    def save_transaction(self, transaction: BlockchainTransaction):
        """Save transaction to database"""
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO blockchain_transactions 
            (tx_hash, from_address, to_address, token_type, amount, 
             gas_used, gas_price, block_number, timestamp, 
             confirmation_status, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            transaction.tx_hash, transaction.from_address, transaction.to_address,
            transaction.token_type, transaction.amount, transaction.gas_used,
            transaction.gas_price, transaction.block_number, int(transaction.timestamp),
            transaction.confirmation_status, json.dumps(transaction.metadata)
        ))
        
        conn.commit()
        conn.close()
    
    def create_staking_position(self, wallet_address: str, token_type: str, 
                              amount: float, duration_days: int = 30) -> str:
        """Create a new staking position"""
        position_id = str(uuid.uuid4())
        
        # Get wallet balance and check if sufficient funds
        wallet_balance = self.get_wallet_balance(wallet_address)
        
        available_balance = getattr(wallet_balance, f"{token_type.lower()}_balance", 0.0)
        if available_balance < amount:
            raise ValueError(f"Insufficient {token_type} balance")
        
        # Calculate reward rate based on token type and duration
        base_rates = {
            'DINO': 0.05,      # 5% APY
            'CROC': 0.08,      # 8% APY
            'GREEN_EGG': 0.12, # 12% APY
            'GAT': 0.06        # 6% APY
        }
        
        reward_rate = base_rates.get(token_type, 0.05)
        if duration_days >= 90:
            reward_rate *= 1.5  # 50% bonus for 90+ days
        elif duration_days >= 60:
            reward_rate *= 1.25  # 25% bonus for 60+ days
        
        # Create staking position
        position = StakingPosition(
            position_id=position_id,
            wallet_address=wallet_address,
            token_type=token_type,
            staked_amount=amount,
            reward_rate=reward_rate,
            start_timestamp=time.time(),
            end_timestamp=time.time() + (duration_days * 24 * 3600),
            accumulated_rewards=0.0,
            status='active'
        )
        
        # Lock tokens in wallet
        setattr(wallet_balance, f"{token_type.lower()}_balance", available_balance - amount)
        wallet_balance.locked_balance += amount
        wallet_balance.last_updated = time.time()
        
        # Save staking position and updated balance
        self.save_staking_position(position)
        self.save_wallet_balance(wallet_balance)
        
        # Create staking transaction
        tx_hash = self.create_staking_transaction(wallet_address, token_type, amount, 'stake')
        
        logger.info(f"Created staking position {position_id} for {wallet_address}: {amount} {token_type}")
        
        return position_id
    
    def save_staking_position(self, position: StakingPosition):
        """Save staking position to database"""
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO staking_positions 
            (position_id, wallet_address, token_type, staked_amount, 
             reward_rate, start_timestamp, end_timestamp, 
             accumulated_rewards, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            position.position_id, position.wallet_address, position.token_type,
            position.staked_amount, position.reward_rate, int(position.start_timestamp),
            int(position.end_timestamp) if position.end_timestamp else None,
            position.accumulated_rewards, position.status
        ))
        
        conn.commit()
        conn.close()
    
    def create_staking_transaction(self, wallet_address: str, token_type: str, 
                                 amount: float, action: str) -> str:
        """Create staking-related transaction"""
        tx_hash = '0x' + hashlib.sha256(f"stake_{wallet_address}{token_type}{amount}{action}{time.time()}".encode()).hexdigest()
        
        transaction = BlockchainTransaction(
            tx_hash=tx_hash,
            from_address=wallet_address,
            to_address=self.contracts['STAKING'],
            token_type=token_type,
            amount=amount,
            gas_used=random.randint(50000, 150000),
            gas_price=self.network_config['gas_price'],
            block_number=random.randint(1000000, 2000000),
            timestamp=time.time(),
            confirmation_status='confirmed',
            metadata={
                'transaction_type': action,
                'contract_address': self.contracts['STAKING']
            }
        )
        
        self.save_transaction(transaction)
        return tx_hash
    
    def calculate_staking_rewards(self, position_id: str) -> float:
        """Calculate accumulated staking rewards"""
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM staking_positions WHERE position_id = ?", (position_id,))
        result = cursor.fetchone()
        conn.close()
        
        if not result or result['status'] != 'active':
            return 0.0
        
        # Calculate time-based rewards
        current_time = time.time()
        start_time = result['start_timestamp']
        time_elapsed = current_time - start_time
        
        # Annual reward rate converted to per-second
        reward_per_second = (result['reward_rate'] * result['staked_amount']) / (365 * 24 * 3600)
        
        new_rewards = reward_per_second * time_elapsed
        total_rewards = result['accumulated_rewards'] + new_rewards
        
        return total_rewards
    
    def process_vps_burnage_distribution(self) -> Dict:
        """Process VPS burnage power distribution to blockchain"""
        # Get VPS server metrics
        vps_metrics = self.economics_engine.get_vps_server_metrics()
        
        total_burnage = vps_metrics['burnage_power_metrics']['total_burnage_power_per_hour']
        
        if total_burnage <= 0:
            return {'error': 'No burnage power to distribute'}
        
        # Get VPS wallet balance
        vps_balance = self.get_wallet_balance(self.vps_wallet)
        
        # Distribute burnage power as GAT tokens to VPS wallet
        gat_amount = total_burnage * 0.8  # 80% of burnage becomes GAT
        
        # Create mint transaction for VPS wallet
        tx_hash = self.create_mint_transaction(self.vps_wallet, 'GAT', gat_amount)
        
        # Update VPS wallet balance
        vps_balance.gat_balance += gat_amount
        vps_balance.last_updated = time.time()
        self.save_wallet_balance(vps_balance)
        
        # Record burnage tracking
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO vps_burnage_tracking 
            (timestamp, total_burnage_power, client_contributions, vps_earnings, 
             blockchain_distributed, distribution_tx_hash)
            VALUES (?, ?, ?, ?, 1, ?)
        """, (
            int(time.time()),
            total_burnage,
            json.dumps(vps_metrics['bandwidth_metrics']),
            gat_amount,
            tx_hash
        ))
        
        conn.commit()
        conn.close()
        
        logger.info(f"Distributed {gat_amount} GAT to VPS wallet from burnage power")
        
        return {
            'success': True,
            'burnage_power': total_burnage,
            'gat_distributed': gat_amount,
            'tx_hash': tx_hash,
            'vps_wallet': self.vps_wallet
        }
    
    def create_governance_vote(self, wallet_address: str, proposal_id: str, 
                             vote_choice: str, stake_power: float = 0.0) -> str:
        """Create governance vote using staked tokens"""
        # Calculate voting power based on staked tokens
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT SUM(staked_amount) as total_staked 
            FROM staking_positions 
            WHERE wallet_address = ? AND status = 'active'
        """, (wallet_address,))
        
        result = cursor.fetchone()
        total_staked = result[0] if result[0] else 0.0
        
        # Add wallet balance as additional voting power (reduced weight)
        wallet_balance = self.get_wallet_balance(wallet_address)
        balance_power = (wallet_balance.dino_balance + wallet_balance.croc_balance + 
                        wallet_balance.gat_balance) * 0.1  # 10% weight for unstaked tokens
        
        total_vote_power = total_staked + balance_power + stake_power
        
        if total_vote_power <= 0:
            raise ValueError("No voting power available")
        
        vote_id = str(uuid.uuid4())
        
        # Save vote
        cursor.execute("""
            INSERT INTO governance_votes 
            (vote_id, wallet_address, proposal_id, vote_power, vote_choice, timestamp, tx_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            vote_id, wallet_address, proposal_id, total_vote_power, vote_choice,
            int(time.time()), None  # TX hash will be updated
        ))
        
        conn.commit()

        # Create governance transaction
        tx_hash = self.create_governance_transaction(wallet_address, proposal_id, vote_choice, total_vote_power)

        # Update vote with tx_hash (same open connection -- do not close first)
        cursor = conn.cursor()
        cursor.execute("UPDATE governance_votes SET tx_hash = ? WHERE vote_id = ?", (tx_hash, vote_id))
        conn.commit()
        conn.close()
        
        logger.info(f"Created governance vote {vote_id} for {wallet_address}: {vote_choice} with power {total_vote_power}")
        
        return vote_id
    
    def create_governance_transaction(self, wallet_address: str, proposal_id: str, 
                                    vote_choice: str, vote_power: float) -> str:
        """Create governance vote transaction"""
        tx_hash = '0x' + hashlib.sha256(f"vote_{wallet_address}{proposal_id}{vote_choice}{time.time()}".encode()).hexdigest()
        
        transaction = BlockchainTransaction(
            tx_hash=tx_hash,
            from_address=wallet_address,
            to_address=self.contracts['GOVERNANCE'],
            token_type='GAT',
            amount=0.0,  # No token transfer, just vote
            gas_used=random.randint(30000, 80000),
            gas_price=self.network_config['gas_price'],
            block_number=random.randint(1000000, 2000000),
            timestamp=time.time(),
            confirmation_status='confirmed',
            metadata={
                'transaction_type': 'governance_vote',
                'proposal_id': proposal_id,
                'vote_choice': vote_choice,
                'vote_power': vote_power
            }
        )
        
        self.save_transaction(transaction)
        return tx_hash
    
    def get_wallet_transactions(self, wallet_address: str, limit: int = 50) -> List[Dict]:
        """Get transaction history for wallet"""
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM blockchain_transactions 
            WHERE from_address = ? OR to_address = ?
            ORDER BY timestamp DESC 
            LIMIT ?
        """, (wallet_address, wallet_address, limit))
        
        transactions = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        return transactions
    
    def get_comprehensive_wallet_status(self, wallet_address: str) -> Dict:
        """Get comprehensive wallet status including all data"""
        wallet_balance = self.get_wallet_balance(wallet_address)
        transactions = self.get_wallet_transactions(wallet_address, 20)
        
        # Get staking positions
        conn = sqlite3.connect(self.db.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT * FROM staking_positions 
            WHERE wallet_address = ? AND status = 'active'
        """, (wallet_address,))
        staking_positions = [dict(row) for row in cursor.fetchall()]
        
        # Calculate total rewards
        total_pending_rewards = sum(self.calculate_staking_rewards(pos['position_id']) 
                                  for pos in staking_positions)
        
        # Get governance votes
        cursor.execute("""
            SELECT * FROM governance_votes 
            WHERE wallet_address = ? 
            ORDER BY timestamp DESC 
            LIMIT 10
        """, (wallet_address,))
        governance_votes = [dict(row) for row in cursor.fetchall()]
        
        conn.close()
        
        return {
            'wallet_address': wallet_address,
            'balance': asdict(wallet_balance),
            'staking': {
                'positions': staking_positions,
                'total_staked': sum(pos['staked_amount'] for pos in staking_positions),
                'pending_rewards': total_pending_rewards
            },
            'governance': {
                'votes_cast': len(governance_votes),
                'recent_votes': governance_votes
            },
            'transactions': {
                'recent': transactions,
                'total_count': len(transactions)
            },
            'network_info': {
                'contracts': self.contracts,
                'exchange_rates': self.exchange_rates
            }
        }


# Example usage and testing functions
def test_blockchain_integration():
    """Test the blockchain integration system"""
    config = {
        'rpc_url': 'http://localhost:8545',
        'chain_id': 1337,
        'vps_wallet': '0x' + 'v' * 39 + '1'  # VPS wallet address
    }
    
    blockchain = GATBlockchainIntegration(config)
    
    # Generate test wallet
    test_wallet = blockchain.generate_wallet_address()
    print(f"Generated test wallet: {test_wallet}")
    
    # Test economics engine integration
    blockchain.economics_engine.register_client("test_blockchain_user", "premium_2")
    blockchain.economics_engine.update_bandwidth_metrics("test_blockchain_user", 5.0, 10.0, 100.0, 200.0)
    blockchain.economics_engine.record_torrent_activity(
        "test_blockchain_user", "test_hash", "Test Torrent", "download", 1024*1024*100, 3600, 3
    )
    
    # Redeem tokens to blockchain
    result = blockchain.redeem_from_economics_engine("test_blockchain_user", test_wallet)
    print(f"Redemption result: {result}")
    
    # Test staking
    if result.get('success'):
        try:
            position_id = blockchain.create_staking_position(test_wallet, 'DINO', 10.0, 60)
            print(f"Created staking position: {position_id}")
            
            # Calculate rewards
            time.sleep(1)  # Small delay
            rewards = blockchain.calculate_staking_rewards(position_id)
            print(f"Calculated rewards: {rewards}")
        except ValueError as e:
            print(f"Staking failed: {e}")
    
    # Test VPS burnage distribution
    vps_result = blockchain.process_vps_burnage_distribution()
    print(f"VPS burnage distribution: {vps_result}")
    
    # Get comprehensive status
    status = blockchain.get_comprehensive_wallet_status(test_wallet)
    print(f"Wallet status: {json.dumps(status, indent=2, default=str)}")


if __name__ == "__main__":
    test_blockchain_integration()