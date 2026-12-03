# 🥚 Self-Sustaining Egging Power System

A revolutionary self-sustaining egg-based bandwidth mining and contribution tracking system with integrated VPS allocation and hash-backed proof-of-bandwidth-work (POBW) mining.

## 🎯 System Overview

The Self-Sustaining Egging System implements a closed-loop bandwidth contribution and reward mechanism where:

- **78%** of generated egg power is recycled back to the server for redistribution
- **11.33%** is allocated for VPS infrastructure bandwidth allocation
- **10.67%** is retained by contributing clients
- Hash-backed downloads ensure transparent and verifiable power consumption

## 🔧 Core Components

### 1. Self-Sustaining Egging System (`self_sustaining_egging_system.py`)
The foundation that manages egg power generation, redistribution, and recycling.

**Key Features:**
- 78% power recycling for server sustainability
- Hash-backed verification for all power transactions
- Real-time power chain tracking
- SQLite database persistence
- Automated power redistribution calculations

### 2. Integrated Egging VPS Server (`integrated_egging_vps_server.py`)
Web server that combines the egging system with VPS bandwidth allocation.

**Key Features:**
- Flask-based web interface and API
- Real-time client bandwidth tracking
- VPS allocation calculation (11.33% + egging bonuses)
- Live system monitoring dashboard
- RESTful API for client interactions

### 3. Egging Client (`egging_client.py`)
Client application for interacting with the server and simulating bandwidth activity.

**Key Features:**
- Bandwidth reporting to server
- File download simulation with egg power tracking
- Egging log generation and upload
- Hash-backed download requests
- Client activity simulation

### 4. System Launcher (`launch_egging_system.py`)
Complete system launcher with process management and monitoring.

**Key Features:**
- Automated dependency checking
- Multi-process management (server + clients)
- Real-time process monitoring
- Graceful shutdown handling
- Command-line interface

## 🚀 Quick Start

### Prerequisites
```bash
pip install flask requests
```

### Basic Usage

1. **Run complete system with 3 clients for 5 minutes:**
```bash
python3 launch_egging_system.py --clients 3 --duration 300
```

2. **Run server only (for manual client testing):**
```bash
python3 launch_egging_system.py --server-only
```

3. **Quick system test (1 client, 30 seconds):**
```bash
python3 launch_egging_system.py --test
```

4. **Web interface:** Open `http://localhost:8084` to view real-time system stats

### Command Line Options

```bash
python3 launch_egging_system.py [OPTIONS]

Options:
  -c, --clients NUM     Number of client simulations (default: 3)
  -d, --duration SEC    Simulation duration in seconds (default: 300)
  -s, --server-only     Run server only, no client simulations
  -t, --test           Run quick system test
```

## 📊 System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    CLIENT ECOSYSTEM                         │
├─────────────────────────────────────────────────────────────┤
│  Client A          Client B          Client C              │
│  ┌─────────┐      ┌─────────┐      ┌─────────┐             │
│  │Bandwidth│      │Bandwidth│      │Bandwidth│             │
│  │Reporting│      │Reporting│      │Reporting│             │
│  │         │      │         │      │         │             │
│  │Download │      │Download │      │Download │             │
│  │Egging   │      │Egging   │      │Egging   │             │
│  └─────────┘      └─────────┘      └─────────┘             │
│       │                │                │                  │
│       └────────────────┼────────────────┘                  │
│                        │                                   │
└────────────────────────┼───────────────────────────────────┘
                         │
         ┌───────────────┼───────────────┐
         │               │               │
         │    WEB API ENDPOINTS          │
         │               │               │
         └───────────────┼───────────────┘
                         │
