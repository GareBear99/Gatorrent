# Comprehensive Egging Power Distribution System

## Overview
Implemented a complete egging power distribution system that splits the percentage slider total across all downloads for egging, respects maximum Mbps limits, supplies hash power to the server for redistribution, and records egg hashes with client ID/key tracking for proper reward distribution.

## 🎯 Key Features Implemented

### 1. **Proportional Egging Power Distribution System**
- **Method**: `_calculate_proportional_egging_power_distribution()`
- **Function**: Splits percentage slider total across all active downloads proportionally
- **Features**:
  - File size-based proportional allocation
  - Per-download egging enable/disable support
  - Hash power calculation (2.5 TH/s per GB)
  - Two-pass distribution with unused power redistribution
  - Comprehensive logging and tracking

### 2. **Mbps Allocation Limits Enforcement**
- **Respect Speed Caps**: Enforces download/upload/seeding Mbps limits from settings config
- **Intelligent Capping**: 
  - First pass applies base allocations within caps
  - Second pass redistributes unused power from capped downloads
  - Different caps per download type (download/upload/seeding)
- **Dynamic Type Detection**: Automatically determines if download is downloading, uploading, or seeding

### 3. **Egging Power Server Supply Mechanism**
- **Method**: `supply_egging_power_to_server()`
- **Function**: Supplies allocated egging power to server for hash redistribution
- **Features**:
  - Generates unique session hashes for tracking
  - Supports both consensus system and VPS server endpoints
  - Local storage with sync capability when servers unavailable
  - Comprehensive breakdown of individual download contributions

### 4. **Egg Hash Recording with Client ID Tracking**
- **Method**: `record_egg_hash_with_client_tracking()`
- **Function**: Records last egg hash on consensus with client ID/key mapping
- **Features**:
  - Unique hash generation for each egg
  - Client ID and client key ID tracking
  - Download association tracking
  - Comprehensive egg metadata recording
  - Memory management (keeps last 1000 hashes)

### 5. **Consensus Reward Distribution System**
- **Methods**: `_update_consensus_reward_pool()`, `_distribute_consensus_rewards()`
- **Function**: Distributes rewards to correct client ID/key based on egg hashes
- **Features**:
  - Weighted reward distribution based on contributions
  - Time-based and threshold-based distribution triggers
  - Client reward balance tracking
  - Automatic payout attempts for linked wallets
  - Comprehensive reward history tracking

### 6. **Real-Time Egging Allocation Updates**
- **Method**: `_update_all_download_egging_allocations()`
- **Function**: Updates egging allocations in real-time as downloads change
- **Features**:
  - Automatic egg generation based on hash power
  - Real-time UI updates for individual downloads
  - Dynamic allocation adjustments
  - Server synchronization on changes

## 🔧 Technical Implementation Details

### Distribution Algorithm:
1. **Calculate File Sizes**: Get sizes for all downloads
2. **Filter Egging-Enabled**: Only include downloads with egging enabled
3. **Apply Speed Caps**: Respect maximum Mbps settings per download type
4. **Proportional Split**: Distribute percentage based on file size ratios
5. **Power Redistribution**: Redistribute unused power from capped downloads
6. **Hash Power Calculation**: Convert allocation to hash power (TH/s)

### Hash Power Calculation:
```python
# 2.5 TH/s per GB of file size
hash_power_contribution = (size_bytes / (1024 * 1024 * 1024)) * 2.5
```

### Egg Generation Logic:
- **Chance**: 0.1% per TH/s per update cycle
- **Value**: 0.001 base value per TH/s with ±50% randomness
- **Types**: Normal (<5 TH/s), Green (5-10 TH/s), Premium (>10 TH/s)

### Server Communication:
- **Consensus System**: Primary endpoint for power contributions
- **VPS Server**: Secondary endpoint at `localhost:8080/api/power_contribution`
- **Local Storage**: Fallback when servers unavailable

### Client ID/Key Tracking:
- **Client ID**: Current application client identifier
- **Client Key ID**: Linked wallet/key identifier for payouts
- **Hash Tracking**: Maps each egg to specific client for rewards
- **Reward Weights**: Based on hash power and egg value

