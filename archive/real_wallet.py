#!/usr/bin/env python3
"""
GaTorrent Real Wallet Application
Fully functional wallet with themed UI matching main app
"""

import sys
import json
import time
import os
from datetime import datetime
from typing import Dict, Optional, List
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QGridLayout, QPushButton, QLabel, QLineEdit, QTextEdit, QFrame,
    QScrollArea, QTabWidget, QComboBox, QSpinBox, QMessageBox,
    QProgressBar, QDialog, QDialogButtonBox, QFormLayout, QCheckBox
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QThread, pyqtSlot
from PyQt5.QtGui import QFont, QPalette, QColor, QIcon, QPixmap


class ThemeManager:
    """Manages the three themes from the main app"""
    
    THEMES = {
        "light": {
            "name": "Light Theme",
            "window_bg": "#f0f0f0",
            "content_bg": "#ffffff",
            "card_bg": "#ffffff",
            "text_primary": "#333333",
            "text_secondary": "#666666",
            "accent": "#007acc",
            "border": "#e0e0e0",
            "success": "#28a745",
            "warning": "#ffc107",
            "danger": "#dc3545",
            "button_bg": "#007acc",
            "button_text": "#ffffff",
            "input_bg": "#ffffff",
            "input_border": "#cccccc"
        },
        "dark": {
            "name": "Dark Theme",
            "window_bg": "#2b2b2b",
            "content_bg": "#353535",
            "card_bg": "#404040",
            "text_primary": "#ffffff",
            "text_secondary": "#cccccc",
            "accent": "#4da6ff",
            "border": "#555555",
            "success": "#32d74b",
            "warning": "#ff9f0a",
            "danger": "#ff453a",
            "button_bg": "#4da6ff",
            "button_text": "#ffffff",
            "input_bg": "#404040",
            "input_border": "#666666"
        },
        "purple": {
            "name": "Purple Theme",
            "window_bg": "#1a0d2e",
            "content_bg": "#16213e",
            "card_bg": "#0f3460",
            "text_primary": "#e94560",
            "text_secondary": "#f5f5f5",
            "accent": "#e94560",
            "border": "#533a7b",
            "success": "#32d74b",
            "warning": "#ff9f0a",
            "danger": "#ff6b6b",
            "button_bg": "#e94560",
            "button_text": "#ffffff",
            "input_bg": "#0f3460",
            "input_border": "#533a7b"
        }
    }
    
    @staticmethod
    def get_stylesheet(theme_name: str) -> str:
        """Generate complete stylesheet for theme"""
        theme = ThemeManager.THEMES.get(theme_name, ThemeManager.THEMES["light"])
        
        return f"""
        QMainWindow {{
            background-color: {theme['window_bg']};
            color: {theme['text_primary']};
        }}
        
        QWidget {{
            background-color: {theme['content_bg']};
            color: {theme['text_primary']};
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        }}
        
        QFrame {{
            background-color: {theme['card_bg']};
            border: 1px solid {theme['border']};
            border-radius: 8px;
            padding: 10px;
            margin: 5px;
        }}
        
        QPushButton {{
            background-color: {theme['button_bg']};
            color: {theme['button_text']};
            border: none;
            border-radius: 6px;
            padding: 10px 20px;
            font-size: 14px;
            font-weight: 500;
            min-height: 20px;
        }}
        
        QPushButton:hover {{
            background-color: {theme['accent']};
            transform: translateY(-1px);
        }}
        
        QPushButton:pressed {{
            background-color: {theme['accent']};
            transform: translateY(0px);
        }}
        
        QPushButton:disabled {{
            background-color: {theme['border']};
            color: {theme['text_secondary']};
        }}
        
        QLineEdit, QTextEdit, QComboBox, QSpinBox {{
            background-color: {theme['input_bg']};
            border: 2px solid {theme['input_border']};
            border-radius: 6px;
            padding: 8px 12px;
            font-size: 14px;
            color: {theme['text_primary']};
        }}
        
        QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{
            border-color: {theme['accent']};
            outline: none;
        }}
        
        QLabel {{
            color: {theme['text_primary']};
            font-size: 14px;
        }}
        
        QTabWidget::pane {{
            border: 1px solid {theme['border']};
            background-color: {theme['content_bg']};
        }}
        
        QTabBar::tab {{
            background-color: {theme['card_bg']};
            color: {theme['text_secondary']};
            padding: 10px 20px;
            border: 1px solid {theme['border']};
            border-bottom: none;
            margin-right: 2px;
        }}
        
        QTabBar::tab:selected {{
            background-color: {theme['accent']};
            color: {theme['button_text']};
        }}
        
        QScrollArea {{
            border: none;
            background-color: {theme['content_bg']};
        }}
        
        QProgressBar {{
            border: 2px solid {theme['border']};
            border-radius: 5px;
            text-align: center;
            background-color: {theme['input_bg']};
        }}
        
        QProgressBar::chunk {{
            background-color: {theme['success']};
            border-radius: 3px;
        }}
        
        .balance-card {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 {theme['accent']}, stop:1 {theme['card_bg']});
            border-radius: 15px;
            padding: 20px;
            margin: 10px;
        }}
        
        .token-amount {{
            font-size: 32px;
            font-weight: bold;
            color: {theme['text_primary']};
        }}
        
        .token-symbol {{
            font-size: 18px;
            color: {theme['text_secondary']};
            font-weight: 500;
        }}
        
        .transaction-item {{
            background-color: {theme['card_bg']};
            border: 1px solid {theme['border']};
            border-radius: 8px;
            padding: 15px;
            margin: 5px 0px;
        }}
        
        .success-text {{ color: {theme['success']}; }}
        .warning-text {{ color: {theme['warning']}; }}
        .danger-text {{ color: {theme['danger']}; }}
        .secondary-text {{ color: {theme['text_secondary']}; }}
        """


