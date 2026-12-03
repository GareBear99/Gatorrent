#!/usr/bin/env python3
"""
POBW Wallet Integration and Market Cap Economics System
Links egg provider rewards to wallet addresses and implements sustainable tokenomics
"""

import time
import json
import hashlib
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from pathlib import Path
import sqlite3

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class WalletEggProvider:
    """Links wallet address to egg provider rewards"""
    wallet_address: str
    client_id: str
    client_key_id: str
    total_dinos_earned: int
    total_crocs_earned: int
    total_gat_earned: float
    downloads_completed: int
    torrents_completed: int
    urls_completed: int
    last_reward_timestamp: float
    first_reward_timestamp: float
    reward_history: List[Dict[str, Any]]


@dataclass
class POBWMarketCapData:
    """POBW market capitalization and economics data"""
    current_epoch: int
    total_supply_cap: int
    circulating_dinos: int
    circulating_crocs: int
    circulating_gat: float
    current_dino_price_usd: float
    current_croc_price_usd: float
    current_gat_price_usd: float
    market_cap_usd: float
    daily_volume_usd: float
    total_bandwidth_mined_mb: float
    total_miners: int
    mining_difficulty: float
    blocks_until_halving: int
    projected_yield_apy: float


class POBWWalletEconomics:
    """Main system for wallet integration and POBW economics"""
    
    def __init__(self, enhanced_egging_system=None):
        self.enhanced_egging = enhanced_egging_system
        self.wallet_providers: Dict[str, WalletEggProvider] = {}
        
        # Market cap and economics
        self.market_data = POBWMarketCapData(
            current_epoch=1,
            total_supply_cap=21_000_000,  # 21M total like Bitcoin
            circulating_dinos=0,
            circulating_crocs=0,
            circulating_gat=0.0,
            current_dino_price_usd=0.10,   # $0.10 initial price
            current_croc_price_usd=0.05,   # $0.05 initial price
            current_gat_price_usd=1.00,    # $1.00 initial price (premium token)
            market_cap_usd=0.0,
            daily_volume_usd=0.0,
            total_bandwidth_mined_mb=0.0,
            total_miners=0,
            mining_difficulty=1.0,
            blocks_until_halving=210000,
            projected_yield_apy=25.0  # 25% APY initially
        )
        
        # Database setup
        self.db_path = Path("pobw_wallet_economics.db")
        self.init_database()
        
        logger.info("💰 POBW Wallet Economics System initialized")
        logger.info(f"🪙 Initial DINO price: ${self.market_data.current_dino_price_usd}")
        logger.info(f"🐊 Initial CROC price: ${self.market_data.current_croc_price_usd}")
        logger.info(f"🟢 Initial GAT price: ${self.market_data.current_gat_price_usd}")
    
    def init_database(self):
        """Initialize SQLite database for wallet and economics tracking"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Wallet egg providers table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS wallet_egg_providers (
                wallet_address TEXT PRIMARY KEY,
                client_id TEXT,
                client_key_id TEXT,
                total_dinos_earned INTEGER DEFAULT 0,
                total_crocs_earned INTEGER DEFAULT 0,
                total_gat_earned REAL DEFAULT 0.0,
                downloads_completed INTEGER DEFAULT 0,
                torrents_completed INTEGER DEFAULT 0,
                urls_completed INTEGER DEFAULT 0,
                last_reward_timestamp REAL,
                first_reward_timestamp REAL,
                reward_history TEXT
            )
        """)
        
        # Market cap history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS market_cap_history (
                timestamp REAL PRIMARY KEY,
                current_epoch INTEGER,
                circulating_dinos INTEGER,
                circulating_crocs INTEGER,
                circulating_gat REAL,
                dino_price_usd REAL,
                croc_price_usd REAL,
                gat_price_usd REAL,
                market_cap_usd REAL,
                daily_volume_usd REAL,
                total_bandwidth_mined_mb REAL,
                total_miners INTEGER,
                mining_difficulty REAL,
                projected_yield_apy REAL
            )
        """)
        
        # Reward transactions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reward_transactions (
                transaction_id TEXT PRIMARY KEY,
                wallet_address TEXT,
                client_id TEXT,
                download_hash TEXT,
                reward_type TEXT,
                reward_amount REAL,
                download_type TEXT,
                download_size_mb REAL,
                timestamp REAL,
                usd_value_at_time REAL,
                FOREIGN KEY (wallet_address) REFERENCES wallet_egg_providers (wallet_address)
            )
        """)
        
        conn.commit()
        conn.close()
        logger.info("💾 POBW wallet economics database initialized")
    
    def link_wallet_to_client(self, wallet_address: str, client_id: str, client_key_id: str) -> bool:
        """Link a wallet address to a client for reward distribution"""
        try:
            current_time = time.time()
            
            # Create or update wallet provider record
            if wallet_address in self.wallet_providers:
                provider = self.wallet_providers[wallet_address]
                provider.client_id = client_id
                provider.client_key_id = client_key_id
            else:
                provider = WalletEggProvider(
                    wallet_address=wallet_address,
                    client_id=client_id,
                    client_key_id=client_key_id,
                    total_dinos_earned=0,
                    total_crocs_earned=0,
                    total_gat_earned=0.0,
                    downloads_completed=0,
                    torrents_completed=0,
                    urls_completed=0,
                    last_reward_timestamp=current_time,
                    first_reward_timestamp=current_time,
                    reward_history=[]
                )
                self.wallet_providers[wallet_address] = provider
            
            # Save to database
            self._save_wallet_provider(provider)
            
            logger.info(f"💰 Linked wallet {wallet_address[:8]}...{wallet_address[-8:]} to client {client_id[:12]}...")
            return True
            
        except Exception as e:
            logger.error(f"Failed to link wallet to client: {e}")
            return False
    
    def distribute_egg_reward_to_wallet(self, wallet_address: str, reward_type: str, 
                                      reward_amount: int, download_hash: str, 
                                      download_type: str, download_size_mb: float) -> bool:
        """Distribute egg provider rewards to wallet address"""
        try:
            if wallet_address not in self.wallet_providers:
                logger.error(f"Wallet {wallet_address} not found in providers")
                return False
            
            provider = self.wallet_providers[wallet_address]
            current_time = time.time()
            
            # Calculate USD value at time of reward
            usd_value = 0.0
            if reward_type == 'DINO':
                provider.total_dinos_earned += reward_amount
                usd_value = reward_amount * self.market_data.current_dino_price_usd
                self.market_data.circulating_dinos += reward_amount
                if download_type == 'torrent':
                    provider.torrents_completed += 1
                    
            elif reward_type == 'CROC':
                provider.total_crocs_earned += reward_amount
                usd_value = reward_amount * self.market_data.current_croc_price_usd
                self.market_data.circulating_crocs += reward_amount
                if download_type == 'url':
                    provider.urls_completed += 1
                    
            elif reward_type == 'GAT':
                provider.total_gat_earned += reward_amount
                usd_value = reward_amount * self.market_data.current_gat_price_usd
                self.market_data.circulating_gat += reward_amount
            
            # Update provider stats
            provider.downloads_completed += 1
            provider.last_reward_timestamp = current_time
            
            # Add to reward history
            reward_record = {
                'timestamp': current_time,
                'reward_type': reward_type,
                'reward_amount': reward_amount,
                'download_hash': download_hash,
                'download_type': download_type,
                'download_size_mb': download_size_mb,
                'usd_value': usd_value
            }
            provider.reward_history.append(reward_record)
            
            # Keep only last 100 rewards in memory
            if len(provider.reward_history) > 100:
                provider.reward_history = provider.reward_history[-100:]
            
            # Save reward transaction
            self._save_reward_transaction(wallet_address, provider.client_id, reward_record)
            
            # Update provider in database
            self._save_wallet_provider(provider)
            
            # Update market data
            self._update_market_data()
            
            logger.info(f"💰 Distributed {reward_amount} {reward_type}s (${usd_value:.2f}) to wallet {wallet_address[:8]}...{wallet_address[-8:]}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to distribute reward to wallet: {e}")
            return False
    
    def get_wallet_earnings_summary(self, wallet_address: str) -> Optional[Dict[str, Any]]:
        """Get earnings summary for a wallet address"""
        if wallet_address not in self.wallet_providers:
            return None
        
        provider = self.wallet_providers[wallet_address]
        
        # Calculate total USD value at current prices
        current_dino_value = provider.total_dinos_earned * self.market_data.current_dino_price_usd
        current_croc_value = provider.total_crocs_earned * self.market_data.current_croc_price_usd
        current_gat_value = provider.total_gat_earned * self.market_data.current_gat_price_usd
        total_current_value = current_dino_value + current_croc_value + current_gat_value
        
        # Calculate historical USD value (sum of values at time of reward)
        historical_value = sum(r.get('usd_value', 0.0) for r in provider.reward_history)
        
        # Calculate yield metrics
        session_duration_days = (time.time() - provider.first_reward_timestamp) / (24 * 3600)
        daily_yield = total_current_value / max(session_duration_days, 1)
        projected_annual_yield = daily_yield * 365
        
        return {
            'wallet_address': wallet_address,
            'client_info': {
                'client_id': provider.client_id,
                'client_key_id': provider.client_key_id
            },
            'token_balances': {
                'dinos': provider.total_dinos_earned,
                'crocs': provider.total_crocs_earned,
                'gat': provider.total_gat_earned
            },
            'usd_values': {
                'current_total_value': round(total_current_value, 2),
                'current_dino_value': round(current_dino_value, 2),
                'current_croc_value': round(current_croc_value, 2),
                'current_gat_value': round(current_gat_value, 2),
                'historical_total_value': round(historical_value, 2)
            },
            'activity_stats': {
                'downloads_completed': provider.downloads_completed,
                'torrents_completed': provider.torrents_completed,
                'urls_completed': provider.urls_completed,
                'first_reward': provider.first_reward_timestamp,
                'last_reward': provider.last_reward_timestamp,
                'session_duration_days': round(session_duration_days, 2)
            },
            'yield_metrics': {
                'daily_yield_usd': round(daily_yield, 2),
                'projected_annual_yield_usd': round(projected_annual_yield, 2),
                'effective_apy': round((projected_annual_yield / max(historical_value, 1)) * 100, 2)
            },
            'recent_rewards': provider.reward_history[-10:]  # Last 10 rewards
        }
    
    def get_pobw_market_overview(self) -> Dict[str, Any]:
        """Get comprehensive POBW market overview"""
        # Update market cap calculation
        total_dino_value = self.market_data.circulating_dinos * self.market_data.current_dino_price_usd
        total_croc_value = self.market_data.circulating_crocs * self.market_data.current_croc_price_usd
        total_gat_value = self.market_data.circulating_gat * self.market_data.current_gat_price_usd
        self.market_data.market_cap_usd = total_dino_value + total_croc_value + total_gat_value
        
        return {
            'market_overview': {
                'total_market_cap_usd': round(self.market_data.market_cap_usd, 2),
                'current_epoch': self.market_data.current_epoch,
                'blocks_until_halving': self.market_data.blocks_until_halving,
                'total_supply_cap': self.market_data.total_supply_cap,
                'mining_difficulty': self.market_data.mining_difficulty,
                'projected_yield_apy': self.market_data.projected_yield_apy
            },
            'token_metrics': {
                'dino': {
                    'circulating_supply': self.market_data.circulating_dinos,
                    'price_usd': self.market_data.current_dino_price_usd,
                    'market_cap_usd': round(total_dino_value, 2),
                    'use_case': 'Torrent download completion rewards'
                },
                'croc': {
                    'circulating_supply': self.market_data.circulating_crocs,
                    'price_usd': self.market_data.current_croc_price_usd,
                    'market_cap_usd': round(total_croc_value, 2),
                    'use_case': 'URL download completion rewards'
                },
                'gat': {
                    'circulating_supply': round(self.market_data.circulating_gat, 2),
                    'price_usd': self.market_data.current_gat_price_usd,
                    'market_cap_usd': round(total_gat_value, 2),
                    'use_case': 'Premium bonus rewards and green eggs'
                }
            },
            'mining_stats': {
                'total_bandwidth_mined_mb': round(self.market_data.total_bandwidth_mined_mb, 2),
                'total_active_miners': self.market_data.total_miners,
                'average_daily_volume_usd': round(self.market_data.daily_volume_usd, 2)
            },
            'economics': {
                'halving_schedule': self._get_halving_schedule(),
                'supply_inflation_rate': self._calculate_inflation_rate(),
                'mining_rewards_per_block': self._get_current_block_rewards()
            }
        }
    
    def trigger_halving_event(self) -> Dict[str, Any]:
        """Trigger a POBW halving event"""
        old_epoch = self.market_data.current_epoch
        self.market_data.current_epoch += 1
        
        # Increase difficulty and adjust prices
        self.market_data.mining_difficulty *= 1.5
        
        # Price appreciation due to reduced supply
        self.market_data.current_dino_price_usd *= 1.8  # 80% price increase
        self.market_data.current_croc_price_usd *= 1.8
        self.market_data.current_gat_price_usd *= 1.5   # 50% increase for GAT
        
        # Reset halving countdown
        self.market_data.blocks_until_halving = 210000 * self.market_data.current_epoch
        
        # Reduce projected yield as rewards halve
        self.market_data.projected_yield_apy *= 0.7  # 30% reduction in APY
        
        halving_info = {
            'event': 'POBW_HALVING',
            'old_epoch': old_epoch,
            'new_epoch': self.market_data.current_epoch,
            'new_mining_difficulty': self.market_data.mining_difficulty,
            'new_prices': {
                'dino_usd': self.market_data.current_dino_price_usd,
                'croc_usd': self.market_data.current_croc_price_usd,
                'gat_usd': self.market_data.current_gat_price_usd
            },
            'new_projected_apy': self.market_data.projected_yield_apy,
            'timestamp': time.time()
        }
        
        # Save halving event to market history
        self._save_market_snapshot()
        
        logger.info("🎉 POBW HALVING EVENT TRIGGERED! 🎉")
        logger.info(f"📈 Epoch {old_epoch} → {self.market_data.current_epoch}")
        logger.info(f"💰 New DINO price: ${self.market_data.current_dino_price_usd:.3f}")
        logger.info(f"💰 New CROC price: ${self.market_data.current_croc_price_usd:.3f}")
        logger.info(f"💰 New GAT price: ${self.market_data.current_gat_price_usd:.3f}")
        logger.info(f"⛏️ New mining difficulty: {self.market_data.mining_difficulty:.2f}x")
        
        return halving_info
    
    def _update_market_data(self):
        """Update market data based on current activity"""
        # Update total miners count
        self.market_data.total_miners = len(self.wallet_providers)
        
        # Calculate total bandwidth mined
        total_bandwidth = 0.0
        for provider in self.wallet_providers.values():
            # Estimate bandwidth from downloads (approximate)
            total_bandwidth += provider.downloads_completed * 100.0  # Assume 100MB per download average
        
        self.market_data.total_bandwidth_mined_mb = total_bandwidth
        
        # Simulate daily volume (5% of market cap)
        self.market_data.daily_volume_usd = self.market_data.market_cap_usd * 0.05
        
        # Countdown to halving
        if self.market_data.blocks_until_halving > 0:
            self.market_data.blocks_until_halving -= 1
    
    def _get_halving_schedule(self) -> List[Dict[str, Any]]:
        """Get the POBW halving schedule"""
        schedule = []
        base_reward = {'dino': 50, 'croc': 25, 'gat': 5}
        
        for epoch in range(1, 11):
            schedule.append({
                'epoch': epoch,
                'dino_reward': base_reward['dino'] / (2 ** (epoch - 1)),
                'croc_reward': base_reward['croc'] / (2 ** (epoch - 1)),
                'gat_reward': base_reward['gat'] / (2 ** (epoch - 1)),
                'blocks_in_epoch': 210000 * epoch
            })
        
        return schedule
    
    def _calculate_inflation_rate(self) -> float:
        """Calculate current supply inflation rate"""
        total_supply = self.market_data.circulating_dinos + self.market_data.circulating_crocs
        if total_supply == 0:
            return 0.0
        
        # Approximate annual inflation based on current mining rate
        daily_new_supply = total_supply * 0.001  # 0.1% daily increase (example)
        annual_inflation = (daily_new_supply * 365) / total_supply * 100
        
        return round(annual_inflation, 2)
    
    def _get_current_block_rewards(self) -> Dict[str, float]:
        """Get current block reward amounts"""
        epoch = self.market_data.current_epoch
        return {
            'dino_per_torrent': 50.0 / (2 ** (epoch - 1)),
            'croc_per_url': 25.0 / (2 ** (epoch - 1)),
            'gat_per_green_egg': 5.0 / (2 ** (epoch - 1))
        }
    
    def _save_wallet_provider(self, provider: WalletEggProvider):
        """Save wallet provider data to database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT OR REPLACE INTO wallet_egg_providers
                (wallet_address, client_id, client_key_id, total_dinos_earned,
                 total_crocs_earned, total_gat_earned, downloads_completed,
                 torrents_completed, urls_completed, last_reward_timestamp,
                 first_reward_timestamp, reward_history)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                provider.wallet_address, provider.client_id, provider.client_key_id,
                provider.total_dinos_earned, provider.total_crocs_earned, provider.total_gat_earned,
                provider.downloads_completed, provider.torrents_completed, provider.urls_completed,
                provider.last_reward_timestamp, provider.first_reward_timestamp,
                json.dumps(provider.reward_history)
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Failed to save wallet provider: {e}")
    
    def _save_reward_transaction(self, wallet_address: str, client_id: str, reward_record: Dict[str, Any]):
        """Save individual reward transaction"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            transaction_id = hashlib.md5(
                f"{wallet_address}:{reward_record['timestamp']}:{reward_record['download_hash']}".encode()
            ).hexdigest()
            
            cursor.execute("""
                INSERT OR IGNORE INTO reward_transactions
                (transaction_id, wallet_address, client_id, download_hash,
                 reward_type, reward_amount, download_type, download_size_mb,
                 timestamp, usd_value_at_time)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                transaction_id, wallet_address, client_id, reward_record['download_hash'],
                reward_record['reward_type'], reward_record['reward_amount'],
                reward_record['download_type'], reward_record['download_size_mb'],
                reward_record['timestamp'], reward_record['usd_value']
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Failed to save reward transaction: {e}")
    
    def _save_market_snapshot(self):
        """Save market data snapshot to database"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO market_cap_history
                (timestamp, current_epoch, circulating_dinos, circulating_crocs,
                 circulating_gat, dino_price_usd, croc_price_usd, gat_price_usd,
                 market_cap_usd, daily_volume_usd, total_bandwidth_mined_mb,
                 total_miners, mining_difficulty, projected_yield_apy)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                time.time(), self.market_data.current_epoch,
                self.market_data.circulating_dinos, self.market_data.circulating_crocs,
                self.market_data.circulating_gat, self.market_data.current_dino_price_usd,
                self.market_data.current_croc_price_usd, self.market_data.current_gat_price_usd,
                self.market_data.market_cap_usd, self.market_data.daily_volume_usd,
                self.market_data.total_bandwidth_mined_mb, self.market_data.total_miners,
                self.market_data.mining_difficulty, self.market_data.projected_yield_apy
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Failed to save market snapshot: {e}")


if __name__ == "__main__":
    # Demo wallet economics system
    print("💰 POBW Wallet Economics Demo")
    print("=" * 50)
    
    wallet_economics = POBWWalletEconomics()
    
    # Demo wallet linking
    demo_wallets = [
        ("0xABC123...", "client_alice_12345", "key_alice"),
        ("0xDEF456...", "client_bob_67890", "key_bob"),
        ("0xGHI789...", "client_charlie_11111", "key_charlie")
    ]
    
    for wallet, client_id, key_id in demo_wallets:
        wallet_economics.link_wallet_to_client(wallet, client_id, key_id)
    
    # Simulate rewards
    for i, (wallet, client_id, key_id) in enumerate(demo_wallets):
        # Distribute various rewards
        wallet_economics.distribute_egg_reward_to_wallet(
            wallet, 'DINO', 5 + i * 2, f'torrent_hash_{i}', 'torrent', 500.0 + i * 100
        )
        wallet_economics.distribute_egg_reward_to_wallet(
            wallet, 'CROC', 3 + i, f'url_hash_{i}', 'url', 150.0 + i * 50
        )
        if i == 1:  # Give GAT bonus to one wallet
            wallet_economics.distribute_egg_reward_to_wallet(
                wallet, 'GAT', 2, f'green_egg_hash_{i}', 'url', 800.0
            )
    
    # Show wallet summaries
    print("\n💳 Wallet Earnings Summaries:")
    for wallet, _, _ in demo_wallets:
        summary = wallet_economics.get_wallet_earnings_summary(wallet)
        if summary:
            print(f"\n{wallet}:")
            print(f"  🦕 DINOs: {summary['token_balances']['dinos']}")
            print(f"  🐊 CROCs: {summary['token_balances']['crocs']}")
            print(f"  🟢 GAT: {summary['token_balances']['gat']}")
            print(f"  💰 Current Value: ${summary['usd_values']['current_total_value']}")
            print(f"  📈 Projected Annual Yield: ${summary['yield_metrics']['projected_annual_yield_usd']}")
    
    # Show market overview
    print("\n📊 POBW Market Overview:")
    market = wallet_economics.get_pobw_market_overview()
    print(f"Market Cap: ${market['market_overview']['total_market_cap_usd']}")
    print(f"Current Epoch: {market['market_overview']['current_epoch']}")
    print(f"DINO Price: ${market['token_metrics']['dino']['price_usd']}")
    print(f"CROC Price: ${market['token_metrics']['croc']['price_usd']}")
    print(f"GAT Price: ${market['token_metrics']['gat']['price_usd']}")
    
    # Simulate halving event
    print("\n🎉 Triggering Halving Event...")
    halving_info = wallet_economics.trigger_halving_event()
    print(f"New Epoch: {halving_info['new_epoch']}")
    print(f"New DINO Price: ${halving_info['new_prices']['dino_usd']:.3f}")
    print(f"New CROC Price: ${halving_info['new_prices']['croc_usd']:.3f}")
    print(f"New GAT Price: ${halving_info['new_prices']['gat_usd']:.3f}")