#!/usr/bin/env python3
"""
Format Utilities
Proper unit formatting and egging log system
"""

import queue as _queue
import threading
import time
import os
import json
from typing import List, Dict
from datetime import datetime

from gatorrent_common import BoundedQueue, STATE_HOME

# R3: single log-writer thread. Log records enqueue into a bounded queue
# (CAP 1024, refused-and-counted); one writer thread owns the file and
# rotation, so appends never interleave and rotation never races.
_LOG_QUEUE_CAP = 1024
_SESSION_EGGS_CAP = 1000  # C9: session list is bounded, oldest dropped first


def format_bytes(bytes_value: float, decimal_places: int = 1) -> str:
    """Format bytes into proper units (B, KB, MB, GB, TB)"""
    if bytes_value == 0:
        return "0 B"
    
    units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB']
    size = abs(bytes_value)
    unit_index = 0
    
    while size >= 1024.0 and unit_index < len(units) - 1:
        size /= 1024.0
        unit_index += 1
    
    if unit_index == 0:  # Bytes
        return f"{int(size)} {units[unit_index]}"
    else:
        return f"{size:.{decimal_places}f} {units[unit_index]}"


def format_speed(speed_bps: float, decimal_places: int = 1) -> str:
    """Format speed in bytes per second to proper units (Bps, KBps, MBps, GBps)"""
    if speed_bps == 0:
        return "0 Bps"
    
    units = ['Bps', 'KBps', 'MBps', 'GBps', 'TBps']
    size = abs(speed_bps)
    unit_index = 0
    
    while size >= 1024.0 and unit_index < len(units) - 1:
        size /= 1024.0
        unit_index += 1
    
    if unit_index == 0:  # Bytes per second
        return f"{int(size)} {units[unit_index]}"
    else:
        return f"{size:.{decimal_places}f} {units[unit_index]}"


def format_mbps(mbps: float, decimal_places: int = 1) -> str:
    """Format Mbps to appropriate unit (Kbps, Mbps, Gbps)"""
    if mbps == 0:
        return "0 Mbps"
    
    if mbps < 1.0:
        return f"{mbps * 1000:.{decimal_places}f} Kbps"
    elif mbps >= 1000.0:
        return f"{mbps / 1000:.{decimal_places}f} Gbps"
    else:
        return f"{mbps:.{decimal_places}f} Mbps"


def bytes_to_mb(bytes_value: float) -> float:
    """Convert bytes to megabytes"""
    return bytes_value / (1024 * 1024)


def mb_to_bytes(mb_value: float) -> float:
    """Convert megabytes to bytes"""
    return mb_value * 1024 * 1024