┌────────────────────────┼───────────────────────────────────┐
│              INTEGRATED SERVER                             │
├────────────────────────┼───────────────────────────────────┤
│                        │                                   │
│  ┌─────────────────────▼────────────────────┐              │
│  │     EGGING POWER MANAGEMENT              │              │
│  │                                          │              │
│  │  ┌──────────────────────────────────┐    │              │
│  │  │      POWER REDISTRIBUTION        │    │              │
│  │  │                                  │    │              │
│  │  │  78% → Server Pool (Recycling)   │    │              │
│  │  │  11.33% → VPS Allocation        │    │              │
│  │  │  10.67% → Client Retention      │    │              │
│  │  └──────────────────────────────────┘    │              │
│  │                                          │              │
│  │  ┌──────────────────────────────────┐    │              │
│  │  │     HASH-BACKED DOWNLOADS        │    │              │
│  │  │                                  │    │              │
│  │  │  • Cryptographic verification    │    │              │
│  │  │  • Power consumption tracking    │    │              │
│  │  │  • Speed allocation management   │    │              │
│  │  └──────────────────────────────────┘    │              │
│  └─────────────────────────────────────────┘              │
│                                                            │
│  ┌─────────────────────────────────────────┐              │
│  │       VPS BANDWIDTH ALLOCATION          │              │
│  │                                         │              │
│  │  • Per-client 0.00178% allocation     │              │
│  │  • (0.00178% = base pull rate; the  │              │
│  │  • 11.33% below is the VPS slice of │              │
│  │  • the 78/11.33/10.67 reward split —│              │
│  │  • two different quantities; see    │              │
│  │  • ARCHITECTURE.md)                 │              │
│  │  • Egging power bonuses               │              │
│  │  • Real-time bandwidth tracking       │              │
│  │  • 11.33% total VPS allocation        │              │
│  └─────────────────────────────────────────┘              │
│                                                            │
│  ┌─────────────────────────────────────────┐              │
│  │         WEB MONITORING INTERFACE        │              │
│  │                                         │              │
│  │  • Real-time system stats             │              │
│  │  • Power flow visualization           │              │
│  │  • Client activity monitoring         │              │
│  │  • Self-sustainability metrics        │              │
│  └─────────────────────────────────────────┘              │
└────────────────────────────────────────────────────────────┘
```

## 🔄 Power Flow Mechanics

### Egg Power Generation
1. **Download Activity**: Clients download files using eggs (2 eggs per MB/s)
2. **Siphon Contribution**: 2% of download speed contributes to power pool
3. **Post-Download Power**: Completed downloads generate 1.5x egg multiplier
4. **Total Power**: Siphon + Post-download power

### Power Redistribution (78% Recycling)
```
Total Power Input (100%)
├── 78.0% → Server Power Pool (Recycling)
│   └── Available for new hash-backed downloads
├── 11.33% → VPS Allocation Pool
│   └── Distributed among active clients
└── 10.67% → Client Retention
    └── Remains with contributing client
```

### Hash-Backed Downloads
1. Client requests download with specific speed
2. Server checks available power pool
3. Cryptographic hash eggs generated for verification
4. Download speed allocated based on available power
5. Upon completion, 78% of achieved speed recycled back

## 📈 Key Metrics

### System Efficiency
- **Self-Sustainability**: Power pool maintains positive balance
- **Recycling Effectiveness**: 78% of consumed power returns to system
- **VPS Allocation Accuracy**: Precise 11.33% allocation tracking
- **Hash Verification**: 100% cryptographic transaction verification

### Performance Indicators
- **Server Power Pool**: Total available power for distribution
- **Active Self-Sustaining Cycles**: Completed recycling cycles
- **VPS Efficiency Ratio**: Actual vs. target VPS allocation
- **Client Contribution Tracking**: Per-client power generation

## 🌐 API Endpoints

### Server APIs (`http://localhost:8084/api/`)

#### System Status
```http
GET /api/system_status
```
Returns comprehensive system status including power pools, VPS allocation, and client metrics.

#### Upload Egging Log
```http
POST /api/upload_egging_log
Content-Type: application/json

{
    "client_id": "client_identifier",
    "egging_entries": [
        {
            "download_hash": "abc123...",
            "file_name": "movie.mkv",
            "download_speed_mb": 15.5,
            "eggs_used_for_download": 31.0
        }
    ]
}
```

#### Request Hash-Backed Download
```http
POST /api/request_hash_backed_download
Content-Type: application/json

{
    "client_id": "client_identifier",
    "file_hash": "def456...",
    "requested_speed_mb": 12.0
}
```

#### Complete Download
```http
POST /api/complete_download
Content-Type: application/json

{
    "download_id": "download_uuid",
    "actual_speed_achieved": 11.8
}
```

#### Report Client Bandwidth
```http
POST /api/client_bandwidth_report
Content-Type: application/json

{
    "client_id": "client_identifier",
    "upload_mb_s": 15.5,
    "download_mb_s": 22.3
}
```

## 🗄️ Database Schema

### Egging Power Entries
```sql
CREATE TABLE egging_power_entries (
    entry_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    download_hash TEXT NOT NULL,
    file_name TEXT NOT NULL,
    download_speed_mb REAL NOT NULL,
    eggs_used_for_download REAL NOT NULL,
    siphon_contribution REAL NOT NULL,
    post_download_egging_power REAL NOT NULL,
    total_power_contributed REAL NOT NULL,
    timestamp REAL NOT NULL,
    hash_verification TEXT NOT NULL
);
```

### Power Redistributions
```sql
CREATE TABLE power_redistributions (
    redistribution_id TEXT PRIMARY KEY,
    source_entries TEXT NOT NULL,
    total_power_in REAL NOT NULL,
    server_recycled_power REAL NOT NULL,
    vps_allocation_power REAL NOT NULL,
    client_retained_power REAL NOT NULL,
    redistribution_hash TEXT NOT NULL,
    verification_signature TEXT NOT NULL,
    processed_timestamp REAL NOT NULL
);
```

