# Enhanced VPS-Powered Luck-Driven Egging System

## 🎯 **System Overview**
Implemented a comprehensive egging system that ensures **11.33% of power goes to website VPS**, pools all egging power for **luck-driven redistribution**, enables **egg hatching with hash-backed DINO/CROC distribution**, and maintains **individual download stats persistence** even through trash operations.

## 🔥 **Key Features Implemented**

### 1. **11.33% VPS Power Allocation**
- **CRITICAL FEATURE**: Reserves exactly 11.33% of total egging power for website VPS hosting
- **Allocation Priority**: VPS allocation happens FIRST, before any download distribution
- **Tracking**: Each VPS allocation is recorded with unique session hashes
- **Integration**: Supports gatorrent.com hosting infrastructure

```python
# VPS allocation happens before download distribution
vps_power_mbps = total_egging_power_mbps * (11.33 / 100.0)
remaining_power_for_downloads = total_egging_power_mbps - vps_power_mbps
```

### 2. **Luck-Driven Hash Power Redistribution**
- **Client Luck Factors**: Dynamic luck calculation based on performance, randomness, and client ID hash
- **Luck Range**: 0.5x to 2.0x multipliers for hash power
- **Performance Bonuses**: More eggs generated = higher luck factor
- **Time-Based Randomness**: Luck factors change every 5 minutes
- **Hash-Backed Redistribution**: Server pools power and redistributes to clients by luck ordering

### 3. **Egg Hatching with Hash-Backed Creatures**
- **Hatching Probabilities**: 
  - Normal: 10% → Green: 25% → Premium: 40% → Redistributed: 50%
  - Hash power multiplier up to 2x
- **Creature Distribution**:
  - **DINOs**: For seeding/upload activities (🦕)
  - **CROCs**: For download activities (🐊)
  - Hash power backing for each creature
- **Bonus Creatures**: +1 creature per 5 TH/s hash power

### 4. **Server-Wide Consensus Board**
- **Real-Time Updates**: Every egg deposit pings all clients
- **Luck Ordering**: Clients ranked by luck factor for redistribution
- **Board Versioning**: Incremental version tracking
- **Redistribution Pool**: 10% of each egg goes to redistribution pool
- **Threshold Triggers**: Pool redistributes on value (≥0.01), time (≥2min), or count (≥50)

### 5. **Individual Download Stats Persistence**
- **Comprehensive Tracking**: Eggs generated, values, hash power, creature hatches
- **Trash Protection**: Stats preserved when downloads moved to trash
- **Permanent Deletion**: Stats only removed when deleted from trash
- **Config Persistence**: All stats saved to config for recovery
- **Status Tracking**: active → trashed → deleted state management

## 🔧 **Technical Implementation**

### VPS Allocation Algorithm:
1. **Reserve 11.33%** of total power for VPS first
2. **Track allocation** with unique session hashes
3. **Distribute remaining 88.67%** to individual downloads
4. **Record VPS contributions** for server burnage

### Luck Factor Calculation:
```python
# Multi-factor luck calculation
base_luck = performance_based_luck(client_stats)
random_factor = random.uniform(0.85, 1.15)  # ±15%
hash_luck = client_id_hash_based_luck()

final_luck = (base_luck * 0.5) + (random_factor * 0.3) + (hash_luck * 0.2)
# Clamped between 0.5x and 2.0x
```

### Egg Hatching Process:
1. **Calculate chance**: Base chance × hash power multiplier
2. **Roll for hatching**: Random chance vs calculated probability
3. **Determine creatures**: Based on egg type and hash power bonus
4. **Distribute by source**: DINOs for seeding, CROCs for downloads
5. **Hash-back creatures**: Each creature backed by contributing hash power

### Consensus Board Operation:
```python
# Board update triggers
if (pool_value >= 0.01 or time_since_last >= 120 or pending_count >= 50):
    redistribute_eggs_by_luck_order()
    ping_all_clients_board_update()
```

## 📊 **Data Structures**

### VPS Allocation Record:
```python
{
    'timestamp': float,
    'vps_power_mbps': float,
    'vps_percentage': 11.33,
    'total_power_mbps': float,
    'client_id': str,
    'allocation_session': str  # Unique 12-char hash
}
```

### Individual Download Stats:
```python
{
    'download_id': {
        'created_time': float,
        'total_eggs_generated': int,
        'total_egg_value': float,
        'total_hash_power_contributed': float,
        'egg_hashes': [{'hash': str, 'value': float, 'type': str, 'timestamp': float}],
        'status': str,  # 'active'|'trashed'|'deleted'
        'creature_hatches': {'dinos': int, 'crocs': int}
    }
}
```

### Creature Balance:
```python
{
    'client_id': {
        'dinos': int,
        'crocs': int,
        'total_hatched': int,
        'hash_power_backing': float,
        'hatch_history': [...]
    }
}
```