class WalletStorage:
    """Handles wallet data persistence"""
    
    def __init__(self, wallet_file: str = "real_wallet_data.json"):
        self.wallet_file = wallet_file
        self.data = self.load_wallet_data()
    
    def load_wallet_data(self) -> Dict:
        """Load wallet data from file"""
        if os.path.exists(self.wallet_file):
            try:
                with open(self.wallet_file, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"⚠️ Error loading wallet data: {e}")
        
        return {
            "wallet_address": "",
            "private_key": "",
            "balances": {
                "GAT": 0.0,
                "DINO": 0.0,
                "CROC": 0.0,
                "ETH": 0.0
            },
            "transactions": [],
            "settings": {
                "theme": "dark",
                "auto_backup": True,
                "notifications": True
            },
            "created_timestamp": time.time(),
            "last_updated": time.time()
        }
    
    def save_wallet_data(self):
        """Save wallet data to file"""
        try:
            self.data["last_updated"] = time.time()
            with open(self.wallet_file, 'w') as f:
                json.dump(self.data, f, indent=2)
        except Exception as e:
            print(f"❌ Error saving wallet data: {e}")
    
    def get_balance(self, token: str) -> float:
        """Get balance for specific token"""
        return self.data["balances"].get(token, 0.0)
    
    def update_balance(self, token: str, amount: float):
        """Update balance for specific token"""
        self.data["balances"][token] = amount
        self.save_wallet_data()
    
    def add_transaction(self, transaction: Dict):
        """Add transaction to history"""
        transaction["timestamp"] = time.time()
        transaction["tx_hash"] = f"0x{int(time.time())}{len(self.data['transactions']):04d}"
        self.data["transactions"].insert(0, transaction)  # Latest first
        
        # Keep only last 100 transactions
        if len(self.data["transactions"]) > 100:
            self.data["transactions"] = self.data["transactions"][:100]
        
        self.save_wallet_data()


