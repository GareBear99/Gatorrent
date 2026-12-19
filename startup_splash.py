#!/usr/bin/env python3
"""
Gatorrent Startup Splash Screen
Uses the actual Gatorrent logo images with purple theme and dependency checking
"""

import sys
import subprocess
import importlib
import threading
import time
import os
import math
import platform
import hashlib
import secrets
from PyQt5 import QtWidgets, QtCore, QtGui
from typing import Tuple, Dict, List, Optional

# Import smart dependency installer
try:
    from smart_dependency_installer import SmartDependencyInstaller, PackageInfo, DEFAULT_PACKAGES
    SMART_INSTALLER_AVAILABLE = True
except ImportError:
    SMART_INSTALLER_AVAILABLE = False
    print("⚠️ Smart dependency installer not available")

# Import version information
try:
    from version import VERSION_FULL, APP_NAME, COPYRIGHT
except ImportError:
    VERSION_FULL = "V1.0.0 Alpha"
    APP_NAME = "Gatorrent"
    COPYRIGHT = "© 2024 GareBearEnterprises. All rights reserved."

# Smart dependency manager will be initialized per-instance
# to allow progress callbacks

class GatorrentSplash(QtWidgets.QDialog):
    def __init__(self):
        super().__init__()
        self.current_phase = "logo"
        self.phase_start_time = time.time()
        self.logo_timer = None
        self.animation_timer = None
        
        # Find the logo files
        self.logo_png = os.path.join(os.path.dirname(__file__), "Art", "GaTorrent.png")
        self.logo_ico = os.path.join(os.path.dirname(__file__), "Art", "gatorrent_icon.ico")
        
        # Use PNG if available, fallback to ICO
        self.logo_path = self.logo_png if os.path.exists(self.logo_png) else self.logo_ico
        
        # Use SmartDependencyInstaller if available, otherwise use default packages
        if SMART_INSTALLER_AVAILABLE:
            self.required_packages = DEFAULT_PACKAGES
            # Create installer with progress callback
            self.smart_installer = SmartDependencyInstaller(
                progress_callback=self.installer_progress_callback
            )
        else:
            # Fallback to old system
            self.required_packages = [
                {'name': 'PyQt5', 'import_name': 'PyQt5.QtWidgets', 'pip_name': 'PyQt5', 'critical': True},
                {'name': 'libtorrent', 'import_name': 'libtorrent', 'pip_name': 'libtorrent', 'critical': True},
                {'name': 'Requests', 'import_name': 'requests', 'pip_name': 'requests', 'critical': True},
                {'name': 'PyQtWebEngine', 'import_name': 'PyQt5.QtWebEngineWidgets', 'pip_name': 'PyQtWebEngine', 'critical': False},
                {'name': 'VLC Python', 'import_name': 'vlc', 'pip_name': 'python-vlc', 'critical': False},
                {'name': 'yt-dlp', 'import_name': 'yt_dlp', 'pip_name': 'yt-dlp', 'critical': False},
            ]
            self.smart_installer = None
        
        self.missing_packages = []
        self.current_package_index = 0
        self.current_package_manager = None  # Track which manager is being used
        
        self.init_ui()
        self.start_logo_phase()

    def init_ui(self):
        """Initialize the splash screen UI"""
        self.setWindowTitle(f"{APP_NAME} {VERSION_FULL}")
        
        # Set window icon
        if os.path.exists(self.logo_ico):
            self.setWindowIcon(QtGui.QIcon(self.logo_ico))
        elif os.path.exists(self.logo_png):
            self.setWindowIcon(QtGui.QIcon(self.logo_png))
        
        self.setFixedSize(500, 400)
        self.setWindowFlags(
            QtCore.Qt.WindowStaysOnTopHint | 
            QtCore.Qt.FramelessWindowHint |
            QtCore.Qt.Tool
        )
        
        # Center the window on screen
        screen = QtWidgets.QDesktopWidget().screenGeometry()
        size = self.geometry()
        self.move((screen.width() - size.width()) // 2, (screen.height() - size.height()) // 2)
        
        # Dark theme with purple accents
        self.setStyleSheet("""
            QWidget {
                background-color: #1a1a1a;
                color: #ffffff;
                font-family: 'Segoe UI', Arial, sans-serif;
                border: 3px solid #8a2be2;
                border-radius: 20px;
            }
            
            QLabel {
                color: #ffffff;
                font-weight: 500;
                background: transparent;
                border: none;
            }
            
            QProgressBar {
                border: 2px solid #8a2be2;
                border-radius: 10px;
                background-color: #2d2d2d;
                text-align: center;
                font-size: 12px;
                color: #ffffff;
                height: 25px;
                font-weight: bold;
            }
            
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                          stop:0 #9a3bef, stop:1 #8a2be2);
                border-radius: 8px;
                margin: 2px;
            }
        """)
        
        # Main layout
        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(40, 40, 40, 40)
        main_layout.setSpacing(25)
        
        # Logo section
        self.logo_container = QtWidgets.QVBoxLayout()
        self.logo_container.setAlignment(QtCore.Qt.AlignCenter)
        
        # Main logo
        self.logo_label = QtWidgets.QLabel()
        self.logo_label.setAlignment(QtCore.Qt.AlignCenter)
        
        # Load and display the actual Gatorrent logo
        if os.path.exists(self.logo_path):
            pixmap = QtGui.QPixmap(self.logo_path)
            # Scale to appropriate size while maintaining aspect ratio
            scaled_pixmap = pixmap.scaled(200, 200, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            self.logo_label.setPixmap(scaled_pixmap)
        else:
            # Fallback text if no image found
            self.logo_label.setText("GATORRENT")
            self.logo_label.setFont(QtGui.QFont("Segoe UI", 32, QtGui.QFont.Bold))
            self.logo_label.setStyleSheet("color: #8a2be2;")
        
        self.logo_container.addWidget(self.logo_label)
        
        # App name (hidden initially)
        self.name_label = QtWidgets.QLabel(APP_NAME)
        self.name_label.setAlignment(QtCore.Qt.AlignCenter)
        self.name_label.setFont(QtGui.QFont("Segoe UI", 24, QtGui.QFont.Bold))
        self.name_label.setStyleSheet("color: #8a2be2; margin-top: 10px;")
        self.name_label.hide()
        self.logo_container.addWidget(self.name_label)
        
        # Version label (hidden initially)
        self.version_label = QtWidgets.QLabel(VERSION_FULL)
        self.version_label.setAlignment(QtCore.Qt.AlignCenter)
        self.version_label.setFont(QtGui.QFont("Segoe UI", 14, QtGui.QFont.Bold))
        self.version_label.setStyleSheet("color: #ffaa00; margin-top: 5px;")
        self.version_label.hide()
        self.logo_container.addWidget(self.version_label)
        
        # Company branding (shown only during logo phase)
        self.company_label = QtWidgets.QLabel("A GareBearEnterprises Product")
        self.company_label.setAlignment(QtCore.Qt.AlignCenter)
        self.company_label.setFont(QtGui.QFont("Segoe UI", 11, QtGui.QFont.Normal))
        self.company_label.setStyleSheet("color: #888888; margin-top: 15px; font-style: italic;")
        self.logo_container.addWidget(self.company_label)
        
        # Copyright notice (shown only during logo phase)
        self.copyright_label = QtWidgets.QLabel(COPYRIGHT)
        self.copyright_label.setAlignment(QtCore.Qt.AlignCenter)
        self.copyright_label.setFont(QtGui.QFont("Segoe UI", 9))
        self.copyright_label.setStyleSheet("color: #666666; margin-top: 8px;")
        self.logo_container.addWidget(self.copyright_label)
        
        main_layout.addLayout(self.logo_container)
        
        # Progress section (hidden initially)
        self.progress_container = QtWidgets.QVBoxLayout()
        
        # Status with small logo
        status_layout = QtWidgets.QHBoxLayout()
        
        # Small logo
        self.small_logo = QtWidgets.QLabel()
        self.small_logo.setAlignment(QtCore.Qt.AlignCenter)
        if os.path.exists(self.logo_path):
            small_pixmap = QtGui.QPixmap(self.logo_path)
            small_scaled = small_pixmap.scaled(40, 40, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            self.small_logo.setPixmap(small_scaled)
        else:
            self.small_logo.setText("GT")
            self.small_logo.setFont(QtGui.QFont("Segoe UI", 16, QtGui.QFont.Bold))
            self.small_logo.setStyleSheet("color: #8a2be2;")
        self.small_logo.setFixedSize(50, 50)
        self.small_logo.hide()
        status_layout.addWidget(self.small_logo)
        
        # Status info
        status_info = QtWidgets.QVBoxLayout()
        
        self.status_label = QtWidgets.QLabel("")
        self.status_label.setFont(QtGui.QFont("Segoe UI", 14, QtGui.QFont.Medium))
        self.status_label.setStyleSheet("color: #ffffff; margin-bottom: 8px;")
        self.status_label.hide()
        status_info.addWidget(self.status_label)
        
        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setMinimum(0)
        self.progress_bar.setMaximum(100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        status_info.addWidget(self.progress_bar)
        
        self.detail_label = QtWidgets.QLabel("")
        self.detail_label.setFont(QtGui.QFont("Segoe UI", 10))
        self.detail_label.setStyleSheet("color: #cccccc; margin-top: 5px;")
        self.detail_label.hide()
        status_info.addWidget(self.detail_label)
        
        status_layout.addLayout(status_info, 1)
        self.progress_container.addLayout(status_layout)
        
        main_layout.addLayout(self.progress_container)
        main_layout.addStretch()

    def start_logo_phase(self):
        """Show logo for 2 seconds with subtle animation"""
        self.current_phase = "logo"
        self.phase_start_time = time.time()
        
        # Subtle pulsing animation
        self.animation_timer = QtCore.QTimer()
        self.animation_timer.timeout.connect(self.animate_logo)
        self.animation_timer.start(50)
        
        # Transition after 2 seconds
        QtCore.QTimer.singleShot(2000, self.transition_to_progress)

    def animate_logo(self):
        """Subtle pulsing animation for the logo"""
        if self.current_phase != "logo":
            return
        
        elapsed = time.time() - self.phase_start_time
        # Subtle opacity pulsing
        opacity = 0.8 + 0.2 * abs(math.sin(elapsed * 2))
        
        effect = QtWidgets.QGraphicsOpacityEffect()
        effect.setOpacity(opacity)
        self.logo_label.setGraphicsEffect(effect)

    def transition_to_progress(self):
        """Transition from logo to progress phase"""
        if self.animation_timer:
            self.animation_timer.stop()
        
        # Reset opacity
        self.logo_label.setGraphicsEffect(None)
        
        # Shrink logo
        if os.path.exists(self.logo_path):
            pixmap = QtGui.QPixmap(self.logo_path)
            scaled_pixmap = pixmap.scaled(100, 100, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            self.logo_label.setPixmap(scaled_pixmap)
        
        # Hide branding elements (only shown during logo phase)
        self.company_label.hide()
        self.copyright_label.hide()
        
        # Show additional elements
        self.name_label.show()
        self.version_label.show()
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
        
        # Run in background thread
        self.dependency_thread = threading.Thread(target=self.check_dependencies, daemon=True)
        self.dependency_thread.start()

    def installer_progress_callback(self, status: str, detail: str):
        """Callback for SmartDependencyInstaller progress updates"""
        QtCore.QMetaObject.invokeMethod(
            self, "update_installer_progress",
            QtCore.Qt.QueuedConnection,
            QtCore.Q_ARG(str, status),
            QtCore.Q_ARG(str, detail)
        )
    
    @QtCore.pyqtSlot(str, str)
    def update_installer_progress(self, status: str, detail: str):
        """Update UI with installer progress"""
        # Extract package manager from detail if present
        if "Trying" in detail:
            self.current_package_manager = detail.split("Trying ")[-1].rstrip("...")
            self.detail_label.setText(f"{status} - via {self.current_package_manager}")
        else:
            self.detail_label.setText(detail)
    
    def check_dependencies(self):
        """Check which dependencies are missing"""
        QtCore.QMetaObject.invokeMethod(
            self, "update_status",
            QtCore.Qt.QueuedConnection,
            QtCore.Q_ARG(str, "Scanning packages..."),
            QtCore.Q_ARG(str, "Checking installed packages..."),
            QtCore.Q_ARG(int, 20)
        )
        
        time.sleep(0.8)
        
        # Check each package
        for i, package in enumerate(self.required_packages):
            progress = 20 + int((i / len(self.required_packages)) * 50)
            
            # Handle both PackageInfo objects and dicts
            if SMART_INSTALLER_AVAILABLE and isinstance(package, PackageInfo):
                pkg_name = package.name
                import_name = package.import_name
                is_binary = package.is_binary
            else:
                pkg_name = package['name']
                import_name = package.get('import_name')
                is_binary = package.get('is_binary', False)
            
            QtCore.QMetaObject.invokeMethod(
                self, "update_status",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(str, "Checking dependencies..."),
                QtCore.Q_ARG(str, f"Checking {pkg_name}..."),
                QtCore.Q_ARG(int, progress)
            )
            
            try:
                if is_binary:
                    # Check for binary dependencies (like ffmpeg)
                    if 'ffmpeg' in pkg_name.lower():
                        result = subprocess.run(['ffmpeg', '-version'], 
                                              capture_output=True, timeout=5)
                        if result.returncode != 0:
                            raise FileNotFoundError('ffmpeg not found')
                elif import_name:
                    # Regular Python package import
                    importlib.import_module(import_name)
                time.sleep(0.2)  # Visual delay
            except (ImportError, FileNotFoundError, AttributeError):
                self.missing_packages.append(package)
            
            time.sleep(0.1)
        
        # Installation or complete
        if self.missing_packages:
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
    def start_installation(self):
        """Start installing missing dependencies"""
        # Separate critical and optional packages
        if SMART_INSTALLER_AVAILABLE and isinstance(self.missing_packages[0], PackageInfo):
            critical_packages = [pkg for pkg in self.missing_packages if pkg.critical]
            optional_packages = [pkg for pkg in self.missing_packages if not pkg.critical]
        else:
            critical_packages = [pkg for pkg in self.missing_packages if pkg['critical']]
            optional_packages = [pkg for pkg in self.missing_packages if not pkg['critical']]
        
        if critical_packages:
            self.update_status("Installing critical dependencies...", 
                             f"Found {len(critical_packages)} required packages", 70)
            
            # Install critical packages immediately
            self.packages_to_install = critical_packages
            self.install_thread = threading.Thread(target=self.install_packages, daemon=True)
            self.install_thread.start()
        elif optional_packages:
            # Optional packages never block startup (a modal prompt here
            # froze fresh installs until answered). Log what is missing
            # and launch; they can be installed later from settings.
            names = [pkg.name if SMART_INSTALLER_AVAILABLE and
                     isinstance(pkg, PackageInfo) else pkg['name']
                     for pkg in optional_packages]
            print(f"[STARTUP] Optional dependencies not installed: "
                  f"{', '.join(names)} - continuing without them; "
                  f"install later from application settings.")
            self.update_status("Optional dependencies skipped",
                               f"{', '.join(names)} can be installed "
                               f"later from settings", 95)
            QtCore.QTimer.singleShot(500, self.dependencies_complete)
        else:
            self.dependencies_complete()
    
    def prompt_optional_installation(self, optional_packages):
        """Prompt user for optional package installation"""
        if SMART_INSTALLER_AVAILABLE and isinstance(optional_packages[0], PackageInfo):
            package_names = [pkg.name for pkg in optional_packages]
        else:
            package_names = [pkg['name'] for pkg in optional_packages]
        
        self.update_status("Optional dependencies available", 
                         f"Found {len(optional_packages)} optional packages", 75)
        
        # Create a simple dialog to ask user
        msg = QtWidgets.QMessageBox(self)
        msg.setIcon(QtWidgets.QMessageBox.Question)
        msg.setWindowTitle("Optional Dependencies")
        msg.setText("Optional dependencies are available that provide additional features.")
        msg.setInformativeText(f"Packages: {', '.join(package_names)}\n\n" +
                              "These are not required but enhance functionality.\n" +
                              "Would you like to install them?")
        msg.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
        msg.setDefaultButton(QtWidgets.QMessageBox.No)
        
        # Style the message box to match our theme
        msg.setStyleSheet("""
            QMessageBox {
                background-color: #1a1a1a;
                color: #ffffff;
                border: 2px solid #8a2be2;
                border-radius: 10px;
            }
            QMessageBox QLabel {
                color: #ffffff;
                background: transparent;
                border: none;
            }
            QPushButton {
                background-color: #8a2be2;
                color: #ffffff;
                border: 1px solid #9a3bef;
                border-radius: 5px;
                padding: 5px 15px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #9a3bef;
            }
            QPushButton:pressed {
                background-color: #7a1bd2;
            }
        """)
        
        # Show the dialog and handle response
        reply = msg.exec_()
        
        if reply == QtWidgets.QMessageBox.Yes:
            self.update_status("Installing optional dependencies...", 
                             f"Installing {len(optional_packages)} optional packages", 80)
            self.packages_to_install = optional_packages
            self.install_thread = threading.Thread(target=self.install_packages, daemon=True)
            self.install_thread.start()
        else:
            self.update_status("Skipping optional dependencies", 
                             "You can install them later if needed", 95)
            QtCore.QTimer.singleShot(1000, self.dependencies_complete)

    def install_packages(self):
        """Install packages from packages_to_install list using smart dependency installer"""
        packages = getattr(self, 'packages_to_install', self.missing_packages)
        # No automatic pip installs at startup (unpinned, unconsented,
        # environment-modifying). Report missing and continue; the
        # packaged app bundles its dependencies.
        print(f"Missing packages not auto-installed: {packages}")
        QtCore.QMetaObject.invokeMethod(self, "dependencies_complete", QtCore.Qt.QueuedConnection)
        return
        if SMART_INSTALLER_AVAILABLE and self.smart_installer and isinstance(packages[0], PackageInfo):
            # Use SmartDependencyInstaller
            for i, package in enumerate(packages):
                progress = 70 + int((i / len(packages)) * 25)
                
                status_text = "Installing critical dependencies..." if package.critical else "Installing optional dependencies..."
                
                QtCore.QMetaObject.invokeMethod(
                    self, "update_status",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, status_text),
                    QtCore.Q_ARG(str, f"📦 Installing {package.name}..."),
                    QtCore.Q_ARG(int, progress)
                )
                
                success, message = self.smart_installer.install_package(package)
                print(f"  {message}")  # Log to console
                
                time.sleep(0.3)
        else:
            # Fallback to basic pip installation
            for i, package in enumerate(packages):
                progress = 70 + int((i / len(packages)) * 25)
                
                status_text = "Installing critical dependencies..." if package['critical'] else "Installing optional dependencies..."
                package_label = f"{package['name']} (Optional)" if not package['critical'] else package['name']
                
                QtCore.QMetaObject.invokeMethod(
                    self, "update_status",
                    QtCore.Qt.QueuedConnection,
                    QtCore.Q_ARG(str, status_text),
                    QtCore.Q_ARG(str, f"Installing {package_label}..."),
                    QtCore.Q_ARG(int, progress)
                )
                
                # Basic pip installation
                try:
                    result = subprocess.run(
                        [sys.executable, "-m", "pip", "install", package['pip_name']],
                        capture_output=True, text=True, timeout=120
                    )
                    if result.returncode == 0:
                        print(f"  ✅ {package['name']} installed")
                    else:
                        print(f"  ❌ Failed to install {package['name']}")
                except Exception as e:
                    print(f"  ❌ Error installing {package['name']}: {e}")
                
                time.sleep(0.3)
        
        # If there are remaining optional packages to prompt for
        if SMART_INSTALLER_AVAILABLE and isinstance(packages[0], PackageInfo):
            remaining_optional = [pkg for pkg in self.missing_packages 
                                if not pkg.critical and pkg not in packages]
        else:
            remaining_optional = [pkg for pkg in self.missing_packages 
                                if not pkg['critical'] and pkg not in packages]
        
        if remaining_optional:
            QtCore.QMetaObject.invokeMethod(
                self, "prompt_optional_installation",
                QtCore.Qt.QueuedConnection,
                QtCore.Q_ARG(list, remaining_optional)
            )
        else:
            QtCore.QMetaObject.invokeMethod(
                self, "dependencies_complete",
                QtCore.Qt.QueuedConnection
            )

    @QtCore.pyqtSlot()
    def dependencies_complete(self):
        """Dependencies phase complete"""
        self.update_status("Ready to launch! 🚀", "Starting Gatorrent...", 100)
        
        # TEMPORARILY DISABLED: Desktop shortcut prompt causing freezing
        # TODO: Fix the dialog blocking issue
        # if self.should_prompt_desktop_shortcut():
        #     QtCore.QTimer.singleShot(500, self.prompt_desktop_shortcut)
        # else:
        #     QtCore.QTimer.singleShot(1500, self.close_and_launch)
        
        # Skip directly to launch
        QtCore.QTimer.singleShot(1500, self.close_and_launch)

    def should_prompt_desktop_shortcut(self) -> bool:
        """Check if we should prompt for desktop shortcut creation"""
        # Only for macOS
        if platform.system() != 'Darwin':
            return False
        
        # Check if Gatorrent.app exists - if not, don't bother prompting
        app_dir = os.path.dirname(os.path.abspath(__file__))
        app_bundle = os.path.join(app_dir, "Gatorrent.app")
        if not os.path.exists(app_bundle):
            print(f"[SPLASH] Gatorrent.app not found at {app_bundle}, skipping shortcut prompt")
            return False
        
        # Check if user has checked "do not ask again"
        config_dir = os.path.expanduser("~/.gatorrent")
        flag_file = os.path.join(config_dir, ".desktop_shortcut_dont_ask")
        
        # Only skip if they explicitly said "don't ask again"
        if os.path.exists(flag_file):
            return False
        
        return True
    
    def prompt_desktop_shortcut(self):
        """Prompt user to create desktop shortcut with 'do not ask again' option"""
        print("[SPLASH] Showing desktop shortcut prompt...")
        
        # Create custom dialog with checkbox
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle("Create Desktop Shortcut?")
        dialog.setModal(True)
        dialog.setFixedSize(450, 200)
        
        # Make sure dialog appears on top and is visible
        dialog.setWindowFlags(
            QtCore.Qt.Dialog |
            QtCore.Qt.WindowStaysOnTopHint |
            QtCore.Qt.WindowTitleHint
        )
        
        # Center the dialog on screen
        screen = QtWidgets.QDesktopWidget().screenGeometry()
        size = dialog.geometry()
        dialog.move((screen.width() - size.width()) // 2, (screen.height() - size.height()) // 2)
        
        # Apply same styling as splash screen
        dialog.setStyleSheet("""
            QDialog {
                background-color: #1a1a1a;
                color: #ffffff;
                border: 2px solid #8a2be2;
                border-radius: 10px;
            }
            QLabel {
                color: #ffffff;
                background: transparent;
                border: none;
            }
            QCheckBox {
                color: #ffffff;
                background: transparent;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #8a2be2;
                border-radius: 4px;
                background: #2d2d2d;
            }
            QCheckBox::indicator:checked {
                background: #8a2be2;
                image: url(none);
            }
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                          stop:0 #8a2be2, stop:1 #6a1bd2);
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 20px;
                font-weight: bold;
                min-width: 80px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                          stop:0 #9a3bef, stop:1 #7a2be2);
            }
            QPushButton:pressed {
                background: #6a1bd2;
            }
        """)
        
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)
        
        # Message
        message = QtWidgets.QLabel(
            "Would you like to create a desktop shortcut for easy access to Gatorrent?\n\n"
            "This will create a clickable app icon on your Desktop."
        )
        message.setWordWrap(True)
        message.setFont(QtGui.QFont("Segoe UI", 11))
        layout.addWidget(message)
        
        # "Do not ask again" checkbox
        dont_ask_checkbox = QtWidgets.QCheckBox("Do not ask again")
        dont_ask_checkbox.setFont(QtGui.QFont("Segoe UI", 10))
        layout.addWidget(dont_ask_checkbox)
        
        # Buttons
        button_layout = QtWidgets.QHBoxLayout()
        button_layout.addStretch()
        
        yes_button = QtWidgets.QPushButton("Yes")
        yes_button.clicked.connect(lambda: dialog.done(QtWidgets.QDialog.Accepted))
        button_layout.addWidget(yes_button)
        
        no_button = QtWidgets.QPushButton("No")
        no_button.clicked.connect(lambda: dialog.done(QtWidgets.QDialog.Rejected))
        button_layout.addWidget(no_button)
        
        layout.addLayout(button_layout)
        
        # Show dialog and get result
        print("[SPLASH] Waiting for user response...")
        result = dialog.exec_()
        print(f"[SPLASH] User response received: {result}")
        
        # Handle "do not ask again" checkbox
        if dont_ask_checkbox.isChecked():
            print("[SPLASH] 'Do not ask again' was checked")
            self.set_dont_ask_again()
        
        # Create shortcut if user clicked Yes
        if result == QtWidgets.QDialog.Accepted:
            print("[SPLASH] Creating desktop shortcut...")
            self.create_desktop_shortcut()
        else:
            print("[SPLASH] User declined shortcut creation")
        
        # Continue to launch
        print("[SPLASH] Continuing to launch app...")
        QtCore.QTimer.singleShot(500, self.close_and_launch)
    
    def set_dont_ask_again(self):
        """Set flag to not ask about desktop shortcut again"""
        config_dir = os.path.expanduser("~/.gatorrent")
        flag_file = os.path.join(config_dir, ".desktop_shortcut_dont_ask")
        
        os.makedirs(config_dir, exist_ok=True)
        try:
            with open(flag_file, 'w') as f:
                f.write("dont_ask")
        except Exception as e:
            print(f"Could not create dont_ask flag: {e}")
    
    def create_desktop_shortcut(self):
        """Create desktop shortcut for Gatorrent"""
        try:
            app_dir = os.path.dirname(os.path.abspath(__file__))
            app_bundle = os.path.join(app_dir, "Gatorrent.app")
            
            # Check if Gatorrent.app exists
            if not os.path.exists(app_bundle):
                QtWidgets.QMessageBox.warning(
                    self,
                    "App Bundle Not Found",
                    f"Gatorrent.app was not found at:\n{app_bundle}\n\n"
                    "Please run the launcher setup first."
                )
                return
            
            # Create alias on desktop using AppleScript
            desktop = os.path.expanduser("~/Desktop")
            
            # Check if shortcut already exists
            desktop_shortcut = os.path.join(desktop, "Gatorrent")
            if os.path.exists(desktop_shortcut):
                # Already exists, just inform user
                QtWidgets.QMessageBox.information(
                    self,
                    "Shortcut Exists",
                    "Desktop shortcut already exists!"
                )
                return
            
            # Create the alias using osascript
            script = f'tell application "Finder" to make alias file to POSIX file "{app_bundle}" at POSIX file "{desktop}"'
            result = subprocess.run(
                ['osascript', '-e', script],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                QtWidgets.QMessageBox.information(
                    self,
                    "Shortcut Created!",
                    "Desktop shortcut created successfully!\n\n"
                    "You can now launch Gatorrent by double-clicking the icon on your Desktop."
                )
            else:
                raise Exception(result.stderr)
                
        except Exception as e:
            QtWidgets.QMessageBox.warning(
                self,
                "Shortcut Creation Failed",
                f"Could not create desktop shortcut:\n{str(e)}"
            )
    
    def close_and_launch(self):
        """Close splash and signal to launch main app"""
        self.done(QtWidgets.QDialog.Accepted)

def check_already_running():
    """Check if Gatorrent is already running"""
    import psutil
    
    current_pid = os.getpid()
    current_script = os.path.abspath(__file__)
    
    # Look for other Python processes running Main.py or gatorrent
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            # Skip our own process
            if proc.pid == current_pid:
                continue
            
            # Check if it's a Python process
            if proc.info['name'] and 'python' in proc.info['name'].lower():
                cmdline = proc.info.get('cmdline', [])
                if cmdline:
                    # Only a real Gatorrent instance counts: the script
                    # argument must be exactly this app's Main.py (bare
                    # name, or the Main.py beside this splash file).
                    # Any other python process that merely has
                    # "gatorrent" somewhere in its path (tests, tools,
                    # a folder name) must not trigger this dialog.
                    app_dir = os.path.dirname(os.path.abspath(__file__))
                    for arg in cmdline[1:]:
                        arg = str(arg)
                        if arg == 'Main.py':
                            return True, proc.pid
                        if os.path.basename(arg) == 'Main.py' and \
                                os.path.dirname(os.path.abspath(arg)) == app_dir:
                            return True, proc.pid
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    
    return False, None

def run_splash():
    """Run the startup splash screen"""
    # Check if already running before creating any UI
    try:
        is_running, existing_pid = check_already_running()
        if is_running:
            # Create a minimal app just for the dialog
            temp_app = QtWidgets.QApplication.instance()
            if temp_app is None:
                temp_app = QtWidgets.QApplication(sys.argv)
            
            reply = QtWidgets.QMessageBox.question(
                None,
                'Gatorrent Already Running',
                f'Gatorrent is already running (PID: {existing_pid}).\n\n'
                'Do you want to start another instance anyway?\n\n'
                'Note: Running multiple instances may cause conflicts.',
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No
            )
            
            if reply == QtWidgets.QMessageBox.No:
                print(f"[STARTUP] Cancelled - Gatorrent already running (PID: {existing_pid})")
                return False
            else:
                print(f"[STARTUP] User chose to run multiple instances")
    except ImportError:
        # psutil not available, skip check
        print("[STARTUP] psutil not available, skipping duplicate instance check")
    except Exception as e:
        print(f"[STARTUP] Error checking for running instance: {e}")
    
    # Set Qt attributes before creating QApplication for WebEngine compatibility
    try:
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_ShareOpenGLContexts, True)
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    except:
        pass  # Ignore if already set
    
    # Don't create a new application if one already exists
    app = QtWidgets.QApplication.instance()
    if app is None:
        app = QtWidgets.QApplication(sys.argv)
        app.setApplicationName("Gatorrent")
        app.setOrganizationName("Gatorrent")
        
        # Set application icon (for dock/taskbar)
        try:
            from app_icon import apply_app_icon
            apply_app_icon(app=app)
        except Exception:
            pass
        
        # macOS-specific: Set dock icon and app name
        if platform.system() == 'Darwin':
            try:
                from Foundation import NSBundle
                bundle = NSBundle.mainBundle()
                if bundle:
                    info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
                    if info:
                        info['CFBundleName'] = 'Gatorrent'
                        info['CFBundleDisplayName'] = 'Gatorrent'
            except ImportError:
                pass  # pyobjc not available
    
    splash = GatorrentSplash()
    splash.show()
    
    # Use exec_ to show splash and wait for completion
    result = splash.exec_()
    return result == QtWidgets.QDialog.Accepted

if __name__ == "__main__":
    run_splash()