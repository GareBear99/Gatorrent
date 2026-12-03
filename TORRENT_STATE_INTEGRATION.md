# Torrent State Persistence & Auto-Resume System

## Overview

The Torrent State Manager provides persistent state tracking for all downloads (torrents and media) across application restarts. It automatically resumes paused/stopped/failed downloads when the application starts.

## Features

### ✅ State Persistence
- **Saves torrent states** to disk after every update
- **Tracks progress, speed, peers**, and all relevant metrics
- **Stores resume data** for fast torrent resume (libtorrent)
- **Survives crashes** - state is saved continuously

### ✅ Auto-Resume on Startup
- **Automatically resumes** downloading, paused, and stopped torrents
- **Retries failed downloads** up to 3 times automatically
- **Prioritizes recent downloads** (most recently active first)
- **Works for both torrents and media** (YouTube, SoundCloud, etc.)

### ✅ State Management
- **Cleanup old states** - removes completed/failed torrents older than 30 days
- **Statistics and reporting** - get insights into download states
- **Error tracking** - remembers why downloads failed
- **Retry counter** - tracks how many times a download was retried

## Integration with Main.py

### 1. Initialize State Manager (in `__init__`)

```python
# In Gatorrent class __init__ method
from torrent_state_manager import TorrentStateManager

# Initialize state manager
self.state_manager = TorrentStateManager(
    state_dir=os.path.join(APP_DIR, "torrent_states")
)

# Auto-resume downloads on startup
QtCore.QTimer.singleShot(2000, self.auto_resume_downloads)  # After 2 seconds
```

### 2. Save State When Download Starts

```python
# In download_selected_or_first or add_torrent methods
torrent_id = f"torrent_{id(item)}_{int(time.time())}"

self.state_manager.add_or_update_torrent(
    torrent_id,
    name=torrent_name,
    magnet=magnet_link,
    save_path=save_path,
    status='downloading',
    is_media=is_media_download,
    platform=platform  # 'youtube', 'soundcloud', etc.
)

# Store torrent_id with the TorrentItem for later updates
item.torrent_id = torrent_id
```

### 3. Update State During Download

```python
# In TorrentWorker.run() progress update loop
if hasattr(self, 'torrent_id') and hasattr(self, 'state_manager'):
    self.state_manager.update_progress(
        self.torrent_id,
        progress=s.progress * 100.0,
        downloaded_bytes=s.total_wanted_done,
        total_bytes=s.total_wanted,
        download_rate=s.download_rate / 1024,  # KB/s
        upload_rate=s.upload_rate / 1024,  # KB/s
        peers=s.num_peers
    )
```

### 4. Mark Completion/Failure

```python
# When download completes
self.state_manager.mark_as_completed(torrent_id)

# When download fails
self.state_manager.mark_as_failed(torrent_id, error_message)

# When user pauses
self.state_manager.mark_as_paused(torrent_id)

# When user stops
self.state_manager.mark_as_stopped(torrent_id)
```

### 5. Auto-Resume Implementation

```python
def auto_resume_downloads(self):
    """Auto-resume downloads on startup"""
    try:
        log_event("[AUTO_RESUME] Checking for resumable downloads...")
        
        resumable = self.state_manager.get_resumable_torrents()
        
        if not resumable:
            log_event("[AUTO_RESUME] No downloads to resume")
            return
        
        log_event(f"[AUTO_RESUME] Found {len(resumable)} resumable downloads")
        
        # Resume each torrent
        for state in resumable:
            try:
                log_event(f"[AUTO_RESUME] Resuming: {state.name} ({state.progress:.1f}%)")
                
                # Create download dict for resume
                download = {
                    'name': state.name,
                    'magnet': state.magnet,
                    'path': state.save_path,
                    'is_media': state.is_media,
                    'is_folder': state.is_folder,
                    'platform': state.platform
                }
                
                # Add to queue using existing add_torrent logic
                if state.is_media:
                    self._resume_media_download(download, state)
                else:
                    self._resume_torrent_download(download, state)
                    
            except Exception as e:
                log_event(f"[AUTO_RESUME] Failed to resume {state.name}: {e}")
                self.state_manager.mark_as_failed(state.id, str(e))
        
        log_event(f"[AUTO_RESUME] Completed - resumed {len(resumable)} downloads")
        
    except Exception as e:
        log_event(f"[ERROR] Auto-resume failed: {e}")

def _resume_torrent_download(self, download, state):
    """Resume a torrent download"""
    # Check if resume data exists
    resume_data = self.state_manager.load_resume_data(state.id)
    
    # Create TorrentItem with resume capability
    item = self.add_torrent(
        download['magnet'],
        download['path'],
        download['name'],
        resume_data=resume_data
    )
    
    # Store state ID for tracking
    if item:
        item.torrent_id = state.id

def _resume_media_download(self, download, state):
    """Resume a media download (YouTube, etc.)"""
    # Add media download using existing logic
    item = self.add_media_url(
        download['magnet'],  # URL
        download['platform'],
        download['name']
    )
    
    # Store state ID for tracking
    if item:
        item.torrent_id = state.id
```

