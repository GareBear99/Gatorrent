#!/usr/bin/env python3
"""
Node Connect Dialog UI for Gatorrent Browser Integration
Handles node connections, Green Eggs governance, and staking interface
"""

import sys
import json
import time
from datetime import datetime
from PyQt5.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QLineEdit, QTextEdit, QFrame, QScrollArea,
    QTabWidget, QMessageBox, QFormLayout, QComboBox, QSpinBox,
    QProgressBar, QTableWidget, QTableWidgetItem, QHeaderView,
    QCheckBox, QSlider, QGroupBox
)
from PyQt5.QtCore import Qt, pyqtSignal, QTimer, QThread, pyqtSlot
from PyQt5.QtGui import QFont, QIcon, QPixmap

try:
    from node_connect_system import NodeConnectSystem, GreenEggsGovernance
    NODE_SYSTEM_AVAILABLE = True
except ImportError:
    NODE_SYSTEM_AVAILABLE = False
    print("⚠️ Node Connect system not available")


class NodeConnectDialog(QDialog):
    """Main dialog for Node Connect and Green Eggs management"""
    
    node_connected = pyqtSignal(str, float)  # node_id, luck_bonus
    node_disconnected = pyqtSignal(str)      # node_id
    green_egg_processed = pyqtSignal(float)  # green_eggs_amount
    
    def __init__(self, premium_system=None, parent=None, node_system=None):
        super().__init__(parent)
        self.premium_system = premium_system
        
        self.setWindowTitle("Gatorrent Node Connect & Green Eggs Governance")
        self.setModal(True)
        self.resize(900, 700)
        
        # Apply parent's stylesheet if available
        if parent:
            self.setStyleSheet(parent.styleSheet())
        
        # S8: share the caller's NodeConnectSystem when one is passed, so
        # the dialog and the app observe the same node state (one producer).
        # Only construct a private instance when no shared one is given.
        if node_system is not None:
            self.node_system = node_system
        elif NODE_SYSTEM_AVAILABLE:
            self.node_system = NodeConnectSystem()
        else:
            self.node_system = None
        self._last_node_fingerprint = None
        self._nodes_table_built = False
        
        self.setup_ui()
        self.update_display()
        
        # Auto-refresh timer
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self.update_display)
        self.refresh_timer.start(5000)  # Refresh every 5 seconds
    
    def setup_ui(self):
        """Setup the Node Connect dialog UI"""
        main_layout = QVBoxLayout(self)
        
        # Header
        header_layout = QVBoxLayout()
        title_label = QLabel("🌐 Node Connect & Green Eggs Governance")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setFont(QFont("Arial", 20, QFont.Bold))
        header_layout.addWidget(title_label)
        
        subtitle_label = QLabel("Connect to nodes for luck bonuses • Stake Green Eggs for governance rewards")
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setStyleSheet("color: #888; margin-bottom: 15px;")
        header_layout.addWidget(subtitle_label)
        
        main_layout.addLayout(header_layout)
        
        # Tab widget
        self.tabs = QTabWidget()
        
        # Node Connect tab
        self.setup_node_connect_tab()
        
        # Green Eggs governance tab
        self.setup_green_eggs_tab()
        
        # Staking rewards tab
        self.setup_staking_tab()
        
        # Node status tab
        self.setup_status_tab()
        
        main_layout.addWidget(self.tabs)
        
        # Close button
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        button_layout.addWidget(close_btn)
        
        main_layout.addLayout(button_layout)
    
    def setup_node_connect_tab(self):
        """Setup Node Connect tab"""
        node_widget = QScrollArea()
        node_content = QFrame()
        layout = QVBoxLayout(node_content)
        
        # Connection section
        connect_group = QGroupBox("Connect to Node")
        connect_layout = QFormLayout(connect_group)
        
        self.node_address_input = QLineEdit()
        self.node_address_input.setPlaceholderText("node1.gatorrent.network")
        connect_layout.addRow("Node Address:", self.node_address_input)
        
        self.node_port_input = QSpinBox()
        self.node_port_input.setRange(1000, 65535)
        self.node_port_input.setValue(8080)
        connect_layout.addRow("Port:", self.node_port_input)
        
        connect_btn = QPushButton("🔗 Connect to Node")
        connect_btn.clicked.connect(self.connect_to_node)
        connect_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        connect_layout.addRow("", connect_btn)
        
        layout.addWidget(connect_group)
        
        # Available nodes section
        available_group = QGroupBox("Available Nodes")
        available_layout = QVBoxLayout(available_group)
        
        self.nodes_table = QTableWidget()
        self.nodes_table.setColumnCount(6)
        self.nodes_table.setHorizontalHeaderLabels([
            "Address", "Location", "Uptime", "Load", "Maintainer", "Action"
        ])
        self.nodes_table.horizontalHeader().setStretchLastSection(True)
        available_layout.addWidget(self.nodes_table)
        
        layout.addWidget(available_group)
        
        # Current connections section
        connections_group = QGroupBox("Active Connections")
        connections_layout = QVBoxLayout(connections_group)
        
        self.connections_table = QTableWidget()
        self.connections_table.setColumnCount(4)
        self.connections_table.setHorizontalHeaderLabels([
            "Node ID", "Luck Bonus", "Connected Duration", "Action"
        ])
        self.connections_table.horizontalHeader().setStretchLastSection(True)
        connections_layout.addWidget(self.connections_table)
        
        layout.addWidget(connections_group)
        
        node_widget.setWidget(node_content)
        node_widget.setWidgetResizable(True)
        self.tabs.addTab(node_widget, "🌐 Node Connect")
    
    def setup_green_eggs_tab(self):
        """Setup Green Eggs governance tab"""
        green_eggs_widget = QFrame()
        layout = QVBoxLayout(green_eggs_widget)
        
        # Balance section
        balance_group = QGroupBox("Green Eggs Balance")
        balance_layout = QGridLayout(balance_group)
        
        # Available balance
        self.available_green_eggs_label = QLabel("0.0000")
        self.available_green_eggs_label.setStyleSheet("font-size: 24px; font-weight: bold; color: #28a745;")
        balance_layout.addWidget(QLabel("Available:"), 0, 0)
        balance_layout.addWidget(self.available_green_eggs_label, 0, 1)
        
        # Staked balance  
        self.staked_green_eggs_label = QLabel("0.0000")
        self.staked_green_eggs_label.setStyleSheet("font-size: 24px; font-weight: bold; color: #007acc;")
        balance_layout.addWidget(QLabel("Staked:"), 1, 0)
        balance_layout.addWidget(self.staked_green_eggs_label, 1, 1)
        
        # Pending rewards
        self.pending_rewards_label = QLabel("0.0000")
        self.pending_rewards_label.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffc107;")
        balance_layout.addWidget(QLabel("Pending Rewards:"), 2, 0)
        balance_layout.addWidget(self.pending_rewards_label, 2, 1)
        
        layout.addWidget(balance_group)
        
        # Green Egg info
        info_group = QGroupBox("About Green Eggs")
        info_layout = QVBoxLayout(info_group)
        
        info_text = QLabel("""🟢 Green Eggs are governance tokens earned from regular egg processing.

• Base Chance: 5% per egg processed
• Premium Bonus: +5% chance with $2/month Premium Plus subscription
• Value: 10% of the original egg's value
• Staking: Earn 5% APY + 3% DINO holding bonus
• Governance: Vote on network proposals and changes""")
        info_text.setWordWrap(True)
        info_text.setStyleSheet("color: #666; padding: 10px; background: #f8f9fa; border-radius: 5px;")
        info_layout.addWidget(info_text)
        
        layout.addWidget(info_group)
        
        # Staking actions
        staking_group = QGroupBox("Staking Actions")
        staking_layout = QFormLayout(staking_group)
        
        # Stake amount
        self.stake_amount_input = QLineEdit()
        self.stake_amount_input.setPlaceholderText("Amount to stake")
        staking_layout.addRow("Stake Amount:", self.stake_amount_input)
        
        stake_buttons_layout = QHBoxLayout()
        
        stake_btn = QPushButton("🔒 Stake")
        stake_btn.clicked.connect(self.stake_green_eggs)
        stake_btn.setStyleSheet("background-color: #007acc; color: white; font-weight: bold; padding: 8px 15px; border-radius: 4px;")
        stake_buttons_layout.addWidget(stake_btn)
        
        unstake_btn = QPushButton("🔓 Unstake")
        unstake_btn.clicked.connect(self.unstake_green_eggs)
        unstake_btn.setStyleSheet("background-color: #6c757d; color: white; font-weight: bold; padding: 8px 15px; border-radius: 4px;")
        stake_buttons_layout.addWidget(unstake_btn)
        
        claim_btn = QPushButton("💰 Claim Rewards")
        claim_btn.clicked.connect(self.claim_staking_rewards)
        claim_btn.setStyleSheet("background-color: #28a745; color: white; font-weight: bold; padding: 8px 15px; border-radius: 4px;")
        stake_buttons_layout.addWidget(claim_btn)
        
        staking_layout.addRow("", stake_buttons_layout)
        
        layout.addWidget(staking_group)
        
        self.tabs.addTab(green_eggs_widget, "🟢 Green Eggs")
    
    def setup_staking_tab(self):
        """Setup staking rewards and history tab"""
        staking_widget = QFrame()
        layout = QVBoxLayout(staking_widget)
        
        # Staking stats
        stats_group = QGroupBox("Staking Statistics")
        stats_layout = QGridLayout(stats_group)
        
        # APY calculator
        self.base_apy_label = QLabel("5.0%")
        stats_layout.addWidget(QLabel("Base APY:"), 0, 0)
        stats_layout.addWidget(self.base_apy_label, 0, 1)
        
        self.dino_bonus_label = QLabel("0.0%")
        stats_layout.addWidget(QLabel("DINO Bonus:"), 1, 0)
        stats_layout.addWidget(self.dino_bonus_label, 1, 1)
        
        self.total_apy_label = QLabel("5.0%")
        self.total_apy_label.setStyleSheet("font-weight: bold; color: #28a745;")
        stats_layout.addWidget(QLabel("Total APY:"), 2, 0)
        stats_layout.addWidget(self.total_apy_label, 2, 1)
        
        # Premium status
        self.premium_status_label = QLabel("Not Active")
        stats_layout.addWidget(QLabel("Premium Status:"), 3, 0)
        stats_layout.addWidget(self.premium_status_label, 3, 1)
        
        layout.addWidget(stats_group)
        
        # Staking history
        history_group = QGroupBox("Staking History")
        history_layout = QVBoxLayout(history_group)
        
        self.staking_history_table = QTableWidget()
        self.staking_history_table.setColumnCount(4)
        self.staking_history_table.setHorizontalHeaderLabels([
            "Date", "Type", "Amount", "Balance"
        ])
        self.staking_history_table.horizontalHeader().setStretchLastSection(True)
        history_layout.addWidget(self.staking_history_table)
        
        layout.addWidget(history_group)
        
        self.tabs.addTab(staking_widget, "💎 Staking")
    
    def setup_status_tab(self):
        """Setup comprehensive status tab"""
        status_widget = QFrame()
        layout = QVBoxLayout(status_widget)
        
        # Overall status
        self.status_display = QTextEdit()
        self.status_display.setReadOnly(True)
        self.status_display.setMaximumHeight(400)
        self.status_display.setStyleSheet("font-family: monospace; background: #f8f9fa; padding: 10px;")
        layout.addWidget(self.status_display)
        
        # Action buttons
        actions_layout = QHBoxLayout()
        
        refresh_btn = QPushButton("🔄 Refresh")
        refresh_btn.clicked.connect(self.update_display)
        actions_layout.addWidget(refresh_btn)
        
        test_green_egg_btn = QPushButton("🧪 Test Green Egg")
        test_green_egg_btn.clicked.connect(self.test_green_egg_processing)
        actions_layout.addWidget(test_green_egg_btn)
        
        actions_layout.addStretch()
        layout.addLayout(actions_layout)
        
        self.tabs.addTab(status_widget, "📊 Status")
    
    def update_display(self, force=False):
        """Update all display elements (S8: snapshot-driven).

        Publishes a fresh snapshot, then applies it only when its content
        fingerprint changed (active nodes, balances, staking history) --
        the 5 s timer no longer rebuilds both tables on every tick. When
        nothing changed, only the duration column is ticked in place.
        """
        if not self.node_system:
            return

        try:
            if hasattr(self.node_system, 'publish_status_snapshot'):
                self.node_system.publish_status_snapshot()
            snapshot, _gen = self.node_system.get_node_snapshot()
            if snapshot is None:
                return

            fingerprint = self._node_snapshot_fingerprint(snapshot)
            if not force and fingerprint == self._last_node_fingerprint:
                self._tick_connection_durations(snapshot)
                return
            self._last_node_fingerprint = fingerprint
            self._apply_node_snapshot(snapshot)
        except Exception as e:
            print(f"Error updating display: {e}")

    def _node_snapshot_fingerprint(self, snapshot):
        """Content key for a snapshot, excluding live durations (S8)."""
        return (
            tuple((n["node_id"], n["luck_bonus"])
                  for n in snapshot.get("active_nodes", [])),
            snapshot.get("green_eggs_balance", 0.0),
            snapshot.get("staked_green_eggs", 0.0),
            snapshot.get("pending_rewards", 0.0),
            tuple((e.get("timestamp"), e.get("type"))
                  for e in snapshot.get("staking_history", [])),
        )

    def _tick_connection_durations(self, snapshot):
        """Update only the duration column in place (S8; no table rebuild)."""
        for row, node in enumerate(snapshot.get("active_nodes", [])):
            if row >= self.connections_table.rowCount():
                break
            duration = time.time() - node.get("connected_at", time.time())
            duration_text = f"{int(duration//60)}m {int(duration%60)}s"
            item = self.connections_table.item(row, 2)
            if item is not None:
                item.setText(duration_text)

    def _apply_node_snapshot(self, snapshot):
        """Full apply of a changed snapshot (S8)."""
        if not self._nodes_table_built:
            self.update_available_nodes()  # static demo list: build once
            self._nodes_table_built = True
        self.update_active_connections(snapshot)
        self.update_green_eggs_display(snapshot)
        self.update_staking_display(snapshot)
        self.update_status_display(snapshot)
    
    def update_available_nodes(self):
        """Update available nodes table"""
        nodes = self.node_system.get_available_nodes()
        
        self.nodes_table.setRowCount(len(nodes))
        
        for row, node in enumerate(nodes):
            self.nodes_table.setItem(row, 0, QTableWidgetItem(node["address"]))
            self.nodes_table.setItem(row, 1, QTableWidgetItem(node["location"]))
            self.nodes_table.setItem(row, 2, QTableWidgetItem(node["uptime"]))
            self.nodes_table.setItem(row, 3, QTableWidgetItem(node["load"]))
            self.nodes_table.setItem(row, 4, QTableWidgetItem(node["maintainer"]))
            
            # Connect button
            connect_btn = QPushButton("Connect")
            connect_btn.clicked.connect(lambda checked, addr=node["address"], port=node["port"]: 
                                     self.quick_connect_to_node(addr, port))
            self.nodes_table.setCellWidget(row, 5, connect_btn)
    
    def update_active_connections(self, snapshot):
        """Update active connections table from a snapshot (S8)"""
        active_nodes = snapshot.get("active_nodes", [])
        
        self.connections_table.setRowCount(len(active_nodes))
        
        for row, node in enumerate(active_nodes):
            self.connections_table.setItem(row, 0, QTableWidgetItem(node["node_id"]))
            self.connections_table.setItem(row, 1, QTableWidgetItem(f"{node['luck_bonus']*100:.1f}%"))
            
            duration = node["connected_duration"]
            duration_text = f"{int(duration//60)}m {int(duration%60)}s"
            self.connections_table.setItem(row, 2, QTableWidgetItem(duration_text))
            
            # Disconnect button
            disconnect_btn = QPushButton("Disconnect")
            disconnect_btn.clicked.connect(lambda checked, node_id=node["node_id"]: 
                                         self.disconnect_from_node(node_id))
            self.connections_table.setCellWidget(row, 3, disconnect_btn)
    
    def update_green_eggs_display(self, snapshot):
        """Update Green Eggs balance display from a snapshot (S8)"""
        available = snapshot.get("green_eggs_balance", 0.0)
        staked = snapshot.get("staked_green_eggs", 0.0)
        pending = snapshot.get("pending_rewards", 0.0)
        
        self.available_green_eggs_label.setText(f"{available:.4f}")
        self.staked_green_eggs_label.setText(f"{staked:.4f}")
        self.pending_rewards_label.setText(f"{pending:.4f}")
    
    def update_staking_display(self, snapshot):
        """Update staking statistics and history from a snapshot (S8)"""
        # Update APY display
        base_apy = 5.0
        dino_bonus = 0.0  # Would get from wallet balance
        
        # Check premium status
        premium_active = False
        premium_text = "Not Active"
        if self.premium_system:
            status = self.premium_system.get_subscription_status()
            premium_active = status.get("is_premium", False)
            if premium_active:
                tier = status.get("current_tier", "")
                premium_text = f"Active ({tier.title()})"
        
        self.base_apy_label.setText(f"{base_apy:.1f}%")
        self.dino_bonus_label.setText(f"{dino_bonus:.1f}%")
        self.total_apy_label.setText(f"{base_apy + dino_bonus:.1f}%")
        self.premium_status_label.setText(premium_text)
        
        # Update staking history table
        history = list(snapshot.get("staking_history", []))
        self.staking_history_table.setRowCount(len(history[-10:]))  # Show last 10
        
        for row, event in enumerate(history[-10:]):
            timestamp = datetime.fromtimestamp(event["timestamp"]).strftime("%m/%d %H:%M")
            self.staking_history_table.setItem(row, 0, QTableWidgetItem(timestamp))
            self.staking_history_table.setItem(row, 1, QTableWidgetItem(event["type"]))
            
            amount = event.get("amount", event.get("green_eggs_earned", 0.0))
            self.staking_history_table.setItem(row, 2, QTableWidgetItem(f"{amount:.4f}"))
            
            balance = event.get("new_balance", event.get("total_green_eggs", 0.0))
            self.staking_history_table.setItem(row, 3, QTableWidgetItem(f"{balance:.4f}"))
    
    def update_status_display(self, snapshot):
        """Update comprehensive status display from a snapshot (S8)"""
        status = snapshot

        status_text = f"""🌐 Node Connect Status
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Active Nodes: {status['total_active']}
Total Luck Bonus: {status['total_luck_bonus']*100:.1f}%
Node Earnings: {status['total_earnings']:.6f} tokens

🟢 Green Eggs Governance
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Available Balance: {status['green_eggs_balance']:.4f} Green Eggs
Staked Balance: {status['staked_green_eggs']:.4f} Green Eggs
Pending Rewards: {status['pending_rewards']:.4f} Green Eggs

🎯 Processing Statistics
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Base Green Egg Chance: 5%
Premium Bonus Chance: +5% (Premium Plus required)
Staking APY: 5% base + DINO holding bonus
"""
        
        # Add premium status if available
        if self.premium_system:
            premium_status = self.premium_system.get_subscription_status()
            if premium_status.get("is_premium"):
                tier = premium_status.get("current_tier", "")
                status_text += f"\nPremium Status: {tier.title()} Active ✅"
                
                if tier == "premium":  # $2 tier
                    status_text += "\nGreen Egg Bonus: +5% chance active 🟢"
            else:
                status_text += "\nPremium Status: Not Active ❌"
                status_text += "\nGreen Egg Bonus: Upgrade to Premium Plus for +5% chance"
        
        self.status_display.setText(status_text)
    
    def connect_to_node(self):
        """Connect to a node using manual input"""
        address = self.node_address_input.text().strip()
        port = self.node_port_input.value()
        
        if not address:
            QMessageBox.warning(self, "Invalid Input", "Please enter a node address")
            return
        
        self.quick_connect_to_node(address, port)
    
    def quick_connect_to_node(self, address: str, port: int):
        """Quick connect to a specific node"""
        result = self.node_system.connect_to_node(address, port)
        
        if result["success"]:
            QMessageBox.information(
                self, "Connection Successful",
                f"Connected to {result['node_id']}\n\n"
                f"Luck Bonus: {result['luck_bonus']*100:.0f}%"
            )
            self.node_connected.emit(result['node_id'], result['luck_bonus'])
        else:
            QMessageBox.warning(
                self, "Connection Failed",
                f"Failed to connect to {address}:{port}\n\n"
                f"Error: {result.get('error', 'Unknown error')}"
            )
        
        self.update_display()
    
    def disconnect_from_node(self, node_id: str):
        """Disconnect from a specific node"""
        result = self.node_system.disconnect_from_node(node_id)
        
        if result["success"]:
            QMessageBox.information(self, "Disconnected", f"Disconnected from {node_id}")
            self.node_disconnected.emit(node_id)
        else:
            QMessageBox.warning(self, "Disconnect Failed", result.get("error", "Unknown error"))
        
        self.update_display()
    
    def stake_green_eggs(self):
        """Stake Green Eggs for governance rewards"""
        try:
            amount = float(self.stake_amount_input.text())
            result = self.node_system.green_eggs.stake_green_eggs(amount)
            
            if result["success"]:
                QMessageBox.information(
                    self, "Staking Successful",
                    f"Staked {amount:.4f} Green Eggs\n\n"
                    f"Total Staked: {result['total_staked']:.4f}\n"
                    f"Available Balance: {result['available_balance']:.4f}"
                )
                self.stake_amount_input.clear()
            else:
                QMessageBox.warning(self, "Staking Failed", result.get("error", "Unknown error"))
                
        except ValueError:
            QMessageBox.warning(self, "Invalid Input", "Please enter a valid amount")
        
        self.update_display()
    
    def unstake_green_eggs(self):
        """Unstake Green Eggs"""
        try:
            amount = float(self.stake_amount_input.text())
            result = self.node_system.green_eggs.unstake_green_eggs(amount)
            
            if result["success"]:
                QMessageBox.information(
                    self, "Unstaking Successful",
                    f"Unstaked {amount:.4f} Green Eggs\n\n"
                    f"Total Staked: {result['total_staked']:.4f}\n"
                    f"Available Balance: {result['available_balance']:.4f}"
                )
                self.stake_amount_input.clear()
            else:
                QMessageBox.warning(self, "Unstaking Failed", result.get("error", "Unknown error"))
                
        except ValueError:
            QMessageBox.warning(self, "Invalid Input", "Please enter a valid amount")
        
        self.update_display()
    
    def claim_staking_rewards(self):
        """Claim pending staking rewards"""
        result = self.node_system.green_eggs.claim_staking_rewards()
        
        if result["success"]:
            QMessageBox.information(
                self, "Rewards Claimed",
                f"Claimed {result['claimed_amount']:.4f} Green Eggs\n\n"
                f"New Balance: {result['new_balance']:.4f}"
            )
        else:
            QMessageBox.warning(self, "Claim Failed", result.get("error", "No pending rewards"))
        
        self.update_display()
    
    def test_green_egg_processing(self):
        """Test Green Egg processing with demo values"""
        is_premium = False
        if self.premium_system:
            status = self.premium_system.get_subscription_status()
            is_premium = (status.get("is_premium") and status.get("current_tier") == "premium")
        
        # Test egg processing
        result = self.node_system.process_egg_with_node_bonus(
            base_egg_value=100.0,
            is_premium=is_premium,
            dino_balance=50.0
        )
        
        message = f"Test Egg Processing Results:\n\n"
        message += f"Base Value: {result['base_value']:.2f}\n"
        message += f"Luck Bonus: {result['luck_bonus']*100:.1f}%\n"
        message += f"Final Value: {result['final_value']:.2f}\n"
        message += f"Connected Nodes: {result['connected_nodes']}\n\n"
        
        if result["green_egg_processed"]:
            green_data = result["green_egg_data"]
            message += f"🟢 Green Egg Processed!\n"
            message += f"Green Eggs Earned: {green_data['green_eggs_earned']:.4f}\n"
            message += f"Staking Bonus: {green_data['staking_bonus']:.4f}\n"
            self.green_egg_processed.emit(green_data['green_eggs_earned'])
        else:
            message += "No Green Egg this time."
        
        QMessageBox.information(self, "Test Results", message)
        self.update_display()


# Demo function for testing
if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Create dialog
    dialog = NodeConnectDialog()
    dialog.show()
    
    sys.exit(app.exec_())