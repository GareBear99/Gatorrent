#!/usr/bin/env python3
"""
Gatorrent Test Logger
Comprehensive logging and monitoring window for testing and debugging
"""

import sys
import os
import time
import threading
import json
from collections import deque
from datetime import datetime
from PyQt5 import QtWidgets, QtCore, QtGui

# Bounds: entries, document blocks and message size are all capped so
# a long-running (or repeatedly reopened) logger cannot grow without
# limit.  Closing the window removes its global log listener and stops
# its timer (see closeEvent/_teardown_monitoring).
MAX_LOG_ENTRIES = 1000
MAX_LOG_BLOCKS = 1000
MAX_LOG_MESSAGE_CHARS = 2000

class TestLogger(QtWidgets.QMainWindow):
    # Signals for thread-safe logging
    log_signal = QtCore.pyqtSignal(str, str, str)  # level, category, message
    stats_signal = QtCore.pyqtSignal(dict)  # statistics update
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_app = parent
        self.log_entries = deque(maxlen=MAX_LOG_ENTRIES)
        self._log_listener = None
        self._monitoring_active = False
        self.update_timer = None
        self.stats = {
            'total_events': 0,
            'downloads_started': 0,
            'downloads_completed': 0,
            'errors': 0,
            'warnings': 0,
            'torrents_added': 0,
            'media_downloads': 0,
            'browser_actions': 0,
            'uptime': time.time()
        }
        
        self.init_ui()
        self.setup_monitoring()
        
        # Connect signals
        self.log_signal.connect(self.add_log_entry_safe)
        self.stats_signal.connect(self.update_stats_display)

    def init_ui(self):
        """Initialize the test logger UI"""
        self.setWindowTitle("Gatorrent Test Logger - Full Report")
        self.setGeometry(100, 100, 1400, 800)
        
        # Set window icon
        icon_path = os.path.join(os.path.dirname(__file__), "Art", "gatorrent_icon.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QtGui.QIcon(icon_path))
        
        # Apply dark theme
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1a1a1a;
                color: #ffffff;
            }
            
            QTabWidget::pane {
                border: 2px solid #8a2be2;
                border-radius: 8px;
                background-color: #2d2d2d;
            }
            
            QTabWidget::tab-bar {
                alignment: center;
            }
            
            QTabBar::tab {
                background-color: #3d3d3d;
                color: #ffffff;
                padding: 8px 16px;
                margin: 2px;
                border-radius: 6px;
                font-weight: bold;
            }
            
            QTabBar::tab:selected {
                background-color: #8a2be2;
                color: #ffffff;
            }
            
            QTabBar::tab:hover {
                background-color: #4d4d4d;
            }
            
            QTextEdit {
                background-color: #1e1e1e;
                color: #ffffff;
                border: 2px solid #555555;
                border-radius: 6px;
                font-family: 'Courier New', monospace;
                font-size: 11px;
                selection-background-color: #8a2be2;
            }
            
            QTableWidget {
                background-color: #2d2d2d;
                alternate-background-color: #3d3d3d;
                color: #ffffff;
                border: 2px solid #555555;
                border-radius: 6px;
                gridline-color: #555555;
            }
            
            QTableWidget::item {
                padding: 8px;
                border: none;
            }
            
            QTableWidget::item:selected {
                background-color: #8a2be2;
            }
            
            QHeaderView::section {
                background-color: #3d3d3d;
                color: #ffffff;
                padding: 8px;
                border: 1px solid #555555;
                font-weight: bold;
            }
            
            QPushButton {
                background-color: #8a2be2;
                color: #ffffff;
                border: none;
                padding: 8px 16px;
                border-radius: 6px;
                font-weight: bold;
            }
            
            QPushButton:hover {
                background-color: #9a3bef;
            }
            
            QPushButton:pressed {
                background-color: #6a0dad;
            }
            
            QLabel {
                color: #ffffff;
                font-weight: bold;
            }
            
            QCheckBox {
                color: #ffffff;
                font-weight: bold;
            }
            
            QCheckBox::indicator:checked {
                background-color: #8a2be2;
                border: 2px solid #8a2be2;
            }
        """)
        
        # Create central widget
        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QtWidgets.QVBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        
        # Header
        self.create_header(main_layout)
        
        # Create tab widget
        self.create_tabs(main_layout)
        
        # Footer controls
        self.create_footer(main_layout)

    def create_header(self, main_layout):
        """Create header with stats and controls"""
        header_frame = QtWidgets.QFrame()
        header_frame.setStyleSheet("""
            QFrame {
                background-color: #2d2d2d;
                border: 2px solid #8a2be2;
                border-radius: 10px;
                padding: 10px;
                margin-bottom: 10px;
            }
        """)
        header_layout = QtWidgets.QHBoxLayout(header_frame)
        
        # Logo and title
        title_layout = QtWidgets.QVBoxLayout()
        
        title_label = QtWidgets.QLabel("🐊 Gatorrent Test Logger")
        title_label.setFont(QtGui.QFont("Segoe UI", 18, QtGui.QFont.Bold))
        title_label.setStyleSheet("color: #8a2be2; margin-bottom: 5px;")
        title_layout.addWidget(title_label)
        
        subtitle_label = QtWidgets.QLabel("Full System Monitoring & Debug Report")
        subtitle_label.setFont(QtGui.QFont("Segoe UI", 12))
        subtitle_label.setStyleSheet("color: #cccccc;")
        title_layout.addWidget(subtitle_label)
        
        header_layout.addLayout(title_layout)
        header_layout.addStretch()
        
        # Live stats
        self.stats_layout = QtWidgets.QGridLayout()
        
        # Create stat labels
        self.stat_labels = {}
        stats_to_show = [
            ('total_events', 'Total Events'),
            ('downloads_started', 'Downloads Started'),
            ('downloads_completed', 'Completed'),
            ('errors', 'Errors'),
            ('warnings', 'Warnings'),
            ('torrents_added', 'Torrents Added')
        ]
        
        for i, (key, label) in enumerate(stats_to_show):
            row, col = i // 3, (i % 3) * 2
            
            name_label = QtWidgets.QLabel(f"{label}:")
            name_label.setStyleSheet("color: #cccccc; font-size: 11px;")
            self.stats_layout.addWidget(name_label, row, col)
            
            value_label = QtWidgets.QLabel("0")
            value_label.setStyleSheet("color: #8a2be2; font-weight: bold; font-size: 12px;")
            self.stat_labels[key] = value_label
            self.stats_layout.addWidget(value_label, row, col + 1)
        
        header_layout.addLayout(self.stats_layout)
        
        main_layout.addWidget(header_frame)

    def create_tabs(self, main_layout):
        """Create tabbed interface for different log views"""
        self.tab_widget = QtWidgets.QTabWidget()
        
        # Real-time log tab
        self.create_realtime_tab()
        
        # Events table tab
        self.create_events_tab()
        
        # Error analysis tab
        self.create_error_tab()
        
        # Performance tab
        self.create_performance_tab()
        
        # System info tab
        self.create_system_tab()
        
        main_layout.addWidget(self.tab_widget)

    def create_realtime_tab(self):
        """Create real-time log display tab"""
        realtime_widget = QtWidgets.QWidget()
        realtime_layout = QtWidgets.QVBoxLayout(realtime_widget)
        
        # Controls
        controls_layout = QtWidgets.QHBoxLayout()
        
        # Auto-scroll checkbox
        self.auto_scroll_check = QtWidgets.QCheckBox("Auto-scroll")
        self.auto_scroll_check.setChecked(True)
        controls_layout.addWidget(self.auto_scroll_check)
        
        # Log level filter
        controls_layout.addWidget(QtWidgets.QLabel("Filter:"))
        
        self.level_filter = QtWidgets.QComboBox()
        self.level_filter.addItems(["ALL", "INFO", "WARNING", "ERROR", "DEBUG", "TORRENT", "MEDIA"])
        self.level_filter.currentTextChanged.connect(self.filter_logs)
        controls_layout.addWidget(self.level_filter)
        
        # Clear button
        clear_btn = QtWidgets.QPushButton("Clear Logs")
        clear_btn.clicked.connect(self.clear_logs)
        controls_layout.addWidget(clear_btn)
        
        controls_layout.addStretch()
        realtime_layout.addLayout(controls_layout)
        
        # Log display (document blocks capped: appends drop the oldest)
        self.log_display = QtWidgets.QTextEdit()
        self.log_display.setReadOnly(True)
        self.log_display.document().setMaximumBlockCount(MAX_LOG_BLOCKS)
        realtime_layout.addWidget(self.log_display)
        
        self.tab_widget.addTab(realtime_widget, "🔴 Real-Time Log")

    def create_events_tab(self):
        """Create events table tab"""
        events_widget = QtWidgets.QWidget()
        events_layout = QtWidgets.QVBoxLayout(events_widget)
        
        # Events table
        self.events_table = QtWidgets.QTableWidget()
        self.events_table.setColumnCount(4)
        self.events_table.setHorizontalHeaderLabels(["Time", "Level", "Category", "Message"])
        
        # Set column widths
        header = self.events_table.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
        
        # Enable sorting
        self.events_table.setSortingEnabled(True)
        self.events_table.setAlternatingRowColors(True)
        
        events_layout.addWidget(self.events_table)
        
        self.tab_widget.addTab(events_widget, "📋 Events Table")

    def create_error_tab(self):
        """Create error analysis tab"""
        error_widget = QtWidgets.QWidget()
        error_layout = QtWidgets.QVBoxLayout(error_widget)
        
        # Error summary
        error_summary = QtWidgets.QLabel("Error Analysis & Troubleshooting")
        error_summary.setFont(QtGui.QFont("Segoe UI", 14, QtGui.QFont.Bold))
        error_summary.setStyleSheet("color: #ff6b6b; margin-bottom: 10px;")
        error_layout.addWidget(error_summary)
        
        # Error display (document blocks capped, as above)
        self.error_display = QtWidgets.QTextEdit()
        self.error_display.setReadOnly(True)
        self.error_display.document().setMaximumBlockCount(MAX_LOG_BLOCKS)
        error_layout.addWidget(self.error_display)
        
        self.tab_widget.addTab(error_widget, "⚠️ Error Analysis")

    def create_performance_tab(self):
        """Create performance monitoring tab"""
        perf_widget = QtWidgets.QWidget()
        perf_layout = QtWidgets.QVBoxLayout(perf_widget)
        
        # Performance metrics
        self.perf_display = QtWidgets.QTextEdit()
        self.perf_display.setReadOnly(True)
        perf_layout.addWidget(self.perf_display)
        
        # Update performance data
        self.update_performance_display()
        
        self.tab_widget.addTab(perf_widget, "⚡ Performance")

    def create_system_tab(self):
        """Create system information tab"""
        system_widget = QtWidgets.QWidget()
        system_layout = QtWidgets.QVBoxLayout(system_widget)
        
        # System info display
        self.system_display = QtWidgets.QTextEdit()
        self.system_display.setReadOnly(True)
        system_layout.addWidget(self.system_display)
        
        # Populate system info
        self.update_system_info()
        
        self.tab_widget.addTab(system_widget, "💻 System Info")

    def create_footer(self, main_layout):
        """Create footer with controls"""
        footer_layout = QtWidgets.QHBoxLayout()
        
        # Status
        self.status_label = QtWidgets.QLabel("Logger started")
        self.status_label.setStyleSheet("color: #4CAF50;")
        footer_layout.addWidget(self.status_label)
        
        footer_layout.addStretch()
        
        # Export button
        export_btn = QtWidgets.QPushButton("📄 Export Log")
        export_btn.clicked.connect(self.export_log)
        footer_layout.addWidget(export_btn)
        
        # Close button
        close_btn = QtWidgets.QPushButton("✖ Close")
        close_btn.clicked.connect(self.close)
        footer_layout.addWidget(close_btn)
        
        main_layout.addLayout(footer_layout)

    def setup_monitoring(self):
        """Setup monitoring of parent application (idempotent)."""
        if self._monitoring_active:
            return
        self._monitoring_active = True
        if self.parent_app:
            # Hook into the parent app's logging system, remembering
            # the exact listener so closeEvent can remove it again.
            try:
                from Main import log_listeners
                listener = self.capture_log_event
                if listener not in log_listeners:
                    log_listeners.append(listener)
                self._log_listener = listener
            except Exception:
                self._log_listener = None

        # Start update timer (created once, restarted on re-show)
        if self.update_timer is None:
            self.update_timer = QtCore.QTimer(self)
            self.update_timer.timeout.connect(self.update_displays)
        if not self.update_timer.isActive():
            self.update_timer.start(1000)  # Update every second

    def _teardown_monitoring(self):
        """Remove the global log listener and stop the timer.

        Without this, every opened-then-closed logger stayed in
        Main.log_listeners forever (receiving every log event into an
        invisible window) and its 1 s timer ran for the life of the app.
        Idempotent; showEvent re-registers if the window is reopened.
        """
        self._monitoring_active = False
        if self._log_listener is not None:
            try:
                from Main import log_listeners
                while self._log_listener in log_listeners:
                    log_listeners.remove(self._log_listener)
            except Exception:
                pass
            self._log_listener = None
        if self.update_timer is not None and self.update_timer.isActive():
            self.update_timer.stop()

    def closeEvent(self, event):
        self._teardown_monitoring()
        super().closeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._monitoring_active:
            self.setup_monitoring()

    def capture_log_event(self, message):
        """Capture log events from the main application"""
        if not self._monitoring_active:
            return
        message = str(message)[:MAX_LOG_MESSAGE_CHARS]
        timestamp = time.strftime("%H:%M:%S")
        
        # Parse log level and category
        level = "INFO"
        category = "GENERAL"
        
        if "[ERROR]" in message:
            level = "ERROR"
            category = "ERROR"
        elif "[WARNING]" in message:
            level = "WARNING"
            category = "WARNING"
        elif "[TORRENT]" in message:
            level = "INFO"
            category = "TORRENT"
        elif "[YOUTUBE]" in message or "[MEDIA]" in message:
            level = "INFO"
            category = "MEDIA"
        elif "[DEBUG]" in message:
            level = "DEBUG"
            category = "DEBUG"
        
        # Emit signal for thread-safe logging
        self.log_signal.emit(level, category, message)

    @QtCore.pyqtSlot(str, str, str)
    def add_log_entry_safe(self, level, category, message):
        """Thread-safe method to add log entry"""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        
        # Add to log entries (deque maxlen drops the oldest at the cap)
        entry = {
            'timestamp': timestamp,
            'level': str(level)[:64],
            'category': str(category)[:64],
            'message': str(message)[:MAX_LOG_MESSAGE_CHARS]
        }
        self.log_entries.append(entry)
        
        # Update stats
        self.stats['total_events'] += 1
        if level == "ERROR":
            self.stats['errors'] += 1
        elif level == "WARNING":
            self.stats['warnings'] += 1
        
        # Update displays
        self.update_realtime_display(entry)
        self.update_events_table(entry)
        self.update_error_display(entry)
        
        # Emit stats update
        self.stats_signal.emit(self.stats.copy())

    def update_realtime_display(self, entry):
        """Update real-time log display"""
        if self.level_filter.currentText() == "ALL" or self.level_filter.currentText() == entry['level']:
            # Color code by level
            colors = {
                'ERROR': '#ff6b6b',
                'WARNING': '#ffa726',
                'INFO': '#4fc3f7',
                'DEBUG': '#9ccc65',
                'TORRENT': '#8a2be2',
                'MEDIA': '#26c6da'
            }
            
            color = colors.get(entry['level'], '#ffffff')
            
            formatted_entry = f"<span style='color: #888'>[{entry['timestamp']}]</span> " \
                            f"<span style='color: {color}; font-weight: bold'>[{entry['level']}]</span> " \
                            f"<span style='color: #ccc'>[{entry['category']}]</span> " \
                            f"<span style='color: #fff'>{entry['message']}</span>"
            
            self.log_display.append(formatted_entry)
            
            # Auto-scroll if enabled
            if self.auto_scroll_check.isChecked():
                scrollbar = self.log_display.verticalScrollBar()
                scrollbar.setValue(scrollbar.maximum())

    def update_events_table(self, entry):
        """Update events table"""
        row = self.events_table.rowCount()
        self.events_table.insertRow(row)
        
        self.events_table.setItem(row, 0, QtWidgets.QTableWidgetItem(entry['timestamp']))
        self.events_table.setItem(row, 1, QtWidgets.QTableWidgetItem(entry['level']))
        self.events_table.setItem(row, 2, QtWidgets.QTableWidgetItem(entry['category']))
        self.events_table.setItem(row, 3, QtWidgets.QTableWidgetItem(entry['message']))
        
        # Keep only last 1000 entries
        if self.events_table.rowCount() > 1000:
            self.events_table.removeRow(0)

    def update_error_display(self, entry):
        """Update error analysis display"""
        if entry['level'] in ['ERROR', 'WARNING']:
            timestamp = entry['timestamp']
            level = entry['level']
            message = entry['message']
            
            error_text = f"[{timestamp}] {level}: {message}\n"
            
            if level == "ERROR":
                error_text = f"<span style='color: #ff6b6b'>{error_text}</span>"
            else:
                error_text = f"<span style='color: #ffa726'>{error_text}</span>"
            
            self.error_display.append(error_text)

    @QtCore.pyqtSlot(dict)
    def update_stats_display(self, stats):
        """Update statistics display"""
        for key, label_widget in self.stat_labels.items():
            if key in stats:
                label_widget.setText(str(stats[key]))

    def update_displays(self):
        """Update displays periodically"""
        # Update uptime
        uptime_seconds = int(time.time() - self.stats['uptime'])
        uptime_str = f"{uptime_seconds // 3600:02d}:{(uptime_seconds % 3600) // 60:02d}:{uptime_seconds % 60:02d}"
        
        self.status_label.setText(f"Running • Uptime: {uptime_str} • Events: {len(self.log_entries)}")

    def update_performance_display(self):
        """Update performance metrics"""
        perf_info = f"""
