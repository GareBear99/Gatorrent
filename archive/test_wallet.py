#!/usr/bin/env python3
"""
Plain Testing Wallet for GaTorrent
Simple wallet without themes for testing purposes
"""

import sys
import json
import time
import os
from datetime import datetime
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QPushButton, QLabel, QLineEdit, QTextEdit, QMessageBox, QFormLayout
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont


class TestWalletStorage:
    """Simple wallet storage for testing"""
    
    def __init__(self, wallet_file="test_wallet_data.json"):
        self.wallet_file = wallet_file
        self.data = self.load_wallet_data()
    
    def load_wallet_data(self):
        if os.path.exists(self.wallet_file):
            try:
                with open(self.wallet_file, 'r') as f:
                    return json.load(f)
            except:
                pass
        
        return {
            "wallet_address": "0xTEST123456789abcdef0123456789abcdef123456",
            "balances": {"GAT": 100.0, "DINO": 50.0, "CROC": 25.0, "ETH": 5.0},
            "transactions": [],
            "last_updated": time.time()
        }
    
    def save_wallet_data(self):
        self.data["last_updated"] = time.time()
        try:
            with open(self.wallet_file, 'w') as f:
                json.dump(self.data, f, indent=2)
        except Exception as e:
            print(f"Error saving: {e}")
    
    def get_balance(self, token):
        return self.data["balances"].get(token, 0.0)
    
    def update_balance(self, token, amount):
        self.data["balances"][token] = amount
        self.save_wallet_data()
    
    def add_transaction(self, tx_type, token, amount, description):
        transaction = {
            "type": tx_type,
            "token": token,
            "amount": amount,
            "description": description,
            "timestamp": time.time(),
            "tx_hash": f"0xTEST{int(time.time())}"
        }
        self.data["transactions"].insert(0, transaction)
        
        # Keep only 50 transactions
        if len(self.data["transactions"]) > 50:
            self.data["transactions"] = self.data["transactions"][:50]
        
        self.save_wallet_data()