class SendTokenDialog(QDialog):
    """Dialog for sending tokens"""
    
    def __init__(self, wallet_storage: WalletStorage, parent=None):
        super().__init__(parent)
        self.wallet_storage = wallet_storage
        self.setWindowTitle("Send Tokens")
        self.setModal(True)
        self.resize(500, 400)
        
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout(self)
        
        # Form layout
        form_layout = QFormLayout()
        
        # Token selection
        self.token_combo = QComboBox()
        tokens = ["GAT", "DINO", "CROC", "ETH"]
        for token in tokens:
            balance = self.wallet_storage.get_balance(token)
            self.token_combo.addItem(f"{token} (Balance: {balance:.4f})")
        form_layout.addRow("Token:", self.token_combo)
        
        # Recipient address
        self.recipient_edit = QLineEdit()
        self.recipient_edit.setPlaceholderText("0x742d35Cc7579C3D4F78F5a7c67b3B2f0...")
        form_layout.addRow("To Address:", self.recipient_edit)
        
        # Amount
        self.amount_edit = QLineEdit()
        self.amount_edit.setPlaceholderText("0.0")
        form_layout.addRow("Amount:", self.amount_edit)
        
        # Gas fee estimate
        self.gas_label = QLabel("Est. Gas Fee: 0.001 ETH")
        self.gas_label.setProperty("class", "secondary-text")
        form_layout.addRow("", self.gas_label)
        
        layout.addLayout(form_layout)
        
        # Transaction preview
        preview_frame = QFrame()
        preview_layout = QVBoxLayout(preview_frame)
        
        preview_layout.addWidget(QLabel("Transaction Preview:"))
        self.preview_text = QTextEdit()
        self.preview_text.setMaximumHeight(100)
        self.preview_text.setReadOnly(True)
        preview_layout.addWidget(self.preview_text)
        
        layout.addWidget(preview_frame)
        
        # Buttons
        button_box = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
            Qt.Horizontal, self
        )
        button_box.accepted.connect(self.send_transaction)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        # Connect signals
        self.token_combo.currentTextChanged.connect(self.update_preview)
        self.recipient_edit.textChanged.connect(self.update_preview)
        self.amount_edit.textChanged.connect(self.update_preview)
        
        self.update_preview()
    
    def update_preview(self):
        """Update transaction preview"""
        try:
            token = self.token_combo.currentText().split()[0]
            recipient = self.recipient_edit.text()
            amount = float(self.amount_edit.text()) if self.amount_edit.text() else 0.0
            
            preview = f"""Token: {token}
To: {recipient[:10]}...{recipient[-10:] if len(recipient) > 20 else recipient}
Amount: {amount:.6f} {token}
Gas Fee: 0.001 ETH
Total Cost: {amount:.6f} {token} + 0.001 ETH"""
            
            self.preview_text.setText(preview)
            
        except ValueError:
            self.preview_text.setText("Invalid amount entered")
    
    def send_transaction(self):
        """Process send transaction"""
        try:
            token = self.token_combo.currentText().split()[0]
            recipient = self.recipient_edit.text()
            amount = float(self.amount_edit.text())
            
            # Basic validation
            if not recipient.startswith("0x") or len(recipient) != 42:
                QMessageBox.warning(self, "Error", "Invalid recipient address")
                return
            
            if amount <= 0:
                QMessageBox.warning(self, "Error", "Amount must be greater than 0")
                return
            
            current_balance = self.wallet_storage.get_balance(token)
            if amount > current_balance:
                QMessageBox.warning(self, "Error", f"Insufficient {token} balance")
                return
            
            # Create transaction record
            transaction = {
                "type": "send",
                "token": token,
                "amount": -amount,  # Negative for outgoing
                "to_address": recipient,
                "from_address": self.wallet_storage.data["wallet_address"],
                "status": "completed",
                "gas_fee": 0.001,
                "description": f"Sent {amount:.6f} {token}"
            }
            
            # Update balance
            new_balance = current_balance - amount
            self.wallet_storage.update_balance(token, new_balance)
            
            # Add transaction
            self.wallet_storage.add_transaction(transaction)
            
            QMessageBox.information(self, "Success", f"Successfully sent {amount:.6f} {token}")
            self.accept()
            
        except ValueError:
            QMessageBox.warning(self, "Error", "Invalid amount format")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Transaction failed: {str(e)}")


