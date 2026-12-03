#!/usr/bin/env python3
"""
Premium Subscription Dialog for Gatorrent
Integrates with the main app UI and premium system
"""

import sys
import json
import time
from datetime import datetime
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton,
    QLabel, QFrame, QScrollArea, QTabWidget, QMessageBox, QLineEdit,
    QFormLayout, QComboBox, QProgressBar, QTextEdit, QCheckBox
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from PyQt5.QtGui import QFont, QPixmap, QIcon


class PremiumDialog(QDialog):
    """Premium subscription dialog with tier selection and payment options"""

    premium_updated = pyqtSignal()  # Signal when premium status changes

    def __init__(self, premium_system, parent=None):
        super().__init__(parent)
        self.premium_system = premium_system

        self.setWindowTitle("Gatorrent Premium Subscription")
        self.setModal(True)
        self.resize(800, 600)

        # Apply parent's stylesheet if available
        if parent:
            self.setStyleSheet(parent.styleSheet())

        self.setup_ui()
        self.update_display()

    def setup_ui(self):
        """Setup the premium dialog UI"""
        main_layout = QVBoxLayout(self)

        # Header
        header_layout = QVBoxLayout()
        title_label = QLabel("💎 Gatorrent Premium")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("Arial", 24, QFont.Bold))
        header_layout.addWidget(title_label)

        subtitle_label = QLabel("Boost your egging power and remove ads")
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setFont(QFont("Arial", 12))
        subtitle_label.setStyleSheet("color: #888; margin-bottom: 20px;")
        header_layout.addWidget(subtitle_label)

        main_layout.addLayout(header_layout)

        # Tab widget
        self.tabs = QTabWidget()

        # Premium tiers tab
        self.setup_tiers_tab()

        # Current status tab
        self.setup_status_tab()

        # Payment history tab
        self.setup_history_tab()

        main_layout.addWidget(self.tabs)

        # Close button
        button_layout = QHBoxLayout()
        button_layout.addStretch()

        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        button_layout.addWidget(close_btn)

        main_layout.addLayout(button_layout)

    def setup_tiers_tab(self):
        """Setup premium tiers selection tab"""
        tiers_widget = QScrollArea()
        tiers_content = QFrame()
        layout = QVBoxLayout(tiers_content)

        # Get available tiers
        available_tiers = self.premium_system.get_available_tiers()

        for tier_id, tier_info in available_tiers.items():
            tier_card = self.create_tier_card(tier_id, tier_info)
            layout.addWidget(tier_card)

        layout.addStretch()
        tiers_widget.setWidget(tiers_content)
        tiers_widget.setWidgetResizable(True)

        self.tabs.addTab(tiers_widget, "💰 Premium Tiers")

    def create_tier_card(self, tier_id, tier_info):
        """Create a card widget for a premium tier"""
        card = QFrame()
        card.setFrameStyle(QFrame.StyledPanel)
        card.setStyleSheet("""
            QFrame {
                border: 2px solid #ddd;
                border-radius: 10px;
                padding: 15px;
                margin: 10px 5px;
                background-color: #f8f9fa;
            }
        """)

        layout = QVBoxLayout(card)

        # Header row
        header_layout = QHBoxLayout()

        # Tier name
        name_label = QLabel(tier_info["name"])
        name_label.setFont(QFont("Arial", 16, QFont.Bold))
        header_layout.addWidget(name_label)

        header_layout.addStretch()

        # Price
        if "price_monthly" in tier_info:
            price_text = f"${tier_info['price_monthly']:.2f}/month"
            price_color = "#007acc"
        else:
            price_text = f"${tier_info['price_onetime']:.2f} one-time"
            price_color = "#28a745"

        price_label = QLabel(price_text)
        price_label.setFont(QFont("Arial", 14, QFont.Bold))
        price_label.setStyleSheet(f"color: {price_color};")
        header_layout.addWidget(price_label)

        layout.addLayout(header_layout)

        # Description
        desc_label = QLabel(tier_info["description"])
        desc_label.setStyleSheet("color: #666; margin: 5px 0px;")
        layout.addWidget(desc_label)

        # Features list
        features_layout = QVBoxLayout()

        # Egging boost
        boost_label = QLabel(f"• {tier_info['egging_boost']}% egging power boost")
        boost_label.setStyleSheet("color: #28a745; font-weight: bold;")
        features_layout.addWidget(boost_label)

        # Ads removal
        if tier_info.get("ads_removed"):
            ads_label = QLabel("• Ad-free experience")
            ads_label.setStyleSheet("color: #007acc;")
            features_layout.addWidget(ads_label)

        # Wallet validation
        if tier_info.get("wallet_validated"):
            wallet_label = QLabel("• Wallet validation & security")
            wallet_label.setStyleSheet("color: #6f42c1;")
            features_layout.addWidget(wallet_label)

        layout.addLayout(features_layout)

        # Status and button
        button_layout = QHBoxLayout()

        # Current status
        if tier_info["is_current"]:
            status_label = QLabel("✅ Currently Active")
            status_label.setStyleSheet("color: #28a745; font-weight: bold;")
            button_layout.addWidget(status_label)
        else:
            button_layout.addStretch()

        # Purchase/Subscribe button
        if tier_info["can_purchase"]:
            if tier_id == "lifetime":
                btn_text = "Purchase Lifetime"
                btn_color = "#28a745"
            else:
                btn_text = "Subscribe"
                btn_color = "#007acc"

            purchase_btn = QPushButton(btn_text)
            purchase_btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {btn_color};
                    color: white;
                    border: none;
                    border-radius: 5px;
                    padding: 10px 20px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: #0056b3;
                }}
            """)
            purchase_btn.clicked.connect(lambda checked, t=tier_id: self.purchase_tier(t))
            button_layout.addWidget(purchase_btn)

        layout.addLayout(button_layout)

        return card

    def setup_status_tab(self):
        """Setup current premium status tab"""
        status_widget = QFrame()
        layout = QVBoxLayout(status_widget)

        # Title
        title_label = QLabel("Current Premium Status")
        title_label.setFont(QFont("Arial", 16, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)

        # Status display area
        self.status_display = QTextEdit()
        self.status_display.setReadOnly(True)
        self.status_display.setMaximumHeight(300)
        layout.addWidget(self.status_display)

        # Actions
        actions_layout = QHBoxLayout()

        # Refresh button
        refresh_btn = QPushButton("🔄 Refresh Status")
        refresh_btn.clicked.connect(self.update_display)
        actions_layout.addWidget(refresh_btn)

        # Cancel subscription button
        self.cancel_btn = QPushButton("❌ Cancel Subscription")
        self.cancel_btn.clicked.connect(self.cancel_subscription)
        actions_layout.addWidget(self.cancel_btn)

        layout.addLayout(actions_layout)
        layout.addStretch()

        self.tabs.addTab(status_widget, "📊 Current Status")

    def setup_history_tab(self):
        """Setup payment history tab"""
        history_widget = QFrame()
        layout = QVBoxLayout(history_widget)

        # Title
        title_label = QLabel("Payment History")
        title_label.setFont(QFont("Arial", 16, QFont.Bold))
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)

        # History display
        self.history_scroll = QScrollArea()
        self.history_content = QFrame()
        self.history_layout = QVBoxLayout(self.history_content)

        self.history_scroll.setWidget(self.history_content)
        self.history_scroll.setWidgetResizable(True)
        layout.addWidget(self.history_scroll)

        self.tabs.addTab(history_widget, "📜 Payment History")

    def update_display(self):
        """Update all display elements"""
        self.update_status_display()
        self.update_history_display()
        self.update_cancel_button()

    def update_status_display(self):
        """Update the status display"""
        status = self.premium_system.get_subscription_status()

        status_text = f"""Current Premium Status:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Premium Active: {'✅ Yes' if status['is_premium'] else '❌ No'}