class TestWalletWindow(QMainWindow):
    """Plain testing wallet window"""
    
    def __init__(self):
        super().__init__()
        self.wallet = TestWalletStorage()
        
        self.setWindowTitle("GaTorrent Test Wallet - Plain Version")
        self.setGeometry(200, 200, 700, 500)
        
        self.setup_ui()
        self.update_display()
        
        # Auto refresh every 5 seconds
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_display)
        self.timer.start(5000)
    
    def setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        layout = QVBoxLayout(central_widget)
        
        # Title
        title = QLabel("GaTorrent Test Wallet")
        title.setAlignment(Qt.AlignCenter)
        title.setFont(QFont("Arial", 18, QFont.Bold))
        layout.addWidget(title)
        
        # Wallet address
        address_layout = QHBoxLayout()
        address_layout.addWidget(QLabel("Address:"))
        self.address_label = QLabel()
        self.address_label.setStyleSheet("font-family: monospace; background: #f0f0f0; padding: 5px;")
        address_layout.addWidget(self.address_label)
        layout.addLayout(address_layout)
        
        # Balances
        balances_layout = QVBoxLayout()
        balances_layout.addWidget(QLabel("Token Balances:"))
        
        self.balance_labels = {}
        tokens = ["GAT", "DINO", "CROC", "ETH"]
        for token in tokens:
            balance_layout = QHBoxLayout()
            balance_layout.addWidget(QLabel(f"{token}:"))
            self.balance_labels[token] = QLabel("0.0000")
            self.balance_labels[token].setStyleSheet("font-weight: bold; color: #2196F3;")
            balance_layout.addWidget(self.balance_labels[token])
            balance_layout.addStretch()
            balances_layout.addLayout(balance_layout)
        
        layout.addLayout(balances_layout)
        
        # Test functions
        test_layout = QVBoxLayout()
        test_layout.addWidget(QLabel("Test Functions:"))
        
        test_buttons_layout = QHBoxLayout()
        
        add_gat_btn = QPushButton("Add 10 GAT")
        add_gat_btn.clicked.connect(lambda: self.add_test_tokens("GAT", 10))
        test_buttons_layout.addWidget(add_gat_btn)
        
        add_dino_btn = QPushButton("Add 5 DINO")
        add_dino_btn.clicked.connect(lambda: self.add_test_tokens("DINO", 5))
        test_buttons_layout.addWidget(add_dino_btn)
        
        add_croc_btn = QPushButton("Add 2 CROC")
        add_croc_btn.clicked.connect(lambda: self.add_test_tokens("CROC", 2))
        test_buttons_layout.addWidget(add_croc_btn)
        
        test_layout.addLayout(test_buttons_layout)
        layout.addLayout(test_layout)
        
        # Send test
        send_layout = QFormLayout()
        send_layout.addRow(QLabel("Send Test:"))
        
        self.send_token_input = QLineEdit("GAT")
        send_layout.addRow("Token:", self.send_token_input)
        
        self.send_amount_input = QLineEdit("5.0")
        send_layout.addRow("Amount:", self.send_amount_input)
        
        self.send_to_input = QLineEdit("0x123...789")
        send_layout.addRow("To:", self.send_to_input)
        
        send_btn = QPushButton("Send (Test)")
        send_btn.clicked.connect(self.test_send)
        send_layout.addRow("", send_btn)
        
        layout.addLayout(send_layout)
        
        # Transaction history
        layout.addWidget(QLabel("Recent Transactions:"))
        self.tx_display = QTextEdit()
        self.tx_display.setMaximumHeight(150)
        self.tx_display.setReadOnly(True)
        layout.addWidget(self.tx_display)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.update_display)
        button_layout.addWidget(refresh_btn)
        
        reset_btn = QPushButton("Reset Data")
        reset_btn.clicked.connect(self.reset_data)
        button_layout.addWidget(reset_btn)
        
        button_layout.addStretch()
        
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        button_layout.addWidget(close_btn)
        
        layout.addLayout(button_layout)
    
    def update_display(self):
        """Update all display elements"""
        # Update address
        address = self.wallet.data["wallet_address"]
        self.address_label.setText(f"{address[:10]}...{address[-8:]}")
        
        # Update balances
        for token, label in self.balance_labels.items():
            balance = self.wallet.get_balance(token)
            label.setText(f"{balance:.4f}")
        
        # Update transactions
        tx_text = ""
        for tx in self.wallet.data["transactions"][:10]:  # Show last 10
            timestamp = datetime.fromtimestamp(tx["timestamp"]).strftime("%H:%M:%S")
            tx_text += f"[{timestamp}] {tx['type']} - {tx['amount']:+.4f} {tx['token']} - {tx['description']}\n"
        
        if not tx_text:
            tx_text = "No transactions yet"
        
        self.tx_display.setText(tx_text)
    
    def add_test_tokens(self, token, amount):
        """Add test tokens"""
        current = self.wallet.get_balance(token)
        new_balance = current + amount
        self.wallet.update_balance(token, new_balance)
        self.wallet.add_transaction("test_credit", token, amount, f"Test credit: +{amount} {token}")
        self.update_display()
        
        QMessageBox.information(self, "Test Credit", f"Added {amount} {token} to wallet")
    
    def test_send(self):
        """Test send transaction"""
        try:
            token = self.send_token_input.text().strip().upper()
            amount = float(self.send_amount_input.text())
            to_addr = self.send_to_input.text().strip()
            
            if not token or amount <= 0 or not to_addr:
                QMessageBox.warning(self, "Invalid Input", "Please fill all fields correctly")
                return
            
            current = self.wallet.get_balance(token)
            if amount > current:
                QMessageBox.warning(self, "Insufficient Balance", f"Not enough {token}")
                return
            
            # Update balance
            new_balance = current - amount
            self.wallet.update_balance(token, new_balance)
            self.wallet.add_transaction("test_send", token, -amount, f"Test send to {to_addr[:10]}...")
            
            self.update_display()
            QMessageBox.information(self, "Send Complete", f"Sent {amount} {token} (test transaction)")
            
        except ValueError:
            QMessageBox.warning(self, "Invalid Amount", "Please enter a valid number")
    
    def reset_data(self):
        """Reset wallet data"""
        reply = QMessageBox.question(self, "Reset Data", "Reset wallet to default test data?", 
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            if os.path.exists(self.wallet.wallet_file):
                os.remove(self.wallet.wallet_file)
            self.wallet = TestWalletStorage()
            self.update_display()
            QMessageBox.information(self, "Reset Complete", "Wallet reset to default test data")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("GaTorrent Test Wallet")
    
    wallet = TestWalletWindow()
    wallet.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()