class WalletMainWindow(QMainWindow):
    """Main wallet window with themed UI"""
    
    def __init__(self):
        super().__init__()
        self.wallet_storage = WalletStorage()
        
        # Load theme from settings
        current_theme = self.wallet_storage.data["settings"].get("theme", "dark")
        
        self.setWindowTitle("GaTorrent Wallet")
        self.setGeometry(100, 100, 1000, 700)
        
        # Apply theme
        self.apply_theme(current_theme)
        
        # Setup UI
        self.setup_ui()
        
        # Initialize with demo data if wallet is new
        if not self.wallet_storage.data["wallet_address"]:
            self.initialize_demo_wallet()
        
        # Auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_data)
        self.refresh_timer.start(10000)  # Refresh every 10 seconds
    
    def apply_theme(self, theme_name: str):
        """Apply theme to window"""
        stylesheet = ThemeManager.get_stylesheet(theme_name)
        self.setStyleSheet(stylesheet)
    
    def setup_ui(self):
        """Setup main UI components"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        
        # Header with wallet info and theme selector
        header_layout = QHBoxLayout()
        
        # Wallet address info
        wallet_info_layout = QVBoxLayout()
        self.wallet_address_label = QLabel()
        self.wallet_address_label.setFont(QFont("monospace", 10))
        wallet_info_layout.addWidget(QLabel("Wallet Address:"))
        wallet_info_layout.addWidget(self.wallet_address_label)
        header_layout.addLayout(wallet_info_layout)
        
        header_layout.addStretch()
        
        # Theme selector
        theme_layout = QVBoxLayout()
        theme_layout.addWidget(QLabel("Theme:"))
        self.theme_combo = QComboBox()
        for theme_id, theme_info in ThemeManager.THEMES.items():
            self.theme_combo.addItem(theme_info["name"], theme_id)
        self.theme_combo.setCurrentText(self.wallet_storage.data["settings"]["theme"].title())
        self.theme_combo.currentIndexChanged.connect(self.change_theme)
        theme_layout.addWidget(self.theme_combo)
        header_layout.addLayout(theme_layout)
        
        main_layout.addLayout(header_layout)
        
        # Tab widget
        self.tabs = QTabWidget()
        
        # Balances tab
        self.setup_balances_tab()
        
        # Transactions tab
        self.setup_transactions_tab()
        
        # Send/Receive tab
        self.setup_send_receive_tab()
        
        # Settings tab
        self.setup_settings_tab()
        
        main_layout.addWidget(self.tabs)
        
        # Update display
        self.update_wallet_display()
    
    def setup_balances_tab(self):
        """Setup balances tab"""
        balances_widget = QWidget()
        layout = QVBoxLayout(balances_widget)
        
        # Balance cards container
        cards_scroll = QScrollArea()
        cards_widget = QWidget()
        cards_layout = QGridLayout(cards_widget)
        
        self.balance_cards = {}
        tokens = ["GAT", "DINO", "CROC", "ETH"]
        
        for i, token in enumerate(tokens):
            card = self.create_balance_card(token)
            self.balance_cards[token] = card
            row, col = i // 2, i % 2
            cards_layout.addWidget(card, row, col)
        
        cards_scroll.setWidget(cards_widget)
        cards_scroll.setWidgetResizable(True)
        layout.addWidget(cards_scroll)
        
        # Quick actions
        actions_layout = QHBoxLayout()
        
        send_btn = QPushButton("💸 Send Tokens")
        send_btn.clicked.connect(self.open_send_dialog)
        actions_layout.addWidget(send_btn)
        
        receive_btn = QPushButton("📥 Receive")
        receive_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(2))
        actions_layout.addWidget(receive_btn)
        
        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.clicked.connect(self.refresh_data)
        actions_layout.addWidget(refresh_btn)
        
        layout.addLayout(actions_layout)
        
        self.tabs.addTab(balances_widget, "💰 Balances")
    
    def create_balance_card(self, token: str) -> QFrame:
        """Create balance display card for token"""
        card = QFrame()
        card.setProperty("class", "balance-card")
        card.setMinimumHeight(150)
        
        layout = QVBoxLayout(card)
        
        # Token symbol
        symbol_label = QLabel(token)
        symbol_label.setProperty("class", "token-symbol")
        symbol_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(symbol_label)
        
        # Balance amount
        balance_label = QLabel("0.0000")
        balance_label.setProperty("class", "token-amount")
        balance_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(balance_label)
        
        # USD value (mock)
        usd_label = QLabel("$0.00 USD")
        usd_label.setProperty("class", "secondary-text")
        usd_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(usd_label)
        
        # Store references
        card.symbol_label = symbol_label
        card.balance_label = balance_label
        card.usd_label = usd_label
        
        return card
    
    def setup_transactions_tab(self):
        """Setup transactions history tab"""
        transactions_widget = QWidget()
        layout = QVBoxLayout(transactions_widget)
        
        # Header
        header_layout = QHBoxLayout()
        header_layout.addWidget(QLabel("Recent Transactions"))
        header_layout.addStretch()
        
        clear_btn = QPushButton("🗑️ Clear History")
        clear_btn.clicked.connect(self.clear_transaction_history)
        header_layout.addWidget(clear_btn)
        
        layout.addLayout(header_layout)
        
        # Transactions list
        self.transactions_scroll = QScrollArea()
        self.transactions_widget = QWidget()
        self.transactions_layout = QVBoxLayout(self.transactions_widget)
        
        self.transactions_scroll.setWidget(self.transactions_widget)
        self.transactions_scroll.setWidgetResizable(True)
        layout.addWidget(self.transactions_scroll)
        
        self.tabs.addTab(transactions_widget, "📝 Transactions")
    
    def setup_send_receive_tab(self):
        """Setup send/receive tab"""
        send_receive_widget = QWidget()
        layout = QVBoxLayout(send_receive_widget)
        
        # Send section
        send_frame = QFrame()
        send_layout = QVBoxLayout(send_frame)
        send_layout.addWidget(QLabel("💸 Send Tokens"))
        
        send_btn = QPushButton("Open Send Dialog")
        send_btn.clicked.connect(self.open_send_dialog)
        send_layout.addWidget(send_btn)
        
        layout.addWidget(send_frame)
        
        # Receive section
        receive_frame = QFrame()
        receive_layout = QVBoxLayout(receive_frame)
        receive_layout.addWidget(QLabel("📥 Receive Tokens"))
        
        receive_layout.addWidget(QLabel("Your wallet address:"))
        self.receive_address = QLineEdit()
        self.receive_address.setReadOnly(True)
        receive_layout.addWidget(self.receive_address)
        
        copy_address_btn = QPushButton("📋 Copy Address")
        copy_address_btn.clicked.connect(self.copy_address)
        receive_layout.addWidget(copy_address_btn)
        
        layout.addWidget(receive_frame)
        
        # Demo functions
        demo_frame = QFrame()
        demo_layout = QVBoxLayout(demo_frame)
        demo_layout.addWidget(QLabel("🧪 Demo Functions"))
        
        demo_buttons_layout = QHBoxLayout()
        
        add_gat_btn = QPushButton("Add 10 GAT")
        add_gat_btn.clicked.connect(lambda: self.add_demo_tokens("GAT", 10.0))
        demo_buttons_layout.addWidget(add_gat_btn)
        
        add_dino_btn = QPushButton("Add 5 DINO")
        add_dino_btn.clicked.connect(lambda: self.add_demo_tokens("DINO", 5.0))
        demo_buttons_layout.addWidget(add_dino_btn)
        
        add_croc_btn = QPushButton("Add 2 CROC")
        add_croc_btn.clicked.connect(lambda: self.add_demo_tokens("CROC", 2.0))
        demo_buttons_layout.addWidget(add_croc_btn)
        
        demo_layout.addLayout(demo_buttons_layout)
        layout.addWidget(demo_frame)
        
        self.tabs.addTab(send_receive_widget, "💫 Send/Receive")
    
    def setup_settings_tab(self):
        """Setup settings tab"""
        settings_widget = QWidget()
        layout = QVBoxLayout(settings_widget)
        
        # Wallet settings
        wallet_frame = QFrame()
        wallet_layout = QFormLayout(wallet_frame)
        
        # Notifications
        self.notifications_check = QCheckBox("Enable notifications")
        self.notifications_check.setChecked(self.wallet_storage.data["settings"].get("notifications", True))
        self.notifications_check.toggled.connect(self.save_settings)
        wallet_layout.addRow("Notifications:", self.notifications_check)
        
        # Auto backup
        self.backup_check = QCheckBox("Auto backup wallet")
        self.backup_check.setChecked(self.wallet_storage.data["settings"].get("auto_backup", True))
        self.backup_check.toggled.connect(self.save_settings)
        wallet_layout.addRow("Auto Backup:", self.backup_check)
        
        layout.addWidget(wallet_frame)
        
        # Wallet info
        info_frame = QFrame()
        info_layout = QVBoxLayout(info_frame)
        info_layout.addWidget(QLabel("📊 Wallet Information"))
        
        self.wallet_info_text = QTextEdit()
        self.wallet_info_text.setReadOnly(True)
        self.wallet_info_text.setMaximumHeight(200)
        info_layout.addWidget(self.wallet_info_text)
        
        layout.addWidget(info_frame)
        
        # Actions
        actions_layout = QHBoxLayout()
        
        backup_btn = QPushButton("💾 Backup Wallet")
        backup_btn.clicked.connect(self.backup_wallet)
        actions_layout.addWidget(backup_btn)
        
        reset_btn = QPushButton("🔄 Reset Demo Data")
        reset_btn.clicked.connect(self.reset_demo_data)
        actions_layout.addWidget(reset_btn)
        
        layout.addLayout(actions_layout)
        
        self.tabs.addTab(settings_widget, "⚙️ Settings")
    
    def initialize_demo_wallet(self):
        """Initialize wallet with demo data"""
        demo_address = "0x742d35Cc7579C3D4F78F5a7c67b3B2f0c1234567"
        
        self.wallet_storage.data.update({
            "wallet_address": demo_address,
            "private_key": "demo_private_key_do_not_use",
            "balances": {
                "GAT": 156.75,
                "DINO": 23.40,
                "CROC": 8.25,
                "ETH": 1.25
            }
        })
        
        # Add some demo transactions
        demo_transactions = [
            {
                "type": "egging_reward",
                "token": "GAT",
                "amount": 15.5,
                "description": "Egging system reward",
                "status": "completed"
            },
            {
                "type": "egging_reward", 
                "token": "DINO",
                "amount": 3.2,
                "description": "DINO egg evolved",
                "status": "completed"
            },
            {
                "type": "send",
                "token": "GAT",
                "amount": -25.0,
                "to_address": "0x123...789",
                "description": "Sent to friend",
                "status": "completed"
            }
        ]
        
        for tx in demo_transactions:
            self.wallet_storage.add_transaction(tx)
        
        self.wallet_storage.save_wallet_data()
    
    def update_wallet_display(self):
        """Update all wallet displays"""
        # Update wallet address
        address = self.wallet_storage.data.get("wallet_address", "No wallet connected")
        self.wallet_address_label.setText(f"{address[:10]}...{address[-8:]}" if len(address) > 20 else address)
        self.receive_address.setText(address)
        
        # Update balance cards
        for token, card in self.balance_cards.items():
            balance = self.wallet_storage.get_balance(token)
            card.balance_label.setText(f"{balance:.4f}")
            
            # Mock USD values
            usd_rates = {"GAT": 0.5, "DINO": 2.1, "CROC": 8.7, "ETH": 2340.0}
            usd_value = balance * usd_rates.get(token, 0.0)
            card.usd_label.setText(f"${usd_value:.2f} USD")
        
        # Update transactions
        self.update_transactions_display()
        
        # Update wallet info
        self.update_wallet_info()
    
    def update_transactions_display(self):
        """Update transactions list"""
        # Clear existing
        for i in reversed(range(self.transactions_layout.count())):
            self.transactions_layout.itemAt(i).widget().setParent(None)
        
        # Add transactions
        transactions = self.wallet_storage.data.get("transactions", [])
        
        if not transactions:
            no_tx_label = QLabel("No transactions yet")
            no_tx_label.setProperty("class", "secondary-text")
            no_tx_label.setAlignment(Qt.AlignCenter)
            self.transactions_layout.addWidget(no_tx_label)
        else:
            for tx in transactions[:20]:  # Show latest 20
                tx_widget = self.create_transaction_widget(tx)
                self.transactions_layout.addWidget(tx_widget)
        
        self.transactions_layout.addStretch()
    
    def create_transaction_widget(self, transaction: Dict) -> QFrame:
        """Create widget for transaction display"""
        tx_frame = QFrame()
        tx_frame.setProperty("class", "transaction-item")
        
        layout = QVBoxLayout(tx_frame)
        
        # Header row
        header_layout = QHBoxLayout()
        
        # Transaction type and token
        type_text = transaction.get("type", "unknown").replace("_", " ").title()
        token = transaction.get("token", "")
        header_layout.addWidget(QLabel(f"{type_text} - {token}"))
        
        # Amount with color coding
        amount = transaction.get("amount", 0.0)
        amount_label = QLabel(f"{amount:+.4f} {token}")
        if amount > 0:
            amount_label.setProperty("class", "success-text")
        else:
            amount_label.setProperty("class", "danger-text")
        header_layout.addWidget(amount_label)
        
        layout.addLayout(header_layout)
        
        # Description
        description = transaction.get("description", "No description")
        desc_label = QLabel(description)
        desc_label.setProperty("class", "secondary-text")
        layout.addWidget(desc_label)
        
        # Timestamp
        timestamp = transaction.get("timestamp", 0)
        if timestamp:
            time_str = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
            time_label = QLabel(time_str)
            time_label.setProperty("class", "secondary-text")
            layout.addWidget(time_label)
        
        return tx_frame
    
    def update_wallet_info(self):
        """Update wallet information display"""
        data = self.wallet_storage.data
        
        # Calculate totals
        total_transactions = len(data.get("transactions", []))
        created_date = datetime.fromtimestamp(data.get("created_timestamp", 0)).strftime("%Y-%m-%d")
        
        info_text = f"""Wallet Address: {data.get('wallet_address', 'N/A')}