Current Tier: {status['current_tier'].title()}
Egging Boost: {status['boost_percentage']}%
Ads Disabled: {'✅ Yes' if status['ads_disabled'] else '❌ No'}
Wallet Validated: {'✅ Yes' if status['wallet_validated'] else '❌ No'}

"""

        if status["is_premium"]:
            if status.get("subscription_type") == "monthly":
                status_text += f"""Subscription Type: Monthly
Expires: {status.get('expires_date', 'Unknown')}
Days Remaining: {status.get('days_remaining', 0):.1f}
"""
            elif status.get("subscription_type") == "lifetime":
                status_text += f"""Subscription Type: Lifetime (Permanent)
Validation Key: {status.get('validation_key', 'N/A')[:16]}...
Validated Wallet: {status.get('validated_wallet', 'N/A')[:16]}...
"""

        status_text += f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Total Paid: ${status.get('total_paid', 0):.2f}
Total Payments: {status.get('payments_count', 0)}
"""

        self.status_display.setText(status_text)

    def update_history_display(self):
        """Update payment history display"""
        # Clear existing widgets
        for i in reversed(range(self.history_layout.count())):
            self.history_layout.itemAt(i).widget().setParent(None)

        payments = self.premium_system.payment_history

        if not payments:
            no_history_label = QLabel("No payment history yet")
            no_history_label.setAlignment(Qt.AlignCenter)
            no_history_label.setStyleSheet("color: #888; font-style: italic;")
            self.history_layout.addWidget(no_history_label)
        else:
            for payment in payments:
                payment_widget = self.create_payment_widget(payment)
                self.history_layout.addWidget(payment_widget)

        self.history_layout.addStretch()

    def create_payment_widget(self, payment):
        """Create widget for payment history item"""
        payment_frame = QFrame()
        payment_frame.setFrameStyle(QFrame.StyledPanel)
        payment_frame.setStyleSheet("""
            QFrame {
                border: 1px solid #ddd;
                border-radius: 5px;
                padding: 10px;
                margin: 5px 0px;
                background-color: #f9f9f9;
            }
        """)

        layout = QVBoxLayout(payment_frame)

        # Header row
        header_layout = QHBoxLayout()

        # Payment type and tier
        type_text = payment.get("type", "unknown").replace("_", " ").title()
        tier_text = payment.get("tier", "").title()
        header_label = QLabel(f"{type_text} - {tier_text}")
        header_label.setFont(QFont("Arial", 12, QFont.Bold))
        header_layout.addWidget(header_label)

        header_layout.addStretch()

        # Amount
        amount = payment.get("amount", 0.0)
        amount_label = QLabel(f"${amount:.2f}")
        amount_label.setFont(QFont("Arial", 12, QFont.Bold))
        amount_label.setStyleSheet("color: #28a745;")
        header_layout.addWidget(amount_label)

        layout.addLayout(header_layout)

        # Details
        timestamp = payment.get("timestamp", 0)
        if timestamp:
            date_str = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
            date_label = QLabel(f"Date: {date_str}")
            date_label.setStyleSheet("color: #666; font-size: 11px;")
            layout.addWidget(date_label)

        # Payment method
        method = payment.get("payment_method", "unknown")
        method_label = QLabel(f"Method: {method}")
        method_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(method_label)

        # Transaction ID (if available)
        if "transaction_id" in payment:
            tx_label = QLabel(f"Transaction: {payment['transaction_id']}")
            tx_label.setStyleSheet("color: #666; font-size: 11px; font-family: monospace;")
            layout.addWidget(tx_label)

        return payment_frame

    def update_cancel_button(self):
        """Update cancel button visibility and state"""
        status = self.premium_system.get_subscription_status()

        if (status["is_premium"] and
            status.get("subscription_type") == "monthly"):
            self.cancel_btn.setVisible(True)
            self.cancel_btn.setEnabled(True)
        else:
            self.cancel_btn.setVisible(False)

    def purchase_tier(self, tier_id):
        """Handle tier purchase/subscription"""
        try:
            if tier_id == "lifetime":
                # Show wallet address input dialog
                wallet_address, ok = self.get_wallet_address()
                if not ok:
                    return

                # Process lifetime purchase
                result = self.premium_system.purchase_lifetime(wallet_address, "demo_payment")

                if result["success"]:
                    QMessageBox.information(
                        self, "Success",
                        f"Lifetime Premium activated! (Demo — no real payment was taken.)\n\n"
                        f"Validation Key: {result['validation_key'][:16]}...\n"
                        f"Boost: {result['boost_percentage']}%\n\n"
                        f"Your wallet has been validated for permanent benefits."
                    )
                    self.premium_updated.emit()
                    self.update_display()
                else:
                    QMessageBox.warning(self, "Error", f"Purchase failed: {result.get('error', 'Unknown error')}")

            else:
                # Process monthly subscription
                result = self.premium_system.subscribe_monthly(tier_id, "demo_payment")

                if result["success"]:
                    expires_date = datetime.fromtimestamp(result["expires"]).strftime("%Y-%m-%d")

                    QMessageBox.information(
                        self, "Success",
                        f"Successfully subscribed to {tier_id.title()} Premium! (Demo — no real payment was taken.)\n\n"
                        f"Boost: {result['boost_percentage']}%\n"
                        f"Expires: {expires_date}\n"
                        f"Ads Removed: {'Yes' if result.get('ads_removed') else 'No'}"
                    )
                    self.premium_updated.emit()
                    self.update_display()
                else:
                    QMessageBox.warning(self, "Error", f"Subscription failed: {result.get('error', 'Unknown error')}")

        except Exception as e:
            QMessageBox.critical(self, "Error", f"Purchase failed: {str(e)}")

    def get_wallet_address(self):
        """Get wallet address from user for lifetime purchase"""
        dialog = QDialog(self)
        dialog.setWindowTitle("Wallet Validation")
        dialog.setModal(True)

        layout = QVBoxLayout(dialog)

        # Instructions
        instructions = QLabel("""Enter your wallet address for lifetime premium validation.

This address will be permanently linked to your lifetime premium benefits.
Make sure this is a wallet you control and plan to keep long-term.

Required format: 0x followed by 40 hexadecimal characters""")
        instructions.setWordWrap(True)
        layout.addWidget(instructions)

        # Wallet input
        form_layout = QFormLayout()
        wallet_input = QLineEdit()
        wallet_input.setPlaceholderText("0x742d35Cc7579C3D4F78F5a7c67b3B2f0c1234567")
        form_layout.addRow("Wallet Address:", wallet_input)
        layout.addLayout(form_layout)

        # Buttons
        button_layout = QHBoxLayout()
        ok_btn = QPushButton("Validate & Purchase")
        cancel_btn = QPushButton("Cancel")

        ok_btn.clicked.connect(dialog.accept)
        cancel_btn.clicked.connect(dialog.reject)

        button_layout.addWidget(cancel_btn)
        button_layout.addWidget(ok_btn)
        layout.addLayout(button_layout)

        if dialog.exec_() == QDialog.Accepted:
            return wallet_input.text().strip(), True
        return "", False

    def cancel_subscription(self):
        """Cancel current subscription"""
        reply = QMessageBox.question(
            self, "Cancel Subscription",
            "Are you sure you want to cancel your subscription?\n\n"
            "You will keep access until your current billing period ends.",
            QMessageBox.Yes | QMessageBox.No
        )

        if reply == QMessageBox.Yes:
            try:
                result = self.premium_system.cancel_subscription()

                if result["success"]:
                    QMessageBox.information(self, "Cancelled", result["message"])
                    self.premium_updated.emit()
                    self.update_display()
                else:
                    QMessageBox.warning(self, "Error", result.get("error", "Unknown error"))

            except Exception as e:
                QMessageBox.critical(self, "Error", f"Cancellation failed: {str(e)}")


# Demo/testing function
if __name__ == "__main__":
    from PyQt5.QtWidgets import QApplication
    from premium_system import PremiumSystem

    app = QApplication(sys.argv)

    # Create demo premium system with some test data
    premium_system = PremiumSystem()

    # Add some demo subscription for testing
    premium_system.subscribe_monthly("basic", "demo_payment")

    # Create and show dialog
    dialog = PremiumDialog(premium_system)
    dialog.show()

    sys.exit(app.exec_())