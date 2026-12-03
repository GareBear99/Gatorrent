#!/usr/bin/env python3
"""
Egg Discovery System
Provides exciting whole egg discoveries with proper notifications and rewards
"""

import time
import json
import random
import os
import threading
from typing import Dict, List, Optional, Callable
from datetime import datetime
import logging
from gatorrent_common import STATE_HOME

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EggDiscoverySystem:
    """Manages egg discoveries with whole eggs and exciting notifications"""
    
    def __init__(self, user_id: str, notification_callback: Callable = None):
        self.user_id = user_id
        self.notification_callback = notification_callback
        
        # Egg discovery accumulator (tracks fractional progress toward whole eggs)
        self.egg_accumulator = 0.0
        self.total_eggs_found = 0
        self.session_eggs_found = 0
        
        # Egg rarity system
        self.egg_types = {
            "common": {
                "name": "Common Egg",
                "emoji": "🥚",
                "probability": 0.70,
                "value_multiplier": 1.0,
                "gat_reward": (0.01, 0.05)
            },
            "uncommon": {
                "name": "Uncommon Egg", 
                "emoji": "🟤",
                "probability": 0.20,
                "value_multiplier": 1.5,
                "gat_reward": (0.05, 0.15)
            },
            "rare": {
                "name": "Rare Egg",
                "emoji": "🔵", 
                "probability": 0.08,
                "value_multiplier": 2.5,
                "gat_reward": (0.15, 0.40)
            },
            "epic": {
                "name": "Epic Egg",
                "emoji": "🟣",
                "probability": 0.015,
                "value_multiplier": 5.0,
                "gat_reward": (0.40, 1.00)
            },
            "legendary": {
                "name": "Legendary Egg",
                "emoji": "🟡",
                "probability": 0.004,
                "value_multiplier": 10.0,
                "gat_reward": (1.00, 3.00)
            },
            "mythical": {
                "name": "Mythical Egg",
                "emoji": "🌟",
                "probability": 0.001,
                "value_multiplier": 25.0,
                "gat_reward": (3.00, 10.00)
            }
        }
        
        # Discovery bonuses
        self.discovery_bonuses = {
            "seeding_bonus": 1.3,      # 30% better chance while seeding
            "speed_bonus_threshold": 5.0,  # Mbps threshold for speed bonus
            "speed_bonus_multiplier": 1.2,  # 20% better chance at high speeds
            "combo_multiplier": 1.5,   # Bonus for multiple active siphons
            "premium_multiplier": 2.0   # Premium users get 2x discovery rate
        }
        
        # Statistics
        self.discovery_stats = {
            "total_discoveries": 0,
            "eggs_by_rarity": {},
            "best_discovery": None,
            "discovery_streak": 0,
            "last_discovery_time": 0.0,
            "average_discovery_interval": 300.0,  # 5 minutes default
            "total_gat_earned": 0.0
        }
        
        # Load saved data
        # Single state home (was CWD-relative).
        self.save_file = str(STATE_HOME / f"egg_discoveries_{user_id}.json")
        self._load_discovery_data()
        
        # Egg discovery system disabled
    
    def contribute_bandwidth(self, bandwidth_mb: float, siphon_type: str, 
                           platform: str = "unknown", speed_mbps: float = 0.0,
                           is_premium: bool = False, active_siphons: int = 1) -> List[Dict]:
        """
        Egg discovery system disabled - returns empty list
        """
        return []
    
    def _discover_egg(self, siphon_type: str, platform: str, speed_mbps: float, 
                     is_premium: bool) -> Dict:
        """Discover a single egg with rarity calculation"""
        current_time = time.time()
        
        # Determine egg rarity
        egg_rarity = self._determine_egg_rarity(siphon_type, speed_mbps, is_premium)
        egg_info = self.egg_types[egg_rarity]
        
        # Calculate GAT reward
        min_gat, max_gat = egg_info["gat_reward"]
        gat_reward = random.uniform(min_gat, max_gat) * egg_info["value_multiplier"]
        
        # Create discovery record
        discovery = {
            "discovery_id": f"egg_{int(current_time)}_{random.randint(1000,9999)}",
            "timestamp": current_time,
            "rarity": egg_rarity,
            "egg_type": egg_info["name"],
            "emoji": egg_info["emoji"],
            "gat_reward": gat_reward,
            "source": {
                "siphon_type": siphon_type,
                "platform": platform,
                "speed_mbps": speed_mbps,
                "is_premium": is_premium
            },
            "discovery_number": self.total_eggs_found + 1
        }
        
        # Update statistics
        self.total_eggs_found += 1
        self.session_eggs_found += 1
        self.discovery_stats["total_discoveries"] += 1
        self.discovery_stats["total_gat_earned"] += gat_reward
        
        # Update rarity stats
        if egg_rarity not in self.discovery_stats["eggs_by_rarity"]:
            self.discovery_stats["eggs_by_rarity"][egg_rarity] = 0
        self.discovery_stats["eggs_by_rarity"][egg_rarity] += 1
        
        # Check for best discovery
        if (not self.discovery_stats["best_discovery"] or 
            gat_reward > self.discovery_stats["best_discovery"]["gat_reward"]):
            self.discovery_stats["best_discovery"] = discovery.copy()
        
        # Update discovery streak and timing
        time_since_last = current_time - self.discovery_stats["last_discovery_time"]
        if time_since_last < 300:  # Within 5 minutes = streak continues
            self.discovery_stats["discovery_streak"] += 1
        else:
            self.discovery_stats["discovery_streak"] = 1
        
        self.discovery_stats["last_discovery_time"] = current_time
        
        # Update average discovery interval
        if self.discovery_stats["total_discoveries"] > 1:
            self.discovery_stats["average_discovery_interval"] = (
                self.discovery_stats["average_discovery_interval"] * 0.9 + time_since_last * 0.1
            )
        
        # Removed egg discovery logging to reduce spam
        
        # Trigger notification
        self._trigger_discovery_notification(discovery)
        
        # Save discovery data
        self._save_discovery_data()
        
        return discovery
    
    def _determine_egg_rarity(self, siphon_type: str, speed_mbps: float, is_premium: bool) -> str:
        """Determine egg rarity based on conditions"""
        # Base rarity roll
        roll = random.random()
        
        # Apply condition modifiers to improve rarity chances
        rarity_boost = 0.0
        
        # Seeding boost (better eggs while seeding)
        if siphon_type == "seeding":
            rarity_boost += 0.05
        
        # High speed boost
        if speed_mbps >= 10.0:
            rarity_boost += 0.03
        elif speed_mbps >= 5.0:
            rarity_boost += 0.01
        
        # Premium boost
        if is_premium:
            rarity_boost += 0.10
        
        # Apply boost by shifting the roll toward better rarities
        adjusted_roll = roll * (1.0 - rarity_boost)
        
        # Determine rarity based on adjusted roll
        cumulative_prob = 0.0
        for rarity in reversed(list(self.egg_types.keys())):  # Start with rarest
            cumulative_prob += self.egg_types[rarity]["probability"]
            if adjusted_roll >= (1.0 - cumulative_prob):
                return rarity
        
        return "common"  # Fallback
    
    def _trigger_discovery_notification(self, discovery: Dict):
        """Trigger exciting discovery notification"""
        egg_info = discovery
        rarity = discovery["rarity"]
        
        # Create exciting message based on rarity
        messages = {
            "common": [
                "🥚 Found an Egg! A Common Egg has appeared!",
                "🥚 Egg Discovery! You've found a Common Egg!",
                "🥚 Crack! A Common Egg emerges from your siphoning!"
            ],
            "uncommon": [
                "🟤 Uncommon Discovery! An Uncommon Egg has been found!",
                "🟤 Rare Find! You've discovered an Uncommon Egg!",
                "🟤 Special Discovery! An Uncommon Egg appears!"
            ],
            "rare": [
                "🔵 RARE EGG FOUND! ✨ A magnificent Rare Egg has appeared!",
                "🔵 Amazing Discovery! You've found a RARE EGG! ✨",
                "🔵 Incredible! A shimmering Rare Egg emerges! ✨"
            ],
            "epic": [
                "🟣 ⚡ EPIC EGG DISCOVERED! ⚡ An Epic Egg materializes!",
                "🟣 ⚡ EXTRAORDINARY FIND! ⚡ You've found an EPIC EGG!",
                "🟣 ⚡ PHENOMENAL! ⚡ An Epic Egg bursts forth with power!"
            ],
            "legendary": [
                "🟡 🌟 LEGENDARY EGG FOUND! 🌟 A Legendary Egg descends!",
                "🟡 🌟 LEGENDARY DISCOVERY! 🌟 The legends are true!",
                "🟡 🌟 MYTHICAL POWERS! 🌟 A Legendary Egg graces you!"
            ],
            "mythical": [
                "🌟 ✨🎉 MYTHICAL EGG! 🎉✨ The rarest of all eggs appears!",
                "🌟 ✨🎉 ULTIMATE DISCOVERY! 🎉✨ A MYTHICAL EGG!",
                "🌟 ✨🎉 BEYOND LEGENDARY! 🎉✨ Mythical forces converge!"
            ]
        }
        
        # Select random message for rarity
        message = random.choice(messages.get(rarity, messages["common"]))
        
        # Add details
        details = (
            f"\n💰 GAT Reward: {discovery['gat_reward']:.4f} GAT\n"
            f"🏆 Discovery #{discovery['discovery_number']}\n"
            f"📊 Source: {discovery['source']['siphon_type'].title()} "
            f"({discovery['source']['platform'].title()})"
        )
        
        # Add streak info if applicable
        if self.discovery_stats["discovery_streak"] > 1:
            details += f"\n🔥 Discovery Streak: {self.discovery_stats['discovery_streak']}!"
        
        full_message = message + details
        
        # Removed console banner to reduce spam
        
        # Call notification callback if provided
        if self.notification_callback:
            try:
                self.notification_callback({
                    "type": "egg_discovery",
                    "title": f"{discovery['emoji']} {discovery['egg_type']} Found!",
                    "message": message,
                    "details": details,
                    "discovery": discovery
                })
            except Exception as e:
                logger.error(f"Notification callback error: {e}")
    
    def get_discovery_stats(self) -> Dict:
        """Get comprehensive discovery statistics"""
        return {
            "session": {
                "eggs_found": self.session_eggs_found,
                "accumulator_progress": self.egg_accumulator,
                "next_egg_progress": f"{self.egg_accumulator*100:.1f}%"
            },
            "lifetime": {
                "total_eggs_found": self.total_eggs_found,
                "total_discoveries": self.discovery_stats["total_discoveries"],
                "total_gat_earned": self.discovery_stats["total_gat_earned"],
                "eggs_by_rarity": self.discovery_stats["eggs_by_rarity"]
            },
            "records": {
                "best_discovery": self.discovery_stats["best_discovery"],
                "current_streak": self.discovery_stats["discovery_streak"],
                "average_interval": self.discovery_stats["average_discovery_interval"]
            },
            "rarity_rates": {
                rarity: {
                    "probability": info["probability"],
                    "found": self.discovery_stats["eggs_by_rarity"].get(rarity, 0)
                }
                for rarity, info in self.egg_types.items()
            }
        }
    
    def reset_session_stats(self):
        """Reset session-specific statistics"""
        self.session_eggs_found = 0
        self.egg_accumulator = 0.0
        logger.info("Session egg discovery stats reset")
    
    def _save_discovery_data(self):
        """Save discovery data to file"""
        try:
            save_data = {
                "user_id": self.user_id,
                "total_eggs_found": self.total_eggs_found,
                "discovery_stats": self.discovery_stats,
                "last_updated": time.time()
            }
            
            with open(self.save_file, 'w') as f:
                json.dump(save_data, f, indent=2)
                
        except Exception as e:
            logger.error(f"Failed to save discovery data: {e}")
    
    def _load_discovery_data(self):
        """Load discovery data from file"""
        try:
            if os.path.exists(self.save_file):
                with open(self.save_file, 'r') as f:
                    save_data = json.load(f)
                
                self.total_eggs_found = save_data.get("total_eggs_found", 0)
                
                # Load stats with defaults
                saved_stats = save_data.get("discovery_stats", {})
                for key, default_value in self.discovery_stats.items():
                    self.discovery_stats[key] = saved_stats.get(key, default_value)
                
                logger.info(f"Loaded discovery data: {self.total_eggs_found} total eggs found")
                
        except Exception as e:
            logger.error(f"Failed to load discovery data: {e}")