PERFORMANCE METRICS
==================

Uptime: {time.strftime('%H:%M:%S', time.gmtime(time.time() - self.stats['uptime']))}
Total Events Logged: {self.stats['total_events']}
Events per Minute: {self.stats['total_events'] / max(1, (time.time() - self.stats['uptime']) / 60):.1f}

DOWNLOAD STATISTICS
===================
Downloads Started: {self.stats['downloads_started']}
Downloads Completed: {self.stats['downloads_completed']}
Success Rate: {(self.stats['downloads_completed'] / max(1, self.stats['downloads_started']) * 100):.1f}%

ERROR STATISTICS
================
Total Errors: {self.stats['errors']}
Total Warnings: {self.stats['warnings']}
Error Rate: {(self.stats['errors'] / max(1, self.stats['total_events']) * 100):.2f}%

MEMORY USAGE
============
Log Entries in Memory: {len(self.log_entries)}
Estimated Memory Usage: {len(self.log_entries) * 200} bytes
        """
        
        self.perf_display.setPlainText(perf_info.strip())

    def update_system_info(self):
        """Update system information"""
        import platform
        
        system_info = f"""
SYSTEM INFORMATION
==================

Platform: {platform.system()} {platform.release()}
Architecture: {platform.machine()}
Python Version: {platform.python_version()}
PyQt5 Version: Available

