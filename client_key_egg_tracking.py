#!/usr/bin/env python3
"""
Client Key-Based Egg Tracking System
Manages client keys, egg distribution, hash verification, and website linking
"""

import json
import time
import hashlib
import uuid
import os
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, asdict
import logging
from gatorrent_common import STATE_HOME, save_secret_json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Bounds (2026-12-12 waste audit): every persisted list/dict here was
# append-forever and whole-file-rewritten on each event. Caps keep the
# most recent history; identity keys are never evicted (dropping a key
# loses the identity, and a single-user client holds ~1).
MAX_DOWNLOAD_COMPLETIONS = 5000
MAX_VPS_CONTRIBUTIONS = 5000
MAX_EGG_TRACKERS = 10000
MAX_HASH_CHAIN = 16
MAX_EGGS_PER_COMPLETION = 1000
MAX_LOAD_BYTES = 32 * 1024 * 1024


def _atomic_write_json(path, data):
    """tmp + fsync + os.replace: a crash cannot tear the only copy."""
    import secrets as _secrets
    tmp = path + "." + _secrets.token_hex(6) + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise

@dataclass
class ClientKey:
    """Represents a client's unique identification key"""
    key_id: str
    client_id: str
    public_hash: str
    private_hash: str
    created_at: float
    website_linked: bool = False
    website_session_id: Optional[str] = None
    total_eggs_provided: int = 0
    total_eggs_received: int = 0
    reputation_score: float = 1.0
    wallet_address: Optional[str] = None
    wallet_linked_at: Optional[float] = None

@dataclass
class EggTracker:
    """Tracks an egg's complete lifecycle with hash verification"""
    egg_id: str
    egg_hash: str
    creator_client_key: str
    egg_type: str  # 'CROC' or 'DINO'
    gat_value: float
    creation_timestamp: float
    download_url: str
    download_type: str  # 'torrent', 'media', 'playlist'
    status: str  # 'created', 'consumed', 'distributed'
    consumer_client_key: Optional[str] = None
    consumption_timestamp: Optional[float] = None
    distribution_hash: Optional[str] = None
    hash_chain: List[str] = None

    def __post_init__(self):
        if self.hash_chain is None:
            self.hash_chain = [self.egg_hash]

@dataclass
class DownloadCompletion:
    """Records download completion with egg distribution details"""
    download_id: str
    completion_hash: str
    url: str
    download_type: str
    total_size_mb: float
    completion_timestamp: float
    eggs_consumed: List[str]  # List of egg_ids used
    crocs_distributed: int
    dinos_distributed: int
    recipient_keys: List[str]  # Client keys receiving eggs
    vps_contribution: float  # 11.33% contribution amount