# Integration functions for existing siphon system
def integrate_egg_discovery_with_siphon(siphon_manager, notification_callback=None):
    """Integrate egg discovery system with existing siphon manager"""
    # Create discovery system
    user_id = getattr(siphon_manager, 'user_id', 'default_user')
    discovery_system = EggDiscoverySystem(user_id, notification_callback)
    
    # Store reference in siphon manager
    siphon_manager.egg_discovery_system = discovery_system
    
    # Override the egg generation method
    original_generate_eggs = siphon_manager._generate_eggs_from_contribution
    
    def enhanced_egg_generation(siphon_id: str, bandwidth_mb: float):
        """Enhanced egg generation with discovery system"""
        if siphon_id not in siphon_manager.active_siphons:
            return
        
        siphon_info = siphon_manager.active_siphons[siphon_id]
        
        # Determine parameters
        siphon_type = siphon_info.get("type", "download")
        platform = siphon_info.get("platform", "unknown")
        speed_mbps = siphon_info.get("siphon_speed", 0.0)
        is_premium = getattr(siphon_manager, 'is_premium', False)
        active_siphons = len(siphon_manager.active_siphons)
        
        # Use discovery system instead of fractional eggs
        discoveries = discovery_system.contribute_bandwidth(
            bandwidth_mb, siphon_type, platform, speed_mbps, 
            is_premium, active_siphons
        )
        
        # Update siphon info with whole egg count
        total_eggs = sum(1 for d in discoveries)  # Count discoveries as whole eggs
        total_gat = sum(d["gat_reward"] for d in discoveries)
        
        if "eggs_generated" not in siphon_info:
            siphon_info["eggs_generated"] = 0
        if "gat_earned" not in siphon_info:
            siphon_info["gat_earned"] = 0.0
            
        siphon_info["eggs_generated"] += total_eggs
        siphon_info["gat_earned"] += total_gat
        siphon_manager.total_eggs_fed += total_eggs
        
        # Log discoveries
        for discovery in discoveries:
            logger.info(f"🥚 {discovery['emoji']} {discovery['egg_type']} found from {siphon_info['name']}!")
    
    # Replace the method
    siphon_manager._generate_eggs_from_contribution = enhanced_egg_generation
    
    return discovery_system