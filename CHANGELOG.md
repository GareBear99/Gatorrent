# Gatorrent Changelog

## 1.0.1 Alpha — released 2026-12-27 (macOS Intel)

- Released as [`Gatorrent-V1.0.1-Alpha-macOS-Intel.dmg`](https://github.com/GareBear99/Gatorrent/releases/download/v1.0.1-alpha/Gatorrent-V1.0.1-Alpha-macOS-Intel.dmg)
  (214,356,152 bytes, SHA-256 `e9e76c411732d2cdc33da346e6cb2243577b9036acdf836dcc138cb54558bac9`),
  Intel Macs only; stable local signing, not Apple-notarized yet.
  Release page: https://github.com/GareBear99/Gatorrent/releases/tag/v1.0.1-alpha
- Fixed right-click **Add Magnet Link** and `.torrent` link adds: the
  missing magnet handler is implemented, torrent-engine failures are
  reported before a broken queue item is created, and packaging now
  refuses to build or ship a bundle without libtorrent inside the app.
  Gary confirmed the Pirate Bay right-click magnet flow worked.
- Includes the download-area responsiveness/scroll fixes, NAT/UPnP,
  torrent fast-resume and partial pool-fetch resume, media download
  fixes, pool presence refresh and anti-self-serving serving credit.
- Owner rule preserved: Gary does not run Gatorrent as owner; no owner
  heartbeat, port or reporting path. Self-serving earns exactly zero.
- Honest limits: no Windows or Apple Silicon build yet; Linux runs
  from source. Two-network pool serving and real-router NAT behaviour
  are not yet proven end to end, and macOS may ask for local-network
  or Downloads-folder permission on first launch.

## 1.0.0 Alpha — released 2026-12-20 (macOS Intel)

- Released as [`Gatorrent-V1.0.0-Alpha-macOS-Intel.dmg`](https://github.com/GareBear99/Gatorrent/releases/download/v1.0.0-alpha/Gatorrent-V1.0.0-Alpha-macOS-Intel.dmg)
  (214,412,510 bytes, SHA-256 `f8a142407f25452d4173c904c704cc3d2d6ad9d6375a6fb1d979c706883ddd96`),
  the exact artefact Gary approved. Intel Macs only; not Apple-notarized
  yet. No Windows or Apple Silicon build; Linux runs from source.
  Release page: https://github.com/GareBear99/Gatorrent/releases/tag/v1.0.0-alpha

- Website finished 2026-12-25: download link, honest release/pool/crypto
  status, support/privacy/terms, and ecosystem links on the landing page.
- Pooled server with verified-receipt siphon: fixed 2% of verified
  bandwidth under a 5 Mbps per-client cap (the cap, not the take),
  egging credit in-platform (Pi model; crypto deployment deferred,
  supplies DINO 2,100,000 / CROC 21,000,000 / GAT 10,500,000).
- Owner/root trust with root-signed monotonic epoch and forced reset;
  Gary does not run a client in the pool as owner (no owner heartbeat,
  port, or reporting path).
- Ad portal: one ad window, house fallback always, desktop remote
  ad-config refresh with last-good cache. The public page shows house
  ads only; Google advertising is switched off there.
- Browser home/dashboard direct pool detection, tutorial, updater
  (never auto-installs), notifications, downloads scrolling fixes.
- Completeness pass 2026-12-12: removed fictional balances, invented
  download sizes, mock nodes/simulated node bonuses, and invented
  token prices/market caps; added setup.py, run.bat, .gitignore;
  requirements now include PyQtWebEngine.

## Latest Updates - Playlist Enhancement & Media Player Improvements

### ✨ Major Features Added

#### 🎵 Enhanced Playlist Support
- **Fast Playlist Detection**: Automatic detection of playlist URLs using pattern matching (`playlist`, `list=` parameters)
- **Optimized Extraction**: Implemented `--flat-playlist` method for 10x faster playlist metadata extraction
- **Sequential Downloads**: All playlist items download to the same folder with proper numbering (001, 002, etc.)
- **Playlist Info Files**: Auto-generated detailed text files with:
  - Complete track listings with titles, durations, uploaders
  - File size estimates and format information
  - View counts, upload dates, and metadata
  - Download instructions and folder organization details

#### 🚀 Performance Improvements
- **Timeout Optimization**: Reduced playlist extraction timeouts from 60s to 45s with fallback mechanisms
- **Two-Phase Download System**: 
  - Phase 1: Fast metadata extraction and playlist file generation
  - Phase 2: Sequential individual downloads with progress tracking
- **Error Recovery**: Graceful handling of unavailable/private videos in playlists

#### 📁 Folder Organization
- **Smart Naming**: Playlists create folders named after playlist titles (e.g., "Systematical Depreciation")
- **Single Directory Downloads**: All playlist items save to the same folder for sequential playback
- **Numbered Files**: Sequential numbering ensures proper playback order

#### 🔧 Technical Enhancements
- **MediaWorker Updates**: Complete rewrite of playlist handling in MediaWorker class
- **URL Processing**: Enhanced URL detection and platform identification
- **Progress Reporting**: Accurate progress updates during extraction and download phases
- **Logging**: Comprehensive logging of all playlist operations

### 🎮 Media Player Enhancements
- **Pause/Play Toggle Button**: Fully functional play/pause toggle button with proper state management
- **Minimize Button**: Added minimize button for video player (video mode only)
- **Dynamic Fullscreen/Enlarge Button**: 
  - Shows "Fullscreen" when player is in normal window state
  - Shows "Enlarge" when player is minimized (increases window size by 20%)
  - Maintains fullscreen functionality for regular use
- **Enhanced Keyboard Controls**: 
  - Space bar: Play/pause functionality
  - F11: Toggle fullscreen (video mode)
  - Escape: Exit fullscreen when in fullscreen mode
  - M: Minimize window (video mode)
  - +/=: Enlarge window (video mode)
- **Smart Window Management**: 
  - Automatic button text/tooltip updates based on window state
  - Proper window positioning when enlarging (stays centered on screen)
  - Screen boundary detection to prevent windows going off-screen
- **Visual Feedback**: Button text changes between "▶ Play" and "⏸ Pause" based on playback state
- **Audio Mode Support**: Proper pause state indication in audio-only mode (no window controls)
- **Better Control Layout**: Improved button spacing with Previous, Play/Pause, Stop, Next, Minimize, Fullscreen/Enlarge, and Volume controls

### 🔊 Sound Notification System
- **Platform-Specific Sounds**: Unique notification sounds for different download sources:
  - YouTube: 🎥 Video notification sounds
  - SoundCloud: 🎵 Audio notification sounds  
  - Spotify: 🎶 Music notification sounds
  - Instagram: 📷 Media notification sounds
  - TikTok: 🎬 Short-form video sounds
  - Facebook: 📘 Social media sounds
- **Event-Based Notifications**: Different sounds for:
  - Download Added events
  - Download Completed events
  - Playlist Added events
- **WAV Audio Generation**: Programmatically generated notification sounds saved to `Art/sounds/`
- **Settings Integration**: Toggle to enable/disable sound notifications

### 📋 User Preferences Integration
**Rule-based preferences now supported:**
- MP3 fallback when MP4 unavailable
- WAV conversion toggle with settings persistence
- Playlist folder organization preferences
- Audio file resize for mp3/wav, video player for mp4
- Directory isolation (playlist files stay in specific folders)

### 🐛 Bug Fixes & Stability
- **Timeout Handling**: Fixed yt-dlp timeout issues during playlist extraction
- **Directory Creation**: Ensured download directories are created before any operations
- **Error Messages**: Improved error handling and user feedback
- **Memory Management**: Better handling of large playlist processing

### 🔧 Code Structure Improvements
- **Modular Design**: Separated playlist and single-item handling logic
- **Async Operations**: Non-blocking UI during playlist processing
- **Resource Management**: Proper cleanup of subprocess operations
- **Platform Compatibility**: Enhanced cross-platform support for sound playback

### 📊 Playlist Statistics
- **Real-time Counts**: Display of available vs total playlist items
- **Progress Tracking**: Individual item progress within overall playlist progress
- **Success Reporting**: Detailed completion statistics (e.g., "22/27 items successful")

### 🎯 User Experience
- **Confirmation Dialogs**: Clear playlist download confirmations with item counts
- **Progress Visibility**: Visual progress bars showing extraction vs download phases
- **Error Recovery**: Graceful continuation when individual playlist items fail
- **Format Selection**: Consistent format application across all playlist items

---

## Technical Implementation Details

### New Methods Added:
- `is_playlist_url()` - Fast URL pattern detection
- `get_playlist_info_fast()` - Optimized playlist extraction
- `get_single_media_info()` - Dedicated single-item processing
- `extract_playlist_info()` - Updated MediaWorker playlist handling
- `create_numbered_playlist_file()` - Enhanced playlist file generation

### Files Modified:
- `Main.py` - Core application logic updates
- MediaWorker class - Complete playlist handling rewrite
- URL processing system - Enhanced detection algorithms
- Notification system - Sound integration
- Settings dialogs - WAV conversion toggles

### Dependencies:
- All existing dependencies maintained
- No new external dependencies required
- Enhanced yt-dlp usage with `--flat-playlist` flag

---

## Testing Verified:
✅ YouTube playlist with 27 items successfully processed  
✅ Individual video downloads working correctly  
✅ Folder creation and organization functional  
✅ Playlist info files generated with complete metadata  
✅ Sequential downloading with proper progress tracking  
✅ Sound notifications working across platforms  
✅ Settings persistence and WAV conversion  
✅ Error handling for unavailable playlist items  

---

*Historical entries below; last updated 2026-12-12.*