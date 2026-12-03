# Dual Egg VPS System - Overview

> Note (2026-12-02): the dual-egg VPS system is quarantined in `archive/` — this doc is a historical overview, not a description of the shipped tree.

## 🎯 System Purpose
A sophisticated egg-based processing system that differentiates between DINO eggs (for torrents) and CROC eggs (for downloads), allocating 11.33% of client siphoning power to VPS infrastructure and the remaining 88.67% to egg distribution processing. The last egg supplier is rewarded for each playlist link processed.

## 🚀 Key Features

### 1. **Dual Egg Types**
- **🐕 DINO Eggs**: Generated for torrent operations
- **🐊 CROC Eggs**: Generated for direct downloads
- Each egg type has different processing power values
- Automatic alternating generation to balance pools

### 2. **VPS Power Allocation**
- **11.33%** of all client siphoning power → VPS infrastructure
- **88.67%** of remaining power → Egg distribution processing
- Real-time tracking of VPS contributions
- Sustainable infrastructure funding model

### 3. **Last Egg Wins Rewards**
- Each playlist link processed individually
- Last egg supplier receives corresponding token reward
- DINO tokens awarded for torrent links
- CROC tokens awarded for download links

### 4. **Intelligent Processing**
- Download links prioritized over torrent links
- Automatic egg requirement calculation based on file size
- Background processing with priority queuing
- Real-time egg generation based on client siphon power

## 📁 System Architecture

### Core Components
```
dual_egg_vps_system.py           # Main dual egg system
├── EggType (DINO/CROC)         # Egg type differentiation
├── SiphonedEgg                 # Individual egg representation
├── PlaylistLink                # Playlist link processing
├── VPSPowerAllocation          # VPS power tracking
├── ClientSiphonContribution    # Client contribution tracking
└── DualEggVPSSystem           # Main system coordinator
```

### Integration Points
```
dino_croc_economics.py          # Token balance management
├── Token balance updates       # Direct DINO/CROC awards
├── Transaction logging         # Complete reward history
└── Client registration         # Economics integration
```

## ⚙️ Technical Implementation

### VPS Power Allocation Formula
```
For each client with siphon_kbps:
  VPS Power = siphon_kbps × 0.1133 (11.33%)
  Egg Power = siphon_kbps × 0.8867 (88.67%)
```

### Egg Generation Algorithm
```python
# Time-based generation
eggs_to_generate = max(1, int(egg_power_kbps / 1000))

# Egg type balancing
if dino_count <= croc_count:
    generate_dino_egg(power = 15.0 + bonus)
else:
    generate_croc_egg(power = 12.0 + bonus)
```

### Link Processing Requirements
```python
# DINO eggs (torrents)
eggs_required = max(int(file_size_mb / 15.0), 1)

# CROC eggs (downloads)  
eggs_required = max(int(file_size_mb / 12.0), 1)
```

## 🎮 Usage Examples

### 1. Client Registration
```python
system = DualEggVPSSystem()

# Register clients with siphon power
system.register_siphoning_client("alice", 2000.0)  # 2000 kbps
# Result: 226.6 kbps → VPS, 1773.4 kbps → Egg processing
```

### 2. Playlist Creation
```python
playlist_links = [
    {"name": "Movie.mp4", "type": "torrent", "size_mb": 1200},    # Needs DINO eggs
    {"name": "Episode.mkv", "type": "download", "size_mb": 800},  # Needs CROC eggs
]

system.create_playlist_with_links("Media Playlist", playlist_links)
```

### 3. Automatic Processing
```python
# System automatically:
# 1. Generates eggs from client siphon power (88.67%)
# 2. Allocates VPS power (11.33%)
# 3. Processes playlist links with available eggs
# 4. Awards tokens to last egg suppliers
```

## 📊 Demo Results Example

```
🥚🔄 Dual Egg VPS System Demo
============================================================
🐕 DINO eggs for torrents | 🐊 CROC eggs for downloads
🌐 11.33% siphon power to VPS | 🥚 88.67% to egg processing

📡 Registered 4 clients (total: 7200 kbps siphon power)
   VPS Allocation: 815.8 kbps (11.33%)
   Egg Processing: 6384.2 kbps (88.67%)

🎵 Created playlist with 6 links:
   🐕 Movie_Torrent.mp4 (1200MB, 80 DINO eggs needed)
   🐊 Episode_Download.mkv (800MB, 66 CROC eggs needed)
   🐕 Album_Torrent.zip (150MB, 10 DINO eggs needed)
   🐊 Documentary_Download.webm (600MB, 50 CROC eggs needed)

🥚 Egg Generation Results:
   DINO eggs created: 9
   CROC eggs created: 6
   Total processing power: 387.3 units
```