class ClientKeyEggTracker:
    """Main class managing client keys and egg distribution"""

    def __init__(self, storage_path: str = None):
        # Single state home (was os.getcwd() -- forked state by launch dir).
        self.storage_path = storage_path or str(STATE_HOME / "egg_tracking_data")
        os.makedirs(self.storage_path, exist_ok=True)

        # Storage files
        self.client_keys_file = os.path.join(self.storage_path, "client_keys.json")
        self.egg_tracker_file = os.path.join(self.storage_path, "egg_tracking.json")
        self.download_completions_file = os.path.join(self.storage_path, "download_completions.json")
        self.vps_contributions_file = os.path.join(self.storage_path, "vps_contributions.json")

        # Load existing data
        self.client_keys: Dict[str, ClientKey] = self._load_client_keys()
        self.egg_trackers: Dict[str, EggTracker] = self._load_egg_trackers()
        self.download_completions: List[DownloadCompletion] = self._load_download_completions()
        self.vps_contributions: List[Dict] = self._load_vps_contributions()

        logger.info(f"Client Key Egg Tracker initialized: {len(self.client_keys)} keys, {len(self.egg_trackers)} eggs tracked")

    def generate_client_key(self, client_id: str) -> ClientKey:
        """Generate a new client key with hash verification"""
        key_id = str(uuid.uuid4())
        timestamp = time.time()

        # Generate public hash (shareable)
        public_data = f"{client_id}:{key_id}:{timestamp}"
        public_hash = hashlib.sha256(public_data.encode()).hexdigest()

        # Generate private hash (for verification)
        private_data = f"{public_data}:{uuid.uuid4()}:{os.urandom(32).hex()}"
        private_hash = hashlib.sha512(private_data.encode()).hexdigest()

        client_key = ClientKey(
            key_id=key_id,
            client_id=client_id,
            public_hash=public_hash,
            private_hash=private_hash,
            created_at=timestamp
        )

        self.client_keys[key_id] = client_key
        self._save_client_keys()

        logger.info(f"Generated new client key: {key_id} for client: {client_id}")
        return client_key

    def link_website_session(self, key_id: str, website_session_id: str) -> bool:
        """Link a client key to a website session for egg collection"""
        if key_id not in self.client_keys:
            return False

        self.client_keys[key_id].website_linked = True
        self.client_keys[key_id].website_session_id = website_session_id
        self._save_client_keys()

        logger.info(f"Linked client key {key_id} to website session {website_session_id}")
        return True

    def create_egg_tracker(self, creator_key_id: str, egg_type: str, gat_value: float,
                          download_url: str, download_type: str) -> EggTracker:
        """Create a new egg tracker with hash verification"""
        if creator_key_id not in self.client_keys:
            raise ValueError(f"Invalid creator key: {creator_key_id}")

        egg_id = str(uuid.uuid4())
        timestamp = time.time()

        # Generate egg hash
        egg_data = f"{egg_id}:{creator_key_id}:{egg_type}:{gat_value}:{timestamp}"
        egg_hash = hashlib.sha256(egg_data.encode()).hexdigest()

        egg_tracker = EggTracker(
            egg_id=egg_id,
            egg_hash=egg_hash,
            creator_client_key=creator_key_id,
            egg_type=egg_type,
            gat_value=gat_value,
            creation_timestamp=timestamp,
            download_url=download_url,
            download_type=download_type,
            status='created'
        )

        self.egg_trackers[egg_id] = egg_tracker

        # Update creator stats
        self.client_keys[creator_key_id].total_eggs_provided += 1

        self._save_egg_trackers()
        self._save_client_keys()

        logger.info(f"Created {egg_type} egg {egg_id} by {creator_key_id} for {download_url}")
        return egg_tracker

    def consume_egg(self, egg_id: str, consumer_key_id: str) -> bool:
        """Mark an egg as consumed by a client"""
        if egg_id not in self.egg_trackers:
            return False

        if consumer_key_id not in self.client_keys:
            return False

        egg = self.egg_trackers[egg_id]
        if egg.status != 'created':
            return False

        # Update egg status
        egg.consumer_client_key = consumer_key_id
        egg.consumption_timestamp = time.time()
        egg.status = 'consumed'

        # Add to hash chain
        consumption_hash = hashlib.sha256(f"{egg.egg_hash}:{consumer_key_id}:{egg.consumption_timestamp}".encode()).hexdigest()
        self._append_hash(egg, consumption_hash)

        # Update consumer stats
        self.client_keys[consumer_key_id].total_eggs_received += 1

        self._save_egg_trackers()
        self._save_client_keys()

        logger.info(f"Egg {egg_id} consumed by {consumer_key_id}")
        return True

    def complete_download_with_distribution(self, download_id: str, url: str, download_type: str,
                                          total_size_mb: float, eggs_used: List[str]) -> DownloadCompletion:
        """Process download completion and distribute eggs to providers"""
        completion_timestamp = time.time()
        if len(eggs_used) > MAX_EGGS_PER_COMPLETION:
            logger.warning(
                f"eggs_used capped {len(eggs_used)} -> "
                f"{MAX_EGGS_PER_COMPLETION} for {download_id}")
            eggs_used = list(eggs_used[:MAX_EGGS_PER_COMPLETION])

        # Generate completion hash
        completion_data = f"{download_id}:{url}:{completion_timestamp}:{':'.join(eggs_used)}"
        completion_hash = hashlib.sha256(completion_data.encode()).hexdigest()

        # Calculate egg distribution based on download type
        if download_type in ['torrent', 'magnet']:
            # Torrents generate DINO eggs (60% split)
            dinos_per_egg = max(1, int(total_size_mb / 100))  # 1 DINO per 100MB
            crocs_per_egg = max(1, int(total_size_mb / 200))  # 1 CROC per 200MB
        else:
            # Media downloads generate CROC eggs (40% split)
            crocs_per_egg = max(1, int(total_size_mb / 50))   # 1 CROC per 50MB
            dinos_per_egg = max(1, int(total_size_mb / 150))  # 1 DINO per 150MB

        total_crocs = len(eggs_used) * crocs_per_egg
        total_dinos = len(eggs_used) * dinos_per_egg

        # Get unique provider keys from eggs used
        provider_keys = []
        _seen_providers = set()
        for egg_id in eggs_used:
            if egg_id in self.egg_trackers:
                egg = self.egg_trackers[egg_id]
                if egg.creator_client_key not in _seen_providers:
                    _seen_providers.add(egg.creator_client_key)
                    provider_keys.append(egg.creator_client_key)

                # Mark egg as distributed
                egg.status = 'distributed'
                distribution_hash = hashlib.sha256(f"{egg.egg_hash}:distributed:{completion_timestamp}".encode()).hexdigest()
                egg.distribution_hash = distribution_hash
                self._append_hash(egg, distribution_hash)

        # Calculate VPS contribution (11.33% of total egg value)
        total_gat_value = sum(self.egg_trackers[egg_id].gat_value for egg_id in eggs_used if egg_id in self.egg_trackers)
        vps_contribution = total_gat_value * 0.1133

        # Create completion record
        completion = DownloadCompletion(
            download_id=download_id,
            completion_hash=completion_hash,
            url=url,
            download_type=download_type,
            total_size_mb=total_size_mb,
            completion_timestamp=completion_timestamp,
            eggs_consumed=eggs_used,
            crocs_distributed=total_crocs,
            dinos_distributed=total_dinos,
            recipient_keys=provider_keys,
            vps_contribution=vps_contribution
        )

        self.download_completions.append(completion)
        del self.download_completions[:-1000]  # bounded history: newest 1000 kept

        # Distribute eggs to providers
        self._distribute_eggs_to_providers(provider_keys, total_crocs, total_dinos, completion_hash)

        # Record VPS contribution
        self._record_vps_contribution(vps_contribution, completion_hash, eggs_used)

        self._save_egg_trackers()
        self._save_download_completions()

        # Phase 7: no token transfer happens here — only a reputation
        # score moves. Say so; "distributed" would be a false claim.
        logger.info(f"Download {download_id} completed: {total_crocs} CROCs, {total_dinos} DINOs recorded for {len(provider_keys)} providers (reputation only — no token transfer)")
        return completion

    def _distribute_eggs_to_providers(self, provider_keys: List[str], total_crocs: int,
                                    total_dinos: int, completion_hash: str):
        """Distribute eggs to providers based on their contribution"""
        if not provider_keys:
            return

        crocs_per_provider = total_crocs // len(provider_keys)
        dinos_per_provider = total_dinos // len(provider_keys)

        for key_id in provider_keys:
            if key_id in self.client_keys:
                # Update provider's egg balance (this would integrate with actual egg system)
                client_key = self.client_keys[key_id]

                # Create distribution record
                distribution_record = {
                    "recipient_key": key_id,
                    "crocs_received": crocs_per_provider,
                    "dinos_received": dinos_per_provider,
                    "completion_hash": completion_hash,
                    "timestamp": time.time()
                }

                # Update reputation based on successful distribution
                client_key.reputation_score += 0.01 * (crocs_per_provider + dinos_per_provider)

                logger.info(f"Recorded distribution for {key_id}: {crocs_per_provider} CROCs, {dinos_per_provider} DINOs (reputation only — no token transfer)")

    def _record_vps_contribution(self, contribution_amount: float, completion_hash: str, eggs_used: List[str]):
        """Record VPS contribution with hash verification"""
        contribution_record = {
            "amount": contribution_amount,
            "completion_hash": completion_hash,
            "eggs_used": eggs_used,
            "timestamp": time.time(),
            "verification_hash": hashlib.sha256(f"{contribution_amount}:{completion_hash}:{time.time()}".encode()).hexdigest()
        }

        self.vps_contributions.append(contribution_record)
        del self.vps_contributions[:-1000]  # bounded history: newest 1000 kept
        self._save_vps_contributions()

        logger.info(f"VPS contribution recorded: {contribution_amount:.4f} GAT")

    def get_client_egg_balance(self, key_id: str) -> Dict:
        """Get a client's egg balance and statistics"""
        if key_id not in self.client_keys:
            return {}

        client_key = self.client_keys[key_id]

        # Calculate eggs provided vs received
        eggs_provided = [egg for egg in self.egg_trackers.values() if egg.creator_client_key == key_id]
        eggs_received_count = client_key.total_eggs_received

        # Calculate pending collections (for website linking)
        pending_crocs = 0
        pending_dinos = 0

        for completion in self.download_completions:
            if key_id in completion.recipient_keys:
                # Calculate this client's share
                provider_count = len(completion.recipient_keys)
                pending_crocs += completion.crocs_distributed // provider_count
                pending_dinos += completion.dinos_distributed // provider_count

        return {
            "key_id": key_id,
            "public_hash": client_key.public_hash,
            "website_linked": client_key.website_linked,
            "eggs_provided": len(eggs_provided),
            "eggs_received": eggs_received_count,
            "pending_crocs": pending_crocs,
            "pending_dinos": pending_dinos,
            "reputation_score": client_key.reputation_score,
            "total_gat_contributed": sum(egg.gat_value for egg in eggs_provided)
        }

    def get_download_completion_stats(self) -> Dict:
        """Get summary statistics for all download completions"""
        total_downloads = len(self.download_completions)
        total_crocs_distributed = sum(c.crocs_distributed for c in self.download_completions)
        total_dinos_distributed = sum(c.dinos_distributed for c in self.download_completions)
        total_vps_contribution = sum(c.vps_contribution for c in self.download_completions)

        return {
            "total_downloads_completed": total_downloads,
            "total_crocs_distributed": total_crocs_distributed,
            "total_dinos_distributed": total_dinos_distributed,
            "total_vps_contribution": total_vps_contribution,
            "active_client_keys": len(self.client_keys),
            "website_linked_keys": len([k for k in self.client_keys.values() if k.website_linked]),
            "wallet_linked_keys": len([k for k in self.client_keys.values() if k.wallet_address])
        }

    def link_wallet_to_client_key(self, key_id: str, wallet_address: str) -> bool:
        """Link a wallet address to a client key"""
        if key_id not in self.client_keys:
            logger.error(f"Client key not found: {key_id}")
            return False

        # Validate wallet address format
        if not self._validate_wallet_address(wallet_address):
            logger.error(f"Invalid wallet address format: {wallet_address}")
            return False

        # Check if wallet is already linked to another key
        existing_key = self._find_key_by_wallet(wallet_address)
        if existing_key and existing_key != key_id:
            logger.error(f"Wallet {wallet_address} is already linked to key {existing_key}")
            return False

        # Link the wallet
        self.client_keys[key_id].wallet_address = wallet_address
        self.client_keys[key_id].wallet_linked_at = time.time()
        self._save_client_keys()

        logger.info(f"Linked wallet {wallet_address} to client key {key_id}")
        return True

    def unlink_wallet_from_client_key(self, key_id: str) -> bool:
        """Unlink wallet address from a client key"""
        if key_id not in self.client_keys:
            logger.error(f"Client key not found: {key_id}")
            return False

        old_wallet = self.client_keys[key_id].wallet_address
        self.client_keys[key_id].wallet_address = None
        self.client_keys[key_id].wallet_linked_at = None
        self._save_client_keys()

        logger.info(f"Unlinked wallet {old_wallet} from client key {key_id}")
        return True

    def get_client_key_by_wallet(self, wallet_address: str) -> Optional[ClientKey]:
        """Get client key associated with a wallet address"""
        for key in self.client_keys.values():
            if key.wallet_address == wallet_address:
                return key
        return None

    def get_wallet_by_client_key(self, key_id: str) -> Optional[str]:
        """Get wallet address linked to a client key"""
        if key_id in self.client_keys:
            return self.client_keys[key_id].wallet_address
        return None

    def _validate_wallet_address(self, wallet_address: str) -> bool:
        """Validate wallet address format (basic Ethereum address validation)"""
        if not wallet_address:
            return False

        # Remove 0x prefix if present
        addr = wallet_address.lower()
        if addr.startswith('0x'):
            addr = addr[2:]

        # Check if it's 40 hex characters
        if len(addr) != 40:
            return False

        try:
            int(addr, 16)
            return True
        except ValueError:
            return False

    def _find_key_by_wallet(self, wallet_address: str) -> Optional[str]:
        """Find client key ID by wallet address"""
        for key_id, key in self.client_keys.items():
            if key.wallet_address and key.wallet_address.lower() == wallet_address.lower():
                return key_id
        return None

    def get_wallet_linked_keys(self) -> Dict[str, ClientKey]:
        """Get all client keys that have linked wallets"""
        return {k: v for k, v in self.client_keys.items() if v.wallet_address}

    # Storage methods
    @staticmethod
    def _append_hash(egg, value):
        egg.hash_chain.append(value)
        if len(egg.hash_chain) > MAX_HASH_CHAIN:
            del egg.hash_chain[:-MAX_HASH_CHAIN]

    def _cap_lists(self):
        """Enforce caps in place, keeping the most recent history."""
        if len(self.download_completions) > MAX_DOWNLOAD_COMPLETIONS:
            del self.download_completions[:-MAX_DOWNLOAD_COMPLETIONS]
        if len(self.vps_contributions) > MAX_VPS_CONTRIBUTIONS:
            del self.vps_contributions[:-MAX_VPS_CONTRIBUTIONS]
        excess = len(self.egg_trackers) - MAX_EGG_TRACKERS
        if excess > 0:
            # Evict oldest finished eggs first; only touch still-created
            # eggs if finished ones do not cover the excess.
            ordered = sorted(
                self.egg_trackers.values(),
                key=lambda e: (e.status == 'created',
                               e.creation_timestamp))
            for egg in ordered[:excess]:
                del self.egg_trackers[egg.egg_id]

    @staticmethod
    def _load_json_capped(path):
        if not os.path.exists(path):
            return None
        if os.path.getsize(path) > MAX_LOAD_BYTES:
            logger.error(
                f"Refusing to load oversized state file {path} "
                f"({os.path.getsize(path)} > {MAX_LOAD_BYTES} bytes)")
            return None
        with open(path, 'r') as f:
            return json.load(f)

    def _load_client_keys(self) -> Dict[str, ClientKey]:
        try:
            data = self._load_json_capped(self.client_keys_file)
            if isinstance(data, dict):
                out = {}
                for k, v in data.items():
                    try:
                        out[k] = ClientKey(**v)
                    except Exception:
                        logger.error(f"Skipping malformed client key {k}")
                return out
        except Exception as e:
            logger.error(f"Error loading client keys: {e}")
        return {}

    def _save_client_keys(self):
        # Phase 7: client_keys.json holds private_hash values — 0600.
        try:
            data = {k: asdict(v) for k, v in self.client_keys.items()}
            if not save_secret_json(self.client_keys_file, data):
                raise OSError(f"failed to write {self.client_keys_file}")
        except Exception as e:
            logger.error(f"Error saving client keys: {e}")

    def _load_egg_trackers(self) -> Dict[str, EggTracker]:
        try:
            data = self._load_json_capped(self.egg_tracker_file)
            if isinstance(data, dict):
                out = {}
                for k, v in data.items():
                    try:
                        egg = EggTracker(**v)
                        egg.hash_chain = list(
                            egg.hash_chain or [])[-MAX_HASH_CHAIN:]
                        out[k] = egg
                    except Exception:
                        logger.error(f"Skipping malformed egg tracker {k}")
                if len(out) > MAX_EGG_TRACKERS:
                    keep = sorted(
                        out.values(),
                        key=lambda e: (e.status == 'created',
                                       e.creation_timestamp)
                        )[-MAX_EGG_TRACKERS:]
                    out = {e.egg_id: e for e in keep}
                return out
        except Exception as e:
            logger.error(f"Error loading egg trackers: {e}")
        return {}

    def _save_egg_trackers(self):
        try:
            self._cap_lists()
            data = {k: asdict(v) for k, v in self.egg_trackers.items()}
            _atomic_write_json(self.egg_tracker_file, data)
        except Exception as e:
            logger.error(f"Error saving egg trackers: {e}")

    def _load_download_completions(self) -> List[DownloadCompletion]:
        try:
            data = self._load_json_capped(self.download_completions_file)
            if isinstance(data, list):
                out = []
                for item in data[-MAX_DOWNLOAD_COMPLETIONS:]:
                    try:
                        rec = DownloadCompletion(**item)
                        rec.eggs_consumed = list(
                            rec.eggs_consumed or []
                            )[:MAX_EGGS_PER_COMPLETION]
                        rec.recipient_keys = list(
                            rec.recipient_keys or []
                            )[:MAX_EGGS_PER_COMPLETION]
                        out.append(rec)
                    except Exception:
                        logger.error("Skipping malformed completion record")
                return out
        except Exception as e:
            logger.error(f"Error loading download completions: {e}")
        return []

    def _save_download_completions(self):
        try:
            self._cap_lists()
            data = [asdict(c) for c in self.download_completions]
            _atomic_write_json(self.download_completions_file, data)
        except Exception as e:
            logger.error(f"Error saving download completions: {e}")

    def _load_vps_contributions(self) -> List[Dict]:
        try:
            data = self._load_json_capped(self.vps_contributions_file)
            if isinstance(data, list):
                return [r for r in data[-MAX_VPS_CONTRIBUTIONS:]
                        if isinstance(r, dict)]
        except Exception as e:
            logger.error(f"Error loading VPS contributions: {e}")
        return []

    def _save_vps_contributions(self):
        try:
            self._cap_lists()
            _atomic_write_json(self.vps_contributions_file,
                               self.vps_contributions)
        except Exception as e:
            logger.error(f"Error saving VPS contributions: {e}")


