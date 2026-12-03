# 🐊 GAT VPS System with Website

> Note (2026-12-02): the VPS/website servers this doc describes are quarantined in `archive/` — this doc is a historical overview, not a description of the shipped tree. No server runs on `:8080` in the shipped app (see PORTS.md).

## Overview

The GAT VPS System is a comprehensive decentralized torrent network with integrated token economics, blockchain integration, and VPS stability. This system includes:

- **VPS-Stable Website** with download pages for node, wallet, and torrenter
- **Node Connect System** with toggleable log overlay
- **Real-time Bandwidth Stats Dashboard**
- **VPS Distribution System** with client and node siphon
- **Responsive Web Interface** for desktop and mobile

## 🌟 Key Features

### 🌐 Website Features
- **Download Page**: Node, wallet, and torrenter packages with installation guides
- **Stats Dashboard**: Real-time bandwidth monitoring and economics data
- **Node Connect**: Toggleable log overlay showing real-time node logs
- **Responsive Design**: Works on desktop and mobile devices
- **WebSocket Integration**: Live stats and log streaming

### 🔄 VPS Siphon System
- **Bandwidth Dedication**: Users can dedicate up to 2% bandwidth (max 5 Mbps)
- **Egging Power Boost**: Linear scaling from 1x to 3x multiplier based on siphon
- **Math Verified**: All calculations audited for consistency

### 💰 Economics Integration
- **VPS Burnage**: 11.33% of client earnings support infrastructure
- **Token Distribution**: Automatic distribution to blockchain wallets
- **Exchange Rates**: DINO=1.0, CROC=2.5, GREEN_EGG=0.1 GAT
- **Staking System**: Earn rewards on staked tokens

## 🚀 Quick Start

### 1. Complete System Launch
```bash
# Start everything (website, VPS backend, demo clients)
python launch_gat_complete_system.py

# Start in daemon mode for VPS deployment
python launch_gat_complete_system.py --daemon

# Start without auto-opening browser
python launch_gat_complete_system.py --no-browser

# Start without demo clients
python launch_gat_complete_system.py --no-clients
```

### 2. Individual Components

#### Website Only
```bash
python vps_website_server.py --host 0.0.0.0 --port 8080
```

#### Client Integration
```bash
# GUI mode
python client_vps_integration.py --gui

# CLI mode  
python client_vps_integration.py --cli

# Connect to specific server
python client_vps_integration.py --host your-vps.com --port 8080
```

#### VPS Backend Only
```bash
python launch_complete_vps_system.py --daemon
```

