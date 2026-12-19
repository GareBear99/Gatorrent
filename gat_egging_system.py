#!/usr/bin/env python3
"""
Gatorrent Egging System
Gamified bandwidth contribution system where users earn GAT coins through
hash-backed contribution ratios and egg completion mechanics.
"""

import time
import hashlib
import json
import random
from datetime import datetime, timedelta
from typing import List, Dict, Optional

from gatorrent_common import save_secret_json


class GATEgg:
    """Represents a single contribution egg that can evolve into a croc"""

    def __init__(self, contributor_id: str, contribution_mbps: float, target_ratio: float = 1.0):
        self.egg_id = self.generate_egg_id()
        self.contributor_id = contributor_id
        self.contribution_mbps = contribution_mbps
        self.target_ratio = target_ratio  # MB contributed / MB target
        self.current_ratio = 0.0
        self.created_at = time.time()
        self.upload_timestamp = time.time()  # Server upload timestamp for ordering
        self.hash_proof = self.generate_hash_proof()
        self.is_completed = False
        self.gat_reward = self.calculate_gat_reward()

        # Evolution system
        self.evolution_stage = "egg"  # egg -> croc -> dino (for seeding eggs)
        self.egg_type = "download"  # "download" or "seeding"
        self.downloads_helped = 0  # Number of downloads this egg helped complete
        self.hash_contributions = []  # List of download hashes this egg helped with
        self.usage_probability = 0.0  # Likelihood of being used by others
        self.crack_count = 0  # How many times others cracked this egg
        self.final_contribution_flag = False  # Was this the final egg that completed a download?

        # Maturity system
        self.maturity_level = 0.0  # Growth level for evolution

        # External redemption system
        self.is_hatched = False  # Has this egg evolved (croc/dino)?
        self.hatch_hash = None  # Cryptographic hash when egg hatches
        self.validation_key = None  # Secret key needed for external redemption
        self.redemption_status = "none"  # none -> pending -> claimed -> blockchain_confirmed
        self.external_wallet_address = None  # Wallet that claimed this
        self.blockchain_tx_hash = None  # Transaction hash on blockchain
        self.redemption_timestamp = None  # When it was redeemed externally

    def generate_egg_id(self) -> str:
        """Generate unique egg ID"""
        timestamp = str(time.time())
        random_data = str(random.randint(100000, 999999))
        return hashlib.sha256(f"egg_{timestamp}_{random_data}".encode()).hexdigest()[:16]

    def generate_hash_proof(self) -> str:
        """Generate cryptographic proof of contribution"""
        data = f"{self.contributor_id}_{self.contribution_mbps}_{self.target_ratio}_{self.created_at}"
        return hashlib.sha256(data.encode()).hexdigest()

    def calculate_gat_reward(self) -> float:
        """Calculate GAT coin reward based on contribution"""
        # Base reward: 0.1 GAT per Mbps contributed
        # Bonus for higher ratios and longer duration
        base_reward = self.contribution_mbps * 0.1
        ratio_bonus = min(self.target_ratio * 0.05, 0.5)  # Max 0.5 bonus
        return base_reward + ratio_bonus

    def update_ratio(self, bytes_contributed: int) -> bool:
        """Update contribution ratio and check completion"""
        target_bytes = self.target_ratio * 1024 * 1024  # Convert to bytes
        self.current_ratio = bytes_contributed / target_bytes

        if self.current_ratio >= 1.0 and not self.is_completed:
            self.is_completed = True
            self.calculate_usage_probability()
            return True  # Egg completed!
        return False

    def calculate_usage_probability(self):
        """Calculate how likely this egg is to be used for downloads"""
        # Base probability based on contribution amount
        base_prob = min(self.contribution_mbps / 10.0, 0.8)  # Max 80% from contribution

        # Bonus for higher ratios
        ratio_bonus = min(self.target_ratio * 0.1, 0.15)  # Max 15% bonus

        # Age factor (newer eggs have slight advantage)
        age_hours = (time.time() - self.created_at) / 3600
        age_factor = max(0.05, 0.2 - (age_hours * 0.01))  # Decreases over time

        self.usage_probability = min(base_prob + ratio_bonus + age_factor, 0.95)  # Max 95%

    def help_download(self, download_hash: str, contribution_amount: float) -> bool:
        """Help complete someone's download hash - potential evolution trigger"""
        if self.evolution_stage == "egg" and self.is_completed:
            self.hash_contributions.append({
                'download_hash': download_hash,
                'contribution': contribution_amount,
                'timestamp': time.time()
            })
            del self.hash_contributions[:-1000]  # bounded history
            self.downloads_helped += 1
            self.maturity_level += 0.1 * contribution_amount  # Grow based on contribution

            # Evolution condition: help enough downloads
            if self.downloads_helped >= 3 and self.maturity_level >= 1.0:
                self.evolve_to_croc()
                return True  # Successfully evolved!

        elif self.evolution_stage == "croc" and self.downloads_helped >= 10:
            # Master croc evolution
            if self.maturity_level >= 5.0:
                self.evolve_to_master_croc()
                return True

        return False

    def evolve_to_croc(self):
        """Evolve download egg into a croc (crocodile)"""
        if self.egg_type == "download" and self.final_contribution_flag:
            self.evolution_stage = "croc"
            self.gat_reward *= 2.0  # Double the GAT reward
            self.is_hatched = True
            self.generate_hatch_credentials()
            return True
        return False

    def evolve_to_dino(self):
        """Evolve seeding egg into a dino (dinosaur)"""
        if self.egg_type == "seeding" and self.final_contribution_flag:
            self.evolution_stage = "dino"
            # Dino gets DINO tokens instead of GAT
            self.dino_reward = self.gat_reward * 1.5  # 50% more value in DINO tokens
            self.is_hatched = True
            self.generate_hatch_credentials()
            return True
        return False

    def generate_hatch_credentials(self):
        """Generate hash and validation key for external redemption"""
        import secrets

        # Generate validation key (secret)
        self.validation_key = secrets.token_hex(32)  # 64-character hex string

        # Generate hatch hash (public identifier)
        hatch_data = f"{self.egg_id}_{self.contributor_id}_{self.evolution_stage}_{time.time()}_{self.validation_key}"
        self.hatch_hash = hashlib.sha256(hatch_data.encode()).hexdigest()

        # Set initial redemption status
        self.redemption_status = "pending"

        # Automatically save to wallet config for redemption
        self.save_to_wallet_config()

    def validate_redemption_key(self, provided_key: str) -> bool:
        """Validate if provided key matches the validation key"""
        return self.validation_key == provided_key and self.redemption_status == "pending"

    def mark_as_claimed(self, wallet_address: str, tx_hash: str = None) -> bool:
        """Mark egg as claimed by external wallet"""
        if self.redemption_status == "pending":
            self.redemption_status = "claimed"
            self.external_wallet_address = wallet_address
            self.blockchain_tx_hash = tx_hash
            self.redemption_timestamp = time.time()
            return True
        return False

    def confirm_blockchain_transaction(self, tx_hash: str) -> bool:
        """Confirm transaction on blockchain"""
        if self.redemption_status == "claimed":
            self.redemption_status = "blockchain_confirmed"
            self.blockchain_tx_hash = tx_hash
            return True
        return False

    def save_to_wallet_config(self):
        """Save hatching credentials to wallet config for automatic redemption"""
        import os

        # Path to wallet config
        wallet_config_path = os.path.join(
            os.path.dirname(__file__), "GAT_Coin", "wallet_config.json"
        )

        try:
            # Load existing config or create new one
            if os.path.exists(wallet_config_path):
                with open(wallet_config_path, 'r') as f:
                    config = json.load(f)
            else:
                config = {
                    "wallet_address": "",
                    "pending_hatchings": {},
                    "redeemed_hatchings": [],
                    "last_sync": 0,
                    "auto_clear_redeemed": True,
                    # Phase 7: no backup_keys store — cleared keys are not
                    # retained (D2 default). Redemption records live in
                    # redeemed_hatchings; the keys themselves are gone.
                }

            # Determine token amount based on evolution stage
            if hasattr(self, 'dino_reward') and self.evolution_stage == "dino":
                token_amount = self.dino_reward
            else:
                token_amount = self.gat_reward

            # Add this hatching to pending
            config["pending_hatchings"][self.hatch_hash] = {
                "validation_key": self.validation_key,
                "creature_type": self.evolution_stage,
                "amount": token_amount,
                "timestamp": time.time(),
                "status": "pending",
                "contributor_id": self.contributor_id,
                "egg_id": self.egg_id
            }

            # Phase 7: drop any retained cleared keys carried over from
            # older files — they must not survive a re-save.
            config.pop("backup_keys", None)

            # Ensure directory exists
            os.makedirs(os.path.dirname(wallet_config_path), exist_ok=True)

            # Save updated config (atomic write, mode 0600 — it holds keys).
            save_secret_json(wallet_config_path, config)

            print(f"🔑 Saved hatching key to wallet: {self.hatch_hash[:8]}... ({self.evolution_stage})")

        except Exception as e:
            print(f"❌ Failed to save hatching key to wallet config: {e}")

    def get_evolution_emoji(self) -> str:
        """Get emoji representation of current evolution stage"""
        if self.evolution_stage == "egg":
            return "🥚"
        elif self.evolution_stage == "croc":
            return "🐊"
        elif self.evolution_stage == "master_croc":
            return "👑🐊"
        return "❓"

    def to_dict(self) -> Dict:
        """Convert egg to dictionary for storage/transmission"""
        return {
            'egg_id': self.egg_id,
            'contributor_id': self.contributor_id,
            'contribution_mbps': self.contribution_mbps,
            'target_ratio': self.target_ratio,
            'current_ratio': self.current_ratio,
            'created_at': self.created_at,
            'upload_timestamp': self.upload_timestamp,
            'hash_proof': self.hash_proof,
            'is_completed': self.is_completed,
            'gat_reward': self.gat_reward,
            'evolution_stage': self.evolution_stage,
            'downloads_helped': self.downloads_helped,
            'usage_probability': self.usage_probability,
            'maturity_level': self.maturity_level,
            'hash_contributions': self.hash_contributions
        }