def test_client_key_system():
    """Test the client key egg tracking system"""
    print("🧪 Testing Client Key Egg Tracking System...")

    tracker = ClientKeyEggTracker()

    # Generate client keys
    client1_key = tracker.generate_client_key("client_001")
    client2_key = tracker.generate_client_key("client_002")

    print(f"Generated keys: {client1_key.key_id}, {client2_key.key_id}")

    # Link to website
    tracker.link_website_session(client1_key.key_id, "web_session_123")

    # Create eggs
    egg1 = tracker.create_egg_tracker(client1_key.key_id, "CROC", 1.5, "https://youtube.com/watch?v=test", "media")
    egg2 = tracker.create_egg_tracker(client2_key.key_id, "DINO", 2.0, "magnet:?xt=urn:btih:test", "torrent")

    print(f"Created eggs: {egg1.egg_id}, {egg2.egg_id}")

    # Consume eggs
    tracker.consume_egg(egg1.egg_id, client2_key.key_id)
    tracker.consume_egg(egg2.egg_id, client1_key.key_id)

    # Complete download
    completion = tracker.complete_download_with_distribution(
        "download_001", "https://example.com/video.mp4", "media", 150.0, [egg1.egg_id, egg2.egg_id]
    )

    print(f"Download completed: {completion.crocs_distributed} CROCs, {completion.dinos_distributed} DINOs")

    # Check balances
    balance1 = tracker.get_client_egg_balance(client1_key.key_id)
    balance2 = tracker.get_client_egg_balance(client2_key.key_id)

    print(f"Client 1 balance: {balance1}")
    print(f"Client 2 balance: {balance2}")

    # Get stats
    stats = tracker.get_download_completion_stats()
    print(f"System stats: {stats}")


if __name__ == "__main__":
    test_client_key_system()