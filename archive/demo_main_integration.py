#!/usr/bin/env python3
"""
Demo Integration: Enhanced Browser in Main.py

This script demonstrates how to integrate the enhanced browser with live
DINO/CROC balances into your existing Main.py application.

Copy the relevant parts into your actual Main.py file.
"""

import sys
import os
from PyQt5 import QtWidgets, QtCore
from browser_window import GatorrentBrowser

class DemoMainApp(QtWidgets.QMainWindow):
    """Demo version of Main.py with enhanced browser integration"""
    
    def __init__(self):
        super().__init__()
        
        # Mock client data (replace with your actual data sources)
        self.client_id = "GAT-DEMO-MAIN-2025"
        self.enhanced_browser = None
        
        # Mock balance data (replace with your actual balance sources)
        self._demo_balances = {
            'dinos': 15,
            'crocs': 8,
            'gat_tokens': 45.67,
            'sparkles': 123.45
        }
        
        self.init_ui()
        
        print(f"📱 Demo Main App initialized with client ID: {self.client_id}")
    
    def init_ui(self):
        """Initialize the demo UI"""
        self.setWindowTitle("GAT Main App - Enhanced Browser Demo")
        self.setGeometry(200, 200, 800, 600)
        
        # Create central widget and layout
        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        layout = QtWidgets.QVBoxLayout(central_widget)
        
        # Title
        title_label = QtWidgets.QLabel("🐊 GAT Main Application")
        title_label.setStyleSheet("""
            QLabel {
                font-size: 24px;
                font-weight: bold;
                color: #8a2be2;
                text-align: center;
                padding: 20px;
            }
        """)
        layout.addWidget(title_label)
        
        # Client info
        client_info = QtWidgets.QLabel(f"Client ID: {self.client_id}")
        client_info.setStyleSheet("font-size: 14px; color: #666; text-align: center;")
        layout.addWidget(client_info)
        
        # Current balances display
        balances_group = QtWidgets.QGroupBox("Current Balances")
        balances_layout = QtWidgets.QHBoxLayout(balances_group)
        
        # DINO balance
        dino_label = QtWidgets.QLabel(f"🦕 {self._demo_balances['dinos']}")
        dino_label.setStyleSheet("""
            QLabel {
                background-color: #17a2b8;
                color: #fff;
                padding: 10px 15px;
                border-radius: 8px;
                font-weight: bold;
                font-size: 16px;
            }
        """)
        balances_layout.addWidget(dino_label)
        
        # CROC balance  
        croc_label = QtWidgets.QLabel(f"🐊 {self._demo_balances['crocs']}")
        croc_label.setStyleSheet("""
            QLabel {
                background-color: #28a745;
                color: #fff;
                padding: 10px 15px;
                border-radius: 8px;
                font-weight: bold;
                font-size: 16px;
            }
        """)
        balances_layout.addWidget(croc_label)
        
        # GAT balance
        gat_label = QtWidgets.QLabel(f"💰 {self._demo_balances['gat_tokens']:.2f}")
        gat_label.setStyleSheet("""
            QLabel {
                background-color: #ffc107;
                color: #000;
                padding: 10px 15px;
                border-radius: 8px;
                font-weight: bold;
                font-size: 16px;
            }
        """)
        balances_layout.addWidget(gat_label)
        
        layout.addWidget(balances_group)
        
        # Enhanced browser integration section
        browser_group = QtWidgets.QGroupBox("Enhanced Browser Integration")
        browser_layout = QtWidgets.QVBoxLayout(browser_group)
        
        # Description
        desc_label = QtWidgets.QLabel(
            "The enhanced browser displays live DINO/CROC balances and consensus data. "
            "It connects to the consensus API for real-time updates."
        )
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet("color: #666; padding: 10px;")
        browser_layout.addWidget(desc_label)
        
        # Browser button
        browser_btn = QtWidgets.QPushButton("🌐 Open Enhanced Browser Homepage")
        browser_btn.setStyleSheet("""
            QPushButton {
                background: linear-gradient(45deg, #8a2be2, #9a3bef);
                color: white;
                padding: 15px 25px;
                border-radius: 8px;
                font-weight: bold;
                font-size: 16px;
                border: none;
            }
            QPushButton:hover {
                background: linear-gradient(45deg, #9a3bef, #aa4bff);
                transform: translateY(-2px);
            }
            QPushButton:pressed {
                background: linear-gradient(45deg, #7a1bd2, #8a2be2);
            }
        """)
        browser_btn.clicked.connect(self.show_enhanced_browser)
        browser_layout.addWidget(browser_btn)
        
        layout.addWidget(browser_group)
        
        # Instructions
        instructions = QtWidgets.QTextEdit()
        instructions.setReadOnly(True)
        instructions.setMaximumHeight(150)
        instructions.setPlainText("""
Integration Instructions:

1. Copy the show_enhanced_browser() method to your Main.py
2. Add a menu item or button that calls show_enhanced_browser()
3. Ensure your Main.py has get_unclaimed_counts() and get_luck_info() methods
4. Set your client_id attribute
5. The browser will automatically display live balances!

The enhanced browser works with or without the consensus API running.
        """)
        instructions.setStyleSheet("""
            QTextEdit {
                background-color: #f8f9fa;
                border: 1px solid #dee2e6;
                border-radius: 4px;
                padding: 10px;
                font-family: monospace;
            }
        """)
        layout.addWidget(instructions)
    
    def show_enhanced_browser(self):
        """
        Launch the enhanced browser with live consensus data
        
        THIS IS THE KEY METHOD TO COPY TO YOUR MAIN.PY!
        """
        try:
            if not self.enhanced_browser or not self.enhanced_browser.isVisible():
                # Create new browser instance with this app as parent
                self.enhanced_browser = GatorrentBrowser(
                    parent=self,  # Pass main app as parent
                    initial_url=None,
                    search_type="general"
                )
                
                # Set window properties
                self.enhanced_browser.setWindowTitle("🐊 GAT Enhanced Browser - Live Data")
                self.enhanced_browser.setGeometry(300, 100, 1400, 900)
                
                # Update client ID for personalized data
                self.enhanced_browser.update_client_id(self.client_id)
                
                print(f"🌐 Enhanced browser created for client: {self.client_id}")
            
            # Show and focus the browser
            self.enhanced_browser.show()
            self.enhanced_browser.raise_()
            self.enhanced_browser.activateWindow()
            
            print("📺 Enhanced browser displayed with live consensus integration")
            
            # Show success message
            QtWidgets.QMessageBox.information(
                self,
                "Enhanced Browser Launched",
                f"🌐 Enhanced browser opened with live data for client: {self.client_id}\n\n"
                f"Features:\n"
                f"• Live DINO/CROC balance display\n"
                f"• Real-time consensus data updates\n"
                f"• Network statistics dashboard\n"
                f"• Auto-refresh every 5 seconds\n\n"
                f"The browser homepage will show your current balances!"
            )
            
        except Exception as e:
            print(f"❌ Failed to launch enhanced browser: {e}")
            QtWidgets.QMessageBox.critical(
                self,
                "Browser Launch Error", 
                f"Failed to launch enhanced browser:\n\n{str(e)}\n\n"
                f"Make sure browser_window.py is available and all dependencies are installed."
            )
    
    # These methods simulate the data sources that your real Main.py should have
    def get_unclaimed_counts(self):
        """Mock version of get_unclaimed_counts() from real Main.py"""
        return {
            'dinos': self._demo_balances['dinos'],
            'crocs': self._demo_balances['crocs'],
            'gat_tokens': self._demo_balances['gat_tokens'],
            'dino_tokens': 0.0  # Backward compatibility
        }
    
    def get_luck_info(self):
        """Mock version of get_luck_info() from real Main.py"""
        return {
            'available': True,
            'sparkles': self._demo_balances['sparkles'],
            'luck_percentage': 18.45,
            'eggs_won': 12,
            'crocs_balance': self._demo_balances['crocs'],
            'dinos_balance': self._demo_balances['dinos'],
            'gat_balance': self._demo_balances['gat_tokens'],
            'server_synced': True
        }

def main():
    """Run the demo integration"""
    print("=" * 80)
    print("🧪 ENHANCED BROWSER INTEGRATION DEMO")
    print("=" * 80)
    print()
    print("This demo shows how to integrate the enhanced browser into Main.py")
    print()
    
    # Create application
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("GAT Enhanced Browser Demo")
    
    # Create main window
    main_window = DemoMainApp()
    main_window.show()
    
    print("📱 Demo main application window displayed")
    print("🌐 Click 'Open Enhanced Browser' to see the live integration")
    print()
    print("🔧 Integration Notes:")
    print("   • The show_enhanced_browser() method is the key integration point")
    print("   • Copy this method to your real Main.py")
    print("   • Ensure get_unclaimed_counts() and get_luck_info() exist")
    print("   • Set your client_id attribute")
    print("   • The browser will automatically show live balances")
    print()
    print("⌨️ Press Ctrl+C to exit")
    
    # Run application
    try:
        return app.exec_()
    except KeyboardInterrupt:
        print("\n🛑 Demo interrupted by user")
        return 0

if __name__ == "__main__":
    exit_code = main()
    print(f"\n🏁 Demo completed with exit code: {exit_code}")
    sys.exit(exit_code)