class EggingLogger:
    """Dedicated logger for egging system activities"""
    
    def __init__(self, log_file: str = None):
        # Single state home: a relative log path resolves under
        # ~/.eerie_torrenter/ instead of forking by launch directory.
        if log_file is None:
            log_file = str(STATE_HOME / "egging_activity.log")
        elif not os.path.isabs(log_file):
            log_file = str(STATE_HOME / log_file)
        self.log_file = log_file
        self.max_log_size = 1024 * 1024  # 1MB
        self.backup_count = 3
        self.session_eggs = []
        self._session_lock = threading.Lock()
        self.total_eggs_produced = 0
        self.total_eggs_sent = 0
        self.total_eggs_rotted = 0
        self._log_queue = BoundedQueue(_LOG_QUEUE_CAP, "egging_log")
        self._writer_stop = threading.Event()
        self._writer_thread = threading.Thread(
            target=self._writer_loop, name="egging-log-writer", daemon=True
        )
        self._writer_thread.start()

    def _writer_loop(self):
        """Single writer thread: owns the file + rotation."""
        while not self._writer_stop.is_set():
            try:
                log_line = self._log_queue.get(timeout=0.5)
            except _queue.Empty:
                continue
            if log_line is None:  # stop sentinel
                break
            try:
                if os.path.exists(self.log_file) and os.path.getsize(self.log_file) > self.max_log_size:
                    self._rotate_log()
                with open(self.log_file, 'a', encoding='utf-8') as f:
                    f.write(log_line + '\n')
            except Exception as e:
                print(f"Failed to write to egging log: {e}")

    def shutdown(self):
        """Stop the writer thread (flushes queued lines first)."""
        self._writer_stop.set()
        self._log_queue.put_nowait(None)
        self._writer_thread.join(timeout=5)

    def log_event(self, event_type: str, message: str, details: Dict = None):
        """Log an egging event"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        log_entry = {
            'timestamp': timestamp,
            'event_type': event_type,
            'message': message,
            'details': details or {}
        }

        # Add to session tracking (bounded; counters under a lock so
        # get_session_stats() never races a logging thread).
        if event_type in ['EGG_PRODUCED', 'EGG_SENT', 'EGG_ROTTED']:
            with self._session_lock:
                self.session_eggs.append(log_entry)
                if len(self.session_eggs) > _SESSION_EGGS_CAP:
                    del self.session_eggs[:len(self.session_eggs) - _SESSION_EGGS_CAP]

                if event_type == 'EGG_PRODUCED':
                    self.total_eggs_produced += 1
                elif event_type == 'EGG_SENT':
                    self.total_eggs_sent += 1
                elif event_type == 'EGG_ROTTED':
                    self.total_eggs_rotted += 1

        # Format log line
        log_line = f"[{timestamp}] {event_type}: {message}"
        if details:
            details_str = ", ".join([f"{k}={v}" for k, v in details.items()])
            log_line += f" ({details_str})"

        # Enqueue for the single writer thread (refused-and-counted when full).
        if not self._log_queue.put_nowait(log_line):
            print(f"Egging log queue full; line refused "
                  f"(refused_total={self._log_queue.stats()['refused_total']})")
    
    def _rotate_log(self):
        """Rotate log files when they get too large"""
        try:
            for i in range(self.backup_count - 1, 0, -1):
                old_file = f"{self.log_file}.{i}"
                new_file = f"{self.log_file}.{i + 1}"
                if os.path.exists(old_file):
                    if os.path.exists(new_file):
                        os.remove(new_file)
                    os.rename(old_file, new_file)
            
            # Move current log to .1
            if os.path.exists(self.log_file):
                backup_file = f"{self.log_file}.1"
                if os.path.exists(backup_file):
                    os.remove(backup_file)
                os.rename(self.log_file, backup_file)
                
        except Exception as e:
            print(f"Failed to rotate egging log: {e}")
    
    def log_egg_produced(self, egg_type: str, size_mb: float, source: str):
        """Log when an egg is produced from siphoning"""
        self.log_event(
            'EGG_PRODUCED',
            f"🥚 Egg produced: {egg_type}",
            {
                'size': format_bytes(mb_to_bytes(size_mb)),
                'source': source,
                'timestamp': time.time()
            }
        )
    
    def log_egg_sent_to_server(self, egg_type: str, size_mb: float, server_response: str):
        """Log when an egg is sent to the server"""
        self.log_event(
            'EGG_SENT',
            f"🚀 Egg sent to server: {egg_type}",
            {
                'size': format_bytes(mb_to_bytes(size_mb)),
                'server_response': server_response,
                'timestamp': time.time()
            }
        )
    
    def log_egg_rotted(self, egg_type: str, size_mb: float, reason: str):
        """Log when an egg rots (not used instantly)"""
        self.log_event(
            'EGG_ROTTED',
            f"🗑️ Egg rotted: {egg_type}",
            {
                'size': format_bytes(mb_to_bytes(size_mb)),
                'reason': reason,
                'timestamp': time.time()
            }
        )
    
    def log_siphon_activity(self, activity_type: str, bandwidth_mb: float, siphon_percentage: float):
        """Log siphoning activity"""
        self.log_event(
            'SIPHON_ACTIVITY',
            f"🌊 Siphon {activity_type}",
            {
                'bandwidth': format_bytes(mb_to_bytes(bandwidth_mb)),
                'siphon_percentage': f"{siphon_percentage:.1f}%",
                'timestamp': time.time()
            }
        )
    
    def log_server_connection(self, status: str, details: str = ""):
        """Log server connection events"""
        self.log_event(
            'SERVER_CONNECTION',
            f"🔌 Server {status}",
            {
                'details': details,
                'timestamp': time.time()
            }
        )
    
    def get_session_stats(self) -> Dict:
        """Get current session statistics"""
        with self._session_lock:
            produced = self.total_eggs_produced
            sent = self.total_eggs_sent
            rotted = self.total_eggs_rotted
        return {
            'eggs_produced': produced,
            'eggs_sent': sent,
            'eggs_rotted': rotted,
            'success_rate': (sent / max(produced, 1)) * 100,
            'rot_rate': (rotted / max(produced, 1)) * 100
        }
    
    def get_recent_logs(self, max_lines: int = 100) -> List[str]:
        """Get recent log entries"""
        try:
            if not os.path.exists(self.log_file):
                return []
            
            with open(self.log_file, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            return lines[-max_lines:] if len(lines) > max_lines else lines
            
        except Exception as e:
            return [f"Error reading egging log: {e}"]
    
    def clear_session_stats(self):
        """Clear session statistics"""
        with self._session_lock:
            self.session_eggs.clear()
            self.total_eggs_produced = 0
            self.total_eggs_sent = 0
            self.total_eggs_rotted = 0


# Global egging logger instance
egging_logger = EggingLogger()