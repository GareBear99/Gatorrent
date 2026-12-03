# Server-Side Egg Distribution & POBW Mining System

## Overview
This system implements a complete hash-backed server-side egg distribution system with POBW (Proof of Bandwidth Work) mining. Clients ping the server when they upload their final eggs, and the server handles reward splits, consensus updates, and uses collected eggs for mining.

## System Components

### 1. Server-Side Egg Distribution (`server_egg_distribution_pobw.py`)
- **Hash-backed verification** for all transactions
- **Per-client VPS allocation** (11.33% of client's 0.00178% pull)
- **Board-wide consensus updates** with each transaction
- **POBW mining** using collected server egg pool
- **SQLite database** for persistence

### 2. VPS Website Integration (`vps_website_server.py`)
- **API endpoints** for client egg upload pings
- **Real-time statistics** showing VPS allocations
- **Background POBW mining** integration
- **Dark purple theme** for VPS allocation displays

### 3. Client Integration
- Clients send **egg upload pings** to `/api/client/egg_upload_ping`
- Server calculates **splits automatically**
- **Consensus chain** updated with each transaction

## How It Works

### Client Egg Upload Process

1. **Client Completes Download**: Client finishes downloading and uploading a file
2. **Client Pings Server**: `POST /api/client/egg_upload_ping` with:
   ```json
   {
     "client_id": "client_001",
     "egg_hash": "abc123...",
     "file_hash": "def456...",
     "download_completed": true,
     "upload_size_bytes": 104857600,
     "bandwidth_contributed": 8.5
   }
   ```

3. **Server Processes Upload**:
   - Calculates client's 0.00178% pull contribution
   - Determines VPS allocation (11.33% of client's pull)
   - Calculates DINO, CROC, and Green Egg rewards
   - Generates hash-backed verification
   - Updates board-wide consensus
   - Adds rewards to server egg pool

4. **Server Response**:
   ```json
   {
     "success": true,
     "upload_id": "uuid-123",
     "vps_allocation": 0.000137,
     "client_rewards": {
       "dino": 52.9288,
       "croc": 31.7573,
       "green_egg": 21.1715
     },
     "consensus_hash": "e538fc98..."
   }
   ```

### VPS Allocation Calculation

For each client upload:
```python
# Client's total bandwidth in Mbps
client_total_mbps = bandwidth_contributed * 8.0

# Client's 0.00178% pull contribution
client_pull_mbps = client_total_mbps * (0.00178 / 100.0)

# VPS gets 11.33% of client's pull
vps_allocation = client_pull_mbps * (11.33 / 100.0)
```

### Example Calculation
- Client uploads at 8.5 MB/s
- Client total: 8.5 × 8 = 68 Mbps
- Client pull: 68 × 0.00178% = 0.001210 Mbps
- VPS allocation: 0.001210 × 11.33% = **0.000137 Mbps**

## Server Egg Pool & POBW Mining

### Egg Pool Management
The server maintains a pool of collected eggs:
```python
server_egg_pool = {
    'dino': 106.3576,       # From client rewards
    'croc': 63.8146,        # From client rewards  
    'green_egg': 42.5430,   # From client rewards
    'vps_allocation': 0.000444  # VPS bandwidth allocation
}
```

### POBW Mining Process
1. **Mining Power Calculation**:
   ```python
   dino_power = pool['dino'] * 1.0      # 1x multiplier
   croc_power = pool['croc'] * 2.5      # 2.5x multiplier (CROC worth more)
   green_egg_power = pool['green_egg'] * 0.1  # 0.1x multiplier
   total_power = dino_power + croc_power + green_egg_power
   ```

2. **Hash Generation**:
   ```python
   mining_data = {
       'timestamp': time.time(),
       'egg_pool': server_egg_pool,
       'mining_power': total_power,
       'consensus_hash': current_consensus_hash,
       'nonce': random.randint(1000000, 9999999)
   }
   mining_hash = hashlib.sha256(json.dumps(mining_data).encode()).hexdigest()
   ```

3. **Difficulty Check**:
   ```python
   if mining_hash.startswith("000"):  # Simple difficulty
       # Mining success! Distribute rewards
       mining_reward = total_power * 0.01
       # Add rewards back to pool for future mining
   ```

## Board-Wide Consensus System

### Consensus Chain
Each transaction creates a consensus update:
```python
consensus_data = {
    'client_id': client_id,
    'update_type': 'egg_distribution',
    'data': {'upload_id': upload_id, 'split_id': split_id},
    'timestamp': time.time(),
    'server_pool': server_egg_pool.copy(),
    'stats': distribution_stats.copy(),
    'previous_hash': previous_hash
}
```

### Hash Verification
- **Split Hash**: SHA256 of reward split data + system salt
- **Verification Hash**: HMAC-SHA256 of split hash + system salt
- **Consensus Hash**: SHA256 of complete consensus data
- **Chain Integrity**: Each block references previous hash

## API Endpoints

### Client Endpoints

#### POST `/api/client/egg_upload_ping`
Handle client egg upload notifications
- **Input**: Client upload data (JSON)
- **Output**: Processing result with VPS allocation and consensus hash

#### POST `/api/client/heartbeat` 
Standard client bandwidth reporting (existing)
- **Input**: Client bandwidth stats
- **Output**: Server acknowledgment

### Status Endpoints

#### GET `/api/egg_distribution_status`
Get comprehensive egg distribution system status
- **Output**: Server egg pool, distribution stats, consensus info

#### GET `/api/stats`
Enhanced VPS website statistics (includes egg data)
- **Output**: Bandwidth stats + VPS allocations + egg uploads

## Database Schema

### Egg Uploads Table
```sql
CREATE TABLE egg_uploads (
    upload_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    egg_hash TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    download_completed BOOLEAN NOT NULL,
    upload_size_bytes INTEGER NOT NULL,
    bandwidth_contributed REAL NOT NULL,
    client_pull_mbps REAL NOT NULL,
    timestamp REAL NOT NULL,
    status TEXT NOT NULL,
    consensus_hash TEXT
);
```

### Reward Splits Table
```sql
CREATE TABLE reward_splits (
    split_id TEXT PRIMARY KEY,
    upload_id TEXT NOT NULL,
    total_reward_value REAL NOT NULL,
    vps_allocation REAL NOT NULL,
    vps_percentage REAL NOT NULL,
    client_dino_reward REAL NOT NULL,
    client_croc_reward REAL NOT NULL,
    client_green_egg_reward REAL NOT NULL,
    split_hash TEXT NOT NULL,
    verification_hash TEXT NOT NULL,
    consensus_validated BOOLEAN NOT NULL,
    created_at REAL NOT NULL
);
```

### Consensus Updates Table
```sql
CREATE TABLE consensus_updates (
    consensus_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    update_type TEXT NOT NULL,
    previous_hash TEXT NOT NULL,
    current_hash TEXT NOT NULL,
    data_payload TEXT NOT NULL,
    validator_count INTEGER NOT NULL,
    validation_threshold REAL NOT NULL,
    validated BOOLEAN NOT NULL,
    timestamp REAL NOT NULL
);
```

## Testing

### Integration Test
```bash
python3 test_vps_egg_integration.py
```
Tests complete workflow with multiple clients

### Unit Test
```bash
python3 server_egg_distribution_pobw.py
```
Tests core egg distribution functionality

### Continuous Simulation
```bash
python3 test_vps_egg_integration.py --simulate
```
Runs continuous client simulation

## Key Benefits

1. **Server-Side Control**: All calculations happen on server, preventing manipulation
2. **Hash-Backed Security**: Every transaction cryptographically verified
3. **Fair VPS Allocation**: Each client contributes proportionally (11.33% of their 0.00178% pull)
4. **Consensus Integrity**: Board-wide consensus updated with each transaction
5. **POBW Mining**: Server uses collected eggs for actual bandwidth work
6. **Scalable Design**: System handles multiple clients and scales with network growth
7. **Real-Time Updates**: Website displays live VPS allocations and mining status

## Configuration

### System Parameters
```python
vps_allocation_percent = 11.33    # VPS gets 11.33%
client_pull_percent = 0.00178     # Each client contributes 0.00178%
consensus_threshold = 0.51        # 51% consensus required
```

### Mining Parameters
```python
difficulty_target = "000"         # Mining difficulty (3 leading zeros)
mining_interval = 30              # Mine every 30 seconds
reward_percentage = 0.01          # 1% of mining power as reward
```

The system is now fully operational with hash-backed verification, server-side splits, consensus updates, and POBW mining using collected eggs!