class GATEggingSystem:
    """Main Gatorrent Egging system manager"""

    def __init__(self, user_id: str):
        self.user_id = user_id

        # Token balances
        self.gat_balance = 0.0  # GAT tokens from download eggs/crocs
        self.dino_balance = 0.0  # DINO tokens from seeding eggs/dinos
        self.governance_balance = 0.0  # GATGOV governance tokens

        # Staking system
        self.staked_crocs: List[GATEgg] = []  # Crocs staked for governance
        self.staked_dinos: List[GATEgg] = []  # Dinos staked for governance
        self.staking_rewards_accumulated = 0.0  # GATGOV rewards from staking
        self.staking_start_time = 0.0  # When staking began
        self.last_reward_claim = 0.0  # Last time rewards were claimed

        # Egg collections
        self.active_eggs: List[GATEgg] = []
        self.completed_eggs: List[GATEgg] = []
        self.hatched_crocs: List[GATEgg] = []  # Crocs from download eggs
        self.hatched_dinos: List[GATEgg] = []  # Dinos from seeding eggs

        # Statistics
        self.eggs_cracked = 0  # Eggs others cracked
        self.crocs_hatched = 0  # Download eggs that became crocs
        self.dinos_hatched = 0  # Seeding eggs that became dinos
        self.total_contribution_bytes = 0

        # Network statistics
        self.network_egg_pool_size = 0
        self.network_total_gat_distributed = 0.0
        self.network_crack_rate = 0.0  # Eggs cracked per hour

    def create_egg(self, contribution_mbps: float, duration_hours: float = 1.0) -> GATEgg:
        """Create a new contribution egg"""
        target_ratio = contribution_mbps * duration_hours * 3600 / (1024 * 1024)  # Convert to MB
        egg = GATEgg(self.user_id, contribution_mbps, target_ratio)
        self.active_eggs.append(egg)

        return egg

    def update_contribution(self, bytes_contributed: int):
        """Update contribution progress for all active eggs"""
        self.total_contribution_bytes += bytes_contributed

        newly_completed = []
        for egg in self.active_eggs:
            if egg.update_ratio(bytes_contributed):
                newly_completed.append(egg)

        # Move completed eggs
        for egg in newly_completed:
            self.active_eggs.remove(egg)
            self.completed_eggs.append(egg)
            del self.completed_eggs[:-1000]  # bounded history: newest 1000 kept
            self.gat_balance += egg.gat_reward

    def crack_egg(self, boost_usage_mbps: float) -> float:
        """Crack eggs by using network boost - client-side preparation only"""
        # Client-side cracking is just preparation - server handles actual order
        if not self.completed_eggs:
            return 0.0

        # Calculate cracking power based on boost usage
        crack_power = boost_usage_mbps * 0.1  # 10% of boost usage as crack power

        # Sort completed eggs by creation timestamp for accurate ordering
        sorted_eggs = sorted(self.completed_eggs, key=lambda x: x.created_at)

        # Calculate potential cracking value (server will validate actual order)
        potential_cracked_value = 0.0
        eggs_marked_for_cracking = []

        for egg in sorted_eggs:
            if crack_power >= egg.gat_reward:
                crack_power -= egg.gat_reward
                potential_cracked_value += egg.gat_reward
                eggs_marked_for_cracking.append(egg)
                # Mark egg as "cracking attempted" but don't remove yet
                egg.cracking_attempted = True
                egg.crack_attempt_timestamp = time.time()

        return potential_cracked_value

    def get_egg_statistics(self) -> Dict:
        """Get comprehensive egg statistics"""
        active_gat_value = sum(egg.gat_reward for egg in self.active_eggs)
        completed_gat_value = sum(egg.gat_reward for egg in self.completed_eggs)
        pending_staking_rewards = self.calculate_staking_rewards()

        return {
            'gat_balance': self.gat_balance,
            'dino_balance': self.dino_balance,
            'governance_balance': self.governance_balance,
            'active_eggs': len(self.active_eggs),
            'completed_eggs': len(self.completed_eggs),
            'hatched_crocs': len(self.hatched_crocs),
            'hatched_dinos': len(self.hatched_dinos),
            'staked_crocs': len(self.staked_crocs),
            'staked_dinos': len(self.staked_dinos),
            'eggs_cracked': self.eggs_cracked,
            'crocs_hatched': self.crocs_hatched,
            'dinos_hatched': self.dinos_hatched,
            'active_gat_value': active_gat_value,
            'completed_gat_value': completed_gat_value,
            'pending_staking_rewards': pending_staking_rewards,
            'total_contribution_mb': self.total_contribution_bytes / (1024 * 1024),
            'avg_egg_completion_rate': self.calculate_completion_rate()
        }

    def stake_croc(self, croc: GATEgg) -> bool:
        """Stake a croc for governance rewards"""
        if croc.evolution_stage == "croc" and croc in self.hatched_crocs:
            self.staked_crocs.append(croc)
            self.hatched_crocs.remove(croc)
            if self.staking_start_time == 0.0:
                self.staking_start_time = time.time()
            return True
        return False

    def stake_dino(self, dino: GATEgg) -> bool:
        """Stake a dino for governance rewards"""
        if dino.evolution_stage == "dino" and dino in self.hatched_dinos:
            self.staked_dinos.append(dino)
            self.hatched_dinos.remove(dino)
            if self.staking_start_time == 0.0:
                self.staking_start_time = time.time()
            return True
        return False

    def calculate_staking_rewards(self) -> float:
        """Calculate pending staking rewards at 38% APR"""
        if not (self.staked_crocs or self.staked_dinos) or self.staking_start_time == 0.0:
            return 0.0

        # Calculate staking power (crocs = 1x, dinos = 2x multiplier)
        staking_power = len(self.staked_crocs) + (len(self.staked_dinos) * 2.0)

        # Time since last claim or stake start
        last_claim = max(self.last_reward_claim, self.staking_start_time)
        time_staked = time.time() - last_claim

        # Calculate rewards: 38% APR based on staking power
        annual_reward_rate = 0.38  # 38%
        base_reward_per_unit = 10.0  # Base GATGOV per staking unit per year

        seconds_per_year = 365.25 * 24 * 3600
        reward_rate_per_second = (annual_reward_rate * base_reward_per_unit) / seconds_per_year

        pending_rewards = staking_power * reward_rate_per_second * time_staked
        return pending_rewards

    def claim_staking_rewards(self) -> float:
        """Claim accumulated staking rewards"""
        pending = self.calculate_staking_rewards()
        if pending > 0:
            self.staking_rewards_accumulated += pending
            self.governance_balance += pending
            self.last_reward_claim = time.time()
        return pending

    def calculate_completion_rate(self) -> float:
        """Calculate average egg completion rate"""
        if not self.active_eggs:
            return 0.0

        total_progress = sum(egg.current_ratio for egg in self.active_eggs)
        return total_progress / len(self.active_eggs)

    def get_network_stats(self) -> Dict:
        """Get network-wide egging statistics"""
        return {
            'network_egg_pool': self.network_egg_pool_size,
            'network_gat_distributed': self.network_total_gat_distributed,
            'network_crack_rate': self.network_crack_rate,
            'your_contribution_rank': self.calculate_user_rank()
        }

    def calculate_user_rank(self) -> str:
        """Calculate user's contribution rank"""
        if self.eggs_cracked >= 100:
            return "🥇 Egg Master"
        elif self.eggs_cracked >= 50:
            return "🥈 Egg Cracker Pro"
        elif self.eggs_cracked >= 20:
            return "🥉 Egg Cracker"
        elif self.eggs_cracked >= 5:
            return "🐣 Egg Apprentice"
        else:
            return "🥚 New Egg"

    def save_to_config(self) -> Dict:
        """Save egging system state to config"""
        return {
            'gat_balance': self.gat_balance,
            'eggs_cracked': self.eggs_cracked,
            'total_contribution_bytes': self.total_contribution_bytes,
            'active_eggs': [egg.to_dict() for egg in self.active_eggs],
            'completed_eggs': [egg.to_dict() for egg in self.completed_eggs]
        }

    def load_from_config(self, config: Dict):
        """Load egging system state from config"""
        self.gat_balance = config.get('gat_balance', 0.0)
        self.eggs_cracked = config.get('eggs_cracked', 0)
        self.total_contribution_bytes = config.get('total_contribution_bytes', 0)

        # Load eggs (simplified - would need full reconstruction in real implementation)
        self.active_eggs = []
        self.completed_eggs = []


