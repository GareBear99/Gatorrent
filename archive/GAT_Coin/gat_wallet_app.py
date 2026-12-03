#!/usr/bin/env python3
"""
GAT Coin Wallet - Standalone Application
A GUI wallet for redeeming GAT, DINO, and GATGOV tokens from the GaTorrent Egging system
"""

import sys
import os
import json
import time
import hashlib
from typing import Dict, List, Optional
from datetime import datetime

try:
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                                QWidget, QPushButton, QLabel, QLineEdit, QTextEdit,
                                QTabWidget, QTableWidget, QTableWidgetItem, QMessageBox,
                                QFormLayout, QSpinBox, QProgressBar, QGroupBox, QScrollArea)
    from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
    from PyQt5.QtGui import QFont, QPixmap, QPalette, QColor, QIcon
except ImportError:
    print("❌ PyQt5 not installed. Run: pip install PyQt5")
    sys.exit(1)

# Import the external wallet system
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from gat_external_wallet import GATExternalWallet, GATRedemptionServer
except ImportError:
    print("❌ GAT External Wallet not found. Please ensure gat_external_wallet.py exists in parent directory.")
    sys.exit(1)


class WalletConfigManager:
    """Manages wallet configuration and hatching keys storage"""
    
    def __init__(self, config_file: str = "wallet_config.json"):
        self.config_file = os.path.join(os.path.dirname(__file__), config_file)
        self.config = self.load_config()
    
    def load_config(self) -> Dict:
        """Load wallet configuration"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"❌ Error loading config: {e}")
        
        # Default configuration
        return {
            "wallet_address": "",
            "pending_hatchings": {},  # hatch_hash -> {validation_key, creature_type, amount, timestamp}
            "redeemed_hatchings": [],  # List of redeemed hatch_hashes
            "last_sync": 0,
            "auto_clear_redeemed": True,  # Clear keys once redeemed
            "backup_keys": {}  # Backup of keys before clearing
        }
    
    def save_config(self):
        """Save wallet configuration"""
        try:
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving config: {e}")
    
    def add_hatching_key(self, hatch_hash: str, validation_key: str, 
                        creature_type: str, amount: float):
        """Add a new hatching key for redemption"""
        self.config["pending_hatchings"][hatch_hash] = {
            "validation_key": validation_key,
            "creature_type": creature_type,
            "amount": amount,
            "timestamp": time.time(),
            "status": "pending"
        }
        self.save_config()
    
    def mark_redeemed(self, hatch_hash: str, tx_hash: str = None):
        """Mark a hatching as redeemed and optionally clear the key"""
        if hatch_hash in self.config["pending_hatchings"]:
            hatching_data = self.config["pending_hatchings"][hatch_hash]
            
            # Backup the key before clearing if enabled
            if self.config.get("auto_clear_redeemed", True):
                if "backup_keys" not in self.config:
                    self.config["backup_keys"] = {}
                
                self.config["backup_keys"][hatch_hash] = {
                    **hatching_data,
                    "redeemed_at": time.time(),
                    "tx_hash": tx_hash
                }
                
                # Clear the pending key
                del self.config["pending_hatchings"][hatch_hash]
            else:
                # Just mark as redeemed
                self.config["pending_hatchings"][hatch_hash]["status"] = "redeemed"
                self.config["pending_hatchings"][hatch_hash]["redeemed_at"] = time.time()
                self.config["pending_hatchings"][hatch_hash]["tx_hash"] = tx_hash
            
            # Add to redeemed list
            self.config["redeemed_hatchings"].append({
                "hatch_hash": hatch_hash,
                "redeemed_at": time.time(),
                "tx_hash": tx_hash
            })
            
            self.save_config()
            return True
        return False
    
    def get_pending_hatchings(self) -> Dict:
        """Get all pending hatching keys"""
        return {k: v for k, v in self.config["pending_hatchings"].items() 
                if v.get("status", "pending") == "pending"}
    
    def get_redeemed_count(self) -> int:
        """Get count of redeemed hatchings"""
        return len(self.config["redeemed_hatchings"])
    
    def clear_all_redeemed_keys(self):
        """Manually clear all redeemed keys"""
        redeemed_keys = [k for k, v in self.config["pending_hatchings"].items() 
                        if v.get("status") == "redeemed"]
        
        for hatch_hash in redeemed_keys:
            hatching_data = self.config["pending_hatchings"][hatch_hash]
            
            # Backup before clearing
            if "backup_keys" not in self.config:
                self.config["backup_keys"] = {}
            self.config["backup_keys"][hatch_hash] = hatching_data
            
            # Remove from pending
            del self.config["pending_hatchings"][hatch_hash]
        
        self.save_config()
        return len(redeemed_keys)


class RedemptionWorker(QThread):
    """Background worker for handling redemptions"""
    redemption_complete = pyqtSignal(dict)  # Redemption result
    error_occurred = pyqtSignal(str)  # Error message
    
    def __init__(self, wallet: GATExternalWallet, hatch_hash: str, 
                 validation_key: str, creature_type: str, amount: float):
        super().__init__()
        self.wallet = wallet
        self.hatch_hash = hatch_hash
        self.validation_key = validation_key
        self.creature_type = creature_type
        self.amount = amount
    
    def run(self):
        """Execute redemption in background"""
        try:
            result = self.wallet.redeem_hatched_creature(
                self.hatch_hash, self.validation_key, self.creature_type, self.amount
            )
            self.redemption_complete.emit(result)
        except Exception as e:
            self.error_occurred.emit(str(e))


class GATWalletApp(QMainWindow):
    """Main GAT Wallet Application Window"""
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GAT Coin Wallet - Redemption Center")
        self.setGeometry(100, 100, 900, 700)
        
        # Initialize components
        self.config_manager = WalletConfigManager()
        self.wallet = None
        self.redemption_worker = None
        
        # Setup UI
        self.setup_ui()
        self.setup_wallet()
        
        # Auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start(5000)  # Refresh every 5 seconds
    
    def setup_ui(self):
        """Setup the main user interface"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        
        # Title
        title_label = QLabel("🐊 GAT Coin Wallet")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("font-size: 24px; font-weight: bold; margin: 10px;")
        main_layout.addWidget(title_label)
        
        # Tab widget for different sections
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Setup tabs
        self.setup_wallet_tab()
        self.setup_redemption_tab()
        self.setup_history_tab()
        self.setup_settings_tab()
    
    def setup_wallet_tab(self):
        """Setup wallet overview tab"""
        wallet_widget = QWidget()
        layout = QVBoxLayout(wallet_widget)
        
        # Wallet address section
        addr_group = QGroupBox("Wallet Information")
        addr_layout = QFormLayout(addr_group)
        
        self.wallet_addr_edit = QLineEdit()
        self.wallet_addr_edit.setPlaceholderText("Enter or generate wallet address...")
        self.generate_wallet_btn = QPushButton("Generate New Wallet")
        self.generate_wallet_btn.clicked.connect(self.generate_new_wallet)
        
        addr_layout.addRow("Wallet Address:", self.wallet_addr_edit)
        addr_layout.addRow("", self.generate_wallet_btn)
        layout.addWidget(addr_group)
        
        # Balance section
        balance_group = QGroupBox("Token Balances")
        balance_layout = QFormLayout(balance_group)
        
        self.gat_balance_label = QLabel("0.00 GAT")
        self.dino_balance_label = QLabel("0.00 DINO") 
        self.gatgov_balance_label = QLabel("0.00 GATGOV")
        
        balance_layout.addRow("🐊 GAT Tokens:", self.gat_balance_label)
        balance_layout.addRow("🦕 DINO Tokens:", self.dino_balance_label)
        balance_layout.addRow("🏛️ GATGOV Tokens:", self.gatgov_balance_label)
        layout.addWidget(balance_group)
        
        # Pending hatchings section
        pending_group = QGroupBox("Pending Hatchings")
        pending_layout = QVBoxLayout(pending_group)
        
        self.pending_table = QTableWidget()
        self.pending_table.setColumnCount(4)
        self.pending_table.setHorizontalHeaderLabels(["Hash", "Type", "Amount", "Added"])
        pending_layout.addWidget(self.pending_table)
        
        # Add test hatching button (for testing)
        test_hatching_btn = QPushButton("🧪 Add Test Hatching")
        test_hatching_btn.clicked.connect(self.add_test_hatching)
        pending_layout.addWidget(test_hatching_btn)
        
        layout.addWidget(pending_group)
        
        self.tab_widget.addTab(wallet_widget, "💰 Wallet")
    
    def setup_redemption_tab(self):
        """Setup redemption tab"""
        redemption_widget = QWidget()
        layout = QVBoxLayout(redemption_widget)
        
        # Manual redemption section
        manual_group = QGroupBox("Manual Redemption")
        manual_layout = QFormLayout(manual_group)
        
        self.manual_hash_edit = QLineEdit()
        self.manual_hash_edit.setPlaceholderText("Enter hatch hash...")
        
        self.manual_key_edit = QLineEdit()
        self.manual_key_edit.setPlaceholderText("Enter validation key...")
        self.manual_key_edit.setEchoMode(QLineEdit.Password)
        
        self.manual_redeem_btn = QPushButton("🔓 Redeem Manually")
        self.manual_redeem_btn.clicked.connect(self.manual_redemption)
        
        manual_layout.addRow("Hatch Hash:", self.manual_hash_edit)
        manual_layout.addRow("Validation Key:", self.manual_key_edit)
        manual_layout.addRow("", self.manual_redeem_btn)
        layout.addWidget(manual_group)
        
        # Auto redemption section
        auto_group = QGroupBox("Auto Redemption")
        auto_layout = QVBoxLayout(auto_group)
        
        self.auto_redeem_btn = QPushButton("🚀 Redeem All Pending")
        self.auto_redeem_btn.clicked.connect(self.redeem_all_pending)
        
        self.redemption_progress = QProgressBar()
        self.redemption_progress.setVisible(False)
        
        auto_layout.addWidget(self.auto_redeem_btn)
        auto_layout.addWidget(self.redemption_progress)
        layout.addWidget(auto_group)
        
        # Redemption log
        log_group = QGroupBox("Redemption Log")
        log_layout = QVBoxLayout(log_group)
        
        self.redemption_log = QTextEdit()
        self.redemption_log.setMaximumHeight(200)
        self.redemption_log.setReadOnly(True)
        log_layout.addWidget(self.redemption_log)
        
        layout.addWidget(log_group)
        
        self.tab_widget.addTab(redemption_widget, "🔓 Redemption")
    
    def setup_history_tab(self):
        """Setup transaction history tab"""
        history_widget = QWidget()
        layout = QVBoxLayout(history_widget)
        
        # History table
        self.history_table = QTableWidget()
        self.history_table.setColumnCount(6)
        self.history_table.setHorizontalHeaderLabels([
            "Date", "Hash", "Type", "Amount", "TX Hash", "Status"
        ])
        layout.addWidget(self.history_table)
        
        # History controls
        controls_layout = QHBoxLayout()
        
        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.clicked.connect(self.refresh_history)
        
        clear_btn = QPushButton("🗑️ Clear Redeemed Keys")
        clear_btn.clicked.connect(self.clear_redeemed_keys)
        
        controls_layout.addWidget(refresh_btn)
        controls_layout.addWidget(clear_btn)
        controls_layout.addStretch()
        
        layout.addLayout(controls_layout)
        
        self.tab_widget.addTab(history_widget, "📜 History")
    
    def setup_settings_tab(self):
        """Setup settings tab"""
        settings_widget = QWidget()
        layout = QVBoxLayout(settings_widget)
        
        # Auto-clear settings
        clear_group = QGroupBox("Key Management")
        clear_layout = QFormLayout(clear_group)
        
        from PyQt5.QtWidgets import QCheckBox
        self.auto_clear_checkbox = QCheckBox("Auto-clear keys after redemption")
        self.auto_clear_checkbox.setChecked(self.config_manager.config.get("auto_clear_redeemed", True))
        self.auto_clear_checkbox.stateChanged.connect(self.update_auto_clear_setting)
        
        clear_layout.addRow("", self.auto_clear_checkbox)
        layout.addWidget(clear_group)
        
        # Statistics
        stats_group = QGroupBox("Statistics")
        stats_layout = QFormLayout(stats_group)
        
        self.pending_count_label = QLabel("0")
        self.redeemed_count_label = QLabel("0")
        self.backup_count_label = QLabel("0")
        
        stats_layout.addRow("Pending Hatchings:", self.pending_count_label)
        stats_layout.addRow("Redeemed Hatchings:", self.redeemed_count_label)
        stats_layout.addRow("Backup Keys:", self.backup_count_label)
        layout.addWidget(stats_group)
        
        layout.addStretch()
        
        self.tab_widget.addTab(settings_widget, "⚙️ Settings")
    
    def setup_wallet(self):
        """Initialize or load existing wallet"""
        wallet_addr = self.config_manager.config.get("wallet_address", "")
        
        if wallet_addr:
            self.wallet = GATExternalWallet(wallet_addr)
            self.wallet_addr_edit.setText(wallet_addr)
            self.log_message(f"✅ Loaded existing wallet: {wallet_addr[:10]}...")
        else:
            self.generate_new_wallet()
    
    def generate_new_wallet(self):
        """Generate a new wallet address"""
        import secrets
        new_address = f"0x{secrets.token_hex(20)}"
        
        self.wallet = GATExternalWallet(new_address)
        self.wallet_addr_edit.setText(new_address)
        
        # Save to config
        self.config_manager.config["wallet_address"] = new_address
        self.config_manager.save_config()
        
        self.log_message(f"🎉 Generated new wallet: {new_address[:10]}...")
        self.refresh_data()
    
    def add_test_hatching(self):
        """Add a test hatching for demonstration"""
        import secrets
        
        test_hash = secrets.token_hex(32)
        test_key = secrets.token_hex(16)
        creature_type = "croc"  # or random choice between croc/dino
        amount = 5.0
        
        self.config_manager.add_hatching_key(test_hash, test_key, creature_type, amount)
        self.log_message(f"🧪 Added test hatching: {test_hash[:8]}... ({creature_type}, {amount} tokens)")
        self.refresh_pending_table()
    
    def manual_redemption(self):
        """Handle manual redemption"""
        hatch_hash = self.manual_hash_edit.text().strip()
        validation_key = self.manual_key_edit.text().strip()
        
        if not hatch_hash or not validation_key:
            QMessageBox.warning(self, "Input Error", "Please enter both hash and validation key")
            return
        
        # Find creature type and amount from pending hatchings
        pending = self.config_manager.get_pending_hatchings()
        if hatch_hash in pending:
            creature_type = pending[hatch_hash]["creature_type"]
            amount = pending[hatch_hash]["amount"]
        else:
            creature_type = "croc"  # Default fallback
            amount = 1.0
        
        self.start_redemption(hatch_hash, validation_key, creature_type, amount)
    
    def redeem_all_pending(self):
        """Redeem all pending hatchings"""
        pending = self.config_manager.get_pending_hatchings()
        
        if not pending:
            QMessageBox.information(self, "No Pending", "No pending hatchings to redeem")
            return
        
        self.redemption_progress.setVisible(True)
        self.redemption_progress.setMaximum(len(pending))
        self.redemption_progress.setValue(0)
        
        # Process each pending hatching
        self.pending_redemptions = list(pending.items())
        self.current_redemption_index = 0
        self.process_next_redemption()
    
    def process_next_redemption(self):
        """Process the next redemption in queue"""
        if self.current_redemption_index >= len(self.pending_redemptions):
            # All done
            self.redemption_progress.setVisible(False)
            self.log_message("✅ All pending redemptions completed!")
            return
        
        hatch_hash, data = self.pending_redemptions[self.current_redemption_index]
        self.start_redemption(
            hatch_hash, data["validation_key"], 
            data["creature_type"], data["amount"]
        )
    
    def start_redemption(self, hatch_hash: str, validation_key: str, 
                        creature_type: str, amount: float):
        """Start a redemption process"""
        if not self.wallet:
            QMessageBox.critical(self, "Wallet Error", "No wallet available")
            return
        
        self.redemption_worker = RedemptionWorker(
            self.wallet, hatch_hash, validation_key, creature_type, amount
        )
        self.redemption_worker.redemption_complete.connect(self.on_redemption_complete)
        self.redemption_worker.error_occurred.connect(self.on_redemption_error)
        self.redemption_worker.start()
        
        self.log_message(f"🔄 Starting redemption: {hatch_hash[:8]}...")
    
    def on_redemption_complete(self, result: Dict):
        """Handle successful redemption"""
        if result.get("success"):
            hatch_hash = result["hatch_hash"]
            tx_hash = result.get("tx_hash")
            amount = result.get("amount", 0)
            token_type = result.get("token_type", "GAT")
            
            # Mark as redeemed and clear key if enabled
            self.config_manager.mark_redeemed(hatch_hash, tx_hash)
            
            self.log_message(f"✅ Redeemed: {hatch_hash[:8]}... → {amount} {token_type}")
            self.log_message(f"🔗 TX: {tx_hash}")
            
            # Clear input fields
            self.manual_hash_edit.clear()
            self.manual_key_edit.clear()
            
        else:
            error = result.get("error", "Unknown error")
            self.log_message(f"❌ Redemption failed: {error}")
        
        # Continue with next redemption if processing queue
        if hasattr(self, 'current_redemption_index'):
            self.current_redemption_index += 1
            self.redemption_progress.setValue(self.current_redemption_index)
            QTimer.singleShot(1000, self.process_next_redemption)  # Wait 1 second
        
        self.refresh_data()
    
    def on_redemption_error(self, error: str):
        """Handle redemption error"""
        self.log_message(f"❌ Redemption error: {error}")
        
        # Continue with next redemption if processing queue
        if hasattr(self, 'current_redemption_index'):
            self.current_redemption_index += 1
            self.redemption_progress.setValue(self.current_redemption_index)
            QTimer.singleShot(1000, self.process_next_redemption)
    
    def clear_redeemed_keys(self):
        """Clear all redeemed keys"""
        reply = QMessageBox.question(
            self, "Clear Keys", 
            "Clear all redeemed keys? They will be backed up.",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            cleared_count = self.config_manager.clear_all_redeemed_keys()
            self.log_message(f"🗑️ Cleared {cleared_count} redeemed keys")
            self.refresh_data()
    
    def update_auto_clear_setting(self, state):
        """Update auto-clear setting"""
        self.config_manager.config["auto_clear_redeemed"] = state == 2  # Qt.Checked
        self.config_manager.save_config()
    
    def refresh_data(self):
        """Refresh all data displays"""
        self.refresh_balances()
        self.refresh_pending_table()
        self.refresh_history()
        self.refresh_statistics()
    
    def refresh_balances(self):
        """Refresh wallet balances"""
        if self.wallet:
            balances = self.wallet.get_all_balances()
            self.gat_balance_label.setText(f"{balances['GAT']:.2f} GAT")
            self.dino_balance_label.setText(f"{balances['DINO']:.2f} DINO")
            self.gatgov_balance_label.setText(f"{balances['GATGOV']:.2f} GATGOV")
    
    def refresh_pending_table(self):
        """Refresh pending hatchings table"""
        pending = self.config_manager.get_pending_hatchings()
        
        self.pending_table.setRowCount(len(pending))
        for row, (hatch_hash, data) in enumerate(pending.items()):
            self.pending_table.setItem(row, 0, QTableWidgetItem(hatch_hash[:16] + "..."))
            self.pending_table.setItem(row, 1, QTableWidgetItem(data["creature_type"]))
            self.pending_table.setItem(row, 2, QTableWidgetItem(f"{data['amount']:.2f}"))
            
            timestamp = datetime.fromtimestamp(data["timestamp"])
            self.pending_table.setItem(row, 3, QTableWidgetItem(timestamp.strftime("%Y-%m-%d %H:%M")))
    
    def refresh_history(self):
        """Refresh transaction history"""
        redeemed = self.config_manager.config.get("redeemed_hatchings", [])
        
        self.history_table.setRowCount(len(redeemed))
        for row, redemption in enumerate(redeemed):
            timestamp = datetime.fromtimestamp(redemption["redeemed_at"])
            
            self.history_table.setItem(row, 0, QTableWidgetItem(timestamp.strftime("%Y-%m-%d %H:%M")))
            self.history_table.setItem(row, 1, QTableWidgetItem(redemption["hatch_hash"][:16] + "..."))
            self.history_table.setItem(row, 2, QTableWidgetItem("Redeemed"))  # Type
            self.history_table.setItem(row, 3, QTableWidgetItem("N/A"))  # Amount
            self.history_table.setItem(row, 4, QTableWidgetItem(redemption.get("tx_hash", "N/A")[:16] + "..."))
            self.history_table.setItem(row, 5, QTableWidgetItem("✅ Complete"))
    
    def refresh_statistics(self):
        """Refresh statistics"""
        pending_count = len(self.config_manager.get_pending_hatchings())
        redeemed_count = self.config_manager.get_redeemed_count()
        backup_count = len(self.config_manager.config.get("backup_keys", {}))
        
        self.pending_count_label.setText(str(pending_count))
        self.redeemed_count_label.setText(str(redeemed_count))
        self.backup_count_label.setText(str(backup_count))
    
    def log_message(self, message: str):
        """Add message to redemption log"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.redemption_log.append(f"[{timestamp}] {message}")
        
        # Keep log size manageable
        if self.redemption_log.document().lineCount() > 100:
            cursor = self.redemption_log.textCursor()
            cursor.movePosition(cursor.Start)
            cursor.select(cursor.LineUnderCursor)
            cursor.removeSelectedText()


def main():
    """Main application entry point"""
    app = QApplication(sys.argv)
    
    # Set application properties
    app.setApplicationName("GAT Coin Wallet")
    app.setApplicationVersion("1.0.0")
    app.setOrganizationName("GaTorrent")
    
    # Create and show wallet
    wallet = GATWalletApp()
    wallet.show()
    
    # Start event loop
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()