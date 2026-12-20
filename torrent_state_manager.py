#!/usr/bin/env python3
"""
Torrent State Manager
Persists torrent states and auto-resumes on restart
"""

import json
import re
import os
import queue as _queue
import threading
import time
from typing import Dict, List, Optional
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime

from gatorrent_common import BoundedQueue, STATE_HOME

# R1: single-writer coalescing ring. All torrents.json writes go through one
# writer thread fed by a bounded queue (CAP 1024, refused-and-counted).
# In-memory state is mutated under a lock so readers never see a torn dict;
# the writer persists at most once per drain batch, via atomic tmp+rename.
_WRITE_QUEUE_CAP = 1024


@dataclass
class TorrentState:
    """Represents a torrent's persistent state"""
    id: str
    name: str
    magnet: str
    save_path: str
    status: str  # queued, downloading, paused, stopped, completed, failed
    progress: float
    downloaded_bytes: int
    total_bytes: int
    download_rate: float
    upload_rate: float
    peers: int
    seeding: bool
    added_time: float
    last_active_time: float
    completion_time: Optional[float]
    error_message: Optional[str]
    retry_count: int
    is_media: bool
    is_folder: bool
    platform: Optional[str]  # youtube, soundcloud, etc.
    resume_data: Optional[Dict]  # libtorrent resume data