### 6. Libtorrent Fast Resume Support

```python
# In TorrentWorker.__init__, add resume_data parameter
def __init__(self, magnet, save_path, seeding=True, speed_manager=None, resume_data=None):
    # ... existing code ...
    
    if resume_data:
        # Use resume data for fast resume
        try:
            self.atp.resume_data = resume_data
            log_event(f"[RESUME] Using saved resume data for fast resume")
        except Exception as e:
            log_event(f"[RESUME] Failed to apply resume data: {e}")

# In TorrentWorker.run(), save resume data periodically
if int(time.time()) % 30 == 0:  # Every 30 seconds
    try:
        if self.handle.need_save_resume_data():
            self.handle.save_resume_data()
            # This will trigger save_resume_data_alert
    except Exception as e:
        log_event(f"[RESUME] Error requesting resume data: {e}")

# Handle the alert
def handle_alerts(self):
    alerts = self.session.pop_alerts()
    for alert in alerts:
        if isinstance(alert, lt.save_resume_data_alert):
            # Save resume data via state manager
            if hasattr(self, 'torrent_id') and hasattr(self, 'state_manager'):
                resume_data = lt.write_resume_data(alert.params)
                self.state_manager.save_resume_data(self.torrent_id, resume_data)
```

## Usage Examples

### Check Resume Status
```python
# Get statistics
stats = self.state_manager.get_statistics()
print(f"Resumable downloads: {stats['resumable']}")
print(f"Failed downloads: {stats['failed']}")

# Get resumable torrents
resumable = self.state_manager.get_resumable_torrents()
for state in resumable:
    print(f"{state.name}: {state.status} ({state.progress:.1f}%)")
```

### Manual Resume
```python
# Resume a specific torrent by ID
state = self.state_manager.get_torrent_state(torrent_id)
if state and state.status in ['paused', 'stopped']:
    # Resume the download
    self._resume_torrent_download({'name': state.name, 'magnet': state.magnet, ...}, state)
```

### Cleanup Old States
```python
# Clean up states older than 30 days
removed = self.state_manager.cleanup_old_states(max_age_days=30)
print(f"Cleaned up {removed} old states")
```

### Generate Report
```python
# Generate human-readable report
report = self.state_manager.export_states_report()
print(report)

# Or save to file
with open('torrent_state_report.txt', 'w') as f:
    f.write(report)
```

## File Structure

```
torrent_states/
├── torrents.json              # Main state file (all torrent metadata)
└── resume_data/               # Libtorrent resume data files
    ├── torrent_123.resume
    ├── torrent_456.resume
    └── ...
```

## State Lifecycle

1. **Download Started** → Status: `downloading`
2. **User Pauses** → Status: `paused`
3. **User Stops** → Status: `stopped`
4. **Download Fails** → Status: `failed` (retry_count++)
5. **Download Completes** → Status: `completed`

### Auto-Resume Logic
- `downloading` → Resume immediately
- `paused` → Resume immediately  
- `stopped` → Resume immediately
- `failed` → Retry if retry_count < 3

## Benefits

### For Users
- ✅ **Never lose progress** - downloads resume exactly where they left off
- ✅ **Automatic retry** - failed downloads retry automatically
- ✅ **Fast startup** - libtorrent fast resume makes restarts quick
- ✅ **Works after crashes** - state is saved continuously

### For Developers
- ✅ **Clean separation** - state management is isolated in one module
- ✅ **Easy integration** - simple API with clear methods
- ✅ **Debugging friendly** - can inspect states with export_states_report()
- ✅ **Testable** - state manager can be tested independently

## Testing

Run the test to verify the state manager:
```bash
python torrent_state_manager.py
```

This will:
1. Create test torrent states
2. Save them to disk
3. Load them back
4. Show statistics and reports

## Implementation Checklist

- [ ] Import TorrentStateManager in Main.py
- [ ] Initialize state_manager in Gatorrent.__init__
- [ ] Add torrent_id to TorrentItem class
- [ ] Update TorrentWorker to accept resume_data parameter
- [ ] Call state_manager methods in:
  - [ ] add_torrent / add_media_url (on start)
  - [ ] TorrentWorker.run (progress updates)
  - [ ] on_finished (completion)
  - [ ] on_error (failures)
  - [ ] pause() (pausing)
  - [ ] resume() (resuming)
- [ ] Implement auto_resume_downloads method
- [ ] Add auto-resume call in __init__ (with QTimer.singleShot)
- [ ] Add cleanup call on app exit
- [ ] Test with actual torrents

## Future Enhancements

- **Priority queue** - resume high-priority downloads first
- **Bandwidth scheduling** - resume downloads at specific times
- **Notification system** - notify user when auto-resume completes
- **Export/import states** - backup and restore download states
- **Cloud sync** - sync states across devices
