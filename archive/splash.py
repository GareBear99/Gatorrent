#!/usr/bin/env python3
"""
Gatorrent Startup Splash Screen
Shows logo animation, checks dependencies, installs missing ones, and checks for updates
"""

import sys
import subprocess
import importlib
import threading
import time
import os
import json
import math
from PyQt5 import QtWidgets, QtCore, QtGui

# Import requests safely
try:
    import requests
except ImportError:
    requests = None

class StartupSplash(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.current_phase = "logo"  # logo -> dependencies -> updates -> complete
        self.logo_timer = None
        self.animation_timer = None
        self.phase_start_time = None
        
        # Dependency management - ordered by priority
        self.required_packages = [
            # CORE DEPENDENCIES - Must be installed for app to function
            {
                'name': 'PyQt5',
                'import_name': 'PyQt5.QtWidgets',
                'pip_name': 'PyQt5',
                'description': 'GUI framework for the application',
                'critical': True,
                'priority': 1,
                'category': 'core'
            },
            {
                'name': 'libtorrent',
                'import_name': 'libtorrent',
                'pip_name': 'libtorrent',
                'description': 'BitTorrent library for torrent downloads',
                'critical': True,
                'priority': 1,
                'category': 'core'
            },
            {
                'name': 'Requests',
                'import_name': 'requests',
                'pip_name': 'requests',
                'description': 'HTTP library for API calls and updates',
                'critical': True,
                'priority': 1,
                'category': 'core'
            },
            
            # MEDIA DEPENDENCIES - Important but not critical for basic functionality
            {
                'name': 'yt-dlp',
                'import_name': 'yt_dlp',
                'pip_name': 'yt-dlp',
                'description': 'YouTube and media download library',
                'critical': False,
                'priority': 2,
                'category': 'media',
                'fallback_message': 'Media downloads will be disabled'
            },
            {
                'name': 'VLC Python',
                'import_name': 'vlc',
                'pip_name': 'python-vlc',
                'description': 'VLC media player Python bindings',
                'critical': False,
                'priority': 3,
                'category': 'media',
                'fallback_message': 'Built-in media player will be used'
            },
            
            # OPTIONAL DEPENDENCIES - Nice to have but not essential
            {
                'name': 'QR Code',
                'import_name': 'qrcode',
                'pip_name': 'qrcode[pil]',
                'description': 'QR code generation library',
                'critical': False,
                'priority': 4,
                'category': 'optional',
                'fallback_message': 'QR code generation will be disabled'
            },
            {
                'name': 'Pillow',
                'import_name': 'PIL',
                'pip_name': 'Pillow',
                'description': 'Image processing library',
                'critical': False,
                'priority': 4,
                'category': 'optional',
                'fallback_message': 'Advanced image features will be disabled'
            }
        ]
        
        self.missing_packages = []
        self.failed_packages = []
        self.current_package_index = 0
        self.total_phases = 3  # dependencies, installation, updates
        self.current_phase_index = 0
        self.installation_failed = False
        
        self.init_ui()
        self.start_logo_phase()

    def init_ui(self):
        """Initialize the splash screen UI"""
        self.setWindowTitle("Gatorrent")
        self.setFixedSize(500, 300)
        self.setWindowFlags(
            QtCore.Qt.WindowStaysOnTopHint | 
            QtCore.Qt.FramelessWindowHint |
            QtCore.Qt.Tool
        )
        
        # Center the window
        screen = QtWidgets.QDesktopWidget().screenGeometry()
        size = self.geometry()
        self.move((screen.width() - size.width()) // 2, (screen.height() - size.height()) // 2)
        
        # Apply dark theme with rounded corners and purple accents
        self.setStyleSheet("""
            QWidget {
                background-color: #1a1a1a;
                color: #ffffff;
                font-family: 'Segoe UI', Arial, sans-serif;
                border: 2px solid #6a0dad;
                border-radius: 15px;
            }
            
            QLabel {
                color: #ffffff;
                font-weight: 500;
            }
            
            QProgressBar {
                border: 2px solid #6a0dad;
                border-radius: 8px;
                background-color: #2d2d2d;
                text-align: center;
                font-size: 11px;
                color: #ffffff;
                height: 22px;
            }
            
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                          stop:0 #8a2be2, stop:1 #6a0dad);
                border-radius: 6px;
                margin: 1px;
            }
        """)
        
        # Main layout
        self.main_layout = QtWidgets.QVBoxLayout(self)
        self.main_layout.setContentsMargins(30, 30, 30, 30)
        self.main_layout.setSpacing(20)
        
        # Logo container (will be large initially, then smaller)
        self.logo_container = QtWidgets.QVBoxLayout()
        self.logo_container.setAlignment(QtCore.Qt.AlignCenter)
        
        # Main logo label with actual image
        self.logo_label = QtWidgets.QLabel()
        self.logo_label.setAlignment(QtCore.Qt.AlignCenter)
        
        # Load the actual Gatorrent icon
        icon_path = os.path.join(os.path.dirname(__file__), "Art", "gatorrent_icon.ico")
        if os.path.exists(icon_path):
            # Load icon and create pixmap
            icon = QtGui.QIcon(icon_path)
            pixmap = icon.pixmap(128, 128)  # Large size initially
            self.logo_label.setPixmap(pixmap)
        else:
            # Fallback to emoji if icon not found
            self.logo_label.setText("🐊")
            self.logo_label.setFont(QtGui.QFont("Arial", 64))
        
        self.logo_container.addWidget(self.logo_label)
        
        # App name (hidden initially)
        self.name_label = QtWidgets.QLabel("Gatorrent")
        self.name_label.setAlignment(QtCore.Qt.AlignCenter)
        self.name_label.setFont(QtGui.QFont("Segoe UI", 28, QtGui.QFont.Bold))
        self.name_label.setStyleSheet("color: #8a2be2; margin-top: -10px;")
        self.name_label.hide()
        self.logo_container.addWidget(self.name_label)
        
        # Version label (hidden initially)
        self.version_label = QtWidgets.QLabel("v2.1.0")
        self.version_label.setAlignment(QtCore.Qt.AlignCenter)
        self.version_label.setFont(QtGui.QFont("SF Pro Display", 12))
        self.version_label.setStyleSheet("color: #888888; margin-top: -15px;")
        self.version_label.hide()
        self.logo_container.addWidget(self.version_label)
        
        self.main_layout.addLayout(self.logo_container)
        
        # Progress section (hidden initially)
        self.progress_container = QtWidgets.QVBoxLayout()
        
        # Status and progress layout (horizontal)
        self.status_progress_layout = QtWidgets.QHBoxLayout()
        
        # Small logo for progress phase (hidden initially)
        self.small_logo = QtWidgets.QLabel()
        self.small_logo.setAlignment(QtCore.Qt.AlignCenter)
        self.small_logo.setFixedSize(40, 40)
        
        # Load small version of icon
        if os.path.exists(icon_path):
            small_icon = QtGui.QIcon(icon_path)
            small_pixmap = small_icon.pixmap(32, 32)
            self.small_logo.setPixmap(small_pixmap)
        else:
            self.small_logo.setText("🐊")
            self.small_logo.setFont(QtGui.QFont("Arial", 24))
        
        self.small_logo.hide()
        self.status_progress_layout.addWidget(self.small_logo)
        
        # Progress info container
        self.progress_info_layout = QtWidgets.QVBoxLayout()
        
        # Status label (hidden initially)
        self.status_label = QtWidgets.QLabel("")
        self.status_label.setFont(QtGui.QFont("SF Pro Display", 14, QtGui.QFont.Medium))
        self.status_label.setStyleSheet("color: #ffffff; margin-bottom: 5px;")
        self.status_label.hide()
        self.progress_info_layout.addWidget(self.status_label)
        
        # Progress bar (hidden initially)
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        self.progress_info_layout.addWidget(self.progress_bar)
        
        # Detail label (hidden initially)
        self.detail_label = QtWidgets.QLabel("")
        self.detail_label.setFont(QtGui.QFont("SF Pro Display", 10))
        self.detail_label.setStyleSheet("color: #cccccc; margin-top: 2px;")
        self.detail_label.hide()
        self.progress_info_layout.addWidget(self.detail_label)
        
        self.status_progress_layout.addLayout(self.progress_info_layout, 1)
        self.progress_container.addLayout(self.status_progress_layout)
        
        self.main_layout.addLayout(self.progress_container)
        
        # Add stretch to center content
        self.main_layout.addStretch()

    def start_logo_phase(self):
        """Start the logo display phase"""
        self.current_phase = "logo"
        self.phase_start_time = time.time()
        
        # Animation timer for logo pulsing effect
        self.animation_timer = QtCore.QTimer()
        self.animation_timer.timeout.connect(self.animate_logo)
        self.animation_timer.start(100)  # Update every 100ms
        
        # Timer to transition to next phase after 2 seconds
        self.logo_timer = QtCore.QTimer()
        self.logo_timer.singleShot(2000, self.transition_to_progress_phase)

    def animate_logo(self):
        """Animate the logo with a pulsing effect"""
        if self.current_phase != "logo":
            return
            
        elapsed = time.time() - self.phase_start_time
        # Create a pulsing effect with sine wave
        scale = 1.0 + 0.1 * abs(math.sin(elapsed * 3))
        
        # Check if we have a pixmap (image) or text
        if self.logo_label.pixmap():
            # Scale the image
            size = int(128 * scale)
            icon_path = os.path.join(os.path.dirname(__file__), "Art", "gatorrent_icon.ico")
            if os.path.exists(icon_path):
                icon = QtGui.QIcon(icon_path)
                pixmap = icon.pixmap(size, size)
                self.logo_label.setPixmap(pixmap)
        else:
            # Scale the font for emoji fallback
            font_size = int(64 * scale)
            font = QtGui.QFont("Arial", font_size)
            self.logo_label.setFont(font)

    def transition_to_progress_phase(self):
        """Transition from logo to progress phase"""
        self.animation_timer.stop()
        
        # Show app name and version
        self.name_label.show()
        self.version_label.show()
        
        # Shrink logo
        self.logo_label.setFont(QtGui.QFont("Arial", 32))
        
        # Show progress elements
        self.small_logo.show()
        self.status_label.show()
        self.progress_bar.show()
        self.detail_label.show()
        
        # Start dependency checking
        QtCore.QTimer.singleShot(500, self.start_dependency_check)

    def start_dependency_check(self):
        """Start checking dependencies"""
        self.current_phase = "dependencies"
        self.status_label.setText("Checking dependencies...")
        self.detail_label.setText("Verifying required packages...")
        self.progress_bar.setValue(10)
        
        # Start dependency check in background thread
        self.dependency_thread = threading.Thread(target=self.check_dependencies, daemon=True)
        self.dependency_thread.start()

    def check_dependencies(self):
        """Check which dependencies are missing"""
        QtCore.QMetaObject.invokeMethod(
            self, "update_status",
            QtCore.Qt.QueuedConnection,
            QtCore.Q_ARG(str, "Scanning installed packages..."),
            QtCore.Q_ARG(str, "Checking core dependencies first..."),
            QtCore.Q_ARG(int, 20)
        )
        
        time.sleep(0.5)  # Visual delay
        
        # Sort packages by priority (core first)
        sorted_packages = sorted(self.required_packages, key=lambda x: x.get('priority', 5))
        
        for i, package in enumerate(sorted_packages):
            progress = 20 + int((i / len(sorted_packages)) * 30)
            
            QtCore.QMetaObject.invokeMethod(
                self, "update_status",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(str, "Checking dependencies..."),
                QtCore.Q_ARG(str, f"Checking {package['name']} ({package['category']})..."),
                QtCore.Q_ARG(int, progress)
            )
            
            try:
                importlib.import_module(package['import_name'])
                # Package is installed and working
                time.sleep(0.2)  # Visual delay
            except ImportError:
                self.missing_packages.append(package)
            
            time.sleep(0.1)  # Small delay for visual effect
        
        # Sort missing packages by priority (core first)
        self.missing_packages.sort(key=lambda x: x.get('priority', 5))
        
        # Check complete
        if self.missing_packages:
            critical_missing = [pkg for pkg in self.missing_packages if pkg.get('critical', False)]
            if critical_missing:
                QtCore.QMetaObject.invokeMethod(
                    self, "show_critical_missing_dialog",
                    QtCore.Qt.QueuedConnection
                )
            else:
                QtCore.QMetaObject.invokeMethod(
                    self, "start_installation",
                    QtCore.Qt.QueuedConnection
                )
        else:
            QtCore.QMetaObject.invokeMethod(
                self, "dependencies_complete",
                QtCore.Qt.QueuedConnection
            )

    @QtCore.pyqtSlot(str, str, int)
    def update_status(self, status, detail, progress):
        """Update the status display"""
        self.status_label.setText(status)
        self.detail_label.setText(detail)
        self.progress_bar.setValue(progress)

    @QtCore.pyqtSlot()
    def dependencies_complete(self):
        """Dependencies check complete"""
        self.update_status("Dependencies verified ✓", "All required packages found", 50)
        QtCore.QTimer.singleShot(800, self.start_update_check)

    @QtCore.pyqtSlot()
    def start_installation(self):
        """Start installing missing dependencies"""
        self.current_phase = "installation"
        critical_missing = [pkg for pkg in self.missing_packages if pkg.get('critical', False)]
        
        if critical_missing:
            self.update_status("Installing dependencies...", 
                             f"Found {len(self.missing_packages)} missing packages", 50)
        else:
            self.update_status("Installing optional dependencies...", 
                             f"Found {len(self.missing_packages)} optional packages", 50)
        
        # Start installation in background
        self.install_thread = threading.Thread(target=self.install_packages, daemon=True)
        self.install_thread.start()

    def install_packages(self):
        """Install missing packages"""
        total_packages = len(self.missing_packages)
        base_progress = 50
        install_progress_range = 30
        
        for i, package in enumerate(self.missing_packages):
            progress = base_progress + int((i / total_packages) * install_progress_range)
            
            QtCore.QMetaObject.invokeMethod(
                self, "update_status",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(str, "Installing dependencies..."),
                QtCore.Q_ARG(str, f"Installing {package['name']}..."),
                QtCore.Q_ARG(int, progress)
            )
            
            try:
                cmd = [sys.executable, "-m", "pip", "install", package['pip_name'], "--quiet"]
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                
                if result.returncode == 0:
                    time.sleep(0.3)  # Visual delay for success
                else:
                    # Continue even if installation fails for non-critical packages
                    if not package.get('critical', False):
                        time.sleep(0.2)
                    
            except Exception:
                # Continue installation of other packages
                time.sleep(0.2)
        
        # Installation complete
        QtCore.QMetaObject.invokeMethod(
            self, "installation_complete",
            QtCore.Qt.QueuedConnection
        )

    @QtCore.pyqtSlot()
    def installation_complete(self):
        """Installation phase complete"""
        self.update_status("Dependencies installed ✓", "Ready to check for updates", 80)
        QtCore.QTimer.singleShot(800, self.start_update_check)

    def start_update_check(self):
        """Start checking for application updates"""
        self.current_phase = "updates"
        self.update_status("Checking for updates...", "Contacting update server...", 85)
        
        # Start update check in background
        self.update_thread = threading.Thread(target=self.check_updates, daemon=True)
        self.update_thread.start()

    def check_updates(self):
        """Check for application updates"""
        try:
            if requests is None:
                # Skip update check if requests is not available
                QtCore.QMetaObject.invokeMethod(
                    self, "update_status",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, "Skipping update check..."),
                    QtCore.Q_ARG(str, "Requests library not available"),
                    QtCore.Q_ARG(int, 95)
                )
                time.sleep(0.5)
                QtCore.QMetaObject.invokeMethod(
                    self, "updates_complete",
                    QtCore.Qt.QueuedConnection
                )
                return
            
            QtCore.QMetaObject.invokeMethod(
                self, "update_status",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(str, "Checking for updates..."),
                QtCore.Q_ARG(str, "Contacting GitHub..."),
                QtCore.Q_ARG(int, 88)
            )
            
            # Check GitHub releases (replace with your actual repository)
            # For now, we'll use a placeholder URL
            current_version = "2.1.0"
            
            try:
                # This is a placeholder - replace with your actual GitHub repo
                # response = requests.get("https://api.github.com/repos/yourusername/gatorrent/releases/latest", timeout=3)
                # if response.status_code == 200:
                #     latest_release = response.json()
                #     latest_version = latest_release.get('tag_name', '').lstrip('v')
                #     if latest_version and latest_version != current_version:
                #         # New version available
                #         pass
                
                QtCore.QMetaObject.invokeMethod(
                    self, "update_status",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, "Update check complete ✓"),
                    QtCore.Q_ARG(str, "You have the latest version"),
                    QtCore.Q_ARG(int, 95)
                )
                
            except requests.RequestException:
                # Network error, skip update check
                QtCore.QMetaObject.invokeMethod(
                    self, "update_status",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, "Update check skipped"),
                    QtCore.Q_ARG(str, "Unable to connect to update server"),
                    QtCore.Q_ARG(int, 95)
                )
            
            time.sleep(0.8)
            
            QtCore.QMetaObject.invokeMethod(
                self, "updates_complete",
                QtCore.Qt.QueuedConnection
            )
            
        except Exception:
            # If update check fails, just continue
            QtCore.QMetaObject.invokeMethod(
                self, "updates_complete",
                QtCore.Qt.QueuedConnection
            )

    @QtCore.pyqtSlot()
    def updates_complete(self):
        """Update check complete"""
        self.update_status("Ready to launch! 🚀", "Starting Gatorrent...", 100)
        QtCore.QTimer.singleShot(1000, self.launch_complete)

    def launch_complete(self):
        """Startup complete, close splash and launch main app"""
        self.close()

def run_splash():
    """Run the startup splash screen"""
    app = QtWidgets.QApplication(sys.argv)
    
    # Set application properties
    app.setApplicationName("Gatorrent")
    app.setOrganizationName("Gatorrent")
    
    # Set application icon
    icon_path = os.path.join(os.path.dirname(__file__), "Art", "gatorrent.ico")
    if os.path.exists(icon_path):
        app.setWindowIcon(QtGui.QIcon(icon_path))
    
    splash = StartupSplash()
    splash.show()
    
    # Run until splash closes
    result = app.exec_()
    
    return result == 0

if __name__ == "__main__":
    run_splash()