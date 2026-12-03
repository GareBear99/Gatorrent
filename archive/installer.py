#!/usr/bin/env python3
"""
Gatorrent Dependency Installer
Checks for and installs required dependencies with a nice dark-themed UI
"""

import sys
import subprocess
import importlib
import threading
import time
import os
from PyQt5 import QtWidgets, QtCore, QtGui

class DependencyInstaller(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.required_packages = [
            {
                'name': 'libtorrent',
                'import_name': 'libtorrent',
                'pip_name': 'libtorrent',
                'description': 'BitTorrent library for torrent downloads'
            },
            {
                'name': 'VLC Python',
                'import_name': 'vlc',
                'pip_name': 'python-vlc',
                'description': 'VLC media player Python bindings'
            },
            {
                'name': 'yt-dlp',
                'import_name': 'yt_dlp',
                'pip_name': 'yt-dlp',
                'description': 'YouTube and media download library'
            },
            {
                'name': 'QR Code',
                'import_name': 'qrcode',
                'pip_name': 'qrcode[pil]',
                'description': 'QR code generation library'
            },
            {
                'name': 'Pillow',
                'import_name': 'PIL',
                'pip_name': 'Pillow',
                'description': 'Image processing library'
            },
            {
                'name': 'Requests',
                'import_name': 'requests',
                'pip_name': 'requests',
                'description': 'HTTP library for API calls'
            }
        ]
        
        self.missing_packages = []
        self.current_package_index = 0
        self.installation_complete = False
        
        self.init_ui()
        self.check_dependencies()

    def init_ui(self):
        """Initialize the dark-themed UI"""
        self.setWindowTitle("Gatorrent - Installing Dependencies")
        self.setFixedSize(600, 400)
        self.setWindowFlags(QtCore.Qt.WindowStaysOnTopHint)
        
        # Set window icon
        icon_path = os.path.join(os.path.dirname(__file__), "Art", "gatorrent.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QtGui.QIcon(icon_path))
        
        # Center the window
        screen = QtWidgets.QDesktopWidget().screenGeometry()
        size = self.geometry()
        self.move((screen.width() - size.width()) // 2, (screen.height() - size.height()) // 2)
        
        # Apply dark theme
        self.setStyleSheet("""
            QWidget {
                background-color: #1e1e1e;
                color: #ffffff;
                font-family: 'Segoe UI', Arial, sans-serif;
            }
            
            QLabel {
                color: #ffffff;
                font-size: 14px;
            }
            
            QProgressBar {
                border: 2px solid #4a4a4a;
                border-radius: 8px;
                background-color: #2d2d2d;
                text-align: center;
                font-size: 12px;
                color: #ffffff;
                height: 25px;
            }
            
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                          stop:0 #4CAF50, stop:1 #45a049);
                border-radius: 6px;
                margin: 2px;
            }
            
            QPushButton {
                background-color: #4CAF50;
                border: none;
                color: white;
                padding: 10px 20px;
                text-align: center;
                font-size: 14px;
                border-radius: 6px;
                min-width: 100px;
            }
            
            QPushButton:hover {
                background-color: #45a049;
            }
            
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            
            QPushButton:disabled {
                background-color: #666666;
                color: #999999;
            }
            
            QTextEdit {
                background-color: #2d2d2d;
                border: 2px solid #4a4a4a;
                border-radius: 6px;
                color: #ffffff;
                font-family: 'Courier New', monospace;
                font-size: 11px;
                padding: 5px;
            }
        """)
        
        # Main layout
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setSpacing(20)
        main_layout.setContentsMargins(30, 30, 30, 30)
        
        # Header
        header_layout = QtWidgets.QHBoxLayout()
        
        # Logo/Icon placeholder
        icon_label = QtWidgets.QLabel("🐊")
        icon_label.setFont(QtGui.QFont("Arial", 32))
        icon_label.setFixedSize(60, 60)
        icon_label.setAlignment(QtCore.Qt.AlignCenter)
        header_layout.addWidget(icon_label)
        
        # Title and subtitle
        title_layout = QtWidgets.QVBoxLayout()
        
        title_label = QtWidgets.QLabel("Gatorrent Setup")
        title_label.setFont(QtGui.QFont("Segoe UI", 24, QtGui.QFont.Bold))
        title_label.setStyleSheet("color: #4CAF50; margin-bottom: 5px;")
        title_layout.addWidget(title_label)
        
        subtitle_label = QtWidgets.QLabel("Installing required dependencies...")
        subtitle_label.setFont(QtGui.QFont("Segoe UI", 12))
        subtitle_label.setStyleSheet("color: #cccccc;")
        title_layout.addWidget(subtitle_label)
        
        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        
        main_layout.addLayout(header_layout)
        
        # Status label
        self.status_label = QtWidgets.QLabel("Checking dependencies...")
        self.status_label.setFont(QtGui.QFont("Segoe UI", 14))
        self.status_label.setStyleSheet("color: #ffffff; margin: 10px 0;")
        main_layout.addWidget(self.status_label)
        
        # Progress bar
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        main_layout.addWidget(self.progress_bar)
        
        # Current package info
        self.package_label = QtWidgets.QLabel("")
        self.package_label.setFont(QtGui.QFont("Segoe UI", 11))
        self.package_label.setStyleSheet("color: #cccccc; margin: 5px 0;")
        main_layout.addWidget(self.package_label)
        
        # Log area
        log_label = QtWidgets.QLabel("Installation Log:")
        log_label.setFont(QtGui.QFont("Segoe UI", 12, QtGui.QFont.Bold))
        log_label.setStyleSheet("color: #ffffff; margin-top: 10px;")
        main_layout.addWidget(log_label)
        
        self.log_text = QtWidgets.QTextEdit()
        self.log_text.setMaximumHeight(120)
        self.log_text.setReadOnly(True)
        main_layout.addWidget(self.log_text)
        
        # Buttons
        button_layout = QtWidgets.QHBoxLayout()
        button_layout.addStretch()
        
        self.skip_button = QtWidgets.QPushButton("Skip Installation")
        self.skip_button.setStyleSheet("""
            QPushButton {
                background-color: #666666;
                color: white;
            }
            QPushButton:hover {
                background-color: #777777;
            }
        """)
        self.skip_button.clicked.connect(self.skip_installation)
        button_layout.addWidget(self.skip_button)
        
        self.continue_button = QtWidgets.QPushButton("Continue")
        self.continue_button.setEnabled(False)
        self.continue_button.clicked.connect(self.close)
        button_layout.addWidget(self.continue_button)
        
        main_layout.addLayout(button_layout)
        
        # Timer for smooth progress updates
        self.update_timer = QtCore.QTimer()
        self.update_timer.timeout.connect(self.update_progress_display)
        self.update_timer.start(100)

    def log(self, message):
        """Add a message to the log area"""
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.append(f"[{timestamp}] {message}")
        
        # Auto-scroll to bottom
        scrollbar = self.log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        
        QtWidgets.QApplication.processEvents()

    def check_dependencies(self):
        """Check which dependencies are missing"""
        self.log("🔍 Checking installed dependencies...")
        
        for package in self.required_packages:
            try:
                importlib.import_module(package['import_name'])
                self.log(f"✅ {package['name']} is already installed")
            except ImportError:
                self.missing_packages.append(package)
                self.log(f"❌ {package['name']} is missing")
        
        if not self.missing_packages:
            self.log("🎉 All dependencies are already installed!")
            self.status_label.setText("All dependencies are ready!")
            self.progress_bar.setValue(100)
            self.package_label.setText("Ready to start Gatorrent")
            self.continue_button.setEnabled(True)
            self.skip_button.hide()
            self.installation_complete = True
        else:
            self.log(f"📦 Found {len(self.missing_packages)} missing dependencies")
            self.start_installation()

    def start_installation(self):
        """Start installing missing dependencies"""
        self.status_label.setText("Installing dependencies...")
        self.skip_button.setEnabled(True)
        
        # Start installation in a separate thread
        self.install_thread = threading.Thread(target=self.install_packages, daemon=True)
        self.install_thread.start()

    def install_packages(self):
        """Install packages in background thread"""
        total_packages = len(self.missing_packages)
        
        for i, package in enumerate(self.missing_packages):
            if not hasattr(self, 'should_continue'):
                self.should_continue = True
            
            if self.should_continue:
                self.current_package_index = i
                
                QtCore.QMetaObject.invokeMethod(
                    self, "update_current_package",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, package['name']),
                    QtCore.Q_ARG(str, package['description'])
                )
                
                self.install_package(package)
                
                # Update progress
                progress = int(((i + 1) / total_packages) * 100)
                QtCore.QMetaObject.invokeMethod(
                    self.progress_bar, "setValue",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(int, progress)
                )
        
        # Installation complete
        QtCore.QMetaObject.invokeMethod(
            self, "installation_finished",
            QtCore.Qt.QueuedConnection
        )

    @QtCore.pyqtSlot(str, str)
    def update_current_package(self, name, description):
        """Update current package display"""
        self.package_label.setText(f"Installing {name}: {description}")

    def install_package(self, package):
        """Install a single package"""
        QtCore.QMetaObject.invokeMethod(
            self, "log",
            QtCore.Qt.QueuedConnection,
            QtCore.Q_ARG(str, f"📥 Installing {package['name']}...")
        )
        
        try:
            # Use pip to install the package
            cmd = [sys.executable, "-m", "pip", "install", package['pip_name'], "--quiet"]
            
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            
            if result.returncode == 0:
                QtCore.QMetaObject.invokeMethod(
                    self, "log",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, f"✅ Successfully installed {package['name']}")
                )
            else:
                error_msg = result.stderr.strip() if result.stderr else "Unknown error"
                QtCore.QMetaObject.invokeMethod(
                    self, "log",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, f"⚠️  Warning: {package['name']} installation had issues: {error_msg}")
                )
                
        except subprocess.TimeoutExpired:
            QtCore.QMetaObject.invokeMethod(
                self, "log",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(str, f"⏰ Timeout installing {package['name']} (may still be installing)")
            )
        except Exception as e:
            QtCore.QMetaObject.invokeMethod(
                self, "log",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(str, f"❌ Error installing {package['name']}: {str(e)}")
            )

    @QtCore.pyqtSlot()
    def installation_finished(self):
        """Called when installation is complete"""
        self.installation_complete = True
        self.status_label.setText("Installation complete!")
        self.package_label.setText("Ready to start Gatorrent")
        self.continue_button.setEnabled(True)
        self.skip_button.hide()
        self.log("🎉 Dependency installation finished!")

    def update_progress_display(self):
        """Update progress display with animation"""
        if self.installation_complete:
            return
            
        # Add some visual feedback during installation
        current_value = self.progress_bar.value()
        if hasattr(self, 'install_thread') and self.install_thread.is_alive():
            if self.missing_packages and self.current_package_index < len(self.missing_packages):
                base_progress = int((self.current_package_index / len(self.missing_packages)) * 100)
                # Add a small animated component
                animation_offset = int((time.time() * 2) % 10)
                self.progress_bar.setValue(min(99, base_progress + animation_offset))

    def skip_installation(self):
        """Skip the installation process"""
        reply = QtWidgets.QMessageBox.question(
            self, 
            "Skip Installation",
            "Are you sure you want to skip dependency installation?\n\n"
            "Some features may not work properly without the required dependencies.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No
        )
        
        if reply == QtWidgets.QMessageBox.Yes:
            self.should_continue = False
            self.log("⏭️  Installation skipped by user")
            self.status_label.setText("Installation skipped")
            self.package_label.setText("Starting with available dependencies")
            self.continue_button.setEnabled(True)
            self.skip_button.hide()
            self.installation_complete = True

    def closeEvent(self, event):
        """Handle window close event"""
        if hasattr(self, 'install_thread') and self.install_thread.is_alive():
            self.should_continue = False
            # Give thread a moment to finish
            time.sleep(0.5)
        
        event.accept()


def run_installer():
    """Run the dependency installer"""
    app = QtWidgets.QApplication(sys.argv)
    
    # Set application icon if available
    app.setApplicationName("Gatorrent Installer")
    app.setOrganizationName("Gatorrent")
    
    installer = DependencyInstaller()
    installer.show()
    
    # Run the installer
    result = app.exec_()
    
    return result == 0


if __name__ == "__main__":
    run_installer()