class TorrentStateManager:
    """
    Manages persistent torrent state across restarts
    """
    
    def __init__(self, state_dir: str = "torrent_states"):
        # Single state home: a relative state_dir resolves under
        # ~/.eerie_torrenter/ instead of forking state by launch directory.
        # An absolute path is used as given (callers/tests may pin one).
        _given = Path(state_dir)
        self.state_dir = _given if _given.is_absolute() else STATE_HOME / _given
        self.state_dir.mkdir(parents=True, exist_ok=True)

        self.state_file = self.state_dir / "torrents.json"
        self.resume_data_dir = self.state_dir / "resume_data"
        self.resume_data_dir.mkdir(exist_ok=True)

        self.states: Dict[str, TorrentState] = {}
        self._lock = threading.Lock()
        self._write_queue = BoundedQueue(_WRITE_QUEUE_CAP, "torrent_state_writes")
        self._writer_stop = threading.Event()
        self._writer_thread = threading.Thread(
            target=self._writer_loop, name="torrent-state-writer", daemon=True
        )
        self.load_states()
        self._writer_thread.start()

        print(f"🔄 Torrent State Manager initialized")
        print(f"   📁 State directory: {self.state_dir.absolute()}")
        print(f"   📊 Loaded {len(self.states)} saved states")
    
    def load_states(self):
        """Load torrent states from disk (corrupt file -> quarantine + fresh start)"""
        try:
            if self.state_file.exists():
                with open(self.state_file, 'r') as f:
                    states_data = json.load(f)

                if not isinstance(states_data, list):
                    raise ValueError("torrents.json is not a list")

                for state_data in states_data:
                    state = TorrentState(**state_data)
                    self.states[state.id] = state

                print(f"✅ Loaded {len(self.states)} torrent states")

                # Log states by status
                status_counts = {}
                for state in self.states.values():
                    status_counts[state.status] = status_counts.get(state.status, 0) + 1

                for status, count in status_counts.items():
                    print(f"   {status}: {count}")
            else:
                print(f"📝 No existing state file, starting fresh")

        except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
            # Torn/corrupt write: quarantine the bad file so the next save
            # starts clean, and keep running on defaults instead of dying.
            bad = self.state_file.with_name(
                f"torrents.json.corrupt-{int(time.time())}"
            )
            try:
                os.replace(self.state_file, bad)
                print(f"⚠️ Corrupt state file moved aside: {bad} ({e})")
            except OSError:
                print(f"⚠️ Corrupt state file could not be moved aside ({e})")
            print("📝 Starting with empty torrent states")
            self.states = {}
        except Exception as e:
            print(f"❌ Error loading torrent states: {e}")
            self.states = {}

    def _persist_states(self):
        """Write all states to disk atomically (writer thread only).

        Writes to a temp file in the same directory, fsyncs, then renames
        over torrents.json -- a kill mid-write leaves either the old or the
        new complete file, never a torn one.
        """
        with self._lock:
            states_list = [asdict(state) for state in self.states.values()]
        tmp_file = self.state_file.with_name(self.state_file.name + ".tmp")
        try:
            with open(tmp_file, 'w') as f:
                json.dump(states_list, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_file, self.state_file)
            return True
        except Exception as e:
            print(f"❌ Error saving torrent states: {e}")
            try:
                tmp_file.unlink(missing_ok=True)
            except OSError:
                pass
            return False

    def _writer_loop(self):
        """Single-writer thread: coalesce queued deltas, persist once per batch."""
        dirty = False
        pending_flushes = []
        while not self._writer_stop.is_set():
            try:
                item = self._write_queue.get(timeout=0.5)
            except _queue.Empty:
                item = None
            if item is not None:
                kind, payload = item
                if kind == "dirty":
                    dirty = True
                elif kind == "flush":
                    pending_flushes.append(payload)
                elif kind == "stop":
                    break
                # Drain the rest of the burst so one persist covers it all.
                while True:
                    try:
                        extra = self._write_queue.get_nowait()
                    except _queue.Empty:
                        break
                    if extra[0] == "dirty":
                        dirty = True
                    elif extra[0] == "flush":
                        pending_flushes.append(extra[1])
                    elif extra[0] == "stop":
                        self._writer_stop.set()
                        break
            if dirty:
                self._persist_states()
                dirty = False
            for event in pending_flushes:
                event.set()
            pending_flushes = []
        # Final persist on shutdown so no queued delta is lost.
        if dirty:
            self._persist_states()
        for event in pending_flushes:
            event.set()

    def shutdown(self):
        """Stop the writer thread (flushes pending deltas first)."""
        self._writer_stop.set()
        self._write_queue.put_nowait(("stop", None))
        self._writer_thread.join(timeout=5)

    def save_states(self):
        """Request a durable flush of all states; waits briefly for the writer.

        Public API unchanged (returns True/False). The write itself happens
        on the single writer thread, atomically.
        """
        done = threading.Event()
        if not self._write_queue.put_nowait(("flush", done)):
            print("❌ State write queue full; flush refused")
            return False
        return done.wait(timeout=5.0)
    
    def _mark_dirty(self, torrent_id: str):
        """Enqueue a state delta for the writer thread (refused-and-counted)."""
        if not self._write_queue.put_nowait(("dirty", torrent_id)):
            print(f"⚠️ State write queue full; delta for {torrent_id} refused "
                  f"(refused_total={self._write_queue.stats()['refused_total']})")

    def add_or_update_torrent(self, torrent_id: str, **kwargs):
        """Add or update a torrent's state"""
        try:
            with self._lock:
                if torrent_id in self.states:
                    # Update existing state
                    state = self.states[torrent_id]
                    for key, value in kwargs.items():
                        if hasattr(state, key):
                            setattr(state, key, value)
                    state.last_active_time = time.time()
                else:
                    # Create new state
                    state_data = {
                        'id': torrent_id,
                        'name': kwargs.get('name', 'Unknown'),
                        'magnet': kwargs.get('magnet', ''),
                        'save_path': kwargs.get('save_path', ''),
                        'status': kwargs.get('status', 'queued'),
                        'progress': kwargs.get('progress', 0.0),
                        'downloaded_bytes': kwargs.get('downloaded_bytes', 0),
                        'total_bytes': kwargs.get('total_bytes', 0),
                        'download_rate': kwargs.get('download_rate', 0.0),
                        'upload_rate': kwargs.get('upload_rate', 0.0),
                        'peers': kwargs.get('peers', 0),
                        'seeding': kwargs.get('seeding', False),
                        'added_time': time.time(),
                        'last_active_time': time.time(),
                        'completion_time': kwargs.get('completion_time', None),
                        'error_message': kwargs.get('error_message', None),
                        'retry_count': kwargs.get('retry_count', 0),
                        'is_media': kwargs.get('is_media', False),
                        'is_folder': kwargs.get('is_folder', False),
                        'platform': kwargs.get('platform', None),
                        'resume_data': kwargs.get('resume_data', None)
                    }
                    state = TorrentState(**state_data)
                    self.states[torrent_id] = state

            # Persist via the single writer thread (coalesced, atomic).
            self._mark_dirty(torrent_id)
            return True

        except Exception as e:
            print(f"❌ Error updating torrent {torrent_id}: {e}")
            return False
    
    def get_torrent_state(self, torrent_id: str) -> Optional[TorrentState]:
        """Get a torrent's state"""
        with self._lock:
            return self.states.get(torrent_id)

    def remove_torrent(self, torrent_id: str) -> bool:
        """Remove a torrent from persistent state"""
        try:
            with self._lock:
                if torrent_id in self.states:
                    del self.states[torrent_id]
                else:
                    return False
            self._mark_dirty(torrent_id)
            print(f"🗑️ Removed torrent state: {torrent_id}")
            return True
        except Exception as e:
            print(f"❌ Error removing torrent {torrent_id}: {e}")
            return False
    
    def get_resumable_torrents(self) -> List[TorrentState]:
        """Get list of torrents that can be resumed (excludes trashed items)"""
        with self._lock:
            states = list(self.states.values())

        resumable = []
        for state in states:
            # Skip trashed torrents - they should not auto-resume
            if state.status == 'trashed':
                continue

            # Resume if: downloading, paused, stopped, or failed (with retries left)
            if state.status in ['downloading', 'paused', 'stopped']:
                resumable.append(state)
            elif state.status == 'failed' and state.retry_count < 3:
                # Auto-retry failed torrents up to 3 times
                resumable.append(state)

        # Sort by last_active_time (most recent first)
        resumable.sort(key=lambda x: x.last_active_time, reverse=True)

        return resumable
    
    def mark_as_completed(self, torrent_id: str):
        """Mark a torrent as completed"""
        self.add_or_update_torrent(
            torrent_id,
            status='completed',
            progress=100.0,
            completion_time=time.time()
        )
    
    def mark_as_failed(self, torrent_id: str, error_message: str):
        """Mark a torrent as failed"""
        state = self.get_torrent_state(torrent_id)
        retry_count = (state.retry_count + 1) if state else 1
        
        self.add_or_update_torrent(
            torrent_id,
            status='failed',
            error_message=error_message,
            retry_count=retry_count
        )
    
    def mark_as_paused(self, torrent_id: str):
        """Mark a torrent as paused"""
        self.add_or_update_torrent(torrent_id, status='paused')
    
    def mark_as_stopped(self, torrent_id: str):
        """Mark a torrent as stopped"""
        self.add_or_update_torrent(torrent_id, status='stopped')
    
    def update_progress(self, torrent_id: str, progress: float, 
                       downloaded_bytes: int, total_bytes: int,
                       download_rate: float, upload_rate: float, peers: int):
        """Update torrent progress"""
        self.add_or_update_torrent(
            torrent_id,
            status='downloading',
            progress=progress,
            downloaded_bytes=downloaded_bytes,
            total_bytes=total_bytes,
            download_rate=download_rate,
            upload_rate=upload_rate,
            peers=peers
        )
    
    def _resume_file(self, torrent_id: str) -> Path:
        """Resume path for a torrent id, refusing path traversal."""
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",
                            str(torrent_id)) or ".." in str(torrent_id):
            raise ValueError("unsafe torrent id for resume data")
        return self.resume_data_dir / f"{torrent_id}.resume"

    def save_resume_data(self, torrent_id: str, resume_data: bytes):
        """Save libtorrent resume data for fast resume (atomic tmp+rename)"""
        try:
            resume_file = self._resume_file(torrent_id)
            tmp_file = self.resume_data_dir / f"{torrent_id}.resume.tmp"
            with open(tmp_file, 'wb') as f:
                f.write(resume_data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_file, resume_file)

            print(f"💾 Saved resume data for: {torrent_id}")
            return True
        except Exception as e:
            print(f"❌ Error saving resume data for {torrent_id}: {e}")
            return False
    
    def load_resume_data(self, torrent_id: str) -> Optional[bytes]:
        """Load libtorrent resume data"""
        try:
            resume_file = self._resume_file(torrent_id)
            if resume_file.exists():
                with open(resume_file, 'rb') as f:
                    return f.read()
            return None
        except Exception as e:
            print(f"❌ Error loading resume data for {torrent_id}: {e}")
            return None
    
    def cleanup_old_states(self, max_age_days: int = 30):
        """Clean up old completed/failed torrent states"""
        try:
            current_time = time.time()
            max_age_seconds = max_age_days * 24 * 60 * 60
            
            to_remove = []
            with self._lock:
                states = list(self.states.items())
            for torrent_id, state in states:
                # Remove old completed/failed torrents
                if state.status in ['completed', 'failed']:
                    age = current_time - state.last_active_time
                    if age > max_age_seconds:
                        to_remove.append(torrent_id)
            
            for torrent_id in to_remove:
                self.remove_torrent(torrent_id)
                # Also remove resume data
                try:
                    resume_file = self._resume_file(torrent_id)
                except ValueError:
                    continue
                if resume_file.exists():
                    resume_file.unlink()
            
            if to_remove:
                print(f"🧹 Cleaned up {len(to_remove)} old torrent states")
            
            return len(to_remove)
            
        except Exception as e:
            print(f"❌ Error cleaning up old states: {e}")
            return 0
    
    def get_statistics(self) -> Dict:
        """Get statistics about torrent states"""
        with self._lock:
            states = list(self.states.values())
        stats = {
            'total': len(states),
            'by_status': {},
            'resumable': 0,
            'completed': 0,
            'failed': 0,
            'media_downloads': 0,
            'torrent_downloads': 0
        }

        for state in states:
            # Count by status
            status = state.status
            stats['by_status'][status] = stats['by_status'].get(status, 0) + 1
            
            # Count specific categories
            if status in ['downloading', 'paused', 'stopped']:
                stats['resumable'] += 1
            elif status == 'completed':
                stats['completed'] += 1
            elif status == 'failed':
                stats['failed'] += 1
            
            # Count by type
            if state.is_media:
                stats['media_downloads'] += 1
            else:
                stats['torrent_downloads'] += 1
        
        return stats
    
    def export_states_report(self) -> str:
        """Generate a human-readable report of all states"""
        lines = []
        lines.append("=" * 80)
        lines.append("TORRENT STATE REPORT")
        lines.append("=" * 80)
        lines.append("")
        
        stats = self.get_statistics()
        lines.append(f"Total Torrents: {stats['total']}")
        lines.append(f"Resumable: {stats['resumable']}")
        lines.append(f"Completed: {stats['completed']}")
        lines.append(f"Failed: {stats['failed']}")
        lines.append("")
        
        lines.append("By Status:")
        for status, count in stats['by_status'].items():
            lines.append(f"  {status}: {count}")
        lines.append("")
        
        lines.append("By Type:")
        lines.append(f"  Media Downloads: {stats['media_downloads']}")
        lines.append(f"  Torrent Downloads: {stats['torrent_downloads']}")
        lines.append("")
        
        lines.append("=" * 80)
        lines.append("TORRENT DETAILS")
        lines.append("=" * 80)
        lines.append("")
        
        with self._lock:
            states = sorted(self.states.values(), key=lambda x: x.last_active_time, reverse=True)
        for state in states:
            lines.append(f"Name: {state.name}")
            lines.append(f"  Status: {state.status}")
            lines.append(f"  Progress: {state.progress:.1f}%")
            lines.append(f"  Type: {'Media' if state.is_media else 'Torrent'}")
            if state.platform:
                lines.append(f"  Platform: {state.platform}")
            lines.append(f"  Added: {datetime.fromtimestamp(state.added_time).strftime('%Y-%m-%d %H:%M:%S')}")
            lines.append(f"  Last Active: {datetime.fromtimestamp(state.last_active_time).strftime('%Y-%m-%d %H:%M:%S')}")
            if state.error_message:
                lines.append(f"  Error: {state.error_message}")
            if state.retry_count > 0:
                lines.append(f"  Retries: {state.retry_count}")
            lines.append("")
        
        return "\n".join(lines)


