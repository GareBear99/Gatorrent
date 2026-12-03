#!/usr/bin/env python3
"""
Integrated GAT Wallet Application
Complete integration with blockchain, economics, and VPS burnage system
"""

import sys
import os
import json
import time
import asyncio
from typing import Dict, List, Optional
from datetime import datetime

try:
    from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, QHBoxLayout,
                                QWidget, QPushButton, QLabel, QLineEdit, QTextEdit,
                                QTabWidget, QTableWidget, QTableWidgetItem, QMessageBox,
                                QFormLayout, QSpinBox, QProgressBar, QGroupBox, QScrollArea,
                                QComboBox, QCheckBox, QSlider)
    from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
    from PyQt5.QtGui import QFont, QPixmap, QPalette, QColor, QIcon
except ImportError:
    print("❌ PyQt5 not installed. Run: pip install PyQt5")
    sys.exit(1)

# Import blockchain integration
from blockchain_integration import GATBlockchainIntegration

class WalletApp(QMainWindow):
    """Complete GAT wallet application with blockchain integration"""
    
    def __init__(self, main_app=None):
        super().__init__()
        self.setWindowTitle("Gatorrent Wallet - Complete Token Management")
        self.setGeometry(100, 100, 1200, 800)
        
        # Reference to main app for client key linking
        self.main_app = main_app
        
        # Initialize blockchain integration
        self.blockchain_config = {
            'rpc_url': 'http://localhost:8545',
            'chain_id': 1337,
            'vps_wallet': '0x' + 'f' * 40
        }
        self.blockchain = GATBlockchainIntegration(self.blockchain_config)
        
        # Current wallet address
        self.current_wallet = None
        
        # Auto-load linked wallet if available
        self._load_linked_wallet()
        
        # Setup UI
        self.setup_ui()
        
        # Auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.refresh_wallet_data)
        self.refresh_timer.start(5000)  # Refresh every 5 seconds
    
    def _load_linked_wallet(self):
        """Load linked wallet from main app if available"""
        if not self.main_app:
            return
            
        try:
            if hasattr(self.main_app, 'get_current_linked_wallet'):
                linked_wallet = self.main_app.get_current_linked_wallet()
                if linked_wallet:
                    self.current_wallet = linked_wallet
                    self.wallet_input.setText(linked_wallet)
                    self.status_label.setText(f"Connected to linked wallet: {linked_wallet[:10]}...")
                    print(f"Auto-loaded linked wallet: {linked_wallet}")
                    return True
        except Exception as e:
            print(f"Error loading linked wallet: {e}")
        
        return False
    
    def get_linked_client_key_id(self) -> Optional[str]:
        """Get the client key ID from the main app"""
        if not self.main_app:
            return None
            
        try:
            if hasattr(self.main_app, 'get_current_client_key_id'):
                return self.main_app.get_current_client_key_id()
        except Exception as e:
            print(f"Error getting client key ID: {e}")
        
        return None
    
    def setup_ui(self):
        """Setup the complete user interface"""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QVBoxLayout(central_widget)
        
        # Header section
        header_layout = QHBoxLayout()
        
        # Wallet connection section
        wallet_group = QGroupBox("Wallet Connection")
        wallet_layout = QHBoxLayout()
        
        self.wallet_input = QLineEdit()
        self.wallet_input.setPlaceholderText("Enter wallet address or generate new...")
        
        self.connect_btn = QPushButton("Connect Wallet")
        self.connect_btn.clicked.connect(self.connect_wallet)
        
        self.generate_btn = QPushButton("Generate New")
        self.generate_btn.clicked.connect(self.generate_new_wallet)
        
        wallet_layout.addWidget(self.wallet_input)
        wallet_layout.addWidget(self.connect_btn)
        wallet_layout.addWidget(self.generate_btn)
        wallet_group.setLayout(wallet_layout)
        
        header_layout.addWidget(wallet_group)
        main_layout.addLayout(header_layout)
        
        # Tab widget for different sections
        self.tab_widget = QTabWidget()
        main_layout.addWidget(self.tab_widget)
        
        # Setup tabs
        self.setup_balance_tab()
        self.setup_economics_tab()
        self.setup_staking_tab()
        self.setup_governance_tab()
        self.setup_vps_tab()
        self.setup_transactions_tab()
        
        # Status bar
        self.status_label = QLabel("Not connected to wallet")
        main_layout.addWidget(self.status_label)
    
    def setup_balance_tab(self):
        """Setup balance and token management tab"""
        balance_widget = QWidget()
        layout = QVBoxLayout(balance_widget)
        
        # Balance display
        balance_group = QGroupBox("Token Balances")
        balance_layout = QFormLayout()
        
        self.dino_balance = QLabel("0.000000")
        self.croc_balance = QLabel("0.000000")
        self.green_egg_balance = QLabel("0.000000")
        self.gat_balance = QLabel("0.000000")
        self.locked_balance = QLabel("0.000000")
        
        balance_layout.addRow("DINO Tokens:", self.dino_balance)
        balance_layout.addRow("CROC Tokens:", self.croc_balance)
        balance_layout.addRow("Green Eggs:", self.green_egg_balance)
        balance_layout.addRow("GAT Tokens:", self.gat_balance)
        balance_layout.addRow("Locked Balance:", self.locked_balance)
        
        balance_group.setLayout(balance_layout)
        layout.addWidget(balance_group)
        
        # Economics integration
        economics_group = QGroupBox("Economics Engine Integration")
        economics_layout = QVBoxLayout()
        
        # Client ID input
        client_layout = QHBoxLayout()
        client_layout.addWidget(QLabel("Client ID:"))
        self.client_id_input = QLineEdit()
        client_layout.addWidget(self.client_id_input)
        
        self.redeem_btn = QPushButton("Redeem from Economics Engine")
        self.redeem_btn.clicked.connect(self.redeem_from_economics)
        client_layout.addWidget(self.redeem_btn)
        
        economics_layout.addLayout(client_layout)
        economics_group.setLayout(economics_layout)
        layout.addWidget(economics_group)
        
        # Exchange rates
        rates_group = QGroupBox("Current Exchange Rates")
        rates_layout = QFormLayout()
        
        rates_layout.addRow("1 DINO =", QLabel("1.0 GAT"))
        rates_layout.addRow("1 CROC =", QLabel("2.5 GAT"))
        rates_layout.addRow("1 GREEN EGG =", QLabel("0.1 GAT"))
        
        rates_group.setLayout(rates_layout)
        layout.addWidget(rates_group)
        
        # Add balance tab
        self.tab_widget.addTab(balance_widget, "Balance & Tokens")
    
    def setup_economics_tab(self):
        """Setup economics engine monitoring tab"""
        economics_widget = QWidget()
        layout = QVBoxLayout(economics_widget)
        
        # Economics summary
        summary_group = QGroupBox("Economics Engine Status")
        summary_layout = QVBoxLayout()
        
        self.economics_display = QTextEdit()
        self.economics_display.setReadOnly(True)
        self.economics_display.setMaximumHeight(200)
        
        refresh_economics_btn = QPushButton("Refresh Economics Data")
        refresh_economics_btn.clicked.connect(self.refresh_economics_data)
        
        summary_layout.addWidget(self.economics_display)
        summary_layout.addWidget(refresh_economics_btn)
        summary_group.setLayout(summary_layout)
        layout.addWidget(summary_group)
        
        # Bandwidth metrics
        bandwidth_group = QGroupBox("Bandwidth & VPS Metrics")
        bandwidth_layout = QVBoxLayout()
        
        self.bandwidth_display = QTextEdit()
        self.bandwidth_display.setReadOnly(True)
        self.bandwidth_display.setMaximumHeight(200)
        
        bandwidth_layout.addWidget(self.bandwidth_display)
        bandwidth_group.setLayout(bandwidth_layout)
        layout.addWidget(bandwidth_group)
        
        # Add economics tab
        self.tab_widget.addTab(economics_widget, "Economics Engine")
    
    def setup_staking_tab(self):
        """Setup staking management tab"""
        staking_widget = QWidget()
        layout = QVBoxLayout(staking_widget)
        
        # Create staking position
        create_group = QGroupBox("Create Staking Position")
        create_layout = QFormLayout()
        
        self.stake_token_combo = QComboBox()
        self.stake_token_combo.addItems(["DINO", "CROC", "GREEN_EGG", "GAT"])
        
        self.stake_amount_input = QLineEdit()
        self.stake_amount_input.setPlaceholderText("Amount to stake")
        
        self.stake_duration_spin = QSpinBox()
        self.stake_duration_spin.setRange(1, 365)
        self.stake_duration_spin.setValue(30)
        self.stake_duration_spin.setSuffix(" days")
        
        self.create_stake_btn = QPushButton("Create Staking Position")
        self.create_stake_btn.clicked.connect(self.create_staking_position)
        
        create_layout.addRow("Token Type:", self.stake_token_combo)
        create_layout.addRow("Amount:", self.stake_amount_input)
        create_layout.addRow("Duration:", self.stake_duration_spin)
        create_layout.addRow("", self.create_stake_btn)
        
        create_group.setLayout(create_layout)
        layout.addWidget(create_group)
        
        # Active staking positions
        positions_group = QGroupBox("Active Staking Positions")
        positions_layout = QVBoxLayout()
        
        self.staking_table = QTableWidget()
        self.staking_table.setColumnCount(6)
        self.staking_table.setHorizontalHeaderLabels([
            "Position ID", "Token", "Amount", "Reward Rate", "Pending Rewards", "Status"
        ])
        
        positions_layout.addWidget(self.staking_table)
        positions_group.setLayout(positions_layout)
        layout.addWidget(positions_group)
        
        # Add staking tab
        self.tab_widget.addTab(staking_widget, "Staking")
    
    def setup_governance_tab(self):
        """Setup governance voting tab"""
        governance_widget = QWidget()
        layout = QVBoxLayout(governance_widget)
        
        # Voting power display
        power_group = QGroupBox("Your Voting Power")
        power_layout = QFormLayout()
        
        self.voting_power_label = QLabel("0.0")
        power_layout.addRow("Total Voting Power:", self.voting_power_label)
        
        power_group.setLayout(power_layout)
        layout.addWidget(power_group)
        
        # Create vote
        vote_group = QGroupBox("Cast Vote")
        vote_layout = QFormLayout()
        
        self.proposal_id_input = QLineEdit()
        self.proposal_id_input.setPlaceholderText("Proposal ID")
        
        self.vote_choice_combo = QComboBox()
        self.vote_choice_combo.addItems(["YES", "NO", "ABSTAIN"])
        
        self.cast_vote_btn = QPushButton("Cast Vote")
        self.cast_vote_btn.clicked.connect(self.cast_governance_vote)
        
        vote_layout.addRow("Proposal ID:", self.proposal_id_input)
        vote_layout.addRow("Vote Choice:", self.vote_choice_combo)
        vote_layout.addRow("", self.cast_vote_btn)
        
        vote_group.setLayout(vote_layout)
        layout.addWidget(vote_group)
        
        # Vote history
        history_group = QGroupBox("Vote History")
        history_layout = QVBoxLayout()
        
        self.vote_table = QTableWidget()
        self.vote_table.setColumnCount(4)
        self.vote_table.setHorizontalHeaderLabels([
            "Proposal ID", "Vote Choice", "Voting Power", "Timestamp"
        ])
        
        history_layout.addWidget(self.vote_table)
        history_group.setLayout(history_layout)
        layout.addWidget(history_group)
        
        # Add governance tab
        self.tab_widget.addTab(governance_widget, "Governance")
    
    def setup_vps_tab(self):
        """Setup VPS burnage monitoring tab"""
        vps_widget = QWidget()
        layout = QVBoxLayout(vps_widget)
        
        # VPS metrics display
        metrics_group = QGroupBox("VPS Server Metrics")
        metrics_layout = QVBoxLayout()
        
        self.vps_display = QTextEdit()
        self.vps_display.setReadOnly(True)
        self.vps_display.setMaximumHeight(300)
        
        refresh_vps_btn = QPushButton("Refresh VPS Metrics")
        refresh_vps_btn.clicked.connect(self.refresh_vps_metrics)
        
        distribute_btn = QPushButton("Process Burnage Distribution")
        distribute_btn.clicked.connect(self.process_burnage_distribution)
        
        metrics_layout.addWidget(self.vps_display)
        button_layout = QHBoxLayout()
        button_layout.addWidget(refresh_vps_btn)
        button_layout.addWidget(distribute_btn)
        metrics_layout.addLayout(button_layout)
        
        metrics_group.setLayout(metrics_layout)
        layout.addWidget(metrics_group)
        
        # VPS wallet info
        vps_wallet_group = QGroupBox("VPS Wallet Information")
        vps_wallet_layout = QFormLayout()
        
        vps_wallet_layout.addRow("VPS Wallet:", QLabel(self.blockchain.vps_wallet))
        self.vps_balance_label = QLabel("0.000000 GAT")
        vps_wallet_layout.addRow("VPS Balance:", self.vps_balance_label)
        
        vps_wallet_group.setLayout(vps_wallet_layout)
        layout.addWidget(vps_wallet_group)
        
        # Add VPS tab
        self.tab_widget.addTab(vps_widget, "VPS Burnage")
    
    def setup_transactions_tab(self):
        """Setup transaction history tab"""
        transactions_widget = QWidget()
        layout = QVBoxLayout(transactions_widget)
        
        # Transaction table
        self.transaction_table = QTableWidget()
        self.transaction_table.setColumnCount(7)
        self.transaction_table.setHorizontalHeaderLabels([
            "TX Hash", "Type", "Token", "Amount", "Status", "Block", "Timestamp"
        ])
        
        # Make the transaction hash column wider
        self.transaction_table.setColumnWidth(0, 150)
        
        layout.addWidget(self.transaction_table)
        
        # Refresh button
        refresh_tx_btn = QPushButton("Refresh Transactions")
        refresh_tx_btn.clicked.connect(self.refresh_transactions)
        layout.addWidget(refresh_tx_btn)
        
        # Add transactions tab
        self.tab_widget.addTab(transactions_widget, "Transactions")
    
    def connect_wallet(self):
        """Connect to an existing wallet"""
        wallet_address = self.wallet_input.text().strip()
        
        if not wallet_address:
            QMessageBox.warning(self, "Warning", "Please enter a wallet address")
            return
        
        if not wallet_address.startswith('0x') or len(wallet_address) != 42:
            QMessageBox.warning(self, "Warning", "Invalid wallet address format")
            return
        
        self.current_wallet = wallet_address
        self.status_label.setText(f"Connected to wallet: {wallet_address[:10]}...{wallet_address[-8:]}")
        
        # Refresh all data
        self.refresh_wallet_data()
        
        QMessageBox.information(self, "Success", f"Connected to wallet:\n{wallet_address}")
    
    def generate_new_wallet(self):
        """Generate a new wallet address"""
        new_address = self.blockchain.generate_wallet_address()
        self.wallet_input.setText(new_address)
        self.current_wallet = new_address
        
        self.status_label.setText(f"Generated new wallet: {new_address[:10]}...{new_address[-8:]}")
        
        # Initialize wallet balance
        self.blockchain.get_wallet_balance(new_address)
        
        # Refresh all data
        self.refresh_wallet_data()
        
        QMessageBox.information(self, "New Wallet", f"Generated new wallet:\n{new_address}")
    
    def refresh_wallet_data(self):
        """Refresh all wallet data"""
        if not self.current_wallet:
            return
        
        try:
            # Get comprehensive wallet status
            status = self.blockchain.get_comprehensive_wallet_status(self.current_wallet)
            
            # Update balance display
            balance = status['balance']
            self.dino_balance.setText(f"{balance['dino_balance']:.6f}")
            self.croc_balance.setText(f"{balance['croc_balance']:.6f}")
            self.green_egg_balance.setText(f"{balance['green_egg_balance']:.6f}")
            self.gat_balance.setText(f"{balance['gat_balance']:.6f}")
            self.locked_balance.setText(f"{balance['locked_balance']:.6f}")
            
            # Update staking table
            self.update_staking_table(status['staking']['positions'])
            
            # Update governance table
            self.update_governance_table(status['governance']['recent_votes'])
            
            # Update voting power
            total_staked = status['staking']['total_staked']
            balance_power = (balance['dino_balance'] + balance['croc_balance'] + balance['gat_balance']) * 0.1
            total_power = total_staked + balance_power
            self.voting_power_label.setText(f"{total_power:.2f}")
            
            # Update transactions
            self.update_transactions_table(status['transactions']['recent'])
            
        except Exception as e:
            print(f"Error refreshing wallet data: {e}")
    
    def redeem_from_economics(self):
        """Redeem tokens from economics engine"""
        if not self.current_wallet:
            QMessageBox.warning(self, "Warning", "Please connect a wallet first")
            return
        
        # Try to get client ID from input or linked client key
        client_id = self.client_id_input.text().strip()
        if not client_id:
            # Try to get from linked client key
            linked_client_id = self.get_linked_client_key_id()
            if linked_client_id:
                client_id = linked_client_id
                self.client_id_input.setText(client_id)  # Update the input field
            else:
                QMessageBox.warning(self, "Warning", "Please enter a client ID or ensure your wallet is linked to a client key")
                return
        
        try:
            result = self.blockchain.redeem_from_economics_engine(client_id, self.current_wallet)
            
            if 'error' in result:
                QMessageBox.warning(self, "Error", result['error'])
            else:
                tokens = result['tokens_redeemed']
                message = f"Successfully redeemed:\n"
                message += f"DINO: {tokens['DINO']:.6f}\n"
                message += f"CROC: {tokens['CROC']:.6f}\n" 
                message += f"GREEN_EGG: {tokens['GREEN_EGG']:.6f}\n"
                message += f"GAT Equivalent: {tokens['GAT_equivalent']:.6f}"
                
                QMessageBox.information(self, "Redemption Success", message)
                self.refresh_wallet_data()
        
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Redemption failed: {str(e)}")
    
    def create_staking_position(self):
        """Create a new staking position"""
        if not self.current_wallet:
            QMessageBox.warning(self, "Warning", "Please connect a wallet first")
            return
        
        token_type = self.stake_token_combo.currentText()
        amount_text = self.stake_amount_input.text().strip()
        duration = self.stake_duration_spin.value()
        
        if not amount_text:
            QMessageBox.warning(self, "Warning", "Please enter staking amount")
            return
        
        try:
            amount = float(amount_text)
            if amount <= 0:
                QMessageBox.warning(self, "Warning", "Amount must be greater than 0")
                return
            
            position_id = self.blockchain.create_staking_position(
                self.current_wallet, token_type, amount, duration
            )
            
            QMessageBox.information(self, "Staking Success", 
                                  f"Created staking position:\n{position_id}")
            
            # Clear inputs
            self.stake_amount_input.clear()
            
            # Refresh data
            self.refresh_wallet_data()
        
        except ValueError as e:
            QMessageBox.warning(self, "Warning", str(e))
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Staking failed: {str(e)}")
    
    def cast_governance_vote(self):
        """Cast a governance vote"""
        if not self.current_wallet:
            QMessageBox.warning(self, "Warning", "Please connect a wallet first")
            return
        
        proposal_id = self.proposal_id_input.text().strip()
        vote_choice = self.vote_choice_combo.currentText()
        
        if not proposal_id:
            QMessageBox.warning(self, "Warning", "Please enter proposal ID")
            return
        
        try:
            vote_id = self.blockchain.create_governance_vote(
                self.current_wallet, proposal_id, vote_choice
            )
            
            QMessageBox.information(self, "Vote Cast", 
                                  f"Vote cast successfully:\n{vote_id}")
            
            # Clear inputs
            self.proposal_id_input.clear()
            
            # Refresh data
            self.refresh_wallet_data()
        
        except ValueError as e:
            QMessageBox.warning(self, "Warning", str(e))
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Voting failed: {str(e)}")
    
    def refresh_economics_data(self):
        """Refresh economics engine data"""
        client_id = self.client_id_input.text().strip()
        if not client_id:
            self.economics_display.setPlainText("Enter client ID to view economics data")
            return
        
        try:
            summary = self.blockchain.economics_engine.get_client_economics_summary(client_id)
            
            if 'error' in summary:
                self.economics_display.setPlainText(f"Error: {summary['error']}")
            else:
                text = f"Client: {summary['client_id']}\n"
                text += f"Premium Multiplier: {summary['premium_multiplier']:.2f}\n\n"
                
                balances = summary['token_balances']
                text += f"Token Balances:\n"
                text += f"  DINO: {balances['dino']:.6f}\n"
                text += f"  CROC: {balances['croc']:.6f}\n"
                text += f"  Green Eggs: {balances['green_eggs']:.6f}\n"
                text += f"  Total Earned: {balances['total_earned']:.6f}\n\n"
                
                if 'bandwidth_info' in summary and summary['bandwidth_info']:
                    bw = summary['bandwidth_info']
                    text += f"Bandwidth Info:\n"
                    text += f"  Upload Rate: {bw['current_upload_rate']:.2f} MB/s\n"
                    text += f"  Download Rate: {bw['current_download_rate']:.2f} MB/s\n"
                    text += f"  Session Duration: {bw['session_duration']:.0f}s\n"
                
                self.economics_display.setPlainText(text)
        
        except Exception as e:
            self.economics_display.setPlainText(f"Error fetching data: {str(e)}")
    
    def refresh_vps_metrics(self):
        """Refresh VPS server metrics"""
        try:
            metrics = self.blockchain.economics_engine.get_vps_server_metrics()
            
            text = f"VPS Server Metrics\n"
            text += f"==================\n\n"
            
            text += f"Active Clients: {metrics['total_active_clients']}\n\n"
            
            bw_metrics = metrics['bandwidth_metrics']
            text += f"Bandwidth:\n"
            text += f"  Upload: {bw_metrics['total_upload_rate_mbps']:.2f} MB/s\n"
            text += f"  Download: {bw_metrics['total_download_rate_mbps']:.2f} MB/s\n"
            text += f"  VPS Share: {bw_metrics['vps_bandwidth_share_mbps']:.2f} MB/s ({bw_metrics['vps_share_percentage']:.2f}%)\n\n"
            
            burnage = metrics['burnage_power_metrics']
            text += f"Burnage Power:\n"
            text += f"  Total per hour: {burnage['total_burnage_power_per_hour']:.6f}\n"
            text += f"  Percentage: {burnage['burnage_power_percentage']:.2f}%\n"
            text += f"  Revenue per hour: {burnage['burnage_revenue_per_hour']:.6f}\n\n"
            
            revenue = metrics['revenue_metrics']
            text += f"Economics:\n"
            text += f"  Total Revenue: {revenue['total_revenue_per_hour']:.6f}/hour\n"
            text += f"  Profit Margin: {revenue['profit_margin']:.6f}/hour\n"
            text += f"  Coverage Ratio: {revenue['burnage_coverage_ratio']:.2f}\n\n"
            
            sustainability = metrics['sustainability_metrics']
            text += f"Sustainability:\n"
            text += f"  VPS Sustained: {sustainability['burnage_power_sustains_vps']}\n"
            text += f"  Cost Coverage: {sustainability['cost_coverage_percentage']:.1f}%\n"
            text += f"  Excess Revenue: {sustainability['excess_revenue']:.6f}\n"
            
            self.vps_display.setPlainText(text)
            
            # Update VPS wallet balance
            vps_balance = self.blockchain.get_wallet_balance(self.blockchain.vps_wallet)
            self.vps_balance_label.setText(f"{vps_balance.gat_balance:.6f} GAT")
        
        except Exception as e:
            self.vps_display.setPlainText(f"Error fetching VPS metrics: {str(e)}")
    
    def process_burnage_distribution(self):
        """Process VPS burnage distribution"""
        try:
            result = self.blockchain.process_vps_burnage_distribution()
            
            if 'error' in result:
                QMessageBox.warning(self, "Error", result['error'])
            else:
                message = f"Burnage distribution successful!\n"
                message += f"Burnage Power: {result['burnage_power']:.6f}\n"
                message += f"GAT Distributed: {result['gat_distributed']:.6f}\n"
                message += f"TX Hash: {result['tx_hash'][:16]}..."
                
                QMessageBox.information(self, "Distribution Success", message)
                self.refresh_vps_metrics()
        
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Distribution failed: {str(e)}")
    
    def refresh_transactions(self):
        """Refresh transaction history"""
        if not self.current_wallet:
            return
        
        try:
            transactions = self.blockchain.get_wallet_transactions(self.current_wallet)
            self.update_transactions_table(transactions)
        except Exception as e:
            print(f"Error refreshing transactions: {e}")
    
    def update_staking_table(self, positions: List[Dict]):
        """Update staking positions table"""
        self.staking_table.setRowCount(len(positions))
        
        for row, pos in enumerate(positions):
            self.staking_table.setItem(row, 0, QTableWidgetItem(pos['position_id'][:8] + "..."))
            self.staking_table.setItem(row, 1, QTableWidgetItem(pos['token_type']))
            self.staking_table.setItem(row, 2, QTableWidgetItem(f"{pos['staked_amount']:.4f}"))
            self.staking_table.setItem(row, 3, QTableWidgetItem(f"{pos['reward_rate']*100:.2f}%"))
            
            # Calculate pending rewards
            pending_rewards = self.blockchain.calculate_staking_rewards(pos['position_id'])
            self.staking_table.setItem(row, 4, QTableWidgetItem(f"{pending_rewards:.6f}"))
            self.staking_table.setItem(row, 5, QTableWidgetItem(pos['status']))
    
    def update_governance_table(self, votes: List[Dict]):
        """Update governance votes table"""
        self.vote_table.setRowCount(len(votes))
        
        for row, vote in enumerate(votes):
            self.vote_table.setItem(row, 0, QTableWidgetItem(vote['proposal_id']))
            self.vote_table.setItem(row, 1, QTableWidgetItem(vote['vote_choice']))
            self.vote_table.setItem(row, 2, QTableWidgetItem(f"{vote['vote_power']:.2f}"))
            
            timestamp = datetime.fromtimestamp(vote['timestamp']).strftime("%Y-%m-%d %H:%M")
            self.vote_table.setItem(row, 3, QTableWidgetItem(timestamp))
    
    def update_transactions_table(self, transactions: List[Dict]):
        """Update transactions table"""
        self.transaction_table.setRowCount(len(transactions))
        
        for row, tx in enumerate(transactions):
            self.transaction_table.setItem(row, 0, QTableWidgetItem(tx['tx_hash'][:16] + "..."))
            
            metadata = json.loads(tx['metadata']) if tx['metadata'] else {}
            tx_type = metadata.get('transaction_type', 'transfer')
            self.transaction_table.setItem(row, 1, QTableWidgetItem(tx_type))
            
            self.transaction_table.setItem(row, 2, QTableWidgetItem(tx['token_type']))
            self.transaction_table.setItem(row, 3, QTableWidgetItem(f"{tx['amount']:.6f}"))
            self.transaction_table.setItem(row, 4, QTableWidgetItem(tx['confirmation_status']))
            self.transaction_table.setItem(row, 5, QTableWidgetItem(str(tx['block_number'])))
            
            timestamp = datetime.fromtimestamp(tx['timestamp']).strftime("%Y-%m-%d %H:%M")
            self.transaction_table.setItem(row, 6, QTableWidgetItem(timestamp))


def main():
    """Main function to run the wallet application"""
    app = QApplication(sys.argv)
    
    # Set application style
    app.setStyle('Fusion')
    
    # Create and show the main window
    wallet = WalletApp()
    wallet.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()