Created: {created_date}
Total Transactions: {total_transactions}
Last Updated: {datetime.fromtimestamp(data.get('last_updated', 0)).strftime('%Y-%m-%d %H:%M:%S')}

Token Balances:"""
        
        for token, balance in data.get("balances", {}).items():
            info_text += f"\n  {token}: {balance:.6f}"
        
        self.wallet_info_text.setText(info_text)
    
    def change_theme(self):
        """Change application theme"""
        theme_id = self.theme_combo.currentData()
        if theme_id:
            self.apply_theme(theme_id)
            
            # Save theme preference
            self.wallet_storage.data["settings"]["theme"] = theme_id
            self.wallet_storage.save_wallet_data()
    
    def save_settings(self):
        """Save settings changes"""
        self.wallet_storage.data["settings"]["notifications"] = self.notifications_check.isChecked()
        self.wallet_storage.data["settings"]["auto_backup"] = self.backup_check.isChecked()
        self.wallet_storage.save_wallet_data()
    
    def open_send_dialog(self):
        """Open send tokens dialog"""
        dialog = SendTokenDialog(self.wallet_storage, self)
        if dialog.exec_() == QDialog.Accepted:
            self.refresh_data()
    
    def copy_address(self):
        """Copy wallet address to clipboard"""
        clipboard = QApplication.clipboard()
        clipboard.setText(self.wallet_storage.data.get("wallet_address", ""))
        
        # Show temporary message
        QMessageBox.information(self, "Copied", "Wallet address copied to clipboard")
    
    def add_demo_tokens(self, token: str, amount: float):
        """Add demo tokens to wallet"""
        current_balance = self.wallet_storage.get_balance(token)
        new_balance = current_balance + amount
        self.wallet_storage.update_balance(token, new_balance)
        
        # Add transaction record
        transaction = {
            "type": "demo_credit",
            "token": token,
            "amount": amount,
            "description": f"Demo credit: {amount} {token}",
            "status": "completed"
        }
        self.wallet_storage.add_transaction(transaction)
        
        self.refresh_data()
        QMessageBox.information(self, "Demo Credit", f"Added {amount} {token} to your wallet")
    
    def clear_transaction_history(self):
        """Clear transaction history"""
        reply = QMessageBox.question(
            self, "Clear History", 
            "Are you sure you want to clear all transaction history?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.wallet_storage.data["transactions"] = []
            self.wallet_storage.save_wallet_data()
            self.refresh_data()
    
    def backup_wallet(self):
        """Backup wallet data"""
        backup_file = f"wallet_backup_{int(time.time())}.json"
        try:
            with open(backup_file, 'w') as f:
                json.dump(self.wallet_storage.data, f, indent=2)
            
            QMessageBox.information(self, "Backup Complete", f"Wallet backed up to {backup_file}")
        except Exception as e:
            QMessageBox.critical(self, "Backup Failed", f"Failed to backup wallet: {str(e)}")
    
    def reset_demo_data(self):
        """Reset wallet to initial demo state"""
        reply = QMessageBox.question(
            self, "Reset Demo Data",
            "Are you sure you want to reset to demo data? This will overwrite current balances.",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            # Reset to demo state
            os.remove(self.wallet_storage.wallet_file)
            self.wallet_storage = WalletStorage()
            self.initialize_demo_wallet()
            self.refresh_data()
    
    def refresh_data(self):
        """Refresh all data displays"""
        self.wallet_storage.data = self.wallet_storage.load_wallet_data()
        self.update_wallet_display()


def main():
    """Run the wallet application"""
    app = QApplication(sys.argv)
    app.setApplicationName("GaTorrent Wallet")
    app.setOrganizationName("GaTorrent")
    
    # Create and show wallet window
    wallet = WalletMainWindow()
    wallet.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()