def test_state_manager():
    """Test the state manager"""
    print("🧪 Testing Torrent State Manager")
    print("=" * 60)
    
    # Create manager
    manager = TorrentStateManager("test_torrent_states")
    
    # Add some test torrents
    print("\n📝 Adding test torrents...")
    manager.add_or_update_torrent(
        "test_torrent_1",
        name="Test Movie 1080p",
        magnet="magnet:?xt=urn:btih:test1",
        save_path="/downloads",
        status="downloading",
        progress=45.5,
        downloaded_bytes=1024*1024*500,
        total_bytes=1024*1024*1100
    )
    
    manager.add_or_update_torrent(
        "test_media_1",
        name="YouTube Video",
        magnet="https://youtube.com/watch?v=test",
        save_path="/downloads/youtube",
        status="paused",
        progress=75.0,
        is_media=True,
        platform="youtube"
    )
    
    manager.add_or_update_torrent(
        "test_torrent_2",
        name="Test Album FLAC",
        magnet="magnet:?xt=urn:btih:test2",
        save_path="/downloads",
        status="completed",
        progress=100.0,
        completion_time=time.time()
    )
    
    # Get statistics
    print("\n📊 Statistics:")
    stats = manager.get_statistics()
    for key, value in stats.items():
        print(f"  {key}: {value}")
    
    # Get resumable torrents
    print("\n🔄 Resumable torrents:")
    resumable = manager.get_resumable_torrents()
    for state in resumable:
        print(f"  {state.name} ({state.status}, {state.progress:.1f}%)")
    
    # Generate report
    print("\n📄 Full Report:")
    print(manager.export_states_report())


if __name__ == "__main__":
    test_state_manager()