GATORRENT INFORMATION
====================

Application: Gatorrent v2.1.0
Company: GareBearEnterprises
Build: Test Logger Enabled

DIRECTORIES
===========

Current Working Directory: {os.getcwd()}
Application Directory: {os.path.dirname(__file__)}
User Home: {os.path.expanduser('~')}

ENVIRONMENT
===========

Process ID: {os.getpid()}
User: {os.getenv('USER', 'Unknown')}
Shell: {os.getenv('SHELL', 'Unknown')}
        """
        
        self.system_display.setPlainText(system_info.strip())

    def filter_logs(self, level):
        """Filter logs by level"""
        # This would be implemented to filter the display
        pass

    def clear_logs(self):
        """Clear all logs"""
        reply = QtWidgets.QMessageBox.question(
            self, "Clear Logs",
            "Are you sure you want to clear all log entries?\n\nThis action cannot be undone.",
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No
        )
        
        if reply == QtWidgets.QMessageBox.Yes:
            self.log_entries.clear()
            self.log_display.clear()
            self.events_table.setRowCount(0)
            self.error_display.clear()
            
            # Reset stats
            self.stats = {
                'total_events': 0,
                'downloads_started': 0,
                'downloads_completed': 0,
                'errors': 0,
                'warnings': 0,
                'torrents_added': 0,
                'media_downloads': 0,
                'browser_actions': 0,
                'uptime': time.time()
            }
            
            self.stats_signal.emit(self.stats.copy())

    def export_log(self):
        """Export log to file"""
        filename, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export Log", f"gatorrent_log_{int(time.time())}.txt", "Text Files (*.txt)"
        )
        
        if filename:
            try:
                with open(filename, 'w') as f:
                    f.write("GATORRENT TEST LOG REPORT\n")
                    f.write("=" * 50 + "\n\n")
                    
                    for entry in self.log_entries:
                        f.write(f"[{entry['timestamp']}] [{entry['level']}] [{entry['category']}] {entry['message']}\n")
                
                QtWidgets.QMessageBox.information(self, "Export Complete", f"Log exported to:\n{filename}")
            except Exception as e:
                QtWidgets.QMessageBox.warning(self, "Export Failed", f"Failed to export log:\n{str(e)}")

def open_test_logger(parent=None):
    """Factory function to open test logger"""
    logger = TestLogger(parent)
    logger.show()
    return logger

if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    
    logger = TestLogger()
    logger.show()
    
    sys.exit(app.exec_())