### Hash-Backed Downloads
```sql
CREATE TABLE hash_backed_downloads (
    download_id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    required_eggs REAL NOT NULL,
    eggs_consumed TEXT NOT NULL,
    download_speed_achieved REAL NOT NULL,
    power_efficiency REAL NOT NULL,
    completion_status TEXT NOT NULL,
    created_timestamp REAL NOT NULL
);
```

## 🔐 Security Features

### Hash-Backed Verification
- **Power Chain**: Cryptographic chain linking all power redistributions
- **Entry Hashing**: Each egging log entry cryptographically verified
- **HMAC Signatures**: Power redistributions signed with system salt
- **Transaction Immutability**: All power transfers permanently recorded

### VPS Allocation Protection
- **Fair Distribution**: Mathematical precision in VPS allocation calculation
- **Egging Bonus Verification**: Cryptographic proof of earned bonuses
- **Client Authentication**: Unique client identifiers prevent spoofing
- **Real-time Validation**: Continuous verification of reported metrics

## 📊 Monitoring & Analytics

### Web Dashboard Features
- **Real-time Power Pool Status**: Live server power availability
- **Self-Sustaining Cycle Tracking**: Number of completed recycling cycles
- **VPS Allocation Visualization**: Current allocation distribution
- **Client Activity Monitoring**: Active client count and contributions
- **System Efficiency Metrics**: Overall system performance indicators
- **Integration Health Status**: Component synchronization verification

### Log Analysis
- **Power Flow Tracking**: Complete audit trail of all power movements
- **Client Contribution Analysis**: Per-client power generation statistics
- **Download Performance Metrics**: Speed achievement vs. power consumption
- **Recycling Effectiveness**: 78% recycling rate verification

## 🛠️ Development & Testing

### Running Individual Components

#### Test Self-Sustaining System Only
```bash
python3 self_sustaining_egging_system.py
```

#### Test Integrated Server Only
```bash
python3 integrated_egging_vps_server.py test
```

#### Test Client Only
```bash
python3 egging_client.py
```

#### Run Client Simulation
```bash
python3 egging_client.py simulate 120  # 2 minutes
```

### System Testing
```bash
# Quick 30-second test
python3 launch_egging_system.py --test

# Extended test with 5 clients for 10 minutes
python3 launch_egging_system.py --clients 5 --duration 600

# Server-only for manual testing
python3 launch_egging_system.py --server-only
```

## 🚨 Troubleshooting

### Common Issues

#### Server Won't Start
```bash
# Check if port 8084 is in use
lsof -i :8084

# Kill existing process
kill -9 <PID>
```

#### Missing Dependencies
```bash
pip install flask requests
```

#### Database Errors
```bash
# Remove corrupted database files
rm -f *.db
```

#### Client Connection Issues
- Verify server is running on `http://localhost:8084`
- Check firewall settings
- Ensure no proxy interference

### Debug Mode
Enable detailed logging by modifying the logging level:
```python
logging.basicConfig(level=logging.DEBUG)
```

## 🔮 Future Enhancements

### Planned Features
- **Multi-Node Distribution**: Scale across multiple VPS instances
- **Advanced Consensus**: Implement blockchain-like consensus mechanisms
- **Machine Learning Optimization**: AI-driven power allocation optimization
- **Mobile Client Support**: Extend to mobile bandwidth contribution
- **Cross-Platform Integration**: Support for multiple torrent clients

### Performance Optimizations
- **Async Database Operations**: Non-blocking database transactions
- **Power Pool Caching**: In-memory caching for frequent operations
- **Batch Processing**: Bulk egging log processing
- **Connection Pooling**: Optimized client-server connections

## 📄 License & Contributing

This system is designed for research and educational purposes. The self-sustaining egging power system demonstrates advanced bandwidth mining and contribution tracking concepts.

### Contributing Guidelines
1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feature`)
3. Commit changes (`git commit -m 'Add amazing feature'`)
4. Push to branch (`git push origin feature/amazing-feature`)
5. Open Pull Request

### System Requirements
- **Python**: 3.8 or higher
- **RAM**: Minimum 512MB for basic operation
- **Storage**: ~10MB for database and logs
- **Network**: Stable internet connection for client-server communication
- **OS**: Cross-platform (Linux, macOS, Windows)

---

## 🎉 Success Metrics

A successful self-sustaining egging system deployment should achieve:

- ✅ **Sustainability Ratio**: Power pool maintains positive balance
- ✅ **Recycling Efficiency**: Consistent 78% power recycling rate
- ✅ **VPS Allocation Accuracy**: Precise 11.33% allocation distribution
- ✅ **Hash Verification**: 100% transaction verification success
- ✅ **Client Satisfaction**: Fair distribution of speed enhancements
- ✅ **System Stability**: Continuous operation without intervention

**🥚 The future of bandwidth mining is self-sustaining! 🥚**