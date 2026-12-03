#!/usr/bin/env python3
"""
Gatorrent Node Connect System
Implements node connections, Green Eggs governance token, and staking rewards
"""

import json
import time
import random
import hashlib
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from gatorrent_common import STATE_HOME, TripleBuffer


class GreenEggsGovernance:
    """Manages Green Eggs governance token and staking rewards"""

    def __init__(self, config_file="green_eggs_config.json"):
        # Single state home: a relative config_file resolves under
        # ~/.eerie_torrenter/ instead of forking state by launch dir.
        self.config_file = (config_file if os.path.isabs(config_file)
                            else str(STATE_HOME / config_file))
        self.config = self.load_config()

        # Green Eggs staking parameters
        self.base_staking_rate = 0.38    # 38% APY for Green Eggs validators
        self.dino_bonus_rate = 0.03      # Additional 3% when holding DINOs
        self.validation_chance = 0.38    # 38% chance for green egg validation on download finish
        self.premium_bonus_chance = 0.05 # Additional 5% for $2 premium

        # Validator parameters
        self.min_stake_for_validation = 1.0  # Minimum green eggs needed to be a validator
        self.validator_reward_multiplier = 1.5  # 1.5x reward for successful validation

        # Track staking rewards
        self.last_staking_update = self.config.get("last_staking_update", time.time())

    def load_config(self) -> Dict:
        """Load Green Eggs governance configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading green eggs config: {e}")

        return {
            "green_eggs_balance": 0.0,
            "staked_green_eggs": 0.0,
            "total_staking_rewards": 0.0,
            "staking_history": [],
            "last_staking_update": time.time(),
            "governance_votes": {},
            "pending_rewards": 0.0
        }

    def save_config(self):
        """Save Green Eggs configuration"""
        try:
            self.config["last_staking_update"] = time.time()
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving green eggs config: {e}")

    def check_validation_chance(self, is_premium: bool = False) -> bool:
        """Check if current download should trigger green egg validation (38% chance)"""
        base_chance = self.validation_chance
        if is_premium:
            base_chance += self.premium_bonus_chance

        return random.random() < base_chance

    def can_validate(self) -> bool:
        """Check if user has enough staked green eggs to participate in validation"""
        staked_green_eggs = self.config.get("staked_green_eggs", 0.0)
        return staked_green_eggs >= self.min_stake_for_validation

    def process_green_egg(self, base_egg_value: float, dino_balance: float = 0.0) -> Dict:
        """Process a Green Egg and calculate staking rewards"""
        # Green Egg gives governance token instead of regular reward
        green_egg_amount = base_egg_value * 0.1  # Green Eggs are 10% of base value

        # Add to balance
        self.config["green_eggs_balance"] = self.config.get("green_eggs_balance", 0.0) + green_egg_amount

        # Calculate staking bonus
        staking_bonus = self.calculate_staking_bonus(dino_balance)

        # Record the green egg event
        green_egg_event = {
            "timestamp": time.time(),
            "green_eggs_earned": green_egg_amount,
            "staking_bonus": staking_bonus,
            "dino_balance_at_time": 0.0000,
            "type": "green_egg_processed"
        }

        self.config.setdefault("staking_history", []).append(green_egg_event)

        # Keep only last 100 records
        if len(self.config["staking_history"]) > 100:
            self.config["staking_history"] = self.config["staking_history"][-100:]

        self.config["total_staking_rewards"] = self.config.get("total_staking_rewards", 0.0) + staking_bonus
        self.config["pending_rewards"] = self.config.get("pending_rewards", 0.0) + staking_bonus

        self.save_config()

        return {
            "green_eggs_earned": green_egg_amount,
            "staking_bonus": staking_bonus,
            "total_green_eggs": self.config["green_eggs_balance"],
            "total_rewards": self.config["total_staking_rewards"]
        }

    def calculate_staking_bonus(self, dino_balance: float) -> float:
        """Calculate staking bonus based on Green Eggs and DINO holdings"""
        green_eggs = self.config.get("green_eggs_balance", 0.0)
        staked_green_eggs = self.config.get("staked_green_eggs", 0.0)

        # Base staking reward on staked Green Eggs
        base_reward = staked_green_eggs * self.base_staking_rate / 365  # Daily reward

        # DINO holding bonus
        dino_bonus = 0.0
        if dino_balance > 0:
            dino_bonus = min(dino_balance * self.dino_bonus_rate / 365, base_reward * 0.5)  # Cap at 50% of base

        return base_reward + dino_bonus

    def process_validation_reward(self, download_value: float, dino_balance: float = 0.0) -> Dict:
        """Process validation reward for stake reward validators (Green Eggs)"""
        if not self.can_validate():
            return {
                "success": False,
                "error": "Insufficient staked Green Eggs for validation",
                "min_required": self.min_stake_for_validation
            }

        # Calculate base validation reward
        base_reward = download_value * 0.05  # 5% of download value

        # Apply validator multiplier
        validator_reward = base_reward * self.validator_reward_multiplier

        # Calculate staking bonus based on staked amount
        staked_amount = self.config.get("staked_green_eggs", 0.0)
        staking_bonus = self.calculate_staking_bonus(dino_balance)

        # Total reward includes both validation reward and staking bonus
        total_reward = validator_reward + staking_bonus

        # Add to pending rewards
        self.config["pending_rewards"] = self.config.get("pending_rewards", 0.0) + total_reward
        self.config["total_staking_rewards"] = self.config.get("total_staking_rewards", 0.0) + total_reward

        # Record validation event
        validation_event = {
            "timestamp": time.time(),
            "download_value": download_value,
            "base_reward": base_reward,
            "validator_reward": validator_reward,
            "staking_bonus": staking_bonus,
            "total_reward": total_reward,
            "staked_eggs_at_validation": staked_amount,
            "dino_balance_at_time": dino_balance,
            "type": "validation_reward"
        }

        self.config.setdefault("staking_history", []).append(validation_event)

        # Keep only last 100 records
        if len(self.config["staking_history"]) > 100:
            self.config["staking_history"] = self.config["staking_history"][-100:]

        self.save_config()

        return {
            "success": True,
            "validator_reward": validator_reward,
            "staking_bonus": staking_bonus,
            "total_reward": total_reward,
            "pending_rewards": self.config["pending_rewards"],
            "staked_amount": staked_amount
        }

    def stake_green_eggs(self, amount: float) -> Dict:
        """Stake Green Eggs for governance and rewards"""
        available = self.config.get("green_eggs_balance", 0.0)

        if amount <= 0:
            return {"success": False, "error": "Amount must be greater than 0"}

        if amount > available:
            return {"success": False, "error": "Insufficient Green Eggs balance"}

        # Update balances
        self.config["green_eggs_balance"] = available - amount
        self.config["staked_green_eggs"] = self.config.get("staked_green_eggs", 0.0) + amount

        # Record staking event
        stake_event = {
            "timestamp": time.time(),
            "amount": amount,
            "type": "stake",
            "new_staked_balance": self.config["staked_green_eggs"]
        }

        self.config.setdefault("staking_history", []).append(stake_event)
        self.save_config()

        return {
            "success": True,
            "staked_amount": amount,
            "total_staked": self.config["staked_green_eggs"],
            "available_balance": self.config["green_eggs_balance"]
        }

    def unstake_green_eggs(self, amount: float) -> Dict:
        """Unstake Green Eggs (with potential cooldown period)"""
        staked = self.config.get("staked_green_eggs", 0.0)

        if amount <= 0:
            return {"success": False, "error": "Amount must be greater than 0"}

        if amount > staked:
            return {"success": False, "error": "Insufficient staked balance"}

        # Update balances
        self.config["staked_green_eggs"] = staked - amount
        self.config["green_eggs_balance"] = self.config.get("green_eggs_balance", 0.0) + amount

        # Record unstaking event
        unstake_event = {
            "timestamp": time.time(),
            "amount": amount,
            "type": "unstake",
            "new_staked_balance": self.config["staked_green_eggs"]
        }

        self.config.setdefault("staking_history", []).append(unstake_event)
        self.save_config()

        return {
            "success": True,
            "unstaked_amount": amount,
            "total_staked": self.config["staked_green_eggs"],
            "available_balance": self.config["green_eggs_balance"]
        }

    def claim_staking_rewards(self) -> Dict:
        """Claim pending staking rewards"""
        pending = self.config.get("pending_rewards", 0.0)

        if pending <= 0:
            return {"success": False, "error": "No pending rewards to claim"}

        # Add rewards to Green Eggs balance
        self.config["green_eggs_balance"] = self.config.get("green_eggs_balance", 0.0) + pending
        self.config["pending_rewards"] = 0.0

        # Record claim event
        claim_event = {
            "timestamp": time.time(),
            "amount": pending,
            "type": "claim_rewards",
            "new_balance": self.config["green_eggs_balance"]
        }

        self.config.setdefault("staking_history", []).append(claim_event)
        self.save_config()

        return {
            "success": True,
            "claimed_amount": pending,
            "new_balance": self.config["green_eggs_balance"]
        }


class NodeConnectSystem:
    """Manages node connections and distributed egg processing"""

    def __init__(self, config_file="node_connect_config.json"):
        # Single state home: a relative config_file resolves under
        # ~/.eerie_torrenter/ instead of forking state by launch dir.
        self.config_file = (config_file if os.path.isabs(config_file)
                            else str(STATE_HOME / config_file))
        self.config = self.load_config()

        # Node connection parameters
        self.base_luck_bonus = 0.10  # 10% base luck bonus for connecting
        self.egg_power_share = 0.01  # 1% of linked eggs goes to node maintainer
        self.connection_timeout = 300  # 5 minutes connection timeout

        # Initialize Green Eggs system
        self.green_eggs = GreenEggsGovernance()

        # Track active connections
        self.active_connections = {}
        self.last_heartbeat = time.time()

        # S8: triple buffer holding the latest immutable node-status
        # snapshot. Mutating methods (connect/disconnect) publish; the
        # dialog polls it instead of re-reading the whole system.
        self.status_buffer = TripleBuffer()

    def load_config(self) -> Dict:
        """Load node connection configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading node config: {e}")

        return {
            "connected_nodes": {},
            "maintained_nodes": [],
            "connection_history": [],
            "total_egg_power_earned": 0.0,
            "total_luck_bonuses": 0,
            "node_earnings": 0.0
        }

    def save_config(self):
        """Save node connection configuration"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving node config: {e}")

    def connect_to_node(self, node_address: str, node_port: int = 8080) -> Dict:
        """Connect to a node and gain luck bonus"""
        if not self._validate_node_address(node_address):
            return {"success": False, "error": "Invalid node address format"}

        node_id = f"{node_address}:{node_port}"

        # Simulate connection attempt
        connection_success = self._attempt_node_connection(node_address, node_port)

        if connection_success:
            # Record successful connection
            connection_info = {
                "node_id": node_id,
                "connected_at": time.time(),
                "luck_bonus": self.base_luck_bonus,
                "status": "connected",
                "last_heartbeat": time.time()
            }

            self.config.setdefault("connected_nodes", {})[node_id] = connection_info
            self.active_connections[node_id] = connection_info

            # Record in connection history
            history_entry = {
                "timestamp": time.time(),
                "action": "connect",
                "node_id": node_id,
                "luck_bonus": self.base_luck_bonus,
                "success": True
            }

            self.config.setdefault("connection_history", []).append(history_entry)

            # Keep only last 50 connections
            if len(self.config["connection_history"]) > 50:
                self.config["connection_history"] = self.config["connection_history"][-50:]

            self.save_config()
            self.publish_status_snapshot()

            # Phase 7: this is a simulated connection (MD5-hash lottery
            # in _attempt_node_connection) — no real node is contacted.
            # Labelled as such; the local record/status is unchanged.
            print(f"🔗 Connected to node {node_id} (simulated — no real node contacted) - {self.base_luck_bonus*100:.0f}% luck bonus activated")

            return {
                "success": True,
                "node_id": node_id,
                "luck_bonus": self.base_luck_bonus,
                "message": f"Connected (simulated — no real node contacted) with {self.base_luck_bonus*100:.0f}% luck bonus"
            }
        else:
            # Connection failed
            history_entry = {
                "timestamp": time.time(),
                "action": "connect",
                "node_id": node_id,
                "success": False,
                "error": "Connection timeout or node unavailable"
            }

            self.config.setdefault("connection_history", []).append(history_entry)
            self.save_config()

            return {
                "success": False,
                "error": "Failed to connect to node - timeout or unavailable",
                "node_id": node_id
            }

    def disconnect_from_node(self, node_id: str) -> Dict:
        """Disconnect from a specific node"""
        if node_id not in self.config.get("connected_nodes", {}):
            return {"success": False, "error": "Not connected to this node"}

        # Remove from active connections
        if node_id in self.active_connections:
            del self.active_connections[node_id]

        # Update config
        connection_info = self.config["connected_nodes"][node_id]
        connection_info["status"] = "disconnected"
        connection_info["disconnected_at"] = time.time()

        # Record disconnection
        history_entry = {
            "timestamp": time.time(),
            "action": "disconnect",
            "node_id": node_id,
            "success": True
        }

        self.config["connection_history"].append(history_entry)
        self.save_config()
        self.publish_status_snapshot()

        return {"success": True, "message": f"Disconnected from {node_id}"}

    def process_egg_with_node_bonus(self, base_egg_value: float, is_premium: bool = False, dino_balance: float = 0.0) -> Dict:
        """Process an egg with node bonuses and potential Green Egg conversion"""
        result = {
            "base_value": base_egg_value,
            "luck_bonus": 0.0,
            "final_value": base_egg_value,
            "green_egg_processed": False,
            "node_share": 0.0,
            "connected_nodes": len(self.active_connections)
        }

        # Calculate total luck bonus from connected nodes
        total_luck_bonus = 0.0
        for node_info in self.active_connections.values():
            if self._is_connection_active(node_info):
                total_luck_bonus += node_info.get("luck_bonus", 0.0)

        # Apply luck bonus
        if total_luck_bonus > 0:
            luck_multiplier = 1.0 + total_luck_bonus
            result["luck_bonus"] = total_luck_bonus
            result["final_value"] = base_egg_value * luck_multiplier

            # Track node earnings (1% of boosted value goes to node maintainers)
            node_share = result["final_value"] * self.egg_power_share
            result["node_share"] = node_share
            self.config["node_earnings"] = self.config.get("node_earnings", 0.0) + node_share
            self.config["total_luck_bonuses"] = self.config.get("total_luck_bonuses", 0) + 1

        # Check for Green Egg processing (38% validation chance)
        if self.green_eggs.check_validation_chance(is_premium):
            green_egg_result = self.green_eggs.process_green_egg(result["final_value"], dino_balance)
            result.update({
                "green_egg_processed": True,
                "green_egg_data": green_egg_result
            })
            print(f"🟢 Green Egg processed! Earned {green_egg_result['green_eggs_earned']:.4f} Green Eggs")

        self.save_config()
        return result

    def _attempt_node_connection(self, address: str, port: int) -> bool:
        """Simulate node connection attempt"""
        # In real implementation, this would make actual network connection
        # For demo, simulate with random success based on address hash
        connection_hash = hashlib.md5(f"{address}:{port}".encode()).hexdigest()
        success_chance = 0.8  # 80% success rate for demo
        return int(connection_hash[:2], 16) / 255.0 < success_chance

    def _validate_node_address(self, address: str) -> bool:
        """Validate node address format"""
        # Basic validation - could be IP address or domain
        if not address or len(address) < 3:
            return False

        # Check for valid characters
        valid_chars = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-")
        return all(c in valid_chars for c in address)

    def _is_connection_active(self, node_info: Dict) -> bool:
        """Check if a node connection is still active.

        A node explicitly marked disconnected (by disconnect_from_node)
        is inactive immediately, not only after the 300 s heartbeat
        timeout -- otherwise a disconnect had no visible effect on the
        status until the timeout elapsed.
        """
        if node_info.get("status", "connected") != "connected":
            return False
        last_heartbeat = node_info.get("last_heartbeat", 0)
        return (time.time() - last_heartbeat) < self.connection_timeout

    def get_node_status(self) -> Dict:
        """Get comprehensive node connection status"""
        active_nodes = []
        inactive_nodes = []

        for node_id, node_info in self.config.get("connected_nodes", {}).items():
            if self._is_connection_active(node_info):
                active_nodes.append({
                    "node_id": node_id,
                    "luck_bonus": node_info.get("luck_bonus", 0.0),
                    "connected_duration": time.time() - node_info.get("connected_at", time.time())
                })
            else:
                inactive_nodes.append({
                    "node_id": node_id,
                    "status": node_info.get("status", "disconnected"),
                    "last_seen": node_info.get("last_heartbeat", 0)
                })

        # Update active connections
        self.active_connections = {
            node_id: info for node_id, info in self.config.get("connected_nodes", {}).items()
            if self._is_connection_active(info)
        }

        return {
            "active_nodes": active_nodes,
            "inactive_nodes": inactive_nodes,
            "total_active": len(active_nodes),
            "total_luck_bonus": sum(node["luck_bonus"] for node in active_nodes),
            "total_earnings": self.config.get("node_earnings", 0.0),
            "green_eggs_balance": self.green_eggs.config.get("green_eggs_balance", 0.0),
            "staked_green_eggs": self.green_eggs.config.get("staked_green_eggs", 0.0),
            "pending_rewards": self.green_eggs.config.get("pending_rewards", 0.0)
        }

    def _build_status_snapshot(self) -> Dict:
        """Build a fresh immutable node-status snapshot (S8)."""
        status = self.get_node_status()
        history = self.green_eggs.config.get("staking_history", [])
        snapshot = dict(status)
        snapshot["staking_history"] = tuple(history[-10:])
        # connected_at per active node, so the dialog can tick the
        # duration column in place without rebuilding the table.
        connected = self.config.get("connected_nodes", {})
        snapshot["active_nodes"] = [
            dict(node, connected_at=connected.get(node["node_id"], {}).get(
                "connected_at", time.time()))
            for node in status["active_nodes"]
        ]
        return snapshot

    def publish_status_snapshot(self) -> int:
        """Publish a fresh status snapshot; returns the new generation."""
        return self.status_buffer.publish(self._build_status_snapshot())

    def get_node_snapshot(self):
        """Latest (snapshot, gen); publishes one if none exists yet (S8)."""
        snapshot, gen = self.status_buffer.latest()
        if snapshot is None:
            self.publish_status_snapshot()
            snapshot, gen = self.status_buffer.latest()
        return snapshot, gen

    def get_available_nodes(self) -> List[Dict]:
        """Get list of available nodes for connection (demo data)"""
        # In real implementation, this would query a discovery service
        demo_nodes = [
            {
                "address": "node1.gatorrent.network",
                "port": 8080,
                "location": "US-East",
                "uptime": "99.5%",
                "load": "Low",
                "maintainer": "0x123...abc"
            },
            {
                "address": "node2.gatorrent.network",
                "port": 8080,
                "location": "EU-West",
                "uptime": "98.2%",
                "load": "Medium",
                "maintainer": "0x456...def"
            },
            {
                "address": "node3.gatorrent.network",
                "port": 8080,
                "location": "Asia-Pacific",
                "uptime": "97.8%",
                "load": "High",
                "maintainer": "0x789...ghi"
            }
        ]

        return demo_nodes


# Testing and demonstration
if __name__ == "__main__":
    print("🌐 Testing Gatorrent Node Connect & Green Eggs System")
    print("=" * 60)

    # Initialize systems
    node_system = NodeConnectSystem()
    green_eggs = node_system.green_eggs

    print("\n📋 Available Nodes:")
    for node in node_system.get_available_nodes():
        print(f"   {node['address']} - {node['location']} (Uptime: {node['uptime']})")

    # Test node connection
    print("\n🔗 Testing Node Connection:")
    result = node_system.connect_to_node("node1.gatorrent.network", 8080)
    print(f"Connection result: {result}")

    # Test egg processing with node bonus
    print("\n🥚 Testing Egg Processing with Node Bonus:")
    egg_result = node_system.process_egg_with_node_bonus(100.0, is_premium=True, dino_balance=50.0)
    print(f"Egg processing result: {egg_result}")

    # Test Green Eggs staking
    if green_eggs.config.get("green_eggs_balance", 0.0) > 0:
        print("\n🟢 Testing Green Eggs Staking:")
        stake_result = green_eggs.stake_green_eggs(green_eggs.config["green_eggs_balance"] * 0.5)
        print(f"Staking result: {stake_result}")

    # Show final status
    print("\n📊 Final Node Status:")
    status = node_system.get_node_status()
    for key, value in status.items():
        print(f"   {key}: {value}")