class GATCoinSystem:
    """GAT Coin cryptocurrency system for rewards"""

    def __init__(self):
        # Canonical supplies only. Nothing is deployed and there is no market price.
        self.target_market_cap = 0.0  # not deployed; no market price
        self.initial_supply = 10_500_000.0  # canonical GAT supply
        self.total_supply = self.initial_supply
        self.circulation = self.initial_supply
        self.exchange_rate_usd = 0.0  # not deployed; no market price
        self.transaction_history = []

        # DINO: canonical supply, in-platform credit only until deployment.
        self.dino_target_market_cap = 0.0  # not deployed; no market price
        self.dino_total_supply = 2_100_000.0  # canonical DINO supply
        self.dino_circulation = self.dino_total_supply
        self.dino_exchange_rate_usd = 0.0  # not deployed; no market price
        self.dino_market_cap = self.dino_target_market_cap

        # GAT is the governance token (canonical supply above).
        self.governance_market_cap = 0.0  # GAT is governance; not deployed, no market price
        self.governance_total_supply = 10_500_000.0  # canonical GAT supply
        self.governance_circulation = self.governance_total_supply
        self.governance_exchange_rate_usd = 0.0  # not deployed; no market price
        self.governance_staking_apr = 0.0  # no staking return is offered

        # Halving mechanics
        self.gat_max_supply = 10_500_000.0  # canonical GAT supply
        self.dino_max_supply = 2_100_000.0  # canonical DINO supply
        self.current_halving_epoch = 0
        self.blocks_until_halving = 210_000  # Similar to Bitcoin
        self.reward_multiplier = 1.0  # Starts at 1x, halves each epoch

    def mint_coins(self, amount: float, recipient: str, reason: str) -> str:
        """Mint new GAT coins for rewards"""
        self.total_supply += amount
        self.circulation += amount

        transaction = {
            'type': 'mint',
            'amount': amount,
            'recipient': recipient,
            'reason': reason,
            'timestamp': time.time(),
            'tx_hash': self.generate_tx_hash(amount, recipient, reason)
        }

        self.transaction_history.append(transaction)
        del self.transaction_history[:-1000]  # bounded history: newest 1000 kept
        return transaction['tx_hash']

    def transfer_coins(self, from_user: str, to_user: str, amount: float) -> str:
        """Transfer GAT coins between users"""
        transaction = {
            'type': 'transfer',
            'from': from_user,
            'to': to_user,
            'amount': amount,
            'timestamp': time.time(),
            'tx_hash': self.generate_tx_hash(amount, to_user, f"transfer_from_{from_user}")
        }

        self.transaction_history.append(transaction)
        del self.transaction_history[:-1000]  # bounded history: newest 1000 kept
        return transaction['tx_hash']

    def generate_tx_hash(self, amount: float, recipient: str, reason: str) -> str:
        """Generate transaction hash"""
        data = f"{amount}_{recipient}_{reason}_{time.time()}"
        return hashlib.sha256(data.encode()).hexdigest()[:16]

    def get_coin_stats(self) -> Dict:
        """Get GAT and DINO coin statistics"""
        return {
            # GAT Token Stats
            'gat_total_supply': self.total_supply,
            'gat_circulation': self.circulation,
            'gat_exchange_rate_usd': self.exchange_rate_usd,
            'gat_market_cap_usd': self.target_market_cap,

            # DINO Token Stats
            'dino_total_supply': self.dino_total_supply,
            'dino_circulation': self.dino_circulation,
            'dino_exchange_rate_usd': self.dino_exchange_rate_usd,
            'dino_market_cap_usd': self.dino_market_cap,

            # Combined Stats
            'combined_market_cap': self.target_market_cap + self.dino_market_cap,
            'total_transactions': len(self.transaction_history)
        }


# Example usage and testing
if __name__ == "__main__":
    # Create egging system for a user
    egging_system = GATEggingSystem("user_123")

    # Create some eggs
    egg1 = egging_system.create_egg(1.5, 2.0)  # 1.5 Mbps for 2 hours
    egg2 = egging_system.create_egg(0.8, 1.5)  # 0.8 Mbps for 1.5 hours

    print("🥚 Created eggs:")
    print(f"Egg 1: {egg1.egg_id} - {egg1.gat_reward:.2f} GAT reward")
    print(f"Egg 2: {egg2.egg_id} - {egg2.gat_reward:.2f} GAT reward")

    # Simulate contribution progress
    egging_system.update_contribution(50 * 1024 * 1024)  # 50 MB contributed

    # Simulate using boost (cracking eggs)
    cracked_value = egging_system.crack_egg(2.0)  # Using 2.0 Mbps boost

    print(f"\n💰 GAT Balance: {egging_system.gat_balance:.2f}")
    print(f"🔨 Cracked value: {cracked_value:.2f}")

    # Get statistics
    stats = egging_system.get_egg_statistics()
    print(f"\n📊 Statistics:")
    for key, value in stats.items():
        print(f"   {key}: {value}")