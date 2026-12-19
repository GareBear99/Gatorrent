#!/usr/bin/env python3
"""
Gatorrent Premium Subscription System
Manages premium tiers with egging boost percentages and ad removal
"""

import json
import time
import hashlib
import os
from typing import Dict, Optional, Tuple
from datetime import datetime, timedelta
from gatorrent_common import STATE_HOME, TripleBuffer


class PremiumSystem:
    """Manages premium subscriptions and boost calculations"""

    PREMIUM_TIERS = {
        "basic": {
            "name": "Basic Premium",
            "price_monthly": 1.00,
            "egging_boost": 20,  # 20% bonus egging power
            "ads_removed": False,
            "description": "20% bonus egging power from server"
        },
        "premium": {
            "name": "Premium Plus",
            "price_monthly": 2.00,
            "egging_boost": 25,  # 25% bonus egging power
            "ads_removed": True,
            "description": "No ads + 25% egging boost"
        },
        "lifetime": {
            "name": "Lifetime Supporter",
            "price_onetime": 5.00,
            "egging_boost": 5,   # 5% permanent boost
            "ads_removed": True,
            "wallet_validated": True,
            "description": "Permanent 5% boost + wallet validation"
        }
    }

    def __init__(self, config_file: str = "premium_config.json"):
        # Single state home (was CWD-relative).
        self.config_file = (config_file if os.path.isabs(config_file)
                            else str(STATE_HOME / config_file))
        self.config = self.load_config()

        # Current premium status
        self.active_tier = self.config.get("active_tier", "free")
        self.subscription_expires = self.config.get("subscription_expires", 0)
        self.lifetime_key = self.config.get("lifetime_key", "")
        self.wallet_address = self.config.get("validated_wallet", "")

        # Payment tracking
        self.payment_history = self.config.get("payment_history", [])
        self.total_paid = sum(p.get("amount", 0) for p in self.payment_history)

        # S9: triple buffer holding the latest immutable premium-state
        # snapshot (tier, boost %, ads flag, expiry). The mutating methods
        # below publish; UI readers take `latest` instead of re-reading
        # the config on every paint.
        self.state_buffer = TripleBuffer()
        self.publish_state_snapshot()

    def load_config(self) -> Dict:
        """Load premium configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading premium config: {e}")

        return {
            "active_tier": "free",
            "subscription_expires": 0,
            "lifetime_key": "",
            "validated_wallet": "",
            "payment_history": [],
            "server_validation": False,
            "last_boost_check": 0
        }

    def save_config(self):
        """Save premium configuration"""
        try:
            config_data = {
                "active_tier": self.active_tier,
                "subscription_expires": self.subscription_expires,
                "lifetime_key": self.lifetime_key,
                "validated_wallet": self.wallet_address,
                "payment_history": self.payment_history,
                "server_validation": self.config.get("server_validation", False),
                "last_boost_check": time.time(),
                "last_updated": time.time()
            }

            with open(self.config_file, 'w') as f:
                json.dump(config_data, f, indent=2)

        except Exception as e:
            print(f"❌ Error saving premium config: {e}")

    def get_current_boost_percentage(self) -> int:
        """Get current egging boost percentage based on active tier"""
        if not self.is_premium_active():
            return 0

        tier_info = self.PREMIUM_TIERS.get(self.active_tier, {})
        return tier_info.get("egging_boost", 0)

    def is_premium_active(self) -> bool:
        """Check if user has active premium subscription"""
        if self.active_tier == "lifetime":
            # Lifetime tier with valid key
            return bool(self.lifetime_key)
        elif self.active_tier in ["basic", "premium"]:
            # Monthly subscription not expired
            return time.time() < self.subscription_expires

        return False

    def are_ads_disabled(self) -> bool:
        """Check if ads should be disabled for current tier"""
        if not self.is_premium_active():
            return False

        tier_info = self.PREMIUM_TIERS.get(self.active_tier, {})
        return tier_info.get("ads_removed", False)

    def is_wallet_validated(self) -> bool:
        """Check if wallet is validated (lifetime tier only)"""
        return (self.active_tier == "lifetime" and
                bool(self.lifetime_key) and
                bool(self.wallet_address))

    def subscribe_monthly(self, tier: str, payment_method: str = "demo") -> Dict:
        """Subscribe to monthly premium tier"""
        if tier not in ["basic", "premium"]:
            return {"success": False, "error": "Invalid tier"}

        tier_info = self.PREMIUM_TIERS[tier]

        # In real implementation, process payment here
        payment_result = self._process_payment(
            tier_info["price_monthly"],
            payment_method,
            f"Monthly {tier_info['name']} subscription"
        )

        if payment_result["success"]:
            # Set subscription for 30 days
            self.active_tier = tier
            self.subscription_expires = time.time() + (30 * 24 * 3600)  # 30 days

            # Record payment
            payment_record = {
                "tier": tier,
                "amount": tier_info["price_monthly"],
                "type": "monthly_subscription",
                "timestamp": time.time(),
                "expires": self.subscription_expires,
                "payment_method": payment_method
            }
            self.payment_history.append(payment_record)
            del self.payment_history[:-1000]  # bounded history: newest 1000 kept

            self.save_config()
            self.publish_state_snapshot()

            print(f"🎖️ Subscribed to {tier_info['name']} - {tier_info['egging_boost']}% boost activated")
            return {
                "success": True,
                "tier": tier,
                "boost_percentage": tier_info["egging_boost"],
                "expires": self.subscription_expires,
                "ads_removed": tier_info.get("ads_removed", False)
            }

        return payment_result

    def purchase_lifetime(self, wallet_address: str, payment_method: str = "demo") -> Dict:
        """Purchase lifetime supporter status"""
        tier_info = self.PREMIUM_TIERS["lifetime"]

        # Validate wallet address format
        if not self._validate_wallet_address(wallet_address):
            return {"success": False, "error": "Invalid wallet address format"}

        # In real implementation, process payment here
        payment_result = self._process_payment(
            tier_info["price_onetime"],
            payment_method,
            "Lifetime Supporter Purchase"
        )

        if payment_result["success"]:
            # Generate lifetime validation key
            key_data = f"{wallet_address}_{time.time()}_{tier_info['price_onetime']}"
            self.lifetime_key = hashlib.sha256(key_data.encode()).hexdigest()[:32]

            # Set lifetime status
            self.active_tier = "lifetime"
            self.wallet_address = wallet_address
            self.subscription_expires = 0  # Never expires

            # Record payment
            payment_record = {
                "tier": "lifetime",
                "amount": tier_info["price_onetime"],
                "type": "lifetime_purchase",
                "timestamp": time.time(),
                "wallet_address": wallet_address,
                "validation_key": self.lifetime_key,
                "payment_method": payment_method
            }
            self.payment_history.append(payment_record)
            del self.payment_history[:-1000]  # bounded history: newest 1000 kept

            self.save_config()
            self.publish_state_snapshot()

            print(f"🏆 Lifetime Supporter activated! Key: {self.lifetime_key}")
            return {
                "success": True,
                "tier": "lifetime",
                "boost_percentage": tier_info["egging_boost"],
                "validation_key": self.lifetime_key,
                "wallet_address": wallet_address,
                "permanent": True
            }

        return payment_result

    def _process_payment(self, amount: float, method: str, description: str) -> Dict:
        """No payment processor exists, so no purchase can succeed.

        The previous demo implementation always succeeded without a
        charge and granted boost/ad-removal for free. Premium is not
        available in this build: every purchase attempt fails honestly,
        nothing is charged, and no tier is activated.
        """
        return {
            "success": False,
            "error": "Premium is not available in this build; no payment was taken and no tier was activated.",
            "amount": amount,
            "method": method,
        }

    def _validate_wallet_address(self, address: str) -> bool:
        """Validate wallet address format"""
        # Basic validation - starts with 0x and is 42 characters long
        return (address.startswith("0x") and
                len(address) == 42 and
                all(c in "0123456789abcdefABCDEF" for c in address[2:]))

    def get_subscription_status(self) -> Dict:
        """Get comprehensive subscription status"""
        status = {
            "is_premium": self.is_premium_active(),
            "current_tier": self.active_tier,
            "boost_percentage": self.get_current_boost_percentage(),
            "ads_disabled": self.are_ads_disabled(),
            "wallet_validated": self.is_wallet_validated()
        }

        if self.active_tier in ["basic", "premium"]:
            # Monthly subscription
            if self.subscription_expires > 0:
                days_remaining = (self.subscription_expires - time.time()) / (24 * 3600)
                status.update({
                    "subscription_type": "monthly",
                    "expires_timestamp": self.subscription_expires,
                    "days_remaining": max(0, days_remaining),
                    "expires_date": datetime.fromtimestamp(self.subscription_expires).strftime("%Y-%m-%d")
                })

        elif self.active_tier == "lifetime":
            # Lifetime subscription
            status.update({
                "subscription_type": "lifetime",
                "validation_key": self.lifetime_key,
                "validated_wallet": self.wallet_address,
                "permanent": True
            })

        # Payment history
        status["total_paid"] = self.total_paid
        status["payments_count"] = len(self.payment_history)

        return status

    def _build_state_snapshot(self) -> Dict:
        """Build a fresh immutable premium-state snapshot (S9)."""
        return {
            "is_premium": self.is_premium_active(),
            "current_tier": self.active_tier,
            "boost_percentage": self.get_current_boost_percentage(),
            "ads_disabled": self.are_ads_disabled(),
            "expires_timestamp": self.subscription_expires,
            "wallet_validated": self.is_wallet_validated(),
        }

    def publish_state_snapshot(self) -> int:
        """Publish a fresh premium-state snapshot; returns the new gen."""
        return self.state_buffer.publish(self._build_state_snapshot())

    def get_state_snapshot(self):
        """Latest (snapshot, gen); publishes one if none exists yet (S9)."""
        snapshot, gen = self.state_buffer.latest()
        if snapshot is None:
            self.publish_state_snapshot()
            snapshot, gen = self.state_buffer.latest()
        return snapshot, gen

    def get_available_tiers(self) -> Dict:
        """Get all available premium tiers for purchase"""
        available = {}

        for tier_id, tier_info in self.PREMIUM_TIERS.items():
            available[tier_id] = {
                **tier_info,
                "is_current": (self.active_tier == tier_id and self.is_premium_active()),
                "can_purchase": True
            }

            # Don't allow purchasing same tier if already active
            if self.active_tier == tier_id and self.is_premium_active():
                available[tier_id]["can_purchase"] = False

        return available

    def cancel_subscription(self) -> Dict:
        """Cancel current subscription (keeps access until expires)"""
        if self.active_tier == "lifetime":
            return {"success": False, "error": "Cannot cancel lifetime subscription"}

        if not self.is_premium_active():
            return {"success": False, "error": "No active subscription to cancel"}

        # Mark as cancelled but keep access until expiration
        self.config["cancelled"] = True
        self.save_config()
        self.publish_state_snapshot()

        expires_date = datetime.fromtimestamp(self.subscription_expires).strftime("%Y-%m-%d")

        return {
            "success": True,
            "message": f"Subscription cancelled. Access remains until {expires_date}",
            "expires": self.subscription_expires
        }


# Integration with existing systems
def integrate_premium_with_speed_manager(speed_manager, premium_system):
    """Integrate premium boosts with download speed manager"""
    boost_percentage = premium_system.get_current_boost_percentage()

    if boost_percentage > 0:
        speed_manager.premium_egging_boost = boost_percentage
        speed_manager.is_premium = True
        print(f"🎖️ Premium boost applied: {boost_percentage}%")
    else:
        speed_manager.premium_egging_boost = 0
        speed_manager.is_premium = False


# Example usage and testing
if __name__ == "__main__":
    print("💎 Testing Gatorrent Premium System")
    print("=" * 50)

    # Create premium system
    premium = PremiumSystem()

    # Show available tiers
    print("\n🏷️ Available Tiers:")
    for tier_id, tier_info in premium.get_available_tiers().items():
        price_text = f"${tier_info.get('price_monthly', tier_info.get('price_onetime', 0)):.2f}"
        if 'price_monthly' in tier_info:
            price_text += "/month"
        else:
            price_text += " one-time"

        print(f"   {tier_info['name']}: {price_text}")
        print(f"     • {tier_info['egging_boost']}% egging boost")
        if tier_info.get('ads_removed'):
            print(f"     • Ad-free experience")
        if tier_info.get('wallet_validated'):
            print(f"     • Wallet validation")
        print()

    # Test basic subscription
    print("\n💳 Testing Basic Premium Subscription:")
    result = premium.subscribe_monthly("basic", "demo_payment")
    print(f"Result: {result}")

    # Check status
    print("\n📊 Current Status:")
    status = premium.get_subscription_status()
    for key, value in status.items():
        print(f"   {key}: {value}")

    # Test lifetime purchase
    print("\n🏆 Testing Lifetime Purchase:")
    result = premium.purchase_lifetime("0x742d35Cc7579C3D4F78F5a7c67b3B2f0c1234567", "crypto_payment")
    print(f"Result: {result}")

    # Final status
    print("\n📊 Final Status:")
    status = premium.get_subscription_status()
    for key, value in status.items():
        print(f"   {key}: {value}")