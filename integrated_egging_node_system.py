#!/usr/bin/env python3
"""
Integrated Egging and Node System
Completes the egging process with egg cracking for speed boosts and node connectivity
"""

import time
import json
import random
import hashlib
import os
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from gatorrent_common import STATE_HOME

# Import existing systems
try:
    from gat_egging_system import GATEgg, GATEggingSystem
    EGGING_AVAILABLE = True
except ImportError:
    EGGING_AVAILABLE = False

try:
    from node_connect_system import NodeConnectSystem, GreenEggsGovernance
    NODE_SYSTEM_AVAILABLE = True
except ImportError:
    NODE_SYSTEM_AVAILABLE = False

try:
    from download_speed_manager import DownloadSpeedManager
    SPEED_MANAGER_AVAILABLE = True
except ImportError:
    SPEED_MANAGER_AVAILABLE = False


class EggCrackingSystem:
    """Handles egg cracking for speed boosts and rewards"""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        # Single state home (was CWD-relative).
        self.config_file = str(STATE_HOME / "egg_cracking_config.json")
        self.config = self.load_config()
        
        # Cracking parameters
        self.crack_cost_multiplier = 1.0  # Cost increases as more eggs are cracked
        self.speed_boost_base = 0.5       # 0.5 Mbps base boost per GAT spent
        self.crack_efficiency = 1.0       # Efficiency modifier (can be improved)
        self.premium_crack_bonus = 0.25   # 25% more efficient cracking for premium
        
        # Node connection bonuses
        self.node_luck_bonus = 0.0        # Luck bonus from connected nodes
        self.node_crack_efficiency = 0.0  # Additional efficiency from nodes
        
        # Statistics
        self.total_eggs_cracked = 0
        self.total_gat_spent = 0.0
        self.total_speed_gained = 0.0
        self.crack_sessions = []
    
    def load_config(self) -> Dict:
        """Load egg cracking configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading cracking config: {e}")
        
        return {
            "total_eggs_cracked": 0,
            "total_gat_spent": 0.0,
            "total_speed_gained": 0.0,
            "crack_sessions": [],
            "last_crack_time": 0,
            "current_boost_duration": 0,
            "active_boosts": []
        }
    
    def save_config(self):
        """Save egg cracking configuration"""
        try:
            config_data = {
                "total_eggs_cracked": self.total_eggs_cracked,
                "total_gat_spent": self.total_gat_spent,
                "total_speed_gained": self.total_speed_gained,
                "crack_sessions": self.crack_sessions[-50:],  # Keep last 50 sessions
                "last_crack_time": time.time(),
                "active_boosts": [boost for boost in self.config.get("active_boosts", []) 
                                if boost.get("expires_at", 0) > time.time()]
            }
            
            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving cracking config: {e}")
    
    def calculate_crack_cost(self, gat_amount: float) -> Dict:
        """Calculate the cost and potential rewards for cracking eggs"""
        # Base cracking efficiency
        efficiency = self.crack_efficiency
        
        # Premium bonus
        if hasattr(self, 'is_premium') and self.is_premium:
            efficiency += self.premium_crack_bonus
        
        # Node efficiency bonus
        efficiency += self.node_crack_efficiency
        
        # Calculate potential speed boost
        base_speed_boost = gat_amount * self.speed_boost_base * efficiency
        
        # Node luck bonus affects the speed boost
        luck_bonus = 1.0 + self.node_luck_bonus
        final_speed_boost = base_speed_boost * luck_bonus
        
        # Duration calculation (more GAT = longer boost)
        boost_duration = min(gat_amount * 300, 3600)  # 5 minutes per GAT, max 1 hour
        
        return {
            "gat_cost": gat_amount,
            "speed_boost_mbps": final_speed_boost,
            "duration_seconds": boost_duration,
            "efficiency_used": efficiency,
            "luck_bonus_used": luck_bonus,
            "cost_per_mbps": gat_amount / max(final_speed_boost, 0.1)
        }
    
    def crack_eggs_for_speed(self, gat_amount: float, is_premium: bool = False) -> Dict:
        """Crack eggs using GAT tokens to gain speed boost"""
        if gat_amount <= 0:
            return {"success": False, "error": "GAT amount must be positive"}
        
        # Calculate the crack results
        crack_info = self.calculate_crack_cost(gat_amount)
        
        # Create speed boost
        boost = {
            "boost_id": hashlib.sha256(f"{time.time()}_{gat_amount}_{random.randint(1000,9999)}".encode()).hexdigest()[:16],
            "speed_boost_mbps": crack_info["speed_boost_mbps"],
            "created_at": time.time(),
            "expires_at": time.time() + crack_info["duration_seconds"],
            "gat_spent": gat_amount,
            "is_premium": is_premium,
            "efficiency": crack_info["efficiency_used"],
            "luck_bonus": crack_info["luck_bonus_used"]
        }
        
        # Add to active boosts
        active_boosts = self.config.get("active_boosts", [])
        active_boosts.append(boost)
        self.config["active_boosts"] = active_boosts
        
        # Update statistics
        self.total_eggs_cracked += 1
        self.total_gat_spent += gat_amount
        self.total_speed_gained += crack_info["speed_boost_mbps"]
        
        # Record crack session
        crack_session = {
            "timestamp": time.time(),
            "gat_spent": gat_amount,
            "speed_gained": crack_info["speed_boost_mbps"],
            "duration": crack_info["duration_seconds"],
            "efficiency": crack_info["efficiency_used"],
            "is_premium": is_premium,
            "node_bonus": self.node_luck_bonus
        }
        
        self.crack_sessions.append(crack_session)
        
        # Save configuration
        self.save_config()
        
        print(f"🥚 Cracked eggs with {gat_amount:.4f} GAT!")
        print(f"⚡ Speed boost: +{crack_info['speed_boost_mbps']:.2f} Mbps")
        print(f"⏰ Duration: {crack_info['duration_seconds']/60:.1f} minutes")
        if self.node_luck_bonus > 0:
            print(f"🌐 Node luck bonus: +{self.node_luck_bonus*100:.1f}%")
        
        return {
            "success": True,
            "boost": boost,
            "crack_info": crack_info,
            "session": crack_session
        }
    
    def get_current_speed_boost(self) -> float:
        """Get current active speed boost from cracked eggs"""
        current_time = time.time()
        total_boost = 0.0
        
        active_boosts = []
        for boost in self.config.get("active_boosts", []):
            if boost.get("expires_at", 0) > current_time:
                total_boost += boost.get("speed_boost_mbps", 0.0)
                active_boosts.append(boost)
        
        # Update active boosts (remove expired)
        self.config["active_boosts"] = active_boosts
        
        return total_boost
    
    def get_boost_status(self) -> Dict:
        """Get current boost status and statistics"""
        current_boost = self.get_current_speed_boost()
        current_time = time.time()
        
        active_boosts_info = []
        for boost in self.config.get("active_boosts", []):
            if boost.get("expires_at", 0) > current_time:
                remaining_time = boost.get("expires_at", 0) - current_time
                active_boosts_info.append({
                    "boost_id": boost.get("boost_id", "unknown"),
                    "speed_mbps": boost.get("speed_boost_mbps", 0.0),
                    "remaining_seconds": remaining_time,
                    "gat_spent": boost.get("gat_spent", 0.0)
                })
        
        return {
            "current_total_boost": current_boost,
            "active_boosts": active_boosts_info,
            "total_lifetime_cracked": self.total_eggs_cracked,
            "total_lifetime_gat_spent": self.total_gat_spent,
            "total_lifetime_speed_gained": self.total_speed_gained,
            "crack_efficiency": self.crack_efficiency,
            "node_luck_bonus": self.node_luck_bonus
        }


class IntegratedEggingNodeSystem:
    """Integrates egging system with node connectivity for complete functionality"""
    
    def __init__(self, user_id: str, main_app=None):
        self.user_id = user_id
        self.main_app = main_app  # Reference to main application for VPS burnage
        
        # Initialize subsystems
        self.egg_cracking = EggCrackingSystem(user_id)
        
        # Initialize external systems if available
        self.egging_system = None
        self.node_system = None
        self.green_eggs = None
        self.speed_manager = None
        
        if EGGING_AVAILABLE:
            self.egging_system = GATEggingSystem(user_id)
        
        if NODE_SYSTEM_AVAILABLE:
            self.node_system = NodeConnectSystem()
            self.green_eggs = GreenEggsGovernance()
        
        if SPEED_MANAGER_AVAILABLE:
            self.speed_manager = DownloadSpeedManager()
        
        # Integration state
        self.connected_nodes = {}
        self.node_luck_bonus = 0.0
        self.is_premium = False
        
        print(f"🐊 Integrated Egging-Node System initialized")
        print(f"   Egging System: {'✅' if self.egging_system else '❌'}")
        print(f"   Node System: {'✅' if self.node_system else '❌'}")
        print(f"   Speed Manager: {'✅' if self.speed_manager else '❌'}")
    
    def set_premium_status(self, is_premium: bool):
        """Set premium status across all systems"""
        self.is_premium = is_premium
        self.egg_cracking.is_premium = is_premium
        
        if self.speed_manager:
            self.speed_manager.set_premium_status(is_premium)
        
        print(f"🎖️ Premium status updated: {is_premium}")
    
    def connect_to_node(self, node_id: str, node_config: Dict) -> Dict:
        """Connect to a node and apply luck bonuses"""
        if not self.node_system:
            return {"success": False, "error": "Node system not available"}
        
        # Connect to node
        connection_result = self.node_system.connect_to_node(node_id, node_config)
        
        if connection_result.get("success"):
            # Apply node bonuses to egging system
            luck_bonus = node_config.get("luck_bonus", 0.0)
            self.node_luck_bonus += luck_bonus
            self.egg_cracking.node_luck_bonus = self.node_luck_bonus
            
            # Apply efficiency bonuses
            efficiency_bonus = node_config.get("efficiency_bonus", 0.0)
            self.egg_cracking.node_crack_efficiency += efficiency_bonus
            
            # Store node connection
            self.connected_nodes[node_id] = {
                "config": node_config,
                "connected_at": time.time(),
                "luck_bonus": luck_bonus,
                "efficiency_bonus": efficiency_bonus
            }
            
            print(f"🌐 Connected to node: {node_id}")
            print(f"   🎲 Luck bonus: +{luck_bonus*100:.1f}%")
            print(f"   ⚡ Efficiency bonus: +{efficiency_bonus*100:.1f}%")
            
            return {"success": True, "node_id": node_id, "luck_bonus": luck_bonus}
        
        return connection_result
    
    def disconnect_from_node(self, node_id: str) -> Dict:
        """Disconnect from a node and remove bonuses"""
        if node_id not in self.connected_nodes:
            return {"success": False, "error": "Node not connected"}
        
        # Remove bonuses
        node_info = self.connected_nodes[node_id]
        self.node_luck_bonus -= node_info.get("luck_bonus", 0.0)
        self.egg_cracking.node_luck_bonus = max(0.0, self.node_luck_bonus)
        
        efficiency_bonus = node_info.get("efficiency_bonus", 0.0)
        self.egg_cracking.node_crack_efficiency -= efficiency_bonus
        self.egg_cracking.node_crack_efficiency = max(0.0, self.egg_cracking.node_crack_efficiency)
        
        # Disconnect from node system
        if self.node_system:
            self.node_system.disconnect_from_node(node_id)
        
        # Remove from connected nodes
        del self.connected_nodes[node_id]
        
        print(f"🌐 Disconnected from node: {node_id}")
        
        return {"success": True, "node_id": node_id}
    
    def process_egg_with_node_bonus(self, base_egg_value: float) -> Dict:
        """Process an egg with node bonuses and Green Egg chances"""
        if not self.egging_system:
            return {"success": False, "error": "Egging system not available"}
        
        result = {
            "base_value": base_egg_value,
            "final_value": base_egg_value,
            "luck_bonus": self.node_luck_bonus,
            "green_egg_processed": False,
            "connected_nodes": len(self.connected_nodes),
            "success": True
        }
        
        # Apply node luck bonus
        if self.node_luck_bonus > 0:
            bonus_value = base_egg_value * self.node_luck_bonus
            result["final_value"] += bonus_value
            result["bonus_value"] = bonus_value
        
        # Apply VPS burnage contribution for GAT earnings
        gat_earned = result.get("final_value", 0.0)
        if gat_earned > 0 and self.main_app and hasattr(self.main_app, 'contribute_to_vps_burnage'):
            try:
                burnage_contributed = self.main_app.contribute_to_vps_burnage(gat_earned)
                result["vps_burnage_contributed"] = burnage_contributed
                print(f"💰 VPS Burnage: {burnage_contributed:.4f} GAT contributed (11.33% of {gat_earned:.4f} GAT)")
            except Exception as e:
                print(f"⚠️ VPS Burnage contribution failed: {e}")
                result["vps_burnage_error"] = str(e)
        
        # Check for Green Egg processing
        if self.green_eggs and self.connected_nodes:
            green_egg_chance = self.green_eggs.check_green_egg_chance(self.is_premium)
            
            if green_egg_chance:
                # Process Green Egg
                dino_balance = 50.0  # Would come from actual wallet
                green_egg_result = self.green_eggs.process_green_egg(result["final_value"], dino_balance)
                
                result["green_egg_processed"] = True
                result["green_egg_data"] = green_egg_result
                
                print(f"🟢 Green Egg processed! Earned {green_egg_result['green_eggs_earned']:.4f} Green Eggs")
        
        return result
    
    def crack_eggs_for_speed_boost(self, gat_amount: float) -> Dict:
        """Crack eggs for speed boost with node bonuses.

        Order matters (this used to deduct GAT first and then raise
        AttributeError on the missing apply_temporary_boost, so the user
        paid and got nothing):

        1. calculate the crack (pure calculation, no side effects);
        2. apply the boost on the speed manager -- if there is no speed
           manager, or the apply fails, NOTHING is deducted and the crack
           is not recorded;
        3. only then record the crack and deduct the GAT.
        """
        if not self.egging_system:
            return {"success": False, "error": "Egging system not available"}

        # Check GAT balance
        stats = self.egging_system.get_egg_statistics()
        if stats.get("gat_balance", 0.0) < gat_amount:
            return {"success": False, "error": "Insufficient GAT balance"}

        # Step 1: pure calculation -- no side effects yet.
        crack_preview = self.egg_cracking.calculate_crack_cost(gat_amount)

        # Step 2: apply the boost FIRST. No speed manager means the boost
        # cannot apply, so the crack must not be charged for.
        if not self.speed_manager:
            return {"success": False,
                    "error": "Speed manager not available -- GAT not deducted"}
        try:
            boost_result = self.speed_manager.apply_temporary_boost(
                crack_preview["speed_boost_mbps"],
                crack_preview["duration_seconds"])
        except Exception as e:
            return {"success": False,
                    "error": f"Speed boost could not be applied: {e} -- GAT not deducted"}

        # Step 3: only now record the crack and deduct the GAT.
        crack_result = self.egg_cracking.crack_eggs_for_speed(gat_amount, self.is_premium)

        if crack_result.get("success"):
            self.egging_system.gat_balance -= gat_amount
            crack_result["boost_result"] = boost_result

        return crack_result
    
    def get_system_status(self) -> Dict:
        """Get comprehensive system status"""
        status = {
            "user_id": self.user_id,
            "is_premium": self.is_premium,
            "systems_available": {
                "egging": self.egging_system is not None,
                "nodes": self.node_system is not None,
                "speed_manager": self.speed_manager is not None,
                "green_eggs": self.green_eggs is not None
            },
            "connected_nodes": len(self.connected_nodes),
            "node_luck_bonus": self.node_luck_bonus,
            "current_speed_boost": self.egg_cracking.get_current_speed_boost()
        }
        
        # Add egging system status
        if self.egging_system:
            status["egging_stats"] = self.egging_system.get_egg_statistics()
        
        # Add node system status
        if self.node_system:
            status["node_status"] = {
                "connected_nodes": list(self.connected_nodes.keys()),
                "total_luck_bonus": self.node_luck_bonus,
                "node_details": self.connected_nodes
            }
        
        # Add Green Eggs status
        if self.green_eggs:
            status["green_eggs"] = {
                "balance": self.green_eggs.config.get("green_eggs_balance", 0.0),
                "staked": self.green_eggs.config.get("staked_green_eggs", 0.0),
                "pending_rewards": self.green_eggs.config.get("pending_rewards", 0.0)
            }
        
        # Add cracking status
        status["egg_cracking"] = self.egg_cracking.get_boost_status()
        
        return status
    
    def start_download_with_egging(self, download_id: str, download_name: str, total_size_mb: float) -> Dict:
        """Start a download with integrated egging and speed management"""
        result = {"success": False, "download_id": download_id}
        
        # Start with speed manager
        if self.speed_manager:
            speed_result = self.speed_manager.start_download(download_id, download_name, total_size_mb)
            result.update(speed_result)
            result["speed_management"] = True
        
        # Create egging contribution
        if self.egging_system:
            estimated_contribution = total_size_mb * 0.6  # 60% goes to egging
            egg = self.egging_system.create_egg(estimated_contribution, 1.0)
            result["egg_created"] = {
                "egg_id": egg.egg_id,
                "estimated_reward": egg.gat_reward,
                "contribution_target": estimated_contribution
            }
        
        # Apply current speed boosts
        current_boost = self.egg_cracking.get_current_speed_boost()
        if current_boost > 0:
            result["active_speed_boost"] = current_boost
        
        result["success"] = True
        return result
    
    def get_available_nodes(self) -> List[Dict]:
        """Get list of available nodes for connection"""
        # Mock node list - would come from actual node discovery
        available_nodes = [
            {
                "node_id": "node-alpha",
                "name": "Alpha Node",
                "luck_bonus": 0.05,  # 5% luck bonus
                "efficiency_bonus": 0.02,  # 2% efficiency bonus
                "location": "US-East",
                "premium_required": False,
                "status": "online"
            },
            {
                "node_id": "node-beta",
                "name": "Beta Node", 
                "luck_bonus": 0.10,  # 10% luck bonus
                "efficiency_bonus": 0.05,  # 5% efficiency bonus
                "location": "EU-West",
                "premium_required": False,
                "status": "online"
            },
            {
                "node_id": "node-gamma",
                "name": "Gamma Node",
                "luck_bonus": 0.15,  # 15% luck bonus
                "efficiency_bonus": 0.08,  # 8% efficiency bonus
                "location": "Asia-Pacific",
                "premium_required": False,
                "status": "online"
            },
            {
                "node_id": "node-premium",
                "name": "Premium Node",
                "luck_bonus": 0.25,  # 25% luck bonus
                "efficiency_bonus": 0.15,  # 15% efficiency bonus
                "location": "Global",
                "premium_required": True,
                "status": "online" if self.is_premium else "premium_only"
            }
        ]
        
        return available_nodes


# Main integration class for easy import
class CompleteEggingSystem(IntegratedEggingNodeSystem):
    """Complete egging system with all features integrated"""
    pass


def test_integrated_system():
    """Test the integrated egging and node system"""
    print("🧪 Testing Integrated Egging-Node System...")
    
    system = CompleteEggingSystem("test_user")
    
    # Test node connection
    nodes = system.get_available_nodes()
    if nodes:
        test_node = nodes[0]
        print(f"\n🌐 Testing node connection: {test_node['name']}")
        result = system.connect_to_node(test_node['node_id'], test_node)
        print(f"Result: {result}")
    
    # Test egg processing with node bonus
    print(f"\n🥚 Testing egg processing with node bonus...")
    egg_result = system.process_egg_with_node_bonus(1.0)
    print(f"Result: {egg_result}")
    
    # Test egg cracking for speed boost
    if system.egging_system:
        print(f"\n⚡ Testing egg cracking for speed boost...")
        # Mock some GAT balance
        system.egging_system.gat_balance = 10.0
        crack_result = system.crack_eggs_for_speed_boost(2.0)
        print(f"Result: {crack_result}")
    
    # Get system status
    print(f"\n📊 System Status:")
    status = system.get_system_status()
    for key, value in status.items():
        print(f"   {key}: {value}")


if __name__ == "__main__":
    test_integrated_system()