## 🌐 VPS Power Allocation Benefits

### Infrastructure Sustainability
- **11.33% Guaranteed Funding**: Every client contributes to server costs
- **Predictable Revenue**: Based on total network siphon power
- **Scalable Model**: More clients = more VPS funding

### Client Benefits from VPS Investment
- **Server Amplification**: VPS power enhances egg processing
- **Reliable Infrastructure**: Stable processing capacity
- **Network Effects**: Better service as network grows

### Power Distribution Example
```
Client Alice (2000 kbps siphoning):
  🌐 VPS Contribution: 226.6 kbps
  🥚 Egg Processing: 1773.4 kbps
  
Network Total (7200 kbps):
  🌐 Total VPS Power: 815.8 kbps (11.33%)
  🥚 Total Egg Power: 6384.2 kbps (88.67%)
```

## 🏆 Reward Distribution

### Token Awards
- **1.0 DINO** per torrent link completed (last egg supplier)
- **1.0 CROC** per download link completed (last egg supplier)
- Automatic balance updates and transaction logging
- Complete reward history tracking

### Competitive Elements
- Multiple clients can contribute eggs to same link
- Last processed egg determines winner
- Higher siphon power = more eggs generated = better winning chances
- Fair competition across all playlist links

## 📈 Statistics & Monitoring

### System Status Tracking
```python
status = system.get_system_status()
# Returns:
# - egg_pools: Available DINO/CROC eggs
# - vps_allocation: Power distribution metrics  
# - processing: Active links and completion stats
# - clients: Siphon power and participation data
```

### Client Performance Metrics
```python
stats = system.get_client_stats("alice")
# Returns:
# - siphon_contribution: VPS vs egg power allocation
# - egg_generation: DINO/CROC egg creation stats
# - rewards_earned: Token balances and win history
# - session_info: Duration and activity tracking
```

## 🔄 Continuous Operation

### Background Processes
1. **Egg Generator Loop**: Creates eggs every 2 seconds based on client siphon power
2. **Link Processor Loop**: Processes queued playlist links using available eggs
3. **VPS Allocation Tracking**: Monitors power distribution in real-time
4. **Reward Distribution**: Automatically awards tokens to winners

### Scalability Features
- **Priority Queuing**: Downloads processed before torrents
- **Dynamic Egg Generation**: Scales with client siphon power
- **Automatic Balancing**: Maintains DINO/CROC egg equilibrium
- **Resource Management**: Efficient egg pool management

## 🎯 Key Benefits

1. **🐕🐊 Content Type Optimization**: Different egg types for different content
2. **🌐 Infrastructure Sustainability**: Guaranteed VPS funding model  
3. **🏆 Fair Competition**: Last egg supplier rewards per link
4. **⚡ Efficient Processing**: 88.67% of power dedicated to egg generation
5. **📊 Complete Tracking**: Full statistics and reward history
6. **🔄 Automated Operation**: Background processing with minimal intervention

## 🚀 Production Integration

### Integration Points
1. **Torrent Clients**: Detect magnet links → Generate DINO egg requirements
2. **Download Managers**: Detect HTTP/HTTPS links → Generate CROC egg requirements  
3. **Playlist Parsers**: Extract media links → Create structured playlist processing
4. **Bandwidth Monitors**: Track client siphon power → Generate eggs accordingly
5. **Reward Systems**: Distribute tokens → Update client balances automatically

### Deployment Considerations
- Database persistence for egg pools and client states
- Load balancing for high-volume playlist processing
- Real-time monitoring of VPS power allocation
- Client authentication and siphon power verification

---

## ✅ Status: **FULLY IMPLEMENTED & TESTED**

The Dual Egg VPS System successfully demonstrates:
- ✅ DINO/CROC egg type differentiation
- ✅ 11.33% VPS power allocation
- ✅ 88.67% egg processing power allocation  
- ✅ Last egg supplier reward distribution
- ✅ Automatic playlist link processing
- ✅ Real-time egg generation from siphon power
- ✅ Complete statistics and client tracking

Ready for integration with production torrent and download systems!