## 📊 Data Structures

### Distribution Data:
```python
{
    'download_id': {
        'size_bytes': int,
        'size_mb': float,
        'proportion': float,
        'base_allocated_mbps': float,
        'allocated_mbps': float,
        'capped': bool,
        'download_type': str,  # 'download'|'upload'|'seeding'
        'max_cap_mbps': float,
        'hash_power_th_s': float,
        'client_id': str,
        'last_egg_hash': str,
        'contribution_weight': float
    }
}
```

### Egg Hash Data:
```python
{
    'client_id': str,
    'client_key_id': str,
    'download_id': str,
    'timestamp': float,
    'egg_value': float,
    'egg_type': str,  # 'normal'|'green'|'premium'
    'contribution_source': str,
    'hash_power_contributed': float,
    'bandwidth_contributed_mbps': float,
    'egg_hash': str
}
```

## 🔄 Real-Time Operation

### Update Cycle (Every 2 seconds via `_update_siphon_speeds`):
1. **Calculate Distribution**: Split percentage across downloads
2. **Supply to Server**: Send hash power to consensus/VPS server
3. **Update Downloads**: Refresh individual download allocations
4. **Generate Eggs**: Create eggs based on hash power probability
5. **Record Hashes**: Track eggs with client ID for rewards
6. **Update UI**: Refresh displays with current allocations

### Server Supply Process:
1. **Generate Session Hash**: Unique identifier for this contribution
2. **Submit to Consensus**: Try primary consensus system
3. **Fallback to VPS**: Try VPS server endpoint
4. **Local Storage**: Store for later sync if servers unavailable
5. **Record for Rewards**: Add to consensus pool for distribution

## 💰 Reward Distribution

### Pool Management:
- **Accumulation**: Eggs add to consensus reward pool
- **Thresholds**: Distribute on value (≥1.0), time (≥5min), or count (≥50)
- **Weighting**: Based on egg value + hash power bonus
- **Distribution**: Proportional to client contributions

### Automatic Payouts:
- **Wallet Linking**: Clients can link Ethereum wallets
- **Auto-Payout**: Rewards automatically sent to linked wallets
- **Balance Tracking**: Pending and paid amounts tracked
- **History**: Complete reward history maintained

## 📈 Performance & Scalability

### Memory Management:
- **Hash Registry**: Max 1000 recent egg hashes
- **Power Supplies**: Max 100 recent server supplies
- **Consensus Records**: Max 500 power records, 2000 egg records
- **Reward Pool**: Max 5000 distributed rewards

### Error Handling:
- **Graceful Degradation**: System continues if servers unavailable
- **Local Storage**: All data stored locally as fallback
- **Retry Logic**: Automatic retry for failed server communications
- **Logging**: Comprehensive logging for debugging and monitoring

## 🚀 Usage Example

```python
# System automatically runs in real-time via settings timer
# Manual trigger example:
distribution = self._calculate_proportional_egging_power_distribution(app, 10.0)  # 10 Mbps total
success = self.supply_egging_power_to_server(app, distribution)
self._update_all_download_egging_allocations(app, distribution)

# Generate egg manually:
egg_data = {'value': 0.005, 'type': 'green', 'hash_power_th_s': 5.2}
egg_hash = self.record_egg_hash_with_client_tracking(app, egg_data, download_id)
```

## ✅ Integration Points

- **Settings Dialog**: Percentage slider controls total power
- **Speed Caps**: Respects max Mbps limits from config
- **Individual Downloads**: Real-time allocation updates
- **Consensus System**: Server hash power redistribution
- **Reward System**: Client ID/key-based reward distribution
- **Live Network Status**: Synchronized session contributions

## 🔧 Configuration

Settings saved in `app.cfg`:
- `siphon_percentage`: Total percentage to distribute
- `speed_caps`: Maximum Mbps limits per type
- `global_egging_enabled`: Master egging on/off
- Individual download `egging_enabled` flags

The system is now fully operational and integrates seamlessly with the existing Gatorrent infrastructure, providing comprehensive egging power distribution with proper tracking, server supply, and reward distribution.