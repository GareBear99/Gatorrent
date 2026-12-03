# Competitive Egging System - Overview

> Note (2026-12-02): the competitive egging system is quarantined in `archive/` (with the one real test that tested it) — this doc is a historical overview, not a description of the shipped tree.

## 🎯 System Purpose
The competitive egging system rewards CROC tokens to the supplier of the last cracked egg for each video/media file downloaded in playlists. This creates a competitive, bandwidth-powered ecosystem where users' siphoned bandwidth fuels their egg processing power.

## 🚀 Key Features

### 1. **Last Egg Wins** 
- Multiple clients compete by supplying eggs during downloads
- The client whose egg cracks **last** before download completion wins CROC rewards
- Rewards are specific to each individual media file

### 2. **Bandwidth-Powered Competition**
- Egg processing power is directly tied to siphoned bandwidth (kbps)
- Higher bandwidth = faster processing + higher crack probability
- Server amplification boosts bandwidth power (up to 3x multiplier)

### 3. **Media-Specific Rewards**
- **1 CROC** per media file completed (video or audio)
- **+0.5 CROC bonus** for large files (>1GB) 
- Automatic detection of video/audio files in playlists

### 4. **Complete Integration**
- Integrates with existing DINO-CROC economics engine
- Tracks bandwidth siphoning and applies server amplification
- Records all transactions and maintains client statistics

## 📁 System Components

### Core Files
```
competitive_egging_system.py          # Core egg competition engine
playlist_media_egging_rewards.py      # Media playlist reward system  
integrated_egging_economics.py        # Integration with DINO-CROC economics
demo_playlist_media_rewards.py        # Working demonstration
```

### Supporting Systems
```
dino_croc_economics.py                # Token economics and balances
enhanced_siphon_tracking.py           # Bandwidth siphoning tracking
bandwidth_contribution.py             # Bandwidth contribution stats
```

## 🎮 How It Works

### 1. Playlist Creation
```python
media_egging = PlaylistMediaEggingRewards()
playlist = media_egging.create_playlist_from_directory("/path/to/media", "My Playlist")
```

### 2. Starting Competition
```python
# Client joins with their siphon power
download_id = media_egging.start_next_media_file_download(
    playlist_name="My Playlist",
    client_id="alice", 
    siphon_power_kbps=1200.0
)

# Other clients join the same file competition
media_egging.add_client_to_current_download("My Playlist", "bob", 900.0)
media_egging.add_client_to_current_download("My Playlist", "charlie", 1500.0)
```

### 3. Download Progress & Egg Cracking
```python
# As download progresses, eggs process and crack
for progress in [25, 50, 75, 100]:
    media_egging.update_download_progress(playlist_name, progress)
    # Eggs crack based on siphon power and processing speed
    # Last cracked egg wins when download reaches 100%
```

### 4. CROC Reward Distribution
```python
# At 100% completion, winner gets CROC
# System automatically:
# - Identifies last cracked egg 
# - Awards CROC to the egg supplier
# - Records transaction in economics database
# - Updates client token balance
```

## 🏆 Demo Results Example

```
🎬 DEMO: Playlist Media Egging with CROC Rewards
============================================================
🎵 Created 'Demo Media Playlist' with 8 media files

👥 Competing clients (5):
   • Alice (siphon: 1200 kbps)
   • Bob (siphon: 900 kbps) 
   • Charlie (siphon: 1500 kbps)
   • Diana (siphon: 800 kbps)
   • Eve (siphon: 1100 kbps)

🏆 FINAL RESULTS
📊 Playlist Status:
   Total files: 8
   Completed: 8
   Total CROC awarded: 8.0

👤 Client Reward Statistics:
   Alice:
     📺 Video wins: 5
     🎵 Audio wins: 2
     💰 Total CROC from media: 7.0

   Diana:
     📺 Video wins: 0
     🎵 Audio wins: 1
     💰 Total CROC from media: 1.0

💎 Total CROC distributed: 8.0
```

## ⚙️ Technical Implementation

### Egg Processing Algorithm
1. **Siphon Power → Processing Speed**: Higher bandwidth = faster egg cycles
2. **Processing Speed → Crack Attempts**: More cycles = more crack chances
3. **Crack Probability**: Base 5% + siphon bonus (max 50%)
4. **Server Amplification**: 1.2x - 3.0x bandwidth multiplier based on network activity

### Database Schema
- `download_sessions`: Track completed download competitions
- `egg_crack_events`: Log every egg crack with metadata  
- `active_eggs_log`: Record active eggs and their parameters
- `token_transactions`: All CROC rewards and transfers

### Integration Points
- **DINO Economics**: Direct token balance updates and transaction logging
- **Bandwidth Tracking**: Real-time siphon power monitoring
- **Server Infrastructure**: VPS amplification and burnage power calculations

## 📊 Statistics & Monitoring

### Client Stats
```python
stats = media_egging.get_client_media_rewards_stats("alice")
# Returns:
# - total_media_wins: Number of files won
# - total_croc_from_media: CROC earned from egging
# - video_file_wins / audio_file_wins: Breakdown by media type
# - overall_egging_stats: Complete competition history
```

### Playlist Status
```python
status = media_egging.get_playlist_status("My Playlist")
# Returns:
# - total_files / completed_files: Progress tracking
# - total_croc_awarded: Total rewards distributed
# - current_file: Currently processing file info
# - active_competition: Live competition details
# - recent_winners: History of recent winners
```

## 🎯 Key Benefits

1. **Competitive Fairness**: Last egg wins prevents early advantage hoarding
2. **Bandwidth Incentivization**: Higher siphon power = better winning chances
3. **Per-File Rewards**: Every media file provides earning opportunity
4. **Automatic Operation**: Seamless integration with existing download systems
5. **Complete Tracking**: Full transaction and performance history

## 🚀 Usage in Production

The system is designed to integrate seamlessly with existing torrent/download systems:

1. **Detect media files** in playlists/queues
2. **Automatically start competitions** when downloads begin
3. **Track siphon power** from bandwidth monitoring systems
4. **Award CROC rewards** immediately upon completion
5. **Update client balances** in real-time through DINO economics

This creates a self-sustaining economy where bandwidth contribution directly translates to earning potential through competitive egging mechanics.

---

## ✅ Status: **FULLY IMPLEMENTED & TESTED**

The competitive egging system is complete and ready for integration with media download systems. Each component has been tested and demonstrates successful CROC token distribution to last egg crackers.