## 📊 System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    GAT Complete VPS System                  │
├─────────────────────────────────────────────────────────────┤
│  🌐 Website Server (vps_website_server.py)                 │
│  ├── Download pages for node/wallet/torrenter              │
│  ├── Real-time stats dashboard with charts                 │
│  ├── Node connect with log overlay                         │
│  └── WebSocket APIs for live data                          │
├─────────────────────────────────────────────────────────────┤
│  🏗️ VPS Backend System (launch_complete_vps_system.py)     │
│  ├── Node server with client management                    │
│  ├── Integrated egging server                              │
│  ├── Economics engine with VPS burnage                     │
│  └── Blockchain integration bridge                         │
├─────────────────────────────────────────────────────────────┤
│  🎮 Client Integration (client_vps_integration.py)         │
│  ├── VPS siphon slider (0-2% bandwidth)                   │
│  ├── Real-time bandwidth monitoring                        │
│  ├── Server-wide statistics display                        │
│  └── Automatic heartbeat to VPS                           │
├─────────────────────────────────────────────────────────────┤
│  💰 Economics & Blockchain                                 │
│  ├── DINO/CROC/GREEN_EGG token economics                  │
│  ├── VPS burnage system (11.33%)                          │
│  ├── Blockchain wallet integration                         │
│  └── Auto-distribution to wallets                          │
└─────────────────────────────────────────────────────────────┘
```

## 🔧 Configuration

### Website Configuration
The website server automatically creates downloadable packages for:
- **Node Package**: Complete VPS node server with economics
- **Wallet Package**: GAT wallet with blockchain integration  
- **Torrenter Package**: Client with node connectivity and premium features

### VPS Siphon Configuration
- **Maximum Percentage**: 2% of client bandwidth
- **Absolute Cap**: 5 Mbps maximum
- **Egging Multiplier**: Linear from 1x (0% siphon) to 3x (2% siphon)
- **Economics Integration**: Siphon contributes to VPS sustainability

### Economics Configuration
```json
{
  "vps_burnage_percentage": 0.1133,
  "max_vps_siphon_percentage": 0.02,
  "max_vps_siphon_absolute_mbps": 5.0,
  "exchange_rates": {
    "DINO_TO_GAT": 1.0,
    "CROC_TO_GAT": 2.5,
    "GREEN_EGG_TO_GAT": 0.1
  },
  "auto_distribution": {
    "enabled": true,
    "interval_minutes": 5,
    "distribution_percentage": 75.0
  }
}
```

## 🌐 Website Features

### Main Pages
1. **Home** (`/`): Overview with live network stats
2. **Download** (`/download`): Download packages with installation guides
3. **Stats** (`/stats`): Real-time network statistics and charts
4. **About** (`/about`): System information and token economics

### API Endpoints
- `GET /api/stats`: Real-time network statistics
- `GET /api/download/{package}`: Download package information
- `POST /api/node/register`: Register a node
- `POST /api/client/heartbeat`: Client bandwidth heartbeat

### WebSocket Endpoints
- `/ws/stats`: Live statistics streaming
- `/ws/logs`: Node log streaming
- `/ws/node/{node_id}`: Node-specific connection

### Node Connect Feature
- **Toggle Button**: 📡 Connect Node button in navigation
- **Log Overlay**: Full-screen overlay with real-time logs
- **Controls**: Clear logs, export logs, auto-scroll toggle
- **Real-time**: WebSocket-based log streaming from nodes

## 📈 Bandwidth Stats Dashboard

### Live Metrics
- **Total Upload/Download**: Server-wide bandwidth usage
- **Active Clients**: Number of connected clients
- **VPS Siphon Rate**: Total bandwidth dedicated to VPS
- **Client Details**: Individual client stats with siphon percentages

### Charts (Chart.js)
- **Bandwidth History**: Real-time line chart of upload/download rates
- **VPS Siphon Distribution**: Doughnut chart showing siphon percentage distribution
- **Interactive**: Hover effects and real-time updates

### Client Table
Real-time table showing:
- Client ID
- Upload/Download rates
- VPS siphon percentage  
- Egging power multiplier
- Connection status

## 💡 VPS Siphon System Details

### How It Works
1. **Client Setting**: Users adjust slider from 0-2% bandwidth dedication
2. **Absolute Cap**: System enforces 5 Mbps maximum regardless of percentage
3. **Egging Boost**: Linear multiplier calculation: `1.0 + (2.0 * (percentage / 2.0))`
4. **VPS Contribution**: Siphoned bandwidth helps sustain VPS infrastructure
5. **Token Boost**: Higher siphon = more green egg egging power

### Mathematical Verification
- All calculations audited in `GAT_Coin/economics_audit.py`
- VPS burnage consistently applied at 11.33%
- Exchange rates verified across economics and blockchain systems
- Multiplier scaling verified for linear progression

## 🧪 Testing

### Run System Tests
```bash
python test_gat_system.py
```

### Run Economics Audit
```bash
python GAT_Coin/economics_audit.py
```

### Component Tests
- Economics audit: Verifies all mathematical calculations
- Client integration: Tests VPS connection and siphon system
- Website components: Validates server functionality
- Launcher configuration: Ensures system startup works

## 🎮 Client Integration Features

### GUI Application
- **VPS Siphon Control**: Slider with real-time multiplier display
- **Live Statistics**: Client and server-wide bandwidth stats
- **Connection Status**: Visual connection indicator
- **Manual Refresh**: Force stats refresh button
- **Website Access**: Direct browser launch to VPS website

### CLI Application  
- **Interactive Commands**: stats, configure siphon, refresh, quit
- **Real-time Display**: Bandwidth usage and VPS siphon rates
- **Server Integration**: Live connection to VPS statistics API

## 📱 Responsive Design

### Desktop Experience
- **Full Navigation**: All features accessible
- **Charts and Tables**: Rich data visualization
- **Log Overlay**: Full-screen log viewing with controls

### Mobile Experience
- **Optimized Layout**: Stacked navigation and responsive grids
- **Touch-Friendly**: Large buttons and touch targets
- **Simplified Views**: Key information prioritized

## 🔐 Security Features

### VPS Integration
- **Heartbeat System**: Regular client check-ins with bandwidth stats
- **Rate Limiting**: Built-in protection against abuse
- **Secure WebSockets**: Encrypted real-time communications

### Economics Security
- **Verified Calculations**: All math audited and consistent
- **Blockchain Integration**: Secure token distribution
- **VPS Sustainability**: 11.33% burnage ensures infrastructure funding

## 📦 Deployment

### VPS Deployment
1. Upload all files to VPS server
2. Install Python 3.7+ and dependencies
3. Configure firewall for port 8080
4. Run: `python launch_gat_complete_system.py --daemon`
5. Website accessible at `http://your-vps-ip:8080`

### Local Development
1. Clone/download the system files
2. Run: `python launch_gat_complete_system.py`
3. Website opens automatically at `http://localhost:8080`

## 🤝 System Integration

### With Existing GAT Components
- **Node Server**: Direct integration with existing node infrastructure  
- **Economics Engine**: Seamless token flow between systems
- **Wallet Integration**: Automatic distribution to blockchain wallets
- **Client Compatibility**: Works with existing GAT torrenter clients

### API Compatibility
- **RESTful APIs**: Standard HTTP endpoints for all operations
- **WebSocket Streaming**: Real-time data for modern web apps
- **JSON Responses**: Consistent data format across all endpoints

## 🎯 Performance Features

### Optimizations
- **Async Architecture**: Non-blocking I/O for high concurrency
- **Efficient WebSockets**: Minimal bandwidth for real-time updates
- **Smart Caching**: Static file caching for faster load times
- **Resource Monitoring**: CPU, memory, and disk usage tracking

### Scalability
- **Multi-client Support**: Handles hundreds of simultaneous connections
- **Modular Design**: Components can be scaled independently  
- **Database Efficiency**: Optimized queries for large datasets
- **Graceful Degradation**: System remains functional under high load

---

## Feature summary

✅ **VPS-stable website** with download page for node, wallet, and torrenter  
✅ **Node connect button** with toggleable log overlay over web browsing  
✅ **Real-time bandwidth stats** server-wide with VPS siphon tracking  
✅ **VPS distribution system** with client and node siphon integration  
✅ **Responsive web interface** for desktop and mobile  
✅ **2% max bandwidth / 5 Mbps cap** VPS siphon slider system  
✅ **3x egging power multiplier** based on siphon contribution  
✅ **11.33% VPS burnage** with verified mathematical consistency  
Blockchain integration (local simulation — no live chain; token distribution only moves a local reputation score)  
✅ **WebSocket real-time updates** for stats and logs  
✅ **Interactive charts and dashboards** with Chart.js  
✅ **Comprehensive testing** with audit and verification scripts  

The GAT VPS System as described here was never verified for production deployment.