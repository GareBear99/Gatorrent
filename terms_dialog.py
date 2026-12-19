#!/usr/bin/env python3

import sys
import os
import json
from PyQt5 import QtWidgets, QtCore, QtGui

# Import version information
try:
    from version import VERSION_FULL, APP_NAME, APP_TITLE, COPYRIGHT
except ImportError:
    VERSION_FULL = "V1.0.0 Alpha"
    APP_NAME = "Gatorrent"
    APP_TITLE = f"{APP_NAME} {VERSION_FULL}"
    COPYRIGHT = "© 2024 GareBearEnterprises. All rights reserved."

# Configuration paths
APP_DIR = os.path.expanduser("~/.eerie_torrenter")
DATA_DIR = os.path.join(APP_DIR, "data")
TERMS_ACCEPTANCE_FILE = os.path.join(DATA_DIR, "terms_accepted.json")

def ensure_data_dir():
    """Ensure data directory exists"""
    os.makedirs(DATA_DIR, exist_ok=True)

def has_accepted_terms():
    """Check if user has previously accepted terms"""
    if not os.path.exists(TERMS_ACCEPTANCE_FILE):
        return False
    
    try:
        with open(TERMS_ACCEPTANCE_FILE, 'r') as f:
            data = json.load(f)
            return data.get('accepted', False) and data.get('version', 0) >= 3
    except Exception:
        return False

def save_terms_acceptance():
    """Save terms acceptance to file"""
    try:
        ensure_data_dir()
        data = {
            'accepted': True,
            'version': 3,
            'timestamp': QtCore.QDateTime.currentDateTime().toString(QtCore.Qt.ISODate)
        }
        with open(TERMS_ACCEPTANCE_FILE, 'w') as f:
            json.dump(data, f, indent=2)
        return True
    except Exception as e:
        print(f"Error saving terms acceptance: {e}")
        return False

class TermsOfServiceDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Terms of Service - {APP_TITLE}")
        self.setModal(True)
        self.setFixedSize(800, 700)
        self.setWindowFlags(QtCore.Qt.Dialog | QtCore.Qt.WindowTitleHint | QtCore.Qt.WindowSystemMenuHint)
        
        # Center the dialog on screen
        screen = QtWidgets.QApplication.desktop().screenGeometry()
        self.move((screen.width() - self.width()) // 2, (screen.height() - self.height()) // 2)
        
        self.setup_ui()
        self.apply_styles()
        
        # Track acceptance state
        self.accepted = False
    
    def setup_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)
        
        # Header
        header_layout = QtWidgets.QHBoxLayout()
        
        # Logo/Icon placeholder
        icon_label = QtWidgets.QLabel("🐻")
        icon_label.setFont(QtGui.QFont("Arial", 32))
        icon_label.setAlignment(QtCore.Qt.AlignCenter)
        header_layout.addWidget(icon_label)
        
        # Title
        title_label = QtWidgets.QLabel("Terms of Service Agreement")
        title_label.setFont(QtGui.QFont("Arial", 24, QtGui.QFont.Bold))
        title_label.setAlignment(QtCore.Qt.AlignCenter)
        header_layout.addWidget(title_label)
        
        header_layout.addWidget(QtWidgets.QLabel("🐻"))  # Balance
        
        layout.addLayout(header_layout)
        
        # Subtitle
        subtitle = QtWidgets.QLabel(f"{APP_TITLE} - GareBearEnterprises Product Agreement")
        subtitle.setFont(QtGui.QFont("Arial", 14))
        subtitle.setAlignment(QtCore.Qt.AlignCenter)
        layout.addWidget(subtitle)
        
        # Terms text area
        terms_text = QtWidgets.QTextEdit()
        terms_text.setReadOnly(True)
        terms_text.setFont(QtGui.QFont("Arial", 11))
        
        terms_content = """
TERMS OF SERVICE AND END USER LICENSE AGREEMENT

© 2024 GareBearEnterprises. All Rights Reserved.

ACCEPTANCE OF TERMS
By using this software ("Gatorrent"), you agree to be bound by these Terms of Service. If you do not agree to these terms, do not use this software.

DISCLAIMER OF WARRANTIES
THIS SOFTWARE IS PROVIDED "AS IS" WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.

LIMITATION OF LIABILITY
IN NO EVENT SHALL GAREBEARENTERPRISES, ITS OFFICERS, DIRECTORS, EMPLOYEES, OR AGENTS BE LIABLE FOR ANY DAMAGES WHATSOEVER (INCLUDING, WITHOUT LIMITATION, DAMAGES FOR LOSS OF BUSINESS PROFITS, BUSINESS INTERRUPTION, LOSS OF BUSINESS INFORMATION, OR ANY OTHER PECUNIARY LOSS) ARISING OUT OF THE USE OF OR INABILITY TO USE THIS SOFTWARE.

USER RESPONSIBILITIES
• You are solely responsible for your use of this software
• You must comply with all applicable local, state, national, and international laws
• You must not use this software for any illegal activities
• You must not distribute copyrighted content without proper authorization
• You acknowledge that peer-to-peer file sharing may expose your IP address to others

INTELLECTUAL PROPERTY
• This software is proprietary to GareBearEnterprises
• You may not reverse engineer, decompile, or disassemble this software
• All trademarks and copyrights remain the property of their respective owners

POOL FEEDING (PLEASE READ)
• There is no central server: Gatorrent users' live pooled connections are the service. Each client links into the pool of connectivity and has a simple contributional status (stopped, offline, linked for live presence alone, or contributing when verified transfer adds on top of presence). Nobody online means nobody is detected. The owner does not run Gatorrent and no owner address, port, or direct owner connection exists.
• While you are downloading or using Gatorrent, your client feeds the pool automatically, with a tiny constant live-connection flow (about 0.111111 Mbps; stream actually taken is 0.002222 Mbps per linked client at the fixed 2% siphon, plus 2% of measured transfer), while download/seeding transfer connections may stack only up to 5 Mbps total (cap, not take), and your live presence itself feeds egging/siphon within bounded daily tiers even when you are not downloading. There is no separate seeding opt-in step: feeding the pool is part of using Gatorrent.
• Peers your client feeds can see your public IP address and listening port and connect directly to you. First contact uses a minimal bootstrap (a discovery phone book and a static seed bundle) which sees your IP address; it holds no content, accounts, or credit, is not the service, and ordinary pool use does not contact it.
• In Settings you can lower the pool cap or stop pool feeding. Lowering the cap lowers transfer flow and presence credit together. With feeding stopped you are unlinked (no socket, announcement, credit, or detection) and earn no presence or transfer credit.

DATA AND PRIVACY
• This software may log usage data for debugging purposes
• Downloaded content is stored locally on your device

THIRD-PARTY SERVICES
• This software may interact with third-party services (YouTube, SoundCloud, etc.)
• You are subject to the terms of service of those platforms
• GareBearEnterprises is not responsible for third-party service availability

INDEMNIFICATION
You agree to indemnify and hold harmless GareBearEnterprises from any claims, damages, or expenses arising from your use of this software.

TERMINATION
These terms remain in effect until terminated. Your rights under this license will terminate automatically if you fail to comply with any of these terms.

GOVERNING LAW
These terms shall be governed by and construed in accordance with applicable laws. Any disputes shall be resolved through binding arbitration.

MODIFICATIONS
GareBearEnterprises reserves the right to modify these terms at any time. Continued use constitutes acceptance of modified terms.

CONTACT
For questions regarding these terms, contact GareBearEnterprises through official channels.

By clicking "I Accept", you acknowledge that you have read, understood, and agree to be bound by these Terms of Service.
        """
        
        terms_text.setPlainText(terms_content.strip())
        terms_text.setMinimumHeight(400)
        layout.addWidget(terms_text)
        
        # Checkbox for acceptance
        self.accept_checkbox = QtWidgets.QCheckBox("I have read and agree to the Terms of Service")
        self.accept_checkbox.setFont(QtGui.QFont("Arial", 12, QtGui.QFont.Bold))
        self.accept_checkbox.stateChanged.connect(self.on_checkbox_changed)
        layout.addWidget(self.accept_checkbox)
        
        # Buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        self.decline_button = QtWidgets.QPushButton("Decline & Exit")
        self.decline_button.setFont(QtGui.QFont("Arial", 12, QtGui.QFont.Bold))
        self.decline_button.clicked.connect(self.decline_terms)
        self.decline_button.setMinimumSize(150, 50)
        
        self.accept_button = QtWidgets.QPushButton("I Accept")
        self.accept_button.setFont(QtGui.QFont("Arial", 12, QtGui.QFont.Bold))
        self.accept_button.clicked.connect(self.accept_terms)
        self.accept_button.setEnabled(False)  # Disabled until checkbox is checked
        self.accept_button.setMinimumSize(150, 50)
        
        button_layout.addWidget(self.decline_button)
        button_layout.addStretch()
        button_layout.addWidget(self.accept_button)
        
        layout.addLayout(button_layout)
    
    def apply_styles(self):
        self.setStyleSheet("""
            QDialog {
                background-color: #1a1a1a;
                color: #ffffff;
                border: 2px solid #8a2be2;
                border-radius: 10px;
            }
            
            QLabel {
                color: #ffffff;
                background-color: transparent;
            }
            
            QTextEdit {
                background-color: #2d2d2d;
                color: #ffffff;
                border: 2px solid #444444;
                border-radius: 8px;
                padding: 15px;
                selection-background-color: #8a2be2;
            }
            
            QTextEdit:focus {
                border-color: #8a2be2;
            }
            
            QCheckBox {
                color: #ffffff;
                spacing: 10px;
            }
            
            QCheckBox::indicator {
                width: 20px;
                height: 20px;
                border: 2px solid #666666;
                border-radius: 4px;
                background-color: #2d2d2d;
            }
            
            QCheckBox::indicator:hover {
                border-color: #8a2be2;
                background-color: #3d3d3d;
            }
            
            QCheckBox::indicator:checked {
                background-color: #8a2be2;
                border-color: #8a2be2;
            }
            
            QCheckBox::indicator:checked:hover {
                background-color: #9a3bf2;
                border: 2px solid #b84cff;
            }
            
            QPushButton {
                background-color: #2d2d2d;
                color: #ffffff;
                border: 2px solid #666666;
                border-radius: 8px;
                padding: 12px 20px;
                font-weight: bold;
                font-size: 12px;
            }
            
            QPushButton:hover {
                background-color: #3d3d3d;
                border-color: #8a2be2;
                border-width: 3px;
            }
            
            QPushButton:pressed {
                background-color: #1d1d1d;
                border-color: #9a3bf2;
            }
            
            QPushButton:disabled {
                background-color: #1a1a1a;
                color: #666666;
                border-color: #333333;
                box-shadow: none;
            }
            
            QPushButton#accept_button {
                background-color: #1a5d1a;
                border-color: #28a745;
            }
            
            QPushButton#accept_button:hover:enabled {
                background-color: #2d7d2d;
                border-color: #34ce57;
                box-shadow: 0 0 15px rgba(52, 206, 87, 0.3);
            }
            
            QPushButton#accept_button:pressed:enabled {
                background-color: #0d4d0d;
            }
            
            QPushButton#decline_button {
                background-color: #5d1a1a;
                border-color: #dc3545;
            }
            
            QPushButton#decline_button:hover {
                background-color: #7d2d2d;
                border-color: #e74c3c;
                box-shadow: 0 0 15px rgba(231, 76, 60, 0.3);
            }
            
            QPushButton#decline_button:pressed {
                background-color: #4d0d0d;
            }
        """)
        
        # Set object names for specific styling
        self.accept_button.setObjectName("accept_button")
        self.decline_button.setObjectName("decline_button")
    
    def on_checkbox_changed(self, state):
        """Enable/disable accept button based on checkbox state"""
        self.accept_button.setEnabled(state == QtCore.Qt.Checked)
    
    def accept_terms(self):
        """Handle terms acceptance"""
        if self.accept_checkbox.isChecked():
            if save_terms_acceptance():
                self.accepted = True
                self.accept()
            else:
                QtWidgets.QMessageBox.warning(
                    self, 
                    "Save Error", 
                    "Could not save terms acceptance. Please try again."
                )
        else:
            QtWidgets.QMessageBox.warning(
                self, 
                "Terms Required", 
                "You must agree to the Terms of Service to continue."
            )
    
    def decline_terms(self):
        """Handle terms decline - exit application"""
        reply = QtWidgets.QMessageBox.question(
            self,
            "Confirm Exit",
            "Are you sure you want to decline the Terms of Service and exit?",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No
        )
        
        if reply == QtWidgets.QMessageBox.Yes:
            self.accepted = False
            QtWidgets.QApplication.quit()
            sys.exit(0)
    
    def closeEvent(self, event):
        """Handle window close button - treat as decline"""
        event.ignore()  # Prevent closing without explicit choice
        self.decline_terms()

def show_terms_dialog(force_show=False):
    """Show terms dialog and return acceptance status"""
    # Check if already accepted (unless forced to show)
    if not force_show and has_accepted_terms():
        return True
    
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)
    
    dialog = TermsOfServiceDialog()
    dialog.exec_()
    return dialog.accepted

if __name__ == "__main__":
    # Test the dialog
    if show_terms_dialog():
        print("Terms accepted!")
    else:
        print("Terms declined - application should exit")