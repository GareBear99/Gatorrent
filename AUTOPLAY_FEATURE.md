# Autoplay Next File Feature

## Overview

Added an autoplay toggle feature to both the main video player and mini player that automatically plays the next file when the current file ends.

## Features Added

### 🔁 Autoplay Toggle (Main Player)
- **Location**: Main video player controls row
- **Text**: "🔁 Autoplay"  
- **Tooltip**: "Automatically play next file when current file ends"
- **Default State**: Enabled (checked)

### 🔁 Autoplay Toggle (Mini Player)
- **Location**: Mini player controls, next to the next button
- **Text**: "🔁" (compact version)
- **Tooltip**: "Autoplay next file"
- **Default State**: Synced with main player
- **Size**: Fixed 30x30 pixels for compact layout

## Functionality

### Bidirectional Synchronization
- Changes to the main player autoplay checkbox automatically sync to the mini player
- Changes to the mini player autoplay checkbox automatically sync to the main player
- Prevents recursive updates with proper disconnect/reconnect logic

### Intelligent Autoplay Detection
- **File End Detection**: Monitors VLC player position (≥99%) and state (ended)
- **Multiple Trigger Prevention**: Uses file-specific tracking to prevent duplicate autoplay triggers
- **State Reset**: Resets trigger when playback position moves back below 95%
- **Boundary Handling**: Stops at end of playlist instead of looping

### Autoplay Logic Flow
1. **Continuous Monitoring**: Checks every second during active playback
2. **End Detection**: Detects when file reaches 99% or VLC reports "ended" state
3. **Next File**: Automatically calls `next_file()` if more files available
4. **Playlist End**: Stops playback and resets UI when reaching last file
5. **Logging**: Provides detailed logs for debugging and monitoring

## Technical Implementation

### Key Methods Added

#### `on_autoplay_toggled(checked)`
- Handles main player autoplay toggle changes
- Syncs with mini player checkbox safely
- Logs state changes

#### `on_mini_autoplay_toggled(checked)`  
- Handles mini player autoplay toggle changes
- Syncs with main player checkbox safely
- Logs state changes

#### `check_for_autoplay()`
- Core autoplay detection and execution logic
- Prevents multiple triggers with file tracking
- Handles playlist boundaries gracefully
- Comprehensive error handling

### UI Integration
- **Main UI**: Added to controls layout between spacing and window controls
- **Mini Player**: Added to controls layout between next button and spacer
- **Update Loop**: Integrated into `update_ui()` method for continuous monitoring
- **Theme Support**: Full styling for dark, light, and grey themes

### State Management
- **Tracking Variable**: `self.last_autoplay_file` prevents multiple triggers
- **File Key Format**: `"{index}_{filepath}"` for unique identification
- **Position Reset**: Clears tracking when position drops below 95%

## User Experience

### Visual Feedback
- **Enabled State**: Checkbox appears checked with theme-appropriate colors
- **Hover Effects**: Interactive hover states for better UX
- **Consistent Design**: Matches application theme across all modes
- **Compact Layout**: Mini player version fits seamlessly in limited space

### Behavior
- **Default On**: Feature enabled by default for convenience
- **User Control**: Can be toggled on/off at any time during playback
- **Persistent State**: Setting preserved between mini/full player modes
- **Smart Boundaries**: Stops gracefully at playlist end instead of infinite loop

### Logging
- **State Changes**: Logs when autoplay is enabled/disabled
- **File Transitions**: Logs when files auto-advance with progress indicators
- **Error Handling**: Logs any issues with comprehensive error details
- **Debugging**: Detailed position and state information for troubleshooting

## Code Integration Points

### Initialization
```python
self.last_autoplay_file = None  # Track file for autoplay prevention
```

### Main Controls
```python
self.autoplay_chk = QtWidgets.QCheckBox("🔁 Autoplay")
self.autoplay_chk.toggled.connect(self.on_autoplay_toggled)
```

### Mini Player Controls  
```python
self.mini_autoplay_chk = QtWidgets.QCheckBox("🔁")
self.mini_autoplay_chk.toggled.connect(self.on_mini_autoplay_toggled)
```

### Update Integration
```python
def update_ui(self):
    # ... existing code ...
    if self.is_playing:
        self.check_for_autoplay()
```

## Benefits

1. **Enhanced User Experience**: Seamless playback of multiple files
2. **Flexible Control**: Can be toggled on/off as needed
3. **Smart Implementation**: Prevents issues with multiple triggers
4. **Visual Consistency**: Matches application theme and design
5. **Robust Error Handling**: Graceful handling of edge cases
6. **Mini Player Support**: Full functionality in compact mode
7. **Detailed Logging**: Easy troubleshooting and monitoring

This feature significantly improves the media player's usability by allowing uninterrupted playback of file sequences while maintaining user control and system stability.