## 🎲 **Luck-Driven Features**

### Client Luck Factors:
- **Historical Performance**: More eggs = better luck
- **Egg Value Performance**: Higher value eggs = luck boost
- **Randomness**: Changes every 5 minutes (±15%)
- **Deterministic Element**: Client ID hash provides consistent base luck
- **Redistribution Priority**: Higher luck = more redistribution rewards

### Luck-Ordered Redistribution:
- Clients ranked by luck factor and recent activity
- Redistribution weighted by luck × contribution count
- Pool triggers distribute to top luck clients first
- Server-wide consensus ensures fair distribution

## 🔄 **Real-Time Operation Flow**

### Every 2 Seconds (via existing timer):
1. **VPS Allocation**: Reserve 11.33% for website hosting
2. **Luck Calculation**: Update client luck factors
3. **Power Distribution**: Distribute remaining 88.67% to downloads
4. **Egg Generation**: Create eggs based on hash power probability
5. **Consensus Update**: Ping server/clients with board updates
6. **Stats Persistence**: Save individual download statistics

### On Egg Deposit:
1. **Board Update**: Increment total eggs, update client deposits
2. **Luck Ordering**: Re-rank clients by updated luck factors
3. **Pool Addition**: Add 10% to redistribution pool
4. **Trigger Check**: Evaluate redistribution thresholds
5. **Client Ping**: Broadcast update to all connected clients

### On Egg Hatching:
1. **Probability Roll**: Calculate chance with hash power bonus
2. **Creature Determination**: DINO/CROC based on download type
3. **Hash-Backed Distribution**: Creatures backed by contributing power
4. **Consensus Update**: Record creature stats for client ranking
5. **Config Persistence**: Save creature balances to config

## 💾 **Persistence & Recovery**

### Download Stats Persistence:
- **Config Storage**: All stats saved to `app.cfg['individual_download_stats']`
- **Trash Protection**: Status changes to 'trashed', stats remain
- **Permanent Deletion**: Only 'deleted' status removes stats
- **Recovery**: Stats survive app restarts and crashes

### Creature Balance Persistence:
- **Config Storage**: Balances saved to `app.cfg['creature_balances']`
- **Hash Power Backing**: Each creature's contributing power tracked
- **Hatch History**: Last 100 hatches per client preserved

### VPS Allocation Tracking:
- **Session Records**: Last 100 VPS allocations tracked
- **Unique Hashing**: Each allocation gets 12-char session hash
- **Server Integration**: Ready for gatorrent.com burnage system

## 🌐 **Server Integration**

### Consensus Endpoints:
- **Power Contribution**: `POST /api/power_contribution`
- **Board Updates**: `POST /api/consensus_board_update`
- **Primary**: Consensus system integration
- **Secondary**: VPS server (localhost:8080)

### Client Tracking:
- **Linked Senders**: Every egg tracked to client ID/key
- **Board-Wide Updates**: All clients receive ping on egg deposits
- **Luck-Based Ordering**: Server maintains client luck rankings
- **Automatic Redistribution**: Based on consensus thresholds

## 🎊 **Complete Integration Points**

### UI Integration:
- **Settings Dialog**: Shows VPS allocation (11.33%) in siphon controls
- **Individual Downloads**: Display hash-backed allocations and creature counts
- **Live Network Status**: VPS power allocation visible
- **Trash Management**: Stats preserved through trash operations

### System Integration:
- **Real-Time Updates**: Every 2 seconds via existing timer
- **Config Persistence**: All data survives app restarts
- **Server Communication**: Dual endpoint support with fallback
- **Error Handling**: Graceful degradation when servers unavailable

## ✅ **Feature Summary**

| Feature | Implementation | Status |
|---------|---------------|---------|
| 11.33% VPS Allocation | ✅ Reserved before download distribution | **ACTIVE** |
| Luck-Driven Redistribution | ✅ Multi-factor luck with 5-min randomness | **ACTIVE** |
| Hash-Backed Egg Hatching | ✅ Probability × hash power, creature distribution | **ACTIVE** |
| Server Consensus Board | ✅ Real-time updates, luck ordering, pings | **ACTIVE** |
| Individual Stats Persistence | ✅ Config storage, trash protection | **ACTIVE** |
| Client ID/Key Tracking | ✅ Every egg linked to sender | **ACTIVE** |

## 🚀 **Ready for Production**

The enhanced system is now fully operational with:
- **11.33% VPS power allocation** for website hosting
- **Luck-driven hash redistribution** with consensus pooling  
- **Hash-backed creature distribution** through egg hatching
- **Comprehensive stats persistence** through trash operations
- **Server-wide board updates** with client pings
- **Real-time integration** with existing Gatorrent infrastructure

The system ensures proper VPS support while providing fair, luck-based redistribution of egging power back to contributing clients, with full persistence and recovery capabilities! 🎉